import json
import time


class SpotGateIOMarketMixin:
    def get_ws_url(self, symbols):
        return "wss://api.gateio.ws/ws/v4/"

    def get_ws_subscribe_payload(self, symbols):
        return {
            "time": int(time.time()),
            "channel": "spot.tickers",
            "event": "subscribe",
            "payload": symbols,
        }

    def parse_ws_message(self, msg):
        try:
            data = json.loads(msg)
            if data.get("event") == "update" and "result" in data:
                results = data["result"]
                updates = []
                rows = results if isinstance(results, list) else [results]
                for row in rows:
                    symbol = row.get("currency_pair")
                    prices = {
                        "LAST": float(row.get("last", 0) or 0),
                        "BEST_BID": float(row.get("highest_bid", 0) or row.get("bid", 0) or 0),
                        "BEST_ASK": float(row.get("lowest_ask", 0) or row.get("ask", 0) or 0),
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
