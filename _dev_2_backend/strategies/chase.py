# strategies/chase.py | 本地及交易所原生追逐限价
from main_app.log_text import log_message
import asyncio
from exchanges.core.fill_progress import publish_cumulative_fill, publish_fill_progress
from strategies.market_rules import get_task_market_info, prepare_exchange_market_rules as prepare_market_rules
import traceback
from decimal import Decimal, getcontext
from exchanges.fill_confirmation import FillEvidenceError
from exchanges.order_errors import immediate_order_rejection_message
import order_driver 
from market_feed import feed
from exchanges.core.symbol_input import (
    build_exchange_symbol_input,
    get_supported_market_type_text,
    normalize_market_type,
)
from exchanges.utils import get_exchange_adapter, adjust_quantity, fmt_price, adjust_price
from exchanges.quantity import adjust_coin_quantity
from methods.method_fill_target import (
    build_fill_completion_log_message,
    build_fill_target,
    build_fill_target_log_message,
    classify_fill_completion,
    extract_fill_qty_unit,
)
from main_modules.module_limit_chase_settings import get_limit_chase_policy
from strategies.builtin_activation_control import consume_skip_builtin_activation
from strategies.chase_native import gate_native_chase_config, supports_native_chase
from main_app.frontend_i18n import frontend_i18n as fi18n, frontend_i18n_keys

getcontext().prec = 40
FORCED_LIMIT_CHASE_TIMEOUT_BEHAVIOR_OPTIONS = {'CANCEL', 'TAKER'}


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



def chase_adjust_decimal(quantity_dec: Decimal, step_size_str: str) -> Decimal:
    if not step_size_str or step_size_str == "0": return quantity_dec
    try:
        step_dec = Decimal(step_size_str)
        if step_dec == 0: return quantity_dec
        if quantity_dec < step_dec: return Decimal("0")
        quantity_safe = quantity_dec + Decimal("1e-12")
        return (quantity_safe // step_dec) * step_dec
    except:
        return quantity_dec

def chase_fmt_plain_num(v) -> str:
    """Format log numbers without scientific notation."""
    try:
        d = Decimal(str(v))
        s = format(d, 'f')
        if '.' in s:
            s = s.rstrip('0').rstrip('.')
        return s if s else '0'
    except Exception:
        return str(v)


def chase_format_exchange_label(exchange_id) -> str:
    exchange_norm = str(exchange_id or '').strip().lower()
    mapping = {
        'binance': 'Binance',
        'okx': 'OKX',
        'bybit': 'Bybit',
        'gateio': 'GateIO',
        'gate': 'GateIO',
        'bitget': 'Bitget',
    }
    if exchange_norm in mapping:
        return mapping[exchange_norm]
    return exchange_norm.upper() if exchange_norm else fi18n('ui.backend.text.base_normalize_positive_number_text_002')


def chase_build_ioc_partial_error(
    *,
    order_mode,
    requested_amount,
    target_coin,
    filled_coin,
    avg_price,
    base_currency,
    quote_currency,
    price_hint=0.0,
):
    def _to_float(v, default=0.0):
        try:
            return float(v)
        except (TypeError, ValueError):
            return default

    filled = _to_float(filled_coin, 0.0)
    target_base = _to_float(target_coin, 0.0)
    requested = _to_float(requested_amount, 0.0)
    effective_price = _to_float(avg_price, 0.0)

    if str(order_mode or '').strip().upper() == 'BY_QUOTE' and requested > 0:
        filled_quote = filled * effective_price if effective_price > 0 else 0.0
        percent = (filled_quote / requested * 100.0) if requested > 0 else 0.0
        return fi18n(
            "ui.backend.text.limit_ioc_partial_quote",
            {
                "p0": chase_fmt_plain_num(filled_quote),
                "p1": chase_fmt_plain_num(requested),
                "p2": quote_currency,
                "p3": f"{percent:.2f}",
                "p4": f"{filled:.6f}",
                "p5": base_currency,
            },
        )

    target_display = target_base if target_base > 0 else requested
    percent = (filled / target_display * 100.0) if target_display > 0 else 0.0
    return fi18n(
        "ui.backend.text.limit_ioc_partial_base",
        {
            "p0": chase_fmt_plain_num(filled),
            "p1": chase_fmt_plain_num(target_display),
            "p2": base_currency,
            "p3": f"{percent:.2f}",
            "p4": f"{filled:.6f}",
        },
    )


def chase_normalize_execution_venue(raw):
    return 'EXCHANGE' if str(raw or '').strip().upper() == 'EXCHANGE' else 'LOCAL'


def chase_resolve_limit_chase_policy(kwargs):
    timeout, timeout_behavior = get_limit_chase_policy()

    forced_timeout_seconds = kwargs.get('_force_limit_chase_timeout_seconds')
    if forced_timeout_seconds is not None:
        try:
            timeout = max(int(float(forced_timeout_seconds)), 0)
        except Exception:
            pass

    forced_timeout_behavior = str(
        kwargs.get('_force_limit_chase_timeout_behavior') or ''
    ).strip().upper()
    if forced_timeout_behavior in FORCED_LIMIT_CHASE_TIMEOUT_BEHAVIOR_OPTIONS:
        timeout_behavior = forced_timeout_behavior

    return timeout, timeout_behavior




def chase_to_cn_error(err_msg, time_in_force=""):
    raw = str(err_msg or "")
    return immediate_order_rejection_message(raw, time_in_force) or raw


def chase_should_print_traceback(err_msg, time_in_force=""):
    raw = str(err_msg or "")
    if frontend_i18n_keys(raw) & {
        "ui.backend.text.account_guard_one_way_open_001",
        "ui.backend.text.account_guard_one_way_open_002",
    }:
        return False
    return chase_to_cn_error(raw, time_in_force) == raw


def chase_extract_feed_intent(kwargs):
    return (
        kwargs.get('feedMode')
        or kwargs.get('feed_mode')
        or kwargs.get('marketFeedMode')
        or kwargs.get('market_feed_mode')
    )


async def run(task_id: str, tasks_db: dict, cancel_event: asyncio.Event, **kwargs):
    import time # Ensure the import is available.
    from exchanges.utils import dlog # Ensure dlog is imported.
    start_run_ts = time.time() # Record the start time.
    adapter = None
    watchdog_task = None
    client = None
    
    # Build a display log ID that activates utils._fmt_tid formatting.
    # Use the same CHASE-xxxxxx identity in strategy and driver logs.
    log_id = f"CHASE-{task_id}"

    exchange_id = kwargs.get('exchange')
    base_currency = kwargs.get('symbol', '').strip().upper()
    quote_currency = str(kwargs.get('quote_currency') or kwargs.get('quoteCurrency') or '').strip().upper()
    full_symbol_input = build_exchange_symbol_input(
        exchange_id,
        base_currency,
        quote_currency,
        hyperliquid_dex_type=kwargs.get('hyperliquid_dex_type') or kwargs.get('hyperliquidDexType'),
        market_type=kwargs.get('marketType') or kwargs.get('market_type'),
    )
    qty_unit = extract_fill_qty_unit(base_currency or full_symbol_input)
    
    account = kwargs.get('account')
    amount_param = float(kwargs.get('amount', 0)) 
    order_mode = kwargs.get('orderMode', 'BY_BASE') 
    
    execution_mode = kwargs.get('executionMode', 'LIMIT_CHASE') 
    execution_venue = chase_normalize_execution_venue(kwargs.get('executionVenue', 'LOCAL'))
    timeout, timeout_behavior = chase_resolve_limit_chase_policy(kwargs)
    chase_interval = float(kwargs.get('chaseInterval', 1.0))
    
    market_type = normalize_market_type(kwargs.get('marketType') or kwargs.get('market_type'))
    side = kwargs.get('side') 
    action = kwargs.get('action')

    trigger_price = float(kwargs.get('triggerPrice', 0.0))
    trigger_condition = kwargs.get('triggerCondition', '').strip()

    # Maximum chase distance
    chase_stop_type = str(kwargs.get('chaseStopType', 'NONE') or 'NONE').strip().upper()
    if chase_stop_type not in ['DISTANCE', 'RATIO', 'NONE']:
        chase_stop_type = 'NONE'

    chase_stop_raw = kwargs.get('chaseStopValue', 0.0)
    chase_stop_value = 0.0
    try:
        if chase_stop_raw is not None and str(chase_stop_raw).strip() != '':
            chase_stop_value = float(chase_stop_raw)
    except Exception:
        chase_stop_value = 0.0

    okx_native_chase_object = str(kwargs.get('okxNativeChaseObject', '') or '').strip().upper()
    if okx_native_chase_object not in ['BBO_PRICE', 'BBO_DISTANCE']:
        okx_native_chase_object = 'BBO_PRICE'
    okx_native_chase_type = str(kwargs.get('okxNativeChaseType', 'DISTANCE') or 'DISTANCE').strip().upper()
    if okx_native_chase_type not in ['DISTANCE', 'RATIO']:
        okx_native_chase_type = 'DISTANCE'
    okx_native_chase_value = 0.0
    try:
        raw_okx_native_chase_val = kwargs.get('okxNativeChaseValue', 0.0)
        if raw_okx_native_chase_val is not None and str(raw_okx_native_chase_val).strip() != '':
            okx_native_chase_value = float(raw_okx_native_chase_val)
    except Exception:
        okx_native_chase_value = 0.0
    if okx_native_chase_value < 0:
        okx_native_chase_value = 0.0

    # Blank, invalid or nonpositive values mean no tolerance limit.
    if chase_stop_value <= 0:
        chase_stop_type = 'NONE'
        chase_stop_value = 0.0

    if not market_type:
        tasks_db[task_id]['status'] = 'FAILED'
        tasks_db[task_id]['error'] = fi18n(
            "ui.backend.text.market_type_invalid_supported",
            {"p0": get_supported_market_type_text()},
        )
        return

    if market_type == 'SPOT' and execution_venue != 'LOCAL':
        dlog(log_id, log_message('strategies_chase.run_16', f"{execution_venue}"))
        execution_venue = 'LOCAL'
    
    is_market_mode = execution_mode == 'MARKET'
    # LIMIT_CHASE uses maximum chase distance; MARKET uses slippage tolerance.
    use_chase_stop = (not is_market_mode) and chase_stop_type != 'NONE' and chase_stop_value > 0
    use_market_slippage = is_market_mode and chase_stop_type != 'NONE' and chase_stop_value > 0
    use_native_chase = (
        execution_venue == 'EXCHANGE'
        and supports_native_chase(exchange_id)
        and market_type == 'FUTURES'
        and str(execution_mode or '').strip().upper() == 'LIMIT_CHASE'
    )
    use_gate_native_chase = use_native_chase and str(exchange_id).strip().lower() in {'gateio', 'gate'}
    use_local_chase_driver = (not is_market_mode) and not use_native_chase
    # Timeout and repricing intervals apply to local LIMIT_CHASE, including execution without native support.
    local_chase_timeout = timeout if use_local_chase_driver else 0
    distance_exceeded_reason = None  # Track the reason for exceeding a limit.
    feed_intent = chase_extract_feed_intent(kwargs)
    activation_feed_subscribed = False
    
    # Initialize realtime_stats before plans read them.
    tasks_db[task_id]['realtime_stats'] = {
        'filled_qty': 0.0,
        'filled_price': 0.0,
        'current_price': 0.0,
        'order_start_price': 0.0,
        'target_qty': 0.0,
        'limit_price': 0.0,
        'native_order_status': '',
        'progress_phase': 'INIT',
        'theo_filled': 0.0, # Expose progress-bar state.
        'theo_remain': amount_param
    }
    
    async def stop_distance_watchdog():
        if watchdog_task is not None:
            watchdog_task.cancel()
            try:
                await watchdog_task
            except asyncio.CancelledError:
                pass

    # Distance-monitoring coroutine
    async def chase_distance_watchdog(base_price, stop_type, stop_value):
        """Monitor price deviation and set cancel_event when tolerance is exceeded."""
        nonlocal distance_exceeded_reason
        while not cancel_event.is_set():
            try:
                current = 0.0
                try:
                    current = await adapter.get_mark_price(full_symbol)
                except Exception:
                    current = 0.0
                if current <= 0:
                    try:
                        current = await adapter.get_rest_price(full_symbol, market_type=market_type)
                    except Exception:
                        current = 0.0
                if current <= 0:
                    await asyncio.sleep(0.5)
                    continue
                
                exceeded = False
                reason = ""
                
                if stop_type == 'DISTANCE':
                    distance = abs(current - base_price)
                    if distance > stop_value:
                        exceeded = True
                        reason = fi18n(
                            "ui.backend.text.chase_distance_exceeded",
                            {"p0": f"{distance:.2f}", "p1": stop_value},
                        )
                elif stop_type == 'RATIO':
                    ratio = abs(current - base_price) / base_price * 100
                    if ratio > stop_value:
                        exceeded = True
                        reason = fi18n(
                            "ui.backend.text.chase_ratio_exceeded",
                            {"p0": f"{ratio:.2f}", "p1": stop_value},
                        )
                
                if exceeded:
                    distance_exceeded_reason = reason
                    dlog(log_id, log_message('strategies_chase.chase_distance_watchdog_01', f"{reason}"))
                    cancel_event.set()
                    return
                    
            except Exception as e:
                pass  # Keep monitoring after transient errors.
            await asyncio.sleep(0.5)

    stop_dist_str = ""
    if use_chase_stop:
        unit = "USD" if chase_stop_type == 'DISTANCE' else "%"
        stop_dist_str = fi18n('ui.backend.text.chase_run_002', {'p0': str(chase_stop_value), 'p1': str(unit)})
    dlog(
        log_id,
        log_message('strategies_chase.run_15', f"{order_mode}", f"{amount_param}", f"{execution_venue}", f"{stop_dist_str}"),
    )
    dlog(
        log_id,
        log_message('strategies_chase.run_14', f"{execution_venue}", f"{exchange_id}", f"{execution_mode}", f"{use_native_chase}"),
    )
    if execution_venue == 'EXCHANGE' and not use_native_chase:
        dlog(log_id, log_message('strategies_chase.run_13'))
    if use_native_chase:
        dlog(log_id, log_message('strategies_chase.run_12', f"{exchange_id}"))
    
    try:
        has_trigger = trigger_price > 0 and trigger_condition
        if has_trigger:
            tasks_db[task_id]['status'] = 'WAITING'
            dlog(log_id, log_message('strategies_chase.run_11', f"{trigger_condition}", f"{trigger_price}"))
            await feed.subscribe(
                exchange_id,
                full_symbol_input,
                task_id=task_id,
                market_type=market_type,
                intent=feed_intent,
                price_type="LAST",
                account_name=account,
            )
            activation_feed_subscribed = True

            try:
                while not cancel_event.is_set():
                    if consume_skip_builtin_activation(tasks_db[task_id]):
                        tasks_db[task_id]['status'] = 'RUNNING'
                        tasks_db[task_id]['realtime_stats']['progress_phase'] = 'SKIP_ACTIVATION'
                        break
                    current_price = await feed.get_price(
                        exchange_id,
                        full_symbol_input,
                        task_id=task_id,
                        mode=feed_intent,
                        market_type=market_type,
                        account_name=account,
                        price_type="LAST",
                    )
                    tasks_db[task_id]['realtime_stats']['current_price'] = current_price
                    if current_price <= 0:
                        await asyncio.sleep(1)
                        continue

                    price_ok = False
                    if trigger_condition == '>=':
                        price_ok = current_price >= trigger_price
                    else: 
                        price_ok = current_price <= trigger_price
                    
                    if price_ok:
                        dlog(log_id, log_message('strategies_chase.run_10', f"{fmt_price(current_price)}"))
                        break
                    await asyncio.sleep(0.5)
            finally:
                if activation_feed_subscribed:
                    await feed.unsubscribe(
                        exchange_id,
                        full_symbol_input,
                        task_id=task_id,
                        market_type=market_type,
                        price_type="LAST",
                        account_name=account,
                    )
                    activation_feed_subscribed = False

        if cancel_event.is_set(): return

        tasks_db[task_id]['status'] = 'RUNNING'
        tasks_db[task_id]['realtime_stats']['progress_phase'] = 'RUNNING'

        adapter = await get_exchange_adapter(exchange_id, account, market_type=market_type)
        client = await adapter.init_client() 

        market_info = await get_task_market_info(adapter, full_symbol_input)
        full_symbol = market_info['symbol']
        step_size = market_info['step_size']
        tick_size = market_info['tick_size']

        qty_to_driver = 0.0 
        target_coin_qty = 0.0
        current_pos = 0.0

        is_close_action = market_type == 'FUTURES' and str(action or '').strip().upper() == 'CLOSE'

        if is_close_action:
            long_amt, short_amt = await adapter.fetch_position(full_symbol, position_side=side)
            current_pos = long_amt if side == 'SELL' else short_amt 
            if current_pos == 0:
                tasks_db[task_id]['status'] = 'FAILED'
                tasks_db[task_id]['realtime_stats']['progress_phase'] = 'FAILED_CLOSE'
                tasks_db[task_id]['error'] = fi18n("ui.backend.text.close_failed_position_empty")
                tasks_db[task_id]['realtime_stats'].update({
                    'filled_qty': 0.0,
                    'filled_price': 0.0,
                    'real_filled': 0.0
                })
                return

        current_price = await adapter.get_mark_price(full_symbol)
        if current_price <= 0: 
            current_price = await adapter.get_rest_price(full_symbol, market_type=market_type)
        
        if current_price <= 0:
            raise Exception(fi18n("ui.backend.text.valid_price_unavailable"))
        tasks_db[task_id]['realtime_stats']['current_price'] = current_price
        if float(tasks_db[task_id]['realtime_stats'].get('order_start_price') or 0.0) <= 0:
            tasks_db[task_id]['realtime_stats']['order_start_price'] = current_price
        
        # Record the reference price and start distance monitoring.
        base_price = current_price
        if use_chase_stop and not use_native_chase:
            watchdog_task = asyncio.create_task(
                chase_distance_watchdog(base_price, chase_stop_type, chase_stop_value)
            )
            dlog(log_id, log_message('strategies_chase.run_09', f"{fmt_price(base_price)}"))

        # Execute market orders with slippage tolerance as IOC limit orders.
        driver_limit_price = 0.0
        driver_tif = ''
        market_slippage_ref_price = 0.0
        if use_market_slippage:
            ref_price = float(current_price or 0.0)
            ref_source = "REST"
            ref_price_type = "LAST"
            if ref_price <= 0:
                raise Exception(fi18n("ui.backend.text.valid_price_unavailable"))

            market_slippage_ref_price = ref_price
            dlog(
                log_id,
                log_message('strategies_chase.run_08', f"{fmt_price(ref_price)}", f"{ref_source}", f"{ref_price_type}", f"{side}"),
            )

            if chase_stop_type == 'DISTANCE':
                if side == 'BUY':
                    driver_limit_price = ref_price + chase_stop_value
                else:
                    driver_limit_price = ref_price - chase_stop_value
            elif chase_stop_type == 'RATIO':
                ratio = chase_stop_value / 100.0
                if side == 'BUY':
                    driver_limit_price = ref_price * (1.0 + ratio)
                else:
                    driver_limit_price = ref_price * (1.0 - ratio)

            if driver_limit_price <= 0:
                raise Exception(fi18n("ui.backend.text.slippage_ioc_price_invalid"))
            driver_tif = 'IOC'
            dlog(
                log_id,
                log_message('strategies_chase.run_07', f"{fmt_price(driver_limit_price)}", f"{chase_stop_type}", f"{chase_stop_value}"),
            )

        native_quote_market_buy = (
            market_type == 'SPOT'
            and is_market_mode
            and not use_market_slippage
            and side == 'BUY'
            and order_mode == 'BY_QUOTE'
            and str(exchange_id or '').strip().lower() in {'binance', 'okx', 'bybit', 'gateio', 'bitget'}
        )
        use_fill_target = (market_type == 'SPOT') or (not use_native_chase)
        quote_qty_basis_price = current_price
        if use_market_slippage and driver_limit_price > 0:
            quote_qty_basis_price = max(
                float(current_price or 0.0),
                float(market_slippage_ref_price or 0.0),
                float(driver_limit_price or 0.0),
            )
            dlog(
                log_id,
                log_message('strategies_chase.run_06', f"{fmt_price(quote_qty_basis_price)}"),
            )

        if order_mode == 'BY_QUOTE':
            target_coin_qty = amount_param / quote_qty_basis_price
        else:
            target_coin_qty = amount_param
        requested_coin_qty = target_coin_qty
        completion_target_coin_qty = target_coin_qty
        submit_target_coin_qty = target_coin_qty

        if use_fill_target:
            target_build = build_fill_target(
                adapter,
                completion_target_coin_qty,
                exchange_id=exchange_id,
                market_type=market_type,
                action=action,
                market_info=market_info,
                reference_price=quote_qty_basis_price,
            )
            step_aligned_target_coin = float(target_build.get('step_aligned_coin_qty') or 0.0)
            completion_target_coin_qty = float(target_build.get('target_coin_qty') or 0.0)
            if step_aligned_target_coin <= 0:
                raise Exception(fi18n("ui.backend.text.order_amount_below_min_unit", {"p0": step_size}))
            if completion_target_coin_qty <= 0:
                if not target_build.get('min_size_ok', True):
                    raise Exception(fi18n("ui.backend.text.order_qty_below_exchange_min"))
                if not target_build.get('min_notional_ok', True):
                    raise Exception(fi18n("ui.backend.text.order_amount_below_exchange_min"))
                raise Exception(fi18n("ui.backend.text.order_amount_below_min_unit", {"p0": step_size}))
        else:
            completion_target_coin_qty = float(adjust_coin_quantity(adapter, completion_target_coin_qty, market_info))
            if completion_target_coin_qty <= 0:
                raise Exception(fi18n("ui.backend.text.order_amount_below_min_unit", {"p0": step_size}))

        submit_target_coin_qty = completion_target_coin_qty
        if is_close_action:
            submit_target_coin_qty = min(submit_target_coin_qty, current_pos)
            if submit_target_coin_qty < completion_target_coin_qty:
                dlog(
                    log_id,
                    log_message('strategies_chase.run_05', f"{completion_target_coin_qty}", f"{submit_target_coin_qty}"),
                )

        qty_to_driver = float(adjust_coin_quantity(adapter, submit_target_coin_qty, market_info))
        if qty_to_driver <= 0 and not native_quote_market_buy:
            raise Exception(fi18n("ui.backend.text.order_amount_below_min_unit", {"p0": step_size}))
        submit_target_coin_qty = qty_to_driver if qty_to_driver > 0 else submit_target_coin_qty
        tasks_db[task_id]['realtime_stats']['target_qty'] = completion_target_coin_qty
        if use_market_slippage and driver_limit_price > 0:
            tasks_db[task_id]['realtime_stats']['limit_price'] = driver_limit_price

        dlog(
            log_id,
            log_message(
                'strategies_chase.run_04',
                f"{submit_target_coin_qty}",
                f"{requested_coin_qty}",
                f"{chase_fmt_plain_num(step_size)}",
            ),
        )
        dlog(log_id, build_fill_target_log_message(completion_target_coin_qty, qty_unit))

        filled_raw = 0.0
        avg_price = 0.0
        native_status = ''
        native_filled_source = ''
        native_price_source = ''

        execution_identity = "taker" if is_market_mode else "maker"
        market_status = ""
        def chase_fill_update(filled_coin, priced_coin, priced_value):
            publish_fill_progress(tasks_db[task_id]['realtime_stats'], filled_coin, priced_coin, priced_value)

        def market_order_update(snapshot):
            nonlocal market_status
            market_status = snapshot['status']
            stats = tasks_db[task_id]['realtime_stats']
            stats['order_id'] = snapshot['order_id']
            stats['active_order_id'] = snapshot['order_id']
            publish_cumulative_fill(stats, snapshot['filled_qty'], snapshot['avg_price'])
            stats['execution_identity'] = snapshot['execution_identity']

        if use_native_chase:
            if not hasattr(adapter, 'execute_native_chase_order'):
                raise Exception(fi18n("ui.backend.text.native_chase_not_implemented"))

            native_chase_type = 'distance'
            native_chase_value = 0.0
            if okx_native_chase_object == 'BBO_DISTANCE' and okx_native_chase_value > 0:
                native_chase_type = 'ratio' if okx_native_chase_type == 'RATIO' else 'distance'
                native_chase_value = okx_native_chase_value
            native_config = {
                'native_chase_type': native_chase_type,
                'native_chase_value': native_chase_value,
                'chase_stop_type': chase_stop_type,
                'chase_stop_value': chase_stop_value,
            }
            if use_gate_native_chase:
                native_config = gate_native_chase_config(kwargs)
            dlog(
                log_id,
                log_message('strategies_chase.run_03', f"{native_config}"),
            )

            def _native_status_cb(status_norm, status_data):
                if isinstance(status_data, dict):
                    stats = tasks_db[task_id]['realtime_stats']
                    confirmed_fill = (
                        str(status_data.get('filled_source') or '').startswith('real_')
                        and status_data['filled_qty'] >= stats['filled_qty']
                    )
                    if confirmed_fill:
                        quantity = status_data['filled_qty']
                        average = (
                            float(status_data.get('avg_price') or 0.0)
                            if str(status_data.get('price_source') or '').startswith('real_')
                            else 0.0
                        )
                        if average > 0:
                            chase_fill_update(quantity, quantity, quantity * average)
                        else:
                            priced_qty = float(status_data.get('priced_fill_qty') or 0.0)
                            if priced_qty > 0 and priced_qty >= stats.get('priced_fill_qty', 0.0):
                                chase_fill_update(quantity, priced_qty, status_data['priced_fill_value'])
                            else:
                                chase_fill_update(
                                    quantity,
                                    stats.get('priced_fill_qty', 0.0),
                                    stats.get('priced_fill_value', 0.0),
                                )
                    if status_data.get('total_qty', 0) > 0:
                        stats['target_qty'] = status_data['total_qty']
                    if status_data.get('order_id'):
                        stats['order_id'] = str(status_data['order_id'])
                    if status_data.get('limit_price') is not None:
                        stats['limit_price'] = status_data['limit_price']
                child_order_id = status_data.get('child_order_id') if isinstance(status_data, dict) else None
                if child_order_id:
                    tasks_db[task_id]['realtime_stats']['child_order_id'] = str(child_order_id)
                    tasks_db[task_id]['realtime_stats']['active_order_id'] = str(child_order_id)
                normalized = str(status_norm or '').strip().upper()
                if normalized in ['', 'UNKNOWN']:
                    tasks_db[task_id]['realtime_stats']['progress_phase'] = 'NATIVE_OPEN'
                else:
                    tasks_db[task_id]['realtime_stats']['progress_phase'] = 'NATIVE_STATUS'
                    tasks_db[task_id]['realtime_stats']['native_order_status'] = normalized

            native_result = await adapter.execute_native_chase_order(
                symbol=full_symbol,
                side=side,
                qty=qty_to_driver,
                action=action,
                **native_config,
                timeout=local_chase_timeout,
                reference_price=current_price,
                cancel_event=cancel_event,
                task_id=log_id,
                status_cb=_native_status_cb,
            )
            native_order_id = native_result.get('order_id')
            native_active_id = native_result.get('child_order_id') or native_order_id
            if native_order_id:
                tasks_db[task_id]['realtime_stats']['order_id'] = str(native_order_id)
            if native_active_id:
                tasks_db[task_id]['realtime_stats']['active_order_id'] = str(native_active_id)
            native_status = str(native_result.get('status') or '').strip().upper()
            filled_raw = float(native_result.get('filled_qty') or 0.0)
            avg_price = float(native_result.get('avg_price') or 0.0)
            native_filled_source = str(native_result.get('filled_source') or '').strip()
            native_price_source = str(native_result.get('price_source') or '').strip()
        else:
            execute_order_kwargs = {
                'exchange': exchange_id,
                'client': client,
                'symbol': full_symbol,
                'side': side,
                'action': action,
                'amount': qty_to_driver,
                'mode': execution_mode,
                'market_type': market_type,
                'step_size': step_size,
                'tick_size': tick_size,
                'task_id': log_id,
                'cancel_event': cancel_event,
                'limit_price': driver_limit_price,
                'time_in_force': driver_tif,
                'feed_task_id': task_id,
                'feed_intent': feed_intent,
                'account_name': account,
                'reference_symbol': full_symbol_input,
                'quote_amount': amount_param if is_market_mode and order_mode == 'BY_QUOTE' and not use_market_slippage else 0.0,
                'reference_price': current_price,
                'order_update': market_order_update if is_market_mode else None,
                'fill_update': chase_fill_update if not is_market_mode else None,
            }
            if not is_market_mode:
                execute_order_kwargs['timeout'] = local_chase_timeout
                execute_order_kwargs['timeout_behavior'] = timeout_behavior
                execute_order_kwargs['chase_interval'] = chase_interval
            execution_result = await order_driver.execute_order(**execute_order_kwargs)
            filled_raw, avg_price = execution_result
        
        # Stop the monitoring coroutine.
        await stop_distance_watchdog()
        
        if filled_raw is None: filled_raw = 0.0
        if avg_price is None: avg_price = 0.0
        real_filled_coins = float(filled_raw)

        stats = tasks_db[task_id]['realtime_stats']
        if use_native_chase and native_filled_source.startswith('real_') and native_price_source.startswith('real_') and avg_price > 0:
            chase_fill_update(real_filled_coins, real_filled_coins, real_filled_coins * avg_price)
        elif is_market_mode:
            publish_cumulative_fill(stats, real_filled_coins, avg_price)
        else:
            chase_fill_update(real_filled_coins, stats.get('priced_fill_qty', 0.0), stats.get('priced_fill_value', 0.0))
        stats['real_filled'] = real_filled_coins
        if real_filled_coins > 0 and execution_identity:
            tasks_db[task_id]['realtime_stats']['execution_identity'] = execution_identity
        if use_native_chase:
            tasks_db[task_id]['realtime_stats']['filled_source'] = native_filled_source
            tasks_db[task_id]['realtime_stats']['price_source'] = native_price_source

        if use_native_chase and real_filled_coins > 0:
            has_real_qty = native_filled_source.startswith('real_')
            has_real_price = avg_price > 0 and native_price_source.startswith('real_')
            if not has_real_qty:
                dlog(
                    log_id,
                    log_message(
                        'strategies_chase.run_02',
                        f"{real_filled_coins}",
                        f"{avg_price}",
                        f"{native_filled_source or '-'}",
                        f"{native_price_source or '-'}",
                    ),
                )
                tasks_db[task_id]['status'] = 'FAILED'
                tasks_db[task_id]['realtime_stats']['progress_phase'] = 'FAILED_REAL_FILL_DATA'
                tasks_db[task_id]['error'] = fi18n("ui.backend.text.order_failed")
                return
            if not has_real_price:
                dlog(
                    log_id,
                    log_message('strategies_chase.run_01', f"{real_filled_coins}", f"{avg_price}", f"{native_price_source or '-'}"),
                )

        # Closing-chase final states
        # 1. Zero fills: FAILED.
        # 2. Fully filled: COMPLETED.
        # 3. Nonzero partial fills: PARTIAL.
        if is_close_action:
            if use_fill_target:
                close_fill_state = classify_fill_completion(
                    adapter,
                    real_filled_coins,
                    completion_target_coin_qty,
                    market_info=market_info,
                )
            else:
                if native_status in {'FILLED', 'COMPLETED', 'CLOSED', 'CANCELLED', 'CANCELED', 'EXPIRED', 'FAILED'}:
                    close_fill_state = classify_fill_completion(
                        adapter, real_filled_coins, completion_target_coin_qty,
                        market_info=market_info,
                    )
                else:
                    close_fill_state = 'PARTIAL' if real_filled_coins > 0 else 'NONE'
            if close_fill_state == 'NONE':
                dlog(
                    log_id,
                    build_fill_completion_log_message(
                        real_filled_coins,
                        completion_target_coin_qty,
                        close_fill_state,
                        qty_unit,
                        terminal_status='FAILED',
                    ),
                )
                tasks_db[task_id]['status'] = 'FAILED'
                tasks_db[task_id]['realtime_stats']['progress_phase'] = 'FAILED_CLOSE'
                tasks_db[task_id]['error'] = fi18n(
                    "ui.backend.text.close_failed_not_filled",
                    {"p0": chase_fmt_plain_num(completion_target_coin_qty)},
                )
                if use_market_slippage and market_status == 'CANCELLED' and not cancel_event.is_set():
                    tasks_db[task_id]['error'] = fi18n("ui.backend.text.ioc_not_filled_auto_cancelled")
            elif close_fill_state == 'FULL':
                dlog(log_id, build_fill_completion_log_message(real_filled_coins, completion_target_coin_qty, close_fill_state, qty_unit))
                tasks_db[task_id]['status'] = 'COMPLETED'
                tasks_db[task_id]['realtime_stats']['progress_phase'] = 'FULL'
                if (
                    local_chase_timeout > 0
                    and (time.time() - start_run_ts) >= (local_chase_timeout - 3)
                    and timeout_behavior == 'TAKER'
                ):
                    tasks_db[task_id]['error'] = fi18n("ui.backend.text.completed_timeout_taker")
            else:
                dlog(log_id, build_fill_completion_log_message(real_filled_coins, completion_target_coin_qty, close_fill_state, qty_unit))
                tasks_db[task_id]['status'] = 'PARTIAL'
                tasks_db[task_id]['realtime_stats']['progress_phase'] = 'PARTIAL_CLOSE'
                tasks_db[task_id]['error'] = fi18n(
                    "ui.backend.text.close_partial_filled",
                    {
                        "p0": chase_fmt_plain_num(real_filled_coins),
                        "p1": chase_fmt_plain_num(completion_target_coin_qty),
                    },
                )
            return
        
        if use_fill_target:
            fill_state = classify_fill_completion(
                adapter,
                real_filled_coins,
                completion_target_coin_qty,
                market_info=market_info,
            )
        else:
            if native_status in {'FILLED', 'COMPLETED', 'CLOSED', 'CANCELLED', 'CANCELED', 'EXPIRED', 'FAILED'}:
                fill_state = classify_fill_completion(
                    adapter,
                    real_filled_coins,
                    completion_target_coin_qty,
                    market_info=market_info,
                )
            else:
                fill_state = 'PARTIAL' if real_filled_coins > 0 else 'NONE'
        
        # 1. Complete the task once the target purchase has filled.
        if fill_state == 'FULL':
            dlog(log_id, build_fill_completion_log_message(real_filled_coins, completion_target_coin_qty, fill_state, qty_unit))
            tasks_db[task_id]['status'] = 'COMPLETED'
            tasks_db[task_id]['realtime_stats']['progress_phase'] = 'FULL'
            if (
                local_chase_timeout > 0
                and (time.time() - start_run_ts) >= (local_chase_timeout - 3)
                and timeout_behavior == 'TAKER'
            ):
                tasks_db[task_id]['error'] = fi18n("ui.backend.text.completed_timeout_taker")

        # 2. Otherwise handle cancellation before the target is reached.
        elif cancel_event.is_set():
            # Distinguish distance-limit termination from manual cancellation.
            if distance_exceeded_reason:
                if real_filled_coins > 0:
                    # Incomplete fills after a distance-limit breach produce PARTIAL.
                    tasks_db[task_id]['status'] = 'PARTIAL'
                    tasks_db[task_id]['realtime_stats']['progress_phase'] = 'PARTIAL'
                    tasks_db[task_id]['error'] = fi18n(
                        "ui.backend.text.chase_stop_partial_filled",
                        {
                            "p0": distance_exceeded_reason,
                            "p1": chase_fmt_plain_num(real_filled_coins),
                            "p2": chase_fmt_plain_num(completion_target_coin_qty),
                        },
                    )
                else:
                    # Zero fills after a distance-limit breach produce FAILED.
                    tasks_db[task_id]['status'] = 'FAILED'
                    tasks_db[task_id]['error'] = distance_exceeded_reason
            else:
                # Manual cancellation produces PARTIAL for nonzero incomplete fills, otherwise CANCELLED.
                if real_filled_coins > 0:
                    tasks_db[task_id]['status'] = 'PARTIAL'
                    tasks_db[task_id]['realtime_stats']['progress_phase'] = 'PARTIAL'
                    tasks_db[task_id]['error'] = fi18n(
                        "ui.backend.text.manual_stop_partial_amount",
                        {
                            "p0": chase_fmt_plain_num(real_filled_coins),
                            "p1": chase_fmt_plain_num(completion_target_coin_qty),
                        },
                    )
                else:
                    tasks_db[task_id]['status'] = 'CANCELLED'
                    tasks_db[task_id]['error'] = fi18n(
                        "ui.backend.text.manual_stop_amount",
                        {
                            "p0": chase_fmt_plain_num(real_filled_coins),
                            "p1": chase_fmt_plain_num(completion_target_coin_qty),
                        },
                    )
        
        # 3. Zero fills produce FAILED.
        elif fill_state == 'NONE':
            dlog(
                log_id,
                build_fill_completion_log_message(
                    real_filled_coins,
                    completion_target_coin_qty,
                    fill_state,
                    qty_unit,
                    terminal_status='FAILED' if not cancel_event.is_set() else 'CANCELLED',
                ),
            )
            tasks_db[task_id]['status'] = 'FAILED'
            if use_market_slippage:
                tasks_db[task_id]['error'] = (
                    fi18n("ui.backend.text.ioc_not_filled_auto_cancelled")
                    if market_status == 'CANCELLED'
                    else fi18n("ui.backend.text.limit_market_unfilled", {"p0": chase_fmt_plain_num(completion_target_coin_qty)})
                )
            elif timeout_behavior == 'CANCEL':
                tasks_db[task_id]['error'] = fi18n("ui.backend.text.execution_failed_not_filled_insufficient_or_timeout")
            else:
                tasks_db[task_id]['error'] = fi18n("ui.backend.text.execution_failed_not_filled_market_fallback")
                
        # 4. Nonzero incomplete fills produce PARTIAL.
        else:
            dlog(log_id, build_fill_completion_log_message(real_filled_coins, completion_target_coin_qty, fill_state, qty_unit))
            tasks_db[task_id]['status'] = 'PARTIAL'
            tasks_db[task_id]['realtime_stats']['progress_phase'] = 'PARTIAL'
            if use_market_slippage:
                tasks_db[task_id]['error'] = chase_build_ioc_partial_error(
                    order_mode=order_mode,
                    requested_amount=amount_param,
                    target_coin=completion_target_coin_qty,
                    filled_coin=real_filled_coins,
                    avg_price=avg_price,
                    base_currency=base_currency,
                    quote_currency=quote_currency,
                    price_hint=driver_limit_price,
                )
            else:
                reason = (
                    fi18n("ui.backend.text.cancel_remaining")
                    if timeout_behavior == 'CANCEL'
                    else fi18n("ui.backend.text.taker_fallback")
                )
                tasks_db[task_id]['error'] = fi18n(
                    "ui.backend.text.partial_filled_with_reason",
                    {
                        "p0": chase_fmt_plain_num(real_filled_coins),
                        "p1": chase_fmt_plain_num(completion_target_coin_qty),
                        "p2": reason,
                    },
                )

    except FillEvidenceError as e:
        e.fail_task(tasks_db[task_id])
    except Exception as e:
        err_msg = str(e)
        time_in_force = 'IOC' if use_market_slippage else ''
        if chase_should_print_traceback(err_msg, time_in_force):
            traceback.print_exc()
            
        tasks_db[task_id]['status'] = 'FAILED'

        if "-2027" in err_msg or "leverage" in err_msg.lower():
            tasks_db[task_id]['error'] = fi18n("ui.backend.text.order_failed_leverage_position_limit")
        else:
            tasks_db[task_id]['error'] = chase_to_cn_error(err_msg, time_in_force)
            
    finally:
        await stop_distance_watchdog()
        if activation_feed_subscribed:
            await feed.unsubscribe(
                exchange_id,
                full_symbol_input,
                task_id=task_id,
                market_type=market_type,
                price_type="LAST",
                account_name=account,
            )
        if adapter: await adapter.close_client()

