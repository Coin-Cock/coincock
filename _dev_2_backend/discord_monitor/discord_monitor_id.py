"""Identifiers for the Discord monitor service."""

from __future__ import annotations

import secrets
from typing import Iterable, Set


def normalize_discord_monitor_id(raw_value: object) -> str:
    return "".join(
        character
        for character in str(raw_value or "").strip().lower()
        if character.isalnum() or character in {"_", "-"}
    )


def is_discord_monitor_task_id(raw_value: object) -> bool:
    return normalize_discord_monitor_id(raw_value).startswith("discord_task_")


def _normalize_occupied_ids(occupied_ids: Iterable[object] | None) -> Set[str]:
    return {
        normalized
        for value in (occupied_ids or [])
        if (normalized := normalize_discord_monitor_id(value))
    }


def _generate_id(prefix: str, occupied_ids: Iterable[object] | None = None) -> str:
    occupied = _normalize_occupied_ids(occupied_ids)
    for _ in range(200):
        candidate = f"{prefix}_{secrets.token_hex(5)}"
        if candidate not in occupied:
            return candidate
    raise RuntimeError("discord_monitor_id_generation_failed")


def generate_discord_account_id(occupied_ids: Iterable[object] | None = None) -> str:
    return _generate_id("discord_account", occupied_ids)
