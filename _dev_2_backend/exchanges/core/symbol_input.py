from typing import Any, Dict


HYPERLIQUID_MAINNET_DEX = "mainnet"
SUPPORTED_MARKET_TYPES = (
    "FUTURES",
    "SPOT",
)
SUPPORTED_MARKET_TYPE_SET = set(SUPPORTED_MARKET_TYPES)
# Common quote currencies
# Frontend shortcuts use these units; manually entered quotes remain subject to exchange validation.
SUPPORTED_QUOTE_CURRENCIES = (
    "USDT",
    "USDC",
    "DAI",
    "USDS",
    "USD1",
    "USDE",
    "PYUSD",
    "USDG",
    "RLUSD",
    "USDD",
    "U",
    "TUSD",
    "FDUSD",
    "USDY",
    "USDF",
    "GHO",
    "USD0",
    "USDAI",
    "USDGO",
    "FRAX",
    "USAT",
    "GUSD",
    "AUSD",
    "DUSD",
    "USDH",
    "YUSD",
    "XUSD",
    "USDQ",
    "USDR",
    # HIP-3 testnet quote.
    "USDEEE",
    "TGUSD",
)
SUPPORTED_QUOTE_CURRENCY_SET = set(SUPPORTED_QUOTE_CURRENCIES)


def normalize_exchange_id(raw: Any) -> str:
    return str(raw or "").strip().lower()


def normalize_market_type(raw: Any) -> str:
    text = str(raw or "").strip().upper()
    if not text:
        return ""
    return text if text in SUPPORTED_MARKET_TYPE_SET else ""


def get_supported_market_type_text() -> str:
    return " / ".join(SUPPORTED_MARKET_TYPES)


def normalize_symbol_base(raw: Any) -> str:
    text = str(raw or "").strip().upper()
    if not text:
        return ""
    if ":" in text:
        left, right = text.split(":", 1)
        text = (
            left
            if any(separator in left for separator in ("/", "_", "-"))
            or right.strip().upper() in SUPPORTED_QUOTE_CURRENCY_SET
            else right
        )
    if "/" in text:
        text = text.split("/", 1)[0]
    if "_" in text:
        text = text.split("_", 1)[0]
    return text.strip().upper()


def normalize_quote_currency(raw: Any) -> str:
    text = str(raw or "").strip().upper()
    return text


def get_supported_quote_currency_text() -> str:
    return " / ".join(SUPPORTED_QUOTE_CURRENCIES)


def normalize_hyperliquid_dex_type(raw: Any, default: str = HYPERLIQUID_MAINNET_DEX) -> str:
    text = str(raw or "").strip().lower()
    return text or str(default or HYPERLIQUID_MAINNET_DEX).strip().lower()


def normalize_exchange_symbol_identity(
    exchange_id: Any,
    base_symbol: Any,
    quote_currency: Any,
    *,
    hyperliquid_dex_type: Any = None,
) -> Dict[str, str]:
    exchange = normalize_exchange_id(exchange_id)
    base = normalize_symbol_base(base_symbol)
    quote = normalize_quote_currency(quote_currency)
    dex_type = ""
    if exchange == "hyperliquid":
        dex_type = normalize_hyperliquid_dex_type(hyperliquid_dex_type, default="")
    return {
        "exchange": exchange,
        "symbol": base,
        "quote_currency": quote,
        "hyperliquid_dex_type": dex_type,
    }


def build_exchange_symbol_input(
    exchange_id: Any,
    base_symbol: Any,
    quote_currency: Any,
    *,
    hyperliquid_dex_type: Any = None,
    market_type: Any = None,
) -> str:
    identity = normalize_exchange_symbol_identity(
        exchange_id,
        base_symbol,
        quote_currency,
        hyperliquid_dex_type=hyperliquid_dex_type,
    )
    exchange = identity["exchange"]
    base = identity["symbol"]
    quote = identity["quote_currency"]
    normalized_market_type = normalize_market_type(market_type)
    if not base:
        return ""

    if exchange == "binance":
        return f"{base}{quote}" if quote else base

    if exchange == "hyperliquid":
        if normalized_market_type == "SPOT":
            return f"{base}/{quote}" if quote else base
        core = f"{base}_{quote}" if quote else base
        dex_type = identity["hyperliquid_dex_type"]
        if dex_type and dex_type != HYPERLIQUID_MAINNET_DEX:
            return f"{dex_type}:{core}"
        return core

    return f"{base}_{quote}" if quote else base


def build_position_cache_key(
    exchange_id: Any,
    market_type: Any,
    base_symbol: Any,
    quote_currency: Any,
    *,
    hyperliquid_dex_type: Any = None,
) -> str:
    identity = normalize_exchange_symbol_identity(
        exchange_id,
        base_symbol,
        quote_currency,
        hyperliquid_dex_type=hyperliquid_dex_type,
    )
    exchange = identity["exchange"]
    market = normalize_market_type(market_type)
    base = identity["symbol"]
    quote = identity["quote_currency"]
    if not market or not base:
        return ""

    # Aggregate spot holdings by base currency, independently of quote pairs.
    core = base if market == "SPOT" else f"{base}_{quote}"
    if market != "SPOT" and not quote:
        return ""
    if exchange == "hyperliquid":
        dex_type = identity["hyperliquid_dex_type"]
        if dex_type and dex_type != HYPERLIQUID_MAINNET_DEX:
            core = f"{dex_type}:{core}"
    return f"{market}|{core}"


def build_position_cache_bucket_key(exchange_id: Any, account_name: Any, market_type: Any) -> str:
    exchange = normalize_exchange_id(exchange_id)
    account = str(account_name or "").strip()
    market = normalize_market_type(market_type)
    if not exchange or not account or not market:
        return ""
    return f"{exchange}_{account}_{market}"
