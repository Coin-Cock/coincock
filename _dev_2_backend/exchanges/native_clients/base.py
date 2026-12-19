
from main_app.frontend_i18n import frontend_i18n as fi18n
import asyncio
from abc import ABC, abstractmethod
from decimal import Decimal, InvalidOperation
from inspect import iscoroutinefunction

from exchanges.core.auth_failure import guard_native_call
from strategies.order_submission import check_submission_cancelled
from exchanges.order_outcome import guard_order_submission


def to_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return default


def clean_decimal_str(value, default="0"):
    raw = str(value or "").strip()
    if not raw:
        return default
    try:
        dec = Decimal(raw)
    except (InvalidOperation, ValueError, TypeError):
        return default
    normalized = format(dec.normalize(), "f")
    if "." in normalized:
        normalized = normalized.rstrip("0").rstrip(".")
    return normalized or default


def precision_to_step(precision):
    raw = str(precision or "").strip()
    if not raw:
        return "0"
    try:
        dec = Decimal(raw)
    except (InvalidOperation, ValueError, TypeError):
        return "0"
    if dec <= 0:
        return "0"
    normalized = format(dec.normalize(), "f")
    if "." in normalized:
        return normalized.rstrip("0").rstrip(".")
    return normalized


def split_symbol(symbol):
    raw = str(symbol or "").strip().upper()
    if not raw:
        return "", ""
    if ":" in raw:
        raw = raw.split(":", 1)[0]
    if "/" in raw:
        base, quote = raw.split("/", 1)
        return base, quote
    if "_" in raw:
        base, quote = raw.split("_", 1)
        return base, quote
    for quote in ("USDT", "USDC", "USDH", "FDUSD", "BUSD", "USD", "EUR"):
        if raw.endswith(quote) and len(raw) > len(quote):
            return raw[: -len(quote)], quote
    return raw, ""


def build_unified_symbol(base, quote, market_type="swap"):
    base_up = str(base or "").strip().upper()
    quote_up = str(quote or "").strip().upper()
    if not base_up:
        return ""
    if not quote_up:
        return base_up
    if market_type == "spot":
        return f"{base_up}/{quote_up}"
    return f"{base_up}/{quote_up}:{quote_up}"


class BaseNativeClient(ABC):
    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        # Recognize SDK exceptions and returned error data so authentication failures bypass ordinary retries.
        for name, method in list(cls.__dict__.items()):
            if iscoroutinefunction(method):
                if name == "load_markets":
                    from market_rules.sources import wrap_native_markets
                    method = wrap_native_markets(method)
                method = guard_native_call(method)
                if name in {
                    "create_order", "futures_create_order", "create_algo_order",
                    "privatePostTradeOrderAlgo", "place_batch_orders", "create_native_chase",
                    "place_native_trailing_order", "edit_order", "futures_modify_order",
                }:
                    method = guard_order_submission(method)
                setattr(cls, name, method)

    def __init__(self, exchange_id, market_type="swap"):
        self.exchange_id = exchange_id
        self.market_type = market_type
        self.markets = {}
        self._markets_loaded = False
        self._closers = []

    @guard_native_call
    async def _call(self, func, *args, **kwargs):
        check_submission_cancelled()
        return await asyncio.to_thread(func, *args, **kwargs)

    def _register_closer(self, obj):
        if obj is not None:
            self._closers.append(obj)
        return obj

    def _register_market(self, market):
        if not isinstance(market, dict):
            return
        for key in {
            market.get("symbol"),
            market.get("id"),
            str(market.get("symbol") or "").replace("/", "").replace(":", "").replace("_", ""),
            str(market.get("id") or "").replace("/", "").replace(":", "").replace("_", ""),
        }:
            cleaned = str(key or "").strip()
            if cleaned:
                self.markets[cleaned] = market

    def market(self, symbol):
        raw = str(symbol or "").strip()
        if not raw:
            raise Exception(f"{self.exchange_id} Symbol Error: {symbol}")
        candidates = [
            raw,
            raw.upper(),
            raw.replace("/", "").replace(":", "").replace("_", ""),
            raw.upper().replace("/", "").replace(":", "").replace("_", ""),
        ]
        for key in candidates:
            market = self.markets.get(key)
            if market:
                return market
        raise Exception(f"{self.exchange_id} Symbol Error: {symbol}")

    def _normalize_positive_number_text(self, value, *, field_name=fi18n('ui.backend.text.base_normalize_positive_number_text_001')):
        label = str(field_name or fi18n('ui.backend.text.base_normalize_positive_number_text_001')).strip() or fi18n('ui.backend.text.base_normalize_positive_number_text_001')
        exchange_label = str(self.exchange_id or fi18n('ui.backend.text.base_normalize_positive_number_text_002')).strip().upper() or fi18n('ui.backend.text.base_normalize_positive_number_text_002')
        raw = str(value or "").strip()
        if not raw:
            raise Exception(fi18n('ui.backend.text.base_normalize_positive_number_text_003', {'p0': str(exchange_label), 'p1': str(label)}))
        try:
            dec = Decimal(raw)
        except (InvalidOperation, ValueError, TypeError):
            raise Exception(fi18n('ui.backend.text.base_normalize_positive_number_text_004', {'p0': str(exchange_label), 'p1': str(label)}))
        if dec <= 0:
            raise Exception(fi18n('ui.backend.text.base_normalize_positive_number_text_005', {'p0': str(exchange_label), 'p1': str(label)}))
        normalized = format(dec.normalize(), "f")
        if "." in normalized:
            normalized = normalized.rstrip("0").rstrip(".")
        return dec, normalized or "0"

    def _normalize_positive_integer_text(self, value, *, field_name=fi18n('ui.backend.text.base_normalize_positive_number_text_001')):
        label = str(field_name or fi18n('ui.backend.text.base_normalize_positive_number_text_001')).strip() or fi18n('ui.backend.text.base_normalize_positive_number_text_001')
        exchange_label = str(self.exchange_id or fi18n('ui.backend.text.base_normalize_positive_number_text_002')).strip().upper() or fi18n('ui.backend.text.base_normalize_positive_number_text_002')
        dec, _ = self._normalize_positive_number_text(value, field_name=label)
        if dec != dec.to_integral_value():
            raise Exception(fi18n('ui.backend.text.base_normalize_positive_integer_text_001', {'p0': str(exchange_label), 'p1': str(label)}))
        int_value = int(dec)
        return int_value, str(int_value)

    def _is_nonfatal_leverage_message(self, raw_message):
        text = str(raw_message or "").strip().lower()
        if not text:
            return False
        markers = (
            "set leverage has not been modified",
            "leverage has not been modified",
            "leverage not modified",
            "not modified",
            "same leverage",
            "same as current",
            "equal to the current",
            "no need to change",
            "unchanged",
        )
        return any(marker in text for marker in markers)

    @abstractmethod
    async def load_markets(self):
        raise NotImplementedError

    async def close(self):
        while self._closers:
            closer = self._closers.pop()
            try:
                close_fn = getattr(closer, "close", None)
                if close_fn:
                    await self._call(close_fn)
            except Exception:
                pass
