"""Total-equity formulas for holdings statistics."""

from typing import Any, Dict, Iterable, List, Optional


ASSET_CLASS_CRYPTO = "CRYPTO"
ASSET_CLASS_PREDICTION_MARKET = "PREDICTION_MARKET"
MARKET_TAG_SPOT = "SPOT"
MARKET_TAG_PERP = "PERP"
STABLECOIN_VALUE_SCOPE_USDC = "usdc"
STABLECOIN_VALUE_SCOPE_USDC_USDT = "usdc_usdt"
STABLECOIN_VALUE_SCOPE_MAINSTREAM = "mainstream_stablecoins"
POSITION_STATS_CUSTOM_SECTION_ID = "__position-stats-custom-section__"
POSITION_STATS_HIDDEN_SMALL_SECTION_ID = "__position-stats-hidden-small-section__"
POSITION_STATS_FIAT_VALUE_SYMBOLS = (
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
)
STABLECOIN_VALUE_SCOPE_SYMBOLS = {
    STABLECOIN_VALUE_SCOPE_USDC: {"USDC", *POSITION_STATS_FIAT_VALUE_SYMBOLS},
    STABLECOIN_VALUE_SCOPE_USDC_USDT: {"USDC", "USDT", *POSITION_STATS_FIAT_VALUE_SYMBOLS},
    STABLECOIN_VALUE_SCOPE_MAINSTREAM: {
        "USDC",
        "USDT",
        "BFUSD",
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
        "USAT",
        "USDH",
        "GHO",
        *POSITION_STATS_FIAT_VALUE_SYMBOLS,
    },
}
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


def _safe_dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _safe_list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def _text(value: Any) -> str:
    return str(value or "").strip()


def _upper(value: Any) -> str:
    return _text(value).upper()


def _number(value: Any) -> Optional[float]:
    if isinstance(value, (int, float)):
        parsed = float(value)
        return parsed if parsed == parsed and parsed not in {float("inf"), float("-inf")} else None
    text = _text(value).replace(",", "").replace(" ", "")
    if text.lower().endswith(("u", "x")):
        text = text[:-1]
    if not text or text == "--":
        return None
    try:
        parsed = float(text)
    except Exception:
        return None
    return parsed if parsed == parsed and parsed not in {float("inf"), float("-inf")} else None


def _is_positive_metric(value: Optional[float]) -> bool:
    return value is not None and value > 0


def _metric_number(item: Dict[str, Any], key: str) -> Optional[float]:
    return _number(_safe_dict(item.get("metrics")).get(key))


def _contribution_number(row: Dict[str, Any], *keys: str) -> Optional[float]:
    for key in keys:
        numeric = _number(row.get(key))
        if numeric is not None:
            return numeric
    return None


def _contribution_pnl_number(row: Dict[str, Any]) -> Optional[float]:
    metrics = _safe_dict(row.get("metrics"))
    numeric = _contribution_number(row, "pnlValue", "pnl", "pnlText")
    return numeric if numeric is not None else _number(metrics.get("pnl"))


def _contribution_exposure_number(row: Dict[str, Any]) -> Optional[float]:
    metrics = _safe_dict(row.get("metrics"))
    numeric = _contribution_number(row, "exposureValue", "exposure", "exposureText")
    return numeric if numeric is not None else _number(metrics.get("exposure"))


def _contribution_leverage_number(row: Dict[str, Any]) -> Optional[float]:
    metrics = _safe_dict(row.get("metrics"))
    numeric = _contribution_number(row, "leverageValue", "leverage", "leverageText")
    return numeric if numeric is not None else _number(metrics.get("leverage"))


def _contribution_margin_number(row: Dict[str, Any]) -> Optional[float]:
    return _contribution_number(row, "marginValue", "margin", "marginText")


def _contribution_avg_price_number(row: Dict[str, Any]) -> Optional[float]:
    return _contribution_number(row, "avgPriceValue", "avgPrice", "avgPriceText")


def _contribution_quantity_number(row: Dict[str, Any]) -> Optional[float]:
    metrics = _safe_dict(row.get("metrics"))
    numeric = _contribution_number(row, "quantityValue", "quantity", "quantityText")
    return numeric if numeric is not None else _number(metrics.get("quantity"))


def _contribution_quantity_abs(row: Dict[str, Any]) -> Optional[float]:
    quantity = _contribution_quantity_number(row)
    return None if quantity is None else abs(quantity)


def _contribution_asset_class(row: Dict[str, Any]) -> str:
    return _upper(row.get("assetClass") or row.get("asset_class"))


def _contribution_market_tag(row: Dict[str, Any]) -> str:
    return _upper(row.get("marketTag") or row.get("market_tag"))


def _has_contribution_price_binding(row: Dict[str, Any]) -> bool:
    return row.get("hasPriceBinding") is True


def _is_spot_or_prediction_net_asset_type(asset_class: str, market_tag: str) -> bool:
    return market_tag == MARKET_TAG_SPOT or asset_class == ASSET_CLASS_PREDICTION_MARKET


def _custom_contribution_net_asset_value(row: Dict[str, Any]) -> float:
    asset_class = _contribution_asset_class(row)
    market_tag = _contribution_market_tag(row)
    leverage = _contribution_leverage_number(row)
    pnl_value = _contribution_pnl_number(row)
    pnl = 0.0 if pnl_value is None else pnl_value
    avg_price = _contribution_avg_price_number(row)
    quantity_abs = _contribution_quantity_abs(row)
    effective_leverage = 1 if _is_spot_or_prediction_net_asset_type(asset_class, market_tag) else leverage

    if _has_contribution_price_binding(row):
        if not (
            _is_positive_metric(avg_price)
            and _is_positive_metric(quantity_abs)
            and _is_positive_metric(effective_leverage)
        ):
            return 0.0
        return (avg_price * quantity_abs) / effective_leverage + pnl

    if _is_positive_metric(avg_price):
        if not (
            _is_positive_metric(quantity_abs)
            and _is_positive_metric(effective_leverage)
        ):
            return 0.0
        return (avg_price * quantity_abs) / effective_leverage + pnl

    return 0.0


def _runtime_contribution_net_asset_value(row: Dict[str, Any]) -> float:
    asset_class = _contribution_asset_class(row)
    market_tag = _contribution_market_tag(row)
    exposure = _contribution_exposure_number(row)
    pnl_value = _contribution_pnl_number(row)
    pnl = 0.0 if pnl_value is None else pnl_value
    margin = _contribution_margin_number(row)
    avg_price = _contribution_avg_price_number(row)
    quantity_abs = _contribution_quantity_abs(row)

    if asset_class == ASSET_CLASS_CRYPTO and market_tag == MARKET_TAG_PERP:
        if margin is not None and margin > 0:
            return margin + pnl
        return 0.0

    if asset_class == ASSET_CLASS_CRYPTO and market_tag == MARKET_TAG_SPOT:
        if _is_positive_metric(exposure):
            return exposure
        if _is_positive_metric(avg_price) and _is_positive_metric(quantity_abs):
            return avg_price * quantity_abs
        return 0.0

    if (
        asset_class == ASSET_CLASS_PREDICTION_MARKET
        and _is_spot_or_prediction_net_asset_type(asset_class, market_tag)
    ):
        return exposure if _is_positive_metric(exposure) else 0.0

    return 0.0


def _normalize_stablecoin_value_scope(value: Any) -> str:
    normalized = _text(value).lower()
    return normalized if normalized in STABLECOIN_VALUE_SCOPE_SYMBOLS else STABLECOIN_VALUE_SCOPE_USDC


def _contribution_market_type(row: Dict[str, Any]) -> str:
    normalized = _upper(row.get("marketTypeLabel") or row.get("marketType") or row.get("market_type"))
    return MARKET_TAG_SPOT if normalized.startswith(MARKET_TAG_SPOT) else normalized


def _contribution_base_symbol(row: Dict[str, Any], stablecoin_value_scope: str) -> str:
    normalized = (
        _upper(row.get("symbolLabel") or row.get("symbol") or row.get("baseSymbol"))
        .replace("-", "")
        .replace("_", "")
        .replace("/", "")
        .replace(" ", "")
    )
    if not normalized:
        return ""
    stablecoin_symbols = STABLECOIN_VALUE_SCOPE_SYMBOLS[_normalize_stablecoin_value_scope(stablecoin_value_scope)]
    if normalized == "BFUSD" or normalized in stablecoin_symbols:
        return normalized
    for quote in POSITION_STATS_VALUE_SYMBOL_QUOTE_SUFFIXES:
        if normalized.endswith(quote) and len(normalized) > len(quote):
            return normalized[: -len(quote)]
    return normalized


def _is_stablecoin_value_contribution(row: Dict[str, Any], stablecoin_value_scope: str) -> bool:
    if _contribution_market_type(row) != MARKET_TAG_SPOT:
        return False
    stablecoin_symbols = STABLECOIN_VALUE_SCOPE_SYMBOLS[_normalize_stablecoin_value_scope(stablecoin_value_scope)]
    return _contribution_base_symbol(row, stablecoin_value_scope) in stablecoin_symbols


def _base_symbol_text(item: Dict[str, Any]) -> str:
    return _upper(item.get("baseSymbol"))


def _is_stablecoin_value_item(item: Dict[str, Any], stablecoin_value_scope: str) -> bool:
    stablecoin_symbols = STABLECOIN_VALUE_SCOPE_SYMBOLS[_normalize_stablecoin_value_scope(stablecoin_value_scope)]
    item_market_tag = _upper(item.get("marketTag"))
    rows = [
        *_safe_list(item.get("runtimeContributionRows")),
        *_safe_list(item.get("customContributionRows")),
    ]
    if rows:
        return all(
            _is_stablecoin_value_contribution(_safe_dict(row), stablecoin_value_scope)
            for row in rows
        )
    return _base_symbol_text(item) in stablecoin_symbols and item_market_tag == MARKET_TAG_SPOT


def _item_net_asset_value(item: Dict[str, Any], stablecoin_value_scope: str) -> float:
    runtime_rows = [_safe_dict(row) for row in _safe_list(item.get("runtimeContributionRows"))]
    custom_rows = [_safe_dict(row) for row in _safe_list(item.get("customContributionRows"))]

    if runtime_rows or custom_rows:
        return sum(_runtime_contribution_net_asset_value(row) for row in runtime_rows) + sum(
            _custom_contribution_net_asset_value(row) for row in custom_rows
        )

    exposure = _metric_number(item, "exposure")
    if exposure is None:
        return 0.0
    if _is_stablecoin_value_item(item, stablecoin_value_scope):
        return abs(exposure)

    asset_class = _upper(item.get("assetClass"))
    market_tag = _upper(item.get("marketTag"))
    if _is_positive_metric(exposure) and (
        asset_class == ASSET_CLASS_PREDICTION_MARKET
        or (asset_class == ASSET_CLASS_CRYPTO and market_tag == MARKET_TAG_SPOT)
    ):
        return abs(exposure)
    return 0.0


def _is_custom_section(section: Dict[str, Any]) -> bool:
    return section.get("isCustomSection") is True or _text(section.get("id")) == POSITION_STATS_CUSTOM_SECTION_ID


def _is_hidden_small_section(section: Dict[str, Any]) -> bool:
    return (
        section.get("isHiddenSmallSection") is True
        or _text(section.get("id")) == POSITION_STATS_HIDDEN_SMALL_SECTION_ID
    )


def calculate_position_stats_total_equity(
    sections: Iterable[Any],
    *,
    stablecoin_value_scope: str = STABLECOIN_VALUE_SCOPE_USDC,
    checked_only: bool = False,
) -> float:
    total = 0.0
    for raw_section in sections or []:
        section = _safe_dict(raw_section)
        if _is_custom_section(section) or _is_hidden_small_section(section):
            continue
        for raw_item in _safe_list(section.get("items")):
            item = _safe_dict(raw_item)
            if checked_only and item.get("checked") is not True:
                continue
            total += _item_net_asset_value(item, stablecoin_value_scope)
    return total
