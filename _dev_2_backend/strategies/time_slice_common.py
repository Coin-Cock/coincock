"""Shared mechanics for TWAP and TWBP; scheduling and execution policy live in each strategy."""

import asyncio
from datetime import datetime, timezone
from decimal import Decimal

from main_app.frontend_i18n import frontend_i18n as fi18n


def normalize_insufficient_funds_behavior(raw_value) -> str:
    return "CONTINUE" if str(raw_value or "").strip().upper() == "CONTINUE" else "STOP"


def take_force_fill_remaining_request(task: dict) -> bool:
    command = task.get("command")
    if not (
        isinstance(command, dict)
        and str(command.get("type") or "").strip().upper() == "FORCE_FILL_REMAINING"
    ):
        return False
    task.pop("command", None)
    task["status"] = "SETTLING"
    task["progress"] = ""
    task.setdefault("realtime_stats", {})["progress_phase"] = "FORCE_FILL_REMAINING"
    return True


def can_skip_exchange_activation(task: dict, tasks_db: dict) -> tuple[bool, str]:
    if str(task.get("status") or "").upper() != "WAITING":
        return False, fi18n("ui.backend.text.builtin_activation_not_waiting")
    params = task.get("params", {}) or {}
    has_delay = float(params.get("delayHours", 0.0) or 0.0) > 0
    has_price = float(params.get("triggerPrice", 0.0) or 0.0) > 0 and str(params.get("triggerCondition") or "").strip()
    if has_delay or has_price:
        return True, fi18n("ui.backend.text.builtin_activation_skip_price_delay_available")
    return False, fi18n("ui.backend.text.builtin_activation_none_available")


def market_quote_amount(exchange_id, market_type, order_mode, side, amount_value):
    exchange = str(exchange_id or "").strip().lower()
    if (
        str(market_type or "").strip().upper() == "SPOT"
        and str(order_mode or "").strip().upper() == "BY_QUOTE"
        and str(side or "").strip().upper() == "BUY"
        and exchange in {"binance", "bybit", "gateio", "bitget"}
    ):
        return float(amount_value or 0.0)
    return 0.0


def format_exchange_insufficient_funds_error(error) -> str:
    text = str(error or "").strip()
    return text or fi18n("ui.backend.text.order_failed_insufficient_funds")


def merge_progress_banners(*parts):
    lines = dict.fromkeys(str(part or "").strip() for part in parts)
    return "\n".join(line for line in lines if line)


class PendingSliceAmounts:
    def __init__(self):
        self.quantity = Decimal("0")
        self.value = Decimal("0")
        self._orders = {}

    def reserve(self, order_key, quantity: Decimal, value: Decimal):
        existing = self._orders.get(order_key)
        if existing:
            self.quantity -= existing[0]
            self.value -= existing[1]
        self._orders[order_key] = (quantity, value)
        self.quantity += quantity
        self.value += value

    def settle(self, order_key):
        pending = self._orders.pop(order_key, None)
        if pending is None:
            return
        self.quantity -= pending[0]
        self.value -= pending[1]
        if self.quantity < 0:
            self.quantity = Decimal("0")
        if self.value < 0:
            self.value = Decimal("0")


async def wait_for_exchange_slice(
    timeout_seconds, reason_label, *, cancel_event, insufficient_funds_stop_event,
    check_unexecutable_remainder, handle_force_fill_remaining,
) -> str:
    remaining = max(0.0, float(timeout_seconds or 0.0))
    while remaining > 0:
        if await check_unexecutable_remainder():
            return "below_min_order"
        if insufficient_funds_stop_event.is_set():
            return "insufficient_funds"
        wait_chunk = min(remaining, 0.2)
        wait_started_at = datetime.now(timezone.utc)
        try:
            await asyncio.wait_for(cancel_event.wait(), timeout=wait_chunk)
            return "cancel"
        except asyncio.TimeoutError:
            pass
        except (asyncio.CancelledError, Exception):
            return "cancel"
        if handle_force_fill_remaining(reason_label):
            return "force_fill_remaining"
        if insufficient_funds_stop_event.is_set():
            return "insufficient_funds"
        elapsed = (datetime.now(timezone.utc) - wait_started_at).total_seconds()
        remaining -= elapsed if elapsed > 0 else wait_chunk
    return "timeout"


async def forward_slice_cancel(cancel_event, child_cancel_event, order_cancel_event):
    waiters = [
        asyncio.create_task(cancel_event.wait()),
        asyncio.create_task(child_cancel_event.wait()),
    ]
    try:
        done, pending = await asyncio.wait(waiters, return_when=asyncio.FIRST_COMPLETED)
        for waiter in pending:
            waiter.cancel()
        for waiter in done:
            try:
                waiter.result()
            except Exception:
                pass
        order_cancel_event.set()
    finally:
        for waiter in waiters:
            if not waiter.done():
                waiter.cancel()
