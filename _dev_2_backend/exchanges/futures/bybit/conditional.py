
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.core import extract_execution_identity


def _bybit_conditional_to_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


class BybitConditionalMixin:
    async def place_stop_order(self, symbol, side, qty, stop_price, reduce_only=False, trigger_price_ref=None):
        if not self.client:
            await self.init_client()
        side_lower = side.lower()

        trigger_direction = 1 if side_lower == "buy" else 2
        if reduce_only:
            pos_idx = 1 if side_lower == "sell" else 2
        else:
            pos_idx = 1 if side_lower == "buy" else 2

        params = {
            "triggerPrice": str(stop_price),
            "triggerDirection": trigger_direction,
            "category": "linear",
            "positionIdx": pos_idx,
        }
        normalized_trigger_price_ref = str(trigger_price_ref or "").strip().upper()
        if normalized_trigger_price_ref in ["MARK", "LAST"]:
            params["triggerBy"] = "MarkPrice" if normalized_trigger_price_ref == "MARK" else "LastPrice"
        if reduce_only:
            params["reduceOnly"] = True

        order = await self.client.create_order(symbol, "Market", side_lower, qty, params=params)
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

        side_lower = str(side or "").strip().lower()
        if side_lower not in {"buy", "sell"}:
            raise Exception(fi18n('ui.backend.text.direction_param_invalid'))

        action_up = str(action or "OPEN").strip().upper()
        if bool(reduce_only) or action_up == "CLOSE":
            pos_idx = 1 if side_lower == "sell" else 2
        else:
            pos_idx = 1 if side_lower == "buy" else 2

        trigger_direction = 1 if str(trigger_condition or "").strip() == ">=" else 2
        params = {
            "triggerPrice": str(trigger_price),
            "triggerDirection": trigger_direction,
            "category": "linear",
            "positionIdx": pos_idx,
        }
        if bool(reduce_only) or action_up == "CLOSE":
            params["reduceOnly"] = True

        trigger_ref = str(trigger_price_ref or "LAST").strip().upper()
        trigger_ref_map = {"MARK": "MarkPrice", "LAST": "LastPrice", "INDEX": "IndexPrice"}
        if trigger_ref not in trigger_ref_map:
            raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_007'))
        params["triggerBy"] = trigger_ref_map[trigger_ref]

        order_type_up = "MARKET" if str(order_type or "").strip().upper() == "MARKET" else "LIMIT"
        if order_type_up == "LIMIT":
            tif_raw = str(time_in_force or "GTC").strip().upper()
            if tif_raw in {"PO", "POST_ONLY", "POSTONLY", "GTX", "POST-ONLY"}:
                tif = "PostOnly"
            elif tif_raw in {"GTC", "IOC", "FOK"}:
                tif = tif_raw
            else:
                tif = "GTC"
            params["timeInForce"] = tif
            if float(order_price or 0) <= 0:
                raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_003'))
            create_type = "limit"
            create_price = float(order_price)
        else:
            create_type = "market"
            create_price = None

        order = await self.client.create_order(
            symbol,
            create_type,
            side_lower,
            qty,
            create_price,
            params=params,
        )
        return order["id"]

    async def get_conditional_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()
        try:
            def _norm(value):
                return (
                    str(value or "")
                    .strip()
                    .lower()
                    .replace(" ", "")
                    .replace("_", "")
                    .replace("-", "")
                )

            def _norm_id(value):
                raw = str(value or "").strip()
                if raw.endswith(".0"):
                    raw = raw[:-2]
                return raw

            def _is_nonzero(value):
                raw = str(value or "").strip()
                if raw in {"", "0", "0.0", "0.00", "None", "none", "null", "NULL"}:
                    return False
                try:
                    return float(raw) != 0.0
                except Exception:
                    return True

            def _classify_open_order_type(order_obj):
                if not isinstance(order_obj, dict):
                    return "unknown"
                info_obj = order_obj.get("info") if isinstance(order_obj.get("info"), dict) else {}
                order_filter_norm = _norm(info_obj.get("orderFilter") or info_obj.get("order_filter"))
                if order_filter_norm == "order":
                    return "order"
                if "stop" in order_filter_norm or order_filter_norm in {"tpslorder", "conditionorder"}:
                    return "stop"
                trigger_keys = (
                    "triggerPrice",
                    "trigger_price",
                    "triggerPx",
                    "stopPrice",
                    "stop_price",
                    "stopPx",
                    "base_price",
                )
                has_trigger_field = any(_is_nonzero(info_obj.get(key)) for key in trigger_keys)
                if has_trigger_field:
                    order_status_norm = _norm(info_obj.get("orderStatus"))
                    if order_status_norm and order_status_norm not in {
                        "untriggered",
                        "nottriggered",
                        "pendingtrigger",
                    }:
                        return "order"
                    return "stop"
                return "unknown"

            def _extract_raw_set(order_obj):
                info_obj = order_obj.get("info") if isinstance(order_obj, dict) else {}
                info_obj = info_obj if isinstance(info_obj, dict) else {}
                raw_candidates = [
                    info_obj.get("stopOrderStatus"),
                    info_obj.get("triggerStatus"),
                    info_obj.get("orderStatus"),
                    info_obj.get("status"),
                    order_obj.get("status") if isinstance(order_obj, dict) else None,
                ]
                return {_norm(item) for item in raw_candidates if str(item or "").strip()}

            async def _find_open_order_by_filter(target_order_id, order_filter):
                target_id = _norm_id(target_order_id)
                params_list = [{"category": "linear", "orderFilter": order_filter}]
                for params in params_list:
                    try:
                        open_orders = await self.client.fetch_open_orders(symbol, params=params)
                    except Exception:
                        continue
                    for one in open_orders or []:
                        if not isinstance(one, dict):
                            continue
                        if _norm_id(one.get("id")) != target_id:
                            continue
                        detected_type = _classify_open_order_type(one)
                        expected = "order" if order_filter == "Order" else "stop"
                        if detected_type == expected:
                            return one
                        if expected == "order" and detected_type == "unknown":
                            return one
                return None

            async def _fetch_execution_identity(target_order_id):
                try:
                    trades = await self.client.fetch_my_trades(
                        symbol,
                        params={"orderId": target_order_id, "category": "linear"},
                    )
                except Exception:
                    trades = []
                return extract_execution_identity({"fills": trades})

            order = await self.client.fetch_order(
                order_id,
                symbol,
                params={"category": "linear"},
            )
            info = order.get("info") if isinstance(order, dict) else {}
            info = info if isinstance(info, dict) else {}

            raw_set = _extract_raw_set(order)
            primary_raw = _norm(order.get("status"))
            is_explicit_waiting = bool(raw_set & {"untriggered", "nottriggered", "pendingtrigger"})
            has_triggered_trace = bool(
                raw_set & {"triggered", "active", "deactivatedactive", "partiallyfilled", "partfilled"}
            )

            trigger_time_raw = (
                info.get("triggerTime")
                or info.get("triggeredTime")
                or info.get("triggeredAt")
                or info.get("triggered_at")
                or ""
            )
            trigger_time_norm = str(trigger_time_raw).strip()
            if trigger_time_norm and trigger_time_norm not in {"0", "0.0", "0.00"}:
                has_triggered_trace = True

            filled_qty = _bybit_conditional_to_float(
                order.get("filled") or info.get("cumExecQty") or info.get("cum_exec_qty"),
                0.0,
            )
            status_time_in_force = info.get("timeInForce") or info.get("time_in_force")
            avg_price = _bybit_conditional_to_float(order.get("average") or info.get("avgPrice"), 0.0)
            if avg_price <= 0 and filled_qty > 0:
                executed_value = _bybit_conditional_to_float(
                    info.get("cumExecValue") or info.get("cum_exec_value"),
                    0.0,
                )
                if executed_value > 0:
                    avg_price = executed_value / filled_qty
            child_order_id = (
                info.get("orderId")
                or info.get("triggerOrderId")
                or info.get("childOrderId")
                or info.get("execOrderId")
                or order.get("id")
            )
            child_order_id = str(child_order_id).strip() if child_order_id not in [None, ""] else None
            order_id_str = _norm_id(order_id)
            if child_order_id and order_id_str and _norm_id(child_order_id) != order_id_str:
                has_triggered_trace = True

            if not has_triggered_trace and not is_explicit_waiting:
                stop_order_type = _norm(info.get("stopOrderType") or info.get("stop_order_type"))
                has_trigger_origin = bool(stop_order_type) or any(
                    _is_nonzero(info.get(key))
                    for key in ("triggerPrice", "trigger_price", "stopPrice", "stop_price")
                )
                if has_trigger_origin:
                    bybit_order_status = _norm(info.get("orderStatus"))
                    if bybit_order_status and bybit_order_status not in {
                        "untriggered",
                        "nottriggered",
                        "pendingtrigger",
                    }:
                        has_triggered_trace = True

            if raw_set & {"canceled", "cancelled", "deactivated", "cancel"}:
                mapped = "CANCELLED"
            elif raw_set & {"rejected", "reject"}:
                mapped = "FAILED"
            elif raw_set & {"closed", "filled", "executed", "completed"}:
                mapped = "FILLED"
            elif has_triggered_trace:
                mapped = "RUNNING"
            elif is_explicit_waiting:
                mapped = "WAITING"
            elif primary_raw in {"partiallyfilled"} or filled_qty > 0:
                mapped = "RUNNING"
            elif primary_raw in {"open", "new"}:
                mapped = "WAITING"
            else:
                mapped = "UNKNOWN"

            if mapped == "WAITING":
                if has_triggered_trace:
                    mapped = "RUNNING"
                else:
                    try:
                        open_normal_order = await _find_open_order_by_filter(order_id_str, "Order")
                        open_stop_order = await _find_open_order_by_filter(order_id_str, "StopOrder")
                        if open_normal_order is not None:
                            mapped = "RUNNING"
                        elif open_stop_order is not None:
                            open_raw_set = _extract_raw_set(open_stop_order)
                            if open_raw_set & {"triggered", "active", "deactivatedactive", "partiallyfilled", "partfilled"}:
                                mapped = "RUNNING"
                            elif open_raw_set & {"canceled", "cancelled", "deactivated", "cancel"}:
                                mapped = "CANCELLED"
                            elif open_raw_set & {"rejected", "reject"}:
                                mapped = "FAILED"
                            else:
                                mapped = "WAITING"
                        else:
                            mapped = "WAITING"
                    except Exception:
                        mapped = "WAITING"

            tif_norm = str(status_time_in_force or "").strip().upper().replace("-", "_")
            if tif_norm in {"POSTONLY", "POST_ONLY", "PO", "GTX"}:
                tif_norm = "PO"
            elif tif_norm not in {"GTC", "IOC", "FOK"}:
                tif_norm = status_time_in_force
            raw_status = str(
                info.get("orderStatus")
                or info.get("stopOrderStatus")
                or info.get("triggerStatus")
                or info.get("status")
                or order.get("status")
                or ""
            ).strip().upper()
            cancel_reason = info.get("cancelType") or info.get("rejectReason") or info.get("cancelReason")
            cancel_type_norm = str(info.get("cancelType") or "").strip().lower()
            triggered = bool(has_triggered_trace or filled_qty > 0)
            if mapped == "CANCELLED" and tif_norm in {"IOC", "FOK"} and triggered and cancel_type_norm not in {"cancelbyuser", "cancel_by_user", "user"}:
                cancel_reason = tif_norm
                raw_status = tif_norm
            execution_identity = extract_execution_identity(order)
            if filled_qty > 0 and not execution_identity:
                execution_identity = await _fetch_execution_identity(child_order_id or order_id)

            return {
                "status": mapped,
                "raw_status": raw_status,
                "avg_price": avg_price,
                "filled_qty": filled_qty,
                "time_in_force": tif_norm,
                "cancel_reason": cancel_reason,
                "child_order_id": child_order_id,
                "triggered": triggered,
                "execution_identity": execution_identity,
                "info": info,
            }
        except Exception:
            return {"status": "UNKNOWN", "avg_price": 0.0, "filled_qty": 0.0, "child_order_id": None}
