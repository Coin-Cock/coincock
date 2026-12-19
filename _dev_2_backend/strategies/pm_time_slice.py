"""Prediction-market lot sizing and interruption shared by timed strategies."""

import asyncio
from datetime import datetime, timezone
from decimal import Decimal, ROUND_UP
from typing import Any, Dict, Optional

from main_app.frontend_i18n import frontend_i18n as fi18n
from methods.method_prediction_market_target import normalize_prediction_market_submit_error
from strategies.pm_shared import pm_format_shares, pm_round_shares, pm_to_decimal, pm_to_float, pm_touch
from strategies.time_slice_common import take_force_fill_remaining_request

DECIMAL_ZERO = Decimal("0")
HL_PM_MIN_NOTIONAL = Decimal("10")
HL_PM_STEP_SIZE = Decimal("1")


def is_truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "y", "on"}


def _ceil_to_step(value: Decimal, step_size: Decimal) -> Decimal:
    if value <= DECIMAL_ZERO:
        return DECIMAL_ZERO
    if step_size <= DECIMAL_ZERO:
        return value
    units = (value / step_size).to_integral_value(rounding=ROUND_UP)
    return units * step_size


def estimate_smart_total(total_amount: Decimal, consumed_amount: Decimal, current_count: int) -> int:
    if total_amount <= DECIMAL_ZERO or consumed_amount <= DECIMAL_ZERO or current_count <= 0:
        return max(1, int(current_count or 1))
    estimated = (total_amount / consumed_amount) * Decimal(str(current_count))
    return max(current_count, int(estimated.to_integral_value(rounding=ROUND_UP)))


def normalize_chunk_for_rules(
    raw_chunk: Decimal,
    remaining: Decimal,
    *,
    order_mode: str,
    step_size: Decimal,
    min_chunk: Decimal = DECIMAL_ZERO,
) -> Decimal:
    chunk = min(max(raw_chunk, DECIMAL_ZERO), remaining)
    if order_mode == "BY_BASE":
        chunk = pm_round_shares(chunk, step_size)
        if DECIMAL_ZERO < chunk < min_chunk <= remaining:
            chunk = min_chunk
        return min(chunk, remaining)
    if DECIMAL_ZERO < chunk < min_chunk <= remaining:
        chunk = min_chunk
    return min(chunk, remaining)


def can_skip_builtin_activation(task: dict, tasks_db: dict) -> tuple[bool, str]:
    if str(task.get("status") or "").upper() != "WAITING":
        return False, fi18n("ui.backend.text.builtin_activation_not_waiting")
    params = task.get("params", {}) or {}
    try:
        has_delay = float(params.get("delayHours") or params.get("delay_hours") or 0) > 0
    except Exception:
        has_delay = False
    try:
        has_price = float(params.get("triggerPrice") or params.get("trigger_price") or 0) > 0
    except Exception:
        has_price = False
    if has_delay or has_price:
        return True, fi18n("ui.backend.text.builtin_activation_skip_price_delay_available")
    return False, fi18n("ui.backend.text.builtin_activation_none_available")


def target_unit(order_mode: str) -> str:
    return fi18n("ui.backend.text.unit_shares") if order_mode == "BY_BASE" else "U"


def normalize_randomization_ratio(params: Dict[str, Any]) -> float:
    value = pm_to_float(params.get("randomization"), 0.0)
    return max(0.0, min(100.0, value)) / 100.0


def format_insufficient_funds_error(error: Any) -> str:
    try:
        text = normalize_prediction_market_submit_error(error)
    except Exception:
        text = str(error or "").strip()
    return str(text or "").strip() or fi18n("ui.backend.text.order_failed_insufficient_funds")


def estimate_filled_notional(filled_qty: Decimal, avg_price: Any) -> Decimal:
    price = pm_to_decimal(avg_price, "0")
    if filled_qty > DECIMAL_ZERO and price > DECIMAL_ZERO:
        return filled_qty * price
    return DECIMAL_ZERO


def format_progress_amount(order_mode: str, qty_dec: Decimal, value_dec: Decimal) -> str:
    if order_mode == "BY_QUOTE":
        return f"{float(value_dec):.4f} U"
    return fi18n('ui.backend.text.pm_twap_format_progress_amount_001', {'p0': str(pm_format_shares(qty_dec))})


def resolve_smart_min_chunk(
    *,
    order_mode: str,
    min_notional: Decimal,
    step_size: Decimal,
    current_price: float,
) -> Decimal:
    price_dec = pm_to_decimal(current_price, "0")
    if order_mode == "BY_QUOTE":
        min_chunk = max(min_notional, DECIMAL_ZERO)
        if min_notional > DECIMAL_ZERO and price_dec > DECIMAL_ZERO and step_size > DECIMAL_ZERO:
            min_shares = _ceil_to_step(min_notional / price_dec, step_size)
            min_chunk = max(min_chunk, min_shares * price_dec)
        return min_chunk

    min_chunk = step_size
    if min_notional > DECIMAL_ZERO and price_dec > DECIMAL_ZERO:
        min_chunk = max(min_chunk, _ceil_to_step(min_notional / price_dec, step_size))
    return min_chunk


def take_pm_force_fill_remaining_request(task: Dict[str, Any]) -> bool:
    if not take_force_fill_remaining_request(task):
        return False
    pm_touch(task)
    return True


async def sleep_interruptibly(
    cancel_event: asyncio.Event,
    seconds: float,
    task: Optional[Dict[str, Any]] = None,
) -> str:
    remaining = max(0.0, float(seconds or 0.0))
    while remaining > 0 and not cancel_event.is_set():
        if task is not None and take_pm_force_fill_remaining_request(task):
            return "force_fill_remaining"
        chunk = min(remaining, 0.5)
        started_at = datetime.now(timezone.utc)
        try:
            await asyncio.wait_for(cancel_event.wait(), timeout=chunk)
            return "cancel"
        except asyncio.TimeoutError:
            pass
        elapsed = (datetime.now(timezone.utc) - started_at).total_seconds()
        remaining -= elapsed if elapsed > 0 else chunk
    if cancel_event.is_set():
        return "cancel"
    if task is not None and take_pm_force_fill_remaining_request(task):
        return "force_fill_remaining"
    return ""
