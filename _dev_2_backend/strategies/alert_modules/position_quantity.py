"""Quantity alerts with REST sampling, thresholds and the standard Alert lifecycle."""

import asyncio
from strategies.alert_modules.trigger_count import alert_terminal_status, alert_trigger_limit, alert_trigger_limit_reached
import time

from main_app.frontend_i18n import frontend_i18n
from strategies.alert_modules.lifetime import set_alert_expiry_deadline, alert_time_limit_delay
from strategies.alert_modules.threshold import alert_threshold_matches
from strategies.alert_modules.runtime_helpers import alert_await_cancelable, alert_wait_cancelable, alert_log
from strategies.alert_modules.position_quantity_data import fetch_position_quantity, validate_position_quantity, PREFIX
from strategies.alert_modules.web_push import record_alert_notification_event


def quantity_matches(previous, current, condition, threshold):
    if condition == ">":
        return current > threshold
    if condition == "<":
        return current < threshold
    return alert_threshold_matches(condition, previous, current, threshold)


async def run_position_quantity(task_id, tasks_db, cancel_event, **params):
    validate_position_quantity(params)
    task = tasks_db[task_id]
    delay, cooldown = float(params["queryDelayMs"]) / 1000, float(params["triggerFreq"])
    trigger_limit = alert_trigger_limit(params)
    task["_alert_trigger_limit"] = trigger_limit
    threshold = float(params["triggerPrice"])
    deadline = set_alert_expiry_deadline(task, params.get("expiry", "FOREVER"), time.time())
    previous, last_trigger, pause_started = None, None, None
    next_sample = time.monotonic()
    stats = {"current": None, "trigger_count": 0, "query_count": 0}
    task.update(realtime_stats=stats, trigger_signal=False, progress=frontend_i18n(PREFIX + "monitoring"))
    while not cancel_event.is_set():
        now = time.time()
        if deadline is not None and now >= deadline:
            task.update(status=alert_terminal_status(trigger_limit, stats["trigger_count"]), error=frontend_i18n("ui.backend.text.alert_expired"))
            return
        if task.get("status") == "PAUSED":
            if pause_started is None:
                pause_started = now
        else:
            if pause_started is not None:
                if last_trigger is not None:
                    last_trigger += now - pause_started
                pause_started, previous = None, None
                next_sample = time.monotonic()
            if time.monotonic() >= next_sample:
                try:
                    fetch = fetch_position_quantity(params)
                    if deadline is not None:
                        fetch = asyncio.wait_for(fetch, max(0.001, deadline - now))
                    cancelled, value = await alert_await_cancelable(cancel_event, fetch)
                    if cancelled:
                        return
                except Exception as exc:
                    message = frontend_i18n(PREFIX + "query_failed_detail", {"reason": str(exc)})
                    task["error"] = message
                    stats["query_error"] = message
                    previous = None
                    alert_log(task_id, str(exc))
                else:
                    now = time.time()
                    # A paused or expired task must not trigger on an in-flight response.
                    if task.get("status") == "PAUSED" or (deadline is not None and now >= deadline):
                        continue
                    stats.update(current=value, query_count=stats["query_count"] + 1, sample_ts=now, query_error="")
                    task["error"] = ""
                    allowed = last_trigger is None or now - last_trigger >= cooldown
                    if quantity_matches(previous, value, params["triggerCondition"], threshold) and allowed:
                        stats["trigger_count"] += 1
                        last_trigger = now
                        stats["last_trigger_ts"] = now
                        task["trigger_signal"] = True
                        task["error"] = frontend_i18n(PREFIX + "triggered", {"quantity": value})
                        record_alert_notification_event(task_id, params.get("enableNotify"), stats["trigger_count"])
                        alert_log(task_id, f"Quantity alert #{stats['trigger_count']}: {value}")
                        if alert_trigger_limit_reached(trigger_limit, stats["trigger_count"]):
                            task["status"] = "COMPLETED"
                            return
                    previous = value
                next_sample = time.monotonic() + delay
        wait = 0.2 if pause_started is not None else min(max(next_sample - time.monotonic(), 0.001), 0.2)
        if await alert_wait_cancelable(cancel_event, alert_time_limit_delay(wait, time.time(), deadline)):
            return
