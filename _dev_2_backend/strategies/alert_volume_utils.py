import time
from collections.abc import Sequence
from typing import Optional, Tuple


ALERT_VOLUME_UNIT_BASE = "BASE"
ALERT_VOLUME_UNIT_QUOTE = "QUOTE"
ALERT_VOLUME_UNIT_CONTRACT = "CONTRACT"

ALERT_VOLUME_UNIT_OPTIONS_MAP = {
    ("binance", "SPOT"): (ALERT_VOLUME_UNIT_BASE, ALERT_VOLUME_UNIT_QUOTE),
    ("binance", "FUTURES"): (ALERT_VOLUME_UNIT_BASE, ALERT_VOLUME_UNIT_QUOTE),
    ("okx", "SPOT"): (ALERT_VOLUME_UNIT_BASE, ALERT_VOLUME_UNIT_QUOTE),
    ("okx", "FUTURES"): (ALERT_VOLUME_UNIT_BASE, ALERT_VOLUME_UNIT_QUOTE),
    ("bybit", "SPOT"): (ALERT_VOLUME_UNIT_BASE, ALERT_VOLUME_UNIT_QUOTE),
    ("bybit", "FUTURES"): (ALERT_VOLUME_UNIT_BASE, ALERT_VOLUME_UNIT_QUOTE),
    ("bitget", "SPOT"): (ALERT_VOLUME_UNIT_BASE, ALERT_VOLUME_UNIT_QUOTE),
    ("bitget", "FUTURES"): (ALERT_VOLUME_UNIT_BASE, ALERT_VOLUME_UNIT_QUOTE),
    ("gateio", "SPOT"): (ALERT_VOLUME_UNIT_BASE, ALERT_VOLUME_UNIT_QUOTE),
    ("gateio", "FUTURES"): (ALERT_VOLUME_UNIT_QUOTE, ALERT_VOLUME_UNIT_CONTRACT),
    ("hyperliquid", "SPOT"): (ALERT_VOLUME_UNIT_BASE, ALERT_VOLUME_UNIT_QUOTE),
    ("hyperliquid", "FUTURES"): (ALERT_VOLUME_UNIT_BASE, ALERT_VOLUME_UNIT_QUOTE),
}

ALERT_VOLUME_UNIT_LOCKED_MAP = {
    ("hyperliquid", "SPOT"): ALERT_VOLUME_UNIT_BASE,
    ("hyperliquid", "FUTURES"): ALERT_VOLUME_UNIT_BASE,
}

ALERT_TIMEFRAME_MS_MAP = {
    "1m": 60_000,
    "3m": 180_000,
    "5m": 300_000,
    "15m": 900_000,
    "30m": 1_800_000,
    "1h": 3_600_000,
    "2h": 7_200_000,
    "4h": 14_400_000,
    "6h": 21_600_000,
    "12h": 43_200_000,
    "1d": 86_400_000,
}


def _normalize_exchange_id(exchange_id: Optional[str]) -> str:
    text = str(exchange_id or "").strip().lower()
    if text == "gate":
        return "gateio"
    return text


def _normalize_market_type(market_type: Optional[str]) -> str:
    return str(market_type or "FUTURES").strip().upper() or "FUTURES"


def normalize_alert_volume_timeframe(raw_timeframe: Optional[str]) -> str:
    normalized = str(raw_timeframe or "15m").strip().lower()
    return normalized if normalized in ALERT_TIMEFRAME_MS_MAP else "15m"


def _to_optional_float(value) -> Optional[float]:
    if value in (None, "", "None"):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def get_alert_volume_unit_options(exchange_id: Optional[str], market_type: Optional[str]) -> Tuple[str, str]:
    key = (_normalize_exchange_id(exchange_id), _normalize_market_type(market_type))
    return ALERT_VOLUME_UNIT_OPTIONS_MAP.get(
        key,
        (ALERT_VOLUME_UNIT_BASE, ALERT_VOLUME_UNIT_QUOTE),
    )


def get_alert_locked_volume_unit(exchange_id: Optional[str], market_type: Optional[str]) -> Optional[str]:
    key = (_normalize_exchange_id(exchange_id), _normalize_market_type(market_type))
    return ALERT_VOLUME_UNIT_LOCKED_MAP.get(key)


def normalize_alert_volume_unit(
    exchange_id: Optional[str],
    market_type: Optional[str],
    raw_unit: Optional[str],
) -> str:
    locked_unit = get_alert_locked_volume_unit(exchange_id, market_type)
    if locked_unit:
        return locked_unit

    options = get_alert_volume_unit_options(exchange_id, market_type)
    normalized = str(raw_unit or "").strip().upper()
    return normalized if normalized in options else options[0]


def build_alert_volume_ohlcv_row(
    exchange_id: Optional[str],
    market_type: Optional[str],
    ts,
    open_price,
    high_price,
    low_price,
    close_price,
    *,
    base_volume=None,
    quote_volume=None,
    contract_volume=None,
):
    base_value = _to_optional_float(base_volume)
    quote_value = _to_optional_float(quote_volume)
    contract_value = _to_optional_float(contract_volume)
    volume_by_unit = {
        ALERT_VOLUME_UNIT_BASE: base_value,
        ALERT_VOLUME_UNIT_QUOTE: quote_value,
        ALERT_VOLUME_UNIT_CONTRACT: contract_value,
    }
    default_unit = normalize_alert_volume_unit(exchange_id, market_type, None)
    default_volume = volume_by_unit.get(default_unit)
    if default_volume is None:
        for candidate in get_alert_volume_unit_options(exchange_id, market_type):
            candidate_value = volume_by_unit.get(candidate)
            if candidate_value is not None:
                default_volume = candidate_value
                break
    if default_volume is None:
        default_volume = 0.0

    return [
        int(float(ts or 0)),
        float(open_price or 0.0),
        float(high_price or 0.0),
        float(low_price or 0.0),
        float(close_price or 0.0),
        float(default_volume),
        base_value,
        quote_value,
        contract_value,
    ]


def extract_alert_volume_from_kline(
    exchange_id: Optional[str],
    market_type: Optional[str],
    kline_row: Sequence,
    raw_unit: Optional[str],
) -> Tuple[Optional[float], str]:
    unit = normalize_alert_volume_unit(exchange_id, market_type, raw_unit)
    index_by_unit = {
        ALERT_VOLUME_UNIT_BASE: 6,
        ALERT_VOLUME_UNIT_QUOTE: 7,
        ALERT_VOLUME_UNIT_CONTRACT: 8,
    }
    target_index = index_by_unit[unit]

    if isinstance(kline_row, Sequence):
        if len(kline_row) > target_index:
            target_value = _to_optional_float(kline_row[target_index])
            if target_value is not None:
                return target_value, unit
        if len(kline_row) > 5:
            fallback_value = _to_optional_float(kline_row[5])
            if fallback_value is not None:
                return fallback_value, unit

    return None, unit


def select_alert_closed_kline(
    klines,
    timeframe: Optional[str],
    *,
    now_ms: Optional[float] = None,
):
    rows = [row for row in (klines or []) if isinstance(row, Sequence) and len(row) >= 6]
    if not rows:
        return None

    normalized_timeframe = normalize_alert_volume_timeframe(timeframe)
    timeframe_ms = ALERT_TIMEFRAME_MS_MAP.get(normalized_timeframe)
    if timeframe_ms is None:
        return rows[-2] if len(rows) >= 2 else rows[-1]

    current_ts_ms = float(now_ms if now_ms is not None else time.time() * 1000.0)

    last_row = rows[-1]
    last_open_ts = _to_optional_float(last_row[0])
    if last_open_ts is None:
        return rows[-2] if len(rows) >= 2 else None

    if current_ts_ms >= last_open_ts + timeframe_ms:
        return last_row

    return rows[-2] if len(rows) >= 2 else None
