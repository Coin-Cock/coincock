
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.core import extract_execution_identity
from exchanges.utils import adjust_quantity, align_price_to_tick


class BinanceConditionalMixin:
    async def place_stop_order(self, symbol, side, qty, stop_price, reduce_only=False, trigger_price_ref="MARK"):
        return await self.place_conditional_order(
            symbol, side, qty, stop_price,
            trigger_condition=">=" if str(side or "").strip().upper() == "BUY" else "<=",
            order_type="MARKET",
            reduce_only=reduce_only,
            trigger_price_ref=trigger_price_ref or "MARK",
        )

    def _resolve_conditional_order_type(self, side, trigger_condition, order_type):
        side_up = str(side or "").strip().upper()
        cond = "<=" if str(trigger_condition or "").strip() == "<=" else ">="
        normalized_order_type = "MARKET" if str(order_type or "").strip().upper() == "MARKET" else "LIMIT"

        use_stop_family = (cond == ">=" and side_up == "BUY") or (cond == "<=" and side_up == "SELL")
        if normalized_order_type == "MARKET":
            return "STOP_MARKET" if use_stop_family else "TAKE_PROFIT_MARKET"
        return "STOP" if use_stop_family else "TAKE_PROFIT"

    def _extract_algo_payload(self, raw_data):
        if not isinstance(raw_data, dict):
            return {}
        data = raw_data.get("data")
        if isinstance(data, dict):
            return data
        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict):
                    return item
            return {}
        return raw_data

    def _extract_conditional_child_order_ids(self, algo_order, parent_order_id=None):
        if not isinstance(algo_order, dict):
            return []

        parent_id = str(parent_order_id).strip() if parent_order_id not in [None, ""] else None
        child_ids = []

        def _append(value):
            if value in [None, ""]:
                return
            value_str = str(value).strip()
            if value_str in {"", "0", "-1"}:
                return
            if parent_id and value_str == parent_id:
                return
            if value_str not in child_ids:
                child_ids.append(value_str)

        def _walk(node):
            if isinstance(node, dict):
                for key, value in node.items():
                    key_lower = str(key or "").strip().lower()
                    if key_lower in {
                        "actualorderid",
                        "triggeredorderid",
                        "triggerorderid",
                        "childorderid",
                        "executedorderid",
                        "realorderid",
                        "workingorderid",
                        "orderid",
                    }:
                        _append(value)
                    elif "order" in key_lower and "id" in key_lower and "algo" not in key_lower:
                        _append(value)
                    _walk(value)
            elif isinstance(node, list):
                for item in node:
                    _walk(item)

        _walk(algo_order)
        return child_ids

    def _has_conditional_trigger_trace(self, algo_order):
        if not isinstance(algo_order, dict):
            return False

        def _is_positive_time(value):
            raw = str(value or "").strip()
            if raw in {"", "0", "0.0", "0.00", "-1", "-1.0"}:
                return False
            try:
                return float(raw) > 0
            except Exception:
                return True

        trigger_flags = [
            algo_order.get("triggerStatus"),
            algo_order.get("triggerState"),
            algo_order.get("triggerResult"),
            algo_order.get("triggered"),
            algo_order.get("isTriggered"),
        ]
        for flag in trigger_flags:
            flag_up = str(flag or "").strip().upper()
            if flag_up in {"TRIGGERED", "SUCCESS", "TRUE", "1", "YES"}:
                return True

        for key in ("triggerTime", "triggeredTime", "triggeredAt", "triggerTs", "activateTime", "activateTs"):
            if _is_positive_time(algo_order.get(key)):
                return True

        for key in ("executedQty", "filledQty", "cumQty", "cumExecutedQty"):
            try:
                if float(algo_order.get(key) or 0.0) > 0:
                    return True
            except Exception:
                pass

        child_ids = self._extract_conditional_child_order_ids(algo_order)
        return len(child_ids) > 0

    def _normalize_conditional_status(self, raw_status):
        status_up = str(raw_status or "").strip().upper()
        if status_up in {"WAITING", "PENDING", "UNTRIGGERED", "NOT_TRIGGER", "NOT_TRIGGERED", "NEW", "LIVE"}:
            return "WAITING"
        if status_up in {"RUNNING", "OPEN", "TRIGGERED", "PARTIAL", "PARTIALLY_FILLED", "WORKING"}:
            return "RUNNING"
        if status_up in {"FILLED", "COMPLETED", "EXECUTED", "CLOSED", "SUCCESS"}:
            return "FILLED"
        if status_up in {"CANCELLED", "CANCELED", "EXPIRED", "DEACTIVATED"}:
            return "CANCELLED"
        if status_up in {"FAILED", "REJECTED", "ORDER_FAILED"}:
            return "FAILED"
        return "UNKNOWN"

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

        side_up = str(side or "").strip().upper()
        if side_up not in {"BUY", "SELL"}:
            raise Exception(fi18n('ui.backend.text.direction_param_invalid'))

        trigger_ref = str(trigger_price_ref or "LAST").strip().upper()
        if trigger_ref not in {"MARK", "LAST"}:
            raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_001'))
        working_type = "MARK_PRICE" if trigger_ref == "MARK" else "CONTRACT_PRICE"

        market_info = await self.get_market_info(symbol)
        step_size = market_info["step_size"]
        tick_size = market_info["tick_size"]

        final_qty = adjust_quantity(qty, step_size)
        if float(final_qty) <= 0:
            raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_002'))

        final_trigger_price = align_price_to_tick(trigger_price, tick_size)
        if not final_trigger_price.is_finite() or final_trigger_price <= 0:
            raise Exception(fi18n('ui.backend.text.trigger_price_invalid'))

        cond_order_type = self._resolve_conditional_order_type(
            side=side_up,
            trigger_condition=trigger_condition,
            order_type=order_type,
        )

        action_up = str(action or "OPEN").strip().upper()
        if bool(reduce_only) or action_up == "CLOSE":
            position_side = "SHORT" if side_up == "BUY" else "LONG"
        else:
            position_side = "LONG" if side_up == "BUY" else "SHORT"

        algo_params = {
            "symbol": symbol,
            "side": side_up,
            "type": cond_order_type,
            "quantity": final_qty,
            "algoType": "CONDITIONAL",
            "triggerPrice": format(final_trigger_price, "f"),
            "positionSide": position_side,
            "workingType": working_type,
            "priceProtect": True,
        }

        normalized_order_type = "MARKET" if str(order_type or "").strip().upper() == "MARKET" else "LIMIT"
        if normalized_order_type == "LIMIT":
            final_order_price = align_price_to_tick(order_price or 0, tick_size)
            if not final_order_price.is_finite() or final_order_price <= 0:
                raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_003'))
            tif_raw = str(time_in_force or "GTC").strip().upper()
            if tif_raw in {"PO", "POST_ONLY", "POSTONLY", "GTX", "POST-ONLY"}:
                tif = "GTX"
            elif tif_raw in {"GTC", "IOC", "FOK"}:
                tif = tif_raw
            else:
                tif = "GTC"
            algo_params["price"] = format(final_order_price, "f")
            algo_params["timeInForce"] = tif

        try:
            algo_res = await self._create_algo_order(**algo_params)
        except Exception as exc:
            raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_004', {'p0': str(exc)}))

        algo_data = self._extract_algo_payload(algo_res)
        algo_id = (
            algo_data.get("algoId")
            or algo_res.get("algoId")
            or algo_data.get("orderId")
            or algo_res.get("orderId")
            or algo_data.get("id")
            or algo_res.get("id")
        )
        if algo_id in [None, ""]:
            raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_005', {'p0': str(algo_res)}))
        return algo_id

    async def get_conditional_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()

        async def _fetch_execution_identity(target_order_id):
            try:
                trades = await self.client.fetch_my_trades(symbol, params={"orderId": target_order_id})
            except Exception:
                trades = []
            return extract_execution_identity({"fills": trades})

        try:
            algo_res = await self._get_algo_order(symbol=symbol, algo_id=order_id)
            algo_order = self._extract_algo_payload(algo_res)
            child_order_id = None
            execution_identity = extract_execution_identity(algo_order)
            child_quantity_confirmed = False

            raw_status = algo_order.get("status") or algo_order.get("algoStatus") or algo_order.get("state") or ""
            raw_exchange_status = str(raw_status or "").strip().upper()
            status_time_in_force = (
                algo_order.get("timeInForce")
                or algo_order.get("time_in_force")
            )
            executed_qty = float(
                algo_order.get("executedQty")
                or algo_order.get("filledQty")
                or algo_order.get("cumQty")
                or algo_order.get("cumExecutedQty")
                or 0.0
            )
            avg_price = float(
                algo_order.get("avgPrice")
                or algo_order.get("avgFillPrice")
                or algo_order.get("averagePrice")
                or 0.0
            )

            child_order_ids = self._extract_conditional_child_order_ids(
                algo_order,
                parent_order_id=order_id,
            )
            if child_order_ids:
                child_order_id = child_order_ids[0]

            for one_child_id in child_order_ids:
                try:
                    child_order = await self.client.futures_get_order(symbol=symbol, orderId=one_child_id)
                    child_status = str(child_order.get("status", "")).strip().upper()
                    child_time_in_force = child_order.get("timeInForce") or child_order.get("time_in_force")
                    child_filled = float(child_order.get("executedQty") or 0.0)
                    child_avg = float(child_order.get("avgPrice") or 0.0)
                    child_quantity_confirmed = child_order.get("executedQty") not in (None, "")
                    if child_filled > 0:
                        executed_qty = child_filled
                    if child_avg > 0:
                        avg_price = child_avg
                    child_execution_identity = extract_execution_identity(child_order)
                    if child_filled > 0 and not child_execution_identity:
                        child_execution_identity = await _fetch_execution_identity(one_child_id)
                    if child_execution_identity:
                        execution_identity = child_execution_identity
                    if child_status == "FILLED":
                        raw_status = "FILLED"
                        raw_exchange_status = child_status
                    elif child_status in {"PARTIALLY_FILLED", "NEW"}:
                        raw_status = "RUNNING"
                        raw_exchange_status = child_status
                    elif child_status in {"CANCELED", "EXPIRED"}:
                        raw_status = "CANCELLED"
                        raw_exchange_status = child_status
                    elif child_status == "REJECTED":
                        raw_status = "FAILED"
                        raw_exchange_status = child_status
                    if child_time_in_force:
                        status_time_in_force = child_time_in_force
                    child_order_id = one_child_id
                    break
                except Exception:
                    continue

            normalized_status = self._normalize_conditional_status(raw_status)
            if normalized_status == "WAITING" and self._has_conditional_trigger_trace(algo_order):
                normalized_status = "RUNNING"
            triggered = self._has_conditional_trigger_trace(algo_order)
            return {
                "status": normalized_status,
                "raw_status": raw_exchange_status or str(raw_status or "").strip().upper(),
                "time_in_force": status_time_in_force,
                "triggered": triggered,
                "fill_quantity_confirmed": child_quantity_confirmed if triggered else None,
                "avg_price": avg_price,
                "filled_qty": executed_qty,
                "execution_identity": execution_identity,
                "child_order_id": str(child_order_id) if child_order_id not in [None, ""] else None,
                "info": algo_order,
            }
        except Exception:
            pass

        try:
            order = await self.client.futures_get_order(symbol=symbol, orderId=order_id)
            raw_status = str(order.get("status", "")).upper()
            executed_qty = float(order.get("executedQty") or 0.0)
            avg_price = float(order.get("avgPrice") or 0.0)
            execution_identity = extract_execution_identity(order)
            if executed_qty > 0 and not execution_identity:
                execution_identity = await _fetch_execution_identity(order_id)

            if raw_status == "FILLED":
                normalized_status = "FILLED"
            elif raw_status in {"CANCELED", "EXPIRED"}:
                normalized_status = "CANCELLED"
            elif raw_status in {"REJECTED"}:
                normalized_status = "FAILED"
            elif raw_status in {"PARTIALLY_FILLED"}:
                normalized_status = "RUNNING"
            elif raw_status == "NEW":
                normalized_status = "RUNNING"
            else:
                normalized_status = "UNKNOWN"

            return {
                "status": normalized_status,
                "raw_status": raw_status,
                "time_in_force": order.get("timeInForce") or order.get("time_in_force"),
                "triggered": raw_status in {"FILLED", "PARTIALLY_FILLED", "NEW", "CANCELED", "EXPIRED"},
                "avg_price": avg_price,
                "filled_qty": executed_qty,
                "execution_identity": execution_identity,
                "child_order_id": None,
                "info": order,
            }
        except Exception:
            return {"status": "UNKNOWN", "avg_price": 0.0, "filled_qty": 0.0, "child_order_id": None}
