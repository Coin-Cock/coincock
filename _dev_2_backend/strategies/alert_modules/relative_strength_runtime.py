"""Independent relative-strength monitoring with whole-group resampling, cooldown and expiry controls."""
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n


import asyncio
from strategies.alert_modules.trigger_count import alert_terminal_status, alert_trigger_limit, alert_trigger_limit_reached
import math
import time

from exchanges.core.symbol_input import build_exchange_symbol_input
from main_app.frontend_i18n import frontend_i18n, frontend_i18n_key
from market_feed import feed
from strategies.alert_modules.lifetime import set_alert_expiry_deadline
from strategies.alert_modules.market_config import alert_resolve_market_type, alert_resolve_price_type
from strategies.alert_modules.relative_strength import PREFIX, RelativeStrength, failure
from strategies.alert_modules.runtime_helpers import alert_cleanup_with_timeout, alert_log
from strategies.alert_modules.web_push import record_alert_notification_event


class MonitoringEnded(Exception):
    pass


async def run_relative_strength(task_id, tasks_db, cancel_event, **params):
    task = tasks_db[task_id]
    subscribed = []
    trigger_count = 0
    trigger_limit = alert_trigger_limit(params)
    task["_alert_trigger_limit"] = trigger_limit
    last_trigger = None
    deadline = set_alert_expiry_deadline(task, params["expiry"], time.time())
    exchange = params["exchange"]
    market = alert_resolve_market_type("RELATIVE_STRENGTH", params["marketType"])
    price_type = alert_resolve_price_type(exchange, market, "RELATIVE_STRENGTH", params["priceType"])
    task["notifications"] = {"audio": params["enableAudio"], "notify": params["enableNotify"]}
    task["trigger_signal"] = False
    task["progress"] = frontend_i18n("ui.backend.text.monitoring")

    def ensure_active():
        if deadline is not None and time.time() >= deadline:
            task["status"] = alert_terminal_status(trigger_limit, trigger_count)
            task["error"] = frontend_i18n("ui.backend.text.alert_expired")
            raise MonitoringEnded
        if cancel_event.is_set():
            raise MonitoringEnded

    async def bounded(awaitable):
        operation = asyncio.ensure_future(awaitable)
        cancelled = asyncio.create_task(cancel_event.wait())
        try:
            remaining = None if deadline is None else max(0, deadline - time.time())
            await asyncio.wait({operation, cancelled}, timeout=remaining, return_when=asyncio.FIRST_COMPLETED)
            ensure_active()
            return operation.result()
        finally:
            for pending in (operation, cancelled):
                if not pending.done():
                    pending.cancel()
            await asyncio.gather(operation, cancelled, return_exceptions=True)

    async def acquire(symbol):
        try:
            value = float(await feed.get_price_by_type(exchange, symbol, price_type=price_type, task_id=task_id, market_type=market))
            if not math.isfinite(value) or value <= 0:
                return None
            return value
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            alert_log(task_id, log_message('strategies_alert_modules_relative_strength_runtime.acquire_01', f"{symbol}", f"{exc}"))
            return None

    async def acquire_all():
        return await asyncio.gather(*(acquire(symbol) for symbol in symbols))

    try:
        state = RelativeStrength(params)
        if market not in {"FUTURES", "SPOT"}:
            raise failure("invalid_settings")
        quote = params["quote_currency"]
        if not quote:
            raise failure("invalid_settings")
        symbols = [build_exchange_symbol_input(exchange, symbol, quote, market_type=market) for symbol in state.symbols]
        if not all(symbols):
            raise failure("invalid_settings")
        for symbol in symbols:
            ensure_active()
            # Register before subscribing so interrupted subscriptions can still be fully released.
            subscribed.append(symbol)
            await bounded(feed.subscribe(exchange, symbol, market_type=market, task_id=task_id, price_type=price_type))
        task["realtime_stats"] = {"trigger_count": 0, "matched_count": 0, "round_number": 1, "query_count": 0}
        while True:
            ensure_active()
            if task["status"] == "PAUSED":
                await bounded(asyncio.sleep(0.2))
                continue
            values = None
            for attempt in range(3):
                ensure_active()
                values = await bounded(acquire_all())
                if task["status"] == "PAUSED":
                    break
                if all(value is not None for value in values):
                    break
                missing = ", ".join(base for base, value in zip(state.symbols, values) if value is None)
                alert_log(task_id, (
                    log_message(
                        'strategies_alert_modules_relative_strength_runtime.run_relative_strength_07',
                        f"{task['realtime_stats']['query_count'] + 1}",
                        f"{attempt + 1}",
                        f"{missing}",
                    )
                    + (log_message('strategies_alert_modules_relative_strength_runtime.run_relative_strength_06') if attempt < 2 else log_message('strategies_alert_modules_relative_strength_runtime.run_relative_strength_05'))
                ))
                if attempt == 2:
                    raise failure("prices_failed", symbols=missing)
            if task["status"] == "PAUSED":
                continue
            ensure_active()
            task["realtime_stats"]["query_count"] += 1
            initializing = state.baseline is None
            reached, snapshot = state.observe(dict(zip(state.symbols, values)))
            now = time.time()
            snapshot.update(sample_ts=now, trigger_count=trigger_count)
            stats = task["realtime_stats"]
            stats.update(snapshot)
            component_prices = ", ".join(f"{symbol}={value:.12g}" for symbol, value in zip(symbols, values))
            direction_text = fi18n('ui.backend.text.relative_strength_runtime_run_relative_strength_004') if state.direction == "OUTPERFORM" else fi18n('ui.backend.text.relative_strength_runtime_run_relative_strength_005')
            mode_text = fi18n('ui.backend.text.relative_strength_runtime_run_relative_strength_006') if state.mode == "CONTINUOUS" else fi18n('ui.backend.text.relative_strength_runtime_run_relative_strength_007')
            result_text = fi18n('ui.backend.text.relative_strength_runtime_run_relative_strength_008') if initializing else (fi18n('ui.backend.text.relative_strength_runtime_run_relative_strength_009') if snapshot["qualifies"] else fi18n('ui.backend.text.relative_strength_runtime_run_relative_strength_010'))
            alert_log(task_id, (
                log_message(
                    'strategies_alert_modules_relative_strength_runtime.run_relative_strength_04',
                    f"{stats['query_count']}",
                    f"{snapshot['round_number']}",
                    f"{component_prices}",
                    f"{params['formulaA']}",
                    f"{snapshot['price_a']:.12g}",
                    f"{snapshot['base_a']:.12g}",
                    f"{params['formulaB']}",
                    f"{snapshot['price_b']:.12g}",
                    f"{snapshot['base_b']:.12g}",
                    f"{snapshot['return_a']:+.12g}",
                    f"{snapshot['return_b']:+.12g}",
                    f"{snapshot['current']:+.12g}",
                    f"{direction_text}",
                    f"{state.threshold}",
                    f"{result_text}",
                    f"{mode_text}",
                    f"{snapshot['matched_count']}",
                    f"{state.required}",
                )
            ))
            if reached:
                ensure_active()
                blocked = last_trigger is not None and now - last_trigger < float(state.cooldown)
                stats["last_round"] = {**snapshot, "cooldown_blocked": blocked}
                if blocked or not alert_trigger_limit_reached(trigger_limit, trigger_count + 1):
                    stats.update(
                        base_a=float(state.baseline[0]), base_b=float(state.baseline[1]),
                        return_a=0, return_b=0, current=0, matched_count=0,
                        round_number=state.round_number, qualifies=False,
                    )
                    alert_log(task_id, (
                        log_message(
                            'strategies_alert_modules_relative_strength_runtime.run_relative_strength_03',
                            f"{log_message('strategies_alert_modules_relative_strength_runtime.run_relative_strength_09') if blocked else log_message('strategies_alert_modules_relative_strength_runtime.run_relative_strength_08')}",
                            f"{stats['base_a']:.12g}",
                            f"{stats['base_b']:.12g}",
                        )
                    ))
                if not blocked:
                    ensure_active()
                    trigger_count += 1
                    last_trigger = now
                    task["trigger_signal"] = True
                    task["error"] = frontend_i18n(PREFIX + "triggered_" + state.mode.lower(), {"difference": snapshot["current"], "count": state.required})
                    stats.update(trigger_count=trigger_count, last_trigger_ts=last_trigger)
                    record_alert_notification_event(task_id, params["enableNotify"], trigger_count)
                    alert_log(task_id, log_message(
                        'strategies_alert_modules_relative_strength_runtime.run_relative_strength_02',
                        f"{trigger_count}",
                        f"{snapshot['current']:g}",
                    ))
                    if alert_trigger_limit_reached(trigger_limit, trigger_count):
                        task["status"] = "COMPLETED"
                        break
            stats["next_query_ts"] = time.time() + float(state.delay)
            await bounded(asyncio.sleep(float(state.delay)))
    except MonitoringEnded:
        pass
    except Exception as exc:
        if deadline is not None and time.time() >= deadline:
            task["status"] = alert_terminal_status(trigger_limit, trigger_count)
            task["error"] = frontend_i18n("ui.backend.text.alert_expired")
        else:
            task["status"] = alert_terminal_status(trigger_limit, trigger_count)
            task["error"] = str(exc) if isinstance(exc, ValueError) and frontend_i18n_key(str(exc)) else frontend_i18n(PREFIX + "monitoring_failed")
            alert_log(task_id, log_message('strategies_alert_modules_relative_strength_runtime.run_relative_strength_01', f"{exc}"))
    finally:
        for symbol in subscribed:
            await alert_cleanup_with_timeout(task_id, fi18n('ui.backend.text.alert_run_027', {'p0': str(symbol)}), feed.unsubscribe(exchange, symbol, market_type=market, task_id=task_id, price_type=price_type))
