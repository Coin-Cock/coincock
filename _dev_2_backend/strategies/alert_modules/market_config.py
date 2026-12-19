import re

from exchanges.core.symbol_input import get_supported_market_type_text, normalize_market_type
from main_app.frontend_i18n import frontend_i18n as fi18n

from strategies.alert_modules.constants import (
    ALERT_ALLOWED_PRICE_TYPES,
    ALERT_MARKET_TYPE_FUTURES_ONLY_MODES,
    ALERT_MARKET_TYPE_HIDDEN_MODES,
    ALERT_QUERY_DELAY_RELEVANT_MODES,
    ALERT_SUPPORTED_PRICE_TYPES,
)


def alert_extract_symbols(formula, mode, symbol_param):
    if mode in ['SINGLE', 'AVERAGE', 'FUNDING', 'RSI', 'VOLUME', 'VOLUME_VOLATILITY_SINGLE', 'VOLATILITY_SINGLE']:
        if not symbol_param:
            return []
        s = symbol_param.split('/')[0]
        return [s.upper()]
    if mode == 'VOLATILITY_FORMULA':
        if not formula:
            return []
        matches = re.findall(r'\[([a-zA-Z0-9]+)\]', formula)
        unique_symbols = []
        seen = set()
        for m in matches:
            u = m.upper()
            if u not in seen:
                seen.add(u)
                unique_symbols.append(u)
        return unique_symbols
    return []


def alert_requires_price_subscription(alert_mode):
    return str(alert_mode or '').strip().upper() in ALERT_QUERY_DELAY_RELEVANT_MODES


def alert_resolve_market_type(alert_mode, raw_market_type):
    mode = str(alert_mode or 'SINGLE').strip().upper()
    raw_value = str(raw_market_type or '').strip().upper()
    market_type = normalize_market_type(raw_value)

    if raw_value and not market_type:
        raise ValueError(
            fi18n(
                "ui.backend.text.alert_market_type_invalid_supported",
                {"p0": get_supported_market_type_text()},
            )
        )

    if mode in ALERT_MARKET_TYPE_HIDDEN_MODES:
        return None

    if mode in ALERT_MARKET_TYPE_FUTURES_ONLY_MODES:
        return 'FUTURES'

    if not market_type:
        raise ValueError(fi18n("ui.backend.text.alert_symbol_info_missing_market_type"))

    return market_type


def alert_normalize_price_type(raw_price_type):
    price_type = str(raw_price_type or '').strip().upper()
    if not price_type:
        return 'LAST'
    if price_type in ALERT_SUPPORTED_PRICE_TYPES:
        return price_type
    supported_text = ', '.join(sorted(ALERT_SUPPORTED_PRICE_TYPES))
    raise ValueError(
        fi18n(
            "ui.backend.text.alert_price_type_unsupported",
            {"p0": price_type, "p1": supported_text},
        )
    )


def alert_resolve_price_type(exchange_id, market_type, alert_mode, raw_price_type):
    mode = str(alert_mode or 'SINGLE').strip().upper()
    price_type = alert_normalize_price_type(raw_price_type)
    if mode in {'FUNDING', 'RSI', 'VOLUME', 'VOLUME_VOLATILITY_SINGLE', 'TIMER', 'SCHEDULED_TIME'}:
        return 'LAST'
    allowed = ALERT_ALLOWED_PRICE_TYPES.get(
        (
            str(exchange_id or '').strip().lower(),
            str(market_type or '').strip().upper(),
        ),
        {'LAST'},
    )
    if price_type not in allowed:
        allowed_text = ', '.join(sorted(allowed))
        raise ValueError(
            fi18n(
                "ui.backend.text.alert_price_type_unsupported",
                {"p0": price_type, "p1": allowed_text},
            )
        )
    return price_type
