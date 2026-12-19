"""分段委托按当前市场规则计算固定币量的子单。"""

from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR


class LadderValidationError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def allocate(params, rules):
    low = Decimal(str(params["minPrice"]))
    high = Decimal(str(params["maxPrice"]))
    amount = Decimal(str(params["amount"]))
    step = Decimal(str(rules["step_size"]))
    tick = Decimal(str(rules["tick_size"]))
    if not all(value.is_finite() and value > 0 for value in (low, high, amount, step, tick)) or low > high:
        raise LadderValidationError("invalid_range")
    low = (low / tick).to_integral_value(rounding=ROUND_FLOOR) * tick
    high = (high / tick).to_integral_value(rounding=ROUND_FLOOR) * tick
    if low <= 0 or low > high:
        raise LadderValidationError("invalid_range")
    if params["marketType"] == "PM" and high >= 1:
        raise LadderValidationError("invalid_range")
    exchange = params["exchange"].lower()
    market = params["marketType"]
    step_only = market == "FUTURES" and (params.get("action") == "CLOSE" or exchange in {"okx", "gate", "gateio"})
    minimum = max(step, Decimal(str(rules["min_size"]))) if market == "PM" else step
    if market == "SPOT" and exchange == "okx":
        minimum = max(minimum, Decimal(str(rules["min_size"])))
    elif not step_only:
        notional = Decimal(str(rules["min_notional"]))
        minimum = max(minimum, notional / low)
    minimum = (minimum / step).to_integral_value(rounding=ROUND_CEILING) * step
    quote = params["orderMode"] == "BY_QUOTE"
    # 向下对齐中间价格后，最大仓数可能比端点均价估算稍多；从严格上界往下核验。
    unit_cost = minimum * (low if quote else 1)
    maximum = int((amount / unit_cost).to_integral_value(rounding=ROUND_FLOOR))
    smart = params["isSmartPartition"] is True
    if smart:
        count = min(maximum, 800)
    else:
        raw_count = Decimal(str(params["orderCount"]))
        if not raw_count.is_finite() or raw_count != raw_count.to_integral_value():
            raise LadderValidationError("invalid_count")
        count = int(raw_count)
    if count < 2:
        raise LadderValidationError("amount_too_small" if quote else "quantity_too_small")
    # 等距价格向下对齐的误差不足一个价格步长，先缩小搜索范围。
    if smart and quote:
        lower_mean = max(low, (low + high) / 2 - tick)
        count = min(count, int(amount / (minimum * lower_mean)))
    while count >= 2:
        prices = [((low + (high - low) * i / (count - 1)) / tick).to_integral_value(rounding=ROUND_FLOOR) * tick for i in range(count)]
        divisor = sum(prices) if quote else Decimal(count)
        quantity = ((amount / divisor) / step).to_integral_value(rounding=ROUND_FLOOR) * step
        if quantity >= minimum:
            return [{"index": i, "price": float(price), "quantity": float(quantity)} for i, price in enumerate(prices)]
        if not smart:
            break
        count -= 1
    raise LadderValidationError("amount_too_small" if quote else "quantity_too_small")
