# strategies/strangle.py | V4.4 - Separate long/short amounts and quantities
from main_app.log_text import log_message
import asyncio
from strategies.market_rules import get_task_market_info, prepare_exchange_market_rules as prepare_market_rules
import traceback
import math
from datetime import datetime
from exchanges.core.symbol_input import build_exchange_symbol_input
from market_feed import feed
import order_driver
from decimal import Decimal, getcontext
from exchanges.utils import get_exchange_adapter, adjust_quantity, format_log_time_utc
from exchanges.quantity import adjust_coin_quantity
from main_app.frontend_i18n import frontend_i18n as fi18n, frontend_i18n_key
from methods.method_child_rollup import summarize_child_steps, upsert_child_step
from methods.method_fill_target import (
    build_fill_completion_log_message,
    build_fill_target,
    build_fill_target_log_message,
    classify_fill_completion,
    extract_fill_qty_unit,
)
from strategies.builtin_activation_control import consume_skip_builtin_activation
from strategies.exchange_conditional_runtime import query_exchange_conditional_status
from strategies.order_submission import submit_prepared_order
from strategies.strangle_oco import settle_exchange_oco
from exchanges.fill_confirmation import FillEvidenceError

getcontext().prec = 50 


def can_skip_builtin_activation(task: dict, tasks_db: dict) -> tuple[bool, str]:
    if str(task.get("status") or "").upper() != "WAITING":
        return False, fi18n("ui.backend.text.builtin_activation_not_waiting")
    params = task.get("params", {}) or {}
    has_price = float(params.get("triggerPrice", 0.0) or 0.0) > 0
    return (
        (True, fi18n("ui.backend.text.builtin_activation_skip_price_available"))
        if has_price
        else (False, fi18n("ui.backend.text.builtin_activation_none_available"))
    )

def strangle_log(task_id, msg):
    t = format_log_time_utc(include_milliseconds=False)
    print(f"[{t}] [STR-{task_id[-6:]}] {msg}")


def strangle_record_fill(stats, side_tag, filled_price, _reference_price, filled_qty, _target_qty):
    price_field = 'long_filled_price' if side_tag == 'LONG' else 'short_filled_price'
    qty_field = 'long_filled_qty' if side_tag == 'LONG' else 'short_filled_qty'

    actual_price = filled_price if filled_price and filled_price > 0 else 0.0
    actual_qty = filled_qty if filled_qty and filled_qty > 0 else 0.0

    stats[price_field] = actual_price
    stats[qty_field] = actual_qty

    if not stats.get('first_filled_side'):
        stats['first_filled_side'] = side_tag
        stats['filled_price'] = actual_price
        stats['filled_qty'] = actual_qty
        strangle_record_actual_direction(stats, side_tag)


def strangle_record_actual_direction(stats, side_tag):
    normalized_side = 'LONG' if side_tag == 'LONG' else 'SHORT'
    actual_direction = 'OPEN_LONG' if normalized_side == 'LONG' else 'OPEN_SHORT'
    stats['actual_filled_side'] = normalized_side
    stats['actual_filled_direction'] = actual_direction
    stats['filled_direction'] = actual_direction


def strangle_as_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in {'1', 'true', 'yes', 'y', 'on'}
    return bool(value)


def strangle_normalize_execution_type(raw_value):
    value = str(raw_value or 'EXCHANGE').strip().upper()
    if value in {'EXCHANGE', 'LOCAL', 'LOCAL_MARKET'}:
        return value
    return 'EXCHANGE'


def strangle_is_local_market(exec_type):
    return str(exec_type or '').strip().upper() == 'LOCAL_MARKET'


def strangle_side_label(side_tag):
    return (
        fi18n("ui.backend.text.strangle_long_order")
        if side_tag == 'LONG'
        else fi18n("ui.backend.text.strangle_short_order")
    )


def strangle_local_action_text(side_tag, exec_type):
    if strangle_is_local_market(exec_type):
        return fi18n('ui.backend.text.strangle_strangle_local_action_text_001') if side_tag == 'LONG' else fi18n('ui.backend.text.strangle_strangle_local_action_text_002')
    return fi18n('ui.backend.text.strangle_strangle_local_action_text_003') if side_tag == 'LONG' else fi18n('ui.backend.text.strangle_strangle_local_action_text_004')


def strangle_local_running_text(side_tag, exec_type):
    label = fi18n('ui.backend.text.strangle_long_order') if side_tag == 'LONG' else fi18n('ui.backend.text.strangle_short_order')
    if strangle_is_local_market(exec_type):
        return fi18n('ui.backend.text.strangle_strangle_local_running_text_001', {'p0': str(label)})
    return fi18n('ui.backend.text.strangle_strangle_local_running_text_002', {'p0': str(label)})


def strangle_summarize_terminal_steps(stats, is_oco):
    child_steps = stats.get('child_step_records')
    if not isinstance(child_steps, dict) or not child_steps:
        return "NONE", ""

    if not is_oco:
        return summarize_child_steps(child_steps)

    filled_steps = {
        key: step
        for key, step in child_steps.items()
        if float(step.get('actual_qty') or 0.0) > 0 and not step.get('fill_role')
    }
    if filled_steps:
        return summarize_child_steps(filled_steps)

    return "NONE", ""


def strangle_finalize_terminal_state(tasks_db, task_id, *, is_oco, failed_error, partial_error=None):
    task = tasks_db[task_id]
    stats = task.get('realtime_stats', {})
    if stats.get('fill_evidence_error'):
        task['status'], task['error'] = 'FAILED', stats['fill_evidence_error']
        return
    partial_error = partial_error or fi18n("ui.backend.text.strangle_breakout_partial_completed")
    rollup_state, banner = strangle_summarize_terminal_steps(stats, is_oco)
    actual_direction = stats.get('actual_filled_direction') or stats.get('filled_direction')
    if actual_direction:
        params = task.setdefault('params', {})
        params['actual_filled_direction'] = actual_direction
        params['filled_direction'] = actual_direction

    if rollup_state == 'FULL':
        task['status'] = 'COMPLETED'
        task.pop('error', None)
        return

    if rollup_state == 'PARTIAL':
        task['status'] = 'PARTIAL'
        task['error'] = banner or task.get('error') or partial_error
        return

    task['status'] = 'FAILED'
    if failed_error and not task.get('error'):
        task['error'] = failed_error

async def run(task_id: str, tasks_db: dict, cancel_event: asyncio.Event, **kwargs):
    adapter = None
    client = None
    local_runners = []
    long_oid = short_oid = None
    exchange_orders_settled = False

    exchange_id = kwargs.get('exchange')
    account = kwargs.get('account')
    market_type = "FUTURES"

    symbol = kwargs.get('symbol', '').strip().upper()
    quote_currency = str(kwargs.get('quote_currency') or kwargs.get('quoteCurrency') or '').strip().upper()
    full_symbol_input = build_exchange_symbol_input(
        exchange_id,
        symbol,
        quote_currency,
        hyperliquid_dex_type=kwargs.get('hyperliquid_dex_type') or kwargs.get('hyperliquidDexType'),
    )
    
    exec_type = strangle_normalize_execution_type(kwargs.get('strangleExecutionType', 'EXCHANGE'))
    order_mode = kwargs.get('orderMode', 'BY_QUOTE')
    amount_param = float(kwargs.get('amount', 0))
    raw_long_amount = kwargs.get('strangleLongAmount', amount_param)
    raw_short_amount = kwargs.get('strangleShortAmount', amount_param)
    # Use independent distances.
    raw_l = kwargs.get('strangleLongDistance')
    raw_s = kwargs.get('strangleShortDistance')

    def strangle_safe_float(v, default=0.0):
        try: return float(v)
        except: return default

    long_amount_param = strangle_safe_float(raw_long_amount, amount_param)
    short_amount_param = strangle_safe_float(raw_short_amount, amount_param)
    dist_l_param = strangle_safe_float(raw_l, 0)
    dist_s_param = strangle_safe_float(raw_s, 0)

    if long_amount_param <= 0 or short_amount_param <= 0:
        raise Exception(fi18n("ui.backend.text.strangle_both_amounts_required"))

    # Log received parameters for diagnostics.
    strangle_log(
        task_id,
        log_message('strategies_strangle.run_19', f"{raw_l}", f"{raw_s}", f"{long_amount_param}", f"{short_amount_param}"),
    )

    long_price_multiplier = 1 + Decimal(str(dist_l_param)) / 100
    short_price_multiplier = 1 - Decimal(str(dist_s_param)) / 100

    def strangle_breakout_prices(reference_price):
        reference = Decimal(str(reference_price))
        return float(reference * long_price_multiplier), float(reference * short_price_multiplier)
    
    trigger_price_input = float(kwargs.get('triggerPrice', 0))
    trigger_condition = kwargs.get('triggerCondition', '').strip()
    raw_trigger_price_ref = str(
        kwargs.get('strangleTriggerPriceRef') or kwargs.get('triggerPriceRef') or ''
    ).strip().upper()
    trigger_price_ref = raw_trigger_price_ref if raw_trigger_price_ref in ['MARK', 'LAST'] else None
    
    is_oco = strangle_as_bool(kwargs.get('strangleOCO', True))

    await feed.subscribe(exchange_id, full_symbol_input)
    
    tasks_db[task_id]['realtime_stats'] = {
        'state': 'INIT',
        'execution_type': exec_type,
        'long_price': 0,
        'short_price': 0,
        'long_status': 'PENDING',
        'short_status': 'PENDING',
        'progress_phase': 'INIT',
        'filled_qty': 0,
        'filled_price': 0,
        'first_filled_side': None,
        'actual_filled_side': None,
        'actual_filled_direction': '',
        'filled_direction': '',
        'long_filled_qty': 0,
        'short_filled_qty': 0,
        'long_target_qty': 0,
        'short_target_qty': 0,
        'current_price': 0,
        'base_price': 0,
        'child_step_records': {},
    }

    try:
        base_price = 0.0

        # Phase 1: wait for trigger
        if trigger_price_input > 0:
            if not trigger_condition: trigger_condition = '>='
            tasks_db[task_id]['status'] = 'WAITING'
            strangle_log(task_id, log_message('strategies_strangle.run_18', f"{trigger_condition}", f"{trigger_price_input}"))
            
            while not cancel_event.is_set():
                if consume_skip_builtin_activation(tasks_db[task_id]):
                    tasks_db[task_id]['status'] = 'RUNNING'
                    base_price = trigger_price_input
                    break
                current_price = await feed.get_price(exchange_id, full_symbol_input, task_id=task_id)
                tasks_db[task_id]['realtime_stats']['current_price'] = current_price
                
                temp_long, temp_short = strangle_breakout_prices(trigger_price_input)
                tasks_db[task_id]['realtime_stats']['long_price'] = temp_long
                tasks_db[task_id]['realtime_stats']['short_price'] = temp_short
                tasks_db[task_id]['realtime_stats']['base_price'] = trigger_price_input

                if current_price <= 0:
                    await asyncio.sleep(1); continue
                
                price_ok = False
                if trigger_condition == '>=': price_ok = current_price >= trigger_price_input
                else: price_ok = current_price <= trigger_price_input
                
                if price_ok:
                    strangle_log(task_id, log_message(
                        'strategies_strangle.run_17',
                        f"{current_price}",
                        f"{trigger_condition}",
                        f"{trigger_price_input}",
                    ))
                    base_price = trigger_price_input 
                    break
                
                await asyncio.sleep(0.5)
        
        else:
            strangle_log(task_id, log_message('strategies_strangle.run_16'))
            retry = 0
            while base_price <= 0 and retry < 5:
                base_price = await feed.get_price(exchange_id, full_symbol_input, task_id=task_id)
                if base_price <= 0: await asyncio.sleep(1)
                retry += 1
            
            if base_price <= 0:
                temp_adapter = None
                try:
                    temp_adapter = await get_exchange_adapter(exchange_id, account, market_type=market_type)
                    try: base_price = await temp_adapter.get_mark_price(full_symbol_input)
                    except: pass
                    if base_price <= 0:
                        try: base_price = await temp_adapter.get_rest_price(full_symbol_input)
                        except: pass
                except Exception as e:
                    strangle_log(task_id, log_message('strategies_strangle.run_15', f"{e}"))
                finally:
                    if temp_adapter: await temp_adapter.close_client()

        if cancel_event.is_set(): return
        if base_price <= 0: raise Exception(fi18n("ui.backend.text.strangle_base_price_unavailable"))

        # Phase 2: active execution
        tasks_db[task_id]['status'] = 'RUNNING'
        tasks_db[task_id]['realtime_stats']['current_price'] = base_price
        
        upper_price, lower_price = strangle_breakout_prices(base_price)

        tasks_db[task_id]['realtime_stats']['base_price'] = base_price
        tasks_db[task_id]['realtime_stats']['long_price'] = upper_price
        tasks_db[task_id]['realtime_stats']['short_price'] = lower_price
        
        strangle_log(task_id, log_message('strategies_strangle.run_14', f"{base_price}", f"{upper_price}", f"{lower_price}"))
        if exec_type == 'EXCHANGE':
            strangle_log(task_id, log_message(
                'strategies_strangle.run_13',
                f"{trigger_price_ref or log_message('strategies_strangle.run_20')}",
            ))

        adapter = await get_exchange_adapter(exchange_id, account, market_type=market_type)
        client = await adapter.init_client()
        
        info = await get_task_market_info(adapter, full_symbol_input)
        full_symbol = info['symbol']
        step_size = info['step_size']

        def build_driver_qty(amount_cfg):
            qty_coin = amount_cfg / base_price if order_mode == 'BY_QUOTE' else amount_cfg
            if qty_coin <= 0:
                raise Exception(fi18n("ui.backend.text.strangle_order_qty_must_be_positive"))

            qty_adj = float(adjust_coin_quantity(adapter, qty_coin, info))
            if qty_adj <= 0:
                raise Exception(fi18n("ui.backend.text.order_amount_below_min_unit", {"p0": step_size}))
            return qty_adj, qty_adj

        long_qty_to_order, long_qty_coin = build_driver_qty(long_amount_param)
        short_qty_to_order, short_qty_coin = build_driver_qty(short_amount_param)
        tasks_db[task_id]['realtime_stats']['long_target_qty'] = long_qty_coin
        tasks_db[task_id]['realtime_stats']['short_target_qty'] = short_qty_coin

        # Branch A: exchange-hosted orders
        if exec_type == 'EXCHANGE':
            async def settle_oco(force_cancel=False, recover_opposite=True):
                nonlocal exchange_orders_settled

                async def execute_close(side, quantity):
                    return await order_driver.execute_order(
                        exchange=adapter.exchange_id, client=client, symbol=full_symbol,
                        side='SELL' if side == 'LONG' else 'BUY', action='CLOSE',
                        amount=quantity, mode='MARKET', market_type=market_type,
                        step_size=step_size, tick_size=info['tick_size'],
                        timeout=60, timeout_behavior='CANCEL',
                        task_id=f"STR-{task_id[-6:]}_OCO_CLOSE_{side}",
                        feed_task_id=task_id, account_name=getattr(adapter, "account_name", None),
                        reference_symbol=full_symbol_input,
                    )

                await settle_exchange_oco(
                    adapter=adapter, symbol=full_symbol, info=info, task=tasks_db[task_id],
                    cancel_event=cancel_event, order_ids={'LONG': long_oid, 'SHORT': short_oid},
                    targets={'LONG': long_qty_coin, 'SHORT': short_qty_coin}, unit=symbol,
                    execute_close=execute_close, side_label=strangle_side_label,
                    log=lambda message: strangle_log(task_id, message),
                    poll_price=lambda: feed.get_price(exchange_id, full_symbol_input, task_id=task_id),
                    force_cancel=force_cancel, recover_opposite=recover_opposite,
                )
                exchange_orders_settled = True
            
            try:
                if cancel_event.is_set():
                    return
                long_oid = await submit_prepared_order(
                    adapter.place_stop_order,
                    full_symbol,
                    'BUY',
                    long_qty_to_order,
                    upper_price,
                    trigger_price_ref=trigger_price_ref,
                )
                strangle_log(task_id, log_message('strategies_strangle.run_12', f"{long_oid}"))
                if not cancel_event.is_set():
                    short_oid = await submit_prepared_order(
                        adapter.place_stop_order,
                        full_symbol,
                        'SELL',
                        short_qty_to_order,
                        lower_price,
                        trigger_price_ref=trigger_price_ref,
                    )
                    strangle_log(task_id, log_message('strategies_strangle.run_11', f"{short_oid}"))
            
            except Exception as e:
                raw_err = str(e)
                err_msg = raw_err
                err_log_msg = raw_err

                # Map common rejection codes: Bybit 110092 and Binance -2021.
                is_trigger_error = False
                if "110092" in raw_err or "expect Rising" in raw_err or "expect Falling" in raw_err:
                    err_msg = fi18n("ui.backend.text.strangle_trigger_price_crossed_market")
                    err_log_msg = fi18n('ui.backend.text.strangle_trigger_price_crossed_market')
                    is_trigger_error = True
                elif "2021" in raw_err or "immediately trigger" in raw_err:
                    err_msg = fi18n("ui.backend.text.strangle_trigger_price_crossed_market")
                    err_log_msg = fi18n('ui.backend.text.strangle_trigger_price_crossed_market')
                    is_trigger_error = True

                strangle_log(task_id, log_message('strategies_strangle.run_10', f"{err_log_msg}"))
                await settle_oco(force_cancel=True, recover_opposite=is_oco)
                if isinstance(e, FillEvidenceError):
                    e.fail_task(tasks_db[task_id])
                    return
                stats = tasks_db[task_id]['realtime_stats']
                stats['short_status' if long_oid else 'long_status'] = 'FAILED'
                tasks_db[task_id]['status'] = 'PARTIAL' if stats.get('filled_qty') else 'FAILED'
                
                if is_trigger_error:
                    tasks_db[task_id]['error'] = fi18n("ui.backend.text.strangle_place_order_failed_with_reason", {"p0": err_msg})
                elif any(x in raw_err for x in ["1026", "1029", "Trigger.Price"]):
                    tasks_db[task_id]['error'] = fi18n("ui.backend.text.strangle_price_out_of_range_or_invalid")
                elif "not implemented" in raw_err.lower():
                    tasks_db[task_id]['error'] = fi18n("ui.backend.text.strangle_api_trigger_order_unsupported")
                else:
                    tasks_db[task_id]['error'] = fi18n("ui.backend.text.strangle_place_order_exception", {"p0": raw_err})
                return

            if is_oco:
                await settle_oco()
                stats = tasks_db[task_id]['realtime_stats']
                if cancel_event.is_set() and not stats.get('filled_qty'):
                    tasks_db[task_id]['status'] = 'CANCELLED'
                else:
                    strangle_finalize_terminal_state(
                        tasks_db, task_id, is_oco=True,
                        failed_error=fi18n("ui.backend.text.strangle_breakout_failed_both_unfilled"),
                    )
                return

            last_long_status = None
            last_short_status = None
            
            while not cancel_event.is_set():
                current_price = await feed.get_price(exchange_id, full_symbol_input, task_id=task_id)
                tasks_db[task_id]['realtime_stats']['current_price'] = current_price

                try:
                    l_stat = await query_exchange_conditional_status(adapter, full_symbol, long_oid, market_info=info)
                    s_stat = await query_exchange_conditional_status(adapter, full_symbol, short_oid, market_info=info)
                except FillEvidenceError:
                    await settle_oco(force_cancel=True, recover_opposite=False)
                    strangle_finalize_terminal_state(
                        tasks_db, task_id, is_oco=False,
                        failed_error=fi18n("ui.backend.text.strangle_breakout_failed_target_not_reached"),
                    )
                    return
                current_long_status = l_stat['normalized_status']
                current_short_status = s_stat['normalized_status']
                long_filled_qty_actual = float(l_stat.get('filled_qty') or 0.0)
                short_filled_qty_actual = float(s_stat.get('filled_qty') or 0.0)
                effective_long_status = current_long_status
                effective_short_status = current_short_status
                if current_long_status == 'FILLED' and long_filled_qty_actual > 0:
                    effective_long_status = 'FILLED'
                elif current_long_status == 'FILLED':
                    effective_long_status = 'FAILED'
                elif current_long_status in ['CANCELLED', 'FAILED'] and long_filled_qty_actual > 0:
                    effective_long_status = 'PARTIAL'
                if current_short_status == 'FILLED' and short_filled_qty_actual > 0:
                    effective_short_status = 'FILLED'
                elif current_short_status == 'FILLED':
                    effective_short_status = 'FAILED'
                elif current_short_status in ['CANCELLED', 'FAILED'] and short_filled_qty_actual > 0:
                    effective_short_status = 'PARTIAL'

                if current_long_status != last_long_status:
                    strangle_log(
                        task_id,
                        log_message(
                            'strategies_strangle.run_09',
                            f"{last_long_status or '-'}",
                            f"{current_long_status}",
                            f"{l_stat.get('raw_status')}",
                            f"{l_stat.get('child_order_id') or '-'}",
                        ),
                    )
                    last_long_status = current_long_status

                if current_short_status != last_short_status:
                    strangle_log(
                        task_id,
                        log_message(
                            'strategies_strangle.run_08',
                            f"{last_short_status or '-'}",
                            f"{current_short_status}",
                            f"{s_stat.get('raw_status')}",
                            f"{s_stat.get('child_order_id') or '-'}",
                        ),
                    )
                    last_short_status = current_short_status
                
                if effective_long_status in ['FILLED', 'PARTIAL'] and tasks_db[task_id]['realtime_stats']['long_status'] not in ['FILLED', 'PARTIAL']:
                    strangle_record_fill(
                        tasks_db[task_id]['realtime_stats'],
                        'LONG',
                        l_stat.get('avg_price', 0),
                        upper_price,
                        long_filled_qty_actual,
                        long_qty_coin,
                    )
                if effective_long_status in ['FILLED', 'PARTIAL']:
                    upsert_child_step(
                        tasks_db[task_id]['realtime_stats']['child_step_records'],
                        'LONG',
                        label=strangle_side_label('LONG'),
                        actual_qty=long_filled_qty_actual,
                        target_qty=long_qty_coin,
                        unit=symbol,
                        state='FULL' if effective_long_status == 'FILLED' else 'PARTIAL',
                    )
                elif current_long_status in ['CANCELLED', 'FAILED']:
                    upsert_child_step(
                        tasks_db[task_id]['realtime_stats']['child_step_records'],
                        'LONG',
                        label=strangle_side_label('LONG'),
                        actual_qty=long_filled_qty_actual,
                        target_qty=long_qty_coin,
                        unit=symbol,
                        state='NONE',
                    )
                    
                if effective_short_status in ['FILLED', 'PARTIAL'] and tasks_db[task_id]['realtime_stats']['short_status'] not in ['FILLED', 'PARTIAL']:
                    strangle_record_fill(
                        tasks_db[task_id]['realtime_stats'],
                        'SHORT',
                        s_stat.get('avg_price', 0),
                        lower_price,
                        short_filled_qty_actual,
                        short_qty_coin,
                    )
                if effective_short_status in ['FILLED', 'PARTIAL']:
                    upsert_child_step(
                        tasks_db[task_id]['realtime_stats']['child_step_records'],
                        'SHORT',
                        label=strangle_side_label('SHORT'),
                        actual_qty=short_filled_qty_actual,
                        target_qty=short_qty_coin,
                        unit=symbol,
                        state='FULL' if effective_short_status == 'FILLED' else 'PARTIAL',
                    )
                elif current_short_status in ['CANCELLED', 'FAILED']:
                    upsert_child_step(
                        tasks_db[task_id]['realtime_stats']['child_step_records'],
                        'SHORT',
                        label=strangle_side_label('SHORT'),
                        actual_qty=short_filled_qty_actual,
                        target_qty=short_qty_coin,
                        unit=symbol,
                        state='NONE',
                    )

                tasks_db[task_id]['realtime_stats']['long_status'] = 'PENDING' if effective_long_status == 'WAITING' else effective_long_status
                tasks_db[task_id]['realtime_stats']['short_status'] = 'PENDING' if effective_short_status == 'WAITING' else effective_short_status
                
                long_terminal = effective_long_status in ['FILLED', 'PARTIAL', 'CANCELLED', 'FAILED']
                short_terminal = effective_short_status in ['FILLED', 'PARTIAL', 'CANCELLED', 'FAILED']
                both_done = long_terminal and short_terminal

                unexpected_long_cancelled = current_long_status == 'CANCELLED'
                unexpected_short_cancelled = current_short_status == 'CANCELLED'

                if unexpected_long_cancelled or unexpected_short_cancelled:
                    cancelled_side = 'LONG' if unexpected_long_cancelled else 'SHORT'
                    cancelled_label = strangle_side_label(cancelled_side)
                    cancelled_log_label = fi18n('ui.backend.text.strangle_long_order') if cancelled_side == 'LONG' else fi18n('ui.backend.text.strangle_short_order')
                    await settle_oco(force_cancel=True, recover_opposite=False)
                    if tasks_db[task_id]['realtime_stats'].get('filled_qty'):
                        tasks_db[task_id]['status'] = 'PARTIAL'
                        tasks_db[task_id]['error'] = fi18n(
                            "ui.backend.text.strangle_breakout_partial_exchange_side_cancelled",
                            {"p0": cancelled_label},
                        )
                    else:
                        tasks_db[task_id]['status'] = 'FAILED'
                        tasks_db[task_id]['error'] = fi18n(
                            "ui.backend.text.strangle_breakout_failed_exchange_side_cancelled",
                            {"p0": cancelled_label},
                        )
                        strangle_log(task_id, log_message('strategies_strangle.run_07', f"{cancelled_log_label}"))
                    break

                if current_long_status == 'FAILED' or current_short_status == 'FAILED':
                    await settle_oco(force_cancel=True, recover_opposite=False)
                    if tasks_db[task_id]['realtime_stats'].get('filled_qty'):
                        tasks_db[task_id]['status'] = 'PARTIAL'
                        tasks_db[task_id]['error'] = fi18n("ui.backend.text.strangle_breakout_partial_exchange_conditional_failed")
                    else:
                        tasks_db[task_id]['status'] = 'FAILED'
                        tasks_db[task_id]['error'] = fi18n("ui.backend.text.strangle_breakout_failed_exchange_conditional_failed")
                        strangle_log(task_id, log_message('strategies_strangle.run_06'))
                    break
                
                if both_done:
                    exchange_orders_settled = True
                    stats = tasks_db[task_id]['realtime_stats']
                    if effective_long_status in ['FILLED', 'PARTIAL'] and not stats.get('long_filled_qty'):
                        strangle_record_fill(
                            stats,
                            'LONG',
                            l_stat.get('avg_price', 0),
                            upper_price,
                            long_filled_qty_actual,
                            long_qty_coin,
                        )
                    if effective_short_status in ['FILLED', 'PARTIAL'] and not stats.get('short_filled_qty'):
                        strangle_record_fill(
                            stats,
                            'SHORT',
                            s_stat.get('avg_price', 0),
                            lower_price,
                            short_filled_qty_actual,
                            short_qty_coin,
                        )

                    if not stats.get('first_filled_side'):
                        if effective_long_status in ['FILLED', 'PARTIAL']:
                            stats['first_filled_side'] = 'LONG'
                            stats['filled_price'] = stats.get('long_filled_price') or 0.0
                            stats['filled_qty'] = stats.get('long_filled_qty') or 0.0
                            strangle_record_actual_direction(stats, 'LONG')
                        elif effective_short_status in ['FILLED', 'PARTIAL']:
                            stats['first_filled_side'] = 'SHORT'
                            stats['filled_price'] = stats.get('short_filled_price') or 0.0
                            stats['filled_qty'] = stats.get('short_filled_qty') or 0.0
                            strangle_record_actual_direction(stats, 'SHORT')

                    failed_error = fi18n("ui.backend.text.strangle_breakout_failed_both_unfilled")
                    if current_long_status == 'FAILED' or current_short_status == 'FAILED':
                        failed_error = fi18n("ui.backend.text.strangle_breakout_failed_exchange_conditional_failed")
                    strangle_finalize_terminal_state(
                        tasks_db,
                        task_id,
                        is_oco=is_oco,
                        failed_error=failed_error,
                    )
                    break
                
                await asyncio.sleep(1.0)

        # Branch B: local monitoring
        else:
            long_triggered = False
            short_triggered = False
            
            while not cancel_event.is_set():
                current_price = await feed.get_price(exchange_id, full_symbol_input, task_id=task_id)
                tasks_db[task_id]['realtime_stats']['current_price'] = current_price
                if current_price <= 0: await asyncio.sleep(1); continue
                
                # Chase long.
                if not long_triggered and current_price >= float(upper_price):
                    if is_oco and short_triggered: pass
                    else:
                        strangle_log(
                            task_id,
                            log_message(
                                'strategies_strangle.run_03',
                                f"{strangle_local_action_text('LONG', exec_type)}",
                                f"{current_price}",
                                f"{upper_price}",
                            ),
                        )
                        long_triggered = True
                        qty = long_amount_param
                        mode = order_mode
                        
                        local_runners.append(asyncio.create_task(
                            strangle_local_execute(
                                task_id,
                                adapter,
                                client,
                                full_symbol,
                                'BUY',
                                qty,
                                mode,
                                tasks_db,
                                'LONG',
                                market_type,
                                exec_type,
                                current_price,
                            )
                        ))

                # Chase short.
                if not short_triggered and current_price <= float(lower_price):
                    if is_oco and long_triggered: pass
                    else:
                        strangle_log(
                            task_id,
                            log_message(
                                'strategies_strangle.run_02',
                                f"{strangle_local_action_text('SHORT', exec_type)}",
                                f"{current_price}",
                                f"{lower_price}",
                            ),
                        )
                        short_triggered = True
                        qty = short_amount_param
                        mode = order_mode
                        
                        local_runners.append(asyncio.create_task(
                            strangle_local_execute(
                                task_id,
                                adapter,
                                client,
                                full_symbol,
                                'SELL',
                                qty,
                                mode,
                                tasks_db,
                                'SHORT',
                                market_type,
                                exec_type,
                                current_price,
                            )
                        ))
                
                if is_oco:
                    if long_triggered and tasks_db[task_id]['realtime_stats']['short_status'] == 'PENDING':
                        tasks_db[task_id]['realtime_stats']['short_status'] = 'CANCELLED'
                        upsert_child_step(
                            tasks_db[task_id]['realtime_stats']['child_step_records'],
                            'SHORT',
                            label=strangle_side_label('SHORT'),
                            actual_qty=0.0,
                            target_qty=short_qty_coin,
                            unit=symbol,
                            state='NONE',
                        )
                    if short_triggered and tasks_db[task_id]['realtime_stats']['long_status'] == 'PENDING':
                        tasks_db[task_id]['realtime_stats']['long_status'] = 'CANCELLED'
                        upsert_child_step(
                            tasks_db[task_id]['realtime_stats']['child_step_records'],
                            'LONG',
                            label=strangle_side_label('LONG'),
                            actual_qty=0.0,
                            target_qty=long_qty_coin,
                            unit=symbol,
                            state='NONE',
                        )
                
                l_fin = tasks_db[task_id]['realtime_stats']['long_status'] in ['FILLED', 'PARTIAL', 'CANCELLED', 'FAILED']
                s_fin = tasks_db[task_id]['realtime_stats']['short_status'] in ['FILLED', 'PARTIAL', 'CANCELLED', 'FAILED']
                
                if l_fin and s_fin:
                    await asyncio.sleep(1)
                    strangle_finalize_terminal_state(
                        tasks_db,
                        task_id,
                        is_oco=is_oco,
                        failed_error=fi18n("ui.backend.text.strangle_breakout_failed_target_not_reached"),
                    )
                    break
                await asyncio.sleep(0.05)

    except FillEvidenceError as e:
        if (long_oid or short_oid) and not exchange_orders_settled:
            await settle_oco(force_cancel=True, recover_opposite=is_oco)
        stats = tasks_db[task_id]['realtime_stats']
        confirmed = {key: stats[key] for key in ('filled_qty', 'filled_price', 'avg_price') if stats.get(key)}
        e.fail_task(tasks_db[task_id])
        stats.update(confirmed)
    except Exception as e:
        traceback.print_exc()
        if (long_oid or short_oid) and not exchange_orders_settled:
            await settle_oco(force_cancel=True, recover_opposite=is_oco)
        tasks_db[task_id]['status'] = (
            'PARTIAL' if tasks_db[task_id]['realtime_stats'].get('filled_qty') else 'FAILED'
        )
        tasks_db[task_id]['error'] = str(e)
    finally:
        try:
            if local_runners:
                await asyncio.gather(*local_runners, return_exceptions=True)
            if not exchange_orders_settled and (long_oid or short_oid) and cancel_event.is_set():
                await settle_oco(force_cancel=True, recover_opposite=is_oco)
                if tasks_db[task_id]['realtime_stats'].get('filled_qty'):
                    strangle_finalize_terminal_state(
                        tasks_db, task_id, is_oco=is_oco,
                        failed_error=fi18n("ui.backend.text.strangle_breakout_failed_both_unfilled"),
                    )
        finally:
            await feed.unsubscribe(exchange_id, full_symbol_input)
            if adapter:
                await adapter.close_client()

async def strangle_local_execute(
    task_id, adapter, client, full_symbol, side, amount, mode, tasks_db, side_tag, market_type, exec_type, trigger_price,
):
    field = 'long_status' if side_tag == 'LONG' else 'short_status'
    tasks_db[task_id]['realtime_stats'][field] = 'RUNNING'
    try:
        info = await get_task_market_info(adapter, full_symbol)
        step_size = info['step_size']
        tick_size = info['tick_size']
        qty_unit = extract_fill_qty_unit(full_symbol)
        driver_mode = 'MARKET' if strangle_is_local_market(exec_type) else 'LIMIT_CHASE'

        qty_driver = amount
        price = trigger_price
        if mode == 'BY_QUOTE':
            price = await adapter.get_mark_price(full_symbol)
            qty_driver = amount / price
        target_build = build_fill_target(
            adapter,
            qty_driver,
            exchange_id=adapter.exchange_id,
            market_type="FUTURES",
            action="OPEN",
            market_info=info,
            reference_price=price,
        )
        qty_driver = float(target_build.get('target_coin_qty') or 0.0)
        target_qty_field = 'long_target_qty' if side_tag == 'LONG' else 'short_target_qty'
        tasks_db[task_id]['realtime_stats'][target_qty_field] = qty_driver
        strangle_log(task_id, build_fill_target_log_message(qty_driver, qty_unit))
        if qty_driver <= 0:
            if not target_build.get('min_notional_ok', True):
                raise Exception(fi18n("ui.backend.text.order_amount_below_exchange_min"))
            raise Exception(fi18n("ui.backend.text.order_amount_below_min_unit", {"p0": step_size}))
        
        execution_result = await order_driver.execute_order(
            exchange=adapter.exchange_id, client=client, symbol=full_symbol, side=side, action="OPEN",
            amount=qty_driver, mode=driver_mode, market_type=market_type,
            timeout=60, timeout_behavior='CANCEL',
            step_size=step_size, tick_size=tick_size, task_id=f"STRANGLE-{task_id[-6:]}_{side_tag}",
            chase_interval=1.0, reference_price=price,
            feed_task_id=task_id,
            account_name=getattr(adapter, "account_name", None),
            reference_symbol=full_symbol,
        )
        filled, avg = execution_result
        execution_identity = 'taker' if strangle_is_local_market(exec_type) else 'maker'
        fill_state = classify_fill_completion(adapter, filled, qty_driver, market_info=info)
        strangle_log(task_id, build_fill_completion_log_message(filled, qty_driver, fill_state, qty_unit))
        if fill_state in ['FULL', 'PARTIAL']:
            tasks_db[task_id]['realtime_stats'][field] = 'FILLED' if fill_state == 'FULL' else 'PARTIAL'
            upsert_child_step(
                tasks_db[task_id]['realtime_stats']['child_step_records'],
                side_tag,
                label=strangle_side_label(side_tag),
                actual_qty=filled,
                target_qty=qty_driver,
                unit=full_symbol.split('/')[0].strip().upper(),
                state=fill_state,
            )
            child_record = tasks_db[task_id]['realtime_stats']['child_step_records'].get(side_tag)
            if isinstance(child_record, dict):
                child_record['execution_identity'] = execution_identity
            tasks_db[task_id]['realtime_stats']['execution_identity'] = execution_identity
            strangle_record_fill(
                tasks_db[task_id]['realtime_stats'],
                side_tag,
                avg,
                avg,
                filled,
                filled,
            )
            if fill_state == 'PARTIAL':
                tasks_db[task_id]['error'] = tasks_db[task_id].get('error') or fi18n(
                    "ui.backend.text.strangle_local_partial_filled",
                    {"p0": strangle_side_label(side_tag)},
                )
        else: 
            tasks_db[task_id]['realtime_stats'][field] = 'CANCELLED'
            upsert_child_step(
                tasks_db[task_id]['realtime_stats']['child_step_records'],
                side_tag,
                label=strangle_side_label(side_tag),
                actual_qty=0.0,
                target_qty=qty_driver,
                unit=full_symbol.split('/')[0].strip().upper(),
                state='NONE',
            )
    except FillEvidenceError as e:
        stats = tasks_db[task_id]['realtime_stats']
        stats[field] = 'FAILED'
        stats['fill_evidence_error'] = str(e)
        strangle_record_fill(stats, side_tag, e.average, 0, e.quantity, 0)
        e.fail_task(tasks_db[task_id])
    except Exception as e:
        strangle_log(task_id, f"Local Exec Error: {e}")
        tasks_db[task_id]['realtime_stats'][field] = 'FAILED'
        err_msg = str(e)
        if frontend_i18n_key(err_msg):
            tasks_db[task_id]['error'] = err_msg
        elif "4164" in err_msg or "notional" in err_msg.lower():
            tasks_db[task_id]['error'] = fi18n("ui.backend.text.strangle_local_order_notional_below_min")
        else:
            error_prefix = (
                fi18n("ui.backend.text.strangle_local_market_exec")
                if strangle_is_local_market(exec_type)
                else fi18n("ui.backend.text.strangle_local_chase_exec")
            )
            tasks_db[task_id]['error'] = fi18n(
                "ui.backend.text.strangle_local_exec_exception",
                {"p0": error_prefix, "p1": err_msg},
            )
