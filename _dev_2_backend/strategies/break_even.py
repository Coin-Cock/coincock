# strategies/break_even.py | V4.7 - reduceOnly handling
from main_app.log_text import log_message
import asyncio
from strategies.market_rules import get_task_market_info, prepare_exchange_market_rules as prepare_market_rules
from strategies.order_submission import submit_prepared_order
import traceback
import math
from functools import partial
from exchanges.core.fill_progress import publish_cumulative_fill, publish_fill_progress
from datetime import datetime
from exchanges.core.symbol_input import build_exchange_symbol_input
from market_feed import feed
import order_driver
from decimal import Decimal, getcontext, ROUND_CEILING, ROUND_FLOOR
from exchanges.utils import get_exchange_adapter, fmt_price, adjust_quantity, dlog, format_log_time_utc
from exchanges.quantity import adjust_coin_quantity
from methods.method_fill_target import (
    build_fill_completion_log_message,
    build_fill_target,
    build_fill_target_log_message,
    classify_fill_completion,
    extract_fill_qty_unit,
)
from strategies.exchange_conditional_runtime import query_exchange_conditional_status, normalize_exchange_conditional_status, update_exchange_task_status
from exchanges.fill_confirmation import FillEvidenceError
from methods.method_cancel_confirmation import confirm_order_cancel
from main_modules.module_limit_chase_settings import get_limit_chase_policy
from main_app.frontend_i18n import frontend_i18n as fi18n
from methods.method_fill_completion import has_reached_fill_target

getcontext().prec = 50 

def break_even_log(task_id, msg):
    t = format_log_time_utc(include_milliseconds=False)
    print(f"[{t}] [BE-{task_id[-6:]}] {msg}")


def break_even_fail(task_id, tasks_db, error_msg, log_msg=None):
    tasks_db[task_id]['status'] = 'FAILED'
    tasks_db[task_id]['error'] = error_msg
    break_even_log(task_id, log_msg or error_msg)


def break_even_fmt_qty(value):
    try:
        text = format(Decimal(str(value)), "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return text or "0"
    except Exception:
        return str(value)


def break_even_fmt_price(value):
    try:
        text = format(Decimal(str(value)), "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return text or "0"
    except Exception:
        return str(value)

def break_even_is_price_worse_than_hard_stop(close_side, current_price, target_hard_stop):
    if close_side == 'LONG':
        return current_price < target_hard_stop
    return current_price > target_hard_stop


def break_even_is_price_better_than_hard_stop(close_side, current_price, target_hard_stop):
    if close_side == 'LONG':
        return current_price > target_hard_stop
    return current_price < target_hard_stop

async def run(task_id: str, tasks_db: dict, cancel_event: asyncio.Event, **kwargs):
    adapter = None
    client = None

    exchange_id = kwargs.get('exchange')
    account = kwargs.get('account')
    market_type = str(kwargs.get('marketType') or kwargs.get('market_type') or 'FUTURES').strip().upper()
    if market_type not in {'FUTURES', 'SPOT'}:
        market_type = 'FUTURES'

    symbol = kwargs.get('symbol', '').strip().upper()
    qty_unit = extract_fill_qty_unit(symbol)
    quote_currency = str(kwargs.get('quote_currency') or kwargs.get('quoteCurrency') or '').strip().upper()
    full_symbol_input = build_exchange_symbol_input(
        exchange_id,
        symbol,
        quote_currency,
        hyperliquid_dex_type=kwargs.get('hyperliquid_dex_type') or kwargs.get('hyperliquidDexType'),
        market_type=market_type,
    )
    
    close_side = kwargs.get('closeSide', 'LONG')
    if market_type == 'SPOT':
        close_side = 'LONG'
    execution_type = str(kwargs.get('executionType', 'MARKET_MONITOR')).strip().upper()
    is_post_only = execution_type == 'LIMIT_EXCHANGE_PO'
    is_exchange_execution = execution_type in {'MARKET_EXCHANGE', 'MARKET_EXCHANGE_MARK', 'LIMIT_EXCHANGE_PO'}
    trigger_price_ref = 'MARK' if execution_type == 'MARKET_EXCHANGE_MARK' else 'LAST'
    requested_market_type = str(kwargs.get('marketType') or kwargs.get('market_type') or 'FUTURES').strip().upper()
    if trigger_price_ref == 'MARK' and requested_market_type != 'FUTURES':
        break_even_fail(task_id, tasks_db, fi18n('ui.backend.text.break_even_mark_futures_only'))
        return
    if exchange_id == 'hyperliquid' and execution_type == 'MARKET_EXCHANGE':
        break_even_fail(task_id, tasks_db, fi18n('ui.backend.text.break_even_hyperliquid_mark_only'))
        return
    
    trigger_type = str(kwargs.get('triggerType', 'ROI') or 'ROI').strip().upper()
    if is_post_only and trigger_type != 'RECOVERY_CLOSE':
        break_even_fail(task_id, tasks_db, fi18n('ui.backend.text.break_even_po_recovery_only'))
        return
    trigger_roi = float(kwargs.get('triggerRoi', 0)) / 100.0
    
    premium_rate = float(kwargs.get('premiumRate', 0.05)) / 100.0
    if market_type == 'SPOT':
        entry_price = float(kwargs.get('spotCostPrice') or kwargs.get('spot_cost_price') or kwargs.get('entryPrice', 0))
    else:
        entry_price = float(kwargs.get('entryPrice', 0))
    
    amount_type = kwargs.get('amountType', 'COIN')
    amount_val = float(kwargs.get('amount', 0))

    async def read_current_price():
        if is_exchange_execution:
            return await feed.get_price_by_type(
                exchange_id, full_symbol_input, task_id=task_id,
                price_type=trigger_price_ref, market_type=market_type,
            )
        return await feed.get_price(exchange_id, full_symbol_input, task_id=task_id)

    await feed.subscribe(
        exchange_id, full_symbol_input, task_id=task_id, market_type=market_type,
        price_type=trigger_price_ref if is_exchange_execution else None,
    )
    
    if entry_price <= 0:
        break_even_fail(
            task_id,
            tasks_db,
            fi18n("ui.backend.text.break_even_invalid_entry_price"),
            fi18n('ui.backend.text.break_even_run_001', {'p0': str(entry_price)}),
        )
        return

    # 1. Precalculate the hard-stop price.
    target_hard_stop = 0.0
    if close_side == 'LONG':
        target_hard_stop = entry_price * (1 + premium_rate) 
    else:
        target_hard_stop = entry_price * (1 - premium_rate)

    # 2. Precalculate the target ROI trigger price.
    target_trigger_price = 0.0
    if close_side == 'LONG':
        target_trigger_price = entry_price * (1 + trigger_roi)
    else:
        target_trigger_price = entry_price * (1 - trigger_roi)

    is_recovery_close = trigger_type == 'RECOVERY_CLOSE'
    action_text = (
        fi18n("ui.backend.text.break_even_action_recovery_close")
        if is_recovery_close
        else fi18n("ui.backend.text.break_even_action_stop_loss")
    )
    action_log_text = fi18n('ui.backend.text.break_even_action_recovery_close') if is_recovery_close else fi18n('ui.backend.text.break_even_action_stop_loss')
    exchange_order_text = fi18n('ui.backend.text.break_even_run_002') if is_post_only else fi18n('ui.backend.text.break_even_run_003') if is_recovery_close else fi18n('ui.backend.text.break_even_run_004')

    # 3. Validate risk limits before starting.
    current_check_price = await read_current_price()
    if current_check_price <= 0:
        break_even_log(task_id, log_message('strategies_break_even.run_19'))
        for _ in range(5):
            await asyncio.sleep(1)
            current_check_price = await read_current_price()
            if current_check_price > 0: break
    
    if current_check_price > 0:
        if trigger_type == 'IMMEDIATE':
            if break_even_is_price_worse_than_hard_stop(close_side, current_check_price, target_hard_stop):
                break_even_fail(
                    task_id,
                    tasks_db,
                    fi18n("ui.backend.text.break_even_immediate_worse_than_floor"),
                    (
                        fi18n('ui.backend.text.break_even_run_006', {'p0': str(close_side), 'p1': str(current_check_price), 'p2': str(target_hard_stop), 'p3': format(premium_rate * 100, f'.4f')})
                    ),
                )
                return

        if trigger_type == 'RECOVERY_CLOSE':
            if break_even_is_price_better_than_hard_stop(close_side, current_check_price, target_hard_stop):
                break_even_fail(
                    task_id,
                    tasks_db,
                    fi18n("ui.backend.text.break_even_recovery_better_than_floor"),
                    (
                        fi18n('ui.backend.text.break_even_run_007', {'p0': str(close_side), 'p1': str(current_check_price), 'p2': str(target_hard_stop), 'p3': format(premium_rate * 100, f'.4f')})
                    ),
                )
                return

        if trigger_type == 'ROI':
            is_bad_logic = False
            if close_side == 'LONG' and target_trigger_price <= target_hard_stop:
                is_bad_logic = True 
            elif close_side == 'SHORT' and target_trigger_price >= target_hard_stop:
                is_bad_logic = True 
            
            if is_bad_logic:
                break_even_fail(
                    task_id,
                    tasks_db,
                    fi18n("ui.backend.text.break_even_trigger_roi_below_premium"),
                    (
                        fi18n('ui.backend.text.break_even_run_008', {'p0': str(close_side), 'p1': format(trigger_roi * 100, f'.4f'), 'p2': format(premium_rate * 100, f'.4f'), 'p3': str(target_trigger_price), 'p4': str(target_hard_stop)})
                    ),
                )
                return

    tasks_db[task_id]['realtime_stats'] = {
        'current_price': current_check_price,
        'state': 'WAITING_TRIGGER',
        'trigger_price': target_hard_stop if is_recovery_close else target_trigger_price,
        'target_stop_price': target_hard_stop,
        'target_qty': 0.0,
        'filled_qty': 0.0,
        'filled_price': None,
        'avg_price': None,
        'extreme_price': None,
        'dynamic_stop': None
    }

    break_even_log(task_id, log_message('strategies_break_even.run_18', f"{entry_price}", f"{target_hard_stop}"))

    created_order_id = None

    try:
        # Phase 1: wait for activation
        activation_hit = False
        
        if trigger_type in {'IMMEDIATE', 'RECOVERY_CLOSE'}:
            activation_hit = True
        else:
            while not cancel_event.is_set():
                current_price = await read_current_price()
                tasks_db[task_id]['realtime_stats']['current_price'] = current_price
                
                if current_price <= 0:
                    await asyncio.sleep(1)
                    continue

                if close_side == 'LONG':
                    if current_price >= target_trigger_price: activation_hit = True
                else:
                    if current_price <= target_trigger_price: activation_hit = True
                
                if activation_hit:
                    break_even_log(task_id, log_message('strategies_break_even.run_17', f"{current_price}"))
                    break
                
                await asyncio.sleep(0.5)
        
        if cancel_event.is_set(): return

        # Phase 2: select execution mode
        adapter = await get_exchange_adapter(exchange_id, account, market_type=market_type)
        client = await adapter.init_client()

        # Branch A: exchange-hosted orders
        if is_exchange_execution:
            tasks_db[task_id]['realtime_stats']['state'] = 'ORDER_PLACED'
            tasks_db[task_id]['status'] = 'RUNNING'
            
            order_side = 'SELL' if close_side == 'LONG' else 'BUY'
            
            info = await get_task_market_info(adapter, full_symbol_input)
            full_symbol = info['symbol']
            step_size = info['step_size']
            
            qty_to_order = 0.0
            qty_price = 0.0
            if amount_type == 'U':
                qty_price = await adapter.get_mark_price(full_symbol)
                if qty_price <= 0: qty_price = await adapter.get_rest_price(full_symbol)
                qty_to_order = amount_val / qty_price
            else:
                qty_to_order = amount_val

            qty_to_order = float(adjust_coin_quantity(adapter, qty_to_order, info))
            if is_post_only:
                tasks_db[task_id]['realtime_stats']['target_qty'] = qty_to_order
            if qty_to_order <= 0:
                raise Exception(fi18n("ui.backend.text.order_amount_below_min_unit", {"p0": step_size}))
            
            try:
                if is_post_only:
                    tick = Decimal(str(info['tick_size']))
                    rounding = ROUND_CEILING if close_side == 'LONG' else ROUND_FLOOR
                    limit_price = float((Decimal(str(target_hard_stop)) / tick).to_integral_value(rounding=rounding) * tick)
                    tasks_db[task_id]['realtime_stats']['price_target'] = limit_price
                    created_order_id = await submit_prepared_order(adapter.place_limit_common, 
                        full_symbol, order_side, qty_to_order, limit_price,
                        action='CLOSE', postOnly=True,
                    )
                    tasks_db[task_id]['realtime_stats']['exchange_order_id'] = created_order_id
                    break_even_log(task_id, log_message('strategies_break_even.run_16', f"{created_order_id}", f"{limit_price}"))
                elif trigger_type == 'RECOVERY_CLOSE':
                    trigger_condition = '>=' if close_side == 'LONG' else '<='
                    created_order_id = await submit_prepared_order(adapter.place_conditional_order, 
                        full_symbol,
                        order_side,
                        qty_to_order,
                        target_hard_stop,
                        trigger_condition=trigger_condition,
                        order_type='MARKET',
                        reduce_only=True,
                        trigger_price_ref=trigger_price_ref,
                        action="CLOSE",
                    )
                    break_even_log(
                        task_id,
                        log_message('strategies_break_even.run_15', f"{created_order_id}", f"{trigger_condition}"),
                    )
                else:
                    created_order_id = await submit_prepared_order(adapter.place_stop_order, 
                        full_symbol,
                        order_side,
                        qty_to_order,
                        target_hard_stop,
                        reduce_only=True,
                        trigger_price_ref=trigger_price_ref,
                    )

                    break_even_log(task_id, log_message('strategies_break_even.run_14', f"{created_order_id}"))
            except Exception as e:
                msg = str(e)
                if "AUTO_TRIGGER_PRICE_LESS_LAST" in msg or "Trigger.Price must" in msg:
                    tasks_db[task_id]['status'] = 'FAILED'
                    tasks_db[task_id]['error'] = (
                        fi18n("ui.backend.text.break_even_recovery_order_immediate_trigger_risk")
                        if is_recovery_close
                        else fi18n("ui.backend.text.break_even_stop_order_immediate_trigger_risk")
                    )
                    return
                raise e
            
            last_exchange_status = None
            tasks_db[task_id]['status'] = 'RUNNING' if is_post_only else 'EX_WAITING'
            while not cancel_event.is_set():
                tasks_db[task_id]['realtime_stats']['current_price'] = await read_current_price()
                status_data = await query_exchange_conditional_status(
                    adapter, full_symbol, created_order_id, market_info=info,
                    conditional=not is_post_only,
                    known_quantity=tasks_db[task_id]['realtime_stats'].get('filled_qty'),
                    known_average=tasks_db[task_id]['realtime_stats'].get('filled_price'),
                )
                normalized_status = status_data.get('normalized_status')
                update_exchange_task_status(tasks_db[task_id], normalized_status, conditional=not is_post_only)
                avg_fill_price = float(status_data.get('avg_price') or 0.0)
                filled_qty = float(status_data.get('filled_qty') or 0.0)

                if filled_qty > 0:
                    live_stats = tasks_db[task_id]['realtime_stats']
                    publish_cumulative_fill(live_stats, filled_qty, avg_fill_price)
                    live_stats.update(
                        avg_price=avg_fill_price, execution_identity='maker' if is_post_only else 'taker',
                    )
                tasks_db[task_id]['realtime_stats']['exchange_order_status'] = normalized_status

                if normalized_status != last_exchange_status:
                    break_even_log(
                        task_id,
                        log_message(
                            'strategies_break_even.run_13',
                            f"{exchange_order_text}",
                            f"{last_exchange_status or '-'}",
                            f"{normalized_status}",
                            f"{status_data.get('raw_status')}",
                            f"{status_data.get('child_order_id') or '-'}",
                        ),
                    )
                    last_exchange_status = normalized_status

                if normalized_status == 'WAITING':
                    pass
                elif normalized_status == 'RUNNING':
                    pass
                elif normalized_status == 'FILLED':
                    if filled_qty <= 0:
                        tasks_db[task_id]['status'] = 'FAILED'
                        tasks_db[task_id]['error'] = fi18n("ui.backend.text.action_failed_not_filled", {"p0": action_text})
                        break_even_log(
                            task_id,
                            log_message('strategies_break_even.run_12', f"{action_log_text}"),
                        )
                        return
                    tasks_db[task_id]['realtime_stats']['filled_qty'] = filled_qty
                    tasks_db[task_id]['realtime_stats']['filled_price'] = avg_fill_price
                    tasks_db[task_id]['realtime_stats']['avg_price'] = avg_fill_price
                    tasks_db[task_id]['realtime_stats']['execution_identity'] = 'maker' if is_post_only else 'taker'
                    full = has_reached_fill_target(filled_qty, qty_to_order)
                    tasks_db[task_id]['status'] = 'COMPLETED' if full else 'PARTIAL'
                    if not full:
                        tasks_db[task_id]['error'] = fi18n("ui.backend.text.order_not_fully_filled")
                    break_even_log(task_id, log_message(
                        'strategies_break_even.run_11',
                        f"{action_log_text}",
                        f"{filled_qty:g}",
                        f"{avg_fill_price:g}",
                    ))
                    return
                elif normalized_status in {'CANCELLED', 'FAILED'}:
                    if has_reached_fill_target(filled_qty, qty_to_order):
                        tasks_db[task_id]['realtime_stats'].update(
                            filled_qty=filled_qty, filled_price=avg_fill_price,
                            avg_price=avg_fill_price, execution_identity='maker' if is_post_only else 'taker',
                        )
                        tasks_db[task_id]['status'] = 'COMPLETED'
                        return
                    if normalized_status == 'CANCELLED':
                        if filled_qty > 0:
                            tasks_db[task_id]['realtime_stats']['filled_qty'] = filled_qty
                            tasks_db[task_id]['realtime_stats']['filled_price'] = avg_fill_price
                            tasks_db[task_id]['realtime_stats']['avg_price'] = avg_fill_price
                            tasks_db[task_id]['realtime_stats']['execution_identity'] = 'maker' if is_post_only else 'taker'
                        if filled_qty > 0:
                            tasks_db[task_id]['status'] = 'PARTIAL'
                            tasks_db[task_id]['error'] = fi18n(
                                "ui.backend.text.exchange_action_external_cancel_partial",
                                {
                                    "p0": action_text,
                                    "p1": break_even_fmt_qty(filled_qty),
                                    "p2": break_even_fmt_qty(qty_to_order),
                                },
                            )
                            break_even_log(task_id, tasks_db[task_id]['error'])
                        else:
                            tasks_db[task_id]['status'] = 'FAILED'
                            tasks_db[task_id]['error'] = fi18n(
                                "ui.backend.text.exchange_action_external_cancelled",
                                {"p0": action_text},
                            )
                            break_even_log(task_id, tasks_db[task_id]['error'])
                    else:
                        if filled_qty > 0:
                            tasks_db[task_id]['realtime_stats']['filled_qty'] = filled_qty
                            tasks_db[task_id]['realtime_stats']['filled_price'] = avg_fill_price
                            tasks_db[task_id]['realtime_stats']['avg_price'] = avg_fill_price
                            tasks_db[task_id]['realtime_stats']['execution_identity'] = 'maker' if is_post_only else 'taker'
                            tasks_db[task_id]['status'] = 'PARTIAL'
                            tasks_db[task_id]['error'] = fi18n(
                                "ui.backend.text.exchange_action_partial_filled",
                                {
                                    "p0": action_text,
                                    "p1": break_even_fmt_qty(filled_qty),
                                    "p2": break_even_fmt_qty(qty_to_order),
                                },
                            )
                            break_even_log(
                                task_id,
                                log_message(
                                    'strategies_break_even.run_10',
                                    f"{action_log_text}",
                                    f"{normalized_status}",
                                    f"{filled_qty:g}",
                                    f"{qty_to_order:g}",
                                    f"{avg_fill_price:g}",
                                ),
                            )
                        else:
                            tasks_db[task_id]['status'] = 'FAILED'
                            tasks_db[task_id]['error'] = fi18n(
                                "ui.backend.text.exchange_action_conditional_failed",
                                {"p0": action_text},
                            )
                            break_even_log(task_id, tasks_db[task_id]['error'])
                    return

                await asyncio.sleep(1.0)
            return

        # Branch B: local monitoring
        else:
            is_normal_mode = execution_type.endswith('_NORMAL')
            
            if is_normal_mode:
                tasks_db[task_id]['realtime_stats']['state'] = 'MONITORING_FIXED'
            else:
                tasks_db[task_id]['realtime_stats']['state'] = 'TRACKING_PROFIT'
            
            tasks_db[task_id]['status'] = 'RUNNING'
            
            while not cancel_event.is_set():
                current_monitor_price = await read_current_price()
                if current_monitor_price is not None and 0 < current_monitor_price < float("inf"):
                    break
                await asyncio.sleep(1.0)
            if cancel_event.is_set():
                return

            effective_trigger_price = target_trigger_price
            
            if trigger_type == 'IMMEDIATE':
                effective_trigger_price = current_monitor_price
                break_even_log(task_id, log_message('strategies_break_even.run_09', f"{effective_trigger_price}"))
            elif trigger_type == 'RECOVERY_CLOSE':
                effective_trigger_price = target_hard_stop
                break_even_log(task_id, log_message('strategies_break_even.run_08', f"{effective_trigger_price}"))
            elif trigger_type == 'ROI':
                is_super_profit = False
                if close_side == 'LONG' and current_monitor_price > target_trigger_price:
                    is_super_profit = True
                elif close_side == 'SHORT' and current_monitor_price < target_trigger_price:
                    is_super_profit = True
                
                if is_super_profit:
                    break_even_log(task_id, log_message(
                        'strategies_break_even.run_07',
                        f"{current_monitor_price}",
                        f"{target_trigger_price}",
                    ))
                    effective_trigger_price = current_monitor_price

            dist = abs(effective_trigger_price - target_hard_stop)
            implied_callback_rate = 0.0
            if effective_trigger_price > 0:
                 implied_callback_rate = dist / effective_trigger_price
            
            extreme_price = current_monitor_price
            
            is_static_guard = False
            if implied_callback_rate < 0.0001:
                is_static_guard = True
            
            if trigger_type == 'RECOVERY_CLOSE':
                tasks_db[task_id]['realtime_stats']['state'] = 'MONITORING_RECOVERY_CLOSE'
                break_even_log(task_id, log_message('strategies_break_even.run_06', f"{target_hard_stop}"))
            elif is_normal_mode:
                break_even_log(task_id, log_message('strategies_break_even.run_05', f"{target_hard_stop}"))
            else:
                break_even_log(task_id, log_message(
                    'strategies_break_even.run_04',
                    f"{effective_trigger_price}",
                    f"{target_hard_stop}",
                    f"{implied_callback_rate*100:.2f}",
                ))

            # Monitoring loop
            while not cancel_event.is_set():
                current_price = await read_current_price()
                if current_price is None or not 0 < current_price < float("inf"):
                    await asyncio.sleep(1.0)
                    continue
                tasks_db[task_id]['realtime_stats']['current_price'] = current_price
                
                dynamic_stop = 0.0
                should_fire = False
                
                if close_side == 'LONG': 
                    if current_price > extreme_price: extreme_price = current_price

                    if trigger_type == 'RECOVERY_CLOSE':
                        dynamic_stop = target_hard_stop
                    elif is_normal_mode:
                        dynamic_stop = target_hard_stop
                    elif is_static_guard: 
                        dynamic_stop = target_hard_stop
                    else:
                        dynamic_stop = extreme_price * (1 - implied_callback_rate)
                        dynamic_stop = max(dynamic_stop, target_hard_stop)
                    
                    if trigger_type == 'RECOVERY_CLOSE':
                        if current_price >= dynamic_stop: should_fire = True
                    elif current_price <= dynamic_stop:
                        should_fire = True
                else:
                    if current_price < extreme_price: extreme_price = current_price

                    if trigger_type == 'RECOVERY_CLOSE':
                        dynamic_stop = target_hard_stop
                    elif is_normal_mode:
                        dynamic_stop = target_hard_stop
                    elif is_static_guard: 
                        dynamic_stop = target_hard_stop
                    else:
                        dynamic_stop = extreme_price * (1 + implied_callback_rate)
                        dynamic_stop = min(dynamic_stop, target_hard_stop)
                    
                    if trigger_type == 'RECOVERY_CLOSE':
                        if current_price <= dynamic_stop: should_fire = True
                    elif current_price >= dynamic_stop:
                        should_fire = True
                
                tasks_db[task_id]['realtime_stats']['extreme_price'] = extreme_price
                tasks_db[task_id]['realtime_stats']['dynamic_stop'] = dynamic_stop
                tasks_db[task_id]['realtime_stats']['price_target'] = dynamic_stop

                if should_fire:
                    break_even_log(task_id, log_message(
                        'strategies_break_even.run_03',
                        f"{action_log_text}",
                        f"{dynamic_stop}",
                        f"{current_price}",
                    ))
                    break

                await asyncio.sleep(1.0)
            
            if cancel_event.is_set(): return
            
            # Triggered order submission
            tasks_db[task_id]['status'] = 'SETTLING'
            
            if execution_type in ['CHASE_MONITOR', 'CHASE_NORMAL']:
                exec_method = 'CHASE'
            else:
                exec_method = 'MARKET'
            
            action_side = 'SELL' if close_side == 'LONG' else 'BUY'
            
            filled, avg_p, target_coin_qty, close_market_info, execution_identity = await break_even_execute_close_wrapper(
                adapter, client, full_symbol_input, action_side, amount_val, amount_type, exec_method, task_id, cancel_event, market_type,
                fill_update=partial(publish_fill_progress, tasks_db[task_id]['realtime_stats']),
            )

            filled_qty_float = float(filled or 0.0)
            avg_fill_price = float(avg_p or 0.0)
            tasks_db[task_id]['realtime_stats']['target_qty'] = float(target_coin_qty or 0.0)
            if exec_method == 'MARKET':
                publish_cumulative_fill(tasks_db[task_id]['realtime_stats'], filled_qty_float, avg_fill_price)
            tasks_db[task_id]['realtime_stats']['avg_price'] = avg_fill_price
            if filled_qty_float > 0 and execution_identity:
                tasks_db[task_id]['realtime_stats']['execution_identity'] = execution_identity

            if filled_qty_float <= 0:
                break_even_log(task_id, build_fill_completion_log_message(filled_qty_float, target_coin_qty, 'NONE', qty_unit, terminal_status='FAILED'))
                tasks_db[task_id]['status'] = 'FAILED'
                tasks_db[task_id]['error'] = fi18n("ui.backend.text.action_failed_not_filled", {"p0": action_text})
                break_even_log(task_id, log_message('strategies_break_even.run_02', f"{action_log_text}"))
            else:
                fill_state = classify_fill_completion(
                    adapter,
                    filled_qty_float,
                    target_coin_qty,
                    market_info=close_market_info,
                )
                if fill_state == 'FULL':
                    break_even_log(task_id, build_fill_completion_log_message(filled_qty_float, target_coin_qty, fill_state, qty_unit))
                    tasks_db[task_id]['status'] = 'COMPLETED'
                else:
                    break_even_log(task_id, build_fill_completion_log_message(filled_qty_float, target_coin_qty, fill_state, qty_unit))
                    tasks_db[task_id]['status'] = 'PARTIAL'
                    tasks_db[task_id]['error'] = fi18n(
                        "ui.backend.text.action_partial_filled",
                        {
                            "p0": action_text,
                            "p1": break_even_fmt_qty(filled_qty_float),
                            "p2": break_even_fmt_qty(target_coin_qty),
                        },
                    )
                    break_even_log(
                        task_id,
                        log_message(
                            'strategies_break_even.run_01',
                            f"{action_log_text}",
                            f"{filled_qty_float:g}",
                            f"{target_coin_qty:g}",
                            f"{avg_fill_price:g}",
                        ),
                    )

    except FillEvidenceError as e:
        e.fail_task(tasks_db[task_id])
    except Exception as e:
        tasks_db[task_id]['status'] = 'FAILED'
        tasks_db[task_id]['error'] = str(e)
        traceback.print_exc()
    finally:
        if cancel_event.is_set() and is_exchange_execution and created_order_id:
            try:
                info = await get_task_market_info(adapter, full_symbol_input)
                async def cancel_exchange_order():
                    cancel = adapter.cancel_order if is_post_only else (
                        getattr(adapter, 'cancel_conditional_order', None) or adapter.cancel_order
                    )
                    await cancel(info['symbol'], created_order_id)

                async def fetch_exchange_order():
                    stats = tasks_db[task_id]['realtime_stats']
                    result = await query_exchange_conditional_status(adapter, info['symbol'], created_order_id,
                        market_info=info, conditional=not is_post_only,
                        known_quantity=stats.get('filled_qty'), known_average=stats.get('filled_price'))
                    publish_cumulative_fill(stats, result['filled_qty'], result['avg_price'])
                    return result

                if tasks_db[task_id].get('status') == 'FAILED':
                    await cancel_exchange_order()
                else:
                    result = await confirm_order_cancel(
                        fetch_exchange_order, cancel_exchange_order,
                        lambda row: row.get('normalized_status') in {'FILLED', 'CANCELLED', 'FAILED'},
                    )
                    if result is None:
                        raise RuntimeError(fi18n('ui.backend.text.order_cancel_unconfirmed', {'order': str(created_order_id)}))
                    quantity, average = result['filled_qty'], result['avg_price']
                    tasks_db[task_id]['realtime_stats'].update(
                        filled_qty=quantity, filled_price=average, avg_price=average,
                    )
                    tasks_db[task_id]['status'] = 'COMPLETED' if has_reached_fill_target(quantity, qty_to_order) else (
                        'PARTIAL' if quantity > 0 else 'CANCELLED'
                    )
            except FillEvidenceError as e:
                e.fail_task(tasks_db[task_id])
            except Exception as stop_error:
                if tasks_db[task_id].get('status') != 'FAILED':
                    tasks_db[task_id]['status'] = 'FAILED'
                    tasks_db[task_id]['error'] = str(stop_error)

        await feed.unsubscribe(exchange_id, full_symbol_input)
        if adapter: await adapter.close_client()

async def break_even_execute_close_wrapper(adapter, client, full_symbol_input, side, amount, amount_type, exec_method, task_id, cancel_event, market_type, *, fill_update):
    info = await get_task_market_info(adapter, full_symbol_input)
    full_symbol = info['symbol']
    step_size = info['step_size']
    tick_size = info['tick_size']

    qty_to_driver = 0.0
    action = 'CLOSE'
    mode = 'BY_QUOTE' if amount_type == 'U' else 'BY_BASE'
    driver_mode = 'LIMIT_CHASE' if exec_method == 'CHASE' else 'MARKET'
    timeout, timeout_behavior = get_limit_chase_policy()

    qty_to_driver = amount
    price = 0.0
    if mode == 'BY_QUOTE' or market_type == 'SPOT':
        price = await adapter.get_mark_price(full_symbol)
        if price <= 0:
            price = await adapter.get_rest_price(full_symbol, market_type=market_type)
        if mode == 'BY_QUOTE' and price > 0:
            qty_to_driver = amount / price

    target_build = build_fill_target(
        adapter,
        qty_to_driver,
        exchange_id=adapter.exchange_id,
        market_type=market_type,
        action=action,
        market_info=info,
        reference_price=price,
    )
    qty_to_driver = float(target_build.get('target_coin_qty') or 0.0)
    dlog(f"BE-{task_id[-6:]}_BE_CLOSE", build_fill_target_log_message(qty_to_driver, extract_fill_qty_unit(full_symbol_input)))
    if qty_to_driver <= 0:
        if not target_build.get('min_size_ok', True):
            dlog(f"BE-{task_id[-6:]}_BE_CLOSE", log_message('strategies_break_even.break_even_execute_close_wrapper_03'))
            return 0.0, 0.0, 0.0, info, ""
        if not target_build.get('min_notional_ok', True):
            dlog(f"BE-{task_id[-6:]}_BE_CLOSE", log_message('strategies_break_even.break_even_execute_close_wrapper_02'))
            return 0.0, 0.0, 0.0, info, ""
        dlog(f"BE-{task_id[-6:]}_BE_CLOSE", log_message('strategies_break_even.break_even_execute_close_wrapper_01', f"{step_size}"))
        return 0.0, 0.0, 0.0, info, ""

    execution_result = await order_driver.execute_order(
        exchange=adapter.exchange_id,
        client=client,
        symbol=full_symbol,
        side=side,
        action=action,
        amount=qty_to_driver,
        mode=driver_mode,
        market_type=market_type,
        step_size=step_size,
        tick_size=tick_size,
        timeout=timeout,
        timeout_behavior=timeout_behavior,
        task_id=f"BE-{task_id[-6:]}_BE_CLOSE",
        cancel_event=cancel_event,
        reference_price=price,
        feed_task_id=task_id,
        account_name=getattr(adapter, "account_name", None),
        reference_symbol=full_symbol_input,
        fill_update=fill_update,
    )
    filled_raw, avg_price = execution_result
    execution_identity = "maker" if str(exec_method or "").strip().upper() == "CHASE" else "taker"

    if filled_raw is None:
        filled_raw = 0.0
    return filled_raw, avg_price, qty_to_driver, info, execution_identity

    
