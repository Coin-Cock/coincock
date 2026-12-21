from main_app.log_text import log_message
from exchanges.order_errors import is_insufficient_funds_error
# strategies/twbp.py | V31.0 - Quote dust handling, fixed splitting and hard overspend protection
import asyncio
from strategies.market_rules import get_task_market_info, prepare_exchange_market_rules as prepare_market_rules
from exchanges.fill_confirmation import FillEvidenceError
from exchanges.core.fill_progress import add_priced_execution, add_priced_fill, complete_fill_average
import traceback
import math
import random
from datetime import datetime, timezone, timedelta
from decimal import Decimal, getcontext
import order_driver
from exchanges.order_recovery import wait_for_confirmations
from market_feed import feed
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


def twbp_log(task_id, msg):
    t = format_log_time_utc(include_milliseconds=False)
    print(f"[{t}] [TWBP-{task_id[-6:]}] {msg}")


def twbp_driver_log_id(task_id: str) -> str:
    return f"TWBP-{str(task_id)[-6:]}"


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
    twbp_tail_mode = str(
        kwargs.get('twbpTailMode', kwargs.get('twbp_tail_mode', 'FILL_REMAINING'))
    ).strip().upper()
    if twbp_tail_mode not in ['FILL_REMAINING', 'IGNORE_REMAINING']:
        twbp_tail_mode = 'FILL_REMAINING'
    skip_tail_cleanup = twbp_tail_mode == 'IGNORE_REMAINING'
    insufficient_funds_behavior = normalize_insufficient_funds_behavior(
        kwargs.get('insufficientFundsBehavior', kwargs.get('insufficient_funds_behavior', 'STOP'))
    )
    continue_on_insufficient_funds = insufficient_funds_behavior == 'CONTINUE'
    try:
        twbp_price_range_lower = float(kwargs.get('priceRangeLower', 0.0))
    except (TypeError, ValueError):
        twbp_price_range_lower = 0.0
    try:
        twbp_price_range_upper = float(kwargs.get('priceRangeUpper', 0.0))
    except (TypeError, ValueError):
        twbp_price_range_upper = 0.0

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
    BALANCE_LEDGER = {
        'consumed_qty': Decimal("0"),
        'consumed_value': Decimal("0")
    }
    priced_fills = {"priced_fill_qty": 0.0, "priced_fill_value": 0.0}
    REAL_EXECUTION_LEDGER = {
        'filled_qty': Decimal("0"), 
        'filled_value': Decimal("0"),
        'success_count': 0
    }
    pending_slices = PendingSliceAmounts()
    BALANCE_DECISION_LEDGER = {
        'entries': {}
    }
    TAIL_PROGRESS_LEDGER = {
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
    insufficient_funds_stop_event = asyncio.Event()
    insufficient_funds_error_text = ""
    orders_launched = 0
    consecutive_failures = 0
    decision_evaluated = 0
    decision_skipped = 0
    smart_theoretical_total = "?"
    decision_launch_marks = []
    decision_fill_marks = []
    frequency_floor_compacted_orders = 0
    price_gate_miss_count = 0

    def twbp_build_frequency_floor_banner():
        count = int(frequency_floor_compacted_orders or 0)
        if count <= 0:
            return ""
        return (
            fi18n('ui.backend.text.twap_twap_build_frequency_floor_banner_001', {'p0': str(count)})
        )

    def twbp_get_effective_theoretical_qty() -> Decimal:
        return REAL_EXECUTION_LEDGER['filled_qty'] + pending_slices.quantity

    def twbp_get_effective_theoretical_value() -> Decimal:
        return REAL_EXECUTION_LEDGER['filled_value'] + pending_slices.value

    def twbp_get_visible_theoretical_qty() -> Decimal:
        return REAL_EXECUTION_LEDGER['filled_qty'] + pending_slices.quantity

    def twbp_get_visible_theoretical_value() -> Decimal:
        return REAL_EXECUTION_LEDGER['filled_value'] + pending_slices.value

    def twbp_get_scheduled_miss_qty() -> Decimal:
        return sum(
            (
                entry['effective_qty']
                for entry in BALANCE_DECISION_LEDGER['entries'].values()
                if entry.get('insufficient_funds')
            ),
            Decimal("0"),
        )

    def twbp_get_scheduled_miss_value() -> Decimal:
        return sum(
            (
                entry['effective_value']
                for entry in BALANCE_DECISION_LEDGER['entries'].values()
                if entry.get('insufficient_funds')
            ),
            Decimal("0"),
        )

    def twbp_get_scheduled_miss_count() -> int:
        return sum(
            1
            for entry in BALANCE_DECISION_LEDGER['entries'].values()
            if entry.get('insufficient_funds')
        )

    def twbp_register_balance_decision(decision_key, qty_dec: Decimal, value_dec: Decimal, launched: bool):
        BALANCE_DECISION_LEDGER['entries'][decision_key] = {
            'index': int(decision_key),
            'segment_type': 'DECISION',
            'theoretical_qty': qty_dec,
            'theoretical_value': value_dec,
            'effective_qty': qty_dec,
            'effective_value': value_dec,
            'real_qty': Decimal("0"),
            'real_value': Decimal("0"),
            'base_visible': True,
            'launched': launched,
            'filled': False,
            'resolved': (not launched),
        }

    def twbp_resolve_balance_decision(decision_key, qty_dec: Decimal, value_dec: Decimal):
        decision = BALANCE_DECISION_LEDGER['entries'].get(decision_key)
        if not decision:
            return
        decision['real_qty'] = qty_dec
        decision['real_value'] = value_dec
        decision['effective_qty'] = qty_dec
        decision['effective_value'] = value_dec
        decision['filled'] = qty_dec > Decimal("0")
        decision['resolved'] = True

    def twbp_mark_balance_decision_scheduled_miss(decision_key):
        decision = BALANCE_DECISION_LEDGER['entries'].get(decision_key)
        if not decision:
            return
        decision['real_qty'] = Decimal("0")
        decision['real_value'] = Decimal("0")
        decision['effective_qty'] = decision['theoretical_qty']
        decision['effective_value'] = decision['theoretical_value']
        decision['filled'] = False
        decision['resolved'] = True
        decision['insufficient_funds'] = True

    def twbp_register_tail_progress_segment(segment_key, qty_dec: Decimal, value_dec: Decimal):
        TAIL_PROGRESS_LEDGER['entries'][segment_key] = {
            'index': int(segment_key),
            'segment_type': 'TAIL',
            'theoretical_qty': qty_dec,
            'theoretical_value': value_dec,
            'effective_qty': qty_dec,
            'effective_value': value_dec,
            'real_qty': Decimal("0"),
            'real_value': Decimal("0"),
            'base_visible': False,
            'launched': True,
            'filled': False,
            'resolved': False,
        }

    def twbp_resolve_tail_progress_segment(segment_key, qty_dec: Decimal, value_dec: Decimal):
        entry = TAIL_PROGRESS_LEDGER['entries'].get(segment_key)
        if not entry:
            return
        entry['real_qty'] = qty_dec
        entry['real_value'] = value_dec
        entry['effective_qty'] = qty_dec
        entry['effective_value'] = value_dec
        entry['filled'] = qty_dec > Decimal("0")
        entry['resolved'] = True

    def twbp_build_progress_segments_payload():
        payload = []
        merged_entries = list(BALANCE_DECISION_LEDGER['entries'].values()) + list(TAIL_PROGRESS_LEDGER['entries'].values())
        merged_entries.sort(key=lambda entry: int(entry.get('index', 0)))
        for entry in merged_entries:
            is_insufficient_funds_segment = bool(entry.get('insufficient_funds'))
            effective_amount = entry['effective_value'] if order_mode == 'BY_QUOTE' else entry['effective_qty']
            theoretical_amount = entry['theoretical_value'] if order_mode == 'BY_QUOTE' else entry['theoretical_qty']
            real_amount = entry['real_value'] if order_mode == 'BY_QUOTE' else entry['real_qty']
            payload.append({
                'index': int(entry.get('index', 0)),
                'segment_type': str(entry.get('segment_type') or 'DECISION'),
                'effective_amount': max(0.0, float(effective_amount)),
                'theoretical_amount': max(0.0, float(theoretical_amount)),
                'real_amount': max(0.0, float(real_amount)),
                'base_visible': bool(entry.get('base_visible')),
                'launched': bool(entry.get('launched')),
                'resolved': bool(entry.get('resolved')),
                'filled': bool(entry.get('filled')),
                'insufficient_funds': is_insufficient_funds_segment,
            })
        return payload

    def twbp_get_effective_balance_qty() -> Decimal:
        return sum(
            (entry['effective_qty'] for entry in BALANCE_DECISION_LEDGER['entries'].values()),
            Decimal("0"),
        )

    def twbp_get_effective_balance_value() -> Decimal:
        return sum(
            (entry['effective_value'] for entry in BALANCE_DECISION_LEDGER['entries'].values()),
            Decimal("0"),
        )

    def twbp_get_visible_balance_qty() -> Decimal:
        return sum(
            (
                entry['effective_qty']
                for entry in BALANCE_DECISION_LEDGER['entries'].values()
                if not entry.get('insufficient_funds')
            ),
            Decimal("0"),
        )

    def twbp_get_visible_balance_value() -> Decimal:
        return sum(
            (
                entry['effective_value']
                for entry in BALANCE_DECISION_LEDGER['entries'].values()
                if not entry.get('insufficient_funds')
            ),
            Decimal("0"),
        )

    def twbp_update_progress(display_total="?"):
        if display_total == "?":
            if not is_smart_split:
                display_total = order_count_param
            else:
                display_total = smart_theoretical_total

        try:
            display_total_int = int(display_total)
        except (TypeError, ValueError):
            display_total_int = 0
        if display_total_int < 0:
            display_total_int = 0

        insufficient_funds_miss_count = twbp_get_scheduled_miss_count()
        total_skipped = decision_skipped + insufficient_funds_miss_count
        tasks_db[task_id]['progress'] = ""
        
        # Calculate shared summary fields.
        total_filled_qty = float(REAL_EXECUTION_LEDGER['filled_qty'])
        total_filled_val = float(REAL_EXECUTION_LEDGER['filled_value'])
        avg_price = complete_fill_average(total_filled_qty, priced_fills["priced_fill_qty"], total_filled_val)

        visible_theo_qty = twbp_get_visible_theoretical_qty()
        visible_theo_val = twbp_get_visible_theoretical_value()
        visible_balance_qty = twbp_get_visible_balance_qty()
        visible_balance_val = twbp_get_visible_balance_value()

        if order_mode == 'BY_QUOTE':
            theo_filled = float(visible_theo_val)
            real_filled = total_filled_val
            balance_filled = float(visible_balance_val)
        else:
            theo_filled = float(visible_theo_qty)
            real_filled = total_filled_qty
            balance_filled = float(visible_balance_qty)
            
        target_val = float(total_amount_param)
        previous_realtime_stats = tasks_db[task_id].get('realtime_stats', {})
        progress_phase = previous_realtime_stats.get('progress_phase', '')
        
        tasks_db[task_id]['realtime_stats'] = {
            **priced_fills,
            'progress_phase': progress_phase,
            'theo_filled': theo_filled,
            'theo_remain': target_val - theo_filled,
            'real_filled': real_filled,
            'balance_filled': balance_filled,
            'balance_remain': target_val - balance_filled,
            'placed': int(stats.get('placed', 0) or 0),
            'finished': int(stats.get('finished', 0) or 0),
            'success': int(REAL_EXECUTION_LEDGER['success_count']),
            'skipped': int(decision_skipped),
            'total_skipped': int(total_skipped),
            'progress_total': display_total,
            'order_count': display_total_int if display_total_int > 0 else display_total,
            # Expose standard fields for plan consumers.
            'filled_qty': total_filled_qty, 
            'target_qty': float(twbp_get_visible_theoretical_qty()) if order_mode == 'BY_QUOTE' else float(target_total_amount),
            'avg_price': avg_price,
            'filled_price': avg_price, # Expose filled_price for CFswing.
            'execution_identity': execution_identity if total_filled_qty > 0 else '',
            'unit': "U" if order_mode == 'BY_QUOTE' else base_currency,
            'twbp_decision_evaluated': decision_evaluated,
            'twbp_theoretical_total': display_total_int,
            'twbp_decision_launch_marks': list(decision_launch_marks),
            'twbp_decision_fill_marks': list(decision_fill_marks),
            'insufficient_funds_miss_count': insufficient_funds_miss_count,
            'twbp_progress_segments': twbp_build_progress_segments_payload(),
        }

    def twbp_handle_force_fill_remaining(trigger_source: str = "") -> bool:
        nonlocal stop_reason, force_fill_remaining_requested
        task_record = tasks_db.get(task_id)
        if not isinstance(task_record, dict) or not take_force_fill_remaining_request(task_record):
            return False
        stop_reason = fi18n('ui.backend.text.twap_twap_handle_force_fill_remaining_001')
        force_fill_remaining_requested = True
        source_suffix = fi18n('ui.backend.text.twap_twap_handle_force_fill_remaining_002', {'p0': str(trigger_source)}) if trigger_source else ""
        twbp_log(task_id, log_message('strategies_twbp.twbp_handle_force_fill_remaining_01', f"{source_suffix}"))
        return True

    last_remainder_check_at = 0.0

    async def twbp_check_unexecutable_remainder(*, force: bool = False) -> bool:
        nonlocal terminal_end_reason, last_remainder_check_at
        if terminal_end_reason or force_fill_remaining_requested or cancel_event.is_set() or fill_errors:
            return terminal_end_reason == "BELOW_MIN_ORDER"
        if REAL_EXECUTION_LEDGER['filled_qty'] <= 0:
            return False
        now_seconds = datetime.now(timezone.utc).timestamp()
        if not force and now_seconds - last_remainder_check_at < 1.0:
            return False
        last_remainder_check_at = now_seconds
        price = await feed.get_price(exchange_id, full_symbol_input, task_id=task_id)
        if price <= 0:
            return False
        result = build_twap_terminal_result(
            strategy_label="TWBP", order_mode=order_mode,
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
        twbp_log(task_id, build_twap_terminal_log_message(
            result, unit="U" if order_mode == "BY_QUOTE" else log_message('strategies_twbp.twbp_check_unexecutable_remainder_02'),
            reason_label=log_message('strategies_twbp.twbp_check_unexecutable_remainder_01'),
        ))
        return True

    async def twbp_wait_with_interrupt(timeout_seconds: float, reason_label: str) -> str:
        return await wait_for_exchange_slice(
            timeout_seconds, reason_label,
            cancel_event=cancel_event,
            insufficient_funds_stop_event=insufficient_funds_stop_event,
            check_unexecutable_remainder=twbp_check_unexecutable_remainder,
            handle_force_fill_remaining=twbp_handle_force_fill_remaining,
        )

    def twbp_estimate_dynamic_total(consumed_amount: Decimal, current_count: int) -> int:
        if current_count <= 0:
            return 0
        if consumed_amount <= 0 or target_total_amount <= 0:
            return current_count
        avg_per_round = consumed_amount / Decimal(str(current_count))
        if avg_per_round <= 0:
            return current_count
        estimated_total = int(target_total_amount / avg_per_round)
        return max(1, estimated_total)

    def twbp_create_child_cancel_event(order_key):
        child_cancel_event = asyncio.Event()
        CHILD_CANCEL_EVENTS['events'][order_key] = child_cancel_event
        return child_cancel_event

    def twbp_finish_child_cancel_event(order_key):
        CHILD_CANCEL_EVENTS['events'].pop(order_key, None)

    def twbp_cancel_unreturned_children():
        active_events = list(CHILD_CANCEL_EVENTS['events'].items())
        if not active_events:
            return
        for _order_key, child_cancel_event in active_events:
            child_cancel_event.set()
        twbp_log(task_id, log_message('strategies_twbp.twbp_cancel_unreturned_children_01', f"{len(active_events)}"))

    async def twbp_run_and_track(idx, qty_coin_float, estimated_price, decision_idx, reserved_qty_coin_dec=Decimal("0")):
        nonlocal local_position_ledger, insufficient_funds_error_text, stop_reason, terminal_end_reason
        dlog(f"TWBP-{task_id[-6:]}_{idx}", log_message('strategies_twbp.twbp_run_and_track_07', f"{qty_coin_float}", f"{estimated_price}"))

        expected_qty_coin_dec = Decimal(str(qty_coin_float))
        expected_val_dec = expected_qty_coin_dec * Decimal(str(estimated_price))
        child_cancel_event = twbp_create_child_cancel_event(idx)
        order_cancel_event = asyncio.Event()
        cancel_forwarder = asyncio.create_task(forward_slice_cancel(cancel_event, child_cancel_event, order_cancel_event))

        try:
            execution = await order_driver.execute_order(
                exchange=exchange_id, client=client, symbol=full_symbol_input, side=side, action=action,
                amount=qty_coin_float, mode=execution_mode, market_type=market_type,
                timeout=timeout, timeout_behavior=timeout_behavior,
                step_size=step_size, tick_size=tick_size, task_id=f"TWBP-{task_id[-6:]}_{idx}",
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
            dlog(f"TWBP-{task_id[-6:]}_{idx}", log_message('strategies_twbp.twbp_run_and_track_06', f"{filled_coins}", f"{real_p_log}"))

            filled_dec = Decimal(str(filled_coins))
            pending_slices.settle(idx)
            actual_value_dec = Decimal(str(priced_value))
            
            # Capital recycling
            if filled_dec < expected_qty_coin_dec:
                recycle_qty = expected_qty_coin_dec - filled_dec
                recycle_val = recycle_qty * Decimal(str(estimated_price))
                
                THEORETICAL_LEDGER['launched_qty'] -= recycle_qty
                THEORETICAL_LEDGER['launched_value'] -= recycle_val
                
                twbp_log(task_id, log_message(
                    'strategies_twbp.twbp_run_and_track_05',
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
                if 0 < decision_idx <= len(decision_fill_marks):
                    decision_fill_marks[decision_idx - 1] = 1
                val_dec = actual_value_dec

                REAL_EXECUTION_LEDGER['filled_qty'] += filled_dec
                REAL_EXECUTION_LEDGER['filled_value'] += val_dec
                twbp_resolve_balance_decision(decision_idx, filled_dec, val_dec)
                twbp_update_progress()
            else:
                dlog(f"TWBP-{task_id[-6:]}_{idx}", log_message('strategies_twbp.twbp_run_and_track_04'))
                twbp_resolve_balance_decision(decision_idx, Decimal("0"), Decimal("0"))
                twbp_update_progress()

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
            twbp_cancel_unreturned_children()
            stats['finished'] += 1
            twbp_update_progress()
            return 0.0
        except Exception as e:
            pending_slices.settle(idx)
            is_insufficient_funds = is_insufficient_funds_error(e, context="scheduled")
            if is_insufficient_funds:
                insufficient_funds_error_text = format_exchange_insufficient_funds_error(e)
                if continue_on_insufficient_funds:
                    twbp_mark_balance_decision_scheduled_miss(decision_idx)
                    twbp_log(
                        task_id,
                        log_message('strategies_twbp.twbp_run_and_track_03', f"{idx}", f"{e}"),
                    )
                else:
                    twbp_mark_balance_decision_scheduled_miss(decision_idx)
                    stop_reason = insufficient_funds_error_text
                    terminal_end_reason = "INSUFFICIENT_FUNDS_STOP"
                    insufficient_funds_stop_event.set()
                    twbp_log(task_id, log_message('strategies_twbp.twbp_run_and_track_02', f"{idx}", f"{e}"))
            else:
                twbp_resolve_balance_decision(decision_idx, Decimal("0"), Decimal("0"))
                twbp_log(task_id, log_message('strategies_twbp.twbp_run_and_track_01', f"{idx}", f"{e}"))
            if not (is_insufficient_funds and continue_on_insufficient_funds):
                THEORETICAL_LEDGER['launched_qty'] -= expected_qty_coin_dec
                THEORETICAL_LEDGER['launched_value'] -= expected_val_dec
            if is_close_order and reserved_qty_coin_dec > 0 and not (is_insufficient_funds and continue_on_insufficient_funds):
                local_position_ledger += reserved_qty_coin_dec
            stats['finished'] += 1
            twbp_update_progress()
            return 0.0
        finally:
            cancel_forwarder.cancel()
            try:
                await cancel_forwarder
            except asyncio.CancelledError:
                pass
            twbp_finish_child_cancel_event(idx)

    has_conditions = (delay_hours > 0) or (trigger_price > 0 and trigger_condition)
    
    if has_conditions:
        tasks_db[task_id]['status'] = 'WAITING'
        tasks_db[task_id]['progress'] = fi18n("ui.backend.text.waiting_trigger_condition")
    else:
        tasks_db[task_id]['status'] = 'RUNNING'
    
    twbp_log(
        task_id,
        log_message(
            'strategies_twbp.run_23',
            f"{full_symbol_input}",
            f"{log_message('strategies_twbp.run_25') if skip_tail_cleanup else log_message('strategies_twbp.run_24')}",
        ),
    )
    randomization_debug_text = (
        "disabled_for_smart_split"
        if is_smart_split
        else f"{effective_randomization_pct}%"
    )
    twbp_log(
        task_id,
        log_message(
            'strategies_twbp.run_22',
            f"{twbp_price_range_lower}",
            f"{twbp_price_range_upper}",
            f"{twbp_tail_mode}",
            f"{randomization_debug_text}",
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

        def twbp_normalize_coin_qty(quantity_dec: Decimal, round_mode: str = "floor") -> Decimal:
            return adjust_coin_quantity_dec(
                adapter,
                quantity_dec,
                market_info=market_info,
                round_mode=round_mode,
            )

        twbp_log(
            task_id,
            log_message(
                'strategies_twbp.run_21',
                f"{step_size}",
                f"{driver_step_size}",
                f"{driver_unit}",
                f"{min_notional}",
                f"{min_size}",
                f"{driver_quantity_factor}",
            ),
        )
        fill_target_rule = resolve_fill_target_rule(exchange_id, market_type, action)

        if is_close_order:
            long_amt, short_amt = await adapter.fetch_position(full_symbol, position_side=side)
            target_side_amt = long_amt if side == 'SELL' else short_amt
            local_position_ledger = Decimal(str(target_side_amt))
            
            twbp_log(task_id, log_message('strategies_twbp.run_20', f"{local_position_ledger}"))
            if local_position_ledger == Decimal("0"):
                stop_reason = fi18n('ui.backend.text.twap_run_006')
        
        order_count = order_count_param if order_count_param > 0 else 1
        if (not math.isfinite(twbp_price_range_lower)) or (not math.isfinite(twbp_price_range_upper)):
            raise Exception(fi18n("ui.backend.text.twap2_price_range_non_numeric"))
        if (
            twbp_price_range_lower < 0
            or twbp_price_range_upper <= 0
            or twbp_price_range_lower >= twbp_price_range_upper
        ):
            raise Exception(fi18n("ui.backend.text.twap2_price_range_invalid"))

        activation_timing = TwapActivationTiming(tasks_db[task_id], duration_hours, delay_hours)
        if has_conditions:
            start_wait = datetime.now(timezone.utc)
            target_wait = start_wait + timedelta(hours=delay_hours)
            twbp_log(task_id, log_message('strategies_twbp.run_19'))
            while True:
                if cancel_event.is_set():
                    terminal_end_reason = "MANUAL"
                    break
                if consume_skip_builtin_activation(tasks_db[task_id]):
                    activation_timing.skip_activation(lambda message: twbp_log(task_id, message))
                    tasks_db[task_id]['status'] = 'RUNNING'
                    tasks_db[task_id].setdefault('realtime_stats', {})['progress_phase'] = 'SKIP_BUILTIN_ACTIVATION'
                    tasks_db[task_id]['progress'] = fi18n("ui.backend.text.skip_builtin_activation_started")
                    break
                if twbp_handle_force_fill_remaining(fi18n('ui.backend.text.waiting_trigger_condition')):
                    break
                now = datetime.now(timezone.utc)
                time_ok = now >= target_wait
                
                price_ok = True; current_price = 0.0
                if trigger_price > 0 and trigger_condition:
                    current_price = await feed.get_price(exchange_id, full_symbol_input, task_id=task_id)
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
        if not has_conditions:
            tasks_db[task_id]['start_time'] = official_start_time.isoformat()

        total_seconds = activation_timing.duration_seconds
        if total_seconds <= 0:
            raise Exception(fi18n("ui.backend.text.twap2_duration_must_be_positive"))
        end_time = activation_timing.end_time or official_start_time + timedelta(seconds=total_seconds)

        target_total_amount = Decimal(str(total_amount_param))
        if target_total_amount <= 0:
            raise Exception(fi18n("ui.backend.text.twap2_total_amount_must_be_positive"))

        orders_launched = 0
        decision_evaluated = 0
        decision_skipped = 0
        smart_theoretical_total = "?"
        manual_total_decisions = order_count if not is_smart_split else 0
        manual_interval_seconds = (
            float(total_seconds) / float(manual_total_decisions)
            if manual_total_decisions > 0
            else 0.0
        )
        manual_randomization_active = (
            (not is_smart_split)
            and manual_total_decisions > 1
            and effective_randomization_ratio > 0
        )
        max_smart_decisions = max(1, int(float(total_seconds) / 3.0) + 1)
        last_seen_price = 0.0
        last_hard_floor_qty = Decimal("0")
        defer_tail_until_expiry = False
        defer_tail_reason = ""

        twbp_log(
            task_id,
            log_message(
                'strategies_twbp.run_18',
                f"{target_total_amount}",
                f"{order_mode}",
                f"{twbp_price_range_lower}",
                f"{twbp_price_range_upper}",
            ),
        )

        while True:
            await wait_for_confirmations(cancel_event)
            if await twbp_check_unexecutable_remainder(force=True):
                break
            if terminal_end_reason:
                break
            if force_fill_remaining_requested:
                break
            if cancel_event.is_set():
                terminal_end_reason = "MANUAL"
                twbp_log(task_id, log_message('strategies_twbp.run_17'))
                break
            if insufficient_funds_stop_event.is_set():
                break
            if twbp_handle_force_fill_remaining(fi18n('ui.backend.text.twbp_run_004')):
                break

            now = datetime.now(timezone.utc)
            elapsed_seconds = max(0.0, (now - official_start_time).total_seconds())
            time_left = (end_time - now).total_seconds()
            if time_left <= 0:
                twbp_log(task_id, log_message('strategies_twbp.run_16'))
                break
            if (not is_smart_split) and decision_evaluated >= manual_total_decisions:
                defer_tail_until_expiry = True
                defer_tail_reason = fi18n('ui.backend.text.twbp_run_006')
                break

            current_price = await feed.get_price(exchange_id, full_symbol_input, task_id=task_id)
            if current_price <= 0:
                wait_result = await twbp_wait_with_interrupt(0.5, fi18n('ui.backend.text.twbp_run_007'))
                if wait_result in {'cancel', 'force_fill_remaining', 'insufficient_funds'}:
                    break
                continue
            last_seen_price = current_price

            step_floor_qty = Decimal(str(step_size))
            if is_close_order:
                # Closing orders obey quantity steps, without minimum-notional enforcement.
                hard_floor_qty = step_floor_qty
            else:
                hard_floor_qty = step_floor_qty
                if fill_target_rule.get("need_min_size") and min_size > 0:
                    hard_floor_qty = max(hard_floor_qty, Decimal(str(min_size)))
                if fill_target_rule.get("need_min_notional") and min_notional > 0:
                    buffered_min_notional_dec = Decimal(str(min_notional)) * MIN_NOTIONAL_SAFETY_RATIO
                    raw_notional_qty = buffered_min_notional_dec / Decimal(str(current_price))
                    ceil_notional_qty = twbp_normalize_coin_qty(raw_notional_qty, round_mode="ceil")
                    hard_floor_qty = max(hard_floor_qty, ceil_notional_qty)
            last_hard_floor_qty = hard_floor_qty

            launched_qty_remaining = Decimal("0")
            qty_remaining = Decimal("0")
            log_target_str = ""
            log_theo_str = ""
            log_remain_str = ""
            log_balance_used_str = ""
            log_balance_remain_str = ""
            if order_mode == 'BY_QUOTE':
                launched_val = twbp_get_effective_theoretical_value()
                remaining_val = target_total_amount - launched_val
                if remaining_val <= 0:
                    remaining_val = Decimal("0")
                launched_qty_remaining = remaining_val / Decimal(str(current_price))
                log_target_str = f"{float(target_total_amount):.2f} U"
                log_theo_str = f"{float(launched_val):.2f} U"
                log_remain_str = fi18n('ui.backend.text.twap_run_010', {'p0': format(float(remaining_val), f'.2f'), 'p1': format(float(launched_qty_remaining), f'.4f')})

                consumed_val = twbp_get_effective_balance_value()
                balance_remaining_val = target_total_amount - consumed_val
                if balance_remaining_val <= 0:
                    balance_remaining_val = Decimal("0")
                qty_remaining = balance_remaining_val / Decimal(str(current_price))
                log_balance_used_str = f"{float(consumed_val):.2f} U"
                log_balance_remain_str = (
                    fi18n('ui.backend.text.twap_run_010', {'p0': format(float(balance_remaining_val), f'.2f'), 'p1': format(float(qty_remaining), f'.4f')})
                )
            else:
                launched_qty = twbp_get_effective_theoretical_qty()
                launched_qty_remaining = target_total_amount - launched_qty
                if launched_qty_remaining <= 0:
                    launched_qty_remaining = Decimal("0")
                log_target_str = fi18n('ui.backend.text.twap_run_011', {'p0': format(float(target_total_amount), f'.4f')})
                log_theo_str = fi18n('ui.backend.text.twap_run_011', {'p0': format(float(launched_qty), f'.4f')})
                log_remain_str = fi18n('ui.backend.text.twap_run_011', {'p0': format(float(launched_qty_remaining), f'.4f')})

                consumed_qty = twbp_get_effective_balance_qty()
                qty_remaining = target_total_amount - consumed_qty
                if qty_remaining <= 0:
                    qty_remaining = Decimal("0")
                log_balance_used_str = fi18n('ui.backend.text.twap_run_011', {'p0': format(float(consumed_qty), f'.4f')})
                log_balance_remain_str = fi18n('ui.backend.text.twap_run_011', {'p0': format(float(qty_remaining), f'.4f')})

            min_required_qty = hard_floor_qty if is_smart_split else (hard_floor_qty * Decimal("0.9"))
            if qty_remaining < min_required_qty:
                if (
                    decision_evaluated <= 0
                    and orders_launched <= 0
                    and REAL_EXECUTION_LEDGER['filled_qty'] <= 0
                ):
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
                defer_tail_reason = fi18n('ui.backend.text.twbp_run_008')
                break

            decision_no = decision_evaluated + 1
            decision_launch_marks.append(0)
            decision_fill_marks.append(0)
            next_decision_offset = None
            schedule_total_count = 0
            schedule_interval_seconds = 0.0
            sleep_interval = 0.0
            manual_randomization_log_line = ""

            if is_smart_split:
                slice_qty = hard_floor_qty * SMART_SPLIT_DYNAMIC_BUFFER
                qty_to_order = slice_qty
                if slice_qty > 0:
                    chunks_left = qty_remaining / slice_qty
                else:
                    chunks_left = Decimal("1")
                if chunks_left < 1:
                    chunks_left = Decimal("1")

                calc_interval = float(time_left) / float(chunks_left)
                min_interval_seconds = 0.5
                if calc_interval < min_interval_seconds:
                    sleep_interval = min_interval_seconds
                    allowed_remaining_orders = max(
                        int(math.ceil(float(time_left) / min_interval_seconds)),
                        1,
                    )
                    ideal_remaining_orders = max(int(math.ceil(float(chunks_left))), 1)
                    frequency_floor_compacted_orders = max(
                        frequency_floor_compacted_orders,
                        ideal_remaining_orders - allowed_remaining_orders,
                    )
                else:
                    sleep_interval = calc_interval

                schedule_interval_seconds = sleep_interval
                next_decision_offset = min(float(total_seconds), elapsed_seconds + sleep_interval)
            else:
                decisions_left = manual_total_decisions - decision_evaluated
                if decisions_left <= 0:
                    defer_tail_until_expiry = True
                    defer_tail_reason = fi18n('ui.backend.text.twbp_run_006')
                    break
                qty_to_order = qty_remaining / Decimal(str(decisions_left))
                qty_to_order = min(qty_to_order, qty_remaining)
                smart_theoretical_total = manual_total_decisions
                if manual_interval_seconds > 0:
                    base_anchor_offset = min(float(total_seconds), decision_no * manual_interval_seconds)
                    next_decision_offset = base_anchor_offset
                    if manual_randomization_active and decisions_left > 1:
                        jitter_ratio = random.uniform(-effective_randomization_ratio, effective_randomization_ratio)
                        jitter_seconds = manual_interval_seconds * jitter_ratio
                        next_decision_offset = max(
                            0.0,
                            min(float(total_seconds), base_anchor_offset + jitter_seconds),
                        )
                        next_decision_no = decision_no + 1
                        manual_randomization_log_line = (
                            fi18n('ui.backend.text.twbp_run_009', {'p0': format(jitter_seconds, f'+.2f'), 'p1': format(jitter_ratio * 100, f'+.2f'), 'p2': str(next_decision_no), 'p3': format(base_anchor_offset, f'.2f'), 'p4': format(next_decision_offset, f'.2f')})
                        )
                schedule_total_count = manual_total_decisions
                schedule_interval_seconds = manual_interval_seconds

            price_in_range = twbp_price_range_lower <= current_price <= twbp_price_range_upper
            qty_final = Decimal("0")
            schedule_qty_final = Decimal("0")
            qty_submit_input = 0.0
            est_val = Decimal("0")
            launched_this_round = False
            decision_result = ""

            if qty_to_order > 0:
                schedule_qty_final = twbp_normalize_coin_qty(qty_to_order)
                if (
                    (not is_close_order)
                    and fill_target_rule.get("need_min_notional")
                    and min_notional > 0
                    and current_price > 0
                    and schedule_qty_final > 0
                ):
                    val_check = schedule_qty_final * Decimal(str(current_price))
                    min_val = Decimal(str(min_notional))
                    if val_check < min_val:
                        schedule_qty_final = twbp_normalize_coin_qty(
                            min_val / Decimal(str(current_price)),
                            round_mode="ceil",
                        )
                if (
                    (not is_close_order)
                    and fill_target_rule.get("need_min_size")
                    and min_size > 0
                    and schedule_qty_final > 0
                ):
                    schedule_qty_final = max(schedule_qty_final, Decimal(str(min_size)))
                    schedule_qty_final = twbp_normalize_coin_qty(schedule_qty_final, round_mode="ceil")
                if qty_remaining > 0 and orders_launched > 0:
                    excess_qty = schedule_qty_final - qty_remaining
                    if excess_qty > 0:
                        excess_val = excess_qty * Decimal(str(current_price))
                        if excess_val > Decimal("2"):
                            schedule_qty_final = Decimal("0")
                qty_submit_input = float(schedule_qty_final)

                if is_close_order and schedule_qty_final > local_position_ledger:
                    schedule_qty_final = twbp_normalize_coin_qty(local_position_ledger)
                    qty_submit_input = float(schedule_qty_final)

            if twbp_handle_force_fill_remaining(fi18n('ui.backend.text.twap_run_019')):
                break

            if schedule_qty_final > 0:
                BALANCE_LEDGER['consumed_qty'] += schedule_qty_final
                BALANCE_LEDGER['consumed_value'] += (schedule_qty_final * Decimal(str(current_price)))
                twbp_register_balance_decision(
                    decision_no,
                    schedule_qty_final,
                    schedule_qty_final * Decimal(str(current_price)),
                    False,
                )

            if is_smart_split:
                consumed_for_estimate = (
                    twbp_get_effective_balance_value()
                    if order_mode == 'BY_QUOTE'
                    else twbp_get_effective_balance_qty()
                )
                schedule_total_count = twbp_estimate_dynamic_total(consumed_for_estimate, decision_no)
                smart_theoretical_total = schedule_total_count

            if not price_in_range:
                price_gate_miss_count += 1
                decision_result = (
                    fi18n('ui.backend.text.twbp_run_010')
                    if not is_smart_split
                    else fi18n('ui.backend.text.twbp_run_011')
                )
            else:
                qty_final = schedule_qty_final
                if qty_final <= 0 and is_close_order:
                    has_active_close_tasks = any(not one.done() for one in pending_tasks)
                    stop_reason = fi18n('ui.backend.text.twap_run_020') if has_active_close_tasks else fi18n('ui.backend.text.twap_run_021')
                    decision_result = fi18n('ui.backend.text.twbp_run_012')
                elif qty_submit_input > 0:
                    if is_close_order:
                        local_position_ledger -= qty_final
                    est_val = qty_final * Decimal(str(current_price))
                    THEORETICAL_LEDGER['launched_qty'] += qty_final
                    THEORETICAL_LEDGER['launched_value'] += (qty_final * Decimal(str(current_price)))
                    pending_slices.reserve(
                        orders_launched + 1,
                        qty_final,
                        qty_final * Decimal(str(current_price)),
                    )
                    twbp_register_balance_decision(
                        decision_no,
                        qty_final,
                        qty_final * Decimal(str(current_price)),
                        True,
                    )
                    twbp_log(task_id, log_message('strategies_twbp.run_15', f"{orders_launched + 1}", f"{qty_submit_input}"))
                    decision_launch_marks[decision_no - 1] = 1
                    task = asyncio.create_task(
                        twbp_run_and_track(
                            orders_launched + 1,
                            qty_submit_input,
                            current_price,
                            decision_no,
                            qty_final,
                        )
                    )
                    pending_tasks.append(task)
                    stats['placed'] += 1
                    orders_launched += 1
                    launched_this_round = True
                    decision_result = (
                        fi18n('ui.backend.text.twbp_run_014', {'p0': str(qty_submit_input), 'p1': format(float(qty_to_order), f'.4f'), 'p2': format(float(qty_final), f'.4f'), 'p3': format(float(est_val), f'.2f')})
                    )
                else:
                    decision_result = fi18n('ui.backend.text.twbp_run_015')

            try:
                range_match_text = fi18n('ui.backend.text.twbp_run_016') if price_in_range else fi18n('ui.backend.text.twbp_run_017')
                range_match_icon = fi18n('ui.backend.text.twbp_run_018') if price_in_range else fi18n('ui.backend.text.twbp_run_019')
                schedule_total_label = fi18n('ui.backend.text.twbp_run_020') if is_smart_split else fi18n('ui.backend.text.twbp_run_021')
                next_offset_text = (
                    f"{next_decision_offset:.2f}s" if next_decision_offset is not None else fi18n('ui.backend.text.module_api_accounts_layout_rows_log_text_003')
                )
                twap2_mode_text = fi18n('ui.backend.text.twap_run_025') if is_smart_split else fi18n('ui.backend.text.twap_run_026')
                theo_qty = float(twbp_get_effective_theoretical_qty())
                theo_val = float(twbp_get_effective_theoretical_value())
                real_qty = float(REAL_EXECUTION_LEDGER['filled_qty'])
                real_val = float(REAL_EXECUTION_LEDGER['filled_value'])
                balance_qty = float(twbp_get_effective_balance_qty())
                balance_val = float(twbp_get_effective_balance_value())
                scheduled_miss_qty = float(twbp_get_scheduled_miss_qty())
                scheduled_miss_val = float(twbp_get_scheduled_miss_value())
                scheduled_miss_count = twbp_get_scheduled_miss_count()

                if order_mode == 'BY_QUOTE':
                    launched_val_after = twbp_get_effective_theoretical_value()
                    remaining_val_after = target_total_amount - launched_val_after
                    if remaining_val_after <= 0:
                        remaining_val_after = Decimal("0")
                    launched_qty_remaining_after = (
                        remaining_val_after / Decimal(str(current_price))
                    )

                    balance_used_val_after = twbp_get_effective_balance_value()
                    balance_remaining_val_after = target_total_amount - balance_used_val_after
                    if balance_remaining_val_after <= 0:
                        balance_remaining_val_after = Decimal("0")
                    balance_qty_remaining_after = (
                        balance_remaining_val_after / Decimal(str(current_price))
                    )

                    log_target_after_str = f"{float(target_total_amount):.2f} U"
                    log_theo_after_str = f"{float(launched_val_after):.2f} U"
                    log_remain_after_str = (
                        fi18n('ui.backend.text.twap_run_010', {'p0': format(float(remaining_val_after), f'.2f'), 'p1': format(float(launched_qty_remaining_after), f'.4f')})
                    )
                    log_balance_used_after_str = f"{float(balance_used_val_after):.2f} U"
                    log_balance_remain_after_str = (
                        fi18n('ui.backend.text.twap_run_010', {'p0': format(float(balance_remaining_val_after), f'.2f'), 'p1': format(float(balance_qty_remaining_after), f'.4f')})
                    )
                else:
                    launched_qty_after = twbp_get_effective_theoretical_qty()
                    remaining_qty_after = target_total_amount - launched_qty_after
                    if remaining_qty_after <= 0:
                        remaining_qty_after = Decimal("0")

                    balance_used_qty_after = twbp_get_effective_balance_qty()
                    balance_remaining_qty_after = target_total_amount - balance_used_qty_after
                    if balance_remaining_qty_after <= 0:
                        balance_remaining_qty_after = Decimal("0")

                    log_target_after_str = fi18n('ui.backend.text.twap_run_011', {'p0': format(float(target_total_amount), f'.4f')})
                    log_theo_after_str = fi18n('ui.backend.text.twap_run_011', {'p0': format(float(launched_qty_after), f'.4f')})
                    log_remain_after_str = fi18n('ui.backend.text.twap_run_011', {'p0': format(float(remaining_qty_after), f'.4f')})
                    log_balance_used_after_str = fi18n('ui.backend.text.twap_run_011', {'p0': format(float(balance_used_qty_after), f'.4f')})
                    log_balance_remain_after_str = fi18n('ui.backend.text.twap_run_011', {'p0': format(float(balance_remaining_qty_after), f'.4f')})

                if launched_this_round:
                    execution_detail_block = (
                        fi18n('ui.backend.text.twbp_run_022', {'p0': format(float(qty_to_order), f'.4f'), 'p1': format(float(qty_final), f'.4f')})
                    )
                    final_submit_line = (
                        fi18n('ui.backend.text.twbp_run_023', {'p0': str(qty_submit_input), 'p1': format(float(est_val), f'.2f')})
                    )
                else:
                    execution_detail_block = fi18n('ui.backend.text.twbp_run_024', {'p0': str(decision_result)})
                    final_submit_line = fi18n('ui.backend.text.twbp_run_025')

                schedule_info_block = (
                    fi18n('ui.backend.text.twbp_run_026', {'p0': str(decision_no), 'p1': str(range_match_icon), 'p2': str(range_match_text), 'p3': str(schedule_total_label), 'p4': str(schedule_total_count), 'p5': format(schedule_interval_seconds, f'.2f'), 'p6': str(next_offset_text), 'p7': str(manual_randomization_log_line)})
                    if manual_randomization_log_line
                    else fi18n('ui.backend.text.twbp_run_027', {'p0': str(decision_no), 'p1': str(range_match_icon), 'p2': str(range_match_text), 'p3': str(schedule_total_label), 'p4': str(schedule_total_count), 'p5': format(schedule_interval_seconds, f'.2f'), 'p6': str(next_offset_text)})
                )
                ledger_block = (
                    fi18n('ui.backend.text.twbp_run_028', {'p0': str(log_theo_after_str), 'p1': format(theo_qty, f'.4f'), 'p2': format(theo_val, f'.2f'), 'p3': str(log_remain_after_str), 'p4': str(log_target_after_str), 'p5': str(log_balance_used_after_str), 'p6': format(balance_qty, f'.4f'), 'p7': format(balance_val, f'.2f'), 'p8': str(log_balance_remain_after_str), 'p9': format(scheduled_miss_qty, f'.4f'), 'p10': format(scheduled_miss_val, f'.2f'), 'p11': str(scheduled_miss_count)})
                )

                log_msg = (
                    fi18n('ui.backend.text.twbp_run_029', {'p0': str(decision_no), 'p1': str(current_price), 'p2': str(order_mode), 'p3': str(twap2_mode_text), 'p4': str(twbp_price_range_lower), 'p5': str(twbp_price_range_upper), 'p6': str(schedule_info_block), 'p7': str(ledger_block), 'p8': format(real_qty, f'.4f'), 'p9': format(real_val, f'.2f'), 'p10': str(execution_detail_block), 'p11': str(final_submit_line)})
                )
                twbp_log(task_id, log_msg)
            except Exception as _e:
                twbp_log(task_id, f"[Log Error] {_e}")

            decision_evaluated += 1
            if not launched_this_round:
                decision_skipped += 1
            display_total = manual_total_decisions if not is_smart_split else smart_theoretical_total
            twbp_update_progress(display_total)

            if stop_reason:
                if force_fill_remaining_requested:
                    break
                defer_tail_until_expiry = True
                defer_tail_reason = stop_reason
                break
            if is_smart_split:
                real_sleep = sleep_interval
            elif next_decision_offset is not None:
                target_wake_time = official_start_time + timedelta(seconds=next_decision_offset)
                real_sleep = (target_wake_time - datetime.now(timezone.utc)).total_seconds()
            else:
                real_sleep = 0.0
            if real_sleep > 0:
                wait_result = await twbp_wait_with_interrupt(real_sleep, fi18n('ui.backend.text.twbp_run_030'))
                if wait_result in {'cancel', 'force_fill_remaining', 'insufficient_funds'}:
                    break

        if defer_tail_until_expiry and not cancel_event.is_set() and not terminal_end_reason:
            wait_seconds = (end_time - datetime.now(timezone.utc)).total_seconds()
            twbp_log(task_id, log_message('strategies_twbp.run_14', f"{defer_tail_reason}"))
            if wait_seconds > 0:
                tasks_db[task_id]['progress'] = ""
                tasks_db[task_id].setdefault('realtime_stats', {})['progress_phase'] = 'WAITING_TAIL_WINDOW'
                twbp_log(task_id, log_message('strategies_twbp.run_13', f"{wait_seconds:.2f}"))
                await twbp_wait_with_interrupt(wait_seconds, fi18n('ui.backend.text.twap_run_031'))

        if cancel_event.is_set() and not terminal_end_reason:
            terminal_end_reason = "MANUAL"
        if insufficient_funds_stop_event.is_set() and not terminal_end_reason:
            terminal_end_reason = "INSUFFICIENT_FUNDS_STOP"

        tasks_db[task_id]['status'] = 'SETTLING'
        tasks_db[task_id]['progress'] = fi18n("ui.backend.text.settling")
        tasks_db[task_id].setdefault('realtime_stats', {})['progress_phase'] = 'SETTLING'
        twbp_cancel_unreturned_children()

        display_total = manual_total_decisions if not is_smart_split else smart_theoretical_total
        tail_display_total = display_total
        # 取消请求不能代表子单未成交；先归集最终回报，再按原有规则计算扫尾缺口。
        if pending_tasks:
            await asyncio.gather(*pending_tasks, return_exceptions=True)
            twbp_update_progress(display_total)
        if cancel_event.is_set() and not terminal_end_reason:
            terminal_end_reason = "MANUAL"
        if insufficient_funds_stop_event.is_set() and not terminal_end_reason:
            terminal_end_reason = "INSUFFICIENT_FUNDS_STOP"
        skip_tail_for_cancelled_reason = should_skip_tail_for_end_reason(
            terminal_end_reason,
            force_fill_remaining_requested,
        )

        if not skip_tail_for_cancelled_reason and not fill_errors and terminal_end_reason != "BELOW_MIN_ORDER":
            if order_mode == 'BY_QUOTE':
                real_filled = REAL_EXECUTION_LEDGER['filled_value']
                target_val = target_total_amount
            else:
                real_filled = REAL_EXECUTION_LEDGER['filled_qty']
                target_val = target_total_amount

            gap = target_val - real_filled
            price_for_threshold = last_seen_price
            if price_for_threshold <= 0:
                fetched_price = await feed.get_price(exchange_id, full_symbol_input, task_id=task_id)
                if fetched_price > 0:
                    price_for_threshold = fetched_price
            if price_for_threshold <= 0:
                price_for_threshold = 1.0

            min_gap_value_threshold = Decimal("0")
            if (not is_close_order) and fill_target_rule.get("need_min_notional") and min_notional > 0:
                if order_mode == 'BY_QUOTE':
                    min_gap_value_threshold = Decimal(str(min_notional)) * Decimal("0.9")
                else:
                    min_gap_value_threshold = (
                        Decimal(str(min_notional)) / Decimal(str(price_for_threshold))
                    ) * Decimal("0.9")
            else:
                floor_ref = last_hard_floor_qty if last_hard_floor_qty > 0 else Decimal("0")
                if order_mode == 'BY_QUOTE':
                    min_gap_value_threshold = (
                        floor_ref * Decimal(str(price_for_threshold)) * Decimal("0.5")
                    )
                else:
                    min_gap_value_threshold = floor_ref * Decimal("0.5")

            force_fill_overrides_ignore_remaining = (
                force_fill_remaining_requested and skip_tail_cleanup
            )
            effective_skip_tail_cleanup = skip_tail_cleanup and not force_fill_remaining_requested

            if force_fill_overrides_ignore_remaining:
                twbp_log(
                    task_id,
                    log_message('strategies_twbp.run_12'),
                )

            if effective_skip_tail_cleanup:
                twbp_log(
                    task_id,
                    log_message('strategies_twbp.run_11', f"{target_val:.6f}", f"{real_filled:.6f}", f"{gap:.6f}"),
                )
            else:
                tail_gate_price = await feed.get_price(exchange_id, full_symbol_input, task_id=task_id)
                if tail_gate_price <= 0 and price_for_threshold > 0:
                    tail_gate_price = price_for_threshold
                    twbp_log(
                        task_id,
                        log_message('strategies_twbp.run_10', f"{tail_gate_price}"),
                    )

                if tail_gate_price <= 0:
                    twbp_log(task_id, log_message('strategies_twbp.run_09'))
                elif not (twbp_price_range_lower <= tail_gate_price <= twbp_price_range_upper):
                    twbp_log(
                        task_id,
                        log_message(
                            'strategies_twbp.run_08',
                            f"{tail_gate_price}",
                            f"{twbp_price_range_lower}",
                            f"{twbp_price_range_upper}",
                        ),
                    )
                elif gap > min_gap_value_threshold:
                    twbp_log(
                        task_id,
                        log_message('strategies_twbp.run_07', f"{tail_gate_price}", f"{gap:.6f}", f"{min_gap_value_threshold:.6f}"),
                    )
                    qty_dump = gap
                    price_for_tail = tail_gate_price
                    if order_mode == 'BY_QUOTE':
                        qty_dump = gap / Decimal(str(tail_gate_price))

                    if is_close_order and qty_dump > local_position_ledger:
                        qty_dump = local_position_ledger

                    qty_submit_final_dec = twbp_normalize_coin_qty(qty_dump)
                    qty_submit_final = float(qty_submit_final_dec)

                    if qty_submit_final > 0:
                        try:
                            tail_segment_no = len(BALANCE_DECISION_LEDGER['entries']) + len(TAIL_PROGRESS_LEDGER['entries']) + 1
                            tail_qty_coin_dec = qty_submit_final_dec
                            tail_estimated_value = tail_qty_coin_dec * Decimal(str(price_for_tail))
                            twbp_register_tail_progress_segment(
                                tail_segment_no,
                                tail_qty_coin_dec,
                                tail_estimated_value,
                            )
                            twbp_update_progress(tail_display_total)
                            execution = await order_driver.execute_order(
                                exchange=exchange_id, client=client, symbol=full_symbol_input,
                                side=side, action=action, amount=qty_submit_final,
                                mode=execution_mode, market_type=market_type,
                                timeout=timeout, timeout_behavior=timeout_behavior,
                                step_size=step_size, tick_size=tick_size,
                                task_id=twbp_driver_log_id(task_id), cancel_event=cancel_event,
                                chase_interval=chase_interval,
                                quote_amount=market_quote_amount(
                                    exchange_id,
                                    market_type,
                                    order_mode,
                                    side,
                                    float(gap),
                                ),
                                reference_price=tail_gate_price,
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
                                twbp_resolve_tail_progress_segment(tail_segment_no, f_dec, v_dec)
                                REAL_EXECUTION_LEDGER['filled_qty'] += f_dec
                                REAL_EXECUTION_LEDGER['filled_value'] += v_dec
                                REAL_EXECUTION_LEDGER['success_count'] += 1
                                twbp_update_progress(tail_display_total)
                                twbp_log(task_id, log_message('strategies_twbp.run_06', f"{filled}", f"{r_p}"))
                            else:
                                twbp_resolve_tail_progress_segment(tail_segment_no, Decimal("0"), Decimal("0"))
                                twbp_update_progress(tail_display_total)
                                twbp_log(task_id, log_message('strategies_twbp.run_05'))
                        except FillEvidenceError as e:
                            add_priced_fill(priced_fills, e.quantity, e.average)
                            fill_errors.append(e)
                            filled_dec, value_dec = Decimal(str(e.quantity)), Decimal(str(e.quantity * e.average))
                            REAL_EXECUTION_LEDGER['filled_qty'] += filled_dec
                            REAL_EXECUTION_LEDGER['filled_value'] = Decimal(str(priced_fills["priced_fill_value"]))
                            twbp_resolve_tail_progress_segment(tail_segment_no, filled_dec, value_dec)
                            stop_reason, terminal_end_reason = str(e), 'FILL_EVIDENCE'
                            insufficient_funds_stop_event.set()
                            twbp_cancel_unreturned_children()
                            twbp_update_progress(tail_display_total)
                        except Exception as e:
                            twbp_resolve_tail_progress_segment(tail_segment_no, Decimal("0"), Decimal("0"))
                            twbp_update_progress(tail_display_total)
                            if is_insufficient_funds_error(e, context="scheduled"):
                                insufficient_funds_error_text = format_exchange_insufficient_funds_error(e)
                                if not continue_on_insufficient_funds:
                                    insufficient_funds_stop_event.set()
                            twbp_log(task_id, log_message('strategies_twbp.run_04', f"{e}"))
                    else:
                        twbp_log(task_id, log_message('strategies_twbp.run_03'))
                else:
                    twbp_log(
                        task_id,
                        log_message('strategies_twbp.run_02', f"{gap:.6f}", f"{min_gap_value_threshold:.6f}"),
                    )

            if insufficient_funds_stop_event.is_set():
                terminal_end_reason = terminal_end_reason or "INSUFFICIENT_FUNDS_STOP"
        else:
            twbp_log(task_id, log_message('strategies_twbp.run_01'))

        if fill_errors:
            twbp_update_progress(display_total)
            task = tasks_db[task_id]
            task['status'], task['error'] = 'FAILED', str(fill_errors[0])
            task['realtime_stats'].update(avg_price=0.0, filled_price=0.0)
            if any(error.quantity <= 0 for error in fill_errors):
                task['realtime_stats']['filled_qty'] = None
            if order_mode == 'BY_QUOTE' or any(error.quantity <= 0 for error in fill_errors):
                task['realtime_stats']['real_filled'] = None
            return

        gate_miss_banner = ""
        if (
            orders_launched <= 0
            and decision_evaluated > 0
            and price_gate_miss_count == decision_evaluated
        ):
            gate_miss_banner = (
                fi18n('ui.backend.text.twbp_run_040', {'p0': str(twbp_price_range_lower), 'p1': str(twbp_price_range_upper)})
            )

        latest_price_for_terminal = await feed.get_price(exchange_id, full_symbol_input, task_id=task_id)
        if latest_price_for_terminal <= 0:
            latest_price_for_terminal = last_seen_price if last_seen_price > 0 else 0.0
        terminal_result = build_twap_terminal_result(
            strategy_label="TWBP",
            order_mode=order_mode,
            target_amount=target_total_amount,
            filled_qty=REAL_EXECUTION_LEDGER['filled_qty'],
            filled_value=REAL_EXECUTION_LEDGER['filled_value'],
            latest_price=latest_price_for_terminal,
            cancelled_end_reason=is_cancelled_end_reason(terminal_end_reason),
            adapter=adapter,
            exchange_id=exchange_id,
            market_type=market_type,
            action=action,
            side=side,
            market_info=market_info,
            quantity_unit=base_currency,
        )
        twbp_log(
            task_id,
            build_twap_terminal_log_message(
                terminal_result,
                unit="U" if order_mode == 'BY_QUOTE' else base_currency,
                reason_label=terminal_end_reason or stop_reason or log_message('strategies_twbp.run_26'),
            ),
        )
        final_banner = merge_progress_banners(
            stop_reason,
            gate_miss_banner,
            twbp_build_frequency_floor_banner(),
        )
        apply_twap_terminal_result(
            tasks_db[task_id],
            terminal_result,
            error_banner=final_banner,
            sync_progress=lambda: twbp_update_progress(display_total),
        )

    except Exception as e:
        traceback.print_exc()
        tasks_db[task_id]['status'] = 'FAILED'; tasks_db[task_id]['error'] = str(e)
    finally:
        await feed.unsubscribe(exchange_id, full_symbol_input)
        if client and adapter:
            await adapter.close_client()


