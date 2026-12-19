import json


class SpotBybitMarketMixin:
    def _build_ws_symbol_lookup(self, symbols):
        lookup = {}
        for symbol in symbols or []:
            ws_symbol = self._to_ws_symbol(symbol)
            if ws_symbol:
                lookup[ws_symbol] = str(symbol or "").upper()
        return lookup

    def get_ws_url(self, symbols):
        if self.is_demo:
            return "wss://stream-testnet.bybit.com/v5/public/spot"
        return "wss://stream.bybit.com/v5/public/spot"

    def _to_ws_symbol(self, symbol):
        return str(symbol or "").replace("_", "").upper()

    def _from_ws_symbol(self, symbol, symbol_lookup=None):
        raw = str(symbol or "").strip().upper()
        if symbol_lookup and raw in symbol_lookup:
            return symbol_lookup[raw]
        if raw.endswith("USDT"):
            return f"{raw[:-4]}_USDT"
        return raw

    def get_ws_subscribe_payload(self, symbols):
        self._ws_symbol_lookup = self._build_ws_symbol_lookup(symbols)
        args = [f"tickers.{self._to_ws_symbol(symbol)}" for symbol in symbols or []]
        return {"op": "subscribe", "args": args}

    def parse_ws_message(self, msg):
        try:
            data = json.loads(msg)
            if "data" in data and "topic" in data:
                topic = str(data.get("topic") or "")
                if topic.startswith("tickers."):
                    payload = data.get("data") or {}
                    symbol = self._from_ws_symbol(payload.get("symbol"), getattr(self, "_ws_symbol_lookup", {}))
                    prices = {
                        "LAST": float(payload.get("lastPrice", 0) or 0),
                        "BEST_BID": float(payload.get("bid1Price", 0) or 0),
                        "BEST_ASK": float(payload.get("ask1Price", 0) or 0),
                    }
                    prices = {key: value for key, value in prices.items() if value > 0}
                    if symbol and prices:
                        return {"symbol": symbol, "prices": prices}
        except Exception:
            pass
        return None
