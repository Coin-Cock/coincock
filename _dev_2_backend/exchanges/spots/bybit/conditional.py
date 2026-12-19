from exchanges.core import extract_execution_identity
from exchanges.utils import adjust_price


def _spot_bybit_conditional_to_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _spot_bybit_conditional_pick_tif(order):
    if not isinstance(order, dict):
        return None
    info = order.get("info") if isinstance(order.get("info"), dict) else {}
    for source in (order, info):
        for value in (source.get("time_in_force"), source.get("timeInForce")):
            raw = str(value or "").strip().upper().replace("-", "_")
            if raw in {"IOC", "FOK", "GTC"}:
                return raw
            if raw in {"POSTONLY", "POST_ONLY", "PO", "GTX"}:
                return "PO"
    return None


class SpotBybitConditionalMixin:
    async def place_stop_order(self, symbol, side, qty, stop_price, reduce_only=False, trigger_price_ref=None):
        if not self.client:
            await self.init_client()
        side_lower = str(side or "").strip().lower()
        market_info = await self.get_market_info(symbol)
        real_symbol = market_info["symbol"]
        final_trigger_price = adjust_price(stop_price, market_info.get("tick_size", "0"))
        params = {
            "triggerPrice": str(final_trigger_price),
            "triggerDirection": 1 if side_lower == "buy" else 2,
            "orderFilter": "StopOrder",
            "stopOrderType": "Stop",
        }
        trigger_ref = str(trigger_price_ref or "").strip().upper()
        if trigger_ref in {"MARK", "LAST", "INDEX"}:
            params["triggerBy"] = {"MARK": "MarkPrice", "LAST": "LastPrice", "INDEX": "IndexPrice"}[trigger_ref]
        order = await self.client.create_order(real_symbol, "market", side_lower, qty, None, params=params)
        return order.get("id")

    async def place_conditional_order(
        self,
        symbol,
        side,
        qty,
        trigger_price,
        trigger_condition=">=",
        order_type="LIMIT",
        order_price=None,
        time_in_force="GTC",
        reduce_only=False,
        trigger_price_ref="LAST",
        action="OPEN",
        quote_amount=0.0,
    ):
        if not self.client:
            await self.init_client()
        side_lower = str(side or "").strip().lower()
        market_info = await self.get_market_info(symbol)
        real_symbol = market_info["symbol"]
        final_trigger_price = adjust_price(trigger_price, market_info.get("tick_size", "0"))
        params = {
            "triggerPrice": str(final_trigger_price),
            "triggerDirection": 1 if str(trigger_condition or "").strip() == ">=" else 2,
            "orderFilter": "StopOrder",
            "stopOrderType": "Stop",
        }
        order_type_up = "MARKET" if str(order_type or "").strip().upper() == "MARKET" else "LIMIT"
        if order_type_up == "LIMIT":
            tif = str(time_in_force or "GTC").strip().upper()
            if tif not in {"GTC", "IOC", "FOK"}:
                tif = "GTC"
            params["timeInForce"] = tif
            order = await self.client.create_order(real_symbol, "limit", side_lower, qty, float(order_price), params=params)
        else:
            market_qty = qty
            if side_lower == "buy":
                try:
                    quote_amount_num = float(quote_amount or 0.0)
                except Exception:
                    quote_amount_num = 0.0
                if quote_amount_num > 0:
                    market_qty = quote_amount_num
                    params["marketUnit"] = "quoteCoin"
                else:
                    params["marketUnit"] = "baseCoin"
            order = await self.client.create_order(real_symbol, "market", side_lower, market_qty, None, params=params)
        return order.get("id")

    async def get_conditional_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()
        try:
            async def _fetch_execution_identity(target_order_id):
                try:
                    trades = await self.client.fetch_my_trades(symbol, params={"orderId": target_order_id})
                except Exception:
                    trades = []
                return extract_execution_identity({"fills": trades})

            fetched = await self.client.fetch_order(
                str(order_id),
                symbol,
                params={"orderFilter": "StopOrder"},
            )
            raw = str(fetched.get("status") or "").lower()
            info = fetched.get("info") or {}
            order_status = str(info.get("orderStatus") or "").strip().lower()
            untriggered_statuses = {"untriggered", "nottriggered", "pendingtrigger"}
            status_map = {
                "open": "WAITING" if order_status in untriggered_statuses else "RUNNING",
                "new": "WAITING" if order_status in untriggered_statuses else "RUNNING",
                "partially_filled": "RUNNING",
                "closed": "FILLED",
                "filled": "FILLED",
                "canceled": "CANCELLED",
                "cancelled": "CANCELLED",
                "rejected": "FAILED",
            }
            if order_status in {"triggered", "deactivated"}:
                status_map["open"] = "RUNNING"
                status_map["new"] = "RUNNING"
            filled_qty = _spot_bybit_conditional_to_float(
                fetched.get("filled") or info.get("cumExecQty") or info.get("cum_exec_qty"),
                0.0,
            )
            avg_price = _spot_bybit_conditional_to_float(fetched.get("average") or info.get("avgPrice"), 0.0)
            if avg_price <= 0 and filled_qty > 0:
                executed_value = _spot_bybit_conditional_to_float(
                    info.get("cumExecValue") or info.get("cum_exec_value"),
                    0.0,
                )
                if executed_value > 0:
                    avg_price = executed_value / filled_qty
            mapped = status_map.get(raw, "UNKNOWN")
            tif = _spot_bybit_conditional_pick_tif(fetched)
            raw_status = str(
                fetched.get("raw_status")
                or info.get("orderStatus")
                or info.get("stopOrderStatus")
                or info.get("status")
                or raw
            ).strip().upper()
            cancel_reason = fetched.get("cancel_reason") or info.get("cancelType") or info.get("rejectReason")
            cancel_type_norm = str(info.get("cancelType") or "").strip().lower()
            triggered = order_status not in untriggered_statuses
            if mapped == "CANCELLED" and tif in {"IOC", "FOK"} and triggered and cancel_type_norm not in {"cancelbyuser", "cancel_by_user", "user"}:
                cancel_reason = tif
                raw_status = tif
            child_order_id = str(info.get("orderId") or info.get("stopOrderId") or order_id)
            execution_identity = extract_execution_identity(fetched)
            if filled_qty > 0 and not execution_identity:
                execution_identity = await _fetch_execution_identity(child_order_id)
            return {
                "status": mapped,
                "raw_status": raw_status,
                "time_in_force": tif,
                "cancel_reason": cancel_reason,
                "avg_price": avg_price,
                "filled_qty": filled_qty,
                "execution_identity": execution_identity,
                "child_order_id": child_order_id,
                "triggered": triggered,
                "info": info,
            }
        except Exception:
            return {"status": "UNKNOWN", "avg_price": 0.0, "filled_qty": 0.0, "child_order_id": None}

    async def cancel_conditional_order(self, symbol, order_id):
        if not self.client:
            await self.init_client()
        return await self.client.cancel_order(
            str(order_id),
            symbol,
            params={"orderFilter": "StopOrder"},
        )
