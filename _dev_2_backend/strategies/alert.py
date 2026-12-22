# strategies/alert.py | V3.5 - Restricted eval
from main_app.log_text import log_message
import asyncio
import json
import re
import time
from strategies.alert_modules.window_extrema import AlertWindowExtrema
from strategies.alert_modules.average_price import AlertAveragePrice, settle_average_window, validate_average_condition
from strategies.alert_modules.trigger_count import alert_terminal_status, alert_trigger_limit, alert_trigger_limit_reached
from strategies.alert_modules.relative_strength_runtime import run_relative_strength
from strategies.alert_modules.process_state import run_process_state
from strategies.alert_modules.position_quantity import run_position_quantity
from strategies.alert_modules.price_volatility import price_volatility_amplitude, validate_price_volatility_unit
from strategies.alert_modules.threshold import alert_threshold_matches
from strategies.alert_modules.webhook import run_webhook
from strategies.alert_modules.web_push import record_alert_notification_event
from datetime import datetime
from exchanges.core.symbol_input import build_exchange_symbol_input
from market_feed import feed
from exchanges.utils import get_exchange_adapter
from methods.method_rsi import calculate_kline_rsi, merge_rsi_klines
from dateutil import parser as dateutil_parser
from main_app.frontend_i18n import frontend_i18n as fi18n, frontend_i18n_key
from strategies.builtin_activation_control import consume_skip_builtin_activation
from strategies.alert_volume_utils import (
    extract_alert_volume_from_kline,
    normalize_alert_volume_unit,
    select_alert_closed_kline,
)
from strategies.alert_modules.composite_formula import (
    alert_collect_composite_ref_ids,
    alert_evaluate_composite_arithmetic,
    alert_evaluate_composite_logic,
    alert_extract_child_logic_value,
    alert_extract_child_numeric_value,
    alert_get_child_short_id,
    alert_is_terminal_status,
    alert_parse_composite_formula_tokens,
    alert_validate_composite_sources,
)
from strategies.alert_modules.constants import (
    ALERT_COMPOSITE_CALC_DELAY_DEFAULT_MS,
    ALERT_COMPOSITE_DELAY_MODES,
    ALERT_FETCH_DELAY_DEFAULTS_SECONDS,
    ALERT_QUERY_DELAY_RELEVANT_MODES,
)
from strategies.alert_modules.market_config import (
    alert_extract_symbols,
    alert_requires_price_subscription,
    alert_resolve_market_type,
    alert_resolve_price_type,
)
from strategies.alert_modules.lifetime import set_alert_expiry_deadline, alert_time_limit_delay
from strategies.alert_modules.runtime_helpers import (
    alert_await_cancelable,
    alert_cleanup_with_timeout,
    alert_is_fatal_calc_error,
    alert_log,
    alert_merge_klines,
    alert_normalize_calc_delay_ms,
    alert_normalize_fetch_delay_seconds,
    alert_normalize_query_delay_ms,
    alert_parse_bool,
    alert_wait_cancelable,
)
from strategies.alert_modules.scheduling import (
    alert_get_scheduled_timezone,
    alert_normalize_scheduled_time_mode,
    alert_parse_scheduled_int,
    alert_resolve_next_scheduled_timestamp,
)


def can_skip_builtin_activation(task: dict, tasks_db: dict) -> tuple[bool, str]:
    if str(task.get("status") or "").strip().upper() != "WAITING":
        return False, fi18n("ui.backend.text.builtin_activation_not_waiting")
    params = task.get("params", {}) or {}
    alert_mode = str(params.get("alertMode") or params.get("alert_mode") or "").strip().upper()
    if alert_mode != "TIMER":
        return False, fi18n("ui.backend.text.builtin_activation_none_available")
    try:
        has_delay = float(params.get("delayHours") or params.get("delay_hours") or 0) > 0
    except (TypeError, ValueError):
        has_delay = False
    return (
        (True, fi18n("ui.backend.text.builtin_activation_skip_delay_available"))
        if has_delay
        else (False, fi18n("ui.backend.text.builtin_activation_none_available"))
    )


async def run(task_id: str, tasks_db: dict, cancel_event: asyncio.Event, **kwargs):
    alert_mode = str(kwargs.get('alertMode', 'SINGLE') or 'SINGLE').strip().upper()
    if alert_mode == 'WEBHOOK':
        return await run_webhook(task_id, tasks_db, cancel_event, **kwargs)
    if alert_mode == 'RELATIVE_STRENGTH':
        return await run_relative_strength(task_id, tasks_db, cancel_event, **kwargs)
    if alert_mode == 'PROCESS_STATE':
        return await run_process_state(task_id, tasks_db, cancel_event, **kwargs)
    if alert_mode == 'POSITION_QUANTITY':
        return await run_position_quantity(task_id, tasks_db, cancel_event, **kwargs)
    average = AlertAveragePrice(kwargs['averageWindowSeconds'], kwargs['averageEvaluationMode']) if alert_mode == 'AVERAGE' else None
    symbol_raw = kwargs.get('symbol', '') 
    trigger_condition = kwargs.get('triggerCondition', '>=')
    if average is not None:
        validate_average_condition(average, trigger_condition)
    trigger_price_raw = kwargs.get('triggerPrice', 0)
    trigger_price = float(trigger_price_raw) if trigger_price_raw is not None else 0.0
    trigger_freq = float(kwargs.get('triggerFreq', 15)) 
    query_delay_ms = alert_normalize_query_delay_ms(
        kwargs.get('queryDelayMs') or kwargs.get('query_delay_ms') or 1000
    )
    price_query_delay_sec = max(query_delay_ms / 1000.0, 0.001)
    fetch_delay_seconds = alert_normalize_fetch_delay_seconds(
        kwargs.get('fetchDelaySeconds') or kwargs.get('fetch_delay_seconds'),
        ALERT_FETCH_DELAY_DEFAULTS_SECONDS.get(alert_mode, 60.0),
    )
    calc_delay_ms = alert_normalize_calc_delay_ms(
        kwargs.get('calcDelayMs') or kwargs.get('calc_delay_ms') or ALERT_COMPOSITE_CALC_DELAY_DEFAULT_MS
    )
    composite_calc_delay_sec = max(calc_delay_ms / 1000.0, 0.001)
    is_once = kwargs.get('isOnce', False)
    expiry_str = kwargs.get('expiry', 'FOREVER')
    exchange_id = kwargs.get('exchange', 'binance')
    raw_market_type = str(kwargs.get('marketType') or kwargs.get('market_type') or '').strip().upper()
    market_type = alert_resolve_market_type(alert_mode, raw_market_type)
    price_type = alert_resolve_price_type(
        exchange_id,
        market_type,
        alert_mode,
        kwargs.get('priceType') or kwargs.get('price_type') or 'LAST',
    )
    quote_currency = str(kwargs.get('quote_currency') or kwargs.get('quoteCurrency') or '').strip().upper()
    if not quote_currency and alert_mode not in {'TIMER', 'SCHEDULED_TIME', 'COMPOSITE_ARITHMETIC', 'COMPOSITE_LOGIC'}:
        raise ValueError(fi18n("ui.backend.text.alert_symbol_info_missing_quote_currency"))
    hyperliquid_dex_type = kwargs.get('hyperliquid_dex_type') or kwargs.get('hyperliquidDexType')
    hyperliquid_dex_map_raw = kwargs.get('hyperliquid_dex_map') or kwargs.get('hyperliquidDexMap')
    hyperliquid_dex_map = {}
    if isinstance(hyperliquid_dex_map_raw, dict):
        hyperliquid_dex_map = {
            str(k or '').strip().upper(): str(v or '').strip().lower()
            for k, v in hyperliquid_dex_map_raw.items()
            if str(k or '').strip() and str(v or '').strip()
        }
    elif hyperliquid_dex_map_raw:
        try:
            parsed_dex_map = json.loads(str(hyperliquid_dex_map_raw))
            if isinstance(parsed_dex_map, dict):
                hyperliquid_dex_map = {
                    str(k or '').strip().upper(): str(v or '').strip().lower()
                    for k, v in parsed_dex_map.items()
                    if str(k or '').strip() and str(v or '').strip()
                }
        except Exception:
            hyperliquid_dex_map = {}
    enable_audio = kwargs.get('enableAudio', True)
    enable_notify = kwargs.get('enableNotify', True)
    rsi_timeframe = kwargs.get('rsiTimeframe') or kwargs.get('rsi_timeframe') or '15m'
    volume_timeframe = kwargs.get('volumeTimeframe') or kwargs.get('volume_timeframe') or '15m'
    volume_unit = normalize_alert_volume_unit(
        exchange_id,
        market_type,
        kwargs.get('volumeUnit') or kwargs.get('volume_unit'),
    )
    timer_interval = float(kwargs.get('timerInterval', 0))
    try:
        timer_delay_hours = float(
            kwargs.get('delayHours')
            if kwargs.get('delayHours') is not None
            else kwargs.get('delay_hours', 0)
        )
    except (TypeError, ValueError):
        timer_delay_hours = 0.0
    timer_delay_hours = max(0.0, timer_delay_hours) if alert_mode == 'TIMER' else 0.0
    timer_initial_trigger = (
        alert_mode == 'TIMER'
        and alert_parse_bool(
            kwargs.get('timerInitialTrigger')
            if kwargs.get('timerInitialTrigger') is not None
            else kwargs.get('timer_initial_trigger'),
            False,
        )
    )
    volatility_direction = kwargs.get('volatilityDirection', 'DOWN') 
    volatility_window = float(kwargs.get('volatilityTimeWindow', 60))
    volatility_unit = 'PERCENT'
    if alert_mode == 'VOLATILITY_SINGLE':
        volatility_unit = kwargs.get('priceVolatilityUnit')
        validate_price_volatility_unit(volatility_unit)
    volatility_threshold = trigger_price if volatility_unit == 'USD' else trigger_price * 100
    volatility_suffix = ' USD' if volatility_unit == 'USD' else '%'
    account = kwargs.get('account')
    scheduled_time_iso = kwargs.get('scheduledTimeISO', '')  # Specific-time ISO string
    scheduled_time_mode = alert_normalize_scheduled_time_mode(
        kwargs.get('scheduledTimeMode') or kwargs.get('scheduled_time_mode') or 'ONCE'
    )
    scheduled_month = None
    scheduled_day = None
    scheduled_hour = None
    scheduled_minute = None
    scheduled_timezone_name = str(
        kwargs.get('scheduledTimeZone') or kwargs.get('scheduled_time_zone') or ''
    ).strip()
    scheduled_timezone = None
    composite_formula_tokens_raw = (
        kwargs.get('compositeFormulaTokens')
        or kwargs.get('composite_formula_tokens')
        or '[]'
    )
    composite_formula_tokens = []
    composite_ref_ids = []

    # Parse the supplied ISO timezone into a timestamp.
    scheduled_timestamp = None
    if alert_mode == 'SCHEDULED_TIME':
        if scheduled_time_mode == 'ONCE':
            is_once = True

        alert_log(
            task_id,
            log_message(
                'strategies_alert.run_19',
                f"{scheduled_time_mode}",
                f"{scheduled_time_iso}",
                f"{kwargs.get('scheduledMonth') or kwargs.get('scheduled_month')}",
                f"{kwargs.get('scheduledDay') or kwargs.get('scheduled_day')}",
                f"{kwargs.get('scheduledHour') or kwargs.get('scheduled_hour')}",
                f"{kwargs.get('scheduledMinute') or kwargs.get('scheduled_minute')}",
                f"{scheduled_timezone_name}",
            ),
        )
        if scheduled_time_mode == 'ONCE' and scheduled_time_iso:
            try:
                # Parse ISO strings with timezone offsets such as +08:00.
                scheduled_dt = dateutil_parser.parse(scheduled_time_iso)
                
                # Convert to a UTC timestamp.
                scheduled_timestamp = scheduled_dt.timestamp()
                
                # ----------------------------------------------------
                # Log detailed ISO-to-local time conversion.
                # ----------------------------------------------------
                # Convert the timestamp to server-local time.
                local_dt = datetime.fromtimestamp(scheduled_timestamp)
                tz_name = getattr(time, 'tzname', ['unknown'])[0]
                
                alert_log(task_id, log_message('strategies_alert.run_18'))
                alert_log(task_id, log_message('strategies_alert.run_17', f"{scheduled_time_iso}"))
                alert_log(task_id, log_message('strategies_alert.run_16', f"{local_dt}", f"{tz_name}"))
                alert_log(task_id, log_message('strategies_alert.run_15', f"{scheduled_timestamp}"))
                # ----------------------------------------------------

            except Exception as e:
                alert_log(task_id, log_message('strategies_alert.run_14', f"{e}"))
                tasks_db[task_id]['status'] = 'FAILED'
                tasks_db[task_id]['error'] = fi18n("ui.backend.text.alert_scheduled_time_parse_failed", {"p0": str(e)})
                return 
        elif scheduled_time_mode in {
            'DAILY_TIME',
            'HOURLY_MINUTE',
            'MONTHLY_DAY_TIME',
            'YEARLY_DATE_TIME',
        }:
            try:
                scheduled_timezone = alert_get_scheduled_timezone(scheduled_timezone_name)
                if scheduled_time_mode == 'YEARLY_DATE_TIME':
                    scheduled_month = alert_parse_scheduled_int(
                        kwargs.get('scheduledMonth') or kwargs.get('scheduled_month'),
                        1,
                        12,
                    )
                    if scheduled_month is None:
                        raise ValueError('invalid scheduled month')
                if scheduled_time_mode in {'MONTHLY_DAY_TIME', 'YEARLY_DATE_TIME'}:
                    scheduled_day = alert_parse_scheduled_int(
                        kwargs.get('scheduledDay') or kwargs.get('scheduled_day'),
                        1,
                        31,
                    )
                    if scheduled_day is None:
                        raise ValueError('invalid scheduled day')
                if scheduled_time_mode in {'DAILY_TIME', 'MONTHLY_DAY_TIME', 'YEARLY_DATE_TIME'}:
                    scheduled_hour = alert_parse_scheduled_int(
                        kwargs.get('scheduledHour') or kwargs.get('scheduled_hour'),
                        0,
                        23,
                    )
                    if scheduled_hour is None:
                        raise ValueError('invalid scheduled hour')
                scheduled_minute = alert_parse_scheduled_int(
                    kwargs.get('scheduledMinute') or kwargs.get('scheduled_minute'),
                    0,
                    59,
                )
                if scheduled_minute is None:
                    raise ValueError('invalid scheduled minute')
                scheduled_timestamp = alert_resolve_next_scheduled_timestamp(
                    scheduled_time_mode,
                    scheduled_hour,
                    scheduled_minute,
                    scheduled_timezone,
                    time.time(),
                    month=scheduled_month,
                    day=scheduled_day,
                )
                if scheduled_timestamp is None:
                    raise ValueError('no valid scheduled timestamp')
                alert_log(
                    task_id,
                    log_message(
                        'strategies_alert.run_13',
                        f"{scheduled_time_mode}",
                        f"{scheduled_month}",
                        f"{scheduled_day}",
                        f"{scheduled_timezone.zone}",
                        f"{scheduled_timestamp}",
                    ),
                )
            except Exception as e:
                alert_log(task_id, log_message('strategies_alert.run_12', f"{e}"))
                tasks_db[task_id]['status'] = 'FAILED'
                tasks_db[task_id]['error'] = fi18n("ui.backend.text.scheduled_time_not_set")
                return

    if alert_mode in {'COMPOSITE_ARITHMETIC', 'COMPOSITE_LOGIC'}:
        composite_formula_tokens = alert_parse_composite_formula_tokens(
            composite_formula_tokens_raw,
            alert_mode,
        )
        composite_ref_ids = alert_collect_composite_ref_ids(composite_formula_tokens)
        alert_validate_composite_sources(task_id, tasks_db, alert_mode, composite_ref_ids)
        if alert_mode == 'COMPOSITE_LOGIC':
            is_once = True
            trigger_condition = '>='
            trigger_price = 1.0

    tasks_db[task_id]['notifications'] = {'audio': enable_audio, 'notify': enable_notify}
    trigger_limit = alert_trigger_limit(kwargs, force_once=is_once)
    tasks_db[task_id]["_alert_trigger_limit"] = trigger_limit
    tasks_db[task_id]['trigger_signal'] = False 

    start_ts = time.time()
    if average is not None:
        average.start(start_ts)
    alert_timer_delay_until_ts = (
        start_ts + timer_delay_hours * 3600.0
        if alert_mode == 'TIMER' and timer_delay_hours > 0
        else None
    )
    expiry_end_ts = set_alert_expiry_deadline(
        tasks_db[task_id], expiry_str,
        alert_timer_delay_until_ts if alert_timer_delay_until_ts is not None else start_ts,
    )

    async def wait_for_alert_step(delay):
        deadline = average.end_ts if average is not None else expiry_end_ts
        if alert_timer_delay_until_ts is not None and expiry_str != 'CUSTOM':
            deadline = None
        return await alert_wait_cancelable(cancel_event, alert_time_limit_delay(delay, time.time(), deadline))

    base_symbols = []
    if alert_mode not in ['TIMER', 'SCHEDULED_TIME']:
        base_symbols = alert_extract_symbols(symbol_raw, alert_mode, symbol_raw)
    
    ws_symbols = []
    for s in base_symbols:
        dex_override = hyperliquid_dex_map.get(str(s or '').strip().upper()) or hyperliquid_dex_type
        ws_symbol = build_exchange_symbol_input(
            exchange_id,
            s,
            quote_currency,
            hyperliquid_dex_type=dex_override,
            market_type=market_type,
        )
        if ws_symbol:
            ws_symbols.append(ws_symbol)
    
    subscribed_symbols = []
    if alert_requires_price_subscription(alert_mode):
        for s in ws_symbols:
            cancelled, _ = await alert_await_cancelable(
                cancel_event,
                feed.subscribe(
                    exchange_id,
                    s,
                    market_type=market_type,
                    task_id=task_id,
                    price_type=price_type,
                ),
            )
            if cancelled:
                return
            subscribed_symbols.append(s)
    
    adapter = None
    if alert_mode in {'RSI', 'VOLUME', 'VOLUME_VOLATILITY_SINGLE'}:
        try:
            cancelled, adapter_instance = await alert_await_cancelable(
                cancel_event,
                get_exchange_adapter(exchange_id, account, market_type=market_type),
            )
            if cancelled:
                return
            adapter = adapter_instance

            cancelled, _ = await alert_await_cancelable(
                cancel_event,
                adapter.init_client(),
            )
            if cancelled:
                return
        except Exception as e:
            tasks_db[task_id]['status'] = 'FAILED'
            tasks_db[task_id]['error'] = fi18n("ui.backend.text.adapter_init_failed", {"p0": str(e)})
            return

    if alert_timer_delay_until_ts is not None:
        now_for_delay = time.time()
        tasks_db[task_id]['status'] = 'WAITING'
        tasks_db[task_id]['progress'] = fi18n(
            "ui.backend.text.waiting_delay_condition",
            {"p0": fi18n("ui.backend.text.condition_waiting")},
        )
        tasks_db[task_id]['realtime_stats'] = {
            'timer_delay_remaining': max(0.0, alert_timer_delay_until_ts - now_for_delay),
            'timer_remaining': timer_interval,
            'trigger_count': 0,
            'sample_ts': now_for_delay,
        }
    else:
        tasks_db[task_id]['progress'] = fi18n("ui.backend.text.monitoring")
    if alert_mode == 'SCHEDULED_TIME':
        alert_log(task_id, log_message(
            'strategies_alert.run_11',
            f"{scheduled_time_mode}",
            f"{scheduled_time_iso or scheduled_timestamp}",
        ))
    elif alert_mode in {'COMPOSITE_ARITHMETIC', 'COMPOSITE_LOGIC'}:
        alert_log(task_id, log_message('strategies_alert.run_10', f"{alert_mode}", f"{symbol_raw}", f"{calc_delay_ms}"))
    elif alert_mode == 'TIMER':
        delay_text = fi18n('ui.backend.text.alert_run_011', {'p0': format(timer_delay_hours, f'g')}) if timer_delay_hours > 0 else ""
        alert_log(task_id, log_message('strategies_alert.run_09', f"{timer_interval:g}", f"{delay_text}"))
    else:
        delay_text = ""
        if alert_mode in ALERT_QUERY_DELAY_RELEVANT_MODES:
            delay_text = fi18n('ui.backend.text.alert_run_013', {'p0': str(query_delay_ms)})
        elif alert_mode in ALERT_FETCH_DELAY_DEFAULTS_SECONDS:
            delay_text = fi18n('ui.backend.text.alert_run_014', {'p0': format(fetch_delay_seconds, f'g')})
        alert_log(
            task_id,
            log_message(
                'strategies_alert.run_08',
                f"{symbol_raw}",
                f"{quote_currency}",
                f"{alert_mode}",
                f"{price_type}",
                f"{delay_text}",
                f"{trigger_condition}",
                f"{trigger_price}",
            ),
        )

    last_val = None
    last_trigger_time = 0
    timer_round_start = time.time()
    trigger_count = 0
    timer_initial_trigger_pending = timer_initial_trigger
    pause_start_ts = None
    pause_start_ts = None
    local_klines = []
    
    # Sliding-window history of timestamp and price
    price_history = AlertWindowExtrema()
    composite_arithmetic_last_values = {}
    composite_logic_states = {}
    
    # Track previous extrema to detect and log changes.
    last_max_val, last_min_val = 0, float('inf')

    def alert_mark_trigger(current_val: float) -> None:
        nonlocal trigger_count, last_trigger_time

        trigger_count += 1
        alert_log(task_id, log_message('strategies_alert.alert_mark_trigger_01', f"{trigger_count}", f"{current_val:.8f}"))
        last_trigger_time = time.time()
        timestamp = datetime.now().strftime('%H:%M:%S')

        tasks_db[task_id]['trigger_signal'] = True
        if alert_mode == 'SCHEDULED_TIME':
            tasks_db[task_id]['error'] = fi18n("ui.backend.text.scheduled_time_triggered", {"p0": timestamp})
        elif alert_mode == 'COMPOSITE_LOGIC':
            tasks_db[task_id]['error'] = fi18n("ui.backend.text.logic_formula_triggered", {"p0": timestamp})
        else:
            tasks_db[task_id]['error'] = fi18n(
                "ui.backend.text.alert_value_triggered",
                {"p0": timestamp, "p1": f"{current_val:.8f}"},
            )

        stats = tasks_db[task_id].setdefault('realtime_stats', {})
        stats['trigger_count'] = trigger_count
        stats['last_trigger_ts'] = last_trigger_time
        record_alert_notification_event(task_id, enable_notify, trigger_count)
    
    try:
        while not cancel_event.is_set():
            now_ts = time.time()
            if (alert_timer_delay_until_ts is None or expiry_str == 'CUSTOM') and expiry_end_ts is not None and now_ts > expiry_end_ts:
                tasks_db[task_id]['status'] = alert_terminal_status(trigger_limit, trigger_count)
                tasks_db[task_id]['error'] = fi18n("ui.backend.text.alert_expired")
                break
            if average is not None and average.finished(now_ts) and tasks_db[task_id]['status'] == 'PAUSED':
                settle_average_window(tasks_db[task_id], trigger_limit, trigger_count)
                break
            if tasks_db[task_id]['status'] == 'PAUSED':
                if pause_start_ts is None: pause_start_ts = time.time() 
                tasks_db[task_id]['progress'] = fi18n("ui.backend.text.paused")
                if await wait_for_alert_step(1.0):
                    return
                continue
            else:
                if pause_start_ts is not None:
                    pause_duration = time.time() - pause_start_ts
                    if pause_duration > 0 and alert_timer_delay_until_ts is not None:
                        alert_timer_delay_until_ts += pause_duration
                        expiry_end_ts = set_alert_expiry_deadline(tasks_db[task_id], expiry_str, alert_timer_delay_until_ts)
                    if pause_duration > 0 and last_trigger_time > 0:
                        last_trigger_time += pause_duration
                        alert_log(task_id, log_message('strategies_alert.run_07', f"{pause_duration:.1f}"))
                    if pause_duration > 0 and alert_mode == 'TIMER':
                        timer_round_start += pause_duration
                    pause_start_ts = None

            if alert_timer_delay_until_ts is not None:
                now_ts = time.time()
                if consume_skip_builtin_activation(tasks_db[task_id]):
                    alert_timer_delay_until_ts = None
                    start_ts = now_ts
                    expiry_end_ts = set_alert_expiry_deadline(tasks_db[task_id], expiry_str, start_ts)
                    timer_round_start = now_ts
                    tasks_db[task_id]['status'] = 'RUNNING'
                    tasks_db[task_id]['progress'] = fi18n("ui.backend.text.skip_builtin_activation_started")
                    tasks_db[task_id]['realtime_stats'] = {
                        'timer_delay_remaining': 0,
                        'timer_remaining': timer_interval,
                        'trigger_count': trigger_count,
                        'sample_ts': now_ts,
                    }
                    alert_log(task_id, log_message('strategies_alert.run_06'))
                else:
                    remaining_delay = alert_timer_delay_until_ts - now_ts
                    if remaining_delay > 0:
                        tasks_db[task_id]['status'] = 'WAITING'
                        tasks_db[task_id]['progress'] = fi18n(
                            "ui.backend.text.waiting_delay_condition",
                            {"p0": fi18n("ui.backend.text.condition_waiting")},
                        )
                        tasks_db[task_id]['realtime_stats'] = {
                            'timer_delay_remaining': remaining_delay,
                            'timer_remaining': timer_interval,
                            'trigger_count': trigger_count,
                            'sample_ts': now_ts,
                        }
                        if await wait_for_alert_step(min(1.0, max(0.1, remaining_delay))):
                            return
                        continue

                    alert_timer_delay_until_ts = None
                    start_ts = time.time()
                    expiry_end_ts = set_alert_expiry_deadline(tasks_db[task_id], expiry_str, start_ts)
                    timer_round_start = start_ts
                    tasks_db[task_id]['status'] = 'RUNNING'
                    tasks_db[task_id]['progress'] = fi18n("ui.backend.text.monitoring")
                    tasks_db[task_id]['realtime_stats'] = {
                        'timer_delay_remaining': 0,
                        'timer_remaining': timer_interval,
                        'trigger_count': trigger_count,
                        'sample_ts': start_ts,
                    }
                    alert_log(task_id, log_message('strategies_alert.run_05'))

            if alert_mode == 'TIMER' and timer_initial_trigger_pending:
                timer_initial_trigger_pending = False
                now_ts = time.time()
                tasks_db[task_id]['status'] = 'RUNNING'
                tasks_db[task_id]['progress'] = fi18n("ui.backend.text.monitoring")
                tasks_db[task_id]['realtime_stats'] = {
                    'timer_delay_remaining': 0,
                    'timer_remaining': timer_interval,
                    'trigger_count': trigger_count,
                    'sample_ts': now_ts,
                }
                alert_mark_trigger(0.0)
                timer_round_start = last_trigger_time
                tasks_db[task_id]['realtime_stats']['timer_remaining'] = timer_interval
                tasks_db[task_id]['realtime_stats']['sample_ts'] = last_trigger_time
                if alert_trigger_limit_reached(trigger_limit, trigger_count):
                    tasks_db[task_id]['status'] = 'COMPLETED'
                    break
                continue

            now_ts = time.time()

            current_val = 0.0
            
            try:
                if alert_mode == 'TIMER':
                    elapsed = now_ts - timer_round_start
                    remaining = max(0, timer_interval - elapsed)
                    current_val = remaining 
                    tasks_db[task_id]['realtime_stats'] = { 
                        'timer_remaining': remaining,
                        'trigger_count': trigger_count,
                        'sample_ts': now_ts,
                    }
                    if remaining <= 0: triggered = True
                    else:
                        triggered = False
                        if await wait_for_alert_step(min(1.0, remaining)):
                            return
                        continue

                elif alert_mode == 'SCHEDULED_TIME':
                    # Specific-time mode
                    if scheduled_timestamp is None:
                        tasks_db[task_id]['status'] = 'FAILED'
                        tasks_db[task_id]['error'] = fi18n("ui.backend.text.scheduled_time_not_set")
                        break
                    
                    remaining = scheduled_timestamp - now_ts
                    current_val = remaining
                    
                    # Update live statistics.
                    tasks_db[task_id]['realtime_stats'] = {
                        'scheduled_remaining': remaining,
                        'scheduled_time_iso': scheduled_time_iso,
                        'scheduled_time_mode': scheduled_time_mode,
                        'scheduled_month': scheduled_month,
                        'scheduled_day': scheduled_day,
                        'scheduled_hour': scheduled_hour,
                        'scheduled_minute': scheduled_minute,
                        'scheduled_time_zone': scheduled_timezone.zone if scheduled_timezone else scheduled_timezone_name,
                        'trigger_count': trigger_count,
                        'sample_ts': now_ts,
                    }
                    
                    if remaining <= 0:
                        triggered = True
                    else:
                        # Adjust sleep duration to remaining time, checking cancellation between short waits.
                        sleep_target = 0.5
                        if remaining > 60:
                            sleep_target = 30.0
                        elif remaining > 10:
                            sleep_target = 5.0
                        
                        # Check cancellation every 0.5 seconds while waiting.
                        slept = 0.0
                        while slept < sleep_target:
                            if cancel_event.is_set(): break
                            step = 0.5
                            if sleep_target - slept < step: step = sleep_target - slept
                            if await wait_for_alert_step(step):
                                break
                            slept += step
                            
                        if cancel_event.is_set(): break
                        
                        # Log the final 30-second countdown every three seconds.
                        if remaining <= 30:
                             # Use int(remaining) to avoid duplicate logs for the same second.
                             current_int_sec = int(remaining)
                             # Log only whole seconds divisible by three: 30, 27, ..., 3, 0.
                             if current_int_sec % 3 == 0:
                                 # Remember the last logged second in task state for debouncing.
                                 last_log_sec = tasks_db[task_id].get('_last_log_sec', -1)
                                 if current_int_sec != last_log_sec:
                                     tasks_db[task_id]['_last_log_sec'] = current_int_sec
                                     alert_log(task_id, log_message('strategies_alert.run_04', f"{current_int_sec}"))

                        continue

                elif alert_mode == 'COMPOSITE_ARITHMETIC':
                    child_value_map = {}
                    ready = True
                    for ref_id in composite_ref_ids:
                        child_task = tasks_db.get(ref_id)
                        if not isinstance(child_task, dict) or child_task.get('_deleted'):
                            fail_reason = fi18n('ui.backend.text.alert_run_020', {'p0': str(alert_get_child_short_id(ref_id))})
                            alert_log(task_id, fail_reason)
                            tasks_db[task_id]['status'] = 'FAILED'
                            tasks_db[task_id]['error'] = fail_reason
                            ready = False
                            break

                        child_status = str(child_task.get('status') or '').strip().upper()
                        if alert_is_terminal_status(child_status):
                            fail_reason = (
                                fi18n('ui.backend.text.alert_run_021', {'p0': str(alert_get_child_short_id(ref_id)), 'p1': str(child_status)})
                            )
                            alert_log(task_id, fail_reason)
                            tasks_db[task_id]['status'] = 'FAILED'
                            tasks_db[task_id]['error'] = fail_reason
                            ready = False
                            break

                        if child_status == 'PAUSED':
                            cached_value = composite_arithmetic_last_values.get(ref_id)
                            if cached_value is None:
                                cached_value = alert_extract_child_numeric_value(child_task)
                                if cached_value is not None:
                                    composite_arithmetic_last_values[ref_id] = cached_value
                            if cached_value is None:
                                ready = False
                                break
                            child_value_map[ref_id] = cached_value
                            continue

                        child_value = alert_extract_child_numeric_value(child_task)
                        if child_value is None:
                            ready = False
                            break

                        composite_arithmetic_last_values[ref_id] = child_value
                        child_value_map[ref_id] = child_value

                    if tasks_db[task_id].get('status') == 'FAILED':
                        break
                    if not ready:
                        if await wait_for_alert_step(composite_calc_delay_sec):
                            return
                        continue

                    current_val = alert_evaluate_composite_arithmetic(composite_formula_tokens, child_value_map)

                elif alert_mode == 'COMPOSITE_LOGIC':
                    child_value_map = {}
                    ready = True

                    for ref_id in composite_ref_ids:
                        state = composite_logic_states.get(ref_id)
                        child_task = tasks_db.get(ref_id)

                        if state and state.get('frozen'):
                            child_value_map[ref_id] = state['value']
                            continue

                        if not isinstance(child_task, dict):
                            if state and state.get('value') is not None:
                                child_value_map[ref_id] = 1 if state.get('value') else 0
                                continue
                            ready = False
                            break

                        child_value = alert_extract_child_logic_value(child_task)
                        child_status = str(child_task.get('status') or '').strip().upper()

                        if alert_is_terminal_status(child_status):
                            composite_logic_states[ref_id] = {'value': child_value, 'frozen': True}
                            child_value_map[ref_id] = child_value
                            continue

                        if child_status == 'PAUSED':
                            if state and state.get('value') is not None:
                                child_value_map[ref_id] = 1 if state.get('value') else 0
                            else:
                                composite_logic_states[ref_id] = {'value': child_value, 'frozen': False}
                                child_value_map[ref_id] = child_value
                            continue

                        composite_logic_states[ref_id] = {'value': child_value, 'frozen': False}
                        child_value_map[ref_id] = child_value

                    if not ready:
                        if await wait_for_alert_step(composite_calc_delay_sec):
                            return
                        continue

                    current_val = float(
                        alert_evaluate_composite_logic(
                            composite_formula_tokens,
                            child_value_map,
                        )
                    )

                elif alert_mode == 'FUNDING':
                    target_symbol = ws_symbols[0] 
                    cancelled, raw_rate = await alert_await_cancelable(
                        cancel_event,
                        feed.get_funding_rate(
                            exchange_id,
                            target_symbol,
                            refresh_interval_seconds=fetch_delay_seconds,
                        ),
                    )
                    if cancelled:
                        return
                    if raw_rate is None:
                        if await wait_for_alert_step(fetch_delay_seconds):
                            return
                        continue
                    current_val = raw_rate

                elif alert_mode == 'VOLATILITY_FORMULA':
                    # Fetch all symbol prices before evaluating the formula.
                    data_map = {}
                    ready = True
                    for idx, s in enumerate(ws_symbols):
                        try:
                            cancelled, val = await alert_await_cancelable(
                                cancel_event,
                                feed.get_price_by_type(
                                    exchange_id,
                                    s,
                                    price_type=price_type,
                                    task_id=task_id,
                                    market_type=market_type,
                                ),
                            )
                            if cancelled:
                                return
                            if val <= 0:
                                ready = False
                                break
                            
                            base = base_symbols[idx]
                            data_map[base] = val
                        except:
                            ready = False
                            break

                    if not ready:
                        if await wait_for_alert_step(average.delay(time.time(), price_query_delay_sec) if average is not None else price_query_delay_sec):
                            return
                        continue

                    # Evaluate the formula.
                    eval_str = symbol_raw
                    for base, v in data_map.items():
                        eval_str = eval_str.replace(f"[{base}]", str(v))
                    eval_str = eval_str.replace('^', '**')
                    
                    if not re.match(r'^[0-9\.\[\]\+\-\*\/\(\)\sEe]+$', eval_str): 
                        raise ValueError("Invalid char")
                    current_val = float(eval(eval_str, {"__builtins__": None}, {}))
                
                elif alert_mode == 'RSI':
                    target_symbol = ws_symbols[0]
                    fetch_limit = 200 if len(local_klines) == 0 else 5
                    cancelled, new_data = await alert_await_cancelable(
                        cancel_event,
                        adapter.get_klines(target_symbol, rsi_timeframe, fetch_limit),
                    )
                    if cancelled:
                        return
                    if new_data: local_klines = merge_rsi_klines(local_klines, new_data)
                    current_val = calculate_kline_rsi(local_klines)
                    if current_val is None:
                        tasks_db[task_id]['progress'] = fi18n("ui.backend.text.kline_data_insufficient")
                        if await wait_for_alert_step(fetch_delay_seconds):
                            return
                        continue

                elif alert_mode in {'VOLUME', 'VOLUME_VOLATILITY_SINGLE'}:
                    target_symbol = ws_symbols[0]
                    fetch_limit = 5 if len(local_klines) == 0 else 2
                    cancelled, new_data = await alert_await_cancelable(
                        cancel_event,
                        adapter.get_klines(target_symbol, volume_timeframe, fetch_limit),
                    )
                    if cancelled:
                        return
                    if new_data:
                        local_klines = alert_merge_klines(local_klines, new_data, 50)
                    if not local_klines:
                        tasks_db[task_id]['progress'] = fi18n("ui.backend.text.kline_data_insufficient")
                        if await wait_for_alert_step(fetch_delay_seconds):
                            return
                        continue
                    closed_kline = select_alert_closed_kline(
                        local_klines,
                        volume_timeframe,
                        now_ms=now_ts * 1000.0,
                    )
                    if not isinstance(closed_kline, (list, tuple)) or len(closed_kline) < 6:
                        tasks_db[task_id]['progress'] = fi18n("ui.backend.text.closed_kline_data_unavailable")
                        if await wait_for_alert_step(fetch_delay_seconds):
                            return
                        continue
                    extracted_volume, normalized_volume_unit = extract_alert_volume_from_kline(
                        exchange_id,
                        market_type,
                        closed_kline,
                        volume_unit,
                    )
                    if extracted_volume is None:
                        tasks_db[task_id]['progress'] = fi18n("ui.backend.text.kline_volume_data_insufficient")
                        if await wait_for_alert_step(fetch_delay_seconds):
                            return
                        continue
                    current_val = extracted_volume
                    volume_unit = normalized_volume_unit

                elif average is not None and average.finished(now_ts):
                    current_val = average.value
                else:
                    price_map = {}
                    ready = True
                    for idx, s in enumerate(ws_symbols):
                        cancelled, p = await alert_await_cancelable(
                            cancel_event,
                            feed.get_price_by_type(
                                exchange_id,
                                s,
                                price_type=price_type,
                                task_id=task_id,
                                market_type=market_type,
                            ),
                        )
                        if cancelled:
                            return
                        if p <= 0: ready = False; break
                        base = base_symbols[idx]
                        price_map[base] = p
                    
                    if not ready:
                        if await wait_for_alert_step(average.delay(time.time(), price_query_delay_sec) if average is not None else price_query_delay_sec):
                            return
                        continue

                    if alert_mode in {'SINGLE', 'AVERAGE', 'VOLATILITY_SINGLE'}:
                        current_val = price_map[base_symbols[0]]
                    else:
                        eval_str = symbol_raw
                        for base, p in price_map.items():
                            eval_str = eval_str.replace(f"[{base}]", str(p))
                        eval_str = eval_str.replace('^', '**')
                        
                        # Restricted eval
                        if not re.match(r'^[0-9\.\[\]\+\-\*\/\(\)\sEe]+$', eval_str): 
                            raise ValueError("Invalid char")
                        current_val = float(eval(eval_str, {"__builtins__": None}, {}))
                        
            except Exception as e:
                tasks_db[task_id]['error'] = fi18n("ui.backend.text.calculation_failed", {"p0": str(e)})
                if alert_is_fatal_calc_error(e):
                    tasks_db[task_id]['status'] = alert_terminal_status(trigger_limit, trigger_count)
                    alert_log(task_id, log_message('strategies_alert.run_03', f"{e}"))
                    break
                if await wait_for_alert_step(3.0):
                    return
                continue

            if frontend_i18n_key(tasks_db[task_id].get('error')) == "ui.backend.text.calculation_failed":
                tasks_db[task_id]['error'] = ""
            
            average_ready = True
            if average is not None:
                now_ts = time.time()
                if not average.finished(now_ts):
                    current_val = average.sample(now_ts, current_val)
                else:
                    current_val = average.value
                average_ready = average.should_evaluate(now_ts)

            # Calculate live volatility even before a trigger.
            current_volatility = 0.0
            is_drop = False
            if 'VOLATILITY' in alert_mode and current_val > 0:
                # 1. Enqueue the sample.
                price_history.append(now_ts, current_val, volatility_window)
                
                # 3. Find extrema and their timestamps.
                if len(price_history) > 1:
                    # Find max/min values and the first occurrence of each.
                    max_val, max_ts, min_val, min_ts = price_history.extrema()
                    
                    # The earlier extremum is the starting value and denominator.
                    is_drop = max_ts < min_ts  # True means high-then-low, or falling; False means low-then-high, or rising.
                    base_price = max_val if is_drop else min_val
                    
                    amplitude = price_volatility_amplitude(max_val, min_val, base_price, volatility_unit)
                    
                    # Log detailed changes to the extrema.
                    if max_val != last_max_val or min_val != last_min_val:
                        last_max_val, last_min_val = max_val, min_val
                        direction_text = fi18n('ui.backend.text.alert_run_023') if is_drop else fi18n('ui.backend.text.alert_run_024')
                        alert_log(task_id, log_message(
                            'strategies_alert.run_02',
                            f"{symbol_raw}",
                            f"{alert_mode}",
                            f"{volatility_window}",
                            f"{volatility_threshold:.8g}{volatility_suffix}",
                            f"{max_val}",
                            f"{min_val}",
                            f"{volatility_window}",
                            f"{direction_text}",
                            f"{amplitude:.6g}{volatility_suffix}",
                        ))
                    
                    # Filter using the configured direction.
                    if volatility_direction == 'DOWN':
                        # Down-only mode counts actual declines.
                        current_volatility = amplitude if is_drop else 0
                    elif volatility_direction == 'UP':
                        # Up-only mode counts actual increases.
                        current_volatility = amplitude if not is_drop else 0
                    else:  # ANY accepts either direction.
                        current_volatility = amplitude

            if alert_mode != 'TIMER':
                stats_payload = { 
                    'current': float(f"{current_val:.8g}"),
                    'trigger_count': trigger_count,
                    'price_type': price_type,
                    'sample_ts': now_ts,
                }
                if average is not None:
                    stats_payload.update(average.stats(average_ready))
                if alert_mode in ALERT_QUERY_DELAY_RELEVANT_MODES:
                    stats_payload['query_delay_ms'] = query_delay_ms
                elif alert_mode in ALERT_FETCH_DELAY_DEFAULTS_SECONDS:
                    stats_payload['fetch_delay_seconds'] = fetch_delay_seconds
                elif alert_mode in ALERT_COMPOSITE_DELAY_MODES:
                    stats_payload['calc_delay_ms'] = calc_delay_ms
                if alert_mode in {'VOLUME', 'VOLUME_VOLATILITY_SINGLE'}:
                    stats_payload['volume_unit'] = volume_unit
                if 'VOLATILITY' in alert_mode:
                    precision = '.8g' if volatility_unit == 'USD' else '.4f'
                    stats_payload['max_volatility'] = float(format(current_volatility, precision))
                    stats_payload['is_drop'] = is_drop
                    stats_payload['volatility_window'] = volatility_window
                
                tasks_db[task_id]['realtime_stats'] = stats_payload
            
            triggered = False
            
            if not average_ready:
                pass
            elif alert_mode == 'TIMER':
                if current_val <= 0: triggered = True
            elif alert_mode == 'SCHEDULED_TIME':
                # Specific-time triggering uses remaining seconds as current_val.
                if current_val <= 0: triggered = True
            elif alert_mode == 'COMPOSITE_LOGIC':
                if current_val >= 1: triggered = True
            else:
                # Apply ordinary conditions only outside volatility mode.
                if 'VOLATILITY' not in alert_mode:
                    triggered = alert_threshold_matches(trigger_condition, last_val, current_val, trigger_price)
                else:
                    triggered = current_volatility >= volatility_threshold

            if triggered:
                # Consume this round even when cooldown suppresses its signal.
                if alert_mode == 'TIMER':
                    timer_round_start = now_ts
                    tasks_db[task_id]['realtime_stats']['timer_remaining'] = timer_interval
                cooldown_blocked = last_trigger_time > 0 and now_ts - last_trigger_time < trigger_freq
                if not cooldown_blocked:
                    alert_mark_trigger(current_val)
                if (
                    alert_mode == 'SCHEDULED_TIME'
                    and scheduled_time_mode in {
                        'DAILY_TIME',
                        'HOURLY_MINUTE',
                        'MONTHLY_DAY_TIME',
                        'YEARLY_DATE_TIME',
                    }
                    and not alert_trigger_limit_reached(trigger_limit, trigger_count)
                ):
                    scheduled_timestamp = alert_resolve_next_scheduled_timestamp(
                        scheduled_time_mode,
                        scheduled_hour,
                        scheduled_minute,
                        scheduled_timezone,
                        now_ts + 0.001,
                        month=scheduled_month,
                        day=scheduled_day,
                    )
                    if scheduled_timestamp is None:
                        tasks_db[task_id]['status'] = alert_terminal_status(trigger_limit, trigger_count)
                        tasks_db[task_id]['error'] = fi18n("ui.backend.text.scheduled_time_not_set")
                        break
                    tasks_db[task_id]['realtime_stats']['scheduled_next_ts'] = scheduled_timestamp
                
                if not cooldown_blocked and alert_trigger_limit_reached(trigger_limit, trigger_count):
                    tasks_db[task_id]['status'] = 'COMPLETED'
                    break

            if average is not None and average.finished(now_ts):
                settle_average_window(tasks_db[task_id], trigger_limit, trigger_count)
                break
            last_val = current_val if average_ready else None
            
            if alert_mode == 'FUNDING':
                if await wait_for_alert_step(fetch_delay_seconds):
                    return
            elif alert_mode in {'RSI', 'VOLUME', 'VOLUME_VOLATILITY_SINGLE'}:
                if await wait_for_alert_step(fetch_delay_seconds):
                    return
            elif alert_mode in ALERT_QUERY_DELAY_RELEVANT_MODES:
                if await wait_for_alert_step(average.delay(time.time(), price_query_delay_sec) if average is not None else price_query_delay_sec):
                    return
            elif alert_mode in ALERT_COMPOSITE_DELAY_MODES:
                if await wait_for_alert_step(composite_calc_delay_sec):
                    return
            else:
                if await wait_for_alert_step(0.2):
                    return

    except Exception as e:
        tasks_db[task_id]['status'] = alert_terminal_status(trigger_limit, trigger_count)
        tasks_db[task_id]['error'] = str(e)
        alert_log(task_id, log_message('strategies_alert.run_01', f"{e}"))
    finally:
        for s in subscribed_symbols:
            await alert_cleanup_with_timeout(
                task_id,
                fi18n('ui.backend.text.alert_run_027', {'p0': str(s)}),
                feed.unsubscribe(
                    exchange_id,
                    s,
                    market_type=market_type,
                    task_id=task_id,
                    price_type=price_type,
                ),
            )
        if adapter:
            await alert_cleanup_with_timeout(task_id, fi18n('ui.backend.text.alert_run_028'), adapter.close_client())

        
