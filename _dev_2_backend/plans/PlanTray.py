from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

TRAY_PLAN_STATE_KEY = "tr"

TRAY_STATE_PLACEHOLDER = "P"
TRAY_STATE_ACTIVE = "A"
TRAY_STATE_DEPRECATED = "D"
TRAY_FILLED_FLAG_KEY = "f"

TRAY_OP_UPSERT = "u"
TRAY_OP_DEPRECATE = "d"
TRAY_OP_RECYCLE = "r"

FILLED_TERMINAL_STATUSES = {"COMPLETED", "PARTIAL"}


class TrayFilledReuseError(ValueError):
    """Raised when a filled tray is being reused for another task."""

# Compact tray kinds (2 chars) to reduce payload size.
TRAY_KIND_CF01_ENTRY = "ce"
TRAY_KIND_CF01_TP = "ct"
TRAY_KIND_CF01_BE = "cb"
TRAY_KIND_CF01_EXIT = "cx"

TRAY_KIND_CF02_ENTRY = "2e"
TRAY_KIND_CF02_SL = "2s"
TRAY_KIND_CF02_TP = "2t"
TRAY_KIND_CF02_BE = "2b"
TRAY_KIND_CF02_EXIT = "2x"

TRAY_KIND_SCALED = "sd"
TRAY_KIND_CPM_ALERT = "ca"
TRAY_KIND_CPM_OPEN = "co"
TRAY_KIND_CPM_CLOSE = "cc"
TRAY_KIND_HANDOFF_BRACKET_HEAD = "hh"
TRAY_KIND_HANDOFF_BRACKET_RELAY_A = "ha"
TRAY_KIND_HANDOFF_BRACKET_RELAY_B = "hb"
TRAY_KIND_HANDOFF_CUSTOM_HEAD = "uh"
TRAY_KIND_HANDOFF_CUSTOM_RELAY_A = "ua"
TRAY_KIND_HANDOFF_CUSTOM_RELAY_B = "ub"
TRAY_KIND_GC = "gc"

HANDOFF_TYPE_BRACKET = "BRACKET"
HANDOFF_TYPE_CUSTOM = "CUSTOM"
CPM_MODE_OPEN = "OPEN"
CPM_MODE_CLOSE = "CLOSE"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_int(value: Any, default: Optional[int] = None) -> Optional[int]:
    try:
        return int(value)
    except Exception:
        return default


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def is_filled_terminal_status(status: Any) -> bool:
    return str(status or "").strip().upper() in FILLED_TERMINAL_STATUSES


def _is_tray_filled(tray: Optional[Dict[str, Any]]) -> bool:
    return bool(tray and tray.get(TRAY_FILLED_FLAG_KEY) is True)


def _mark_tray_filled_if_needed(tray: Optional[Dict[str, Any]], task_status: Any) -> None:
    if tray is not None and is_filled_terminal_status(task_status):
        tray[TRAY_FILLED_FLAG_KEY] = True


def _assert_tray_can_accept_task(tray: Optional[Dict[str, Any]], task_id: Optional[str] = None) -> None:
    if not _is_tray_filled(tray):
        return
    normalized_task_id = str(task_id or "").strip()
    current_task_id = str((tray or {}).get("t") or "").strip()
    if normalized_task_id and normalized_task_id == current_task_id:
        return
    raise TrayFilledReuseError("Tray already has filled history")


def normalize_handoff_type(value: Any, default: str = HANDOFF_TYPE_BRACKET) -> str:
    normalized = str(value or "").strip().upper()
    if normalized == HANDOFF_TYPE_BRACKET:
        return HANDOFF_TYPE_BRACKET
    if normalized == HANDOFF_TYPE_CUSTOM:
        return HANDOFF_TYPE_CUSTOM

    fallback = str(default or "").strip().upper()
    if fallback == HANDOFF_TYPE_CUSTOM:
        return HANDOFF_TYPE_CUSTOM
    return HANDOFF_TYPE_BRACKET


def normalize_cpm_mode(value: Any, default: str = CPM_MODE_CLOSE) -> str:
    normalized = str(value or "").strip().upper()
    if normalized == CPM_MODE_OPEN:
        return CPM_MODE_OPEN
    if normalized == CPM_MODE_CLOSE:
        return CPM_MODE_CLOSE

    fallback = str(default or "").strip().upper()
    if fallback == CPM_MODE_OPEN:
        return CPM_MODE_OPEN
    return CPM_MODE_CLOSE


def get_cpm_tray_kind(cpm_mode: Any) -> str:
    normalized_mode = normalize_cpm_mode(cpm_mode)
    if normalized_mode == CPM_MODE_OPEN:
        return TRAY_KIND_CPM_OPEN
    return TRAY_KIND_CPM_CLOSE


def _infer_handoff_type_from_tray_kind(tray_kind: Any) -> Optional[str]:
    normalized = str(tray_kind or "").strip().lower()
    if normalized in {
        TRAY_KIND_HANDOFF_BRACKET_HEAD,
        TRAY_KIND_HANDOFF_BRACKET_RELAY_A,
        TRAY_KIND_HANDOFF_BRACKET_RELAY_B,
    }:
        return HANDOFF_TYPE_BRACKET
    if normalized in {
        TRAY_KIND_HANDOFF_CUSTOM_HEAD,
        TRAY_KIND_HANDOFF_CUSTOM_RELAY_A,
        TRAY_KIND_HANDOFF_CUSTOM_RELAY_B,
    }:
        return HANDOFF_TYPE_CUSTOM
    return None


def get_handoff_tray_kind(slot_index: Optional[int], handoff_type: Any) -> str:
    slot_idx = _to_int(slot_index, 0) or 0
    normalized_type = normalize_handoff_type(handoff_type)

    if normalized_type == HANDOFF_TYPE_BRACKET:
        if slot_idx == 0:
            return TRAY_KIND_HANDOFF_BRACKET_HEAD
        if slot_idx == 1:
            return TRAY_KIND_HANDOFF_BRACKET_RELAY_A
        return TRAY_KIND_HANDOFF_BRACKET_RELAY_B

    if slot_idx == 0:
        return TRAY_KIND_HANDOFF_CUSTOM_HEAD
    if slot_idx == 1:
        return TRAY_KIND_HANDOFF_CUSTOM_RELAY_A
    return TRAY_KIND_HANDOFF_CUSTOM_RELAY_B


def infer_handoff_tray_kind(
    slot_index: Optional[int],
    params: Optional[Dict[str, Any]] = None,
    parent_plan_params: Optional[Dict[str, Any]] = None,
) -> str:
    params = params if isinstance(params, dict) else {}
    parent_plan_params = parent_plan_params if isinstance(parent_plan_params, dict) else {}

    tray_kind = str(params.get("_tk") or "")
    inferred_handoff_type = _infer_handoff_type_from_tray_kind(tray_kind)
    if inferred_handoff_type is None:
        inferred_handoff_type = _infer_handoff_type_from_tray_kind(parent_plan_params.get("_tk"))

    handoff_type = inferred_handoff_type or normalize_handoff_type(
        params.get("handoffType") or parent_plan_params.get("handoffType")
    )
    return get_handoff_tray_kind(slot_index, handoff_type)


def _get_plan_state(tasks_db: Dict[str, Dict[str, Any]], plan_id: str) -> Optional[Dict[str, Any]]:
    task = tasks_db.get(plan_id)
    if not task:
        return None

    plan_state = task.setdefault("plan_state", {})
    trays = plan_state.get(TRAY_PLAN_STATE_KEY)
    if not isinstance(trays, list):
        trays = []
        plan_state[TRAY_PLAN_STATE_KEY] = trays
    return plan_state


def _find_tray(trays: List[Dict[str, Any]], slot_index: int, slot_task_index: int, tray_kind: str) -> Optional[Dict[str, Any]]:
    for tray in trays:
        if (
            _to_int(tray.get("s"), -1) == slot_index
            and _to_int(tray.get("i"), -1) == slot_task_index
            and str(tray.get("k") or "") == tray_kind
        ):
            return tray
    return None


def _tray_sort_key(tray: Dict[str, Any]):
    return (
        _to_int(tray.get("s"), 999999),
        _to_int(tray.get("i"), 999999),
        str(tray.get("k") or ""),
    )


def _infer_cfswing01_tray_kind(strategy_name: str, params: Dict[str, Any]) -> str:
    explicit = str(params.get("_cf_special_slot") or "").lower()
    if explicit == "entry":
        return TRAY_KIND_CF01_ENTRY
    if explicit in {"tp", "take_profit"}:
        return TRAY_KIND_CF01_TP
    if explicit in {"be", "break_even"}:
        return TRAY_KIND_CF01_BE

    if strategy_name == "break_even":
        return TRAY_KIND_CF01_BE

    action = str(params.get("action") or "").upper()
    if _as_bool(params.get("is_entry_order")) or action == "OPEN":
        return TRAY_KIND_CF01_ENTRY

    if (
        strategy_name == "limit_in_exchange"
        and _as_bool(params.get("_is_automated"))
        and action == "CLOSE"
    ):
        return TRAY_KIND_CF01_TP

    return TRAY_KIND_CF01_EXIT


def _infer_cfswing02_tray_kind(strategy_name: str, params: Dict[str, Any]) -> str:
    explicit = str(params.get("_cf_special_slot") or "").lower()
    if explicit == "entry":
        return TRAY_KIND_CF02_ENTRY
    if explicit in {"sl", "stop_loss"}:
        return TRAY_KIND_CF02_SL
    if explicit in {"tp", "take_profit"}:
        return TRAY_KIND_CF02_TP
    if explicit in {"be", "break_even"}:
        return TRAY_KIND_CF02_BE

    if strategy_name == "break_even":
        return TRAY_KIND_CF02_BE

    if (
        strategy_name == "cond"
        and _as_bool(params.get("_is_automated"))
        and str(params.get("triggerPriceRef") or "").upper() == "MARK"
    ):
        return TRAY_KIND_CF02_SL

    action = str(params.get("action") or "").upper()
    if _as_bool(params.get("is_entry_order")) or action == "OPEN":
        return TRAY_KIND_CF02_ENTRY

    if (
        strategy_name in {"limit_in_exchange", "cond"}
        and _as_bool(params.get("_is_automated"))
        and action == "CLOSE"
    ):
        return TRAY_KIND_CF02_TP

    return TRAY_KIND_CF02_EXIT


def infer_tray_kind(
    parent_plan_type: str,
    slot_index: Optional[int],
    params: Dict[str, Any],
    parent_plan_params: Optional[Dict[str, Any]] = None,
) -> str:
    strategy_name = str(params.get("strategy_name") or "").lower()
    slot_idx = _to_int(slot_index, 0) or 0

    if parent_plan_type == "plan_both_Scaled":
        return TRAY_KIND_SCALED

    if parent_plan_type == "plan_both_CPM":
        if strategy_name == "alert" or slot_idx == 0:
            return TRAY_KIND_CPM_ALERT
        return get_cpm_tray_kind(params.get("cpmMode") or parent_plan_params.get("cpmMode"))

    if parent_plan_type == "plan_both_handoff":
        return infer_handoff_tray_kind(slot_idx, params, parent_plan_params=parent_plan_params)

    if parent_plan_type == "plan_both_gc":
        return TRAY_KIND_GC

    if parent_plan_type == "plan_both_CFswing01":
        return _infer_cfswing01_tray_kind(strategy_name, params)

    if parent_plan_type == "plan_both_CFswing02":
        return _infer_cfswing02_tray_kind(strategy_name, params)

    return ""


def normalize_child_tray_params(
    parent_plan_type: str,
    params: Dict[str, Any],
    default_slot_index: Optional[int] = None,
    parent_plan_params: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if not isinstance(params, dict):
        return {}

    slot_index = _to_int(
        params.get("_si", default_slot_index),
        None,
    )
    if slot_index is not None:
        params["_si"] = slot_index

    task_index = _to_int(params.get("_ti"), None)

    tray_kind = str(params.get("_tk") or "")
    if not tray_kind:
        tray_kind = infer_tray_kind(
            parent_plan_type,
            slot_index,
            params,
            parent_plan_params=parent_plan_params,
        )
    if tray_kind:
        params["_tk"] = tray_kind

    if task_index is None and slot_index is not None:
        task_index = 0

    if task_index is not None:
        params["_ti"] = task_index

    return params


def ensure_tray(
    tasks_db: Dict[str, Dict[str, Any]],
    plan_id: str,
    slot_index: int,
    slot_task_index: int,
    tray_kind: str,
    *,
    tray_lookup: Optional[Dict[tuple, Dict[str, Any]]] = None,
) -> Optional[Dict[str, Any]]:
    plan_state = _get_plan_state(tasks_db, plan_id)
    if not plan_state:
        return None

    trays = plan_state[TRAY_PLAN_STATE_KEY]
    slot_idx = _to_int(slot_index, -1)
    task_idx = _to_int(slot_task_index, -1)
    kind = str(tray_kind or "")
    if slot_idx < 0 or task_idx < 0 or not kind:
        return None

    key = (slot_idx, task_idx, kind)
    tray = (
        _find_tray(trays, slot_idx, task_idx, kind)
        if tray_lookup is None else tray_lookup.get(key)
    )
    if tray:
        return tray

    tray = {
        "s": slot_idx,
        "i": task_idx,
        "k": kind,
        "st": TRAY_STATE_PLACEHOLDER,
        "t": None,
        "x": None,
        "u": _now_iso(),
    }
    trays.append(tray)
    if tray_lookup is not None:
        tray_lookup[key] = tray
    return tray


def assert_tray_can_accept_task_by_meta(
    tasks_db: Dict[str, Dict[str, Any]],
    plan_id: str,
    slot_index: int,
    slot_task_index: int,
    tray_kind: str,
    task_id: Optional[str] = None,
) -> None:
    plan_state = _get_plan_state(tasks_db, plan_id)
    if not plan_state:
        return
    tray = _find_tray(
        plan_state[TRAY_PLAN_STATE_KEY],
        _to_int(slot_index, -1),
        _to_int(slot_task_index, -1),
        str(tray_kind or ""),
    )
    _assert_tray_can_accept_task(tray, task_id=task_id)


def upsert_tray(
    tasks_db: Dict[str, Dict[str, Any]],
    plan_id: str,
    slot_index: int,
    slot_task_index: int,
    tray_kind: str,
    tray_state: Optional[str] = None,
    task_id: Optional[str] = None,
    task_status: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    tray = ensure_tray(tasks_db, plan_id, slot_index, slot_task_index, tray_kind)
    if not tray:
        return None
    if task_id is not None:
        _assert_tray_can_accept_task(tray, task_id=task_id)

    if tray_state in {TRAY_STATE_PLACEHOLDER, TRAY_STATE_ACTIVE, TRAY_STATE_DEPRECATED}:
        tray["st"] = tray_state

    if task_id is not None:
        tray["t"] = task_id
        tray["st"] = TRAY_STATE_ACTIVE
    elif tray.get("st") in {TRAY_STATE_PLACEHOLDER, TRAY_STATE_DEPRECATED}:
        tray["t"] = None

    if task_status is not None:
        tray["x"] = task_status
        _mark_tray_filled_if_needed(tray, task_status)
    elif tray.get("st") in {TRAY_STATE_PLACEHOLDER, TRAY_STATE_DEPRECATED}:
        tray["x"] = None

    tray["u"] = _now_iso()
    return tray


def deprecate_tray(
    tasks_db: Dict[str, Dict[str, Any]],
    plan_id: str,
    slot_index: int,
    slot_task_index: int,
    tray_kind: str,
) -> Optional[Dict[str, Any]]:
    tray = ensure_tray(tasks_db, plan_id, slot_index, slot_task_index, tray_kind)
    if not tray:
        return None
    _assert_tray_can_accept_task(tray)

    tray["st"] = TRAY_STATE_DEPRECATED
    tray["t"] = None
    tray["x"] = None
    tray["u"] = _now_iso()
    return tray


def recycle_tray(
    tasks_db: Dict[str, Dict[str, Any]],
    plan_id: str,
    slot_index: int,
    slot_task_index: int,
    tray_kind: str,
) -> Optional[Dict[str, Any]]:
    tray = ensure_tray(tasks_db, plan_id, slot_index, slot_task_index, tray_kind)
    if not tray:
        return None
    _assert_tray_can_accept_task(tray)

    tray["st"] = TRAY_STATE_PLACEHOLDER
    tray["t"] = None
    tray["x"] = None
    tray["u"] = _now_iso()
    return tray


def bind_task(
    tasks_db: Dict[str, Dict[str, Any]],
    plan_id: str,
    slot_index: int,
    slot_task_index: int,
    tray_kind: str,
    task_id: str,
    task_status: str = "PENDING",
) -> Optional[Dict[str, Any]]:
    tray = ensure_tray(tasks_db, plan_id, slot_index, slot_task_index, tray_kind)
    if not tray:
        return None
    _assert_tray_can_accept_task(tray, task_id=task_id)

    tray["st"] = TRAY_STATE_ACTIVE
    tray["t"] = task_id
    tray["x"] = task_status
    _mark_tray_filled_if_needed(tray, task_status)
    tray["u"] = _now_iso()
    return tray


def update_task_status(tasks_db: Dict[str, Dict[str, Any]], task_id: str, task_status: str) -> bool:
    task = tasks_db.get(task_id)
    if not task:
        return False

    parent_id = task.get("parent_id")
    if not parent_id:
        return False

    plan_state = _get_plan_state(tasks_db, parent_id)
    if not plan_state:
        return False

    trays = plan_state[TRAY_PLAN_STATE_KEY]
    updated = False
    for tray in trays:
        if tray.get("t") == task_id:
            tray["x"] = task_status
            _mark_tray_filled_if_needed(tray, task_status)
            tray["u"] = _now_iso()
            updated = True
    return updated


def list_plan_trays(tasks_db: Dict[str, Dict[str, Any]], plan_id: str) -> List[Dict[str, Any]]:
    plan_state = _get_plan_state(tasks_db, plan_id)
    if not plan_state:
        return []
    trays = plan_state.get(TRAY_PLAN_STATE_KEY, [])
    if not isinstance(trays, list):
        return []
    return sorted(trays, key=_tray_sort_key)


def mark_filled_trays_from_tasks(tasks_db: Dict[str, Dict[str, Any]], plan_id: str) -> int:
    return _mark_filled_trays_from_children(tasks_db, plan_id, list(tasks_db.items()))


def _mark_filled_trays_from_children(tasks_db, plan_id, child_items) -> int:
    marked = 0
    tray_lookup = None
    parent_plan_type = str(tasks_db.get(plan_id, {}).get("strategy_name") or "")
    parent_plan_params = tasks_db.get(plan_id, {}).get("params", {}) or {}
    for child_id, child_task in child_items:
        if not isinstance(child_task, dict):
            continue
        if str(child_task.get("parent_id") or "").strip() != str(plan_id or "").strip():
            continue
        if not is_filled_terminal_status(child_task.get("status")):
            continue

        params = child_task.get("params")
        if not isinstance(params, dict):
            params = {}
            child_task["params"] = params
        normalize_child_tray_params(
            parent_plan_type,
            params,
            default_slot_index=params.get("_si"),
            parent_plan_params=parent_plan_params,
        )
        slot_index = _to_int(params.get("_si"), None)
        task_index = _to_int(params.get("_ti"), None)
        tray_kind = str(params.get("_tk") or "")
        if slot_index is None or task_index is None or not tray_kind:
            continue
        if tray_lookup is None:
            plan_state = _get_plan_state(tasks_db, plan_id)
            if not plan_state:
                continue
            tray_lookup = {}
            for existing in plan_state[TRAY_PLAN_STATE_KEY]:
                key = (_to_int(existing.get("s"), -1), _to_int(existing.get("i"), -1), str(existing.get("k") or ""))
                # 同位置存在重复记录时，保持原先从前往后找到的第一条。
                tray_lookup.setdefault(key, existing)
        tray = ensure_tray(tasks_db, plan_id, slot_index, task_index, tray_kind, tray_lookup=tray_lookup)
        if tray and not _is_tray_filled(tray):
            tray[TRAY_FILLED_FLAG_KEY] = True
            tray["u"] = _now_iso()
            marked += 1
        if tray:
            current_task_id = str(tray.get("t") or "").strip()
            if not current_task_id or current_task_id == str(child_id or "").strip():
                tray["st"] = TRAY_STATE_ACTIVE
                tray["t"] = child_id
                tray["x"] = child_task.get("status")
    return marked


def export_plan_trays_to_plan_state(
    tasks_db: Dict[str, Dict[str, Any]], plan_id: str, *, finalize: bool = False,
    child_items=None,
) -> List[Dict[str, Any]]:
    task = tasks_db.get(plan_id)
    if (
        task
        and not finalize
        and str(task.get("status") or "").upper() in {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED"}
        and task.get("end_time")
    ):
        return task["plan_state"][TRAY_PLAN_STATE_KEY]
    plan_state = _get_plan_state(tasks_db, plan_id)
    if not plan_state:
        return []
    if finalize:
        for tray in plan_state[TRAY_PLAN_STATE_KEY]:
            child = tasks_db.get(tray.get("t"))
            if child and child.get("parent_id") == plan_id:
                tray["x"] = child["status"]
                _mark_tray_filled_if_needed(tray, child["status"])
    if child_items is None:
        mark_filled_trays_from_tasks(tasks_db, plan_id)
    else:
        _mark_filled_trays_from_children(tasks_db, plan_id, child_items)
    sorted_trays = list_plan_trays(tasks_db, plan_id)
    plan_state[TRAY_PLAN_STATE_KEY] = sorted_trays
    return sorted_trays


def apply_tray_updates(
    tasks_db: Dict[str, Dict[str, Any]],
    plan_id: str,
    updates: List[Dict[str, Any]],
) -> int:
    if not isinstance(updates, list):
        return 0

    applied = 0
    parent_plan_type = str(tasks_db.get(plan_id, {}).get("strategy_name") or "")
    parent_plan_params = tasks_db.get(plan_id, {}).get("params", {}) or {}
    mark_filled_trays_from_tasks(tasks_db, plan_id)

    for raw in updates:
        if not isinstance(raw, dict):
            continue

        op = str(raw.get("o") or TRAY_OP_UPSERT).lower()
        slot_index = _to_int(raw.get("s"), None)
        task_index = _to_int(raw.get("i"), None)
        tray_kind = str(raw.get("k") or "")

        if not tray_kind:
            tray_kind = infer_tray_kind(
                parent_plan_type,
                slot_index,
                raw,
                parent_plan_params=parent_plan_params,
            )

        if slot_index is None or task_index is None or not tray_kind:
            continue

        if op == TRAY_OP_DEPRECATE:
            if deprecate_tray(tasks_db, plan_id, slot_index, task_index, tray_kind):
                applied += 1
            continue

        if op == TRAY_OP_RECYCLE:
            if recycle_tray(tasks_db, plan_id, slot_index, task_index, tray_kind):
                applied += 1
            continue

        tray_state = str(raw.get("st") or "")
        task_id = raw.get("t")
        task_status = raw.get("x")

        if not tray_state:
            tray_state = TRAY_STATE_ACTIVE if task_id else TRAY_STATE_PLACEHOLDER

        if upsert_tray(
            tasks_db,
            plan_id,
            slot_index,
            task_index,
            tray_kind,
            tray_state=tray_state,
            task_id=task_id,
            task_status=task_status,
        ):
            applied += 1

    export_plan_trays_to_plan_state(tasks_db, plan_id)
    return applied
