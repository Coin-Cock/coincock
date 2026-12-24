
from main_app.frontend_i18n import frontend_i18n as fi18n
import time
from decimal import Decimal, ROUND_HALF_UP

from exchanges.core import extract_execution_identity
from exchanges.fill_confirmation import FillEvidenceError

from .trailing_handle import (
    build_bybit_trailing_order_id,
    parse_bybit_trailing_order_id,
)


class BybitTrailingMixin:
    @staticmethod
    def _bybit_trailing_to_float(value, default=0.0):
        try:
            return float(value)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _bybit_trailing_to_int(value, default=0):
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return default

    async def _fetch_bybit_trailing_fill_snapshot(self, symbol, handle, now_ms):
        handle_id = build_bybit_trailing_order_id(handle["position_idx"], handle["side"], handle["created_ms"])
        settings = getattr(self, "_bybit_trailing_settings", {}).get(handle_id)
        if settings is None:
            return 0.0, 0.0, ""
        native_id = settings.get("exchange_order_id")
        if native_id:
            order = await self.client.fetch_order(native_id, symbol, params={"orderFilter": "StopOrder"})
        else:
            order = await self.client.find_trailing_order(symbol, handle["position_idx"], handle["side"], handle["created_ms"])
        if order is None:
            return 0.0, 0.0, ""
        settings["exchange_order_id"] = order["id"]
        settings["order_status"] = order["status"]
        filled = self._bybit_trailing_to_float(order.get("filled"), 0.0)
        average = self._bybit_trailing_to_float(order.get("average"), 0.0)
        identity = extract_execution_identity(order)
        if filled > 0 and str(order.get("info", {}).get("orderType")).lower() == "market":
            identity = "taker"
        return filled, average, identity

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

        action_up = str(action or "OPEN").strip().upper()
        if (not bool(reduce_only)) and action_up != "CLOSE":
            raise Exception(fi18n('ui.backend.text.trailing_place_trailing_order_007'))

        mode = str(callback_mode or "PCT").strip().upper()
        if mode == "DIST":
            distance_abs = max(float(callback_distance or 0.0), 0.0)
        else:
            rate_pct = max(float(callback_rate or 0.0), 0.0)
            if rate_pct <= 0:
                raise Exception(fi18n('ui.backend.text.trailing_place_trailing_order_006'))
            rate_pct = max(0.1, min(100.0, rate_pct))
            rate_pct = float(Decimal(str(rate_pct)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
            if rate_pct < 0.1:
                rate_pct = 0.1
            distance_abs = max(float(activation_price or 0.0) * (rate_pct / 100.0), 0.0)
        if distance_abs <= 0:
            raise Exception(fi18n('ui.backend.text.trailing_place_trailing_order_008'))

        market_info = await self.get_market_info(symbol)
        symbol = market_info["symbol"]
        await self.client.load_markets()
        market = self.client.market(symbol)

        pos_idx = await self.client.resolve_position_idx(symbol, side_lower, reduce_only=True)
        payload = {
            "category": "linear",
            "symbol": market["id"],
            "tpslMode": "Full",
            "positionIdx": pos_idx,
            "trailingStop": str(distance_abs),
        }
        try:
            activation_val = float(activation_price or 0.0)
        except Exception:
            activation_val = 0.0
        if activation_val > 0:
            payload["activePrice"] = str(activation_val)

        created_ms = int(time.time() * 1000)
        response = await self.client.privatePostV5PositionTradingStop(payload)
        ret_code = response.get("retCode")
        if ret_code not in [None, 0, "0"]:
            raise Exception(fi18n('ui.backend.text.trailing_place_trailing_order_009', {'p0': str(ret_code), 'p1': str(response.get('retMsg') or response)}))
        handle_id = build_bybit_trailing_order_id(pos_idx, side_lower, created_ms)
        if not hasattr(self, "_bybit_trailing_settings"):
            self._bybit_trailing_settings = {}
        self._bybit_trailing_settings[handle_id] = {
            "activation_price": activation_val,
            "activated": activation_val <= 0,
            "exchange_order_id": None,
        }
        return handle_id

    async def get_trailing_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()

        handle = parse_bybit_trailing_order_id(order_id)
        if not handle:
            return await self.get_order_status(symbol, order_id)

        now_ms = int(time.time() * 1000)
        settings = getattr(self, "_bybit_trailing_settings", {}).get(str(order_id))
        child_query_failed = False
        try:
            fill_qty, avg_price, execution_identity = await self._fetch_bybit_trailing_fill_snapshot(symbol, handle, now_ms)
        except FillEvidenceError:
            raise
        except Exception:
            child_query_failed = True
            fill_qty, avg_price, execution_identity = 0.0, 0.0, ""
        native_id = settings.get("exchange_order_id") if settings else ""
        terminal = {"closed": "FILLED", "canceled": "CANCELLED", "rejected": "FAILED"}
        native_status = settings.get("order_status") if settings else None
        if not child_query_failed and native_status in terminal:
            status = terminal[native_status] if native_status != "closed" or fill_qty > 0 else "UNKNOWN"
            return {"status": status, "avg_price": avg_price, "filled_qty": fill_qty,
                    "execution_identity": execution_identity, "reconcile_order_id": native_id, "child_order_id": native_id}

        try:
            rows = await self.client.fetch_position_rows(symbol=symbol, params={"category": "linear"})
        except FillEvidenceError:
            raise
        except Exception:
            return {"status": "UNKNOWN", "status_query_issue": "POSITION", "avg_price": avg_price,
                    "filled_qty": fill_qty, "execution_identity": execution_identity,
                    "reconcile_order_id": native_id, "child_order_id": native_id}

        target_row = None
        target_idx = int(handle.get("position_idx", -1))
        for row in rows or []:
            row_idx = self._bybit_trailing_to_int(row.get("positionIdx"), -1)
            if row_idx == target_idx:
                target_row = row
                break

        grace_ms = 5000
        if not target_row:
            if child_query_failed:
                return {"status": "UNKNOWN", "status_query_issue": "CHILD",
                        "reconcile_order_id": native_id, "child_order_id": native_id}
            if now_ms - int(handle.get("created_ms") or 0) <= grace_ms:
                return {"status": "PENDING", "avg_price": avg_price, "filled_qty": fill_qty, "execution_identity": execution_identity, "reconcile_order_id": ""}
            if fill_qty > 0:
                return {"status": "FILLED", "avg_price": avg_price, "filled_qty": fill_qty, "execution_identity": execution_identity, "reconcile_order_id": ""}
            return {"status": "UNKNOWN", "avg_price": 0.0, "filled_qty": 0.0, "execution_identity": "", "reconcile_order_id": ""}

        size = float(target_row.get("size") or 0.0)
        trailing_stop = float(target_row.get("trailingStop") or 0.0)
        active_price = (
            settings["activation_price"] if settings is not None
            else 0.0
        )
        # Position mark and liquidation prices do not determine trailing activation.
        current_price = 0.0
        if active_price > 0 and not (settings and settings["activated"]):
            try:
                current_price = float(await self.get_rest_price(symbol) or 0.0)
            except Exception:
                pass
        if size <= 0:
            status = "FILLED" if fill_qty > 0 else "UNKNOWN"
        elif trailing_stop > 0:
            if active_price > 0 and current_price > 0:
                position_side = str(target_row.get("side") or "").strip().lower()
                is_long_position = target_idx == 1 or position_side == "buy"
                activated = current_price >= active_price if is_long_position else current_price <= active_price
                if settings is not None:
                    settings["activated"] = settings["activated"] or activated
                    activated = settings["activated"]
                status = "RUNNING" if activated else "WAITING"
            elif settings is not None:
                status = "RUNNING" if settings["activated"] else "WAITING"
            else:
                status = "UNKNOWN"
        elif now_ms - int(handle.get("created_ms") or 0) <= grace_ms:
            status = "WAITING"
        else:
            status = "CANCELLED"
        return {
            "status": status,
            "avg_price": avg_price,
            "filled_qty": fill_qty,
            "execution_identity": execution_identity,
            "reconcile_order_id": native_id or "",
            "child_order_id": native_id,
            "status_query_issue": "CHILD" if child_query_failed else "",
        }
