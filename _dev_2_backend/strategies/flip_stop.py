import asyncio
from decimal import Decimal
import math

from exchanges.fill_confirmation import FillEvidenceError, OrderOutcomeUnknown, order_outcome_scope, positive_fill_value
from main_app.frontend_i18n import frontend_i18n as fi18n
from methods.method_fill_completion import FILL_COMPARE_EPSILON


async def run_flip_order_leg(operation, *args, **kwargs):
    scope = {"loop": asyncio.get_running_loop(), "cancel_event": asyncio.Event(), "error": None}
    token = order_outcome_scope.set(scope)
    try:
        result = await operation(*args, **kwargs)
        if scope["error"] is not None:
            raise scope["error"]
        return result
    finally:
        order_outcome_scope.reset(token)


class FlipStopExecution:
    def __init__(self, target_qty, step_size):
        self.target = Decimal(str(target_qty))
        step = Decimal(str(step_size or 0))
        self.tolerance = min(FILL_COMPARE_EPSILON, step / 1000) if step > 0 else FILL_COMPARE_EPSILON
        self.quantity = Decimal(0)
        self.priced_quantity = Decimal(0)
        self.notional = Decimal(0)
        self.order_price = 0.0
        self.identities = set()

    @property
    def remaining(self):
        return max(self.target - self.quantity, Decimal(0))

    @property
    def state(self):
        if self.quantity > 0 and self.remaining <= self.tolerance and self.priced_quantity == self.quantity:
            return "FULL"
        return "PARTIAL" if self.quantity > 0 else "NONE"

    @property
    def average(self):
        return float(self.notional / self.quantity) if self.quantity > 0 and self.priced_quantity == self.quantity else 0.0

    @property
    def identity(self):
        return next(iter(self.identities)) if len(self.identities) == 1 else ""

    def add(self, quantity, average, order_price=0.0, identity=""):
        quantity = Decimal(str(positive_fill_value(quantity)))
        average = positive_fill_value(average)
        self.order_price = self.order_price or positive_fill_value(order_price)
        if quantity <= 0:
            return
        self.quantity += quantity
        if average:
            self.priced_quantity += quantity
            self.notional += quantity * Decimal(str(average))
        self.identities.add(identity)


async def execute_flip_stop_remainder(execution, execute, publish, cancel_event):
    """Once triggered, continue only from the last confirmed final fill."""
    publish(execution)
    while execution.remaining > execution.tolerance and not cancel_event.is_set():
        requested = execution.remaining
        try:
            quantity, average, submitted_qty, _, order_price, identity = await execute(float(requested))
        except FillEvidenceError as exc:
            execution.add(exc.quantity, exc.average)
            publish(execution)
            raise

        if quantity is None or not math.isfinite(quantity) or quantity < 0:
            raise OrderOutcomeUnknown()
        execution.add(quantity, average, order_price, identity)
        publish(execution)
        if quantity > 0 and not positive_fill_value(average):
            raise FillEvidenceError(None, quantity, average)
        if submitted_qty <= 0:
            raise ValueError(fi18n("ui.backend.text.flip_stop_remainder_below_order_size"))
        if execution.remaining <= execution.tolerance or cancel_event.is_set():
            return
        # A confirmed zero fill may be retried, with a pause to avoid flooding the venue.
        if not quantity:
            try:
                await asyncio.wait_for(cancel_event.wait(), timeout=1.0)
            except TimeoutError:
                pass
