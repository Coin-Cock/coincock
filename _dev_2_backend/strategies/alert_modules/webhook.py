"""Webhook Alert validation and event-driven runtime."""

import asyncio
import json
import math
import sqlite3
import time

from fastapi import HTTPException

from main_app.frontend_i18n import frontend_i18n as fi18n
from main_app.log_text import log_message
from strategies.alert_modules.lifetime import set_alert_expiry_deadline
from strategies.alert_modules.runtime_helpers import alert_log
from strategies.alert_modules.trigger_count import (
    alert_terminal_status, alert_trigger_limit, alert_trigger_limit_reached,
)
from strategies.alert_modules.web_push import record_alert_notification_event

_RUNNING = {}


def webhook_error(code, status=400):
    return HTTPException(status_code=status, detail={"code": f"WEBHOOK_{code.upper()}"})


def is_webhook_alert(strategy_name, params):
    return strategy_name == "alert" and params.get("alertMode") == "WEBHOOK"


def uses_native_event_runtime(strategy_name, params):
    return strategy_name == "alert" and params.get("alertMode") in {"WEBHOOK", "PROCESS_STATE"}


def validate_webhook_alias(alias):
    if not str(alias or "").strip():
        raise webhook_error("nickname_required")
    if len(str(alias).encode("utf-16-le")) // 2 > 32:
        raise webhook_error("nickname_too_long")


def validate_webhook_params(params):
    validate_webhook_alias(params.get("taskAlias"))
    try:
        cooldown = float(params["triggerFreq"])
        if not math.isfinite(cooldown) or cooldown < 0:
            raise ValueError
    except (ValueError, TypeError, KeyError) as exc:
        raise webhook_error("invalid_cooldown") from exc
    try:
        alert_trigger_limit(params)
    except ValueError as exc:
        raise webhook_error("invalid_trigger_count") from exc
    if params.get("expiry") not in {"FOREVER", "1D", "1W", "1M", "CUSTOM"}:
        raise webhook_error("invalid_expiry")
    if params.get("expiry") == "CUSTOM":
        from datetime import datetime, timezone
        try:
            deadline = datetime.fromisoformat(params["expiryTimeISO"].replace("Z", "+00:00"))
            if deadline.tzinfo is None or deadline <= datetime.now(timezone.utc):
                raise ValueError
        except (KeyError, TypeError, ValueError) as exc:
            raise webhook_error("invalid_expiry") from exc
    for key in ("feedMode", "feed_mode", "marketFeedMode", "market_feed_mode"):
        params[key] = "NONE"
    params.pop("marketType", None)
    params.pop("market_type", None)


def requires_no_market_feed(task):
    params = task.get("params") or {}
    return task.get("strategy_name") == "alert" and params.get("alertMode") in {
        "WEBHOOK", "PROCESS_STATE", "SOCIAL_MEDIA",
    }


def validate_alias_update(task, alias):
    if is_webhook_alert(task.get("strategy_name"), task.get("params") or {}):
        validate_webhook_alias(alias)


def no_feed_reason(params):
    return {
        "WEBHOOK": "strategy.strategy_alert.webhook.no_feed",
        "PROCESS_STATE": "strategy.strategy_alert.process_state.no_feed",
        "SOCIAL_MEDIA": "ui.app.text.social_media_alert_no_feed_subscription",
    }.get(params.get("alertMode"), "ui.app.text.signal_task_no_feed_subscription")


def parse_message(body):
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise webhook_error("invalid_message") from exc
    if not text.strip():
        raise webhook_error("invalid_message")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return text
    if isinstance(payload, str):
        return payload
    if isinstance(payload, dict):
        for key in ("message", "text", "alert_message"):
            if isinstance(payload.get(key), str):
                return payload[key]
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def accept_message(task_id, message, tasks_db):
    task = tasks_db.get(task_id)
    if not task or not is_webhook_alert(task.get("strategy_name"), task.get("params") or {}):
        raise webhook_error("task_not_found", 404)
    runtime = _RUNNING.get(task_id)
    if runtime is None:
        raise webhook_error("not_running", 409)
    now = time.time()
    if runtime["expiry"] is not None and now >= runtime["expiry"]:
        raise webhook_error("expired", 410)
    if task.get("status") == "PAUSED":
        return {"accepted": False, "reason": "PAUSED"}
    if task.get("status") != "RUNNING":
        raise webhook_error("not_running", 409)
    stats = task["realtime_stats"]
    if stats["last_trigger_ts"] and now - stats["last_trigger_ts"] < runtime["cooldown"]:
        return {"accepted": False, "reason": "COOLDOWN"}
    count = stats["trigger_count"] + 1
    messages = stats["webhook_messages"]
    entry = next((item for item in messages if item["message"] == message), None)
    if entry is None:
        entry = {"message": message, "count": 0}
    else:
        messages.remove(entry)
    entry["count"] += 1
    messages.insert(0, entry)
    stats.update(trigger_count=count, last_trigger_ts=now, webhook_message=message)
    task["trigger_signal"] = True
    task["progress"] = fi18n("ui.backend.text.triggered_count", {"p0": count})
    task["error"] = fi18n("strategy.strategy_alert.webhook.notification_message", {"message": message})
    record_alert_notification_event(task_id, task["params"].get("enableNotify"), count)
    if alert_trigger_limit_reached(runtime["limit"], count):
        task["status"] = "COMPLETED"
        runtime["finished"].set()
    return {"accepted": True}


async def run_webhook(task_id, tasks_db, cancel_event, **params):
    from strategies.alert_modules.webhook_credentials import CREDENTIAL_REF, revoke_credential

    task = tasks_db[task_id]
    credential_id = (task.get("params") or {}).get(CREDENTIAL_REF)
    validate_webhook_params(params)
    limit = alert_trigger_limit(params)
    task["_alert_trigger_limit"] = limit
    task["realtime_stats"] = {
        "trigger_count": 0, "last_trigger_ts": 0,
        "webhook_message": None, "webhook_messages": [],
    }
    task["progress"] = fi18n("ui.backend.text.monitoring")
    task["error"] = ""
    task["fs"] = "-"
    expiry = set_alert_expiry_deadline(task, params["expiry"], time.time())
    finished = asyncio.Event()
    _RUNNING[task_id] = {
        "finished": finished, "limit": limit, "cooldown": float(params["triggerFreq"]),
        "expiry": expiry,
    }
    waiting = [asyncio.create_task(cancel_event.wait()), asyncio.create_task(finished.wait())]
    try:
        timeout = max(0, expiry - time.time()) if expiry is not None else None
        done, _ = await asyncio.wait(waiting, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
        if not done:
            task["status"] = alert_terminal_status(limit, task["realtime_stats"]["trigger_count"])
            task["error"] = fi18n("ui.backend.text.alert_expired")
    finally:
        _RUNNING.pop(task_id, None)
        try:
            revoke_credential(task_id, credential_id)
        except (OSError, sqlite3.Error) as exc:
            alert_log(task_id, log_message("webhook.credential_cleanup_failed", type(exc).__name__))
        for waiter in waiting:
            waiter.cancel()
        await asyncio.gather(*waiting, return_exceptions=True)
