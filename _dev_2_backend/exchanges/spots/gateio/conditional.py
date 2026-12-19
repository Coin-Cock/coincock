
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR

from exchanges.core import extract_execution_identity
from exchanges.native_clients.base import clean_decimal_str
from exchanges.utils import dlog


class SpotGateIOConditionalMixin:
    def _log_gate_spot_conditional_error(self, err):
        dlog("GATE-COND-SPOT", f"⚠️ {err}")

    def _spot_gate_obj_to_dict(self, raw):
        if raw is None:
            return {}
        if isinstance(raw, dict):
            return raw
        if hasattr(raw, "to_dict") and callable(raw.to_dict):
            return raw.to_dict()
        return dict(raw)

    async def _gate_spot_align_price(self, symbol, price, *, round_mode="floor"):
        try:
            await self.client.load_markets()
            market = self.client.market(symbol)
            tick = Decimal(str(((market.get("precision") or {}).get("price")) or "0"))
            value = Decimal(str(price))
            if tick <= 0:
                return clean_decimal_str(value, "0")
            rounding = ROUND_CEILING if round_mode == "ceil" else ROUND_FLOOR
            aligned = (value / tick).to_integral_value(rounding=rounding) * tick
            return clean_decimal_str(aligned, "0")
        except (InvalidOperation, ValueError, TypeError, Exception):
            return clean_decimal_str(price, "0")

    async def place_stop_order(self, symbol, side, qty, stop_price, reduce_only=False, trigger_price_ref=None):
        if not self.client:
            await self.init_client()
        gate_api = self.client._ensure_models()
        real_symbol = self.client._native_symbol(symbol)
        side_lower = str(side or "").strip().lower()
        trigger_rule = "<=" if side_lower == "sell" else ">="
        trigger_price_text = await self._gate_spot_align_price(
            symbol,
            stop_price,
            round_mode="floor" if trigger_rule == "<=" else "ceil",
        )
        req = gate_api.SpotPriceTriggeredOrder(
            trigger=gate_api.SpotPriceTrigger(
                price=trigger_price_text,
                rule=trigger_rule,
                expiration=self.client._default_trigger_expiration_seconds(),
            ),
            put=gate_api.SpotPricePutOrder(
                type="market",
                side=side_lower,
                price="0",
                amount=clean_decimal_str(qty, "0"),
                account="normal",
                time_in_force="ioc",
                text=self.client._normalize_client_text("be-spot-stop"),
            ),
            market=real_symbol,
        )
        try:
            response = await self.client._call(self.client._ensure_spot_api().create_spot_price_triggered_order, req)
        except Exception as exc:
            self._log_gate_spot_conditional_error(exc)
            raise
        info = self._spot_gate_obj_to_dict(response)
        return str(info.get("id") or "")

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
        gate_api = self.client._ensure_models()
        real_symbol = self.client._native_symbol(symbol)
        order_type_up = "MARKET" if str(order_type or "").strip().upper() == "MARKET" else "LIMIT"
        put_price = "0" if order_type_up == "MARKET" else clean_decimal_str(order_price, "0")
        tif = "ioc" if order_type_up == "MARKET" else str(time_in_force or "GTC").strip().lower()
        if order_type_up == "LIMIT" and tif not in {"gtc", "ioc"}:
            raise Exception(f"gate_spot_conditional_tif_unsupported:{tif.upper()}")
        side_lower = str(side or "").strip().lower()
        trigger_rule = "<=" if str(trigger_condition or "").strip() == "<=" else ">="
        trigger_price_text = await self._gate_spot_align_price(
            symbol,
            trigger_price,
            round_mode="floor" if trigger_rule == "<=" else "ceil",
        )
        if order_type_up == "LIMIT":
            put_price = await self._gate_spot_align_price(
                symbol,
                order_price,
                round_mode="floor",
            )
        req = gate_api.SpotPriceTriggeredOrder(
            trigger=gate_api.SpotPriceTrigger(
                price=trigger_price_text,
                rule=trigger_rule,
                expiration=self.client._default_trigger_expiration_seconds(),
            ),
            put=gate_api.SpotPricePutOrder(
                type="market" if order_type_up == "MARKET" else "limit",
                side=side_lower,
                price=put_price,
                amount=clean_decimal_str(qty, "0"),
                account="normal",
                time_in_force=tif,
                text=self.client._normalize_client_text("cond-spot"),
            ),
            market=real_symbol,
        )
        try:
            response = await self.client._call(self.client._ensure_spot_api().create_spot_price_triggered_order, req)
        except Exception as exc:
            self._log_gate_spot_conditional_error(exc)
            raise
        info = self._spot_gate_obj_to_dict(response)
        return str(info.get("id") or "")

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
            filled_qty = _to_float(order.get("filled") or info.get("filled_amount"))
            avg_price = _to_float(order.get("average") or info.get("avg_deal_price"))
            if avg_price <= 0 and filled_qty > 0:
                quote_value = _to_float(info.get("filled_total"))
                if quote_value > 0:
                    avg_price = quote_value / filled_qty
            return filled_qty, avg_price

        def _child_status_payload(child, child_order_id):
            raw = str(child.get("status") or "").lower()
            info = child.get("info") if isinstance(child.get("info"), dict) else {}
            finish_as = str(info.get("finish_as") or info.get("finishAs") or "").strip().lower()
            tif = str(info.get("time_in_force") or info.get("timeInForce") or "").strip().upper()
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
            return {
                "status": status_map.get(raw, "UNKNOWN"),
                "raw_status": (finish_as or info.get("status") or raw or "").upper(),
                "time_in_force": tif or None,
                "cancel_reason": finish_as.upper() if finish_as else None,
                "triggered": True,
                "avg_price": avg_price,
                "filled_qty": filled_qty,
                "child_order_id": str(child_order_id),
                "execution_identity": extract_execution_identity(child),
                "info": info,
            }

        try:
            response = await self.client._call(
                self.client._ensure_spot_api().get_spot_price_triggered_order,
                str(order_id),
            )
            info = self._spot_gate_obj_to_dict(response)
            status = str(info.get("status") or "").strip().lower()
            reason = str(info.get("reason") or "").strip()
            put = info.get("put") if isinstance(info.get("put"), dict) else {}
            parent_tif = str(put.get("time_in_force") or put.get("timeInForce") or "").strip().upper()
            fired_order_id = info.get("fired_order_id") or info.get("firedOrderId")
            if fired_order_id not in [None, "", 0, "0"]:
                try:
                    child = await self.client.fetch_order(str(fired_order_id), symbol)
                    return _child_status_payload(child, fired_order_id)
                except Exception:
                    return {
                        "status": "RUNNING",
                        "raw_status": status.upper(),
                        "time_in_force": parent_tif or None,
                        "cancel_reason": reason.upper() if reason else None,
                        "triggered": True,
                        "avg_price": 0.0,
                        "filled_qty": 0.0,
                        "child_order_id": str(fired_order_id),
                        "execution_identity": extract_execution_identity(info),
                        "info": info,
                    }

            status_map = {
                "open": "WAITING",
                "finish": "RUNNING",
                "finished": "RUNNING",
                "cancelled": "CANCELLED",
                "canceled": "CANCELLED",
                "expired": "CANCELLED",
                "failed": "FAILED",
            }
            if status in {"finish", "finished"}:
                return {
                    "status": "RUNNING",
                    "raw_status": status.upper(),
                    "time_in_force": parent_tif or None,
                    "cancel_reason": reason.upper() if reason else None,
                    "triggered": True,
                    "avg_price": 0.0,
                    "filled_qty": 0.0,
                    "child_order_id": str(fired_order_id) if fired_order_id not in [None, "", 0, "0"] else None,
                    "execution_identity": extract_execution_identity(info),
                    "info": info,
                }
            return {
                "status": status_map.get(status, "UNKNOWN"),
                "raw_status": status.upper(),
                "time_in_force": parent_tif or None,
                "cancel_reason": reason.upper() if reason else None,
                "triggered": False,
                "avg_price": 0.0,
                "filled_qty": 0.0,
                "child_order_id": str(fired_order_id) if fired_order_id not in [None, "", 0, "0"] else None,
                "execution_identity": extract_execution_identity(info),
                "info": info,
            }
        except Exception:
            pass

        try:
            child = await self.client.fetch_order(str(order_id), symbol)
            return _child_status_payload(child, order_id)
        except Exception:
            return {"status": "UNKNOWN", "avg_price": 0.0, "filled_qty": 0.0, "child_order_id": None}

    async def cancel_conditional_order(self, symbol, order_id):
        if not self.client:
            await self.init_client()

        # 每次撤单重新确认父子单关系，覆盖取消期间恰好触发的情况。
        state = await self.get_conditional_order_status(symbol, order_id)
        if state.get("status") in {"FILLED", "CANCELLED", "FAILED"}:
            return state
        child_id = state.get("child_order_id")
        if child_id:
            return await self.client.cancel_order(str(child_id), symbol)

        return await self.client._call(
            self.client._ensure_spot_api().cancel_spot_price_triggered_order,
            str(order_id),
        )
