from main_app.log_text import log_message
from exchanges.core.auth_failure import ExchangeAuthFailure
import asyncio
import traceback
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n
from plans.PlanTray import TRAY_KIND_GC
from plans.terminal_control import finish_plan, is_plan_stopping, request_prerequisite_stop
from plans.manual_slot_dispatch import (
    can_auto_dispatch_children,
    should_queue_child,
    dispatch_slot_children,
    dispatch_ready_children,
)
from plans.prereq_activation_control import (
    consume_skip_external_activation,
    has_non_blank_prereq,
    request_skip_external_activation,
)
from plans.plan_both_handoff import (
    DEFAULT_PREREQ_CONDITION,
    PLAN_TERMINAL_STATUSES,
    evaluate_handoff_prereq_condition,
    normalize_prereq_condition as normalize_handoff_prereq_condition,
    normalize_prereq_condition_value,
    _set_prereq_trigger,
)

PREREQ_BLANK_MARKERS = {"NONE", "", "null", "undefined"}
PREREQ_LIVE_STATUSES = {'EX_WAITING', "RUNNING", "WAITING", "PENDING", "PAUSED", "SETTLING"}
PREREQ_PLAN_TYPES = {"plan_both_handoff", "plan_both_gc"}
TASK_TERMINAL_STATUSES = {"COMPLETED", "CANCELLED", "FAILED", "PARTIAL"}
TASK_ACTIVE_STATUSES = {'EX_WAITING', "RUNNING", "WAITING", "PENDING", "PAUSED", "SETTLING"}


@dataclass
class GcContext:
    task_id: str
    tasks_db: Dict[str, Any]
    kwargs: Dict[str, Any]
    prereq_id: Optional[str]
    prereq_condition: str
    prereq_alias: Optional[str]


def _log(task_id: str, message: str) -> None:
    dlog(f"GC-{task_id}", message)


on_prerequisite_stopped = request_prerequisite_stop


def can_skip_external_activation(task: Dict[str, Any], tasks_db: Dict[str, Any]) -> tuple[bool, str]:
    if str(task.get("status") or "").upper() != "WAITING":
        return False, fi18n("ui.backend.text.external_activation_status_requires_waiting")
    params = task.get("params", {}) or {}
    if not has_non_blank_prereq(params):
        return False, fi18n("ui.backend.text.external_activation_prereq_required")
    return True, fi18n("ui.backend.text.external_activation_can_skip")


def apply_skip_external_activation(task: Dict[str, Any], tasks_db: Dict[str, Any]) -> tuple[int, str]:
    request_skip_external_activation(task)
    return 1, fi18n("ui.backend.text.skip_external_activation_command_sent")


def _to_int(value: Any, default: Optional[int] = None) -> Optional[int]:
    try:
        return int(value)
    except Exception:
        return default


def _normalize_prereq_id(raw: Any) -> Optional[str]:
    if raw is None:
        return None
    val = str(raw).strip()
    if val in PREREQ_BLANK_MARKERS:
        return None
    return val


def _detect_prereq_wait_cycle(ctx_task_id: str, current_prereq_id: str, prereq_task: Optional[Dict[str, Any]]) -> str:
    current_task_id = str(ctx_task_id or "").strip()
    prereq_task_id = str(current_prereq_id or "").strip()
    if not current_task_id or not prereq_task_id:
        return ""
    if prereq_task_id == current_task_id:
        return fi18n('ui.backend.text.plan_both_gc_detect_prereq_wait_cycle_001')
    if not isinstance(prereq_task, dict):
        return ""

    prereq_params = prereq_task.get("params", {}) or {}
    if not isinstance(prereq_params, dict):
        prereq_params = {}
    prereq_backref = _normalize_prereq_id(prereq_params.get("prereq_id"))
    prereq_status = str(prereq_task.get("status") or "").upper()
    if prereq_backref == current_task_id and prereq_status in PREREQ_LIVE_STATUSES:
        return fi18n('ui.backend.text.plan_both_gc_detect_prereq_wait_cycle_002', {'p0': str(current_task_id[:6]), 'p1': str(prereq_task_id[:6])})
    return ""


def normalize_prereq_condition(
    task: Dict[str, Any],
    tasks_db: Dict[str, Any],
    raw_condition: Any,
    prereq_id: Any = None,
) -> str:
    return normalize_handoff_prereq_condition(task, tasks_db, raw_condition, prereq_id)


def _ensure_plan_state_structure(task: Dict[str, Any]) -> Dict[str, Any]:
    plan_state = task.get("plan_state")
    if not isinstance(plan_state, dict):
        plan_state = {}
        task["plan_state"] = plan_state

    raw_slots = plan_state.get("slots")
    slots: List[Dict[str, Any]] = []
    if isinstance(raw_slots, list):
        for raw in raw_slots:
            if not isinstance(raw, dict):
                continue
            slot_idx = _to_int(raw.get("index"), None)
            if slot_idx is None or slot_idx <= 0:
                continue
            slots.append(
                {
                    "index": slot_idx,
                    "status": str(raw.get("status") or "WAITING_CONFIG"),
                    "title": raw.get("title"),
                    "role": str(raw.get("role") or "GENERIC"),
                    "isLocked": False,
                    "autoDispatch": raw.get("autoDispatch") is True,
                    "child_task_ids": list(raw.get("child_task_ids") or []),
                }
            )
    if not slots:
        slots = [
            {
                "index": 1,
                "status": "WAITING_CONFIG",
                "title": None,
                "role": "GENERIC",
                "isLocked": False,
                "child_task_ids": [],
            }
        ]
    slots.sort(key=lambda item: item["index"])
    plan_state["slots"] = slots
    plan_state.setdefault("graph_meta", {"node_type": "GC", "version": 1})
    return plan_state


def _ensure_slot(plan_state: Dict[str, Any], slot_index: int) -> Dict[str, Any]:
    slots = plan_state.get("slots", [])
    for slot in slots:
        if _to_int(slot.get("index"), -1) == slot_index:
            return slot
    created = {
        "index": slot_index,
        "status": "WAITING_CONFIG",
        "title": None,
        "role": "GENERIC",
        "isLocked": False,
        "child_task_ids": [],
    }
    slots.append(created)
    slots.sort(key=lambda item: _to_int(item.get("index"), 999999) or 999999)
    plan_state["slots"] = slots
    return created


def before_update_plan_params(
    *, parent_task, tasks_db, payload, payload_updates, cancellation_events,
) -> None:
    if payload.slots is None:
        return
    plan_state = parent_task.setdefault("plan_state", {})
    plan_state.setdefault("slots", [])
    # 仓位配置与卡槽绑定分别保存；新增仓位必须先进入计划状态。
    for slot_data in payload.slots:
        slot_index = _to_int(slot_data.get("index"), None)
        if slot_index is not None and slot_index > 0:
            _ensure_slot(plan_state, slot_index)


def _set_gc_waiting_lock(child_task: Dict[str, Any], reason: str = "PLAN_PREREQ") -> bool:
    if not isinstance(child_task, dict):
        return False
    params = child_task.get("params")
    if not isinstance(params, dict):
        params = {}
        child_task["params"] = params
    changed = False
    if params.get("_gc_waiting") is not True:
        params["_gc_waiting"] = True
        changed = True
    if str(params.get("_gc_wait_reason") or "") != reason:
        params["_gc_wait_reason"] = reason
        changed = True
    return changed


def _lock_active_children_for_parent_waiting(parent_task_id: str, tasks_db: Dict[str, Any]) -> int:
    locked_count = 0
    for _, child in tasks_db.items():
        if not isinstance(child, dict):
            continue
        if child.get("parent_id") != parent_task_id:
            continue
        child_status = str(child.get("status") or "").upper()
        if child_status in TASK_TERMINAL_STATUSES:
            continue

        if child_status == "EX_WAITING":
            # Local prerequisites must not relock an exchange-submitted order into WAITING.
            continue
        changed = _set_gc_waiting_lock(child, reason="PLAN_PREREQ")
        if child_status in TASK_ACTIVE_STATUSES or child_status in {"PENDING", "WAITING"}:
            if child_status != "WAITING":
                child["status"] = "WAITING"
                changed = True
            child["progress"] = fi18n('ui.backend.text.plan_both_gc_lock_active_children_for_parent_waiting_001')
            changed = True

        if changed:
            locked_count += 1
    return locked_count


def _unlock_children_after_plan_unlocked(parent_task_id: str, tasks_db: Dict[str, Any]) -> int:
    unlocked_count = 0
    for _, child in tasks_db.items():
        if not isinstance(child, dict):
            continue
        if child.get("parent_id") != parent_task_id:
            continue
        child_status = str(child.get("status") or "").upper()
        if child_status in TASK_TERMINAL_STATUSES:
            continue

        params = child.get("params")
        if not isinstance(params, dict):
            continue
        if params.get("_gc_waiting") is not True:
            continue

        params["_gc_waiting"] = False
        params.pop("_gc_wait_reason", None)
        child["params"] = params

        if child_status in {"WAITING", "PENDING"}:
            child["status"] = "RUNNING"
        child["progress"] = fi18n('ui.backend.text.plan_both_gc_unlock_children_after_plan_unlocked_001')
        unlocked_count += 1
    return unlocked_count


async def _wait_for_prerequisite(ctx: GcContext, cancel_event: asyncio.Event) -> bool:
    task = ctx.tasks_db[ctx.task_id]
    if not ctx.prereq_id:
        task["status"] = "RUNNING"
        task["progress"] = fi18n('ui.backend.text.plan_both_gc_wait_for_prerequisite_001')
        return True

    task["status"] = "WAITING"
    _log(ctx.task_id, log_message('plans_plan_both_gc.wait_for_prerequisite_05', f"{ctx.prereq_id}"))

    while not cancel_event.is_set():
        current_status = str(task.get("status") or "").upper()
        if current_status in {"FAILED", "CANCELLED"}:
            return False

        current_params = task.get("params", {})
        if not isinstance(current_params, dict):
            current_params = {}

        if consume_skip_external_activation(task):
            task["status"] = "RUNNING"
            task["progress"] = fi18n("ui.backend.text.skip_external_activation_started")
            task["error"] = None
            _log(ctx.task_id, log_message('plans_plan_both_gc.wait_for_prerequisite_04'))
            return True

        current_prereq_id = _normalize_prereq_id(
            current_params.get("prereq_id", ctx.prereq_id)
        )
        if not current_prereq_id:
            task["status"] = "RUNNING"
            task["progress"] = fi18n('ui.backend.text.plan_both_gc_wait_for_prerequisite_004')
            _log(ctx.task_id, log_message('plans_plan_both_gc.wait_for_prerequisite_03'))
            return True

        prereq_task = ctx.tasks_db.get(current_prereq_id)
        if not isinstance(prereq_task, dict):
            task["status"] = "WAITING"
            task["progress"] = fi18n('ui.backend.text.plan_both_gc_wait_for_prerequisite_006', {'p0': str(current_prereq_id[:6])})
            await asyncio.sleep(2)
            continue

        cycle_error = _detect_prereq_wait_cycle(ctx.task_id, current_prereq_id, prereq_task)
        if cycle_error:
            await finish_plan(ctx.task_id, ctx.tasks_db, ctx.kwargs.get("global_cancel_map", {}), "FAILED")
            task["error"] = task.get("_prereq_stop_error") or cycle_error
            _log(ctx.task_id, f"❌ {task['error']}")
            return False

        prereq_type = str(prereq_task.get("strategy_name") or "")
        if prereq_type not in PREREQ_PLAN_TYPES:
            await finish_plan(ctx.task_id, ctx.tasks_db, ctx.kwargs.get("global_cancel_map", {}), "FAILED")
            task["error"] = task.get("_prereq_stop_error") or fi18n('ui.backend.text.plan_both_gc_wait_for_prerequisite_008', {'p0': str(prereq_type)})
            _log(ctx.task_id, f"❌ {task['error']}")
            return False

        prereq_status = str(prereq_task.get("status") or "").upper()
        prereq_alias = current_params.get("prereq_alias", current_prereq_id)
        cond = normalize_prereq_condition_value(
            current_params.get("prereq_condition", ctx.prereq_condition)
        )

        if prereq_type == "plan_both_gc":
            if prereq_status == "COMPLETED":
                task["status"] = "RUNNING"
                task["progress"] = fi18n('ui.backend.text.plan_both_gc_wait_for_prerequisite_009')
                task["error"] = None
                _log(ctx.task_id, log_message('plans_plan_both_gc.wait_for_prerequisite_02'))
                _set_prereq_trigger(task, prereq_task, cond, "plan")
                return True

            if prereq_status in PLAN_TERMINAL_STATUSES:
                await finish_plan(ctx.task_id, ctx.tasks_db, ctx.kwargs.get("global_cancel_map", {}), "FAILED")
                task["error"] = task.get("_prereq_stop_error") or fi18n('ui.backend.text.plan_both_gc_wait_for_prerequisite_011', {'p0': str(prereq_status)})
                _log(ctx.task_id, f"❌ {task['error']}")
                return False

            task["status"] = "WAITING"
            task["progress"] = fi18n('ui.backend.text.plan_both_gc_wait_for_prerequisite_012', {'p0': str(prereq_alias), 'p1': str(prereq_status or 'WAITING')})
            await asyncio.sleep(2)
            continue

        handoff_eval, handoff_reason, handoff_source = evaluate_handoff_prereq_condition(
            prereq_task,
            ctx.tasks_db,
            cond,
        )
        if handoff_eval == "TRIGGER":
            task["status"] = "RUNNING"
            task["progress"] = fi18n('ui.backend.text.plan_both_gc_wait_for_prerequisite_009')
            task["error"] = None
            _log(ctx.task_id, log_message('plans_plan_both_gc.wait_for_prerequisite_01', f"{handoff_reason}"))
            _set_prereq_trigger(task, prereq_task, cond, handoff_source or "plan")
            return True
        if handoff_eval == "FAIL":
            await finish_plan(ctx.task_id, ctx.tasks_db, ctx.kwargs.get("global_cancel_map", {}), "FAILED")
            task["error"] = task.get("_prereq_stop_error") or handoff_reason
            _log(ctx.task_id, f"❌ {task['error']}")
            return False

        task["status"] = "WAITING"
        task["progress"] = fi18n('ui.backend.text.plan_both_gc_wait_for_prerequisite_014', {'p0': str(prereq_alias), 'p1': str(handoff_reason)})
        await asyncio.sleep(2)

    return False


def _sync_slot_runtime_status(task: Dict[str, Any], tasks_db: Dict[str, Any]) -> Dict[str, int]:
    plan_state = _ensure_plan_state_structure(task)
    slots = plan_state.get("slots", [])
    parent_id = task.get("task_id")

    total_children = 0
    active_children = 0
    terminal_children = 0
    completed_children = 0
    slot_children: Dict[int, List[Dict[str, Any]]] = {}
    for child_id, child in tasks_db.items():
        if not isinstance(child, dict):
            continue
        if child.get("parent_id") != parent_id:
            continue
        total_children += 1
        st = str(child.get("status") or "").upper()
        if st in TASK_ACTIVE_STATUSES:
            active_children += 1
        if st in TASK_TERMINAL_STATUSES:
            terminal_children += 1
        if st == "COMPLETED":
            completed_children += 1
        params = child.get("params", {}) or {}
        slot_idx = _to_int(params.get("_si"), None)
        if slot_idx is None or slot_idx <= 0:
            slot_idx = 1
        slot_children.setdefault(slot_idx, []).append(child)

    for slot in slots:
        slot_idx = _to_int(slot.get("index"), 1) or 1
        linked_children = slot_children.get(slot_idx, [])
        active_status_count = 0
        terminal_status_count = 0
        completed_status_count = 0
        cancelled_status_count = 0
        failed_status_count = 0
        partial_status_count = 0

        child_ids = []
        for child in linked_children:
            cid = child.get("task_id")
            if cid:
                child_ids.append(cid)
            st = str(child.get("status") or "").upper()
            if st in TASK_ACTIVE_STATUSES:
                active_status_count += 1
            if st in TASK_TERMINAL_STATUSES:
                terminal_status_count += 1
                if st == "COMPLETED":
                    completed_status_count += 1
                elif st == "CANCELLED":
                    cancelled_status_count += 1
                elif st == "FAILED":
                    failed_status_count += 1
                elif st == "PARTIAL":
                    partial_status_count += 1

        slot["child_task_ids"] = child_ids

        if active_status_count > 0:
            slot["status"] = "RUNNING"
        elif terminal_status_count == 0:
            slot["status"] = "WAITING_CONFIG"
        elif terminal_status_count == len(linked_children):
            if completed_status_count == terminal_status_count:
                slot["status"] = "COMPLETED"
            elif completed_status_count > 0 or partial_status_count > 0:
                slot["status"] = "PARTIAL"
            elif cancelled_status_count == terminal_status_count:
                slot["status"] = "CANCELLED"
            else:
                slot["status"] = "FAILED"
        else:
            slot["status"] = "RUNNING"

    return {
        "total_children": total_children,
        "active_children": active_children,
        "terminal_children": terminal_children,
        "completed_children": completed_children,
    }


async def run(task_id: str, tasks_db: dict, cancel_event: asyncio.Event, **kwargs):
    task = tasks_db[task_id]
    if task.get("status") in TASK_TERMINAL_STATUSES:
        return
    if cancel_event.is_set():
        await _finish_cancelled_gc(task_id, tasks_db, kwargs.get("global_cancel_map", {}))
        return
    task["task_id"] = task_id
    task.setdefault("params", {})

    prereq_id = _normalize_prereq_id(kwargs.get("prereq_id"))
    ctx = GcContext(
        task_id=task_id,
        tasks_db=tasks_db,
        kwargs=kwargs,
        prereq_id=prereq_id,
        prereq_condition=normalize_prereq_condition_value(kwargs.get("prereq_condition")),
        prereq_alias=kwargs.get("prereq_alias", prereq_id),
    )
    _ensure_plan_state_structure(task)
    _log(task_id, f"Plan Init | prereq={ctx.prereq_id or 'NONE'}")

    if ctx.prereq_id:
        locked_count = _lock_active_children_for_parent_waiting(task_id, tasks_db)
        if locked_count > 0:
            _log(task_id, log_message('plans_plan_both_gc.run_02', f"{locked_count}"))

    started = await _wait_for_prerequisite(ctx, cancel_event)
    if not started:
        if cancel_event.is_set() and task.get("status") not in TASK_TERMINAL_STATUSES:
            await _finish_cancelled_gc(task_id, tasks_db, kwargs.get("global_cancel_map", {}))
        return

    unlocked_count = _unlock_children_after_plan_unlocked(task_id, tasks_db)
    if unlocked_count > 0:
        _log(task_id, log_message('plans_plan_both_gc.run_01', f"{unlocked_count}"))

    try:
        while not cancel_event.is_set():
            await dispatch_ready_children(task_id)
            summary = _sync_slot_runtime_status(task, tasks_db)
            task.setdefault("realtime_stats", {})
            task["realtime_stats"].update(summary)
            task["progress"] = (
                fi18n('ui.backend.text.plan_both_gc_run_003', {'p0': str(summary['active_children']), 'p1': str(summary['terminal_children']), 'p2': str(summary['total_children'])})
            )
            await asyncio.sleep(1)
    except (Exception, ExchangeAuthFailure) as exc:
        _log(task_id, f"Plan Error: {exc}")
        traceback.print_exc()
        await finish_plan(task_id, tasks_db, kwargs.get("global_cancel_map", {}), "FAILED")
        task["error"] = task.get("_prereq_stop_error") or str(exc)

    if cancel_event.is_set() and task.get("status") not in TASK_TERMINAL_STATUSES:
        await _finish_cancelled_gc(task_id, tasks_db, kwargs.get("global_cancel_map", {}))


async def _finish_cancelled_gc(task_id, tasks_db, cancel_map):
    task = tasks_db[task_id]
    failure = task.get("_prereq_stop_error")
    await finish_plan(task_id, tasks_db, cancel_map, "FAILED" if failure else "CANCELLED")
    if failure:
        task["error"] = failure


async def dispatch_child_task(parent_task_id, tasks_db, slot_index, strategy_config, launcher_callback):
    parent = tasks_db.get(parent_task_id)
    if not isinstance(parent, dict):
        return {"status": "error", "msg": "Parent not found"}

    parent_status = str(parent.get("status") or "").upper()
    if is_plan_stopping(parent):
        return {"status": "error", "msg": fi18n('ui.backend.text.plan_stopping_dispatch_rejected')}

    strategy_name = str((strategy_config or {}).get("strategy_name") or "").strip()
    if not strategy_name:
        return {"status": "error", "msg": "No strategy_name provided"}

    slot_idx = _to_int(slot_index, None)
    if slot_idx is None or slot_idx <= 0:
        return {"status": "error", "msg": "Invalid slot index"}

    plan_state = _ensure_plan_state_structure(parent)
    target_slot = _ensure_slot(plan_state, slot_idx)

    child_params = dict(strategy_config or {})
    child_params["_si"] = slot_idx
    tray_idx = _to_int(child_params.get("_ti"), None)
    if tray_idx is None or tray_idx <= 0:
        existing = target_slot.get("child_task_ids") or []
        tray_idx = len(existing) + 1
    child_params["_ti"] = tray_idx
    child_params["_tk"] = child_params.get("_tk") or TRAY_KIND_GC
    parent_params = parent.get("params", {}) or {}
    parent_prereq_id = _normalize_prereq_id(parent_params.get("prereq_id"))
    is_parent_waiting = parent_status == "WAITING" or (
        parent_status == "PENDING" and parent_prereq_id is not None
    )
    if is_parent_waiting:
        child_params["_gc_waiting"] = True
        child_params["_gc_wait_reason"] = "PLAN_PREREQ"
    else:
        child_params.pop("_gc_waiting", None)
        child_params.pop("_gc_wait_reason", None)

    child_id = await launcher_callback(strategy_name, child_params, parent_task_id)
    child_task = tasks_db.get(child_id)
    is_queued = isinstance(child_task, dict) and child_task.get("status") == "WAITING_DISPATCH"
    if is_parent_waiting and isinstance(child_task, dict) and not is_queued:
        _set_gc_waiting_lock(child_task, reason="PLAN_PREREQ")
        child_task["status"] = "WAITING"
        child_task["progress"] = fi18n('ui.backend.text.plan_both_gc_lock_active_children_for_parent_waiting_001')

    target_slot.setdefault("child_task_ids", [])
    if child_id not in target_slot["child_task_ids"]:
        target_slot["child_task_ids"].append(child_id)
    target_slot["status"] = "WAITING_DISPATCH" if is_queued else ("WAITING" if is_parent_waiting else "PENDING")

    _log(
        parent_task_id,
        f"Slot #{slot_idx} dispatched -> {child_id} ({strategy_name}) [tray={tray_idx}]",
    )
    return {"status": "success", "child_id": child_id}


def validate_update(task: dict, update_payload: dict) -> None:
    if "prereq_id" in update_payload or "prereq_condition" in update_payload:
        status = str(task.get("status") or "").upper()
        if status not in {"DRAFT", "WAITING", "PENDING"}:
            raise ValueError(fi18n('ui.backend.text.plan_both_gc_validate_update_001', {'p0': str(status)}))
