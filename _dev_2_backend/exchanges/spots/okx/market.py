import json


class SpotOKXMarketMixin:
    def get_ws_url(self, symbols):
        if self.is_testnet:
            return "wss://wspap.okx.com/ws/v5/public?brokerId=9999"
        return "wss://ws.okx.com/ws/v5/public"

    def _to_inst_id(self, symbol):
        base, quote = str(symbol or "").upper().split("_")
        return f"{base}-{quote}"

    def get_ws_subscribe_payload(self, symbols):
        args = []
        for symbol in symbols:
            inst_id = self._to_inst_id(symbol)
            args.append({"channel": "tickers", "instId": inst_id})
            args.append({"channel": "index-tickers", "instId": inst_id})
        return {"op": "subscribe", "args": args}

    def parse_ws_message(self, msg):
        try:
            data = json.loads(msg)
            channel = str((data.get("arg") or {}).get("channel") or "").strip().lower()
            if "data" in data and len(data["data"]) > 0:
                row = data["data"][0]
                inst_id = row.get("instId")
                symbol = str(inst_id or "").replace("-", "_")
                if channel == "tickers":
                    prices = {
                        "LAST": float(row.get("last", 0) or 0),
                        "INDEX": float(row.get("idxPx", 0) or 0),
                        "BEST_BID": float(row.get("bidPx", 0) or 0),
                        "BEST_ASK": float(row.get("askPx", 0) or 0),
                    }
                    prices = {key: value for key, value in prices.items() if value > 0}
                    if symbol and prices:
                        return {"symbol": symbol, "prices": prices}
                if channel == "index-tickers":
                    index_price = float(row.get("idxPx", 0) or 0)
                    if symbol and index_price > 0:
                        return {"symbol": symbol, "prices": {"INDEX": index_price}}
        except Exception:
            pass
        return None
