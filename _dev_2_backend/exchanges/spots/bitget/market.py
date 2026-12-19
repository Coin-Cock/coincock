import json


class SpotBitgetMarketMixin:
    def _build_ws_symbol_lookup(self, symbols):
        lookup = {}
        for symbol in symbols or []:
            ws_symbol = self._to_ws_symbol(symbol)
            if ws_symbol:
                lookup[ws_symbol] = str(symbol or "").upper()
        return lookup

    def get_ws_url(self, symbols):
        if self.is_demo:
            return "wss://ws-urg-t.bitget.com/v2/ws/public"
        return "wss://ws.bitget.com/v2/ws/public"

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
        args = []
        for symbol in symbols or []:
            args.append(
                {
                    "instType": "SPOT",
                    "channel": "ticker",
                    "instId": self._to_ws_symbol(symbol),
                }
            )
        return {"op": "subscribe", "args": args}

    def parse_ws_message(self, msg):
        try:
            data = json.loads(msg)
            if "data" in data and isinstance(data["data"], list):
                updates = []
                for row in data["data"]:
                    symbol = self._from_ws_symbol(row.get("instId"), getattr(self, "_ws_symbol_lookup", {}))
                    prices = {
                        "LAST": float(row.get("lastPr", 0) or 0),
                        "BEST_BID": float(row.get("bidPr", 0) or row.get("bestBid", 0) or row.get("bid", 0) or 0),
                        "BEST_ASK": float(row.get("askPr", 0) or row.get("bestAsk", 0) or row.get("ask", 0) or 0),
                    }
                    prices = {key: value for key, value in prices.items() if value > 0}
                    if symbol and prices:
                        updates.append({"symbol": symbol, "prices": prices})
                if len(updates) == 1:
                    return updates[0]
                if updates:
                    return updates
        except Exception:
            pass
        return None
