"""Alert trigger limits count emitted signals, excluding cooldown-suppressed rounds."""

import re

from main_app.frontend_i18n import frontend_i18n


def alert_trigger_count(task):
    if task.get("strategy_name") != "alert":
        return 0
    return (task.get("realtime_stats") or {}).get("trigger_count", 0)


def start_signal_listening(listener, source):
    listener["_signal_seen_count"] = alert_trigger_count(source)


def new_signal_triggers(listener, source):
    previous = listener["_signal_seen_count"]
    current = alert_trigger_count(source)
    listener["_signal_seen_count"] = current
    return range(previous + 1, current + 1)


def alert_trigger_limit(params, *, force_once=False):
    raw = params.get("alertTriggerLimit")
    if params.get("alertTriggerCountMode") == "CUSTOM" and raw is None:
        raise ValueError(frontend_i18n("strategy.strategy_alert.dialog.trigger_count_invalid"))
    if raw is not None:
        text = str(raw)
        if not re.fullmatch(r"-?[0-9]+", text):
            raise ValueError(frontend_i18n("strategy.strategy_alert.dialog.trigger_count_invalid"))
        limit = int(text)
        if limit == 0 or abs(limit) > 9007199254740991:
            raise ValueError(frontend_i18n("strategy.strategy_alert.dialog.trigger_count_invalid"))
    else:
        limit = -1
    if force_once or params.get("isOnce") is True or params.get("isOnce") == "true":
        return 1
    return limit


def alert_trigger_limit_reached(limit, count):
    return limit > 0 and count >= limit


def alert_terminal_status(limit, count, *, cancelled=False):
    if count == 0:
        return "CANCELLED" if cancelled else "FAILED"
    if limit > 1 and count < limit:
        return "PARTIAL"
    return "COMPLETED"


def settle_alert_task(task, *, cancelled):
    if task.get("strategy_name") != "alert":
        return
    status = task.get("status")
    if status not in {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED"}:
        return
    if status == "FAILED" and (task.get("params") or {}).get("alertMode") == "COMPOSITE_ARITHMETIC":
        return
    count = (task.get("realtime_stats") or {}).get("trigger_count", 0)
    if count == 0:
        # A known failure (such as a rejected start) takes precedence over a concurrent stop.
        task["status"] = alert_terminal_status(
            None, count, cancelled=status == "CANCELLED" or (status != "FAILED" and cancelled),
        )
        return
    task["status"] = alert_terminal_status(task["_alert_trigger_limit"], count)
