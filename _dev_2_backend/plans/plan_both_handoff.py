from main_app.log_text import log_message
from exchanges.core.auth_failure import ExchangeAuthFailure
import asyncio
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from typing import Any, Callable, Dict, List, Optional, Tuple

from exchanges.core.symbol_input import (
    build_exchange_symbol_input,
    normalize_quote_currency,
    normalize_symbol_base,
)
from exchanges.utils import dlog
from fastapi import HTTPException
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules.task_stop_reason import SYSTEM_STOPS, StopSource, request_task_stop
from market_feed import feed
from plans.PlanTray import (
    TRAY_OP_DEPRECATE,
    TRAY_OP_RECYCLE,
    TRAY_PLAN_STATE_KEY,
    get_handoff_tray_kind,
    normalize_handoff_type,
)
from predictionMarkets.feed_manager import prediction_market_feed
from plans.prereq_activation_control import (
    consume_skip_external_activation,
    has_non_blank_prereq,
    request_skip_external_activation,
)
from plans.terminal_control import (
    finish_plan, is_plan_stopping, request_prerequisite_stop, wait_for_plan_children,
)
from strategies.builtin_activation_control import consume_skip_builtin_activation, request_skip_builtin_activation
from strategies.pm_shared import (
    pm_apply_activation_price_type,
    pm_get_activation_price_type,
    pm_prepare_context,
    pm_select_reference_price,
    pm_subscribe_task_price,
    pm_unsubscribe_task_price,
)

PREREQ_BLANK_MARKERS = {"NONE", "", "null", "undefined"}
PREREQ_LIVE_STATUSES = {'EX_WAITING', "RUNNING", "WAITING", "PENDING", "PAUSED", "SETTLING"}
PREREQ_PLAN_TYPES = {"plan_both_handoff", "plan_both_gc"}
RELAY_ACTIVE_STATUSES = {'EX_WAITING', "RUNNING", "WAITING", "PENDING", "PAUSED", "SETTLING"}
RELAY_TERMINAL_STATUSES = {"COMPLETED", "CANCELLED", "FAILED", "PARTIAL"}
PLAN_TERMINAL_STATUSES = {"COMPLETED", "CANCELLED", "FAILED", "PARTIAL"}
DELETE_DRAFT_ROOT_DIRECT_CANCEL_STATUSES = {"WAITING", "PENDING", "PAUSED", "WAITING_DISPATCH"}
PLAN_RELAY_FINISH_STATUSES = {"COMPLETED", "CANCELLED", "FAILED", "PARTIAL", "EMPTY"}
RELAY_SUCCESS_TERMINAL_STATUSES = {"COMPLETED", "PARTIAL"}
CUSTOM_AMOUNT_OPTIONAL_STRATEGIES = {"alert", "controlprocess", "closeall"}
PREREQ_CONDITION_PLAN_COMPLETED = "PLAN_COMPLETED"
PREREQ_CONDITION_RELAY_A_COMPLETED = "RELAY_A_COMPLETED"
PREREQ_CONDITION_RELAY_B_COMPLETED = "RELAY_B_COMPLETED"
PREREQ_CONDITION_ANY_COMPLETED = "ANY_COMPLETED"
DEFAULT_PREREQ_CONDITION = PREREQ_CONDITION_PLAN_COMPLETED
VALID_PREREQ_CONDITIONS = {
    PREREQ_CONDITION_PLAN_COMPLETED,
    PREREQ_CONDITION_ANY_COMPLETED,
    PREREQ_CONDITION_RELAY_A_COMPLETED,
    PREREQ_CONDITION_RELAY_B_COMPLETED,
}
BRACKET_SPOT_RELAY_AMOUNT_FACTOR = 0.999
BRACKET_PM_FALLBACK_TICK_SIZE = Decimal("0.01")
BRACKET_PM_LIMIT_MIN_SHARES = Decimal("5")

on_prerequisite_stopped = request_prerequisite_stop


@dataclass
class HandoffContext:
    task_id: str
    tasks_db: Dict[str, Any]
    kwargs: Dict[str, Any]
    symbol: str
    relay_mode: str
    handoff_type: str
    prereq_id: Optional[str]
    prereq_condition: str
    prereq_alias: Optional[str]
    launcher: Any
    global_cancel_map: Dict[str, asyncio.Event]


def _log(task_id: str, message: str) -> None:
    dlog(f"HANDOFF-{task_id}", message)


def _has_plan_price_activation(params: Dict[str, Any]) -> bool:
    try:
        return float(params.get("triggerPrice", 0) or 0) > 0
    except Exception:
        return False


def _extract_handoff_feed_intent(params: Dict[str, Any]) -> str:
    raw = (
        params.get("feedMode")
        or params.get("feed_mode")
        or params.get("marketFeedMode")
        or params.get("market_feed_mode")
        or "SAVER"
    )
    value = str(raw or "SAVER").strip().upper()
    return value if value in {"THRIFTY", "SAVER", "PRECISION"} else "SAVER"


def can_skip_builtin_activation(task: Dict[str, Any], tasks_db: Dict[str, Any]) -> tuple[bool, str]:
    if str(task.get("status") or "").upper() != "WAITING":
        return False, fi18n("ui.backend.text.builtin_activation_not_waiting")
    params = task.get("params", {}) or {}
    if normalize_handoff_type(params.get("handoffType")) != "BRACKET":
        return False, fi18n("ui.backend.text.builtin_activation_handoff_bracket_only")
    if not _has_plan_price_activation(params):
        return False, fi18n("ui.backend.text.builtin_activation_none_available")
    return True, fi18n("ui.backend.text.builtin_activation_skip_price_available")


def apply_skip_builtin_activation(task: Dict[str, Any], tasks_db: Dict[str, Any]) -> tuple[int, str]:
    params = task.get("params", {}) or {}
    if not _has_plan_price_activation(params):
        return 0, fi18n("ui.backend.text.builtin_activation_none_available")
    request_skip_builtin_activation(task)
    return 1, fi18n("ui.backend.text.skip_builtin_activation_command_sent")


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


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default


def _to_decimal_or_none(value: Any) -> Optional[Decimal]:
    if value in (None, ""):
        return None
    try:
        parsed = Decimal(str(value))
    except Exception:
        return None
    return parsed if parsed > 0 else None


def _format_decimal_float(value: Decimal) -> float:
    return float(format(value.normalize(), "f"))


def _normalize_pm_tick_size(value: Any) -> Decimal:
    tick = _to_decimal_or_none(value)
    return tick if tick is not None else BRACKET_PM_FALLBACK_TICK_SIZE


def _clamp_pm_bracket_price(price: Decimal, tick_size: Decimal) -> Decimal:
    tick = _normalize_pm_tick_size(tick_size)
    max_price = Decimal("1") - tick
    if price < tick:
        return tick
    if price > max_price:
        return max_price
    return price


def _round_pm_price_to_tick(price: Decimal, tick_size: Decimal, rounding: str) -> Decimal:
    tick = _normalize_pm_tick_size(tick_size)
    rounding_mode = ROUND_FLOOR if rounding == "FLOOR" else ROUND_CEILING
    return (price / tick).to_integral_value(rounding=rounding_mode) * tick


def _align_pm_price_toward_reference(
    price: float,
    reference_price: float,
    tick_size: Decimal,
) -> Decimal:
    raw_price = _clamp_pm_bracket_price(Decimal(str(price)), tick_size)
    reference = _clamp_pm_bracket_price(Decimal(str(reference_price)), tick_size)
    if raw_price >= reference:
        aligned = _round_pm_price_to_tick(raw_price, tick_size, "FLOOR")
        if aligned <= reference:
            aligned = _round_pm_price_to_tick(raw_price, tick_size, "CEIL")
    else:
        aligned = _round_pm_price_to_tick(raw_price, tick_size, "CEIL")
        if aligned >= reference:
            aligned = _round_pm_price_to_tick(raw_price, tick_size, "FLOOR")
    return _clamp_pm_bracket_price(aligned, tick_size)


def _is_pm_bracket_amount_below_limit_min(config: Dict[str, Any]) -> bool:
    fields = _extract_pm_market_fields(config)
    if str(fields.get("provider_id") or "").strip().lower() == "hyperliquid":
        return False
    amount = _to_decimal_or_none(config.get("amount"))
    return amount is not None and amount < BRACKET_PM_LIMIT_MIN_SHARES


def _to_positive_float_or_none(value: Any) -> Optional[float]:
    try:
        num = float(value)
    except Exception:
        return None
    if num <= 0:
        return None
    return num


def _normalize_prereq_id(raw: Any) -> Optional[str]:
    if raw is None:
        return None
    s = str(raw).strip()
    if s in PREREQ_BLANK_MARKERS:
        return None
    return s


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


def normalize_prereq_condition_value(
    raw: Any,
    default: str = DEFAULT_PREREQ_CONDITION,
) -> str:
    value = str(raw or default).strip().upper()
    if value in VALID_PREREQ_CONDITIONS:
        return value
    return default


def normalize_prereq_condition(
    task: Dict[str, Any],
    tasks_db: Dict[str, Any],
    raw_condition: Any,
    prereq_id: Any = None,
) -> str:
    condition = str(raw_condition or DEFAULT_PREREQ_CONDITION).strip().upper()
    if condition not in VALID_PREREQ_CONDITIONS:
        raise ValueError(
            "prereq_condition invalid, allowed: PLAN_COMPLETED/RELAY_A_COMPLETED/RELAY_B_COMPLETED/ANY_COMPLETED"
        )

    next_prereq_id = _normalize_prereq_id(
        prereq_id if prereq_id is not None else (task.get("params", {}) or {}).get("prereq_id")
    )
    if not next_prereq_id:
        return DEFAULT_PREREQ_CONDITION

    prereq_task = tasks_db.get(next_prereq_id)
    if not isinstance(prereq_task, dict):
        return condition

    prereq_type = str(prereq_task.get("strategy_name") or "")
    if prereq_type == "plan_both_gc":
        return PREREQ_CONDITION_PLAN_COMPLETED
    if prereq_type == "plan_both_handoff":
        return condition
    raise ValueError(fi18n('ui.backend.text.plan_both_gc_wait_for_prerequisite_008', {'p0': str(prereq_type)}))


def _get_plan_task_id(task: Dict[str, Any]) -> str:
    return str(task.get("task_id") or task.get("plan_id") or "").strip()


def _get_plan_params(task: Dict[str, Any]) -> Dict[str, Any]:
    params = task.get("params")
    return params if isinstance(params, dict) else {}


def _get_plan_strategy_name(task: Dict[str, Any]) -> str:
    return str(task.get("strategy_name") or task.get("type") or "").strip()


def _is_supported_handoff_tree_member(task: Dict[str, Any]) -> bool:
    return _get_plan_strategy_name(task) in PREREQ_PLAN_TYPES


def _safe_tree_level(task: Dict[str, Any], fallback_depth: int) -> int:
    try:
        return int(_get_plan_params(task).get("level") or fallback_depth + 1)
    except Exception:
        return fallback_depth + 1


def _runtime_value(source: Dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = source.get(key)
        if value is not None and str(value).strip():
            return value
    return None


def _collect_handoff_tree_members(
    root_plan_id: str,
    tasks_db: Dict[str, Dict[str, Any]],
    *,
    handoff_only_error_key: str = "ui.backend.text.handoff_tree_start_handoff_only",
) -> List[Tuple[str, Dict[str, Any], int]]:
    root_id = str(root_plan_id or "").strip()
    root_task = tasks_db.get(root_id)
    if not isinstance(root_task, dict):
        raise HTTPException(status_code=404, detail=fi18n("ui.backend.text.task_not_found"))
    if _get_plan_strategy_name(root_task) != "plan_both_handoff":
        raise HTTPException(status_code=400, detail=fi18n(handoff_only_error_key))

    children_by_parent: Dict[str, List[Dict[str, Any]]] = {}
    for candidate in tasks_db.values():
        if not isinstance(candidate, dict) or not _is_supported_handoff_tree_member(candidate):
            continue
        parent_id = _normalize_prereq_id(_get_plan_params(candidate).get("prereq_id"))
        if not parent_id:
            continue
        children_by_parent.setdefault(parent_id, []).append(candidate)

    for children in children_by_parent.values():
        children.sort(
            key=lambda item: (
                _safe_tree_level(item, 0),
                str(item.get("creation_time") or ""),
                _get_plan_task_id(item),
            )
        )

    members: List[Tuple[str, Dict[str, Any], int]] = []
    queue: List[Tuple[Dict[str, Any], int]] = [(root_task, 0)]
    seen: set[str] = set()
    while queue:
        task, depth = queue.pop(0)
        task_id = _get_plan_task_id(task)
        if not task_id or task_id in seen:
            continue
        seen.add(task_id)
        members.append((task_id, task, depth))
        for child in children_by_parent.get(task_id, []):
            queue.append((child, depth + 1))
    return members


def _build_handoff_tree_runtime_params(
    task: Dict[str, Any],
    fallback_runtime_params: Dict[str, Any],
) -> Dict[str, Any]:
    params = _get_plan_params(task)
    runtime_params: Dict[str, Any] = {}

    for field in ("exchange", "account", "account_desc"):
        if not _runtime_value(params, field):
            fallback = _runtime_value(fallback_runtime_params, field)
            if fallback is not None:
                runtime_params[field] = fallback

    if not _runtime_value(params, "feedMode", "feed_mode", "marketFeedMode", "market_feed_mode"):
        feed_mode = _runtime_value(
            fallback_runtime_params,
            "feedMode",
            "feed_mode",
            "marketFeedMode",
            "market_feed_mode",
        )
        if feed_mode is not None:
            runtime_params["feedMode"] = feed_mode

    if not _runtime_value(params, "hyperliquidDexType", "hyperliquid_dex_type"):
        dex_type = _runtime_value(
            fallback_runtime_params,
            "hyperliquidDexType",
            "hyperliquid_dex_type",
        )
        if dex_type is not None:
            runtime_params["hyperliquidDexType"] = dex_type

    return runtime_params


async def start_handoff_tree(
    *,
    root_plan_id: str,
    runtime_params: Optional[Dict[str, Any]] = None,
    background_tasks: Any = None,
    tasks_db: Dict[str, Dict[str, Any]],
    start_plan_cb: Callable[..., Dict[str, Any]],
    dispatch_children_cb: Callable[..., Any],
) -> Dict[str, Any]:
    fallback_runtime_params = dict(runtime_params or {})
    tree_members = _collect_handoff_tree_members(root_plan_id, tasks_db)
    draft_members = [
        item for item in tree_members if str(item[1].get("status") or "").upper() == "DRAFT"
    ]

    draft_members.sort(
        key=lambda item: (
            -_safe_tree_level(item[1], item[2]),
            -item[2],
            str(item[1].get("creation_time") or ""),
            item[0],
        )
    )

    started_plans: List[Dict[str, Any]] = []
    total_dispatch_count = 0
    for plan_id, task, _depth in draft_members:
        plan_runtime_params = _build_handoff_tree_runtime_params(task, fallback_runtime_params)
        start_plan_cb(plan_id=plan_id, runtime_params=plan_runtime_params)
        dispatch_result = await dispatch_children_cb(plan_id, background_tasks)
        dispatch_count = int(dispatch_result.get("dispatch_count") or 0)
        total_dispatch_count += dispatch_count
        started_plans.append(
            {
                "plan_id": plan_id,
                "status": str(tasks_db.get(plan_id, {}).get("status") or ""),
                "dispatch_count": dispatch_count,
                "dispatched_children": dispatch_result.get("dispatched_children") or [],
            }
        )

    return {
        "status": "success",
        "root_plan_id": str(root_plan_id or "").strip(),
        "started_count": len(started_plans),
        "started_plan_ids": [item["plan_id"] for item in started_plans],
        "dispatch_count": total_dispatch_count,
        "started_plans": started_plans,
    }


async def delete_handoff_draft_root_plan(
    *,
    root_plan_id: str,
    tasks_db: Dict[str, Dict[str, Any]],
    cancel_plan_cb: Callable[[str], Any],
    delete_plan_cb: Callable[[str], Any],
) -> Dict[str, Any]:
    root_id = str(root_plan_id or "").strip()
    prepare_result = await prepare_plan_record_delete(
        plan_id=root_id,
        task=tasks_db.get(root_id) or {},
        status=str((tasks_db.get(root_id) or {}).get("status") or "").upper(),
        tasks_db=tasks_db,
        cancel_plan_cb=cancel_plan_cb,
    )

    delete_result = delete_plan_cb(root_id)
    if hasattr(delete_result, "__await__"):
        delete_result = await delete_result
    if not isinstance(delete_result, dict):
        delete_result = {"status": "success", "plan_id": root_id}

    _log(
        root_id,
        "Handoff draft root deleted | "
        f"cascade_cancelled={len(prepare_result.get('cancelled_plan_ids') or [])} | "
        f"errors={len(prepare_result.get('cancel_errors') or [])}",
    )

    return {
        **delete_result,
        **prepare_result,
    }


async def prepare_plan_record_delete(
    *,
    plan_id: str,
    task: Dict[str, Any],
    status: str,
    tasks_db: Dict[str, Dict[str, Any]],
    cancel_plan_cb: Callable[[str], Any],
    **kwargs: Any,
) -> Dict[str, Any]:
    root_id = str(plan_id or "").strip()
    if str(status or "").upper() != "DRAFT":
        return {}

    tree_members = _collect_handoff_tree_members(
        root_id,
        tasks_db,
        handoff_only_error_key="ui.backend.text.handoff_delete_root_handoff_only",
    )
    root_task = tree_members[0][1] if tree_members else task
    if str((root_task or {}).get("status") or "").upper() != "DRAFT":
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.handoff_delete_draft_root_only"))

    cancelled_plan_ids: List[str] = []
    cancelled_plans: List[Dict[str, Any]] = []
    cancel_errors: List[Dict[str, str]] = []
    for target_plan_id, _task, _depth in tree_members[1:]:
        latest_task = tasks_db.get(target_plan_id)
        if not isinstance(latest_task, dict):
            continue
        target_status = str(latest_task.get("status") or "").upper()
        if target_status == "DRAFT" or target_status in PLAN_TERMINAL_STATUSES:
            continue

        try:
            maybe_result = cancel_plan_cb(target_plan_id)
            if hasattr(maybe_result, "__await__"):
                await maybe_result
            cancelled_plan_ids.append(target_plan_id)
        except Exception as exc:
            cancel_errors.append({"plan_id": target_plan_id, "error": str(exc)})
            _log(root_id, f"Handoff draft root delete cascade cancel failed: {target_plan_id} | {exc}")
            continue

        updated_task = tasks_db.get(target_plan_id)
        if isinstance(updated_task, dict):
            updated_status = str(updated_task.get("status") or "").upper()
            if updated_status in DELETE_DRAFT_ROOT_DIRECT_CANCEL_STATUSES:
                cancellation_events = kwargs.get("cancellation_events")
                if isinstance(cancellation_events, dict) and target_plan_id in cancellation_events:
                    cancellation_events[target_plan_id].set()
                await finish_plan(
                    target_plan_id, tasks_db,
                    kwargs.get("cancellation_events", {}), "CANCELLED",
                )
                updated_task["error"] = fi18n(
                    "ui.backend.text.prereq_plan_stopped_cascade",
                    {"p0": root_id[:6]},
                )
                updated_task["end_time"] = datetime.now(timezone.utc).isoformat()
            cancelled_plans.append(updated_task)

    return {
        "cancelled_plan_ids": cancelled_plan_ids,
        "cancelled_plans": cancelled_plans,
        "cancel_errors": cancel_errors,
    }


def _normalize_slot_index(raw: Any) -> Optional[int]:
    try:
        return int(raw)
    except Exception:
        return None


def _sanitize_alert_field(raw_val: Any, default_val: Any, cast_type=float) -> Any:
    if raw_val is None:
        return default_val
    if isinstance(raw_val, str):
        s = raw_val.strip()
        if s == "" or s.lower() in {"none", "null", "undefined"}:
            return default_val
        raw_val = s
    try:
        return cast_type(raw_val)
    except Exception:
        return default_val


def _ensure_plan_state_structure(task: Dict[str, Any]) -> Dict[str, Any]:
    plan_state = task.get("plan_state")
    if not isinstance(plan_state, dict):
        plan_state = {}
        task["plan_state"] = plan_state

    slots = plan_state.get("slots")
    if not isinstance(slots, list) or len(slots) < 3:
        slots = [
            {"index": 0, "status": "WAITING_CONFIG", "child_task_id": None, "role": "HEAD"},
            {"index": 1, "status": "WAITING_CONFIG", "child_task_id": None, "role": "RELAY_1"},
            {"index": 2, "status": "WAITING_CONFIG", "child_task_id": None, "role": "RELAY_2"},
        ]
        plan_state["slots"] = slots

    queued_configs = plan_state.get("queued_configs")
    if not isinstance(queued_configs, dict):
        plan_state["queued_configs"] = {}

    plan_state.setdefault("head_finished", False)
    if not isinstance(plan_state.get("graph_meta"), dict):
        # Metadata reserved for plan-tree visualization; excluded from business decisions.
        plan_state["graph_meta"] = {"node_type": "HANDOFF", "version": 1}

    relay_runtime = plan_state.get("relay_runtime")
    if not isinstance(relay_runtime, dict):
        relay_runtime = {}
        plan_state["relay_runtime"] = relay_runtime

    for key, role, slot_index in (
        ("relay_a", "RELAY_1", 1),
        ("relay_b", "RELAY_2", 2),
    ):
        relay_state = relay_runtime.get(key)
        if not isinstance(relay_state, dict):
            relay_state = {}
            relay_runtime[key] = relay_state
        relay_state["slot_index"] = slot_index
        relay_state["role"] = role
        relay_state.setdefault("task_id", None)
        relay_state.setdefault("current_status", "EMPTY")
        relay_state.setdefault("terminal_status", None)
        relay_state.setdefault("terminal_time", None)
        relay_state.setdefault("completed_time", None)
    if relay_runtime.get("first_terminal_event") is not None and not isinstance(
        relay_runtime.get("first_terminal_event"), dict
    ):
        relay_runtime["first_terminal_event"] = None
    relay_runtime.setdefault("first_terminal_event", None)
    if relay_runtime.get("oco_cancel_source") is not None and not isinstance(
        relay_runtime.get("oco_cancel_source"), dict
    ):
        relay_runtime["oco_cancel_source"] = None
    relay_runtime.setdefault("oco_cancel_source", None)

    return plan_state


def _parse_iso_datetime(raw: Any) -> Optional[datetime]:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except Exception:
        return None


def _get_plan_slot_child_id(plan_state: Dict[str, Any], slot_index: int) -> Optional[str]:
    slots = plan_state.get("slots", [])
    if not isinstance(slots, list):
        return None
    for slot in slots:
        if not isinstance(slot, dict):
            continue
        if _normalize_slot_index(slot.get("index")) == slot_index:
            child_id = slot.get("child_task_id")
            return str(child_id).strip() if child_id else None
    return None


def _build_relay_terminal_event(
    relay_key: str,
    relay_state: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    status = str(relay_state.get("terminal_status") or "").upper()
    if not status or status == "EMPTY":
        return None
    slot_index = 1 if relay_key == "relay_a" else 2
    relay_name = "RELAY_A" if relay_key == "relay_a" else "RELAY_B"
    relay_label = fi18n('ui.backend.text.plan_both_handoff_build_relay_terminal_event_001') if relay_key == "relay_a" else fi18n('ui.backend.text.plan_both_handoff_build_relay_terminal_event_002')
    return {
        "relay": relay_name,
        "relay_label": relay_label,
        "slot_index": slot_index,
        "task_id": relay_state.get("task_id"),
        "status": status,
        "time": relay_state.get("terminal_time"),
    }


def _pick_first_terminal_event(relay_runtime: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    candidates = []
    for relay_key in ("relay_a", "relay_b"):
        relay_state = relay_runtime.get(relay_key)
        if not isinstance(relay_state, dict):
            continue
        event = _build_relay_terminal_event(relay_key, relay_state)
        if not event:
            continue
        parsed_time = _parse_iso_datetime(event.get("time"))
        status = str(event.get("status") or "").upper()
        candidates.append(
            (
                0 if parsed_time is not None else 1,
                parsed_time or datetime.max.replace(tzinfo=timezone.utc),
                0 if status in RELAY_SUCCESS_TERMINAL_STATUSES else 1,
                0 if status == "COMPLETED" else 1,
                event["slot_index"],
                event,
            )
        )

    if not candidates:
        return None
    candidates.sort(key=lambda item: item[:-1])
    return candidates[0][-1]


def sync_handoff_relay_runtime(task: Dict[str, Any], tasks_db: Dict[str, Any]) -> Dict[str, Any]:
    plan_state = _ensure_plan_state_structure(task)
    relay_runtime = plan_state["relay_runtime"]
    now_iso = datetime.now(timezone.utc).isoformat()

    for relay_key, slot_index in (("relay_a", 1), ("relay_b", 2)):
        child_id = _get_plan_slot_child_id(plan_state, slot_index)
        current_status = _resolve_relay_status(tasks_db, child_id)
        relay_state = relay_runtime[relay_key]
        relay_state["task_id"] = child_id
        relay_state["current_status"] = current_status

        if current_status in RELAY_TERMINAL_STATUSES:
            child_task = tasks_db.get(child_id) if child_id else None
            terminal_time = (
                child_task.get("end_time")
                if isinstance(child_task, dict) and child_task.get("end_time")
                else relay_state.get("terminal_time")
                or now_iso
            )
            if not relay_state.get("terminal_status"):
                relay_state["terminal_status"] = current_status
                relay_state["terminal_time"] = terminal_time
            if current_status == "COMPLETED" and not relay_state.get("completed_time"):
                relay_state["completed_time"] = terminal_time

    if relay_runtime.get("first_terminal_event") is None:
        relay_runtime["first_terminal_event"] = _pick_first_terminal_event(relay_runtime)
    return relay_runtime


def _get_existing_relay_statuses(plan_state: Dict[str, Any], relay_runtime: Dict[str, Any]) -> Dict[str, str]:
    existing_statuses: Dict[str, str] = {}
    for relay_key, slot_index in (("relay_a", 1), ("relay_b", 2)):
        child_id = _get_plan_slot_child_id(plan_state, slot_index)
        if not child_id:
            continue
        relay_state = relay_runtime.get(relay_key, {})
        existing_statuses[relay_key] = str(relay_state.get("current_status") or "EMPTY").upper()
    return existing_statuses


def _resolve_handoff_relay_mode(task: Dict[str, Any]) -> str:
    params = task.get("params", {}) if isinstance(task, dict) else {}
    raw_handoff_type = str(
        (params or {}).get("handoffType") or (params or {}).get("handoff_type") or ""
    ).strip().upper()
    relay_mode = str(
        (params or {}).get("relayMode") or (params or {}).get("relay_mode") or ""
    ).strip().upper()
    if relay_mode == "KEEP_OTHER":
        return "KEEP_OTHER"
    if raw_handoff_type == "BRACKET":
        return "CANCEL_OTHER"
    if relay_mode == "CANCEL_OTHER":
        return "CANCEL_OTHER"
    if normalize_handoff_type(raw_handoff_type) == "BRACKET":
        return "CANCEL_OTHER"
    return "CANCEL_OTHER"


def _pick_first_completed_source(relay_runtime: Dict[str, Any]) -> Optional[str]:
    candidates = []
    for relay_key, relay_name, slot_index in (
        ("relay_a", "relay_a", 1),
        ("relay_b", "relay_b", 2),
    ):
        relay_state = relay_runtime.get(relay_key)
        if not isinstance(relay_state, dict):
            continue
        completed_time = _parse_iso_datetime(relay_state.get("completed_time"))
        current_status = str(relay_state.get("current_status") or "").upper()
        if completed_time is None and current_status != "COMPLETED":
            continue
        candidates.append(
            (
                0 if completed_time is not None else 1,
                completed_time or datetime.max.replace(tzinfo=timezone.utc),
                slot_index,
                relay_name,
            )
        )
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[:-1])
    return candidates[0][-1]


def _set_prereq_trigger(
    task: Dict[str, Any],
    prereq_task: Dict[str, Any],
    condition: str,
    source: str,
) -> None:
    plan_state = task.get("plan_state")
    if not isinstance(plan_state, dict):
        plan_state = {}
        task["plan_state"] = plan_state
    plan_state["prereq_trigger"] = {
        "parent_plan_id": str(prereq_task.get("task_id") or "").strip(),
        "condition": str(condition or "").strip().upper(),
        "source": str(source or "").strip().lower(),
        "activated_at": datetime.now(timezone.utc).isoformat(),
    }


def evaluate_handoff_prereq_condition(
    prereq_task: Dict[str, Any],
    tasks_db: Dict[str, Any],
    raw_condition: Any,
) -> Tuple[str, str, Optional[str]]:
    plan_state = _ensure_plan_state_structure(prereq_task)
    relay_runtime = sync_handoff_relay_runtime(prereq_task, tasks_db)
    condition = normalize_prereq_condition_value(raw_condition)
    plan_status = str(prereq_task.get("status") or "").upper()
    existing_statuses = _get_existing_relay_statuses(plan_state, relay_runtime)
    relay_a_status = existing_statuses.get("relay_a", "EMPTY")
    relay_b_status = existing_statuses.get("relay_b", "EMPTY")

    if condition == PREREQ_CONDITION_PLAN_COMPLETED:
        if plan_status == "COMPLETED":
            return "TRIGGER", fi18n('ui.backend.text.plan_both_handoff_evaluate_handoff_prereq_condition_001'), "plan"
        if plan_status in PLAN_TERMINAL_STATUSES:
            return "FAIL", fi18n('ui.backend.text.plan_both_handoff_evaluate_handoff_prereq_condition_002'), None
        return "WAIT", fi18n('ui.backend.text.plan_both_handoff_evaluate_handoff_prereq_condition_003'), None

    if condition == PREREQ_CONDITION_ANY_COMPLETED:
        if relay_a_status == "COMPLETED" or relay_b_status == "COMPLETED":
            source = _pick_first_completed_source(relay_runtime)
            if source in {"relay_a", "relay_b"}:
                return "TRIGGER", fi18n('ui.backend.text.plan_both_handoff_evaluate_handoff_prereq_condition_004'), source
            return "TRIGGER", fi18n('ui.backend.text.plan_both_handoff_evaluate_handoff_prereq_condition_004'), "relay_a" if relay_a_status == "COMPLETED" else "relay_b"

        if plan_status in PLAN_TERMINAL_STATUSES:
            return "FAIL", fi18n('ui.backend.text.plan_both_handoff_evaluate_handoff_prereq_condition_005'), None

        if existing_statuses and all(status in RELAY_TERMINAL_STATUSES for status in existing_statuses.values()):
            return "FAIL", fi18n('ui.backend.text.plan_both_handoff_evaluate_handoff_prereq_condition_006'), None

        return "WAIT", fi18n('ui.backend.text.plan_both_handoff_evaluate_handoff_prereq_condition_007'), None

    target_key = (
        "relay_a" if condition == PREREQ_CONDITION_RELAY_A_COMPLETED else "relay_b"
    )
    other_key = "relay_b" if target_key == "relay_a" else "relay_a"
    target_label = fi18n('ui.backend.text.plan_both_handoff_evaluate_handoff_prereq_condition_008') if target_key == "relay_a" else fi18n('ui.backend.text.plan_both_handoff_evaluate_handoff_prereq_condition_009')
    other_label = fi18n('ui.backend.text.plan_both_handoff_evaluate_handoff_prereq_condition_009') if target_key == "relay_a" else fi18n('ui.backend.text.plan_both_handoff_evaluate_handoff_prereq_condition_008')
    target_status = existing_statuses.get(target_key, "EMPTY")
    other_status = existing_statuses.get(other_key, "EMPTY")

    if target_status == "COMPLETED":
        return "TRIGGER", fi18n('ui.backend.text.plan_both_handoff_evaluate_handoff_prereq_condition_010', {'p0': str(target_label)}), target_key
    if target_status in RELAY_TERMINAL_STATUSES:
        return "FAIL", fi18n('ui.backend.text.plan_both_handoff_evaluate_handoff_prereq_condition_011', {'p0': str(target_label), 'p1': str(target_status)}), None
    if other_status in RELAY_TERMINAL_STATUSES:
        return "FAIL", fi18n('ui.backend.text.plan_both_handoff_evaluate_handoff_prereq_condition_012', {'p0': str(other_label), 'p1': str(other_status)}), None
    if plan_status in PLAN_TERMINAL_STATUSES:
        return "FAIL", fi18n('ui.backend.text.plan_both_handoff_evaluate_handoff_prereq_condition_013', {'p0': str(target_label)}), None

    return "WAIT", fi18n('ui.backend.text.plan_both_handoff_evaluate_handoff_prereq_condition_014', {'p0': str(target_label)}), None


def _find_queue_key_by_slot(queued_configs: Dict[Any, Any], slot_index: int) -> Optional[Any]:
    if slot_index in queued_configs:
        return slot_index

    str_key = str(slot_index)
    if str_key in queued_configs:
        return str_key

    for key in queued_configs.keys():
        key_idx = _normalize_slot_index(key)
        if key_idx == slot_index:
            return key
    return None


def _iter_relay_queue_entries(queued_configs: Dict[Any, Any]):
    for key, value in queued_configs.items():
        idx = _normalize_slot_index(key)
        if idx in (1, 2):
            yield key, idx, value


def _clear_queue_entry_for_slot(plan_state: Dict[str, Any], slot_index: int) -> bool:
    queued_configs = plan_state.get("queued_configs")
    if not isinstance(queued_configs, dict):
        return False

    queue_key = _find_queue_key_by_slot(queued_configs, slot_index)
    if queue_key is None:
        return False

    queued_configs.pop(queue_key, None)
    plan_state["queued_configs"] = queued_configs
    return True


def _find_slot_by_index(plan_state: Dict[str, Any], slot_index: int) -> Optional[Dict[str, Any]]:
    slots = plan_state.get("slots", [])
    if not isinstance(slots, list):
        return None
    for slot in slots:
        if not isinstance(slot, dict):
            continue
        if _normalize_slot_index(slot.get("index")) == slot_index:
            return slot
    return None


def _detach_waiting_child_binding(
    plan_state: Dict[str, Any],
    slot_index: int,
    child_task_id: Optional[str] = None,
) -> bool:
    slot = _find_slot_by_index(plan_state, slot_index)
    if not isinstance(slot, dict):
        return False

    current_child_id = str(slot.get("child_task_id") or "").strip()
    target_child_id = str(child_task_id or "").strip()
    if target_child_id and current_child_id != target_child_id:
        return False
    if not current_child_id:
        return False

    slot["child_task_id"] = None
    slot["status"] = "WAITING_CONFIG"
    return True


def _resolve_tray_task_id_for_update(plan_state: Dict[str, Any], raw_update: Dict[str, Any]) -> Optional[str]:
    trays = plan_state.get(TRAY_PLAN_STATE_KEY, [])
    if not isinstance(trays, list):
        return None

    slot_index = _normalize_slot_index(raw_update.get("s"))
    task_index = _normalize_slot_index(raw_update.get("i"))
    tray_kind = str(raw_update.get("k") or "").strip()
    if slot_index is None or task_index is None:
        return None

    for tray in trays:
        if not isinstance(tray, dict):
            continue
        if _normalize_slot_index(tray.get("s")) != slot_index:
            continue
        if _normalize_slot_index(tray.get("i")) != task_index:
            continue
        if tray_kind and str(tray.get("k") or "").strip() != tray_kind:
            continue
        task_id = str(tray.get("t") or "").strip()
        return task_id or None

    return None


def _is_waiting_handoff_child(task: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(task, dict):
        return False
    params = task.get("params", {})
    if not isinstance(params, dict):
        return False
    return params.get("_handoff_waiting") is True


def _inject_child_account_symbol_fields(config: Dict[str, Any], kwargs: Dict[str, Any]) -> None:
    child_exchange = str(config.get("exchange") or "").strip().lower()
    child_account = str(config.get("account") or "").strip()
    child_account_desc = str(config.get("account_desc") or "").strip()

    parent_exchange = str(kwargs.get("exchange") or "").strip().lower()
    parent_account = str(kwargs.get("account") or "").strip()
    parent_account_desc = str(kwargs.get("account_desc") or "").strip()

    effective_exchange = child_exchange or parent_exchange
    effective_account = child_account or parent_account
    effective_account_desc = child_account_desc or child_account or parent_account_desc or parent_account

    config["exchange"] = effective_exchange
    config["account"] = effective_account
    config["account_desc"] = effective_account_desc

    target_symbol = config.get("symbol") or kwargs.get("symbol", "")
    if target_symbol and "/" in str(target_symbol):
        base, quote = str(target_symbol).split("/", 1)
        config["symbol"] = normalize_symbol_base(base)
        normalized_quote = normalize_quote_currency(quote)
        config["quote_currency"] = normalized_quote
        config["quoteCurrency"] = normalized_quote
    elif target_symbol and "_" in str(target_symbol):
        base, quote = str(target_symbol).split("_", 1)
        config["symbol"] = normalize_symbol_base(base)
        normalized_quote = normalize_quote_currency(quote)
        config["quote_currency"] = normalized_quote
        config["quoteCurrency"] = normalized_quote
    else:
        config["symbol"] = normalize_symbol_base(target_symbol)
        normalized_quote = normalize_quote_currency(
            config.get("quote_currency") or config.get("quoteCurrency") or kwargs.get("quote_currency") or kwargs.get("quoteCurrency")
        )
        config["quote_currency"] = normalized_quote
        config["quoteCurrency"] = normalized_quote

    if effective_exchange == "hyperliquid":
        dex_type = (
            config.get("hyperliquid_dex_type")
            or config.get("hyperliquidDexType")
            or kwargs.get("hyperliquid_dex_type")
            or kwargs.get("hyperliquidDexType")
        )
        if dex_type:
            config["hyperliquid_dex_type"] = dex_type
            config["hyperliquidDexType"] = dex_type


def _build_handoff_runtime_symbol(kwargs: Dict[str, Any]) -> str:
    raw_symbol = kwargs.get("symbol", "")
    raw_quote = kwargs.get("quote_currency") or kwargs.get("quoteCurrency") or ""
    if raw_symbol and "/" in str(raw_symbol):
        base_symbol, quote_symbol = str(raw_symbol).split("/", 1)
    elif raw_symbol and "_" in str(raw_symbol):
        base_symbol, quote_symbol = str(raw_symbol).split("_", 1)
    else:
        base_symbol, quote_symbol = raw_symbol, raw_quote

    return build_exchange_symbol_input(
        kwargs.get("exchange"),
        base_symbol,
        quote_symbol,
        hyperliquid_dex_type=kwargs.get("hyperliquid_dex_type") or kwargs.get("hyperliquidDexType"),
    )


def _resolve_head_status(tasks_db: Dict[str, Any], head_task_id: Optional[str]) -> str:
    if not head_task_id:
        return "WAITING_CONFIG"
    head_task = tasks_db.get(head_task_id)
    if isinstance(head_task, dict):
        return str(head_task.get("status", "WAITING_CONFIG")).upper()
    return "WAITING_CONFIG"


def _resolve_relay_status(tasks_db: Dict[str, Any], relay_task_id: Optional[str]) -> str:
    if not relay_task_id:
        return "EMPTY"
    relay_task = tasks_db.get(relay_task_id)
    if isinstance(relay_task, dict):
        return str(relay_task.get("status", "EMPTY")).upper()
    return "EMPTY"


def _resolve_head_is_long(head_task_obj: Dict[str, Any], kwargs: Dict[str, Any]) -> bool:
    head_stats = head_task_obj.get("realtime_stats", {}) if isinstance(head_task_obj, dict) else {}
    head_params = head_task_obj.get("params", {}) if isinstance(head_task_obj, dict) else {}
    if not isinstance(head_stats, dict):
        head_stats = {}
    if not isinstance(head_params, dict):
        head_params = {}

    actual_head_side = head_stats.get("first_filled_side")
    if not actual_head_side:
        actual_head_side = head_params.get("futuresSide") or head_params.get("side")

    if actual_head_side:
        return str(actual_head_side).upper() in {"LONG", "BUY"}
    return str(kwargs.get("direction", "LONG")).upper() == "LONG"


def _is_spot_bracket_config(ctx: HandoffContext, config: Dict[str, Any]) -> bool:
    market_type = str(
        config.get("marketType")
        or config.get("market_type")
        or ctx.kwargs.get("marketType")
        or ctx.kwargs.get("market_type")
        or ""
    ).strip().upper()
    return ctx.handoff_type == "BRACKET" and market_type == "SPOT"


def _is_pm_bracket_config(ctx: HandoffContext, config: Dict[str, Any]) -> bool:
    market_type = str(
        config.get("marketType")
        or config.get("market_type")
        or ctx.kwargs.get("marketType")
        or ctx.kwargs.get("market_type")
        or ""
    ).strip().upper()
    return ctx.handoff_type == "BRACKET" and market_type == "PM"


def _extract_pm_market_fields(source: Dict[str, Any]) -> Dict[str, Any]:
    provider_id = str(
        source.get("provider_id")
        or source.get("providerId")
        or source.get("exchange")
        or ""
    ).strip().lower()
    provider_id = "hyperliquid" if provider_id == "hyperliquid" else "polymarket"
    event_identifier = str(
        source.get("eventIdentifier")
        or source.get("event_identifier")
        or source.get("originalEventIdentifier")
        or source.get("original_event_identifier")
        or source.get("selectedTokenId")
        or source.get("selected_token_id")
        or source.get("token_id")
        or source.get("rawAssetId")
        or source.get("raw_asset_id")
        or ""
    ).strip()
    selected_token_id = str(
        source.get("selectedTokenId")
        or source.get("selected_token_id")
        or source.get("token_id")
        or source.get("rawAssetId")
        or source.get("raw_asset_id")
        or ""
    ).strip()
    raw_asset_id = str(source.get("rawAssetId") or source.get("raw_asset_id") or "").strip()
    outcome_side = str(source.get("outcomeSide") or source.get("outcome_side") or "").strip().upper()
    event_title = str(
        source.get("event_title")
        or source.get("eventTitle")
        or source.get("title")
        or source.get("market_label_display")
        or source.get("marketLabelDisplay")
        or ""
    ).strip()
    market_label = str(
        source.get("market_label_display")
        or source.get("marketLabelDisplay")
        or source.get("market_question")
        or source.get("marketQuestion")
        or event_title
        or ""
    ).strip()
    identifier_mode = str(source.get("identifierMode") or source.get("identifier_mode") or "URL").strip().upper()

    return {
        "eventIdentifier": event_identifier,
        "event_identifier": event_identifier,
        "exchange": provider_id,
        "providerId": provider_id,
        "provider_id": provider_id,
        "originalEventIdentifier": str(source.get("originalEventIdentifier") or source.get("original_event_identifier") or event_identifier).strip(),
        "original_event_identifier": str(source.get("original_event_identifier") or source.get("originalEventIdentifier") or event_identifier).strip(),
        "identifierMode": identifier_mode or "URL",
        "identifier_mode": identifier_mode or "URL",
        "selectedTokenId": selected_token_id,
        "selected_token_id": selected_token_id,
        "token_id": selected_token_id,
        "rawAssetId": raw_asset_id or (selected_token_id if provider_id == "hyperliquid" else ""),
        "raw_asset_id": raw_asset_id or (selected_token_id if provider_id == "hyperliquid" else ""),
        "outcomeSide": outcome_side,
        "outcome_side": outcome_side,
        "event_title": event_title,
        "eventTitle": event_title,
        "title": event_title,
        "market_label_display": market_label,
        "marketLabelDisplay": market_label,
        "market_group_label": str(source.get("market_group_label") or source.get("marketGroupLabel") or "").strip(),
        "marketGroupLabel": str(source.get("marketGroupLabel") or source.get("market_group_label") or "").strip(),
        "market_option_label": str(source.get("market_option_label") or source.get("marketOptionLabel") or "").strip(),
        "marketOptionLabel": str(source.get("marketOptionLabel") or source.get("market_option_label") or "").strip(),
        "market_alias_label": str(source.get("market_alias_label") or source.get("marketAliasLabel") or "").strip(),
        "marketAliasLabel": str(source.get("marketAliasLabel") or source.get("market_alias_label") or "").strip(),
        "market_question": str(source.get("market_question") or source.get("marketQuestion") or market_label).strip(),
        "market_slug": str(source.get("market_slug") or source.get("marketSlug") or "").strip(),
        "outcome_label_display": str(
            source.get("outcome_label_display")
            or source.get("outcomeLabelDisplay")
            or source.get("outcome_label_raw")
            or source.get("outcomeLabelRaw")
            or outcome_side
        ).strip(),
        "outcome_label_raw": str(source.get("outcome_label_raw") or source.get("outcomeLabelRaw") or outcome_side).strip(),
    }


def _extract_pm_account_id(source: Dict[str, Any]) -> Optional[str]:
    account = str(source.get("account") or "").strip()
    if account.lower().startswith(("polymarket/", "hyperliquid/")):
        account = account.split("/", 1)[1].strip()
    return account.replace("#pm", "").strip() or None


def _looks_like_pm_token_id(value: Any) -> bool:
    token_id = str(value or "").strip()
    return token_id.isdigit() and len(token_id) >= 20


async def get_handoff_pm_price_tick_size(
    event_identifier: str,
    account_id: Optional[str] = None,
    outcome_side: Optional[str] = None,
    provider_id: Optional[str] = None,
) -> Dict[str, Any]:
    from main_app.frontend_i18n import frontend_i18n as fi18n
    from predictionMarkets.providers.registry import get_prediction_market_provider

    normalized_provider_id = "hyperliquid" if str(provider_id or "").strip().lower() == "hyperliquid" else "polymarket"
    provider = get_prediction_market_provider(normalized_provider_id)
    if provider is None:
        raise ValueError(fi18n("ui.backend.text.pm_provider_not_found"))

    identifier_text = str(event_identifier or "").strip()
    if not identifier_text:
        raise ValueError(fi18n("ui.backend.text.pm_event_identifier_required"))

    resolved = None
    if normalized_provider_id == "polymarket" and _looks_like_pm_token_id(identifier_text):
        token_id = identifier_text
    else:
        resolved = await asyncio.to_thread(
            provider.resolve_instrument_identifier,
            identifier_text,
            account_id,
            outcome_side,
        )
        token_id = str(getattr(resolved, "token_id", "") or "").strip()
    if not token_id:
        raise ValueError(fi18n("ui.backend.text.pm_event_identifier_required"))

    from market_rules.sources import prediction_rules
    rules = await prediction_rules(provider, token_id, account_id)
    tick_size = _to_decimal_or_none(rules["tick_size"])
    if tick_size is None:
        raise ValueError(fi18n("ui.backend.text.pm_reference_price_unavailable", {"p0": "TICK_SIZE"}))

    return {
        "provider_id": normalized_provider_id,
        "token_id": token_id,
        "raw_asset_id": token_id if normalized_provider_id == "hyperliquid" else "",
        "label": (getattr(resolved, "label", "") if resolved is not None else "") or token_id,
        "tick_size": _format_decimal_float(tick_size),
        "tickSize": _format_decimal_float(tick_size),
        "selected_outcome": getattr(resolved, "selected_outcome", None) if resolved is not None else None,
        "market_group_label": getattr(resolved, "market_group_label", "") if resolved is not None else "",
        "market_option_label": getattr(resolved, "market_option_label", "") if resolved is not None else "",
    }


async def _resolve_pm_bracket_tick_size(ctx: HandoffContext, config: Dict[str, Any]) -> Optional[Decimal]:
    if not _is_pm_bracket_config(ctx, config):
        return None

    for key in ("tickSize", "tick_size", "pmTickSize", "pm_tick_size"):
        tick = _to_decimal_or_none(config.get(key) or ctx.kwargs.get(key))
        if tick is not None:
            return tick

    merged_source = {**ctx.kwargs, **config}
    fields = _extract_pm_market_fields(merged_source)
    execution_identifier = fields.get("selectedTokenId") or fields.get("eventIdentifier")
    if not execution_identifier:
        return None

    try:
        account_id = _extract_pm_account_id(merged_source)
        outcome = fields.get("outcomeSide") or None
        payload = await get_handoff_pm_price_tick_size(
            execution_identifier,
            account_id,
            outcome,
            fields.get("provider_id") or fields.get("providerId"),
        )
        return _to_decimal_or_none(payload.get("tick_size"))
    except Exception as exc:
        _log(ctx.task_id, log_message('plans_plan_both_handoff.resolve_pm_bracket_tick_size_01', f"{exc}"))
        return None


def _resolve_bracket_relay_amount(
    ctx: HandoffContext,
    config: Dict[str, Any],
    head_filled_qty: float,
) -> Tuple[float, bool]:
    if head_filled_qty <= 0:
        return 0.0, False
    if not _is_spot_bracket_config(ctx, config):
        return head_filled_qty, False
    return head_filled_qty * BRACKET_SPOT_RELAY_AMOUNT_FACTOR, True


def _resolve_head_fill_snapshot(head_task_obj: Dict[str, Any]) -> Tuple[float, float, str]:
    stats = head_task_obj.get("realtime_stats", {}) if isinstance(head_task_obj, dict) else {}
    if not isinstance(stats, dict):
        stats = {}
    params = head_task_obj.get("params", {}) if isinstance(head_task_obj, dict) else {}
    if not isinstance(params, dict):
        params = {}

    strategy_name = str(
        head_task_obj.get("strategy_name")
        or params.get("strategy_name")
        or ""
    ).strip().lower()

    if strategy_name in {"wick", "pm_wick"}:
        qty = _to_float(stats.get("s2_filled_qty") or 0, 0.0)
        price = _to_float(stats.get("s2_filled_price") or 0, 0.0)
        if qty > 0:
            return price, qty, strategy_name

    price = _to_float(
        stats.get("filled_price")
        or stats.get("avg_price")
        or stats.get("real_filled_price")
        or 0,
        0.0,
    )
    qty = _to_float(stats.get("filled_qty") or 0, 0.0)
    return price, qty, strategy_name


def _build_initial_queued_configs(ctx: HandoffContext) -> Dict[Any, Any]:
    initial_queued_configs: Dict[Any, Any] = {}
    if ctx.handoff_type != "BRACKET":
        return initial_queued_configs

    try:
        tp_ratio = _to_float(ctx.kwargs.get("tpRatio", 5.0), 5.0) / 100.0
        sl_ratio = _to_float(ctx.kwargs.get("slRatio", 2.5), 2.5) / 100.0

        direction = str(ctx.kwargs.get("direction", "LONG"))
        is_long_pos = direction == "LONG"
        close_side = "SELL" if is_long_pos else "BUY"
        market_type = str(ctx.kwargs.get("marketType") or ctx.kwargs.get("market_type") or "FUTURES").strip().upper()
        is_spot_bracket = market_type == "SPOT"
        is_pm_bracket = market_type == "PM"

        base_config = {
            "marketType": "PM" if is_pm_bracket else "SPOT" if is_spot_bracket else "FUTURES",
            "market_type": "PM" if is_pm_bracket else "SPOT" if is_spot_bracket else "FUTURES",
            "amount": _to_float(ctx.kwargs.get("totalAmount", 0), 0.0),
            "orderMode": ctx.kwargs.get("orderMode", "BY_QUOTE"),
            "action": "" if is_pm_bracket else "CLOSE",
            "side": close_side,
            "is_entry_order": False,
            "_is_automated": True,
            "_readOnlyFields": ["symbol", "marketType", "action", "side", "amount", "orderMode"],
        }
        if is_pm_bracket:
            base_config.update(
                {
                    **_extract_pm_market_fields(ctx.kwargs),
                    "symbol": "",
                    "quote_currency": "",
                    "quoteCurrency": "",
                    "side": "SELL",
                    "futuresSide": "SELL",
                    "spotSide": "SELL",
                    "limitExecutionMode": "LIMIT",
                    "validityType": "GTC",
                    "validity_type": "GTC",
                    "marketSlippageType": "NONE",
                    "marketSlippageValue": 0,
                    "_readOnlyFields": [
                        "symbol",
                        "marketType",
                        "eventIdentifier",
                        "selectedTokenId",
                        "identifierMode",
                        "outcomeSide",
                        "side",
                        "amount",
                        "orderMode",
                    ],
                }
            )

        # Relay 1: TP uses a limit order.
        initial_queued_configs[1] = {
            **base_config,
            "strategy_name": "limit_in_exchange",
            "limitPrice": 0,
            "limitExecutionMode": "LIMIT",
            "triggerPrice": 0,
            "triggerCondition": "",
            "_si": 1,
            "_ti": 1,
            "_tk": get_handoff_tray_kind(1, ctx.handoff_type),
            "_calc_tag": "TP",
            "_ratio": tp_ratio,
        }

        # Relay 2: SL uses COND(MARK + MARKET) for futures and locally triggered LIMIT_IN_EX MARKET for spot.
        initial_queued_configs[2] = {
            **base_config,
            "strategy_name": "limit_in_exchange" if (is_pm_bracket or is_spot_bracket) else "cond",
            "triggerPrice": 0,
            "triggerCondition": "",
            **(
                {
                    "limitExecutionMode": "MARKET",
                    "limitPrice": 0,
                    "marketSlippageType": "NONE",
                    "marketSlippageValue": 0,
                }
                if is_spot_bracket or is_pm_bracket
                else {
                    "triggerPriceRef": "MARK",
                    "orderType": "MARKET",
                    "orderPrice": 0,
                    "timeInForce": "GTC",
                }
            ),
            "_si": 2,
            "_ti": 2,
            "_tk": get_handoff_tray_kind(2, ctx.handoff_type),
            "_dynamic_trigger_type": "ROI_SL",
            "_dynamic_trigger_value": -sl_ratio,
            "_calc_tag": "SL",
            "_ratio": sl_ratio,
        }

        _log(
            ctx.task_id,
            (
                log_message(
                    'plans_plan_both_handoff.build_initial_queued_configs_02',
                    f"{market_type}",
                    f"{'PM_LIMIT' if is_pm_bracket else 'LIMIT_IN_EX'}",
                    f"{tp_ratio * 100}",
                )
                + (
                    f"SL(PM_LIMIT-MARKET)-{sl_ratio * 100}%"
                    if is_pm_bracket
                    else
                    f"SL(LIMIT_IN_EX-MARKET)-{sl_ratio * 100}%"
                    if is_spot_bracket
                    else f"SL(COND-MKT)-{sl_ratio * 100}%"
                )
            ),
        )
    except Exception as exc:
        _log(ctx.task_id, log_message('plans_plan_both_handoff.build_initial_queued_configs_01', f"{exc}"))

    return initial_queued_configs


async def _validate_custom_amounts_or_fail(ctx: HandoffContext, queued_configs: Dict[Any, Any]) -> bool:
    if ctx.handoff_type == "BRACKET":
        return True

    for _, slot_idx, cfg in _iter_relay_queue_entries(queued_configs):
        if not isinstance(cfg, dict):
            continue
        strategy_lower = str(cfg.get("strategy_name") or "").strip().lower()
        if strategy_lower in CUSTOM_AMOUNT_OPTIONAL_STRATEGIES:
            continue
        amount_num = _to_positive_float_or_none(cfg.get("amount"))
        if amount_num is None:
            task = ctx.tasks_db[ctx.task_id]
            await finish_plan(ctx.task_id, ctx.tasks_db, ctx.global_cancel_map, "FAILED")
            task["error"] = task.get("_prereq_stop_error") or fi18n('ui.backend.text.plan_both_handoff_validate_custom_amounts_or_fail_001', {'p0': str(slot_idx)})
            _log(ctx.task_id, f"❌ {task['error']}")
            return False

    return True


async def _wait_for_prerequisite(ctx: HandoffContext, cancel_event: asyncio.Event) -> bool:
    task = ctx.tasks_db[ctx.task_id]
    prereq_id = ctx.prereq_id

    if not prereq_id:
        task["status"] = "RUNNING"
        task["progress"] = fi18n('ui.backend.text.plan_both_handoff_wait_for_prerequisite_001')
        return True

    task["status"] = "WAITING"
    _log(ctx.task_id, log_message('plans_plan_both_handoff.wait_for_prerequisite_05', f"{prereq_id}"))

    while not cancel_event.is_set():
        current_status = task.get("status")
        if current_status in {"FAILED", "CANCELLED"}:
            return False

        current_params = task.get("params", {})
        if not isinstance(current_params, dict):
            current_params = {}

        if consume_skip_external_activation(task):
            _log(ctx.task_id, log_message('plans_plan_both_handoff.wait_for_prerequisite_04'))
            task["status"] = "RUNNING"
            task["progress"] = fi18n("ui.backend.text.skip_external_activation_started")
            task["error"] = None
            return True

        current_prereq_id = _normalize_prereq_id(current_params.get("prereq_id", prereq_id))
        if not current_prereq_id:
            _log(ctx.task_id, log_message('plans_plan_both_handoff.wait_for_prerequisite_03'))
            task["status"] = "RUNNING"
            task["progress"] = fi18n('ui.backend.text.plan_both_gc_wait_for_prerequisite_009')
            return True

        pre_task = ctx.tasks_db.get(current_prereq_id)
        if not isinstance(pre_task, dict):
            task["status"] = "WAITING"
            task["progress"] = fi18n('ui.backend.text.plan_both_gc_wait_for_prerequisite_006', {'p0': str(current_prereq_id[:6])})
            await asyncio.sleep(2)
            continue

        cycle_error = _detect_prereq_wait_cycle(ctx.task_id, current_prereq_id, pre_task)
        if cycle_error:
            _cancel_all_child_tasks_before_terminal(
                ctx,
                _ensure_plan_state_structure(task),
                "Handoff prerequisite failed before activation",
            )
            await finish_plan(ctx.task_id, ctx.tasks_db, ctx.global_cancel_map, "FAILED")
            task["error"] = task.get("_prereq_stop_error") or cycle_error
            _log(ctx.task_id, f"❌ {task['error']}")
            return False

        pre_type = str(pre_task.get("strategy_name") or "")
        if pre_type not in PREREQ_PLAN_TYPES:
            _cancel_all_child_tasks_before_terminal(
                ctx,
                _ensure_plan_state_structure(task),
                "Handoff prerequisite failed before activation",
            )
            await finish_plan(ctx.task_id, ctx.tasks_db, ctx.global_cancel_map, "FAILED")
            task["error"] = task.get("_prereq_stop_error") or fi18n('ui.backend.text.plan_both_gc_wait_for_prerequisite_008', {'p0': str(pre_type)})
            _log(ctx.task_id, f"❌ {task['error']}")
            return False

        pre_status = str(pre_task.get("status") or "").upper()
        pre_alias = current_params.get("prereq_alias", current_prereq_id)
        current_condition = normalize_prereq_condition_value(
            current_params.get("prereq_condition", ctx.prereq_condition)
        )

        if pre_type == "plan_both_gc":
            if pre_status == "COMPLETED":
                _log(ctx.task_id, log_message('plans_plan_both_handoff.wait_for_prerequisite_02'))
                task["status"] = "RUNNING"
                task["progress"] = fi18n('ui.backend.text.plan_both_gc_wait_for_prerequisite_009')
                task["error"] = None
                _set_prereq_trigger(task, pre_task, current_condition, "plan")
                return True

            if pre_status in PLAN_TERMINAL_STATUSES:
                _cancel_all_child_tasks_before_terminal(
                    ctx,
                    _ensure_plan_state_structure(task),
                    "Handoff prerequisite failed before activation",
                )
                await finish_plan(ctx.task_id, ctx.tasks_db, ctx.global_cancel_map, "FAILED")
                task["error"] = task.get("_prereq_stop_error") or fi18n('ui.backend.text.plan_both_gc_wait_for_prerequisite_011', {'p0': str(pre_status)})
                _log(ctx.task_id, f"❌ {task['error']}")
                return False

            task["status"] = "WAITING"
            task["progress"] = fi18n('ui.backend.text.plan_both_gc_wait_for_prerequisite_012', {'p0': str(pre_alias), 'p1': str(pre_status or 'WAITING')})
            await asyncio.sleep(2)
            continue

        handoff_eval, handoff_reason, handoff_source = evaluate_handoff_prereq_condition(
            pre_task,
            ctx.tasks_db,
            current_condition,
        )
        if handoff_eval == "TRIGGER":
            _log(ctx.task_id, log_message('plans_plan_both_handoff.wait_for_prerequisite_01', f"{handoff_reason}"))
            task["status"] = "RUNNING"
            task["progress"] = fi18n('ui.backend.text.plan_both_gc_wait_for_prerequisite_009')
            task["error"] = None
            _set_prereq_trigger(task, pre_task, current_condition, handoff_source or "plan")
            return True
        if handoff_eval == "FAIL":
            _cancel_all_child_tasks_before_terminal(
                ctx,
                _ensure_plan_state_structure(task),
                "Handoff prerequisite failed before activation",
            )
            await finish_plan(ctx.task_id, ctx.tasks_db, ctx.global_cancel_map, "FAILED")
            task["error"] = task.get("_prereq_stop_error") or handoff_reason
            _log(ctx.task_id, f"❌ {task['error']}")
            return False

        task["status"] = "WAITING"
        task["progress"] = fi18n('ui.backend.text.plan_both_gc_wait_for_prerequisite_014', {'p0': str(pre_alias), 'p1': str(handoff_reason)})
        await asyncio.sleep(2)

    return False


async def _get_builtin_activation_price(
    ctx: HandoffContext,
    pm_activation_ctx: Any = None,
    activation_price_type: str = "LAST",
) -> float:
    market_type = str(ctx.kwargs.get("marketType") or ctx.kwargs.get("market_type") or "FUTURES").strip().upper()
    if market_type == "PM":
        if pm_activation_ctx is None:
            return 0.0
        snapshot = await prediction_market_feed.get_stream_snapshot(
            pm_activation_ctx.provider.provider_id,
            pm_activation_ctx.token_id,
            activation_price_type,
        )
        return pm_select_reference_price(snapshot if isinstance(snapshot, dict) else {}, 0.0)

    exchange = str(ctx.kwargs.get("exchange") or "").strip().lower()
    if not exchange or not ctx.symbol:
        return 0.0
    return _to_float(
        await feed.get_price(
            exchange,
            ctx.symbol,
            task_id=ctx.task_id,
            market_type=market_type,
            account_name=ctx.kwargs.get("account"),
            price_type="LAST",
        ),
        0.0,
    )


async def _wait_for_builtin_activation(ctx: HandoffContext, cancel_event: asyncio.Event) -> bool:
    if ctx.handoff_type != "BRACKET":
        return True

    task = ctx.tasks_db[ctx.task_id]
    params = task.get("params", {}) or {}
    trigger_price = _to_float(params.get("triggerPrice") or ctx.kwargs.get("triggerPrice"), 0.0)
    if trigger_price <= 0:
        return True

    trigger_condition = str(
        params.get("triggerCondition") or ctx.kwargs.get("triggerCondition") or ">="
    ).strip()
    trigger_condition = "<=" if trigger_condition == "<=" else ">="
    market_type = str(ctx.kwargs.get("marketType") or ctx.kwargs.get("market_type") or "FUTURES").strip().upper()
    exchange = str(ctx.kwargs.get("exchange") or "").strip().lower()
    pm_activation_ctx = None
    should_subscribe = market_type != "PM" and bool(exchange and ctx.symbol)
    activation_price_type = pm_get_activation_price_type(ctx.kwargs)
    if market_type == "PM":
        activation_price_type = pm_apply_activation_price_type(task, ctx.kwargs, activation_price_type)

    task["status"] = "WAITING"
    task["progress"] = fi18n(
        "ui.backend.text.handoff_waiting_price_activation",
        {"p0": "--", "p1": trigger_condition, "p2": trigger_price},
    )
    _log(
        ctx.task_id,
        log_message('plans_plan_both_handoff.wait_for_builtin_activation_04', f"{trigger_condition}", f"{trigger_price}")
        + (f" | price_type={activation_price_type}" if market_type == "PM" else ""),
    )

    if market_type == "PM":
        pm_activation_ctx = pm_prepare_context(
            ctx.task_id,
            task,
            ctx.kwargs,
            context_label="HANDOFF_BRACKET_ACTIVATION",
            require_can_submit=False,
            load_account_summary=True,
            use_account_for_resolve=True,
        )
        await pm_subscribe_task_price(
            ctx.task_id,
            task,
            pm_activation_ctx,
            intent=_extract_handoff_feed_intent(ctx.kwargs),
            price_type=activation_price_type,
        )
    elif should_subscribe:
        await feed.subscribe(
            exchange,
            ctx.symbol,
            task_id=ctx.task_id,
            market_type=market_type,
            account_name=ctx.kwargs.get("account"),
            price_type="LAST",
        )

    try:
        while not cancel_event.is_set():
            if str(task.get("status") or "").upper() in {"FAILED", "CANCELLED"}:
                return False

            if consume_skip_builtin_activation(task):
                task["status"] = "RUNNING"
                task["progress"] = fi18n("ui.backend.text.skip_builtin_activation_started")
                task["error"] = None
                _log(ctx.task_id, log_message('plans_plan_both_handoff.wait_for_builtin_activation_03'))
                return True

            current_price = await _get_builtin_activation_price(ctx, pm_activation_ctx, activation_price_type)
            if cancel_event.is_set():
                return False
            stats = task.setdefault("realtime_stats", {})
            stats["activation_current_price"] = current_price
            if market_type == "PM":
                stats["activation_price_type"] = activation_price_type
                stats["trigger_price_type"] = activation_price_type
            task["progress"] = fi18n(
                "ui.backend.text.handoff_waiting_price_activation",
                {"p0": current_price if current_price > 0 else "--", "p1": trigger_condition, "p2": trigger_price},
            )

            if current_price > 0:
                if trigger_condition == ">=" and current_price >= trigger_price:
                    _log(
                        ctx.task_id,
                        log_message('plans_plan_both_handoff.wait_for_builtin_activation_02', f"{current_price}", f"{trigger_price}")
                        + (f" | price_type={activation_price_type}" if market_type == "PM" else ""),
                    )
                    task["status"] = "RUNNING"
                    task["progress"] = fi18n("ui.backend.text.handoff_price_activation_triggered")
                    task["error"] = None
                    return True
                if trigger_condition == "<=" and current_price <= trigger_price:
                    _log(
                        ctx.task_id,
                        log_message('plans_plan_both_handoff.wait_for_builtin_activation_01', f"{current_price}", f"{trigger_price}")
                        + (f" | price_type={activation_price_type}" if market_type == "PM" else ""),
                    )
                    task["status"] = "RUNNING"
                    task["progress"] = fi18n("ui.backend.text.handoff_price_activation_triggered")
                    task["error"] = None
                    return True

            await asyncio.sleep(1)
    finally:
        if pm_activation_ctx is not None:
            await pm_unsubscribe_task_price(ctx.task_id, pm_activation_ctx, price_type=activation_price_type)
        elif should_subscribe:
            await feed.unsubscribe(
                exchange,
                ctx.symbol,
                task_id=ctx.task_id,
                market_type=market_type,
                account_name=ctx.kwargs.get("account"),
                price_type="LAST",
            )

    return False


async def _prefill_custom_relay_waiting_tasks(ctx: HandoffContext, plan_state: Dict[str, Any]) -> None:
    if is_plan_stopping(ctx.tasks_db[ctx.task_id]):
        return
    if not ctx.launcher:
        return
    if ctx.handoff_type == "BRACKET":
        return

    slots = plan_state.get("slots", [])
    queued_configs = plan_state.get("queued_configs", {})
    if not isinstance(queued_configs, dict):
        return

    for relay_idx in (1, 2):
        if relay_idx >= len(slots):
            continue
        if slots[relay_idx].get("child_task_id"):
            continue

        queue_key = _find_queue_key_by_slot(queued_configs, relay_idx)
        if queue_key is None:
            continue

        relay_cfg_raw = queued_configs.get(queue_key)
        if not isinstance(relay_cfg_raw, dict):
            continue
        relay_cfg = relay_cfg_raw.copy()

        strategy_name = relay_cfg.get("strategy_name")
        if not strategy_name:
            continue

        _inject_child_account_symbol_fields(relay_cfg, ctx.kwargs)
        relay_cfg["_si"] = relay_cfg.get("_si", relay_idx)
        relay_cfg["_ti"] = relay_cfg.get("_ti", relay_idx)
        if not relay_cfg.get("_tk"):
            relay_cfg["_tk"] = get_handoff_tray_kind(relay_idx, ctx.handoff_type)

        relay_cfg["_handoff_waiting"] = True
        relay_cfg["_handoff_wait_reason"] = "HEAD_COMPLETE"

        try:
            relay_child_id = await ctx.launcher(strategy_name, relay_cfg, ctx.task_id)
            slots[relay_idx]["child_task_id"] = relay_child_id
            slots[relay_idx]["status"] = "WAITING"
            queued_configs[queue_key] = relay_cfg
            plan_state["queued_configs"] = queued_configs
            _log(ctx.task_id, f"Relay slot #{relay_idx} real WAITING task created: {relay_child_id}")
        except Exception as relay_err:
            _log(ctx.task_id, f"Relay slot #{relay_idx} WAITING task create failed: {relay_err}")


def _unlock_waiting_head_if_ready(
    ctx: HandoffContext,
    head_task_id: Optional[str],
    head_status: str,
    head_slot: Dict[str, Any],
) -> str:
    if is_plan_stopping(ctx.tasks_db[ctx.task_id]):
        return head_status
    if not head_task_id:
        return head_status
    if head_status not in {"WAITING", "PENDING"}:
        return head_status

    head_task = ctx.tasks_db.get(head_task_id)
    if not isinstance(head_task, dict):
        return head_status

    head_params = head_task.get("params", {})
    if not isinstance(head_params, dict):
        return head_status
    if head_params.get("_handoff_waiting") is not True:
        return head_status
    if str(head_params.get("_handoff_wait_reason") or "").upper() != "PLAN_UNLOCK":
        return head_status

    head_params["_handoff_waiting"] = False
    head_params.pop("_handoff_wait_reason", None)
    head_task["params"] = head_params
    head_task["status"] = "RUNNING"
    head_task["progress"] = "Handoff head unlocked"
    head_slot["status"] = "RUNNING"
    _log(ctx.task_id, f"Head task unlocked: {head_task_id}")
    return "RUNNING"


def _apply_calc_price_for_relay(
    config: Dict[str, Any],
    is_long_pos: bool,
    head_avg_price: float,
    pm_tick_size: Optional[Decimal] = None,
) -> None:
    calc_tag = config.get("_calc_tag")
    ratio = _to_float(config.get("_ratio", 0), 0.0)
    if not calc_tag:
        return
    if head_avg_price <= 0:
        return

    target_price = 0.0
    cond = ""

    if is_long_pos:
        if calc_tag == "TP":
            target_price = head_avg_price * (1 + ratio)
            cond = ">="
        elif calc_tag == "SL":
            target_price = head_avg_price * (1 - ratio)
            cond = "<="
    else:
        if calc_tag == "TP":
            target_price = head_avg_price * (1 - ratio)
            cond = "<="
        elif calc_tag == "SL":
            target_price = head_avg_price * (1 + ratio)
            cond = ">="

    market_type = str(config.get("marketType") or config.get("market_type") or "FUTURES").strip().upper()
    strategy_lower = str(config.get("strategy_name") or "").lower()

    if market_type == "PM" and target_price > 0:
        tick_size = _normalize_pm_tick_size(pm_tick_size)
        config["_pm_price_tick_size"] = _format_decimal_float(tick_size)
        target_price_dec = _align_pm_price_toward_reference(target_price, head_avg_price, tick_size)
        target_price = _format_decimal_float(target_price_dec)

    if calc_tag == "TP" and strategy_lower == "limit_in_exchange":
        if market_type == "PM" and _is_pm_bracket_amount_below_limit_min(config):
            config["triggerPrice"] = float(f"{target_price:.8g}")
            config["triggerCondition"] = cond
            config["limitExecutionMode"] = "MARKET"
            config["limitPrice"] = 0
            config["marketSlippageType"] = config.get("marketSlippageType") or "NONE"
            config["marketSlippageValue"] = _to_float(config.get("marketSlippageValue"), 0.0)
            return

        config["limitPrice"] = float(f"{target_price:.8g}")
        config["limitExecutionMode"] = "LIMIT"
        config["triggerPrice"] = 0
        config["triggerCondition"] = ""
        return

    if calc_tag == "SL" and strategy_lower == "limit_in_exchange":
        config["triggerPrice"] = float(f"{target_price:.8g}")
        config["triggerCondition"] = cond
        config["limitExecutionMode"] = "MARKET"
        config["limitPrice"] = 0
        config["marketSlippageType"] = config.get("marketSlippageType") or "NONE"
        config["marketSlippageValue"] = _to_float(config.get("marketSlippageValue"), 0.0)
        return

    if calc_tag == "SL" and strategy_lower == "cond":
        config["triggerPrice"] = float(f"{target_price:.8g}")
        config["triggerCondition"] = cond
        config["triggerPriceRef"] = "LAST" if market_type == "SPOT" else "MARK"
        config["orderType"] = "MARKET"
        config["orderPrice"] = 0
        config["timeInForce"] = "GTC"
        return

    config["triggerPrice"] = float(f"{target_price:.8g}")
    config["triggerCondition"] = cond


async def _unlock_or_launch_relay(
    ctx: HandoffContext,
    slots: list,
    slot_index: int,
    config: Dict[str, Any],
) -> None:
    if is_plan_stopping(ctx.tasks_db[ctx.task_id]):
        return
    strategy_name = config.get("strategy_name")
    strategy_lower = str(strategy_name or "").lower()

    if strategy_lower == "alert":
        old_trigger_price = config.get("triggerPrice")
        config["triggerPrice"] = _sanitize_alert_field(config.get("triggerPrice"), 0.0, float)
        config["triggerFreq"] = _sanitize_alert_field(config.get("triggerFreq"), 15.0, float)
        config["timerInterval"] = _sanitize_alert_field(config.get("timerInterval"), 0.0, float)
        config["volatilityTimeWindow"] = _sanitize_alert_field(config.get("volatilityTimeWindow"), 60.0, float)
        if not config.get("alertMode"):
            config["alertMode"] = "SINGLE"
        if old_trigger_price != config.get("triggerPrice"):
            _log(
                ctx.task_id,
                log_message(
                    'plans_plan_both_handoff.unlock_or_launch_relay_01',
                    f"{repr(old_trigger_price)}",
                    f"{config.get('triggerPrice')}",
                ),
            )

    existing_id = slots[slot_index].get("child_task_id")
    existing_task = ctx.tasks_db.get(existing_id) if existing_id else None

    if isinstance(existing_task, dict) and existing_task.get("status") not in RELAY_TERMINAL_STATUSES:
        existing_params = existing_task.get("params")
        if not isinstance(existing_params, dict):
            existing_params = {}
        merged_params = {**existing_params, **config}
        merged_params["_handoff_waiting"] = False
        merged_params.pop("_handoff_wait_reason", None)
        existing_params.clear()
        existing_params.update(merged_params)
        existing_task["params"] = existing_params
        if existing_task.get("status") in {"WAITING", "PENDING"}:
            existing_task["status"] = "RUNNING"
        existing_task["progress"] = "Handoff relay unlocked"
        slots[slot_index]["status"] = existing_task.get("status", "RUNNING")
        _log(
            ctx.task_id,
            (
                f"   -> unlocked existing relay task: {existing_id} "
                f"amount={merged_params.get('amount')} marketType={merged_params.get('marketType')}"
            ),
        )
        return

    config["_handoff_waiting"] = False
    config.pop("_handoff_wait_reason", None)
    try:
        child_id = await ctx.launcher(strategy_name, config, ctx.task_id)
        slots[slot_index]["child_task_id"] = child_id
        slots[slot_index]["status"] = "PENDING"
        _log(ctx.task_id, f"   -> fallback dispatch success ID: {child_id}")
    except Exception as launch_err:
        _log(ctx.task_id, f"   -> fallback dispatch failed: {launch_err}")


async def _dispatch_relays_when_head_completed(
    ctx: HandoffContext,
    plan_state: Dict[str, Any],
    head_task_id: Optional[str],
) -> bool:
    task = ctx.tasks_db[ctx.task_id]
    if is_plan_stopping(task):
        return False
    slots = plan_state.get("slots", [])
    queued_configs = plan_state.get("queued_configs", {})
    if not isinstance(queued_configs, dict):
        queued_configs = {}
        plan_state["queued_configs"] = queued_configs

    if not await _validate_custom_amounts_or_fail(ctx, queued_configs):
        return False

    head_avg_price = 0.0
    head_filled_qty = 0.0
    head_strategy_lower = ""

    if head_task_id and head_task_id in ctx.tasks_db:
        head_task_obj = ctx.tasks_db.get(head_task_id, {})
        if isinstance(head_task_obj, dict):
            stats = head_task_obj.get("realtime_stats", {})
            if not isinstance(stats, dict):
                stats = {}
            head_strategy_lower = str(
                head_task_obj.get("strategy_name")
                or (head_task_obj.get("params", {}) or {}).get("strategy_name")
                or ""
            ).lower()
        else:
            head_task_obj = {}
            stats = {}

        head_avg_price, head_filled_qty, head_strategy_lower = _resolve_head_fill_snapshot(head_task_obj)
    else:
        head_task_obj = {}

    pending_configs = [cfg for cfg in queued_configs.values() if isinstance(cfg, dict)]
    needs_head_price = any(cfg.get("_calc_tag") for cfg in pending_configs)
    pm_bracket_tick_size: Optional[Decimal] = None
    pm_bracket_tick_resolved = False

    if head_avg_price <= 0 and not needs_head_price and not task.get("_price_not_needed_logged"):
        if head_strategy_lower == "alert":
            _log(ctx.task_id, log_message('plans_plan_both_handoff.dispatch_relays_when_head_completed_12'))
        else:
            _log(ctx.task_id, log_message('plans_plan_both_handoff.dispatch_relays_when_head_completed_11'))
        task["_price_not_needed_logged"] = True

    missing_price = needs_head_price and not 0 < head_avg_price < float("inf")
    missing_bracket_qty = bool(pending_configs) and ctx.handoff_type == "BRACKET" and not 0 < head_filled_qty < float("inf")
    if missing_price or missing_bracket_qty:
        await finish_plan(ctx.task_id, ctx.tasks_db, ctx.global_cancel_map, "FAILED")
        task["error"] = fi18n("ui.backend.text.plan_both_handoff_head_fill_unconfirmed", {"order": head_task_id or "--"})
        return False

    relay_entries = list(_iter_relay_queue_entries(queued_configs))
    for queue_key, slot_idx, _ in relay_entries:
        if slot_idx not in (1, 2):
            continue

        _log(ctx.task_id, log_message('plans_plan_both_handoff.dispatch_relays_when_head_completed_09', f"{slot_idx}"))
        config = queued_configs.pop(queue_key)
        plan_state["queued_configs"] = queued_configs
        if not isinstance(config, dict):
            continue

        is_long_pos = _resolve_head_is_long(head_task_obj, ctx.kwargs)
        if config.get("action") == "CLOSE":
            config["side"] = "SELL" if is_long_pos else "BUY"
            if "futuresSide" in config:
                config["futuresSide"] = config["side"]

        # Force quantity alignment only for Bracket; missing CUSTOM amounts fail upstream.
        if head_filled_qty > 0 and ctx.handoff_type == "BRACKET":
            relay_amount, applied_spot_fee_buffer = _resolve_bracket_relay_amount(
                ctx,
                config,
                head_filled_qty,
            )
            config["amount"] = relay_amount
            config["orderMode"] = "BY_BASE"
            if applied_spot_fee_buffer:
                _log(ctx.task_id, log_message(
                    'plans_plan_both_handoff.dispatch_relays_when_head_completed_08',
                    f"{head_filled_qty}",
                    f"{relay_amount}",
                ))
            else:
                _log(ctx.task_id, log_message('plans_plan_both_handoff.dispatch_relays_when_head_completed_07', f"{relay_amount}"))
            if _is_pm_bracket_config(ctx, config):
                config["_handoff_pm_parent_fill_qty"] = relay_amount
                config["_handoff_pm_parent_fill_price"] = head_avg_price
                config["_handoff_pm_position_hint_created_at"] = datetime.now(timezone.utc).isoformat()

        calc_tag = config.get("_calc_tag")
        if _is_pm_bracket_config(ctx, config) and not pm_bracket_tick_resolved:
            pm_bracket_tick_resolved = True
            pm_bracket_tick_size = await _resolve_pm_bracket_tick_size(ctx, config)
            if pm_bracket_tick_size is not None:
                _log(ctx.task_id, log_message(
                    'plans_plan_both_handoff.dispatch_relays_when_head_completed_06',
                    f"{_format_decimal_float(pm_bracket_tick_size)}",
                ))
        _apply_calc_price_for_relay(config, is_long_pos, head_avg_price, pm_bracket_tick_size)

        if calc_tag and head_avg_price > 0:
            strategy_lower = str(config.get("strategy_name") or "").lower()
            if (
                calc_tag == "TP"
                and strategy_lower == "limit_in_exchange"
                and _is_pm_bracket_config(ctx, config)
                and str(config.get("limitExecutionMode") or "").upper() == "MARKET"
            ):
                _log(
                    ctx.task_id,
                    (
                        log_message(
                            'plans_plan_both_handoff.dispatch_relays_when_head_completed_05',
                            f"{calc_tag}",
                            f"{head_avg_price}",
                            f"{config.get('triggerPrice')}",
                            f"{config.get('triggerCondition')}",
                            f"{config.get('side')}",
                        )
                    ),
                )
            elif calc_tag == "TP" and strategy_lower == "limit_in_exchange":
                _log(
                    ctx.task_id,
                    log_message(
                        'plans_plan_both_handoff.dispatch_relays_when_head_completed_04',
                        f"{calc_tag}",
                        f"{head_avg_price}",
                        f"{config.get('limitPrice')}",
                        f"{config.get('side')}",
                    ),
                )
            elif calc_tag == "SL" and strategy_lower == "cond":
                _log(
                    ctx.task_id,
                    (
                        log_message(
                            'plans_plan_both_handoff.dispatch_relays_when_head_completed_03',
                            f"{calc_tag}",
                            f"{head_avg_price}",
                            f"{config.get('triggerPrice')}",
                            f"{config.get('triggerCondition')}",
                            f"{config.get('side')}",
                        )
                    ),
                )
            elif calc_tag == "SL" and strategy_lower == "limit_in_exchange":
                _log(
                    ctx.task_id,
                    (
                        log_message(
                            'plans_plan_both_handoff.dispatch_relays_when_head_completed_02',
                            f"{calc_tag}",
                            f"{head_avg_price}",
                            f"{strategy_lower.upper()}",
                            f"{config.get('triggerPrice')}",
                            f"{config.get('triggerCondition')}",
                            f"{config.get('side')}",
                        )
                    ),
                )
            else:
                _log(
                    ctx.task_id,
                    (
                        log_message(
                            'plans_plan_both_handoff.dispatch_relays_when_head_completed_01',
                            f"{calc_tag}",
                            f"{head_avg_price}",
                            f"{config.get('triggerPrice')}",
                            f"{config.get('triggerCondition')}",
                            f"{config.get('side')}",
                        )
                    ),
                )

        if ctx.launcher:
            _inject_child_account_symbol_fields(config, ctx.kwargs)
            await _unlock_or_launch_relay(ctx, slots, slot_idx, config)

    return True


def _cancel_all_child_tasks_before_terminal(
    ctx: HandoffContext,
    plan_state: Dict[str, Any],
    reason: str,
) -> None:
    task = ctx.tasks_db[ctx.task_id]

    queued_configs = plan_state.get("queued_configs")
    if isinstance(queued_configs, dict) and queued_configs:
        queued_configs.clear()
        plan_state["queued_configs"] = queued_configs

    cancel_requested_ids = []
    slots = plan_state.get("slots", [])
    if not isinstance(slots, list):
        slots = []

    for slot in slots:
        if not isinstance(slot, dict):
            continue

        child_id = str(slot.get("child_task_id") or "").strip()
        if not child_id:
            continue

        child_task = ctx.tasks_db.get(child_id)
        if not isinstance(child_task, dict):
            continue

        child_status = str(child_task.get("status") or "").upper()
        if child_status in PLAN_TERMINAL_STATUSES:
            slot["status"] = child_status
            continue

        if child_id in ctx.global_cancel_map:
            parent_source = task.get("stop_source")
            request_task_stop(
                child_task, ctx.global_cancel_map[child_id],
                parent_source if parent_source in SYSTEM_STOPS else StopSource.PLAN,
            )
        child_task["progress"] = reason
        slot["status"] = child_status or "SETTLING"
        cancel_requested_ids.append(child_id)

    sync_handoff_relay_runtime(task, ctx.tasks_db)
    if cancel_requested_ids:
        _log(ctx.task_id, log_message(
            'plans_plan_both_handoff.cancel_all_child_tasks_before_terminal_01',
            f"{', '.join(cancel_requested_ids)}",
        ))


def _apply_oco_cancel_if_needed(
    ctx: HandoffContext,
    plan_state: Dict[str, Any],
    relay_1_id: Optional[str],
    relay_2_id: Optional[str],
    r1_status: str,
    r2_status: str,
) -> None:
    if ctx.relay_mode != "CANCEL_OTHER":
        return

    target_cancel = None
    source_relay = None
    if r1_status in RELAY_SUCCESS_TERMINAL_STATUSES and r2_status in RELAY_ACTIVE_STATUSES:
        target_cancel = relay_2_id
        source_relay = "relay_a"
    elif r2_status in RELAY_SUCCESS_TERMINAL_STATUSES and r1_status in RELAY_ACTIVE_STATUSES:
        target_cancel = relay_1_id
        source_relay = "relay_b"

    if not target_cancel or not source_relay:
        return

    target_task = ctx.tasks_db.get(target_cancel, {})
    if not isinstance(target_task, dict):
        return
    if target_task.get("status") == "CANCELLED":
        return
    if target_task.get("_oco_triggered"):
        return

    _log(ctx.task_id, log_message('plans_plan_both_handoff.apply_oco_cancel_if_needed_01', f"{target_cancel}"))
    target_task["_oco_triggered"] = True
    relay_runtime = plan_state["relay_runtime"]
    if relay_runtime.get("oco_cancel_source") is None:
        source_state = relay_runtime.get(source_relay, {})
        relay_runtime["oco_cancel_source"] = {
            "relay": "RELAY_A" if source_relay == "relay_a" else "RELAY_B",
            "relay_label": fi18n('ui.backend.text.plan_both_handoff_build_relay_terminal_event_001') if source_relay == "relay_a" else fi18n('ui.backend.text.plan_both_handoff_build_relay_terminal_event_002'),
            "status": str(
                source_state.get("terminal_status") or source_state.get("current_status") or ""
            ).upper(),
            "time": source_state.get("terminal_time") or datetime.now(timezone.utc).isoformat(),
            "task_id": source_state.get("task_id"),
            "target_task_id": target_cancel,
        }
    if target_cancel in ctx.global_cancel_map:
        request_task_stop(target_task, ctx.global_cancel_map[target_cancel], StopSource.PLAN_OCO)
    task = ctx.tasks_db[ctx.task_id]
    task["status"] = "SETTLING"
    task["progress"] = fi18n("ui.backend.text.plan_waiting_children_terminal", {"p0": 1})


def _aggregate_plan_terminal_status_from_children(
    head_status: str,
    relay_statuses: list[str],
) -> str:
    normalized_head_status = str(head_status or "").upper()
    child_statuses = [normalized_head_status, *[str(status or "").upper() for status in relay_statuses]]

    if child_statuses and all(status == "COMPLETED" for status in child_statuses):
        return "COMPLETED"

    if any(status in {"COMPLETED", "PARTIAL"} for status in child_statuses):
        return "PARTIAL"

    if child_statuses and all(status == "CANCELLED" for status in child_statuses):
        return "CANCELLED"

    return normalized_head_status or "FAILED"


def _collect_existing_child_statuses(ctx: HandoffContext, plan_state: Dict[str, Any]) -> list[str]:
    statuses: list[str] = []
    slots = plan_state.get("slots", [])
    if not isinstance(slots, list):
        return statuses

    for slot in slots:
        if not isinstance(slot, dict):
            continue
        child_id = str(slot.get("child_task_id") or "").strip()
        if not child_id:
            continue
        child_task = ctx.tasks_db.get(child_id)
        if not isinstance(child_task, dict):
            continue
        statuses.append(str(child_task.get("status") or "").upper())

    return statuses


def _resolve_handoff_status_from_child_statuses(child_statuses: list[str]) -> str:
    statuses = [str(status or "").upper() for status in child_statuses if str(status or "").strip()]
    if not statuses:
        return "CANCELLED"
    if any(status not in PLAN_TERMINAL_STATUSES for status in statuses):
        return "CANCELLED"
    if all(status == "COMPLETED" for status in statuses):
        return "COMPLETED"
    if any(status in {"COMPLETED", "PARTIAL"} for status in statuses):
        return "PARTIAL"
    if all(status == "CANCELLED" for status in statuses):
        return "CANCELLED"
    return "FAILED"


async def _settle_after_plan_cancel(ctx: HandoffContext, reason: str) -> None:
    task = ctx.tasks_db[ctx.task_id]
    plan_state = _ensure_plan_state_structure(task)
    _cancel_all_child_tasks_before_terminal(ctx, plan_state, reason)

    await wait_for_plan_children(ctx.task_id, ctx.tasks_db, ctx.global_cancel_map)

    if task.get("_prereq_stop_error"):
        task["status"] = "FAILED"
        task["error"] = task["_prereq_stop_error"]
        sync_handoff_relay_runtime(task, ctx.tasks_db)
        return

    child_statuses = _collect_existing_child_statuses(ctx, plan_state)
    final_status = _resolve_handoff_status_from_child_statuses(child_statuses)
    sync_handoff_relay_runtime(task, ctx.tasks_db)
    task["status"] = final_status
    if final_status == "COMPLETED":
        task["progress"] = fi18n('ui.backend.text.plan_both_handoff_settle_after_plan_cancel_001')
        task["error"] = None
    elif final_status == "PARTIAL":
        task["progress"] = fi18n('ui.backend.text.plan_both_handoff_settle_after_plan_cancel_002')
        task["error"] = None
    elif final_status == "CANCELLED":
        task["progress"] = fi18n('ui.backend.text.plan_both_handoff_settle_after_plan_cancel_003')
        task["error"] = None
    else:
        task["progress"] = fi18n('ui.backend.text.plan_both_handoff_settle_after_plan_cancel_004')
        task["error"] = fi18n('ui.backend.text.plan_both_handoff_settle_after_plan_cancel_005')


async def _try_finalize_plan(
    ctx: HandoffContext,
    plan_state: Dict[str, Any],
    head_status: str,
    r1_status: str,
    r2_status: str,
) -> bool:
    if head_status != "COMPLETED":
        return False

    queued_configs = plan_state.get("queued_configs", {})
    if queued_configs:
        return False

    relay_runtime = plan_state["relay_runtime"]
    existing_relays = []
    if relay_runtime.get("relay_a", {}).get("task_id"):
        existing_relays.append(("relay_a", r1_status))
    if relay_runtime.get("relay_b", {}).get("task_id"):
        existing_relays.append(("relay_b", r2_status))

    if any(status not in PLAN_RELAY_FINISH_STATUSES for _, status in existing_relays):
        return False

    task = ctx.tasks_db[ctx.task_id]

    if not existing_relays:
        _cancel_all_child_tasks_before_terminal(ctx, plan_state, "Handoff plan terminal cleanup")
        await finish_plan(ctx.task_id, ctx.tasks_db, ctx.global_cancel_map, "COMPLETED")
        if task.get("_prereq_stop_error"):
            return True
        task["progress"] = fi18n('ui.backend.text.plan_both_handoff_try_finalize_plan_001')
        task["error"] = None
        return True

    relay_statuses = [status for _, status in existing_relays]
    final_status = _aggregate_plan_terminal_status_from_children(head_status, relay_statuses)
    _cancel_all_child_tasks_before_terminal(ctx, plan_state, "Handoff plan terminal cleanup")
    await wait_for_plan_children(ctx.task_id, ctx.tasks_db, ctx.global_cancel_map)
    if task.get("_prereq_stop_error"):
        task["status"] = "FAILED"
        task["error"] = task["_prereq_stop_error"]
        return True

    if final_status == "COMPLETED":
        task["status"] = "COMPLETED"
        task["progress"] = fi18n('ui.backend.text.plan_both_handoff_try_finalize_plan_002')
        task["error"] = None
        return True

    if final_status == "PARTIAL":
        task["status"] = "PARTIAL"
        task["progress"] = fi18n('ui.backend.text.plan_both_handoff_try_finalize_plan_003')
        task["error"] = None
        return True

    if final_status == "CANCELLED":
        task["status"] = "CANCELLED"
        task["progress"] = fi18n('ui.backend.text.plan_both_handoff_settle_after_plan_cancel_003')
        task["error"] = None
        return True

    task["status"] = final_status
    task["progress"] = fi18n('ui.backend.text.plan_both_handoff_try_finalize_plan_004', {'p0': str(final_status)})
    task["error"] = None if final_status in {"CANCELLED", "PARTIAL"} else fi18n('ui.backend.text.plan_both_handoff_try_finalize_plan_004', {'p0': str(final_status)})
    return True


async def _main_loop(ctx: HandoffContext, cancel_event: asyncio.Event) -> None:
    try:
        while not cancel_event.is_set():
            task = ctx.tasks_db[ctx.task_id]
            plan_state = _ensure_plan_state_structure(task)
            slots = plan_state.get("slots", [])
            queued_configs = plan_state.get("queued_configs", {})

            await _prefill_custom_relay_waiting_tasks(ctx, plan_state)

            # A. Monitor the leading order.
            head_slot = slots[0]
            head_task_id = head_slot.get("child_task_id")
            head_status = _resolve_head_status(ctx.tasks_db, head_task_id)
            if head_task_id:
                head_slot["status"] = head_status

            head_status = _unlock_waiting_head_if_ready(ctx, head_task_id, head_status, head_slot)

            if head_status in {"FAILED", "CANCELLED", "PARTIAL"}:
                _cancel_all_child_tasks_before_terminal(
                    ctx,
                    plan_state,
                    "Handoff head ended before completion",
                )
                await finish_plan(ctx.task_id, ctx.tasks_db, ctx.global_cancel_map, head_status)
                task["error"] = task.get("_prereq_stop_error") or fi18n('ui.backend.text.plan_both_handoff_main_loop_001', {'p0': str(head_status)})
                _log(ctx.task_id, log_message('plans_plan_both_handoff.main_loop_02'))
                break

            # B. Dispatch relays after the leading order completes.
            if head_status == "COMPLETED":
                if not plan_state.get("head_finished"):
                    plan_state["head_finished"] = True
                    _log(ctx.task_id, log_message('plans_plan_both_handoff.main_loop_01', f"{len(queued_configs)}"))

                ok = await _dispatch_relays_when_head_completed(ctx, plan_state, head_task_id)
                if not ok:
                    if str(task.get("status") or "").upper() in PLAN_TERMINAL_STATUSES:
                        _cancel_all_child_tasks_before_terminal(
                            ctx,
                            plan_state,
                            "Handoff relay dispatch aborted before terminal",
                        )
                    break

            # C. Monitor relays and OCO.
            relay_1_id = slots[1].get("child_task_id")
            relay_2_id = slots[2].get("child_task_id")

            r1_status = _resolve_relay_status(ctx.tasks_db, relay_1_id)
            r2_status = _resolve_relay_status(ctx.tasks_db, relay_2_id)

            slots[1]["status"] = r1_status
            slots[2]["status"] = r2_status
            sync_handoff_relay_runtime(task, ctx.tasks_db)

            _apply_oco_cancel_if_needed(ctx, plan_state, relay_1_id, relay_2_id, r1_status, r2_status)

            # D. Determine plan completion.
            if await _try_finalize_plan(ctx, plan_state, head_status, r1_status, r2_status):
                break

            await asyncio.sleep(1)
    except (Exception, ExchangeAuthFailure) as exc:
        _log(ctx.task_id, f"Plan Error: {exc}")
        traceback.print_exc()
        task = ctx.tasks_db[ctx.task_id]
        _cancel_all_child_tasks_before_terminal(
            ctx,
            _ensure_plan_state_structure(task),
            "Handoff runtime exception before terminal",
        )
        await finish_plan(ctx.task_id, ctx.tasks_db, ctx.global_cancel_map, "FAILED")
        task["error"] = task.get("_prereq_stop_error") or str(exc)


async def run(task_id: str, tasks_db: dict, cancel_event: asyncio.Event, **kwargs):
    prereq_id = _normalize_prereq_id(kwargs.get("prereq_id"))
    normalized_handoff_type = normalize_handoff_type(kwargs.get("handoffType"))
    ctx = HandoffContext(
        task_id=task_id,
        tasks_db=tasks_db,
        kwargs=kwargs,
        symbol=_build_handoff_runtime_symbol(kwargs),
        relay_mode=str(kwargs.get("relayMode", "CANCEL_OTHER")),
        handoff_type=normalized_handoff_type,
        prereq_id=prereq_id,
        prereq_condition=normalize_prereq_condition_value(kwargs.get("prereq_condition")),
        prereq_alias=kwargs.get("prereq_alias", prereq_id),
        launcher=kwargs.get("launcher"),
        global_cancel_map=kwargs.get("global_cancel_map", {}),
    )

    task = tasks_db[task_id]
    if task.get("status") in PLAN_TERMINAL_STATUSES:
        return
    if cancel_event.is_set():
        await _settle_after_plan_cancel(ctx, "Handoff plan cancelled before start")
        return
    if prereq_id:
        task["status"] = "WAITING"
        _log(task_id, log_message('plans_plan_both_handoff.run_02', f"{prereq_id}"))

    _log(task_id, f"Plan Init | Type: {ctx.handoff_type} | Mode: {ctx.relay_mode}")

    plan_state = _ensure_plan_state_structure(task)
    for slot_index, config in _build_initial_queued_configs(ctx).items():
        if _find_queue_key_by_slot(plan_state["queued_configs"], slot_index) is None:
            plan_state["queued_configs"][slot_index] = config

    if not ctx.launcher:
        _log(task_id, log_message('plans_plan_both_handoff.run_01'))

    ok = await _wait_for_prerequisite(ctx, cancel_event)
    if not ok:
        if cancel_event.is_set() and str(task.get("status") or "").upper() not in PLAN_TERMINAL_STATUSES:
            await _settle_after_plan_cancel(ctx, "Handoff plan cancelled before start")
        return

    activated = await _wait_for_builtin_activation(ctx, cancel_event)
    if not activated:
        if cancel_event.is_set() and str(task.get("status") or "").upper() not in PLAN_TERMINAL_STATUSES:
            await _settle_after_plan_cancel(ctx, "Handoff plan cancelled before builtin activation")
        return

    await _main_loop(ctx, cancel_event)
    if cancel_event.is_set() and str(task.get("status") or "").upper() not in PLAN_TERMINAL_STATUSES:
        await _settle_after_plan_cancel(ctx, "Handoff plan cancelled")


async def dispatch_child_task(parent_task_id, tasks_db, slot_index, strategy_config, launcher_callback):
    parent = tasks_db.get(parent_task_id)
    if not parent:
        return {"status": "error", "msg": "Parent not found"}

    parent_status = parent.get("status")
    if is_plan_stopping(parent):
        _log(parent_task_id, log_message('plans_plan_both_handoff.dispatch_child_task_01', f"{parent_status}"))
        return {"status": "error", "msg": fi18n('ui.backend.text.plan_stopping_dispatch_rejected')}

    plan_state = _ensure_plan_state_structure(parent)
    slots = plan_state["slots"]
    queued_configs = plan_state["queued_configs"]

    child_params = strategy_config.copy() if isinstance(strategy_config, dict) else {}
    _inject_child_account_symbol_fields(child_params, parent.get("params", {}) or {})
    parent_handoff_type = normalize_handoff_type((parent.get("params", {}) or {}).get("handoffType"))

    tray_slot = child_params.get("_si", slot_index)
    try:
        tray_slot = int(tray_slot)
    except Exception:
        tray_slot = slot_index
    child_params["_si"] = tray_slot

    tray_index = child_params.get("_ti", tray_slot)
    try:
        tray_index = int(tray_index)
    except Exception:
        tray_index = tray_slot
    child_params["_ti"] = tray_index

    if not child_params.get("_tk"):
        child_params["_tk"] = get_handoff_tray_kind(tray_slot, parent_handoff_type)

    if slot_index == 0:
        strategy_name = child_params.get("strategy_name")
        if not strategy_name:
            return {"status": "error", "msg": "No strategy_name provided"}

        existing_id = slots[0].get("child_task_id")
        existing_task = tasks_db.get(existing_id) if existing_id else None

        if parent_status in {"PENDING", "WAITING"}:
            child_params["_handoff_waiting"] = True
            child_params["_handoff_wait_reason"] = "PLAN_UNLOCK"

            if isinstance(existing_task, dict) and existing_task.get("status") not in RELAY_TERMINAL_STATUSES:
                merged_params = {**(existing_task.get("params") or {}), **child_params}
                existing_task["params"] = merged_params
                if existing_task.get("status") in {"WAITING", "PENDING"}:
                    existing_task["status"] = "WAITING"
                existing_task["progress"] = fi18n("ui.backend.text.waiting_handoff_prereq")
                slots[0]["status"] = existing_task.get("status", "WAITING")
                _log(parent_task_id, f"Slot #0 (Head) reused WAITING task: {existing_id}")
                return {"status": "success", "child_id": existing_id, "queued": True}

            child_id = await launcher_callback(strategy_name, child_params, parent_task_id)
            tasks_db[child_id]["status"] = "WAITING"
            tasks_db[child_id]["progress"] = fi18n("ui.backend.text.waiting_handoff_prereq")
            slots[0]["child_task_id"] = child_id
            slots[0]["status"] = "WAITING"
            _log(parent_task_id, f"Slot #0 (Head) real WAITING task created: {child_id}")
            return {"status": "success", "child_id": child_id, "queued": True}

        child_params.pop("_handoff_waiting", None)
        child_params.pop("_handoff_wait_reason", None)
        if isinstance(existing_task, dict) and existing_task.get("status") not in RELAY_TERMINAL_STATUSES:
            merged_params = {**(existing_task.get("params") or {}), **child_params}
            existing_task["params"] = merged_params
            if existing_task.get("status") in {"WAITING", "PENDING"}:
                existing_task["status"] = "RUNNING"
            existing_task["progress"] = "Handoff head updated"
            slots[0]["status"] = existing_task.get("status", "RUNNING")
            _log(parent_task_id, f"Slot #0 (Head) reused task: {existing_id}")
            return {"status": "success", "child_id": existing_id}

        child_id = await launcher_callback(strategy_name, child_params, parent_task_id)
        slots[0]["child_task_id"] = child_id
        slots[0]["status"] = "PENDING"
        return {"status": "success", "child_id": child_id}

    if slot_index in {1, 2}:
        strategy_name = child_params.get("strategy_name")
        if not strategy_name:
            return {"status": "error", "msg": "No strategy_name provided"}

        child_params["_handoff_waiting"] = True
        child_params["_handoff_wait_reason"] = "HEAD_COMPLETE"

        queue_key = _find_queue_key_by_slot(queued_configs, slot_index)
        if queue_key is None:
            queue_key = slot_index
        queued_configs[queue_key] = child_params.copy()
        plan_state["queued_configs"] = queued_configs

        existing_id = slots[slot_index].get("child_task_id")
        existing_task = tasks_db.get(existing_id) if existing_id else None
        if isinstance(existing_task, dict) and existing_task.get("status") not in RELAY_TERMINAL_STATUSES:
            merged_params = {**(existing_task.get("params") or {}), **child_params}
            existing_task["params"] = merged_params
            if existing_task.get("status") in {"WAITING", "PENDING"}:
                existing_task["status"] = "WAITING"
            existing_task["progress"] = f"Handoff relay #{slot_index} waiting for head completion"
            slots[slot_index]["status"] = existing_task.get("status", "WAITING")
            _log(parent_task_id, f"Slot #{slot_index} reused WAITING task: {existing_id}")
            return {"status": "success", "child_id": existing_id, "queued": True}

        child_id = await launcher_callback(strategy_name, child_params, parent_task_id)
        slots[slot_index]["child_task_id"] = child_id
        slots[slot_index]["status"] = "WAITING"
        _log(parent_task_id, f"Slot #{slot_index} real WAITING task created: {child_id}")
        return {"status": "success", "child_id": child_id, "queued": True}

    return {"status": "error", "msg": "Invalid slot index"}


def validate_update(task: dict, update_payload: dict) -> None:
    """Validate parameter updates requested by Main; raise ValueError on failure."""
    if "prereq_id" in update_payload or "prereq_condition" in update_payload:
        status = str(task.get("status") or "").upper()
        if status not in ["DRAFT", "WAITING", "PENDING"]:
            raise ValueError(fi18n('ui.backend.text.plan_both_gc_validate_update_001', {'p0': str(status)}))


def on_child_task_cancelled(
    parent_task: Dict[str, Any],
    child_task: Dict[str, Any],
    tasks_db: Dict[str, Any],
    cancellation_events: Dict[str, Any],
) -> None:
    plan_state = _ensure_plan_state_structure(parent_task)
    child_params = child_task.get("params", {}) if isinstance(child_task, dict) else {}
    if not isinstance(child_params, dict):
        child_params = {}

    slot_index = _normalize_slot_index(child_params.get("_si"))
    if slot_index not in {0, 1, 2}:
        return

    if slot_index in {1, 2}:
        _clear_queue_entry_for_slot(plan_state, slot_index)

    if not _is_waiting_handoff_child(child_task):
        return

    child_task_id = str(child_task.get("task_id") or "").strip()
    if _detach_waiting_child_binding(plan_state, slot_index, child_task_id=child_task_id):
        _log(
            str(parent_task.get("task_id") or ""),
            f"Detached waiting child after cancel: slot={slot_index}, child={child_task_id or '--'}",
        )


def before_apply_tray_updates(
    parent_task: Dict[str, Any],
    tasks_db: Dict[str, Any],
    updates: Any,
    cancellation_events: Dict[str, Any],
) -> None:
    if not isinstance(updates, list):
        return

    plan_state = _ensure_plan_state_structure(parent_task)

    for raw_update in updates:
        if not isinstance(raw_update, dict):
            continue

        op = str(raw_update.get("o") or "").strip().lower()
        if op not in {TRAY_OP_RECYCLE, TRAY_OP_DEPRECATE}:
            continue

        slot_index = _normalize_slot_index(raw_update.get("s"))
        if slot_index not in {0, 1, 2}:
            continue

        if slot_index in {1, 2}:
            _clear_queue_entry_for_slot(plan_state, slot_index)

        target_task_id = _resolve_tray_task_id_for_update(plan_state, raw_update)
        if not target_task_id:
            continue

        target_task = tasks_db.get(target_task_id)
        if not _is_waiting_handoff_child(target_task):
            continue

        _detach_waiting_child_binding(plan_state, slot_index, child_task_id=target_task_id)
