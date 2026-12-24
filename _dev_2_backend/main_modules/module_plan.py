"""Plan operations extracted from main.py."""

import asyncio
import importlib
import inspect
import re
import traceback
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Optional

import exchanges.utils as exchange_utils
from fastapi import BackgroundTasks, HTTPException
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules import module_history_processes, module_history_records, module_runtime
from main_modules import module_plan_draft
from main_modules.module_record_id import consume_requested_record_id
from plans.terminal_control import is_plan_stopping

from plans.PlanTray import (
    TRAY_PLAN_STATE_KEY,
    TRAY_FILLED_FLAG_KEY,
    TRAY_KIND_CPM_ALERT,
    TRAY_STATE_PLACEHOLDER,
    TrayFilledReuseError,
    apply_tray_updates,
    assert_tray_can_accept_task_by_meta,
    bind_task,
    export_plan_trays_to_plan_state,
    infer_tray_kind,
    is_filled_terminal_status,
    normalize_child_tray_params,
)

ACTIVE_TASKS: Dict[str, Dict[str, Any]] = {}
CANCELLATION_EVENTS: Dict[str, asyncio.Event] = {}
SCALED_SEGMENT_PARAM_MODES = {
    "GENERIC_TRIGGER",
    "LIMIT_PRICE",
    "COND_LIMIT_PRICE",
    "BE_ROI",
    "WICK_OFFSET",
}
CPM_POSITION_POLL_MAX_SECONDS = 3600.0
TERMINAL_TASK_STATUSES = {"COMPLETED", "CANCELLED", "FAILED", "PARTIAL"}
WAITING_CHILD_DISPATCH_STATUSES = {"WAITING_DISPATCH"}
SUPPORTED_FEED_MODES = {"THRIFTY", "SAVER", "PRECISION"}


async def _default_run_strategy_wrapper(task_id: str, strategy_name: str, params: Dict[str, Any], parent_id: str = None):
    raise RuntimeError("module_plan runtime not bound: run_strategy_wrapper")


run_strategy_wrapper = _default_run_strategy_wrapper


async def _noop_notify_feed_intent_changed(task_id: str, source_mode: str, target_mode: str, scope: str):
    return True, "ok"


_notify_feed_intent_changed = _noop_notify_feed_intent_changed


def set_runtime(
    *,
    active_tasks: Dict[str, Dict[str, Any]],
    cancellation_events: Dict[str, asyncio.Event],
    run_strategy_wrapper_cb: Callable[[str, str, Dict[str, Any], Optional[str]], Any],
    notify_feed_intent_changed_cb: Optional[Callable[[str, str, str, str], Any]] = None,
):
    global ACTIVE_TASKS, CANCELLATION_EVENTS, run_strategy_wrapper, _notify_feed_intent_changed
    ACTIVE_TASKS = active_tasks
    CANCELLATION_EVENTS = cancellation_events
    run_strategy_wrapper = run_strategy_wrapper_cb
    if callable(notify_feed_intent_changed_cb):
        _notify_feed_intent_changed = notify_feed_intent_changed_cb


def normalize_scaled_segment_param_mode(raw: Any, fallback: str = "GENERIC_TRIGGER") -> str:
    val = str(raw or "").strip().upper()
    if val in SCALED_SEGMENT_PARAM_MODES:
        return val
    return fallback


def normalize_feed_mode(raw: Any, fallback: str = "SAVER") -> str:
    value = str(raw or "").strip().upper()
    if value in SUPPORTED_FEED_MODES:
        return value
    fallback_value = str(fallback or "").strip().upper()
    if fallback_value in SUPPORTED_FEED_MODES:
        return fallback_value
    return "SAVER"


def get_default_feed_mode() -> str:
    return normalize_feed_mode(getattr(exchange_utils, "FEED_MODE", "SAVER"))


def resolve_feed_mode_from_params(params: Dict[str, Any], fallback: str = "SAVER") -> str:
    if not isinstance(params, dict):
        return normalize_feed_mode(None, fallback)
    return normalize_feed_mode(
        params.get("feedMode")
        or params.get("feed_mode")
        or params.get("marketFeedMode")
        or params.get("market_feed_mode"),
        fallback,
    )


def set_feed_mode_fields(params: Dict[str, Any], mode: str) -> str:
    normalized_mode = normalize_feed_mode(mode)
    if not isinstance(params, dict):
        return normalized_mode
    params["feedMode"] = normalized_mode
    params["feed_mode"] = normalized_mode
    params["marketFeedMode"] = normalized_mode
    params["market_feed_mode"] = normalized_mode
    return normalized_mode


def _validate_cpm_position_poll_seconds(raw_value: Any) -> float:
    try:
        value = float(raw_value)
    except (TypeError, ValueError):
        raise HTTPException(400, "CPM position polling frequency must be a valid number")

    if value <= 0:
        raise HTTPException(400, "CPM position polling frequency must be greater than 0")
    if value > CPM_POSITION_POLL_MAX_SECONDS:
        raise HTTPException(400, f"CPM position polling frequency must be <= {CPM_POSITION_POLL_MAX_SECONDS:g}")

    scaled = value * 10
    if abs(scaled - round(scaled)) > 1e-9:
        raise HTTPException(400, "CPM position polling frequency supports up to 1 decimal place")

    return round(value, 1)

def _sync_child_task_tray(parent_plan_id: str, child_task_id: str, default_slot_index: Optional[int] = None):
    parent = ACTIVE_TASKS.get(parent_plan_id)
    child = ACTIVE_TASKS.get(child_task_id)
    if not parent or not child:
        return

    parent_plan_type = str(parent.get("strategy_name") or "")
    parent_plan_params = parent.get("params", {}) or {}
    params = child.get("params", {}) or {}
    normalize_child_tray_params(
        parent_plan_type,
        params,
        default_slot_index=default_slot_index,
        parent_plan_params=parent_plan_params,
    )
    child["params"] = params

    slot_index = params.get("_si")
    task_index = params.get("_ti")
    tray_kind = params.get("_tk")

    if slot_index is None or task_index is None or not tray_kind:
        inferred_kind = infer_tray_kind(
            parent_plan_type,
            slot_index,
            params,
            parent_plan_params=parent_plan_params,
        )
        if inferred_kind:
            params["_tk"] = inferred_kind
            tray_kind = inferred_kind

    if slot_index is None or task_index is None or not tray_kind:
        return

    try:
        assert_tray_can_accept_task_by_meta(
            ACTIVE_TASKS,
            parent_plan_id,
            int(slot_index),
            int(task_index),
            str(tray_kind),
            task_id=child_task_id,
        )
    except TrayFilledReuseError as exc:
        raise HTTPException(
            status_code=400,
            detail=fi18n("ui.backend.text.plan_child_tray_filled_cannot_reuse"),
        ) from exc

    bind_task(
        ACTIVE_TASKS,
        parent_plan_id,
        int(slot_index),
        int(task_index),
        str(tray_kind),
        child_task_id,
        task_status=child.get("status") or "PENDING",
    )
    export_plan_trays_to_plan_state(ACTIVE_TASKS, parent_plan_id)


def _release_child_tray_bindings(plan_id: str, child_task_id: str) -> int:
    parent_task = ACTIVE_TASKS.get(plan_id)
    plan_state = parent_task.get("plan_state") if isinstance(parent_task, dict) else None
    trays = plan_state.get(TRAY_PLAN_STATE_KEY) if isinstance(plan_state, dict) else None
    if not isinstance(trays, list):
        return 0

    normalized_child_id = str(child_task_id or "").strip()
    if not normalized_child_id:
        return 0

    released = 0
    now_iso = datetime.now(timezone.utc).isoformat()
    child_status = ACTIVE_TASKS.get(normalized_child_id, {}).get("status")
    for tray in trays:
        if not isinstance(tray, dict):
            continue
        if str(tray.get("t") or "").strip() != normalized_child_id:
            continue
        if is_filled_terminal_status(child_status):
            tray[TRAY_FILLED_FLAG_KEY] = True
        tray["st"] = TRAY_STATE_PLACEHOLDER
        tray["t"] = None
        tray["x"] = None
        tray["u"] = now_iso
        released += 1

    return released


def _delete_plan_child_record(plan_id: str, child_task_id: str) -> bool:
    parent_task = ACTIVE_TASKS.get(plan_id)
    if not isinstance(parent_task, dict):
        raise HTTPException(status_code=404, detail="Plan not found")

    normalized_child_id = str(child_task_id or "").strip()
    child_task = ACTIVE_TASKS.get(normalized_child_id)
    if not isinstance(child_task, dict) or child_task.get("parent_id") != plan_id:
        return False

    parent_status = str(parent_task.get("status") or "").strip().upper()
    child_status = str(child_task.get("status") or "").strip().upper()
    if parent_status != "DRAFT" and is_filled_terminal_status(child_status):
        raise HTTPException(
            status_code=400,
            detail=fi18n("ui.backend.text.plan_child_filled_record_cannot_delete"),
        )
    if parent_status != "DRAFT" and child_status not in TERMINAL_TASK_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=fi18n("ui.backend.text.only_terminal_plan_child_record_can_delete"),
        )

    module_history_processes.ensure_records_ready_before_delete([normalized_child_id], ACTIVE_TASKS)
    _release_child_tray_bindings(plan_id, normalized_child_id)
    CANCELLATION_EVENTS.pop(normalized_child_id, None)
    ACTIVE_TASKS.pop(normalized_child_id, None)
    module_runtime._register_deleted_record_tombstones([normalized_child_id])
    export_plan_trays_to_plan_state(ACTIVE_TASKS, plan_id)
    return True


def _find_existing_child_by_tray_meta(
    plan_id: str,
    *,
    slot_index: Optional[int],
    task_index: Optional[int],
    tray_kind: str,
) -> Optional[str]:
    if slot_index is None or task_index is None or not tray_kind:
        return None

    for child_id, child_task in ACTIVE_TASKS.items():
        if not isinstance(child_task, dict):
            continue
        if child_task.get("parent_id") != plan_id:
            continue
        params = child_task.get("params")
        if not isinstance(params, dict):
            continue
        if _safe_int(params.get("_si")) != _safe_int(slot_index):
            continue
        if _safe_int(params.get("_ti")) != _safe_int(task_index):
            continue
        if str(params.get("_tk") or "") != str(tray_kind or ""):
            continue
        return str(child_id or "").strip() or None

    return None


def _run_plan_tray_update_hook(plan_id: str, task: Dict[str, Any], updates: List[Dict[str, Any]]) -> None:
    strategy_name = str(task.get("strategy_name") or "").strip()
    if not strategy_name.startswith("plan_"):
        return

    try:
        plan_mod = importlib.import_module(f"plans.{strategy_name}")
    except ImportError:
        return

    hook = getattr(plan_mod, "before_apply_tray_updates", None)
    if not callable(hook):
        return

    try:
        hook(
            parent_task=task,
            tasks_db=ACTIVE_TASKS,
            updates=updates,
            cancellation_events=CANCELLATION_EVENTS,
        )
    except Exception as exc:
        _print_plan_scoped(plan_id, task, fi18n('ui.backend.text.module_plan_run_plan_tray_update_hook_001', {'p0': str(exc)}))


def _run_plan_params_update_hook(
    plan_id: str,
    task: Dict[str, Any],
    payload: Any,
    payload_updates: Dict[str, Any],
) -> None:
    strategy_name = str(task.get("strategy_name") or "").strip()
    if not strategy_name.startswith("plan_"):
        return

    try:
        plan_mod = importlib.import_module(f"plans.{strategy_name}")
    except ImportError:
        return

    hook = getattr(plan_mod, "before_update_plan_params", None)
    if not callable(hook):
        return

    try:
        hook(
            parent_task=task,
            tasks_db=ACTIVE_TASKS,
            payload=payload,
            payload_updates=payload_updates,
            cancellation_events=CANCELLATION_EVENTS,
        )
    except HTTPException:
        raise
    except Exception as exc:
        _print_plan_scoped(plan_id, task, fi18n('ui.backend.text.module_plan_run_plan_params_update_hook_001', {'p0': str(exc)}))


def _export_all_plan_trays():
    plan_ids = []
    children_by_parent = {}
    for tid, task in ACTIVE_TASKS.items():
        parent_id = str(task.get("parent_id") or "").strip()
        children_by_parent.setdefault(parent_id, []).append((tid, task))
        strategy_name = str(task.get("strategy_name") or "")
        if strategy_name.startswith("plan_") and task.get("status") not in TERMINAL_TASK_STATUSES:
            plan_ids.append(tid)
    for plan_id in plan_ids:
        export_plan_trays_to_plan_state(
            ACTIVE_TASKS, plan_id,
            child_items=children_by_parent.get(str(plan_id or "").strip(), ()),
        )

def _safe_int(value: Any) -> Optional[int]:
    try:
        return int(value)
    except Exception:
        return None

def _extract_formula_indices(formula_text: str) -> List[int]:
    if not formula_text:
        return []
    return sorted({int(m) for m in re.findall(r"\d+", formula_text)})

def _collect_cpm_alert_indices(plan_id: str, pending_updates: Optional[List[Dict[str, Any]]] = None) -> set[int]:
    indices: set[int] = set()

    for task in ACTIVE_TASKS.values():
        if task.get("parent_id") != plan_id:
            continue
        if task.get("strategy_name") != "alert":
            continue
        if task.get("status") in {"CANCELLED", "FAILED"}:
            continue

        params = task.get("params", {}) or {}
        if params.get("_tk") not in {TRAY_KIND_CPM_ALERT, None, ""}:
            continue

        idx = _safe_int(params.get("_ti"))
        if idx is not None and idx > 0:
            indices.add(idx)

    if isinstance(pending_updates, list):
        for update_item in pending_updates:
            if not isinstance(update_item, dict):
                continue
            task_id = update_item.get("task_id")
            target_task = ACTIVE_TASKS.get(task_id)
            if not target_task:
                continue
            if target_task.get("parent_id") != plan_id or target_task.get("strategy_name") != "alert":
                continue

            update_params = update_item.get("params", {}) or {}
            idx = _safe_int(update_params.get("_ti"))
            if idx is not None and idx > 0:
                indices.add(idx)

    return indices


def _resolve_plan_alias_value(task: Optional[Dict[str, Any]]) -> str:
    if not isinstance(task, dict):
        return ""
    params = task.get("params")
    if not isinstance(params, dict):
        params = {}
    return str(
        params.get("planAlias")
        or params.get("plan_alias")
        or task.get("planAlias")
        or task.get("plan_alias")
        or ""
    ).strip()


def _apply_plan_alias_value(task: Dict[str, Any], alias: Any) -> str:
    params = task.get("params")
    if not isinstance(params, dict):
        params = {}
        task["params"] = params
    normalized_alias = str(alias or "").strip()
    params["planAlias"] = normalized_alias
    params["plan_alias"] = normalized_alias
    task["planAlias"] = normalized_alias
    task["plan_alias"] = normalized_alias
    return normalized_alias

def _plan_log_tag(plan_id: str, task: Dict[str, Any]) -> str:
    strategy_name = str(task.get("strategy_name") or "")
    prefix_map = {
        "plan_both_Scaled": "SCALED",
        "plan_both_CPM": "CPM",
        "plan_both_CFswing01": "CFSWING01",
        "plan_both_CFswing02": "CFSWING02",
        "plan_both_handoff": "HANDOFF",
        "plan_both_gc": "GC",
        "plan_both_grid01": "GRID01",
        "plan_both_grid02": "GRID02",
    }
    prefix = prefix_map.get(strategy_name, (strategy_name or "PLAN").replace("plan_both_", "").upper())
    normalized_plan_id = str(plan_id or "").strip()
    suffix = normalized_plan_id or "0000"
    return f"{prefix}-{suffix}"


def _print_plan_scoped(plan_id: str, task: Dict[str, Any], message: str, *, flush: bool = True):
    tag = _plan_log_tag(plan_id, task)
    now_str = exchange_utils.format_log_time_utc()
    print(f"[{now_str}] [{tag}] {message}", flush=flush)

def _classify_tray_update_action(update: Dict[str, Any]) -> str:
    op = str(update.get("o") or "u").lower()
    tray_state = str(update.get("st") or "").upper()
    task_id = update.get("t")

    if op == "d" or tray_state == "D":
        return fi18n('ui.backend.text.module_plan_classify_tray_update_action_001')
    if op == "r":
        return fi18n('ui.backend.text.module_plan_classify_tray_update_action_002')
    if op == "u":
        if tray_state == "P" and not task_id:
            return fi18n('ui.backend.text.module_plan_classify_tray_update_action_003')
        if tray_state == "A" and task_id:
            return fi18n('ui.backend.text.module_plan_classify_tray_update_action_004')
    return fi18n('ui.backend.text.module_plan_classify_tray_update_action_005')

def _tray_update_ref_text(update: Dict[str, Any]) -> str:
    slot_index = update.get("s")
    task_index = update.get("i")

    try:
        slot_idx = int(slot_index)
    except Exception:
        slot_idx = None

    try:
        task_idx = int(task_index)
    except Exception:
        task_idx = None

    # task_idx is the displayed tray task index.
    if slot_idx is not None and task_idx is not None:
        return fi18n('ui.backend.text.module_plan_tray_update_ref_text_001', {'p0': str(slot_idx), 'p1': str(task_idx)})
    if task_idx is not None:
        return fi18n('ui.backend.text.module_plan_tray_update_ref_text_002', {'p0': str(task_idx)})
    if slot_idx is not None:
        return f"Slot#{slot_idx}"
    return fi18n('ui.backend.text.module_plan_tray_update_ref_text_003')

def _summarize_tray_update_actions(updates: List[Dict[str, Any]]) -> str:
    details = []
    for raw in updates or []:
        if not isinstance(raw, dict):
            continue
        action = _classify_tray_update_action(raw)
        ref = _tray_update_ref_text(raw)
        details.append(f"{action}({ref})")

    if not details:
        return fi18n('ui.backend.text.module_plan_classify_tray_update_action_005')

    max_items = 4
    if len(details) <= max_items:
        return fi18n('ui.backend.text.module_plan_summarize_tray_update_actions_001').join(details)

    shown = fi18n('ui.backend.text.module_plan_summarize_tray_update_actions_001').join(details[:max_items])
    return fi18n('ui.backend.text.module_plan_summarize_tray_update_actions_002', {'p0': str(shown), 'p1': str(len(details))})

def _log_plan_tray_updates(task: Dict[str, Any], plan_id: str, updates: List[Dict[str, Any]]):
    action_text = _summarize_tray_update_actions(updates)
    _print_plan_scoped(plan_id, task, f"🧩 Position Slot Config Update: {action_text}")

def _log_plan_slot_config_update(
    task: Dict[str, Any],
    plan_id: str,
    message: str,
    *,
    icon: str = '🧩',
):
    _print_plan_scoped(plan_id, task, f"{icon} Position Slot Config Update: {message}")

def _log_plan_param_update(task: Dict[str, Any], plan_id: str, message: str, icon: str = '📝'):
    _print_plan_scoped(plan_id, task, f"{icon} {message}")


def _build_plan_response(plan_id: str) -> Dict[str, Any]:
    task = ACTIVE_TASKS.get(plan_id)
    if not isinstance(task, dict):
        raise HTTPException(404, "Plan not found")
    export_plan_trays_to_plan_state(ACTIVE_TASKS, plan_id)
    return {
        "status": "success",
        "message": "Params updated",
        "plan": task,
        "plan_id": plan_id,
    }


def _is_supported_prereq_plan_strategy(strategy_name: Any) -> bool:
    normalized = str(strategy_name or "").strip()
    return normalized in {"plan_both_handoff", "plan_both_gc"}


def _normalize_plan_prereq_id(raw: Any) -> Optional[str]:
    normalized = str(raw or "").strip()
    if not normalized or normalized.upper() == "NONE":
        return None
    return normalized


def _get_plan_level_value(task: Dict[str, Any]) -> int:
    if not isinstance(task, dict):
        return 1
    params = task.get("params")
    if not isinstance(params, dict):
        return 1
    try:
        level = int(params.get("level") or 1)
    except Exception:
        level = 1
    return level if level > 0 else 1


def _set_plan_level_value(task: Dict[str, Any], level: int) -> bool:
    if not isinstance(task, dict):
        return False
    params = task.get("params")
    if not isinstance(params, dict):
        params = {}
        task["params"] = params
    safe_level = max(1, int(level))
    old_level = _get_plan_level_value(task)
    if old_level == safe_level:
        return False
    params["level"] = safe_level
    return True


def _collect_draft_prereq_descendants(root_plan_id: str) -> List[str]:
    normalized_root_id = str(root_plan_id or "").strip()
    if not normalized_root_id:
        return []

    descendants: List[str] = []
    visited = {normalized_root_id}
    queue = [normalized_root_id]

    while queue:
        current_id = queue.pop(0)
        for task_id, task in ACTIVE_TASKS.items():
            if task_id in visited or not isinstance(task, dict):
                continue
            if str(task.get("status") or "").upper() != "DRAFT":
                continue
            if not _is_supported_prereq_plan_strategy(task.get("strategy_name")):
                continue
            params = task.get("params")
            if not isinstance(params, dict):
                continue
            if _normalize_plan_prereq_id(params.get("prereq_id")) != current_id:
                continue
            visited.add(task_id)
            descendants.append(task_id)
            queue.append(task_id)

    return descendants


def _rebuild_draft_plan_dependency_chain(
    root_plan_id: str,
    *,
    detach_from_missing_parent: bool = False,
) -> List[str]:
    normalized_root_id = str(root_plan_id or "").strip()
    if not normalized_root_id:
        return []

    affected_ids = [normalized_root_id, *_collect_draft_prereq_descendants(normalized_root_id)]
    touched_ids: List[str] = []

    for plan_id in affected_ids:
        task = ACTIVE_TASKS.get(plan_id)
        if not isinstance(task, dict):
            continue
        if str(task.get("status") or "").upper() != "DRAFT":
            continue
        if not _is_supported_prereq_plan_strategy(task.get("strategy_name")):
            continue

        params = task.get("params")
        if not isinstance(params, dict):
            params = {}
            task["params"] = params

        raw_prereq_id = params.get("prereq_id")
        prereq_id = _normalize_plan_prereq_id(raw_prereq_id)
        if detach_from_missing_parent and prereq_id and prereq_id not in ACTIVE_TASKS:
            old_prereq_alias = params.get("prereq_alias")
            params["prereq_id"] = None
            params["prereq_alias"] = None
            prereq_id = None
            if plan_id == normalized_root_id:
                _log_plan_param_change(task, plan_id, "Prereq ID", raw_prereq_id, None)
                _log_plan_param_change(task, plan_id, "Prereq Alias", old_prereq_alias, None)

        next_level = 1
        if prereq_id:
            parent_task = ACTIVE_TASKS.get(prereq_id)
            if isinstance(parent_task, dict):
                next_level = _get_plan_level_value(parent_task) + 1
            else:
                next_level = 1

        changed = _set_plan_level_value(task, next_level)
        if changed or plan_id == normalized_root_id:
            touched_ids.append(plan_id)

    return touched_ids

def _format_plan_param_value(value: Any, *, suffix: str = "") -> str:
    if value is None:
        return "None"
    elif isinstance(value, bool):
        base = "true" if value else "false"
    elif isinstance(value, float):
        base = f"{value:.1f}" if abs(value * 10 - round(value * 10)) < 1e-9 else f"{value:g}"
    else:
        base = str(value)
    return f"{base}{suffix}"

def _coerce_numeric(value: Any) -> Optional[float]:
    try:
        if value is None:
            return None
        if isinstance(value, bool):
            return float(int(value))
        return float(value)
    except (TypeError, ValueError):
        return None


def _coerce_slot_optional_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    return _coerce_numeric(value)

def _semantic_value_equal(old_value: Any, new_value: Any, *, numeric: bool = False) -> bool:
    if numeric:
        old_num = _coerce_numeric(old_value)
        new_num = _coerce_numeric(new_value)
        if old_num is not None and new_num is not None:
            return abs(old_num - new_num) < 1e-9
    return old_value == new_value

def _log_plan_param_change(
    task: Dict[str, Any],
    plan_id: str,
    label: str,
    old_value: Any,
    new_value: Any,
    *,
    icon: str = '📝',
    suffix: str = "",
    numeric: bool = False,
) -> bool:
    if _semantic_value_equal(old_value, new_value, numeric=numeric):
        return False
    old_text = _format_plan_param_value(old_value, suffix=suffix)
    new_text = _format_plan_param_value(new_value, suffix=suffix)
    _log_plan_param_update(task, plan_id, f"{label} updated: {old_text} -> {new_text}", icon=icon)
    return True

def _sync_cfswing01_take_profit_ratio(params: Dict[str, Any]):
    if not isinstance(params, dict):
        return
    try:
        sl_ratio = float(params.get('globalStopLossRatio'))
        profit_loss_ratio = float(params.get('profitLossRatio'))
    except Exception:
        return
    params['takeProfitRatio'] = round(sl_ratio * profit_loss_ratio, 6)


def _is_cfswing01_plan(strategy_name: Any) -> bool:
    return str(strategy_name or '') == 'plan_both_CFswing01'


def _is_cfswing02_plan(strategy_name: Any) -> bool:
    return str(strategy_name or '') == 'plan_both_CFswing02'


def _is_grid01_plan(strategy_name: Any) -> bool:
    return str(strategy_name or '') == 'plan_both_grid01'


def _is_grid02_plan(strategy_name: Any) -> bool:
    return str(strategy_name or '') == 'plan_both_grid02'


def _is_grid_plan(strategy_name: Any) -> bool:
    return _is_grid01_plan(strategy_name) or _is_grid02_plan(strategy_name)


async def _notify_intent_changed(task_id: str, source_mode: str, target_mode: str, scope_tag: str):
    try:
        result = _notify_feed_intent_changed(task_id, source_mode, target_mode, scope_tag)
        if inspect.isawaitable(result):
            ok, msg = await result
        else:
            ok, msg = result
    except Exception as e:
        ok, msg = False, str(e)
    return bool(ok), str(msg or "")


async def update_plan_params(plan_id: str, payload: Any, background_tasks: Optional[BackgroundTasks] = None):
    if plan_id not in ACTIVE_TASKS:
        raise HTTPException(404, "Plan not found")
    
    task = ACTIVE_TASKS[plan_id]
    params = task.get('params')
    if not isinstance(params, dict):
        params = {}
        task['params'] = params

    strategy_name = task.get('strategy_name')
    payload_updates = (
        payload.dict(exclude_unset=True)
        if hasattr(payload, 'dict')
        else payload.model_dump(exclude_unset=True)
    )
    affected_draft_plan_ids: List[str] = []

    if _is_cfswing01_plan(strategy_name):
        if 'dynamic_profit_enabled' not in params:
            params['dynamic_profit_enabled'] = False
        if 'dynamic_loss_enabled' not in params:
            params['dynamic_loss_enabled'] = True
    elif _is_cfswing02_plan(strategy_name):
        if 'dynamic_profit_enabled' not in params:
            params['dynamic_profit_enabled'] = False
        if 'dynamic_loss_enabled' not in params:
            params['dynamic_loss_enabled'] = True

    requested_feed_mode = (
        getattr(payload, 'feed_mode', None)
        or getattr(payload, 'feedMode', None)
        or getattr(payload, 'market_feed_mode', None)
        or getattr(payload, 'marketFeedMode', None)
    )
    if requested_feed_mode is not None:
        status_upper = str(task.get('status') or '').upper()
        if status_upper in TERMINAL_TASK_STATUSES:
            raise HTTPException(400, fi18n("ui.backend.text.plan_feed_mode_readonly_finished"))
        old_mode = resolve_feed_mode_from_params(task['params'], fallback=get_default_feed_mode())
        target_mode = normalize_feed_mode(requested_feed_mode, old_mode)
        set_feed_mode_fields(task['params'], target_mode)
        if target_mode != old_mode:
            scope_tag = _plan_log_tag(plan_id, task)
            ok, msg = await _notify_intent_changed(plan_id, old_mode, target_mode, scope_tag)
            if not ok:
                set_feed_mode_fields(task['params'], old_mode)
                raise HTTPException(503, fi18n("ui.backend.text.feed_intent_switch_failed", {"p0": msg}))
            # Child feed intent follows its parent; refresh child feed references when the parent changes mode.
            for child_id, child_task in list(ACTIVE_TASKS.items()):
                if child_task.get("parent_id") != plan_id:
                    continue
                await _notify_intent_changed(child_id, old_mode, target_mode, "")

    _run_plan_params_update_hook(plan_id, task, payload, payload_updates)


    if payload.tu:
        _run_plan_tray_update_hook(plan_id, task, payload.tu)
        try:
            applied = apply_tray_updates(ACTIVE_TASKS, plan_id, payload.tu)
        except TrayFilledReuseError as exc:
            raise HTTPException(
                status_code=400,
                detail=fi18n("ui.backend.text.plan_child_tray_filled_cannot_reuse"),
            ) from exc
        if applied > 0:
            _log_plan_tray_updates(task, plan_id, payload.tu)

    if payload.global_stop_loss_ratio is not None:
        if not _is_cfswing01_plan(strategy_name):
            raise HTTPException(400, fi18n('ui.backend.text.module_plan_update_plan_params_001'))
        old_val = task['params'].get('globalStopLossRatio')
        task['params']['globalStopLossRatio'] = payload.global_stop_loss_ratio
        _sync_cfswing01_take_profit_ratio(task['params'])
        _log_plan_param_change(
            task,
            plan_id,
            "Global Stop Loss Ratio",
            old_val,
            payload.global_stop_loss_ratio,
            numeric=True,
        )

    if getattr(payload, 'profit_loss_ratio', None) is not None:
        if not _is_cfswing01_plan(strategy_name):
            raise HTTPException(400, fi18n('ui.backend.text.module_plan_update_plan_params_002'))
        old_val = task['params'].get('profitLossRatio')
        task['params']['profitLossRatio'] = payload.profit_loss_ratio
        _sync_cfswing01_take_profit_ratio(task['params'])
        _log_plan_param_change(
            task,
            plan_id,
            "Profit/Loss Ratio",
            old_val,
            payload.profit_loss_ratio,
            numeric=True,
        )

    if getattr(payload, 'be_trigger_roi', None) is not None:
        if not _is_cfswing01_plan(strategy_name):
            raise HTTPException(400, fi18n('ui.backend.text.module_plan_update_plan_params_003'))
        old_val = task['params'].get('beTriggerRoi')
        task['params']['beTriggerRoi'] = payload.be_trigger_roi
        _log_plan_param_change(
            task,
            plan_id,
            "Break-even Trigger ROI",
            old_val,
            payload.be_trigger_roi,
            numeric=True,
        )

    # CF02 defaults for added positions in strategy details
    cf02_default_fields = (
        ('cf02_default_rr_ratio', 'defaultRrRatio', 'default_rr_ratio', 'CF02 Default RR'),
        (
            'cf02_default_be_risk_ratio',
            'defaultBeRiskRatio',
            'default_be_risk_ratio',
            'CF02 Default BE Risk',
        ),
        ('cf02_default_sl_ratio', 'defaultSlRatio', 'default_sl_ratio', 'CF02 Default SL Ratio'),
        ('cf02_default_tp_ratio', 'defaultTpRatio', 'default_tp_ratio', 'CF02 Default TP Ratio'),
    )
    cf02_default_requested = any(field_name in payload_updates for field_name, *_ in cf02_default_fields)
    if cf02_default_requested and not _is_cfswing02_plan(strategy_name):
        raise HTTPException(400, fi18n('ui.backend.text.module_plan_update_plan_params_004'))

    if _is_cfswing02_plan(strategy_name):
        for field_name, camel_key, snake_key, label in cf02_default_fields:
            if field_name not in payload_updates:
                continue
            next_val = getattr(payload, field_name, None)
            old_val = task['params'].get(camel_key, task['params'].get(snake_key))
            task['params'][camel_key] = next_val
            task['params'][snake_key] = next_val
            _log_plan_param_change(
                task,
                plan_id,
                label,
                old_val,
                next_val,
                numeric=True,
            )

    grid01_fields = (
        ('take_profit_mode', 'takeProfitMode', 'Grid01 Take Profit Mode', False),
        ('take_profit_execution', 'takeProfitExecution', 'Grid01 Take Profit Execution', False),
        ('take_profit_value', 'takeProfitValue', 'Grid01 Take Profit Value', False),
        ('stop_loss_mode', 'stopLossMode', 'Grid01 Stop Loss Mode', False),
        ('stop_loss_execution', 'stopLossExecution', 'Grid01 Stop Loss Execution', False),
        ('stop_loss_value', 'stopLossValue', 'Grid01 Stop Loss Value', False),
        ('terminate_behavior', 'terminateBehavior', 'Grid01 Terminate Behavior', False),
    )
    grid01_requested = any(field_name in payload_updates for field_name, *_ in grid01_fields)
    if grid01_requested and not _is_grid_plan(strategy_name):
        raise HTTPException(400, fi18n('ui.backend.text.module_plan_update_plan_params_005'))

    if _is_grid_plan(strategy_name):
        for field_name, camel_key, label, numeric in grid01_fields:
            if field_name not in payload_updates:
                continue
            next_val = getattr(payload, field_name, None)
            if _is_grid02_plan(strategy_name):
                if camel_key in {'takeProfitExecution', 'stopLossExecution'}:
                    next_val = 'MARKET'
                elif camel_key == 'terminateBehavior':
                    next_text = str(next_val or '').strip().upper()
                    if next_text in {'KEEP_POSITION', 'MARKET_CLOSE_ALL'}:
                        next_val = next_text
                    else:
                        next_val = 'KEEP_POSITION'
                label = label.replace('Grid01', 'Grid02')
            old_val = task['params'].get(camel_key)
            task['params'][camel_key] = next_val
            _log_plan_param_change(
                task,
                plan_id,
                label,
                old_val,
                next_val,
                numeric=numeric,
            )

    if getattr(payload, 'plan_alias', None) is not None or getattr(payload, 'planAlias', None) is not None:
        next_alias = getattr(payload, 'plan_alias', None)
        if next_alias is None:
            next_alias = getattr(payload, 'planAlias', None)
        old_alias = _resolve_plan_alias_value(task)
        applied_alias = _apply_plan_alias_value(task, next_alias)
        _log_plan_param_change(task, plan_id, 'Plan Alias', old_alias, applied_alias)

    if getattr(payload, 'slot_titles', None):
        slot_updates = payload.slot_titles if isinstance(payload.slot_titles, list) else []
        plan_state = task.get("plan_state")
        if not isinstance(plan_state, dict):
            plan_state = {}
            task["plan_state"] = plan_state
        current_slots = plan_state.get("slots")
        if not isinstance(current_slots, list):
            current_slots = []
            plan_state["slots"] = current_slots
        update_map = {}
        for item in slot_updates:
            if not isinstance(item, dict):
                continue
            idx = _safe_int(item.get("index"))
            if idx is None or idx < 0:
                continue
            update_map[idx] = item
        for slot in current_slots:
            if not isinstance(slot, dict):
                continue
            idx = _safe_int(slot.get("index"))
            if idx is None or idx not in update_map:
                continue
            title_update = update_map[idx]
            next_title = str(title_update.get("title") or "").strip()
            slot["title_auto"] = title_update.get("title_auto") is True
            slot["title_refresh_entry_id"] = str(title_update.get("title_refresh_entry_id") or "")
            old_title = str(slot.get("title") or "").strip()
            if old_title != next_title:
                slot["title"] = next_title
                _log_plan_param_change(task, plan_id, f"Slot #{idx} Title", old_title, next_title)

    params_mod = None
    if payload.prereq_id is not None or payload.prereq_condition is not None:
        # Strategy-specific validation hook
        # Delegate validation to the strategy module, such as plans/plan_both_handoff.py.
        # Keep strategy-type dispatch out of main.py.
        strat_name = task.get('strategy_name')
        if strat_name:
            try:
                mod_path = f"plans.{strat_name}"
                params_mod = importlib.import_module(mod_path)
                if hasattr(params_mod, "validate_update"):
                    # Build the set of updated fields.
                    params_mod.validate_update(task, payload_updates)
            except ValueError as ve:
                _print_plan_scoped(plan_id, task, fi18n('ui.backend.text.module_plan_update_plan_params_006', {'p0': str(strat_name), 'p1': str(ve)}))
                raise HTTPException(status_code=400, detail=str(ve))
            except ImportError:
                pass # Skip unavailable modules.
            except Exception as e:
                _print_plan_scoped(plan_id, task, fi18n('ui.backend.text.module_plan_update_plan_params_007', {'p0': str(e)}))

    if payload.prereq_id is not None:
        # Treat NONE and empty strings as clearing the value.
        val = payload.prereq_id
        old_prereq_id = task['params'].get('prereq_id')
        if not val or val == "NONE":
            task['params']['prereq_id'] = None
            _log_plan_param_change(task, plan_id, "Prereq ID", old_prereq_id, None)
        else:
            task['params']['prereq_id'] = val
            # Synchronize the alias where available.
            if val in ACTIVE_TASKS:
                # Generate a simple alias.
                target = ACTIVE_TASKS[val]
                p = target.get('params', {})
                desc = p.get('account_desc', 'Unknown')
                sym = p.get('symbol', 'Unknown')
                task['params']['prereq_alias'] = f"{desc}|{sym}"
            _log_plan_param_change(task, plan_id, "Prereq ID", old_prereq_id, val)

    if payload.prereq_id is not None or payload.prereq_condition is not None:
        raw_condition = (
            payload.prereq_condition
            if payload.prereq_condition is not None
            else task['params'].get('prereq_condition')
        )
        old_condition = task['params'].get('prereq_condition')

        if params_mod and hasattr(params_mod, 'normalize_prereq_condition'):
            try:
                next_condition = params_mod.normalize_prereq_condition(
                    task,
                    ACTIVE_TASKS,
                    raw_condition,
                    task['params'].get('prereq_id'),
                )
            except ValueError as ve:
                raise HTTPException(status_code=400, detail=str(ve))
        else:
            next_condition = str(raw_condition or 'PLAN_COMPLETED').strip().upper()

        task['params']['prereq_condition'] = next_condition
        if old_condition != next_condition:
            _log_plan_param_change(task, plan_id, "Prereq Condition", old_condition, next_condition)

    if (
        str(task.get("status") or "").upper() == "DRAFT"
        and _is_supported_prereq_plan_strategy(task.get("strategy_name"))
        and (payload.prereq_id is not None or payload.prereq_condition is not None)
    ):
        touched_ids = _rebuild_draft_plan_dependency_chain(plan_id, detach_from_missing_parent=True)
        affected_draft_plan_ids = list(dict.fromkeys(touched_ids))
        if touched_ids:
            levels_text = ", ".join(
                [f"{item_id}:L{_get_plan_level_value(ACTIVE_TASKS.get(item_id, {}))}" for item_id in touched_ids]
            )
            _print_plan_scoped(plan_id, task, fi18n('ui.backend.text.module_plan_update_plan_params_008', {'p0': str(levels_text)}))
    
    if payload.cpm_trigger_type is not None:
        old_type = str(task['params'].get('cpmTriggerType', 'PNL') or 'PNL').upper()
        new_type = str(payload.cpm_trigger_type or old_type).upper()
        task['params']['cpmTriggerType'] = new_type
        _log_plan_param_change(task, plan_id, "TriggerType", old_type, new_type)

        if task.get('strategy_name') == 'plan_both_CPM' and old_type != new_type:
            if 'plan_state' not in task:
                task['plan_state'] = {}
            task['plan_state']['latched_alerts'] = {}
            task['plan_state']['triggered'] = False

            if 'realtime_stats' in task:
                task['realtime_stats']['current_pnl'] = None

            if new_type == 'PNL':
                if 'slots' in task['plan_state']:
                    task['plan_state']['slots'] = [
                        s for s in task['plan_state']['slots'] if s.get('index') != 0
                    ]

                removed_count = 0
                removed_alert_task_ids: set[str] = set()
                now_iso = datetime.now(timezone.utc).isoformat()
                for tid, t in list(ACTIVE_TASKS.items()):
                    if t.get('parent_id') == plan_id and t.get('strategy_name') == 'alert':
                        if tid in CANCELLATION_EVENTS:
                            CANCELLATION_EVENTS[tid].set()

                        t['status'] = 'CANCELLED'
                        t['error'] = fi18n("ui.backend.text.plan_cpm_mode_switch_auto_cleared")
                        t['end_time'] = now_iso
                        removed_alert_task_ids.add(str(tid))
                        removed_count += 1

                # Clear stale tray entries so cancelled tasks do not reappear after switching to FORMULA.
                trays = task['plan_state'].get(TRAY_PLAN_STATE_KEY, [])
                if isinstance(trays, list):
                    task['plan_state'][TRAY_PLAN_STATE_KEY] = [
                        tr
                        for tr in trays
                        if not (
                            _safe_int(tr.get('s')) == 0
                            or str(tr.get('k') or '') == TRAY_KIND_CPM_ALERT
                            or (tr.get('t') is not None and str(tr.get('t')) in removed_alert_task_ids)
                        )
                    ]

                task['params']['cpmFormula'] = ''
                task['plan_state']['formula_confirmed'] = False
                _log_plan_param_update(
                    task,
                    plan_id,
                    fi18n('ui.backend.text.module_plan_update_plan_params_009', {'p0': str(removed_count)}),
                    icon=fi18n('ui.backend.text.module_plan_update_plan_params_010'),
                )

            elif new_type == 'FORMULA':
                task['params']['cpmTriggerValue'] = 0
                if 'realtime_stats' in task:
                    task['realtime_stats']['trigger_val'] = task['params'].get('cpmFormula', '')
                _log_plan_param_update(
                    task,
                    plan_id,
                    fi18n('ui.backend.text.module_plan_update_plan_params_011'),
                    icon=fi18n('ui.backend.text.module_plan_update_plan_params_010'),
                )

    if payload.cpm_trigger_value is not None:
        effective_trigger_type = str(task['params'].get('cpmTriggerType', 'PNL') or 'PNL').upper()
        next_trigger_value = payload.cpm_trigger_value if effective_trigger_type == 'PNL' else 0
        old_trigger_value = task['params'].get('cpmTriggerValue')
        task['params']['cpmTriggerValue'] = next_trigger_value
        if 'realtime_stats' in task:
            if effective_trigger_type == 'PNL':
                task['realtime_stats']['trigger_val'] = next_trigger_value
            else:
                task['realtime_stats']['trigger_val'] = task['params'].get('cpmFormula', '')
        _log_plan_param_change(
            task,
            plan_id,
            "TriggerValue",
            old_trigger_value,
            next_trigger_value,
            numeric=True,
        )
         
    if payload.cpm_formula is not None:
        raw_formula = (
            str(payload.cpm_formula or "")
            .strip()
            .replace(fi18n('ui.backend.text.module_plan_update_plan_params_012'), "(")
            .replace(fi18n('ui.backend.text.module_plan_update_plan_params_013'), ")")
            .replace(fi18n('ui.backend.text.module_plan_update_plan_params_014'), "!")
        )
        effective_trigger_type = str(task['params'].get('cpmTriggerType', 'PNL') or 'PNL').upper()
        old_formula = task['params'].get('cpmFormula', '')
        if effective_trigger_type == 'FORMULA':
            if raw_formula:
                if not re.match(r'^[0-9\s\(\)\&\|\!]+$', raw_formula):
                    _print_plan_scoped(plan_id, task, fi18n('ui.backend.text.module_plan_update_plan_params_015', {'p0': str(raw_formula)}))
                    raise HTTPException(
                        status_code=400,
                        detail=fi18n("ui.backend.text.plan_formula_contains_invalid_chars"),
                    )

                if task.get('strategy_name') == 'plan_both_CPM':
                    required_indices = _extract_formula_indices(raw_formula)
                    if required_indices:
                        available_indices = _collect_cpm_alert_indices(
                            plan_id,
                            pending_updates=payload.child_updates,
                        )
                        missing_indices = [idx for idx in required_indices if idx not in available_indices]
                        if missing_indices:
                            missing_text = ", ".join(str(idx) for idx in missing_indices)
                            raise HTTPException(
                                status_code=400,
                                detail=f"Invalid CPM formula alert index: {missing_text}",
                            )
            task['params']['cpmFormula'] = raw_formula
        else:
            task['params']['cpmFormula'] = ''

        if 'realtime_stats' in task and effective_trigger_type == 'FORMULA':
            task['realtime_stats']['trigger_val'] = task['params']['cpmFormula']
        _log_plan_param_change(task, plan_id, "Formula", old_formula, task['params']['cpmFormula'])
        
    if payload.formula_confirmed is not None:
        if 'plan_state' not in task: task['plan_state'] = {}
        effective_trigger_type = str(task['params'].get('cpmTriggerType', 'PNL') or 'PNL').upper()
        confirmed_val = payload.formula_confirmed if effective_trigger_type == 'FORMULA' else False
        old_confirmed = task['plan_state'].get('formula_confirmed')
        task['plan_state']['formula_confirmed'] = confirmed_val
        _log_plan_param_change(task, plan_id, "Formula Confirmed", old_confirmed, confirmed_val)

    if payload.cpm_position_poll_smart is not None:
        if task.get('strategy_name') != 'plan_both_CPM':
            raise HTTPException(400, "cpmPositionPollSmart is only valid for CPM plan")
        smart_val = bool(payload.cpm_position_poll_smart)
        old_smart_val = task['params'].get('cpmPositionPollSmart')
        task['params']['cpmPositionPollSmart'] = smart_val
        _log_plan_param_change(task, plan_id, "Position Poll Smart", old_smart_val, smart_val)

    if payload.cpm_position_poll_seconds is not None:
        if task.get('strategy_name') != 'plan_both_CPM':
            raise HTTPException(400, "cpmPositionPollSeconds is only valid for CPM plan")
        poll_seconds = _validate_cpm_position_poll_seconds(payload.cpm_position_poll_seconds)
        old_poll_seconds = task['params'].get('cpmPositionPollSeconds')
        task['params']['cpmPositionPollSeconds'] = poll_seconds
        _log_plan_param_change(
            task,
            plan_id,
            "Position Poll Seconds",
            old_poll_seconds,
            poll_seconds,
            suffix="s",
            numeric=True,
        )

    if payload.total_amount is not None:
        if payload.total_amount <= 0:
            raise HTTPException(400, "Amount must be positive")
        old_total_amount = task['params'].get('totalAmount')
        task['params']['totalAmount'] = payload.total_amount
        _log_plan_param_change(
            task,
            plan_id,
            "TotalAmount",
            old_total_amount,
            payload.total_amount,
            numeric=True,
        )

    if payload.segment_param_mode is not None:
        if task.get('strategy_name') != 'plan_both_Scaled':
            raise HTTPException(400, "segmentParamMode is only valid for Scaled plan")
        normalized_mode = normalize_scaled_segment_param_mode(payload.segment_param_mode, fallback='')
        if not normalized_mode:
            raise HTTPException(
                400,
                "Invalid segmentParamMode. Allowed: GENERIC_TRIGGER/LIMIT_PRICE/COND_LIMIT_PRICE/BE_ROI/WICK_OFFSET",
            )
        old_segment_mode = task['params'].get('segmentParamMode')
        task['params']['segmentParamMode'] = normalized_mode
        _log_plan_param_change(task, plan_id, "Segment Param Mode", old_segment_mode, normalized_mode)

    if payload.dynamic_profit_enabled is not None:
        if _is_cfswing01_plan(strategy_name):
            pass
        elif _is_cfswing02_plan(strategy_name):
            pass
        else:
            raise HTTPException(400, "dynamic_profit_enabled is only valid for CFswing01/02 plans")
        old_dynamic_profit_enabled = task['params'].get('dynamic_profit_enabled')
        new_dynamic_profit_enabled = payload.dynamic_profit_enabled
        task['params']['dynamic_profit_enabled'] = new_dynamic_profit_enabled
        _log_plan_param_change(
            task,
            plan_id,
            "Dynamic Profit",
            old_dynamic_profit_enabled,
            new_dynamic_profit_enabled,
        )

    if payload.dynamic_loss_enabled is not None:
        if _is_cfswing01_plan(strategy_name):
            pass
        elif _is_cfswing02_plan(strategy_name):
            pass
        else:
            raise HTTPException(400, "dynamic_loss_enabled is only valid for CFswing01/02 plans")
        old_dynamic_loss_enabled = task['params'].get('dynamic_loss_enabled')
        new_dynamic_loss_enabled = payload.dynamic_loss_enabled
        task['params']['dynamic_loss_enabled'] = new_dynamic_loss_enabled
        _log_plan_param_change(
            task,
            plan_id,
            "Dynamic Loss",
            old_dynamic_loss_enabled,
            new_dynamic_loss_enabled,
        )

    if payload.slots is not None:
        plan_state = task.get('plan_state')
        if not isinstance(plan_state, dict):
            task['plan_state'] = {}
            plan_state = task['plan_state']
        current_slots = plan_state.get('slots')
        if not isinstance(current_slots, list):
            plan_state['slots'] = []
            current_slots = plan_state['slots']
        
        if task.get('strategy_name') == 'plan_both_CPM':
            incoming_indices = set()
            current_map = {s['index']: s for s in current_slots}
            old_slot_count = len(current_slots)
            old_slots_snapshot = [
                (
                    int(s.get('index', -1)),
                    s.get('role'),
                    s.get('price'),
                    s.get('quota'),
                    s.get('isLocked'),
                    s.get('title'),
                )
                for s in current_slots
            ]
            effective_trigger_type = str(task.get('params', {}).get('cpmTriggerType', 'PNL') or 'PNL').upper()
            
            for s_data in payload.slots:
                idx = int(s_data.get('index', -1))
                if idx == -1: continue
                if effective_trigger_type == 'PNL' and idx == 0:
                    continue
                incoming_indices.add(idx)
                
                if idx in current_map:
                    target = current_map[idx]
                    if 'price' in s_data: target['price'] = float(s_data['price'])
                    if 'quota' in s_data: target['quota'] = float(s_data['quota'])
                    if 'isLocked' in s_data: target['isLocked'] = s_data['isLocked']
                    if 'title' in s_data: target['title'] = s_data['title']
                else:
                    new_slot = {
                        "index": idx,
                        "role": s_data.get('role', 'UNKNOWN'),
                        "isLocked": s_data.get('isLocked', False),
                        "status": "WAITING_CONFIG",
                        "child_task_id": None,
                        "tasks": [] 
                    }
                    if 'title' in s_data: new_slot['title'] = s_data['title']
                    task['plan_state']['slots'].append(new_slot)
            
            final_slots = []
            for s in task['plan_state']['slots']:
                if effective_trigger_type == 'PNL' and s.get('index') == 0:
                    continue
                if s['index'] == 0 and 0 not in incoming_indices:
                    continue
                final_slots.append(s)
            
            final_slots.sort(key=lambda x: x['index'])
            new_slots_snapshot = [
                (
                    int(s.get('index', -1)),
                    s.get('role'),
                    s.get('price'),
                    s.get('quota'),
                    s.get('isLocked'),
                    s.get('title'),
                )
                for s in final_slots
            ]
            if old_slots_snapshot != new_slots_snapshot:
                task['plan_state']['slots'] = final_slots
                _log_plan_slot_config_update(
                    task,
                    plan_id,
                    f"Slots Synced. Count: {old_slot_count} -> {len(final_slots)}",
                )

        else:
            update_map = {}
            for s in payload.slots:
                try:
                    idx = int(s.get('index', -1))
                    update_map[idx] = s
                except: pass

            if _is_cfswing01_plan(strategy_name) or _is_cfswing02_plan(strategy_name):
                existing_indices = set()
                for s in current_slots:
                    try:
                        existing_indices.add(int(s.get('index', -1)))
                    except Exception:
                        continue

                created_indices = []
                for idx, new_data in update_map.items():
                    if idx < 0 or idx in existing_indices:
                        continue
                    new_slot = {
                        "index": idx,
                        "price": None,
                        "quota": None,
                        "status": "WAITING_CONFIG",
                        "tasks": [],
                    }
                    for numeric_key in (
                        'sl_price',
                        'rr_ratio',
                        'be_risk_ratio',
                        'sl_ratio',
                        'tp_ratio',
                        'tp_price',
                        'be_ratio',
                    ):
                        if numeric_key in new_data:
                            new_slot[numeric_key] = _coerce_slot_optional_float(new_data.get(numeric_key))
                    if 'param_locked' in new_data:
                        new_slot['param_locked'] = bool(new_data.get('param_locked'))
                    if (
                        (_is_cfswing01_plan(strategy_name) or _is_cfswing02_plan(strategy_name))
                        and 'auto_close_orders_paused' in new_data
                    ):
                        new_slot['auto_close_orders_paused'] = bool(
                            new_data.get('auto_close_orders_paused')
                        )
                    if 'isLocked' in new_data:
                        new_slot['isLocked'] = bool(new_data.get('isLocked'))
                    if 'title' in new_data:
                        new_slot['title'] = new_data.get('title')
                    current_slots.append(new_slot)
                    existing_indices.add(idx)
                    created_indices.append(idx)

                if created_indices:
                    current_slots.sort(
                        key=lambda x: (
                            _safe_int(x.get('index')) if _safe_int(x.get('index')) is not None else 10**9
                        )
                    )
                    slot_plan_label = (
                        "CF01"
                        if _is_cfswing01_plan(strategy_name)
                        else "CF02"
                        if _is_cfswing02_plan(strategy_name)
                        else "Plan"
                    )
                    _log_plan_slot_config_update(
                        task,
                        plan_id,
                        f"{slot_plan_label} Slots Auto-Created: {sorted(created_indices)}",
                    )
             
            matched_count = 0
            updated_count = 0
            for s in current_slots:
                current_idx = int(s.get('index', -1))
                if current_idx in update_map:
                    matched_count += 1
                    new_data = update_map[current_idx]
                    slot_changes = []
                    if 'price' in new_data:
                        old_price = s.get('price')
                        new_price = float(new_data['price'])
                        if old_price != new_price:
                            s['price'] = new_price
                            slot_changes.append(f"Price {old_price} -> {new_price}")
                    if 'quota' in new_data:
                        old_quota = s.get('quota')
                        new_quota = float(new_data['quota'])
                        if old_quota != new_quota:
                            s['quota'] = new_quota
                            slot_changes.append(f"Quota {old_quota} -> {new_quota}")
                    for numeric_key in (
                        'sl_price',
                        'rr_ratio',
                        'be_risk_ratio',
                        'sl_ratio',
                        'tp_ratio',
                        'tp_price',
                        'be_ratio',
                    ):
                        if numeric_key in new_data:
                            old_numeric = _coerce_slot_optional_float(s.get(numeric_key))
                            next_numeric = _coerce_slot_optional_float(new_data.get(numeric_key))
                            if not _semantic_value_equal(old_numeric, next_numeric, numeric=True):
                                s[numeric_key] = next_numeric
                                slot_changes.append(f"{numeric_key} {old_numeric} -> {next_numeric}")
                    if 'param_locked' in new_data:
                        old_param_locked = bool(s.get('param_locked', False))
                        new_param_locked = bool(new_data.get('param_locked'))
                        if old_param_locked != new_param_locked:
                            s['param_locked'] = new_param_locked
                            slot_changes.append(f"param_locked {old_param_locked} -> {new_param_locked}")
                    if (
                        (_is_cfswing01_plan(strategy_name) or _is_cfswing02_plan(strategy_name))
                        and 'auto_close_orders_paused' in new_data
                    ):
                        old_auto_close_paused = bool(s.get('auto_close_orders_paused', False))
                        new_auto_close_paused = bool(new_data.get('auto_close_orders_paused'))
                        if old_auto_close_paused != new_auto_close_paused:
                            s['auto_close_orders_paused'] = new_auto_close_paused
                            slot_changes.append(
                                f"auto_close_orders_paused {old_auto_close_paused} -> {new_auto_close_paused}"
                            )
                    if 'isLocked' in new_data:
                        old_locked = s.get('isLocked')
                        new_locked = new_data['isLocked']
                        if old_locked != new_locked:
                            s['isLocked'] = new_locked
                            slot_changes.append(f"isLocked {old_locked} -> {new_locked}")
                    if slot_changes:
                        updated_count += 1
                        _log_plan_slot_config_update(
                            task,
                            plan_id,
                            f"Slot #{current_idx} Updated: " + ", ".join(slot_changes),
                        )

            if updated_count <= 0 and matched_count == 0:
                _log_plan_slot_config_update(
                    task,
                    plan_id,
                    f"Received slots data but matched 0 slots. (Ids: {list(update_map.keys())})",
                    icon=fi18n('ui.backend.text.module_plan_update_plan_params_016'),
                )
    
    update_count = 0
    child_assignments = []

    if payload.child_updates:
        child_assignments = []
        for update_item in payload.child_updates:
            if not isinstance(update_item, dict):
                continue
            target_tid = str(update_item.get('task_id') or '').strip()
            target_params = update_item.get('params', {})
            slot_index = _safe_int(update_item.get('slot_index'))

            if (
                str(task.get('status') or '').upper() == 'DRAFT'
                and isinstance(target_params, dict)
                and slot_index is not None
            ):
                result = module_plan_draft.upsert_draft_child(
                    plan_id=plan_id,
                    slot_index=slot_index,
                    task_payload=target_params,
                )
                child_assignments.append(
                    {
                        "slot_index": slot_index,
                        "task_id": result.get("task_id"),
                    }
                )
                update_count += 1
                continue

            if (
                str(task.get('status') or '').upper() not in {"DRAFT"}
                and str(task.get('status') or '').upper() not in TERMINAL_TASK_STATUSES
                and isinstance(target_params, dict)
                and slot_index is not None
            ):
                dispatch_result = await dispatch_plan_child(
                    plan_id,
                    SimpleNamespace(
                        slot_index=slot_index,
                        strategy_config=target_params,
                        requested_child_id=target_tid or target_params.get("task_id"),
                    ),
                    background_tasks,
                )
                child_assignments.append(
                    {
                        "slot_index": slot_index,
                        "task_id": dispatch_result.get("child_id"),
                        "dispatch": dispatch_result,
                    }
                )
                update_count += 1
                continue

            if target_tid and target_tid in ACTIVE_TASKS and isinstance(target_params, dict):
                if 'params' not in ACTIVE_TASKS[target_tid]:
                    ACTIVE_TASKS[target_tid]['params'] = {}
                changed = False
                for k, v in target_params.items():
                    old_v = ACTIVE_TASKS[target_tid]['params'].get(k)
                    if old_v != v:
                        ACTIVE_TASKS[target_tid]['params'][k] = v
                        changed = True
                if changed:
                    parent_id = ACTIVE_TASKS[target_tid].get('parent_id')
                    if parent_id and parent_id in ACTIVE_TASKS:
                        _sync_child_task_tray(parent_id, target_tid)
                    update_count += 1

        if child_assignments:
            response = _build_plan_response(plan_id)
            response["child_assignments"] = child_assignments
            if affected_draft_plan_ids:
                response["affected_draft_plans"] = [
                    ACTIVE_TASKS[item_id]
                    for item_id in affected_draft_plan_ids
                    if isinstance(ACTIVE_TASKS.get(item_id), dict)
                ]
            return response

    if payload.child_deletes:
        for delete_item in payload.child_deletes:
            if not isinstance(delete_item, dict):
                continue
            target_tid = str(delete_item.get('task_id') or '').strip()
            if not target_tid:
                continue
            if _delete_plan_child_record(plan_id=plan_id, child_task_id=target_tid):
                _print_plan_scoped(plan_id, task, fi18n('ui.backend.text.module_plan_update_plan_params_017', {'p0': str(target_tid)}))
                update_count += 1

    if update_count > 0:
        _log_plan_param_update(task, plan_id, fi18n('ui.backend.text.module_plan_update_plan_params_018', {'p0': str(update_count)}))

    response = _build_plan_response(plan_id)
    if affected_draft_plan_ids:
        response["affected_draft_plans"] = [
            ACTIVE_TASKS[item_id]
            for item_id in affected_draft_plan_ids
            if isinstance(ACTIVE_TASKS.get(item_id), dict)
        ]
    module_history_records.persist_snapshot(ACTIVE_TASKS, force=True)
    return response


async def remove_plan_slot(plan_id: str, slot_index: int):
    if plan_id not in ACTIVE_TASKS:
        raise HTTPException(404, "Plan not found")

    target_slot_index = _safe_int(slot_index)
    if target_slot_index is None or target_slot_index < 0:
        raise HTTPException(400, "Invalid slot index")

    task = ACTIVE_TASKS[plan_id]
    plan_state = task.get("plan_state")
    if not isinstance(plan_state, dict):
        task["plan_state"] = {}
        plan_state = task["plan_state"]

    current_slots = plan_state.get("slots")
    if not isinstance(current_slots, list):
        current_slots = []
        plan_state["slots"] = current_slots

    next_slots = [
        slot
        for slot in current_slots
        if _safe_int((slot or {}).get("index")) != target_slot_index
    ]
    removed_slot_count = len(current_slots) - len(next_slots)
    if removed_slot_count > 0:
        plan_state["slots"] = next_slots

    removed_slot_state_count = 0
    slot_states = plan_state.get("slots_data")
    if isinstance(slot_states, dict):
        removable_keys = [
            key for key in list(slot_states.keys()) if _safe_int(key) == target_slot_index
        ]
        for key in removable_keys:
            slot_states.pop(key, None)
        removed_slot_state_count = len(removable_keys)

    removed_tray_count = 0
    trays = plan_state.get(TRAY_PLAN_STATE_KEY)
    if isinstance(trays, list):
        next_trays = [
            tray for tray in trays if _safe_int((tray or {}).get("s")) != target_slot_index
        ]
        removed_tray_count = len(trays) - len(next_trays)
        plan_state[TRAY_PLAN_STATE_KEY] = next_trays

    removed_child_ids = []
    now_iso = datetime.now(timezone.utc).isoformat()
    for child_id, child_task in list(ACTIVE_TASKS.items()):
        if child_task.get("parent_id") != plan_id:
            continue
        child_params = child_task.get("params")
        if not isinstance(child_params, dict):
            child_params = {}
        if _safe_int(child_params.get("_si")) != target_slot_index:
            continue

        if child_id in CANCELLATION_EVENTS:
            CANCELLATION_EVENTS[child_id].set()

        child_status = str(child_task.get("status") or "").upper()
        if child_status not in TERMINAL_TASK_STATUSES:
            child_task["status"] = "CANCELLED"
            child_task["end_time"] = now_iso

        removed_child_ids.append(child_id)

    for child_id in removed_child_ids:
        CANCELLATION_EVENTS.pop(child_id, None)
        ACTIVE_TASKS.pop(child_id, None)

    _log_plan_param_update(
        task,
        plan_id,
        (
            f"Slot #{target_slot_index} Deleted: "
            f"slots={removed_slot_count}, "
            f"slot_states={removed_slot_state_count}, "
            f"trays={removed_tray_count}, "
            f"children={len(removed_child_ids)}"
        ),
        icon=fi18n('ui.backend.text.module_plan_remove_plan_slot_001'),
    )
    module_history_records.persist_snapshot(ACTIVE_TASKS, force=True)

    return {
        "status": "success",
        "slot_index": target_slot_index,
        "removed_slots": removed_slot_count,
        "removed_slot_states": removed_slot_state_count,
        "removed_trays": removed_tray_count,
        "removed_children": len(removed_child_ids),
    }


async def delete_plan_record_api(plan_id: str):
    if plan_id not in ACTIVE_TASKS:
        return {
            "status": "success",
            "plan_id": plan_id,
            "removed_children": 0,
            "already_absent": True,
            "affected_draft_plans": [],
        }

    task = ACTIVE_TASKS[plan_id]
    strategy_name = str(task.get("strategy_name") or "").strip()
    if not strategy_name.startswith("plan_"):
        raise HTTPException(400, "Not a plan")

    status_upper = str(task.get("status") or "").upper()
    if status_upper != "DRAFT" and status_upper not in TERMINAL_TASK_STATUSES:
        raise HTTPException(400, "Only terminal or draft plan records can be deleted")

    child_ids: List[str] = []
    active_child_refs: List[str] = []
    for child_id, child_task in list(ACTIVE_TASKS.items()):
        if child_task.get("parent_id") != plan_id:
            continue
        child_ids.append(child_id)
        child_status = str(child_task.get("status") or "").upper()
        if status_upper != "DRAFT" and child_status not in TERMINAL_TASK_STATUSES:
            active_child_refs.append(f"{child_id}:{child_status}")

    if active_child_refs:
        raise HTTPException(
            400,
            "Plan still has active child tasks: " + ", ".join(active_child_refs[:6]),
        )

    module_history_processes.ensure_records_ready_before_delete([plan_id, *child_ids], ACTIVE_TASKS)

    if status_upper == "DRAFT":
        _print_plan_scoped(plan_id, task, fi18n('ui.backend.text.module_plan_delete_plan_record_api_001'))

    affected_draft_plan_ids = []
    if status_upper == "DRAFT" and _is_supported_prereq_plan_strategy(strategy_name):
        affected_draft_plan_ids = _collect_draft_prereq_descendants(plan_id)

    for child_id in child_ids:
        CANCELLATION_EVENTS.pop(child_id, None)
        ACTIVE_TASKS.pop(child_id, None)

    CANCELLATION_EVENTS.pop(plan_id, None)
    ACTIVE_TASKS.pop(plan_id, None)
    module_runtime._register_deleted_record_tombstones([plan_id, *child_ids])

    affected_draft_plans: List[Dict[str, Any]] = []
    for affected_plan_id in affected_draft_plan_ids:
        target_task = ACTIVE_TASKS.get(affected_plan_id)
        if not isinstance(target_task, dict):
            continue
        touched_ids = _rebuild_draft_plan_dependency_chain(
            affected_plan_id,
            detach_from_missing_parent=True,
        )
        if not touched_ids and str(target_task.get("status") or "").upper() != "DRAFT":
            continue
        export_plan_trays_to_plan_state(ACTIVE_TASKS, affected_plan_id)
        affected_draft_plans.append(target_task)

    module_history_records.persist_snapshot(ACTIVE_TASKS, force=True)

    return {
        "status": "success",
        "plan_id": plan_id,
        "removed_children": len(child_ids),
        "affected_draft_plans": affected_draft_plans,
    }


async def finalize_scaled_plan(plan_id: str):
    if plan_id not in ACTIVE_TASKS:
        raise HTTPException(404, "Plan not found")

    task = ACTIVE_TASKS[plan_id]
    if task.get("strategy_name") != "plan_both_Scaled":
        raise HTTPException(400, "Only Scaled plan supports finalize action")

    from plans.plan_both_Scaled import request_finalize
    return request_finalize(plan_id, ACTIVE_TASKS, CANCELLATION_EVENTS)


async def finalize_gc_plan(plan_id: str):
    if plan_id not in ACTIVE_TASKS:
        raise HTTPException(404, "Plan not found")

    task = ACTIVE_TASKS[plan_id]
    if task.get("strategy_name") != "plan_both_gc":
        raise HTTPException(400, "Only GC plan supports finalize action")
    if is_plan_stopping(task, CANCELLATION_EVENTS.get(plan_id)):
        raise HTTPException(400, fi18n('ui.backend.text.plan_finalize_unavailable'))

    current_status = str(task.get("status") or "").upper()
    if current_status not in {"RUNNING", "WAITING", "PENDING", "PAUSED", "SETTLING"}:
        raise HTTPException(400, "GC finalize is not currently available")

    children = []
    for cid, child in ACTIVE_TASKS.items():
        if child.get("parent_id") == plan_id:
            children.append((cid, child))

    if not children:
        raise HTTPException(400, "GC finalize requires at least one child task")

    non_terminal = []
    for cid, child in children:
        status_upper = str(child.get("status") or "").upper()
        if status_upper not in TERMINAL_TASK_STATUSES:
            non_terminal.append((cid, status_upper))

    if non_terminal:
        detail = ", ".join([f"{cid}:{st}" for cid, st in non_terminal[:6]])
        raise HTTPException(400, f"Not all child tasks are terminal: {detail}")

    completed_children = 0
    partial_children = 0
    cancelled_children = 0
    failed_children = 0
    for _, child in children:
        status_upper = str(child.get("status") or "").upper()
        if status_upper == "COMPLETED":
            completed_children += 1
        elif status_upper == "PARTIAL":
            partial_children += 1
        elif status_upper == "CANCELLED":
            cancelled_children += 1
        elif status_upper == "FAILED":
            failed_children += 1

    now_iso = datetime.now(timezone.utc).isoformat()
    task["status"] = "COMPLETED"
    task["end_time"] = now_iso
    if task.get("error"):
        task["error"] = None

    if plan_id in CANCELLATION_EVENTS:
        CANCELLATION_EVENTS[plan_id].set()

    export_plan_trays_to_plan_state(ACTIVE_TASKS, plan_id)
    _log_plan_param_update(
        task,
        plan_id,
        (
            fi18n('ui.backend.text.module_plan_finalize_gc_plan_001', {'p0': str(completed_children), 'p1': str(partial_children), 'p2': str(cancelled_children), 'p3': str(failed_children), 'p4': str(len(children))})
        ),
    )

    return {
        "status": "success",
        "final_status": "COMPLETED",
        "completed_children": completed_children,
        "partial_children": partial_children,
        "cancelled_children": cancelled_children,
        "failed_children": failed_children,
        "total_children": len(children),
    }

async def dispatch_plan_child(
    plan_id: str,
    payload: Any,
    background_tasks: Optional[BackgroundTasks] = None,
    *,
    release_waiting: bool = False,
):
    if plan_id not in ACTIVE_TASKS: raise HTTPException(404, "Plan not found")
    parent_task = ACTIVE_TASKS[plan_id]
    if not parent_task['strategy_name'].startswith('plan_'): raise HTTPException(400, "Not a plan")
    if is_plan_stopping(parent_task, CANCELLATION_EVENTS.get(plan_id)):
        raise HTTPException(400, fi18n('ui.backend.text.plan_stopping_dispatch_rejected'))
    
    try:
        plan_module = importlib.import_module(f"plans.{parent_task['strategy_name']}")
        dispatch_config = payload.strategy_config.copy() if isinstance(payload.strategy_config, dict) else {}
        parent_feed_mode = resolve_feed_mode_from_params(
            parent_task.get("params", {}),
            fallback=get_default_feed_mode(),
        )
        set_feed_mode_fields(dispatch_config, parent_feed_mode)
        normalize_child_tray_params(
            parent_task['strategy_name'],
            dispatch_config,
            default_slot_index=payload.slot_index,
            parent_plan_params=parent_task.get("params", {}) or {},
        )
        queue_hook = getattr(plan_module, "should_queue_child", None)
        queued = not release_waiting and callable(queue_hook) and queue_hook(parent_task, dispatch_config)
        child_status = "WAITING_DISPATCH" if queued else "PENDING"
        
        async def launcher(strategy_name, params, parent_id):
            if is_plan_stopping(parent_task, CANCELLATION_EVENTS.get(parent_id)):
                raise HTTPException(400, fi18n('ui.backend.text.plan_stopping_dispatch_rejected'))
            requested_child_id = str(payload.requested_child_id or '').strip()
            tray_slot_index = _safe_int(params.get("_si"))
            tray_task_index = _safe_int(params.get("_ti"))
            tray_kind = str(params.get("_tk") or "").strip()
            if tray_slot_index is not None and tray_task_index is not None and tray_kind:
                try:
                    assert_tray_can_accept_task_by_meta(
                        ACTIVE_TASKS,
                        parent_id,
                        tray_slot_index,
                        tray_task_index,
                        tray_kind,
                    )
                except TrayFilledReuseError as exc:
                    raise HTTPException(
                        status_code=400,
                        detail=fi18n("ui.backend.text.plan_child_tray_filled_cannot_reuse"),
                    ) from exc
            if not requested_child_id:
                requested_child_id = (
                    _find_existing_child_by_tray_meta(
                        parent_id,
                        slot_index=tray_slot_index,
                        task_index=tray_task_index,
                        tray_kind=tray_kind,
                    )
                    or ""
                )
            from strategies.alert_modules.webhook_reservations import prepare_plan_submission, finish_plan_submission
            requested_child_id = prepare_plan_submission(strategy_name, params, requested_child_id)
            existing_child = ACTIVE_TASKS.get(requested_child_id) if requested_child_id else None
            if isinstance(existing_child, dict):
                if existing_child.get("parent_id") != parent_id:
                    raise HTTPException(400, "requested_child_id parent mismatch")
                existing_status = existing_child.get("status")
                if (
                    release_waiting and existing_status != "WAITING_DISPATCH"
                    or queued and existing_status not in {"WAITING_DISPATCH", *TERMINAL_TASK_STATUSES}
                ):
                    raise HTTPException(400, detail={"code": "child_not_waiting"})
                normalized_params = params.copy() if isinstance(params, dict) else {}
                set_feed_mode_fields(normalized_params, parent_feed_mode)
                normalize_child_tray_params(
                    parent_task['strategy_name'],
                    normalized_params,
                    default_slot_index=payload.slot_index,
                    parent_plan_params=parent_task.get("params", {}) or {},
                )
                finish_plan_submission(strategy_name, normalized_params)
                existing_child["strategy_name"] = strategy_name
                existing_child["status"] = child_status
                existing_child["params"] = normalized_params
                existing_child["progress"] = fi18n(
                    "ui.backend.text.draft_child_task_saved" if queued else "ui.backend.text.child_task_initializing"
                )
                existing_child["error"] = None
                existing_child["parent_id"] = parent_id
                if queued:
                    existing_child["_draft_child"] = True
                    existing_child["start_time"] = None
                    existing_child["end_time"] = None
                elif requested_child_id not in CANCELLATION_EVENTS:
                    CANCELLATION_EVENTS[requested_child_id] = asyncio.Event()
                _sync_child_task_tray(parent_id, requested_child_id, default_slot_index=payload.slot_index)
                parent_task_for_log = ACTIVE_TASKS.get(parent_id)
                if isinstance(parent_task_for_log, dict):
                    _log_plan_slot_config_update(
                        parent_task_for_log,
                        parent_id,
                        (
                            fi18n('ui.backend.text.module_plan_launcher_001', {'p0': str(tray_slot_index), 'p1': str(tray_task_index), 'p2': str(tray_kind), 'p3': str(requested_child_id)})
                        ),
                        icon=fi18n('ui.backend.text.module_plan_launcher_002'),
                    )
                if not queued:
                    asyncio.create_task(
                        run_strategy_wrapper(
                            requested_child_id,
                            strategy_name,
                            normalized_params,
                            parent_id,
                        )
                    )
                return requested_child_id
            try:
                child_id = consume_requested_record_id(
                    requested_child_id,
                    suffix="t",
                    occupied_ids=ACTIVE_TASKS.keys(),
                )
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc
            normalized_params = params.copy() if isinstance(params, dict) else {}
            set_feed_mode_fields(normalized_params, parent_feed_mode)
            normalize_child_tray_params(
                parent_task['strategy_name'],
                normalized_params,
                default_slot_index=payload.slot_index,
                parent_plan_params=parent_task.get("params", {}) or {},
            )
            finish_plan_submission(strategy_name, normalized_params)
            ACTIVE_TASKS[child_id] = {
                "task_id": child_id, "strategy_name": strategy_name, "status": child_status,
                "params": normalized_params,
                "progress": fi18n("ui.backend.text.draft_child_task_saved" if queued else "ui.backend.text.child_task_initializing"),
                "error": None,
                "creation_time": datetime.now(timezone.utc).isoformat(),
                "parent_id": parent_id
            }
            if queued:
                ACTIVE_TASKS[child_id]["_draft_child"] = True
            else:
                CANCELLATION_EVENTS[child_id] = asyncio.Event()
            _sync_child_task_tray(parent_id, child_id, default_slot_index=payload.slot_index)
            parent_task_for_log = ACTIVE_TASKS.get(parent_id)
            if isinstance(parent_task_for_log, dict):
                _log_plan_slot_config_update(
                    parent_task_for_log,
                    parent_id,
                    (
                        fi18n('ui.backend.text.module_plan_launcher_003', {'p0': str(tray_slot_index), 'p1': str(tray_task_index), 'p2': str(tray_kind), 'p3': str(child_id)})
                    ),
                    icon=fi18n('ui.backend.text.module_plan_launcher_002'),
                )
            if not queued:
                asyncio.create_task(
                    run_strategy_wrapper(
                        child_id,
                        strategy_name,
                        normalized_params,
                        parent_id,
                    )
                )
            return child_id

        result = await plan_module.dispatch_child_task(
            parent_task_id=plan_id,
            tasks_db=ACTIVE_TASKS,
            slot_index=payload.slot_index,
            strategy_config=dispatch_config,
            launcher_callback=launcher
        )
        
        if result.get("status") == "error":
             raise HTTPException(400, result.get("msg"))

        child_id = result.get("child_id")
        if child_id and child_id in ACTIVE_TASKS:
            _sync_child_task_tray(plan_id, child_id, default_slot_index=payload.slot_index)
            result["child_status"] = ACTIVE_TASKS[child_id]["status"]
             
        return result

    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(500, str(e))


def _collect_waiting_plan_children(plan_id: str) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for child_id, child_task in list(ACTIVE_TASKS.items()):
        if not isinstance(child_task, dict):
            continue
        if child_task.get("parent_id") != plan_id:
            continue
        child_status = str(child_task.get("status") or "").strip().upper()
        if child_status not in WAITING_CHILD_DISPATCH_STATUSES:
            continue
        child_params = child_task.get("params")
        if not isinstance(child_params, dict):
            continue
        slot_index = _safe_int(child_params.get("_si"))
        if slot_index is None:
            continue
        strategy_name = str(child_task.get("strategy_name") or child_params.get("strategy_name") or "").strip()
        if not strategy_name or strategy_name.startswith("plan_"):
            continue
        task_index = _safe_int(child_params.get("_ti"))
        items.append(
            {
                "child_id": str(child_id),
                "slot_index": slot_index,
                "task_index": task_index if task_index is not None else 0,
                "strategy_name": strategy_name,
                "params": child_params,
                "creation_time": child_task.get("creation_time") or "",
            }
        )

    items.sort(
        key=lambda item: (
            item["slot_index"],
            item["task_index"],
            item["creation_time"],
            item["child_id"],
        )
    )
    return items


async def dispatch_waiting_plan_children(
    plan_id: str,
    background_tasks: Optional[BackgroundTasks] = None,
    *,
    slot_index: Optional[int] = None,
    manual: bool = False,
) -> Dict[str, Any]:
    if plan_id not in ACTIVE_TASKS:
        raise HTTPException(404, "Plan not found")

    parent_task = ACTIVE_TASKS[plan_id]
    plan_module = importlib.import_module(f"plans.{parent_task['strategy_name']}")
    auto_hook = getattr(plan_module, "can_auto_dispatch_children", None)
    if not manual and callable(auto_hook) and not auto_hook(parent_task, slot_index):
        return {"dispatch_count": 0, "dispatched_children": []}

    dispatched_children: List[Dict[str, Any]] = []
    for item in _collect_waiting_plan_children(plan_id):
        if slot_index is not None and item["slot_index"] != slot_index:
            continue
        if not manual and callable(auto_hook) and not auto_hook(parent_task, item["slot_index"]):
            continue
        if ACTIVE_TASKS[item["child_id"]].get("status") != "WAITING_DISPATCH":
            continue
        child_params = dict(item["params"] or {})
        child_params["strategy_name"] = item["strategy_name"]
        result = await dispatch_plan_child(
            plan_id,
            SimpleNamespace(
                slot_index=item["slot_index"],
                strategy_config=child_params,
                requested_child_id=item["child_id"],
            ),
            background_tasks,
            release_waiting=True,
        )
        dispatched_children.append(
            {
                "slot_index": item["slot_index"],
                "task_index": item["task_index"],
                "task_id": result.get("child_id") or item["child_id"],
                "dispatch": result,
            }
        )

    return {
        "dispatch_count": len(dispatched_children),
        "dispatched_children": dispatched_children,
    }


async def dispatch_plan_slot(plan_id: str, slot_index: int):
    parent_task = ACTIVE_TASKS.get(plan_id)
    if not isinstance(parent_task, dict):
        raise HTTPException(404, "Plan not found")
    plan_module = importlib.import_module(f"plans.{parent_task['strategy_name']}")
    handler = getattr(plan_module, "dispatch_slot_children", None)
    if not callable(handler):
        raise HTTPException(400, detail={"code": "unsupported_plan"})
    result = await handler(
        parent_task=parent_task,
        slot_index=slot_index,
        dispatch_callback=lambda: dispatch_waiting_plan_children(
            plan_id, slot_index=slot_index, manual=True,
        ),
    )
    return {**_build_plan_response(plan_id), **result}

