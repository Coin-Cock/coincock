
from main_app.frontend_i18n import frontend_i18n as fi18n
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP

from exchanges.core import extract_execution_identity
from exchanges.fill_confirmation import FillEvidenceError

def _bitget_trailing_to_float(value, default=0.0):
    try:
        return float(value or 0.0)
    except Exception:
        return default


def _bitget_trailing_symbol(symbol):
    raw_symbol = str(symbol or "").strip()
    if ":" in raw_symbol:
        base_quote = raw_symbol.split(":")[0]
        base = base_quote.split("/")[0]
        return f"{base}USDT"
    return raw_symbol.replace("/", "").replace("_", "")


def _bitget_pick_plan_child_order_id(plan_order):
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


def _bitget_trailing_fill_snapshot(order):
    if not isinstance(order, dict):
        return 0.0, 0.0
    info = order.get("info") if isinstance(order.get("info"), dict) else {}
    filled_qty = _bitget_trailing_to_float(
        order.get("filled")
        or info.get("baseVolume")
        or info.get("filledQty")
        or info.get("cumExecQty")
    )
    avg_price = _bitget_trailing_to_float(
        order.get("average")
        or info.get("priceAvg")
        or info.get("avgPrice")
        or info.get("fillPrice")
    )
    if avg_price <= 0 and filled_qty > 0:
        quote_value = _bitget_trailing_to_float(info.get("quoteVolume") or info.get("cumExecValue"))
        if quote_value > 0:
            avg_price = quote_value / filled_qty
    return filled_qty, avg_price


def _bitget_trailing_align_price(raw_price, raw_tick_size):
    try:
        tick = Decimal(str(raw_tick_size or "0"))
        price = Decimal(str(raw_price))
        if tick <= 0 or price <= 0:
            return float(price)
        return float((price / tick).to_integral_value(rounding=ROUND_FLOOR) * tick)
    except Exception:
        return float(raw_price or 0.0)


def _bitget_map_child_status(raw_status):
    status = str(raw_status or "").strip().lower()
    if status in {"open", "new", "partially_filled", "partial"}:
        return "RUNNING"
    if status in {"closed", "filled"}:
        return "FILLED"
    if status in {"canceled", "cancelled", "expired"}:
        return "CANCELLED"
    if status in {"rejected"}:
        return "FAILED"
    return "UNKNOWN"


class BitgetTrailingMixin:
    native_trail_initial_status = "RUNNING"
    native_trail_pending_progress_key = "ui.task_card.text.progress_trail_bitget_native_effective"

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

        side_lower = str(side or "").strip().lower()
        if side_lower not in ["buy", "sell"]:
            raise Exception(fi18n('ui.backend.text.direction_param_invalid'))

        tick_size = "0"
        try:
            market_info = await self.get_market_info(symbol)
            tick_size = market_info.get("tick_size", "0")
        except Exception:
            tick_size = "0"
        activation_price = _bitget_trailing_align_price(activation_price, tick_size)

        mode = str(callback_mode or "PCT").strip().upper()
        if mode == "DIST":
            distance = max(float(callback_distance or 0.0), 0.0)
            if distance <= 0:
                raise Exception(fi18n('ui.backend.text.trailing_place_trailing_order_003'))
            callback_ratio_pct = (distance / max(float(activation_price or 0.0), 1e-12)) * 100.0
        else:
            callback_ratio_pct = max(float(callback_rate or 0.0), 0.0)
        if callback_ratio_pct <= 0:
            raise Exception(fi18n('ui.backend.text.trailing_place_trailing_order_006'))
        callback_ratio_pct = float(
            Decimal(str(callback_ratio_pct)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        )
        if callback_ratio_pct <= 0:
            callback_ratio_pct = 0.01
        callback_ratio_pct = max(0.01, min(10.0, callback_ratio_pct))

        action_up = str(action or "OPEN").strip().upper()
        if bool(reduce_only) or action_up == "CLOSE":
            hold_side = "long" if side_lower == "sell" else "short"
        else:
            hold_side = "long" if side_lower == "buy" else "short"

        params = {
            "hedged": True,
            "holdSide": hold_side,
            "reduceOnly": bool(reduce_only) or action_up == "CLOSE",
            "trailingTriggerPrice": str(activation_price),
            "trailingPercent": f"{callback_ratio_pct:.2f}",
        }
        normalized_trigger_price_ref = str(trigger_price_ref or "").strip().upper()
        if normalized_trigger_price_ref in ["MARK", "LAST"]:
            params["triggerType"] = "mark_price" if normalized_trigger_price_ref == "MARK" else "fill_price"
        order = await self.client.create_order(symbol, "market", side_lower, qty, None, params=params)
        return order["id"]

    async def cancel_trailing_order(self, symbol, order_id, side=None, action="OPEN"):
        if not self.client:
            await self.init_client()
        state = await self.get_trailing_order_status(symbol, order_id)
        if not state.get("status_query_issue") and state.get("status") in {"FILLED", "CANCELLED", "FAILED"}:
            return state
        child_id = state.get("child_order_id")
        if child_id:
            return await self.client.cancel_order(str(child_id), symbol)
        return await self.client.cancel_order(str(order_id), symbol, params={"stop": True, "planType": "track_plan"})

    async def get_trailing_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()

        async def _fetch_child_status(child_id):
            try:
                child = await self.client.fetch_order(str(child_id), symbol)
            except FillEvidenceError:
                raise
            except Exception:
                return None

            filled_qty, avg_price = _bitget_trailing_fill_snapshot(child)
            return {
                "status": _bitget_map_child_status(child.get("status")),
                "avg_price": avg_price,
                "filled_qty": filled_qty,
                "execution_identity": extract_execution_identity(child),
            }

        async def _query_plan_list(fetcher):
            response = await fetcher(
                {
                    "productType": "USDT-FUTURES",
                    "planType": "track_plan",
                    "symbol": _bitget_trailing_symbol(symbol),
                    "orderId": str(order_id),
                }
            )
            data = response.get("data") if isinstance(response, dict) else {}
            if isinstance(data, dict):
                return data.get("entrustedList") or []
            return []

        async def _normalize_plan_order(plan_order):
            plan_status = str(plan_order.get("planStatus") or "").strip().lower()
            child_order_id = _bitget_pick_plan_child_order_id(plan_order)
            execute_price = _bitget_trailing_to_float(plan_order.get("priceAvg"))
            execute_qty = _bitget_trailing_to_float(plan_order.get("baseVolume"))
            execution_identity = extract_execution_identity(plan_order)
            child_unconfirmed = False

            if plan_status in {"not_trigger", "not_triggered", "live"}:
                mapped = "RUNNING"
            elif plan_status == "triggered":
                mapped = "RUNNING"
            elif plan_status == "executed":
                mapped = "FILLED" if execute_qty > 0 or execute_price > 0 else "RUNNING"
            elif plan_status in {"cancelled", "canceled", "expired"}:
                mapped = "CANCELLED"
            elif plan_status in {"fail_execute", "fail_trigger", "failed"}:
                mapped = "FAILED"
            else:
                mapped = "UNKNOWN"

            if child_order_id:
                child_state = await _fetch_child_status(child_order_id)
                child_unconfirmed = not child_state or child_state.get("status") == "UNKNOWN"
                if child_state:
                    child_status = str(child_state.get("status") or "").strip().upper()
                    if child_status in {"FILLED", "CANCELLED", "FAILED"}:
                        mapped = child_status
                    elif child_status == "RUNNING":
                        mapped = "RUNNING"
                    if child_state.get("avg_price", 0.0) > 0:
                        execute_price = child_state["avg_price"]
                    if child_state.get("filled_qty", 0.0) > 0:
                        execute_qty = child_state["filled_qty"]
                    if child_state.get("execution_identity"):
                        execution_identity = child_state["execution_identity"]

            return {
                "status": mapped,
                "avg_price": execute_price,
                "filled_qty": execute_qty,
                "execution_identity": execution_identity,
                "child_order_id": child_order_id,
                "reconcile_order_id": child_order_id,
                "raw_status": plan_status,
                "raw_state": plan_status,
                "source": "bitget_plan_order",
                "status_query_issue": "CHILD" if child_unconfirmed else "",
            }

        lookup_failed = False
        try:
            pending_list = await _query_plan_list(self.client.privateMixGetV2MixOrderOrdersPlanPending)
            for plan_order in pending_list:
                if str(plan_order.get("orderId")) == str(order_id):
                    return await _normalize_plan_order(plan_order)
        except FillEvidenceError:
            raise
        except Exception:
            lookup_failed = True

        try:
            history_list = await _query_plan_list(self.client.privateMixGetV2MixOrderOrdersPlanHistory)
            for plan_order in history_list:
                if str(plan_order.get("orderId")) == str(order_id):
                    return await _normalize_plan_order(plan_order)
        except FillEvidenceError:
            raise
        except Exception:
            lookup_failed = True

        return {
            "status": "UNKNOWN",
            "status_query_issue": "PARENT" if lookup_failed else "",
            "avg_price": 0.0,
            "filled_qty": 0.0,
            "child_order_id": None,
            "reconcile_order_id": None,
            "raw_status": "",
        }
