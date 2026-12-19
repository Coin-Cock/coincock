"""共享规则只在首次缺失时加载；刷新与未使用到期由独立后台循环管理。"""

from main_app.log_text import log_message
import asyncio
import copy
import json
import math
import os
import time
import threading
from contextvars import ContextVar
from pathlib import Path

from market_rules.diagnostics import batch_logging_context, log_rule, log_task_reference, rule_details, rule_label


STORAGE_FILE = Path(os.environ["TRADING_MARKET_RULE_DATA_PATH"]) if "TRADING_MARKET_RULE_DATA_PATH" in os.environ else Path(__file__).resolve().parents[1] / "data" / "market_rules_data.json"
DEFAULT_SETTINGS = {"enabled": False, "unused_retention_days": 7, "update_interval_hours": 24}
owner_context = ContextVar("market_rule_owner", default="")
refresh_context = ContextVar("market_rule_refresh", default=0.0)
loading_context = ContextVar("market_rule_loading", default=False)
source_timestamp_context = ContextVar("market_rule_source_timestamp", default=0.0)


class SharedLock:
    """为原生客户端的独立线程事件循环提供同一把锁。"""
    def __init__(self):
        self.lock = threading.Lock()

    async def __aenter__(self):
        while not self.lock.acquire(blocking=False):
            await asyncio.sleep(0.01)
        return self

    async def __aexit__(self, *args):
        self.lock.release()


def log(message):
    if batch_logging_context.get():
        return
    from exchanges.utils import dlog
    dlog("MKT_RULE", message)


class RuleStore:
    def __init__(self, path=STORAGE_FILE):
        self.path = Path(path)
        self.settings = dict(DEFAULT_SETTINGS)
        self.entries = {}
        self.catalogs = {}
        self.references = {}
        self.loaders = {}
        self.locks = {}
        self.loaded = False
        self.dirty = False
        self.revision = 0
        self.retry_after = {}
        self.generations = {}
        self.delete_generation = 0

    def bootstrap(self):
        if self.loaded:
            return
        if self.path.exists():
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            self.settings = payload["settings"]
            self.entries = payload["entries"]
            self.catalogs = payload["catalogs"]
        self.loaded = True

    def changed(self):
        self.dirty = True
        self.revision += 1

    def save(self):
        if not self.dirty:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"settings": self.settings, "entries": self.entries, "catalogs": self.catalogs}
        temporary = self.path.with_suffix(".writing")
        temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        temporary.replace(self.path)
        self.dirty = False

    def update_settings(self, values):
        self.bootstrap()
        next_settings = dict(self.settings)
        for key, value in values.items():
            if key == "enabled":
                if not isinstance(value, bool):
                    raise ValueError("invalid_enabled")
            elif key in {"unused_retention_days", "update_interval_hours"}:
                value = float(value)
                if not math.isfinite(value) or value <= 0 or value > 36500:
                    raise ValueError("invalid_interval")
            else:
                raise ValueError("invalid_setting")
            next_settings[key] = value
        self.settings = next_settings
        self.changed()
        self.save()
        log(log_message(
            'market_rules_store.update_settings_01',
            f"{next_settings['unused_retention_days']}",
            f"{next_settings['update_interval_hours']}",
            f"{next_settings['enabled']}",
        ))
        return dict(self.settings)

    def touch(self, key, owner=None, *, lease_seconds=None):
        entry = self.entries.get(key)
        if entry is None:
            return
        now = time.time()
        entry["last_used_at"] = now
        owner = owner if owner is not None else owner_context.get()
        if owner:
            self.references.setdefault(key, {})[owner] = now + lease_seconds if lease_seconds else None
        self.dirty = True

    def release(self, owner):
        now = time.time()
        for key, references in self.references.items():
            if owner in references:
                references.pop(owner)
                if key in self.entries:
                    self.entries[key]["last_used_at"] = now
                    self.dirty = True

    def active_owners(self, key):
        now = time.time()
        refs = self.references.get(key, {})
        for owner, deadline in list(refs.items()):
            if deadline is not None and deadline <= now:
                refs.pop(owner)
                if key in self.entries:
                    self.entries[key]["last_used_at"] = max(self.entries[key]["last_used_at"], deadline)
                    self.dirty = True
        return list(refs)

    async def get(self, key, identity, loader):
        self.bootstrap()
        self.loaders[key] = loader
        created = False
        if key not in self.entries:
            async with self.locks.setdefault(key, SharedLock()):
                if key not in self.entries:
                    generation = (self.delete_generation, self.generations.get(key, 0))
                    source_token = source_timestamp_context.set(0.0)
                    refresh_token = refresh_context.set(time.time() - self.settings["update_interval_hours"] * 3600)
                    try:
                        data = await loader()
                        source_timestamp = source_timestamp_context.get() or time.time()
                    finally:
                        refresh_context.reset(refresh_token)
                        source_timestamp_context.reset(source_token)
                    # 删除期间完成的旧请求不得把已删除项重新写回。
                    if generation != (self.delete_generation, self.generations.get(key, 0)):
                        return copy.deepcopy(data)
                    now = time.time()
                    self.entries[key] = {**identity, "rules": copy.deepcopy(data), "updated_at": source_timestamp, "last_used_at": now}
                    self.dirty = True
                    created = True
        owner = owner_context.get()
        if created and not owner.startswith("TASK:"):
            log_rule(key, log_message(
                'market_rules_store.get_01',
                f"{rule_label(identity)}",
                f"{rule_details(self.entries[key]['rules'])}",
            ))
        if created or owner not in self.references.get(key, {}):
            log_task_reference(owner, key, created=created, rules=self.entries[key]["rules"])
        self.touch(key)
        return copy.deepcopy(self.entries[key]["rules"])

    async def refresh(self, key, *, since=None):
        self.bootstrap()
        if key not in self.entries:
            raise KeyError(key)
        async with self.locks.setdefault(key, SharedLock()):
            if key not in self.entries:
                raise KeyError(key)
            from market_rules.sources import restore_loader
            entry = self.entries[key]
            loader = self.loaders.get(key) or restore_loader(entry)
            token = refresh_context.set(since or time.time())
            source_token = source_timestamp_context.set(0.0)
            try:
                data = await loader()
                if self.entries.get(key) is entry:
                    entry["rules"] = copy.deepcopy(data)
                    entry["updated_at"] = source_timestamp_context.get() or time.time()
                    entry.pop("update_failed", None)
                    self.retry_after.pop(key, None)
                    self.dirty = True
                    self.revision += 1
                    log_rule(key, log_message('market_rules_store.refresh_02', f"{rule_label(entry)}", f"{rule_details(data)}"))
            except Exception:
                if self.entries.get(key) is entry:
                    entry["update_failed"] = True
                    self.retry_after[key] = time.time() + 60
                log_rule(key, log_message('market_rules_store.refresh_01', f"{rule_label(entry)}"))
                raise
            finally:
                source_timestamp_context.reset(source_token)
                refresh_context.reset(token)

    def delete(self, key=None):
        self.bootstrap()
        keys = [key] if key is not None else list(self.entries)
        for item in keys:
            self.generations[item] = self.generations.get(item, 0) + 1
            entry = self.entries.pop(item, None)
            if key is not None and entry is not None:
                log_rule(item, log_message('market_rules_store.delete_02', f"{rule_label(entry)}"))
            self.loaders.pop(item, None)
            self.retry_after.pop(item, None)
        # 已连接任务保留引用关系，后续重新读取会自然建立新项。
        if key is None:
            self.delete_generation += 1
            self.catalogs.clear()
        self.changed()
        self.save()
        if key is None:
            log(log_message('market_rules_store.delete_01'))

    async def maintain(self):
        self.bootstrap()
        now = time.time()
        since = now - self.settings["update_interval_hours"] * 3600
        for key, entry in list(self.entries.items()):
            owners = self.active_owners(key)
            if owners:
                entry["last_used_at"] = now
                self.dirty = True
            if not owners and now - entry["last_used_at"] >= self.settings["unused_retention_days"] * 86400:
                self.delete(key)
                continue
            if now - entry["updated_at"] >= self.settings["update_interval_hours"] * 3600 and now >= self.retry_after.get(key, 0):
                try:
                    await self.refresh(key, since=since)
                except Exception:
                    pass
        self.save()


store = RuleStore()


async def background_loop():
    try:
        while True:
            from market_rules.runtime import release_finished_task_references
            release_finished_task_references()
            await store.maintain()
            await asyncio.sleep(10)
    finally:
        store.save()
