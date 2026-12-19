
from main_app.frontend_i18n import frontend_i18n as fi18n
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP

from exchanges.core import extract_execution_identity
from exchanges.utils import fmt_price
from exchanges.quantity import coin_to_driver_quantity
from ._fills import gate_coin_fill_snapshot, gate_driver_fill_snapshot, gate_to_float


def _gate_trailing_to_float(value, default=0.0):
    return gate_to_float(value, default)


def _gate_trailing_align_price(raw_price, raw_tick_size):
    try:
        tick = Decimal(str(raw_tick_size or "0"))
        price = Decimal(str(raw_price))
        if tick <= 0 or price <= 0:
            return float(price)
        return float((price / tick).to_integral_value(rounding=ROUND_FLOOR) * tick)
    except Exception:
        return float(raw_price or 0.0)


class GateIOTrailingMixin:
    async def place_trailing_order(
        self,
        symbol,
        side,
        qty,
        activation_price,
        callback_rate=None,
        callback_distance=None,
        callback_mode="PCT",
        reduce_only=False,
        trigger_price_ref="LAST",
        action="OPEN",
    ):
        if not self.client:
            await self.init_client()
        market_info = await self.get_market_info(symbol)
        symbol = market_info["symbol"]
        qty = coin_to_driver_quantity(self, qty, market_info)
        if qty <= 0:
            raise Exception(fi18n('ui.backend.text.conditional_place_stop_order_002', {'p0': str(market_info['step_size'])}))

        side_lower = str(side or "").strip().lower()
        if side_lower not in ["buy", "sell"]:
            raise Exception(fi18n('ui.backend.text.direction_param_invalid'))

        mode = str(callback_mode or "PCT").strip().upper()
        tick_size = market_info.get("tick_size", "0")
        activation_price = _gate_trailing_align_price(activation_price, tick_size)
        params = {
            "triggerPrice": fmt_price(activation_price),
            "reduceOnly": bool(reduce_only) or str(action or "OPEN").strip().upper() == "CLOSE",
        }
        if mode == "DIST":
            distance = max(float(callback_distance or 0.0), 0.0)
            if distance <= 0:
                raise Exception(fi18n('ui.backend.text.trailing_place_trailing_order_003'))
            distance = _gate_trailing_align_price(distance, tick_size)
            params["trailingAmount"] = distance
        else:
            rate_pct = max(float(callback_rate or 0.0), 0.0)
            if rate_pct <= 0:
                raise Exception(fi18n('ui.backend.text.trailing_place_trailing_order_006'))
            rate_pct = float(Decimal(str(rate_pct)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
            if rate_pct <= 0:
                rate_pct = 0.01
            rate_pct = max(0.1, min(10.0, rate_pct))
            if rate_pct <= 0:
                rate_pct = 0.1
            params["trailingPercent"] = f"{rate_pct:.2f}"

        normalized_trigger_price_ref = str(trigger_price_ref or "").strip().upper()
        gate_price_type_map = {
            "LAST": 0,
            "MARK": 1,
            "INDEX": 2,
        }
        if normalized_trigger_price_ref in gate_price_type_map:
            params["price_type"] = gate_price_type_map[normalized_trigger_price_ref]
        order = await self.client.create_order(symbol, "market", side_lower, qty, None, params)
        return order["id"]

    async def get_trailing_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()
        market_info = None
        try:
            market_info = await self.get_market_info(symbol)
            symbol = market_info["symbol"]
        except Exception:
            market_info = None

        def _normalize_order_id(value):
            if value in [None, ""]:
                return None
            text = str(value).strip()
            if not text or text in {"0", "0.0", "0.00"}:
                return None
            try:
                if Decimal(text) == Decimal("0"):
                    return None
            except Exception:
                pass
            return text

        async def _fetch_child_status(child_id):
            normalized_child_id = _normalize_order_id(child_id)
            if not normalized_child_id:
                return None
            try:
                child = await self.client.fetch_order(normalized_child_id, symbol)
            except Exception:
                return None

            child_info = child.get("info") if isinstance(child.get("info"), dict) else {}
            child_raw_status = str(child.get("status") or "").strip().lower()
            finish_as = str(child_info.get("finish_as") or "").strip().lower()
            left_qty = abs(_gate_trailing_to_float(child_info.get("left"), 0.0))
            child_filled, child_avg = gate_coin_fill_snapshot(child, market_info)
            child_filled_driver, _ = gate_driver_fill_snapshot(child, market_info)
            if child_raw_status in {"open", "new", "partially_filled", "partial"}:
                mapped = "RUNNING"
            elif child_raw_status in {"closed", "filled"}:
                if "failed" in finish_as:
                    mapped = "FAILED"
                elif any(token in finish_as for token in ["cancelled", "expired", "ioc", "stp"]):
                    mapped = "FILLED" if child_filled > 0 and left_qty <= 0 else "CANCELLED"
                else:
                    mapped = "FILLED" if child_filled > 0 else "CANCELLED"
            elif child_raw_status in {"canceled", "cancelled", "expired"}:
                mapped = "CANCELLED"
            elif child_raw_status in {"rejected", "failed"}:
                mapped = "FAILED"
            else:
                mapped = "UNKNOWN"
            return {
                "status": mapped,
                "avg_price": child_avg,
                "filled_qty": child_filled,
                "filled_qty_coin": child_filled,
                "filled_qty_driver": child_filled_driver,
                "contract_filled": child_filled_driver,
                "execution_identity": extract_execution_identity(child),
                "child_order_id": normalized_child_id,
            }

        order = await self.client.fetch_order(order_id, symbol, params={"trailing": True})
        raw_status = str(order.get("status") or "").strip().lower()
        info = order.get("info") if isinstance(order.get("info"), dict) else {}
        filled_qty, avg_price = gate_coin_fill_snapshot(order, market_info)
        filled_driver, _ = gate_driver_fill_snapshot(order, market_info)
        finish_as = str(info.get("finish_as") or "").strip().lower()
        left_qty = abs(_gate_trailing_to_float(info.get("left"), 0.0))
        reconcile_order_id = str(order.get("id") or order_id or "").strip() or None
        child_order_id = _normalize_order_id(info.get("suborder_id"))
        child_state = await _fetch_child_status(child_order_id) if child_order_id else None
        execution_identity = extract_execution_identity(order)

        status_text = str(
            info.get("status")
            or info.get("reason")
            or raw_status
            or ""
        ).strip().lower()
        has_suborder = child_order_id is not None
        activated_at = str(
            info.get("activated_at")
            or info.get("activated_at_precise")
            or info.get("active_time")
            or info.get("activeTime")
            or ""
        ).strip()
        activated = _gate_trailing_to_float(activated_at, 0.0) > 0 or has_suborder

        if status_text in {"active", "activated", "running", "triggered"} or (
            raw_status in {"active", "running", "partially_filled", "partial"} and activated
        ):
            mapped = "RUNNING"
        elif raw_status in {"open", "new"}:
            mapped = "RUNNING" if activated else "WAITING"
        elif raw_status in {"closed", "filled"}:
            if "failed" in finish_as:
                mapped = "FAILED"
            elif any(token in finish_as for token in ["cancelled", "expired", "ioc", "stp"]):
                mapped = "FILLED" if filled_qty > 0 and left_qty <= 0 else "CANCELLED"
            else:
                mapped = "FILLED" if filled_qty > 0 or avg_price > 0 else "CANCELLED"
        elif raw_status in {"canceled", "cancelled", "expired"}:
            mapped = "CANCELLED"
        elif raw_status in {"rejected", "failed"}:
            mapped = "FAILED"
        else:
            mapped = "UNKNOWN"

        if child_state:
            child_status = str(child_state.get("status") or "").strip().upper()
            if child_state.get("avg_price", 0.0) > 0:
                avg_price = child_state["avg_price"]
            if child_state.get("filled_qty", 0.0) > 0:
                filled_qty = child_state["filled_qty"]
            if child_state.get("filled_qty_driver", 0.0) > 0:
                filled_driver = child_state["filled_qty_driver"]
            if child_state.get("execution_identity"):
                execution_identity = child_state["execution_identity"]
            reconcile_order_id = child_state.get("child_order_id") or reconcile_order_id
            if child_status in {"FILLED", "CANCELLED", "FAILED"}:
                mapped = child_status
            elif child_status == "RUNNING" or filled_qty > 0:
                mapped = "RUNNING"
            else:
                mapped = "UNKNOWN"
        elif child_order_id:
            mapped = "UNKNOWN"

        return {
            "status": mapped,
            "raw_state": str(order.get("raw_status") or ""),
            "source": "gate_trailing_detail",
            "avg_price": avg_price,
            "filled_qty": filled_qty,
            "filled_qty_coin": filled_qty,
            "filled_qty_driver": filled_driver,
            "contract_filled": filled_driver,
            "execution_identity": execution_identity,
            "child_order_id": child_order_id,
            "reconcile_order_id": reconcile_order_id,
        }

    async def cancel_trailing_order(self, symbol, order_id, side=None, action="OPEN"):
        if not self.client:
            await self.init_client()
        return await self.client.cancel_order(order_id, symbol, params={"trailing": True})
