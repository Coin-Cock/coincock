"""Task controls extracted from main.py."""

from main_app.log_text import log_message
import asyncio
import importlib
from datetime import datetime, timezone
import inspect
from typing import Any, Callable, Dict, Optional

import exchanges.utils as exchange_utils
from fastapi import HTTPException
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules import module_alert_composite_parent_child_control, module_history_processes, module_history_records
from plans.PlanTray import export_plan_trays_to_plan_state
from plans.plan_CPM_terminal_close_transcription import finalize_terminal_close_transcription_flags
from plans.terminal_control import finish_plan, is_plan_stopping, request_children_cancel
from main_modules.task_stop_reason import SYSTEM_STOPS, StopSource, request_task_stop
from main_modules.task_terminal_banner import task_stop_text, with_terminal_banner
from strategies.builtin_activation_control import request_skip_builtin_activation
from main_modules.module_task_activation import can_manually_activate
from main_modules.trading_auth_failure import RUNNERS

ACTIVE_TASKS: Dict[str, Dict[str, Any]] = {}
CANCELLATION_EVENTS: Dict[str, asyncio.Event] = {}
DELETED_RECORD_TOMBSTONES: Dict[str, float] = {}
SUPPORTED_FEED_MODES = {"THRIFTY", "SAVER", "PRECISION", "NONE"}
TASK_TERMINAL_STATUSES = {"COMPLETED", "CANCELLED", "FAILED", "PARTIAL"}
ALERT_PRICE_TYPE_RELEVANT_MODES = {"SINGLE", "AVERAGE", "VOLATILITY_SINGLE", "VOLATILITY_FORMULA", "RELATIVE_STRENGTH"}
PM_ALERT_MODES = {"PM_PRICE", "PM_AVERAGE", "PM_VOLATILITY"}
SM_ALERT_MODES = {"SOCIAL_MEDIA"}
PM_ALERT_PRICE_TYPES = {"LAST", "MID", "BEST_BID", "BEST_ASK"}
PM_SWITCHABLE_STRATEGY_MODULE_MAP = {
    "alert": "pm_alert",
    "break_even": "pm_break_even",
    "chase": "pm_chase",
    "limit": "pm_limit",
    "limit_in_exchange": "pm_limit",
    "trail": "pm_trail",
    "btd": "pm_btd",
    "twap": "pm_twap",
    "twbp": "pm_twbp",
    "signal": "pm_signal",
    "wick": "pm_wick",
}


def _noop_export_all_plan_trays():
    return None


_export_all_plan_trays = _noop_export_all_plan_trays


async def _noop_notify_feed_intent_changed(
    task_id: str,
    source_mode: str,
    target_mode: str,
    scope: str,
):
    return True, "ok"


_notify_feed_intent_changed = _noop_notify_feed_intent_changed


async def _noop_resolve_feed_actual_source(task_id: str):
    return "-"


_resolve_feed_actual_source = _noop_resolve_feed_actual_source


def normalize_feed_mode(raw: Any, fallback: str = "SAVER") -> str:
    value = str(raw or "").strip().upper()
    if value in SUPPORTED_FEED_MODES:
        return value
    fallback_value = str(fallback or "").strip().upper()
    if fallback_value in SUPPORTED_FEED_MODES:
        return fallback_value
    return "SAVER"


def parse_feed_mode(raw: Any) -> Optional[str]:
    value = str(raw or "").strip().upper()
    if value in SUPPORTED_FEED_MODES:
        return value
    return None


def normalize_market_type(raw: Any, fallback: str = "FUTURES") -> str:
    value = str(raw or "").strip().upper()
    if value in {"SPOT", "CASH"}:
        return "SPOT"
    if value in {"FUTURES", "FUTURE", "SWAP", "PERP", "PERPETUAL", "CONTRACT"}:
        return "FUTURES"
    fb = str(fallback or "").strip().upper()
    if fb in {"SPOT", "FUTURES"}:
        return fb
    return "FUTURES"


def _normalize_runtime_market_type(raw: Any) -> str:
    value = str(raw or "").strip().upper()
    if value in {"PM", "PREDICTION_MARKET"}:
        return "PM"
    return ""


def _resolve_task_runtime_module_name(task: Dict[str, Any]) -> str:
    from strategies.alert_modules.position_quantity_data import is_position_quantity_alert
    from strategies.alert_modules.webhook import uses_native_event_runtime
    if is_position_quantity_alert(task.get("strategy_name"), task.get("params")):
        return "alert"
    strategy_name = str(task.get("strategy_name") or "").strip()
    params = task.get("params")
    if not isinstance(params, dict):
        params = {}
    alert_mode = str(params.get("alertMode") or params.get("alert_mode") or "").strip().upper()
    if uses_native_event_runtime(strategy_name, params):
        return "alert"
    if strategy_name == "alert" and alert_mode in SM_ALERT_MODES:
        return "sm_alert"
    market_type = _normalize_runtime_market_type(params.get("marketType") or params.get("market_type"))
    if market_type == "PM":
        return PM_SWITCHABLE_STRATEGY_MODULE_MAP.get(strategy_name, strategy_name)
    return strategy_name


def get_default_feed_mode() -> str:
    return normalize_feed_mode(getattr(exchange_utils, "FEED_MODE", "SAVER"))


def _run_parent_plan_child_cancel_hook(task: Optional[Dict[str, Any]]) -> None:
    if not isinstance(task, dict):
        return

    parent_id = str(task.get("parent_id") or "").strip()
    if not parent_id:
        return

    parent_task = ACTIVE_TASKS.get(parent_id)
    if not isinstance(parent_task, dict):
        return

    strategy_name = str(parent_task.get("strategy_name") or "").strip()
    if not strategy_name.startswith("plan_"):
        return

    try:
        plan_mod = importlib.import_module(f"plans.{strategy_name}")
    except ImportError:
        return

    hook = getattr(plan_mod, "on_child_task_cancelled", None)
    if not callable(hook):
        return

    try:
        hook(
            parent_task=parent_task,
            child_task=task,
            tasks_db=ACTIVE_TASKS,
            cancellation_events=CANCELLATION_EVENTS,
        )
    except Exception as exc:
        _print_scoped_task_log(
            parent_id,
            parent_task,
            log_message('main_modules_module_task.run_parent_plan_child_cancel_hook_01', f"{exc}"),
            flush=True,
        )


def _task_requires_forced_precision(task: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(task, dict):
        return False
    strategy_name = str(task.get("strategy_name") or "").strip().lower()
    if strategy_name == "ladder":
        return True
    if strategy_name != "alert":
        return False
    params = task.get("params")
    if not isinstance(params, dict):
        return False
    exchange_id = str(params.get("exchange") or "").strip().lower()
    if exchange_id != "hyperliquid":
        return False
    alert_mode = str(params.get("alertMode") or params.get("alert_mode") or "SINGLE").strip().upper()
    if alert_mode not in ALERT_PRICE_TYPE_RELEVANT_MODES:
        return False
    price_type = str(params.get("priceType") or params.get("price_type") or "LAST").strip().upper()
    return price_type == "LAST"


def _task_requires_no_feed(task: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(task, dict):
        return False
    strategy_name = str(task.get("strategy_name") or "").strip().lower()
    if _is_social_media_alert_task(task):
        return True
    from strategies.alert_modules.webhook import requires_no_market_feed
    if requires_no_market_feed(task):
        return True
    return strategy_name in {"signal", "pm_signal"}


def _is_social_media_alert_task(task: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(task, dict):
        return False
    if str(task.get("strategy_name") or "").strip().lower() != "alert":
        return False
    params = _get_task_params(task)
    alert_mode = str(params.get("alertMode") or params.get("alert_mode") or "").strip().upper()
    return alert_mode in SM_ALERT_MODES


def _get_task_params(task: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(task, dict):
        return {}
    params = task.get("params")
    return params if isinstance(params, dict) else {}


def _resolve_task_subscription_price_type(task: Optional[Dict[str, Any]], resolved_mode: str) -> tuple[str, bool]:
    params = _get_task_params(task)
    strategy_name = str((task or {}).get("strategy_name") or "").strip().lower()
    market_type = _normalize_runtime_market_type(params.get("marketType") or params.get("market_type"))
    alert_mode = str(
        params.get("pmAlertMode")
        or params.get("pm_alert_mode")
        or params.get("alertMode")
        or params.get("alert_mode")
        or ""
    ).strip().upper()

    if strategy_name == "alert" and (market_type == "PM" or alert_mode in PM_ALERT_MODES):
        price_type = str(
            params.get("priceType")
            or params.get("price_type")
            or params.get("pmPriceType")
            or params.get("pm_price_type")
            or ""
        ).strip().upper() or "LAST"
        return price_type, True

    if strategy_name == "alert" and alert_mode in SM_ALERT_MODES:
        return "LAST", False

    if strategy_name == "limit_in_exchange" and market_type == "PM":
        return "LAST", False

    if strategy_name == "alert":
        alert_mode = str(params.get("alertMode") or params.get("alert_mode") or "SINGLE").strip().upper()
        if alert_mode in ALERT_PRICE_TYPE_RELEVANT_MODES:
            price_type = str(params.get("priceType") or params.get("price_type") or "").strip().upper() or "LAST"
            return price_type, True
        return "LAST", False

    if str(params.get("exchange") or "").strip().lower() == "hyperliquid" and normalize_feed_mode(resolved_mode) in {"SAVER", "THRIFTY"}:
        return "MID", False
    return "LAST", False


def _normalize_task_id(value: Any) -> str:
    return str(value or "").strip()


def _is_task_terminal(task: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(task, dict):
        return True
    return str(task.get("status") or "").strip().upper() in TASK_TERMINAL_STATUSES


def _is_twap_family_strategy(strategy_name: Any) -> bool:
    return str(strategy_name or '').strip().lower() in {'twap', 'twbp', 'pm_twap', 'pm_twbp'}


def _is_plan_gated_waiting_task(task: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(task, dict):
        return False
    params = task.get('params')
    if not isinstance(params, dict):
        return False
    return any(params.get(key) is True for key in ('_cpm_waiting', '_gc_waiting', '_handoff_waiting'))


def set_task_feed_mode_fields(task: Dict[str, Any], mode: str) -> str:
    if _task_requires_no_feed(task):
        normalized_mode = "NONE"
    else:
        normalized_mode = "PRECISION" if _task_requires_forced_precision(task) else normalize_feed_mode(mode)
    params = task.get("params")
    if not isinstance(params, dict):
        params = {}
        task["params"] = params
    params["feedMode"] = normalized_mode
    params["feed_mode"] = normalized_mode
    params["marketFeedMode"] = normalized_mode
    params["market_feed_mode"] = normalized_mode
    return normalized_mode


async def update_task_alias_api(task_id: str, alias: Any):
    normalized_task_id = _normalize_task_id(task_id)
    if normalized_task_id not in ACTIVE_TASKS:
        raise HTTPException(status_code=404, detail=fi18n("ui.backend.text.task_not_found"))

    task = ACTIVE_TASKS[normalized_task_id]
    from strategies.alert_modules.webhook import validate_alias_update
    validate_alias_update(task, alias)
    current_alias = _resolve_task_alias_value(task)
    next_alias = _apply_task_alias_value(task, alias)
    if current_alias != next_alias:
        _print_scoped_task_log(normalized_task_id, task, log_message(
            'main_modules_module_task.update_task_alias_api_01',
            f"{current_alias or '--'}",
            f"{next_alias or '--'}",
        ))
        module_history_records.persist_snapshot(ACTIVE_TASKS, force=True)
    return {
        "status": "success",
        "task_id": normalized_task_id,
        "alias": next_alias,
        "task": task,
    }


def extract_task_feed_mode(task: Optional[Dict[str, Any]], fallback: str = "SAVER") -> str:
    if not isinstance(task, dict):
        return normalize_feed_mode(None, fallback)
    if _task_requires_no_feed(task):
        return "NONE"
    params = task.get("params")
    if not isinstance(params, dict):
        return normalize_feed_mode(None, fallback)
    return normalize_feed_mode(
        params.get("feedMode")
        or params.get("feed_mode")
        or params.get("marketFeedMode")
        or params.get("market_feed_mode"),
        fallback,
    )


def _resolve_task_alias_value(task: Optional[Dict[str, Any]]) -> str:
    if not isinstance(task, dict):
        return ""
    params = task.get("params")
    if not isinstance(params, dict):
        params = {}
    return str(
        params.get("taskAlias")
        or params.get("task_alias")
        or task.get("taskAlias")
        or task.get("task_alias")
        or ""
    ).strip()


def _apply_task_alias_value(task: Dict[str, Any], alias: Any) -> str:
    params = task.get("params")
    if not isinstance(params, dict):
        params = {}
        task["params"] = params
    normalized_alias = str(alias or "").strip()
    params["taskAlias"] = normalized_alias
    params["task_alias"] = normalized_alias
    task["taskAlias"] = normalized_alias
    task["task_alias"] = normalized_alias
    return normalized_alias


def has_explicit_task_feed_mode(task: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(task, dict):
        return False
    params = task.get("params")
    if not isinstance(params, dict):
        return False
    return parse_feed_mode(
        params.get("feedMode")
        or params.get("feed_mode")
        or params.get("marketFeedMode")
        or params.get("market_feed_mode"),
    ) is not None


def resolve_task_feed_mode(task_id: str, fallback: str = "SAVER") -> str:
    task = ACTIVE_TASKS.get(task_id)
    if not task:
        return normalize_feed_mode(None, fallback)
    if _task_requires_no_feed(task):
        return set_task_feed_mode_fields(task, "NONE")
    if _task_requires_forced_precision(task):
        return set_task_feed_mode_fields(task, "PRECISION")
    resolved_fallback = normalize_feed_mode(fallback, get_default_feed_mode())
    parent_id = task.get("parent_id")
    if parent_id and parent_id in ACTIVE_TASKS:
        parent_mode = extract_task_feed_mode(ACTIVE_TASKS.get(parent_id), fallback=resolved_fallback)
        # The parent controls child feed modes.
        return set_task_feed_mode_fields(task, parent_mode)

    if has_explicit_task_feed_mode(task):
        return extract_task_feed_mode(task, fallback=resolved_fallback)

    # Initialize missing feed-mode fields on first resolution so later global changes do not affect them.
    return set_task_feed_mode_fields(task, resolved_fallback)


def resolve_task_market_type(task_id: str, fallback: str = "FUTURES") -> str:
    task = ACTIVE_TASKS.get(task_id)
    if not isinstance(task, dict):
        return normalize_market_type(None, fallback)

    params = task.get("params")
    if not isinstance(params, dict):
        params = {}

    market_type = normalize_market_type(
        params.get("marketType")
        or params.get("market_type")
        or params.get("market_type_code"),
        fallback="",
    )
    if market_type:
        return market_type

    parent_id = task.get("parent_id")
    if parent_id and parent_id in ACTIVE_TASKS:
        return resolve_task_market_type(parent_id, fallback=fallback)

    return normalize_market_type(None, fallback)


def resolve_task_account_name(task_id: str) -> str:
    task = ACTIVE_TASKS.get(task_id)
    if not isinstance(task, dict):
        return ""

    params = task.get("params")
    if not isinstance(params, dict):
        params = {}

    account_name = str(
        params.get("account")
        or params.get("account_name")
        or params.get("accountName")
        or ""
    ).strip()
    if account_name:
        return account_name

    parent_id = task.get("parent_id")
    if parent_id and parent_id in ACTIVE_TASKS:
        return resolve_task_account_name(parent_id)

    return ""


def build_task_feed_profile(task_id: str, fallback_mode: str = "SAVER") -> Dict[str, Any]:
    task = ACTIVE_TASKS.get(task_id) or {}
    resolved_mode = resolve_task_feed_mode(task_id, fallback=fallback_mode)
    resolved_price_type, price_type_explicit = _resolve_task_subscription_price_type(task, resolved_mode)
    return {
        "intent": resolved_mode,
        "market_type": resolve_task_market_type(task_id, fallback="FUTURES"),
        "account_name": resolve_task_account_name(task_id),
        "scope_tag": _task_feed_scope_tag(task_id, task),
        "price_type": resolved_price_type,
        "price_type_explicit": price_type_explicit,
    }


def _task_feed_scope_tag(task_id: str, task: Optional[Dict[str, Any]]) -> str:
    strategy_name = _resolve_task_runtime_module_name(task or {})
    prefix_map = {
        "limit_in_exchange": "LIMIT",
        "ladder": "LADDER",
        "pm_break_even": "PM-BE",
        "pm_chase": "PM-CHASE",
        "pm_limit": "PM-LIMIT",
        "pm_alert": "PM-ALERT",
        "sm_alert": "SM-ALERT",
        "pm_signal": "PM-SIGNAL",
        "pm_trail": "PM-TRAIL",
        "pm_btd": "PM-BTD",
        "pm_twap": "PM-TWAP",
        "pm_twbp": "PM-TWBP",
        "pm_wick": "PM-WICK",
        "controlprocess": "CTRL",
    }
    if strategy_name in prefix_map:
        prefix = prefix_map[strategy_name]
    else:
        prefix = strategy_name.upper() if strategy_name else "TASK"
    normalized_task_id = str(task_id or "").strip()
    suffix = normalized_task_id or "000000"
    return f"{prefix}-{suffix}"


def _cancel_log_scope_tag(task_id: str, task: Optional[Dict[str, Any]]) -> str:
    normalized_task_id = str(task_id or "").strip()
    strategy_name = str((task or {}).get("strategy_name") or "").strip()
    if strategy_name.startswith("plan_"):
        plan_prefix_map = {
            "plan_both_Scaled": "SCALED",
            "plan_both_CPM": "CPM",
            "plan_both_CFswing01": "CFSWING01",
            "plan_both_CFswing02": "CFSWING02",
            "plan_both_handoff": "HANDOFF",
            "plan_both_gc": "GC",
            "plan_both_grid01": "GRID01",
            "plan_both_grid02": "GRID02",
        }
        prefix = plan_prefix_map.get(
            strategy_name,
            strategy_name.replace("plan_both_", "").replace("plan_", "").upper() or "PLAN",
        )
        suffix = normalized_task_id or "0000"
        return f"{prefix}-{suffix}"
    return _task_feed_scope_tag(task_id, task)


def _print_scoped_task_log(task_id: str, task: Optional[Dict[str, Any]], message: str, *, flush: bool = True):
    scope_tag = _cancel_log_scope_tag(task_id, task)
    t_str = exchange_utils.format_log_time_utc()
    print(f"[{t_str}] [{scope_tag}] {message}", flush=flush)


def set_runtime(
    *,
    active_tasks: Dict[str, Dict[str, Any]],
    cancellation_events: Dict[str, asyncio.Event],
    deleted_record_tombstones: Dict[str, float],
    export_all_plan_trays_cb: Callable[[], None],
    notify_feed_intent_changed_cb: Optional[Callable[[str, str, str, str], Any]] = None,
    resolve_feed_actual_source_cb: Optional[Callable[[str], Any]] = None,
):
    global ACTIVE_TASKS, CANCELLATION_EVENTS, _export_all_plan_trays
    global _notify_feed_intent_changed, _resolve_feed_actual_source, DELETED_RECORD_TOMBSTONES
    ACTIVE_TASKS = active_tasks
    CANCELLATION_EVENTS = cancellation_events
    DELETED_RECORD_TOMBSTONES = deleted_record_tombstones
    module_alert_composite_parent_child_control.alert_composite_set_active_tasks_store(active_tasks)
    _export_all_plan_trays = export_all_plan_trays_cb
    if callable(notify_feed_intent_changed_cb):
        _notify_feed_intent_changed = notify_feed_intent_changed_cb
    if callable(resolve_feed_actual_source_cb):
        _resolve_feed_actual_source = resolve_feed_actual_source_cb


async def pause_task_api(task_id: str):
    normalized_task_id = _normalize_task_id(task_id)
    if normalized_task_id not in ACTIVE_TASKS:
        raise HTTPException(status_code=404, detail=fi18n("ui.backend.text.task_not_found"))

    task = ACTIVE_TASKS[normalized_task_id]
    if task.get("strategy_name") == "alert":
        module_alert_composite_parent_child_control.alert_composite_assert_manual_control_allowed(
            normalized_task_id
        )
    
    can_pause = task['status'] in ['RUNNING', 'WAITING', 'EX_WAITING']
    if task.get('strategy_name') == 'plan_both_CPM' and task.get('status') == 'PENDING':
        can_pause = True

    if can_pause:
        if task['status'] == 'EX_WAITING':
            task['paused_exchange_status'] = 'EX_WAITING'
        task['status'] = 'PAUSED'
        _print_scoped_task_log(normalized_task_id, task, log_message('main_modules_module_task.pause_task_api_02'))
        
        if task['strategy_name'] == 'alert':
            for other_id, other_task in ACTIVE_TASKS.items():
                if other_task.get('strategy_name') == 'signal' and other_task.get('params', {}).get('targetTaskId') == normalized_task_id:
                    if other_task['status'] in ['RUNNING', 'WAITING']: other_task['status'] = 'PAUSED'
            if task['strategy_name'] == 'alert':
                module_alert_composite_parent_child_control.alert_composite_handle_parent_pause(
                    normalized_task_id,
                    task,
                    log_callback=_print_scoped_task_log,
                )
        
        if task['strategy_name'] == 'plan_both_CPM':
            trigger_type = str(task.get('params', {}).get('cpmTriggerType', 'PNL') or 'PNL').upper()
            if trigger_type == 'FORMULA':
                return {"status": "success"}
            count = 0
            for cid, ctask in ACTIVE_TASKS.items():
                if ctask.get('parent_id') == normalized_task_id and ctask.get('strategy_name') == 'alert':
                    if ctask['status'] in ['RUNNING', 'WAITING']:
                        ctask['status'] = 'PAUSED'
                        count += 1
            if count > 0:
                _print_scoped_task_log(normalized_task_id, task, log_message('main_modules_module_task.pause_task_api_01', f"{count}"))

    return {"status": "success"}


async def set_task_feed_mode_api(task_id: str, mode: Any):
    from strategies.alert_modules.position_quantity_data import is_position_quantity_alert, PREFIX
    if task_id not in ACTIVE_TASKS:
        raise HTTPException(status_code=404, detail=fi18n("ui.backend.text.task_not_found"))

    task = ACTIVE_TASKS[task_id]
    strategy_name = str(task.get("strategy_name") or "")
    if strategy_name.startswith("plan_"):
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.plan_feed_mode_use_plan_api"))
    if task.get("parent_id"):
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.child_task_feed_mode_managed_by_parent"))

    status_upper = str(task.get("status") or "").upper()
    if status_upper in TASK_TERMINAL_STATUSES:
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.task_finished_feed_mode_readonly"))

    parsed_mode = parse_feed_mode(mode)
    if not parsed_mode:
        raise HTTPException(status_code=400, detail="Invalid feed mode, allowed: THRIFTY/SAVER/PRECISION/NONE")
    if is_position_quantity_alert(strategy_name, _get_task_params(task)):
        if parsed_mode != "SAVER":
            raise HTTPException(status_code=400, detail=fi18n(PREFIX + "rest_only"))
        return {"status": "success", "task_id": task_id, "feedMode": set_task_feed_mode_fields(task, "SAVER")}
    if _task_requires_no_feed(task):
        if parsed_mode != "NONE":
            from strategies.alert_modules.webhook import no_feed_reason
            no_feed_key = no_feed_reason(_get_task_params(task))
            raise HTTPException(status_code=400, detail=fi18n(no_feed_key))
        normalized_mode = set_task_feed_mode_fields(task, "NONE")
        return {
            "status": "success",
            "task_id": task_id,
            "feedMode": normalized_mode,
            "feed_mode": normalized_mode,
            "message": "Mode unchanged",
        }
    if _task_requires_forced_precision(task) and parsed_mode != "PRECISION":
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.task_forced_precision_feed_mode"))

    current_mode = extract_task_feed_mode(task, fallback=get_default_feed_mode())
    if parsed_mode == current_mode:
        normalized_mode = set_task_feed_mode_fields(task, parsed_mode)
        return {
            "status": "success",
            "task_id": task_id,
            "feedMode": normalized_mode,
            "feed_mode": normalized_mode,
            "message": "Mode unchanged",
        }

    scope_tag = _task_feed_scope_tag(task_id, task)
    normalized_mode = set_task_feed_mode_fields(task, parsed_mode)
    notify_ok = True
    notify_msg = "ok"
    try:
        notify_result = _notify_feed_intent_changed(task_id, current_mode, parsed_mode, scope_tag)
        if inspect.isawaitable(notify_result):
            notify_ok, notify_msg = await notify_result
        else:
            notify_ok, notify_msg = notify_result
    except Exception as e:
        notify_ok = False
        notify_msg = str(e)
    if not notify_ok:
        set_task_feed_mode_fields(task, current_mode)
        raise HTTPException(
            status_code=503,
            detail=fi18n("ui.backend.text.feed_mode_switch_failed", {"p0": notify_msg}),
        )

    return {
        "status": "success",
        "task_id": task_id,
        "feedMode": normalized_mode,
        "feed_mode": normalized_mode,
        "message": notify_msg,
    }


async def resume_task_api(task_id: str):
    normalized_task_id = _normalize_task_id(task_id)
    if normalized_task_id not in ACTIVE_TASKS:
        raise HTTPException(status_code=404, detail=fi18n("ui.backend.text.task_not_found"))
    task = ACTIVE_TASKS[normalized_task_id]

    if task.get("strategy_name") == "alert":
        module_alert_composite_parent_child_control.alert_composite_assert_manual_control_allowed(
            normalized_task_id
        )
    
    if task['strategy_name'] == 'signal':
        target_id = task.get('params', {}).get('targetTaskId')
        if target_id and target_id in ACTIVE_TASKS:
            if ACTIVE_TASKS[target_id].get('status') == 'PAUSED': raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.linked_alert_still_paused"))
            
    if task['status'] == 'PAUSED':
        if task.get('strategy_name') == 'plan_both_CPM':
            trigger_type = str(task.get('params', {}).get('cpmTriggerType', 'PNL') or 'PNL').upper()
            if trigger_type == 'PNL':
                task['status'] = 'PENDING'
                task['progress'] = fi18n("ui.backend.text.progress_waiting_sync_position_market")
            else:
                formula_sync_pending = bool(task.get('plan_state', {}).get('formula_sync_pending'))
                if formula_sync_pending:
                    task['status'] = 'PENDING'
                    task['progress'] = fi18n("ui.backend.text.progress_waiting_sync_alert_group")
                else:
                    task['status'] = 'RUNNING'
        elif 'paused_exchange_status' in task:
            task['status'] = task.pop('paused_exchange_status')
        else:
            task['status'] = 'RUNNING'

        _print_scoped_task_log(normalized_task_id, task, log_message('main_modules_module_task.resume_task_api_01'))

        if task['strategy_name'] == 'alert':
            module_alert_composite_parent_child_control.alert_composite_handle_parent_resume(
                normalized_task_id,
                task,
                log_callback=_print_scoped_task_log,
            )

        if task['strategy_name'] == 'plan_both_CPM':
            trigger_type = str(task.get('params', {}).get('cpmTriggerType', 'PNL') or 'PNL').upper()
            if trigger_type == 'FORMULA':
                return {"status": "success"}

    return {"status": "success"}

async def manual_trigger_cpm(task_id: str):
    if task_id not in ACTIVE_TASKS:
        raise HTTPException(status_code=404, detail="Task not found")
    
    task = ACTIVE_TASKS[task_id]
    if task.get('strategy_name') != 'plan_both_CPM':
        raise HTTPException(status_code=400, detail="Only CPM plan supports manual trigger")

    current_status = str(task.get('status') or '').strip().upper()
    if current_status not in {'RUNNING', 'PAUSED', 'PENDING'}:
        raise HTTPException(status_code=400, detail="Only actionable CPM plans support manual trigger")
    
    # Inject the CPM manual-trigger marker for the plan loop.
    if 'plan_state' not in task:
        task['plan_state'] = {}
    task['plan_state']['manual_trigger_request'] = True
    _print_scoped_task_log(task_id, task, log_message('main_modules_module_task.manual_trigger_cpm_01'))
    return {"status": "success", "message": fi18n("ui.backend.text.trigger_command_sent")}


def _can_manually_activate_task(task_id: str, task: Dict[str, Any]) -> bool:
    return can_manually_activate(
        task_id, task, ACTIVE_TASKS, _resolve_task_runtime_module_name(task),
        CANCELLATION_EVENTS.get(task_id),
    )


async def manual_activate_task_api(task_id: str):
    normalized_task_id = _normalize_task_id(task_id)
    task = ACTIVE_TASKS.get(normalized_task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    if not _can_manually_activate_task(normalized_task_id, task):
        raise HTTPException(
            status_code=400,
            detail=fi18n("ui.backend.text.manual_activation_unavailable"),
        )
    return await skip_builtin_activation_api(normalized_task_id)


async def skip_builtin_activation_api(task_id: str):
    normalized_task_id = _normalize_task_id(task_id)
    if normalized_task_id not in ACTIVE_TASKS:
        raise HTTPException(status_code=404, detail="Task not found")

    task = ACTIVE_TASKS[normalized_task_id]
    strategy_name = _resolve_task_runtime_module_name(task)
    if not strategy_name:
        raise HTTPException(status_code=400, detail="Task strategy invalid")

    module_path = f"plans.{strategy_name}" if strategy_name.startswith("plan_") else f"strategies.{strategy_name}"
    try:
        target_module = importlib.import_module(module_path)
    except ImportError as exc:
        raise HTTPException(status_code=400, detail=f"Strategy module not found: {strategy_name}") from exc

    helper = getattr(target_module, "can_skip_builtin_activation", None)
    if not callable(helper):
        raise HTTPException(status_code=400, detail="Target does not support skip builtin activation")

    allowed, reason = helper(task=task, tasks_db=ACTIVE_TASKS)
    if not allowed:
        raise HTTPException(status_code=400, detail=reason or "Target is not waiting builtin activation")

    applier = getattr(target_module, "apply_skip_builtin_activation", None)
    if callable(applier):
        skipped_count, apply_reason = applier(task=task, tasks_db=ACTIVE_TASKS)
        if skipped_count <= 0:
            raise HTTPException(status_code=400, detail=apply_reason or "No builtin activation was skipped")
        _print_scoped_task_log(normalized_task_id, task, log_message(
            'main_modules_module_task.skip_builtin_activation_api_02',
            f"{apply_reason}",
        ))
        return {
            "status": "success",
            "message": apply_reason or fi18n("ui.backend.text.skip_builtin_activation_command_sent"),
        }

    request_skip_builtin_activation(task)
    _print_scoped_task_log(normalized_task_id, task, log_message('main_modules_module_task.skip_builtin_activation_api_01'))
    return {"status": "success", "message": fi18n("ui.backend.text.skip_builtin_activation_command_sent")}


async def skip_external_activation_api(task_id: str):
    normalized_task_id = _normalize_task_id(task_id)
    if normalized_task_id not in ACTIVE_TASKS:
        raise HTTPException(status_code=404, detail=fi18n("ui.backend.text.task_not_found"))

    task = ACTIVE_TASKS[normalized_task_id]
    strategy_name = _resolve_task_runtime_module_name(task)
    if strategy_name not in {"plan_both_handoff", "plan_both_gc"}:
        raise HTTPException(
            status_code=400,
            detail=fi18n("ui.backend.text.external_activation_target_unsupported"),
        )

    module_path = f"plans.{strategy_name}"
    try:
        target_module = importlib.import_module(module_path)
    except ImportError as exc:
        raise HTTPException(
            status_code=400,
            detail=fi18n("ui.backend.text.external_activation_target_unsupported"),
        ) from exc

    helper = getattr(target_module, "can_skip_external_activation", None)
    if not callable(helper):
        raise HTTPException(
            status_code=400,
            detail=fi18n("ui.backend.text.external_activation_target_unsupported"),
        )

    allowed, reason = helper(task=task, tasks_db=ACTIVE_TASKS)
    if not allowed:
        raise HTTPException(
            status_code=400,
            detail=reason or fi18n("ui.backend.text.external_activation_prereq_required"),
        )

    applier = getattr(target_module, "apply_skip_external_activation", None)
    if not callable(applier):
        raise HTTPException(
            status_code=400,
            detail=fi18n("ui.backend.text.external_activation_target_unsupported"),
        )

    skipped_count, apply_reason = applier(task=task, tasks_db=ACTIVE_TASKS)
    if skipped_count <= 0:
        raise HTTPException(
            status_code=400,
            detail=apply_reason or fi18n("ui.backend.text.external_activation_prereq_required"),
        )

    _print_scoped_task_log(normalized_task_id, task, log_message(
        'main_modules_module_task.skip_external_activation_api_01',
        f"{apply_reason}",
    ))
    return {
        "status": "success",
        "message": apply_reason or fi18n("ui.backend.text.skip_external_activation_command_sent"),
    }


async def mass_close_plan(task_id: str, req: Any):
    if task_id not in ACTIVE_TASKS:
        raise HTTPException(status_code=404, detail="Task not found")
    
    task = ACTIVE_TASKS[task_id]
    strategy_name = task.get('strategy_name')
    if strategy_name == 'plan_both_CFswing01':
        pass
    elif strategy_name == 'plan_both_CFswing02':
        pass
    else:
        raise HTTPException(status_code=400, detail="Only CFswing01/02 plans support mass close")
    
    current_status = str(task.get('status') or '').strip().upper()
    if current_status in {'COMPLETED', 'PARTIAL', 'CANCELLED', 'FAILED', 'DRAFT', ''}:
        raise HTTPException(status_code=400, detail="Plan must be non-terminal to execute mass close")

    raw_slot_index = getattr(req, 'slot_index', None)
    normalized_slot_index = None
    if raw_slot_index is not None:
        try:
            normalized_slot_index = int(raw_slot_index)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="slot_index must be a non-negative integer")
        if normalized_slot_index < 0:
            raise HTTPException(status_code=400, detail="slot_index must be a non-negative integer")

        slot_state = None
        plan_state = task.get('plan_state')
        if isinstance(plan_state, dict):
            slots_data = plan_state.get('slots_data')
            if isinstance(slots_data, dict):
                slot_state = slots_data.get(str(normalized_slot_index))
        if not isinstance(slot_state, dict):
            raise HTTPException(status_code=400, detail="Slot runtime state unavailable")

        try:
            slot_remaining_qty = float(slot_state.get('net_qty', 0) or 0)
        except (TypeError, ValueError):
            slot_remaining_qty = 0.0
        if slot_remaining_qty <= 1e-8:
            raise HTTPException(status_code=400, detail="Slot has no remaining quantity for mass close")

    if current_status != 'RUNNING' or is_plan_stopping(task, CANCELLATION_EVENTS.get(task_id)):
        raise HTTPException(status_code=400, detail="Mass close is not currently available")

    command_type = 'SLOT_MASS_CLOSE' if normalized_slot_index is not None else 'MASS_CLOSE'
    log_scope = fi18n('ui.backend.text.module_task_mass_close_plan_001', {'p0': str(normalized_slot_index)}) if normalized_slot_index is not None else fi18n('ui.backend.text.module_task_mass_close_plan_002')
    command_payload = {
        'type': command_type,
        'mode': req.mode, # CHASE or MARKET
        'slot_index': normalized_slot_index,
        'ts': datetime.now().timestamp()
    }

    # Inject the command.
    _print_scoped_task_log(task_id, task, log_message('main_modules_module_task.mass_close_plan_01', f"{log_scope}", f"{req.mode}"))
    current_command = task.get('command')
    if isinstance(current_command, dict) and current_command:
        command_queue = task.setdefault('command_queue', [])
        command_queue.append(command_payload)
    else:
        task['command'] = command_payload
    if normalized_slot_index is None:
        task['status'] = 'SETTLING'
        task['progress'] = fi18n('ui.backend.text.progress_settling_mass_close')
    return {"status": "success"}

async def force_fill_remaining_task_api(task_id: str):
    normalized_task_id = _normalize_task_id(task_id)
    if normalized_task_id not in ACTIVE_TASKS:
        raise HTTPException(status_code=404, detail=fi18n("ui.backend.text.task_not_found"))

    task = ACTIVE_TASKS[normalized_task_id]
    strategy_name = str(task.get('strategy_name') or '').strip().lower()
    if strategy_name not in {'twap', 'twbp', 'pm_twap', 'pm_twbp'}:
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.force_fill_remaining_twap_only"))

    current_status = str(task.get('status') or '').strip().upper()
    if current_status not in {'RUNNING', 'WAITING', 'WAITING_DISPATCH'}:
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.force_fill_remaining_non_terminal_only"))

    task['command'] = {
        'type': 'FORCE_FILL_REMAINING',
        'ts': datetime.now(timezone.utc).timestamp(),
    }
    task['status'] = 'SETTLING'
    task['progress'] = fi18n("ui.backend.text.progress_settling_force_fill_remaining")
    scope_prefix = 'TWBP' if strategy_name in {'twbp', 'pm_twbp'} else 'TWAP'
    scope_suffix = normalized_task_id[-6:] if normalized_task_id else '000000'
    t_str = exchange_utils.format_log_time_utc()
    print(
        f"[{t_str}] [{scope_prefix}-{scope_suffix}] " + log_message('main_modules_module_task.force_fill_remaining_task_api_01'),
        flush=True,
    )
    return {"status": "success", "message": fi18n("ui.backend.text.force_fill_remaining_command_sent")}

async def cancel_task_api(task_id: str, *, source=StopSource.USER):
    # Use the ordinary CPM cancellation chain to keep tray state consistent.

    normalized_task_id = _normalize_task_id(task_id)
    task = ACTIVE_TASKS.get(normalized_task_id)
    strategy_name = str(task.get('strategy_name') or '').strip().lower() if isinstance(task, dict) else ''
    is_plan_task = strategy_name.startswith('plan_')
    is_twap_family_task = _is_twap_family_strategy(strategy_name)
    stop_target_label = fi18n('ui.backend.text.module_task_cancel_task_api_001') if is_plan_task else fi18n('ui.backend.text.module_strategy_run_strategy_wrapper_002')
    cancelled_child_ids = []
    if source in {StopSource.USER, StopSource.CONTROL} and isinstance(task, dict) and task.get("strategy_name") == "alert":
        module_alert_composite_parent_child_control.alert_composite_assert_manual_control_allowed(
            normalized_task_id
        )

    if isinstance(task, dict) and _is_task_terminal(task):
        return {"status": "success"}

    current_status = task.get("status") if task else None
    undispatched_child = current_status == "WAITING_DISPATCH" and task.get("parent_id")
    inactive_system_stop = source in SYSTEM_STOPS and current_status in {"WAITING_DISPATCH", "WAITING_CONFIG", "DRAFT"}
    if undispatched_child or inactive_system_stop:
        request_task_stop(task, None, source)
        if is_plan_task:
            request_children_cancel(normalized_task_id, ACTIVE_TASKS, CANCELLATION_EVENTS)
        task['status'] = 'CANCELLED'
        task['end_time'] = datetime.now(timezone.utc).isoformat()
        module_history_records.stamp_terminal_retention_metadata(normalized_task_id, ACTIVE_TASKS)
        return {"status": "success"}

    if normalized_task_id not in CANCELLATION_EVENTS: 
        if normalized_task_id in ACTIVE_TASKS:
            if is_plan_task:
                await finish_plan(normalized_task_id, ACTIVE_TASKS, CANCELLATION_EVENTS, 'FAILED')
            ACTIVE_TASKS[normalized_task_id]['status'] = 'FAILED'; ACTIVE_TASKS[normalized_task_id]['error'] = fi18n("ui.backend.text.background_thread_lost"); ACTIVE_TASKS[normalized_task_id]['end_time'] = datetime.now(timezone.utc).isoformat()
            if is_plan_task:
                export_plan_trays_to_plan_state(ACTIVE_TASKS, normalized_task_id, finalize=True)
                finalize_terminal_close_transcription_flags(ACTIVE_TASKS, normalized_task_id)
            module_history_records.stamp_terminal_retention_metadata(normalized_task_id, ACTIVE_TASKS)
            return {"status": "success"}
        else: raise HTTPException(status_code=404, detail=fi18n("ui.backend.text.task_not_found"))
    
    request_task_stop(task, CANCELLATION_EVENTS[normalized_task_id], source)
    if is_plan_task:
        task['_plan_terminalizing'] = True
        task['status'] = 'SETTLING'
        task.pop('end_time', None)
        task['progress'] = fi18n('ui.backend.text.progress_stopping_wait_plan_settle')
    
    if normalized_task_id in ACTIVE_TASKS:
        task = ACTIVE_TASKS[normalized_task_id]
        if task.get('strategy_name') in {'plan_both_grid01', 'plan_both_grid02'}:
            if task.get('strategy_name') == 'plan_both_grid02':
                task['_grid02_manual_stop_requested'] = True
                task['_grid02_manual_stop_reason'] = task_stop_text(task)
            else:
                task['_grid01_manual_stop_requested'] = True
                task['_grid01_manual_stop_reason'] = task_stop_text(task)

            task['progress'] = fi18n(
                "ui.backend.text.progress_settling_manual_stop" if task.get("stop_source") == StopSource.USER
                else "ui.backend.text.progress_stopping_wait_plan_settle"
            )

            grid_stop_label = "GRID02" if task.get('strategy_name') == 'plan_both_grid02' else "GRID01"
            _print_scoped_task_log(normalized_task_id, task, log_message(
                'main_modules_module_task.cancel_task_api_07',
                f"{grid_stop_label}",
            ), flush=True)
        elif is_twap_family_task:
            current_status = str(task.get('status') or '').upper()
            if current_status in ['WAITING', 'PENDING', 'PAUSED', 'WAITING_DISPATCH']:
                if _is_plan_gated_waiting_task(task):
                    task['status'] = 'CANCELLED'
                    task['end_time'] = datetime.now(timezone.utc).isoformat()
                else:
                    task['progress'] = fi18n(
                        "ui.backend.text.progress_settling_manual_stop" if task.get("stop_source") == StopSource.USER
                        else "ui.backend.text.progress_stopping_wait_plan_settle"
                    )
        elif not is_plan_task and task['status'] in ['WAITING', 'PENDING', 'PAUSED', 'WAITING_DISPATCH'] and 'paused_exchange_status' not in task:
            runner = RUNNERS.get(normalized_task_id)
            if runner is None or runner.done() or _is_plan_gated_waiting_task(task):
                task['status'] = 'CANCELLED'
                task['end_time'] = datetime.now(timezone.utc).isoformat()
            else:
                task['progress'] = fi18n("ui.backend.text.progress_stopping_wait_plan_settle")

        if task.get("stop_source") in {StopSource.USER, StopSource.CONTROL}:
            _run_parent_plan_child_cancel_hook(task)
        
        if task.get('strategy_name') not in {'plan_both_grid01', 'plan_both_grid02'}:
            _print_scoped_task_log(normalized_task_id, task, log_message(
                'main_modules_module_task.cancel_task_api_06',
                f"{stop_target_label}",
            ), flush=True)

        if task.get('strategy_name', '').startswith('plan_'):
            cancelled_child_ids = request_children_cancel(normalized_task_id, ACTIVE_TASKS, CANCELLATION_EVENTS)
            for cid, ctask in list(ACTIVE_TASKS.items()):
                if ctask.get('parent_id') == normalized_task_id:
                    if cid in CANCELLATION_EVENTS: 
                        child_status = str(ctask.get('status') or '').strip().upper()
                        if child_status not in TASK_TERMINAL_STATUSES:
                            if _is_plan_gated_waiting_task(ctask):
                                ctask['progress'] = fi18n("ui.backend.text.progress_waiting_cancel_plan_stop")
                            else:
                                ctask['progress'] = fi18n("ui.backend.text.progress_settling_plan_stop")
        
        chained_plan_count = 0
        pending_prereq_ids = [normalized_task_id]
        visited_prereq_ids = set()
        while pending_prereq_ids:
            stopped_prereq_id = pending_prereq_ids.pop()
            if stopped_prereq_id in visited_prereq_ids:
                continue
            visited_prereq_ids.add(stopped_prereq_id)
            for pid, ptask in list(ACTIVE_TASKS.items()):
                plan_strategy = str(ptask.get('strategy_name') or '')
                if not plan_strategy.startswith('plan_'):
                    continue
                if str(ptask.get('params', {}).get('prereq_id') or '').strip() != str(stopped_prereq_id).strip():
                    continue
                plan_mod = importlib.import_module(f'plans.{plan_strategy}')
                hook = getattr(plan_mod, 'on_prerequisite_stopped', None)
                if callable(hook) and hook(pid, ptask, CANCELLATION_EVENTS, ACTIVE_TASKS, stopped_prereq_id):
                    pending_prereq_ids.append(pid)
                    chained_plan_count += 1
                    _print_scoped_task_log(pid, ptask, log_message(
                        'main_modules_module_task.cancel_task_api_05',
                        f"{stopped_prereq_id}",
                    ), flush=True)

        if chained_plan_count > 0:
            _print_scoped_task_log(normalized_task_id, task, log_message(
                'main_modules_module_task.cancel_task_api_04',
                f"{chained_plan_count}",
            ), flush=True)

        for other_id, other_task in ACTIVE_TASKS.items():
             if other_task.get('strategy_name') == 'signal' and other_task.get('params', {}).get('targetTaskId') == normalized_task_id:
                 if other_task['status'] in ['RUNNING', 'WAITING', 'PENDING', 'PAUSED']:
                     if other_id in CANCELLATION_EVENTS: CANCELLATION_EVENTS[other_id].set()
                     
                     # Cascade cancellation before any trigger produces CANCELLED.
                     trig_cnt = other_task.get('realtime_stats', {}).get('trigger_count', 0)
                     if trig_cnt > 0:
                         other_task['status'] = 'PARTIAL'
                         other_task['error'] = fi18n(
                             "ui.backend.text.linked_alert_cancelled_triggered_count",
                             {"p0": trig_cnt},
                         )
                     else:
                         other_task['status'] = 'CANCELLED'
                         other_task['error'] = fi18n("ui.backend.text.linked_alert_cancelled")
                         
                     other_task['end_time'] = datetime.now(timezone.utc).isoformat()
                     _print_scoped_task_log(normalized_task_id, task, log_message(
                         'main_modules_module_task.cancel_task_api_03',
                         f"{other_id}",
                     ), flush=True)

    # Confirm stop completion.
    # Poll for actual termination for up to two seconds.
    for _ in range(10):
        await asyncio.sleep(0.2)
        current_t = ACTIVE_TASKS.get(normalized_task_id)
        
        # The task is removed from memory or has left its active state.
        if not current_t or current_t['status'] in ['CANCELLED', 'FAILED', 'COMPLETED', 'PARTIAL']:
            _print_scoped_task_log(normalized_task_id, task, log_message(
                'main_modules_module_task.cancel_task_api_02',
                f"{stop_target_label}",
            ), flush=True)
            break

    if normalized_task_id in ACTIVE_TASKS and ACTIVE_TASKS[normalized_task_id].get('strategy_name', '').startswith('plan_'):
        _print_scoped_task_log(
            normalized_task_id,
            task,
            log_message('main_modules_module_task.cancel_task_api_01', f"{len(cancelled_child_ids)}"),
            flush=True,
        )

    return {"status": "success", "message": fi18n("ui.backend.text.task_stopped", {"p0": normalized_task_id})}


async def delete_task_record_api(task_id: str):
    if task_id not in ACTIVE_TASKS:
        raise HTTPException(status_code=404, detail=fi18n("ui.backend.text.task_not_found"))

    task = ACTIVE_TASKS[task_id]
    strategy_name = str(task.get("strategy_name") or "").strip()
    if strategy_name.startswith("plan_"):
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.plan_record_use_plan_delete_api"))
    if task.get("parent_id"):
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.child_task_record_cannot_delete_alone"))

    status_upper = str(task.get("status") or "").upper()
    if status_upper not in TASK_TERMINAL_STATUSES:
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.only_terminal_standalone_task_can_delete"))

    module_history_processes.ensure_records_ready_before_delete([task_id], ACTIVE_TASKS)
    _print_scoped_task_log(task_id, task, log_message('main_modules_module_task.delete_task_record_api_01'), flush=True)
    CANCELLATION_EVENTS.pop(task_id, None)
    ACTIVE_TASKS.pop(task_id, None)
    module_history_records.persist_snapshot(ACTIVE_TASKS, force=True)
    return {"status": "success", "task_id": task_id}

async def acknowledge_alert_api(task_id: str):
    if task_id in ACTIVE_TASKS: ACTIVE_TASKS[task_id]['trigger_signal'] = False; return {"status": "success"}
    raise HTTPException(status_code=404, detail=fi18n("ui.backend.text.task_not_found"))


async def _resolve_task_feed_source_code(task_id: str) -> str:
    try:
        result = _resolve_feed_actual_source(task_id)
        if inspect.isawaitable(result):
            result = await result
    except Exception:
        result = "-"
    code = str(result or "-").strip().upper()
    if code in {"W", "RF", "RS", "-"}:
        return code
    return "-"


async def get_tasks_status(active_only: bool = False):
    _export_all_plan_trays()
    for task in ACTIVE_TASKS.values():
        strategy_name = task.get('strategy_name')
        if strategy_name == 'plan_both_CFswing01':
            params = task.get('params') if isinstance(task.get('params'), dict) else {}
            task['params'] = params
            if 'dynamic_profit_enabled' not in params:
                params['dynamic_profit_enabled'] = False
            if 'dynamic_loss_enabled' not in params:
                params['dynamic_loss_enabled'] = True
            continue

        if strategy_name == 'plan_both_CFswing02':
            params = task.get('params') if isinstance(task.get('params'), dict) else {}
            task['params'] = params
            if 'dynamic_profit_enabled' not in params:
                params['dynamic_profit_enabled'] = False
            if 'dynamic_loss_enabled' not in params:
                params['dynamic_loss_enabled'] = True
            continue

    def include_in_active_snapshot(task, now):
        if task['status'] not in ['COMPLETED', 'CANCELLED', 'FAILED', 'PARTIAL']:
            return True
        end_time_str = task.get('end_time')
        if end_time_str:
            try:
                end_t = datetime.fromisoformat(end_time_str.replace('Z', '+00:00'))
                return (now - end_t).total_seconds() < 60
            except Exception:
                return True
        return True

    async def update_display_fields(tid, task):
        from market_feed import feed

        task["feed_requires_ws_last"] = await feed.task_requires_ws_last(tid)
        if _is_task_terminal(task) and tid not in RUNNERS:
            task['fs'] = '-'
        else:
            task['fs'] = await _resolve_task_feed_source_code(tid)
        task['can_manual_activate'] = _can_manually_activate_task(tid, task)

    display_updated_ids = set()
    display_now = datetime.now(timezone.utc) if active_only else None
    for tid, task in ACTIVE_TASKS.items():
        if active_only and not include_in_active_snapshot(task, display_now):
            continue
        await update_display_fields(tid, task)
        if active_only:
            display_updated_ids.add(tid)

    if not active_only:
        return {tid: with_terminal_banner(task) for tid, task in ACTIVE_TASKS.items()}
    tombstone_expire_before = datetime.now(timezone.utc).timestamp() - 30
    for deleted_task_id in list(DELETED_RECORD_TOMBSTONES.keys()):
        if float(DELETED_RECORD_TOMBSTONES.get(deleted_task_id, 0) or 0) <= tombstone_expire_before:
            DELETED_RECORD_TOMBSTONES.pop(deleted_task_id, None)
    filtered = {}
    now = datetime.now(timezone.utc)
    for tid, task in ACTIVE_TASKS.items():
        if include_in_active_snapshot(task, now):
            # 等待行情查询期间，记录若重新符合返回条件，也必须补齐最新展示字段。
            if tid not in display_updated_ids:
                await update_display_fields(tid, task)
            filtered[tid] = with_terminal_banner(task)
    for deleted_task_id in list(DELETED_RECORD_TOMBSTONES.keys()):
        filtered[deleted_task_id] = {
            "task_id": deleted_task_id,
            "status": "DELETED",
            "_deleted": True,
        }
    return filtered

