from exchanges.quantity import driver_to_coin_quantity
import math
from main_app.frontend_i18n import frontend_i18n as fi18n


def okx_to_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def okx_fill_avg_price(payload):
    if not isinstance(payload, dict):
        return 0.0
    info = payload.get("info") if isinstance(payload.get("info"), dict) else {}
    return okx_to_float(
        payload.get("average")
        or payload.get("avg_price")
        or info.get("avgPx")
        or info.get("fillPx")
        or info.get("avg_px")
        or info.get("fill_px"),
        0.0,
    )


def okx_driver_filled_qty(payload):
    if not isinstance(payload, dict):
        return 0.0

    for key in ("filled_qty_driver", "contract_filled", "filled_driver", "driver_filled_qty"):
        value = okx_to_float(payload.get(key), 0.0)
        if value > 0:
            return value

    for key in ("accFillSz", "fillSz", "fill_sz"):
        value = okx_to_float(payload.get(key), 0.0)
        if value > 0:
            return value

    info = payload.get("info") if isinstance(payload.get("info"), dict) else {}
    for key in ("accFillSz", "fillSz", "fill_sz"):
        value = okx_to_float(info.get(key), 0.0)
        if value > 0:
            return value

    return 0.0


def okx_coin_filled_qty(payload, market_info=None):
    if not isinstance(payload, dict):
        return 0.0

    for key in ("filled_qty_coin", "filled_coin"):
        value = okx_to_float(payload.get(key), 0.0)
        if value > 0:
            return value

    for key in ("filled_qty", "filled", "amount_filled"):
        value = okx_to_float(payload.get(key), 0.0)
        if value > 0:
            return value

    driver_qty = okx_driver_filled_qty(payload)
    if driver_qty > 0:
        return okx_driver_to_coin_qty(driver_qty, market_info)
    return 0.0


def okx_driver_fill_snapshot(payload, market_info=None):
    return okx_driver_filled_qty(payload), okx_fill_avg_price(payload)


def okx_coin_fill_snapshot(payload, market_info=None):
    return okx_coin_filled_qty(payload, market_info), okx_fill_avg_price(payload)


def okx_driver_to_coin_qty(driver_qty, market_info=None):
    if okx_to_float(driver_qty) <= 0:
        return 0.0
    info = market_info or {}
    factor = okx_to_float(info.get("driver_quantity_factor", info.get("contract_size")), 0.0)
    if not math.isfinite(factor) or factor <= 0:
        raise ValueError(fi18n('ui.backend.text.market_get_market_info_006', {'p0': info.get("symbol", "")}))
    return driver_to_coin_quantity(None, driver_qty, market_info)


def okx_fill_rows_driver_snapshot(rows):
    total_qty = 0.0
    total_value = 0.0
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        fill_qty = okx_to_float(row.get("fillSz") or row.get("sz"), 0.0)
        fill_price = okx_to_float(row.get("fillPx") or row.get("px"), 0.0)
        if fill_qty <= 0 or fill_price <= 0:
            continue
        total_qty += fill_qty
        total_value += fill_qty * fill_price
    avg_price = total_value / total_qty if total_qty > 0 and total_value > 0 else 0.0
    return total_qty, avg_price
