"""Dedicated JSONL log stream for the Twitter monitor service."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from heapq import nlargest
import json
import threading
from typing import Any, Deque, Dict, Iterable, Optional
from main_app.rotating_json_logs import RotatingJsonLogs
from main_app.log_text import render_log_text

from twitter_monitor.twitter_monitor_paths import TWITTER_MONITOR_LOG_PATH, ensure_twitter_monitor_dirs


TWITTER_MONITOR_LOG_LIMIT = 5000
TWITTER_MONITOR_LOG_RECORD_ENABLED_DEFAULT = True
TWITTER_MONITOR_LOG_TRANSPORT_ENABLED_DEFAULT = True
TWITTER_MONITOR_LOG_MARKER_BOOT_START = "MARKER_TWITTER_BOOT_START"
TWITTER_MONITOR_LOG_TAG_MARKER = "TWITTER-MARKER"


def _twitter_monitor_log_time_payload() -> Dict[str, str]:
    now = datetime.now(timezone.utc)
    return {
        "time": now.strftime("%H:%M:%S.%f")[:-3],
        "time_iso": now.isoformat(),
    }


def _normalize_twitter_log_item(raw_item: Any) -> Optional[Dict[str, Any]]:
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
        "tag": str(raw_item.get("tag") or "TWITTER").strip() or "TWITTER",
        "msg": str(raw_item.get("msg") or ""),
    }
    if marker:
        item["marker"] = marker
    return item


def _twitter_monitor_log_sort_key(item: Dict[str, Any]) -> tuple[str, int]:
    return (
        str(item.get("time_iso") or item.get("timeIso") or ""),
        int(item.get("seq") or 0),
    )


class TwitterMonitorLogManager:
    def __init__(self) -> None:
        self.twitter_log_lock = threading.RLock()
        self.twitter_log_items: Deque[Dict[str, Any]] = deque(maxlen=TWITTER_MONITOR_LOG_LIMIT)
        self.twitter_log_seq = 0
        self.twitter_log_record_enabled = TWITTER_MONITOR_LOG_RECORD_ENABLED_DEFAULT
        self.twitter_log_transport_enabled = TWITTER_MONITOR_LOG_TRANSPORT_ENABLED_DEFAULT
        self._log_storage = RotatingJsonLogs(TWITTER_MONITOR_LOG_PATH)
        self._load_twitter_logs_from_disk()

    def _load_twitter_logs_from_disk(self) -> None:
        ensure_twitter_monitor_dirs()
        def read_items():
            for line in self._log_storage.lines():
                try:
                    item = _normalize_twitter_log_item(json.loads(line))
                except (TypeError, ValueError):
                    continue
                if item:
                    yield item

        with self.twitter_log_lock:
            newest = nlargest(TWITTER_MONITOR_LOG_LIMIT, read_items(), key=_twitter_monitor_log_sort_key)
            self.twitter_log_items = deque(reversed(newest), maxlen=TWITTER_MONITOR_LOG_LIMIT)
            self.twitter_log_seq = max([int(item["seq"]) for item in self.twitter_log_items], default=0)

    def reload_twitter_logs_from_disk(self) -> None:
        self._load_twitter_logs_from_disk()

    def apply_twitter_log_settings(
        self,
        *,
        record_enabled: Optional[bool] = None,
        transport_enabled: Optional[bool] = None,
    ) -> Dict[str, Any]:
        with self.twitter_log_lock:
            next_record_enabled = self.twitter_log_record_enabled if record_enabled is None else bool(record_enabled)
            next_transport_enabled = (
                self.twitter_log_transport_enabled if transport_enabled is None else bool(transport_enabled)
            )
            if not next_record_enabled:
                next_transport_enabled = False
            if next_transport_enabled:
                next_record_enabled = True
            self.twitter_log_record_enabled = next_record_enabled
            self.twitter_log_transport_enabled = next_transport_enabled
            return self.build_twitter_log_settings_response()

    def build_twitter_log_settings_response(self) -> Dict[str, Any]:
        with self.twitter_log_lock:
            return {
                "record_enabled": bool(self.twitter_log_record_enabled),
                "transport_enabled": bool(self.twitter_log_transport_enabled),
                "max_seq": int(self.twitter_log_seq),
            }

    def add_twitter_log(self, tag: str, message: str, *, marker: str = "") -> Optional[Dict[str, Any]]:
        with self.twitter_log_lock:
            if not self.twitter_log_record_enabled:
                return None
            marker_text = str(marker or "").strip()
            self.twitter_log_seq += 1
            item = {
                "seq": self.twitter_log_seq,
                **_twitter_monitor_log_time_payload(),
                "tag": str(tag or "TWITTER").strip() or "TWITTER",
                "msg": render_log_text(message or ""),
            }
            if marker_text:
                item["marker"] = marker_text
            self.twitter_log_items.append(item)
            ensure_twitter_monitor_dirs()
            self._log_storage.append(json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n")
            return dict(item)

    def get_twitter_logs(self, after_seq: int = -1, *, transport_enabled: Optional[bool] = None) -> Dict[str, Any]:
        with self.twitter_log_lock:
            try:
                normalized_after_seq = int(after_seq)
            except (TypeError, ValueError):
                normalized_after_seq = -1
            should_transport = self.twitter_log_transport_enabled if transport_enabled is None else bool(transport_enabled)
            if not should_transport:
                return {"items": [], "max_seq": int(self.twitter_log_seq)}
            ordered_items = sorted(self.twitter_log_items, key=_twitter_monitor_log_sort_key)
            return {
                "items": [
                    dict(item)
                    for item in ordered_items
                    if int(item.get("seq") or 0) > normalized_after_seq
                ],
                "max_seq": int(self.twitter_log_seq),
            }

    def clear_twitter_logs(self) -> Dict[str, Any]:
        with self.twitter_log_lock:
            self.twitter_log_items.clear()
            self.twitter_log_seq = 0
            ensure_twitter_monitor_dirs()
            self._log_storage.clear()
            return self.get_twitter_logs(after_seq=-1, transport_enabled=True)

    def replace_twitter_logs_from_iterable(self, items: Iterable[Dict[str, Any]]) -> None:
        normalized_items = [item for item in (_normalize_twitter_log_item(raw_item) for raw_item in items) if item]
        ordered_items = sorted(normalized_items, key=_twitter_monitor_log_sort_key)
        with self.twitter_log_lock:
            self.twitter_log_items = deque(ordered_items[-TWITTER_MONITOR_LOG_LIMIT:], maxlen=TWITTER_MONITOR_LOG_LIMIT)
            self.twitter_log_seq = max([int(item["seq"]) for item in self.twitter_log_items], default=0)


twitter_monitor_log_manager = TwitterMonitorLogManager()


def twitter_monitor_log(tag: str, message: str) -> Optional[Dict[str, Any]]:
    return twitter_monitor_log_manager.add_twitter_log(tag, message)


def write_twitter_monitor_log_marker(marker_code: str) -> Optional[Dict[str, Any]]:
    marker_text = str(marker_code or "").strip()
    if not marker_text:
        return None
    return twitter_monitor_log_manager.add_twitter_log(
        TWITTER_MONITOR_LOG_TAG_MARKER,
        f"[MARKER] {marker_text}",
        marker=marker_text,
    )
