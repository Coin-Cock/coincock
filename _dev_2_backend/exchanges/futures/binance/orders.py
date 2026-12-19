from decimal import Decimal, ROUND_FLOOR

from exchanges.core import extract_execution_identity
from exchanges.native_clients.binance_client import BinanceAPIException


class BinanceOrdersMixin:
    async def _create_algo_order(self, **params):
        if not self.client:
            await self.init_client()
        return await self.client.create_algo_order(**params)

    async def _get_algo_order(self, symbol, algo_id):
        if not self.client:
            await self.init_client()
        return await self.client.query_algo_order(algo_id=algo_id)

    async def _cancel_algo_order(self, symbol, algo_id):
        if not self.client:
            await self.init_client()
        return await self.client.cancel_algo_order(algo_id=algo_id)

    async def cancel_order(self, symbol, order_id):
        if not self.client:
            await self.init_client()

        order_id_str = str(order_id).strip()
        if not order_id_str:
            return

        try:
            return await self.client.futures_cancel_order(symbol=symbol, orderId=order_id_str)
        except BinanceAPIException as exc:
            # Only an absent ordinary order can belong to the conditional-order namespace.
            if "-2011" not in str(exc):
                raise

        algo_res = await self._get_algo_order(symbol=symbol, algo_id=order_id_str)
        child_ids = self._extract_conditional_child_order_ids(
            self._extract_algo_payload(algo_res), parent_order_id=order_id_str,
        )
        try:
            await self._cancel_algo_order(symbol, order_id_str)
        except BinanceAPIException as exc:
            if "-2011" not in str(exc):
                raise

        # A conditional order can trigger while its cancellation is in flight.
        algo_res = await self._get_algo_order(symbol=symbol, algo_id=order_id_str)
        for child_id in self._extract_conditional_child_order_ids(
            self._extract_algo_payload(algo_res), parent_order_id=order_id_str,
        ):
            if child_id not in child_ids:
                child_ids.append(child_id)
        for child_id in child_ids:
            try:
                await self.client.futures_cancel_order(symbol=symbol, orderId=child_id)
            except BinanceAPIException as exc:
                if "-2011" not in str(exc):
                    raise

    async def get_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()

        async def _fetch_execution_identity(target_order_id):
            try:
                trades = await self.client.fetch_my_trades(symbol, params={"orderId": target_order_id})
            except Exception:
                trades = []
            return extract_execution_identity({"fills": trades})

        try:
            order = await self.client.futures_get_order(symbol=symbol, orderId=order_id)
            filled_qty = float(order.get("executedQty") or 0.0)
            avg_price = float(order.get("avgPrice") or 0.0)
            if avg_price <= 0 and filled_qty > 0:
                quote_value = float(order.get("cumQuote") or order.get("cummulativeQuoteQty") or 0.0)
                if quote_value > 0:
                    avg_price = quote_value / filled_qty
            execution_identity = extract_execution_identity(order)
            if filled_qty > 0 and not execution_identity:
                execution_identity = await _fetch_execution_identity(order_id)
            return {
                "status": order["status"],
                "raw_status": order.get("status"),
                "time_in_force": order.get("timeInForce"),
                "avg_price": avg_price,
                "filled_qty": filled_qty,
                "execution_identity": execution_identity,
                "info": order,
            }
        except BinanceAPIException as exc:
            if exc.code != -2013:
                return {"status": "UNKNOWN", "avg_price": 0.0, "filled_qty": 0.0}

        try:
            order = await self._get_algo_order(symbol, order_id)
            raw_status = order.get("status")
            avg_price = float(order.get("avgPrice") or 0.0)
            filled_qty = float(order.get("executedQty") or 0.0)
            execution_identity = extract_execution_identity(order)
            if filled_qty > 0 and not execution_identity:
                execution_identity = await _fetch_execution_identity(order.get("orderId") or order_id)

            mapped_status = "UNKNOWN"
            if raw_status == "NEW":
                mapped_status = "PENDING"
            elif raw_status == "TRIGGERED":
                mapped_status = "PENDING"
            elif raw_status == "EXECUTED":
                mapped_status = "FILLED"
            elif raw_status == "CANCELLED":
                mapped_status = "CANCELLED"
            return {
                "status": mapped_status,
                "raw_status": raw_status,
                "time_in_force": order.get("timeInForce"),
                "avg_price": avg_price,
                "filled_qty": filled_qty,
                "execution_identity": execution_identity,
                "info": order,
            }
        except Exception:
            return {"status": "UNKNOWN", "avg_price": 0.0, "filled_qty": 0.0}

    async def place_limit_common(self, symbol, side, qty, price, action="OPEN", **kwargs):
        if not self.client:
            await self.init_client()

        position_side = "LONG"
        if action == "OPEN":
            position_side = "LONG" if str(side or "").upper() == "BUY" else "SHORT"
        else:
            position_side = "LONG" if str(side or "").upper() == "SELL" else "SHORT"

        try:
            market_info = await self.get_market_info(symbol)
            tick_dec = Decimal(str(market_info["tick_size"])).normalize()
            step_dec = Decimal(str(market_info["step_size"])).normalize()

            price_dec = Decimal(str(price))
            price_final = price_dec.quantize(tick_dec, rounding=ROUND_FLOOR)

            qty_dec = Decimal(str(qty))
            qty_final = qty_dec.quantize(step_dec, rounding=ROUND_FLOOR)

            price_str = format(price_final, "f")
            qty_str = format(qty_final, "f")
        except Exception:
            price_str = str(price)
            qty_str = str(qty)

        def _as_bool(value):
            if isinstance(value, bool):
                return value
            return str(value).strip().lower() in {"1", "true", "yes", "on"}

        post_only = _as_bool(kwargs.pop("postOnly", False))
        tif_raw = str(kwargs.pop("timeInForce", kwargs.pop("time_in_force", "GTC")) or "GTC").strip().upper()
        if post_only or tif_raw in {"PO", "POST_ONLY", "POSTONLY", "GTX"}:
            time_in_force = "GTX"
        elif tif_raw in {"IOC", "FOK", "GTC"}:
            time_in_force = tif_raw
        else:
            time_in_force = "GTC"

        params = {
            "symbol": symbol,
            "side": str(side or "").upper(),
            "type": "LIMIT",
            "timeInForce": time_in_force,
            "quantity": qty_str,
            "price": price_str,
            "positionSide": position_side,
        }
        if kwargs:
            params.update(kwargs)

        response = await self.client.futures_create_order(**params)
        return response["orderId"]

    async def fetch_order(self, order_id, symbol):
        if not self.client:
            await self.init_client()

        response = await self.client.futures_get_order(symbol=symbol, orderId=int(order_id))
        status_map = {
            "NEW": "open",
            "PARTIALLY_FILLED": "open",
            "FILLED": "closed",
            "CANCELED": "canceled",
            "EXPIRED": "canceled",
            "REJECTED": "rejected",
        }
        return {
            "id": str(response["orderId"]),
            "status": status_map.get(response["status"], "unknown"),
            "raw_status": response.get("status"),
            "time_in_force": response.get("timeInForce"),
            "filled": float(response.get("executedQty") or 0.0),
            "average": float(response.get("avgPrice") or 0.0) if response.get("avgPrice") else None,
            "price": float(response.get("price") or 0.0),
            "execution_identity": extract_execution_identity(response),
            "info": response,
        }

    async def edit_order(self, symbol, order_id, side, quantity, price, params=None):
        if not self.client:
            await self.init_client()

        try:
            market_info = await self.get_market_info(symbol)
            tick_dec = Decimal(str(market_info["tick_size"])).normalize()
            step_dec = Decimal(str(market_info["step_size"])).normalize()

            price_dec = Decimal(str(price))
            price_final = price_dec.quantize(tick_dec, rounding=ROUND_FLOOR)

            qty_dec = Decimal(str(quantity))
            qty_final = qty_dec.quantize(step_dec, rounding=ROUND_FLOOR)

            price_str = format(price_final, "f")
            qty_str = format(qty_final, "f")
        except Exception:
            price_str = str(price)
            qty_str = str(quantity)

        response = await self.client.futures_modify_order(
            symbol=symbol,
            orderId=int(order_id),
            side=str(side or "").upper(),
            quantity=qty_str,
            price=price_str,
            **dict(params or {}),
        )
        new_id = response.get("orderId", order_id)
        return new_id, response
