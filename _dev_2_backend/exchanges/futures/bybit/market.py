
from main_app.frontend_i18n import frontend_i18n as fi18n
import json


class BybitMarketMixin:
    def get_ws_url(self, symbols):
        return "wss://stream.bybit.com/v5/public/linear"

    def _to_ws_symbol(self, symbol):
        return self._bybit_ws_native_symbols[symbol]

    def _from_ws_symbol(self, ws_symbol):
        return self._bybit_ws_internal_symbols.get(ws_symbol)

    async def get_ws_subscribe_payload(self, symbols):
        client = self.client or self.build_public_client()
        try:
            await client.load_markets()
            markets = {symbol: client.market(symbol) for symbol in symbols}
            self._bybit_ws_native_symbols = {symbol: market["id"] for symbol, market in markets.items()}
            self._bybit_ws_internal_symbols = {
                market["id"]: f"{market['base']}_{market['quote']}" for market in markets.values()
            }
        finally:
            if client is not self.client:
                await client.close()
        args = [f"tickers.{self._to_ws_symbol(s)}" for s in symbols]
        return {"op": "subscribe", "args": args}

    def parse_ws_message(self, msg):
        try:
            data = json.loads(msg)
            if "data" in data and "topic" in data:
                topic = data["topic"]
                if topic.startswith("tickers."):
                    payload = data["data"]
                    raw_sym = payload.get("symbol")
                    internal_sym = self._from_ws_symbol(raw_sym)
                    prices = {
                        "LAST": float(payload.get("lastPrice", 0) or 0),
                        "MARK": float(payload.get("markPrice", 0) or 0),
                        "INDEX": float(payload.get("indexPrice", 0) or 0),
                        "BEST_BID": float(payload.get("bid1Price", 0) or 0),
                        "BEST_ASK": float(payload.get("ask1Price", 0) or 0),
                    }
                    prices = {key: value for key, value in prices.items() if value > 0}
                    if internal_sym and prices:
                        return {"symbol": internal_sym, "prices": prices}
        except Exception:
            pass
        return None

    async def get_rest_price(self, symbol):
        client_to_use = self.client
        should_close = False
        if not client_to_use:
            client_to_use = self.build_public_client()
            should_close = True

        try:
            ticker = await client_to_use.fetch_ticker(symbol)
            return float(ticker["last"] or 0)
        except Exception:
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
            res = await self.client.fetch_funding_rate(symbol)
            return float(res["fundingRate"])
        except Exception:
            return None

    async def get_open_interest(self, symbol):
        if not self.client:
            await self.init_client()
        try:
            res = await self.client.fetch_open_interest(symbol)
            return float(res.get("openInterestAmount", res.get("openInterestValue", 0.0)))
        except Exception:
            return 0.0

    async def get_klines(self, symbol, interval, limit):
        if not self.client:
            await self.init_client()
        try:
            return await self.client.fetch_ohlcv(symbol, timeframe=interval, limit=limit)
        except Exception:
            return []

    async def get_market_info(self, symbol_input):
        if not self.client:
            await self.init_client()
        try:
            await self.client.load_markets()
        except Exception:
            raise Exception("Bybit load_markets failed")

        target_market = self.client.market(symbol_input)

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
        return float(ticker["info"].get("markPrice") or 0)
