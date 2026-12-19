from exchanges.core import extract_execution_identity


def _spot_hl_conditional_to_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _spot_hl_conditional_filled_qty(order):
    if not isinstance(order, dict):
        return 0.0
    for node in (order, order.get("info") if isinstance(order.get("info"), dict) else {}):
        filled_payload = node.get("filled") if isinstance(node, dict) else None
        if isinstance(filled_payload, dict):
            filled_qty = _spot_hl_conditional_to_float(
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
            filled_qty = _spot_hl_conditional_to_float(
                filled_payload.get("totalSz")
                or filled_payload.get("total_sz")
                or filled_payload.get("filledSz")
                or filled_payload.get("sz"),
                0.0,
            )
            if filled_qty > 0:
                return filled_qty
    filled_qty = _spot_hl_conditional_to_float(order.get("filled"), 0.0)
    if filled_qty > 0:
        return filled_qty
    info = order.get("info") if isinstance(order.get("info"), dict) else {}
    original_qty = _spot_hl_conditional_to_float(info.get("origSz"), 0.0)
    remaining_qty = _spot_hl_conditional_to_float(info.get("sz"), 0.0)
    if original_qty > 0:
        return max(original_qty - remaining_qty, 0.0)
    return _spot_hl_conditional_to_float(info.get("totalSz"), 0.0)


def _spot_hl_conditional_avg_price(order):
    if not isinstance(order, dict):
        return 0.0
    for node in (order, order.get("info") if isinstance(order.get("info"), dict) else {}):
        filled_payload = node.get("filled") if isinstance(node, dict) else None
        if isinstance(filled_payload, dict):
            avg_price = _spot_hl_conditional_to_float(
                filled_payload.get("avgPx")
                or filled_payload.get("avg_px")
                or filled_payload.get("avgPrice")
                or filled_payload.get("average"),
                0.0,
            )
            if avg_price > 0:
                return avg_price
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
            avg_price = _spot_hl_conditional_to_float(
                filled_payload.get("avgPx")
                or filled_payload.get("avg_px")
                or filled_payload.get("avgPrice")
                or filled_payload.get("average"),
                0.0,
            )
            if avg_price > 0:
                return avg_price
    info = order.get("info") if isinstance(order.get("info"), dict) else {}
    avg_price = _spot_hl_conditional_to_float(info.get("avgPx") or order.get("average"), 0.0)
    if avg_price > 0:
        return avg_price
    fills = order.get("fills") if isinstance(order.get("fills"), list) else []
    total_qty = 0.0
    total_value = 0.0
    for fill in fills:
        if not isinstance(fill, dict):
            continue
        qty = _spot_hl_conditional_to_float(fill.get("amount") or fill.get("sz"), 0.0)
        price = _spot_hl_conditional_to_float(fill.get("price") or fill.get("px"), 0.0)
        if qty > 0 and price > 0:
            total_qty += qty
            total_value += qty * price
    return total_value / total_qty if total_qty > 0 and total_value > 0 else 0.0


class SpotHyperliquidConditionalMixin:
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
        params = {"triggerPrice": str(stop_price)}
        order = await self.client.create_order(
            symbol=symbol,
            type="market",
            side=str(side or "").lower(),
            amount=qty,
            price=float(stop_price),
            params=params,
        )
        return order["id"]

    async def get_conditional_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()
        try:
            order = await self.client.fetch_order(order_id, symbol)
            raw_status = str(order.get("status") or "").lower()
            info = order.get("info") or {}
            info_state = str(info.get("status") or info.get("state") or "").lower()
            filled_qty = _spot_hl_conditional_filled_qty(order)
            avg_price = _spot_hl_conditional_avg_price(order)

            if raw_status == "open":
                mapped = "RUNNING" if filled_qty > 0 or "trigger" in info_state else "WAITING"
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

    async def cancel_conditional_order(self, symbol, order_id):
        if not self.client:
            await self.init_client()
        return await self.client.cancel_order(order_id, symbol)
