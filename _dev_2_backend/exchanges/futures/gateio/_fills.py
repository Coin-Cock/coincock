from exchanges.quantity import driver_to_coin_quantity


def gate_to_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def gate_fill_avg_price(order):
    if not isinstance(order, dict):
        return 0.0
    info = order.get("info") if isinstance(order.get("info"), dict) else {}
    return gate_to_float(
        info.get("fill_price")
        or info.get("avg_deal_price")
        or info.get("avg_price"),
        0.0,
    )


def gate_driver_filled_qty(order):
    if not isinstance(order, dict):
        return 0.0

    for key in ("filled_qty_driver", "contract_filled"):
        value = gate_to_float(order.get(key), 0.0)
        if value > 0:
            return value

    info = order.get("info") if isinstance(order.get("info"), dict) else {}
    size = gate_to_float(info.get("size"), None)
    left = gate_to_float(info.get("left"), None)
    if size is not None and left is not None:
        return max(abs(size) - abs(left), 0.0)

    for key in (
        "filled_size",
        "filledSize",
        "fill_size",
        "fillSize",
        "deal_size",
        "dealSize",
        "filled_qty",
        "filledQty",
    ):
        value = gate_to_float(info.get(key), 0.0)
        if value > 0:
            return abs(value)
    return 0.0


def gate_driver_fill_snapshot(order, market_info=None):
    return gate_driver_filled_qty(order), gate_fill_avg_price(order)


def gate_coin_fill_snapshot(order, market_info=None):
    driver_qty = gate_driver_filled_qty(order)
    if driver_qty > 0:
        return driver_to_coin_quantity(None, driver_qty, market_info), gate_fill_avg_price(order)
    return 0.0, gate_fill_avg_price(order)


def gate_driver_to_coin_qty(driver_qty, market_info=None):
    return driver_to_coin_quantity(None, driver_qty, market_info)
