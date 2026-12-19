
from main_app.frontend_i18n import frontend_i18n as fi18n
from decimal import Decimal, ROUND_FLOOR

from exchanges.core import extract_execution_identity
from exchanges.native_clients.base import clean_decimal_str
from exchanges.utils import adjust_price, adjust_quantity


def _binance_spot_conditional_to_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


class SpotBinanceConditionalMixin:
    def _resolve_spot_conditional_order_type(self, side, trigger_condition, order_type):
        side_up = str(side or "").strip().upper()
        cond = "<=" if str(trigger_condition or "").strip() == "<=" else ">="
        normalized_order_type = "MARKET" if str(order_type or "").strip().upper() == "MARKET" else "LIMIT"
        use_stop_family = (cond == ">=" and side_up == "BUY") or (cond == "<=" and side_up == "SELL")
        if normalized_order_type == "MARKET":
            return "STOP_LOSS" if use_stop_family else "TAKE_PROFIT"
        return "STOP_LOSS_LIMIT" if use_stop_family else "TAKE_PROFIT_LIMIT"

    async def place_stop_order(self, symbol, side, qty, stop_price, reduce_only=False, trigger_price_ref=None):
        if not self.client:
            await self.init_client()

        market_info = await self.get_market_info(symbol)
        tick_dec = Decimal(str(market_info["tick_size"])).normalize()
        step_dec = Decimal(str(market_info["step_size"])).normalize()

        qty_num = float(adjust_quantity(qty, market_info["step_size"]))
        price_num = float(adjust_price(stop_price, market_info["tick_size"]))
        if qty_num <= 0:
            raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_002'))
        if price_num <= 0:
            raise Exception(fi18n('ui.backend.text.conditional_place_stop_order_003'))

        qty_dec = Decimal(str(qty_num)).quantize(step_dec, rounding=ROUND_FLOOR)
        price_dec = Decimal(str(price_num)).quantize(tick_dec, rounding=ROUND_FLOOR)
        params = {
            "symbol": symbol,
            "side": str(side or "").strip().upper(),
            "type": "STOP_LOSS",
            "quantity": clean_decimal_str(qty_dec, "0"),
            "stop_price": clean_decimal_str(price_dec, "0"),
            "new_order_resp_type": "FULL",
        }
        res = await self._submit_new_order(**params)
        return res.get("orderId")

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
    ):
        if not self.client:
            await self.init_client()

        market_info = await self.get_market_info(symbol)
        tick_dec = Decimal(str(market_info["tick_size"])).normalize()
        step_dec = Decimal(str(market_info["step_size"])).normalize()
        qty_num = float(adjust_quantity(qty, market_info["step_size"]))
        trigger_price_num = float(adjust_price(trigger_price, market_info["tick_size"]))
        if qty_num <= 0:
            raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_002'))
        if trigger_price_num <= 0:
            raise Exception(fi18n('ui.backend.text.conditional_place_stop_order_003'))

        qty_dec = Decimal(str(qty_num)).quantize(step_dec, rounding=ROUND_FLOOR)
        trigger_dec = Decimal(str(trigger_price_num)).quantize(tick_dec, rounding=ROUND_FLOOR)
        conditional_type = self._resolve_spot_conditional_order_type(side, trigger_condition, order_type)
        params = {
            "symbol": symbol,
            "side": str(side or "").strip().upper(),
            "type": conditional_type,
            "quantity": clean_decimal_str(qty_dec, "0"),
            "stop_price": clean_decimal_str(trigger_dec, "0"),
            "new_order_resp_type": "FULL",
        }

        if conditional_type.endswith("_LIMIT"):
            order_price_num = float(adjust_price(order_price, market_info["tick_size"]))
            if order_price_num <= 0:
                raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_003'))
            price_dec = Decimal(str(order_price_num)).quantize(tick_dec, rounding=ROUND_FLOOR)
            tif = str(time_in_force or "GTC").strip().upper()
            if tif not in {"GTC", "IOC", "FOK"}:
                tif = "GTC"
            params["price"] = clean_decimal_str(price_dec, "0")
            params["time_in_force"] = tif

        res = await self._submit_new_order(**params)
        return res.get("orderId")

    async def get_conditional_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()
        try:
            order = await self.fetch_order(order_id, symbol)
            raw = str(order.get("status") or "").lower()
            raw_exchange_status = str(order.get("raw_status") or "").strip().upper()
            info = order.get("info") or {}
            time_in_force = (
                order.get("time_in_force")
                or info.get("timeInForce")
                or info.get("time_in_force")
            )
            executed_qty = float(info.get("executedQty") or order.get("filled") or 0.0)
            working_time = -1
            try:
                working_time = int(info.get("workingTime"))
            except Exception:
                working_time = -1
            is_working = str(info.get("isWorking") or "").strip().lower() == "true"
            triggered = executed_qty > 0 or is_working or working_time > 0
            status_map = {
                "open": "RUNNING" if triggered else "WAITING",
                "closed": "FILLED",
                "canceled": "CANCELLED",
                "rejected": "FAILED",
                "unknown": "UNKNOWN",
            }
            filled_qty = _binance_spot_conditional_to_float(order.get("filled") or info.get("executedQty"), 0.0)
            avg_price = _binance_spot_conditional_to_float(order.get("average"), 0.0)
            if avg_price <= 0 and filled_qty > 0:
                quote_qty = _binance_spot_conditional_to_float(info.get("cummulativeQuoteQty"), 0.0)
                if quote_qty > 0:
                    avg_price = quote_qty / filled_qty
            execution_identity = extract_execution_identity(order)
            if filled_qty > 0 and not execution_identity and hasattr(self, "_fetch_order_execution_identity"):
                execution_identity = await self._fetch_order_execution_identity(
                    str(info.get("symbol") or symbol),
                    order_id,
                )
            return {
                "status": status_map.get(raw, "UNKNOWN"),
                "raw_status": raw_exchange_status or raw.upper(),
                "time_in_force": time_in_force,
                "triggered": triggered,
                "avg_price": avg_price,
                "filled_qty": filled_qty,
                "execution_identity": execution_identity,
                "info": info,
            }
        except Exception:
            return {"status": "UNKNOWN", "avg_price": 0.0, "filled_qty": 0.0}

    async def cancel_conditional_order(self, symbol, order_id):
        return await self.cancel_order(symbol, order_id)
