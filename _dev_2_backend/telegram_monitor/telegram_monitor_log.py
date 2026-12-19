"""Dedicated JSONL log stream for the Telegram monitor service."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import json
import threading
from typing import Any, Deque, Dict, Iterable, Optional
from main_app.log_text import render_log_text
from main_app.rotating_json_logs import RotatingJsonLogs

from telegram_monitor.telegram_monitor_paths import TELEGRAM_MONITOR_LOG_PATH, ensure_telegram_monitor_dirs


TELEGRAM_MONITOR_LOG_LIMIT = 5000
TELEGRAM_MONITOR_LOG_RECORD_ENABLED_DEFAULT = True
TELEGRAM_MONITOR_LOG_TRANSPORT_ENABLED_DEFAULT = True
TELEGRAM_MONITOR_LOG_MARKER_BOOT_START = "MARKER_X_BOOT_START"
TELEGRAM_MONITOR_LOG_TAG_MARKER = "TG-MARKER"


def _telegram_monitor_log_time_payload() -> Dict[str, str]:
    now = datetime.now(timezone.utc)
    return {
        "time": now.strftime("%H:%M:%S.%f")[:-3],
        "time_iso": now.isoformat(),
    }


def _normalize_telegram_log_item(raw_item: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(raw_item, dict):
        return None
    try:
        seq = int(raw_item.get("seq") or 0)
    except (TypeError, ValueError):
        return None
    if seq <= 0:
        return None
    marker = str(raw_item.get("marker") or "").strip()
    item = {
        "seq": seq,
        "time": str(raw_item.get("time") or ""),
        "time_iso": str(raw_item.get("time_iso") or raw_item.get("timeIso") or ""),
        "tag": str(raw_item.get("tag") or "TG").strip() or "TG",
        "msg": str(raw_item.get("msg") or ""),
    }
    if marker:
        item["marker"] = marker
    return item


class TelegramMonitorLogManager:
    def __init__(self) -> None:
        self.telegram_log_lock = threading.RLock()
        self.telegram_log_items: Deque[Dict[str, Any]] = deque(maxlen=TELEGRAM_MONITOR_LOG_LIMIT)
        self.telegram_log_seq = 0
        self.telegram_log_record_enabled = TELEGRAM_MONITOR_LOG_RECORD_ENABLED_DEFAULT
        self.telegram_log_transport_enabled = TELEGRAM_MONITOR_LOG_TRANSPORT_ENABLED_DEFAULT
        self._log_storage = RotatingJsonLogs(TELEGRAM_MONITOR_LOG_PATH)
        self._load_telegram_logs_from_disk()

    def _load_telegram_logs_from_disk(self) -> None:
        ensure_telegram_monitor_dirs()
        with self.telegram_log_lock:
            loaded_items = deque(maxlen=TELEGRAM_MONITOR_LOG_LIMIT)
            for line in self._log_storage.lines():
                try:
                    item = _normalize_telegram_log_item(json.loads(line))
                except (TypeError, ValueError):
                    continue
                if item:
                    loaded_items.append(item)
            self.telegram_log_items = loaded_items
            self.telegram_log_seq = max((int(item["seq"]) for item in loaded_items), default=0)

    def reload_telegram_logs_from_disk(self) -> None:
        self._load_telegram_logs_from_disk()

    def apply_telegram_log_settings(
        self,
        *,
        record_enabled: Optional[bool] = None,
        transport_enabled: Optional[bool] = None,
    ) -> Dict[str, Any]:
        with self.telegram_log_lock:
            next_record_enabled = (
                self.telegram_log_record_enabled
                if record_enabled is None
                else bool(record_enabled)
            )
            next_transport_enabled = (
                self.telegram_log_transport_enabled
                if transport_enabled is None
                else bool(transport_enabled)
            )
            if not next_record_enabled:
                next_transport_enabled = False
            if next_transport_enabled:
                next_record_enabled = True
            self.telegram_log_record_enabled = next_record_enabled
            self.telegram_log_transport_enabled = next_transport_enabled
            return self.build_telegram_log_settings_response()

    def build_telegram_log_settings_response(self) -> Dict[str, Any]:
        with self.telegram_log_lock:
            return {
                "record_enabled": bool(self.telegram_log_record_enabled),
                "transport_enabled": bool(self.telegram_log_transport_enabled),
                "max_seq": int(self.telegram_log_seq),
            }

    def add_telegram_log(
        self,
        tag: str,
        message: str,
        *,
        marker: str = "",
    ) -> Optional[Dict[str, Any]]:
        with self.telegram_log_lock:
            if not self.telegram_log_record_enabled:
                return None
            marker_text = str(marker or "").strip()
            self.telegram_log_seq += 1
            item = {
                "seq": self.telegram_log_seq,
                **_telegram_monitor_log_time_payload(),
                "tag": str(tag or "TG").strip() or "TG",
                "msg": render_log_text(message or ""),
            }
            if marker_text:
                item["marker"] = marker_text
            self.telegram_log_items.append(item)
            ensure_telegram_monitor_dirs()
            self._log_storage.append(json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n")
            return dict(item)

    def get_telegram_logs(self, after_seq: int = -1, *, transport_enabled: Optional[bool] = None) -> Dict[str, Any]:
        with self.telegram_log_lock:
            try:
                normalized_after_seq = int(after_seq)
            except (TypeError, ValueError):
                normalized_after_seq = -1
            should_transport = (
                self.telegram_log_transport_enabled
                if transport_enabled is None
                else bool(transport_enabled)
            )
            if not should_transport:
                return {"items": [], "max_seq": int(self.telegram_log_seq)}
            return {
                "items": [
                    dict(item)
                    for item in self.telegram_log_items
                    if int(item.get("seq") or 0) > normalized_after_seq
                ],
                "max_seq": int(self.telegram_log_seq),
            }

    def clear_telegram_logs(self) -> Dict[str, Any]:
        with self.telegram_log_lock:
            self.telegram_log_items.clear()
            self.telegram_log_seq = 0
            ensure_telegram_monitor_dirs()
            self._log_storage.clear()
            return self.get_telegram_logs(after_seq=-1, transport_enabled=True)

    def replace_telegram_logs_from_iterable(self, items: Iterable[Dict[str, Any]]) -> None:
        normalized_items = [
            item for item in (_normalize_telegram_log_item(raw_item) for raw_item in items)
            if item
        ]
        with self.telegram_log_lock:
            self.telegram_log_items = deque(normalized_items[-TELEGRAM_MONITOR_LOG_LIMIT:], maxlen=TELEGRAM_MONITOR_LOG_LIMIT)
            self.telegram_log_seq = max([int(item["seq"]) for item in self.telegram_log_items], default=0)


telegram_monitor_log_manager = TelegramMonitorLogManager()


def telegram_monitor_log(tag: str, message: str) -> Optional[Dict[str, Any]]:
    return telegram_monitor_log_manager.add_telegram_log(tag, message)


def write_telegram_monitor_log_marker(marker_code: str) -> Optional[Dict[str, Any]]:
    marker_text = str(marker_code or "").strip()
    if not marker_text:
        return None
    return telegram_monitor_log_manager.add_telegram_log(
        TELEGRAM_MONITOR_LOG_TAG_MARKER,
        f"[MARKER] {marker_text}",
        marker=marker_text,
    )
