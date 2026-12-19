"""Fee-rate settings."""

from main_app.log_text import log_message
import json
from copy import deepcopy
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Dict, List

from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
FEE_RATE_SETTINGS_PATH = DATA_DIR / "fee_rate_settings.json"
FEE_RATE_MARKET_KEYS = ("futures", "spot", "prediction")
FEE_RATE_MARKET_LABELS = {
    "futures": fi18n('ui.backend.text.module_fee_rate_settings_text_001'),
    "spot": fi18n('ui.backend.text.module_fee_rate_settings_text_002'),
    "prediction": fi18n('ui.backend.text.module_fee_rate_settings_text_003'),
}
FEE_RATE_SIDE_KEYS = ("maker", "taker")

FEE_RATE_ROWS_DEFAULT = [
    {
        "id": "binance_usdt",
        "exchange_id": "binance",
        "exchange_label": "Binance",
        "settle_label": "USDT",
        "futures": {"maker": "0.020", "taker": "0.050"},
        "spot": {"maker": "0.100", "taker": "0.100"},
    },
    {
        "id": "binance_usdc",
        "exchange_id": "binance",
        "exchange_label": "Binance",
        "settle_label": "USDC",
        "futures": {"maker": "0.000", "taker": "0.040"},
        "spot": {"maker": "0.095", "taker": "0.100"},
    },
    {
        "id": "okx_usdt",
        "exchange_id": "okx",
        "exchange_label": "OKX",
        "settle_label": "USDT",
        "futures": {"maker": "0.020", "taker": "0.050"},
        "spot": {"maker": "0.080", "taker": "0.100"},
    },
    {
        "id": "bybit_usdt",
        "exchange_id": "bybit",
        "exchange_label": "Bybit",
        "settle_label": "USDT",
        "futures": {"maker": "0.020", "taker": "0.055"},
        "spot": {"maker": "0.100", "taker": "0.100"},
    },
    {
        "id": "bybit_usdc",
        "exchange_id": "bybit",
        "exchange_label": "Bybit",
        "settle_label": "USDC",
        "futures": {"maker": "0.020", "taker": "0.055"},
    },
    {
        "id": "bitget_usdt",
        "exchange_id": "bitget",
        "exchange_label": "Bitget",
        "settle_label": "USDT",
        "futures": {"maker": "0.020", "taker": "0.060"},
        "spot": {"maker": "0.100", "taker": "0.100"},
    },
    {
        "id": "gateio_usdt",
        "exchange_id": "gateio",
        "exchange_label": "Gate.io",
        "settle_label": "USDT",
        "futures": {"maker": "0.020", "taker": "0.050"},
        "spot": {"maker": "0.100", "taker": "0.100"},
    },
    {
        "id": "hyperliquid_all",
        "exchange_id": "hyperliquid",
        "exchange_label": "Hyperliquid",
        "settle_label": "ALL",
        "futures": {"maker": "0.015", "taker": "0.045"},
        "spot": {"maker": "0.040", "taker": "0.070"},
    },
    {
        "id": "polymarket_usdc",
        "exchange_id": "polymarket",
        "exchange_label": "Polymarket",
        "settle_label": "USDC",
        "prediction": {"maker": "0", "taker": "1.25"},
    },
    {
        "id": "hyperliquid_prediction_usdc",
        "exchange_id": "hyperliquid",
        "exchange_label": "Hyperliquid",
        "settle_label": "USDC",
        "prediction": {"maker": "0", "taker": "0"},
    },
]


def _ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _canonical_percent_text(value: Any) -> str:
    text = str(value or "").strip().replace("%", "")
    if text == "":
        raise ValueError(fi18n("ui.backend.text.fee_rate_required"))
    try:
        decimal_value = Decimal(text)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(fi18n("ui.backend.text.fee_rate_must_be_number")) from exc
    return format(decimal_value.normalize(), "f") if decimal_value != decimal_value.to_integral() else format(decimal_value, "f")


def _normalize_percent_for_store(value: Any) -> str:
    text = str(value or "").strip().replace("%", "")
    _canonical_percent_text(text)
    return text


def _format_percent_for_log(value: Any) -> str:
    canonical = _canonical_percent_text(value)
    if "." in canonical:
        canonical = canonical.rstrip("0").rstrip(".")
    return f"{canonical}%"


def _default_rows() -> List[Dict[str, Any]]:
    return deepcopy(FEE_RATE_ROWS_DEFAULT)


def _default_row_map() -> Dict[str, Dict[str, Any]]:
    return {str(item["id"]): deepcopy(item) for item in FEE_RATE_ROWS_DEFAULT}


def _normalize_row(raw: Dict[str, Any], default_row: Dict[str, Any]) -> Dict[str, Any]:
    row_id = str(default_row.get("id") or "").strip()
    exchange_id = str(default_row.get("exchange_id") or "").strip()
    exchange_label = str(default_row.get("exchange_label") or "").strip()
    settle_label = str(default_row.get("settle_label") or "").strip().upper()
    normalized_row = {
        "id": row_id,
        "exchange_id": exchange_id,
        "exchange_label": exchange_label,
        "settle_label": settle_label,
    }
    for market_key in FEE_RATE_MARKET_KEYS:
        default_market = default_row.get(market_key)
        if not isinstance(default_market, dict):
            continue
        raw_market = raw.get(market_key) if isinstance(raw, dict) else {}
        if not isinstance(raw_market, dict):
            raw_market = {}
        normalized_row[market_key] = {
            side_key: _normalize_percent_for_store(
                raw_market.get(side_key, default_market[side_key])
            )
            for side_key in FEE_RATE_SIDE_KEYS
        }
    return normalized_row


def _normalize_rows(rows: Any) -> List[Dict[str, Any]]:
    default_map = _default_row_map()
    input_map = {}
    if isinstance(rows, list):
        for item in rows:
            if not isinstance(item, dict):
                continue
            item_id = str(item.get("id") or "").strip()
            if item_id and item_id not in input_map:
                input_map[item_id] = item
    normalized = []
    for default_row in FEE_RATE_ROWS_DEFAULT:
        row_id = str(default_row["id"])
        normalized.append(_normalize_row(input_map.get(row_id, {}), default_row))
    return normalized


def _build_payload(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    normalized_rows = _normalize_rows(rows)
    return {
        "rows": normalized_rows,
        "default_rows": _normalize_rows(_default_rows()),
    }


def _write_state(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    _ensure_data_dir()
    payload = _build_payload(rows)
    FEE_RATE_SETTINGS_PATH.write_text(
        json.dumps({"rows": payload["rows"]}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return payload


def _log_row_changes(previous_rows: List[Dict[str, Any]], next_rows: List[Dict[str, Any]]) -> None:
    previous_map = {str(item.get("id") or ""): item for item in (previous_rows or []) if isinstance(item, dict)}
    for next_row in next_rows or []:
        row_id = str(next_row.get("id") or "")
        previous_row = previous_map.get(row_id) or {}
        exchange_label = str(next_row.get("exchange_label") or "").strip()
        settle_label = str(next_row.get("settle_label") or "").strip().upper()
        for market_key, market_label in FEE_RATE_MARKET_LABELS.items():
            previous_market = previous_row.get(market_key) if isinstance(previous_row, dict) else {}
            next_market = next_row.get(market_key) if isinstance(next_row, dict) else {}
            if not isinstance(next_market, dict):
                continue
            if not isinstance(previous_market, dict):
                previous_market = {}
            for side_key in FEE_RATE_SIDE_KEYS:
                previous_value = previous_market.get(side_key, "")
                next_value = next_market.get(side_key, "")
                if _canonical_percent_text(previous_value or "0") == _canonical_percent_text(next_value or "0"):
                    continue
                dlog(
                    "SETTINGS",
                    log_message(
                        'main_modules_module_fee_rate_settings.log_row_changes_01',
                        f"{exchange_label}",
                        f"{settle_label}",
                        f"{market_label}",
                        f"{side_key}",
                        f"{_format_percent_for_log(previous_value or '0')}",
                        f"{_format_percent_for_log(next_value)}",
                    ),
                )


def build_default_payload() -> Dict[str, Any]:
    return _build_payload(_default_rows())


def build_response() -> Dict[str, Any]:
    if not FEE_RATE_SETTINGS_PATH.exists():
        return _write_state(_default_rows())
    try:
        parsed = json.loads(FEE_RATE_SETTINGS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return _write_state(_default_rows())
    return _build_payload(parsed.get("rows"))


def save_settings(rows: Any) -> Dict[str, Any]:
    previous = build_response()
    next_payload = _write_state(rows)
    _log_row_changes(previous.get("rows"), next_payload.get("rows"))
    return next_payload


def reset_settings() -> Dict[str, Any]:
    previous = build_response()
    next_payload = _write_state(_default_rows())
    _log_row_changes(previous.get("rows"), next_payload.get("rows"))
    return next_payload
