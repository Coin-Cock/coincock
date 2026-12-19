"""Reconcile cumulative fills for one prediction-market order; limit prices cannot replace actual average fill prices."""

from decimal import Decimal
from exchanges.fill_confirmation import FillEvidenceError, positive_fill_value


def merge_pm_fill(quantity, average, checked_quantity, checked_average):
    """Pair average prices with the same cumulative quantity while preserving Decimal precision."""
    quantity, checked_quantity = Decimal(str(quantity)), Decimal(str(checked_quantity))
    if checked_quantity > quantity:
        return checked_quantity, positive_fill_value(checked_average)
    if checked_quantity == quantity and positive_fill_value(checked_average):
        return quantity, positive_fill_value(checked_average)
    return quantity, positive_fill_value(average)


async def require_pm_fill(order_id, quantity, average, fetch, extract, *, expects_fill=True):
    """Reconcile missing evidence once immediately; zero-fill cancellation does not require an average price."""
    if quantity <= 0 and not expects_fill:
        return quantity, 0.0
    if quantity > 0 and positive_fill_value(average):
        return quantity, average
    try:
        detail = await fetch()
    except Exception:
        detail = None
    if isinstance(detail, dict):
        checked_qty, checked_avg = extract(detail)
        quantity, average = merge_pm_fill(quantity, average, checked_qty, checked_avg)
    if quantity <= 0 or not positive_fill_value(average):
        raise FillEvidenceError(order_id, quantity, average)
    return quantity, average


def fail_pm_fill_task(task, error, *, known_quantity=None):
    error.fail_task(task)
    stats = task.setdefault("realtime_stats", {})
    stats["fill_evidence_error"] = str(error)
    if known_quantity is not None:
        stats["filled_qty"] = float(known_quantity) if error.quantity > 0 else None
        stats.update(filled_price=0.0, avg_price=0.0, real_filled_value=None)
        stats["real_filled"] = None


class PMOrderFillLedger:
    def __init__(self):
        self.quantity = Decimal(0)
        self.value = Decimal(0)
        self.priced_quantity = Decimal(0)

    @property
    def price_ready(self):
        return self.priced_quantity == self.quantity

    def record(self, quantity, average, *, price_coverage=None):
        """Advance cumulative quantity only; equal quantities may correct cost, while older-quantity reports are ignored entirely."""
        quantity = Decimal(str(quantity))
        average = Decimal(str(average))
        if not quantity.is_finite() or quantity < self.quantity:
            return Decimal(0), Decimal(0)
        quantity_delta = quantity - self.quantity
        self.quantity = quantity
        value_delta = Decimal(0)
        coverage = quantity if price_coverage is None else Decimal(str(price_coverage))
        coverage_ready = coverage.is_finite() and coverage == quantity
        if quantity > 0 and average.is_finite() and average > 0 and coverage_ready:
            value = quantity * average
            value_delta = value - self.value
            self.value = value
            self.priced_quantity = quantity
        return quantity_delta, value_delta


async def confirm_pm_fill_price(fetch, apply, ready):
    """Reconcile missing terminal fill evidence once immediately, without waiting or repeated polling."""
    if ready():
        return True
    try:
        detail = await fetch()
    except Exception:
        detail = None
    if detail:
        await apply(detail)
    return ready()
