from decimal import Decimal, InvalidOperation

from exchanges.fill_confirmation import FillEvidenceError
from exchanges.order_errors import is_order_minimum_rejection
from exchanges.order_outcome import is_confirmed_rejection
from exchanges.quantity import driver_to_coin_quantity_dec


def _decimal(value):
    try:
        number = Decimal(str(value))
        return number if number.is_finite() else Decimal(0)
    except InvalidOperation:
        return Decimal(0)


class ChaseRemainder:
    """Check whether a new passive order can carry the unfilled quantity."""

    def __init__(self, adapter, market_info, action, market_type="FUTURES"):
        self.adapter = adapter
        self.market_info = market_info
        info = market_info or {}
        self.min_size = _decimal(info.get("min_size"))
        notional_applies = market_type == "SPOT" or str(action).upper() != "CLOSE"
        self.min_notional = _decimal(info.get("min_notional")) if notional_applies else Decimal(0)
        self.finished = False

    def below_minimum(self, driver_quantity, price):
        if driver_quantity <= 0:
            return True
        quantity = driver_to_coin_quantity_dec(self.adapter, driver_quantity, self.market_info)
        price = _decimal(price)
        return quantity < self.min_size or (price > 0 and quantity * price < self.min_notional)

    def finish_if_below_minimum(self, driver_quantity, price, filled):
        self.finished = filled > 0 and self.below_minimum(driver_quantity, price)
        return self.finished

    def finish_if_rejected(self, error, filled):
        self.finished = filled > 0 and is_chase_minimum_rejection(error)
        return self.finished


def is_chase_minimum_rejection(error):
    return (
        not isinstance(error, FillEvidenceError)
        and is_order_minimum_rejection(error)
        and is_confirmed_rejection(error)
    )
