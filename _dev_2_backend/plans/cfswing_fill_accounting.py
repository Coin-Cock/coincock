from decimal import Decimal, InvalidOperation


ZERO = Decimal("0")


def positive_fill_number(value):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return ZERO
    return number if number.is_finite() and number > 0 else ZERO


def read_child_fill(child, *, wick_step=None):
    """Return the executed quantity and the subset with a confirmed cost."""
    stats = child.get("realtime_stats") or {}
    prefix = f"{wick_step}_" if wick_step else ""
    quantity = positive_fill_number(stats.get(f"{prefix}filled_qty"))
    price = positive_fill_number(stats.get(f"{prefix}filled_price"))
    if f"{prefix}priced_fill_qty" in stats:
        quantity = max(quantity, positive_fill_number(stats.get(f"{prefix}reported_fill_qty")))
        priced_qty = positive_fill_number(stats[f"{prefix}priced_fill_qty"])
        value = positive_fill_number(stats.get(f"{prefix}priced_fill_value"))
        if priced_qty and value:
            if abs(quantity - priced_qty) <= max(quantity, priced_qty) * Decimal("1e-12"):
                priced_qty = quantity
            return max(quantity, priced_qty), priced_qty, value
        return quantity, ZERO, ZERO
    if quantity and price:
        return quantity, quantity, quantity * price
    return quantity, ZERO, ZERO


class CfSwingSlotFills:
    def __init__(self, realized_pnl, is_long):
        self.entry_qty = self.close_qty = ZERO
        self.priced_entry_qty = self.priced_close_qty = ZERO
        self.entry_value = self.close_value = ZERO
        self.realized_pnl = realized_pnl
        self.is_long = is_long

    @property
    def entry_avg(self):
        return self.entry_value / self.priced_entry_qty if self.priced_entry_qty else ZERO

    @property
    def close_avg(self):
        return self.close_value / self.priced_close_qty if self.priced_close_qty else ZERO

    @property
    def priced_net_qty(self):
        return max(ZERO, self.priced_entry_qty - self.priced_close_qty)

    @property
    def has_unpriced_entry(self):
        return self.entry_qty != self.priced_entry_qty

    def add_entry(self, fill):
        quantity, priced_qty, value = fill
        self.entry_qty += quantity
        self.priced_entry_qty += priced_qty
        self.entry_value += value

    def add_close(self, fill):
        quantity, priced_qty, value = fill
        matched_qty = min(priced_qty, self.priced_net_qty)
        if matched_qty:
            price_delta = value / priced_qty - self.entry_avg
            self.realized_pnl += (price_delta if self.is_long else -price_delta) * matched_qty
        self.close_qty += quantity
        self.priced_close_qty += priced_qty
        self.close_value += value
