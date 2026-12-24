"""Persistent storage for the Discord monitor."""

from __future__ import annotations
from main_modules.monitor_task_group_titles import next_task_group_title, task_group_title_identity
from main_app.atomic_json import write_json_atomically
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_app.monitor_credentials import MonitorCredentialError


from copy import deepcopy
from datetime import datetime, timezone
import json
import re
from main_modules.module_id_pool import IdPool
import threading
from typing import Any, Dict, List, Optional

from discord_monitor.discord_monitor_crypto import discord_monitor_credentials
from discord_monitor.discord_monitor_id import (
    generate_discord_account_id,
    is_discord_monitor_task_id,
    normalize_discord_monitor_id,
)
from discord_monitor.discord_monitor_paths import (
    DISCORD_MONITOR_DATA_PATH,
    ensure_discord_monitor_dirs,
    list_discord_monitor_card_avatar_files,
)


DISCORD_MONITOR_DATA_VERSION = 3
DISCORD_MONITOR_EVENT_LIMIT = 2000
DISCORD_MONITOR_DEFAULT_TASK_GROUP_ID = "discord_task_group_default"

DISCORD_MONITOR_CARD_BUCKETS = {
    "guild": "guilds",
    "channel": "channels",
    "thread": "threads",
    "member": "members",
}
DISCORD_MONITOR_KEYWORD_MODES = {"off", "blacklist", "whitelist"}


def discord_monitor_utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clean_text(value: Any) -> str:
    return str(value or "").strip()


def _clean_text_list(value: Any) -> List[str]:
    return [text for item in value if (text := _clean_text(item))] if isinstance(value, list) else []


def _clean_int(value: Any, fallback: int = 0) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return fallback


def _mask_secret(secret: str) -> str:
    if not secret:
        return ""
    return "*" * len(secret) if len(secret) <= 8 else f"{secret[:4]}***{secret[-4:]}"


def _default_group() -> Dict[str, Any]:
    now = discord_monitor_utc_now_iso()
    return {
        "discord_task_group_id": DISCORD_MONITOR_DEFAULT_TASK_GROUP_ID,
        "discord_task_group_title": "",
        "discord_task_group_collapsed": False,
        "discord_task_group_task_ids": [],
        "created_at": now,
        "updated_at": now,
    }


def _discord_monitor_task_group_title_key(title: Any) -> str:
    return task_group_title_identity(title)


def _discord_monitor_next_task_group_title(groups: List[Dict[str, Any]]) -> str:
    return next_task_group_title(group.get("discord_task_group_title") for group in groups)


def _discord_monitor_unique_task_group_title(
    title: Any,
    groups: List[Dict[str, Any]],
    exclude_group_id: str = "",
) -> str:
    base_title = str(title or "").strip() or _discord_monitor_next_task_group_title(groups)
    existing_title_keys = {
        _discord_monitor_task_group_title_key(group.get("discord_task_group_title"))
        for group in groups
        if str(group.get("discord_task_group_id") or "").strip() != str(exclude_group_id or "").strip()
    }
    if _discord_monitor_task_group_title_key(base_title) not in existing_title_keys:
        return base_title
    suffix_index = 1
    while True:
        candidate = f"{base_title}({suffix_index})"
        if _discord_monitor_task_group_title_key(candidate) not in existing_title_keys:
            return candidate
        suffix_index += 1


def _empty_global_keywords() -> Dict[str, Any]:
    return {
        "blacklist_text": "",
        "blacklist_keywords": [],
        "whitelist_text": "",
        "whitelist_keywords": [],
        "updated_at": discord_monitor_utc_now_iso(),
    }


def _empty_payload() -> Dict[str, Any]:
    now = discord_monitor_utc_now_iso()
    return {
        "version": DISCORD_MONITOR_DATA_VERSION,
        "discord_accounts": {},
        "discord_account_layout_rows": [],
        "discord_monitor_cards": {bucket: {} for bucket in DISCORD_MONITOR_CARD_BUCKETS.values()},
        "discord_monitor_tasks": {},
        "discord_monitor_global_keywords": _empty_global_keywords(),
        "discord_monitor_task_groups": [_default_group()],
        "discord_monitor_default_task_group_id": DISCORD_MONITOR_DEFAULT_TASK_GROUP_ID,
        "discord_monitor_events": [],
        "discord_monitor_service_state": {"runtime_enabled": False, "updated_at": now},
        "discord_monitor_log_settings": {
            "record_enabled": True,
            "transport_enabled": True,
            "updated_at": now,
        },
    }


class DiscordMonitorStore:
    def __init__(self) -> None:
        self.discord_store_lock = threading.RLock()
        ensure_discord_monitor_dirs()
        self.discord_payload = self._load_discord_payload()
        self.id_pools = {
            "task": IdPool("discord_task", length=10, prefix="discord_task_", alphabet="0123456789abcdef", occupied=self.discord_payload["discord_monitor_tasks"]),
            "group": IdPool("discord_group", length=8, prefix="discord_task_group_", alphabet="0123456789abcdef", occupied=(group["discord_task_group_id"] for group in self.discord_payload["discord_monitor_task_groups"])),
        }

    def _load_discord_payload(self) -> Dict[str, Any]:
        try:
            payload = json.loads(DISCORD_MONITOR_DATA_PATH.read_text(encoding="utf-8"))
        except FileNotFoundError:
            if getattr(self, "discord_payload", {}).get("discord_accounts"):
                raise MonitorCredentialError("monitor_credentials_storage_changed") from None
            return _empty_payload()
        if not isinstance(payload, dict) or payload.get("version") != DISCORD_MONITOR_DATA_VERSION:
            raise RuntimeError("discord_monitor_data_version_invalid")
        accounts = payload.get("discord_accounts")
        if not isinstance(accounts, dict) or any(
            not isinstance(account, dict) or not isinstance(account.get("enable_members_intent"), bool)
            for account in accounts.values()
        ):
            raise RuntimeError("discord_monitor_account_format_invalid")
        return payload

    def _write_discord_payload_locked(self) -> None:
        ensure_discord_monitor_dirs()
        write_json_atomically(DISCORD_MONITOR_DATA_PATH, self.discord_payload)

    def reload_discord_payload(self) -> Dict[str, Any]:
        with self.discord_store_lock:
            self.discord_payload = self._load_discord_payload()
            self.id_pools["task"].seed(self.discord_payload["discord_monitor_tasks"], refill=False)
            self.id_pools["group"].seed((group["discord_task_group_id"] for group in self.discord_payload["discord_monitor_task_groups"]), refill=False)
            return deepcopy(self.discord_payload)

    def _account_public(self, account: Dict[str, Any]) -> Dict[str, Any]:
        snapshot = deepcopy(account)
        token = discord_monitor_credentials.decrypt(snapshot.pop("encrypted_bot_token", None))
        snapshot["bot_token_masked"] = _mask_secret(token)
        return snapshot

    def load_discord_runtime_accounts(self) -> list[tuple[dict, str]]:
        return discord_monitor_credentials.read_accounts(self.reload_discord_payload())

    def list_discord_accounts(self) -> List[Dict[str, Any]]:
        with self.discord_store_lock:
            return [self._account_public(account) for account in self.discord_payload["discord_accounts"].values()]

    def get_discord_account(self, discord_account_id: str) -> Optional[Dict[str, Any]]:
        normalized_id = normalize_discord_monitor_id(discord_account_id)
        with self.discord_store_lock:
            account = self.discord_payload["discord_accounts"].get(normalized_id)
            return deepcopy(account) if isinstance(account, dict) else None

    def get_discord_account_public_snapshot(self, discord_account_id: str) -> Optional[Dict[str, Any]]:
        account = self.get_discord_account(discord_account_id)
        return self._account_public(account) if isinstance(account, dict) else None

    def get_discord_account_bot_token(self, account: Dict[str, Any]) -> str:
        return discord_monitor_credentials.decrypt(account.get("encrypted_bot_token"))

    def create_discord_account(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        bot_token = _clean_text(payload.get("bot_token"))
        if not bot_token:
            raise ValueError("discord_bot_token_required")
        with self.discord_store_lock:
            account_id = generate_discord_account_id(self.discord_payload["discord_accounts"].keys())
            now = discord_monitor_utc_now_iso()
            account = {
                "discord_account_id": account_id,
                "encrypted_bot_token": discord_monitor_credentials.encrypt(bot_token, self.discord_payload, self._load_discord_payload),
                "label": _clean_text(payload.get("label")),
                "enabled": bool(payload.get("enabled", True)),
                "proxy_url": _clean_text(payload.get("proxy_url")),
                "enable_members_intent": bool(payload.get("enable_members_intent", False)),
                "bot_user_id": None,
                "bot_username": "",
                "bot_display_name": "",
                "created_at": now,
                "updated_at": now,
            }
            snapshot = self._account_public(account)
            discord_monitor_credentials.save_account(DISCORD_MONITOR_DATA_PATH, self.discord_payload, account_id, account)
            return snapshot

    def update_discord_account(self, discord_account_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        normalized_id = normalize_discord_monitor_id(discord_account_id)
        with self.discord_store_lock:
            account = self.discord_payload["discord_accounts"].get(normalized_id)
            if not isinstance(account, dict):
                raise KeyError("discord_account_not_found")
            account = dict(account)
            if payload.get("bot_token") is not None:
                token = _clean_text(payload.get("bot_token"))
                if not token:
                    raise ValueError("discord_bot_token_required")
                account["encrypted_bot_token"] = discord_monitor_credentials.encrypt(token, self.discord_payload, self._load_discord_payload)
                account["bot_user_id"] = None
                account["bot_username"] = ""
                account["bot_display_name"] = ""
            for key in ("label", "proxy_url"):
                if payload.get(key) is not None:
                    account[key] = _clean_text(payload.get(key))
            if payload.get("enabled") is not None:
                account["enabled"] = bool(payload.get("enabled"))
            if payload.get("enable_members_intent") is not None:
                account["enable_members_intent"] = bool(payload.get("enable_members_intent"))
            account["updated_at"] = discord_monitor_utc_now_iso()
            snapshot = self._account_public(account)
            discord_monitor_credentials.save_account(DISCORD_MONITOR_DATA_PATH, self.discord_payload, normalized_id, account)
            return snapshot

    def mark_discord_account_identity(self, discord_account_id: str, user: Dict[str, Any]) -> Dict[str, Any]:
        normalized_id = normalize_discord_monitor_id(discord_account_id)
        with self.discord_store_lock:
            account = self.discord_payload["discord_accounts"].get(normalized_id)
            if not isinstance(account, dict):
                raise KeyError("discord_account_not_found")
            account = dict(account)
            account["bot_user_id"] = _clean_int(user.get("bot_user_id"), 0) or None
            account["bot_username"] = _clean_text(user.get("bot_username"))
            account["bot_display_name"] = _clean_text(user.get("bot_display_name"))
            account["updated_at"] = discord_monitor_utc_now_iso()
            snapshot = self._account_public(account)
            discord_monitor_credentials.save_account(DISCORD_MONITOR_DATA_PATH, self.discord_payload, normalized_id, account)
            return snapshot

    def delete_discord_account(self, discord_account_id: str) -> Dict[str, Any]:
        normalized_id = normalize_discord_monitor_id(discord_account_id)
        with self.discord_store_lock:
            accounts = dict(self.discord_payload["discord_accounts"])
            account = accounts.pop(normalized_id, None)
            if not isinstance(account, dict):
                raise KeyError("discord_account_not_found")
            snapshot = self._account_public(account)
            rows = [
                {**row, "items": [item for item in row.get("items", []) if item != normalized_id]}
                for row in self.discord_payload["discord_account_layout_rows"]
            ]
            discord_monitor_credentials.save_state(DISCORD_MONITOR_DATA_PATH, self.discord_payload, {
                "discord_accounts": accounts, "discord_account_layout_rows": rows,
            })
            return snapshot

    def list_discord_account_layout_rows(self) -> List[Dict[str, Any]]:
        with self.discord_store_lock:
            return deepcopy(self.discord_payload["discord_account_layout_rows"])

    def save_discord_account_layout_rows(self, rows: Any) -> List[Dict[str, Any]]:
        with self.discord_store_lock:
            valid_ids = set(self.discord_payload["discord_accounts"])
            normalized_rows: List[Dict[str, Any]] = []
            for index, row in enumerate(rows if isinstance(rows, list) else []):
                if not isinstance(row, dict):
                    continue
                items = [
                    normalized
                    for item in row.get("items", []) if isinstance(row.get("items"), list)
                    if (normalized := normalize_discord_monitor_id(item)) in valid_ids
                ]
                normalized_rows.append({
                    "id": _clean_text(row.get("id")) or f"discord-account-row-{index + 1}",
                    "items": list(dict.fromkeys(items)),
                    "align": "left",
                })
            self.discord_payload["discord_account_layout_rows"] = normalized_rows
            self._write_discord_payload_locked()
            return deepcopy(normalized_rows)

    def _card_public(self, card: Dict[str, Any]) -> Dict[str, Any]:
        snapshot = deepcopy(card)
        avatar_extension = _clean_text(snapshot.get("discord_avatar_extension"))
        snapshot["discord_avatar_available"] = bool(
            avatar_extension
            and any(
                path.suffix.lower().lstrip(".") == avatar_extension
                for path in list_discord_monitor_card_avatar_files(snapshot.get("discord_card_id", ""))
            )
        )
        return snapshot

    def list_discord_monitor_cards(self) -> Dict[str, List[Dict[str, Any]]]:
        with self.discord_store_lock:
            return {
                bucket: [self._card_public(card) for card in self.discord_payload["discord_monitor_cards"][bucket].values()]
                for bucket in DISCORD_MONITOR_CARD_BUCKETS.values()
            }

    def _get_card_locked(self, discord_card_id: str) -> Optional[Dict[str, Any]]:
        for bucket in DISCORD_MONITOR_CARD_BUCKETS.values():
            card = self.discord_payload["discord_monitor_cards"][bucket].get(discord_card_id)
            if isinstance(card, dict):
                return card
        return None

    def get_discord_monitor_card(self, discord_card_id: str) -> Optional[Dict[str, Any]]:
        with self.discord_store_lock:
            card = self._get_card_locked(_clean_text(discord_card_id))
            return self._card_public(card) if isinstance(card, dict) else None

    def _card_identity(self, card_type: str, source: Dict[str, Any]) -> tuple[str, int]:
        field_by_type = {
            "guild": "discord_guild_id",
            "channel": "discord_channel_id",
            "thread": "discord_thread_id",
            "member": "discord_user_id",
        }
        official_field = field_by_type.get(card_type)
        official_id = _clean_int(source.get(official_field)) if official_field else 0
        if not official_id:
            raise ValueError("discord_monitor_card_official_id_required")
        return official_field, official_id

    def upsert_discord_monitor_card(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        card_type = _clean_text(payload.get("card_type")).lower()
        bucket = DISCORD_MONITOR_CARD_BUCKETS.get(card_type)
        if not bucket:
            raise ValueError("discord_monitor_card_type_invalid")
        discord_account_id = normalize_discord_monitor_id(payload.get("discord_account_id"))
        if not discord_account_id:
            raise ValueError("discord_account_id_required")
        source = payload.get("source") if isinstance(payload.get("source"), dict) else {}
        official_field, official_id = self._card_identity(card_type, source)
        card_id = f"discord_card_{discord_account_id}_{card_type}_{official_id}"
        now = discord_monitor_utc_now_iso()
        with self.discord_store_lock:
            if discord_account_id not in self.discord_payload["discord_accounts"]:
                raise KeyError("discord_account_not_found")
            existing = self.discord_payload["discord_monitor_cards"][bucket].get(card_id)
            nickname = _clean_text(payload.get("nickname")) or _clean_text(
                existing.get("discord_card_nickname") if isinstance(existing, dict) else ""
            )
            object_name = _clean_text(source.get("discord_object_name") or source.get("name")) or str(official_id)
            card = {
                "discord_card_id": card_id,
                "discord_card_type": card_type,
                "discord_account_id": discord_account_id,
                "discord_card_nickname": nickname or object_name,
                "discord_object_name": object_name,
                "discord_official_id": official_id,
                "discord_official_id_field": official_field,
                "discord_guild_id": _clean_int(source.get("discord_guild_id")),
                "discord_channel_id": _clean_int(source.get("discord_channel_id")),
                "discord_thread_id": _clean_int(source.get("discord_thread_id")),
                "discord_user_id": _clean_int(source.get("discord_user_id")),
                "discord_channel_type": _clean_text(source.get("discord_channel_type")),
                "discord_parent_channel_id": _clean_int(source.get("discord_parent_channel_id")),
                "discord_username": _clean_text(source.get("discord_username")),
                "discord_display_name": _clean_text(source.get("discord_display_name")),
                "discord_is_bot": bool(source.get("discord_is_bot")),
                "discord_avatar_url": _clean_text(source.get("discord_avatar_url") or source.get("discord_guild_icon_url")),
                "discord_avatar_mime": _clean_text(existing.get("discord_avatar_mime") if isinstance(existing, dict) else ""),
                "discord_avatar_extension": _clean_text(existing.get("discord_avatar_extension") if isinstance(existing, dict) else ""),
                "discord_avatar_updated_at": _clean_text(existing.get("discord_avatar_updated_at") if isinstance(existing, dict) else ""),
                "created_at": existing.get("created_at") if isinstance(existing, dict) else now,
                "updated_at": now,
            }
            if card_type == "guild":
                card["discord_guild_id"] = official_id
            elif card_type == "channel":
                card["discord_channel_id"] = official_id
            elif card_type == "thread":
                card["discord_thread_id"] = official_id
            else:
                card["discord_user_id"] = official_id
            self.discord_payload["discord_monitor_cards"][bucket][card_id] = card
            self._write_discord_payload_locked()
            return self._card_public(card)

    def update_discord_monitor_card(self, discord_card_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self.discord_store_lock:
            card = self._get_card_locked(_clean_text(discord_card_id))
            if not isinstance(card, dict):
                raise KeyError("discord_monitor_card_not_found")
            nickname = _clean_text(payload.get("nickname"))
            if nickname:
                card["discord_card_nickname"] = nickname
            card["updated_at"] = discord_monitor_utc_now_iso()
            self._write_discord_payload_locked()
            return self._card_public(card)

    def delete_discord_monitor_card(self, discord_card_id: str) -> Dict[str, Any]:
        normalized_id = _clean_text(discord_card_id)
        with self.discord_store_lock:
            for task in self.discord_payload["discord_monitor_tasks"].values():
                if task.get("discord_target_card_id") == normalized_id or task.get("discord_sender_card_id") == normalized_id:
                    raise ValueError("discord_monitor_card_in_use")
            for bucket in DISCORD_MONITOR_CARD_BUCKETS.values():
                card = self.discord_payload["discord_monitor_cards"][bucket].pop(normalized_id, None)
                if isinstance(card, dict):
                    for avatar_path in list_discord_monitor_card_avatar_files(normalized_id):
                        avatar_path.unlink(missing_ok=True)
                    self._write_discord_payload_locked()
                    return self._card_public(card)
        raise KeyError("discord_monitor_card_not_found")

    def update_discord_monitor_card_avatar(self, discord_card_id: str, *, mime: str, extension: str) -> Dict[str, Any]:
        with self.discord_store_lock:
            card = self._get_card_locked(_clean_text(discord_card_id))
            if not isinstance(card, dict):
                raise KeyError("discord_monitor_card_not_found")
            card["discord_avatar_mime"] = _clean_text(mime)
            card["discord_avatar_extension"] = _clean_text(extension).lower().lstrip(".")
            card["discord_avatar_updated_at"] = discord_monitor_utc_now_iso()
            card["updated_at"] = discord_monitor_utc_now_iso()
            self._write_discord_payload_locked()
            return self._card_public(card)

    def clear_discord_monitor_card_avatar(self, discord_card_id: str) -> Dict[str, Any]:
        with self.discord_store_lock:
            card = self._get_card_locked(_clean_text(discord_card_id))
            if not isinstance(card, dict):
                raise KeyError("discord_monitor_card_not_found")
            for avatar_path in list_discord_monitor_card_avatar_files(discord_card_id):
                avatar_path.unlink(missing_ok=True)
            card["discord_avatar_mime"] = ""
            card["discord_avatar_extension"] = ""
            card["discord_avatar_updated_at"] = ""
            card["updated_at"] = discord_monitor_utc_now_iso()
            self._write_discord_payload_locked()
            return self._card_public(card)

    def get_discord_monitor_global_keywords(self) -> Dict[str, Any]:
        with self.discord_store_lock:
            return deepcopy(self.discord_payload["discord_monitor_global_keywords"])

    def update_discord_monitor_global_keywords(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self.discord_store_lock:
            blacklist_text = str(payload.get("blacklist_text") or "").replace("\r\n", "\n")
            whitelist_text = str(payload.get("whitelist_text") or "").replace("\r\n", "\n")
            blacklist_keywords = _clean_text_list(payload.get("blacklist_keywords"))
            whitelist_keywords = _clean_text_list(payload.get("whitelist_keywords"))
            keywords = {
                "blacklist_text": blacklist_text,
                "blacklist_keywords": blacklist_keywords or [line.strip() for line in blacklist_text.splitlines() if line.strip()],
                "whitelist_text": whitelist_text,
                "whitelist_keywords": whitelist_keywords or [line.strip() for line in whitelist_text.splitlines() if line.strip()],
                "updated_at": discord_monitor_utc_now_iso(),
            }
            self.discord_payload["discord_monitor_global_keywords"] = keywords
            self._write_discord_payload_locked()
            return deepcopy(keywords)

    def _ensure_task_groups_locked(self) -> None:
        groups = self.discord_payload.get("discord_monitor_task_groups")
        if not isinstance(groups, list) or not groups:
            self.discord_payload["discord_monitor_task_groups"] = [_default_group()]
        group_ids = {
            _clean_text(group.get("discord_task_group_id"))
            for group in self.discord_payload["discord_monitor_task_groups"]
            if isinstance(group, dict)
        }
        default_id = _clean_text(self.discord_payload.get("discord_monitor_default_task_group_id"))
        if default_id not in group_ids:
            self.discord_payload["discord_monitor_default_task_group_id"] = DISCORD_MONITOR_DEFAULT_TASK_GROUP_ID
            if DISCORD_MONITOR_DEFAULT_TASK_GROUP_ID not in group_ids:
                self.discord_payload["discord_monitor_task_groups"].insert(0, _default_group())

    def _group_locked(self, group_id: str) -> Optional[Dict[str, Any]]:
        for group in self.discord_payload["discord_monitor_task_groups"]:
            if isinstance(group, dict) and group.get("discord_task_group_id") == group_id:
                return group
        return None

    def _remove_task_from_groups_locked(self, task_id: str) -> None:
        for group in self.discord_payload["discord_monitor_task_groups"]:
            if isinstance(group, dict):
                group["discord_task_group_task_ids"] = [
                    item for item in group.get("discord_task_group_task_ids", []) if item != task_id
                ]

    def _assign_task_group_locked(self, task_id: str, requested_group_id: str, *, at_start: bool = False) -> str:
        self._ensure_task_groups_locked()
        group_id = _clean_text(requested_group_id)
        group = self._group_locked(group_id) or self._group_locked(
            self.discord_payload["discord_monitor_default_task_group_id"]
        )
        if group is None:
            raise RuntimeError("discord_monitor_default_task_group_missing")
        previous_group_id = ""
        previous_task_index = -1
        for existing_group in self.discord_payload["discord_monitor_task_groups"]:
            if not isinstance(existing_group, dict):
                continue
            task_ids = [
                _clean_text(item)
                for item in existing_group.get("discord_task_group_task_ids") or []
            ]
            if task_id in task_ids:
                previous_group_id = str(existing_group.get("discord_task_group_id") or "")
                previous_task_index = task_ids.index(task_id)
                break
        self._remove_task_from_groups_locked(task_id)
        task_ids = list(group.get("discord_task_group_task_ids") or [])
        if at_start:
            task_ids.insert(0, task_id)
        elif previous_group_id == group_id and previous_task_index >= 0:
            task_ids.insert(min(previous_task_index, len(task_ids)), task_id)
        else:
            task_ids.append(task_id)
        group["discord_task_group_task_ids"] = list(dict.fromkeys(task_ids))
        group["updated_at"] = discord_monitor_utc_now_iso()
        return str(group["discord_task_group_id"])

    def _normalize_task_payload_locked(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        account_id = normalize_discord_monitor_id(payload.get("discord_account_id"))
        if account_id not in self.discord_payload["discord_accounts"]:
            raise KeyError("discord_account_not_found")
        target_card_id = _clean_text(payload.get("discord_target_card_id"))
        sender_card_id = _clean_text(payload.get("discord_sender_card_id"))
        target_card = self._get_card_locked(target_card_id)
        sender_card = self._get_card_locked(sender_card_id)
        if not isinstance(target_card, dict):
            raise KeyError("discord_monitor_target_card_not_found")
        if str(target_card.get("discord_account_id") or "") != account_id:
            raise ValueError("discord_monitor_target_card_account_mismatch")
        if str(target_card.get("discord_card_type") or "") not in {"guild", "channel", "thread"}:
            raise ValueError("discord_monitor_target_card_type_invalid")
        if sender_card_id:
            if not isinstance(sender_card, dict):
                raise KeyError("discord_monitor_sender_card_not_found")
            if str(sender_card.get("discord_account_id") or "") != account_id:
                raise ValueError("discord_monitor_sender_card_account_mismatch")
            if str(sender_card.get("discord_card_type") or "") != "member":
                raise ValueError("discord_monitor_sender_card_type_invalid")
        target_kind = _clean_text(payload.get("discord_target_kind")).lower() or "channel"
        guild_id = _clean_int(payload.get("discord_guild_id"))
        channel_id = _clean_int(payload.get("discord_channel_id"))
        thread_id = _clean_int(payload.get("discord_thread_id"))
        if isinstance(target_card, dict):
            target_kind = _clean_text(target_card.get("discord_card_type")).lower() or target_kind
            guild_id = _clean_int(target_card.get("discord_guild_id")) or guild_id
            channel_id = _clean_int(target_card.get("discord_channel_id")) or channel_id
            thread_id = _clean_int(target_card.get("discord_thread_id")) or thread_id
        sender_id = _clean_int(payload.get("discord_sender_id")) or None
        if isinstance(sender_card, dict):
            sender_id = _clean_int(sender_card.get("discord_user_id")) or None
        if target_kind == "guild" and not guild_id:
            raise ValueError("discord_monitor_target_guild_id_required")
        if target_kind == "channel" and not channel_id:
            raise ValueError("discord_monitor_target_channel_id_required")
        if target_kind == "thread" and not thread_id:
            raise ValueError("discord_monitor_target_thread_id_required")
        keyword_mode = _clean_text(payload.get("discord_keyword_mode")).lower()
        if keyword_mode not in DISCORD_MONITOR_KEYWORD_MODES:
            keyword_mode = "off"
        keyword_text = _clean_text(payload.get("discord_keyword_text"))
        blacklist_text = _clean_text(payload.get("discord_keyword_blacklist_text"))
        whitelist_text = _clean_text(payload.get("discord_keyword_whitelist_text"))
        if keyword_mode == "blacklist" and not blacklist_text:
            blacklist_text = keyword_text
        if keyword_mode == "whitelist" and not whitelist_text:
            whitelist_text = keyword_text
        keywords = _clean_text_list(payload.get("discord_keywords"))
        negative_keywords = _clean_text_list(payload.get("discord_negative_keywords"))
        if keyword_mode == "whitelist" and not keywords:
            keywords = [line.strip() for line in whitelist_text.splitlines() if line.strip()]
        if keyword_mode == "blacklist" and not negative_keywords:
            negative_keywords = [line.strip() for line in blacklist_text.splitlines() if line.strip()]
        try:
            cooldown = max(0.0, float(payload.get("discord_trigger_cool_down_seconds") or 0))
        except (TypeError, ValueError):
            cooldown = 0.0
        record_enabled = bool(payload.get("discord_enable_message_record"))
        return {
            "description": _clean_text(payload.get("description")),
            "enabled": bool(payload.get("enabled", True)),
            "discord_task_alias": _clean_text(payload.get("discord_task_alias")),
            "discord_task_group_id": _clean_text(payload.get("discord_task_group_id")),
            "discord_account_id": account_id,
            "discord_target_kind": target_kind,
            "discord_target_card_id": target_card_id,
            "discord_sender_card_id": sender_card_id,
            "discord_guild_id": guild_id,
            "discord_channel_id": channel_id,
            "discord_thread_id": thread_id,
            "discord_sender_id": sender_id,
            "discord_enable_media": bool(payload.get("discord_enable_media", True)),
            "discord_enable_message_record": record_enabled,
            "discord_message_record_ever_enabled": bool(
                payload.get("discord_message_record_ever_enabled") or record_enabled
            ),
            "discord_keyword_mode": keyword_mode,
            "discord_keyword_text": blacklist_text if keyword_mode == "blacklist" else whitelist_text if keyword_mode == "whitelist" else "",
            "discord_keyword_blacklist_text": blacklist_text,
            "discord_keyword_whitelist_text": whitelist_text,
            "discord_keywords": keywords,
            "discord_negative_keywords": negative_keywords,
            "discord_use_global_keywords": bool(payload.get("discord_use_global_keywords", True)),
            "discord_trigger_cool_down_seconds": cooldown,
        }

    def list_discord_monitor_tasks(self) -> List[Dict[str, Any]]:
        with self.discord_store_lock:
            self._ensure_task_groups_locked()
            return deepcopy(list(self.discord_payload["discord_monitor_tasks"].values()))

    def get_discord_monitor_task(self, discord_monitor_task_id: str) -> Optional[Dict[str, Any]]:
        normalized_id = normalize_discord_monitor_id(discord_monitor_task_id)
        with self.discord_store_lock:
            task = self.discord_payload["discord_monitor_tasks"].get(normalized_id)
            return deepcopy(task) if isinstance(task, dict) else None

    def create_discord_monitor_task(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self.discord_store_lock:
            self._ensure_task_groups_locked()
            task_id = self.id_pools["task"].take()
            task = self._normalize_task_payload_locked(payload)
            task["discord_task_group_id"] = self._assign_task_group_locked(
                task_id,
                task.get("discord_task_group_id", ""),
                at_start=True,
            )
            now = discord_monitor_utc_now_iso()
            task.update({
                "discord_monitor_task_id": task_id,
                "discord_trigger_count": 0,
                "last_triggered_at": "",
                "created_at": now,
                "updated_at": now,
            })
            self.discord_payload["discord_monitor_tasks"][task_id] = task
            self._write_discord_payload_locked()
            return deepcopy(task)

    def update_discord_monitor_task(self, discord_monitor_task_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        task_id = normalize_discord_monitor_id(discord_monitor_task_id)
        if not is_discord_monitor_task_id(task_id):
            raise ValueError("discord_monitor_task_id_invalid")
        with self.discord_store_lock:
            previous = self.discord_payload["discord_monitor_tasks"].get(task_id)
            if not isinstance(previous, dict):
                raise KeyError("discord_monitor_task_not_found")
            merged = {**previous, **{key: value for key, value in payload.items() if value is not None}}
            task = self._normalize_task_payload_locked(merged)
            task["discord_task_group_id"] = self._assign_task_group_locked(
                task_id,
                task.get("discord_task_group_id", ""),
            )
            task.update({
                "discord_monitor_task_id": task_id,
                "discord_trigger_count": _clean_int(previous.get("discord_trigger_count")),
                "last_triggered_at": _clean_text(previous.get("last_triggered_at")),
                "created_at": previous.get("created_at") or discord_monitor_utc_now_iso(),
                "updated_at": discord_monitor_utc_now_iso(),
            })
            self.discord_payload["discord_monitor_tasks"][task_id] = task
            self._write_discord_payload_locked()
            return deepcopy(task)

    def delete_discord_monitor_task(self, discord_monitor_task_id: str) -> Dict[str, Any]:
        task_id = normalize_discord_monitor_id(discord_monitor_task_id)
        with self.discord_store_lock:
            task = self.discord_payload["discord_monitor_tasks"].pop(task_id, None)
            if not isinstance(task, dict):
                raise KeyError("discord_monitor_task_not_found")
            self._remove_task_from_groups_locked(task_id)
            self._write_discord_payload_locked()
            return deepcopy(task)

    def add_discord_monitor_event(self, discord_event: Dict[str, Any]) -> Dict[str, Any]:
        with self.discord_store_lock:
            event = deepcopy(discord_event)
            events = self.discord_payload["discord_monitor_events"]
            events.append(event)
            if len(events) > DISCORD_MONITOR_EVENT_LIMIT:
                del events[:-DISCORD_MONITOR_EVENT_LIMIT]
            task = self.discord_payload["discord_monitor_tasks"].get(_clean_text(event.get("discord_monitor_task_id")))
            if isinstance(task, dict):
                task["discord_trigger_count"] = _clean_int(task.get("discord_trigger_count")) + 1
                task["last_triggered_at"] = _clean_text(event.get("received_at"))
                task["updated_at"] = discord_monitor_utc_now_iso()
            self._write_discord_payload_locked()
            return event

    def list_discord_monitor_events(self, *, discord_monitor_task_id: str = "", limit: int = 200) -> List[Dict[str, Any]]:
        task_id = normalize_discord_monitor_id(discord_monitor_task_id)
        with self.discord_store_lock:
            events = [
                deepcopy(event)
                for event in self.discord_payload["discord_monitor_events"]
                if not task_id or normalize_discord_monitor_id(event.get("discord_monitor_task_id")) == task_id
            ]
            return events[-max(1, min(_clean_int(limit, 200), DISCORD_MONITOR_EVENT_LIMIT)):]

    def list_discord_monitor_task_groups(self) -> List[Dict[str, Any]]:
        with self.discord_store_lock:
            self._ensure_task_groups_locked()
            return deepcopy(self.discord_payload["discord_monitor_task_groups"])

    def get_discord_monitor_default_task_group_id(self) -> str:
        with self.discord_store_lock:
            self._ensure_task_groups_locked()
            return str(self.discord_payload["discord_monitor_default_task_group_id"])

    def create_discord_monitor_task_group(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self.discord_store_lock:
            self._ensure_task_groups_locked()
            group_id = self.id_pools["group"].take()
            title = _clean_text(payload.get("discord_task_group_title") or payload.get("title"))
            title = _discord_monitor_unique_task_group_title(
                title,
                self.discord_payload["discord_monitor_task_groups"],
            )
            now = discord_monitor_utc_now_iso()
            group = {
                "discord_task_group_id": group_id,
                "discord_task_group_title": title,
                "discord_task_group_collapsed": bool(payload.get("discord_task_group_collapsed")),
                "discord_task_group_task_ids": [],
                "created_at": now,
                "updated_at": now,
            }
            self.discord_payload["discord_monitor_task_groups"].append(group)
            self.discord_payload["discord_monitor_default_task_group_id"] = group_id
            self._write_discord_payload_locked()
            return deepcopy(group)

    def update_discord_monitor_task_group(self, discord_task_group_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self.discord_store_lock:
            self._ensure_task_groups_locked()
            group = self._group_locked(_clean_text(discord_task_group_id))
            if group is None:
                raise KeyError("discord_monitor_task_group_not_found")
            if payload.get("discord_task_group_title") is not None or payload.get("title") is not None:
                group["discord_task_group_title"] = _discord_monitor_unique_task_group_title(
                    _clean_text(payload.get("discord_task_group_title") or payload.get("title")),
                    self.discord_payload["discord_monitor_task_groups"],
                    group["discord_task_group_id"],
                )
            if payload.get("discord_task_group_collapsed") is not None:
                group["discord_task_group_collapsed"] = bool(payload.get("discord_task_group_collapsed"))
            if payload.get("default") is True:
                self.discord_payload["discord_monitor_default_task_group_id"] = group["discord_task_group_id"]
            group["updated_at"] = discord_monitor_utc_now_iso()
            self._write_discord_payload_locked()
            return deepcopy(group)

    def delete_discord_monitor_task_group(self, discord_task_group_id: str) -> Dict[str, Any]:
        group_id = _clean_text(discord_task_group_id)
        with self.discord_store_lock:
            self._ensure_task_groups_locked()
            if group_id == self.discord_payload["discord_monitor_default_task_group_id"]:
                raise ValueError("discord_monitor_default_task_group_delete_forbidden")
            group = self._group_locked(group_id)
            if group is None:
                raise KeyError("discord_monitor_task_group_not_found")
            default_id = self.discord_payload["discord_monitor_default_task_group_id"]
            for task_id in list(group.get("discord_task_group_task_ids", [])):
                task = self.discord_payload["discord_monitor_tasks"].get(task_id)
                if isinstance(task, dict):
                    task["discord_task_group_id"] = self._assign_task_group_locked(task_id, default_id)
                    task["updated_at"] = discord_monitor_utc_now_iso()
            self.discord_payload["discord_monitor_task_groups"].remove(group)
            self._write_discord_payload_locked()
            return deepcopy(group)

    def save_discord_monitor_task_group_layout(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self.discord_store_lock:
            self._ensure_task_groups_locked()
            known_tasks = set(self.discord_payload["discord_monitor_tasks"])
            seen_tasks: set[str] = set()
            next_groups: List[Dict[str, Any]] = []
            for source in payload.get("task_groups", []) if isinstance(payload.get("task_groups"), list) else []:
                group_id = (
                    _clean_text(source.get("discord_task_group_id") or source.get("id"))
                    if isinstance(source, dict)
                    else ""
                )
                current = self._group_locked(group_id)
                if current is None:
                    continue
                title = _clean_text(
                    source.get("discord_task_group_title")
                    or source.get("title")
                    or current.get("discord_task_group_title")
                )
                if title or group_id != DISCORD_MONITOR_DEFAULT_TASK_GROUP_ID:
                    title = _discord_monitor_unique_task_group_title(
                        title,
                        next_groups,
                        group_id,
                    )
                current["discord_task_group_title"] = title
                if source.get("discord_task_group_collapsed") is not None or source.get("collapsed") is not None:
                    current["discord_task_group_collapsed"] = bool(
                        source.get("discord_task_group_collapsed")
                        if source.get("discord_task_group_collapsed") is not None
                        else source.get("collapsed")
                    )
                raw_task_ids = source.get("discord_task_group_task_ids")
                if not isinstance(raw_task_ids, list):
                    raw_task_ids = source.get("taskIds")
                task_ids = []
                for raw_task_id in raw_task_ids if isinstance(raw_task_ids, list) else []:
                    task_id = _clean_text(raw_task_id)
                    if task_id in known_tasks and task_id not in seen_tasks:
                        task_ids.append(task_id)
                seen_tasks.update(task_ids)
                current["discord_task_group_task_ids"] = task_ids
                current["updated_at"] = discord_monitor_utc_now_iso()
                next_groups.append(current)
            for group in self.discord_payload["discord_monitor_task_groups"]:
                if group not in next_groups:
                    group["discord_task_group_task_ids"] = []
                    next_groups.append(group)
            default_id = _clean_text(payload.get("default_task_group_id"))
            if self._group_locked(default_id) is not None:
                self.discord_payload["discord_monitor_default_task_group_id"] = default_id
            self.discord_payload["discord_monitor_task_groups"] = next_groups
            fallback_group = self._group_locked(self.discord_payload["discord_monitor_default_task_group_id"])
            for task_id, task in self.discord_payload["discord_monitor_tasks"].items():
                group = next((item for item in next_groups if task_id in item.get("discord_task_group_task_ids", [])), None)
                if group is None and fallback_group is not None:
                    fallback_group["discord_task_group_task_ids"].append(task_id)
                    group = fallback_group
                if group is not None:
                    task["discord_task_group_id"] = group["discord_task_group_id"]
            self._write_discord_payload_locked()
            return {
                "task_groups": deepcopy(next_groups),
                "default_task_group_id": self.discord_payload["discord_monitor_default_task_group_id"],
            }

    def set_discord_runtime_enabled(self, enabled: bool) -> Dict[str, Any]:
        with self.discord_store_lock:
            state = dict(self.discord_payload["discord_monitor_service_state"])
            state["runtime_enabled"] = bool(enabled)
            state["updated_at"] = discord_monitor_utc_now_iso()
            discord_monitor_credentials.save_state(DISCORD_MONITOR_DATA_PATH, self.discord_payload, {"discord_monitor_service_state": state})
            return deepcopy(state)

    def get_discord_service_state(self) -> Dict[str, Any]:
        with self.discord_store_lock:
            return deepcopy(self.discord_payload["discord_monitor_service_state"])

    def get_discord_log_settings(self) -> Dict[str, Any]:
        with self.discord_store_lock:
            return deepcopy(self.discord_payload["discord_monitor_log_settings"])

    def update_discord_log_settings(
        self,
        *,
        record_enabled: Optional[bool] = None,
        transport_enabled: Optional[bool] = None,
    ) -> Dict[str, Any]:
        with self.discord_store_lock:
            settings = self.discord_payload["discord_monitor_log_settings"]
            record = bool(settings.get("record_enabled", True)) if record_enabled is None else bool(record_enabled)
            transport = bool(settings.get("transport_enabled", True)) if transport_enabled is None else bool(transport_enabled)
            if not record:
                transport = False
            if transport:
                record = True
            settings.update({
                "record_enabled": record,
                "transport_enabled": transport,
                "updated_at": discord_monitor_utc_now_iso(),
            })
            self._write_discord_payload_locked()
            return deepcopy(settings)


discord_monitor_store = DiscordMonitorStore()
