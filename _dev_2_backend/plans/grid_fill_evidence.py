"""GRID01 和 GRID02 的累计成交确认规则。"""

import math

from exchanges.fill_confirmation import FillEvidenceError, positive_fill_value

FINAL_GRID_ORDER_STATUSES = {"FILLED", "CANCELLED", "FAILED"}


def grid_quantity_reported(value):
    try:
        quantity = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(quantity) and quantity >= 0


def grid_fill_pair(previous, status, quantity, average):
    previous_qty = positive_fill_value(previous.get("filled_coin"))
    previous_average = positive_fill_value(previous.get("avg_price"))
    quantity = positive_fill_value(quantity)
    average = positive_fill_value(average)
    if status == "FILLED" and not quantity:
        return previous_qty, 0.0
    if quantity < previous_qty:
        if status in FINAL_GRID_ORDER_STATUSES:
            return previous_qty, 0.0
        return previous_qty, previous_average
    if quantity == previous_qty and not average:
        average = previous_average
    return quantity, average


def grid_terminal_fill_missing(snapshot):
    quantity = positive_fill_value(snapshot.get("filled_coin"))
    average = positive_fill_value(snapshot.get("avg_price"))
    status = snapshot.get("status")
    return (
        (status == "FILLED" and not quantity)
        or (status in FINAL_GRID_ORDER_STATUSES and (
            snapshot.get("quantity_reported") is False or bool(quantity) != bool(average)
        ))
    )


def grid_terminal_fill_error(order, snapshot):
    reported_qty = snapshot.get("filled_coin") if snapshot.get("quantity_reported") is not False else None
    return str(FillEvidenceError(order.get("order_id"), reported_qty, snapshot.get("avg_price")))


def reconcile_grid_snapshot(order, snapshot, *, rest_sync_generation=None):
    """Merge cumulative evidence without pairing a price with a different quantity."""
    previous = order.get("reconciled_snapshot") or {}
    status = snapshot["status"]
    if status not in FINAL_GRID_ORDER_STATUSES and status != "PENDING":
        if grid_terminal_fill_missing(previous):
            return previous
        return snapshot

    quantity = positive_fill_value(snapshot.get("filled_coin"))
    previous_quantity = positive_fill_value(previous.get("filled_coin"))
    if previous.get("status") in FINAL_GRID_ORDER_STATUSES:
        if status == "PENDING":
            if quantity <= previous_quantity:
                return previous
            # An increased open-order quantity calls the earlier terminal report into question.
            snapshot = {**previous, "filled_coin": quantity, "avg_price": 0.0}
            order["reconciled_snapshot"] = snapshot
            return snapshot
        if quantity < previous_quantity:
            return previous
        if previous["status"] == "FILLED" and quantity == previous_quantity and not grid_terminal_fill_missing(previous):
            snapshot = {**snapshot, "status": "FILLED"}

    if quantity < previous_quantity:
        if status == "PENDING":
            return previous
        snapshot = {
            **snapshot, "filled_coin": previous_quantity, "avg_price": previous["avg_price"],
            "quantity_reported": False,
        }
    else:
        filled_coin, avg_price = grid_fill_pair(previous, snapshot["status"], quantity, snapshot.get("avg_price"))
        snapshot = {**snapshot, "filled_coin": filled_coin, "avg_price": avg_price}
    order["reconciled_snapshot"] = snapshot
    if rest_sync_generation is not None and not grid_terminal_fill_missing(snapshot):
        order["ws_reconciled_generation"] = rest_sync_generation
    return snapshot
