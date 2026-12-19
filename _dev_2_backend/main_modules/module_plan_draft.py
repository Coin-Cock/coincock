"""Draft plan creation, child configuration persistence and in-place startup."""

from __future__ import annotations

from main_app.log_text import log_message
import asyncio
import importlib
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from fastapi import HTTPException

from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules.module_record_id import take_record_id
from plans.PlanTray import (
    TRAY_PLAN_STATE_KEY,
    bind_task,
    export_plan_trays_to_plan_state,
    infer_tray_kind,
    normalize_child_tray_params,
)

ACTIVE_TASKS: Dict[str, Dict[str, Any]] = {}
CANCELLATION_EVENTS: Dict[str, asyncio.Event] = {}


async def _default_run_strategy_wrapper(
    task_id: str,
    strategy_name: str,
    params: Dict[str, Any],
    parent_id: Optional[str] = None,
):
    raise RuntimeError("module_plan_draft runtime not bound: run_strategy_wrapper")


run_strategy_wrapper = _default_run_strategy_wrapper


def set_runtime(
    *,
    active_tasks: Dict[str, Dict[str, Any]],
    cancellation_events: Dict[str, asyncio.Event],
    run_strategy_wrapper_cb: Callable[[str, str, Dict[str, Any], Optional[str]], Any],
):
    global ACTIVE_TASKS, CANCELLATION_EVENTS, run_strategy_wrapper
    ACTIVE_TASKS = active_tasks
    CANCELLATION_EVENTS = cancellation_events
    run_strategy_wrapper = run_strategy_wrapper_cb


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_id(value: Any) -> str:
    return str(value or "").strip()


def _safe_int(value: Any, fallback: Optional[int] = None) -> Optional[int]:
    try:
        return int(value)
    except Exception:
        return fallback


def _is_plan_strategy(strategy_name: Any) -> bool:
    return str(strategy_name or "").strip().startswith("plan_")


def _run_plan_hook(plan_type: Any, hook_name: str, **kwargs) -> Any:
    normalized_plan_type = str(plan_type or "").strip()
    if not _is_plan_strategy(normalized_plan_type):
        return None
    try:
        plan_mod = importlib.import_module(f"plans.{normalized_plan_type}")
    except ImportError:
        return None
    hook = getattr(plan_mod, hook_name, None)
    if callable(hook):
        return hook(**kwargs)
    return None


def _build_plan_scope_tag(plan_type: str, plan_id: str) -> str:
    prefix = (
        str(plan_type or "")
        .replace("plan_both_", "")
        .replace("plan_", "")
        .strip()
        .upper()
        or "PLAN"
    )
    return f"{prefix}-{plan_id}"


def _normalize_slot_payloads(raw_slots: Any) -> List[Dict[str, Any]]:
    if not isinstance(raw_slots, list):
        return []
    result: List[Dict[str, Any]] = []
    for raw_slot in raw_slots:
        if not isinstance(raw_slot, dict):
            continue
        slot_index = _safe_int(raw_slot.get("index"), None)
        if slot_index is None:
            continue
        slot_copy = dict(raw_slot)
        slot_copy["index"] = slot_index
        tasks = raw_slot.get("tasks")
        slot_copy["tasks"] = list(tasks) if isinstance(tasks, list) else []
        result.append(slot_copy)
    result.sort(key=lambda item: item["index"])
    return result


def _build_plan_state_slots(slots: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    plan_slots: List[Dict[str, Any]] = []
    for raw_slot in slots:
        plan_slots.append(
            {
                "index": _safe_int(raw_slot.get("index"), 0) or 0,
                "status": str(raw_slot.get("status") or "WAITING_CONFIG"),
                "title": raw_slot.get("title"),
                "role": raw_slot.get("role"),
                "isLocked": bool(raw_slot.get("isLocked", False)),
                "price": raw_slot.get("price"),
                "quota": raw_slot.get("quota"),
            }
        )
    return plan_slots


def _resolve_child_status_for_draft(task_payload: Dict[str, Any]) -> str:
    raw_status = str(task_payload.get("status") or "").strip().upper()
    if raw_status in {"WAITING_DISPATCH", "WAITING", "PENDING", "PAUSED"}:
        return raw_status
    return "WAITING_DISPATCH"


def _resolve_tray_meta_for_child(
    plan_type: str,
    slot_index: int,
    child_payload: Dict[str, Any],
    *,
    parent_plan_params: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    normalized = dict(child_payload or {})
    normalize_child_tray_params(
        plan_type,
        normalized,
        default_slot_index=slot_index,
        parent_plan_params=parent_plan_params or {},
    )
    tray_kind = normalized.get("_tk")
    if not tray_kind:
        inferred_kind = infer_tray_kind(
            plan_type,
            slot_index,
            normalized,
            parent_plan_params=parent_plan_params or {},
        )
        if inferred_kind:
            normalized["_tk"] = inferred_kind
    normalized["_si"] = _safe_int(normalized.get("_si"), slot_index)
    normalized["_ti"] = _safe_int(normalized.get("_ti"), 0) or 0
    normalized["_tk"] = str(normalized.get("_tk") or "")
    return normalized


def _bind_child_tray_if_possible(
    plan_id: str,
    child_task_id: str,
    child_params: Dict[str, Any],
    child_status: str,
):
    slot_index = _safe_int(child_params.get("_si"), None)
    task_index = _safe_int(child_params.get("_ti"), None)
    tray_kind = str(child_params.get("_tk") or "").strip()
    if slot_index is None or task_index is None or not tray_kind:
        return
    bind_task(
        ACTIVE_TASKS,
        plan_id,
        slot_index,
        task_index,
        tray_kind,
        child_task_id,
        task_status=child_status,
    )


def _create_draft_child_record(
    *,
    plan_id: str,
    plan_type: str,
    plan_params: Dict[str, Any],
    slot_index: int,
    child_payload: Dict[str, Any],
    keep_task_id: Optional[str] = None,
) -> Tuple[str, Dict[str, Any]]:
    strategy_name = str(child_payload.get("strategy_name") or "").strip()
    if not strategy_name or _is_plan_strategy(strategy_name):
        raise HTTPException(status_code=400, detail="Draft child strategy_name invalid")

    _run_plan_hook(
        plan_type,
        "validate_child_configuration",
        parent_task=ACTIVE_TASKS[plan_id],
        child_params=child_payload,
    )

    child_task_id = _normalize_id(keep_task_id)
    normalized_payload = _resolve_tray_meta_for_child(
        plan_type,
        slot_index,
        child_payload,
        parent_plan_params=plan_params,
    )
    child_status = _resolve_child_status_for_draft(normalized_payload)
    from strategies.alert_modules.webhook_reservations import resolve_draft_record_id
    child_task_id = resolve_draft_record_id(
        strategy_name, normalized_payload, child_task_id, ACTIVE_TASKS.keys(),
    )
    if not child_task_id:
        child_task_id = take_record_id("t")
    normalized_payload["task_id"] = child_task_id

    child_record = {
        "task_id": child_task_id,
        "strategy_name": strategy_name,
        "status": child_status,
        "params": normalized_payload,
        "progress": str(child_payload.get("progress") or fi18n("ui.backend.text.draft_child_task_saved")),
        "error": None,
        "creation_time": _now_iso(),
        "start_time": None,
        "end_time": None,
        "parent_id": plan_id,
        "_draft_child": True,
    }
    return child_task_id, child_record


def create_draft_plan(
    *,
    plan_type: str,
    params: Dict[str, Any],
    slots: List[Dict[str, Any]],
    client_create_key: str,
) -> Dict[str, Any]:
    if not _is_plan_strategy(plan_type):
        raise HTTPException(status_code=400, detail="Draft plan type invalid")

    normalized_client_key = _normalize_id(client_create_key)
    if not normalized_client_key:
        raise HTTPException(status_code=400, detail="client_create_key required")

    for existing in ACTIVE_TASKS.values():
        if not isinstance(existing, dict):
            continue
        if str(existing.get("strategy_name") or "") != plan_type:
            continue
        if _normalize_id(existing.get("client_create_key")) == normalized_client_key:
            return build_plan_snapshot(_normalize_id(existing.get("task_id")))

    plan_id = take_record_id("p")
    normalized_params = dict(params or {})
    normalized_slots = _normalize_slot_payloads(slots)

    ACTIVE_TASKS[plan_id] = {
        "task_id": plan_id,
        "strategy_name": plan_type,
        "status": "DRAFT",
        "params": normalized_params,
        "progress": fi18n("ui.backend.text.pending_configuration"),
        "error": None,
        "creation_time": _now_iso(),
        "start_time": None,
        "end_time": None,
        "trigger_signal": False,
        "notifications": {},
        "client_create_key": normalized_client_key,
        "plan_state": {
            "slots": _build_plan_state_slots(normalized_slots),
            TRAY_PLAN_STATE_KEY: [],
        },
    }
    _run_plan_hook(
        plan_type,
        "after_create_draft_plan",
        parent_task=ACTIVE_TASKS[plan_id],
        raw_slots=normalized_slots,
    )
    print(f"[{_build_plan_scope_tag(plan_type, plan_id)}] " + log_message('main_modules_module_plan_draft.create_draft_plan_01'), flush=True)

    child_assignments: List[Dict[str, Any]] = []
    for raw_slot in normalized_slots:
        slot_index = _safe_int(raw_slot.get("index"), None)
        if slot_index is None:
            continue
        for child_payload in raw_slot.get("tasks", []):
            if not isinstance(child_payload, dict):
                continue
            if bool(child_payload.get("isPlaceholder")):
                continue
            child_task_id, child_record = _create_draft_child_record(
                plan_id=plan_id,
                plan_type=plan_type,
                plan_params=normalized_params,
                slot_index=slot_index,
                child_payload=child_payload,
            )
            ACTIVE_TASKS[child_task_id] = child_record
            _bind_child_tray_if_possible(
                plan_id,
                child_task_id,
                child_record["params"],
                child_record["status"],
            )
            child_assignments.append(
                {
                    "slot_index": slot_index,
                    "task_index": _safe_int(child_record["params"].get("_ti"), 0) or 0,
                    "task_id": child_task_id,
                }
            )

    export_plan_trays_to_plan_state(ACTIVE_TASKS, plan_id)
    snapshot = build_plan_snapshot(plan_id)
    snapshot["child_assignments"] = child_assignments
    return snapshot


def build_plan_snapshot(plan_id: str) -> Dict[str, Any]:
    task = ACTIVE_TASKS.get(plan_id)
    if not isinstance(task, dict):
        raise HTTPException(status_code=404, detail="Plan not found")
    return {
        "status": "success",
        "plan": task,
        "plan_id": plan_id,
        "client_create_key": _normalize_id(task.get("client_create_key")),
    }


def _find_existing_child_by_tray(
    plan_id: str,
    slot_index: int,
    task_index: int,
    tray_kind: str,
) -> Optional[str]:
    for child_id, child_task in ACTIVE_TASKS.items():
        if not isinstance(child_task, dict):
            continue
        if child_task.get("parent_id") != plan_id:
            continue
        params = child_task.get("params")
        if not isinstance(params, dict):
            continue
        if _safe_int(params.get("_si"), -1) != slot_index:
            continue
        if _safe_int(params.get("_ti"), -1) != task_index:
            continue
        if str(params.get("_tk") or "") != tray_kind:
            continue
        return child_id
    return None


def upsert_draft_child(
    *,
    plan_id: str,
    slot_index: int,
    task_payload: Dict[str, Any],
) -> Dict[str, Any]:
    plan_task = ACTIVE_TASKS.get(plan_id)
    if not isinstance(plan_task, dict):
        raise HTTPException(status_code=404, detail="Plan not found")
    if str(plan_task.get("status") or "").upper() != "DRAFT":
        raise HTTPException(status_code=400, detail="Only DRAFT plan accepts draft child upsert")

    plan_type = str(plan_task.get("strategy_name") or "")
    plan_params = plan_task.get("params")
    if not isinstance(plan_params, dict):
        plan_params = {}
        plan_task["params"] = plan_params

    normalized_payload = dict(task_payload or {})
    normalized_payload = _resolve_tray_meta_for_child(
        plan_type,
        slot_index,
        normalized_payload,
        parent_plan_params=plan_params,
    )
    task_index = _safe_int(normalized_payload.get("_ti"), 0) or 0
    tray_kind = str(normalized_payload.get("_tk") or "")

    explicit_task_id = _normalize_id(normalized_payload.get("task_id"))
    existing_child_id = explicit_task_id or _find_existing_child_by_tray(
        plan_id,
        slot_index,
        task_index,
        tray_kind,
    )

    child_task_id, child_record = _create_draft_child_record(
        plan_id=plan_id,
        plan_type=plan_type,
        plan_params=plan_params,
        slot_index=slot_index,
        child_payload=normalized_payload,
        keep_task_id=existing_child_id,
    )

    previous_creation_time = None
    existing_record = ACTIVE_TASKS.get(child_task_id)
    if isinstance(existing_record, dict):
        previous_creation_time = existing_record.get("creation_time")
    if previous_creation_time:
        child_record["creation_time"] = previous_creation_time

    ACTIVE_TASKS[child_task_id] = child_record
    _bind_child_tray_if_possible(
        plan_id,
        child_task_id,
        child_record["params"],
        child_record["status"],
    )
    export_plan_trays_to_plan_state(ACTIVE_TASKS, plan_id)
    return {
        "task_id": child_task_id,
        "task": child_record,
    }


def delete_draft_child(
    *,
    plan_id: str,
    child_task_id: str,
) -> bool:
    plan_task = ACTIVE_TASKS.get(plan_id)
    if not isinstance(plan_task, dict):
        raise HTTPException(status_code=404, detail="Plan not found")
    if str(plan_task.get("status") or "").upper() != "DRAFT":
        raise HTTPException(status_code=400, detail="Only DRAFT plan accepts draft child delete")

    normalized_child_id = _normalize_id(child_task_id)
    child_task = ACTIVE_TASKS.get(normalized_child_id)
    if not isinstance(child_task, dict) or child_task.get("parent_id") != plan_id:
        return False

    ACTIVE_TASKS.pop(normalized_child_id, None)
    CANCELLATION_EVENTS.pop(normalized_child_id, None)
    export_plan_trays_to_plan_state(ACTIVE_TASKS, plan_id)
    return True


def start_draft_plan(
    *,
    plan_id: str,
    runtime_params: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    task = ACTIVE_TASKS.get(plan_id)
    if not isinstance(task, dict):
        raise HTTPException(status_code=404, detail="Plan not found")

    current_status = str(task.get("status") or "").upper()
    if current_status != "DRAFT":
        raise HTTPException(status_code=400, detail="Only DRAFT plan can be started")

    params = task.get("params")
    if not isinstance(params, dict):
        params = {}
        task["params"] = params

    normalized_runtime_params = dict(runtime_params or {})
    for field in (
        "exchange",
        "account",
        "account_desc",
        "feedMode",
        "feed_mode",
        "marketFeedMode",
        "market_feed_mode",
        "hyperliquidDexType",
        "hyperliquid_dex_type",
    ):
        if field in normalized_runtime_params and normalized_runtime_params[field] is not None:
            params[field] = normalized_runtime_params[field]

    plan_start_params = _run_plan_hook(
        task.get("strategy_name"),
        "build_start_runtime_params",
        parent_task=task,
        runtime_params=normalized_runtime_params,
    )
    if isinstance(plan_start_params, dict):
        for field, value in plan_start_params.items():
            if value is not None:
                params[field] = value

    _run_plan_hook(task.get("strategy_name"), "before_start_draft_plan", parent_task=task)

    if plan_id not in CANCELLATION_EVENTS:
        CANCELLATION_EVENTS[plan_id] = asyncio.Event()

    task["status"] = "PENDING"
    task["progress"] = fi18n("ui.backend.text.initializing")
    asyncio.create_task(run_strategy_wrapper(plan_id, task.get("strategy_name"), dict(params)))
    return {
        "status": "success",
        "plan_id": plan_id,
    }
