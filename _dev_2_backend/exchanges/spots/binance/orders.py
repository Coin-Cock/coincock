
from main_app.frontend_i18n import frontend_i18n as fi18n
from decimal import Decimal, ROUND_FLOOR

from exchanges.core import extract_execution_identity
from exchanges.native_clients.base import build_unified_symbol, clean_decimal_str, split_symbol, to_float
from exchanges.utils import adjust_price, adjust_quantity


class SpotBinanceOrdersMixin:
    def _map_open_order_row(self, raw, symbol=None):
        raw = raw or {}
        raw_symbol = str(raw.get("symbol") or symbol or "").strip().upper()
        base = ""
        quote = ""
        mapped_symbol = symbol
        if not mapped_symbol and raw_symbol:
            base, quote = split_symbol(raw_symbol)
            if base and quote:
                mapped_symbol = build_unified_symbol(base, quote, "spot")
            else:
                mapped_symbol = raw_symbol
        elif mapped_symbol:
            base, quote = split_symbol(mapped_symbol)

        amount = to_float(raw.get("origQty") or raw.get("quantity"), 0.0)
        filled = to_float(raw.get("executedQty"), 0.0)
        remaining = max(amount - filled, 0.0) if amount > 0 else 0.0
        average = 0.0
        if filled > 0:
            average = to_float(raw.get("cummulativeQuoteQty"), 0.0) / filled if to_float(raw.get("cummulativeQuoteQty"), 0.0) > 0 else 0.0

        return {
            "id": str(raw.get("orderId") or raw.get("id") or ""),
            "symbol": mapped_symbol,
            "base": base,
            "quote": quote,
            "status": str(raw.get("status") or "NEW").strip().upper(),
            "price": to_float(raw.get("price"), 0.0),
            "average": average if average > 0 else None,
            "amount": amount,
            "filled": filled,
            "remaining": remaining,
            "side": str(raw.get("side") or "").strip().upper(),
            "reduceOnly": False,
            "execution_identity": extract_execution_identity(raw),
            "info": raw,
        }

    async def _fetch_order_execution_identity(self, symbol, order_id):
        order_id_text = str(order_id or "").strip()
        if not order_id_text:
            return ""
        try:
            response = await self._call_sdk_request(
                self.client,
                "/api/v3/myTrades",
                method="GET",
                query_params={
                    "symbol": symbol,
                    "orderId": int(order_id_text),
                    "limit": 100,
                    "recvWindow": self.DEFAULT_RECV_WINDOW,
                },
                signed=True,
            )
        except Exception:
            response = []
        rows = response if isinstance(response, list) else []
        return extract_execution_identity({"fills": rows})

    async def fetch_open_orders(self, symbol=None, params=None):
        if not self.client:
            await self.init_client()

        query = {}
        mapped_symbol = None
        if symbol:
            market_info = await self.get_market_info(symbol)
            query["symbol"] = market_info["symbol"]
            base, quote = split_symbol(query["symbol"])
            mapped_symbol = build_unified_symbol(base, quote, "spot") if base and quote else query["symbol"]
        if params:
            for key, value in params.items():
                if value is not None:
                    query[key] = value

        response = await self._call_api(self.client.get_open_orders, **query)
        rows = response if isinstance(response, list) else (response.get("orders") if isinstance(response, dict) else [])
        if not isinstance(rows, list):
            rows = [rows] if rows else []
        return [self._map_open_order_row(row, symbol=mapped_symbol) for row in rows]

    async def cancel_order(self, symbol, order_id):
        if not self.client:
            await self.init_client()
        market_info = await self.get_market_info(symbol)
        symbol = market_info["symbol"]
        result = await self._call_api(self.client.delete_order, symbol=symbol, order_id=int(order_id))
        if isinstance(result, dict) and str(result.get("orderId")) == str(order_id):
            return self._map_open_order_row(result, symbol=symbol)

    async def get_order_status(self, symbol, order_id, *, include_execution_identity=True):
        if not self.client:
            await self.init_client()

        market_info = await self.get_market_info(symbol)
        symbol = market_info["symbol"]
        order = await self._call_api(self.client.get_order, symbol=symbol, order_id=int(order_id))
        executed_qty = float(order.get("executedQty", 0.0))
        quote_qty = float(order.get("cummulativeQuoteQty", 0.0))
        avg_price = (quote_qty / executed_qty) if executed_qty > 0 else 0.0
        execution_identity = extract_execution_identity(order)
        if include_execution_identity and executed_qty > 0 and not execution_identity:
            execution_identity = await self._fetch_order_execution_identity(symbol, order_id)
        return {
            "status": order.get("status", "UNKNOWN"),
            "raw_status": order.get("status", "UNKNOWN"),
            "time_in_force": order.get("timeInForce"),
            "avg_price": avg_price,
            "filled_qty": executed_qty,
            "execution_identity": execution_identity,
            "info": order,
        }

    async def get_order_status_for_confirmation(self, symbol, order_id):
        return await self.get_order_status(symbol, order_id, include_execution_identity=False)

    async def place_limit_common(self, symbol, side, qty, price, action="OPEN", **kwargs):
        if not self.client:
            await self.init_client()

        market_info = await self.get_market_info(symbol)
        symbol = market_info["symbol"]
        tick_dec = Decimal(str(market_info["tick_size"])).normalize()
        step_dec = Decimal(str(market_info["step_size"])).normalize()

        qty_num = float(adjust_quantity(qty, market_info["step_size"]))
        price_num = float(adjust_price(price, market_info["tick_size"]))
        if qty_num <= 0:
            raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_002'))
        if price_num <= 0:
            raise Exception(fi18n('ui.backend.text.base_place_limit_common_002'))

        qty_dec = Decimal(str(qty_num)).quantize(step_dec, rounding=ROUND_FLOOR)
        price_dec = Decimal(str(price_num)).quantize(tick_dec, rounding=ROUND_FLOOR)
        qty_str = clean_decimal_str(qty_dec, "0")
        price_str = clean_decimal_str(price_dec, "0")

        def _as_bool(value):
            if isinstance(value, bool):
                return value
            return str(value).strip().lower() in {"1", "true", "yes", "on"}

        post_only = _as_bool(kwargs.pop("postOnly", False))
        tif_raw = str(kwargs.pop("timeInForce", kwargs.pop("time_in_force", "GTC")) or "GTC").strip().upper()
        if tif_raw in {"PO", "POST_ONLY", "POSTONLY", "GTX"}:
            post_only = True
        tif = tif_raw if tif_raw in {"GTC", "IOC", "FOK"} else "GTC"

        params = {
            "symbol": symbol,
            "side": str(side or "").strip().upper(),
            # The Binance Spot SDK serializes tiny floats in scientific notation, causing exchange rejection.
            "quantity": qty_str,
            "price": price_str,
            **kwargs,
        }

        if post_only:
            params["type"] = "LIMIT_MAKER"
        else:
            params["type"] = "LIMIT"
            params["time_in_force"] = tif

        res = await self._submit_new_order(**params)
        return res.get("orderId")

    async def place_market_common(self, symbol, side, qty, action="OPEN", **kwargs):
        if not self.client:
            await self.init_client()

        market_info = await self.get_market_info(symbol)
        symbol = market_info["symbol"]
        step_dec = Decimal(str(market_info["step_size"])).normalize()
        qty_num = float(adjust_quantity(qty, market_info["step_size"])) if qty not in [None, ""] else 0.0

        params = dict(kwargs or {})
        quote_amount = float(params.pop("quoteAmount", params.pop("quote_amount", 0.0)) or 0.0)
        params.pop("referencePrice", None)
        params.pop("reference_price", None)
        params.pop("orderMode", None)
        params.pop("timeInForce", None)
        params.pop("time_in_force", None)
        params.pop("postOnly", None)

        side_upper = str(side or "").strip().upper()
        payload = {
            "symbol": symbol,
            "side": side_upper,
            "type": "MARKET",
            "new_order_resp_type": "FULL",
            **params,
        }

        if side_upper == "BUY" and quote_amount > 0:
            payload["quote_order_qty"] = clean_decimal_str(quote_amount, "0")
        else:
            if qty_num <= 0:
                raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_002'))
            qty_dec = Decimal(str(qty_num)).quantize(step_dec, rounding=ROUND_FLOOR)
            payload["quantity"] = clean_decimal_str(qty_dec, "0")

        res = await self._submit_new_order(**payload)
        return res.get("orderId")

    async def fetch_order(self, order_id, symbol, *, include_execution_identity=True):
        if not self.client:
            await self.init_client()

        market_info = await self.get_market_info(symbol)
        symbol = market_info["symbol"]
        res = await self._call_api(self.client.get_order, symbol=symbol, order_id=int(order_id))
        status_map = {
            "NEW": "open",
            "PARTIALLY_FILLED": "open",
            "FILLED": "closed",
            "CANCELED": "canceled",
            "PENDING_CANCEL": "canceled",
            "EXPIRED": "canceled",
            "EXPIRED_IN_MATCH": "canceled",
            "REJECTED": "rejected",
        }

        executed_qty = float(res.get("executedQty", 0.0))
        quote_qty = float(res.get("cummulativeQuoteQty", 0.0))
        avg_price = (quote_qty / executed_qty) if executed_qty > 0 else None

        return {
            "id": str(res.get("orderId")),
            "status": status_map.get(res.get("status"), "unknown"),
            "raw_status": res.get("status"),
            "time_in_force": res.get("timeInForce"),
            "filled": executed_qty,
            "average": avg_price,
            "price": float(res.get("price", 0.0) or 0.0),
            "execution_identity": (
                extract_execution_identity(res)
                or (await self._fetch_order_execution_identity(symbol, order_id) if include_execution_identity and executed_qty > 0 else "")
            ),
            "info": res,
        }

    async def fetch_order_for_confirmation(self, order_id, symbol):
        return await self.fetch_order(order_id, symbol, include_execution_identity=False)
