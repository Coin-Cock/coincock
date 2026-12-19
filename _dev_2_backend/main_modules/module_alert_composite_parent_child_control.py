"""ALERT composite-formula parent and child controls."""

import json
import re
from typing import Any, Dict, Optional
from fastapi import HTTPException

from main_app.frontend_i18n import frontend_i18n as fi18n

ALERT_COMPOSITE_SUPPORTED_MODES = {"COMPOSITE_ARITHMETIC", "COMPOSITE_LOGIC"}
ALERT_COMPOSITE_ACTIVE_PARENT_STATUSES = {
    "RUNNING",
    "WAITING",
    "PENDING",
    "PAUSED",
    "WAITING_DISPATCH",
}
ALERT_COMPOSITE_TERMINAL_TASK_STATUSES = {"COMPLETED", "CANCELLED", "FAILED", "PARTIAL"}
ALERT_COMPOSITE_CHILD_PAUSE_SOURCE_STATUSES = {"RUNNING", "WAITING", "PENDING", "WAITING_DISPATCH"}
ALERT_COMPOSITE_CHILD_RESUME_SOURCE_STATUSES = {"PAUSED"}

ALERT_COMPOSITE_ACTIVE_TASKS: Dict[str, Dict[str, Any]] = {}


def alert_composite_set_active_tasks_store(active_tasks: Dict[str, Dict[str, Any]]) -> None:
    global ALERT_COMPOSITE_ACTIVE_TASKS
    ALERT_COMPOSITE_ACTIVE_TASKS = active_tasks if isinstance(active_tasks, dict) else {}


def _alert_composite_normalize_task_id(value: Any) -> str:
    return str(value or "").strip().lower()


def _alert_composite_get_task_params(task: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(task, dict):
        return {}
    params = task.get("params")
    return params if isinstance(params, dict) else {}


def _alert_composite_is_alert_task(task: Optional[Dict[str, Any]]) -> bool:
    return isinstance(task, dict) and str(task.get("strategy_name") or "").strip() == "alert"


def _alert_composite_get_alert_mode(task: Optional[Dict[str, Any]]) -> str:
    params = _alert_composite_get_task_params(task)
    return str(
        (task or {}).get("alertMode")
        or (task or {}).get("alert_mode")
        or (task or {}).get("pmAlertMode")
        or (task or {}).get("pm_alert_mode")
        or params.get("alertMode")
        or params.get("alert_mode")
        or params.get("pmAlertMode")
        or params.get("pm_alert_mode")
        or "SINGLE"
    ).strip().upper()


def alert_composite_get_direct_child_task_ids(task: Optional[Dict[str, Any]]) -> list[str]:
    params = _alert_composite_get_task_params(task)
    if _alert_composite_get_alert_mode(task) not in ALERT_COMPOSITE_SUPPORTED_MODES:
        return []

    raw_tokens = params.get("compositeFormulaTokens") or params.get("composite_formula_tokens") or []
    parsed_tokens = raw_tokens
    if isinstance(raw_tokens, str):
        try:
            parsed_tokens = json.loads(raw_tokens.strip() or "[]")
        except Exception:
            parsed_tokens = []

    child_task_ids: list[str] = []
    seen_child_task_ids: set[str] = set()

    if isinstance(parsed_tokens, list):
        for token in parsed_tokens:
            token_type = str((token or {}).get("type") or "").strip().upper()
            if token_type != "REF":
                continue
            child_task_id = _alert_composite_normalize_task_id(
                (token or {}).get("taskId") or (token or {}).get("task_id")
            )
            if not child_task_id or child_task_id in seen_child_task_ids:
                continue
            seen_child_task_ids.add(child_task_id)
            child_task_ids.append(child_task_id)
        if child_task_ids:
            return child_task_ids

    raw_display_formula = (
        params.get("compositeFormulaDisplay")
        or params.get("composite_formula_display")
        or params.get("symbol")
        or ""
    )
    for matched_short_id in re.findall(
        r"\[([0-9a-z]{5})\]",
        str(raw_display_formula or ""),
        flags=re.IGNORECASE,
    ):
        child_task_id = _alert_composite_normalize_task_id(matched_short_id)
        if not child_task_id or child_task_id in seen_child_task_ids:
            continue
        seen_child_task_ids.add(child_task_id)
        child_task_ids.append(child_task_id)
    return child_task_ids


def alert_composite_find_active_direct_parent_for_child(
    child_task_id: str,
) -> tuple[str, Optional[Dict[str, Any]]]:
    normalized_child_task_id = _alert_composite_normalize_task_id(child_task_id)
    if not normalized_child_task_id:
        return "", None

    for parent_task_id, parent_task in ALERT_COMPOSITE_ACTIVE_TASKS.items():
        normalized_parent_task_id = _alert_composite_normalize_task_id(parent_task_id)
        if not normalized_parent_task_id or normalized_parent_task_id == normalized_child_task_id:
            continue
        if not _alert_composite_is_alert_task(parent_task):
            continue
        parent_status = str(parent_task.get("status") or "").strip().upper()
        if parent_status not in ALERT_COMPOSITE_ACTIVE_PARENT_STATUSES:
            continue
        if normalized_child_task_id in alert_composite_get_direct_child_task_ids(parent_task):
            return normalized_parent_task_id, parent_task

    return "", None


def _alert_composite_build_child_lock_detail(parent_task_id: str) -> str:
    display_task_id = _alert_composite_normalize_task_id(parent_task_id) or "-----"
    return fi18n("ui.backend.text.alert_composite_child_locked_detail", {"p0": display_task_id})


def alert_composite_get_child_control_lock_info(child_task_id: str) -> Dict[str, Any]:
    parent_task_id, parent_task = alert_composite_find_active_direct_parent_for_child(child_task_id)
    if not parent_task_id or not isinstance(parent_task, dict):
        return {"locked": False, "parent_task_id": "", "detail": ""}
    return {
        "locked": True,
        "parent_task_id": parent_task_id,
        "detail": _alert_composite_build_child_lock_detail(parent_task_id),
    }


def alert_composite_assert_manual_control_allowed(child_task_id: str) -> None:
    lock_info = alert_composite_get_child_control_lock_info(child_task_id)
    if lock_info.get("locked"):
        raise HTTPException(
            status_code=400,
            detail=lock_info.get("detail") or fi18n("ui.backend.text.alert_composite_child_locked"),
        )


def alert_composite_sync_direct_child_statuses_from_parent(
    parent_task_id: str,
    target_status: str,
    *,
    alert_composite_force_all_non_terminal_children: bool = False,
    _alert_composite_visited_parent_ids: Optional[set[str]] = None,
) -> int:
    normalized_parent_task_id = _alert_composite_normalize_task_id(parent_task_id)
    parent_task = ALERT_COMPOSITE_ACTIVE_TASKS.get(normalized_parent_task_id)
    if not normalized_parent_task_id or not isinstance(parent_task, dict):
        return 0
    if not _alert_composite_is_alert_task(parent_task):
        return 0
    if _alert_composite_get_alert_mode(parent_task) not in ALERT_COMPOSITE_SUPPORTED_MODES:
        return 0

    visited_parent_ids = (
        _alert_composite_visited_parent_ids if isinstance(_alert_composite_visited_parent_ids, set) else set()
    )
    if normalized_parent_task_id in visited_parent_ids:
        return 0
    visited_parent_ids.add(normalized_parent_task_id)

    normalized_target_status = str(target_status or "").strip().upper()
    changed_child_count = 0

    for child_task_id in alert_composite_get_direct_child_task_ids(parent_task):
        child_task = ALERT_COMPOSITE_ACTIVE_TASKS.get(child_task_id)
        if not _alert_composite_is_alert_task(child_task):
            continue

        child_status = str(child_task.get("status") or "").strip().upper()
        if child_status in ALERT_COMPOSITE_TERMINAL_TASK_STATUSES:
            continue

        should_change_status = False
        if normalized_target_status == "PAUSED":
            should_change_status = child_status in ALERT_COMPOSITE_CHILD_PAUSE_SOURCE_STATUSES
        elif normalized_target_status == "RUNNING":
            should_change_status = (
                child_status not in ALERT_COMPOSITE_TERMINAL_TASK_STATUSES
                if alert_composite_force_all_non_terminal_children
                else child_status in ALERT_COMPOSITE_CHILD_RESUME_SOURCE_STATUSES
            )

        if should_change_status and child_status != normalized_target_status:
            child_task["status"] = normalized_target_status
            changed_child_count += 1

        changed_child_count += alert_composite_sync_direct_child_statuses_from_parent(
            child_task_id,
            normalized_target_status,
            alert_composite_force_all_non_terminal_children=alert_composite_force_all_non_terminal_children,
            _alert_composite_visited_parent_ids=visited_parent_ids,
        )

    return changed_child_count


def alert_composite_handle_parent_pause(
    parent_task_id: str,
    parent_task: Optional[Dict[str, Any]],
    *,
    log_callback=None,
) -> int:
    changed_child_count = alert_composite_sync_direct_child_statuses_from_parent(
        parent_task_id,
        "PAUSED",
    )
    if changed_child_count > 0 and callable(log_callback):
        log_callback(
            parent_task_id,
            parent_task,
            fi18n('ui.backend.text.module_alert_composite_parent_child_control_alert_composite_handle_parent_pause_001', {'p0': str(changed_child_count)}),
        )
    return changed_child_count


def alert_composite_handle_parent_resume(
    parent_task_id: str,
    parent_task: Optional[Dict[str, Any]],
    *,
    log_callback=None,
) -> int:
    changed_child_count = alert_composite_sync_direct_child_statuses_from_parent(
        parent_task_id,
        "RUNNING",
    )
    if changed_child_count > 0 and callable(log_callback):
        log_callback(
            parent_task_id,
            parent_task,
            fi18n('ui.backend.text.module_alert_composite_parent_child_control_alert_composite_handle_parent_resume_001', {'p0': str(changed_child_count)}),
        )
    return changed_child_count
