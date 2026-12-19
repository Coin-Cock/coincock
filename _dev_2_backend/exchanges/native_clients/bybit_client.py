from .base import build_unified_symbol, split_symbol
from .bybit_common import BybitClientBase


class BybitNativeClient(BybitClientBase):
    def _resolve_order_symbol(self, raw, symbol):
        if symbol:
            return symbol
        base, quote = split_symbol(raw.get("symbol") or "")
        if base and quote:
            return build_unified_symbol(base, quote, self.market_type)
        return symbol

    def _native_symbol(self, symbol):
        market = self.markets.get(str(symbol or "").strip())
        if market:
            return market["id"]
        base, quote = split_symbol(symbol)
        if base and quote:
            return f"{base}{quote}"
        return str(symbol or "").strip().upper().replace("/", "").replace("_", "").replace(":", "")
