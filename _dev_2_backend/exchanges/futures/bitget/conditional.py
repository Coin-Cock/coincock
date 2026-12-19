
from main_app.frontend_i18n import frontend_i18n as fi18n
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR

from exchanges.core import extract_execution_identity
from exchanges.utils import adjust_price, dlog


class BitgetConditionalMixin:
    async def place_stop_order(self, symbol, side, qty, stop_price, reduce_only=False, trigger_price_ref=None):
        if not self.client:
            await self.init_client()

        tick_size = "0"
        try:
            market_info = await self.get_market_info(symbol)
            tick_size = market_info["tick_size"]
            symbol = market_info["symbol"]
        except Exception:
            pass

        final_trigger_price = adjust_price(stop_price, tick_size)
        side_lower = str(side or "").lower()

        if reduce_only:
            pos_side = "short" if side_lower == "buy" else "long"
        else:
            pos_side = "long" if side_lower == "buy" else "short"

        params = {
            "triggerPrice": str(final_trigger_price),
            "holdSide": pos_side,
            "hedged": True,
            "reduceOnly": reduce_only,
        }
        normalized_trigger_price_ref = str(trigger_price_ref or "").strip().upper()
        if normalized_trigger_price_ref in ["MARK", "LAST"]:
            params["triggerType"] = "mark_price" if normalized_trigger_price_ref == "MARK" else "fill_price"

        order = await self.client.create_order(symbol, "market", side_lower, qty, params=params)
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

        def _align_trigger_price_by_tick(raw_price, raw_tick_size, raw_trigger_condition):
            try:
                tick_dec = Decimal(str(raw_tick_size or "0"))
                if tick_dec <= 0:
                    return float(raw_price)
                price_dec = Decimal(str(raw_price))
                if price_dec <= 0:
                    return float(raw_price)
                rounding = ROUND_CEILING if str(raw_trigger_condition or "").strip() == ">=" else ROUND_FLOOR
                step_count = (price_dec / tick_dec).to_integral_value(rounding=rounding)
                aligned = step_count * tick_dec
                return float(aligned)
            except Exception:
                return float(raw_price)

        side_lower = str(side or "").strip().lower()
        if side_lower not in {"buy", "sell"}:
            raise Exception(fi18n('ui.backend.text.direction_param_invalid'))

        action_up = str(action or "OPEN").strip().upper()
        if bool(reduce_only) or action_up == "CLOSE":
            hold_side = "long" if side_lower == "sell" else "short"
        else:
            hold_side = "long" if side_lower == "buy" else "short"

        trigger_ref = str(trigger_price_ref or "LAST").strip().upper()
        trigger_ref_map = {
            "MARK": "mark_price",
            "LAST": "fill_price",
            "INDEX": "index_price",
        }
        if trigger_ref not in trigger_ref_map:
            raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_006'))

        tick_size = "0"
        try:
            market_info = await self.get_market_info(symbol)
            tick_size = market_info.get("tick_size", "0")
        except Exception:
            tick_size = "0"

        final_trigger_price = _align_trigger_price_by_tick(trigger_price, tick_size, trigger_condition)
        if final_trigger_price <= 0:
            raise Exception(fi18n('ui.backend.text.trigger_price_invalid'))

        params = {
            "triggerPrice": str(final_trigger_price),
            "triggerType": trigger_ref_map[trigger_ref],
            "hedged": True,
            "holdSide": hold_side,
            "reduceOnly": bool(reduce_only) or action_up == "CLOSE",
            "planType": "normal_plan",
        }

        order_type_up = "MARKET" if str(order_type or "").strip().upper() == "MARKET" else "LIMIT"
        if order_type_up == "LIMIT":
            tif = str(time_in_force or "GTC").strip().upper()
            if tif not in {"GTC", "IOC", "FOK"}:
                tif = "GTC"
            if tif == "IOC":
                params["timeInForceValue"] = "ioc"
                params["timeInForce"] = "ioc"
            elif tif == "FOK":
                params["timeInForceValue"] = "fok"
                params["timeInForce"] = "fok"
            else:
                params["timeInForceValue"] = "gtc"
                params["timeInForce"] = "gtc"
            if float(order_price or 0) <= 0:
                raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_003'))
            final_order_price = adjust_price(order_price, tick_size)
            if float(final_order_price) <= 0:
                raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_003'))
            order = await self.client.create_order(
                symbol,
                "limit",
                side_lower,
                qty,
                float(final_order_price),
                params=params,
            )
        else:
            order = await self.client.create_order(symbol, "market", side_lower, qty, None, params=params)
        return order["id"]

    async def get_conditional_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()

        def _to_float(value):
            try:
                return float(value or 0.0)
            except Exception:
                return 0.0

        def _fill_snapshot(order):
            if not isinstance(order, dict):
                return 0.0, 0.0
            info = order.get("info") if isinstance(order.get("info"), dict) else {}
            filled_qty = _to_float(
                order.get("filled")
                or info.get("baseVolume")
                or info.get("filledQty")
                or info.get("cumExecQty")
            )
            avg_price = _to_float(
                order.get("average")
                or info.get("priceAvg")
                or info.get("avgPrice")
                or info.get("fillPrice")
            )
            if avg_price <= 0 and filled_qty > 0:
                quote_value = _to_float(info.get("quoteVolume") or info.get("cumExecValue"))
                if quote_value > 0:
                    avg_price = quote_value / filled_qty
            return filled_qty, avg_price

        def _pick_child_order_id(plan_order):
            if not isinstance(plan_order, dict):
                return None
            for key in ("executeOrderId", "triggerOrderId", "normalOrderId"):
                value = plan_order.get(key)
                if value in [None, ""]:
                    continue
                value_str = str(value).strip()
                if value_str:
                    return value_str
            return None

        def _map_plan_terminal(plan_status):
            status = str(plan_status or "").lower()
            if status in {"not_trigger", "live"}:
                return "WAITING"
            if status in {"triggered", "executed"}:
                return "RUNNING"
            if status in {"cancelled", "expired"}:
                return "CANCELLED"
            if status in {"fail_trigger", "fail_execute"}:
                return "FAILED"
            return "UNKNOWN"

        def _pick_time_in_force(order):
            info = order.get("info") if isinstance(order, dict) and isinstance(order.get("info"), dict) else {}
            for source in (order if isinstance(order, dict) else {}, info):
                for value in (
                    source.get("time_in_force"),
                    source.get("timeInForce"),
                    source.get("force"),
                    source.get("timeInForceValue"),
                ):
                    raw = str(value or "").strip().lower().replace("-", "_")
                    if raw == "ioc":
                        return "IOC"
                    if raw == "fok":
                        return "FOK"
                    if raw in {"post_only", "postonly", "po", "gtx"}:
                        return "PO"
                    if raw in {"gtc", "normal"}:
                        return "GTC"
            return None

        def _status_payload(status, avg_price, filled_qty, *, raw_status="", order=None, child_order_id=None, triggered=None):
            tif = _pick_time_in_force(order or {})
            raw_text = str(raw_status or "").strip().upper()
            cancel_reason = None
            if status == "CANCELLED" and tif in {"IOC", "FOK"} and triggered is not False:
                cancel_reason = tif
                raw_text = tif
            payload = {
                "status": status,
                "raw_status": raw_text,
                "time_in_force": tif,
                "cancel_reason": cancel_reason,
                "avg_price": avg_price,
                "filled_qty": filled_qty,
                "child_order_id": child_order_id,
                "execution_identity": extract_execution_identity(order),
                "info": (order or {}).get("info") if isinstance((order or {}).get("info"), dict) else (order or {}),
            }
            if triggered is not None:
                payload["triggered"] = triggered
            return payload

        async def _fetch_child_status(child_id):
            try:
                child = await self.client.fetch_order(str(child_id), symbol)
            except Exception:
                return None

            raw = str(child.get("status") or "").lower()
            status_map = {
                "open": "RUNNING",
                "new": "RUNNING",
                "partially_filled": "RUNNING",
                "partial": "RUNNING",
                "closed": "FILLED",
                "filled": "FILLED",
                "canceled": "CANCELLED",
                "cancelled": "CANCELLED",
                "rejected": "FAILED",
            }
            filled_qty, avg_price = _fill_snapshot(child)
            info = child.get("info") if isinstance(child.get("info"), dict) else {}
            return _status_payload(
                status_map.get(raw, "UNKNOWN"),
                avg_price,
                filled_qty,
                raw_status=child.get("raw_status") or info.get("state") or info.get("status") or raw,
                order=child,
                child_order_id=str(child_id),
                triggered=True,
            )

        try:
            if ":" in str(symbol):
                base_quote = str(symbol).split(":")[0]
                base = base_quote.split("/")[0]
                bitget_symbol = f"{base}USDT"
            else:
                bitget_symbol = str(symbol).replace("/", "").replace("_", "")

            try:
                pending_resp = await self.client.privateMixGetV2MixOrderOrdersPlanPending(
                    {
                        "productType": "USDT-FUTURES",
                        "planType": "normal_plan",
                        "symbol": bitget_symbol,
                    }
                )
                pending_list = pending_resp.get("data", {}).get("entrustedList") or []
                for order in pending_list:
                    if str(order.get("orderId")) != str(order_id):
                        continue
                    plan_status = str(order.get("planStatus") or "").lower()
                    child_id = _pick_child_order_id(order)
                    if plan_status in {"triggered", "executed"} and child_id:
                        child_state = await _fetch_child_status(child_id)
                        if child_state:
                            return child_state
                    mapped = _map_plan_terminal(plan_status)
                    if plan_status == "executed" and not child_id:
                        exec_size = _to_float(order.get("baseVolume"))
                        exec_price = _to_float(order.get("priceAvg"))
                        if exec_size > 0 and exec_price > 0:
                            mapped = "FILLED"
                    return _status_payload(
                        mapped,
                        _to_float(order.get("priceAvg")),
                        _to_float(order.get("baseVolume")),
                        raw_status=plan_status,
                        order=order,
                        child_order_id=child_id,
                        triggered=plan_status in {"triggered", "executed"} or bool(child_id),
                    )
            except Exception:
                pass

            try:
                history_resp = await self.client.privateMixGetV2MixOrderOrdersPlanHistory(
                    {
                        "productType": "USDT-FUTURES",
                        "planType": "normal_plan",
                        "symbol": bitget_symbol,
                    }
                )
                history_list = history_resp.get("data", {}).get("entrustedList") or []
                for order in history_list:
                    if str(order.get("orderId")) != str(order_id):
                        continue
                    plan_status = str(order.get("planStatus") or "").lower()
                    child_id = _pick_child_order_id(order)
                    if plan_status in {"triggered", "executed"} and child_id:
                        child_state = await _fetch_child_status(child_id)
                        if child_state:
                            return child_state
                    mapped = _map_plan_terminal(plan_status)
                    if plan_status == "executed" and not child_id:
                        exec_size = _to_float(order.get("baseVolume"))
                        exec_price = _to_float(order.get("priceAvg"))
                        if exec_size > 0 and exec_price > 0:
                            mapped = "FILLED"
                    return _status_payload(
                        mapped,
                        _to_float(order.get("priceAvg")),
                        _to_float(order.get("baseVolume")),
                        raw_status=plan_status,
                        order=order,
                        child_order_id=child_id,
                        triggered=plan_status in {"triggered", "executed"} or bool(child_id),
                    )
            except Exception:
                pass
        except Exception:
            pass

        try:
            order = await self.client.fetch_order(order_id, symbol)
            raw = str(order.get("status") or "").lower()
            status_map = {
                "open": "RUNNING",
                "new": "RUNNING",
                "partially_filled": "RUNNING",
                "closed": "FILLED",
                "canceled": "CANCELLED",
                "cancelled": "CANCELLED",
                "rejected": "FAILED",
            }
            filled_qty, avg_price = _fill_snapshot(order)
            info = order.get("info") if isinstance(order.get("info"), dict) else {}
            return _status_payload(
                status_map.get(raw, "UNKNOWN"),
                avg_price,
                filled_qty,
                raw_status=order.get("raw_status") or info.get("state") or info.get("status") or raw,
                order=order,
                child_order_id=None,
                triggered=True,
            )
        except Exception:
            return {"status": "UNKNOWN", "avg_price": 0.0, "filled_qty": 0.0, "child_order_id": None}
