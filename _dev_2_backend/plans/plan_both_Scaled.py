from main_app.log_text import log_message
from exchanges.core.auth_failure import ExchangeAuthFailure
# plans/plan_both_Scaled.py | V2.1 - Dispatch interface
import asyncio
import traceback
from copy import deepcopy
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any, Dict, Optional
from fastapi import BackgroundTasks, HTTPException
from exchanges.core.symbol_input import build_exchange_symbol_input
from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n
from plans.terminal_control import (
    TERMINAL_STATUSES, finish_plan, is_plan_stopping, request_children_cancel,
    wait_for_plan_children,
)
from main_modules import module_history_records, module_plan_draft
from market_feed import feed
from plans.PlanTray import (
    TRAY_KIND_SCALED,
    TRAY_PLAN_STATE_KEY,
    TRAY_STATE_ACTIVE,
    TRAY_STATE_DEPRECATED,
    TRAY_STATE_PLACEHOLDER,
    ensure_tray,
    export_plan_trays_to_plan_state,
)
from predictionMarkets.feed_manager import prediction_market_feed
from strategies.builtin_activation_control import consume_skip_builtin_activation
from strategies.pm_shared import (
    pm_apply_activation_price_type,
    pm_get_activation_price_type,
    pm_prepare_context,
    pm_select_reference_price,
    pm_subscribe_task_price,
    pm_unsubscribe_task_price,
)

SCALED_SEGMENT_PARAM_MODES = {
    "GENERIC_TRIGGER",
    "LIMIT_PRICE",
    "COND_LIMIT_PRICE",
    "BE_ROI",
    "WICK_OFFSET",
}
SCALED_COPY_AMOUNT_FIELDS = ("amount", "strangleLongAmount", "strangleShortAmount")
SCALED_COPY_EXCHANGE_PRICE_FIELDS = ("price", "limitPrice", "limit_price", "orderPrice", "order_price")


def can_skip_builtin_activation(task: dict, tasks_db: dict) -> tuple[bool, str]:
    if str(task.get("status") or "").upper() != "WAITING":
        return False, fi18n('ui.backend.text.plan_both_scaled_can_skip_builtin_activation_001')
    params = task.get("params", {}) or {}
    try:
        has_price = float(params.get("triggerPrice", 0) or 0) > 0
    except Exception:
        has_price = False
    return (True, fi18n('ui.backend.text.plan_both_scaled_can_skip_builtin_activation_002')) if has_price else (False, fi18n('ui.backend.text.plan_both_scaled_can_skip_builtin_activation_003'))


def scaled_normalize_segment_param_mode(raw, fallback="GENERIC_TRIGGER"):
    val = str(raw or "").strip().upper()
    if val in SCALED_SEGMENT_PARAM_MODES:
        return val
    return fallback


def scaled_to_float(raw, default=0.0):
    try:
        if raw is None:
            return default
        text = str(raw).strip()
        if text == "":
            return default
        return float(text)
    except Exception:
        return default


def scaled_to_int(raw, default=0):
    try:
        if raw is None:
            return default
        text = str(raw).strip()
        if text == "":
            return default
        return int(float(text))
    except Exception:
        return default


def scaled_normalize_market_type(raw, fallback="FUTURES"):
    val = str(raw or "").strip().upper()
    if val in {"PM", "PREDICTION_MARKET"}:
        return "PM"
    if val in {"SPOT", "CASH"}:
        return "SPOT"
    if val in {"FUTURES", "FUTURE", "SWAP", "PERP", "PERPETUAL", "CONTRACT"}:
        return "FUTURES"
    fb = str(fallback or "").strip().upper()
    return fb if fb in {"FUTURES", "SPOT", "PM"} else "FUTURES"


def scaled_extract_feed_intent(params):
    raw = (
        params.get("feedMode")
        or params.get("feed_mode")
        or params.get("marketFeedMode")
        or params.get("market_feed_mode")
        or "SAVER"
    )
    val = str(raw or "SAVER").strip().upper()
    return val if val in {"THRIFTY", "SAVER", "PRECISION"} else "SAVER"


def scaled_enforce_scaled_segment_params(parent_task_id: str, parent: dict, target_slot: dict, child_params: dict):
    mode = scaled_normalize_segment_param_mode(parent.get("params", {}).get("segmentParamMode", "GENERIC_TRIGGER"))
    strategy_name = str(child_params.get("strategy_name") or "").strip().lower()
    slot_price = scaled_to_float(target_slot.get("price"), 0.0)

    if mode == "LIMIT_PRICE":
        if strategy_name != "limit_in_exchange":
            raise ValueError(fi18n('ui.backend.text.plan_both_scaled_scaled_enforce_scaled_segment_params_001'))
        if slot_price <= 0:
            raise ValueError(fi18n('ui.backend.text.plan_both_scaled_scaled_enforce_scaled_segment_params_002'))
        child_params["limitExecutionMode"] = "LIMIT"
        child_params["limit_execution_mode"] = "LIMIT"
        child_params["limitPrice"] = slot_price
        child_params["triggerPrice"] = 0.0
        child_params["triggerCondition"] = ">="
        dlog(
            f"SCALED-{parent_task_id}",
            f"🔒 Mode LIMIT_PRICE enforced: slot#{target_slot.get('index')} -> limitPrice={slot_price}",
        )
        return mode

    if mode == "BE_ROI":
        if strategy_name != "break_even":
            raise ValueError(fi18n('ui.backend.text.plan_both_scaled_scaled_enforce_scaled_segment_params_004'))
        if slot_price < 0:
            raise ValueError(fi18n('ui.backend.text.plan_both_scaled_scaled_enforce_scaled_segment_params_005'))
        child_params["triggerType"] = "ROI"
        child_params["triggerRoi"] = slot_price
        dlog(
            f"SCALED-{parent_task_id}",
            f"🔒 Mode BE_ROI enforced: slot#{target_slot.get('index')} -> triggerRoi={slot_price}",
        )
        return mode

    if mode == "COND_LIMIT_PRICE":
        if strategy_name != "cond":
            raise ValueError(fi18n('ui.backend.text.plan_both_scaled_scaled_enforce_scaled_segment_params_007'))
        if slot_price <= 0:
            raise ValueError(fi18n('ui.backend.text.plan_both_scaled_scaled_enforce_scaled_segment_params_008'))
        child_params["orderType"] = "LIMIT"
        child_params["orderPrice"] = slot_price
        dlog(
            f"SCALED-{parent_task_id}",
            f"🔒 Mode COND_LIMIT_PRICE enforced: slot#{target_slot.get('index')} -> orderPrice={slot_price}",
        )
        return mode

    if mode == "WICK_OFFSET":
        if strategy_name != "wick":
            raise ValueError(fi18n('ui.backend.text.plan_both_scaled_scaled_enforce_scaled_segment_params_010'))
        if slot_price < 0:
            raise ValueError(fi18n('ui.backend.text.plan_both_scaled_scaled_enforce_scaled_segment_params_011'))
        child_params["offsetPct"] = slot_price
        child_params["triggerPrice"] = 0.0
        child_params["triggerCondition"] = ">="
        dlog(
            f"SCALED-{parent_task_id}",
            f"🔒 Mode WICK_OFFSET enforced: slot#{target_slot.get('index')} -> offsetPct={slot_price}",
        )
        return mode

    # GENERIC_TRIGGER uses the slot price as the Scaled trigger parameter.
    child_params["triggerPrice"] = slot_price
    if "triggerCondition" not in child_params or str(child_params.get("triggerCondition")).strip() == "":
        child_params["triggerCondition"] = ">="
    dlog(
        f"SCALED-{parent_task_id}",
        f"ℹ️ Mode GENERIC_TRIGGER enforced: slot#{target_slot.get('index')} -> triggerPrice={slot_price}",
    )
    return mode


async def scaled_wait_for_pm_activation(
    task_id,
    task,
    params,
    cancel_event,
    trigger_condition,
    trigger_price,
    activation_price_type,
):
    ctx = pm_prepare_context(
        task_id,
        task,
        params,
        context_label="SCALED_ACTIVATION",
        require_can_submit=False,
        load_account_summary=True,
        use_account_for_resolve=True,
    )
    intent = scaled_extract_feed_intent(params)
    await pm_subscribe_task_price(task_id, task, ctx, intent=intent, price_type=activation_price_type)
    dlog(
        f"SCALED-{task_id}",
        f"Waiting PM Trigger: Price {trigger_condition} {trigger_price} | price_type={activation_price_type}",
    )
    try:
        while not cancel_event.is_set():
            if consume_skip_builtin_activation(task):
                task['status'] = 'RUNNING'
                task['progress'] = fi18n('ui.backend.text.plan_both_scaled_scaled_wait_for_pm_activation_001')
                break

            snapshot = await prediction_market_feed.get_stream_snapshot(
                ctx.provider.provider_id,
                ctx.token_id,
                activation_price_type,
            )
            if cancel_event.is_set():
                break
            current_price = pm_select_reference_price(snapshot if isinstance(snapshot, dict) else {}, 0.0)
            task['progress'] = fi18n('ui.backend.text.plan_both_scaled_scaled_wait_for_pm_activation_002', {'p0': str(current_price if current_price > 0 else '--'), 'p1': str(trigger_condition), 'p2': str(trigger_price)})
            stats = task.setdefault('realtime_stats', {})
            stats['activation_current_price'] = current_price
            stats['activation_price_type'] = activation_price_type
            stats['trigger_price_type'] = activation_price_type

            is_triggered = False
            if current_price > 0:
                if trigger_condition == '>=' and current_price >= trigger_price:
                    is_triggered = True
                elif trigger_condition == '<=' and current_price <= trigger_price:
                    is_triggered = True

            if is_triggered:
                dlog(
                    f"SCALED-{task_id}",
                    f"Triggered! Current: {current_price} | price_type={activation_price_type}",
                )
                break

            await asyncio.sleep(1)
    finally:
        await pm_unsubscribe_task_price(task_id, ctx, price_type=activation_price_type)

async def run(task_id: str, tasks_db: dict, cancel_event: asyncio.Event, **kwargs):
    """Scaled plan main process."""
    if tasks_db[task_id].get('status') in TERMINAL_STATUSES:
        return
    if cancel_event.is_set():
        await settle_scaled_plan(task_id, tasks_db, kwargs.get('global_cancel_map', {}))
        return
    
    # Phase 0: lock the initial state using the Handoff approach.
    # Force WAITING immediately when a price trigger is configured, regardless of the caller's state.
    # Prevent startup state flicker.
    trigger_price_check = scaled_to_float(kwargs.get('triggerPrice', 0), 0.0)
        
    if trigger_price_check > 0:
        tasks_db[task_id]['status'] = 'WAITING'
        dlog(f"SCALED-{task_id}", log_message('plans_plan_both_scaled.run_01', f"{trigger_price_check}"))
    
    # 1. Extract parameters.
    symbol = kwargs.get('symbol', '').upper()
    total_amount = scaled_to_float(kwargs.get('totalAmount', 0), 0.0)
    order_count = scaled_to_int(kwargs.get('orderCount', 5), 5)
    min_price = scaled_to_float(kwargs.get('minPrice', 0), 0.0)
    max_price = scaled_to_float(kwargs.get('maxPrice', 0), 0.0)
    dist_mode = kwargs.get('distMode', 'FIXED')
    segment_param_mode = scaled_normalize_segment_param_mode(kwargs.get('segmentParamMode', 'GENERIC_TRIGGER'))
    tasks_db[task_id].setdefault('params', {})
    tasks_db[task_id]['params']['segmentParamMode'] = segment_param_mode
    dlog(f"SCALED-{task_id}", f"Plan Init | SegmentParamMode: {segment_param_mode}")
    
    # Price-trigger logic
    trigger_price = scaled_to_float(kwargs.get('triggerPrice', 0), 0.0)
    trigger_condition = kwargs.get('triggerCondition', '>=')
    exchange = kwargs.get('exchange', '').lower()
    market_type = scaled_normalize_market_type(kwargs.get('marketType') or kwargs.get('market_type'))
    activation_price_type = pm_get_activation_price_type(kwargs)
    if trigger_price > 0 and market_type == "PM":
        activation_price_type = pm_apply_activation_price_type(tasks_db[task_id], kwargs, activation_price_type)
    
    # Parse symbol and quote inputs such as BTC/USDT.
    raw_symbol = kwargs.get('symbol', '').upper()
    base_coin = raw_symbol
    quote_coin = kwargs.get('quoteCurrency', '') or kwargs.get('quote_currency', '')

    if '/' in raw_symbol:
        parts = raw_symbol.split('/')
        base_coin = parts[0]
        quote_coin = parts[1]
    
    quote_currency = str(quote_coin).upper()
    
    # 启动沿用已保存的仓位，保留分配结果、卡槽和已经派发的子任务关联。
    plan_state = tasks_db[task_id]['plan_state']
    plan_state['total_filled'] = 0.0
    plan_state['total_quota'] = total_amount
    
    if trigger_price > 0 and market_type == "PM":
        tasks_db[task_id]['status'] = 'WAITING'
        dlog(
            f"SCALED-{task_id}",
            f"Waiting PM Trigger: Price {trigger_condition} {trigger_price} | price_type={activation_price_type}",
        )
        await scaled_wait_for_pm_activation(
            task_id,
            tasks_db[task_id],
            kwargs,
            cancel_event,
            trigger_condition,
            trigger_price,
            activation_price_type,
        )

        if cancel_event.is_set():
            await settle_scaled_plan(task_id, tasks_db, kwargs.get('global_cancel_map', {}))
            return

    elif trigger_price > 0 and exchange and base_coin and quote_currency:
        ws_symbol = build_exchange_symbol_input(
            exchange,
            base_coin,
            quote_currency,
            hyperliquid_dex_type=kwargs.get('hyperliquid_dex_type') or kwargs.get('hyperliquidDexType'),
            market_type=market_type,
        )
        
        # Ensure the state remains WAITING.
        tasks_db[task_id]['status'] = 'WAITING'
        dlog(f"SCALED-{task_id}", f"Waiting Trigger: Price {trigger_condition} {trigger_price}")
        
        # 2. Subscribe to market data.
        await feed.subscribe(
            exchange,
            ws_symbol,
            task_id=task_id,
            market_type=market_type,
            account_name=kwargs.get('account'),
            price_type="LAST",
        )
        
        try:
            while not cancel_event.is_set():
                if consume_skip_builtin_activation(tasks_db[task_id]):
                    tasks_db[task_id]['status'] = 'RUNNING'
                    tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_scaled_scaled_wait_for_pm_activation_001')
                    break
                current_price = await feed.get_price(
                    exchange,
                    ws_symbol,
                    task_id=task_id,
                    market_type=market_type,
                    account_name=kwargs.get('account'),
                    price_type="LAST",
                )
                if cancel_event.is_set():
                    break
                
                # Update state.
                tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_scaled_scaled_wait_for_pm_activation_002', {'p0': str(current_price), 'p1': str(trigger_condition), 'p2': str(trigger_price)})
                
                # Evaluate the trigger.
                is_triggered = False
                if current_price > 0:
                    if trigger_condition == '>=' and current_price >= trigger_price:
                        is_triggered = True
                    elif trigger_condition == '<=' and current_price <= trigger_price:
                        is_triggered = True
                
                if is_triggered:
                    dlog(f"SCALED-{task_id}", f"Triggered! Current: {current_price}")
                    break
                
                await asyncio.sleep(1)
        finally:
            await feed.unsubscribe(
                exchange,
                ws_symbol,
                task_id=task_id,
                market_type=market_type,
                account_name=kwargs.get('account'),
                price_type="LAST",
            )
            
        # Return immediately after cancellation.
        if cancel_event.is_set():
            await settle_scaled_plan(task_id, tasks_db, kwargs.get('global_cancel_map', {}))
            return
    
    # Mark RUNNING.
    tasks_db[task_id]['status'] = 'RUNNING'
    tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_scaled_run_002', {'p0': str(order_count)})
    
    dlog(f"SCALED-{task_id}", f"Plan Started: {symbol} {min_price}-{max_price}, Mode: {dist_mode}")

    # 4. Supervision loop
    try:
        while not cancel_event.is_set():
            # Aggregate child progress.
            summary_filled = 0.0
            active_children = 0
            completed_children = 0
            
            # Read current slots because dispatch can change child_task_id.
            current_slots = tasks_db[task_id].get('plan_state', {}).get('slots', [])
            
            for slot in current_slots:
                cid = slot.get('child_task_id')
                if cid:
                    # Find children in the global task pool.
                    child = tasks_db.get(cid)
                    if child:
                        # Synchronize state.
                        slot['status'] = child['status']
                        
                        # Accumulate filled quantity.
                        if 'realtime_stats' in child:
                            # Read each child strategy's current fill fields.
                            r_filled = child['realtime_stats'].get('real_filled', 
                                       child['realtime_stats'].get('filled_qty', 
                                       child['realtime_stats'].get('last_filled_qty', 0)))
                            summary_filled += float(r_filled)
                        
                        if child['status'] in ['EX_WAITING', 'RUNNING', 'WAITING', 'PENDING', 'SETTLING']:
                            active_children += 1
                        elif child['status'] == 'COMPLETED':
                            completed_children += 1
                    else:
                        slot['status'] = 'LOST'
            
            # Update plan progress.
            if 'realtime_stats' not in tasks_db[task_id]:
                tasks_db[task_id]['realtime_stats'] = {}
                
            tasks_db[task_id]['realtime_stats'].update({
                "filled": summary_filled,
                "total": total_amount,
                "active_slots": active_children,
                "completed_slots": completed_children
            })
            
            # Update the status message.
            tasks_db[task_id]['progress'] = fi18n('ui.backend.text.plan_both_scaled_run_003', {'p0': str(active_children), 'p1': str(completed_children), 'p2': format(summary_filled, f'.4f')})
            
            await asyncio.sleep(1)
            
    except (Exception, ExchangeAuthFailure) as e:
        dlog(f"SCALED-{task_id}", f"Plan Crash: {e}")
        traceback.print_exc()
        await finish_plan(task_id, tasks_db, kwargs.get('global_cancel_map', {}), 'FAILED')
        tasks_db[task_id]['error'] = str(e)
    finally:
        await settle_scaled_plan(task_id, tasks_db, kwargs.get('global_cancel_map', {}))


def request_finalize(task_id, tasks_db, cancel_map):
    task = tasks_db[task_id]
    if is_plan_stopping(task, cancel_map.get(task_id)):
        raise HTTPException(400, fi18n('ui.backend.text.plan_finalize_unavailable'))
    event = cancel_map.get(task_id)
    if event is None:
        raise HTTPException(400, fi18n('ui.backend.text.background_thread_lost'))
    task['_scaled_finalize_requested'] = True
    task['_plan_terminalizing'] = True
    task['status'] = 'SETTLING'
    task['progress'] = fi18n('ui.backend.text.plan_scaled_finalize_cancel_requested')
    cancelled_ids = request_children_cancel(task_id, tasks_db, cancel_map)
    event.set()
    return {
        'status': 'success', 'final_status': 'SETTLING',
        'cancelled_children': len(cancelled_ids),
    }


async def settle_scaled_plan(task_id, tasks_db, cancel_map):
    task = tasks_db[task_id]
    await wait_for_plan_children(task_id, tasks_db, cancel_map)
    if task.get('status') in TERMINAL_STATUSES:
        return
    if task.get('_scaled_finalize_requested'):
        children = [child for child in tasks_db.values() if child.get('parent_id') == task_id]
        completed = sum(child.get('status') == 'COMPLETED' for child in children)
        partial = sum(child.get('status') == 'PARTIAL' for child in children)
        if children and completed == len(children):
            task['status'] = 'COMPLETED'
            task['error'] = None
        elif completed + partial > 0:
            task['status'] = 'PARTIAL'
            task['error'] = fi18n('ui.backend.text.partial_completed')
        else:
            task['status'] = 'CANCELLED'
            task['error'] = fi18n('ui.backend.text.manual_stop')
    else:
        task['status'] = 'CANCELLED'


# Slot copying clears the destination before rebuilding its tray.
def scaled_copy_find_slot(slots, slot_index):
    for slot in slots or []:
        if not isinstance(slot, dict):
            continue
        if scaled_to_int(slot.get("index"), -1) == slot_index:
            return slot
    return None


def scaled_copy_slot_sort_key(slot):
    return scaled_to_int((slot or {}).get("index"), 10**9)


def scaled_copy_tray_sort_key(tray):
    return (
        scaled_to_int((tray or {}).get("i"), 10**9),
        str((tray or {}).get("k") or ""),
    )


def scaled_copy_resolve_targets(slots, source_slot_index, mode):
    normalized_mode = str(mode or "").strip().upper()
    if normalized_mode not in {"NEXT", "REMAINING"}:
        raise ValueError("Scaled slot copy mode must be NEXT or REMAINING")

    candidates = []
    for slot in sorted(slots or [], key=scaled_copy_slot_sort_key):
        target_index = scaled_to_int(slot.get("index"), -1)
        if target_index <= source_slot_index:
            continue
        if bool(slot.get("isLocked")):
            continue
        if normalized_mode == "NEXT" and target_index != source_slot_index + 1:
            continue
        candidates.append(slot)

    return candidates


def scaled_copy_collect_source_trays(tasks_db, parent_task_id, source_slot_index):
    export_plan_trays_to_plan_state(tasks_db, parent_task_id)
    parent = tasks_db.get(parent_task_id) or {}
    plan_state = parent.get("plan_state") or {}
    trays = plan_state.get(TRAY_PLAN_STATE_KEY)
    if not isinstance(trays, list):
        return []

    source_trays = []
    for tray in trays:
        if not isinstance(tray, dict):
            continue
        if scaled_to_int(tray.get("s"), -1) != source_slot_index:
            continue
        if str(tray.get("st") or "") == TRAY_STATE_DEPRECATED:
            continue
        source_trays.append(deepcopy(tray))

    return sorted(source_trays, key=scaled_copy_tray_sort_key)


def scaled_copy_find_child_by_tray(tasks_db, parent_task_id, tray):
    child_id = str((tray or {}).get("t") or "").strip()
    child = tasks_db.get(child_id) if child_id else None
    if isinstance(child, dict) and child.get("parent_id") == parent_task_id:
        return child_id, child

    source_slot = scaled_to_int((tray or {}).get("s"), -1)
    source_index = scaled_to_int((tray or {}).get("i"), -1)
    source_kind = str((tray or {}).get("k") or "")
    for candidate_id, candidate in tasks_db.items():
        if not isinstance(candidate, dict):
            continue
        if candidate.get("parent_id") != parent_task_id:
            continue
        params = candidate.get("params") if isinstance(candidate.get("params"), dict) else {}
        if scaled_to_int(params.get("_si"), -1) != source_slot:
            continue
        if scaled_to_int(params.get("_ti"), -1) != source_index:
            continue
        if str(params.get("_tk") or "") != source_kind:
            continue
        return str(candidate_id or "").strip(), candidate

    return "", None


def scaled_copy_scale_number(raw_value, ratio):
    try:
        if raw_value is None:
            return raw_value
        text = str(raw_value).strip()
        if text == "":
            return raw_value
        value = float(text)
    except Exception:
        return raw_value

    scaled_value = round(value * ratio, 8)
    if abs(scaled_value - int(scaled_value)) < 1e-8:
        return int(scaled_value)
    return scaled_value


def scaled_copy_scale_amount_fields(params, ratio):
    for field in SCALED_COPY_AMOUNT_FIELDS:
        if field in params:
            params[field] = scaled_copy_scale_number(params.get(field), ratio)


def scaled_copy_normalize_upper(raw, fallback=""):
    value = str(raw if raw is not None else "").strip().upper()
    return value or fallback


def scaled_copy_is_market_execution(params):
    strategy_name = str(params.get("strategy_name") or "").strip().lower()
    if strategy_name in {"limit_in_exchange", "pm_limit"}:
        return scaled_copy_normalize_upper(
            params.get("limitExecutionMode") or params.get("limit_execution_mode"),
            "LIMIT",
        ) == "MARKET"
    if strategy_name in {"cond", "pm_chase", "chase"}:
        return scaled_copy_normalize_upper(
            params.get("executionMode") or params.get("execution_mode"),
            "MARKET",
        ) == "MARKET" or scaled_copy_normalize_upper(params.get("orderType") or params.get("order_type"), "") == "MARKET"
    return False


def scaled_copy_clear_exchange_price_fields(params):
    for field in SCALED_COPY_EXCHANGE_PRICE_FIELDS:
        params.pop(field, None)


def scaled_copy_apply_segment_param(parent, target_slot, params):
    parent_params = parent.get("params") if isinstance(parent.get("params"), dict) else {}
    mode = scaled_normalize_segment_param_mode(parent_params.get("segmentParamMode", "GENERIC_TRIGGER"))
    target_price = scaled_to_float(target_slot.get("price"), 0.0)

    if mode == "LIMIT_PRICE":
        params["limitPrice"] = target_price
        params["triggerPrice"] = ""
        return

    if mode == "COND_LIMIT_PRICE":
        params["orderType"] = "LIMIT"
        params["orderPrice"] = target_price
        return

    if mode == "BE_ROI":
        params["triggerType"] = "ROI"
        params["triggerRoi"] = target_price
        return

    if mode == "WICK_OFFSET":
        params["offsetPct"] = target_price
        params["triggerPrice"] = ""
        return

    params["triggerPrice"] = target_price
    params["activationPrice"] = target_price
    params.pop("price", None)
    if scaled_copy_is_market_execution(params):
        scaled_copy_clear_exchange_price_fields(params)
        params["triggerPrice"] = target_price
        params["activationPrice"] = target_price


def scaled_copy_build_child_payload(parent, source_slot, target_slot, source_tray, source_child):
    source_params = source_child.get("params") if isinstance(source_child.get("params"), dict) else {}
    copied_params = deepcopy(source_params)
    copied_params.pop("task_id", None)
    copied_params.pop("_trayFilled", None)

    strategy_name = str(source_child.get("strategy_name") or copied_params.get("strategy_name") or "").strip()
    if not strategy_name:
        return None
    copied_params["strategy_name"] = strategy_name

    source_quota = scaled_to_float(source_slot.get("quota"), 1.0) or 1.0
    target_quota = scaled_to_float(target_slot.get("quota"), 0.0)
    ratio = target_quota / source_quota
    scaled_copy_scale_amount_fields(copied_params, ratio)

    target_slot_index = scaled_to_int(target_slot.get("index"), 0)
    copied_params["_si"] = target_slot_index
    copied_params["_ti"] = scaled_to_int(source_tray.get("i"), 0)
    copied_params["_tk"] = str(source_tray.get("k") or TRAY_KIND_SCALED)
    scaled_copy_apply_segment_param(parent, target_slot, copied_params)
    return copied_params


def scaled_copy_set_placeholder_tray(tasks_db, parent_task_id, slot_index, task_index, tray_kind):
    tray = ensure_tray(
        tasks_db,
        parent_task_id,
        slot_index,
        task_index,
        tray_kind or TRAY_KIND_SCALED,
    )
    if not tray:
        return False
    tray["st"] = TRAY_STATE_PLACEHOLDER
    tray["t"] = None
    tray["x"] = None
    tray.pop("f", None)
    tray["u"] = datetime.now(timezone.utc).isoformat()
    return True


def scaled_copy_clear_target_slot(tasks_db, cancellation_events, parent_task_id, target_slot):
    target_slot_index = scaled_to_int(target_slot.get("index"), -1)
    parent = tasks_db.get(parent_task_id) or {}
    plan_state = parent.get("plan_state")
    if not isinstance(plan_state, dict):
        parent["plan_state"] = {}
        plan_state = parent["plan_state"]

    trays = plan_state.get(TRAY_PLAN_STATE_KEY)
    if isinstance(trays, list):
        plan_state[TRAY_PLAN_STATE_KEY] = [
            tray
            for tray in trays
            if scaled_to_int((tray or {}).get("s"), -1) != target_slot_index
        ]

    removed_children = []
    for child_id, child in list(tasks_db.items()):
        if not isinstance(child, dict):
            continue
        if child.get("parent_id") != parent_task_id:
            continue
        params = child.get("params") if isinstance(child.get("params"), dict) else {}
        if scaled_to_int(params.get("_si"), -1) != target_slot_index:
            continue
        child_event = cancellation_events.get(child_id)
        if child_event is not None:
            child_event.set()
        removed_children.append(child_id)

    for child_id in removed_children:
        cancellation_events.pop(child_id, None)
        tasks_db.pop(child_id, None)

    target_slot["child_task_id"] = None
    target_slot["status"] = "WAITING_CONFIG"
    if isinstance(target_slot.get("tasks"), list):
        target_slot["tasks"] = []

    return len(removed_children)


async def copy_scaled_slot_children(
    *,
    parent_task_id,
    tasks_db,
    cancellation_events,
    source_slot_index,
    mode,
    draft_child_callback,
    dispatch_child_callback,
):
    parent = tasks_db.get(parent_task_id)
    if not isinstance(parent, dict):
        raise ValueError("Plan not found")
    if parent.get("strategy_name") != "plan_both_Scaled":
        raise ValueError("Only Scaled plan supports slot copy")

    plan_state = parent.get("plan_state")
    if not isinstance(plan_state, dict):
        raise ValueError("Scaled plan_state missing")
    slots = plan_state.get("slots")
    if not isinstance(slots, list):
        raise ValueError("Scaled slots missing")

    source_index = scaled_to_int(source_slot_index, -1)
    if source_index < 0:
        raise ValueError("Invalid source slot index")
    source_slot = scaled_copy_find_slot(slots, source_index)
    if not source_slot:
        raise ValueError(f"Source slot #{source_index} not found")

    target_slots = scaled_copy_resolve_targets(slots, source_index, mode)
    source_trays = scaled_copy_collect_source_trays(tasks_db, parent_task_id, source_index)
    batches = []
    for target_slot in target_slots:
        target_items = []
        for source_tray in source_trays:
            tray_state = str(source_tray.get("st") or TRAY_STATE_PLACEHOLDER)
            child_id, source_child = scaled_copy_find_child_by_tray(tasks_db, parent_task_id, source_tray)
            child_payload = None
            if tray_state == TRAY_STATE_ACTIVE and isinstance(source_child, dict):
                child_payload = scaled_copy_build_child_payload(
                    parent,
                    source_slot,
                    target_slot,
                    source_tray,
                    source_child,
                )
            target_items.append(
                {
                    "source_tray": source_tray,
                    "child_payload": child_payload,
                    "source_child_id": child_id,
                }
            )
        batches.append({"target_slot": target_slot, "items": target_items})

    removed_children = 0
    for batch in batches:
        removed_children += scaled_copy_clear_target_slot(
            tasks_db,
            cancellation_events,
            parent_task_id,
            batch["target_slot"],
        )

    child_assignments = []
    copied_trays = 0
    copied_children = 0
    is_draft = str(parent.get("status") or "").upper() == "DRAFT"
    for batch in batches:
        target_slot = batch["target_slot"]
        target_slot_index = scaled_to_int(target_slot.get("index"), -1)
        for item in batch["items"]:
            source_tray = item["source_tray"]
            task_index = scaled_to_int(source_tray.get("i"), 0)
            tray_kind = str(source_tray.get("k") or TRAY_KIND_SCALED)
            child_payload = item["child_payload"]

            if not child_payload:
                if scaled_copy_set_placeholder_tray(
                    tasks_db,
                    parent_task_id,
                    target_slot_index,
                    task_index,
                    tray_kind,
                ):
                    copied_trays += 1
                continue

            if is_draft:
                result = draft_child_callback(target_slot_index, child_payload)
                child_id = str(result.get("task_id") or "").strip()
                child_assignments.append(
                    {
                        "slot_index": target_slot_index,
                        "task_index": task_index,
                        "task_id": child_id,
                    }
                )
            else:
                dispatch_result = await dispatch_child_callback(target_slot_index, child_payload)
                child_id = str(dispatch_result.get("child_id") or "").strip()
                child_assignments.append(
                    {
                        "slot_index": target_slot_index,
                        "task_index": task_index,
                        "task_id": child_id,
                        "dispatch": dispatch_result,
                    }
                )
            copied_children += 1
            copied_trays += 1

    export_plan_trays_to_plan_state(tasks_db, parent_task_id)
    target_indices = [scaled_to_int(batch["target_slot"].get("index"), -1) for batch in batches]
    dlog(
        f"SCALED-{parent_task_id}",
        (
            f"Slot copy backend completed: source={source_index}, "
            f"targets={target_indices}, trays={copied_trays}, "
            f"children={copied_children}, removed={removed_children}"
        ),
    )
    return {
        "target_slot_indices": target_indices,
        "copied_trays": copied_trays,
        "copied_children": copied_children,
        "removed_children": removed_children,
        "child_assignments": child_assignments,
    }


async def copy_scaled_plan_slot_api(
    *,
    plan_id: str,
    payload: Any,
    tasks_db: Dict[str, Dict[str, Any]],
    cancellation_events: Dict[str, asyncio.Event],
    dispatch_child_callback,
    background_tasks: Optional[BackgroundTasks] = None,
):
    parent = tasks_db.get(plan_id)
    if not isinstance(parent, dict):
        raise HTTPException(404, "Plan not found")
    if parent.get("strategy_name") != "plan_both_Scaled":
        raise HTTPException(400, "Only Scaled plan supports slot copy")

    status_upper = str(parent.get("status") or "").upper()
    if status_upper in {"COMPLETED", "CANCELLED", "FAILED", "PARTIAL"}:
        raise HTTPException(400, "Terminal Scaled plan cannot copy slots")

    def draft_child_callback(slot_index: int, child_payload: Dict[str, Any]):
        return module_plan_draft.upsert_draft_child(
            plan_id=plan_id,
            slot_index=slot_index,
            task_payload=child_payload,
        )

    async def scaled_dispatch_child(slot_index: int, child_payload: Dict[str, Any]):
        return await dispatch_child_callback(
            plan_id,
            SimpleNamespace(
                slot_index=slot_index,
                strategy_config=child_payload,
                requested_child_id=None,
            ),
            background_tasks,
        )

    try:
        copy_result = await copy_scaled_slot_children(
            parent_task_id=plan_id,
            tasks_db=tasks_db,
            cancellation_events=cancellation_events,
            source_slot_index=getattr(payload, "source_slot_index", None),
            mode=getattr(payload, "mode", None),
            draft_child_callback=draft_child_callback,
            dispatch_child_callback=scaled_dispatch_child,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    module_history_records.persist_snapshot(tasks_db, force=True)
    export_plan_trays_to_plan_state(tasks_db, plan_id)

    return {
        "status": "success",
        "message": "Scaled slot copied",
        "plan": parent,
        "plan_id": plan_id,
        **copy_result,
        "active_tasks": {
            child_id: child
            for child_id, child in tasks_db.items()
            if isinstance(child, dict) and child.get("parent_id") == plan_id
        },
    }


# Dispatch interface
async def dispatch_child_task(parent_task_id, tasks_db, slot_index, strategy_config, launcher_callback):
    """Instantiate a child task and bind it to a slot when called by main.py."""
    parent = tasks_db.get(parent_task_id)
    if not parent: return {"status": "error", "msg": "Parent task missing"}
    if is_plan_stopping(parent):
        return {"status": "error", "msg": fi18n('ui.backend.text.plan_stopping_dispatch_rejected')}
    
    slots = parent.get('plan_state', {}).get('slots', [])
    target_slot = next((s for s in slots if s['index'] == slot_index), None)
    
    if not target_slot:
        return {"status": "error", "msg": f"Slot #{slot_index} not found"}
    
    # 1. Prepare child parameters.
    # Inherit exchange, account and symbol from the parent plan.
    child_params = strategy_config.copy()
    child_params['exchange'] = parent['params'].get('exchange')
    child_params['account'] = parent['params'].get('account')
    child_params['account_desc'] = parent['params'].get('account_desc')
    
    # Unified tray meta (compact): _si/_ti/_tk
    tray_slot = child_params.get('_si', slot_index)
    try:
        tray_slot = int(tray_slot)
    except Exception:
        tray_slot = slot_index
    child_params['_si'] = tray_slot

    tray_index = child_params.get('_ti', 1)
    try:
        tray_index = int(tray_index)
    except Exception:
        tray_index = 1
    child_params['_ti'] = tray_index
    child_params['_tk'] = child_params.get('_tk') or TRAY_KIND_SCALED
    
    # Use the symbol selected by the plan.
    if 'symbol' not in child_params or not child_params['symbol']:
        child_params['symbol'] = parent['params'].get('symbol')
        
    # 2. Launch through the main.py run_strategy_wrapper callback.
    strategy_name = child_params.get('strategy_name')
    if not strategy_name: return {"status": "error", "msg": "No strategy_name provided"}

    try:
        enforced_mode = scaled_enforce_scaled_segment_params(parent_task_id, parent, target_slot, child_params)
    except ValueError as ve:
        dlog(f"SCALED-{parent_task_id}", f"❌ Dispatch blocked: {ve}")
        return {"status": "error", "msg": str(ve)}
    except Exception as e:
        dlog(f"SCALED-{parent_task_id}", f"❌ Dispatch enforce error: {e}")
        return {"status": "error", "msg": f"SCALED dispatch enforce error: {e}"}
    
    child_id = await launcher_callback(strategy_name, child_params, parent_task_id)
    
    # 3. Bind parent-child references.
    target_slot['child_task_id'] = child_id
    target_slot['status'] = 'PENDING'
    
    dlog(
        f"SCALED-{parent_task_id}",
        f"Slot #{slot_index} dispatched -> {child_id} ({strategy_name}) [mode={enforced_mode}]",
    )
    
    return {"status": "success", "child_id": child_id}




