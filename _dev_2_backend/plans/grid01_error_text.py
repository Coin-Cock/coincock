
from main_app.frontend_i18n import frontend_i18n as fi18n
from typing import Tuple


def _split_prefix_and_detail(reason_text: str) -> Tuple[str, str]:
    text = str(reason_text or "").strip()
    if not text:
        return "", ""
    for separator in (fi18n('ui.backend.text.grid01_error_text_split_prefix_and_detail_001'), ":"):
        if separator in text:
            left, right = text.split(separator, 1)
            left = str(left or "").strip()
            right = str(right or "").strip()
            if left and right:
                return left, right
    return "", text


def _normalize_gate_detail(detail_text: str) -> str:
    lower = str(detail_text or "").lower()
    if "too_many_orders" in lower and "limit 100" in lower:
        return fi18n('ui.backend.text.grid01_error_text_normalize_gate_detail_001')
    return str(detail_text or "").strip()


def _normalize_binance_detail(detail_text: str) -> str:
    lower = str(detail_text or "").lower()
    if (
        "code=-2025" in lower
        or "code=- 2025" in lower
        or "reach max open order limit" in lower
    ):
        return fi18n('ui.backend.text.grid01_error_text_normalize_binance_detail_001')
    return str(detail_text or "").strip()


def _normalize_okx_detail(detail_text: str) -> str:
    return str(detail_text or "").strip()


def _normalize_bybit_detail(detail_text: str) -> str:
    return str(detail_text or "").strip()


def _normalize_bitget_detail(detail_text: str) -> str:
    return str(detail_text or "").strip()


def _normalize_hyperliquid_detail(detail_text: str) -> str:
    return str(detail_text or "").strip()


EXCHANGE_NORMALIZERS = {
    "binance": _normalize_binance_detail,
    "gateio": _normalize_gate_detail,
    "okx": _normalize_okx_detail,
    "bybit": _normalize_bybit_detail,
    "bitget": _normalize_bitget_detail,
    "hyperliquid": _normalize_hyperliquid_detail,
}


def normalize_grid01_reason_text(exchange: str, reason_text: str) -> str:
    normalized_exchange = str(exchange or "").strip().lower()
    prefix, detail = _split_prefix_and_detail(reason_text)
    normalizer = EXCHANGE_NORMALIZERS.get(normalized_exchange)
    if callable(normalizer):
        normalized_detail = normalizer(detail or reason_text)
        if normalized_detail:
            return f"{prefix} - {normalized_detail}" if prefix else normalized_detail

    return str(reason_text or "").strip()
