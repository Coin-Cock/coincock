from main_app.log_text import log_message
from exchanges.core.auth_failure import ExchangeAuthFailure
# plans/plan_both_CPM.py | V10.1 - Cached reads with automatic refresh
import asyncio
import traceback
import re
import random
import time
from datetime import datetime
from decimal import Decimal, getcontext
from exchanges.core.symbol_input import (
    HYPERLIQUID_MAINNET_DEX,
    build_exchange_symbol_input,
    build_position_cache_bucket_key,
    build_position_cache_key,
    normalize_hyperliquid_dex_type,
    normalize_market_type,
    normalize_symbol_base,
)
from exchanges.utils import dlog, get_exchange_adapter, format_log_time_utc
from market_feed import feed
from main_app.frontend_i18n import frontend_i18n as fi18n
from plans.terminal_control import finish_plan, is_plan_stopping, wait_for_plan_children
from main_modules import module_prediction_market_runtime
from main_modules.module_position import is_bucket_activation_enabled
from plans.cpm_spot_cost import saved_spot_cost, validate_child_configuration, validate_params_update
from main_modules.runtime_scene import SCENE_CPM_TASK_QUERY
from plans.PlanTray import (
    TRAY_KIND_CPM_ALERT,
    export_plan_trays_to_plan_state,
    get_cpm_tray_kind,
    normalize_cpm_mode,
)
from predictionMarkets.feed_manager import prediction_market_feed
from strategies.pm_shared import pm_prepare_context, pm_select_reference_price

getcontext().prec = 50

# Utility functions

def cpm_log(task_id, msg):
    t = format_log_time_utc(include_milliseconds=False)
    print(f"[{t}] [CPM-{task_id}] {msg}")

def cpm_safe_decimal(val):
    try:
        amount = Decimal(str(val))
        return amount if amount.is_finite() else Decimal("0")
    except Exception:
        return Decimal("0")


def cpm_position_quantity(value):
    try:
        quantity = Decimal(str(value))
        if quantity.is_finite() and quantity >= 0:
            return quantity
    except Exception:
        pass
    return None

def cpm_safe_bool(val):
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        return val.strip().lower() in {'1', 'true', 'yes', 'y', 'on'}
    return bool(val)


def cpm_safe_int(val, default=None):
    try:
        return int(val)
    except Exception:
        return default


def cpm_safe_float(val, default=0.0):
    try:
        return float(val)
    except Exception:
        return float(default)


def cpm_normalize_market_type(raw):
    value = str(raw or "").strip().upper()
    if value in {"PM", "PREDICTION_MARKET"}:
        return "PM"
    return normalize_market_type(value)


CPM_POSITION_POLL_PRESETS = [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0]
CPM_MAIN_LOOP_INTERVAL = 0.5
CPM_ALERT_TERMINAL_STATUSES = {'COMPLETED', 'FAILED', 'CANCELLED', 'PARTIAL'}


def cpm_normalize_formula_text(value):
    return (
        str(value or "")
        .strip()
        .replace(fi18n('ui.backend.text.module_plan_update_plan_params_012'), "(")
        .replace(fi18n('ui.backend.text.module_plan_update_plan_params_013'), ")")
        .replace(fi18n('ui.backend.text.module_plan_update_plan_params_014'), "!")
    )


def cpm_is_alert_tray_meta(slot_index, params):
    if cpm_safe_int(slot_index) == 0:
        return True
    if not isinstance(params, dict):
        return False
    if cpm_safe_int(params.get("_si")) == 0:
        return True
    return str(params.get("_tk") or "") == TRAY_KIND_CPM_ALERT


def cpm_is_alert_child_task(child_task):
    if not isinstance(child_task, dict) or child_task.get("strategy_name") != "alert":
        return False
    return cpm_is_alert_tray_meta(None, child_task.get("params", {}) or {})


def cpm_is_alert_child_config_update(update_item):
    if not isinstance(update_item, dict):
        return False

    params = update_item.get("params")
    if not isinstance(params, dict):
        return False
    if not cpm_is_alert_tray_meta(update_item.get("slot_index"), params):
        return False

    meta_only_keys = {"_si", "_ti", "_tk", "task_id", "status", "progress"}
    meaningful_keys = {str(key) for key in params.keys()} - meta_only_keys
    return bool(meaningful_keys)


def cpm_payload_has_alert_group_config_change(payload):
    child_updates = getattr(payload, "child_updates", None)
    if not isinstance(child_updates, list):
        return False
    return any(cpm_is_alert_child_config_update(item) for item in child_updates)


def cpm_payload_has_formula_text_change(parent_task, payload):
    if getattr(payload, "cpm_formula", None) is None:
        return False
    params = parent_task.get("params")
    if not isinstance(params, dict):
        params = {}
    next_trigger_type = str(
        getattr(payload, "cpm_trigger_type", None)
        or params.get("cpmTriggerType")
        or "PNL"
    ).upper()
    next_formula = (
        cpm_normalize_formula_text(getattr(payload, "cpm_formula", None))
        if next_trigger_type == "FORMULA"
        else ""
    )
    old_formula = str(params.get("cpmFormula") or "")
    return next_formula != old_formula


def cpm_payload_has_trigger_mode_change(parent_task, payload):
    if getattr(payload, "cpm_trigger_type", None) is None:
        return False
    params = parent_task.get("params")
    if not isinstance(params, dict):
        params = {}
    old_type = str(params.get("cpmTriggerType", "PNL") or "PNL").upper()
    new_type = str(getattr(payload, "cpm_trigger_type", None) or old_type).upper()
    return old_type != new_type


def cpm_payload_deletes_alert_child(parent_task, tasks_db, payload):
    parent_id = str(parent_task.get("task_id") or "").strip()
    if not parent_id or not isinstance(getattr(payload, "child_deletes", None), list):
        return False

    for delete_item in payload.child_deletes:
        if not isinstance(delete_item, dict):
            continue
        target_tid = str(delete_item.get("task_id") or "").strip()
        child_task = tasks_db.get(target_tid)
        if not isinstance(child_task, dict) or child_task.get("parent_id") != parent_id:
            continue
        if cpm_is_alert_child_task(child_task):
            return True
    return False


def cpm_pause_for_config_mutation(parent_task, reason):
    current_status = str(parent_task.get("status") or "").upper()
    if current_status not in {"RUNNING", "PENDING", "WAITING"}:
        return False

    parent_task["status"] = "PAUSED"
    parent_task["progress"] = fi18n('ui.backend.text.plan_both_cpm_cpm_pause_for_config_mutation_001', {'p0': str(reason)})
    cpm_log(str(parent_task.get("task_id") or ""), log_message('plans_plan_both_cpm.cpm_pause_for_config_mutation_01', f"{reason}"))
    return True


def cpm_reset_formula_runtime_state(parent_task, *, clear_formula=False, force_unconfirm=True, reason=""):
    params = parent_task.get("params")
    if not isinstance(params, dict):
        params = {}
        parent_task["params"] = params

    plan_state = parent_task.get("plan_state")
    if not isinstance(plan_state, dict):
        plan_state = {}
        parent_task["plan_state"] = plan_state

    if clear_formula:
        params["cpmFormula"] = ""
        realtime_stats = parent_task.get("realtime_stats")
        if isinstance(realtime_stats, dict):
            realtime_stats["trigger_val"] = ""

    if force_unconfirm:
        plan_state["formula_confirmed"] = False

    plan_state["latched_alerts"] = {}
    plan_state["formula_sync_pending"] = False
    plan_state["formula_sync_gate_ts"] = 0.0

    if reason:
        cpm_log(str(parent_task.get("task_id") or ""), f"🧹 {reason}")


def before_update_plan_params(
    parent_task,
    tasks_db,
    payload,
    payload_updates=None,
    cancellation_events=None,
):
    validate_params_update(parent_task, tasks_db, payload)
    alert_group_config_changed = cpm_payload_has_alert_group_config_change(payload)
    formula_text_changed = cpm_payload_has_formula_text_change(parent_task, payload)
    trigger_mode_changed = cpm_payload_has_trigger_mode_change(parent_task, payload)
    alert_child_deleted = cpm_payload_deletes_alert_child(parent_task, tasks_db, payload)

    if not (alert_group_config_changed or formula_text_changed or trigger_mode_changed or alert_child_deleted):
        return

    change_reasons = []
    if alert_group_config_changed:
        change_reasons.append(fi18n('ui.backend.text.plan_both_cpm_before_update_plan_params_001'))
    if formula_text_changed:
        change_reasons.append(fi18n('ui.backend.text.plan_both_cpm_before_update_plan_params_002'))
    if trigger_mode_changed:
        change_reasons.append(fi18n('ui.backend.text.plan_both_cpm_before_update_plan_params_003'))
    if alert_child_deleted:
        change_reasons.append(fi18n('ui.backend.text.plan_both_cpm_before_update_plan_params_004'))
    change_reason = fi18n('ui.backend.text.plan_both_cpm_before_update_plan_params_005').join(change_reasons) or fi18n('ui.backend.text.plan_both_cpm_before_update_plan_params_006')

    cpm_pause_for_config_mutation(parent_task, change_reason)
    force_unconfirm = (
        alert_group_config_changed
        or alert_child_deleted
        or getattr(payload, "formula_confirmed", None) is None
    )
    if alert_group_config_changed or alert_child_deleted:
        setattr(payload, "formula_confirmed", False)
    cpm_reset_formula_runtime_state(
        parent_task,
        clear_formula=alert_child_deleted,
        force_unconfirm=force_unconfirm,
        reason=fi18n('ui.backend.text.plan_both_cpm_before_update_plan_params_007', {'p0': str(change_reason)}),
    )


def on_child_task_cancelled(parent_task, child_task, tasks_db, cancellation_events):
    if not cpm_is_alert_child_task(child_task):
        return

    cpm_pause_for_config_mutation(parent_task, fi18n('ui.backend.text.plan_both_cpm_on_child_task_cancelled_001'))

    params = parent_task.get("params")
    if not isinstance(params, dict):
        params = {}
        parent_task["params"] = params
    old_formula = params.get("cpmFormula", "")
    cpm_reset_formula_runtime_state(
        parent_task,
        clear_formula=True,
        force_unconfirm=True,
        reason=fi18n('ui.backend.text.plan_both_cpm_on_child_task_cancelled_002', {'p0': str(old_formula or '--'), 'p1': str(child_task.get('task_id') or '--')}),
    )
    export_plan_trays_to_plan_state(tasks_db, str(parent_task.get("task_id") or ""))


def cpm_snap_poll_interval(seconds: float) -> float:
    target = cpm_safe_float(seconds, 1.0)
    return min(CPM_POSITION_POLL_PRESETS, key=lambda v: abs(v - target))


def cpm_compute_smart_poll_interval(active_child_count: int) -> float:
    count = cpm_safe_int(active_child_count, 0) or 0
    # One child uses 1.0 second; ten children reach the 5.0-second cap, which remains unchanged above ten.
    raw = 1.0 + (4.0 / 9.0) * (count - 1)
    clamped = min(5.0, max(1.0, raw))
    return cpm_snap_poll_interval(clamped)


def cpm_normalize_manual_poll_interval(raw_value, default_value=1.0) -> float:
    value = cpm_safe_float(raw_value, default_value)
    if value <= 0:
        value = cpm_safe_float(default_value, 1.0)
    value = min(3600.0, max(0.1, value))
    return round(value, 1)


def cpm_get_slot_index(params: dict):
    if not isinstance(params, dict):
        return None
    return cpm_safe_int(params.get('_si'), None)


def cpm_get_cpm_alert_index(params: dict):
    if not isinstance(params, dict):
        return None
    return cpm_safe_int(params.get('_ti'), None)


def cpm_extract_formula_indices(formula_str):
    cleaned_formula = str(formula_str or "").strip()
    if not re.fullmatch(r'(?:\s*(?:\d+|&&|\|\||!|\(|\))\s*)+', cleaned_formula):
        return []
    return sorted({int(v) for v in re.findall(r'\d+', cleaned_formula)})


def cpm_get_alert_sample_ts(task):
    if not isinstance(task, dict):
        return 0.0
    stats = task.get('realtime_stats')
    if not isinstance(stats, dict):
        return 0.0
    return cpm_safe_float(stats.get('sample_ts'), 0.0)


def cpm_extract_symbol_parts(exchange: str, params: dict):
    if not isinstance(params, dict):
        return "", "", "", "", ""

    ex = str(exchange or params.get("exchange") or "").strip().lower()
    sym_raw = str(params.get("symbol", "") or "").strip().upper()
    quote = str(params.get("quote_currency") or params.get("quoteCurrency") or "").strip().upper()
    market_type = cpm_normalize_market_type(params.get("marketType") or params.get("market_type"))
    dex_type = ""
    if ex == "hyperliquid":
        dex_type = normalize_hyperliquid_dex_type(
            params.get("hyperliquid_dex_type") or params.get("hyperliquidDexType"),
            default="",
        )

    base = normalize_symbol_base(sym_raw)

    if "/" in sym_raw:
        parts = sym_raw.split("/", 1)
        if not quote and len(parts) > 1:
            quote = parts[1].strip().upper()
    elif "_" in sym_raw:
        parts = sym_raw.split("_", 1)
        if not quote and len(parts) > 1:
            quote = parts[1].strip().upper()
    else:
        for suffix in ("USDT", "USDC", "USDH", "BUSD", "FDUSD"):
            if sym_raw.endswith(suffix) and len(sym_raw) > len(suffix):
                base = sym_raw[: -len(suffix)]
                if not quote:
                    quote = suffix
                break

    if not base or not market_type:
        return "", "", "", "", ""

    if ex == "hyperliquid" and not dex_type:
        return "", "", "", "", ""
    if not quote:
        return "", "", "", "", ""

    ws_symbol = build_exchange_symbol_input(
        ex,
        base,
        quote,
        hyperliquid_dex_type=dex_type,
        market_type=market_type,
    )
    return base, quote, ws_symbol, dex_type, market_type


def cpm_pick_position_record(
    exchange: str,
    account_pos_data: dict,
    market_type: str,
    base: str,
    quote: str,
    dex_type: str = "",
):
    if not isinstance(account_pos_data, dict) or not market_type or not base or not quote:
        return {}

    key = build_position_cache_key(
        exchange,
        market_type,
        base,
        quote,
        hyperliquid_dex_type=dex_type,
    )
    row = account_pos_data.get(key)
    return row if isinstance(row, dict) else {}


def cpm_pick_pm_position_record(provider_id: str, account_id: str, token_id: str):
    provider_norm = str(provider_id or "").strip().lower()
    account_norm = str(account_id or "").strip()
    token_norm = str(token_id or "").strip()
    if not provider_norm or not account_norm or not token_norm:
        return {}, False

    try:
        summary = module_prediction_market_runtime.build_prediction_market_runtime_summary()
    except Exception:
        return {}, False

    for item in summary.get("items") or []:
        if not isinstance(item, dict):
            continue
        item_provider = str(item.get("exchange") or item.get("provider_id") or "").strip().lower()
        item_account = str(item.get("account") or item.get("account_id") or "").strip()
        if "/" in item_account:
            item_account = item_account.split("/", 1)[1]
        if item_provider != provider_norm or item_account != account_norm:
            continue

        pm_bucket = (item.get("markets") or {}).get("PM") or {}
        if not isinstance(pm_bucket, dict) or not pm_bucket.get("last_refresh_finished_at") or pm_bucket.get("last_error"):
            return {}, False
        positions = pm_bucket.get("positions")
        if not isinstance(positions, list):
            return {}, False
        for row in positions:
            if not isinstance(row, dict):
                continue
            row_token = str(
                row.get("token_id")
                or row.get("position_key")
                or row.get("raw_asset_id")
                or row.get("rawAssetId")
                or ""
            ).strip()
            if row_token == token_norm:
                return row, True
        return {}, True

    return {}, False

# Parse formulas using restricted eval.
def cpm_parse_formula(formula_str, alert_states):
    cleaned_formula = str(formula_str or "").strip()
    if not cleaned_formula:
        return False
    if not re.fullmatch(r'(?:\s*(?:\d+|&&|\|\||!|\(|\))\s*)+', cleaned_formula):
        return False

    expr = re.sub(
        r'\b\d+\b',
        lambda match: f" {str(bool(alert_states.get(int(match.group(0)), False)))} ",
        cleaned_formula,
    )
    expr = expr.replace('&&', ' and ').replace('||', ' or ').replace('!', ' not ')
    try:
        # Validate with both a regular expression and sandboxed eval.
        allowed_chars = set("TrueFalseandornot() ")
        if not set(expr).issubset(allowed_chars):
            return False

        # Disable __builtins__.
        return eval(expr, {"__builtins__": None}, {}) is True
    except Exception:
        return False

async def run(task_id: str, tasks_db: dict, cancel_event: asyncio.Event, **kwargs):
    """CPM cross-exchange position management main process."""
    if tasks_db[task_id].get('status') in {'COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'}:
        return
    if cancel_event.is_set():
        await finish_plan(task_id, tasks_db, kwargs.get('global_cancel_map', {}), 'CANCELLED')
        return
    
    # 1. Extract parameters.
    cpm_trigger_type = kwargs.get('cpmTriggerType', 'PNL') 
    cpm_trigger_value = float(kwargs.get('cpmTriggerValue', 0) or 0)
    cpm_formula = kwargs.get('cpmFormula', '').strip()
    cpm_position_poll_smart = cpm_safe_bool(kwargs.get('cpmPositionPollSmart', True))
    cpm_position_poll_seconds = cpm_normalize_manual_poll_interval(kwargs.get('cpmPositionPollSeconds', 1.0), 1.0)
    cpm_trigger_type_upper = str(cpm_trigger_type).upper()
    
    default_direction = kwargs.get('direction', 'OPEN_SHORT')
    is_close_long = (default_direction == 'OPEN_LONG')
    
    # Ensure initial state exists.
    if tasks_db[task_id]['status'] != 'PAUSED':
        tasks_db[task_id]['status'] = 'PENDING'

    tasks_db[task_id]['progress'] = (
        fi18n('ui.backend.text.plan_both_cpm_run_001')
        if cpm_trigger_type_upper == 'PNL'
        else fi18n('ui.backend.text.plan_both_cpm_run_002')
    )
    
    dlog(f"CPM-{task_id}", f"CPM Init | Type: {cpm_trigger_type} | Formula: {cpm_formula} | Threshold: {cpm_trigger_value}")

    # Initialize live statistics.
    initial_position_poll_interval = (
        cpm_compute_smart_poll_interval(0)
        if cpm_position_poll_smart
        else cpm_position_poll_seconds
    )
    tasks_db[task_id]['realtime_stats'] = {
        'current_pnl': None,
        'current_price': 0.0,
        'state': 'MONITORING',
        'trigger_val': cpm_trigger_value if cpm_trigger_type == 'PNL' else cpm_formula,
        'monitor_interval': CPM_MAIN_LOOP_INTERVAL,
        'position_poll_interval': initial_position_poll_interval,
        'is_covered': True # Apply default overrides.
    }

    if 'plan_state' not in tasks_db[task_id]:
        tasks_db[task_id]['plan_state'] = {}
    existing_confirmed = bool(tasks_db[task_id]['plan_state'].get('formula_confirmed', False))
    raw_confirmed = kwargs.get('formula_confirmed', None)
    if raw_confirmed is None:
        is_confirmed_bool = existing_confirmed
    elif isinstance(raw_confirmed, bool):
        is_confirmed_bool = raw_confirmed
    else:
        is_confirmed_bool = str(raw_confirmed).lower() == 'true'
        
    tasks_db[task_id]['plan_state'].update({
        "triggered": False,
        "latched_alerts": {}, 
        "monitor_interval": CPM_MAIN_LOOP_INTERVAL,
        "position_poll_interval": initial_position_poll_interval,
        "formula_confirmed": is_confirmed_bool
        # Children are real tasks, so pending_dispatches is unnecessary.
    })
    
    if 'slots' not in tasks_db[task_id]['plan_state']:
        tasks_db[task_id]['plan_state']['slots'] = []

    tasks_db[task_id].setdefault('params', {})
    tasks_db[task_id]['params'].setdefault('cpmPositionPollSmart', cpm_position_poll_smart)
    tasks_db[task_id]['params'].setdefault('cpmPositionPollSeconds', cpm_position_poll_seconds)
    
    launcher = kwargs.get('launcher')
    
    # Read the global cache injected by main.py.
    global_pos_cache = kwargs.get('position_cache', {})
    
    # Read the adapter cache.
    global_adapter_cache = kwargs.get('adapter_cache', {})
    
    last_known_status = tasks_db[task_id]['status']
    last_trigger_type_upper = cpm_trigger_type_upper
    pnl_data_ready = False
    
    # Use an independent position-polling timer in the PNL branch only.
    last_position_refresh_ts = 0.0
    cpm_feed_owner = f"plan_both_CPM:{task_id}"
    cpm_price_subscriptions = set()
    last_smart_poll_child_count = 0
    last_smart_poll_interval = float(initial_position_poll_interval)
    pending_revalidate_required = cpm_trigger_type_upper == 'PNL'
    formula_required_indices = cpm_extract_formula_indices(cpm_formula)
    last_formula_text = str(cpm_formula or '')
    formula_sync_gate_ts = time.time() if cpm_trigger_type_upper == 'FORMULA' else 0.0
    last_formula_wait_signature = None
    tasks_db[task_id]['plan_state']['formula_sync_pending'] = cpm_trigger_type_upper == 'FORMULA'
    tasks_db[task_id]['plan_state']['formula_sync_gate_ts'] = formula_sync_gate_ts

    def cpm_resolve_feed_intent():
        params = tasks_db.get(task_id, {}).get('params', {}) or {}
        raw = (
            params.get('feedMode')
            or params.get('feed_mode')
            or params.get('marketFeedMode')
            or params.get('market_feed_mode')
            or 'SAVER'
        )
        value = str(raw or 'SAVER').strip().upper()
        return value if value in {'THRIFTY', 'SAVER', 'PRECISION'} else 'SAVER'

    async def cpm_subscribe_price_key(key):
        kind = key[0] if key else ''
        intent = cpm_resolve_feed_intent()
        if kind == 'PM':
            _, provider_id, token_id, account_id, owner_id, display_symbol, event_identifier, market_identifier, raw_asset_id, outcome, account_name = key
            await prediction_market_feed.subscribe(
                provider_id,
                token_id,
                owner=owner_id,
                intent=intent,
                display_symbol=display_symbol or token_id,
                price_type="LAST",
                account_id=account_id,
                account_name=account_name or account_id,
                event_identifier=event_identifier or token_id,
                market_identifier=market_identifier,
                raw_asset_id=raw_asset_id,
                outcome=outcome,
            )
            return

        if kind == 'REG':
            _, ex, symbol, market_type, acc, owner_id = key
            await feed.subscribe(
                ex,
                symbol,
                owner=owner_id,
                task_id=task_id,
                market_type=market_type,
                intent=intent,
                account_name=acc,
                price_type="LAST",
            )

    async def cpm_unsubscribe_price_key(key):
        kind = key[0] if key else ''
        if kind == 'PM':
            _, provider_id, token_id, _account_id, owner_id, *_ = key
            await prediction_market_feed.unsubscribe(
                provider_id,
                token_id,
                owner=owner_id,
                price_type="LAST",
            )
            return

        if kind == 'REG':
            _, ex, symbol, market_type, acc, owner_id = key
            await feed.unsubscribe(
                ex,
                symbol,
                owner=owner_id,
                task_id=task_id,
                market_type=market_type,
                account_name=acc,
                price_type="LAST",
            )

    async def cpm_sync_price_subscriptions(desired_symbols):
        nonlocal cpm_price_subscriptions
        desired = set(desired_symbols or set())
        to_subscribe = desired - cpm_price_subscriptions
        to_unsubscribe = cpm_price_subscriptions - desired

        for key in to_subscribe:
            try:
                await cpm_subscribe_price_key(key)
            except Exception as sub_err:
                dlog(f"CPM-{task_id}", log_message('plans_plan_both_cpm.cpm_sync_price_subscriptions_02', f"{key}", f"{sub_err}"))

        for key in to_unsubscribe:
            try:
                await cpm_unsubscribe_price_key(key)
            except Exception as unsub_err:
                dlog(f"CPM-{task_id}", log_message('plans_plan_both_cpm.cpm_sync_price_subscriptions_01', f"{key}", f"{unsub_err}"))

        cpm_price_subscriptions = desired

    def cpm_collect_pnl_targets(include_paused=False):
        prepared_targets = []
        desired_price_symbols = set()
        candidate_count = 0
        skipped_target_count = 0
        parent_params = tasks_db.get(task_id, {}).get('params', {}) or {}
        valid_statuses = {'EX_WAITING', 'WAITING', 'RUNNING', 'PENDING', 'SETTLING'}
        if include_paused:
            valid_statuses.add('PAUSED')

        for child_id, t in tasks_db.items():
            if t.get('parent_id') != task_id or t.get('strategy_name') == 'alert':
                continue

            status = str(t.get('status') or '').upper()
            if status not in valid_statuses:
                continue

            candidate_count += 1
            p = t.get('params', {})
            ex = p.get('exchange') or parent_params.get('exchange')
            acc = p.get('account') or parent_params.get('account')
            if ex and not p.get('exchange'):
                p['exchange'] = ex
            if acc and not p.get('account'):
                p['account'] = acc
            if not p.get('account_desc') and parent_params.get('account_desc'):
                p['account_desc'] = parent_params.get('account_desc')
            if not (ex and acc):
                skipped_target_count += 1
                continue

            market_type = cpm_normalize_market_type(p.get('marketType') or p.get('market_type'))
            owner_id = f"{cpm_feed_owner}:{child_id}"
            if market_type == "PM":
                try:
                    pm_ctx = pm_prepare_context(
                        str(child_id),
                        t,
                        p,
                        context_label=SCENE_CPM_TASK_QUERY,
                        require_can_submit=False,
                        load_account_summary=False,
                        use_account_for_resolve=True,
                    )
                except Exception:
                    skipped_target_count += 1
                    continue
                provider_id = str(pm_ctx.provider.provider_id or ex or "").strip().lower()
                token_id = str(pm_ctx.token_id or "").strip()
                account_id = str(pm_ctx.account_id or acc or "").strip()
                if not (provider_id and token_id and account_id):
                    skipped_target_count += 1
                    continue
                display_symbol = pm_ctx.market_label_display or pm_ctx.display_label or token_id
                market_identifier = str(getattr(pm_ctx.resolved, "market_slug", "") or "").strip()
                raw_asset_id = token_id if provider_id == "hyperliquid" else ""
                desired_price_symbols.add((
                    "PM",
                    provider_id,
                    token_id,
                    account_id,
                    owner_id,
                    display_symbol,
                    pm_ctx.event_identifier or token_id,
                    market_identifier,
                    raw_asset_id,
                    pm_ctx.outcome_side,
                    pm_ctx.account_label or account_id,
                ))
                prepared_targets.append({
                    "params": p,
                    "exchange": provider_id,
                    "account": account_id,
                    "market_type": "PM",
                    "base": token_id,
                    "quote": "USDC",
                    "api_sym": token_id,
                    "dex_type": "",
                    "provider_id": provider_id,
                    "token_id": token_id,
                })
                continue

            base, quote, api_sym, dex_type, market_type = cpm_extract_symbol_parts(ex, p)
            if not (base and api_sym):
                skipped_target_count += 1
                continue

            desired_price_symbols.add(("REG", ex, api_sym, market_type, acc, owner_id))
            prepared_targets.append({
                "params": p,
                "exchange": ex,
                "account": acc,
                "market_type": market_type,
                "base": base,
                "quote": quote,
                "api_sym": api_sym,
                "dex_type": dex_type,
            })

        return prepared_targets, desired_price_symbols, candidate_count, skipped_target_count

    def cpm_count_position_poll_children():
        count = 0
        for _, t in tasks_db.items():
            if t.get('parent_id') != task_id or t.get('strategy_name') == 'alert':
                continue
            status = str(t.get('status') or '').upper()
            if status in {'COMPLETED', 'FAILED', 'CANCELLED', 'PARTIAL'}:
                continue
            count += 1
        return count

    def cpm_collect_pnl_child_signature():
        signature = []
        for tid, t in tasks_db.items():
            if t.get('parent_id') != task_id or t.get('strategy_name') == 'alert':
                continue
            status = str(t.get('status') or '').upper()
            signature.append((str(tid), status))
        return tuple(sorted(signature))

    def cpm_collect_formula_alert_signature():
        signature = []
        for tid, t in tasks_db.items():
            if t.get('parent_id') != task_id or t.get('strategy_name') != 'alert':
                continue
            params = t.get('params', {}) if isinstance(t.get('params'), dict) else {}
            alert_idx = cpm_get_cpm_alert_index(params)
            status = str(t.get('status') or '').upper()
            marker = 'CANCELLED' if status == 'CANCELLED' else 'ACTIVE'
            signature.append((alert_idx, str(tid), marker))
        return tuple(sorted(signature))

    cpm_position_refresh_ready = {}

    async def cpm_refresh_position_cache(prepared_targets):
        unique_accounts = set()
        unique_pm_tokens = set()
        for target in prepared_targets:
            if not isinstance(target, dict):
                continue
            ex = target.get("exchange")
            acc = target.get("account")
            market_type = target.get("market_type")
            if market_type == "PM":
                provider_id = target.get("provider_id") or ex
                token_id = target.get("token_id") or target.get("api_sym")
                if provider_id and acc and token_id:
                    unique_pm_tokens.add((provider_id, acc, token_id))
                continue
            if ex and acc and market_type:
                unique_accounts.add((ex, acc, market_type))

        if not unique_accounts and not unique_pm_tokens:
            return

        for provider_id, acc, token_id in unique_pm_tokens:
            refresh_key = (provider_id, acc, token_id)
            cpm_position_refresh_ready[refresh_key] = False
            try:
                result = await module_prediction_market_runtime.refresh_token_position(
                    acc,
                    token_id,
                    scene=SCENE_CPM_TASK_QUERY,
                    provider_id=provider_id,
                )
                cpm_position_refresh_ready[refresh_key] = result.get("status") == "ok"
            except Exception:
                pass

        for ex, acc, market_type in unique_accounts:
            cache_key = build_position_cache_bucket_key(ex, acc, market_type)
            if not cache_key:
                continue
            cpm_position_refresh_ready[cache_key] = False
            try:
                if not is_bucket_activation_enabled(ex, acc, market_type):
                    continue
                adapter = global_adapter_cache.get(cache_key)
                if not adapter:
                    adapter = await get_exchange_adapter(ex, acc, market_type=market_type)
                    await adapter.init_client()
                    global_adapter_cache[cache_key] = adapter

                new_pos = await adapter.fetch_all_positions_cache()
                if not isinstance(new_pos, dict):
                    continue
                updated_at = datetime.utcnow().isoformat() + "Z"
                decorated_pos = {}
                for pos_key, pos_row in new_pos.items():
                    if not isinstance(pos_row, dict):
                        continue
                    next_row = dict(pos_row)
                    next_row["_updated_at"] = updated_at
                    next_row["_updated_scene"] = SCENE_CPM_TASK_QUERY
                    decorated_pos[str(pos_key)] = next_row
                global_pos_cache[cache_key] = decorated_pos
                cpm_position_refresh_ready[cache_key] = True
            except Exception:
                pass

    async def cpm_calculate_total_pnl(prepared_targets):
        total_pnl = Decimal("0")
        missing_price_count = 0
        missing_account_cache_count = 0
        invalid_target_count = 0

        for target in prepared_targets:
            if not isinstance(target, dict):
                invalid_target_count += 1
                continue
            p = target.get("params") or {}
            plan_qty = cpm_position_quantity(p.get("amount"))
            if plan_qty is None or plan_qty <= 0:
                invalid_target_count += 1
                continue
            ex = target.get("exchange")
            acc = target.get("account")
            market_type = target.get("market_type")
            base = target.get("base")
            quote = target.get("quote")
            api_sym = target.get("api_sym")
            dex_type = target.get("dex_type", "")

            if market_type == "PM":
                snapshot = await prediction_market_feed.get_stream_snapshot(
                    target.get("provider_id") or ex,
                    target.get("token_id") or api_sym,
                    "LAST",
                )
                curr_p = pm_select_reference_price(snapshot if isinstance(snapshot, dict) else {}, 0.0)
            else:
                curr_p = await feed.get_price(
                    ex,
                    api_sym,
                    task_id=task_id,
                    market_type=market_type,
                    account_name=acc,
                    price_type="LAST",
                )
            if not 0 < curr_p < float("inf"):
                missing_price_count += 1
                continue

            if market_type == "PM":
                provider_id = target.get("provider_id") or ex
                token_id = target.get("token_id") or api_sym
                if cpm_position_refresh_ready.get((provider_id, acc, token_id)) is False:
                    missing_account_cache_count += 1
                    continue
                pos, cache_ready = cpm_pick_pm_position_record(
                    provider_id,
                    acc,
                    token_id,
                )
                if not cache_ready:
                    missing_account_cache_count += 1
                    continue

                raw_quantity = next(
                    (pos[key] for key in ('position_size', 'shares', 'long') if pos.get(key) not in (None, "")),
                    None,
                )
                real = cpm_position_quantity(raw_quantity) if pos else Decimal("0")
                if real is None:
                    missing_account_cache_count += 1
                    continue
                entry_p = cpm_safe_decimal(pos.get('avg_price') or pos.get('long_entry') or 0)
                calc_qty = min(plan_qty, real)
                if calc_qty > 0:
                    if entry_p > 0:
                        total_pnl += (Decimal(str(curr_p)) - entry_p) * calc_qty
                    else:
                        missing_account_cache_count += 1
                continue

            cache_key = build_position_cache_bucket_key(ex, acc, market_type)
            account_pos_data = global_pos_cache.get(cache_key)
            refresh_ready = cpm_position_refresh_ready.get(cache_key)
            if refresh_ready is False or not isinstance(account_pos_data, dict) or (not account_pos_data and not refresh_ready):
                missing_account_cache_count += 1
                continue

            pos = cpm_pick_position_record(
                ex,
                account_pos_data,
                market_type,
                base,
                quote,
                dex_type=dex_type,
            )
            if not isinstance(pos, dict):
                pos = {}

            entry_p = Decimal("0")
            calc_qty = Decimal("0")

            task_side = p.get('side', 'SELL')
            task_is_close_long = (task_side == 'SELL')
            real = cpm_position_quantity(pos.get('long' if task_is_close_long else 'short')) if pos else Decimal("0")
            if real is None:
                missing_account_cache_count += 1
                continue

            if task_is_close_long:
                entry_p = cpm_safe_decimal(
                    saved_spot_cost(ex, acc, base) if market_type == "SPOT"
                    else pos.get('long_entry', 0)
                )
            else:
                entry_p = cpm_safe_decimal(pos.get('short_entry', 0))
            calc_qty = min(plan_qty, real)
            if calc_qty > 0:
                if entry_p > 0:
                    difference = Decimal(str(curr_p)) - entry_p
                    total_pnl += (difference if task_is_close_long else -difference) * calc_qty
                else:
                    missing_account_cache_count += 1

        is_ready = (
            len(prepared_targets) > 0
            and invalid_target_count == 0
            and missing_price_count == 0
            and missing_account_cache_count == 0
        )
        return total_pnl, is_ready, missing_price_count, missing_account_cache_count, invalid_target_count

    last_pnl_child_signature = cpm_collect_pnl_child_signature()
    last_formula_alert_signature = cpm_collect_formula_alert_signature()

    def cpm_rearm_formula_sync_gate(reason: str, *, record_log: bool = True):
        nonlocal formula_sync_gate_ts, last_formula_wait_signature
        formula_sync_gate_ts = time.time()
        last_formula_wait_signature = None
        tasks_db[task_id].setdefault('plan_state', {})
        tasks_db[task_id]['plan_state']['formula_sync_pending'] = True
        tasks_db[task_id]['plan_state']['formula_sync_gate_ts'] = formula_sync_gate_ts
        if record_log:
            cpm_log(task_id, log_message('plans_plan_both_cpm.cpm_rearm_formula_sync_gate_01', f"{reason}"))

    def cpm_execute_joint_trigger(reason: str):
        if is_plan_stopping(tasks_db[task_id], cancel_event):
            return
        dlog(f"CPM-{task_id}", log_message('plans_plan_both_cpm.cpm_execute_joint_trigger_03', f"{reason}"))
        tasks_db[task_id]['plan_state']['triggered'] = True
        tasks_db[task_id]['status'] = 'SETTLING'

        unlocked_count = 0
        for tid, t in tasks_db.items():
            if t.get('parent_id') == task_id and t.get('strategy_name') != 'alert':
                if t.get('status') == 'WAITING':
                    t['status'] = 'RUNNING'
                    unlocked_count += 1
                    dlog(f"CPM-{task_id}", log_message('plans_plan_both_cpm.cpm_execute_joint_trigger_02', f"{tid}"))

                    s_idx = cpm_get_slot_index(t.get('params', {}))
                    if s_idx is not None:
                        current_slots = tasks_db[task_id]['plan_state'].get('slots', [])
                        for s in current_slots:
                            if s.get('index') == int(s_idx):
                                s['status'] = 'RUNNING'
                                break

        dlog(f"CPM-{task_id}", log_message('plans_plan_both_cpm.cpm_execute_joint_trigger_01', f"{unlocked_count}"))

    def cpm_collect_formula_sync_waiting(alert_children, latched_alerts):
        missing_indices = []
        pending_indices = []
        for idx in formula_required_indices:
            child_task = alert_children.get(idx)
            if not isinstance(child_task, dict):
                missing_indices.append(idx)
                continue

            if bool(latched_alerts.get(idx)):
                continue

            child_status = str(child_task.get('status') or '').upper()
            if child_status in CPM_ALERT_TERMINAL_STATUSES:
                continue

            sample_ts = cpm_get_alert_sample_ts(child_task)
            if sample_ts < formula_sync_gate_ts:
                pending_indices.append(idx)

        return missing_indices, pending_indices

    try:
        while not cancel_event.is_set():
            current_status = tasks_db[task_id]['status']
            manual_trigger_requested = cpm_safe_bool(
                tasks_db[task_id]['plan_state'].get('manual_trigger_request', False)
            )
            cpm_trigger_type = tasks_db[task_id]['params'].get('cpmTriggerType', cpm_trigger_type)
            cpm_trigger_type_upper = str(cpm_trigger_type).upper()
            cpm_formula = tasks_db[task_id]['params'].get('cpmFormula', cpm_formula)
            cpm_trigger_value = float(tasks_db[task_id]['params'].get('cpmTriggerValue', cpm_trigger_value))
            cpm_position_poll_smart = cpm_safe_bool(
                tasks_db[task_id]['params'].get('cpmPositionPollSmart', cpm_position_poll_smart)
            )
            cpm_position_poll_seconds = cpm_normalize_manual_poll_interval(
                tasks_db[task_id]['params'].get('cpmPositionPollSeconds', cpm_position_poll_seconds),
                cpm_position_poll_seconds,
            )
            active_position_poll_children = cpm_count_position_poll_children()
            effective_position_poll_interval = (
                cpm_compute_smart_poll_interval(active_position_poll_children)
                if cpm_position_poll_smart
                else cpm_position_poll_seconds
            )
            if cpm_trigger_type_upper == 'PNL' and cpm_position_poll_smart:
                if abs(effective_position_poll_interval - last_smart_poll_interval) > 1e-9:
                    cpm_log(
                        task_id,
                        log_message(
                            'plans_plan_both_cpm.run_09',
                            f"{last_smart_poll_child_count}",
                            f"{active_position_poll_children}",
                            f"{last_smart_poll_interval:.1f}",
                            f"{effective_position_poll_interval:.1f}",
                        ),
                    )
            last_smart_poll_child_count = active_position_poll_children
            last_smart_poll_interval = float(effective_position_poll_interval)
            tasks_db[task_id].setdefault('realtime_stats', {})
            tasks_db[task_id].setdefault('plan_state', {})
            tasks_db[task_id]['realtime_stats']['monitor_interval'] = CPM_MAIN_LOOP_INTERVAL
            tasks_db[task_id]['plan_state']['monitor_interval'] = CPM_MAIN_LOOP_INTERVAL
            tasks_db[task_id]['realtime_stats']['position_poll_interval'] = effective_position_poll_interval
            tasks_db[task_id]['plan_state']['position_poll_interval'] = effective_position_poll_interval

            if cpm_trigger_type_upper != last_trigger_type_upper:
                if cpm_trigger_type_upper == 'PNL':
                    pnl_data_ready = False
                    pending_revalidate_required = True
                    last_position_refresh_ts = 0.0  # Force an initial position refresh when switching back to PNL.
                    formula_sync_gate_ts = 0.0
                    last_formula_wait_signature = None
                    tasks_db[task_id]['plan_state']['formula_sync_pending'] = False
                    tasks_db[task_id]['plan_state']['formula_sync_gate_ts'] = 0.0
                    if current_status != 'PAUSED':
                        tasks_db[task_id]['status'] = 'PENDING'
                        current_status = 'PENDING'
                        tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_cpm_run_001')
                else:
                    pnl_data_ready = False
                    pending_revalidate_required = False
                    formula_required_indices = cpm_extract_formula_indices(cpm_formula)
                    last_formula_text = str(cpm_formula or '')
                    cpm_rearm_formula_sync_gate(fi18n('ui.backend.text.plan_both_cpm_run_004'))
                    if current_status != 'PAUSED':
                        tasks_db[task_id]['status'] = 'PENDING'
                        current_status = 'PENDING'
                        tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_cpm_run_002')
                last_trigger_type_upper = cpm_trigger_type_upper

            if cpm_trigger_type_upper == 'PNL':
                current_pnl_child_signature = cpm_collect_pnl_child_signature()
                if current_pnl_child_signature != last_pnl_child_signature:
                    prev_ids = {item[0] for item in last_pnl_child_signature}
                    curr_ids = {item[0] for item in current_pnl_child_signature}
                    added_count = len(curr_ids - prev_ids)
                    removed_count = len(prev_ids - curr_ids)
                    changed_count = sum(
                        1
                        for prev_tid, prev_status in last_pnl_child_signature
                        for curr_tid, curr_status in current_pnl_child_signature
                        if prev_tid == curr_tid and prev_status != curr_status
                    )
                    pending_revalidate_required = True
                    last_position_refresh_ts = 0.0
                    cpm_log(
                        task_id,
                        log_message('plans_plan_both_cpm.run_08', f"{added_count}", f"{removed_count}", f"{changed_count}"),
                    )
                    if current_status != 'PAUSED':
                        tasks_db[task_id]['status'] = 'PENDING'
                        current_status = 'PENDING'
                    tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_cpm_run_006')
                last_pnl_child_signature = current_pnl_child_signature

            if cpm_trigger_type_upper == 'FORMULA':
                current_formula_text = str(cpm_formula or '')
                if current_formula_text != last_formula_text:
                    formula_required_indices = cpm_extract_formula_indices(current_formula_text)
                    last_formula_text = current_formula_text
                    cpm_rearm_formula_sync_gate(fi18n('ui.backend.text.plan_both_cpm_run_007'))
                    if current_status != 'PAUSED':
                        tasks_db[task_id]['status'] = 'PENDING'
                        current_status = 'PENDING'
                    tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_cpm_run_002')

                current_formula_alert_signature = cpm_collect_formula_alert_signature()
                if current_formula_alert_signature != last_formula_alert_signature:
                    last_formula_alert_signature = current_formula_alert_signature
                    cpm_rearm_formula_sync_gate(fi18n('ui.backend.text.plan_both_cpm_run_008'))
                    if current_status != 'PAUSED':
                        tasks_db[task_id]['status'] = 'PENDING'
                        current_status = 'PENDING'
                    tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_cpm_run_002')

            # Synchronize parent and child states.
            if current_status != last_known_status:
                dlog(f"CPM-{task_id}", log_message('plans_plan_both_cpm.run_07', f"{last_known_status}", f"{current_status}"))
                last_known_status = current_status

            if current_status == 'PAUSED':
                if cpm_trigger_type_upper == 'PNL':
                    paused_targets, paused_desired_symbols, paused_candidate_count, paused_skipped_target_count = cpm_collect_pnl_targets(include_paused=True)
                    await cpm_sync_price_subscriptions(paused_desired_symbols)
                    if cancel_event.is_set():
                        break

                    if paused_candidate_count == 0:
                        paused_total_pnl = Decimal("0")
                        paused_ready = True
                        paused_missing_price = 0
                        paused_missing_cache = 0
                        pending_revalidate_required = False
                    else:
                        now_ts = datetime.now().timestamp()
                        force_refresh = pending_revalidate_required
                        if force_refresh or now_ts - last_position_refresh_ts >= effective_position_poll_interval:
                            last_position_refresh_ts = now_ts
                            await cpm_refresh_position_cache(paused_targets)

                        paused_total_pnl, paused_ready, paused_missing_price, paused_missing_cache, invalid_target_count = await cpm_calculate_total_pnl(paused_targets)
                        if cancel_event.is_set():
                            break
                        paused_skipped_target_count += invalid_target_count
                        if paused_skipped_target_count > 0:
                            paused_ready = False
                    paused_missing_slot_count = paused_skipped_target_count
                    pnl_data_ready = paused_ready
                    tasks_db[task_id]['realtime_stats']['current_pnl'] = float(paused_total_pnl) if paused_ready else None
                    if paused_ready:
                        if pending_revalidate_required:
                            pending_revalidate_required = False
                            cpm_log(task_id, log_message('plans_plan_both_cpm.run_06'))
                        tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_cpm_run_011', {'p0': format(float(paused_total_pnl), f'.2f')})
                    else:
                        tasks_db[task_id]['progress'] = (
                            fi18n('ui.backend.text.plan_both_cpm_run_012', {'p0': str(paused_missing_slot_count), 'p1': str(paused_missing_price), 'p2': str(paused_missing_cache)})
                        )
                    if manual_trigger_requested:
                        tasks_db[task_id]['plan_state']['manual_trigger_request'] = False
                        cpm_execute_joint_trigger(fi18n('ui.backend.text.plan_both_cpm_run_013'))
                        break
                    await asyncio.sleep(CPM_MAIN_LOOP_INTERVAL)
                    continue

            # A. Collect child tasks.
            alert_children = {} 

            for tid, t in tasks_db.items():
                if t.get('parent_id') == task_id:
                    p = t.get('params', {})
                    cpm_idx = cpm_get_cpm_alert_index(p)
                    
                    if t.get('strategy_name') == 'alert':
                        if cpm_idx is not None: alert_children[cpm_idx] = t

            # B. Check trigger conditions.
            # B. Check trigger conditions.
            should_trigger = False
            trigger_reason = ""
            
            # Check unconditional manual triggers.
            if cpm_trigger_type_upper != 'PNL' and cpm_price_subscriptions and current_status != 'PAUSED':
                await cpm_sync_price_subscriptions(set())
                if cancel_event.is_set():
                    break
            
            # Case 1: formula
            if cpm_trigger_type == 'FORMULA':
                current_states = tasks_db[task_id]['plan_state']['latched_alerts']
                for idx, task in alert_children.items():
                    if current_states.get(idx): continue
                    
                    is_completed = task.get('status') == 'COMPLETED'
                    is_signaled = task.get('trigger_signal') is True
                    
                    if is_completed or is_signaled:
                        current_states[idx] = True
                        dlog(f"CPM-{task_id}", log_message('plans_plan_both_cpm.run_05', f"{idx}", f"{task.get('status')}"))

                if manual_trigger_requested:
                    should_trigger = True
                    trigger_reason = fi18n('ui.backend.text.plan_both_cpm_run_013')
                else:
                    missing_indices, pending_indices = cpm_collect_formula_sync_waiting(
                        alert_children,
                        current_states,
                    )
                    waiting_formula_sync = len(missing_indices) > 0 or len(pending_indices) > 0
                    tasks_db[task_id]['plan_state']['formula_sync_pending'] = waiting_formula_sync
                    tasks_db[task_id]['plan_state']['formula_sync_gate_ts'] = formula_sync_gate_ts
                    if waiting_formula_sync:
                        if current_status != 'PAUSED':
                            tasks_db[task_id]['status'] = 'PENDING'
                            current_status = 'PENDING'
                        wait_signature = (
                            tuple(missing_indices),
                            tuple(pending_indices),
                        )
                        if wait_signature != last_formula_wait_signature:
                            last_formula_wait_signature = wait_signature
                            cpm_log(
                                task_id,
                                log_message('plans_plan_both_cpm.run_04', f"{missing_indices or '-'}", f"{pending_indices or '-'}"),
                            )
                        wait_parts = []
                        if missing_indices:
                            wait_parts.append(fi18n('ui.backend.text.plan_both_cpm_run_016') + ",".join(str(v) for v in missing_indices))
                        if pending_indices:
                            wait_parts.append(fi18n('ui.backend.text.plan_both_cpm_run_017') + ",".join(str(v) for v in pending_indices))
                        wait_text = fi18n('ui.backend.text.plan_both_cpm_run_018') + (
                            f" ({' / '.join(wait_parts)})" if wait_parts else ""
                        )
                        tasks_db[task_id]['progress'] = (
                            fi18n('ui.backend.text.plan_both_cpm_cpm_pause_for_config_mutation_001', {'p0': str(wait_text)}) if current_status == 'PAUSED' else wait_text
                        )
                        await asyncio.sleep(CPM_MAIN_LOOP_INTERVAL)
                        continue

                    if last_formula_wait_signature is not None:
                        cpm_log(task_id, log_message('plans_plan_both_cpm.run_03'))
                        last_formula_wait_signature = None

                    if current_status == 'PENDING':
                        tasks_db[task_id]['status'] = 'RUNNING'
                        current_status = 'RUNNING'

                    if cpm_parse_formula(cpm_formula, current_states):
                        if current_status == 'RUNNING':
                            should_trigger = True
                            trigger_reason = fi18n('ui.backend.text.plan_both_cpm_run_020', {'p0': str(cpm_formula)})
                        else:
                            tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_cpm_run_021', {'p0': str(cpm_formula)})
                    else:
                        tasks_db[task_id]['progress'] = (
                            fi18n('ui.backend.text.plan_both_cpm_run_022', {'p0': str(cpm_formula)})
                            if current_status == 'PAUSED'
                            else fi18n('ui.backend.text.plan_both_cpm_run_023', {'p0': str(cpm_formula)})
                        )

            # Case 2: PNL
            elif cpm_trigger_type == 'PNL':
                prepared_targets, desired_price_symbols, candidate_count, skipped_target_count = cpm_collect_pnl_targets(include_paused=False)
                await cpm_sync_price_subscriptions(desired_price_symbols)
                if cancel_event.is_set():
                    break
                if candidate_count == 0:
                    total_pnl = Decimal("0")
                    data_ready = True
                    missing_price_count = 0
                    missing_account_cache_count = 0
                    pending_revalidate_required = False
                else:
                    now_ts = datetime.now().timestamp()
                    force_refresh = pending_revalidate_required
                    if force_refresh or now_ts - last_position_refresh_ts >= effective_position_poll_interval:
                        last_position_refresh_ts = now_ts
                        await cpm_refresh_position_cache(prepared_targets)

                    total_pnl, data_ready, missing_price_count, missing_account_cache_count, invalid_target_count = await cpm_calculate_total_pnl(prepared_targets)
                    if cancel_event.is_set():
                        break
                    skipped_target_count += invalid_target_count
                    if skipped_target_count > 0:
                        data_ready = False
                missing_slot_count = skipped_target_count
                pnl_data_ready = data_ready
                if pending_revalidate_required and data_ready:
                    pending_revalidate_required = False
                    cpm_log(task_id, log_message('plans_plan_both_cpm.run_02'))

                tasks_db[task_id]['realtime_stats']['current_pnl'] = float(total_pnl) if data_ready else None
                if manual_trigger_requested:
                    should_trigger = True
                    trigger_reason = fi18n('ui.backend.text.plan_both_cpm_run_013')
                if not data_ready:
                    if tasks_db[task_id]['status'] != 'PAUSED':
                        tasks_db[task_id]['status'] = 'PENDING'
                    tasks_db[task_id]['progress'] = (
                        fi18n('ui.backend.text.plan_both_cpm_run_025', {'p0': str(missing_slot_count), 'p1': str(missing_price_count), 'p2': str(missing_account_cache_count)})
                    )
                else:
                    if tasks_db[task_id]['status'] == 'PENDING':
                        tasks_db[task_id]['status'] = 'RUNNING'
                    tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_cpm_run_026', {'p0': format(float(total_pnl), f'.2f')})

                    if manual_trigger_requested:
                        should_trigger = True
                        trigger_reason = fi18n('ui.backend.text.plan_both_cpm_run_013')
                    else:
                        trigger_limit = Decimal(str(cpm_trigger_value))
                        if abs(trigger_limit) > 0:
                            if trigger_limit > 0:
                                if total_pnl >= trigger_limit and tasks_db[task_id]['status'] == 'RUNNING':
                                    should_trigger = True
                                    trigger_reason = fi18n('ui.backend.text.plan_both_cpm_run_027', {'p0': format(float(total_pnl), f'.2f'), 'p1': format(float(trigger_limit), f'.2f')})
                            elif trigger_limit < 0:
                                if total_pnl <= trigger_limit and tasks_db[task_id]['status'] == 'RUNNING':
                                    should_trigger = True
                                    trigger_reason = fi18n('ui.backend.text.plan_both_cpm_run_028', {'p0': format(float(total_pnl), f'.2f'), 'p1': format(float(trigger_limit), f'.2f')})

            if should_trigger and manual_trigger_requested:
                tasks_db[task_id]['plan_state']['manual_trigger_request'] = False

            # C. Execute the trigger.
            if should_trigger:
                cpm_execute_joint_trigger(trigger_reason)
                break

            # D. Keep the main-loop interval independent of position polling.
            await asyncio.sleep(CPM_MAIN_LOOP_INTERVAL)

        # E. Settle execution results.
        if tasks_db[task_id]['status'] == 'SETTLING':
            if not cancel_event.is_set():
                tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_cpm_run_029')
            while not cancel_event.is_set():
                exits = [t for tid, t in tasks_db.items() if t.get('parent_id') == task_id and t.get('strategy_name') != 'alert']
                
                active_count = 0
                failed_count = 0
                success_count = 0
                partial_count = 0
                total_count = len(exits)
                
                for task in exits:
                    s = task.get('status')
                    if s not in {'COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'}:
                        active_count += 1
                    elif s == 'COMPLETED':
                        success_count += 1
                    elif s == 'PARTIAL':
                        partial_count += 1
                    elif s in ['FAILED', 'CANCELLED']:
                        failed_count += 1
                
                tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_cpm_run_030', {'p0': str(success_count), 'p1': str(active_count), 'p2': str(failed_count)})
                
                if active_count == 0:
                    await wait_for_plan_children(task_id, tasks_db, kwargs.get('global_cancel_map', {}))
                    if cancel_event.is_set():
                        tasks_db[task_id]['status'] = 'CANCELLED'
                        break
                    if total_count == 0:
                        tasks_db[task_id]['status'] = 'COMPLETED'
                        tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_cpm_run_031')
                    elif failed_count == total_count:
                        tasks_db[task_id]['status'] = 'FAILED'
                        tasks_db[task_id]['error'] = fi18n('ui.backend.text.plan_both_cpm_run_032')
                    elif failed_count > 0:
                        tasks_db[task_id]['status'] = 'PARTIAL'
                        tasks_db[task_id]['error'] = fi18n('ui.backend.text.plan_both_cpm_run_033', {'p0': str(failed_count)})
                    elif partial_count > 0:
                        tasks_db[task_id]['status'] = 'PARTIAL'
                        tasks_db[task_id]['progress'] = fi18n("ui.backend.text.partial_completed")
                        tasks_db[task_id]['error'] = None
                    else:
                        tasks_db[task_id]['status'] = 'COMPLETED'
                        tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_cpm_run_034')
                    break
                
                await asyncio.sleep(1)

    except (Exception, ExchangeAuthFailure) as e:
        # Handle rate-limit errors.
        err_str = str(e).lower()
        if "429" in err_str or "too many requests" in err_str or "ratelimit" in err_str:
            dlog(f"CPM-{task_id}", log_message('plans_plan_both_cpm.run_01', f"{e}"))
            from exchanges.utils import flag_rate_limit
            flag_rate_limit()
        
        dlog(f"CPM-{task_id}", f"CPM Error: {e}")
        traceback.print_exc()
        await finish_plan(task_id, tasks_db, kwargs.get('global_cancel_map', {}), 'FAILED')
        tasks_db[task_id]['error'] = str(e)
        
    finally:
        if cpm_price_subscriptions:
            for key in list(cpm_price_subscriptions):
                try:
                    await cpm_unsubscribe_price_key(key)
                except Exception:
                    pass
            cpm_price_subscriptions.clear()

        if tasks_db[task_id]['status'] not in {'COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'}:
            await finish_plan(task_id, tasks_db, kwargs.get('global_cancel_map', {}), 'CANCELLED')

# Dispatch interface
async def dispatch_child_task(parent_task_id, tasks_db, slot_index, strategy_config, launcher_callback):
    parent = tasks_db.get(parent_task_id)
    if not parent: return {"status": "error", "msg": "Parent not found"}
    if is_plan_stopping(parent):
        return {"status": "error", "msg": fi18n('ui.backend.text.plan_stopping_dispatch_rejected')}

    validate_child_configuration(parent_task=parent, child_params=strategy_config)

    plan_state = parent.get('plan_state') if isinstance(parent.get('plan_state'), dict) else {}
    if cpm_safe_bool(plan_state.get('triggered', False)):
        return {
            "status": "error",
            "msg": "CPM joint execution already triggered; adding/configuring new child tasks is disabled",
        }
    
    parent_status = parent.get('status')
    if parent_status not in ['RUNNING', 'WAITING', 'PENDING', 'PAUSED']:
        return {"status": "error", "msg": f"Plan is {parent_status}, dispatch rejected"}

    # Ensure the slot exists in plan_state.
    if 'plan_state' not in parent: parent['plan_state'] = {}
    if 'slots' not in parent['plan_state']: parent['plan_state']['slots'] = []
    
    current_slots = parent['plan_state']['slots']
    parent_params = parent.get('params') if isinstance(parent.get('params'), dict) else {}
    cpm_mode = normalize_cpm_mode(parent_params.get('cpmMode'))
    cpm_task_tray_kind = get_cpm_tray_kind(cpm_mode)
    slot_exists = False
    for s in current_slots:
        if s['index'] == slot_index:
            slot_exists = True
            break
    
    if not slot_exists:
        new_slot = {
            "index": slot_index,
            "role": (
                "OPEN_TASK"
                if slot_index > 0 and cpm_mode == "OPEN"
                else "EXIT_TASK" if slot_index > 0 else "ALERT_GROUP"
            ),
            "isLocked": False,
            "status": "WAITING_DISPATCH",
            "child_task_id": None,
            "tasks": []
        }
        current_slots.append(new_slot)
        current_slots.sort(key=lambda x: x['index'])
        dlog(f"CPM-{parent_task_id}", log_message('plans_plan_both_cpm.dispatch_child_task_03', f"{slot_index}"))

    strat = strategy_config.get('strategy_name')
    
    # 1. Alert tasks
    if strat == 'alert':
        strategy_config['expiry'] = 'FOREVER'
        strategy_config['enableAudio'] = False
        strategy_config['enableNotify'] = False
        strategy_config['isOnce'] = True 
        strategy_config['_si'] = int(strategy_config.get('_si', slot_index))
        strategy_config['_ti'] = cpm_safe_int(strategy_config.get('_ti'), 1)
        strategy_config['_tk'] = strategy_config.get('_tk') or TRAY_KIND_CPM_ALERT
        
        child_id = await launcher_callback('alert', strategy_config, parent_task_id)
        
        if parent_status == 'PAUSED':
            if tasks_db.get(child_id):
                tasks_db[child_id]['status'] = 'RUNNING'
                tasks_db[child_id]['progress'] = fi18n('ui.backend.text.plan_both_cpm_dispatch_child_task_002')

        return {"status": "success", "child_id": child_id}
    
    # 2. Closing tasks other than alerts
    else:
        strategy_config['_si'] = int(strategy_config.get('_si', slot_index))
        strategy_config['_ti'] = cpm_safe_int(strategy_config.get('_ti'), 101)
        strategy_config['_tk'] = strategy_config.get('_tk') or cpm_task_tray_kind
        
        # Choose the initial child state from the parent trigger state.
        is_triggered = parent['plan_state'].get('triggered', False)
        
        # Inject a waiting marker while CPM is untriggered so run_strategy_wrapper keeps the child locked.
        if not is_triggered:
            strategy_config['_cpm_waiting'] = True
        
        # Launch the real child task.
        child_id = await launcher_callback(strat, strategy_config, parent_task_id)
        
        # Update the slot reference.
        slot_status = 'WAITING' if not is_triggered else 'PENDING'
        for s in current_slots:
            if s['index'] == slot_index:
                s['child_task_id'] = child_id
                s['status'] = slot_status
                break
        
        # Set the child's progress message.
        if not is_triggered:
            if tasks_db.get(child_id):
                tasks_db[child_id]['progress'] = fi18n('ui.backend.text.plan_both_cpm_dispatch_child_task_003')
            dlog(f"CPM-{parent_task_id}", log_message('plans_plan_both_cpm.dispatch_child_task_02', f"{slot_index}", f"{child_id}"))
        else:
            dlog(f"CPM-{parent_task_id}", log_message('plans_plan_both_cpm.dispatch_child_task_01', f"{slot_index}", f"{child_id}"))
        
        return {"status": "success", "child_id": child_id}

