"""Track CFswing01 break-even child creation separately from its execution."""

import asyncio

from exchanges.fill_confirmation import OrderOutcomeUnknown
from main_app.frontend_i18n import frontend_i18n_keys


_RETRY_DELAYS = (2, 5)
_MONITOR_STATES = {"WAITING_TRIGGER", "MONITORING_FIXED", "TRACKING_PROFIT"}
_TERMINAL_STATUSES = {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED"}


def observe_break_even_child(state, child):
    if not child:
        return
    stats = child.get("realtime_stats") or {}
    status = child.get("status")
    if stats.get("order_outcome") == "UNKNOWN" or "ui.backend.text.order_outcome_unknown" in frontend_i18n_keys(child.get("error")):
        state["protection_issue"] = "UNKNOWN"
    elif state.get("protection_issue") == "UNKNOWN" or state.get("dispatch_attempt"):
        return
    elif status == "FAILED" and child.get("stop_source") != "user":
        state["protection_issue"] = "FAILED"
    elif status in _TERMINAL_STATUSES or stats.get("state") in _MONITOR_STATES:
        state.pop("protection_issue", None)


def record_break_even_child(state, child_id, quantity, signature):
    state.update(child_id=child_id, last_spawn_qty=quantity, last_be_signature=signature)
    state.pop("dispatch_attempt", None)
    if state.get("protection_issue") not in {None, "UNKNOWN"}:
        state["protection_issue"] = "STARTING"


def reset_break_even_retries(state):
    state.pop("dispatch_attempt", None)
    if state.get("protection_issue") != "UNKNOWN":
        state.pop("protection_issue", None)


def break_even_child_is_busy(child):
    return bool(child) and (
        child.get("status") not in _TERMINAL_STATUSES or not child.get("end_time")
    )


async def try_dispatch_break_even(state, quantity, signature, dispatch, find_created_child):
    if state.get("protection_issue") == "UNKNOWN":
        return None
    attempt = state.get("dispatch_attempt")
    if not attempt or abs(attempt["quantity"] - quantity) > 1e-6 or attempt["signature"] != signature:
        attempt = {"quantity": quantity, "signature": signature, "count": 0, "retry_at": 0}
        state["dispatch_attempt"] = attempt
    loop = asyncio.get_running_loop()
    if attempt["retry_at"] is None or loop.time() < attempt["retry_at"]:
        return None

    attempt["count"] += 1
    attempt["retry_at"] = None
    retryable = True
    try:
        result = await dispatch()
        if isinstance(result, dict) and result.get("status") == "success" and result.get("child_id"):
            child_id = result["child_id"]
            record_break_even_child(state, child_id, quantity, signature)
            return None
        if isinstance(result, dict):
            retryable = result.get("code") in {None, "merge_in_progress"}
        detail = str(result)
    except OrderOutcomeUnknown as error:
        state["protection_issue"] = "UNKNOWN"
        return str(error)
    except Exception as error:
        retryable = not isinstance(error, (ValueError, TypeError))
        detail = str(error) or type(error).__name__

    child_id = find_created_child()
    if child_id:
        record_break_even_child(state, child_id, quantity, signature)
        state["protection_issue"] = "STARTING"
    elif retryable and attempt["count"] <= len(_RETRY_DELAYS):
        delay = _RETRY_DELAYS[attempt["count"] - 1]
        attempt["retry_at"] = loop.time() + delay
        state["protection_issue"] = "RETRYING"
    else:
        attempt["retry_at"] = None
        state["protection_issue"] = "FAILED"
    return detail
