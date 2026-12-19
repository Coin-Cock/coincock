from datetime import datetime, timezone
from typing import Any, Dict, Optional, Set

from main_modules import module_history_processes, module_history_records
from plans.PlanTray import TRAY_PLAN_STATE_KEY, TRAY_STATE_PLACEHOLDER, export_plan_trays_to_plan_state


CFSWING_CANCELLED_STATUS = "CANCELLED"


def _safe_int(value: Any) -> Optional[int]:
    try:
        return int(value)
    except Exception:
        return None


def _child_slot_index(child_task: Dict[str, Any]) -> Optional[int]:
    params = child_task.get("params")
    if not isinstance(params, dict):
        return None
    return _safe_int(params.get("_si"))


def _normalize_cleanup_task_ids(value: Any) -> Set[str]:
    if isinstance(value, (list, tuple, set)):
        source = value
    else:
        source = []
    return {str(item or "").strip() for item in source if str(item or "").strip()}


def _release_child_tray_bindings(tasks_db: Dict[str, Dict[str, Any]], plan_id: str, child_task_id: str) -> int:
    parent_task = tasks_db.get(plan_id)
    plan_state = parent_task.get("plan_state") if isinstance(parent_task, dict) else None
    trays = plan_state.get(TRAY_PLAN_STATE_KEY) if isinstance(plan_state, dict) else None
    if not isinstance(trays, list):
        return 0

    released = 0
    now_iso = datetime.now(timezone.utc).isoformat()
    for tray in trays:
        if not isinstance(tray, dict):
            continue
        if str(tray.get("t") or "").strip() != child_task_id:
            continue
        tray["st"] = TRAY_STATE_PLACEHOLDER
        tray["t"] = None
        tray["x"] = None
        tray["u"] = now_iso
        released += 1
    return released


def cleanup_cfswing_cancelled_slot_child_records(
    *,
    plan_id: str,
    tasks_db: Dict[str, Dict[str, Any]],
    slot_index: Any,
    cancellation_events: Optional[Dict[str, Any]] = None,
    cleanup_task_ids: Optional[Any] = None,
) -> int:
    normalized_slot_index = _safe_int(slot_index)
    if normalized_slot_index is None or normalized_slot_index < 0:
        return 0
    allowed_child_ids = _normalize_cleanup_task_ids(cleanup_task_ids)
    if not allowed_child_ids:
        return 0

    child_ids = []
    for child_id in sorted(allowed_child_ids):
        child_task = tasks_db.get(child_id)
        if not isinstance(child_task, dict):
            continue
        if child_task.get("parent_id") != plan_id:
            continue
        if _child_slot_index(child_task) != normalized_slot_index:
            continue
        child_status = str(child_task.get("status") or "").strip().upper()
        if child_status != CFSWING_CANCELLED_STATUS:
            continue
        child_ids.append(str(child_id))

    if not child_ids:
        return 0

    module_history_processes.ensure_records_ready_before_delete(child_ids, tasks_db)

    deleted_count = 0
    for child_id in child_ids:
        child_task = tasks_db.get(child_id)
        if not isinstance(child_task, dict):
            continue
        child_status = str(child_task.get("status") or "").strip().upper()
        if child_task.get("parent_id") != plan_id or child_status != CFSWING_CANCELLED_STATUS:
            continue
        _release_child_tray_bindings(tasks_db, plan_id, child_id)
        if isinstance(cancellation_events, dict):
            cancellation_events.pop(child_id, None)
        tasks_db.pop(child_id, None)
        deleted_count += 1

    if deleted_count:
        export_plan_trays_to_plan_state(tasks_db, plan_id)
        module_history_records.persist_snapshot(tasks_db, force=True)

    return deleted_count
