import json


class BinanceMarketMixin:
    def get_ws_url(self, symbols, price_env=None, ws_route=None):
        stream_list = []
        route = str(ws_route or "").strip().upper()
        for symbol in symbols or []:
            lowered = str(symbol or '').strip().lower()
            if not lowered:
                continue
            if route == "PUBLIC":
                stream_list.append(f"{lowered}@bookTicker")
            elif route == "MARKET":
                stream_list.append(f"{lowered}@ticker")
                stream_list.append(f"{lowered}@markPrice")
            else:
                stream_list.append(f"{lowered}@bookTicker")
                stream_list.append(f"{lowered}@ticker")
                stream_list.append(f"{lowered}@markPrice")
        streams = "/".join(stream_list)
        if not streams:
            return None
        environment = str(price_env or "").strip().upper()
        is_demo = environment == "DEMO" if environment in {"DEMO", "LIVE"} else bool(self.is_testnet)
        base_url = "wss://stream.binancefuture.com" if is_demo else "wss://fstream.binance.com"
        if route == "PUBLIC":
            base_url = f"{base_url}/public"
        elif route == "MARKET":
            base_url = f"{base_url}/market"
        return f"{base_url}/stream?streams={streams}"

    def parse_ws_message(self, msg):
        try:
            data = json.loads(msg)
            if "data" in data:
                payload = data["data"]
                symbol_upper = payload["s"]
                event_type = str(payload.get("e") or "")
                if event_type == "24hrTicker":
                    last = float(payload.get("c", 0) or 0)
                    if last > 0:
                        return {"symbol": symbol_upper, "prices": {"LAST": last}}
                if event_type == "markPriceUpdate":
                    prices = {
                        "MARK": float(payload.get("p", 0) or 0),
                        "INDEX": float(payload.get("i", 0) or 0),
                    }
                    prices = {key: value for key, value in prices.items() if value > 0}
                    if prices:
                        return {"symbol": symbol_upper, "prices": prices}
                bid = float(payload.get("b", 0) or 0)
                ask = float(payload.get("a", 0) or 0)
                if bid > 0 and ask > 0:
                    mid = (bid + ask) / 2
                    return {
                        "symbol": symbol_upper,
                        "prices": {"BEST_BID": bid, "BEST_ASK": ask, "MID": mid},
                        "cache_price": mid,
                    }
        except Exception:
            pass
        return None
