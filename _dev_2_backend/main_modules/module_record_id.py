"""Runtime record ID rules, draft preallocation and generation."""

from __future__ import annotations

import re
import threading
from typing import Dict, Iterable, List, Optional, Set, Tuple

from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules.module_id_pool import IdPool

RECORD_ID_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyz"
RECORD_ID_BODY_LENGTH = 4
TASK_ID_SUFFIX = "t"
PLAN_ID_SUFFIX = "p"
PREDICTION_MARKET_ID_SUFFIX = TASK_ID_SUFFIX

FORMAL_RECORD_ID_PATTERN = re.compile(r"^[0-9a-z]{4}[pt]$")

_RESERVED_RECORD_ID_BY_LOCAL_KEY: Dict[str, str] = {}
_RESERVED_LOCAL_KEY_BY_RECORD_ID: Dict[str, str] = {}
_RECORD_ID_POOLS: Dict[str, IdPool] = {}
_RESERVATION_LOCK = threading.RLock()

PLAN_SCOPE_PREFIX_MAP = {
    "plan_both_Scaled": "SCALED",
    "plan_both_CPM": "CPM",
    "plan_both_CFswing01": "CFSWING01",
    "plan_both_CFswing02": "CFSWING02",
    "plan_both_handoff": "HANDOFF",
    "plan_both_gc": "GC",
    "plan_both_grid01": "GRID01",
    "plan_both_grid02": "GRID02",
}
TASK_SCOPE_PREFIX_MAP = {
    "limit_in_exchange": "LIMIT",
    "ladder": "LADDER",
}


def normalize_record_id(value: object) -> str:
    return str(value or "").strip().lower()


def is_formal_record_id(value: object, *, suffix: Optional[str] = None) -> bool:
    normalized = normalize_record_id(value)
    if not FORMAL_RECORD_ID_PATTERN.fullmatch(normalized):
        return False
    if suffix:
        return normalized.endswith(str(suffix or "").strip().lower())
    return True


def resolve_runtime_record_suffix(strategy_name: object) -> str:
    strategy_text = str(strategy_name or "").strip()
    if strategy_text.startswith("plan_"):
        return PLAN_ID_SUFFIX
    return TASK_ID_SUFFIX


def _normalize_occupied_ids(occupied_ids: Optional[Iterable[object]]) -> Set[str]:
    result: Set[str] = set()
    for item in occupied_ids or []:
        normalized = normalize_record_id(item)
        if normalized:
            result.add(normalized)
    return result


def list_reserved_record_ids() -> Set[str]:
    with _RESERVATION_LOCK:
        return set(_RESERVED_LOCAL_KEY_BY_RECORD_ID.keys())


def initialize_record_id_pools(occupied_ids: Iterable[object]) -> None:
    occupied = _normalize_occupied_ids(occupied_ids) | list_reserved_record_ids()
    for suffix in (TASK_ID_SUFFIX, PLAN_ID_SUFFIX):
        if suffix in _RECORD_ID_POOLS:
            _RECORD_ID_POOLS[suffix].seed(occupied)
        else:
            _RECORD_ID_POOLS[suffix] = IdPool("record_" + suffix, suffix=suffix, occupied=occupied)


def take_record_id(suffix: str) -> str:
    normalized_suffix = str(suffix or "").strip().lower()
    if normalized_suffix not in {
        TASK_ID_SUFFIX,
        PLAN_ID_SUFFIX,
        PREDICTION_MARKET_ID_SUFFIX,
    }:
        raise ValueError(fi18n("ui.backend.text.record_id_suffix_unsupported", {"p0": suffix}))

    return _RECORD_ID_POOLS[normalized_suffix].take()


def build_record_scope_tag(record_id: object, strategy_name: object) -> str:
    normalized_record_id = str(record_id or "").strip()
    name = str(strategy_name or "").strip()
    if name.startswith("plan_"):
        prefix = PLAN_SCOPE_PREFIX_MAP.get(
            name,
            name.replace("plan_both_", "").replace("plan_", "").upper() or "PLAN",
        )
        return f"{prefix}-{normalized_record_id or '0000'}"
    prefix = TASK_SCOPE_PREFIX_MAP.get(name, name.upper() if name else "TASK")
    return f"{prefix}-{normalized_record_id or '0000'}"


def reserve_draft_record_id(
    local_key: object,
    *,
    suffix: Optional[str] = None,
    strategy_name: Optional[object] = None,
) -> Tuple[str, bool]:
    normalized_local_key = normalize_record_id(local_key)
    if not normalized_local_key:
        raise ValueError(fi18n("ui.backend.text.record_id_local_key_required"))

    expected_suffix = str(suffix or "").strip().lower() or resolve_runtime_record_suffix(strategy_name)
    with _RESERVATION_LOCK:
        reserved_record_id = _RESERVED_RECORD_ID_BY_LOCAL_KEY.get(normalized_local_key)
        if reserved_record_id:
            return reserved_record_id, False

        reserved_record_id = take_record_id(expected_suffix)
        _RESERVED_RECORD_ID_BY_LOCAL_KEY[normalized_local_key] = reserved_record_id
        _RESERVED_LOCAL_KEY_BY_RECORD_ID[reserved_record_id] = normalized_local_key
        return reserved_record_id, True


def release_reserved_record_id(
    *,
    local_key: Optional[object] = None,
    record_id: Optional[object] = None,
) -> str:
    normalized_record_id = normalize_record_id(record_id)
    if normalized_record_id:
        linked_local_key = _RESERVED_LOCAL_KEY_BY_RECORD_ID.pop(normalized_record_id, None)
        if linked_local_key:
            _RESERVED_RECORD_ID_BY_LOCAL_KEY.pop(linked_local_key, None)
            return normalized_record_id

    normalized_local_key = normalize_record_id(local_key)
    if normalized_local_key:
        linked_record_id = _RESERVED_RECORD_ID_BY_LOCAL_KEY.pop(normalized_local_key, None)
        if linked_record_id:
            _RESERVED_LOCAL_KEY_BY_RECORD_ID.pop(linked_record_id, None)
            return linked_record_id

    return ""


def cleanup_orphan_reserved_record_ids(
    occupied_ids: Optional[Iterable[object]] = None,
) -> List[Dict[str, str]]:
    occupied = _normalize_occupied_ids(occupied_ids)
    released_items: List[Dict[str, str]] = []

    for record_id in sorted(list(_RESERVED_LOCAL_KEY_BY_RECORD_ID.keys())):
        if record_id in occupied:
            continue
        local_key = _RESERVED_LOCAL_KEY_BY_RECORD_ID.get(record_id, "")
        released_record_id = release_reserved_record_id(record_id=record_id)
        if not released_record_id:
            continue
        released_items.append(
            {
                "record_id": released_record_id,
                "local_key": str(local_key or "").strip(),
            }
        )

    return released_items


def return_reserved_record_id(local_key: object) -> str:
    """Release an uncommitted reservation and return its ID to the pool."""
    with _RESERVATION_LOCK:
        record_id = release_reserved_record_id(local_key=local_key)
        if record_id:
            _RECORD_ID_POOLS[record_id[-1]].release(record_id)
        return record_id


def consume_requested_record_id(
    requested_id: object,
    *,
    suffix: str,
    occupied_ids: Optional[Iterable[object]] = None,
) -> str:
    normalized_suffix = str(suffix or "").strip().lower()
    normalized_requested_id = normalize_record_id(requested_id)
    if not normalized_requested_id:
        return take_record_id(normalized_suffix)

    if not is_formal_record_id(normalized_requested_id, suffix=normalized_suffix):
        raise ValueError(fi18n("ui.backend.text.record_id_requested_invalid", {"p0": requested_id}))

    if normalized_requested_id in (occupied_ids or ()):
        raise ValueError(fi18n("ui.backend.text.record_id_requested_exists", {"p0": requested_id}))

    with _RESERVATION_LOCK:
        local_key = _RESERVED_LOCAL_KEY_BY_RECORD_ID.pop(normalized_requested_id, None)
        if local_key:
            _RESERVED_RECORD_ID_BY_LOCAL_KEY.pop(local_key, None)
        elif not _RECORD_ID_POOLS[normalized_suffix].claim(normalized_requested_id):
            raise ValueError(fi18n("ui.backend.text.record_id_requested_exists", {"p0": requested_id}))

    return normalized_requested_id
