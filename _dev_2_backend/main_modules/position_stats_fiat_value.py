"""Position stats fiat value-unit helpers."""

from typing import Any, Dict, Iterable, List, Optional


DEFAULT_SPOT_QUOTE = "USDT"
MARKET_TAG_SPOT = "SPOT"
POSITION_STATS_OWNER_PREFIX = "POSITION_STATS"
STABLECOIN_VALUE_SCOPE_USDC = "usdc"
STABLECOIN_VALUE_SCOPE_USDC_USDT = "usdc_usdt"

POSITION_STATS_FIAT_VALUE_SYMBOLS = {
    "USD",
    "EUR",
    "BRL",
    "TRY",
    "AED",
    "PLN",
    "ARS",
    "AUD",
    "COP",
    "GBP",
    "IDR",
    "KZT",
    "MXN",
    "SGD",
    "UAH",
    "ZAR",
    "JPY",
}

POSITION_STATS_MAINSTREAM_STABLECOIN_SYMBOLS = {
    "USDC", "USDT", "BFUSD", "DAI", "USDS", "USD1", "USDE", "PYUSD", "USDG", "RLUSD",
    "USDD", "U", "TUSD", "FDUSD", "USAT", "USDH", "GHO",
}
POSITION_STATS_ALL_VALUE_UNIT_SYMBOLS = (
    POSITION_STATS_MAINSTREAM_STABLECOIN_SYMBOLS | POSITION_STATS_FIAT_VALUE_SYMBOLS
)

POSITION_STATS_VALUE_SYMBOL_QUOTE_SUFFIXES = (
    "USDT",
    "USDC",
    "USDE",
    "FDUSD",
    "USDH",
    "EUR",
    "USD",
    "BRL",
    "TRY",
    "AED",
    "PLN",
    "ARS",
    "AUD",
    "COP",
    "GBP",
    "IDR",
    "KZT",
    "MXN",
    "SGD",
    "UAH",
    "ZAR",
    "JPY",
)

FIAT_USDT_QUOTE_PAIRS_BY_EXCHANGE = {
    "binance": {
        "USD",
        "BRL",
        "TRY",
        "PLN",
        "ARS",
        "COP",
        "IDR",
        "KZT",
        "MXN",
        "UAH",
        "ZAR",
    },
    "okx": {"USD", "BRL", "TRY", "AED", "AUD", "SGD"},
    "bybit": {"USD", "BRL", "TRY", "AED", "PLN", "GBP"},
    "bitget": {"USD", "BRL"},
}

FIAT_USDT_BASE_PAIRS_BY_EXCHANGE = {
    "binance": {"EUR"},
}

FIAT_BTC_QUOTE_PAIRS_BY_EXCHANGE = {
    "binance": {"JPY"},
}


def _text(value: Any) -> str:
    return str(value or "").strip()


def _upper(value: Any) -> str:
    return _text(value).upper()


def _normalize_stablecoin_value_scope(value: Any) -> str:
    normalized = _text(value).lower()
    if normalized in {STABLECOIN_VALUE_SCOPE_USDC, STABLECOIN_VALUE_SCOPE_USDC_USDT}:
        return normalized
    return "mainstream_stablecoins"


def position_stats_spot_symbol_input(exchange: Any, base_symbol: Any, quote_currency: Any) -> str:
    exchange_id = _text(exchange).lower()
    base = _upper(base_symbol)
    quote = _upper(quote_currency)
    if not base:
        return ""
    if exchange_id == "binance":
        return f"{base}{quote}" if quote else base
    if exchange_id == "hyperliquid":
        return f"{base}/{quote}" if quote else base
    return f"{base}_{quote}" if quote else base


def position_stats_value_unit_symbols_for_scope(scope: Any, mainstream_symbols: Iterable[Any]) -> set[str]:
    normalized = _normalize_stablecoin_value_scope(scope)
    if normalized == STABLECOIN_VALUE_SCOPE_USDC:
        symbols = {"USDC"}
    elif normalized == STABLECOIN_VALUE_SCOPE_USDC_USDT:
        symbols = {"USDC", DEFAULT_SPOT_QUOTE}
    else:
        symbols = {_upper(symbol) for symbol in mainstream_symbols if _upper(symbol)}
    return symbols | POSITION_STATS_FIAT_VALUE_SYMBOLS


def is_position_stats_fiat_symbol(symbol: Any) -> bool:
    return _upper(symbol) in POSITION_STATS_FIAT_VALUE_SYMBOLS


def fiat_value_route(exchange: Any, symbol: Any) -> Dict[str, Any]:
    exchange_id = _text(exchange).lower()
    fiat_symbol = _upper(symbol)
    if fiat_symbol not in POSITION_STATS_FIAT_VALUE_SYMBOLS:
        return {}
    if fiat_symbol in FIAT_USDT_BASE_PAIRS_BY_EXCHANGE.get(exchange_id, set()):
        return {"kind": "usdt_base", "fiat": fiat_symbol}
    if fiat_symbol in FIAT_USDT_QUOTE_PAIRS_BY_EXCHANGE.get(exchange_id, set()):
        return {"kind": "usdt_quote", "fiat": fiat_symbol}
    if fiat_symbol in FIAT_BTC_QUOTE_PAIRS_BY_EXCHANGE.get(exchange_id, set()):
        return {"kind": "btc_quote", "fiat": fiat_symbol}
    return {}


def fiat_route_pairs(route: Dict[str, Any]) -> List[tuple[str, str, str]]:
    kind = _text(route.get("kind"))
    fiat = _upper(route.get("fiat"))
    if not fiat:
        return []
    if kind == "usdt_quote":
        return [("FIAT_USDT_QUOTE", DEFAULT_SPOT_QUOTE, fiat)]
    if kind == "usdt_base":
        return [("FIAT_USDT_BASE", fiat, DEFAULT_SPOT_QUOTE)]
    if kind == "btc_quote":
        return [
            ("FIAT_BTC_QUOTE", "BTC", fiat),
            ("FIAT_BTC_USDT", "BTC", DEFAULT_SPOT_QUOTE),
        ]
    return []


def fiat_exposure_unit_price(route: Dict[str, Any], usdc_usdt_price: Any, route_prices: Dict[str, Any]) -> Optional[float]:
    try:
        usdc_usdt = float(usdc_usdt_price or 0)
    except Exception:
        return None
    if usdc_usdt <= 0:
        return None

    def price_for(route_name: str) -> Optional[float]:
        try:
            price = float(route_prices.get(route_name) or 0)
        except Exception:
            return None
        return price if price > 0 else None

    kind = _text(route.get("kind"))
    if kind == "usdt_quote":
        price = price_for("FIAT_USDT_QUOTE")
        return None if price is None else 1.0 / price / usdc_usdt
    if kind == "usdt_base":
        price = price_for("FIAT_USDT_BASE")
        return None if price is None else price / usdc_usdt
    if kind == "btc_quote":
        btc_quote_price = price_for("FIAT_BTC_QUOTE")
        btc_usdt_price = price_for("FIAT_BTC_USDT")
        if btc_quote_price is None or btc_usdt_price is None:
            return None
        return btc_usdt_price / btc_quote_price / usdc_usdt
    return None


def component_fiat_route_price_key(component: Dict[str, Any], base_symbol: Any, quote_currency: Any) -> str:
    return "|".join(
        [
            _text(component.get("exchange")).lower(),
            _text(component.get("account")),
            MARKET_TAG_SPOT,
            _upper(base_symbol),
            _upper(quote_currency),
            "FIAT_ROUTE",
        ]
    )


def custom_binding_fiat_route_price_key(
    item_id: str,
    binding: Dict[str, Any],
    base_symbol: Any,
    quote_currency: Any,
) -> str:
    return "|".join(
        [
            "custom-fiat",
            _text(item_id),
            _text(binding.get("exchange")).lower(),
            _text(binding.get("account")),
            MARKET_TAG_SPOT,
            _upper(base_symbol),
            _upper(quote_currency),
            "LAST",
            "FIAT_ROUTE",
        ]
    )


def fiat_route_owner_key(
    item_id: str,
    component: Dict[str, Any],
    route_name: Any,
    base_symbol: Any,
    quote_currency: Any,
) -> str:
    return "::".join(
        [
            POSITION_STATS_OWNER_PREFIX,
            _text(item_id),
            _text(component.get("exchange")),
            _text(component.get("account")),
            MARKET_TAG_SPOT,
            _upper(base_symbol),
            _upper(quote_currency),
            _text(route_name),
        ]
    )


def custom_binding_fiat_route_owner_key(
    item_id: str,
    binding: Dict[str, Any],
    route_name: Any,
    base_symbol: Any,
    quote_currency: Any,
) -> str:
    return "::".join(
        [
            POSITION_STATS_OWNER_PREFIX,
            "CUSTOM",
            _text(item_id),
            _text(binding.get("exchange")).lower(),
            _text(binding.get("account")),
            MARKET_TAG_SPOT,
            _upper(base_symbol),
            _upper(quote_currency),
            _text(route_name),
        ]
    )
