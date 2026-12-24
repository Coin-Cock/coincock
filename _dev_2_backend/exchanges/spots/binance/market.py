
from main_app.frontend_i18n import frontend_i18n as fi18n
import asyncio
import json
from market_rules.sources import wrap_adapter_rules

from strategies.alert_volume_utils import build_alert_volume_ohlcv_row


class SpotBinanceMarketMixin:
    rest_price_type = "LAST"

    def get_ws_url(self, symbols, price_env=None):
        streams = []
        for symbol in symbols or []:
            lowered = str(symbol or "").lower()
            if not lowered:
                continue
            streams.append(f"{lowered}@bookTicker")
            streams.append(f"{lowered}@ticker")
        stream_text = "/".join(streams)
        if not stream_text:
            return None
        streams = stream_text
        environment = str(price_env or "").strip().upper()
        if environment in {"DEMO", "LIVE"}:
            _, constants_mod, _, _ = self._sdk()
            base_url = (constants_mod.SPOT_WS_STREAMS_DEMO_URL if environment == "DEMO"
                        else constants_mod.SPOT_WS_STREAMS_PROD_URL)
        else:
            base_url = self._stream_base_url()
        return f"{base_url}/stream?streams={streams}"

    def parse_ws_message(self, msg):
        try:
            data = json.loads(msg)
            if "data" in data:
                payload = data["data"]
                symbol_upper = payload.get("s")
                event_type = str(payload.get("e") or "")
                if symbol_upper and event_type == "24hrTicker":
                    last = float(payload.get("c", 0) or 0)
                    if last > 0:
                        return {"symbol": symbol_upper, "prices": {"LAST": last}}
                bid = float(payload.get("b", 0) or 0)
                ask = float(payload.get("a", 0) or 0)
                if symbol_upper and bid > 0 and ask > 0:
                    mid = (bid + ask) / 2
                    return {
                        "symbol": symbol_upper,
                        "prices": {"BEST_BID": bid, "BEST_ASK": ask, "MID": mid},
                        "cache_price": mid,
                    }
        except Exception:
            pass
        return None

    async def get_rest_price(self, symbol, market_type=None):
        native_symbol = self._native_symbol(symbol) if hasattr(self, "_native_symbol") else symbol
        temp_client = None
        try:
            client = self.client
            if client is None:
                temp_client = self._new_client()
                client = temp_client
            ticker = await self._call_api(client.ticker_price, symbol=native_symbol)
            return float(ticker.get("price") or 0.0)
        except Exception:
            return 0.0
        finally:
            if temp_client:
                try:
                    session = getattr(temp_client, "_session", None)
                    if session and hasattr(session, "close"):
                        await asyncio.to_thread(session.close)
                except Exception:
                    pass

    async def get_price_types(self, symbol):
        price = await self.get_rest_price(symbol)
        prices = {"LAST": price}
        try:
            order_book = await self.fetch_order_book(symbol, limit=5)
            bids = order_book.get("bids") or []
            asks = order_book.get("asks") or []
            prices["BEST_BID"] = float(bids[0][0]) if bids else 0.0
            prices["BEST_ASK"] = float(asks[0][0]) if asks else 0.0
        except Exception:
            pass
        return {key: value for key, value in prices.items() if value > 0}

    @wrap_adapter_rules
    async def get_market_info(self, symbol):
        if not self.client:
            await self.init_client()

        native_symbol = self._native_symbol(symbol) if hasattr(self, "_native_symbol") else symbol
        ex_info = await self._call_api(self.client.exchange_info, symbol=native_symbol)
        symbols = ex_info.get("symbols") or []
        s_info = next((item for item in symbols if item.get("symbol") == native_symbol), None)
        if not s_info:
            raise Exception(f"Binance Spot Symbol Error: {native_symbol}")

        filters = s_info.get("filters", [])
        step_size = next((f.get("stepSize") for f in filters if f.get("filterType") == "LOT_SIZE"), "0")
        tick_size = next((f.get("tickSize") for f in filters if f.get("filterType") == "PRICE_FILTER"), "0")
        trailing_delta_filter = next(
            (f for f in filters if f.get("filterType") == "TRAILING_DELTA"),
            {},
        )

        min_notional_raw = "0"
        for one in filters:
            filter_type = one.get("filterType")
            if filter_type == "MIN_NOTIONAL":
                min_notional_raw = one.get("minNotional", "0")
                break
            if filter_type == "NOTIONAL":
                min_notional_raw = one.get("minNotional", "0")
                break

        return {
            "symbol": s_info["symbol"],
            "base_asset": str(s_info["baseAsset"]).upper(),
            "min_size": float(next((f.get("minQty", "0") for f in filters if f.get("filterType") == "LOT_SIZE"), "0")),
            "step_size": step_size,
            "tick_size": tick_size,
            "min_notional": float(min_notional_raw or 0.0),
            "contract_size": 1.0,
            "driver_step_size": step_size,
            "driver_quantity_factor": "1",
            "driver_unit": fi18n('ui.backend.text.adapter_build_market_info_002'),
            "min_trailing_above_delta": int(trailing_delta_filter.get("minTrailingAboveDelta") or 0),
            "max_trailing_above_delta": int(trailing_delta_filter.get("maxTrailingAboveDelta") or 0),
            "min_trailing_below_delta": int(trailing_delta_filter.get("minTrailingBelowDelta") or 0),
            "max_trailing_below_delta": int(trailing_delta_filter.get("maxTrailingBelowDelta") or 0),
        }

    async def get_mark_price(self, symbol):
        return await self.get_rest_price(symbol)

    async def get_klines(self, symbol, interval, limit):
        if not self.client:
            await self.init_client()
        native_symbol = self._native_symbol(symbol) if hasattr(self, "_native_symbol") else symbol
        rows = await self._call_api(self.client.klines, symbol=native_symbol, interval=interval, limit=limit)
        parsed = []
        for row in rows or []:
            if not isinstance(row, (list, tuple)) or len(row) < 8:
                continue
            parsed.append(
                build_alert_volume_ohlcv_row(
                    "binance",
                    "SPOT",
                    row[0],
                    row[1],
                    row[2],
                    row[3],
                    row[4],
                    base_volume=row[5],
                    quote_volume=row[7],
                )
            )
        return parsed

    async def fetch_order_book(self, symbol, limit=5):
        if not self.client:
            await self.init_client()
        native_symbol = self._native_symbol(symbol) if hasattr(self, "_native_symbol") else symbol
        return await self._call_api(self.client.depth, symbol=native_symbol, limit=limit)
