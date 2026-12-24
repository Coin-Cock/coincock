"""PM-ALERT Polymarket price and volatility alerts."""

from __future__ import annotations

from main_app.log_text import log_message
import asyncio
from strategies.alert_modules.window_extrema import AlertWindowExtrema
from strategies.alert_modules.average_price import AlertAveragePrice, settle_average_window, validate_average_condition
from strategies.alert_modules.trigger_count import alert_terminal_status, alert_trigger_limit, alert_trigger_limit_reached
from strategies.alert_modules.lifetime import set_alert_expiry_deadline, alert_time_limit_delay
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n
from methods.method_prediction_market_target import normalize_prediction_market_submit_error
from predictionMarkets.feed_manager import prediction_market_feed
from strategies.pm_alert_modules.normalizers import (
    normalize_pm_alert_bool,
    normalize_pm_alert_mode,
    normalize_pm_alert_price_type,
    normalize_pm_alert_text,
    normalize_pm_alert_trigger_condition,
    normalize_pm_alert_volatility_direction,
    normalize_pm_alert_volatility_window,
)
from strategies.pm_alert_modules.pricing import (
    build_pm_alert_initial_stats,
    select_pm_alert_price,
    update_pm_alert_price_stats,
)
from strategies.pm_alert_modules.triggers import (
    is_pm_alert_price_triggered,
    is_pm_alert_trigger_allowed,
)
from strategies.pm_alert_modules.volatility import update_pm_alert_volatility
from strategies.pm_shared import (
    pm_mark_task_failed,
    pm_prepare_context,
    pm_subscribe_task_price,
    pm_touch,
    pm_unsubscribe_task_price,
)


async def run(
    task_id: str,
    tasks_db: Dict[str, Dict[str, Any]],
    cancel_event: asyncio.Event,
    global_cancel_map: Dict[str, asyncio.Event],
    adapter_cache: Dict[str, Any],
    position_cache: Dict[str, Any],
    **params,
):
    task = tasks_db.get(task_id)
    if not isinstance(task, dict):
        return
    log_tag = f"PM-ALERT-{task_id[-6:]}"

    alert_mode = normalize_pm_alert_mode(
        params.get("pmAlertMode") or params.get("pm_alert_mode") or params.get("alertMode"),
    )
    average = AlertAveragePrice(params["averageWindowSeconds"], params["averageEvaluationMode"]) if alert_mode == "PM_AVERAGE" else None
    sample_delay = max(float(params.get("queryDelayMs", 1000)) / 1000, 0.001) if average else 0.35
    event_identifier = normalize_pm_alert_text(
        params.get("eventIdentifier") or params.get("event_identifier") or params.get("symbol"),
    )
    context_params = dict(params)
    if event_identifier and not normalize_pm_alert_text(
        context_params.get("eventIdentifier") or context_params.get("event_identifier")
    ):
        context_params["eventIdentifier"] = event_identifier

    try:
        ctx = pm_prepare_context(
            task_id,
            task,
            context_params,
            context_label="PM_ALERT",
            require_can_submit=False,
            load_account_summary=False,
            use_account_for_resolve=False,
            strip_account_provider_prefix=False,
        )
    except Exception as exc:
        pm_mark_task_failed(
            task,
            exc,
            progress=fi18n("ui.backend.text.startup_validation_failed"),
            log_tag=log_tag,
        )
        return

    provider = ctx.provider
    token_id = ctx.token_id
    resolved_selected_outcome = ctx.outcome_side
    original_event_identifier = normalize_pm_alert_text(
        params.get("originalEventIdentifier")
        or params.get("original_event_identifier")
        or event_identifier
        or ctx.event_identifier
        or "",
    )
    price_type = normalize_pm_alert_price_type(
        params.get("pmPriceType")
        or params.get("pm_price_type")
        or params.get("priceType")
        or params.get("price_type"),
    )
    trigger_condition = normalize_pm_alert_trigger_condition(
        params.get("triggerCondition") or params.get("trigger_condition"),
        alert_mode,
    )
    if average is not None:
        validate_average_condition(average, trigger_condition)
    volatility_direction = normalize_pm_alert_volatility_direction(
        params.get("volatilityDirection") or params.get("volatility_direction"),
    )
    volatility_window = normalize_pm_alert_volatility_window(
        params.get("volatilityTimeWindow") or params.get("volatility_time_window"),
        60.0,
    )

    try:
        trigger_value = float(params.get("triggerPrice") or params.get("trigger_price") or 0)
    except Exception:
        trigger_value = 0.0

    try:
        trigger_freq = float(params["triggerFreq"]) if average is not None else float(params.get("triggerFreq") or params.get("trigger_freq") or 15)
    except Exception:
        trigger_freq = 15.0

    if trigger_freq < 0:
        trigger_freq = 0.0

    is_once = normalize_pm_alert_bool(task.get("is_once"), False)
    is_once = normalize_pm_alert_bool(task.get("isOnce"), is_once)
    is_once = normalize_pm_alert_bool(params.get("is_once"), is_once)
    is_once = normalize_pm_alert_bool(params.get("isOnce"), is_once)

    task["title"] = ctx.display_label or original_event_identifier or ctx.execution_identifier
    task["instrument_label"] = ctx.display_label or original_event_identifier or ctx.execution_identifier
    task["token_id"] = token_id
    task["selectedTokenId"] = token_id
    task["selected_token_id"] = token_id
    task["market_label_display"] = ctx.market_label_display
    task["outcome_label_display"] = ctx.outcome_label_display
    task["outcome_label_raw"] = ctx.outcome_label_raw
    task["eventIdentifier"] = original_event_identifier or event_identifier or ctx.event_identifier
    task["event_identifier"] = task["eventIdentifier"]
    task["originalEventIdentifier"] = original_event_identifier or event_identifier or ctx.event_identifier
    task["original_event_identifier"] = task["originalEventIdentifier"]
    task["outcomeSide"] = resolved_selected_outcome
    task["outcome_side"] = resolved_selected_outcome
    task["alertMode"] = alert_mode
    task["pmAlertMode"] = alert_mode
    task["pm_alert_mode"] = alert_mode
    task["pmPriceType"] = price_type
    task["pm_price_type"] = price_type
    task["priceType"] = price_type
    task["price_type"] = price_type
    task["triggerCondition"] = trigger_condition
    task["trigger_condition"] = trigger_condition
    task["triggerPrice"] = trigger_value
    task["trigger_price"] = trigger_value
    task["triggerFreq"] = trigger_freq
    task["trigger_freq"] = trigger_freq
    trigger_limit = alert_trigger_limit(params, force_once=is_once)
    task["_alert_trigger_limit"] = trigger_limit
    task["isOnce"] = is_once
    task["is_once"] = is_once
    task["volatilityDirection"] = volatility_direction
    task["volatility_direction"] = volatility_direction
    task["volatilityTimeWindow"] = volatility_window
    task["volatility_time_window"] = volatility_window
    task["progress"] = fi18n("ui.backend.text.monitoring")
    task["error"] = ""
    task["trigger_signal"] = False
    task["fs"] = "-"
    task["realtime_stats"] = build_pm_alert_initial_stats(price_type, volatility_window)
    pm_touch(task)

    await pm_subscribe_task_price(
        task_id,
        task,
        ctx,
        intent=str(task.get("feed_mode") or params.get("feedMode") or "SAVER").strip().upper() or "SAVER",
        price_type=price_type,
        event_identifier=task.get("eventIdentifier") or event_identifier,
        account_name=str(params.get("account_desc") or params.get("account") or "").strip(),
    )

    start_ts = datetime.now(timezone.utc).timestamp()
    expiry_end_ts = set_alert_expiry_deadline(task, params.get("expiry", "FOREVER"), start_ts)
    if average is not None:
        average.start(start_ts)
    last_value: Optional[float] = None
    last_trigger_ts = 0.0
    current_volatility = 0.0
    is_drop = False
    price_history = AlertWindowExtrema()
    pause_start_ts: Optional[float] = None

    try:
        while not cancel_event.is_set():
            live_task = tasks_db.get(task_id)
            if not isinstance(live_task, dict):
                return
            task = live_task

            now_ts = datetime.now(timezone.utc).timestamp()
            if expiry_end_ts is not None and now_ts > expiry_end_ts:
                task["status"] = alert_terminal_status(trigger_limit, task["realtime_stats"]["trigger_count"])
                task["error"] = fi18n("ui.backend.text.alert_expired")
                pm_touch(task)
                return
            if average is not None and average.finished(now_ts) and task.get("status") == "PAUSED":
                settle_average_window(task, trigger_limit, task["realtime_stats"]["trigger_count"])
                pm_touch(task)
                return

            if str(task.get("status") or "").strip().upper() == "PAUSED":
                if pause_start_ts is None:
                    pause_start_ts = datetime.now(timezone.utc).timestamp()
                if task.get("progress") != fi18n("ui.backend.text.paused"):
                    task["progress"] = fi18n("ui.backend.text.paused")
                    pm_touch(task)
                await asyncio.sleep(alert_time_limit_delay(0.5, now_ts, average.end_ts if average is not None else expiry_end_ts))
                continue

            if pause_start_ts is not None:
                pause_duration = datetime.now(timezone.utc).timestamp() - pause_start_ts
                if pause_duration > 0 and last_trigger_ts > 0:
                    last_trigger_ts += pause_duration
                pause_start_ts = None
                if not task.get("trigger_signal"):
                    task["progress"] = fi18n("ui.backend.text.monitoring")
                    pm_touch(task)

            now_ts = datetime.now(timezone.utc).timestamp()
            if average is not None and average.finished(now_ts):
                price_payload = {}
                current_value = average.value
            else:
                price_payload = await prediction_market_feed.get_stream_snapshot(
                    provider.provider_id, token_id, price_type,
                )
                current_value = select_pm_alert_price(price_payload, price_type, 0.0)
            if not (current_value and current_value > 0):
                if average is not None and average.finished(now_ts):
                    settle_average_window(task, trigger_limit, task["realtime_stats"]["trigger_count"])
                    pm_touch(task)
                    return
                update_pm_alert_price_stats(task, price_payload, 0.0)
                if not task.get("trigger_signal"):
                    task["progress"] = fi18n("ui.backend.text.waiting_market_data")
                pm_touch(task)
                await asyncio.sleep(average.delay(now_ts, sample_delay) if average is not None else 0.35)
                continue

            if task.get("progress") == fi18n("ui.backend.text.waiting_market_data"):
                task["progress"] = fi18n("ui.backend.text.monitoring")
            average_ready = True
            if average is not None:
                now_ts = datetime.now(timezone.utc).timestamp()
                if not average.finished(now_ts):
                    current_value = average.sample(now_ts, current_value)
                else:
                    current_value = average.value
                average_ready = average.should_evaluate(now_ts)
            update_pm_alert_price_stats(task, price_payload, current_value)
            if average is not None:
                task["realtime_stats"].update(average.stats(average_ready))
                task["realtime_stats"]["query_delay_ms"] = sample_delay * 1000
            task["fs"] = await prediction_market_feed.resolve_task_actual_source(task_id)

            triggered = False
            now_ts = datetime.now(timezone.utc).timestamp()

            if not average_ready:
                pass
            elif alert_mode == "PM_VOLATILITY":
                current_volatility, is_drop = update_pm_alert_volatility(
                    price_history,
                    now_ts,
                    current_value,
                    volatility_window,
                    volatility_direction,
                )

                task["realtime_stats"]["max_volatility"] = current_volatility
                task["realtime_stats"]["is_drop"] = is_drop
                task["realtime_stats"]["volatility_window"] = volatility_window
                if trigger_value > 0 and current_volatility >= (trigger_value * 100.0):
                    triggered = True
            else:
                triggered = is_pm_alert_price_triggered(
                    trigger_condition,
                    last_value,
                    current_value,
                    trigger_value,
                )

            if is_pm_alert_trigger_allowed(triggered, trigger_freq, now_ts, last_trigger_ts):
                last_trigger_ts = now_ts
                trigger_count = int(task["realtime_stats"].get("trigger_count") or 0) + 1
                task["realtime_stats"]["trigger_count"] = trigger_count
                task["realtime_stats"]["last_trigger_ts"] = now_ts
                task["trigger_signal"] = True
                task["progress"] = fi18n("ui.backend.text.triggered_count", {"p0": trigger_count})
                trigger_time_text = datetime.fromtimestamp(now_ts, timezone.utc).strftime("%H:%M:%S")
                if alert_mode == "PM_VOLATILITY":
                    task["error"] = fi18n(
                        "ui.backend.text.pm_alert_volatility_triggered",
                        {"p0": trigger_time_text, "p1": f"{current_volatility:.2f}", "p2": f"{volatility_window:g}"},
                    )
                else:
                    task["error"] = fi18n(
                        "ui.backend.text.pm_alert_price_triggered",
                        {"p0": trigger_time_text, "p1": f"{current_value:.8f}"},
                    )
                pm_touch(task)

                if alert_trigger_limit_reached(trigger_limit, trigger_count):
                    task["status"] = "COMPLETED"
                    pm_touch(task)
                    return

            if average is not None and average.finished(now_ts):
                settle_average_window(task, trigger_limit, task["realtime_stats"]["trigger_count"])
                pm_touch(task)
                return
            last_value = current_value if average_ready else None
            await asyncio.sleep(average.delay(datetime.now(timezone.utc).timestamp(), sample_delay) if average is not None else sample_delay)
    except Exception as exc:
        error_text = normalize_prediction_market_submit_error(exc)
        task["status"] = alert_terminal_status(trigger_limit, task["realtime_stats"]["trigger_count"])
        task["error"] = error_text
        dlog(log_tag, log_message('strategies_pm_alert.run_01', f"{error_text}"))
        pm_touch(task)
    finally:
        if cancel_event.is_set() and str(task.get("status") or "").upper() not in {
            "COMPLETED",
            "FAILED",
            "PARTIAL",
            "CANCELLED",
        }:
            task["status"] = alert_terminal_status(
                trigger_limit, task["realtime_stats"]["trigger_count"], cancelled=True,
            )
            task["progress"] = fi18n("ui.backend.text.pm_alert_stopped")
            task["error"] = fi18n("ui.backend.text.manual_stop")
            pm_touch(task)
        await pm_unsubscribe_task_price(task_id, ctx)
