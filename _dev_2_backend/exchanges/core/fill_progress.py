from math import isclose, isfinite

from exchanges.fill_confirmation import resolve_terminal_fill, unknown_order


def add_priced_fill(totals, quantity, price):
    quantity, price = float(quantity or 0), float(price or 0)
    if isfinite(quantity) and isfinite(price) and quantity > 0 and price > 0:
        totals["priced_fill_qty"] = totals.get("priced_fill_qty", 0.0) + quantity
        totals["priced_fill_value"] = totals.get("priced_fill_value", 0.0) + quantity * price


def execution_priced_fill(execution):
    quantity, price = execution
    if getattr(execution, "priced_fill", None) is not None:
        quantity, value = execution.priced_fill
    else:
        quantity, price = float(quantity or 0), float(price or 0)
        value = quantity * price if price > 0 else 0.0
    if isfinite(quantity) and isfinite(value) and quantity > 0 and value > 0:
        return quantity, value
    return 0.0, 0.0


def add_priced_execution(totals, execution):
    quantity, value = execution_priced_fill(execution)
    if quantity > 0:
        totals["priced_fill_qty"] = totals.get("priced_fill_qty", 0.0) + quantity
        totals["priced_fill_value"] = totals.get("priced_fill_value", 0.0) + value
    return quantity, value


def complete_fill_average(quantity, priced_qty, priced_value):
    if 0 < quantity < float("inf") and 0 < priced_value < float("inf") and isclose(quantity, priced_qty, rel_tol=1e-12):
        return priced_value / quantity
    return 0.0


def publish_cumulative_fill(stats, quantity, price):
    quantity, price = float(quantity or 0), float(price or 0)
    if not isfinite(quantity) or quantity <= 0:
        return
    if not isfinite(price) or price <= 0:
        price = 0.0
    previous_qty = float(stats.get("filled_qty") or 0.0)
    previous_price = float(stats.get("filled_price") or 0.0)
    if quantity < previous_qty:
        return
    if quantity == previous_qty and not price:
        price = previous_price
    stats.update(filled_qty=quantity, filled_price=price)
    if price > 0:
        stats.update(priced_fill_qty=quantity, priced_fill_value=quantity * price)
    else:
        stats.setdefault("priced_fill_qty", 0.0)


def publish_fill_progress(stats, quantity, priced_qty, priced_value):
    all_priced = isclose(quantity, priced_qty, rel_tol=1e-12)
    stats.update(
        filled_qty=quantity,
        filled_price=complete_fill_average(quantity, priced_qty, priced_value),
        priced_fill_qty=quantity if all_priced else priced_qty,
        priced_fill_value=priced_value,
    )


class ChaseFillProgress:
    """Keep one priced cumulative snapshot per exchange order."""

    def __init__(self, callback):
        self.callback = callback
        self.orders = {}
        self.quantity = 0.0
        self.value = 0.0
        self.reported = None

    def update(self, total_filled, order_id, quantity, price, value=None):
        if total_filled <= 0:
            return
        value = quantity * price if value is None else value
        old_qty, old_value = self.orders.get(order_id, (0.0, 0.0))
        if isfinite(value) and value > 0 and isfinite(quantity) and quantity > 0 and quantity >= old_qty:
            self.orders[order_id] = (quantity, value)
            self.quantity += quantity - old_qty
            self.value += value - old_value
        snapshot = (total_filled, self.quantity, self.value)
        if callable(self.callback) and snapshot != self.reported:
            self.callback(*snapshot)
            self.reported = snapshot

    def confirm_terminal_order(self, order_id, status, known_quantity, quantity, price, *, zero_confirmed):
        priced_qty, value = self.orders.get(order_id, (0.0, 0.0))
        known_price = value / priced_qty if priced_qty > 0 and priced_qty == known_quantity else 0.0
        if quantity < known_quantity:
            raise unknown_order(order_id, known_quantity, known_price)
        return resolve_terminal_fill(order_id, status, quantity, price or known_price, zero_confirmed=zero_confirmed)

    def average(self, total_filled):
        return complete_fill_average(total_filled, self.quantity, self.value)
