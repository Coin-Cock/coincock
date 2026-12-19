
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.core import BaseNativeSDKAdapter, extract_execution_identity, normalize_runtime_order_status
from exchanges.core.symbol_input import build_position_cache_key
from exchanges.futures.position_metrics import build_empty_position_cache_row, merge_directional_position_margin
from exchanges.native_clients.base import split_symbol, to_float


def _extract_order_fill_snapshot(order):
    if not isinstance(order, dict):
        return 0.0, 0.0
    info = order.get("info") if isinstance(order.get("info"), dict) else {}
    filled_qty = to_float(order.get("filled"), 0.0)
    if filled_qty <= 0:
        for key in (
            "executedQty",
            "cumExecQty",
            "cumFilledQty",
            "filledQty",
            "baseVolume",
            "accFillSz",
            "fillSz",
        ):
            filled_qty = to_float(info.get(key), 0.0)
            if filled_qty > 0:
                break

    avg_price = to_float(order.get("average"), 0.0)
    if avg_price <= 0:
        for key in ("avgPrice", "avgPx", "priceAvg", "fillPrice", "fill_price"):
            avg_price = to_float(info.get(key), 0.0)
            if avg_price > 0:
                break

    if avg_price <= 0 and filled_qty > 0:
        cost_val = to_float(
            order.get("cost")
            or info.get("cumQuote")
            or info.get("cumExecValue")
            or info.get("quoteVolume")
            or info.get("cummulativeQuoteQty"),
            0.0,
        )
        if cost_val > 0:
            avg_price = cost_val / filled_qty

    return filled_qty, avg_price


class BaseFuturesSDKAdapter(BaseNativeSDKAdapter):
    market_type = "swap"

    async def _ensure_client(self):
        if not self.client:
            await self.init_client()
        return self.client

    async def _ensure_markets(self, client=None):
        client = client or await self._ensure_client()
        await client.load_markets()
        return client

    async def _resolve_market(self, symbol_input, client=None):
        client = await self._ensure_markets(client=client)
        return client.market(symbol_input)

    def _contracts_to_coin(self, contracts, contract_size):
        return to_float(contracts, 0.0) * max(to_float(contract_size, 1.0), 1e-12)

    async def get_rest_price(self, symbol):
        temp_client = None
        client = self.client
        try:
            if client is None:
                temp_client = self.build_public_client()
                client = temp_client
            await client.load_markets()
            ticker = await client.fetch_ticker(symbol)
            return to_float(ticker.get("last") or ticker.get("close"), 0.0)
        except Exception:
            return 0.0
        finally:
            if temp_client:
                try:
                    await temp_client.close()
                except Exception:
                    pass

    async def get_price_types(self, symbol):
        temp_client = None
        client = self.client
        try:
            if client is None:
                temp_client = self.build_public_client()
                client = temp_client
            await client.load_markets()
            if hasattr(client, "fetch_price_types"):
                result = await client.fetch_price_types(symbol)
                if isinstance(result, dict) and result:
                    return result
            ticker = await client.fetch_ticker(symbol)
            last_price = to_float(ticker.get("last") or ticker.get("close"), 0.0)
            prices = {
                self.rest_price_type: last_price,
                "BEST_BID": to_float(ticker.get("bid"), 0.0),
                "BEST_ASK": to_float(ticker.get("ask"), 0.0),
            }
            return {key: value for key, value in prices.items() if value > 0}
        except Exception:
            return {}
        finally:
            if temp_client:
                try:
                    await temp_client.close()
                except Exception:
                    pass

    async def get_funding_rate(self, symbol):
        client = await self._ensure_client()
        await client.load_markets()
        try:
            data = await client.fetch_funding_rate(symbol)
            return float(data["fundingRate"])
        except Exception:
            return None

    async def get_open_interest(self, symbol):
        client = await self._ensure_client()
        await client.load_markets()
        try:
            data = await client.fetch_open_interest(symbol)
            return to_float(data.get("openInterestAmount") or data.get("openInterestValue"), 0.0)
        except Exception:
            return 0.0

    async def get_klines(self, symbol, interval, limit):
        client = await self._ensure_client()
        await client.load_markets()
        try:
            return await client.fetch_ohlcv(symbol, timeframe=interval, limit=limit)
        except Exception:
            return []

    async def fetch_order_book(self, symbol, limit=5):
        client = await self._ensure_client()
        await client.load_markets()
        return await client.fetch_order_book(symbol, limit=limit)

    async def fetch_position(self, full_symbol, position_side=None):
        client = await self._ensure_client()
        market = await self._resolve_market(full_symbol, client=client)
        self.log_position_fetch("single", symbol=market.get("symbol") or full_symbol, side=position_side)
        long_amt = 0.0
        short_amt = 0.0
        try:
            positions = await client.fetch_positions([market["symbol"]])
        except Exception:
            positions = []

        contract_size = to_float(market.get("contractSize"), 1.0)
        for one in positions or []:
            if str(one.get("symbol") or "") != str(market["symbol"]):
                continue
            coin_qty = self._contracts_to_coin(one.get("contracts"), contract_size)
            if coin_qty <= 0:
                continue
            side = str(one.get("side") or "").strip().lower()
            if side == "long":
                long_amt += coin_qty
            elif side == "short":
                short_amt += coin_qty
        return long_amt, short_amt

    async def fetch_position_snapshot(self, full_symbol, position_side=None):
        client = await self._ensure_client()
        market = await self._resolve_market(full_symbol, client=client)
        contract_size = to_float(market.get("contractSize"), 1.0)
        self.log_position_fetch("single", symbol=market.get("symbol") or full_symbol, side=position_side)
        positions = await client.fetch_positions([market["symbol"]])

        long_amt = 0.0
        short_amt = 0.0
        long_entry = 0.0
        short_entry = 0.0

        for one in positions or []:
            if str(one.get("symbol") or "") != str(market["symbol"]):
                continue
            coin_qty = self._contracts_to_coin(one.get("contracts"), contract_size)
            if coin_qty <= 0:
                continue
            side = str(one.get("side") or "").strip().lower()
            entry = to_float(one.get("entryPrice"), 0.0)
            if side == "long":
                long_amt += coin_qty
                long_entry = entry or long_entry
            elif side == "short":
                short_amt += coin_qty
                short_entry = entry or short_entry

        return {
            "long": long_amt,
            "short": short_amt,
            "long_entry": long_entry,
            "short_entry": short_entry,
        }

    async def fetch_all_positions_cache(self):
        client = await self._ensure_client()
        self.log_position_fetch("full")
        await client.load_markets()
        positions = await client.fetch_positions()
        cache = {}
        for one in positions or []:
            symbol = str(one.get("symbol") or "").strip()
            if not symbol:
                continue
            try:
                market = client.market(symbol)
            except Exception:
                continue

            base = str(market.get("base") or "").strip().upper()
            quote = str(market.get("quote") or "").strip().upper()
            if not base or not quote:
                base, quote = split_symbol(symbol)
            if not base or not quote:
                continue

            contract_size = to_float(market.get("contractSize"), 1.0)
            qty_coin = self._contracts_to_coin(one.get("contracts"), contract_size)
            if qty_coin <= 0:
                continue

            key = build_position_cache_key(self.exchange_id, "FUTURES", base, quote)
            if not key:
                continue
            cache.setdefault(key, build_empty_position_cache_row())
            side = str(one.get("side") or "").strip().lower()
            entry_price = to_float(one.get("entryPrice"), 0.0)
            if side == "long":
                cache[key]["long"] += qty_coin
                cache[key]["long_entry"] = entry_price
                merge_directional_position_margin(cache[key], side="long", position=one)
            elif side == "short":
                cache[key]["short"] += qty_coin
                cache[key]["short_entry"] = entry_price
                merge_directional_position_margin(cache[key], side="short", position=one)
        return cache

    async def get_market_info(self, symbol_input):
        market = await self._resolve_market(symbol_input)
        precision = market.get("precision", {}) or {}
        limits = market.get("limits", {}) or {}
        amount_limits = limits.get("amount", {}) if isinstance(limits, dict) else {}
        cost_limits = limits.get("cost", {}) if isinstance(limits, dict) else {}
        return {
            "symbol": market["symbol"],
            "step_size": str(precision.get("amount") or "0"),
            "tick_size": str(precision.get("price") or "0"),
            "min_notional": to_float((cost_limits or {}).get("min"), 0.0),
            "min_size": to_float((amount_limits or {}).get("min"), 0.0),
            "contract_size": to_float(market.get("contractSize"), 1.0),
        }

    async def get_mark_price(self, full_symbol):
        return await self.get_rest_price(full_symbol)

    async def set_leverage(self, symbol_input, leverage):
        client = await self._ensure_client()
        market = await self._resolve_market(symbol_input, client=client)
        if not hasattr(client, "set_leverage"):
            raise Exception(fi18n('ui.backend.text.base_set_leverage_001', {'p0': str(self.exchange_id.upper())}))
        return await client.set_leverage(market.get("symbol") or symbol_input, leverage)

    async def fetch_balance(self):
        client = await self._ensure_client()
        return await client.fetch_balance()

    async def cancel_order(self, symbol, order_id):
        client = await self._ensure_client()
        return await client.cancel_order(str(order_id), symbol)

    async def fetch_order(self, order_id, symbol):
        client = await self._ensure_client()
        return await client.fetch_order(str(order_id), symbol)

    async def get_order_status(self, symbol, order_id):
        order = await self.fetch_order(order_id, symbol)
        filled_qty, avg_price = _extract_order_fill_snapshot(order)
        return {
            "status": normalize_runtime_order_status(order.get("status")),
            "avg_price": avg_price,
            "filled_qty": filled_qty,
            "execution_identity": extract_execution_identity(order),
        }

    async def get_trailing_order_status(self, symbol, order_id):
        return await self.get_order_status(symbol, order_id)

    async def place_limit_common(self, symbol, side, qty, price, action="OPEN", **kwargs):
        client = await self._ensure_client()
        params = dict(kwargs or {})
        if str(action or "").strip().upper() == "CLOSE":
            params["reduceOnly"] = True
        order = await client.create_order(symbol, "limit", str(side or "").lower(), qty, price, params=params)
        order_id = order.get("id") or (order.get("info") or {}).get("id")
        if not order_id:
            raise Exception(fi18n('ui.backend.text.base_place_limit_common_001'))
        return str(order_id)

    async def edit_order(self, symbol, order_id, side, quantity, price, params=None):
        client = await self._ensure_client()
        response = await client.edit_order(
            str(order_id),
            symbol,
            "limit",
            str(side or "").lower(),
            float(quantity),
            float(price),
            params or {},
        )
        new_id = response.get("id") or order_id
        return str(new_id), response
