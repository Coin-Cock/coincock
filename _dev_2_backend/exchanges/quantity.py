
from main_app.frontend_i18n import frontend_i18n as fi18n
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR


def _to_decimal(value, default="0"):
    try:
        if isinstance(value, Decimal):
            return value
        text = str(default if value in [None, ""] else value).strip()
        if not text:
            text = str(default)
        return Decimal(text)
    except Exception:
        return Decimal(str(default))


def _decimal_text(value, default="0"):
    dec = _to_decimal(value, default)
    text = format(dec, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _market_driver_factor_dec(market_info=None):
    info = market_info or {}
    raw = info.get("driver_quantity_factor")
    if raw in [None, ""]:
        raw = info.get("contract_size")
    factor = _to_decimal(raw, "1")
    if factor <= 0:
        factor = Decimal("1")
    return factor


def _market_driver_step_dec(market_info=None):
    info = market_info or {}
    raw = info.get("driver_step_size")
    if raw in [None, ""]:
        raw = info.get("step_size")
    return _to_decimal(raw, "0")


def _market_coin_step_dec(market_info=None):
    info = market_info or {}
    raw = info.get("step_size")
    if raw in [None, ""]:
        raw = info.get("driver_step_size")
    return _to_decimal(raw, "0")


def _round_to_step(quantity_dec, step_dec, round_mode="floor"):
    quantity_dec = _to_decimal(quantity_dec, "0")
    step_dec = _to_decimal(step_dec, "0")
    if quantity_dec <= 0:
        return Decimal("0")
    if step_dec <= 0:
        return quantity_dec
    units = quantity_dec / step_dec
    rounding = ROUND_CEILING if str(round_mode or "").lower() == "ceil" else ROUND_FLOOR
    units = units.to_integral_value(rounding=rounding)
    if units <= 0:
        return Decimal("0")
    return units * step_dec


def get_step_size(market_info=None):
    return _decimal_text(_market_coin_step_dec(market_info))


def get_driver_step_size(adapter, market_info=None):
    if adapter and hasattr(adapter, "get_driver_step_size"):
        return str(adapter.get_driver_step_size(market_info))
    return _decimal_text(_market_driver_step_dec(market_info))


def get_driver_unit(adapter, market_info=None):
    info = market_info or {}
    if info.get("driver_unit"):
        return str(info.get("driver_unit"))
    factor = _market_driver_factor_dec(info)
    return fi18n('ui.backend.text.adapter_build_market_info_001') if factor != Decimal("1") else fi18n('ui.backend.text.adapter_build_market_info_002')


def get_contract_size(market_info=None):
    return float(_market_driver_factor_dec(market_info))


def coin_to_driver_quantity_dec(adapter, coin_quantity, market_info=None, round_mode="floor"):
    if adapter and hasattr(adapter, "coin_to_driver_quantity"):
        return _to_decimal(
            adapter.coin_to_driver_quantity(
                coin_quantity,
                market_info=market_info,
                round_mode=round_mode,
            ),
            "0",
        )
    qty_dec = _to_decimal(coin_quantity, "0")
    if qty_dec <= 0:
        return Decimal("0")
    factor_dec = _market_driver_factor_dec(market_info)
    driver_qty_dec = qty_dec / factor_dec
    return _round_to_step(driver_qty_dec, _market_driver_step_dec(market_info), round_mode=round_mode)


def coin_to_driver_quantity(adapter, coin_quantity, market_info=None, round_mode="floor"):
    return float(
        coin_to_driver_quantity_dec(
            adapter,
            coin_quantity,
            market_info=market_info,
            round_mode=round_mode,
        )
    )


def driver_to_coin_quantity_dec(adapter, driver_quantity, market_info=None):
    if adapter and hasattr(adapter, "driver_to_coin_quantity"):
        return _to_decimal(adapter.driver_to_coin_quantity(driver_quantity, market_info=market_info), "0")
    qty_dec = _to_decimal(driver_quantity, "0")
    if qty_dec <= 0:
        return Decimal("0")
    return qty_dec * _market_driver_factor_dec(market_info)


def driver_to_coin_quantity(adapter, driver_quantity, market_info=None):
    return float(driver_to_coin_quantity_dec(adapter, driver_quantity, market_info=market_info))


def adjust_coin_quantity_dec(adapter, coin_quantity, market_info=None, round_mode="floor"):
    driver_qty = coin_to_driver_quantity_dec(
        adapter,
        coin_quantity,
        market_info=market_info,
        round_mode=round_mode,
    )
    return driver_to_coin_quantity_dec(adapter, driver_qty, market_info=market_info)


def adjust_coin_quantity(adapter, coin_quantity, market_info=None, round_mode="floor"):
    return float(
        adjust_coin_quantity_dec(
            adapter,
            coin_quantity,
            market_info=market_info,
            round_mode=round_mode,
        )
    )


def is_valid_coin_quantity(adapter, coin_quantity, market_info=None):
    return coin_to_driver_quantity(adapter, coin_quantity, market_info=market_info, round_mode="floor") > 0
