from main_app.log_text import log_message
from exchanges.order_errors import is_insufficient_funds_error
# strategies/twap.py | V31.0 - Quote dust handling, fixed splitting and hard overspend protection
import asyncio
from strategies.market_rules import get_task_market_info, prepare_exchange_market_rules as prepare_market_rules
from exchanges.fill_confirmation import FillEvidenceError
from exchanges.chase_timing import LocalChaseTiming
from exchanges.core.fill_progress import add_priced_execution, add_priced_fill, complete_fill_average
import traceback
import math
import random
from datetime import datetime, timezone, timedelta
from decimal import Decimal, getcontext
import order_driver
from exchanges.order_recovery import wait_for_confirmations
from market_feed import feed
from market_feed_refresh import REST_REFRESH_WINDOW_SECONDS
from exchanges.core.symbol_input import build_exchange_symbol_input
from exchanges.utils import get_exchange_adapter, dlog, format_log_time_utc
from exchanges.quantity import adjust_coin_quantity_dec, get_driver_unit
from main_app.frontend_i18n import frontend_i18n as fi18n
from methods.method_fill_target import build_min_order_block_error, resolve_fill_target_rule
from strategies.twap_terminal import (
    apply_twap_terminal_result,
    build_twap_terminal_log_message,
    build_twap_terminal_result,
    is_cancelled_end_reason,
    should_skip_tail_for_end_reason,
)
from main_modules.module_limit_chase_settings import get_limit_chase_policy
from strategies.builtin_activation_control import consume_skip_builtin_activation
from strategies.twap_activation_timing import TwapActivationTiming
from strategies.time_slice_common import (
    PendingSliceAmounts,
    can_skip_exchange_activation as can_skip_builtin_activation,
    format_exchange_insufficient_funds_error,
    forward_slice_cancel,
    market_quote_amount,
    merge_progress_banners,
    normalize_insufficient_funds_behavior,
    take_force_fill_remaining_request,
    wait_for_exchange_slice,
)

getcontext().prec = 40

MIN_NOTIONAL_SAFETY_RATIO = Decimal("1.002")
SMART_SPLIT_DYNAMIC_BUFFER = Decimal("1.01")


def twap_log(task_id, msg):
    t = format_log_time_utc(include_milliseconds=False)
    print(f"[{t}] [TWAP-{task_id[-6:]}] {msg}")


def twap_driver_log_id(task_id: str) -> str:
    return f"TWAP-{str(task_id)[-6:]}"


async def run(task_id: str, tasks_db: dict, cancel_event: asyncio.Event, **kwargs):
    adapter = None
    client = None
    
    exchange_id = kwargs.get('exchange')
    base_currency = kwargs.get('symbol', '').strip().upper()
    quote_currency = str(kwargs.get('quote_currency') or kwargs.get('quoteCurrency') or '').strip().upper()
    market_type = str(kwargs.get('marketType') or kwargs.get('market_type') or '').strip().upper()
    full_symbol_input = build_exchange_symbol_input(
        exchange_id,
        base_currency,
        quote_currency,
        hyperliquid_dex_type=kwargs.get('hyperliquid_dex_type') or kwargs.get('hyperliquidDexType'),
        market_type=market_type,
    )

    account = kwargs.get('account')
    total_amount_param = float(kwargs.get('amount', 0))
    duration_hours = float(kwargs.get('duration', 0))
    order_count_param = int(kwargs.get('orderCount', 0))
    is_smart_split = kwargs.get('isSmartSplit', False)
    order_mode = kwargs.get('orderMode')
    side = kwargs.get('side')
    action = kwargs.get('action')
    execution_mode = kwargs.get('executionMode', 'MARKET')
    execution_identity = 'taker' if str(execution_mode or '').strip().upper() == 'MARKET' else 'maker'
    timeout, timeout_behavior = get_limit_chase_policy()
    
    # Reprice chase children every second; the execution layer polls fills independently every second.
    chase_interval = 1.0
    
    delay_hours = float(kwargs.get('delayHours', 0.0))
    trigger_price = float(kwargs.get('triggerPrice', 0.0))
    trigger_condition = kwargs.get('triggerCondition', '').strip()
    try:
        randomization_pct = float(kwargs.get('randomization', 20))
    except (TypeError, ValueError):
        randomization_pct = 20.0
    if not math.isfinite(randomization_pct):
        randomization_pct = 20.0
    randomization_pct = max(0.0, min(100.0, randomization_pct))
    twap_tail_mode = str(
        kwargs.get('twapTailMode', kwargs.get('twap_tail_mode', 'FILL_REMAINING'))
    ).strip().upper()
    skip_tail_cleanup = twap_tail_mode == 'IGNORE_REMAINING'
    insufficient_funds_behavior = normalize_insufficient_funds_behavior(
        kwargs.get('insufficientFundsBehavior', kwargs.get('insufficient_funds_behavior', 'STOP'))
    )
    continue_on_insufficient_funds = insufficient_funds_behavior == 'CONTINUE'

    is_close_order = (market_type == 'FUTURES' and action == 'CLOSE')

    # An explicit OrderCount disables smart splitting.
    if order_count_param > 0:
        is_smart_split = False

    effective_randomization_pct = 0.0 if is_smart_split else randomization_pct
    effective_randomization_ratio = effective_randomization_pct / 100.0

    local_position_ledger = Decimal("0")
    
    # V30.0 dual ledgers
    THEORETICAL_LEDGER = {
        'launched_qty': Decimal("0"), 
        'launched_value': Decimal("0")
    }
    priced_fills = {"priced_fill_qty": 0.0, "priced_fill_value": 0.0}
    REAL_EXECUTION_LEDGER = {
        'filled_qty': Decimal("0"), 
        'filled_value': Decimal("0"),
        'success_count': 0
    }
    SCHEDULED_MISS_LEDGER = {
        'qty': Decimal("0"),
        'value': Decimal("0"),
        'count': 0,
        'total_count': 0,
    }
    pending_slices = PendingSliceAmounts()
    PROGRESS_SEGMENT_LEDGER = {
        'entries': {}
    }
    CHILD_CANCEL_EVENTS = {
        'events': {}
    }
    
    stats = {'placed': 0, 'finished': 0, 'success': 0}
    pending_tasks = []
    fill_errors = []
    stop_reason = None
    terminal_end_reason = ""
    force_fill_remaining_requested = False
    current_price = 0.0
    last_valid_price = 0.0
    insufficient_funds_stop_event = asyncio.Event()
    insufficient_funds_error_text = ""
    orders_launched = 0
    consecutive_failures = 0
    frequency_floor_compacted_orders = 0

    def twap_build_frequency_floor_banner():
        count = int(frequency_floor_compacted_orders or 0)
        if count <= 0:
            return ""
        return (
            fi18n('ui.backend.text.twap_twap_build_frequency_floor_banner_001', {'p0': str(count)})
        )

    def twap_get_effective_theoretical_qty() -> Decimal:
        return (
            REAL_EXECUTION_LEDGER['filled_qty']
            + pending_slices.quantity
            + SCHEDULED_MISS_LEDGER['qty']
        )

    def twap_get_effective_theoretical_value() -> Decimal:
        return (
            REAL_EXECUTION_LEDGER['filled_value']
            + pending_slices.value
            + SCHEDULED_MISS_LEDGER['value']
        )

    def twap_get_visible_theoretical_qty() -> Decimal:
        return REAL_EXECUTION_LEDGER['filled_qty'] + pending_slices.quantity

    def twap_get_visible_theoretical_value() -> Decimal:
        return REAL_EXECUTION_LEDGER['filled_value'] + pending_slices.value

    def twap_sync_scheduled_miss_ledger():
        miss_entries = [
            entry
            for entry in PROGRESS_SEGMENT_LEDGER['entries'].values()
            if entry.get('insufficient_funds')
            and (entry['effective_qty'] > Decimal("0") or entry['effective_value'] > Decimal("0"))
        ]
        SCHEDULED_MISS_LEDGER['qty'] = sum(
            (entry['effective_qty'] for entry in miss_entries),
            Decimal("0"),
        )
        SCHEDULED_MISS_LEDGER['value'] = sum(
            (entry['effective_value'] for entry in miss_entries),
            Decimal("0"),
        )
        SCHEDULED_MISS_LEDGER['count'] = len(miss_entries)

    def twap_consume_scheduled_miss_segments(qty_dec: Decimal, value_dec: Decimal):
        remaining_qty = max(qty_dec, Decimal("0"))
        remaining_value = max(value_dec, Decimal("0"))
        for segment_key in sorted(PROGRESS_SEGMENT_LEDGER['entries'].keys()):
            if remaining_qty <= 0 and remaining_value <= 0:
                break
            entry = PROGRESS_SEGMENT_LEDGER['entries'][segment_key]
            if not entry.get('insufficient_funds'):
                continue
            if order_mode == 'BY_QUOTE' and remaining_value > 0 and entry['effective_value'] > 0:
                consume_value = min(entry['effective_value'], remaining_value)
                consume_ratio = consume_value / entry['effective_value']
                consume_qty = min(entry['effective_qty'], entry['effective_qty'] * consume_ratio)
                entry['effective_value'] = max(Decimal("0"), entry['effective_value'] - consume_value)
                entry['effective_qty'] = max(Decimal("0"), entry['effective_qty'] - consume_qty)
                remaining_value -= consume_value
                remaining_qty = max(Decimal("0"), remaining_qty - consume_qty)
            elif remaining_qty > 0 and entry['effective_qty'] > 0:
                consume_qty = min(entry['effective_qty'], remaining_qty)
                consume_ratio = consume_qty / entry['effective_qty']
                consume_value = min(entry['effective_value'], entry['effective_value'] * consume_ratio)
                entry['effective_qty'] = max(Decimal("0"), entry['effective_qty'] - consume_qty)
                entry['effective_value'] = max(Decimal("0"), entry['effective_value'] - consume_value)
                remaining_qty -= consume_qty
                remaining_value = max(Decimal("0"), remaining_value - consume_value)
        twap_sync_scheduled_miss_ledger()

    def twap_register_progress_segment(segment_key, qty_dec: Decimal, value_dec: Decimal, segment_type: str = 'ORDER'):
        PROGRESS_SEGMENT_LEDGER['entries'][segment_key] = {
            'index': int(segment_key),
            'segment_type': segment_type,
            'theoretical_qty': qty_dec,
            'theoretical_value': value_dec,
            'effective_qty': qty_dec,
            'effective_value': value_dec,
            'real_qty': Decimal("0"),
            'real_value': Decimal("0"),
            'resolved': False,
            'filled': False,
        }

    def twap_resolve_progress_segment(segment_key, qty_dec: Decimal, value_dec: Decimal):
        entry = PROGRESS_SEGMENT_LEDGER['entries'].get(segment_key)
        if not entry:
            return
        entry['real_qty'] = qty_dec
        entry['real_value'] = value_dec
        entry['effective_qty'] = qty_dec
        entry['effective_value'] = value_dec
        entry['resolved'] = True
        entry['filled'] = qty_dec > Decimal("0")

    def twap_mark_progress_segment_scheduled_miss(segment_key):
        entry = PROGRESS_SEGMENT_LEDGER['entries'].get(segment_key)
        if not entry:
            return
        already_marked = bool(entry.get('insufficient_funds'))
        entry['real_qty'] = Decimal("0")
        entry['real_value'] = Decimal("0")
        entry['effective_qty'] = entry['theoretical_qty']
        entry['effective_value'] = entry['theoretical_value']
        entry['resolved'] = True
        entry['filled'] = False
        entry['insufficient_funds'] = True
        if not already_marked:
            SCHEDULED_MISS_LEDGER['total_count'] += 1
        twap_sync_scheduled_miss_ledger()

    def twap_build_progress_segments_payload():
        payload = []
        for segment_key in sorted(PROGRESS_SEGMENT_LEDGER['entries'].keys()):
            entry = PROGRESS_SEGMENT_LEDGER['entries'][segment_key]
            is_insufficient_funds_segment = bool(entry.get('insufficient_funds'))
            effective_amount = entry['effective_value'] if order_mode == 'BY_QUOTE' else entry['effective_qty']
            theoretical_amount = entry['theoretical_value'] if order_mode == 'BY_QUOTE' else entry['theoretical_qty']
            real_amount = entry['real_value'] if order_mode == 'BY_QUOTE' else entry['real_qty']
            payload.append({
                'index': int(entry['index']),
                'segment_type': str(entry.get('segment_type') or 'ORDER'),
                'effective_amount': max(0.0, float(effective_amount)),
                'theoretical_amount': max(0.0, float(theoretical_amount)),
                'real_amount': max(0.0, float(real_amount)),
                'resolved': bool(entry.get('resolved')),
                'filled': bool(entry.get('filled')),
                'insufficient_funds': is_insufficient_funds_segment,
            })
        return payload

    def twap_update_progress(display_total="?"):
        if display_total == "?":
            if not is_smart_split: display_total = order_count_param
            else: display_total = "?"

        try:
            display_total_int = int(display_total)
        except (TypeError, ValueError):
            display_total_int = 0

        insufficient_funds_miss_count = int(SCHEDULED_MISS_LEDGER.get('total_count', 0) or 0)
        tasks_db[task_id]['progress'] = ""
        
        # Calculate shared summary fields.
        total_filled_qty = float(REAL_EXECUTION_LEDGER['filled_qty'])
        total_filled_val = float(REAL_EXECUTION_LEDGER['filled_value'])
        avg_price = complete_fill_average(total_filled_qty, priced_fills["priced_fill_qty"], total_filled_val)

        visible_theo_qty = twap_get_visible_theoretical_qty()
        visible_theo_val = twap_get_visible_theoretical_value()

        if order_mode == 'BY_QUOTE':
            theo_filled = float(visible_theo_val)
            real_filled = total_filled_val
        else:
            theo_filled = float(visible_theo_qty)
            real_filled = total_filled_qty
            
        target_val = float(total_amount_param)
        previous_realtime_stats = tasks_db[task_id].get('realtime_stats', {})
        progress_phase = previous_realtime_stats.get('progress_phase', '')
        
        tasks_db[task_id]['realtime_stats'] = {
            **priced_fills,
            'progress_phase': progress_phase,
            'theo_filled': theo_filled,
            'theo_remain': target_val - theo_filled,
            'real_filled': real_filled,
            'placed': int(stats.get('placed', 0) or 0),
            'finished': int(stats.get('finished', 0) or 0),
            'success': int(REAL_EXECUTION_LEDGER['success_count']),
            'progress_total': display_total,
            'order_count': display_total_int if display_total_int > 0 else display_total,
            # Expose standard fields for plan consumers.
            'filled_qty': total_filled_qty, 
            'target_qty': float(twap_get_effective_theoretical_qty()) if order_mode == 'BY_QUOTE' else float(target_total_amount),
            'avg_price': avg_price,
            'filled_price': avg_price, # Expose filled_price for CFswing.
            'execution_identity': execution_identity if total_filled_qty > 0 else '',
            'unit': "U" if order_mode == 'BY_QUOTE' else base_currency,
            'insufficient_funds_miss_count': insufficient_funds_miss_count,
            'twap_progress_segments': twap_build_progress_segments_payload(),
        }

    def twap_handle_force_fill_remaining(trigger_source: str = "") -> bool:
        nonlocal stop_reason, force_fill_remaining_requested
        task_record = tasks_db.get(task_id)
        if not isinstance(task_record, dict) or not take_force_fill_remaining_request(task_record):
            return False
        stop_reason = fi18n('ui.backend.text.twap_twap_handle_force_fill_remaining_001')
        force_fill_remaining_requested = True
        source_suffix = fi18n('ui.backend.text.twap_twap_handle_force_fill_remaining_002', {'p0': str(trigger_source)}) if trigger_source else ""
        twap_log(task_id, log_message('strategies_twap.twap_handle_force_fill_remaining_01', f"{source_suffix}"))
        return True

    last_remainder_check_at = 0.0

    async def twap_check_unexecutable_remainder(*, force: bool = False) -> bool:
        nonlocal terminal_end_reason, last_remainder_check_at, last_valid_price
        if terminal_end_reason or force_fill_remaining_requested or cancel_event.is_set() or fill_errors:
            return terminal_end_reason == "BELOW_MIN_ORDER"
        if REAL_EXECUTION_LEDGER['filled_qty'] <= 0:
            return False
        now_seconds = datetime.now(timezone.utc).timestamp()
        if not force and now_seconds - last_remainder_check_at < 1.0:
            return False
        last_remainder_check_at = now_seconds
        price = await feed.get_price(exchange_id, full_symbol_input, task_id=task_id)
        if not math.isfinite(price) or price <= 0:
            return False
        last_valid_price = price
        result = build_twap_terminal_result(
            strategy_label="TWAP", order_mode=order_mode,
            target_amount=total_amount_param,
            filled_qty=REAL_EXECUTION_LEDGER['filled_qty'],
            filled_value=REAL_EXECUTION_LEDGER['filled_value'],
            latest_price=price, cancelled_end_reason=False,
            adapter=adapter, exchange_id=exchange_id, market_type=market_type,
            action=action, market_info=market_info,
        )
        if result["status"] != "COMPLETED":
            return False
        terminal_end_reason = "BELOW_MIN_ORDER"
        twap_log(task_id, build_twap_terminal_log_message(
            result, unit="U" if order_mode == "BY_QUOTE" else log_message('strategies_twap.twap_check_unexecutable_remainder_02'),
            reason_label=log_message('strategies_twap.twap_check_unexecutable_remainder_01'),
        ))
        return True

    async def twap_wait_with_interrupt(timeout_seconds: float, reason_label: str, *, deadline=None) -> str:
        wait = wait_for_exchange_slice(
            timeout_seconds, reason_label,
            cancel_event=cancel_event,
            insufficient_funds_stop_event=insufficient_funds_stop_event,
            check_unexecutable_remainder=twap_check_unexecutable_remainder,
            handle_force_fill_remaining=twap_handle_force_fill_remaining,
        )
        if deadline is None:
            return await wait
        try:
            return await asyncio.wait_for(wait, max(0.0, (deadline - datetime.now(timezone.utc)).total_seconds()))
        except TimeoutError:
            return "timeout"

    async def twap_read_price(timing):
        async def read(_side):
            return await feed.get_price(exchange_id, full_symbol_input, task_id=task_id)

        price = await timing.read_price(read, side, log=lambda message: twap_log(task_id, message))
        return price if math.isfinite(price) and price > 0 else 0.0

    def twap_estimate_dynamic_total(launched_amount: Decimal, current_count: int) -> int:
        if current_count <= 0:
            return 0
        if launched_amount <= 0 or target_total_amount <= 0:
            return current_count
        avg_per_round = launched_amount / Decimal(str(current_count))
        if avg_per_round <= 0:
            return current_count
        estimated_total = int(target_total_amount / avg_per_round)
        return max(1, estimated_total)

    def twap_create_child_cancel_event(order_key):
        child_cancel_event = asyncio.Event()
        CHILD_CANCEL_EVENTS['events'][order_key] = child_cancel_event
        return child_cancel_event

    def twap_finish_child_cancel_event(order_key):
        CHILD_CANCEL_EVENTS['events'].pop(order_key, None)

    def twap_cancel_unreturned_children():
        active_events = list(CHILD_CANCEL_EVENTS['events'].items())
        if not active_events:
            return
        for _order_key, child_cancel_event in active_events:
            child_cancel_event.set()
        twap_log(task_id, log_message('strategies_twap.twap_cancel_unreturned_children_01', f"{len(active_events)}"))

    async def twap_run_and_track(idx, qty_coin_float, estimated_price, reserved_qty_coin_dec=Decimal("0")):
        nonlocal local_position_ledger, insufficient_funds_error_text, stop_reason, terminal_end_reason
        dlog(f"TWAP-{task_id[-6:]}_{idx}", log_message('strategies_twap.twap_run_and_track_07', f"{qty_coin_float}", f"{estimated_price}"))

        expected_qty_coin_dec = Decimal(str(qty_coin_float))
        expected_val_dec = expected_qty_coin_dec * Decimal(str(estimated_price))
        child_cancel_event = twap_create_child_cancel_event(idx)
        order_cancel_event = asyncio.Event()
        cancel_forwarder = asyncio.create_task(forward_slice_cancel(cancel_event, child_cancel_event, order_cancel_event))

        try:
            execution = await order_driver.execute_order(
                exchange=exchange_id, client=client, symbol=full_symbol_input, side=side, action=action,
                amount=qty_coin_float, mode=execution_mode, market_type=market_type,
                timeout=timeout, timeout_behavior=timeout_behavior,
                step_size=step_size, tick_size=tick_size, task_id=f"TWAP-{task_id[-6:]}_{idx}",
                cancel_event=order_cancel_event,
                chase_interval=chase_interval,
                quote_amount=market_quote_amount(
                    exchange_id,
                    market_type,
                    order_mode,
                    side,
                    float(expected_val_dec),
                ),
                reference_price=estimated_price,
                feed_task_id=task_id,
                account_name=account,
                reference_symbol=full_symbol_input,
            )
            filled, avg_price_result = execution
            priced_qty, priced_value = add_priced_execution(priced_fills, execution)

            filled_coins = max(0.0, float(filled or 0.0))
            avg_price_result = complete_fill_average(filled_coins, priced_qty, priced_value)
            if order_mode == 'BY_QUOTE' and filled_coins > 0 and not avg_price_result:
                raise FillEvidenceError(None, filled_coins, 0)
            real_p_log = f"{avg_price_result:.4f}" if avg_price_result > 0 else fi18n('ui.backend.text.twap_twap_run_and_track_002')
            dlog(f"TWAP-{task_id[-6:]}_{idx}", log_message('strategies_twap.twap_run_and_track_06', f"{filled_coins}", f"{real_p_log}"))

            filled_dec = Decimal(str(filled_coins))
            pending_slices.settle(idx)
            actual_value_dec = Decimal(str(priced_value))
            twap_resolve_progress_segment(idx, filled_dec, actual_value_dec)
            
            # Capital recycling
            if filled_dec < expected_qty_coin_dec:
                recycle_qty = expected_qty_coin_dec - filled_dec
                recycle_val = recycle_qty * Decimal(str(estimated_price))
                
                THEORETICAL_LEDGER['launched_qty'] -= recycle_qty
                THEORETICAL_LEDGER['launched_value'] -= recycle_val
                
                twap_log(task_id, log_message(
                    'strategies_twap.twap_run_and_track_05',
                    f"{idx}",
                    f"{float(recycle_qty)}",
                    f"{float(recycle_val):.2f}",
                ))

            if is_close_order and reserved_qty_coin_dec > 0:
                release_qty = max(reserved_qty_coin_dec - filled_dec, Decimal("0"))
                if release_qty > 0:
                    local_position_ledger += release_qty

            if filled_dec > 0:
                stats['success'] += 1
                REAL_EXECUTION_LEDGER['success_count'] += 1
                val_dec = actual_value_dec

                REAL_EXECUTION_LEDGER['filled_qty'] += filled_dec
                REAL_EXECUTION_LEDGER['filled_value'] += val_dec
                twap_update_progress()
            else:
                dlog(f"TWAP-{task_id[-6:]}_{idx}", log_message('strategies_twap.twap_run_and_track_04'))
                twap_update_progress()

            stats['finished'] += 1
            return float(filled_dec)
            
        except FillEvidenceError as e:
            add_priced_fill(priced_fills, e.quantity, e.average)
            fill_errors.append(e)
            pending_slices.settle(idx)
            REAL_EXECUTION_LEDGER['filled_qty'] += Decimal(str(e.quantity))
            REAL_EXECUTION_LEDGER['filled_value'] = Decimal(str(priced_fills["priced_fill_value"]))
            stop_reason = str(e)
            terminal_end_reason = 'FILL_EVIDENCE'
            insufficient_funds_stop_event.set()
            twap_cancel_unreturned_children()
            stats['finished'] += 1
            twap_update_progress()
            return 0.0
        except Exception as e:
            pending_slices.settle(idx)
            is_insufficient_funds = is_insufficient_funds_error(e, context="scheduled")
            if is_insufficient_funds:
                insufficient_funds_error_text = format_exchange_insufficient_funds_error(e)
                if continue_on_insufficient_funds:
                    twap_mark_progress_segment_scheduled_miss(idx)
                    twap_log(
                        task_id,
                        log_message('strategies_twap.twap_run_and_track_03', f"{idx}", f"{e}"),
                    )
                else:
                    twap_mark_progress_segment_scheduled_miss(idx)
                    stop_reason = insufficient_funds_error_text
                    terminal_end_reason = "INSUFFICIENT_FUNDS_STOP"
                    insufficient_funds_stop_event.set()
                    twap_log(task_id, log_message('strategies_twap.twap_run_and_track_02', f"{idx}", f"{e}"))
            else:
                twap_resolve_progress_segment(idx, Decimal("0"), Decimal("0"))
                twap_log(task_id, log_message('strategies_twap.twap_run_and_track_01', f"{idx}", f"{e}"))
            if not (is_insufficient_funds and continue_on_insufficient_funds):
                THEORETICAL_LEDGER['launched_qty'] -= expected_qty_coin_dec
                THEORETICAL_LEDGER['launched_value'] -= expected_val_dec
            if is_close_order and reserved_qty_coin_dec > 0 and not (is_insufficient_funds and continue_on_insufficient_funds):
                local_position_ledger += reserved_qty_coin_dec
            stats['finished'] += 1
            twap_update_progress()
            return 0.0
        finally:
            cancel_forwarder.cancel()
            try:
                await cancel_forwarder
            except asyncio.CancelledError:
                pass
            twap_finish_child_cancel_event(idx)

    has_conditions = (delay_hours > 0) or (trigger_price > 0 and trigger_condition)
    
    if has_conditions:
        tasks_db[task_id]['status'] = 'WAITING'
        tasks_db[task_id]['progress'] = fi18n("ui.backend.text.waiting_trigger_condition")
    else:
        tasks_db[task_id]['status'] = 'RUNNING'
    
    twap_log(
        task_id,
        log_message(
            'strategies_twap.run_19',
            f"{full_symbol_input}",
            f"{log_message('strategies_twap.run_21') if skip_tail_cleanup else log_message('strategies_twap.run_20')}",
        ),
    )

    await feed.subscribe(exchange_id, full_symbol_input)

    try:
        adapter = await get_exchange_adapter(exchange_id, account, market_type=market_type)
        client = await adapter.init_client()

        market_info = await get_task_market_info(adapter, full_symbol_input)
        
        full_symbol = market_info['symbol']
        step_size = market_info['step_size']
        tick_size = market_info['tick_size']
        min_notional = float(market_info['min_notional'])
        min_size = float(market_info.get('min_size') or 0.0)

        driver_step_size = str(market_info.get('driver_step_size') or step_size)
        driver_unit = get_driver_unit(adapter, market_info)
        driver_quantity_factor = Decimal(
            str(market_info.get('driver_quantity_factor') or market_info.get('contract_size', 1.0))
        )

        def twap_normalize_coin_qty(quantity_dec: Decimal, round_mode: str = "floor") -> Decimal:
            return adjust_coin_quantity_dec(
                adapter,
                quantity_dec,
                market_info=market_info,
                round_mode=round_mode,
            )

        twap_log(
            task_id,
            log_message(
                'strategies_twap.run_18',
                f"{step_size}",
                f"{driver_step_size}",
                f"{driver_unit}",
                f"{min_notional}",
                f"{min_size}",
                f"{driver_quantity_factor}",
            ),
        )
        fill_target_rule = resolve_fill_target_rule(exchange_id, market_type, action)
        needs_notional_price = not is_close_order and fill_target_rule.get("need_min_notional") and min_notional > 0

        def twap_hard_floor_qty(price):
            floor_qty = Decimal(str(step_size))
            if not is_close_order and fill_target_rule.get("need_min_size") and min_size > 0:
                floor_qty = max(floor_qty, Decimal(str(min_size)))
            if needs_notional_price and price > 0:
                notional_qty = Decimal(str(min_notional)) * MIN_NOTIONAL_SAFETY_RATIO / Decimal(str(price))
                floor_qty = max(floor_qty, twap_normalize_coin_qty(notional_qty, round_mode="ceil"))
            return floor_qty

        if is_close_order:
            long_amt, short_amt = await adapter.fetch_position(full_symbol, position_side=side)
            target_side_amt = long_amt if side == 'SELL' else short_amt
            local_position_ledger = Decimal(str(target_side_amt))
            
            twap_log(task_id, log_message('strategies_twap.run_17', f"{local_position_ledger}"))
            if local_position_ledger == Decimal("0"):
                stop_reason = fi18n('ui.backend.text.twap_run_006')
        
        order_count = order_count_param if order_count_param > 0 else 1
        manual_randomization_active = (
            (not is_smart_split)
            and order_count > 1
            and effective_randomization_ratio > 0
        )

        activation_timing = TwapActivationTiming(tasks_db[task_id], duration_hours, delay_hours)
        if has_conditions:
            start_wait = datetime.now(timezone.utc)
            target_wait = start_wait + timedelta(hours=delay_hours)
            twap_log(task_id, log_message('strategies_twap.run_16'))
            while True:
                if cancel_event.is_set():
                    terminal_end_reason = "MANUAL"
                    break
                if consume_skip_builtin_activation(tasks_db[task_id]):
                    activation_timing.skip_activation(lambda message: twap_log(task_id, message))
                    tasks_db[task_id]['status'] = 'RUNNING'
                    tasks_db[task_id].setdefault('realtime_stats', {})['progress_phase'] = 'SKIP_BUILTIN_ACTIVATION'
                    tasks_db[task_id]['progress'] = fi18n("ui.backend.text.skip_builtin_activation_started")
                    break
                if twap_handle_force_fill_remaining(fi18n('ui.backend.text.waiting_trigger_condition')):
                    break
                now = datetime.now(timezone.utc)
                time_ok = now >= target_wait
                
                price_ok = True
                if trigger_price > 0 and trigger_condition:
                    current_price = await twap_read_price(LocalChaseTiming(REST_REFRESH_WINDOW_SECONDS, cancel_event))
                    if current_price > 0:
                        last_valid_price = current_price
                    if current_price <= 0: price_ok = False
                    else:
                        if trigger_condition == '>=': price_ok = current_price >= trigger_price
                        else: price_ok = current_price <= trigger_price
                
                delay_state = fi18n("ui.backend.text.condition_ok" if time_ok else "ui.backend.text.condition_waiting")
                price_state = fi18n("ui.backend.text.condition_ok" if price_ok else "ui.backend.text.condition_waiting")
                if delay_hours > 0 and trigger_price > 0:
                    tasks_db[task_id]['progress'] = fi18n(
                        "ui.backend.text.waiting_delay_and_price_condition",
                        {"p0": delay_state, "p1": current_price, "p2": trigger_condition, "p3": trigger_price, "p4": price_state},
                    )
                elif delay_hours > 0:
                    tasks_db[task_id]['progress'] = fi18n("ui.backend.text.waiting_delay_condition", {"p0": delay_state})
                elif trigger_price > 0:
                    tasks_db[task_id]['progress'] = fi18n(
                        "ui.backend.text.waiting_price_condition",
                        {"p0": current_price, "p1": trigger_condition, "p2": trigger_price, "p3": price_state},
                    )
                else:
                    tasks_db[task_id]['progress'] = fi18n("ui.backend.text.waiting_trigger_condition")
                
                # Expose live price for frontend display.
                if 'realtime_stats' not in tasks_db[task_id]:
                     tasks_db[task_id]['realtime_stats'] = {}
                tasks_db[task_id]['realtime_stats']['current_price'] = current_price

                if time_ok and price_ok:
                    tasks_db[task_id]['status'] = 'RUNNING'
                    break
                await asyncio.sleep(1)

        official_start_time = activation_timing.started_at or datetime.now(timezone.utc)
        if not has_conditions: tasks_db[task_id]['start_time'] = official_start_time.isoformat()
        
        total_seconds = activation_timing.duration_seconds
        end_time = activation_timing.end_time or official_start_time + timedelta(seconds=total_seconds)
        manual_base_interval = (float(total_seconds) / float(order_count)) if (not is_smart_split and order_count > 0) else 0.0
        
        target_total_amount = Decimal(str(total_amount_param))
        orders_launched = 0 
        display_total_orders = order_count if not is_smart_split else "?"
        consecutive_failures = 0
        defer_tail_until_expiry = False
        defer_tail_reason = ""
        
        twap_log(task_id, log_message('strategies_twap.run_15', f"{target_total_amount}", f"{order_mode}"))

        while datetime.now(timezone.utc) < end_time:
            if terminal_end_reason:
                break
            if force_fill_remaining_requested:
                break
            if cancel_event.is_set():
                terminal_end_reason = "MANUAL"
                twap_log(task_id, log_message('strategies_twap.run_14')); break
            if insufficient_funds_stop_event.is_set():
                break
            if twap_handle_force_fill_remaining(fi18n('ui.backend.text.twap_run_009')):
                break
            
            time_left = (end_time - datetime.now(timezone.utc)).total_seconds()
            if time_left <= 0:
                break
            try:
                async with asyncio.timeout(time_left):
                    await wait_for_confirmations(cancel_event)
                    if await twap_check_unexecutable_remainder(force=True):
                        break
            except TimeoutError:
                break
            time_left = (end_time - datetime.now(timezone.utc)).total_seconds()
            if time_left <= 0 or cancel_event.is_set():
                break
            current_price = await twap_read_price(LocalChaseTiming(time_left, cancel_event))
            now = datetime.now(timezone.utc)
            time_left = (end_time - now).total_seconds()
            if time_left <= 0 or cancel_event.is_set():
                break
            if current_price <= 0:
                await twap_wait_with_interrupt(min(0.5, time_left), fi18n('ui.backend.text.twap_run_028'), deadline=end_time)
                continue
            last_valid_price = current_price
            hard_floor_qty = twap_hard_floor_qty(current_price)

            # Calculate the remaining quantity from the theoretical ledger.
            qty_remaining = Decimal("0")
            log_target_str = ""
            log_theo_str = ""
            log_remain_str = ""

            if order_mode == 'BY_QUOTE':
                # Quote-amount mode
                launched_val = twap_get_effective_theoretical_value()
                remaining_val = target_total_amount - launched_val
                if remaining_val <= 0: remaining_val = Decimal("0")
                qty_remaining = remaining_val / Decimal(str(current_price))
                
                log_target_str = f"{float(target_total_amount):.2f} U"
                log_theo_str = f"{float(launched_val):.2f} U"
                log_remain_str = fi18n('ui.backend.text.twap_run_010', {'p0': format(float(remaining_val), f'.2f'), 'p1': format(float(qty_remaining), f'.4f')})
            else:
                # Base-quantity mode
                launched_qty = twap_get_effective_theoretical_qty()
                qty_remaining = target_total_amount - launched_qty
                if qty_remaining <= 0: qty_remaining = Decimal("0")
                
                log_target_str = fi18n('ui.backend.text.twap_run_011', {'p0': format(float(target_total_amount), f'.4f')})
                log_theo_str = fi18n('ui.backend.text.twap_run_011', {'p0': format(float(launched_qty), f'.4f')})
                log_remain_str = fi18n('ui.backend.text.twap_run_011', {'p0': format(float(qty_remaining), f'.4f')})

            if qty_remaining < (hard_floor_qty * Decimal("0.9")):
                if orders_launched <= 0 and REAL_EXECUTION_LEDGER['filled_qty'] <= 0:
                    raise Exception(
                        build_min_order_block_error(
                            target_total_amount,
                            order_mode,
                            current_price,
                            market_info=market_info,
                            fill_target_rule=fill_target_rule,
                        )
                    )

                defer_tail_until_expiry = True
                defer_tail_reason = fi18n('ui.backend.text.twap_run_012')
                break
            
            next_manual_wake_offset = None
            manual_randomization_log_line = ""
            if is_smart_split:
                dynamic_buffer = SMART_SPLIT_DYNAMIC_BUFFER + (Decimal("0.05") * consecutive_failures)
                slice_qty = hard_floor_qty * dynamic_buffer
                qty_to_order = min(slice_qty, qty_remaining)
                
                chunks_left = qty_remaining / slice_qty
                if chunks_left < 1: chunks_left = Decimal("1")
                
                calc_interval = float(time_left) / float(chunks_left)
                MIN_INTERVAL = 0.5 
                if calc_interval < MIN_INTERVAL:
                    sleep_interval = MIN_INTERVAL
                    max_ops = float(time_left) / MIN_INTERVAL
                    if max_ops < 1: max_ops = 1
                    ideal_remaining_orders = max(int(math.ceil(float(chunks_left))), 1)
                    allowed_remaining_orders = max(int(math.ceil(max_ops)), 1)
                    frequency_floor_compacted_orders = max(
                        frequency_floor_compacted_orders,
                        ideal_remaining_orders - allowed_remaining_orders,
                    )
                    qty_to_order = qty_remaining / Decimal(str(max_ops))
                else:
                    sleep_interval = calc_interval
                display_total_orders = orders_launched + int(chunks_left)
            else:
                # Fixed-count mode divides the current theoretical remainder by the remaining order count.
                orders_left = order_count - orders_launched
                if orders_left <= 0:
                    defer_tail_until_expiry = True
                    defer_tail_reason = fi18n('ui.backend.text.twap_run_015')
                    break
                qty_to_order = qty_remaining / Decimal(str(orders_left))
                
                # Cap the order at the remaining total.
                qty_to_order = min(qty_to_order, qty_remaining)

                if orders_left > 1:
                    # Anchor scheduling to the non-random theoretical timeline, without recalculating from remaining time.
                    next_order_no = orders_launched + 2  # One-based index of the next order after submitting this one
                    anchor_offset = (next_order_no - 1) * manual_base_interval
                    jitter_ratio = 0.0
                    jitter_seconds = 0.0
                    if manual_randomization_active:
                        jitter_ratio = random.uniform(-effective_randomization_ratio, effective_randomization_ratio)
                        jitter_seconds = manual_base_interval * jitter_ratio
                        next_manual_wake_offset = max(
                            0.0,
                            min(float(total_seconds), anchor_offset + jitter_seconds)
                        )
                    else:
                        next_manual_wake_offset = max(0.0, min(float(total_seconds), anchor_offset))
                    sleep_interval = max(
                        0.0,
                        next_manual_wake_offset
                        - (datetime.now(timezone.utc) - official_start_time).total_seconds(),
                    )
                    if manual_randomization_active:
                        manual_randomization_log_line = (
                            fi18n('ui.backend.text.twap_run_016', {'p0': format(jitter_seconds, f'+.2f'), 'p1': format(jitter_ratio * 100, f'+.2f'), 'p2': str(next_order_no), 'p3': format(anchor_offset, f'.2f'), 'p4': format(next_manual_wake_offset, f'.2f')})
                        )
                else:
                    sleep_interval = 0.0
            
            qty_final = twap_normalize_coin_qty(qty_to_order)

            if (
                (not is_close_order)
                and fill_target_rule.get("need_min_notional")
                and min_notional > 0
                and current_price > 0
                and qty_final > 0
            ):
                val_check = qty_final * Decimal(str(current_price))
                min_val = Decimal(str(min_notional))
                if val_check < min_val:
                    qty_final = twap_normalize_coin_qty(
                        min_val / Decimal(str(current_price)),
                        round_mode="ceil",
                    )
            if (not is_close_order) and fill_target_rule.get("need_min_size") and min_size > 0 and qty_final > 0:
                qty_final = max(qty_final, Decimal(str(min_size)))
                qty_final = twap_normalize_coin_qty(qty_final, round_mode="ceil")

            # Hard overspend protection, with the absolute threshold taking priority
            # Calculate how much this order would exceed the theoretical remaining budget.
            # Skip non-initial orders if the excess exceeds 2 U.
            if qty_remaining > 0 and orders_launched > 0:
                excess_qty = qty_final - qty_remaining
                if excess_qty > 0:
                    excess_val = excess_qty * Decimal(str(current_price))
                    if excess_val > Decimal("2"):
                        twap_log(task_id, log_message(
                            'strategies_twap.run_11',
                            f"{float(qty_remaining * Decimal(str(current_price))):.2f}",
                            f"{float(qty_final * Decimal(str(current_price))):.2f}",
                            f"{float(excess_val):.2f}",
                        ))
                        qty_final = Decimal("0")

            qty_submit_input = float(qty_final)

            if qty_submit_input <= 0:
                if orders_launched == 0:
                    raise Exception(
                        fi18n(
                            "ui.backend.text.order_amount_too_small_min_unit",
                            {"p0": f"{driver_step_size} {driver_unit}".strip()},
                        )
                    )
                wait_result = await twap_wait_with_interrupt(
                    min(sleep_interval, 1.0),
                    fi18n('ui.backend.text.twap_run_018'),
                    deadline=end_time,
                )
                if wait_result in {'cancel', 'force_fill_remaining', 'insufficient_funds'}:
                    break
                continue

            if datetime.now(timezone.utc) >= end_time or twap_handle_force_fill_remaining(fi18n('ui.backend.text.twap_run_019')):
                break
            
            if is_close_order:
                if qty_final > local_position_ledger:
                    qty_final = twap_normalize_coin_qty(local_position_ledger)
                    qty_submit_input = float(qty_final)
                if qty_final <= 0:
                    has_active_close_tasks = any(not one.done() for one in pending_tasks)
                    stop_reason = fi18n('ui.backend.text.twap_run_020') if has_active_close_tasks else fi18n('ui.backend.text.twap_run_021')
                    defer_tail_until_expiry = True
                    defer_tail_reason = stop_reason
                    break

                local_position_ledger -= qty_final

            # Book the theoretical ledger immediately before submission.
            launch_order_no = orders_launched + 1
            launch_estimated_value = qty_final * Decimal(str(current_price))
            THEORETICAL_LEDGER['launched_qty'] += qty_final
            THEORETICAL_LEDGER['launched_value'] += launch_estimated_value
            pending_slices.reserve(launch_order_no, qty_final, launch_estimated_value)
            twap_register_progress_segment(launch_order_no, qty_final, launch_estimated_value, 'ORDER')

            twap_log(task_id, log_message('strategies_twap.run_10', f"{launch_order_no}", f"{qty_submit_input}", f"{sleep_interval:.2f}"))
            task = asyncio.create_task(
                twap_run_and_track(launch_order_no, qty_submit_input, current_price, qty_final)
            )
            pending_tasks.append(task)
            stats['placed'] += 1
            orders_launched += 1
            
            twap_update_progress(display_total_orders)

            # Detailed post-submission snapshot
            try:
                theo_qty = float(twap_get_effective_theoretical_qty())
                theo_val = float(twap_get_effective_theoretical_value())
                real_qty = float(REAL_EXECUTION_LEDGER['filled_qty'])
                real_val = float(REAL_EXECUTION_LEDGER['filled_value'])

                if order_mode == 'BY_QUOTE':
                    launched_val_after = twap_get_effective_theoretical_value()
                    remaining_val_after = target_total_amount - launched_val_after
                    if remaining_val_after <= 0:
                        remaining_val_after = Decimal("0")
                    qty_remaining_after = remaining_val_after / Decimal(str(current_price))
                    log_target_after_str = f"{float(target_total_amount):.2f} U"
                    log_theo_after_str = f"{float(launched_val_after):.2f} U"
                    log_remain_after_str = (
                        fi18n('ui.backend.text.twap_run_010', {'p0': format(float(remaining_val_after), f'.2f'), 'p1': format(float(qty_remaining_after), f'.4f')})
                    )
                else:
                    launched_qty_after = twap_get_effective_theoretical_qty()
                    qty_remaining_after = target_total_amount - launched_qty_after
                    if qty_remaining_after <= 0:
                        qty_remaining_after = Decimal("0")
                    log_target_after_str = fi18n('ui.backend.text.twap_run_011', {'p0': format(float(target_total_amount), f'.4f')})
                    log_theo_after_str = fi18n('ui.backend.text.twap_run_011', {'p0': format(float(launched_qty_after), f'.4f')})
                    log_remain_after_str = fi18n('ui.backend.text.twap_run_011', {'p0': format(float(qty_remaining_after), f'.4f')})

                est_val = qty_final * Decimal(str(current_price))

                current_launch_no = orders_launched
                launched_amount_for_estimate = (
                    launched_val_after if order_mode == 'BY_QUOTE' else launched_qty_after
                )
                dynamic_total_orders = twap_estimate_dynamic_total(
                    launched_amount_for_estimate,
                    current_launch_no,
                )
                current_offset = max(
                    0.0,
                    min(float(total_seconds), float(total_seconds - time_left)),
                )
                next_schedule_offset = next_manual_wake_offset
                if is_smart_split:
                    next_schedule_offset = min(float(total_seconds), current_offset + sleep_interval)
                next_offset_text = (
                    f"{next_schedule_offset:.2f}s" if next_schedule_offset is not None else fi18n('ui.backend.text.module_api_accounts_layout_rows_log_text_003')
                )
                schedule_info_block = (
                    fi18n('ui.backend.text.twap_run_023', {'p0': str(current_launch_no), 'p1': str(dynamic_total_orders), 'p2': format(sleep_interval, f'.2f'), 'p3': str(next_offset_text), 'p4': str(manual_randomization_log_line)})
                    if manual_randomization_log_line
                    else fi18n('ui.backend.text.twap_run_024', {'p0': str(current_launch_no), 'p1': str(dynamic_total_orders), 'p2': format(sleep_interval, f'.2f'), 'p3': str(next_offset_text)})
                )
                twap_mode_text = fi18n('ui.backend.text.twap_run_025') if is_smart_split else fi18n('ui.backend.text.twap_run_026')
                log_msg = (
                    fi18n('ui.backend.text.twap_run_027', {'p0': str(orders_launched), 'p1': str(current_price), 'p2': str(order_mode), 'p3': str(twap_mode_text), 'p4': str(schedule_info_block), 'p5': str(log_target_after_str), 'p6': str(log_theo_after_str), 'p7': format(theo_qty, f'.4f'), 'p8': format(theo_val, f'.2f'), 'p9': str(log_remain_after_str), 'p10': format(float(SCHEDULED_MISS_LEDGER['qty']), f'.4f'), 'p11': format(float(SCHEDULED_MISS_LEDGER['value']), f'.2f'), 'p12': str(SCHEDULED_MISS_LEDGER['count']), 'p13': format(real_qty, f'.4f'), 'p14': format(real_val, f'.2f'), 'p15': format(float(qty_to_order), f'.4f'), 'p16': format(float(qty_final), f'.4f'), 'p17': str(qty_submit_input), 'p18': format(float(est_val), f'.2f')})
                )
                twap_log(task_id, log_msg)
            except Exception as _e:
                twap_log(task_id, f"[Log Error] {_e}")

            if is_smart_split:
                real_sleep = sleep_interval
            elif next_manual_wake_offset is not None:
                target_wake_time = official_start_time + timedelta(seconds=next_manual_wake_offset)
                real_sleep = (target_wake_time - datetime.now(timezone.utc)).total_seconds()
            else:
                real_sleep = 0.0
            
            if real_sleep > 0:
                wait_result = await twap_wait_with_interrupt(real_sleep, fi18n('ui.backend.text.twap_run_028'), deadline=end_time)
                if wait_result in {'cancel', 'force_fill_remaining', 'insufficient_funds'}:
                    break

        if defer_tail_until_expiry and not cancel_event.is_set() and not terminal_end_reason:
             wait_seconds = (end_time - datetime.now(timezone.utc)).total_seconds()
             twap_log(task_id, log_message('strategies_twap.run_09', f"{defer_tail_reason}"))
             if wait_seconds > 0:
                 tasks_db[task_id]['progress'] = ""
                 tasks_db[task_id].setdefault('realtime_stats', {})['progress_phase'] = 'WAITING_TAIL_WINDOW'
                 twap_log(task_id, log_message('strategies_twap.run_08', f"{wait_seconds:.2f}"))
                 await twap_wait_with_interrupt(wait_seconds, fi18n('ui.backend.text.twap_run_031'), deadline=end_time)

        if not cancel_event.is_set() and not terminal_end_reason:
            twap_handle_force_fill_remaining(fi18n('ui.backend.text.twap_run_031'))
        if datetime.now(timezone.utc) >= end_time and not force_fill_remaining_requested:
            twap_log(task_id, log_message('strategies_twap.run_13' if skip_tail_cleanup else 'strategies_twap.run_12'))

        if cancel_event.is_set() and not terminal_end_reason:
            terminal_end_reason = "MANUAL"
        if insufficient_funds_stop_event.is_set() and not terminal_end_reason:
            terminal_end_reason = "INSUFFICIENT_FUNDS_STOP"

        tasks_db[task_id]['status'] = 'SETTLING'
        tasks_db[task_id]['progress'] = fi18n("ui.backend.text.settling")
        tasks_db[task_id].setdefault('realtime_stats', {})['progress_phase'] = 'SETTLING'
        twap_cancel_unreturned_children()

        final_display_total = order_count if not is_smart_split else orders_launched
        tail_display_total = final_display_total
        # 取消请求不能代表子单未成交；先归集最终回报，再按原有规则计算扫尾缺口。
        if pending_tasks:
            await asyncio.gather(*pending_tasks, return_exceptions=True)
            twap_update_progress(final_display_total)
        if cancel_event.is_set() and not terminal_end_reason:
            terminal_end_reason = "MANUAL"
        if insufficient_funds_stop_event.is_set() and not terminal_end_reason:
            terminal_end_reason = "INSUFFICIENT_FUNDS_STOP"
        skip_tail_for_cancelled_reason = should_skip_tail_for_end_reason(
            terminal_end_reason,
            force_fill_remaining_requested,
        )

        if not skip_tail_for_cancelled_reason and not fill_errors and terminal_end_reason != "BELOW_MIN_ORDER":
            real_filled = 0
            target_val = 0
            gap = 0
            
            if order_mode == 'BY_QUOTE':
                real_filled = REAL_EXECUTION_LEDGER['filled_value']
                target_val = target_total_amount
            else:
                real_filled = REAL_EXECUTION_LEDGER['filled_qty']
                target_val = target_total_amount
            
            gap = target_val - real_filled
            
            force_fill_overrides_ignore_remaining = (
                force_fill_remaining_requested and skip_tail_cleanup
            )
            effective_skip_tail_cleanup = skip_tail_cleanup and not force_fill_remaining_requested

            if force_fill_overrides_ignore_remaining:
                twap_log(
                    task_id,
                    log_message('strategies_twap.run_07'),
                )

            if effective_skip_tail_cleanup:
                twap_log(task_id, log_message('strategies_twap.run_06', f"{target_val:.6f}", f"{real_filled:.6f}", f"{gap:.6f}"))
            elif gap > 0 and not cancel_event.is_set():
                needs_tail_price = (
                    order_mode == 'BY_QUOTE' or needs_notional_price
                    or (market_type == 'SPOT' and side == 'BUY' and exchange_id in {'gateio', 'bitget'})
                )
                tail_ref_price = last_valid_price
                if needs_tail_price:
                    tail_ref_price = 0.0
                    tail_timing = LocalChaseTiming(REST_REFRESH_WINDOW_SECONDS, cancel_event)
                    while not tail_timing.stopped:
                        tail_ref_price = await twap_read_price(tail_timing)
                        if tail_ref_price > 0:
                            last_valid_price = tail_ref_price
                            break
                        await tail_timing.wait(0.5)

                min_gap_value_threshold = Decimal("0")
                if cancel_event.is_set():
                    terminal_end_reason = terminal_end_reason or "MANUAL"
                elif needs_tail_price and tail_ref_price <= 0:
                    stop_reason = fi18n("ui.backend.text.twap_tail_price_unavailable")
                    twap_log(task_id, log_message("strategies_twap.tail_price_unavailable"))
                elif needs_notional_price:
                    min_gap_value_threshold = Decimal(str(min_notional)) * Decimal("0.9")
                    if order_mode != 'BY_QUOTE':
                        min_gap_value_threshold /= Decimal(str(tail_ref_price))
                else:
                    min_gap_value_threshold = twap_hard_floor_qty(tail_ref_price) * Decimal("0.5")
                    if order_mode == 'BY_QUOTE':
                        min_gap_value_threshold *= Decimal(str(tail_ref_price))

                can_submit_tail = not cancel_event.is_set() and (not needs_tail_price or tail_ref_price > 0)
                if can_submit_tail and gap > min_gap_value_threshold:
                    twap_log(task_id, log_message(
                        'strategies_twap.run_05',
                        f"{target_val:.6f}",
                        f"{real_filled:.6f}",
                        f"{gap:.6f}",
                        f"{min_gap_value_threshold:.6f}",
                    ))
                    
                    qty_dump = gap / Decimal(str(tail_ref_price)) if order_mode == 'BY_QUOTE' else gap

                    if is_close_order and qty_dump > local_position_ledger:
                        qty_dump = local_position_ledger

                    qty_submit_final_dec = twap_normalize_coin_qty(qty_dump)
                    qty_submit_final = float(qty_submit_final_dec)

                    if qty_submit_final > 0:
                        try:
                            tail_segment_no = len(PROGRESS_SEGMENT_LEDGER['entries']) + 1
                            tail_qty_coin_dec = qty_submit_final_dec
                            tail_estimated_value = tail_qty_coin_dec * Decimal(str(tail_ref_price))
                            twap_register_progress_segment(
                                tail_segment_no,
                                tail_qty_coin_dec,
                                tail_estimated_value,
                                'TAIL',
                            )
                            twap_update_progress(tail_display_total)
                            execution = await order_driver.execute_order(
                                exchange=exchange_id, client=client, symbol=full_symbol_input, side=side, action=action,
                                amount=qty_submit_final, mode=execution_mode, market_type=market_type,
                                timeout=timeout, timeout_behavior=timeout_behavior,
                                step_size=step_size, tick_size=tick_size, task_id=twap_driver_log_id(task_id),
                                cancel_event=cancel_event, chase_interval=chase_interval,
                                quote_amount=market_quote_amount(
                                    exchange_id,
                                    market_type,
                                    order_mode,
                                    side,
                                    float(gap),
                                ),
                                reference_price=tail_ref_price,
                                feed_task_id=task_id,
                                account_name=account,
                                reference_symbol=full_symbol_input,
                            )
                            filled, _ = execution
                            priced_qty, priced_value = add_priced_execution(priced_fills, execution)
                            if filled > 0:
                                f_dec = Decimal(str(filled))
                                r_p = complete_fill_average(filled, priced_qty, priced_value)
                                if order_mode == 'BY_QUOTE' and not r_p:
                                    raise FillEvidenceError(None, filled, 0)
                                v_dec = Decimal(str(priced_value))
                                twap_resolve_progress_segment(tail_segment_no, f_dec, v_dec)
                                twap_consume_scheduled_miss_segments(f_dec, v_dec)
                                REAL_EXECUTION_LEDGER['filled_qty'] += f_dec
                                REAL_EXECUTION_LEDGER['filled_value'] += v_dec
                                REAL_EXECUTION_LEDGER['success_count'] += 1
                                twap_update_progress(tail_display_total)
                                twap_log(task_id, log_message('strategies_twap.run_04', f"{filled}", f"{r_p}"))
                            else:
                                twap_resolve_progress_segment(tail_segment_no, Decimal("0"), Decimal("0"))
                                twap_update_progress(tail_display_total)
                        except FillEvidenceError as e:
                            add_priced_fill(priced_fills, e.quantity, e.average)
                            fill_errors.append(e)
                            filled_dec, value_dec = Decimal(str(e.quantity)), Decimal(str(e.quantity * e.average))
                            REAL_EXECUTION_LEDGER['filled_qty'] += filled_dec
                            REAL_EXECUTION_LEDGER['filled_value'] = Decimal(str(priced_fills["priced_fill_value"]))
                            twap_resolve_progress_segment(tail_segment_no, filled_dec, value_dec)
                            stop_reason, terminal_end_reason = str(e), 'FILL_EVIDENCE'
                            insufficient_funds_stop_event.set()
                            twap_cancel_unreturned_children()
                            twap_update_progress(tail_display_total)
                        except Exception as e:
                            twap_resolve_progress_segment(tail_segment_no, Decimal("0"), Decimal("0"))
                            twap_update_progress(tail_display_total)
                            if is_insufficient_funds_error(e, context="scheduled"):
                                insufficient_funds_error_text = format_exchange_insufficient_funds_error(e)
                                if not continue_on_insufficient_funds:
                                    insufficient_funds_stop_event.set()
                            twap_log(task_id, log_message('strategies_twap.run_03', f"{e}"))
                elif can_submit_tail:
                    twap_log(task_id, log_message('strategies_twap.run_02', f"{gap:.6f}", f"{min_gap_value_threshold:.6f}"))

            if insufficient_funds_stop_event.is_set():
                terminal_end_reason = terminal_end_reason or "INSUFFICIENT_FUNDS_STOP"
        else:
            twap_log(task_id, log_message('strategies_twap.run_01'))

        if fill_errors:
            twap_update_progress(final_display_total)
            task = tasks_db[task_id]
            task['status'], task['error'] = 'FAILED', str(fill_errors[0])
            task['realtime_stats'].update(avg_price=0.0, filled_price=0.0)
            if any(error.quantity <= 0 for error in fill_errors):
                task['realtime_stats']['filled_qty'] = None
            if order_mode == 'BY_QUOTE' or any(error.quantity <= 0 for error in fill_errors):
                task['realtime_stats']['real_filled'] = None
            return

        if cancel_event.is_set() and not terminal_end_reason:
            terminal_end_reason = "MANUAL"
        terminal_result = build_twap_terminal_result(
            strategy_label="TWAP",
            order_mode=order_mode,
            target_amount=target_total_amount,
            filled_qty=REAL_EXECUTION_LEDGER['filled_qty'],
            filled_value=REAL_EXECUTION_LEDGER['filled_value'],
            latest_price=last_valid_price,
            cancelled_end_reason=is_cancelled_end_reason(terminal_end_reason),
            adapter=adapter,
            exchange_id=exchange_id,
            market_type=market_type,
            action=action,
            side=side,
            market_info=market_info,
            quantity_unit=base_currency,
        )
        twap_log(
            task_id,
            build_twap_terminal_log_message(
                terminal_result,
                unit="U" if order_mode == 'BY_QUOTE' else base_currency,
                reason_label=terminal_end_reason or stop_reason or log_message('strategies_twap.run_22'),
            ),
        )
        final_banner = merge_progress_banners(
            stop_reason,
            twap_build_frequency_floor_banner(),
        )
        apply_twap_terminal_result(
            tasks_db[task_id],
            terminal_result,
            error_banner=final_banner,
            sync_progress=lambda: twap_update_progress(final_display_total),
        )

    except Exception as e:
        traceback.print_exc()
        tasks_db[task_id]['status'] = 'FAILED'; tasks_db[task_id]['error'] = str(e)
    finally:
        await feed.unsubscribe(exchange_id, full_symbol_input)
        if client and adapter:
            await adapter.close_client()

