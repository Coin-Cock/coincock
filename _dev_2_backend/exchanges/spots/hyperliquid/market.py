import json


def _hl_to_float(value):
    try:
        return float(value)
    except Exception:
        return 0.0


class SpotHyperliquidMarketMixin:
    rest_price_type = "MID"

    def get_ws_url(self, symbols):
        if self.is_testnet:
            return "wss://api.hyperliquid-testnet.xyz/ws"
        return "wss://api.hyperliquid.xyz/ws"

    def _to_ws_coin(self, symbol):
        raw = str(symbol or "").strip().upper()
        if not raw:
            return ""
        if ":" in raw:
            _, raw = raw.split(":", 1)
        if "_" in raw:
            base, quote = raw.split("_", 1)
            return f"{base}/{quote}"
        return raw

    def get_ws_subscribe_payload(self, symbols):
        payloads = []
        seen = set()
        for symbol in symbols or []:
            coin = self._to_ws_coin(symbol)
            if not coin or coin in seen:
                continue
            seen.add(coin)
            payloads.append({"method": "subscribe", "subscription": {"type": "trades", "coin": coin}})
            payloads.append(
                {"method": "subscribe", "subscription": {"type": "activeAssetCtx", "coin": coin}}
            )
            payloads.append({"method": "subscribe", "subscription": {"type": "bbo", "coin": coin}})
        return payloads

    def parse_ws_message(self, msg):
        try:
            data = json.loads(msg)
            channel = data.get("channel")
            if channel == "trades":
                updates = []
                for item in data.get("data") or []:
                    coin = self._to_ws_coin(item.get("coin"))
                    price = _hl_to_float(item.get("px"))
                    if coin and price > 0:
                        updates.append({"symbol": coin, "prices": {"LAST": price}})
                if len(updates) == 1:
                    return updates[0]
                if updates:
                    return updates
            if channel in {"activeSpotAssetCtx", "activeAssetCtx"}:
                payload = data.get("data") or {}
                coin = self._to_ws_coin(payload.get("coin"))
                ctx = payload.get("ctx") or {}
                prices = {
                    "MARK": _hl_to_float(ctx.get("markPx")),
                    "MID": _hl_to_float(ctx.get("midPx")),
                }
                prices = {key: value for key, value in prices.items() if value > 0}
                if coin and prices:
                    return {"symbol": coin, "prices": prices}
            if channel == "bbo":
                payload = data.get("data") or {}
                coin = self._to_ws_coin(payload.get("coin"))
                bbo = payload.get("bbo") if isinstance(payload.get("bbo"), list) else []
                bid = _hl_to_float(bbo[0].get("px")) if len(bbo) > 0 and isinstance(bbo[0], dict) else 0.0
                ask = _hl_to_float(bbo[1].get("px")) if len(bbo) > 1 and isinstance(bbo[1], dict) else 0.0
                prices = {
                    "BEST_BID": bid,
                    "BEST_ASK": ask,
                }
                if bid > 0 and ask > 0:
                    prices["MID"] = (bid + ask) / 2
                prices = {key: value for key, value in prices.items() if value > 0}
                if coin and prices:
                    return {"symbol": coin, "prices": prices}
        except Exception:
            pass
        return None
