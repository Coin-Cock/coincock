from decimal import Decimal

from main_app.frontend_i18n import frontend_i18n


def validate_price_volatility_unit(unit):
    if unit not in {"PERCENT", "USD"}:
        raise ValueError(frontend_i18n("strategy.strategy_alert.text.price_volatility_unit_required"))


def price_volatility_amplitude(high, low, base, unit):
    if unit == "USD":
        return float(Decimal(str(high)) - Decimal(str(low)))
    return (high - low) / base * 100 if base > 0 else 0
