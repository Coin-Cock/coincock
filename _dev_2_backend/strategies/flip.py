from main_app.log_text import log_message
import asyncio
from strategies.market_rules import get_task_market_info, prepare_exchange_market_rules as prepare_market_rules
import traceback
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, getcontext

from exchanges.core import extract_execution_identity
from exchanges.core.fill_progress import complete_fill_average, execution_priced_fill
from exchanges.core.symbol_input import build_exchange_symbol_input
from exchanges.fill_units import payload_filled_coin
from exchanges.fill_confirmation import (
    FillEvidenceError, OrderOutcomeUnknown, explicit_zero_fill, require_confirmed_fill, merge_fill_evidence,
)
from exchanges.quantity import adjust_coin_quantity
from exchanges.utils import dlog, fmt_price, format_log_time_utc, get_exchange_adapter
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules.module_limit_chase_settings import get_limit_chase_policy
from market_feed import feed
from methods.method_cancel_confirmation import confirm_order_cancel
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
from strategies.flip_stop import FlipStopExecution, execute_flip_stop_remainder, run_flip_order_leg
import order_driver

getcontext().prec = 50
PREMIUM_RATE = 0.0005
FLIP_PRICE_TYPE = 'MARK'


def can_skip_builtin_activation(task: dict, tasks_db: dict) -> tuple[bool, str]:
    if str(task.get("status") or "").upper() != "WAITING":
        return False, fi18n("ui.backend.text.builtin_activation_not_waiting")
    params = task.get("params", {}) or {}
    has_price = float(params.get("triggerPrice", 0.0) or 0.0) > 0 and str(params.get("triggerCondition") or "").strip()
    return (
        (True, fi18n("ui.backend.text.builtin_activation_skip_price_available"))
        if has_price
        else (False, fi18n("ui.backend.text.builtin_activation_none_available"))
    )


def flip_log(task_id, msg):
    t = format_log_time_utc(include_milliseconds=False)
    print(f"[{t}] [FLIP-{task_id[-6:]}] {msg}")


def flip_fmt_plain_num(value):
    try:
        text = format(Decimal(str(value)), 'f')
        if '.' in text:
            text = text.rstrip('0').rstrip('.')
        return text or '0'
    except Exception:
        return str(value)


def flip_parse_opt_float(value):
    if value is None or str(value).strip() == '':
        return None
    try:
        return float(value)
    except Exception:
        return None


def flip_fmt_final_price(value):
    try:
        if float(value or 0.0) <= 0:
            return "-"
    except Exception:
        return "-"
    return flip_fmt_plain_num(value)


def flip_normalize_regular_order_status(raw_status):
    status = str(raw_status or '').strip().lower()
    if status in {'new', 'open', 'pending', 'running', 'working', 'partially_filled', 'partiallyfilled'}:
        return 'RUNNING'
    if status in {'closed', 'filled', 'completed'}:
        return 'FILLED'
    if status in {'canceled', 'cancelled', 'expired'}:
        return 'CANCELLED'
    if status in {'failed', 'rejected'}:
        return 'FAILED'
    return 'UNKNOWN'


async def flip_query_regular_order_status(adapter, symbol, order_id, market_info=None):
    def to_float(value, default=0.0):
        try:
            return float(value)
        except Exception:
            return default

    payload = None
    status_data = None
    execution_identity = ""
    try:
        if hasattr(adapter, 'fetch_order'):
            payload = await adapter.fetch_order(order_id, symbol)
        elif getattr(adapter, 'client', None) and hasattr(adapter.client, 'fetch_order'):
            payload = await adapter.client.fetch_order(str(order_id), symbol)
    except Exception:
        payload = None
    payload = payload or {}
    raw_status = payload.get('status')
    filled_qty = payload_filled_coin(payload, market_info=market_info)
    reported_qty = filled_qty
    reported_zero = explicit_zero_fill(payload)
    avg_price = to_float(payload.get('average'), 0.0)
    price = to_float(payload.get('price'), 0.0)
    execution_identity = extract_execution_identity(payload)

    normalized_status = flip_normalize_regular_order_status(raw_status)
    need_status_fallback = not isinstance(payload, dict) or normalized_status == 'UNKNOWN'
    if (avg_price <= 0 or filled_qty <= 0) and (
        normalized_status in {'FILLED', 'CANCELLED', 'FAILED'}
        or filled_qty > 0
        or avg_price > 0
    ):
        need_status_fallback = True

    if need_status_fallback and hasattr(adapter, 'get_order_status'):
        try:
            status_data = await adapter.get_order_status(symbol, order_id)
        except Exception:
            status_data = None
        if isinstance(status_data, dict):
            status_raw = status_data.get('status')
            if normalized_status == 'UNKNOWN' or status_raw:
                raw_status = status_raw or raw_status
                normalized_status = flip_normalize_regular_order_status(raw_status)
            status_filled = payload_filled_coin(status_data, market_info=market_info)
            if status_raw:
                reported_qty = status_filled
                reported_zero = explicit_zero_fill(status_data)
            status_avg = to_float(status_data.get('avg_price') or status_data.get('average'), 0.0)
            filled_qty, avg_price = merge_fill_evidence(filled_qty, avg_price, status_filled, status_avg)
            execution_identity = extract_execution_identity(status_data) or execution_identity

    if normalized_status == 'FILLED' or (normalized_status in {'CANCELLED', 'FAILED'} and filled_qty > 0):
        require_confirmed_fill(order_id, filled_qty, avg_price)
    return {
        'raw_status': raw_status,
        'normalized_status': normalized_status,
        'filled_qty': filled_qty,
        'avg_price': avg_price,
        'price': price,
        'execution_identity': execution_identity,
        'quantity_confirmed': reported_qty >= filled_qty and (reported_qty > 0 or reported_zero),
    }


async def flip_query_conditional_stop_status(adapter, symbol, order_id, market_info=None, *, known_child_id=None, **known):
    result = await query_exchange_conditional_status(adapter, symbol, order_id, market_info=market_info, **known)
    child_id = result['child_order_id'] or known_child_id
    if not child_id or str(child_id) == str(order_id) or result['normalized_status'] not in {'FILLED', 'CANCELLED', 'FAILED'}:
        return result
    child = await flip_query_regular_order_status(adapter, symbol, child_id, market_info=market_info)
    quantity, average = merge_fill_evidence(
        result['filled_qty'], result['avg_price'], child['filled_qty'], child['avg_price'],
    )
    return {
        **result,
        'child_order_id': child_id,
        'normalized_status': child['normalized_status'],
        'filled_qty': quantity,
        'avg_price': average,
        'execution_identity': child['execution_identity'] or result['execution_identity'],
        'info': {
            'triggered': True,
            'filled_qty': child['filled_qty'],
            'fill_quantity_confirmed': child['quantity_confirmed'],
        },
    }


def flip_calc_hard_stop(entry_price, is_long):
    return entry_price * (1 + PREMIUM_RATE) if is_long else entry_price * (1 - PREMIUM_RATE)


def flip_calc_activation_price(entry_price, is_long, roi_pct):
    if roi_pct is None or roi_pct <= 0:
        return None
    roi_ratio = roi_pct / 100.0
    return entry_price * (1 + roi_ratio) if is_long else entry_price * (1 - roi_ratio)


def flip_calc_be_monitor_stop(entry_price, extreme_price, is_long, roi_pct, tracking_enabled):
    activation_price = flip_calc_activation_price(entry_price, is_long, roi_pct)
    if activation_price is None:
        return None, None
    hard_stop = flip_calc_hard_stop(entry_price, is_long)
    if not tracking_enabled:
        return hard_stop, activation_price
    callback_ratio = abs(activation_price - hard_stop) / activation_price if activation_price > 0 else 0.0
    if callback_ratio < 0.0001:
        return hard_stop, activation_price
    if is_long:
        return max(extreme_price * (1 - callback_ratio), hard_stop), activation_price
    return min(extreme_price * (1 + callback_ratio), hard_stop), activation_price


def flip_calc_ratio_stop(entry_price, is_long, ratio_pct):
    if ratio_pct is None or ratio_pct <= 0:
        return None
    ratio = ratio_pct / 100.0
    return entry_price * (1 - ratio) if is_long else entry_price * (1 + ratio)


def flip_calc_trailing_stop(extreme_price, is_long, ratio_pct):
    if ratio_pct is None or ratio_pct <= 0:
        return None
    ratio = ratio_pct / 100.0
    return extreme_price * (1 - ratio) if is_long else extreme_price * (1 + ratio)


def flip_calc_trailing_stop_by_price(extreme_price, is_long, distance_price):
    if distance_price is None or distance_price <= 0:
        return None
    return extreme_price - distance_price if is_long else extreme_price + distance_price


def flip_calc_stop_distance_by_price(entry_price, stop_price, is_long):
    if stop_price is None or stop_price <= 0:
        return None
    distance = entry_price - stop_price if is_long else stop_price - entry_price
    return distance if distance > 0 else None

async def run(task_id: str, tasks_db: dict, cancel_event: asyncio.Event, **kwargs):
    exchange_id = kwargs.get('exchange')
    account = kwargs.get('account')
    market_type = 'FUTURES'
    symbol_raw = str(kwargs.get('symbol') or '').strip().upper()
    quote = str(kwargs.get('quote_currency') or kwargs.get('quoteCurrency') or '').strip().upper()
    full_symbol = build_exchange_symbol_input(
        exchange_id,
        symbol_raw,
        quote,
        hyperliquid_dex_type=kwargs.get('hyperliquid_dex_type') or kwargs.get('hyperliquidDexType'),
    )
    qty_unit = extract_fill_qty_unit(symbol_raw)
    init_side = str(kwargs.get('side') or 'BUY').strip().upper()
    order_mode = str(kwargs.get('orderMode') or 'BY_QUOTE').strip().upper()
    amount_param = float(kwargs.get('amount') or 0.0)
    trigger_price = float(kwargs.get('triggerPrice') or 0.0)
    trigger_condition = str(kwargs.get('triggerCondition') or '>=').strip()
    raw_action = kwargs.get('flipAction', kwargs.get('flip_action', 'OPEN'))
    init_action = str(raw_action or 'OPEN').strip().upper()
    open_exec = str(kwargs.get('openExecutionMethod') or 'CHASE').strip().upper()
    stop_loss_price = float(kwargs.get('stopLossPrice') or 0.0)
    stop_loss_exec = str(kwargs.get('stopLossExecutionMethod') or 'MARKET').strip().upper()
    flip_mode = str(kwargs.get('flipMode') or 'SIMULTANEOUS').strip().upper()
    reverse_exec = str(kwargs.get('reverseExecutionMethod') or 'CHASE').strip().upper()
    reverse_ratio = float(kwargs.get('reverseRatio') or 0.0)
    forward_take_profit_price = float(kwargs.get('forwardTakeProfitPrice') or 0.0)
    forward_be_method = str(kwargs.get('forwardBeMethod') or 'NONE').strip().upper()
    reverse_be_method = str(kwargs.get('reverseBeMethod') or 'NONE').strip().upper()
    reverse_take_profit_price = float(kwargs.get('reverseTakeProfitPrice') or 0.0)
    reverse_stop_method = str(kwargs.get('reverseStopMethod') or 'NONE').strip().upper()
    forward_be_roi = flip_parse_opt_float(kwargs.get('forwardBeRoi'))
    reverse_be_roi = flip_parse_opt_float(kwargs.get('reverseBeRoi'))
    reverse_stop_price = flip_parse_opt_float(kwargs.get('reverseStopPrice'))

    # A net position cannot distinguish simultaneous close and reverse fills.
    if str(exchange_id).lower() == 'hyperliquid' and flip_mode == 'SIMULTANEOUS':
        error = fi18n("ui.backend.text.flip_requires_sequential_one_way")
        tasks_db[task_id].update(status='FAILED', error=error, progress=error)
        return

    adapter = None
    client = None
    p1_tp_order_id = None
    p1_be_order_id = None
    p2_tp_order_id = None
    p2_be_order_id = None
    p2_stop_order_id = None
    p1_tp_order_mark_price = 0.0
    p1_be_order_mark_price = 0.0
    p2_tp_order_mark_price = 0.0
    p2_be_order_mark_price = 0.0
    p2_stop_order_mark_price = 0.0
    forward_stop_task = None
    step_errors = {}
    active_step_key = 'P1_OPEN'

    tasks_db[task_id]['realtime_stats'] = {
        'current_price': 0.0,
        'state': 'INIT',
        'phase': 1,
        'p1_entry': 0.0,
        'p1_qty': 0.0,
        'p1_extreme': 0.0,
        'p2_entry': 0.0,
        'p2_qty': 0.0,
        'p2_extreme': 0.0,
        'sl_price': stop_loss_price,
        'sl_filled_price': 0.0,
        'filled_qty': 0.0,
        'filled_price': 0.0,
        'final_reason': '',
        'p1_tp_status': 'INACTIVE',
        'p1_be_status': 'INACTIVE',
        'p1_stop_status': 'INACTIVE',
        'p2_tp_status': 'INACTIVE',
        'p2_be_status': 'INACTIVE',
        'p2_stop_status': 'INACTIVE',
        'cfg_init_side': init_side,
        'cfg_init_action': init_action,
        'cfg_forward_take_profit_price': forward_take_profit_price,
        'cfg_forward_be_method': forward_be_method,
        'cfg_forward_be_roi': forward_be_roi,
        'cfg_reverse_be_method': reverse_be_method,
        'cfg_reverse_be_roi': reverse_be_roi,
        'cfg_reverse_take_profit_price': reverse_take_profit_price,
        'cfg_reverse_stop_method': reverse_stop_method,
        'cfg_reverse_stop_price': reverse_stop_price,
        'cfg_premium_rate': PREMIUM_RATE * 100,
        'child_step_records': {},
    }
    stats = tasks_db[task_id]['realtime_stats']
    p1_open_label = fi18n("ui.backend.text.flip_step_forward_open")
    p1_takeover_label = fi18n("ui.backend.text.flip_step_forward_takeover")
    p1_tp_label = fi18n("ui.backend.text.flip_step_forward_take_profit")
    p1_be_label = fi18n("ui.backend.text.flip_step_forward_be")
    p1_sl_label = fi18n("ui.backend.text.flip_step_forward_stop_loss")
    p2_open_label = fi18n("ui.backend.text.flip_step_reverse_open")
    p2_tp_label = fi18n("ui.backend.text.flip_step_reverse_take_profit")
    p2_sl_label = fi18n("ui.backend.text.flip_step_reverse_stop_loss")
    p2_be_label = fi18n("ui.backend.text.flip_step_reverse_be")
    step_labels = {
        'P1_OPEN': p1_open_label, 'P1_TP': p1_tp_label, 'P1_BE': p1_be_label, 'P1_SL': p1_sl_label,
        'P2_OPEN': p2_open_label, 'P2_TP': p2_tp_label, 'P2_BE': p2_be_label, 'P2_SL': p2_sl_label,
    }
    final_step_specs = (
        ('P1_OPEN', '1.0', fi18n('ui.backend.text.flip_run_001')),
        ('P1_TP', '1.1', fi18n('ui.backend.text.flip_run_002')),
        ('P1_BE', '1.2', fi18n('ui.backend.text.flip_run_003')),
        ('P1_SL', '2.0', fi18n('ui.backend.text.flip_run_004')),
        ('P2_OPEN', '3.0', fi18n('ui.backend.text.flip_run_005')),
        ('P2_TP', '3.1', fi18n('ui.backend.text.flip_run_006')),
        ('P2_BE', '3.2', fi18n('ui.backend.text.flip_run_007')),
        ('P2_SL', '3.3', fi18n('ui.backend.text.flip_run_008')),
    )

    def record_step(
        step_key,
        label,
        actual_qty,
        target_qty,
        state,
        *,
        avg_price=0.0,
        order_price=0.0,
        executed=True,
        execution_identity="",
        required=True,
    ):
        upsert_child_step(
            stats['child_step_records'],
            step_key,
            label=label,
            actual_qty=actual_qty,
            target_qty=target_qty,
            unit=symbol_raw,
            state=state,
            required=required,
        )
        record = stats['child_step_records'].get(str(step_key))
        if isinstance(record, dict):
            record['avg_price'] = float(avg_price or 0.0)
            record['order_price'] = float(order_price or 0.0)
            record['executed'] = bool(executed)
            record['execution_identity'] = execution_identity or ""

    def mark_step_unknown(step_key, *, target_qty=0.0, evidence=None, waiting=False):
        records = stats['child_step_records']
        if step_key not in records:
            record_step(step_key, step_labels[step_key], 0, target_qty, 'RUNNING' if waiting else 'NONE')
        step = records[step_key]
        if evidence is not None:
            step['actual_qty'], step['avg_price'] = merge_fill_evidence(
                step['actual_qty'], step['avg_price'], evidence.quantity, evidence.average,
            )
        step['outcome_unknown'] = True

    def reflect_order_status(step_key, target_qty, status):
        records = stats['child_step_records']
        if status == 'UNKNOWN':
            mark_step_unknown(step_key, target_qty=target_qty, waiting=True)
        elif records.get(step_key, {}).get('outcome_unknown'):
            if records[step_key]['state'] == 'RUNNING' and not records[step_key]['actual_qty']:
                records.pop(step_key)
            else:
                records[step_key].pop('outcome_unknown')

    def build_terminal_progress_text():
        records = stats.get('child_step_records')
        if not isinstance(records, dict):
            return ''
        lines = []
        for step_key, step_no, step_label in final_step_specs:
            step = records.get(step_key)
            if not isinstance(step, dict) or step.get('executed') is False:
                continue
            actual_qty = float(step.get('actual_qty') or 0.0)
            unknown = bool(step.get('outcome_unknown'))
            if actual_qty <= 0 and not unknown:
                continue
            target_qty = float(step.get('target_qty') or 0.0)
            state = str(step.get('state') or '').strip().upper()
            state_text = fi18n('ui.backend.text.flip_build_terminal_progress_text_001') if state == 'FULL' else fi18n('ui.backend.text.flip_build_terminal_progress_text_002')
            unit = str(step.get('unit') or symbol_raw or '').strip()
            unit_suffix = f" {unit}" if unit else ""
            title = f"{step_no} {step_label}"
            lines.append(
                title + fi18n('ui.backend.text.flip_step_unknown_suffix') if unknown else f"{title} - {state_text}"
            )
            lines.append(
                fi18n('ui.backend.text.flip_build_terminal_progress_text_003', {
                    'p0': '--' if unknown else flip_fmt_final_price(step.get('avg_price')),
                    'p1': '--' if unknown else flip_fmt_final_price(step.get('order_price')),
                })
            )
            lines.append(
                fi18n('ui.backend.text.flip_build_terminal_progress_text_004', {
                    'p0': '--' if unknown else flip_fmt_plain_num(actual_qty),
                    'p1': '--' if unknown else flip_fmt_plain_num(target_qty), 'p2': unit_suffix,
                })
            )
        return "\n".join(lines)

    def submit_failed(label):
        return fi18n("ui.backend.text.flip_submit_failed", {"p0": label})

    def submit_failed_with_reason(label, reason):
        return fi18n("ui.backend.text.flip_submit_failed_with_reason", {"p0": label, "p1": str(reason)})

    def refill_failed(label):
        return fi18n("ui.backend.text.flip_refill_failed", {"p0": label})

    def refill_failed_with_reason(label, reason):
        return fi18n("ui.backend.text.flip_refill_failed_with_reason", {"p0": label, "p1": str(reason)})

    def order_failed(label):
        return fi18n("ui.backend.text.flip_order_cancelled_or_failed", {"p0": label})

    def step_finished(label):
        return fi18n("ui.backend.text.flip_step_finished", {"p0": label})

    def exit_with_price(label, price):
        return fi18n("ui.backend.text.flip_exit_with_price", {"p0": label, "p1": fmt_price(price)})

    def exit_failed(label):
        return fi18n("ui.backend.text.flip_exit_failed", {"p0": label})

    def partial_qty(label, actual_qty, target_qty):
        return fi18n(
            "ui.backend.text.flip_partial_qty",
            {"p0": label, "p1": flip_fmt_plain_num(actual_qty), "p2": flip_fmt_plain_num(target_qty)},
        )

    def not_full_qty(label, actual_qty, target_qty):
        return fi18n(
            "ui.backend.text.flip_not_full_qty",
            {"p0": label, "p1": flip_fmt_plain_num(actual_qty), "p2": flip_fmt_plain_num(target_qty)},
        )

    def collect_errors(error=''):
        return '\n'.join(dict.fromkeys(message for message in (*step_errors.values(), error) if message))

    async def finalize_rollup(success_progress, final_reason, fallback_error=''):
        if forward_stop_task is not None:
            await asyncio.shield(forward_stop_task)
        stats['final_reason'] = final_reason
        rollup_state, banner = summarize_child_steps(stats.get('child_step_records'))
        tasks_db[task_id]['progress'] = build_terminal_progress_text() or success_progress
        error = collect_errors(tasks_db[task_id].get('error'))
        if rollup_state == 'FULL' and not error:
            tasks_db[task_id]['status'] = 'COMPLETED'
            tasks_db[task_id].pop('error', None)
            return
        if stats.get('child_step_records'):
            tasks_db[task_id]['status'] = 'PARTIAL'
            tasks_db[task_id]['error'] = (
                error
                or banner
                or fallback_error
                or fi18n("ui.backend.text.partial_completed")
            )
            return
        tasks_db[task_id]['status'] = 'FAILED'
        tasks_db[task_id]['error'] = error or fallback_error or fi18n("ui.backend.text.execution_failed")

    async def finalize_interrupted(error_msg, progress_text, final_reason):
        if forward_stop_task is not None:
            await asyncio.shield(forward_stop_task)
        stats['final_reason'] = final_reason
        tasks_db[task_id]['progress'] = build_terminal_progress_text() or progress_text
        has_fill = any(float(step.get('actual_qty') or 0.0) > 0 for step in stats.get('child_step_records', {}).values())
        tasks_db[task_id]['status'] = 'PARTIAL' if has_fill else 'FAILED'
        tasks_db[task_id]['error'] = collect_errors(error_msg)

    async def cancel_regular_order(symbol, order_id):
        if not order_id:
            return
        try:
            await adapter.cancel_order(symbol, order_id)
        except Exception:
            pass

    async def cancel_exchange_stop(symbol, order_id):
        if not order_id:
            return
        try:
            cancel_conditional = getattr(adapter, 'cancel_conditional_order', None)
            if callable(cancel_conditional):
                await cancel_conditional(symbol, order_id)
            else:
                await adapter.cancel_order(symbol, order_id)
        except Exception:
            pass

    async def capture_order_mark_price(symbol):
        try:
            mark_price = await feed.get_price(exchange_id, full_symbol, task_id=task_id, price_type=FLIP_PRICE_TYPE)
        except Exception:
            mark_price = 0.0
        try:
            mark_price = float(mark_price or 0.0)
        except Exception:
            mark_price = 0.0
        if mark_price > 0:
            return mark_price
        try:
            return float(await adapter.get_mark_price(symbol) or 0.0)
        except Exception:
            return 0.0

    async def place_post_only_tp(symbol, side, qty, price):
        tick = Decimal(str(market_info['tick_size']))
        if tick > 0:
            rounding = ROUND_CEILING if side.upper() == 'SELL' else ROUND_FLOOR
            price = float((Decimal(str(price)) / tick).to_integral_value(rounding=rounding) * tick)
        order_mark_price = await capture_order_mark_price(symbol)
        order_id = await adapter.place_limit_common(symbol, side, qty, price, action='CLOSE', postOnly=True)
        if not order_id:
            raise OrderOutcomeUnknown()
        return order_id, order_mark_price

    async def settle_competing_exit(order_id, *, conditional, step_key, label, qty, order_price, stopping=False):
        if not order_id:
            return Decimal(0)
        cancel_order = cancel_exchange_stop if conditional else cancel_regular_order
        query_order = flip_query_conditional_stop_status if conditional else flip_query_regular_order_status
        record = stats['child_step_records'].get(step_key) or {}
        known_qty, known_avg = record.get('actual_qty', 0.0), record.get('avg_price', 0.0)
        child_id = None

        async def fetch():
            nonlocal known_qty, known_avg, child_id
            try:
                known_child = {'known_child_id': child_id} if conditional else {}
                result = await query_order(adapter, real_symbol, order_id, market_info=market_info, **known_child)
            except FillEvidenceError as exc:
                known_qty, known_avg = merge_fill_evidence(known_qty, known_avg, exc.quantity, exc.average)
                mark_step_unknown(step_key, target_qty=qty, waiting=True)
                return None
            if conditional and result['child_order_id']:
                child_id = result['child_order_id']
            filled_qty, avg_price = result['filled_qty'], result['avg_price']
            known_qty, known_avg = merge_fill_evidence(known_qty, known_avg, filled_qty, avg_price)
            if result['normalized_status'] == 'UNKNOWN':
                mark_step_unknown(step_key, target_qty=qty, waiting=True)
            return result

        async def cancel():
            await cancel_order(real_symbol, order_id)
            if child_id and str(child_id) != str(order_id):
                await cancel_regular_order(real_symbol, child_id)

        def confirmed(result):
            if conditional:
                raw_quantity = payload_filled_coin(result['info'], market_info=market_info)
                quantity_confirmed = result['info'].get('fill_quantity_confirmed') is not False and raw_quantity >= known_qty and (
                    raw_quantity > 0 or explicit_zero_fill(result['info'])
                    or (result['info'].get('triggered') is False and not result['child_order_id'])
                )
            else:
                quantity_confirmed = result['quantity_confirmed']
            return (result['normalized_status'] in {'FILLED', 'CANCELLED', 'FAILED'}
                    and result['filled_qty'] >= known_qty and quantity_confirmed
                    and (not known_qty or known_avg > 0))

        while True:
            result = await confirm_order_cancel(fetch, cancel, confirmed, retry_seconds=0.3)
            if result or not stopping:
                break
            mark_step_unknown(step_key, target_qty=qty, waiting=True)
            await asyncio.sleep(0.3)
        if known_qty > 0:
            fill_state = classify_fill_completion(adapter, known_qty, qty) if result else 'PARTIAL'
            record_step(step_key, label, known_qty, qty, fill_state,
                        avg_price=known_avg, order_price=order_price,
                        execution_identity=(result or {}).get('execution_identity') or record.get('execution_identity', ''),
                        required=record.get('required', False))
        if result is None:
            mark_step_unknown(step_key, target_qty=qty)
            raise OrderOutcomeUnknown(order_id, known_qty, known_avg, quantity_in_coin=True)
        reflect_order_status(step_key, qty, result['normalized_status'])
        return Decimal(str(known_qty))

    async def settle_filled_take_profit(order_id, step_key, qty, order_price, snapshot):
        label = step_labels[step_key]
        filled_qty, avg_price = snapshot['filled_qty'], snapshot['avg_price']
        record_step(step_key, label, filled_qty, qty, classify_fill_completion(adapter, filled_qty, qty),
                    avg_price=avg_price, order_price=order_price,
                    execution_identity=snapshot['execution_identity'] or 'maker')
        if snapshot['normalized_status'] not in {'FILLED', 'CANCELLED', 'FAILED'} or not snapshot['quantity_confirmed']:
            tasks_db[task_id]['status'] = 'SETTLING'
            await settle_competing_exit(
                order_id, conditional=False, step_key=step_key, label=label, qty=qty, order_price=order_price,
            )
        record = stats['child_step_records'][step_key]
        stats.update(filled_qty=record['actual_qty'], filled_price=record['avg_price'])
        if record['state'] == 'PARTIAL':
            tasks_db[task_id]['error'] = partial_qty(label, record['actual_qty'], qty)
        return record['avg_price']

    def publish_stop(execution, *, step_key, label):
        record_step(step_key, label, execution.quantity, execution.target, execution.state,
                    avg_price=execution.average, order_price=execution.order_price,
                    execution_identity=execution.identity)
        if step_key == 'P1_SL':
            stats['sl_filled_price'] = execution.average
        else:
            stats['filled_qty'] = float(execution.quantity)
            stats['filled_price'] = execution.average

    async def execute_stop(step_key, label, side, qty, execution_method, execution=None):
        execution = execution if execution is not None else FlipStopExecution(qty, market_info['step_size'])
        status_key = 'p1_stop_status' if step_key == 'P1_SL' else 'p2_stop_status'
        stats[status_key] = 'RUNNING'

        async def dispatch(remaining):
            return await run_flip_order_leg(
                flip_execute_trade_wrapper,
                adapter, client, full_symbol, side, 'CLOSE', remaining, 'BY_BASE', execution_method,
                task_id, step_key, cancel_event, market_type,
            )

        try:
            await execute_flip_stop_remainder(
                execution, dispatch, lambda result: publish_stop(result, step_key=step_key, label=label), cancel_event,
            )
        except Exception as exc:
            step_errors[step_key] = submit_failed_with_reason(label, exc)
            stats['child_step_records'][step_key]['state'] = 'PARTIAL' if execution.quantity else 'NONE'
            if isinstance(exc, FillEvidenceError):
                mark_step_unknown(step_key)
            stats[status_key] = 'FAILED'
            return False
        if execution.state == 'FULL':
            stats[status_key] = 'FILLED'
            return True
        stats[status_key] = 'CANCELLED' if cancel_event.is_set() else 'FAILED'
        step_errors[step_key] = not_full_qty(label, execution.quantity, execution.target)
        return False

    flip_log(task_id, log_message('strategies_flip.run_11', f"{init_side}", f"{flip_mode}"))
    await feed.subscribe(exchange_id, full_symbol, task_id=task_id, price_type=FLIP_PRICE_TYPE)

    try:
        if trigger_price > 0:
            tasks_db[task_id]['status'] = 'WAITING'
            stats['state'] = 'WAITING_TRIGGER'
            while not cancel_event.is_set():
                if consume_skip_builtin_activation(tasks_db[task_id]):
                    tasks_db[task_id]['status'] = 'RUNNING'
                    tasks_db[task_id]['progress'] = fi18n("ui.backend.text.flip_skip_builtin_activation_started")
                    break
                current_price = await feed.get_price(exchange_id, full_symbol, task_id=task_id, price_type=FLIP_PRICE_TYPE)
                stats['current_price'] = current_price
                if current_price <= 0:
                    tasks_db[task_id]['progress'] = fi18n("ui.backend.text.flip_waiting_market_data")
                    await asyncio.sleep(1)
                    continue
                hit = current_price >= trigger_price if trigger_condition == '>=' else current_price <= trigger_price
                tasks_db[task_id]['progress'] = fi18n(
                    "ui.backend.text.flip_waiting_price_trigger",
                    {"p0": trigger_condition, "p1": trigger_price, "p2": fmt_price(current_price)},
                )
                if hit:
                    break
                await asyncio.sleep(0.5)
        if cancel_event.is_set():
            return

        adapter = await get_exchange_adapter(exchange_id, account, market_type=market_type)
        client = await adapter.init_client()
        market_info = await get_task_market_info(adapter, full_symbol)
        real_symbol = market_info['symbol']
        tasks_db[task_id]['status'] = 'RUNNING'

        if init_action == 'OPEN':
            tasks_db[task_id]['progress'] = fi18n("ui.backend.text.flip_forward_opening")
            p1_qty, p1_entry, p1_target_qty, p1_open_state, p1_open_order_mark_price, p1_open_identity = await flip_execute_trade_wrapper(
                adapter, client, full_symbol, init_side, 'OPEN', amount_param, order_mode, open_exec, task_id, 'P1_OPEN', cancel_event, market_type
            )
            if p1_qty > 0:
                require_confirmed_fill(None, p1_qty, p1_entry)
            record_step('P1_OPEN', p1_open_label, p1_qty, p1_target_qty, p1_open_state, avg_price=p1_entry, order_price=p1_open_order_mark_price, execution_identity=p1_open_identity)
        else:
            tasks_db[task_id]['progress'] = fi18n("ui.backend.text.flip_taking_over_position")
            while not cancel_event.is_set():
                p1_entry = await feed.get_price(exchange_id, full_symbol, task_id=task_id, price_type=FLIP_PRICE_TYPE)
                if p1_entry is not None and 0 < p1_entry < float("inf"):
                    break
                if order_mode == 'BY_QUOTE':
                    p1_entry = await adapter.get_mark_price(real_symbol)
                    if p1_entry is not None and 0 < p1_entry < float("inf"):
                        break
                await asyncio.sleep(1)
            if cancel_event.is_set():
                return
            raw_coins = amount_param / p1_entry if order_mode == 'BY_QUOTE' else amount_param
            p1_qty = float(adjust_coin_quantity(adapter, raw_coins, market_info))
            record_step('P1_OPEN', p1_takeover_label, p1_qty, p1_qty, 'FULL', avg_price=p1_entry, order_price=p1_entry, executed=False)
        if p1_qty <= 0:
            await finalize_interrupted(
                fi18n("ui.backend.text.flip_forward_position_empty"),
                fi18n("ui.backend.text.flip_forward_init_failed"),
                'P1_OPEN',
            )
            return

        stats['p1_qty'] = p1_qty
        stats['p1_entry'] = p1_entry
        stats['p1_extreme'] = p1_entry
        is_p1_long = init_side == 'BUY'
        p1_close_side = 'SELL' if is_p1_long else 'BUY'
        if forward_take_profit_price > 0:
            active_step_key = 'P1_TP'
            try:
                p1_tp_order_id, p1_tp_order_mark_price = await place_post_only_tp(real_symbol, p1_close_side, p1_qty, forward_take_profit_price)
                stats['p1_tp_status'] = 'PLACED'
            except Exception as exc:
                if isinstance(exc, FillEvidenceError):
                    mark_step_unknown('P1_TP', target_qty=p1_qty, evidence=exc)
                await finalize_interrupted(submit_failed_with_reason(p1_tp_label, exc), submit_failed(p1_tp_label), 'P1_TP')
                return

        p1_be_activated = False
        stats['state'] = 'PHASE_1'
        while not cancel_event.is_set():
            current_price = await feed.get_price(exchange_id, full_symbol, task_id=task_id, price_type=FLIP_PRICE_TYPE)
            stats['current_price'] = current_price
            if current_price <= 0:
                await asyncio.sleep(1)
                continue
            tasks_db[task_id]['progress'] = fi18n(
                "ui.backend.text.flip_forward_monitoring",
                {"p0": fmt_price(current_price), "p1": fmt_price(stop_loss_price)},
            )
            stats['p1_extreme'] = max(stats['p1_extreme'], current_price) if is_p1_long else min(stats['p1_extreme'], current_price)

            if p1_tp_order_id:
                active_step_key = 'P1_TP'
                tp_data = await flip_query_regular_order_status(adapter, real_symbol, p1_tp_order_id, market_info=market_info)
                stats['p1_tp_status'] = tp_data['normalized_status']
                reflect_order_status('P1_TP', p1_qty, tp_data['normalized_status'])
                if tp_data['filled_qty'] > 0:
                    filled_price = await settle_filled_take_profit(p1_tp_order_id, 'P1_TP', p1_qty, p1_tp_order_mark_price, tp_data)
                    p1_tp_order_id = None
                    await finalize_rollup(exit_with_price(p1_tp_label, filled_price), 'P1_TP', tasks_db[task_id].get('error') or exit_failed(p1_tp_label))
                    return
                if tp_data['normalized_status'] == 'CANCELLED':
                    dlog(f'FLIP-{task_id[-6:]}_PHASE1', log_message('strategies_flip.run_10'))
                    try:
                        p1_tp_order_id, p1_tp_order_mark_price = await place_post_only_tp(real_symbol, p1_close_side, p1_qty, forward_take_profit_price)
                        stats['p1_tp_status'] = 'PLACED'
                        dlog(f'FLIP-{task_id[-6:]}_PHASE1', log_message('strategies_flip.run_09', f"{p1_tp_order_id}"))
                        continue
                    except Exception as exc:
                        if isinstance(exc, FillEvidenceError):
                            mark_step_unknown('P1_TP', target_qty=p1_qty, evidence=exc)
                        await finalize_interrupted(refill_failed_with_reason(p1_tp_label, exc), refill_failed(p1_tp_label), 'P1_TP')
                        return
                if tp_data['normalized_status'] == 'FAILED':
                    await finalize_interrupted(order_failed(p1_tp_label), step_finished(p1_tp_label), 'P1_TP')
                    return

            if p1_be_order_id:
                active_step_key = 'P1_BE'
                be_data = await flip_query_conditional_stop_status(adapter, real_symbol, p1_be_order_id, market_info=market_info)
                stats['p1_be_status'] = be_data['normalized_status']
                reflect_order_status('P1_BE', p1_qty, be_data['normalized_status'])
                if be_data['normalized_status'] == 'FILLED':
                    filled_qty = float(be_data.get('filled_qty') or 0.0)
                    if filled_qty <= 0:
                        record_step('P1_BE', p1_be_label, 0.0, p1_qty, 'NONE', order_price=p1_be_order_mark_price)
                        await finalize_interrupted(order_failed(p1_be_label), step_finished(p1_be_label), 'P1_BE')
                        return
                    filled_price = float(be_data.get('avg_price') or 0.0)
                    record_step('P1_BE', p1_be_label, filled_qty, p1_qty, 'FULL', avg_price=filled_price, order_price=p1_be_order_mark_price, execution_identity=be_data.get('execution_identity'))
                    stats['filled_qty'] = filled_qty
                    stats['filled_price'] = filled_price
                    await finalize_rollup(exit_with_price(p1_be_label, filled_price), 'P1_BE')
                    return
                if be_data['normalized_status'] == 'CANCELLED':
                    dlog(f'FLIP-{task_id[-6:]}_PHASE1', log_message('strategies_flip.run_08'))
                    try:
                        p1_be_order_mark_price = await capture_order_mark_price(real_symbol)
                        p1_be_order_id = await adapter.place_stop_order(real_symbol, p1_close_side, p1_qty, flip_calc_hard_stop(p1_entry, is_p1_long), reduce_only=True)
                        stats['p1_be_status'] = 'PLACED'
                        dlog(f'FLIP-{task_id[-6:]}_PHASE1', log_message('strategies_flip.run_07', f"{p1_be_order_id}"))
                        continue
                    except Exception as exc:
                        if isinstance(exc, FillEvidenceError):
                            mark_step_unknown('P1_BE', target_qty=p1_qty, evidence=exc)
                        await finalize_interrupted(refill_failed_with_reason(p1_be_label, exc), refill_failed(p1_be_label), 'P1_BE')
                        return
                if be_data['normalized_status'] == 'FAILED':
                    filled_qty = float(be_data.get('filled_qty') or 0.0)
                    filled_price = float(be_data.get('avg_price') or 0.0)
                    record_step('P1_BE', p1_be_label, filled_qty, p1_qty, 'PARTIAL' if filled_qty > 0 else 'NONE', avg_price=filled_price, order_price=p1_be_order_mark_price, execution_identity=be_data.get('execution_identity'))
                    tasks_db[task_id]['error'] = order_failed(p1_be_label)
                    await finalize_rollup(step_finished(p1_be_label), 'P1_BE', tasks_db[task_id]['error'])
                    return

            activation_price = flip_calc_activation_price(p1_entry, is_p1_long, forward_be_roi)
            if forward_be_method != 'NONE' and activation_price is not None and not p1_be_activated:
                hit_activation = current_price >= activation_price if is_p1_long else current_price <= activation_price
                if hit_activation:
                    p1_be_activated = True
                    if forward_be_method == 'MARKET_EXCHANGE':
                        active_step_key = 'P1_BE'
                        try:
                            p1_be_order_mark_price = await capture_order_mark_price(real_symbol)
                            p1_be_order_id = await adapter.place_stop_order(real_symbol, p1_close_side, p1_qty, flip_calc_hard_stop(p1_entry, is_p1_long), reduce_only=True)
                            stats['p1_be_status'] = 'PLACED'
                        except Exception as exc:
                            if isinstance(exc, FillEvidenceError):
                                mark_step_unknown('P1_BE', target_qty=p1_qty, evidence=exc)
                            await finalize_interrupted(submit_failed_with_reason(p1_be_label, exc), submit_failed(p1_be_label), 'P1_BE')
                            return
                    else:
                        stats['p1_be_status'] = 'ACTIVE'

            if p1_be_activated and forward_be_method not in {'NONE', 'MARKET_EXCHANGE'}:
                be_stop, _ = flip_calc_be_monitor_stop(
                    p1_entry,
                    stats['p1_extreme'],
                    is_p1_long,
                    forward_be_roi,
                    forward_be_method in {'MARKET_MONITOR', 'CHASE_MONITOR'},
                )
                be_hit = current_price <= be_stop if is_p1_long else current_price >= be_stop
                if be_stop and be_hit:
                    active_step_key = 'P1_BE'
                    exec_mode = 'CHASE' if 'CHASE' in forward_be_method else 'MARKET'
                    filled_qty, filled_price, target_qty, fill_state, order_mark_price, p1_be_identity = await flip_execute_trade_wrapper(
                        adapter, client, full_symbol, p1_close_side, 'CLOSE', p1_qty, 'BY_BASE', exec_mode, task_id, 'P1_BE', cancel_event, market_type
                    )
                    record_step('P1_BE', p1_be_label, filled_qty, target_qty, fill_state, avg_price=filled_price, order_price=order_mark_price, execution_identity=p1_be_identity)
                    stats['filled_qty'] = filled_qty
                    stats['filled_price'] = filled_price
                    if fill_state == 'PARTIAL':
                        tasks_db[task_id]['error'] = partial_qty(p1_be_label, filled_qty, target_qty)
                    await finalize_rollup(exit_with_price(p1_be_label, filled_price), 'P1_BE', tasks_db[task_id].get('error') or exit_failed(p1_be_label))
                    return

            sl_hit = current_price <= stop_loss_price if is_p1_long else current_price >= stop_loss_price
            if sl_hit:
                break
            await asyncio.sleep(0.5)

        if cancel_event.is_set():
            return

        stats['state'] = 'FLIPPING'
        tasks_db[task_id]['status'] = 'SETTLING'
        try:
            p1_tp_qty = await settle_competing_exit(
                p1_tp_order_id, conditional=False, step_key='P1_TP', label=p1_tp_label,
                qty=p1_qty, order_price=p1_tp_order_mark_price,
            )
            p1_tp_order_id = None
            p1_be_qty = await settle_competing_exit(
                p1_be_order_id, conditional=True, step_key='P1_BE', label=p1_be_label,
                qty=p1_qty, order_price=p1_be_order_mark_price,
            )
            p1_be_order_id = None
        except Exception as exc:
            stats['p1_stop_status'] = 'FAILED'
            record_step('P1_SL', p1_sl_label, 0, p1_qty, 'NONE')
            await finalize_interrupted(submit_failed_with_reason(p1_sl_label, exc), step_finished(p1_sl_label), 'P1_SL')
            return
        p1_stop_target = Decimal(str(p1_qty)) - p1_tp_qty - p1_be_qty
        if p1_stop_target <= 0:
            await finalize_rollup(step_finished(p1_sl_label), 'P1_BE' if p1_be_qty else 'P1_TP')
            return

        if flip_mode == 'SIMULTANEOUS':
            forward_stop_task = asyncio.create_task(
                execute_stop('P1_SL', p1_sl_label, p1_close_side, p1_stop_target, stop_loss_exec),
            )
        else:
            close_complete = await execute_stop('P1_SL', p1_sl_label, p1_close_side, p1_stop_target, stop_loss_exec)
            if not close_complete:
                await finalize_rollup(step_finished(p1_sl_label), 'P1_SL')
                return
        if cancel_event.is_set():
            return

        p2_target_qty = float(p1_stop_target * Decimal(str(reverse_ratio)) / 100)
        p2_open_side = p1_close_side
        active_step_key = 'P2_OPEN'
        p2_open_unknown = False
        record_step('P2_OPEN', p2_open_label, 0, p2_target_qty, 'RUNNING')
        try:
            p2_filled_qty, p2_entry, p2_target_qty_actual, p2_open_state, p2_open_order_mark_price, p2_open_identity = (
                await run_flip_order_leg(
                    flip_execute_trade_wrapper,
                    adapter, client, full_symbol, p2_open_side, 'OPEN', p2_target_qty, 'BY_BASE',
                    reverse_exec, task_id, 'P2_OPEN', cancel_event, market_type,
                )
            )
        except Exception as exc:
            p2_open_unknown = isinstance(exc, FillEvidenceError)
            step_errors['P2_OPEN'] = submit_failed_with_reason(p2_open_label, exc)
            p2_filled_qty = exc.quantity if isinstance(exc, FillEvidenceError) else 0.0
            p2_entry = exc.average if isinstance(exc, FillEvidenceError) else 0.0
            p2_target_qty_actual, p2_open_order_mark_price, p2_open_identity = p2_target_qty, 0.0, ""
            p2_open_state = 'PARTIAL' if p2_filled_qty else 'NONE'
        if p2_filled_qty > 0 and not 0 < p2_entry < float("inf"):
            step_errors.setdefault('P2_OPEN', str(FillEvidenceError(None, p2_filled_qty, p2_entry)))
            p2_open_state = 'PARTIAL'
            p2_open_unknown = True
        record_step('P2_OPEN', p2_open_label, p2_filled_qty, p2_target_qty_actual, p2_open_state, avg_price=p2_entry, order_price=p2_open_order_mark_price, execution_identity=p2_open_identity)
        if p2_open_unknown:
            mark_step_unknown('P2_OPEN')
        if p2_filled_qty <= 0 or not 0 < p2_entry < float("inf"):
            step_errors.setdefault('P2_OPEN', fi18n("ui.backend.text.flip_reverse_open_failed"))
            await finalize_rollup(fi18n("ui.backend.text.flip_reverse_stage_finished"), 'P2_OPEN')
            return
        stats['phase'] = 2
        stats['p2_qty'] = p2_filled_qty
        stats['p2_entry'] = p2_entry
        stats['p2_extreme'] = p2_entry
        stats['state'] = 'PHASE_2'
        tasks_db[task_id]['status'] = 'RUNNING'
        is_p2_long = p2_open_side == 'BUY'
        p2_close_side = 'SELL' if is_p2_long else 'BUY'
        p2_be_activated = False
        reverse_stop_distance = flip_calc_stop_distance_by_price(p2_entry, reverse_stop_price, is_p2_long)
        native_stop_qty = native_stop_avg = 0.0
        native_stop_triggered = False
        native_stop_missing_checks = 0
        unconfirmed_reverse_exits = set()

        async def finish_reverse_stop(execution_method, native_fill=None):
            nonlocal p2_tp_order_id, p2_be_order_id
            execution = FlipStopExecution(p2_filled_qty, market_info['step_size'])
            if native_fill is not None:
                execution.add(native_fill['filled_qty'], native_fill['avg_price'],
                              p2_stop_order_mark_price, native_fill['execution_identity'])
            publish_stop(execution, step_key='P2_SL', label=p2_sl_label)
            if unconfirmed_reverse_exits:
                stats['p2_stop_status'] = 'FAILED'
                await finalize_interrupted('', step_finished(p2_sl_label), 'P2_SL')
                return
            try:
                tp_qty = await settle_competing_exit(
                    p2_tp_order_id, conditional=False, step_key='P2_TP', label=p2_tp_label,
                    qty=p2_filled_qty, order_price=p2_tp_order_mark_price,
                )
                p2_tp_order_id = None
                be_qty = await settle_competing_exit(
                    p2_be_order_id, conditional=True, step_key='P2_BE', label=p2_be_label,
                    qty=p2_filled_qty, order_price=p2_be_order_mark_price,
                )
                p2_be_order_id = None
            except Exception as exc:
                stats['p2_stop_status'] = 'FAILED'
                await finalize_interrupted(submit_failed_with_reason(p2_sl_label, exc), step_finished(p2_sl_label), 'P2_SL')
                return
            stop_target = Decimal(str(p2_filled_qty)) - tp_qty - be_qty
            if stop_target <= 0 and native_fill is None:
                stats['child_step_records'].pop('P2_SL', None)
                await finalize_rollup(step_finished(p2_sl_label), 'P2_BE' if be_qty else 'P2_TP')
                return
            execution.target = max(stop_target, Decimal(0))
            await execute_stop('P2_SL', p2_sl_label, p2_close_side, stop_target, execution_method, execution)
            await finalize_rollup(exit_with_price(p2_sl_label, execution.average), 'P2_SL')

        async def place_reverse_stop():
            nonlocal p2_stop_order_id, p2_stop_order_mark_price
            p2_stop_order_mark_price = await capture_order_mark_price(real_symbol)
            if p2_stop_order_mark_price > 0 and (
                p2_stop_order_mark_price <= reverse_stop_price if is_p2_long
                else p2_stop_order_mark_price >= reverse_stop_price
            ):
                return False
            p2_stop_order_id = await run_flip_order_leg(
                adapter.place_stop_order,
                real_symbol, p2_close_side, p2_filled_qty, reverse_stop_price, reduce_only=True,
            )
            if not p2_stop_order_id:
                raise OrderOutcomeUnknown()
            stats['p2_stop_status'] = 'PLACED'
            return True

        def fail_reverse_protection(step_key, label, status_key, error, exc=None):
            record_step(step_key, label, 0, p2_filled_qty, 'NONE')
            if isinstance(exc, FillEvidenceError):
                mark_step_unknown(step_key, evidence=exc)
            step_errors[step_key] = error
            stats[status_key] = 'FAILED'

        if reverse_stop_method != 'NONE' and not (reverse_stop_price and 0 < reverse_stop_price < float("inf")):
            fail_reverse_protection('P2_SL', p2_sl_label, 'p2_stop_status',
                                    fi18n("ui.backend.text.flip_reverse_stop_price_invalid"))
        elif reverse_stop_method != 'NONE' and reverse_stop_distance is None:
            await finish_reverse_stop('CHASE' if 'CHASE' in reverse_stop_method else 'MARKET')
            return
        elif reverse_stop_method == 'MARKET_EXCHANGE':
            try:
                stop_placed = await place_reverse_stop()
            except Exception as exc:
                fail_reverse_protection('P2_SL', p2_sl_label, 'p2_stop_status', submit_failed_with_reason(p2_sl_label, exc), exc)
            else:
                if not stop_placed:
                    await finish_reverse_stop('MARKET')
                    return

        if reverse_take_profit_price > 0 and not cancel_event.is_set():
            try:
                p2_tp_order_id, p2_tp_order_mark_price = await run_flip_order_leg(
                    place_post_only_tp, real_symbol, p2_close_side, p2_filled_qty, reverse_take_profit_price,
                )
                stats['p2_tp_status'] = 'PLACED'
            except Exception as exc:
                if isinstance(exc, OrderOutcomeUnknown):
                    unconfirmed_reverse_exits.add('P2_TP')
                fail_reverse_protection('P2_TP', p2_tp_label, 'p2_tp_status', submit_failed_with_reason(p2_tp_label, exc), exc)

        while not cancel_event.is_set():
            if p2_stop_order_id:
                active_step_key = 'P2_SL'
                try:
                    stop_data = await flip_query_conditional_stop_status(
                        adapter, real_symbol, p2_stop_order_id, market_info=market_info,
                        known_quantity=native_stop_qty, known_average=native_stop_avg,
                    )
                except FillEvidenceError as exc:
                    native_stop_qty, native_stop_avg = merge_fill_evidence(
                        native_stop_qty, native_stop_avg, exc.quantity, exc.average,
                    )
                    stop_data = None
                    native_stop_triggered = True
                except Exception:
                    stop_data = None
                if stop_data is not None:
                    native_stop_qty, native_stop_avg = stop_data['filled_qty'], stop_data['avg_price']
                    native_stop_triggered |= (
                        stop_data['info'].get('triggered') is True or native_stop_qty > 0
                        or bool(stop_data['child_order_id'] and str(stop_data['child_order_id']) != str(p2_stop_order_id))
                        or stop_data['normalized_status'] in {'RUNNING', 'FILLED'}
                    )
                stop_status = stop_data['normalized_status'] if stop_data is not None else 'UNKNOWN'
                stats['p2_stop_status'] = 'RUNNING' if native_stop_triggered else stop_status
                if native_stop_triggered:
                    record_step('P2_SL', p2_sl_label, native_stop_qty, p2_filled_qty,
                                'PARTIAL' if native_stop_qty else 'RUNNING',
                                avg_price=native_stop_avg, order_price=p2_stop_order_mark_price)
                reflect_order_status('P2_SL', p2_filled_qty, stop_status)
                if stop_status in {'FILLED', 'CANCELLED', 'FAILED'}:
                    final_qty = payload_filled_coin(stop_data['info'], market_info=market_info)
                    final_confirmed = (
                        stop_data['info'].get('fill_quantity_confirmed') is not False and final_qty >= native_stop_qty and (
                            final_qty > 0 and native_stop_avg > 0
                            or final_qty == 0 and stop_status != 'FILLED' and (
                                explicit_zero_fill(stop_data['info'])
                                or not native_stop_triggered and stop_data['info'].get('triggered') is False
                            )
                        )
                    )
                    if final_confirmed:
                        p2_stop_order_id = None
                        if native_stop_triggered:
                            await finish_reverse_stop('MARKET', native_fill=stop_data)
                            return
                        if stop_status == 'CANCELLED':
                            try:
                                stop_placed = await place_reverse_stop()
                            except Exception as exc:
                                fail_reverse_protection('P2_SL', p2_sl_label, 'p2_stop_status',
                                                        refill_failed_with_reason(p2_sl_label, exc), exc)
                            else:
                                if not stop_placed:
                                    await finish_reverse_stop('MARKET')
                                    return
                        else:
                            fail_reverse_protection('P2_SL', p2_sl_label, 'p2_stop_status', order_failed(p2_sl_label))
                    else:
                        mark_step_unknown('P2_SL', target_qty=p2_filled_qty, waiting=True)
                        native_stop_missing_checks += 1
                elif stop_status == 'UNKNOWN' and native_stop_triggered:
                    native_stop_missing_checks += 1
                else:
                    native_stop_missing_checks = 0
                if native_stop_missing_checks >= 3:
                    stats['p2_stop_status'] = 'FAILED'
                    error = OrderOutcomeUnknown(p2_stop_order_id, native_stop_qty, native_stop_avg, quantity_in_coin=True)
                    mark_step_unknown('P2_SL', target_qty=p2_filled_qty, evidence=error)
                    await finalize_interrupted(submit_failed_with_reason(p2_sl_label, error), step_finished(p2_sl_label), 'P2_SL')
                    return
                if p2_stop_order_id and (native_stop_triggered or native_stop_missing_checks):
                    await asyncio.sleep(0.5)
                    continue

            local_stop_active = (
                reverse_stop_method in {'MARKET_MONITOR', 'CHASE_MONITOR', 'MARKET_NORMAL', 'CHASE_NORMAL'}
                and 'P2_SL' not in step_errors
            )
            be_can_activate = (
                reverse_be_method != 'NONE' and 'P2_BE' not in step_errors
                and flip_calc_activation_price(p2_entry, is_p2_long, reverse_be_roi) is not None
            )
            if not (
                p2_stop_order_id or p2_tp_order_id or p2_be_order_id or local_stop_active or be_can_activate
            ):
                await finalize_rollup(fi18n("ui.backend.text.flip_reverse_stage_finished"), 'FLIP_TRANSITION')
                return
            current_price = await feed.get_price(exchange_id, full_symbol, task_id=task_id, price_type=FLIP_PRICE_TYPE)
            stats['current_price'] = current_price
            if current_price <= 0:
                await asyncio.sleep(1)
                continue
            tasks_db[task_id]['progress'] = fi18n(
                "ui.backend.text.flip_reverse_monitoring",
                {"p0": fmt_price(current_price), "p1": fmt_price(p2_entry)},
            )
            stats['p2_extreme'] = max(stats['p2_extreme'], current_price) if is_p2_long else min(stats['p2_extreme'], current_price)

            if p2_tp_order_id:
                active_step_key = 'P2_TP'
                tp_data = await flip_query_regular_order_status(adapter, real_symbol, p2_tp_order_id, market_info=market_info)
                stats['p2_tp_status'] = tp_data['normalized_status']
                reflect_order_status('P2_TP', p2_filled_qty, tp_data['normalized_status'])
                if tp_data['filled_qty'] > 0:
                    filled_price = await settle_filled_take_profit(p2_tp_order_id, 'P2_TP', p2_filled_qty, p2_tp_order_mark_price, tp_data)
                    p2_tp_order_id = None
                    await finalize_rollup(exit_with_price(p2_tp_label, filled_price), 'P2_TP', tasks_db[task_id].get('error') or exit_failed(p2_tp_label))
                    return
                if tp_data['normalized_status'] == 'CANCELLED':
                    dlog(task_id, log_message('strategies_flip.run_06'))
                    try:
                        p2_tp_order_id, p2_tp_order_mark_price = await run_flip_order_leg(
                            place_post_only_tp, real_symbol, p2_close_side, p2_filled_qty, reverse_take_profit_price,
                        )
                        stats['p2_tp_status'] = 'PLACED'
                        dlog(task_id, log_message('strategies_flip.run_05', f"{p2_tp_order_id}"))
                        continue
                    except Exception as exc:
                        p2_tp_order_id = None
                        if isinstance(exc, OrderOutcomeUnknown):
                            unconfirmed_reverse_exits.add('P2_TP')
                        fail_reverse_protection('P2_TP', p2_tp_label, 'p2_tp_status', refill_failed_with_reason(p2_tp_label, exc), exc)
                if tp_data['normalized_status'] == 'FAILED':
                    p2_tp_order_id = None
                    fail_reverse_protection('P2_TP', p2_tp_label, 'p2_tp_status', order_failed(p2_tp_label))

            if p2_be_order_id:
                active_step_key = 'P2_BE'
                be_data = await flip_query_conditional_stop_status(adapter, real_symbol, p2_be_order_id, market_info=market_info)
                stats['p2_be_status'] = be_data['normalized_status']
                reflect_order_status('P2_BE', p2_filled_qty, be_data['normalized_status'])
                if be_data['normalized_status'] == 'FILLED':
                    filled_qty = float(be_data.get('filled_qty') or 0.0)
                    if filled_qty <= 0:
                        record_step('P2_BE', p2_be_label, 0.0, p2_filled_qty, 'NONE', order_price=p2_be_order_mark_price)
                        await finalize_interrupted(order_failed(p2_be_label), step_finished(p2_be_label), 'P2_BE')
                        return
                    filled_price = float(be_data.get('avg_price') or 0.0)
                    record_step('P2_BE', p2_be_label, filled_qty, p2_filled_qty, 'FULL', avg_price=filled_price, order_price=p2_be_order_mark_price, execution_identity=be_data.get('execution_identity'))
                    stats['filled_qty'] = filled_qty
                    stats['filled_price'] = filled_price
                    await finalize_rollup(exit_with_price(p2_be_label, filled_price), 'P2_BE')
                    return
                if be_data['normalized_status'] == 'CANCELLED':
                    dlog(task_id, log_message('strategies_flip.run_02'))
                    try:
                        p2_be_order_mark_price = await capture_order_mark_price(real_symbol)
                        p2_be_order_id = await run_flip_order_leg(
                            adapter.place_stop_order, real_symbol, p2_close_side, p2_filled_qty,
                            flip_calc_hard_stop(p2_entry, is_p2_long), reduce_only=True,
                        )
                        stats['p2_be_status'] = 'PLACED'
                        dlog(task_id, log_message('strategies_flip.run_01', f"{p2_be_order_id}"))
                        continue
                    except Exception as exc:
                        p2_be_order_id = None
                        if isinstance(exc, OrderOutcomeUnknown):
                            unconfirmed_reverse_exits.add('P2_BE')
                        fail_reverse_protection('P2_BE', p2_be_label, 'p2_be_status', refill_failed_with_reason(p2_be_label, exc), exc)
                if be_data['normalized_status'] == 'FAILED':
                    filled_qty = float(be_data.get('filled_qty') or 0.0)
                    filled_price = float(be_data.get('avg_price') or 0.0)
                    record_step('P2_BE', p2_be_label, filled_qty, p2_filled_qty, 'PARTIAL' if filled_qty > 0 else 'NONE', avg_price=filled_price, order_price=p2_be_order_mark_price, execution_identity=be_data.get('execution_identity'))
                    step_errors['P2_BE'] = order_failed(p2_be_label)
                    p2_be_order_id = None
                    if filled_qty > 0:
                        await finalize_rollup(step_finished(p2_be_label), 'P2_BE')
                        return

            reverse_be_activation = flip_calc_activation_price(p2_entry, is_p2_long, reverse_be_roi)
            if reverse_be_method != 'NONE' and reverse_be_activation is not None and not p2_be_activated:
                hit_activation = current_price >= reverse_be_activation if is_p2_long else current_price <= reverse_be_activation
                if hit_activation:
                    p2_be_activated = True
                    if reverse_be_method == 'MARKET_EXCHANGE':
                        try:
                            p2_be_order_mark_price = await capture_order_mark_price(real_symbol)
                            p2_be_order_id = await run_flip_order_leg(
                                adapter.place_stop_order, real_symbol, p2_close_side, p2_filled_qty,
                                flip_calc_hard_stop(p2_entry, is_p2_long), reduce_only=True,
                            )
                        except Exception as exc:
                            if isinstance(exc, OrderOutcomeUnknown):
                                unconfirmed_reverse_exits.add('P2_BE')
                            fail_reverse_protection('P2_BE', p2_be_label, 'p2_be_status', submit_failed_with_reason(p2_be_label, exc), exc)
                        else:
                            stats['p2_be_status'] = 'PLACED'
                            await settle_competing_exit(
                                p2_tp_order_id, conditional=False, step_key='P2_TP', label=p2_tp_label,
                                qty=p2_filled_qty, order_price=p2_tp_order_mark_price,
                            )
                            p2_tp_order_id = None
                            await settle_competing_exit(
                                p2_stop_order_id, conditional=True, step_key='P2_SL', label=p2_sl_label,
                                qty=p2_filled_qty, order_price=p2_stop_order_mark_price,
                            )
                            p2_stop_order_id = None
                    else:
                        stats['p2_be_status'] = 'ACTIVE'

            if p2_be_activated and reverse_be_method not in {'NONE', 'MARKET_EXCHANGE'}:
                be_stop, _ = flip_calc_be_monitor_stop(
                    p2_entry,
                    stats['p2_extreme'],
                    is_p2_long,
                    reverse_be_roi,
                    reverse_be_method in {'MARKET_MONITOR', 'CHASE_MONITOR'},
                )
                be_hit = current_price <= be_stop if is_p2_long else current_price >= be_stop
                if be_stop and be_hit:
                    active_step_key = 'P2_BE'
                    tp_qty = await settle_competing_exit(
                        p2_tp_order_id, conditional=False, step_key='P2_TP', label=p2_tp_label,
                        qty=p2_filled_qty, order_price=p2_tp_order_mark_price,
                    )
                    p2_tp_order_id = None
                    close_qty = float(Decimal(str(p2_filled_qty)) - tp_qty)
                    if close_qty <= 0:
                        await finalize_rollup(step_finished(p2_tp_label), 'P2_TP')
                        return
                    exec_mode = 'CHASE' if 'CHASE' in reverse_be_method else 'MARKET'
                    filled_qty, filled_price, target_qty, fill_state, order_mark_price, p2_be_identity = await run_flip_order_leg(
                        flip_execute_trade_wrapper,
                        adapter, client, full_symbol, p2_close_side, 'CLOSE', close_qty, 'BY_BASE', exec_mode, task_id, 'P2_BE', cancel_event, market_type
                    )
                    record_step('P2_BE', p2_be_label, filled_qty, target_qty, fill_state, avg_price=filled_price, order_price=order_mark_price, execution_identity=p2_be_identity)
                    stats['filled_qty'] = filled_qty
                    stats['filled_price'] = filled_price
                    if fill_state == 'PARTIAL':
                        tasks_db[task_id]['error'] = partial_qty(p2_be_label, filled_qty, target_qty)
                    await finalize_rollup(exit_with_price(p2_be_label, filled_price), 'P2_BE', tasks_db[task_id].get('error') or exit_failed(p2_be_label))
                    return

            if local_stop_active:
                if reverse_stop_method in {'MARKET_MONITOR', 'CHASE_MONITOR'}:
                    stop_price = flip_calc_trailing_stop_by_price(stats['p2_extreme'], is_p2_long, reverse_stop_distance)
                else:
                    stop_price = reverse_stop_price
                stop_hit = current_price <= stop_price if (stop_price and is_p2_long) else current_price >= stop_price if stop_price else False
                if stop_hit:
                    exec_mode = 'CHASE' if 'CHASE' in reverse_stop_method else 'MARKET'
                    await finish_reverse_stop(exec_mode)
                    return
            await asyncio.sleep(0.5)
    except FillEvidenceError as exc:
        mark_step_unknown(active_step_key, evidence=exc)
        await finalize_interrupted(str(exc), fi18n("ui.backend.text.flip_exception_stopped"), active_step_key)
    except asyncio.CancelledError:
        cancel_event.set()
        raise
    except Exception as exc:
        await finalize_interrupted(str(exc), fi18n("ui.backend.text.flip_exception_stopped"), stats.get('final_reason') or 'ERROR')
        traceback.print_exc()
    finally:
        try:
            if forward_stop_task is not None:
                await forward_stop_task
        finally:
            try:
                pending_exits = (
                    (p1_tp_order_id, 'P1_TP', False, p1_tp_order_mark_price),
                    (p1_be_order_id, 'P1_BE', True, p1_be_order_mark_price),
                    (p2_tp_order_id, 'P2_TP', False, p2_tp_order_mark_price),
                    (p2_be_order_id, 'P2_BE', True, p2_be_order_mark_price),
                    (p2_stop_order_id, 'P2_SL', True, p2_stop_order_mark_price),
                )
                pending_exits = [exit_order for exit_order in pending_exits if exit_order[0]]
                if adapter and pending_exits:
                    task = tasks_db[task_id]
                    previous_status = task['status']
                    task['status'] = 'SETTLING'
                    results = await asyncio.gather(*(
                        settle_competing_exit(
                            order_id, conditional=conditional, step_key=step_key, label=step_labels[step_key],
                            qty=stats['p1_qty' if step_key.startswith('P1') else 'p2_qty'],
                            order_price=order_price, stopping=True,
                        )
                        for order_id, step_key, conditional, order_price in pending_exits
                    ), return_exceptions=True)
                    for (_, step_key, _, _), result in zip(pending_exits, results):
                        if isinstance(result, Exception):
                            step_errors[step_key] = str(result)
                    if any(isinstance(result, Exception) for result in results):
                        await finalize_interrupted(task.get('error'), task.get('progress'), stats.get('final_reason'))
                    else:
                        if task['status'] == 'SETTLING':
                            task['status'] = previous_status
                        task['progress'] = build_terminal_progress_text() or task.get('progress')
            finally:
                await feed.unsubscribe(exchange_id, full_symbol, task_id=task_id, price_type=FLIP_PRICE_TYPE)
                if adapter:
                    await adapter.close_client()


async def flip_execute_trade_wrapper(adapter, client, full_symbol_input, side, action, amount, mode, exec_method, task_id, tag, cancel_event, market_type):
    info = await get_task_market_info(adapter, full_symbol_input)
    full_symbol = info['symbol']
    step_size = info['step_size']
    tick_size = info['tick_size']
    qty_unit = extract_fill_qty_unit(full_symbol)
    driver_mode = 'LIMIT_CHASE' if exec_method == 'CHASE' else 'MARKET'
    timeout, timeout_behavior = get_limit_chase_policy()
    try:
        order_mark_price = float(
            await feed.get_price(adapter.exchange_id, full_symbol_input, task_id=task_id, price_type=FLIP_PRICE_TYPE)
            or 0.0
        )
    except Exception:
        order_mark_price = 0.0
    reference_price = order_mark_price
    if mode == 'BY_QUOTE':
        reference_price = await adapter.get_mark_price(full_symbol)
    elif reference_price <= 0:
        try:
            reference_price = float(await adapter.get_mark_price(full_symbol) or 0.0)
        except Exception:
            reference_price = 0.0
    if order_mark_price <= 0:
        order_mark_price = reference_price
    qty_to_driver = amount
    if mode == 'BY_QUOTE':
        qty_to_driver = amount / reference_price if reference_price > 0 else 0.0
    target_build = build_fill_target(adapter, qty_to_driver, exchange_id=adapter.exchange_id, market_type=market_type, action=action, market_info=info, reference_price=reference_price)
    qty_to_driver = float(target_build.get('target_coin_qty') or 0.0)
    dlog(f'FLIP-{task_id[-6:]}_{tag}', build_fill_target_log_message(qty_to_driver, qty_unit))
    if qty_to_driver <= 0:
        return 0.0, 0.0, 0.0, 'NONE', 0.0, ""
    order_result = await order_driver.execute_order(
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
        task_id=f'FLIP-{task_id[-6:]}_{tag}',
        cancel_event=cancel_event,
        feed_task_id=task_id,
        account_name=getattr(adapter, "account_name", None),
        reference_symbol=full_symbol_input,
    )
    filled_raw, avg_price = order_result
    execution_identity = getattr(order_result, "execution_identity", "") or ""
    if filled_raw is None:
        raise OrderOutcomeUnknown()
    if filled_raw > 0:
        priced_qty, priced_value = execution_priced_fill(order_result)
        avg_price = complete_fill_average(filled_raw, priced_qty, priced_value)
    fill_state = classify_fill_completion(adapter, filled_raw, qty_to_driver, market_info=info)
    dlog(f'FLIP-{task_id[-6:]}_{tag}', build_fill_completion_log_message(filled_raw, qty_to_driver, fill_state, qty_unit))
    return filled_raw, avg_price, qty_to_driver, fill_state, order_mark_price, execution_identity
