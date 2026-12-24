from main_app.log_text import log_message
from strategies.exchange_conditional_runtime import normalize_exchange_conditional_status, update_exchange_task_status
from strategies.trail_status_polling import (
    NativeTrailStatusPolling, QUERY_SECONDS, native_trail_status_issue, query_native_trail,
)
# strategies/trail.py | V4.2 - Exchange-native trailing execution
import asyncio
from strategies.market_rules import get_task_market_info, prepare_exchange_market_rules as prepare_market_rules
from strategies.order_submission import submit_prepared_order
import traceback
import time
from decimal import Decimal, ROUND_HALF_UP, getcontext

from exchanges.core.symbol_input import build_exchange_symbol_input, build_position_cache_key
from exchanges.core.auth_failure import ExchangeAuthFailure
from exchanges.core.fill_progress import publish_cumulative_fill, publish_fill_progress
from functools import partial
from market_feed import feed
import order_driver
from exchanges.utils import get_exchange_adapter, fmt_price, adjust_quantity, format_log_time_utc
from exchanges.quantity import adjust_coin_quantity
from exchanges.fill_units import driver_filled_to_coin, payload_filled_driver
from exchanges.fill_confirmation import FillEvidenceError, require_confirmed_fill, merge_fill_evidence
from exchanges.terminal_order_reason import describe_terminal_order, terminal_order_reason_before_cancel
from methods.method_cancel_confirmation import confirm_order_cancel
from methods.method_rsi import calculate_kline_rsi, merge_rsi_klines
from methods.method_fill_target import (
    build_fill_completion_log_message,
    build_fill_target,
    build_fill_target_log_message,
    classify_fill_completion,
    extract_fill_qty_unit,
)
from main_modules.module_limit_chase_settings import get_limit_chase_policy
from strategies.builtin_activation_control import consume_skip_builtin_activation
from main_app.frontend_i18n import frontend_i18n as fi18n

getcontext().prec = 40


def can_skip_builtin_activation(task: dict, tasks_db: dict) -> tuple[bool, str]:
    if str(task.get("status") or "").upper() != "WAITING":
        return False, fi18n("ui.backend.text.builtin_activation_not_waiting")
    params = task.get("params", {}) or {}
    rsi_mode = str(params.get("rsiMode") or params.get("rsi_mode") or "NONE").strip().upper()
    has_rsi = rsi_mode in {"<=", ">="}
    if has_rsi:
        return True, fi18n("ui.backend.text.builtin_activation_skip_rsi_available")
    return False, fi18n("ui.backend.text.builtin_activation_none_available")


def trail_log(task_id, msg):
    t = format_log_time_utc(include_milliseconds=False)
    print(f"[{t}] [TRAIL-{task_id[-6:]}] {msg}")


def trail_driver_log_id(task_id: str) -> str:
    return f"TRAIL-{str(task_id)[-6:]}"


def trail_market_quote_amount(exchange_id, market_type, order_mode, side, amount_value):
  exchange = str(exchange_id or '').strip().lower()
  if (
    str(market_type or '').strip().upper() == 'SPOT'
    and str(order_mode or '').strip().upper() == 'BY_QUOTE'
    and str(side or '').strip().upper() == 'BUY'
    and exchange in {'binance', 'bybit', 'gateio', 'bitget'}
  ):
    return float(amount_value or 0.0)
  return 0.0


def normalize_venue(raw):
    return 'EXCHANGE' if str(raw or '').strip().upper() == 'EXCHANGE' else 'LOCAL'


def normalize_trigger_price_ref(raw, default='LAST'):
    val = str(raw or '').strip().upper()
    if val in ['MARK', 'LAST', 'INDEX']:
        return val
    return default


def get_exchange_trail_trigger_price_ref_options(exchange_id, market_type='FUTURES', execution_venue='LOCAL'):
    venue = normalize_venue(execution_venue)
    if venue != 'EXCHANGE':
        return ['LAST']

    ex = str(exchange_id or '').strip().lower()
    market = str(market_type or '').strip().upper()

    if market == 'FUTURES' and ex in ['hyperliquid', 'hl']:
        return ['MARK']
    if ex in ['bybit', 'okx']:
        return ['LAST']
    if market == 'FUTURES' and ex in ['gateio', 'gate']:
        return ['LAST', 'MARK', 'INDEX']
    if market == 'FUTURES' and ex in ['binance', 'bn', 'bitget']:
        return ['LAST', 'MARK']
    if market == 'SPOT' and ex in ['binance', 'bn']:
        return ['LAST']
    return ['LAST']


def normalize_exchange_trail_trigger_price_ref(
    exchange_id,
    market_type='FUTURES',
    execution_venue='LOCAL',
    raw=None,
    default='LAST',
):
    allowed_values = get_exchange_trail_trigger_price_ref_options(exchange_id, market_type, execution_venue)
    normalized = normalize_trigger_price_ref(raw, default)
    return normalized if normalized in allowed_values else allowed_values[0]


def get_exchange_callback_precision(exchange_id, market_type=None):
    rule = get_exchange_callback_rule(exchange_id, market_type)
    return rule['step'], rule['digits']


def get_exchange_callback_rule(exchange_id, market_type=None):
    ex = str(exchange_id or '').strip().lower()
    market = str(market_type or '').strip().upper()
    if ex in ['okx']:
        return {
            'name': 'OKX',
            'min': Decimal('0.1'),
            'max': Decimal('100'),
            'step': Decimal('0.01'),
            'digits': 2,
        }
    if ex in ['gateio', 'gate']:
        return {
            'name': 'GATE',
            'min': Decimal('0.1'),
            'max': Decimal('10'),
            'step': Decimal('0.01'),
            'digits': 2,
        }
    if ex in ['bybit']:
        return {
            'name': 'BYBIT',
            'min': Decimal('0.1'),
            'max': Decimal('100'),
            'step': Decimal('0.1'),
            'digits': 1,
        }
    if ex in ['binance', 'bn']:
        if market == 'SPOT':
            return {
                'name': fi18n('ui.backend.text.trail_get_exchange_callback_rule_001'),
                'min': Decimal('0.1'),
                'max': Decimal('20'),
                'step': Decimal('0.1'),
                'digits': 1,
            }
        return {
            'name': 'BN',
            'min': Decimal('0.1'),
            'max': Decimal('10'),
            'step': Decimal('0.01'),
            'digits': 2,
        }
    if ex in ['bitget']:
        return {
            'name': 'BITGET',
            'min': Decimal('0.01'),
            'max': Decimal('10'),
            'step': Decimal('0.01'),
            'digits': 2,
        }
    return {
        'name': ex.upper() or 'EXCHANGE',
        'min': Decimal('0.1'),
        'max': Decimal('10'),
        'step': Decimal('0.01'),
        'digits': 2,
    }


def format_exchange_callback_rule(exchange_id, market_type=None):
    rule = get_exchange_callback_rule(exchange_id, market_type)
    digits = int(rule['digits'])
    step_text = f"{float(rule['step']):.{digits}f}"
    min_text = f"{float(rule['min']):.{digits}f}"
    max_text = f"{float(rule['max']):.{digits}f}"
    return fi18n(
        "ui.backend.text.exchange_callback_rule",
        {"p0": rule['name'], "p1": min_text, "p2": max_text, "p3": step_text},
    )


def normalize_callback_rate_pct(raw_rate, exchange_id=None, market_type=None):
    rule = get_exchange_callback_rule(exchange_id, market_type)
    try:
        val = float(raw_rate or 0.0)
    except Exception:
        val = 0.0
    if val <= 0:
        return 0.0
    q = Decimal(str(val)).quantize(rule['step'], rounding=ROUND_HALF_UP)
    if q <= 0:
        q = rule['step']
    if q < rule['min']:
        q = rule['min']
    if q > rule['max']:
        q = rule['max']
    return float(q)


def validate_callback_rate_pct(raw_rate, exchange_id=None, market_type=None):
    try:
        val = float(raw_rate or 0.0)
    except Exception:
        val = 0.0
    rule = get_exchange_callback_rule(exchange_id, market_type)
    min_val = float(rule['min'])
    max_val = float(rule['max'])
    if val <= 0:
        raise Exception(fi18n("ui.backend.text.callback_rate_must_be_positive"))
    if val < min_val or val > max_val:
        raise Exception(
            fi18n(
                "ui.backend.text.callback_rate_out_of_range",
                {"p0": format_exchange_callback_rule(exchange_id, market_type)},
            )
        )
    return val


def format_callback_rate_pct(rate_pct, exchange_id=None, market_type=None):
    _, precision_digits = get_exchange_callback_precision(exchange_id, market_type)
    return f"{float(rate_pct):.{precision_digits}f}"




def build_exchange_direction_error(action, require_buy_side):
    action_up = str(action or 'OPEN').strip().upper()
    if require_buy_side:
        return (
            fi18n("ui.backend.text.trail_activation_below_current_only_open_long")
            if action_up == 'OPEN'
            else fi18n("ui.backend.text.trail_activation_below_current_only_close_short")
        )
    return (
        fi18n("ui.backend.text.trail_activation_above_current_only_open_short")
        if action_up == 'OPEN'
        else fi18n("ui.backend.text.trail_activation_above_current_only_close_long")
    )


def trail_safe_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return default


def trail_first_positive(*values):
    for value in values:
        num = trail_safe_float(value, 0.0)
        if num > 0:
            return num
    return 0.0


def trail_infer_exchange_extreme_price(side, trigger_price, callback_mode, callback_rate, callback_distance):
    trigger_price = trail_safe_float(trigger_price, 0.0)
    if trigger_price <= 0:
        return 0.0
    side_up = str(side or '').strip().upper()
    callback_mode_up = str(callback_mode or '').strip().upper()
    distance = trail_safe_float(callback_distance, 0.0)
    rate = trail_safe_float(callback_rate, 0.0)
    if callback_mode_up == 'DIST' and distance > 0:
        return max(trigger_price - distance, 0.0) if side_up == 'BUY' else trigger_price + distance
    if rate > 0:
        if side_up == 'BUY':
            return trigger_price / (1.0 + rate)
        if rate < 1:
            return trigger_price / (1.0 - rate)
    return 0.0


def trail_update_exchange_terminal_stats(
    stats,
    status_data,
    *,
    side,
    callback_mode,
    callback_rate,
    callback_distance,
    fill_price=0.0,
):
    if not isinstance(stats, dict):
        return
    data = status_data if isinstance(status_data, dict) else {}
    actual_price = trail_first_positive(fill_price, data.get('avg_price'), data.get('actual_price'))
    trigger_price = trail_first_positive(
        data.get('trigger_price'),
        data.get('trigger'),
        data.get('move_trigger_price'),
        data.get('moveTriggerPx'),
        data.get('triggerPx'),
        data.get('triggerPrice'),
        actual_price,
    )
    extreme_price = trail_first_positive(
        data.get('extreme_price'),
        data.get('extreme'),
        data.get('highest_price'),
        data.get('lowest_price'),
        data.get('max_price'),
        data.get('min_price'),
    )
    inferred_callback_rate = trail_first_positive(data.get('callback_ratio'), callback_rate)
    inferred_callback_distance = trail_first_positive(data.get('callback_spread'), callback_distance)
    if extreme_price <= 0:
        extreme_price = trail_infer_exchange_extreme_price(
            side,
            trigger_price,
            callback_mode,
            inferred_callback_rate,
            inferred_callback_distance,
        )
    if extreme_price <= 0:
        extreme_price = trail_first_positive(data.get('active_price'), data.get('activePx'))
    if trigger_price > 0:
        stats['trigger'] = float(trigger_price)
        stats['trigger_price'] = float(trigger_price)
    if extreme_price > 0:
        stats['extreme'] = float(extreme_price)
        stats['extreme_price'] = float(extreme_price)


def trail_convert_qty_to_coins(exchange_id, qty_raw, contract_size=1.0):
    qty_val = trail_safe_float(qty_raw, 0.0)
    if qty_val <= 0:
        return 0.0
    return driver_filled_to_coin(qty_val, contract_size=trail_safe_float(contract_size, 1.0))


def trail_payload_filled_coin(payload, contract_size=1.0):
    if not isinstance(payload, dict):
        return 0.0
    for key in ('filled_coin', 'filled_qty_coin'):
        value = trail_safe_float(payload.get(key), 0.0)
        if value > 0:
            return value
    driver_value = payload_filled_driver(payload)
    if driver_value > 0:
        return trail_convert_qty_to_coins('', driver_value, contract_size=contract_size)
    filled_qty_coin = trail_safe_float(payload.get('filled_qty'), 0.0)
    if filled_qty_coin > 0:
        return filled_qty_coin
    return trail_convert_qty_to_coins('', payload.get('filled'), contract_size=contract_size)


def trail_extract_fill_from_order(order_obj, exchange_id, contract_size=1.0):
    if not isinstance(order_obj, dict):
        return 0.0, 0.0

    info = order_obj.get('info') if isinstance(order_obj.get('info'), dict) else {}
    qty_coin = trail_payload_filled_coin(order_obj, contract_size=contract_size)
    price_candidates = [
        order_obj.get('average'),
        order_obj.get('avgPrice'),
        info.get('avgPrice'),
        info.get('avgPx'),
        info.get('priceAvg'),
        info.get('fillPx'),
    ]

    price_val = 0.0
    for p in price_candidates:
        price_val = trail_safe_float(p, 0.0)
        if price_val > 0:
            break

    if qty_coin <= 0:
        return 0.0, 0.0
    return qty_coin, price_val


async def trail_fetch_order_fill(
    adapter,
    exchange_id,
    symbol,
    order_id,
    contract_size=1.0,
):
    if not adapter or not symbol or order_id in [None, '']:
        return 0.0, 0.0, ''

    # 1. Prefer adapter fetch_order implementations such as Binance and Bybit.
    try:
        if hasattr(adapter, 'fetch_order'):
            order_obj = await adapter.fetch_order(order_id, symbol)
            qty, price = trail_extract_fill_from_order(order_obj, exchange_id, contract_size=contract_size)
            return qty, price, 'order:adapter.fetch_order'
    except Exception:
        pass

    # 2. Use the native trailing-status endpoint, then ordinary order status if unsupported.
    try:
        trailing_status_getter = getattr(adapter, 'get_trailing_order_status', None)
        if callable(trailing_status_getter):
            status_obj = await trailing_status_getter(symbol, order_id)
            source_label = 'order:get_trailing_order_status'
        else:
            status_obj = await adapter.get_order_status(symbol, order_id)
            source_label = 'order:get_order_status'
        if isinstance(status_obj, dict):
            filled_qty = trail_payload_filled_coin(status_obj, contract_size=contract_size)
            avg_price = trail_safe_float(status_obj.get('avg_price'), 0.0)
            if filled_qty > 0:
                return filled_qty, avg_price, source_label
    except Exception:
        pass

    return 0.0, 0.0, ''


def trail_extract_fill_from_trade(trade_obj, exchange_id, contract_size=1.0):
    if not isinstance(trade_obj, dict):
        return 0.0, 0.0
    info = trade_obj.get('info') if isinstance(trade_obj.get('info'), dict) else {}

    qty_candidates = [
        trade_obj.get('amount'),
        trade_obj.get('qty'),
        info.get('qty'),
        info.get('size'),
        info.get('fillSz'),
        info.get('executedQty'),
        info.get('accFillSz'),
    ]
    price_candidates = [
        trade_obj.get('price'),
        trade_obj.get('average'),
        info.get('price'),
        info.get('avgPrice'),
        info.get('avgPx'),
        info.get('fillPx'),
        info.get('executePrice'),
    ]

    qty_raw = 0.0
    for q in qty_candidates:
        qty_raw = trail_safe_float(q, 0.0)
        if qty_raw > 0:
            break

    price_val = 0.0
    for p in price_candidates:
        price_val = trail_safe_float(p, 0.0)
        if price_val > 0:
            break

    qty_coins = trail_convert_qty_to_coins(exchange_id, qty_raw, contract_size=contract_size)
    return qty_coins, price_val


def trail_trade_order_id(trade_obj):
    if not isinstance(trade_obj, dict):
        return ''
    info = trade_obj.get('info') if isinstance(trade_obj.get('info'), dict) else {}
    return str(
        trade_obj.get('order')
        or trade_obj.get('orderId')
        or info.get('orderId')
        or info.get('ordId')
        or ''
    ).strip()


def trail_trade_side(trade_obj):
    if not isinstance(trade_obj, dict):
        return ''
    info = trade_obj.get('info') if isinstance(trade_obj.get('info'), dict) else {}
    return str(trade_obj.get('side') or info.get('side') or '').strip().upper()


def trail_trade_timestamp_ms(trade_obj):
    if not isinstance(trade_obj, dict):
        return 0
    info = trade_obj.get('info') if isinstance(trade_obj.get('info'), dict) else {}
    ts = trade_obj.get('timestamp')
    if ts is None:
        ts = info.get('time') or info.get('ts') or info.get('cTime')
    return int(trail_safe_float(ts, 0.0))


async def trail_fetch_trade_fill(
    adapter,
    exchange_id,
    symbol,
    side='',
    order_id=None,
    since_ms=0,
    contract_size=1.0,
):
    if not adapter or not symbol:
        return 0.0, 0.0, ''

    ex = str(exchange_id or '').strip().lower()
    side_up = str(side or '').strip().upper()
    order_id_str = str(order_id).strip() if order_id not in [None, ''] else ''

    trades = []
    client = getattr(adapter, 'client', None)

    # 1. Shared CCXT fetch_my_trades
    if client and hasattr(client, 'fetch_my_trades'):
        params = {}
        if ex == 'bybit':
            params = {'category': 'linear'}
        elif ex in ['bitget']:
            params = {'productType': 'USDT-FUTURES'}

        candidate_calls = [
            {'symbol': symbol, 'since': int(since_ms) if since_ms > 0 else None, 'limit': 100, 'params': params},
        ]
        for call in candidate_calls:
            try:
                fetched = await client.fetch_my_trades(
                    call['symbol'],
                    since=call['since'],
                    limit=call['limit'],
                    params=call['params'],
                )
                if isinstance(fetched, list) and len(fetched) > 0:
                    trades = fetched
                    break
            except Exception:
                continue

    # 2. Native Binance trade lookup
    if (not trades) and ex in ['binance', 'bn'] and client and hasattr(client, 'futures_account_trades'):
        try:
            rows = await client.futures_account_trades(symbol=symbol)
            if isinstance(rows, list):
                for r in rows:
                    trades.append(
                        {
                            'side': r.get('side'),
                            'amount': r.get('qty'),
                            'price': r.get('price'),
                            'timestamp': r.get('time'),
                            'orderId': r.get('orderId'),
                            'info': r,
                        }
                    )
        except Exception:
            pass

    if not trades:
        return 0.0, 0.0, ''

    total_qty = 0.0
    total_value = 0.0
    priced_qty = 0.0
    since_guard = int(since_ms) - 3000 if since_ms > 0 else 0

    for t in trades:
        # Filter timestamps to exclude earlier trades.
        ts = trail_trade_timestamp_ms(t)
        if since_guard > 0 and ts > 0 and ts < since_guard:
            continue

        # Filter direction.
        t_side = trail_trade_side(t)
        if side_up and t_side and t_side != side_up:
            continue

        # Restrict matches to order_id when available.
        if order_id_str:
            t_oid = trail_trade_order_id(t)
            if t_oid != order_id_str:
                continue
        else:
            # Without order identity, do not attribute other same-direction account trades to this task.
            continue

        qty_coins, price_val = trail_extract_fill_from_trade(t, exchange_id, contract_size=contract_size)
        if qty_coins <= 0:
            continue
        total_qty += qty_coins
        if price_val > 0:
            total_value += qty_coins * price_val
            priced_qty += qty_coins

    if total_qty > 0:
        avg_price = total_value / total_qty if total_value > 0 and priced_qty == total_qty else 0.0
        return total_qty, avg_price, 'trade:fetch_my_trades'
    return 0.0, 0.0, ''


async def trail_reconcile_terminal_fill(
    adapter,
    exchange_id,
    symbol,
    side='',
    order_id=None,
    since_ms=0,
    contract_size=1.0,
    known_fill_qty=0.0,
    known_avg_price=0.0,
):
    known_fill_qty = trail_safe_float(known_fill_qty, 0.0)
    known_avg_price = trail_safe_float(known_avg_price, 0.0)
    if known_fill_qty > 0 and known_avg_price > 0:
        return known_fill_qty, known_avg_price, 'execution_result'

    order_qty = 0.0
    order_price = 0.0
    source = ''

    q1, p1, src1 = await trail_fetch_order_fill(
        adapter=adapter,
        exchange_id=exchange_id,
        symbol=symbol,
        order_id=order_id,
        contract_size=contract_size,
    )
    if q1 > 0 or p1 > 0:
        order_qty, order_price, source = q1, p1, src1

    q2, p2, src2 = await trail_fetch_trade_fill(
        adapter=adapter,
        exchange_id=exchange_id,
        symbol=symbol,
        side=side,
        order_id=order_id,
        since_ms=since_ms,
        contract_size=contract_size,
    )
    if q2 > 0 and q2 >= max(order_qty, known_fill_qty):
        if q2 > order_qty or p2 > 0:
            order_price = p2
        order_qty = q2
        source = src2
    elif q2 <= 0 and p2 > 0 and order_price <= 0:
        order_price = p2
        source = src2

    final_qty = order_qty
    final_price = order_price
    if final_qty < known_fill_qty:
        final_qty = known_fill_qty
        final_price = known_avg_price if known_avg_price > 0 else 0.0
        source = 'execution_result'
    elif final_qty == known_fill_qty and final_qty > 0 and final_price <= 0 and known_avg_price > 0:
        final_price = known_avg_price
        if not source:
            source = 'execution_result'
    if not source and (final_qty > 0 or final_price > 0):
        source = 'order-or-trade'
    if not source:
        source = 'none'
    return final_qty, final_price, source


async def run(task_id: str, tasks_db: dict, cancel_event: asyncio.Event, **kwargs):
    adapter = None
    client = None

    exchange_id = kwargs.get('exchange')
    symbol = kwargs.get('symbol', '').strip().upper()
    quote_currency = str(kwargs.get('quote_currency') or kwargs.get('quoteCurrency') or '').strip().upper()

    full_symbol_input = build_exchange_symbol_input(
        exchange_id,
        symbol,
        quote_currency,
        hyperliquid_dex_type=kwargs.get('hyperliquid_dex_type') or kwargs.get('hyperliquidDexType'),
        market_type=kwargs.get('marketType') or kwargs.get('market_type'),
    )
    qty_unit = extract_fill_qty_unit(symbol)

    account = kwargs.get('account')
    amount_param = float(kwargs.get('amount', 0))
    order_mode = kwargs.get('orderMode', 'BY_QUOTE')
    action = str(kwargs.get('action', 'OPEN') or 'OPEN').strip().upper()
    market_type = str(kwargs.get('marketType') or kwargs.get('market_type') or '').strip().upper()

    try:
        activation_price = float(kwargs.get('activationPrice', 0) or 0)
    except Exception:
        activation_price = 0.0
    callback_rate_pct = float(kwargs.get('callbackRate', 1.0) or 0.0)
    callback_rate = callback_rate_pct / 100.0
    callback_mode = str(kwargs.get('callbackMode', 'PCT') or 'PCT').strip().upper()
    callback_mode = 'DIST' if callback_mode == 'DIST' else 'PCT'
    callback_distance = max(float(kwargs.get('callbackDistance', 0.0) or 0.0), 0.0)
    execution_method = kwargs.get('executionMethod', 'CHASE')
    driver_mode = 'LIMIT_CHASE' if execution_method == 'CHASE' else 'MARKET'
    method_execution_identity = "maker" if str(execution_method or "").strip().upper() == "CHASE" else "taker"

    execution_venue = normalize_venue(kwargs.get('executionVenue', 'LOCAL'))
    trigger_price_ref = normalize_exchange_trail_trigger_price_ref(
        exchange_id,
        market_type,
        execution_venue,
        kwargs.get('triggerPriceRef'),
        'LAST',
    )

    timeout, timeout_behavior = get_limit_chase_policy()

    rsi_mode = kwargs.get('rsiMode', 'NONE')
    rsi_timeframe = kwargs.get('rsiTimeframe', '1m')
    rsi_threshold = float(kwargs.get('rsiThreshold', 0) or 0)

    needs_feed_subscription = execution_venue != 'EXCHANGE'
    if needs_feed_subscription:
        await feed.subscribe(
            exchange_id,
            full_symbol_input,
            task_id=task_id,
            market_type=market_type,
            account_name=account,
            price_type='LAST',
        )

    tasks_db[task_id]['realtime_stats'] = {
        'current': 0.0,
        'current_price': 0.0,
        'rsi': None,
        'progress_phase': 'INIT',
        'filled_qty': 0.0,
        'filled_price': 0.0,
        'target_qty': 0.0,
        'extreme': 0.0,
        'extreme_price': 0.0,
        'trigger': 0.0,
        'trigger_price': 0.0,
    }

    callback_desc = f"{callback_distance} USD" if callback_mode == 'DIST' else f"{callback_rate_pct:.4f}%"
    task_started_ms = int(time.time() * 1000)
    trail_log(
        task_id,
        log_message(
            'strategies_trail.run_17',
            f"{full_symbol_input}",
            f"{execution_venue}",
            f"{activation_price}",
            f"{callback_mode}",
            f"{callback_desc}",
            f"{rsi_mode}",
            f"{rsi_threshold}",
            f"{rsi_timeframe}",
        ),
    )

    local_klines = []

    try:
        adapter = await get_exchange_adapter(exchange_id, account, market_type=market_type)
        client = await adapter.init_client()

        side = str(kwargs.get('side', '') or '').upper()
        if not side and rsi_mode != 'NONE':
            if action == 'OPEN':
                side = 'BUY' if rsi_mode == '<=' else 'SELL'
            else:
                side = 'SELL' if rsi_mode == '<=' else 'BUY'

        tasks_db[task_id]['params']['side'] = side

        if side not in ['BUY', 'SELL']:
            raise Exception(fi18n("ui.backend.text.direction_param_invalid"))

        # Exchange-native execution
        if execution_venue == 'EXCHANGE':
            is_okx_exchange = str(exchange_id or '').strip().lower() == 'okx'
            is_binance_exchange = str(exchange_id or '').strip().lower() in ['binance', 'bn']
            is_bybit_exchange = str(exchange_id or '').strip().lower() == 'bybit'
            is_gate_exchange = str(exchange_id or '').strip().lower() in ['gateio', 'gate']
            is_hyperliquid_exchange = str(exchange_id or '').strip().lower() in ['hyperliquid', 'hl']
            is_relaxed_direction_exchange = str(exchange_id or '').strip().lower() in ['okx', 'bitget', 'gateio', 'gate', 'hyperliquid', 'hl']
            is_exchange_activation_optional = (
                is_okx_exchange or is_binance_exchange or is_bybit_exchange or is_gate_exchange or is_hyperliquid_exchange
            )
            bybit_close_full_qty = None
            if is_hyperliquid_exchange:
                method_execution_identity = 'taker'
                tasks_db[task_id]['params']['triggerPriceRef'] = 'MARK'
                tasks_db[task_id]['params']['executionMethod'] = 'MARKET'
            if is_okx_exchange or is_bybit_exchange:
                trigger_price_ref = 'LAST'
                tasks_db[task_id]['params']['triggerPriceRef'] = 'LAST'
            if is_bybit_exchange and action != 'CLOSE':
                raise Exception(fi18n("ui.backend.text.bybit_exchange_trail_close_only"))
            if rsi_mode != 'NONE':
                raise Exception(fi18n("ui.backend.text.exchange_trail_rsi_unsupported"))
            if activation_price <= 0 and (not is_exchange_activation_optional):
                raise Exception(fi18n("ui.backend.text.exchange_trail_activation_required"))

            current_p = 0.0
            retry_count = 0
            while current_p <= 0 and retry_count < 20:
                if cancel_event.is_set():
                    return
                try:
                    if is_hyperliquid_exchange:
                        current_p = float((await adapter.get_price_types(full_symbol_input)).get('MARK') or 0)
                    else:
                        current_p = await adapter.get_mark_price(full_symbol_input)
                except Exception:
                    current_p = 0.0
                if current_p <= 0 and not is_hyperliquid_exchange:
                    try:
                        current_p = await adapter.get_rest_price(full_symbol_input)
                    except Exception:
                        current_p = 0.0
                if current_p > 0:
                    break
                retry_count += 1
                await asyncio.sleep(0.2)

            if current_p <= 0:
                raise Exception(fi18n("ui.backend.text.exchange_trail_activation_check_price_unavailable"))

            tasks_db[task_id]['realtime_stats']['current'] = float(current_p)
            tasks_db[task_id]['realtime_stats']['current_price'] = float(current_p)

            if is_bybit_exchange and action == 'CLOSE':
                all_pos = await adapter.fetch_all_positions_cache()
                target_cache_key = build_position_cache_key(
                    exchange_id,
                    market_type,
                    symbol,
                    quote_currency,
                    hyperliquid_dex_type=kwargs.get('hyperliquid_dex_type') or kwargs.get('hyperliquidDexType'),
                )
                target_pos = all_pos.get(target_cache_key) if target_cache_key else {}
                if not isinstance(target_pos, dict):
                    target_pos = {}

                long_amt = float(target_pos.get('long', 0.0) or 0.0)
                short_amt = float(target_pos.get('short', 0.0) or 0.0)
                long_entry = float(target_pos.get('long_entry', 0.0) or 0.0)
                short_entry = float(target_pos.get('short_entry', 0.0) or 0.0)

                if side == 'SELL':
                    if long_amt <= 0 or long_entry <= 0:
                        raise Exception(fi18n("ui.backend.text.bybit_trail_long_entry_price_missing"))
                    if float(activation_price) > 0 and not (
                        float(activation_price) > float(current_p) and float(activation_price) > float(long_entry)
                    ):
                        raise Exception(fi18n("ui.backend.text.bybit_trail_long_activation_above_entry_market"))
                    bybit_close_full_qty = float(long_amt)
                elif side == 'BUY':
                    if short_amt <= 0 or short_entry <= 0:
                        raise Exception(fi18n("ui.backend.text.bybit_trail_short_entry_price_missing"))
                    if float(activation_price) > 0 and not (
                        float(activation_price) < float(current_p) and float(activation_price) < float(short_entry)
                    ):
                        raise Exception(fi18n("ui.backend.text.bybit_trail_short_activation_below_entry_market"))
                    bybit_close_full_qty = float(short_amt)
                else:
                    raise Exception(fi18n("ui.backend.text.bybit_trail_close_direction_invalid"))
                if bybit_close_full_qty is None or bybit_close_full_qty <= 0:
                    raise Exception(fi18n("ui.backend.text.bybit_trail_close_position_missing"))
                trail_log(
                    task_id,
                    log_message('strategies_trail.run_16', f"{amount_param}", f"{bybit_close_full_qty}"),
                )
                tasks_db[task_id]['realtime_stats']['bybit_close_full_qty'] = bybit_close_full_qty
            elif (
                market_type == 'FUTURES'
                and (not is_relaxed_direction_exchange)
                and not (is_binance_exchange and activation_price <= 0)
            ):
                if abs(float(activation_price) - float(current_p)) < 1e-12:
                    raise Exception(fi18n("ui.backend.text.activation_price_cannot_equal_current"))

                require_buy_side = activation_price < current_p
                if (require_buy_side and side != 'BUY') or ((not require_buy_side) and side != 'SELL'):
                    raise Exception(build_exchange_direction_error(action, require_buy_side))

            market_info = await get_task_market_info(adapter, full_symbol_input)
            full_symbol = market_info['symbol']
            step_size = market_info['step_size']
            contract_size = float(market_info.get('contract_size', 1.0) or 1.0)

            if is_bybit_exchange and action == 'CLOSE' and bybit_close_full_qty is not None:
                qty_to_order = bybit_close_full_qty
            else:
                requested_coin_qty = amount_param
                if order_mode == 'BY_QUOTE':
                    requested_coin_qty = amount_param / float(current_p)
                if market_type == 'SPOT':
                    target_build = build_fill_target(
                        adapter,
                        requested_coin_qty,
                        exchange_id=exchange_id,
                        market_type=market_type,
                        action=action,
                        market_info=market_info,
                        reference_price=current_p,
                    )
                    step_aligned_target_coin = float(target_build.get('step_aligned_coin_qty') or 0.0)
                    qty_to_order = float(target_build.get('target_coin_qty') or 0.0)
                    if step_aligned_target_coin <= 0:
                        raise Exception(fi18n("ui.backend.text.order_amount_below_min_unit", {"p0": step_size}))
                    if qty_to_order <= 0:
                        if not target_build.get('min_size_ok', True):
                            raise Exception(fi18n("ui.backend.text.order_qty_below_exchange_min"))
                        if not target_build.get('min_notional_ok', True):
                            raise Exception(fi18n("ui.backend.text.order_amount_below_exchange_min"))
                        raise Exception(fi18n("ui.backend.text.order_amount_below_min_unit", {"p0": step_size}))
                else:
                    qty_to_order = requested_coin_qty

            qty_to_order = float(adjust_coin_quantity(adapter, qty_to_order, market_info))
            if qty_to_order <= 0:
                raise Exception(fi18n("ui.backend.text.order_amount_below_min_unit", {"p0": step_size}))
            expected_filled_coins = qty_to_order
            tasks_db[task_id]['realtime_stats']['target_qty'] = float(qty_to_order)

            tasks_db[task_id]['status'] = 'PENDING'
            tasks_db[task_id]['realtime_stats']['progress_phase'] = 'EXCHANGE_SUBMITTING'
            tasks_db[task_id]['progress'] = fi18n("ui.backend.text.exchange_trail_submitting")

            exchange_callback_mode = callback_mode
            exchange_callback_rate_pct = 0.0
            exchange_callback_rate_text = ''
            exchange_callback_distance = callback_distance
            exchange_callback_desc = callback_desc
            if callback_mode == 'DIST':
                if callback_distance <= 0:
                    raise Exception(fi18n("ui.backend.text.callback_distance_must_be_positive"))
                if is_hyperliquid_exchange:
                    exchange_callback_mode = 'DIST'
                    exchange_callback_distance = float(callback_distance)
                    exchange_callback_desc = f"{callback_distance} USD"
                elif is_okx_exchange:
                    # OKX natively supports callbackSpread as a price distance.
                    # Submit the configured DIST value directly without ratio conversion.
                    exchange_callback_mode = 'DIST'
                    exchange_callback_distance = float(callback_distance)
                    exchange_callback_desc = f"{callback_distance} USD"
                    trail_log(
                        task_id,
                        log_message('strategies_trail.run_15', f"{activation_price}", f"{callback_distance}"),
                    )
                elif is_bybit_exchange:
                    # Bybit trailing execution uses trailingStop as a price distance.
                    # Submit the configured DIST value directly to avoid round-trip conversion errors.
                    exchange_callback_mode = 'DIST'
                    exchange_callback_distance = float(callback_distance)
                    exchange_callback_desc = f"{callback_distance} USD"
                    trail_log(
                        task_id,
                        log_message('strategies_trail.run_14', f"{activation_price}", f"{callback_distance}"),
                    )
                elif is_gate_exchange:
                    exchange_callback_mode = 'DIST'
                    exchange_callback_distance = float(callback_distance)
                    exchange_callback_desc = f"{callback_distance} USD"
                    trail_log(
                        task_id,
                        log_message('strategies_trail.run_13', f"{activation_price}", f"{callback_distance}"),
                    )
                else:
                    callback_base_price = float(activation_price)
                    if callback_base_price <= 0 and is_binance_exchange:
                        if trigger_price_ref == 'MARK':
                            try:
                                callback_base_price = float(await adapter.get_mark_price(full_symbol_input) or 0.0)
                            except Exception:
                                callback_base_price = 0.0
                        else:
                            try:
                                callback_base_price = float(await adapter.get_rest_price(full_symbol_input) or 0.0)
                            except Exception:
                                callback_base_price = 0.0
                        if callback_base_price <= 0:
                            callback_base_price = float(current_p)
                    if callback_base_price <= 0 and is_okx_exchange:
                        callback_base_price = float(current_p)
                    if callback_base_price <= 0:
                        raise Exception(fi18n("ui.backend.text.activation_price_must_be_positive"))
                    raw_exchange_callback_rate_pct = (float(callback_distance) / callback_base_price) * 100.0
                    validate_callback_rate_pct(raw_exchange_callback_rate_pct, exchange_id, market_type)
                    exchange_callback_rate_pct = normalize_callback_rate_pct(
                        raw_exchange_callback_rate_pct,
                        exchange_id,
                        market_type,
                    )
                    exchange_callback_rate_text = format_callback_rate_pct(
                        exchange_callback_rate_pct,
                        exchange_id,
                        market_type,
                    )
                    if exchange_callback_rate_pct <= 0:
                        raise Exception(fi18n("ui.backend.text.callback_rate_conversion_failed"))
                    exchange_callback_mode = 'PCT'
                    exchange_callback_distance = 0.0
                    exchange_callback_desc = (
                        fi18n('ui.backend.text.trail_run_006', {'p0': str(exchange_callback_rate_text), 'p1': str(callback_distance)})
                    )
                    trail_log(
                        task_id,
                        log_message(
                            'strategies_trail.run_12',
                            f"{callback_base_price}",
                            f"{callback_distance}",
                            f"{raw_exchange_callback_rate_pct:.6f}",
                            f"{exchange_callback_rate_text}",
                        ),
                    )
            elif is_hyperliquid_exchange:
                if callback_rate_pct <= 0:
                    raise Exception(fi18n("ui.backend.text.callback_rate_must_be_positive"))
                exchange_callback_rate_pct = callback_rate_pct
                exchange_callback_rate_text = format(Decimal(str(callback_rate_pct)), 'f')
                exchange_callback_desc = f"{exchange_callback_rate_text}%"
            else:
                validate_callback_rate_pct(callback_rate_pct, exchange_id, market_type)
                exchange_callback_rate_pct = normalize_callback_rate_pct(
                    callback_rate_pct,
                    exchange_id,
                    market_type,
                )
                exchange_callback_rate_text = format_callback_rate_pct(
                    exchange_callback_rate_pct,
                    exchange_id,
                    market_type,
                )
                if exchange_callback_rate_pct <= 0:
                    raise Exception(fi18n("ui.backend.text.callback_rate_must_be_positive"))
                if is_bybit_exchange:
                    callback_base_price = float(activation_price) if float(activation_price) > 0 else float(current_p)
                    if callback_base_price <= 0:
                        raise Exception(fi18n("ui.backend.text.bybit_callback_rate_current_price_unavailable"))
                    exchange_callback_mode = 'DIST'
                    exchange_callback_distance = callback_base_price * (exchange_callback_rate_pct / 100.0)
                    exchange_callback_desc = (
                        fi18n('ui.backend.text.trail_run_008', {'p0': str(exchange_callback_distance), 'p1': str(exchange_callback_rate_text)})
                    )
                    trail_log(
                        task_id,
                        log_message(
                            'strategies_trail.run_11',
                            f"{callback_base_price}",
                            f"{exchange_callback_rate_text}",
                            f"{exchange_callback_distance}",
                        ),
                    )
                else:
                    exchange_callback_desc = f"{exchange_callback_rate_text}%"

            tasks_db[task_id]['realtime_stats']['exchange_callback_rate_pct'] = exchange_callback_rate_pct
            tasks_db[task_id]['realtime_stats']['exchangeCallbackRatePct'] = exchange_callback_rate_pct
            tasks_db[task_id]['realtime_stats']['exchange_callback_mode'] = exchange_callback_mode
            tasks_db[task_id]['realtime_stats']['exchangeCallbackMode'] = exchange_callback_mode
            tasks_db[task_id]['realtime_stats']['exchange_callback_distance'] = exchange_callback_distance
            tasks_db[task_id]['realtime_stats']['exchangeCallbackDistance'] = exchange_callback_distance
            tasks_db[task_id]['params']['exchange_callback_rate_pct'] = exchange_callback_rate_pct
            tasks_db[task_id]['params']['exchangeCallbackRatePct'] = exchange_callback_rate_pct
            tasks_db[task_id]['params']['exchange_callback_mode'] = exchange_callback_mode
            tasks_db[task_id]['params']['exchangeCallbackMode'] = exchange_callback_mode
            tasks_db[task_id]['params']['exchange_callback_distance'] = exchange_callback_distance
            tasks_db[task_id]['params']['exchangeCallbackDistance'] = exchange_callback_distance
            exchange_reconcile_order_id = None

            trailing_order_kwargs = {}
            if is_okx_exchange and market_type == 'SPOT':
                trailing_order_kwargs = {
                    'quote_amount': amount_param if order_mode == 'BY_QUOTE' else 0.0,
                    'order_mode': order_mode,
                }

            order_id = await submit_prepared_order(adapter.place_trailing_order, 
                symbol=full_symbol,
                side=side,
                qty=qty_to_order,
                activation_price=(
                    None
                    if (is_okx_exchange or is_bybit_exchange or is_binance_exchange or is_hyperliquid_exchange) and (float(activation_price) <= 0)
                    else activation_price
                ),
                callback_rate=exchange_callback_rate_pct,
                callback_distance=exchange_callback_distance,
                callback_mode=exchange_callback_mode,
                reduce_only=(action == 'CLOSE'),
                trigger_price_ref=trigger_price_ref,
                action=action,
                **trailing_order_kwargs,
            )
            tasks_db[task_id]['realtime_stats']['order_id'] = order_id
            tasks_db[task_id]['status'] = getattr(adapter, 'native_trail_initial_status', 'EX_WAITING')
            pending_progress_key = getattr(adapter, 'native_trail_pending_progress_key', 'ui.backend.text.exchange_order_pending')
            if hasattr(adapter, 'native_trail_pending_progress_key'):
                tasks_db[task_id]['realtime_stats']['native_pending_progress_key'] = pending_progress_key
                tasks_db[task_id]['realtime_stats']['progress_phase'] = 'EXCHANGE_PENDING'
                tasks_db[task_id]['progress'] = fi18n(pending_progress_key)
            tasks_db[task_id]['realtime_stats']['trigger_price_ref'] = trigger_price_ref

            activation_display = activation_price if float(activation_price) > 0 else 'IMMEDIATE'
            if is_binance_exchange and float(activation_price) <= 0:
                activation_display = f"AUTO_{trigger_price_ref}"
            trail_log(
                task_id,
                log_message(
                    'strategies_trail.run_10',
                    f"{order_id}",
                    f"{side}",
                    f"{qty_to_order}",
                    f"{activation_display}",
                    f"{exchange_callback_mode}",
                    f"{exchange_callback_desc}",
                    f"{trigger_price_ref}",
                ),
            )

            last_status_filled_qty = 0.0
            last_status_avg_price = 0.0
            last_status_filled_source = ''
            native_stats = tasks_db[task_id]['realtime_stats']
            trailing_status_getter = getattr(adapter, 'get_trailing_order_status', None) or adapter.get_order_status
            polling = NativeTrailStatusPolling(
                trailing_status_getter, full_symbol, order_id, exchange_id, cancel_event, native_stats,
            )
            query_interrupted = False

            while not cancel_event.is_set():
                status_data = await polling.read()
                if status_data is None:
                    query_interrupted = True
                    break
                raw_status = status_data.get('status')
                normalized_status = normalize_exchange_conditional_status(raw_status)
                avg_price = trail_safe_float(status_data.get('avg_price'), 0.0)
                status_filled_qty = trail_payload_filled_coin(status_data, contract_size)
                status_filled_source = str(status_data.get('filled_source') or '').strip()
                exchange_reconcile_order_id = (
                    native_stats.get('trail_child_order_id') or status_data.get('reconcile_order_id')
                    or exchange_reconcile_order_id
                )
                if not polling.failures:
                    native_stats['exchange_raw_state'] = status_data.get('raw_state', '')
                    native_stats['exchange_status_source'] = status_data.get('source', '')
                if status_filled_source and status_filled_source != "none":
                    native_stats['exchange_filled_source'] = status_filled_source
                    last_status_filled_source = status_filled_source
                trail_update_exchange_terminal_stats(
                    native_stats, status_data, side=side, callback_mode=exchange_callback_mode,
                    callback_rate=exchange_callback_rate_pct / 100.0,
                    callback_distance=exchange_callback_distance, fill_price=avg_price,
                )
                last_status_filled_qty, last_status_avg_price = merge_fill_evidence(
                    last_status_filled_qty, last_status_avg_price, status_filled_qty, avg_price,
                )

                if polling.failures:
                    native_stats['progress_phase'] = 'EXCHANGE_QUERY_UNCONFIRMED'
                    await polling.wait()
                    continue

                if normalized_status in {'WAITING', 'UNKNOWN'} and (
                    status_data.get('triggered') is True or native_stats.get('trail_child_order_id')
                    or status_filled_qty > 0
                ):
                    normalized_status = 'RUNNING'

                tasks_db[task_id]['realtime_stats']['exchange_order_status'] = normalized_status

                if normalized_status == 'FILLED':
                    known_fill_qty = last_status_filled_qty
                    known_avg_price = last_status_avg_price
                    rec_qty, rec_price, rec_source = await trail_reconcile_terminal_fill(
                        adapter=adapter,
                        exchange_id=exchange_id,
                        symbol=full_symbol,
                        side=side,
                        order_id=exchange_reconcile_order_id or order_id,
                        since_ms=task_started_ms,
                        contract_size=contract_size,
                        known_fill_qty=known_fill_qty,
                        known_avg_price=known_avg_price,
                    )
                    if rec_source == 'execution_result' and status_filled_source:
                        rec_source = status_filled_source
                    fill_state = classify_fill_completion(
                        adapter,
                        rec_qty,
                        qty_to_order,
                        market_info=market_info,
                    )
                    tasks_db[task_id]['realtime_stats']['target_qty'] = float(qty_to_order)
                    tasks_db[task_id]['realtime_stats']['filled_qty'] = float(rec_qty)
                    tasks_db[task_id]['realtime_stats']['filled_price'] = float(rec_price)
                    tasks_db[task_id]['realtime_stats']['filled_at'] = float(rec_price)
                    tasks_db[task_id]['realtime_stats']['fill_reconcile_source'] = rec_source
                    trail_update_exchange_terminal_stats(
                        tasks_db[task_id]['realtime_stats'],
                        status_data,
                        side=side,
                        callback_mode=exchange_callback_mode,
                        callback_rate=exchange_callback_rate_pct / 100.0,
                        callback_distance=exchange_callback_distance,
                        fill_price=rec_price,
                    )
                    tasks_db[task_id]['realtime_stats']['execution_identity'] = method_execution_identity
                    require_confirmed_fill(exchange_reconcile_order_id or order_id, rec_qty, rec_price)
                    if fill_state == 'NONE':
                        tasks_db[task_id]['status'] = 'FAILED'
                        tasks_db[task_id]['realtime_stats']['progress_phase'] = 'EXCHANGE_FILLED_MISSING_REAL_FILL'
                        tasks_db[task_id]['error'] = fi18n("ui.backend.text.local_trail_fill_report_abnormal")
                        trail_log(
                            task_id,
                            log_message('strategies_trail.run_09'),
                        )
                        return
                    if fill_state == 'FULL':
                        tasks_db[task_id]['status'] = 'COMPLETED'
                        tasks_db[task_id]['realtime_stats']['progress_phase'] = 'EXCHANGE_FILLED'
                    else:
                        tasks_db[task_id]['status'] = 'PARTIAL'
                        tasks_db[task_id]['error'] = fi18n("ui.backend.text.order_not_fully_filled")
                        tasks_db[task_id]['realtime_stats']['progress_phase'] = 'EXCHANGE_FILLED_PARTIAL'
                    tasks_db[task_id]['progress'] = fi18n("ui.backend.text.exchange_trail_filled_progress")
                    trail_log(task_id, build_fill_completion_log_message(rec_qty, qty_to_order, fill_state, qty_unit))
                    trail_log(
                        task_id,
                        log_message('strategies_trail.run_08', f"{rec_qty:.8f}", f"{rec_price:.8f}", f"{rec_source}"),
                    )
                    return

                if normalized_status in ['CANCELLED', 'FAILED']:
                    known_fill_qty = last_status_filled_qty
                    known_avg_price = last_status_avg_price
                    rec_qty, rec_price, rec_source = await trail_reconcile_terminal_fill(
                        adapter=adapter,
                        exchange_id=exchange_id,
                        symbol=full_symbol,
                        side=side,
                        order_id=exchange_reconcile_order_id or order_id,
                        since_ms=task_started_ms,
                        contract_size=contract_size,
                        known_fill_qty=known_fill_qty,
                        known_avg_price=known_avg_price,
                    )
                    if rec_source == 'execution_result' and status_filled_source:
                        rec_source = status_filled_source
                    fill_state = classify_fill_completion(
                        adapter,
                        rec_qty,
                        qty_to_order,
                        market_info=market_info,
                    )
                    tasks_db[task_id]['realtime_stats']['target_qty'] = float(qty_to_order)
                    tasks_db[task_id]['realtime_stats']['filled_qty'] = float(rec_qty)
                    tasks_db[task_id]['realtime_stats']['filled_price'] = float(rec_price)
                    tasks_db[task_id]['realtime_stats']['filled_at'] = float(rec_price)
                    tasks_db[task_id]['realtime_stats']['fill_reconcile_source'] = rec_source
                    trail_update_exchange_terminal_stats(
                        tasks_db[task_id]['realtime_stats'],
                        status_data,
                        side=side,
                        callback_mode=exchange_callback_mode,
                        callback_rate=exchange_callback_rate_pct / 100.0,
                        callback_distance=exchange_callback_distance,
                        fill_price=rec_price,
                    )
                    if rec_qty > 0:
                        require_confirmed_fill(exchange_reconcile_order_id or order_id, rec_qty, rec_price)
                    if fill_state in {'FULL', 'PARTIAL'}:
                        tasks_db[task_id]['realtime_stats']['execution_identity'] = method_execution_identity
                    if fill_state != 'FULL':
                        reason = describe_terminal_order(exchange_id, status_data, partial=rec_qty > 0)
                        if reason:
                            tasks_db[task_id]['exchange_terminal_reason'] = reason
                    if normalized_status == 'CANCELLED':
                        if fill_state == 'FULL':
                            tasks_db[task_id]['status'] = 'COMPLETED'
                            tasks_db[task_id]['realtime_stats']['progress_phase'] = 'EXCHANGE_FILLED'
                            tasks_db[task_id]['progress'] = fi18n("ui.backend.text.exchange_trail_filled_progress")
                        elif fill_state == 'PARTIAL':
                            tasks_db[task_id]['status'] = 'PARTIAL'
                            tasks_db[task_id]['error'] = fi18n("ui.backend.text.exchange_trail_external_cancel_partial")
                            tasks_db[task_id]['realtime_stats']['progress_phase'] = 'EXCHANGE_CANCELLED_PARTIAL'
                            tasks_db[task_id]['progress'] = fi18n("ui.backend.text.exchange_trail_external_cancel_partial_progress")
                        else:
                            tasks_db[task_id]['status'] = 'FAILED'
                            tasks_db[task_id]['error'] = fi18n("ui.backend.text.exchange_trail_external_cancelled")
                            tasks_db[task_id]['realtime_stats']['progress_phase'] = 'EXCHANGE_CANCELLED'
                            tasks_db[task_id]['progress'] = fi18n("ui.backend.text.exchange_trail_external_cancelled_progress")
                            trail_log(task_id, log_message('strategies_trail.run_07'))
                    else:
                        if fill_state == 'FULL':
                            tasks_db[task_id]['status'] = 'COMPLETED'
                            tasks_db[task_id]['realtime_stats']['progress_phase'] = 'EXCHANGE_FILLED'
                            tasks_db[task_id]['progress'] = fi18n("ui.backend.text.exchange_trail_filled_progress")
                        elif fill_state == 'PARTIAL':
                            tasks_db[task_id]['status'] = 'PARTIAL'
                            tasks_db[task_id]['error'] = fi18n("ui.backend.text.exchange_trail_failed_partial")
                            tasks_db[task_id]['realtime_stats']['progress_phase'] = 'EXCHANGE_FAILED_PARTIAL'
                            tasks_db[task_id]['progress'] = fi18n("ui.backend.text.exchange_trail_failed_partial_progress")
                        else:
                            tasks_db[task_id]['status'] = 'FAILED'
                            tasks_db[task_id]['error'] = fi18n("ui.backend.text.exchange_trail_failed")
                            tasks_db[task_id]['realtime_stats']['progress_phase'] = 'EXCHANGE_FAILED'
                    trail_log(task_id, build_fill_completion_log_message(rec_qty, qty_to_order, fill_state, qty_unit))
                    trail_log(
                        task_id,
                        log_message(
                            'strategies_trail.run_06',
                            f"{normalized_status}",
                            f"{rec_qty:.8f}",
                            f"{rec_price:.8f}",
                            f"{rec_source}",
                        ),
                    )
                    return

                update_exchange_task_status(tasks_db[task_id], normalized_status)
                tasks_db[task_id]['realtime_stats']['progress_phase'] = 'EXCHANGE_PENDING'
                tasks_db[task_id]['progress'] = fi18n(pending_progress_key)
                await polling.wait()

            if cancel_event.is_set():
                cancel_before_query = query_interrupted or polling.failures > 0

                async def cancel_exchange_trail():
                    try:
                        async with asyncio.timeout(QUERY_SECONDS):
                            cancel_trailing_order = getattr(adapter, 'cancel_trailing_order', None)
                            if callable(cancel_trailing_order):
                                await cancel_trailing_order(full_symbol, order_id, side=side, action=action)
                            else:
                                await adapter.cancel_order(full_symbol, order_id)
                    finally:
                        if exchange_reconcile_order_id and str(exchange_reconcile_order_id) != str(order_id):
                            try:
                                async with asyncio.timeout(QUERY_SECONDS):
                                    await adapter.cancel_order(full_symbol, exchange_reconcile_order_id)
                            except FillEvidenceError:
                                raise
                            except Exception:
                                pass

                async def fetch_exchange_trail():
                    nonlocal cancel_before_query
                    if cancel_before_query:
                        cancel_before_query = False
                        return None
                    return await query_native_trail(trailing_status_getter, full_symbol, order_id)

                try:
                    terminal_row = await confirm_order_cancel(
                        fetch_exchange_trail, cancel_exchange_trail,
                        lambda row: not native_trail_status_issue(row)
                        and normalize_exchange_conditional_status(row.get('status')) in {'FILLED', 'CANCELLED', 'FAILED'},
                        attempts=5,
                        retry_seconds=1.5,
                    )
                    if terminal_row is None:
                        native_stats['trail_status_issue'] = 'CANCEL_UNCONFIRMED'
                        raise RuntimeError(fi18n('ui.backend.text.order_cancel_unconfirmed', {'order': str(order_id)}))
                    native_stats.pop('trail_status_issue', None)
                    exchange_reconcile_order_id = terminal_row.get('reconcile_order_id') or terminal_row.get('child_order_id') or exchange_reconcile_order_id
                    last_status_filled_qty, last_status_avg_price = merge_fill_evidence(
                        last_status_filled_qty, last_status_avg_price,
                        trail_payload_filled_coin(terminal_row, contract_size), terminal_row.get('avg_price'),
                    )
                    rec_qty, rec_price, rec_source = await trail_reconcile_terminal_fill(
                        adapter=adapter,
                        exchange_id=exchange_id,
                        symbol=full_symbol,
                        side=side,
                        order_id=exchange_reconcile_order_id or order_id,
                        since_ms=task_started_ms,
                        contract_size=contract_size,
                        known_fill_qty=last_status_filled_qty,
                        known_avg_price=last_status_avg_price,
                    )
                    if rec_source == 'execution_result' and last_status_filled_source:
                        rec_source = last_status_filled_source
                    fill_state = classify_fill_completion(
                        adapter,
                        rec_qty,
                        qty_to_order,
                        market_info=market_info,
                    )
                    tasks_db[task_id]['realtime_stats']['target_qty'] = float(qty_to_order)
                    tasks_db[task_id]['realtime_stats']['filled_qty'] = float(rec_qty)
                    tasks_db[task_id]['realtime_stats']['filled_price'] = float(rec_price)
                    tasks_db[task_id]['realtime_stats']['filled_at'] = float(rec_price)
                    tasks_db[task_id]['realtime_stats']['fill_reconcile_source'] = rec_source
                    if rec_qty > 0 or normalize_exchange_conditional_status(terminal_row.get('status')) == 'FILLED':
                        require_confirmed_fill(exchange_reconcile_order_id or order_id, rec_qty, rec_price)
                    if fill_state != 'FULL':
                        reason = terminal_order_reason_before_cancel(
                            exchange_id, terminal_row, partial=rec_qty > 0,
                        )
                        if reason:
                            tasks_db[task_id]['exchange_terminal_reason'] = reason
                    trail_update_exchange_terminal_stats(
                        tasks_db[task_id]['realtime_stats'],
                        {},
                        side=side,
                        callback_mode=exchange_callback_mode,
                        callback_rate=exchange_callback_rate_pct / 100.0,
                        callback_distance=exchange_callback_distance,
                        fill_price=rec_price,
                    )
                    if tasks_db[task_id].get('status') not in ['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED']:
                        if fill_state == 'FULL':
                            tasks_db[task_id]['status'] = 'COMPLETED'
                            tasks_db[task_id]['realtime_stats']['progress_phase'] = 'EXCHANGE_FILLED'
                            tasks_db[task_id]['progress'] = fi18n("ui.backend.text.exchange_trail_filled_progress")
                        elif fill_state == 'PARTIAL':
                            tasks_db[task_id]['status'] = 'PARTIAL'
                            tasks_db[task_id]['realtime_stats']['progress_phase'] = 'EXCHANGE_CANCEL_REQUEST_PARTIAL'
                            tasks_db[task_id]['progress'] = fi18n("ui.backend.text.exchange_trail_cancel_request_partial_progress")
                        else:
                            tasks_db[task_id]['status'] = 'CANCELLED'
                            tasks_db[task_id]['realtime_stats']['progress_phase'] = 'EXCHANGE_CANCEL_REQUESTED'
                            tasks_db[task_id]['progress'] = fi18n("ui.backend.text.exchange_trail_cancelled_progress")
                    trail_log(task_id, build_fill_completion_log_message(
                        rec_qty, qty_to_order, fill_state, qty_unit, terminal_status=tasks_db[task_id]['status'],
                    ))
                    trail_log(
                        task_id,
                        log_message('strategies_trail.run_05', f"{rec_qty:.8f}", f"{rec_price:.8f}", f"{rec_source}"),
                    )
                except FillEvidenceError:
                    raise
                except ExchangeAuthFailure:
                    native_stats['trail_status_issue'] = 'AUTH'
                    raise
                except Exception as stop_error:
                    tasks_db[task_id]['status'] = 'FAILED'
                    tasks_db[task_id]['error'] = str(stop_error)
            return

        # Local trailing execution
        state = None
        activation_wait_direction = None

        if rsi_mode == 'NONE':
            current_p = await feed.get_price(
                exchange_id, full_symbol_input, task_id=task_id, price_type="LAST",
            )
            while current_p <= 0:
                if cancel_event.is_set():
                    return
                await asyncio.sleep(1)
                current_p = await feed.get_price(
                    exchange_id, full_symbol_input, task_id=task_id, price_type="LAST",
                )

            if activation_price <= 0:
                state = 'TRACKING'
                extreme_price = float(current_p)
                trail_log(task_id, log_message('strategies_trail.run_04', f"{current_p}"))
                tasks_db[task_id]['status'] = 'RUNNING'
                tasks_db[task_id]['realtime_stats']['progress_phase'] = 'LOCAL_TRACKING'
            elif activation_price > current_p:
                activation_wait_direction = 'UP'
            elif activation_price < current_p:
                activation_wait_direction = 'DOWN'
            else:
                state = 'TRACKING'
                extreme_price = float(current_p)
                activation_wait_direction = 'NOW'
                trail_log(task_id, log_message('strategies_trail.run_03', f"{activation_price}", f"{current_p}"))
                tasks_db[task_id]['status'] = 'RUNNING'
                tasks_db[task_id]['realtime_stats']['progress_phase'] = 'LOCAL_TRACKING'

        if state != 'TRACKING':
            state = 'WAITING'
            extreme_price = 0.0

        while True:
            if cancel_event.is_set():
                break

            price = await feed.get_price(
                exchange_id, full_symbol_input, task_id=task_id, price_type="LAST",
            )
            if price <= 0:
                await asyncio.sleep(1)
                continue

            tasks_db[task_id]['realtime_stats']['current'] = float(price)
            tasks_db[task_id]['realtime_stats']['current_price'] = float(price)

            if state == 'WAITING':
                if consume_skip_builtin_activation(tasks_db[task_id]):
                    state = 'TRACKING'
                    extreme_price = price
                    tasks_db[task_id]['status'] = 'RUNNING'
                    tasks_db[task_id]['realtime_stats']['progress_phase'] = 'LOCAL_SKIP_ACTIVATION'
                    tasks_db[task_id]['progress'] = fi18n("ui.backend.text.skip_rsi_activation_started")
                    await asyncio.sleep(0.5)
                    continue
                is_activated = False
                trigger_reason = ""

                if rsi_mode != 'NONE':
                    try:
                        fetch_limit = 200 if len(local_klines) == 0 else 5
                        new_data = await adapter.get_klines(
                            symbol=full_symbol_input, interval=rsi_timeframe, limit=fetch_limit
                        )

                        if new_data:
                            local_klines = merge_rsi_klines(local_klines, new_data)

                        rsi_val = calculate_kline_rsi(local_klines)
                        tasks_db[task_id]['realtime_stats']['rsi'] = round(rsi_val, 2) if rsi_val is not None else None
                        if rsi_val is not None:
                            if rsi_mode == '<=' and rsi_val <= rsi_threshold:
                                is_activated = True
                                trigger_reason = f"RSI({rsi_val:.1f})<={rsi_threshold}"
                            elif rsi_mode == '>=' and rsi_val >= rsi_threshold:
                                is_activated = True
                                trigger_reason = f"RSI({rsi_val:.1f})>={rsi_threshold}"
                    except Exception:
                        pass

                if not is_activated and activation_price > 0 and rsi_mode == 'NONE':
                    direction = activation_wait_direction
                    if direction not in ['UP', 'DOWN', 'NOW']:
                        if activation_price > price:
                            direction = 'UP'
                        elif activation_price < price:
                            direction = 'DOWN'
                        else:
                            direction = 'NOW'
                        activation_wait_direction = direction

                    if direction == 'UP':
                        if price >= activation_price:
                            is_activated = True
                            trigger_reason = fi18n('ui.backend.text.trail_run_018')
                    elif direction == 'DOWN':
                        if price <= activation_price:
                            is_activated = True
                            trigger_reason = fi18n('ui.backend.text.trail_run_018')
                    else:
                        is_activated = True
                        trigger_reason = fi18n('ui.backend.text.trail_run_018')

                if is_activated:
                    state = 'TRACKING'
                    extreme_price = price
                    trail_log(task_id, log_message('strategies_trail.run_02', f"{trigger_reason}"))
                    tasks_db[task_id]['status'] = 'RUNNING'
                    tasks_db[task_id]['realtime_stats']['progress_phase'] = 'LOCAL_TRACKING'
                else:
                    tasks_db[task_id]['status'] = 'WAITING'
                    tasks_db[task_id]['realtime_stats']['progress_phase'] = 'LOCAL_WAITING'
                    prog_txt = []
                    if rsi_mode != 'NONE':
                        curr_rsi = tasks_db[task_id]['realtime_stats'].get('rsi')
                        prog_txt.append(
                            fi18n(
                                "ui.backend.text.waiting_rsi_condition",
                                {
                                    "p0": rsi_mode,
                                    "p1": rsi_threshold,
                                    "p2": curr_rsi if curr_rsi is not None else "...",
                                },
                            )
                        )
                    if activation_price > 0:
                        prog_txt.append(fi18n("ui.backend.text.waiting_activation_price", {"p0": activation_price}))
                    if len(prog_txt) >= 2:
                        tasks_db[task_id]['progress'] = fi18n(
                            "ui.backend.text.progress_with_summary",
                            {"p0": prog_txt[0], "p1": prog_txt[1]},
                        )
                    elif prog_txt:
                        tasks_db[task_id]['progress'] = prog_txt[0]
                    else:
                        tasks_db[task_id]['progress'] = fi18n("ui.backend.text.waiting_activation")

                await asyncio.sleep(1.0 if rsi_mode != 'NONE' else 0.5)
                continue

            if state == 'TRACKING':
                trigger_price = 0.0
                should_fire = False

                if side == 'BUY':
                    if price < extreme_price:
                        extreme_price = price
                    if callback_mode == 'DIST':
                        trigger_price = extreme_price + callback_distance
                    else:
                        trigger_price = extreme_price * (1 + callback_rate)
                    if price >= trigger_price:
                        should_fire = True
                else:
                    if price > extreme_price:
                        extreme_price = price
                    if callback_mode == 'DIST':
                        trigger_price = max(extreme_price - callback_distance, 0.0)
                    else:
                        trigger_price = extreme_price * (1 - callback_rate)
                    if price <= trigger_price:
                        should_fire = True

                tasks_db[task_id]['realtime_stats']['extreme'] = float(extreme_price)
                tasks_db[task_id]['realtime_stats']['extreme_price'] = float(extreme_price)
                tasks_db[task_id]['realtime_stats']['trigger'] = float(trigger_price)
                tasks_db[task_id]['realtime_stats']['trigger_price'] = float(trigger_price)
                tasks_db[task_id]['realtime_stats']['progress_phase'] = 'LOCAL_TRACKING'
                tasks_db[task_id]['progress'] = fi18n(
                    "ui.backend.text.trail_local_tracking_progress",
                    {"p0": extreme_price},
                )

                if should_fire:
                    trail_log(task_id, log_message('strategies_trail.run_01', f"{extreme_price}", f"{price}"))
                    state = 'EXECUTING'
                    break

                await asyncio.sleep(1.0)
                continue

        if state == 'EXECUTING' and not cancel_event.is_set():
            tasks_db[task_id]['status'] = 'SETTLING'
            tasks_db[task_id]['realtime_stats']['progress_phase'] = 'LOCAL_EXECUTING'
            tasks_db[task_id]['progress'] = fi18n("ui.backend.text.placing_order")

            local_exec_started_ms = int(time.time() * 1000)
            local_full_symbol = full_symbol_input
            local_contract_size = 1.0
            try:
                market_info = await get_task_market_info(adapter, full_symbol_input)
                full_symbol = market_info['symbol']
                step_size = market_info['step_size']
                tick_size = market_info['tick_size']
                local_full_symbol = full_symbol
                local_contract_size = float(market_info.get('contract_size', 1.0) or 1.0)

                qty_to_order = amount_param
                if order_mode == 'BY_QUOTE':
                    qty_to_order = amount_param / price

                target_build = build_fill_target(
                    adapter,
                    qty_to_order,
                    exchange_id=exchange_id,
                    market_type=market_type,
                    action=action,
                    market_info=market_info,
                    reference_price=price,
                )
                qty_to_order = float(target_build.get('target_coin_qty') or 0.0)
                trail_log(task_id, build_fill_target_log_message(qty_to_order, qty_unit))
                if qty_to_order <= 0:
                    if target_build.get('step_aligned_coin_qty', 0.0) > 0 and not target_build.get('min_notional_ok', True):
                        raise Exception(fi18n("ui.backend.text.order_amount_below_exchange_min"))
                    raise Exception(fi18n("ui.backend.text.order_amount_below_min_unit", {"p0": step_size}))

                execution_result = await order_driver.execute_order(
                    exchange=exchange_id,
                    client=client,
                    symbol=full_symbol,
                    side=side,
                    action=action,
                    amount=qty_to_order,
                    mode=driver_mode,
                    market_type=market_type,
                    timeout=timeout,
                    timeout_behavior=timeout_behavior,
                    step_size=step_size,
                    tick_size=tick_size,
                    task_id=trail_driver_log_id(task_id),
                    cancel_event=cancel_event,
                    chase_interval=1.0,
                    quote_amount=trail_market_quote_amount(exchange_id, market_type, order_mode, side, amount_param),
                    reference_price=price,
                    feed_task_id=task_id,
                    account_name=account,
                    reference_symbol=full_symbol_input,
                    fill_update=partial(publish_fill_progress, tasks_db[task_id]['realtime_stats']),
                )
                filled, avg = execution_result
                execution_identity = "maker" if str(execution_method or "").strip().upper() == "CHASE" else "taker"

                rec_qty, rec_price, rec_source = await trail_reconcile_terminal_fill(
                    adapter=adapter,
                    exchange_id=exchange_id,
                    symbol=local_full_symbol,
                    side=side,
                    order_id=None,
                    since_ms=local_exec_started_ms,
                    contract_size=local_contract_size,
                    known_fill_qty=filled,
                    known_avg_price=avg,
                )

                if rec_qty > 0:
                    require_confirmed_fill(None, rec_qty, rec_price)
                fill_state = classify_fill_completion(
                    adapter,
                    rec_qty,
                    qty_to_order,
                    market_info=market_info,
                )
                tasks_db[task_id]['realtime_stats']['target_qty'] = float(qty_to_order)
                trail_log(task_id, build_fill_completion_log_message(rec_qty, qty_to_order, fill_state, qty_unit))
                if fill_state == 'FULL':
                    tasks_db[task_id]['status'] = 'COMPLETED'
                    tasks_db[task_id]['realtime_stats']['progress_phase'] = 'LOCAL_FULL'
                elif fill_state == 'PARTIAL':
                    tasks_db[task_id]['status'] = 'PARTIAL'
                    tasks_db[task_id]['realtime_stats']['progress_phase'] = 'LOCAL_PARTIAL'
                    tasks_db[task_id]['error'] = fi18n("ui.backend.text.local_trail_not_fully_filled")
                else:
                    tasks_db[task_id]['status'] = 'FAILED'
                    tasks_db[task_id]['realtime_stats']['progress_phase'] = 'LOCAL_FAILED'
                    tasks_db[task_id]['error'] = fi18n("ui.backend.text.local_trail_fill_report_abnormal")

                if fill_state in {'FULL', 'PARTIAL'}:
                    if market_type == 'SPOT':
                        action_str = fi18n('ui.backend.text.trail_run_021') if side == 'BUY' else fi18n('ui.backend.text.trail_run_022')
                        if side == 'BUY':
                            msg = fi18n('ui.backend.text.trail_run_023', {'p0': str(fmt_price(extreme_price)), 'p1': str(fmt_price(rec_price if rec_price > 0 else avg)), 'p2': str(action_str)})
                        else:
                            msg = fi18n('ui.backend.text.trail_run_024', {'p0': str(fmt_price(extreme_price)), 'p1': str(fmt_price(rec_price if rec_price > 0 else avg)), 'p2': str(action_str)})
                    elif side == 'BUY':
                        action_str = fi18n('ui.backend.text.trail_run_025') if action == 'OPEN' else fi18n('ui.backend.text.plan_both_grid01_build_desired_order_003')
                        msg = fi18n('ui.backend.text.trail_run_023', {'p0': str(fmt_price(extreme_price)), 'p1': str(fmt_price(rec_price if rec_price > 0 else avg)), 'p2': str(action_str)})
                    else:
                        action_str = fi18n('ui.backend.text.trail_run_026') if action == 'OPEN' else fi18n('ui.backend.text.plan_both_grid01_build_desired_order_001')
                        msg = fi18n('ui.backend.text.trail_run_024', {'p0': str(fmt_price(extreme_price)), 'p1': str(fmt_price(rec_price if rec_price > 0 else avg)), 'p2': str(action_str)})

                    tasks_db[task_id]['progress'] = fi18n("ui.backend.text.trail_local_filled_progress")
                    tasks_db[task_id]['realtime_stats']['filled_at'] = float(rec_price if rec_price > 0 else avg)
                    live_stats = tasks_db[task_id]['realtime_stats']
                    if execution_result.priced_fill is None or rec_source != 'execution_result':
                        publish_cumulative_fill(live_stats, float(rec_qty), float(rec_price))
                    tasks_db[task_id]['realtime_stats']['fill_reconcile_source'] = rec_source
                    if execution_identity:
                        tasks_db[task_id]['realtime_stats']['execution_identity'] = execution_identity
                else:
                    tasks_db[task_id]['status'] = 'FAILED'
                    tasks_db[task_id]['error'] = tasks_db[task_id].get('error') or fi18n("ui.backend.text.order_failed")
                    tasks_db[task_id]['realtime_stats']['filled_qty'] = 0.0
                    tasks_db[task_id]['realtime_stats']['filled_price'] = 0.0
                    tasks_db[task_id]['realtime_stats']['filled_at'] = 0.0
                    tasks_db[task_id]['realtime_stats']['fill_reconcile_source'] = rec_source

            except FillEvidenceError:
                raise
            except Exception as e:
                rec_qty = 0.0
                rec_price = 0.0
                rec_source = 'none'
                try:
                    rec_qty, rec_price, rec_source = await trail_reconcile_terminal_fill(
                        adapter=adapter,
                        exchange_id=exchange_id,
                        symbol=local_full_symbol,
                        side=side,
                        order_id=None,
                        since_ms=local_exec_started_ms,
                        contract_size=local_contract_size,
                    )
                except Exception:
                    pass

                fill_state = classify_fill_completion(
                    adapter,
                    rec_qty,
                    qty_to_order if 'qty_to_order' in locals() else 0.0,
                    market_info=market_info if 'market_info' in locals() else None,
                )
                trail_log(
                    task_id,
                    build_fill_completion_log_message(
                        rec_qty,
                        qty_to_order if 'qty_to_order' in locals() else 0.0,
                        fill_state,
                        qty_unit,
                    ),
                )
                if fill_state == 'FULL':
                    fallback_execution_identity = "maker" if str(execution_method or "").strip().upper() == "CHASE" else "taker"
                    tasks_db[task_id]['status'] = 'COMPLETED'
                    tasks_db[task_id]['realtime_stats']['progress_phase'] = 'LOCAL_FULL'
                    tasks_db[task_id]['progress'] = fi18n("ui.backend.text.execution_completed_progress")
                    tasks_db[task_id]['error'] = tasks_db[task_id].get('error')
                    tasks_db[task_id]['realtime_stats']['target_qty'] = float(qty_to_order if 'qty_to_order' in locals() else 0.0)
                    tasks_db[task_id]['realtime_stats']['filled_qty'] = float(rec_qty)
                    tasks_db[task_id]['realtime_stats']['filled_price'] = float(rec_price)
                    tasks_db[task_id]['realtime_stats']['filled_at'] = float(rec_price)
                    tasks_db[task_id]['realtime_stats']['fill_reconcile_source'] = rec_source
                    tasks_db[task_id]['realtime_stats']['execution_identity'] = fallback_execution_identity
                elif fill_state == 'PARTIAL':
                    fallback_execution_identity = "maker" if str(execution_method or "").strip().upper() == "CHASE" else "taker"
                    tasks_db[task_id]['status'] = 'PARTIAL'
                    tasks_db[task_id]['error'] = fi18n("ui.backend.text.execution_exception_partial")
                    tasks_db[task_id]['realtime_stats']['progress_phase'] = 'LOCAL_PARTIAL'
                    tasks_db[task_id]['progress'] = fi18n("ui.backend.text.execution_exception_partial_progress")
                    tasks_db[task_id]['realtime_stats']['target_qty'] = float(qty_to_order if 'qty_to_order' in locals() else 0.0)
                    tasks_db[task_id]['realtime_stats']['filled_qty'] = float(rec_qty)
                    tasks_db[task_id]['realtime_stats']['filled_price'] = float(rec_price)
                    tasks_db[task_id]['realtime_stats']['filled_at'] = float(rec_price)
                    tasks_db[task_id]['realtime_stats']['fill_reconcile_source'] = rec_source
                    tasks_db[task_id]['realtime_stats']['execution_identity'] = fallback_execution_identity
                else:
                    tasks_db[task_id]['status'] = 'FAILED'
                    tasks_db[task_id]['realtime_stats']['progress_phase'] = 'LOCAL_FAILED'
                    err_msg = str(e)
                    if "-4164" in err_msg or "notional" in err_msg.lower():
                        tasks_db[task_id]['error'] = fi18n("ui.backend.text.order_amount_below_exchange_min")
                    else:
                        tasks_db[task_id]['error'] = str(e)
                    tasks_db[task_id]['realtime_stats']['filled_qty'] = 0.0
                    tasks_db[task_id]['realtime_stats']['filled_price'] = 0.0
                    tasks_db[task_id]['realtime_stats']['filled_at'] = 0.0
                    tasks_db[task_id]['realtime_stats']['fill_reconcile_source'] = rec_source

    except FillEvidenceError as e:
        e.fail_task(tasks_db[task_id])
    except Exception as e:
        traceback.print_exc()
        tasks_db[task_id]['status'] = 'FAILED'
        tasks_db[task_id]['error'] = str(e)
    finally:
        if needs_feed_subscription:
            await feed.unsubscribe(
                exchange_id,
                full_symbol_input,
                task_id=task_id,
                market_type=market_type,
                account_name=account,
                price_type='LAST',
            )
        if adapter:
            await adapter.close_client()

