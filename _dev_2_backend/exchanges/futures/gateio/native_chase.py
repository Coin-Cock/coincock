"""Gate 交易所原生 CHASE 的提交、真实成交统计和终态撤单核对。"""

from main_app.log_text import log_message
import asyncio
import time
import uuid
from decimal import Decimal

from exchanges.quantity import coin_to_driver_quantity, driver_to_coin_quantity
from exchanges.fill_confirmation import FillEvidenceError, explicit_zero_fill, market_order_status, resolve_terminal_fill, unknown_order
from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n
from strategies.order_submission import submit_prepared_order


def gate_chase_snapshot(order, market_info, adapter):
    fill_amount = abs(float(order["fill_amount"]))
    filled = driver_to_coin_quantity(adapter, fill_amount, market_info)
    average = float(order.get("average_fill_price") or 0)
    raw_status = str(order["status_code"]).lower()
    state = str(order["status"]).lower()
    if state == "open":
        status = "RUNNING"
    elif state != "finished":
        status = "UNKNOWN"
    elif order.get("error_label") or raw_status in {"failed", "rejected"}:
        status = "FAILED"
    elif filled > 0 and fill_amount >= abs(float(order["amount"])):
        status = "FILLED"
    elif raw_status in {"cancelled", "canceled", "expired"}:
        status = "CANCELLED"
    else:
        status = "UNKNOWN"
    child = str(order["suborder_id"])
    return {
        "order_id": str(order["id"]),
        "child_order_id": child if child != "0" else None,
        "status": status, "raw_state": raw_status,
        "filled_qty": filled, "filled_qty_coin": filled,
        "total_qty": driver_to_coin_quantity(adapter, abs(float(order["amount"])), market_info),
        "avg_price": average,
        "filled_source": "real_gate_chase_fill_amount",
        "price_source": "real_gate_chase_average_fill_price" if average > 0 else "none",
        "execution_identity": "maker" if filled > 0 else "",
        "limit_price": float(order["suborder_price"]),
        "price_limit": float(order["price_limit"]),
        "error_label": order.get("error_label", ""),
    }


class GateIONativeChaseMixin:
    async def place_native_chase_limit_order(
        self, symbol, side, qty, action, native_chase_type, native_chase_value,
        chase_stop_type, chase_stop_value,
    ):
        client = await self._ensure_client()
        market = await self._resolve_market(symbol, client=client)
        side = str(side).lower()
        if side not in {"buy", "sell"}:
            raise ValueError(fi18n("ui.backend.text.direction_param_invalid"))
        size = Decimal(str(qty)) * (1 if side == "buy" else -1)
        payload = {
            "contract": market["id"], "amount": format(size, "f"),
            "price_limit": "0", "reduce_only": str(action).upper() == "CLOSE",
            "is_dual_mode": True,
            "position_mode": "dual_plus",
            "pos_margin_mode": self.order_margin_mode(),
            "text": "t-chase-" + uuid.uuid4().hex[:16],
            "price_type": 2 if native_chase_value > 0 else 1,
        }
        if chase_stop_value > 0:
            if chase_stop_type == "PRICE":
                payload["price_limit"] = format(Decimal(str(chase_stop_value)), "f")
            elif chase_stop_type == "DISTANCE":
                payload["offset_limit"] = format(Decimal(str(chase_stop_value)), "f")
            else:
                raise ValueError(fi18n("ui.backend.text.gate_native_chase_invalid"))
        if native_chase_value > 0:
            payload["price_gap_type"] = 2 if native_chase_type == "ratio" else 1
            payload["price_gap_value"] = format(Decimal(str(native_chase_value)), "f")
        order_id = await client.create_native_chase(payload)
        dlog("GATE-CHASE", log_message(
            'exchanges_futures_gateio_native_chase.place_native_chase_limit_order_01',
            f"{order_id}",
            f"{payload}",
        ))
        return order_id

    async def get_native_chase_order_status(self, symbol, algo_id):
        market_info = await self.get_market_info(symbol)
        order = await self.client.fetch_native_chase(algo_id)
        return gate_chase_snapshot(order, market_info, self)

    async def cancel_native_chase_order(self, symbol, algo_id, child_order_id=None, task_id="SYS"):
        current = await self.get_native_chase_order_status(symbol, algo_id)
        if current["status"] == "RUNNING":
            await self.client.stop_native_chase(algo_id)
        # 父订单停止后，继续核对交易所实际子订单，避免停止响应与撤单完成之间的间隙。
        for _ in range(10):
            current = await self.get_native_chase_order_status(symbol, algo_id)
            child = current["child_order_id"] or child_order_id
            child_done = True
            if child:
                order = await self.client.fetch_order(child, symbol)
                child_status = market_order_status(order)
                child_done = child_status in {"FILLED", "CANCELLED", "FAILED"} and (
                    current["filled_qty"] > 0
                    or (child_status != "FILLED" and explicit_zero_fill(order))
                )
            if current["status"] in {"FILLED", "CANCELLED", "FAILED"} and child_done:
                dlog(task_id, log_message('exchanges_futures_gateio_native_chase.cancel_native_chase_order_01', f"{algo_id}"))
                return current
            await asyncio.sleep(0.3)
        raise unknown_order(algo_id)

    async def execute_native_chase_order(
        self, symbol, side, qty, action="OPEN", native_chase_type="distance",
        native_chase_value=0.0, chase_stop_type="DISTANCE", chase_stop_value=0.0,
        timeout=0.0, reference_price=0.0, cancel_event=None, task_id="SYS", status_cb=None,
    ):
        market_info = await self.get_market_info(symbol)
        driver_qty = coin_to_driver_quantity(self, qty, market_info)
        if driver_qty <= 0:
            raise ValueError(fi18n("ui.backend.text.order_qty_below_exchange_min"))
        if cancel_event and cancel_event.is_set():
            raise asyncio.CancelledError()
        algo_id = await submit_prepared_order(
            self.place_native_chase_limit_order, symbol=symbol, side=side, qty=driver_qty,
            action=action, native_chase_type=native_chase_type,
            native_chase_value=native_chase_value, chase_stop_type=chase_stop_type,
            chase_stop_value=chase_stop_value,
        )
        if not algo_id:
            raise unknown_order()
        started = time.monotonic()
        terminal = False
        snapshot = None
        known_qty = known_avg = 0.0
        try:
            while True:
                try:
                    snapshot = await self.get_native_chase_order_status(symbol, algo_id)
                except Exception:
                    break
                if snapshot["filled_qty"] >= known_qty:
                    if snapshot["filled_qty"] > known_qty or snapshot["avg_price"] > 0:
                        known_avg = snapshot["avg_price"]
                    known_qty = snapshot["filled_qty"]
                if callable(status_cb):
                    status_cb(snapshot["status"], snapshot)
                terminal = snapshot["status"] in {"FILLED", "CANCELLED", "FAILED"}
                if terminal:
                    # 已完全成交的父单包含订单总量、累计成交量和成交均价。
                    if snapshot["status"] != "FILLED" and snapshot["child_order_id"]:
                        child = await self.client.fetch_order(snapshot["child_order_id"], symbol)
                        child_status = market_order_status(child)
                        if child_status not in {"FILLED", "CANCELLED", "FAILED"} or (
                            snapshot["filled_qty"] <= 0 and (child_status == "FILLED" or not explicit_zero_fill(child))
                        ):
                            raise unknown_order(algo_id, snapshot["filled_qty"], snapshot["avg_price"])
                    break
                if snapshot["status"] == "UNKNOWN" or (cancel_event and cancel_event.is_set()) or (
                    timeout > 0 and time.monotonic() - started >= timeout
                ):
                    break
                await asyncio.sleep(0.8)
        finally:
            if not terminal:
                try:
                    snapshot = await asyncio.shield(self.cancel_native_chase_order(
                        symbol, algo_id, child_order_id=(snapshot or {}).get("child_order_id"), task_id=task_id,
                    ))
                except FillEvidenceError:
                    raise
                except (Exception, asyncio.CancelledError) as exc:
                    raise unknown_order(algo_id, known_qty, known_avg, quantity_in_coin=True) from exc
                if callable(status_cb):
                    status_cb(snapshot["status"], snapshot)
        if snapshot["filled_qty"] < known_qty:
            raise unknown_order(algo_id, known_qty, known_avg, quantity_in_coin=True)
        if snapshot["filled_qty"] == known_qty and known_avg > 0 and not snapshot["avg_price"]:
            snapshot["avg_price"] = known_avg
        resolve_terminal_fill(algo_id, snapshot["status"], snapshot["filled_qty"], snapshot["avg_price"],
                              zero_confirmed=True, quantity_in_coin=True)
        self.set_last_execution_report(execution_identity=snapshot["execution_identity"])
        return snapshot
