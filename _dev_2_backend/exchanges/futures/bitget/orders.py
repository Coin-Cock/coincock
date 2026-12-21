
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.core import extract_execution_identity
from exchanges.fill_confirmation import explicit_zero_fill, market_order_status


def _bitget_orders_to_float(value, default=0.0):
    try:
        return float(value or 0.0)
    except Exception:
        return default


def _bitget_orders_fill_snapshot(order):
    if not isinstance(order, dict):
        return 0.0, 0.0
    info = order.get("info") if isinstance(order.get("info"), dict) else {}
    filled_qty = _bitget_orders_to_float(
        order.get("filled")
        or info.get("baseVolume")
        or info.get("filledQty")
        or info.get("cumExecQty")
    )
    avg_price = _bitget_orders_to_float(
        order.get("average")
        or info.get("priceAvg")
        or info.get("avgPrice")
        or info.get("fillPrice")
    )
    if avg_price <= 0 and filled_qty > 0:
        quote_value = _bitget_orders_to_float(info.get("quoteVolume") or info.get("cumExecValue"))
        if quote_value > 0:
            avg_price = quote_value / filled_qty
    return filled_qty, avg_price


def _bitget_orders_pick_time_in_force(order):
    if not isinstance(order, dict):
        return None
    info = order.get("info") if isinstance(order.get("info"), dict) else {}
    for value in (
        order.get("time_in_force"),
        order.get("timeInForce"),
        info.get("force"),
        info.get("timeInForceValue"),
        info.get("timeInForce"),
        info.get("time_in_force"),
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


def _bitget_orders_status_payload(order, mapped_status, avg_price, filled_qty):
    info = order.get("info") if isinstance(order, dict) and isinstance(order.get("info"), dict) else {}
    raw_status = str(
        (order or {}).get("raw_status")
        or info.get("state")
        or info.get("status")
        or info.get("planStatus")
        or (order or {}).get("status")
        or ""
    ).strip().upper()
    tif = _bitget_orders_pick_time_in_force(order)
    cancel_reason = (order or {}).get("cancel_reason")
    if mapped_status == "CANCELLED" and tif in {"IOC", "FOK"}:
        cancel_reason = tif
        raw_status = tif
    return {
        "status": mapped_status,
        "raw_status": raw_status,
        "time_in_force": tif,
        "cancel_reason": cancel_reason,
        "avg_price": avg_price,
        "filled_qty": filled_qty,
        "execution_identity": extract_execution_identity(order),
        "info": info,
    }


class BitgetOrdersMixin:
    async def fetch_order_for_confirmation(self, order_id, symbol):
        client = await self._ensure_client()
        return await client.fetch_order(str(order_id), symbol, params={"include_execution_identity": False})

    async def get_order_status_for_confirmation(self, symbol, order_id):
        order = await self.fetch_order_for_confirmation(order_id, symbol)
        filled_qty, avg_price = _bitget_orders_fill_snapshot(order)
        result = _bitget_orders_status_payload(order, market_order_status(order), avg_price, filled_qty)
        result["fill_quantity_confirmed"] = filled_qty > 0 or explicit_zero_fill(order)
        return result

    async def cancel_order(self, symbol, order_id):
        if not self.client:
            await self.init_client()

        try:
            await self.client.cancel_order(order_id, symbol)
            return
        except Exception:
            pass

        for plan_type in ("normal_plan", "moving_plan", "track_plan", "profit_loss"):
            try:
                await self.client.cancel_order(
                    order_id,
                    symbol,
                    params={"stop": True, "planType": plan_type},
                )
                return
            except Exception:
                continue

    async def get_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()

        try:
            order = await self.client.fetch_order(order_id, symbol)
            status_map = {
                "open": "PENDING",
                "closed": "FILLED",
                "canceled": "CANCELLED",
                "rejected": "FAILED",
            }
            raw = str(order.get("status") or "").lower()
            mapped = status_map.get(raw, "UNKNOWN")
            if mapped != "UNKNOWN":
                filled_qty, avg_price = _bitget_orders_fill_snapshot(order)
                return _bitget_orders_status_payload(order, mapped, avg_price, filled_qty)
        except Exception:
            pass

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
                    if str(order.get("orderId")) == str(order_id):
                        return _bitget_orders_status_payload({"info": order}, "PENDING", 0, 0.0)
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
                    plan_status = str(order.get("planStatus", "")).lower()
                    if plan_status in ["executed", "triggered"]:
                        filled_qty = float(order.get("baseVolume") or 0)
                        avg_price = float(order.get("priceAvg") or 0)
                        if filled_qty > 0 and avg_price > 0:
                            return _bitget_orders_status_payload({"info": order}, "FILLED", avg_price, filled_qty)
                        return _bitget_orders_status_payload({"info": order}, "PENDING", 0, 0.0)
                    if plan_status in ["cancelled", "fail_trigger", "fail_execute", "expired"]:
                        return _bitget_orders_status_payload(
                            {"info": order},
                            "CANCELLED",
                            _bitget_orders_to_float(order.get("priceAvg")),
                            _bitget_orders_to_float(order.get("baseVolume")),
                        )
                    if plan_status in ["live", "not_trigger"]:
                        return _bitget_orders_status_payload({"info": order}, "PENDING", 0, 0.0)
                    return _bitget_orders_status_payload({"info": order}, "UNKNOWN", 0, 0.0)
            except Exception:
                pass
        except Exception:
            pass

        return {"status": "UNKNOWN", "avg_price": 0, "filled_qty": 0.0}

    async def place_limit_common(self, symbol, side, qty, price, action="OPEN", **kwargs):
        if not self.client:
            await self.init_client()

        def _as_bool(value):
            if isinstance(value, bool):
                return value
            return str(value).strip().lower() in {"1", "true", "yes", "on"}

        side_lower = str(side or "").lower()
        if str(action or "").upper() == "OPEN":
            hold_side = "long" if side_lower == "buy" else "short"
        else:
            hold_side = "long" if side_lower == "sell" else "short"

        params = {"hedged": True, "holdSide": hold_side}
        if str(action or "").upper() == "CLOSE":
            params["reduceOnly"] = True

        post_only = _as_bool(kwargs.pop("postOnly", False))
        tif_raw = str(kwargs.pop("timeInForce", kwargs.pop("time_in_force", "GTC")) or "GTC").strip().upper()
        if post_only or tif_raw in {"PO", "POST_ONLY", "POSTONLY", "GTX"}:
            params["timeInForceValue"] = "post_only"
            params["timeInForce"] = "post_only"
        elif tif_raw == "IOC":
            params["timeInForceValue"] = "ioc"
            params["timeInForce"] = "ioc"
        elif tif_raw == "FOK":
            params["timeInForceValue"] = "fok"
            params["timeInForce"] = "fok"
        else:
            params["timeInForceValue"] = "gtc"
            params["timeInForce"] = "gtc"

        if kwargs:
            params.update(kwargs)

        response = await self.client.create_order(symbol, "limit", side_lower, qty, price, params=params)
        return response["id"]

    async def edit_order(self, symbol, order_id, side, quantity, price, params=None):
        raise Exception(fi18n('ui.backend.text.orders_edit_order_001'))
