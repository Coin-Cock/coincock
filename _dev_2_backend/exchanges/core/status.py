def normalize_runtime_order_status(raw_status):
    status = str(raw_status or "").strip().upper()
    if status in {
        "OPEN",
        "NEW",
        "PENDING",
        "LIVE",
        "WORKING",
        "UNTRIGGERED",
        "PARTIAL",
        "PARTIALLY_FILLED",
        "PARTIALLYFILLED",
        "TRIGGERED",
        "EFFECTIVE",
        "PARTIALLY_EFFECTIVE",
        "NOT_TRIGGER",
        "UNKNOWN",
        "",
    }:
        return "PENDING"
    if status in {"FILLED", "CLOSED", "EXECUTED", "COMPLETED"}:
        return "FILLED"
    if status in {"CANCELLED", "CANCELED", "EXPIRED", "DEACTIVATED"}:
        return "CANCELLED"
    if status in {"FAILED", "REJECTED", "ORDER_FAILED"}:
        return "FAILED"
    return "UNKNOWN"
