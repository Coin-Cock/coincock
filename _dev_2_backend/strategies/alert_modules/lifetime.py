"""Alert lifetimes and expiry terminal-state rules."""

from datetime import datetime, timezone

ALERT_EXPIRY_SECONDS = {
    "1D": 86400,
    "1W": 86400 * 7,
    "1M": 86400 * 30,
}


def set_alert_expiry_deadline(task, expiry, start_ts):
    if expiry == "CUSTOM":
        expiry_date = datetime.fromisoformat(task["params"]["expiryTimeISO"].replace("Z", "+00:00"))
        if expiry_date.tzinfo is None:
            raise ValueError("Custom alert expiry must include a timezone")
        deadline = expiry_date.astimezone(timezone.utc).timestamp()
    else:
        duration = ALERT_EXPIRY_SECONDS.get(expiry)
        deadline = start_ts + duration if duration is not None else None
    task["alert_expiry_end_ts"] = deadline
    return deadline


def alert_time_limit_delay(delay, now_ts, deadline):
    return min(delay, max(0.001, deadline - now_ts)) if deadline is not None else delay
