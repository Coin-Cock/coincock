from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR

from exchanges.core import extract_execution_identity
from exchanges.native_clients.base import clean_decimal_str
from exchanges.utils import adjust_price


def _spot_bitget_pick_time_in_force(order):
    if not isinstance(order, dict):
        return None
    info = order.get("info") if isinstance(order.get("info"), dict) else {}
    for source in (order, info):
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


def _spot_bitget_conditional_payload(status, avg_price, filled_qty, *, raw_status="", order=None, child_order_id=None, triggered=None):
    tif = _spot_bitget_pick_time_in_force(order or {})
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


class SpotBitgetConditionalMixin:
    async def _bitget_spot_tick_size(self, symbol):
        try:
            market_info = await self.get_market_info(symbol)
            return market_info.get("tick_size", "0")
        except Exception:
            return "0"

    def _bitget_spot_align_trigger_price(self, raw_price, raw_tick_size, raw_trigger_condition):
        try:
            tick_dec = Decimal(str(raw_tick_size or "0"))
            if tick_dec <= 0:
                return clean_decimal_str(raw_price, "0")
            price_dec = Decimal(str(raw_price))
            if price_dec <= 0:
                return clean_decimal_str(raw_price, "0")
            rounding = ROUND_CEILING if str(raw_trigger_condition or "").strip() == ">=" else ROUND_FLOOR
            aligned = (price_dec / tick_dec).to_integral_value(rounding=rounding) * tick_dec
            return clean_decimal_str(aligned, "0")
        except Exception:
            return clean_decimal_str(raw_price, "0")

    async def _fetch_plan_sub_order_status(self, parent_order_id, symbol):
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
                or info.get("filledAmount")
                or info.get("cumExecQty")
            )
            avg_price = _to_float(order.get("average") or info.get("priceAvg") or info.get("avgPrice"))
            if avg_price <= 0 and filled_qty > 0:
                quote_value = _to_float(info.get("quoteVolume") or info.get("cumExecValue") or info.get("filledTotal"))
                if quote_value > 0:
                    avg_price = quote_value / filled_qty
            return filled_qty, avg_price

        try:
            raw_client = self.client._ensure_raw_client()
            response = await self.client._call(
                raw_client._request_with_params,
                "GET",
                "/api/v2/spot/trade/plan-sub-order",
                {"planOrderId": str(parent_order_id)},
            )
            data = response.get("data")
            if isinstance(data, list):
                rows = data
            elif isinstance(data, dict):
                rows = data.get("list") or data.get("items") or ([data] if data else [])
            else:
                rows = []
            if not rows:
                return None

            row = rows[0] or {}
            sub_status = str(row.get("status") or "").strip().lower()
            child_id = str(row.get("orderId") or "").strip()
            if child_id:
                try:
                    child = await self.client.fetch_order(child_id, symbol)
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
                    return _spot_bitget_conditional_payload(
                        status_map.get(raw, "UNKNOWN"),
                        avg_price,
                        filled_qty,
                        raw_status=child.get("raw_status") or info.get("status") or info.get("state") or raw,
                        order=child,
                        child_order_id=child_id,
                        triggered=True,
                    )
                except Exception:
                    pass

            status_map = {
                "success": "RUNNING",
                "in_progress": "RUNNING",
                "in_progress_tracking": "RUNNING",
                "cancelled": "CANCELLED",
                "fail": "FAILED",
            }
            return _spot_bitget_conditional_payload(
                status_map.get(sub_status, "UNKNOWN"),
                _to_float(row.get("priceAvg")),
                _to_float(row.get("baseVolume") or row.get("filledAmount")),
                raw_status=sub_status,
                order=row,
                child_order_id=child_id or None,
                triggered=bool(child_id) or sub_status in {"success", "in_progress", "in_progress_tracking"},
            )
        except Exception:
            return None

    async def place_stop_order(self, symbol, side, qty, stop_price, reduce_only=False, trigger_price_ref=None):
        if not self.client:
            await self.init_client()
        native = self.client._native_symbol(symbol)
        tick_size = await self._bitget_spot_tick_size(symbol)
        trigger_price_text = self._bitget_spot_align_trigger_price(stop_price, tick_size, ">=")
        payload = {
            "symbol": native,
            "side": str(side or "").strip().lower(),
            "size": clean_decimal_str(qty, "0"),
            "orderType": "market",
            "triggerPrice": trigger_price_text,
            "triggerType": "fill_price",
        }
        response = await self.client._call(self.client._ensure_order_api().placePlanOrder, payload)
        row = self.client._extract_row(response)
        return str(row.get("orderId") or row.get("id") or "")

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
        native = self.client._native_symbol(symbol)
        side_lower = str(side or "").strip().lower()
        tick_size = await self._bitget_spot_tick_size(symbol)
        trigger_price_text = self._bitget_spot_align_trigger_price(trigger_price, tick_size, trigger_condition)
        payload = {
            "symbol": native,
            "side": side_lower,
            "size": clean_decimal_str(qty, "0"),
            "orderType": "market" if str(order_type or "").strip().upper() == "MARKET" else "limit",
            "triggerPrice": trigger_price_text,
            "triggerType": "mark_price" if str(trigger_price_ref or "").strip().upper() == "MARK" else "fill_price",
        }
        if payload["orderType"] == "market" and side_lower == "buy":
            try:
                quote_amount_num = float(quote_amount or 0.0)
            except Exception:
                quote_amount_num = 0.0
            if quote_amount_num > 0:
                payload["size"] = clean_decimal_str(quote_amount_num, "0")
                payload["planType"] = "total"
        if payload["orderType"] == "limit":
            payload["executePrice"] = clean_decimal_str(adjust_price(order_price, tick_size), "0")
            tif = str(time_in_force or "GTC").strip().upper()
            if tif == "IOC":
                payload["force"] = "ioc"
            elif tif == "FOK":
                payload["force"] = "fok"
            else:
                payload["force"] = "gtc"
        response = await self.client._call(self.client._ensure_order_api().placePlanOrder, payload)
        row = self.client._extract_row(response)
        return str(row.get("orderId") or row.get("id") or "")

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
                or info.get("filledAmount")
                or info.get("cumExecQty")
            )
            avg_price = _to_float(order.get("average") or info.get("priceAvg") or info.get("avgPrice"))
            if avg_price <= 0 and filled_qty > 0:
                quote_value = _to_float(info.get("quoteVolume") or info.get("cumExecValue") or info.get("filledTotal"))
                if quote_value > 0:
                    avg_price = quote_value / filled_qty
            return filled_qty, avg_price

        sub_order_state = await self._fetch_plan_sub_order_status(order_id, symbol)
        if sub_order_state:
            return sub_order_state

        native = self.client._native_symbol(symbol)
        try:
            for getter in (self.client._ensure_order_api().currentPlanOrder, self.client._ensure_order_api().historyPlanOrder):
                response = await self.client._call(getter, {"symbol": native})
                data = response.get("data")
                if isinstance(data, list):
                    rows = data
                elif isinstance(data, dict):
                    rows = data.get("entrustedList") or data.get("orderList") or data.get("list") or data.get("items") or []
                else:
                    rows = []
                for row in rows:
                    if str(row.get("orderId") or row.get("id") or "") != str(order_id):
                        continue
                    plan_status = str(row.get("planStatus") or row.get("status") or "").lower()
                    child_id = row.get("executeOrderId") or row.get("triggerOrderId") or row.get("normalOrderId")
                    if child_id not in [None, ""]:
                        try:
                            child = await self.client.fetch_order(str(child_id), symbol)
                            raw = str(child.get("status") or "").lower()
                            status_map = {
                                "open": "RUNNING",
                                "closed": "FILLED",
                                "filled": "FILLED",
                                "canceled": "CANCELLED",
                                "cancelled": "CANCELLED",
                                "rejected": "FAILED",
                            }
                            filled_qty, avg_price = _fill_snapshot(child)
                            info = child.get("info") if isinstance(child.get("info"), dict) else {}
                            return _spot_bitget_conditional_payload(
                                status_map.get(raw, "UNKNOWN"),
                                avg_price,
                                filled_qty,
                                raw_status=child.get("raw_status") or info.get("status") or info.get("state") or raw,
                                order=child,
                                child_order_id=str(child_id),
                                triggered=True,
                            )
                        except Exception:
                            fallback_status_map = {
                                "cancelled": "CANCELLED",
                                "canceled": "CANCELLED",
                                "expired": "CANCELLED",
                                "fail_execute": "FAILED",
                                "fail_trigger": "FAILED",
                            }
                            parent_terminal = fallback_status_map.get(plan_status)
                            if parent_terminal:
                                return _spot_bitget_conditional_payload(
                                    parent_terminal,
                                    _to_float(row.get("priceAvg")),
                                    _to_float(row.get("baseVolume")),
                                    raw_status=plan_status,
                                    order=row,
                                    child_order_id=str(child_id),
                                    triggered=True,
                                )
                            return _spot_bitget_conditional_payload(
                                "RUNNING",
                                _to_float(row.get("priceAvg")),
                                _to_float(row.get("baseVolume")),
                                raw_status=plan_status,
                                order=row,
                                child_order_id=str(child_id),
                                triggered=True,
                            )
                    triggered_size = _to_float(row.get("baseVolume"))
                    if triggered_size > 0:
                        return _spot_bitget_conditional_payload(
                            "RUNNING",
                            _to_float(row.get("priceAvg")),
                            triggered_size,
                            raw_status=plan_status,
                            order=row,
                            child_order_id=str(child_id) if child_id not in [None, ""] else None,
                            triggered=True,
                        )
                    status_map = {
                        "not_trigger": "WAITING",
                        "live": "WAITING",
                        "triggered": "RUNNING",
                        "executed": "RUNNING",
                        "cancelled": "CANCELLED",
                        "canceled": "CANCELLED",
                        "expired": "CANCELLED",
                        "fail_trigger": "FAILED",
                        "fail_execute": "FAILED",
                    }
                    mapped = status_map.get(plan_status, "UNKNOWN")
                    return _spot_bitget_conditional_payload(
                        mapped,
                        _to_float(row.get("priceAvg")),
                        _to_float(row.get("baseVolume")),
                        raw_status=plan_status,
                        order=row,
                        child_order_id=str(child_id) if child_id not in [None, ""] else None,
                        triggered=plan_status in {"triggered", "executed"} or bool(child_id),
                    )
        except Exception:
            pass

        try:
            child = await self.client.fetch_order(str(order_id), symbol)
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
            return _spot_bitget_conditional_payload(
                status_map.get(raw, "UNKNOWN"),
                avg_price,
                filled_qty,
                raw_status=child.get("raw_status") or info.get("status") or info.get("state") or raw,
                order=child,
                child_order_id=str(order_id),
                triggered=True,
            )
        except Exception:
            pass
        return {"status": "UNKNOWN", "avg_price": 0.0, "filled_qty": 0.0, "child_order_id": None}

    async def cancel_conditional_order(self, symbol, order_id):
        if not self.client:
            await self.init_client()

        # A triggered plan and its regular order have separate cancellation APIs.
        # Resolve again on every attempt, including a trigger during cancellation.
        state = await self.get_conditional_order_status(symbol, order_id)
        if state.get("status") in {"FILLED", "CANCELLED", "FAILED"}:
            return state
        child_id = state.get("child_order_id")
        if child_id:
            return await self.client.cancel_order(str(child_id), symbol)

        native = self.client._native_symbol(symbol)
        return await self.client._call(
            self.client._ensure_order_api().cancelPlanOrder,
            {"symbol": native, "orderId": str(order_id)},
        )
