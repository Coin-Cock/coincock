
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.contract_order_rules import require_contract_face_value
import json
import time


class GateIOMarketMixin:
    def get_ws_url(self, symbols):
        if self.is_testnet:
            return "wss://ws-testnet.gate.com/v4/ws/futures/usdt"
        return "wss://fx-ws.gateio.ws/v4/ws/usdt"

    def get_ws_subscribe_payload(self, symbols):
        return {
            "time": int(time.time()),
            "channel": "futures.tickers",
            "event": "subscribe",
            "payload": symbols,
        }

    def parse_ws_message(self, msg):
        try:
            data = json.loads(msg)
            if data.get("event") == "update" and "result" in data:
                results = data["result"]
                updates = []
                if isinstance(results, list):
                    for result in results:
                        ticker = self._extract_ticker(result)
                        if ticker:
                            updates.append(ticker)
                elif isinstance(results, dict):
                    ticker = self._extract_ticker(results)
                    if ticker:
                        updates.append(ticker)
                return updates
        except Exception:
            pass
        return None

    def _extract_ticker(self, result):
        symbol = result.get("contract")
        prices = {
            "LAST": float(result.get("last", 0) or 0),
            "MARK": float(result.get("mark_price", 0) or 0),
            "INDEX": float(result.get("index_price", 0) or 0),
            "BEST_BID": float(result.get("highest_bid", 0) or result.get("bid", 0) or 0),
            "BEST_ASK": float(result.get("lowest_ask", 0) or result.get("ask", 0) or 0),
        }
        prices = {key: value for key, value in prices.items() if value > 0}
        if symbol and prices:
            return {"symbol": symbol, "prices": prices}
        return None

    async def get_rest_price(self, symbol):
        client_to_use = self.client
        should_close = False
        if not client_to_use:
            client_to_use = self.build_public_client()
            should_close = True
        try:
            ticker = await client_to_use.fetch_ticker(symbol)
            return float(ticker["last"])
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
            response = await self.client.fetch_funding_rate(symbol)
            return float(response["fundingRate"])
        except Exception:
            return None

    async def get_open_interest(self, symbol):
        if not self.client:
            await self.init_client()
        try:
            response = await self.client.fetch_open_interest(symbol)
            return float(response.get("openInterestAmount", response.get("openInterestValue", 0.0)))
        except Exception:
            return 0.0

    async def get_klines(self, symbol, interval, limit):
        if not self.client:
            await self.init_client()
        return await self.client.fetch_ohlcv(symbol, timeframe=interval, limit=limit)

    async def get_market_info(self, symbol_input):
        if not self.client:
            await self.init_client()
        markets = await self.client.load_markets()
        id_to_market = {market["id"]: market for market in markets.values()}

        target_market = markets.get(symbol_input) or id_to_market.get(symbol_input)
        if not target_market:
            parts = str(symbol_input or "").split("_")
            if len(parts) == 2:
                base, quote = parts
                for market in markets.values():
                    if market.get("base") == base and market.get("quote") == quote and (
                        market.get("swap") or market.get("future")
                    ):
                        target_market = market
                        break

        if not target_market:
            raise Exception(fi18n('ui.backend.text.market_get_market_info_003', {'p0': str(symbol_input)}))

        contract_size = require_contract_face_value(target_market.get("contractSize"))
        raw_min = target_market.get("limits", {}).get("amount", {}).get("min")
        min_notional = 0.0
        if "limits" in target_market and "cost" in target_market["limits"]:
            min_notional = float(target_market["limits"]["cost"]["min"] or 0)

        driver_step_size = target_market.get("precision", {}).get("amount")
        if driver_step_size in [None, ""]:
            driver_step_size = raw_min if raw_min else "1"

        return self.build_market_info(
            symbol=target_market["symbol"],
            step_size=None,
            tick_size=target_market.get("precision", {}).get("price", 0),
            min_notional=min_notional,
            min_size=float(raw_min or 0) * float(contract_size),
            contract_size=contract_size,
            driver_step_size=driver_step_size,
            driver_unit=fi18n('ui.backend.text.adapter_build_market_info_001'),
        )

    async def get_mark_price(self, full_symbol):
        if not self.client:
            await self.init_client()
        ticker = await self.client.fetch_ticker(full_symbol)
        return float(ticker["last"])
