"""BTD parameter validation and reverse-tracking state without exchange connections."""

from decimal import Decimal, InvalidOperation

from main_app.frontend_i18n import frontend_i18n as fi18n


def btd_number(value, field):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(fi18n("strategy.strategy_btd.text.invalid_configuration", {"field": field})) from None
    if not number.is_finite():
        raise ValueError(fi18n("strategy.strategy_btd.text.invalid_configuration", {"field": field}))
    return number


def validate_btd_params(params, *, prediction_market=False):
    def require(valid, field):
        if not valid:
            raise ValueError(fi18n("strategy.strategy_btd.text.invalid_configuration", {"field": field}))

    require(params.get("executionVenue", "LOCAL") == "LOCAL", "executionVenue")
    require(params.get("side") in {"BUY", "SELL"}, "side")
    require(params.get("orderMode") in {"BY_BASE", "BY_QUOTE"}, "orderMode")
    require(btd_number(params.get("amount"), "amount") > 0, "amount")
    activation = btd_number(params.get("activationPrice", 0), "activationPrice")
    require(activation >= 0, "activationPrice")
    if prediction_market:
        require(activation < 1, "activationPrice")
    callback_mode = params.get("callbackMode", "PCT")
    require(callback_mode in {"PCT", "DIST"}, "callbackMode")
    callback_field = "callbackDistance" if callback_mode == "DIST" else "callbackRate"
    callback = btd_number(params.get(callback_field), callback_field)
    require(callback > 0, callback_field)
    if callback_mode == "PCT" and params["side"] == "BUY":
        require(callback < 100, callback_field)
    if callback_mode == "DIST" and prediction_market:
        require(callback < 1, callback_field)
    rsi_mode = params.get("rsiMode", "NONE")
    require(rsi_mode in {"NONE", ">=", "<="}, "rsiMode")
    require(not prediction_market or rsi_mode == "NONE", "rsiMode")
    if rsi_mode != "NONE":
        require(0 <= btd_number(params.get("rsiThreshold"), "rsiThreshold") <= 100, "rsiThreshold")
        require(params.get("rsiTimeframe") in {"1m", "5m", "15m", "1h", "4h", "12h", "1d", "1w"}, "rsiTimeframe")
    method = params.get("executionMethod")
    require(method in ({"MARKET", "DYNAMIC"} if prediction_market else {"MARKET", "CHASE", "DYNAMIC"}), "executionMethod")
    if params.get("marketType") == "FUTURES":
        require(params.get("action") in {"OPEN", "CLOSE"}, "action")


class BTDTracking:
    def __init__(self, params):
        self.highest = params["side"] == "BUY"
        self.activation = btd_number(params.get("activationPrice", 0), "activationPrice")
        self.callback_mode = params.get("callbackMode", "PCT")
        field = "callbackDistance" if self.callback_mode == "DIST" else "callbackRate"
        self.callback = btd_number(params[field], field)
        self.rsi_mode = params.get("rsiMode", "NONE")
        self.rsi_threshold = btd_number(params.get("rsiThreshold", 0), "rsiThreshold") if self.rsi_mode != "NONE" else Decimal(0)
        self.initial = None
        self.waits_for_price = False
        self.activated = False
        self.fired = False
        self.dynamic = params.get("executionMethod") == "DYNAMIC"
        self.extreme = Decimal(0)
        self.trigger = Decimal(0)

    def observe(self, raw_price, *, rsi=None, skip=False):
        price = btd_number(raw_price, "price")
        if price <= 0 or self.fired:
            return False
        if self.initial is None:
            self.initial = price
            self.waits_for_price = self.activation > price if self.highest else 0 < self.activation < price
        if not self.activated:
            if skip:
                self.activated = True
            elif self.rsi_mode != "NONE":
                if rsi is not None:
                    value = btd_number(rsi, "rsi")
                    self.activated = value >= self.rsi_threshold if self.rsi_mode == ">=" else value <= self.rsi_threshold
            elif not self.waits_for_price:
                self.activated = True
            else:
                self.activated = price > self.activation if self.highest else price < self.activation
            if self.activated:
                self.extreme = price
        if not self.activated:
            return False
        self.extreme = max(self.extreme, price) if self.highest else min(self.extreme, price)
        distance = self.callback if self.callback_mode == "DIST" else self.extreme * self.callback / 100
        self.trigger = self.extreme - distance if self.highest else self.extreme + distance
        reached = price <= self.trigger if self.highest else price >= self.trigger
        self.fired = reached and not self.dynamic
        return reached


def can_skip_btd_activation(task, tasks_db):
    if task.get("status") != "WAITING":
        return False, fi18n("ui.backend.text.builtin_activation_not_waiting")
    params = task.get("params", {})
    if params.get("rsiMode", "NONE") != "NONE":
        return True, fi18n("ui.backend.text.builtin_activation_skip_rsi_available")
    if btd_number(params.get("activationPrice", 0), "activationPrice") > 0:
        return True, fi18n("ui.backend.text.builtin_activation_skip_price_available")
    return False, fi18n("ui.backend.text.builtin_activation_none_available")
