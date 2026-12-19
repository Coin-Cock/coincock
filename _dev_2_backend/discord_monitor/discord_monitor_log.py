"""Dedicated JSONL log stream for the Discord monitor service."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import json
import threading
from typing import Any, Deque, Dict, Iterable, Optional
from main_app.rotating_json_logs import RotatingJsonLogs
from main_app.log_text import render_log_text

from discord_monitor.discord_monitor_paths import (
    DISCORD_MONITOR_LOG_PATH,
    ensure_discord_monitor_dirs,
)


DISCORD_MONITOR_LOG_LIMIT = 5000
DISCORD_MONITOR_LOG_MARKER_BOOT_START = "MARKER_DISCORD_BOOT_START"


def _discord_monitor_log_time_payload() -> Dict[str, str]:
    return {"created_at": datetime.now(timezone.utc).isoformat()}


def _normalize_discord_log_item(raw_item: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(raw_item, dict):
        return None
    try:
        sequence = int(raw_item.get("seq") or 0)
    except (TypeError, ValueError):
        return None
    if sequence <= 0:
        return None
    return {
        "seq": sequence,
        "created_at": str(raw_item.get("created_at") or ""),
        "tag": str(raw_item.get("tag") or ""),
        "message": str(raw_item.get("message") or ""),
    }


class DiscordMonitorLogManager:
    def __init__(self) -> None:
        self.discord_log_lock = threading.RLock()
        self.discord_log_items: Deque[Dict[str, Any]] = deque(maxlen=DISCORD_MONITOR_LOG_LIMIT)
        self.discord_log_seq = 0
        self.discord_log_record_enabled = True
        self.discord_log_transport_enabled = True
        self._log_storage = RotatingJsonLogs(DISCORD_MONITOR_LOG_PATH)
        self._load_discord_logs_from_disk()

    def _load_discord_logs_from_disk(self) -> None:
        ensure_discord_monitor_dirs()
        with self.discord_log_lock:
            loaded = deque(maxlen=DISCORD_MONITOR_LOG_LIMIT)
            for line in self._log_storage.lines():
                try:
                    item = _normalize_discord_log_item(json.loads(line))
                except (TypeError, ValueError):
                    continue
                if item is not None:
                    loaded.append(item)
            self.discord_log_items = loaded
            self.discord_log_seq = max((int(item["seq"]) for item in self.discord_log_items), default=0)

    def reload_discord_logs_from_disk(self) -> None:
        self._load_discord_logs_from_disk()

    def apply_discord_log_settings(
        self,
        *,
        record_enabled: Optional[bool] = None,
        transport_enabled: Optional[bool] = None,
    ) -> Dict[str, Any]:
        with self.discord_log_lock:
            next_record = self.discord_log_record_enabled if record_enabled is None else bool(record_enabled)
            next_transport = self.discord_log_transport_enabled if transport_enabled is None else bool(transport_enabled)
            if not next_record:
                next_transport = False
            if next_transport:
                next_record = True
            self.discord_log_record_enabled = next_record
            self.discord_log_transport_enabled = next_transport
            return self.build_discord_log_settings_response()

    def build_discord_log_settings_response(self) -> Dict[str, Any]:
        with self.discord_log_lock:
            return {
                "record_enabled": bool(self.discord_log_record_enabled),
                "transport_enabled": bool(self.discord_log_transport_enabled),
                "max_seq": int(self.discord_log_seq),
            }

    def add_discord_log(self, tag: str, message: str) -> Optional[Dict[str, Any]]:
        with self.discord_log_lock:
            if not self.discord_log_record_enabled:
                return None
            self.discord_log_seq += 1
            item = {
                "seq": self.discord_log_seq,
                **_discord_monitor_log_time_payload(),
                "tag": str(tag or ""),
                "message": render_log_text(message or ""),
            }
            self.discord_log_items.append(item)
            ensure_discord_monitor_dirs()
            self._log_storage.append(json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n")
            return dict(item)

    def get_discord_logs(self, after_seq: int = -1, *, transport_enabled: Optional[bool] = None) -> Dict[str, Any]:
        with self.discord_log_lock:
            enabled = self.discord_log_transport_enabled if transport_enabled is None else bool(transport_enabled)
            if not enabled:
                return {"items": [], "max_seq": int(self.discord_log_seq)}
            try:
                normalized_after = int(after_seq)
            except (TypeError, ValueError):
                normalized_after = -1
            return {
                "items": [dict(item) for item in self.discord_log_items if int(item["seq"]) > normalized_after],
                "max_seq": int(self.discord_log_seq),
            }

    def clear_discord_logs(self) -> Dict[str, Any]:
        with self.discord_log_lock:
            self.discord_log_items.clear()
            self.discord_log_seq = 0
            ensure_discord_monitor_dirs()
            self._log_storage.clear()
            return self.get_discord_logs(after_seq=-1, transport_enabled=True)

    def replace_discord_logs_from_iterable(self, items: Iterable[Dict[str, Any]]) -> None:
        normalized = [item for item in (_normalize_discord_log_item(value) for value in items) if item is not None]
        with self.discord_log_lock:
            self.discord_log_items = deque(normalized[-DISCORD_MONITOR_LOG_LIMIT:], maxlen=DISCORD_MONITOR_LOG_LIMIT)
            self.discord_log_seq = max((int(item["seq"]) for item in self.discord_log_items), default=0)


discord_monitor_log_manager = DiscordMonitorLogManager()


def discord_monitor_log(tag: str, message: str) -> Optional[Dict[str, Any]]:
    return discord_monitor_log_manager.add_discord_log(tag, message)


def write_discord_monitor_log_marker(marker_code: str) -> Optional[Dict[str, Any]]:
    return discord_monitor_log("DISCORD-SYS", str(marker_code or ""))
