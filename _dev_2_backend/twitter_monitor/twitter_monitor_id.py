"""ID helpers for Twitter monitor accounts, cards and tasks."""

from __future__ import annotations

import re
import secrets
from typing import Iterable, Set


TWITTER_MONITOR_ID_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyz"
TWITTER_MONITOR_TASK_ID_SUFFIX = "x"
TWITTER_MONITOR_TASK_ID_BODY_LENGTH = 4
TWITTER_MONITOR_TASK_ID_PATTERN = re.compile(r"^[0-9a-z]{4}x$")
TWITTER_ACCOUNT_ID_PATTERN = re.compile(r"^tw[0-9a-z]{6}$")
TWITTER_CARD_ID_PATTERN = re.compile(r"^twittercard_[0-9a-z]{10}$")


def normalize_twitter_monitor_id(raw_value: object) -> str:
    return str(raw_value or "").strip().lower()


def is_twitter_monitor_task_id(raw_value: object) -> bool:
    return bool(TWITTER_MONITOR_TASK_ID_PATTERN.fullmatch(normalize_twitter_monitor_id(raw_value)))


def _normalize_twitter_occupied_ids(occupied_ids: Iterable[object] | None) -> Set[str]:
    return {
        normalize_twitter_monitor_id(item)
        for item in occupied_ids or []
        if normalize_twitter_monitor_id(item)
    }


def generate_twitter_account_id(occupied_ids: Iterable[object] | None = None) -> str:
    occupied = _normalize_twitter_occupied_ids(occupied_ids)
    for _ in range(4096):
        body = "".join(secrets.choice(TWITTER_MONITOR_ID_ALPHABET) for _ in range(6))
        candidate = f"tw{body}"
        if candidate not in occupied:
            return candidate
    raise RuntimeError("twitter_account_id_generation_failed")
