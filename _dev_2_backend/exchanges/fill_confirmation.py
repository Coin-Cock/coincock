"""Validate cumulative fill evidence and propagate unresolved order outcomes."""

import asyncio
import math
from contextvars import ContextVar

from main_app.frontend_i18n import frontend_i18n


order_outcome_scope = ContextVar("order_outcome_scope", default=None)


def positive_fill_value(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if math.isfinite(number) and number > 0 else 0.0


def fill_is_missing(quantity, average):
    return not positive_fill_value(quantity) or not positive_fill_value(average)


def merge_fill_evidence(quantity, average, checked_quantity, checked_average):
    """Cumulative quantity never decreases; average prices must describe the same cumulative quantity."""
    quantity, average = positive_fill_value(quantity), positive_fill_value(average)
    checked_quantity = positive_fill_value(checked_quantity)
    checked_average = positive_fill_value(checked_average)
    if checked_quantity > quantity:
        return checked_quantity, checked_average
    if checked_quantity == quantity and checked_average:
        return quantity, checked_average
    return quantity, average


class FillEvidenceError(Exception):
    def __init__(self, order_id, quantity, average):
        self.order_id = str(order_id or '--')
        self.quantity = positive_fill_value(quantity)
        self.average = positive_fill_value(average)
        missing = 'both' if not self.quantity and not self.average else 'quantity' if not self.quantity else 'price'
        super().__init__(frontend_i18n(
            f'ui.backend.text.order_fill_missing_{missing}', {'order': self.order_id},
        ))

    def fail_task(self, task):
        task['status'] = 'FAILED'
        task['error'] = str(self)
        stats = task.setdefault('realtime_stats', {})
        stats.update(filled_qty=self.quantity, filled_price=self.average, avg_price=self.average)


class OrderExecutionCancelled(asyncio.CancelledError):
    """Execution was interrupted with no unresolved order."""


class OrderOutcomeUnknown(FillEvidenceError):
    def __init__(self, order_id=None, quantity=None, average=None, *, quantity_in_coin=False):
        self.order_id = str(order_id or "--")
        self.quantity = positive_fill_value(quantity)
        self.average = positive_fill_value(average)
        self.quantity_in_coin = quantity_in_coin
        Exception.__init__(self, frontend_i18n(
            "ui.backend.text.order_outcome_unknown", {"order": self.order_id},
        ))

    def fail_task(self, task):
        task.update(status="FAILED", error=str(self))
        stats = task.setdefault("realtime_stats", {})
        stats["order_outcome"] = "UNKNOWN"
        for field in ("filled_qty", "filled_price", "avg_price"):
            if field in stats and not positive_fill_value(stats[field]):
                stats[field] = None
        if self.order_id != "--":
            stats["unconfirmed_order_id"] = self.order_id
        if self.quantity:
            stats["unconfirmed_order_known_fill_qty"] = self.quantity
        if self.average:
            stats["unconfirmed_order_known_avg_price"] = self.average


def record_unknown_order(error):
    scope = order_outcome_scope.get()
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    scope_error = error
    while scope is not None:
        if scope.get("error") is None:
            scope["error"] = scope_error
        if loop is scope["loop"]:
            scope["cancel_event"].set()
        else:
            scope["loop"].call_soon_threadsafe(scope["cancel_event"].set)
        scope = scope.get("parent")
        if scope is not None:
            scope_error = OrderOutcomeUnknown(error.order_id)
    return error


def unknown_order(order_id=None, quantity=None, average=None, *, quantity_in_coin=False):
    return record_unknown_order(OrderOutcomeUnknown(
        order_id, quantity, average, quantity_in_coin=quantity_in_coin,
    ))


def require_confirmed_fill(order_id, quantity, average):
    if fill_is_missing(quantity, average):
        raise FillEvidenceError(order_id, quantity, average)


def explicit_zero_fill(payload):
    if not isinstance(payload, dict) or payload.get("fill_quantity_confirmed") is False:
        return False
    info = payload.get("info")
    source = info if isinstance(info, dict) else payload
    if payload.get("fill_quantity_confirmed") is True:
        source = payload
    zero_found = False
    for key in (
        "executedQty", "cumQty", "cumExecQty", "accFillSz", "baseVolume", "baseVol",
        "filledSize", "filledQty", "filled_qty", "filled_coin", "filled_qty_coin", "filled_qty_driver",
        "filled", "filled_size", "filled_qty_coins", "filled_qty_base", "totalSz", "size_matched",
        "dealSize", "deal_size", "executed_qty", "filledAmount", "filled_amount", "sizeMatched",
    ):
        try:
            if key in source and not isinstance(source[key], bool):
                value = float(source[key])
                if not math.isfinite(value) or value != 0:
                    return False
                zero_found = True
        except (TypeError, ValueError):
            continue
    try:
        if "origSz" in source and "sz" in source:
            size, left = float(source["origSz"]), float(source["sz"])
            return math.isfinite(size) and size > 0 and size == left
        size, left = abs(float(source["size"])), abs(float(source["left"]))
        return math.isfinite(size) and size == left
    except (KeyError, TypeError, ValueError):
        return zero_found


def market_order_status(payload):
    from exchanges.core.status import normalize_runtime_order_status

    raw = str(payload.get("status") or "").strip().upper() if isinstance(payload, dict) else ""
    if raw in {"", "UNKNOWN"}:
        return "UNKNOWN"
    if raw == "RUNNING":
        return "PENDING"
    if raw in {"IOC", "FOK", "STP", "EXPIRED_IN_MATCH", "PARTIALLYFILLEDCANCELED", "PARTIALLYFILLEDCANCELLED"}:
        return "CANCELLED"
    return normalize_runtime_order_status(raw)


def resolve_terminal_fill(order_id, status, quantity, average, *, zero_confirmed=False, quantity_in_coin=False):
    if status in {"FILLED", "CANCELLED", "FAILED"} and not fill_is_missing(quantity, average):
        return quantity, average
    if status in {"CANCELLED", "FAILED"} and zero_confirmed and not quantity and not positive_fill_value(average):
        return 0.0, 0.0
    raise unknown_order(order_id, quantity, average, quantity_in_coin=quantity_in_coin)
