"""Validate fixed end times when accepting and starting alerts."""

from datetime import datetime, timezone

from main_app.frontend_i18n import frontend_i18n


def reject_expired_alert_start(task, strategy_name, params, now=None):
    if strategy_name not in {"alert", "pm_alert", "sm_alert"}:
        return False
    mode = str(params.get("alertMode") or params.get("pmAlertMode") or "").upper()
    if mode in {"AVERAGE", "PM_AVERAGE"}:
        return False
    if mode == "SCHEDULED_TIME":
        if params.get("scheduledTimeMode", "ONCE") != "ONCE":
            return False
        raw_deadline = params.get("scheduledTimeISO")
    elif params.get("expiry") == "CUSTOM":
        raw_deadline = params.get("expiryTimeISO")
    else:
        return False
    if not raw_deadline:
        return False
    deadline = datetime.fromisoformat(raw_deadline.replace("Z", "+00:00"))
    if deadline.tzinfo is None:
        raise ValueError("Alert deadline must include a timezone")
    now = now if now is not None else datetime.now(timezone.utc)
    if deadline > now:
        return False
    task["status"] = "FAILED"
    task["alert_start_expired"] = True
    task["error"] = frontend_i18n("ui.backend.text.alert_start_expired")
    task["progress"] = ""
    task["start_time"] = None
    task["end_time"] = now.isoformat()
    return True
