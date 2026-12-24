
from main_app.frontend_i18n import frontend_i18n as fi18n
from decimal import Decimal
from exchanges.order_errors import is_post_only_rejection
from exchanges.core import extract_execution_identity
from exchanges.contract_order_rules import get_contract_order_quantity, get_contract_order_rules
from exchanges.quantity import coin_to_driver_quantity
from .errors import normalize_gate_limit_error_message
from ._fills import gate_coin_fill_snapshot, gate_driver_fill_snapshot, gate_to_float


def _gate_order_to_float(value, default=0.0):
    return gate_to_float(value, default)


def _gate_order_fill_snapshot(order, market_info=None):
    return gate_driver_fill_snapshot(order, market_info)


def _gate_order_status_payload(order, mapped_status, avg_price, filled_driver, market_info=None):
    info = order.get("info") if isinstance(order, dict) and isinstance(order.get("info"), dict) else {}
    finish_as = str(info.get("finish_as") or "").strip()
    raw_status = finish_as.upper() if finish_as else str((order or {}).get("status") or "").upper()
    time_in_force = str(info.get("tif") or info.get("time_in_force") or info.get("timeInForce") or "").strip().upper() or None
    filled_coin, _ = gate_coin_fill_snapshot(order, market_info)
    if filled_coin <= 0:
        filled_coin = gate_to_float((order or {}).get("filled_qty_coin"), 0.0)
    return {
        "status": mapped_status,
        "raw_status": raw_status,
        "time_in_force": time_in_force,
        "cancel_reason": finish_as.upper() if finish_as else None,
        "avg_price": avg_price,
        "filled_qty": filled_coin,
        "filled_qty_coin": filled_coin,
        "filled_qty_driver": filled_driver,
        "execution_identity": extract_execution_identity(order),
        "info": info,
    }


class GateIOOrdersMixin:
    def _normalize_gate_limit_error(self, err, *, post_only=False):
        raw = str(err or "")
        normalized_msg = normalize_gate_limit_error_message(raw)
        if normalized_msg:
            return Exception(normalized_msg)
        if post_only and is_post_only_rejection(err, context="gateio_order"):
            return Exception(fi18n('ui.backend.text.post_only_would_take_rejected'))
        return err

    async def cancel_order(self, symbol, order_id):
        if not self.client:
            await self.init_client()

        order_id_str = str(order_id).strip()
        if not order_id_str or order_id_str in {"0", "0.0", "0.00"}:
            return

        def _normalize_order_id(value, parent_id=None):
            if value in [None, ""]:
                return None
            value_str = str(value).strip()
            if not value_str or value_str in {"0", "0.0", "0.00"}:
                return None
            try:
                if Decimal(value_str) == Decimal("0"):
                    return None
            except Exception:
                pass
            if parent_id and value_str == parent_id:
                return None
            return value_str

        def _pick_child_order_id(payload, parent_id=None):
            if not isinstance(payload, dict):
                return None
            for key in (
                "fired_order_id",
                "firedOrderId",
                "me_order_id",
                "meOrderId",
                "order_id",
                "orderId",
                "trade_id",
                "tradeId",
            ):
                normalized = _normalize_order_id(payload.get(key), parent_id=parent_id)
                if normalized:
                    return normalized
            return None

        cancel_targets = [order_id_str]
        try:
            trigger_order = await self.client.fetch_order(order_id_str, symbol, params={"trigger": True})
            trigger_info = trigger_order.get("info") or {}
            child_order_id = _pick_child_order_id(trigger_info, parent_id=order_id_str) or _pick_child_order_id(
                trigger_order, parent_id=order_id_str
            )
            if child_order_id and child_order_id not in cancel_targets:
                cancel_targets.insert(0, child_order_id)
        except Exception:
            pass

        for target_id in cancel_targets:
            try:
                await self.client.cancel_order(target_id, symbol)
            except Exception:
                pass

        try:
            await self.client.cancel_order(order_id_str, symbol, params={"trigger": True})
        except Exception:
            pass

    async def get_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()
        market_info = None
        try:
            market_info = await self.get_market_info(symbol)
            symbol = market_info["symbol"]
        except Exception:
            market_info = None
        try:
            order = await self.client.fetch_order(order_id, symbol)
            raw_status = order["status"]
            info = order.get("info", {})
            finish_as = info.get("finish_as")
            if raw_status == "closed":
                filled_qty, avg_price = _gate_order_fill_snapshot(order, market_info)
                left_qty = abs(_gate_order_to_float(info.get("left"), 0.0))
                finish_as_lower = str(finish_as).lower()
                cancel_states = ["cancelled", "expired", "failed", "ioc", "fok", "stp"]
                if any(state in finish_as_lower for state in cancel_states):
                    mapped = "FILLED" if filled_qty > 0 and left_qty <= 0 else "CANCELLED"
                    return _gate_order_status_payload(order, mapped, avg_price, filled_qty, market_info)
                return _gate_order_status_payload(order, "FILLED", avg_price, filled_qty, market_info)
            filled_qty, _avg_price = _gate_order_fill_snapshot(order, market_info)
            return _gate_order_status_payload(order, raw_status, 0, filled_qty, market_info)
        except Exception:
            pass
        try:
            order = await self.client.fetch_order(order_id, symbol, params={"trigger": True})
            raw_status = order["status"]
            filled_qty, avg_price = _gate_order_fill_snapshot(order, market_info)
            if raw_status == "closed":
                return _gate_order_status_payload(
                    order,
                    "FILLED" if filled_qty > 0 else "CANCELLED",
                    avg_price,
                    filled_qty,
                    market_info,
                )
            return _gate_order_status_payload(order, raw_status, avg_price, filled_qty, market_info)
        except Exception:
            return {
                "status": "UNKNOWN",
                "avg_price": 0,
                "filled_qty": 0.0,
                "filled_qty_coin": 0.0,
                "filled_qty_driver": 0.0,
            }

    async def place_limit_common(self, symbol, side, qty, price, action="OPEN", *, order_market_info=None, **kwargs):
        if not self.client:
            await self.init_client()
        market_info = await get_contract_order_rules(self, symbol, order_market_info)
        symbol = market_info["symbol"]
        qty = get_contract_order_quantity(self, qty, market_info)
        if qty <= 0:
            raise Exception(fi18n('ui.backend.text.conditional_place_stop_order_002', {'p0': str(market_info['step_size'])}))

        def _as_bool(value):
            if isinstance(value, bool):
                return value
            return str(value).strip().lower() in {"1", "true", "yes", "on"}

        params = {}
        if str(action or "").upper() == "CLOSE":
            params["reduceOnly"] = True

        post_only = _as_bool(kwargs.pop("postOnly", False))
        tif_raw = str(kwargs.pop("timeInForce", kwargs.pop("time_in_force", "GTC")) or "GTC").strip().upper()
        if post_only or tif_raw in {"PO", "POST_ONLY", "POSTONLY", "GTX"}:
            params["postOnly"] = True
            params["timeInForce"] = "poc"
        elif tif_raw == "IOC":
            params["timeInForce"] = "ioc"
        elif tif_raw == "FOK":
            params["timeInForce"] = "fok"
        else:
            params["timeInForce"] = "gtc"

        if kwargs:
            params.update(kwargs)

        try:
            response = await self.client.create_order(
                symbol,
                "limit",
                str(side or "").lower(),
                qty,
                price,
                params=params,
            )
        except Exception as exc:
            raise self._normalize_gate_limit_error(exc, post_only=post_only)
        return response["id"]

    async def edit_order(self, symbol, order_id, side, quantity, price, params=None):
        if not self.client:
            await self.init_client()
        market_info = await self.get_market_info(symbol)
        symbol = market_info["symbol"]
        quantity = coin_to_driver_quantity(self, quantity, market_info)
        if quantity <= 0:
            raise Exception(fi18n('ui.backend.text.conditional_place_stop_order_002', {'p0': str(market_info['step_size'])}))

        response = await self.client.edit_order(
            id=str(order_id),
            symbol=symbol,
            type="limit",
            side=str(side or "").lower(),
            amount=float(quantity),
            price=float(price),
            params=params or {},
        )
        new_id = response.get("id", order_id)
        return new_id, response
