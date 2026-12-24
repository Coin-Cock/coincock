
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.contract_order_rules import require_contract_face_value
import json


class OKXMarketMixin:
    def get_ws_url(self, symbols):
        if self.is_testnet:
            return "wss://wspap.okx.com/ws/v5/public?brokerId=9999"
        return "wss://ws.okx.com/ws/v5/public"

    def _to_inst_id(self, symbol):
        base, quote = str(symbol or "").upper().split("_")
        return f"{base}-{quote}-SWAP"

    def _to_index_inst_id(self, symbol):
        base, quote = str(symbol or "").upper().split("_")
        return f"{base}-{quote}"

    def _from_inst_id(self, inst_id):
        parts = str(inst_id or "").split("-")
        if len(parts) >= 2:
            return f"{parts[0]}_{parts[1]}"
        return inst_id

    def get_ws_subscribe_payload(self, symbols):
        args = []
        for symbol in symbols:
            args.append({"channel": "tickers", "instId": self._to_inst_id(symbol)})
            args.append({"channel": "mark-price", "instId": self._to_inst_id(symbol)})
            args.append({"channel": "index-tickers", "instId": self._to_index_inst_id(symbol)})
        return {"op": "subscribe", "args": args}

    def parse_ws_message(self, msg):
        try:
            data = json.loads(msg)
            channel = str((data.get("arg") or {}).get("channel") or "").strip().lower()
            if "data" in data and len(data["data"]) > 0:
                row = data["data"][0]
                inst_id = row.get("instId")
                symbol = self._from_inst_id(inst_id)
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
                if channel == "mark-price":
                    mark_price = float(row.get("markPx", 0) or 0)
                    if symbol and mark_price > 0:
                        return {"symbol": symbol, "prices": {"MARK": mark_price}}
                if channel == "index-tickers":
                    index_price = float(row.get("idxPx", 0) or 0)
                    if symbol and index_price > 0:
                        return {"symbol": symbol, "prices": {"INDEX": index_price}}
        except Exception:
            pass
        return None

    async def get_rest_price(self, symbol):
        full_symbol = str(symbol).replace("_", "/") + ":USDT"
        client_to_use = self.client
        should_close = False
        if not client_to_use:
            client_to_use = self.build_public_client()
            should_close = True
        try:
            ticker = await client_to_use.fetch_ticker(full_symbol)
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
            full_symbol = str(symbol).replace("_", "/") + ":USDT"
            res = await self.client.fetch_funding_rate(full_symbol)
            return float(res["fundingRate"])
        except Exception:
            return None

    async def get_open_interest(self, symbol):
        if not self.client:
            await self.init_client()
        try:
            full_symbol = str(symbol).replace("_", "/") + ":USDT"
            res = await self.client.fetch_open_interest(full_symbol)
            return float(res.get("openInterestAmount", res.get("openInterestValue", 0.0)))
        except Exception:
            return 0.0

    async def get_klines(self, symbol, interval, limit):
        if not self.client:
            await self.init_client()
        full_symbol = str(symbol).replace("_", "/") + ":USDT"
        return await self.client.fetch_ohlcv(full_symbol, timeframe=interval, limit=limit)

    async def get_market_info(self, symbol_input):
        if not self.client:
            await self.init_client()
        markets = await self.client.load_markets()

        instrument = self.client._native_inst_id(symbol_input)
        market = markets.get(symbol_input) or markets.get(instrument)
        if not market and str(symbol_input).isalnum():
            market = markets.get(f"{str(symbol_input).upper()}/USDT:USDT")
        if not market:
            raise Exception(fi18n('ui.backend.text.market_get_market_info_006', {'p0': str(symbol_input)}))

        min_notional = 0.0
        if "limits" in market and "cost" in market["limits"]:
            min_notional = float(market["limits"]["cost"]["min"] or 0)
        contract_size = require_contract_face_value(market.get("contractSize"))
        return self.build_market_info(
            symbol=market["symbol"],
            step_size=None,
            tick_size=market["precision"]["price"],
            min_notional=min_notional,
            min_size=float((market.get("limits") or {}).get("amount", {}).get("min") or 0) * float(contract_size),
            contract_size=contract_size,
            driver_step_size=market["precision"]["amount"],
            driver_unit=fi18n('ui.backend.text.adapter_build_market_info_001'),
        )

    async def get_mark_price(self, full_symbol):
        if not self.client:
            await self.init_client()
        target_symbol = full_symbol
        if "_" in str(full_symbol) and ":" not in str(full_symbol):
            target_symbol = str(full_symbol).replace("_", "/") + ":USDT"
        ticker = await self.client.fetch_ticker(target_symbol)
        return float(ticker["last"])
