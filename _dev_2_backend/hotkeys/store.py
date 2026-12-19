"""快捷键配置持久化；只保存已确认的指令。"""

import copy
import json
import os
import threading
from pathlib import Path
from main_modules.module_id_pool import IdPool


class HotkeyStore:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.RLock()
        self.id_pool = IdPool("hotkey", suffix="h", occupied=(item["id"] for item in self.list()))

    def list(self):
        with self.lock:
            if not self.path.exists():
                return []
            with self.path.open("r", encoding="utf-8") as stream:
                return json.load(stream)

    def _write(self, items):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".writing")
        try:
            with temporary.open("w", encoding="utf-8") as stream:
                json.dump(items, stream, ensure_ascii=False, indent=2, allow_nan=False)
                stream.flush()
                os.fsync(stream.fileno())
            temporary.replace(self.path)
        finally:
            temporary.unlink(missing_ok=True)

    def save(self, config, hotkey_id=None):
        with self.lock:
            items = self.list()
            previous = next((item for item in items if item["id"] == hotkey_id), None)
            if hotkey_id and previous is None:
                raise KeyError("not_found")
            if not hotkey_id:
                hotkey_id = self.id_pool.take()
            saved = {"id": hotkey_id, **copy.deepcopy(config)}
            changed = {key: value for key, value in config.items() if previous is None or previous[key] != value}
            displaced = []
            if config["hotkey"]:
                for item in items:
                    if item["id"] != hotkey_id and item["hotkey"] == config["hotkey"]:
                        displaced.append({"id": item["id"], "hotkey": item["hotkey"]})
                        item["hotkey"] = None
            if previous is None:
                items.append(saved)
            else:
                items[items.index(previous)] = saved
            self._write(items)
            return saved, changed, displaced

    def set_enabled(self, hotkey_id, enabled):
        with self.lock:
            items = self.list()
            item = next((row for row in items if row["id"] == hotkey_id), None)
            if item is None:
                raise KeyError("not_found")
            item["enabled"] = enabled
            self._write(items)
            return item

    def delete(self, hotkey_id):
        with self.lock:
            items = self.list()
            remaining = [item for item in items if item["id"] != hotkey_id]
            if len(remaining) == len(items):
                raise KeyError("not_found")
            self._write(remaining)
            return remaining

    def reorder(self, ids):
        with self.lock:
            items = self.list()
            if len(ids) != len(items) or set(ids) != {item["id"] for item in items}:
                raise ValueError("invalid_order")
            by_id = {item["id"]: item for item in items}
            ordered = [by_id[item_id] for item_id in ids]
            self._write(ordered)
            return ordered

    def clear(self):
        with self.lock:
            self._write([])
