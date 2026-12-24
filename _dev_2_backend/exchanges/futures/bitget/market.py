
from main_app.frontend_i18n import frontend_i18n as fi18n
import json


class BitgetMarketMixin:
    def get_ws_url(self, symbols):
        if self.is_testnet:
            return "wss://ws-urg-t.bitget.com/v2/ws/public"
        return "wss://ws.bitget.com/v2/ws/public"

    def _to_ws_symbol(self, symbol):
        return str(symbol or "").replace("_", "").upper()

    def _from_ws_symbol(self, ws_symbol):
        if str(ws_symbol or "").endswith("USDT"):
            base = str(ws_symbol)[:-4]
            return f"{base}_USDT"
        return ws_symbol

    def get_ws_subscribe_payload(self, symbols):
        args = []
        for one_symbol in symbols:
            args.append(
                {
                    "instType": "USDT-FUTURES",
                    "channel": "ticker",
                    "instId": self._to_ws_symbol(one_symbol),
                }
            )
        return {"op": "subscribe", "args": args}

    def parse_ws_message(self, msg):
        try:
            data = json.loads(msg)
            if "data" in data and isinstance(data["data"], list):
                updates = []
                for item in data["data"]:
                    inst_id = item.get("instId")
                    prices = {
                        "LAST": float(item.get("lastPr", 0) or 0),
                        "MARK": float(item.get("markPrice", 0) or item.get("markPr", 0) or 0),
                        "INDEX": float(item.get("indexPrice", 0) or item.get("indexPr", 0) or 0),
                        "BEST_BID": float(item.get("bidPr", 0) or item.get("bestBid", 0) or item.get("bid", 0) or 0),
                        "BEST_ASK": float(item.get("askPr", 0) or item.get("bestAsk", 0) or item.get("ask", 0) or 0),
                    }
                    prices = {key: value for key, value in prices.items() if value > 0}
                    if inst_id and prices:
                        updates.append({"symbol": self._from_ws_symbol(inst_id), "prices": prices})
                if len(updates) == 1:
                    return updates[0]
                if len(updates) > 1:
                    return updates
        except Exception:
            pass
        return None

    async def get_rest_price(self, symbol):
        client_to_use = self.client
        should_close = False
        if not client_to_use:
            client_to_use = self.build_public_client()
            should_close = True

        candidates = [
            str(symbol or "").replace("_", "/") + ":USDT",
            str(symbol or "").replace("_", "") + "USDT",
            symbol,
        ]
        try:
            for one_symbol in candidates:
                try:
                    ticker = await client_to_use.fetch_ticker(one_symbol)
                    price = float(ticker["last"])
                    if price > 0:
                        return price
                except Exception:
                    continue
            return 0.0
        finally:
            if should_close:
                try:
                    await client_to_use.close()
                except Exception:
                    pass

    async def get_funding_rate(self, symbol):
        if not self.client:
            await self.init_client()
        try:
            full_symbol = str(symbol or "").replace("_", "/") + ":USDT"
            response = await self.client.fetch_funding_rate(full_symbol)
            return float(response["fundingRate"])
        except Exception:
            return None

    async def get_open_interest(self, symbol):
        if not self.client:
            await self.init_client()
        try:
            full_symbol = str(symbol or "").replace("_", "/") + ":USDT"
            response = await self.client.fetch_open_interest(full_symbol)
            return float(response.get("openInterestAmount", response.get("openInterestValue", 0.0)))
        except Exception:
            return 0.0

    async def get_klines(self, symbol, interval, limit):
        if not self.client:
            await self.init_client()
        try:
            full_symbol = str(symbol or "").replace("_", "/") + ":USDT"
            return await self.client.fetch_ohlcv(full_symbol, timeframe=interval, limit=limit)
        except Exception:
            return []

    async def get_market_info(self, symbol_input):
        if not self.client:
            await self.init_client()
        try:
            markets = await self.client.load_markets()
        except Exception:
            raise Exception("Bitget load_markets failed")

        target_market = markets.get(symbol_input)
        if not target_market:
            target_market = markets.get(str(symbol_input or "").replace("_", "/") + ":USDT")

        if not target_market:
            base = str(symbol_input or "").split("_")[0]
            for _, market in markets.items():
                market_base = market["base"]
                is_sim_match = self.is_testnet and market_base == f"S{base}"
                if (market_base == base or is_sim_match) and market["quote"] == "USDT" and market["linear"]:
                    target_market = market
                    break

        if not target_market:
            raise Exception(fi18n('ui.backend.text.market_get_market_info_001', {'p0': str(symbol_input)}))

        min_notional = 0.0
        if "limits" in target_market and "cost" in target_market["limits"]:
            min_notional = float(target_market["limits"]["cost"]["min"] or 0)

        return self.build_market_info(
            symbol=target_market["symbol"],
            step_size=target_market["precision"]["amount"],
            tick_size=target_market["precision"]["price"],
            min_notional=min_notional,
            min_size=(target_market.get("limits") or {}).get("amount", {}).get("min") or 0,
            contract_size=1.0,
            driver_step_size=target_market["precision"]["amount"],
            driver_unit=fi18n('ui.backend.text.adapter_build_market_info_002'),
        )

    async def get_mark_price(self, full_symbol):
        if not self.client:
            await self.init_client()
        ticker = await self.client.fetch_ticker(full_symbol)
        return float(ticker["last"])
