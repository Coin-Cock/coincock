
from main_app.log_text import log_message
from exchanges.utils import dlog
from exchanges.core import extract_execution_identity

from .trailing_handle import parse_bybit_trailing_order_id


def _bybit_orders_to_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _bybit_orders_fill_snapshot(order):
    if not isinstance(order, dict):
        return 0.0, 0.0
    info = order.get("info") if isinstance(order.get("info"), dict) else {}
    filled_qty = _bybit_orders_to_float(
        order.get("filled") or info.get("cumExecQty") or info.get("cumFilledQty"),
        0.0,
    )
    avg_price = _bybit_orders_to_float(order.get("average") or info.get("avgPrice"), 0.0)
    if avg_price <= 0 and filled_qty > 0:
        executed_value = _bybit_orders_to_float(info.get("cumExecValue"), 0.0)
        if executed_value > 0:
            avg_price = executed_value / filled_qty
    return filled_qty, avg_price


def _bybit_orders_pick_time_in_force(order):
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


def _bybit_orders_status_payload(order, mapped_status, avg_price, filled_qty):
    info = order.get("info") if isinstance(order, dict) and isinstance(order.get("info"), dict) else {}
    raw_status = str(
        (order or {}).get("raw_status")
        or info.get("orderStatus")
        or info.get("stopOrderStatus")
        or info.get("status")
        or (order or {}).get("status")
        or ""
    ).strip().upper()
    tif = _bybit_orders_pick_time_in_force(order)
    cancel_reason = (order or {}).get("cancel_reason") or info.get("cancelType") or info.get("rejectReason")
    cancel_type_norm = str(info.get("cancelType") or "").strip().lower()
    if mapped_status == "CANCELLED" and tif in {"IOC", "FOK"} and cancel_type_norm not in {"cancelbyuser", "cancel_by_user", "user"}:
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


class BybitOrdersMixin:
    def _resolve_log_tag(self, task_id=None):
        task_text = str(task_id or "").strip()
        if task_text:
            return task_text if task_text.startswith("GRID01-") else f"GRID01-{task_text}"
        return "SYS"

    def _is_benign_cancel_error(self, exc):
        text = str(exc or "").strip().lower()
        if not text:
            return False
        return (
            "order not exists or too late to cancel" in text
            or "errcode: 110001" in text
            or "not modified" in text
            or "errcode: 34040" in text
        )

    async def cancel_order(self, symbol, order_id, task_id=None):
        if not self.client:
            await self.init_client()

        if parse_bybit_trailing_order_id(order_id):
            await self.cancel_trailing_order(symbol, order_id, task_id=task_id)
            return

        try:
            await self.client.cancel_order(order_id, symbol, params={"category": "linear"})
            return
        except Exception as exc:
            if self._is_benign_cancel_error(exc):
                return
            raise

    async def cancel_trailing_order(self, symbol, order_id, side=None, action="CLOSE", task_id=None):
        if not self.client:
            await self.init_client()

        handle = parse_bybit_trailing_order_id(order_id)
        if not handle:
            try:
                await self.client.cancel_order(order_id, symbol, params={"category": "linear", "orderFilter": "StopOrder"})
            except Exception as exc:
                if not self._is_benign_cancel_error(exc):
                    raise
            return

        await self.client.load_markets()
        payload = {
            "category": "linear",
            "symbol": self.client.market(symbol)["id"],
            "tpslMode": "Full",
            "positionIdx": handle["position_idx"],
            "trailingStop": "0",
        }
        try:
            await self.client.privatePostV5PositionTradingStop(payload)
            dlog(self._resolve_log_tag(task_id), log_message(
                'exchanges_futures_bybit_orders.cancel_trailing_order_01',
                f"{order_id}",
                f"{payload}",
            ))
        except Exception as exc:
            if self._is_benign_cancel_error(exc):
                return
            raise

    async def get_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()
        async def _fetch_execution_identity(target_order_id):
            try:
                trades = await self.client.fetch_my_trades(
                    symbol,
                    params={"orderId": target_order_id, "category": "linear"},
                )
            except Exception:
                trades = []
            return extract_execution_identity({"fills": trades})

        try:
            order = await self.client.fetch_order(
                order_id,
                symbol,
                params={"category": "linear"},
            )
            status_map = {
                "open": "PENDING",
                "closed": "FILLED",
                "canceled": "CANCELLED",
                "rejected": "FAILED",
            }
            raw = order.get("status", "").lower()
            if raw == "untriggered":
                mapped = "PENDING"
            elif raw == "triggered":
                mapped = "FILLED"
            elif raw == "deactivated":
                mapped = "CANCELLED"
            else:
                mapped = status_map.get(raw, "UNKNOWN")
            filled_qty, avg_price = _bybit_orders_fill_snapshot(order)
            payload = _bybit_orders_status_payload(order, mapped, avg_price, filled_qty)
            if filled_qty > 0 and not payload.get("execution_identity"):
                payload["execution_identity"] = await _fetch_execution_identity(order_id)
            return payload
        except Exception:
            return {"status": "UNKNOWN", "avg_price": 0, "filled_qty": 0.0}

    async def fetch_order(self, order_id, symbol):
        if not self.client:
            await self.init_client()

        res = await self.client.fetch_order(
            order_id,
            symbol,
            params={"category": "linear"},
        )
        filled_qty = float(res.get("filled", 0))
        execution_identity = extract_execution_identity(res)
        if filled_qty > 0 and not execution_identity:
            try:
                trades = await self.client.fetch_my_trades(
                    symbol,
                    params={"orderId": order_id, "category": "linear"},
                )
            except Exception:
                trades = []
            execution_identity = extract_execution_identity({"fills": trades})
        return {
            "id": res.get("id", order_id),
            "status": res.get("status", "unknown"),
            "filled": filled_qty,
            "average": float(res.get("average", 0)) if res.get("average") else None,
            "price": float(res.get("price", 0)),
            "execution_identity": execution_identity,
            "info": res.get("info", res),
        }

    async def place_limit_common(self, symbol, side, qty, price, action="OPEN", **kwargs):
        if not self.client:
            await self.init_client()

        def _as_bool(value):
            if isinstance(value, bool):
                return value
            return str(value).strip().lower() in {"1", "true", "yes", "on"}

        pos_idx = 0
        side_lower = side.lower()
        if action == "OPEN":
            pos_idx = 1 if side_lower == "buy" else 2
        else:
            pos_idx = 1 if side_lower == "sell" else 2

        params = {"category": "linear", "positionIdx": pos_idx}
        if action == "CLOSE":
            params["reduceOnly"] = True

        post_only = _as_bool(kwargs.pop("postOnly", False))
        tif_raw = str(kwargs.pop("timeInForce", kwargs.pop("time_in_force", "GTC")) or "GTC").strip().upper()
        if post_only or tif_raw in {"PO", "POST_ONLY", "POSTONLY", "GTX"}:
            params["timeInForce"] = "PostOnly"
        elif tif_raw in {"IOC", "FOK", "GTC"}:
            params["timeInForce"] = tif_raw

        if kwargs:
            params.update(kwargs)

        res = await self.client.create_order(symbol, "limit", side_lower, qty, price, params=params)
        return res["id"]

    async def edit_order(self, symbol, order_id, side, quantity, price, params=None):
        if not self.client:
            await self.init_client()

        req_params = {"category": "linear"}
        req_params.update(params or {})
        res = await self.client.edit_order(
            id=str(order_id),
            symbol=symbol,
            type="limit",
            side=side.lower(),
            amount=float(quantity),
            price=float(price),
            params=req_params,
        )
        new_id = res.get("id", order_id)
        return new_id, res
