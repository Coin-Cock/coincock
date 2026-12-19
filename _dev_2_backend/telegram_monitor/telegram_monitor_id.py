"""ID helpers for Telegram monitor accounts and tasks."""

from __future__ import annotations

import re
import secrets
from typing import Iterable, Set


TELEGRAM_MONITOR_ID_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyz"
TELEGRAM_MONITOR_TASK_ID_SUFFIX = "m"
TELEGRAM_MONITOR_TASK_ID_BODY_LENGTH = 4
TELEGRAM_MONITOR_TASK_ID_PATTERN = re.compile(r"^[0-9a-z]{4}m$")
TELEGRAM_ACCOUNT_ID_PATTERN = re.compile(r"^tgacct_[0-9a-z]{8}$")


def normalize_telegram_monitor_id(raw_value: object) -> str:
    return str(raw_value or "").strip().lower()


def is_telegram_monitor_task_id(raw_value: object) -> bool:
    return bool(TELEGRAM_MONITOR_TASK_ID_PATTERN.fullmatch(normalize_telegram_monitor_id(raw_value)))


def _normalize_telegram_occupied_ids(occupied_ids: Iterable[object] | None) -> Set[str]:
    return {
        normalize_telegram_monitor_id(item)
        for item in occupied_ids or []
        if normalize_telegram_monitor_id(item)
    }


def generate_telegram_account_id(occupied_ids: Iterable[object] | None = None) -> str:
    occupied = _normalize_telegram_occupied_ids(occupied_ids)
    for _ in range(4096):
        body = "".join(secrets.choice(TELEGRAM_MONITOR_ID_ALPHABET) for _ in range(8))
        candidate = f"tgacct_{body}"
        if candidate not in occupied:
            return candidate
    raise RuntimeError("telegram_account_id_generation_failed")
