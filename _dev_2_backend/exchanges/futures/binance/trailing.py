
from main_app.frontend_i18n import frontend_i18n as fi18n
from decimal import Decimal, ROUND_HALF_UP

from exchanges.core import extract_execution_identity
from exchanges.fill_confirmation import FillEvidenceError
from exchanges.utils import adjust_price, adjust_quantity


class BinanceTrailingMixin:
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
        step_size = market_info["step_size"]
        tick_size = market_info["tick_size"]

        final_qty = adjust_quantity(qty, step_size)
        if float(final_qty) <= 0:
            raise Exception(fi18n('ui.backend.text.trailing_place_trailing_order_001'))
        final_activation = None
        try:
            activation_val = float(activation_price or 0.0)
        except Exception:
            activation_val = 0.0
        if activation_val > 0:
            adjusted_activation = adjust_price(activation_val, tick_size)
            if float(adjusted_activation) <= 0:
                raise Exception(fi18n('ui.backend.text.trailing_place_trailing_order_002'))
            final_activation = adjusted_activation

        mode = str(callback_mode or "PCT").strip().upper()
        if mode == "DIST":
            distance = max(float(callback_distance or 0.0), 0.0)
            if distance <= 0:
                raise Exception(fi18n('ui.backend.text.trailing_place_trailing_order_003'))
            if final_activation is None or float(final_activation) <= 0:
                raise Exception(fi18n('ui.backend.text.trailing_place_trailing_order_004'))
            raw_rate_pct = (distance / float(final_activation)) * 100.0
        else:
            raw_rate_pct = max(float(callback_rate or 0.0), 0.0)

        callback_rate_pct = max(0.1, min(10.0, raw_rate_pct))
        callback_rate_pct = float(
            Decimal(str(callback_rate_pct)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        )
        if callback_rate_pct < 0.1:
            callback_rate_pct = 0.1
        callback_rate_text = f"{callback_rate_pct:.2f}"

        normalized_trigger_price_ref = str(trigger_price_ref or "LAST").strip().upper()
        if normalized_trigger_price_ref not in ["MARK", "LAST"]:
            normalized_trigger_price_ref = "LAST"
        working_type = "MARK_PRICE" if normalized_trigger_price_ref == "MARK" else "CONTRACT_PRICE"

        side_up = str(side or "").strip().upper()
        if side_up not in ["BUY", "SELL"]:
            raise Exception(fi18n('ui.backend.text.direction_param_invalid'))

        action_up = str(action or "OPEN").strip().upper()
        if action_up == "CLOSE" or bool(reduce_only):
            position_side = "SHORT" if side_up == "BUY" else "LONG"
        else:
            position_side = "LONG" if side_up == "BUY" else "SHORT"

        params = {
            "symbol": symbol,
            "side": side_up,
            "quantity": final_qty,
            "positionSide": position_side,
            "type": "TRAILING_STOP_MARKET",
            "algoType": "CONDITIONAL",
            "workingType": working_type,
            "callbackRate": callback_rate_text,
        }
        if final_activation is not None and float(final_activation) > 0:
            params["activatePrice"] = str(final_activation)

        result = await self._create_algo_order(**params)
        algo_id = result.get("algoId") or result.get("algo_id") or result.get("id")
        if algo_id in [None, ""]:
            raise Exception(fi18n('ui.backend.text.trailing_place_trailing_order_005'))
        if not hasattr(self, "_binance_trailing_activated"):
            self._binance_trailing_activated = {}
        self._binance_trailing_activated[str(algo_id)] = final_activation is None
        return str(algo_id)

    async def get_trailing_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()

        def _map_binance_status(raw_status):
            status = str(raw_status or "").strip().upper()
            if status in {"FILLED", "EXECUTED", "FINISHED"}:
                return "FILLED"
            if status in {"CANCELED", "CANCELLED", "EXPIRED"}:
                return "CANCELLED"
            if status in {"REJECTED", "FAILED"}:
                return "FAILED"
            if status in {"NEW"}:
                return "WAITING"
            if status in {"WORKING", "TRIGGERING", "TRIGGERED", "PARTIALLY_FILLED", "PARTIAL"}:
                return "RUNNING"
            return "UNKNOWN"

        async def _fetch_execution_identity(target_order_id):
            try:
                trades = await self.client.fetch_my_trades(symbol, params={"orderId": target_order_id})
            except Exception:
                trades = []
            return extract_execution_identity({"fills": trades})

        algo_order = {}
        try:
            algo_response = await self._get_algo_order(symbol=symbol, algo_id=order_id)
            algo_order = self._extract_algo_payload(algo_response)
        except FillEvidenceError:
            raise
        except Exception:
            return {"status": "UNKNOWN", "status_query_issue": "PARENT"}

        actual_order_id = str(algo_order.get("actualOrderId") or "").strip() or None
        algo_status = _map_binance_status(algo_order.get("algoStatus") or algo_order.get("status"))
        actual_price = float(algo_order.get("actualPrice") or 0.0)
        trigger_time = 0
        try:
            trigger_time = int(float(algo_order.get("triggerTime") or 0))
        except Exception:
            trigger_time = 0

        if algo_status == "WAITING" and (
            actual_order_id
            or actual_price > 0
            or trigger_time > 0
        ):
            algo_status = "RUNNING"
        if algo_status == "WAITING":
            # NEW covers both inactive and tracking stages; lock the phase after activation.
            if not hasattr(self, "_binance_trailing_activated"):
                self._binance_trailing_activated = {}
            activated = self._binance_trailing_activated.get(str(order_id), False)
            activation_price = float(algo_order.get("activatePrice") or 0)
            side = str(algo_order.get("side") or "").upper()
            if not activated and activation_price > 0 and side in {"BUY", "SELL"}:
                try:
                    current_price = float(await (
                        self.get_mark_price(symbol) if algo_order.get("workingType") == "MARK_PRICE"
                        else self.get_rest_price(symbol)
                    ) or 0)
                    if current_price > 0:
                        activated = current_price <= activation_price if side == "BUY" else current_price >= activation_price
                except Exception:
                    pass
            if activated:
                self._binance_trailing_activated[str(order_id)] = True
                algo_status = "RUNNING"

        if actual_order_id:
            try:
                child_order = await self.client.futures_get_order(symbol=symbol, orderId=actual_order_id)
                mapped = _map_binance_status(child_order.get("status"))
                if mapped == "WAITING":
                    mapped = "RUNNING"
                filled_qty = float(child_order.get("executedQty") or 0.0)
                execution_identity = extract_execution_identity(child_order)
                if filled_qty > 0 and not execution_identity:
                    execution_identity = await _fetch_execution_identity(actual_order_id)
                return {
                    "status": mapped if mapped != "UNKNOWN" else algo_status,
                    "avg_price": float(child_order.get("avgPrice") or 0.0),
                    "filled_qty": filled_qty,
                    "execution_identity": execution_identity,
                    "child_order_id": actual_order_id,
                    "reconcile_order_id": actual_order_id,
                }
            except FillEvidenceError:
                raise
            except Exception:
                return {
                    "status": "UNKNOWN", "status_query_issue": "CHILD",
                    "child_order_id": actual_order_id, "reconcile_order_id": actual_order_id,
                }

        return {
            "status": algo_status,
            "avg_price": 0.0,
            "filled_qty": 0.0,
            "execution_identity": extract_execution_identity(algo_order),
            "child_order_id": actual_order_id,
            "reconcile_order_id": actual_order_id,
        }
