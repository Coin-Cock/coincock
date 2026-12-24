
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP

from exchanges.core import extract_execution_identity
from exchanges.fill_confirmation import FillEvidenceError
from exchanges.native_clients.base import clean_decimal_str
from exchanges.native_clients.binance_client import BinanceAPIException
from exchanges.utils import dlog
from exchanges.utils import adjust_quantity


def _binance_spot_price_to_tick(value, tick_size, rounding):
    tick = Decimal(str(tick_size or "0"))
    if tick <= 0:
        return Decimal(str(value))
    price = Decimal(str(value))
    units = (price / tick).to_integral_value(rounding=rounding)
    return units * tick


class SpotBinanceTrailingMixin:
    def _binance_spot_trailing_delta_bounds(self, market_info, side, order_type):
        side_up = str(side or "").strip().upper()
        order_type_up = str(order_type or "").strip().upper()

        use_above_bounds = (
            (order_type_up in {"STOP_LOSS", "STOP_LOSS_LIMIT"} and side_up == "BUY")
            or (order_type_up in {"TAKE_PROFIT", "TAKE_PROFIT_LIMIT"} and side_up == "SELL")
        )

        if use_above_bounds:
            return (
                int(market_info.get("min_trailing_above_delta") or 0),
                int(market_info.get("max_trailing_above_delta") or 0),
            )
        return (
            int(market_info.get("min_trailing_below_delta") or 0),
            int(market_info.get("max_trailing_below_delta") or 0),
        )

    def _resolve_binance_spot_trailing_order_type(self, side, activation_price, current_price):
        side_up = str(side or "").strip().upper()
        activation_val = float(activation_price or 0.0)
        current_val = float(current_price or 0.0)
        if activation_val <= 0 or current_val <= 0:
            return "STOP_LOSS_LIMIT"
        if side_up == "BUY":
            return "TAKE_PROFIT_LIMIT" if activation_val < current_val else "STOP_LOSS_LIMIT"
        return "TAKE_PROFIT_LIMIT" if activation_val > current_val else "STOP_LOSS_LIMIT"

    def _binance_spot_trailing_limit_price(
        self,
        side,
        activation_price,
        current_price,
        callback_bips,
        tick_size,
    ):
        side_up = str(side or "").strip().upper()
        activation_dec = Decimal(str(activation_price or 0))
        current_dec = Decimal(str(current_price or 0))
        if activation_dec <= 0:
            activation_dec = current_dec
        if activation_dec <= 0:
            raise Exception(fi18n('ui.backend.text.trailing_binance_spot_trailing_limit_price_001'))

        rate = Decimal(str(callback_bips)) / Decimal("10000")
        if side_up == "BUY":
            trigger_estimate = activation_dec * (Decimal("1") + rate)
            base = max(trigger_estimate, current_dec) if current_dec > 0 else trigger_estimate
            return _binance_spot_price_to_tick(base * Decimal("1.001"), tick_size, ROUND_CEILING)

        trigger_estimate = activation_dec * (Decimal("1") - rate)
        base = min(trigger_estimate, current_dec) if current_dec > 0 else trigger_estimate
        return _binance_spot_price_to_tick(base * Decimal("0.999"), tick_size, ROUND_FLOOR)

    async def place_trailing_order(
        self,
        symbol,
        side,
        qty,
        activation_price=None,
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

        side_up = str(side or "").strip().upper()
        if side_up not in {"BUY", "SELL"}:
            raise Exception(fi18n('ui.backend.text.direction_param_invalid'))

        qty_num = float(adjust_quantity(qty, step_size))
        if qty_num <= 0:
            raise Exception(fi18n('ui.backend.text.conditional_place_stop_order_002', {'p0': str(step_size)}))

        mode = str(callback_mode or "PCT").strip().upper()
        if mode == "DIST":
            activation_base = float(activation_price or 0.0)
            if activation_base <= 0:
                raise Exception(fi18n('ui.backend.text.trailing_place_trailing_order_010'))
            rate_pct = (max(float(callback_distance or 0.0), 0.0) / activation_base) * 100.0
        else:
            rate_pct = max(float(callback_rate or 0.0), 0.0)
        if rate_pct <= 0:
            raise Exception(fi18n('ui.backend.text.trailing_place_trailing_order_006'))

        callback_bips = int(
            Decimal(str(rate_pct * 100.0)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        )
        if callback_bips <= 0:
            raise Exception(fi18n('ui.backend.text.trailing_place_trailing_order_011'))

        current_price = await self.get_rest_price(market_info["symbol"])
        activation_val = float(activation_price or 0.0)
        order_type = self._resolve_binance_spot_trailing_order_type(
            side_up,
            activation_val,
            current_price,
        )
        min_delta, max_delta = self._binance_spot_trailing_delta_bounds(market_info, side_up, order_type)
        if min_delta > 0 and callback_bips < min_delta:
            raise Exception(fi18n('ui.backend.text.trailing_place_trailing_order_012', {'p0': str(min_delta)}))
        if max_delta > 0 and callback_bips > max_delta:
            raise Exception(fi18n('ui.backend.text.trailing_place_trailing_order_013', {'p0': str(max_delta)}))

        limit_price = self._binance_spot_trailing_limit_price(
            side_up,
            activation_val,
            current_price,
            callback_bips,
            tick_size,
        )

        payload = {
            "symbol": market_info["symbol"],
            "side": side_up,
            "type": order_type,
            "quantity": clean_decimal_str(qty_num, "0"),
            "price": clean_decimal_str(limit_price, "0"),
            "time_in_force": "GTC",
            "trailing_delta": callback_bips,
            "new_order_resp_type": "FULL",
        }

        if activation_val > 0:
            rounding = ROUND_CEILING if current_price > 0 and activation_val > float(current_price) else ROUND_FLOOR
            adjusted_activation = _binance_spot_price_to_tick(activation_val, tick_size, rounding)
            tolerance = float(tick_size or 0.0) if float(tick_size or 0.0) > 0 else 0.0
            if current_price <= 0 or abs(float(adjusted_activation) - float(current_price)) > max(tolerance, 1e-12):
                payload["stop_price"] = clean_decimal_str(adjusted_activation, "0")

        response = await self._submit_new_order(**payload)
        order_id = response.get("orderId")
        if order_id in [None, ""]:
            raise Exception(fi18n('ui.backend.text.trailing_place_trailing_order_014'))
        return str(order_id)

    def _is_binance_spot_order_missing_error(self, exc):
        if isinstance(exc, BinanceAPIException):
            if exc.code == -2013:
                return True
            return "order does not exist" in str(exc).lower()
        return "order does not exist" in str(exc).lower()

    async def _normalize_binance_spot_trailing_status(self, symbol, order):
        executed_qty = float(order.get("executedQty") or 0.0)
        raw_status = str(order.get("status") or "UNKNOWN").upper()
        tracking_started = float(order.get("trailingTime") or -1) > 0
        working_started = float(order.get("workingTime") or -1) > 0 or order.get("isWorking") is True
        if raw_status == "NEW":
            status = "RUNNING" if tracking_started or working_started or executed_qty > 0 else "WAITING"
        else:
            status = raw_status
        quote_qty = float(order.get("cummulativeQuoteQty") or 0.0)
        avg_price = (quote_qty / executed_qty) if executed_qty > 0 else 0.0
        execution_identity = extract_execution_identity(order)
        if executed_qty > 0 and not execution_identity and hasattr(self, "_fetch_order_execution_identity"):
            execution_identity = await self._fetch_order_execution_identity(symbol, order.get("orderId"))
        return {
            "status": status,
            "raw_state": raw_status,
            "triggered": tracking_started or working_started or executed_qty > 0,
            "avg_price": avg_price,
            "filled_qty": executed_qty,
            "execution_identity": execution_identity,
            "reconcile_order_id": str(order.get("orderId") or "").strip() or None,
        }

    def _pick_binance_spot_order_by_id(self, orders, order_id):
        order_id_text = str(order_id or "").strip()
        if isinstance(orders, dict):
            orders = [orders]
        if not isinstance(orders, list):
            return None
        for one in orders:
            if not isinstance(one, dict):
                continue
            if str(one.get("orderId") or "").strip() == order_id_text:
                return one
        return None

    async def get_trailing_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()

        try:
            order = await self._call_api(self.client.get_order, symbol=symbol, order_id=int(order_id))
            return await self._normalize_binance_spot_trailing_status(symbol, order)
        except Exception as exc:
            if not self._is_binance_spot_order_missing_error(exc):
                raise

        open_match = None
        open_err = None
        try:
            open_orders = await self._call_api(self.client.get_open_orders, symbol=symbol)
            open_match = self._pick_binance_spot_order_by_id(open_orders, order_id)
            if open_match:
                return await self._normalize_binance_spot_trailing_status(symbol, open_match)
        except FillEvidenceError:
            raise
        except Exception as exc:
            open_err = exc

        history_match = None
        history_err = None
        try:
            history_orders = await self._call_api(self.client.all_orders, symbol=symbol, order_id=int(order_id))
            history_match = self._pick_binance_spot_order_by_id(history_orders, order_id)
            if history_match:
                return await self._normalize_binance_spot_trailing_status(symbol, history_match)
        except FillEvidenceError:
            raise
        except Exception as exc:
            history_err = exc

        dlog(
            "SYS",
            log_message(
                'exchanges_spots_binance_trailing.get_trailing_order_status_01',
                f"{symbol}",
                f"{order_id}",
                f"{'Y' if open_match else 'N'}",
                f"{'Y' if history_match else 'N'}",
                f"{open_err if open_err else '-'}",
                f"{history_err if history_err else '-'}",
            ),
        )
        return {
            "status": "UNKNOWN",
            "status_query_issue": "PARENT" if open_err or history_err else "",
            "avg_price": 0.0,
            "filled_qty": 0.0,
            "execution_identity": "",
            "reconcile_order_id": None,
        }

    async def cancel_trailing_order(self, symbol, order_id, side=None, action="OPEN"):
        return await self.cancel_order(symbol, order_id)
