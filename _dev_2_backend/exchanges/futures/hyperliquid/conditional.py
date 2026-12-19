from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.core import extract_execution_identity
from exchanges.utils import dlog, fmt_price


def _hl_conditional_to_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _hl_conditional_filled_qty(order):
    if not isinstance(order, dict):
        return 0.0
    for node in (order, order.get("info") if isinstance(order.get("info"), dict) else {}):
        filled_payload = node.get("filled") if isinstance(node, dict) else None
        if isinstance(filled_payload, dict):
            filled_qty = _hl_conditional_to_float(
                filled_payload.get("totalSz")
                or filled_payload.get("total_sz")
                or filled_payload.get("filledSz")
                or filled_payload.get("sz"),
                0.0,
            )
            if filled_qty > 0:
                return filled_qty
    response = order.get("response")
    data = response.get("data") if isinstance(response, dict) else None
    statuses = data.get("statuses") if isinstance(data, dict) else None
    if isinstance(statuses, list):
        for status in statuses:
            if not isinstance(status, dict):
                continue
            filled_payload = status.get("filled")
            if not isinstance(filled_payload, dict):
                continue
            filled_qty = _hl_conditional_to_float(
                filled_payload.get("totalSz")
                or filled_payload.get("total_sz")
                or filled_payload.get("filledSz")
                or filled_payload.get("sz"),
                0.0,
            )
            if filled_qty > 0:
                return filled_qty
    filled_qty = _hl_conditional_to_float(order.get("filled"), 0.0)
    if filled_qty > 0:
        return filled_qty
    info = order.get("info") if isinstance(order.get("info"), dict) else {}
    original_qty = _hl_conditional_to_float(info.get("origSz"), 0.0)
    remaining_qty = _hl_conditional_to_float(info.get("sz"), 0.0)
    if original_qty > 0:
        return max(original_qty - remaining_qty, 0.0)
    return _hl_conditional_to_float(info.get("totalSz"), 0.0)


class HyperliquidConditionalMixin:
    async def place_stop_order(
        self,
        symbol,
        side,
        qty,
        stop_price,
        reduce_only=False,
        trigger_price_ref=None,
        action="OPEN",
    ):
        if not self.client:
            await self.init_client()

        params = {"triggerPrice": str(stop_price), "reduceOnly": reduce_only}
        normalized_trigger_price_ref = str(trigger_price_ref or "").strip().upper()
        if normalized_trigger_price_ref in ["MARK", "LAST"]:
            params["triggerPxType"] = "mark" if normalized_trigger_price_ref == "MARK" else "last"

        await self._guard_one_way_open(symbol=symbol, side=side, action=action, reduce_only=bool(reduce_only))

        market_info = await self.get_market_info(symbol)
        real_symbol = market_info["symbol"]
        order = await self.client.create_order(
            symbol=real_symbol,
            type="market",
            side=str(side or "").lower(),
            amount=qty,
            price=float(stop_price),
            params=params,
        )
        return order["id"]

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

        side_lower = str(side or "").strip().lower()
        if side_lower not in {"buy", "sell"}:
            raise Exception(fi18n('ui.backend.text.direction_param_invalid'))

        trigger_ref = str(trigger_price_ref or "LAST").strip().upper()
        if trigger_ref not in {"LAST", "MARK"}:
            raise Exception(fi18n("ui.backend.text.hyperliquid_conditional_invalid_price_basis"))

        action_up = str(action or "OPEN").strip().upper()
        reduce_flag = bool(reduce_only) or action_up == "CLOSE"
        await self._guard_one_way_open(symbol=symbol, side=side, action=action_up, reduce_only=reduce_flag)

        input_cond = "<=" if str(trigger_condition or "").strip() == "<=" else ">="
        cond = input_cond
        latest_price = 0.0
        try:
            latest_price = float(await self.get_mark_price(symbol) or 0.0)
        except Exception:
            latest_price = 0.0
        try:
            trigger_val = float(trigger_price or 0.0)
        except Exception:
            trigger_val = 0.0
        if trigger_ref == "LAST" and latest_price > 0 and trigger_val > 0 and latest_price != trigger_val:
            auto_cond = "<=" if latest_price > trigger_val else ">="
            if auto_cond != cond:
                dlog(
                    "SYS",
                    log_message(
                        'exchanges_futures_hyperliquid_conditional.place_conditional_order_01',
                        f"{fmt_price(latest_price)}",
                        f"{fmt_price(trigger_val)}",
                        f"{input_cond}",
                        f"{auto_cond}",
                    ),
                )
            cond = auto_cond

        params = {"reduceOnly": reduce_flag}
        if cond == ">=":
            trigger_key = "stopLossPrice" if side_lower == "buy" else "takeProfitPrice"
        else:
            trigger_key = "takeProfitPrice" if side_lower == "buy" else "stopLossPrice"
        params[trigger_key] = str(trigger_price)
        dlog("SYS", f"HL COND payload: side={side_lower} cond={cond} trigger_key={trigger_key} trigger={trigger_price}")

        order_type_up = "MARKET" if str(order_type or "").strip().upper() == "MARKET" else "LIMIT"
        if order_type_up == "LIMIT":
            if float(order_price or 0) <= 0:
                raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_003'))
            tif = str(time_in_force or "GTC").strip().upper()
            if tif == "IOC":
                params["timeInForce"] = "Ioc"
            elif tif == "FOK":
                raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_012'))
            elif tif in {"PO", "POST_ONLY", "POSTONLY", "GTX"}:
                params["timeInForce"] = "Alo"
            else:
                params["timeInForce"] = "Gtc"
            order = await self.client.create_order(symbol, "limit", side_lower, qty, float(order_price), params=params)
        else:
            order = await self.client.create_order(symbol, "market", side_lower, qty, float(trigger_price), params=params)
        return order.get("id")

    async def get_conditional_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()
        try:
            order = await self.client.fetch_order(order_id, symbol)
            raw_status = str(order.get("status") or "").lower()
            info = order.get("info") or {}
            info_state = str(info.get("status") or info.get("state") or "").lower()
            filled_qty = _hl_conditional_filled_qty(order)
            avg_price = self._extract_avg_price(order)

            if raw_status == "open":
                if filled_qty > 0 or "trigger" in info_state:
                    mapped = "RUNNING"
                else:
                    mapped = "WAITING"
            elif raw_status == "closed":
                mapped = "FILLED"
            elif raw_status in {"canceled", "cancelled"}:
                mapped = "CANCELLED"
            elif raw_status in {"rejected"}:
                mapped = "FAILED"
            else:
                mapped = "UNKNOWN"
            tif = str(order.get("time_in_force") or order.get("timeInForce") or info.get("tif") or "").strip().upper()
            if tif == "ALO":
                tif = "PO"
            triggered = bool(filled_qty > 0 or "trigger" in info_state or info_state == "ioccancelrejected" or raw_status == "closed")
            raw_exchange_status = str(order.get("raw_status") or info.get("status") or raw_status).strip().upper()
            cancel_reason = order.get("cancel_reason")
            if mapped == "CANCELLED" and tif in {"IOC", "FOK"} and triggered:
                cancel_reason = tif
                raw_exchange_status = tif
            return {
                "status": mapped,
                "raw_status": raw_exchange_status,
                "time_in_force": tif or None,
                "cancel_reason": cancel_reason,
                "avg_price": avg_price,
                "filled_qty": filled_qty,
                "triggered": triggered,
                "execution_identity": extract_execution_identity(order),
                "info": info,
            }
        except Exception:
            return {"status": "UNKNOWN", "avg_price": 0.0, "filled_qty": 0.0}
