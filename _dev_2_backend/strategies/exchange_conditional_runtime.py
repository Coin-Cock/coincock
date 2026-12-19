from exchanges.core import extract_execution_identity
from exchanges.fill_units import payload_filled_coin
from exchanges.fill_confirmation import fill_is_missing, require_confirmed_fill, merge_fill_evidence


def _safe_float(value, default=0.0):
    try:
        return float(value or 0.0)
    except Exception:
        return default


def normalize_exchange_conditional_status(raw_status, *, conditional=True):
    status = str(raw_status or "").strip().upper()
    if status in {
        "WAITING",
        "PENDING",
        "NEW",
        "OPEN",
        "LIVE",
        "UNTRIGGERED",
        "NOT_TRIGGER",
        "NOT_TRIGGERED",
        "PROCESS",
        "STOP_ON_TRIGGER",
    }:
        return "WAITING" if conditional else "RUNNING"
    if status in {
        "RUNNING",
        "WORKING",
        "TRIGGERED",
        "ACTIVE",
        "PARTIAL",
        "PARTIALLY_FILLED",
        "PARTIALLYFILLED",
        "PARTIALLY_EFFECTIVE",
        "EFFECTIVE",
    }:
        return "RUNNING"
    if status in {"FILLED", "CLOSED", "COMPLETED", "EXECUTED"}:
        return "FILLED"
    if status in {"CANCELLED", "CANCELED", "EXPIRED", "DEACTIVATED"}:
        return "CANCELLED"
    if status in {"FAILED", "REJECTED", "ORDER_FAILED"}:
        return "FAILED"
    return "UNKNOWN"


def update_exchange_task_status(task, order_status, *, conditional=True):
    """Advance task state only for unfinished orders; unknown reports preserve the confirmed phase."""
    if task.get('status') == 'PAUSED' and 'paused_exchange_status' in task:
        if order_status == 'RUNNING':
            task['paused_exchange_status'] = 'RUNNING'
        return
    if task.get("status") in {"SETTLING", "PAUSED", "COMPLETED", "PARTIAL", "CANCELLED", "FAILED"}:
        return
    if order_status == "WAITING":
        # Missing temporary trigger data must not move activated orders back to waiting.
        if task.get("status") != "RUNNING":
            task["status"] = "EX_WAITING" if conditional else "RUNNING"
    elif order_status == "RUNNING":
        task["status"] = "RUNNING"


async def query_exchange_conditional_status(adapter, symbol, order_id, market_info=None, *, conditional=True, known_quantity=0.0, known_average=0.0):
    getter = getattr(adapter, "get_conditional_order_status", None) if conditional else None
    if not callable(getter):
        getter = adapter.get_order_status
    payload = await getter(symbol, order_id)

    if not isinstance(payload, dict):
        payload = {"status": payload}

    raw_status = payload.get("status")
    quantity = payload_filled_coin(payload, market_info=market_info)
    average = _safe_float(payload.get("avg_price"))
    quantity, average = merge_fill_evidence(known_quantity, known_average, quantity, average)
    normalized_status = normalize_exchange_conditional_status(raw_status, conditional=conditional)
    child_id = str(payload.get("child_order_id") or "").strip()
    if normalized_status in {"WAITING", "UNKNOWN"} and (
        payload.get("triggered") is True or (child_id and child_id != str(order_id)) or quantity > 0
    ):
        normalized_status = "RUNNING"
    terminal = normalized_status in {"FILLED", "CANCELLED", "FAILED"}
    expects_fill = normalized_status == "FILLED" or quantity > 0
    if terminal and expects_fill and fill_is_missing(quantity, average):
        try:
            checked = await getter(symbol, order_id)
        except Exception:
            checked = None
        if isinstance(checked, dict):
            checked_qty = payload_filled_coin(checked, market_info=market_info)
            checked_avg = _safe_float(checked.get("avg_price"))
            if checked_qty > quantity:
                quantity, average = checked_qty, checked_avg
            elif checked_qty == quantity and checked_avg > 0:
                average = checked_avg
            payload = {**payload, **checked}
        require_confirmed_fill(order_id, quantity, average)
    return {
        "raw_status": raw_status,
        "normalized_status": normalized_status,
        "avg_price": average,
        "filled_qty": quantity,
        "execution_identity": extract_execution_identity(payload),
        "child_order_id": payload.get("child_order_id"),
        "info": payload,
    }
