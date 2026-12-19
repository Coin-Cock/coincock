from exchanges.quantity import driver_to_coin_quantity
import math


def fill_units_to_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def fill_units_market_info(contract_size=1.0, market_info=None):
    if isinstance(market_info, dict):
        return market_info
    return {"contract_size": fill_units_to_float(contract_size, 1.0)}


def payload_filled_driver(payload):
    if not isinstance(payload, dict):
        return 0.0

    for key in ("filled_qty_driver", "contract_filled", "filled_driver", "driver_filled_qty"):
        value = fill_units_to_float(payload.get(key), 0.0)
        if value > 0:
            return value

    info = payload.get("info") if isinstance(payload.get("info"), dict) else {}
    for key in (
        "accFillSz",
        "fillSz",
        "fill_sz",
        "filled_size",
        "filledSize",
        "fill_size",
        "fillSize",
        "deal_size",
        "dealSize",
    ):
        value = fill_units_to_float(info.get(key), 0.0)
        if value > 0:
            return abs(value)

    # 只有同时提供有效委托量和未成交量，才能相减；缺失未成交量不代表已经全部成交。
    if info.get("size") is None or info.get("left") is None:
        return 0.0
    try:
        size, left = float(info["size"]), float(info["left"])
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(size) or not math.isfinite(left):
        return 0.0
    return max(abs(size) - abs(left), 0.0)


def payload_filled_coin(payload, contract_size=1.0, market_info=None):
    if not isinstance(payload, dict):
        return 0.0

    for key in ("filled_coin", "filled_qty_coin"):
        value = fill_units_to_float(payload.get(key), 0.0)
        if value > 0:
            return value

    for key in ("filled_qty", "filled", "amount_filled"):
        value = fill_units_to_float(payload.get(key), 0.0)
        if value > 0:
            return value

    driver_qty = payload_filled_driver(payload)
    if driver_qty > 0:
        return driver_to_coin_quantity(None, driver_qty, fill_units_market_info(contract_size, market_info))
    return 0.0


def driver_filled_to_coin(driver_qty, contract_size=1.0, market_info=None):
    return driver_to_coin_quantity(
        None,
        fill_units_to_float(driver_qty, 0.0),
        fill_units_market_info(contract_size, market_info),
    )


def payload_fill_avg_price(payload):
    if not isinstance(payload, dict):
        return 0.0

    for key in ("avg_price", "average"):
        value = fill_units_to_float(payload.get(key), 0.0)
        if value > 0:
            return value

    info = payload.get("info") if isinstance(payload.get("info"), dict) else {}
    for key in ("avgPx", "avgPrice", "fillPx", "fillPrice", "fill_price", "avg_deal_price", "avg_price"):
        value = fill_units_to_float(info.get(key), 0.0)
        if value > 0:
            return value
    return 0.0
