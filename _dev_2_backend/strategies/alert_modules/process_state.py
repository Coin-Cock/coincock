"""Process-state alerts using adjacent samples, mutually exclusive conditions and lifecycle rules."""


from main_app.log_text import log_message
import math
import json
import time
from strategies.alert_modules.trigger_count import alert_terminal_status, alert_trigger_limit, alert_trigger_limit_reached

from main_app.frontend_i18n import frontend_i18n
from strategies.alert_modules.lifetime import (
    set_alert_expiry_deadline, alert_time_limit_delay,
)
from strategies.alert_modules.runtime_helpers import alert_log, alert_wait_cancelable
from strategies.alert_modules.process_state_catalog import possible_process_states
from strategies.alert_modules.web_push import record_alert_notification_event

PREFIX = "strategy.strategy_alert.process_state."


class ProcessStateValidationError(ValueError):
    def __init__(self, key):
        self.reason = key
        super().__init__(frontend_i18n(PREFIX + key))


def failure(key):
    return ProcessStateValidationError(key)


def validate_process_state(params, tasks, own_id):
    target_id = params.get("processTargetId")
    if not isinstance(target_id, str) or not target_id or target_id == own_id:
        raise failure("invalid_target")
    if target_id not in tasks or tasks[target_id].get("_deleted"):
        raise failure("target_missing")
    allowed = set(possible_process_states(tasks[target_id]))
    if not allowed:
        raise failure("invalid_target")
    groups = []
    for key in ("processBeforeStates", "processAfterStates"):
        group = params.get(key)
        if isinstance(group, str):
            try:
                group = json.loads(group)
            except (ValueError, TypeError):
                raise failure("invalid_states") from None
            params[key] = group
        if not isinstance(group, list) or not group or any(type(item) is not str for item in group):
            raise failure("invalid_states")
        if len(set(group)) != len(group) or ("ANY" in group and group != ["ANY"]):
            raise failure("invalid_states")
        if not set(group) <= allowed | {"ANY"}:
            raise failure("invalid_states")
        groups.append(set(group))
    before, after = groups
    if "ANY" not in before and ("ANY" in after or before & after):
        raise failure("overlapping_states")
    for key, positive in (("processCompareSeconds", True), ("triggerFreq", False)):
        value = params.get(key)
        if isinstance(value, bool):
            raise failure("invalid_delay")
        try:
            number = float(value)
        except (ValueError, TypeError):
            raise failure("invalid_delay") from None
        if not math.isfinite(number) or number < 0 or (positive and number == 0):
            raise failure("invalid_delay")
    return target_id, before, after


def transition_matches(previous, current, before, after):
    return (
        previous != current
        and ("ANY" in before or previous in before)
        and ("ANY" in after or current in after)
    )


async def run_process_state(task_id, tasks_db, cancel_event, **params):
    task = tasks_db[task_id]
    try:
        target_id, before, after = validate_process_state(params, tasks_db, task_id)
        for key in ("processBeforeStates", "processAfterStates"):
            task["params"][key] = params[key]
        previous = tasks_db[target_id]["status"]
        if previous not in possible_process_states(tasks_db[target_id]):
            raise failure("invalid_observed_state")
    except ProcessStateValidationError as exc:
        task.update(status="FAILED", error=str(exc))
        alert_log(task_id, log_message('strategies_alert_modules_process_state.run_process_state_05', f"{exc.reason}"))
        return
    delay = float(params["processCompareSeconds"])
    cooldown = float(params["triggerFreq"])
    trigger_limit = alert_trigger_limit(params)
    task["_alert_trigger_limit"] = trigger_limit
    count, last_trigger = 0, None
    deadline = set_alert_expiry_deadline(task, params.get("expiry", "FOREVER"), time.time())
    task.update(trigger_signal=False, error="", progress=frontend_i18n(PREFIX + "monitoring"))
    task["realtime_stats"] = {"process_current_state": previous, "trigger_count": 0, "query_count": 0}
    alert_log(task_id, log_message(
        'strategies_alert_modules_process_state.run_process_state_04',
        f"{target_id}",
        f"{previous}",
        f"{delay}",
    ))
    next_sample = time.monotonic() + delay
    paused = False
    pause_started = None
    while not cancel_event.is_set():
        now = time.time()
        if deadline is not None and now >= deadline:
            task.update(status=alert_terminal_status(trigger_limit, count), error=frontend_i18n("ui.backend.text.alert_expired"))
            return
        if task.get("status") == "PAUSED":
            if not paused:
                pause_started = now
            paused = True
        else:
            if paused:
                if last_trigger is not None:
                    last_trigger += now - pause_started
                next_sample = time.monotonic() + delay
                paused = False
            if time.monotonic() >= next_sample:
                target = tasks_db.get(target_id)
                if target is None or target.get("_deleted"):
                    task.update(status=alert_terminal_status(trigger_limit, count),
                                error=frontend_i18n(PREFIX + "target_missing"))
                    alert_log(task_id, log_message('strategies_alert_modules_process_state.run_process_state_03', f"{target_id}"))
                    return
                current = target.get("status")
                if current not in possible_process_states(target):
                    task.update(status=alert_terminal_status(trigger_limit, count),
                                error=frontend_i18n(PREFIX + "invalid_observed_state"))
                    alert_log(task_id, log_message(
                        'strategies_alert_modules_process_state.run_process_state_02',
                        f"{target_id}",
                        f"{current}",
                    ))
                    return
                matched = transition_matches(previous, current, before, after)
                stats = task["realtime_stats"]
                stats.update(process_previous_state=previous, process_current_state=current,
                             query_count=stats["query_count"] + 1, sample_ts=now)
                if matched and (last_trigger is None or now - last_trigger >= cooldown):
                    count += 1
                    last_trigger = now
                    task["trigger_signal"] = True
                    task["error"] = frontend_i18n(PREFIX + "triggered", {"before": previous, "after": current})
                    stats.update(trigger_count=count, last_trigger_ts=now,
                                 process_trigger_before=previous, process_trigger_after=current)
                    record_alert_notification_event(task_id, params.get("enableNotify"), count)
                    alert_log(task_id, log_message(
                        'strategies_alert_modules_process_state.run_process_state_01',
                        f"{count}",
                        f"{target_id}",
                        f"{previous}",
                        f"{current}",
                    ))
                    if alert_trigger_limit_reached(trigger_limit, count):
                        task["status"] = "COMPLETED"
                        return
                # Advance the baseline for cooldown and nonmatching changes to prevent delayed or duplicate alerts.
                previous = current
                next_sample = time.monotonic() + delay
        wait = 0.2 if paused else min(max(next_sample - time.monotonic(), 0.001), 0.2)
        if await alert_wait_cancelable(cancel_event, alert_time_limit_delay(wait, time.time(), deadline)):
            return
