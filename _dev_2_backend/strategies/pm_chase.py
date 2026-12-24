"""Prediction-market Chase execution."""

from __future__ import annotations
from main_app.log_text import log_message
from exchanges.chase_remainder import is_chase_minimum_rejection
from exchanges.order_errors import is_post_only_rejection

import asyncio
from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from typing import Any, Dict, Optional, Tuple

from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n
from methods.method_cancel_confirmation import confirm_order_cancel
from exchanges.order_recovery import retry_read
from strategies.pm_fill_accounting import PMOrderFillLedger, confirm_pm_fill_price
from exchanges.fill_confirmation import FillEvidenceError, explicit_zero_fill, unknown_order
from exchanges.order_outcome import submit_order_once
from methods.method_prediction_market_target import (
    build_prediction_market_completion_log_message,
    build_prediction_market_completion_note,
    extract_prediction_market_order_matched_qty,
    format_prediction_market_qty_text,
    is_prediction_market_non_retryable_submit_error,
    normalize_prediction_market_order_mode,
    normalize_prediction_market_submit_error,
)
from predictionMarkets.feed_manager import prediction_market_feed
from predictionMarkets.models import (
    PredictionMarketInstrumentInput,
    PredictionMarketOrderPreviewRequest,
)
from predictionMarkets.task_store import normalize_prediction_market_feed_mode
from main_modules.module_limit_chase_settings import get_prediction_market_limit_chase_policy
from strategies.builtin_activation_control import consume_skip_builtin_activation
from strategies.pm_shared import (
    pm_prepare_market_rules as prepare_market_rules,
    PM_MARKET_TYPE,
    PM_TASK_COMPLETION_RATIO,
    pm_apply_activation_price_type,
    pm_apply_preview_target_rules,
    pm_execute_market_order,
    pm_extract_order_detail_avg_price,
    pm_format_cents,
    pm_get_activation_price_type,
    pm_get_limit_chase_reference_snapshot,
    pm_get_side,
    pm_mark_hl_rate_limit_risk,
    pm_mark_task_completed,
    pm_mark_task_failed,
    pm_min_notional_for_provider,
    pm_prepare_context,
    pm_select_reference_price,
    pm_share_step_size_for_provider,
    pm_subscribe_limit_chase_reference_prices,
    pm_subscribe_task_price,
    pm_to_decimal,
    pm_to_float,
    pm_touch,
    pm_unsubscribe_limit_chase_reference_prices,
    pm_unsubscribe_task_price,
)


DECIMAL_ZERO = Decimal("0")
PM_CHASE_POLL_SECONDS = 0.8
PM_CHASE_ORDER_POLL_SECONDS = 0.4
PM_CHASE_QUICK_RETRY_SECONDS = 0.15

PM_ORDER_OPEN_STATUSES = {"", "LIVE", "OPEN", "NEW", "PENDING", "PARTIAL", "PARTIALLY_FILLED"}
PM_ORDER_DONE_STATUSES = {"FILLED", "MATCHED", "COMPLETED", "EXECUTED"}
PM_ORDER_CANCELLED_STATUSES = {"CANCELLED", "CANCELED", "EXPIRED"}
PM_ORDER_FAILED_STATUSES = {"REJECTED", "INVALID", "FAILED"}




def can_skip_builtin_activation(task: dict, tasks_db: dict) -> tuple[bool, str]:
    if str(task.get("status") or "").upper() != "WAITING":
        return False, fi18n("ui.backend.text.builtin_activation_not_waiting")
    params = task.get("params", {}) or {}
    try:
        has_price = float(params.get("triggerPrice") or params.get("trigger_price") or 0) > 0
    except Exception:
        has_price = False
    return (
        (True, fi18n("ui.backend.text.builtin_activation_skip_price_available"))
        if has_price
        else (False, fi18n("ui.backend.text.builtin_activation_none_available"))
    )


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_execution_mode(params: Dict[str, Any]) -> str:
    value = str(params.get("executionMode") or params.get("execution_mode") or "").strip().upper()
    return "MARKET" if value == "MARKET" else "LIMIT_CHASE"


def _normalize_stop_type(raw: Any) -> str:
    value = str(raw or "NONE").strip().upper()
    return value if value in {"DISTANCE", "RATIO"} else "NONE"


def _normalize_bbo_object(params: Dict[str, Any]) -> str:
    value = str(
        params.get("chaseBboObject")
        or params.get("chase_bbo_object")
        or params.get("okxNativeChaseObject")
        or params.get("okx_native_chase_object")
        or "BBO_PRICE"
    ).strip().upper()
    return "BBO_DISTANCE" if value == "BBO_DISTANCE" else "BBO_PRICE"


def _normalize_bbo_type(params: Dict[str, Any]) -> str:
    value = str(
        params.get("chaseBboType")
        or params.get("chase_bbo_type")
        or params.get("okxNativeChaseType")
        or params.get("okx_native_chase_type")
        or "DISTANCE"
    ).strip().upper()
    return "RATIO" if value == "RATIO" else "DISTANCE"


def _normalize_bbo_value(params: Dict[str, Any]) -> float:
    raw = (
        params.get("chaseBboValue")
        if params.get("chaseBboValue") is not None
        else params.get("chase_bbo_value")
        if params.get("chase_bbo_value") is not None
        else params.get("okxNativeChaseValue")
        if params.get("okxNativeChaseValue") is not None
        else params.get("okx_native_chase_value")
    )
    return max(0.0, pm_to_float(raw, 0.0))


def _extract_feed_intent(task: Dict[str, Any], params: Dict[str, Any]) -> str:
    task_params = task.get("params") if isinstance(task, dict) else {}
    if not isinstance(task_params, dict):
        task_params = {}
    raw_mode = (
        params.get("feedMode")
        or params.get("feed_mode")
        or params.get("marketFeedMode")
        or params.get("market_feed_mode")
        or task_params.get("feedMode")
        or task_params.get("feed_mode")
        or (task.get("feed_mode") if isinstance(task, dict) else None)
    )
    return normalize_prediction_market_feed_mode(raw_mode, "SAVER")


def _round_pm_price_to_tick(price: Decimal, tick_size: Decimal, *, side: str) -> Decimal:
    if tick_size <= DECIMAL_ZERO:
        tick_size = Decimal("0.01")
    steps = price / tick_size
    rounding = ROUND_FLOOR if side == "BUY" else ROUND_CEILING
    return steps.to_integral_value(rounding=rounding) * tick_size


def _clamp_pm_price(price: Decimal, tick_size: Decimal) -> Decimal:
    tick = tick_size if tick_size > DECIMAL_ZERO else Decimal("0.01")
    max_price = Decimal("1") - tick
    if price < tick:
        return tick
    if price > max_price:
        return max_price
    return price


def _build_market_price_protection(
    *,
    side: str,
    reference_price: Optional[float],
    tick_size: Optional[float],
    slippage_type: str,
    slippage_value: float,
) -> Optional[float]:
    if slippage_type not in {"DISTANCE", "RATIO"} or slippage_value <= 0:
        return None
    if reference_price is None or reference_price <= 0:
        return None

    tick = pm_to_decimal(tick_size or "0.01", "0.01")
    ref = pm_to_decimal(reference_price, "0")
    if slippage_type == "DISTANCE":
        delta = pm_to_decimal(slippage_value, "0")
        raw_price = ref + delta if side == "BUY" else ref - delta
    else:
        ratio = pm_to_decimal(slippage_value, "0") / Decimal("100")
        raw_price = ref * (Decimal("1") + ratio if side == "BUY" else Decimal("1") - ratio)

    rounded = _round_pm_price_to_tick(_clamp_pm_price(raw_price, tick), tick, side=side)
    rounded = _clamp_pm_price(rounded, tick)
    return float(rounded) if rounded > DECIMAL_ZERO else None


def _build_chase_limit_price(
    *,
    side: str,
    best_bid: Optional[float],
    best_ask: Optional[float],
    tick_size: Optional[float],
    bbo_object: str,
    bbo_type: str,
    bbo_value: float,
) -> Optional[float]:
    base = pm_to_float(best_bid if side == "BUY" else best_ask, 0.0)
    if base <= 0:
        base = pm_to_float(best_ask if side == "BUY" else best_bid, 0.0)
    if base <= 0:
        return None

    raw_price = pm_to_decimal(base, "0")
    if bbo_object == "BBO_DISTANCE" and bbo_value > 0:
        if bbo_type == "RATIO":
            ratio = pm_to_decimal(bbo_value, "0") / Decimal("100")
            raw_price = raw_price * (Decimal("1") - ratio if side == "BUY" else Decimal("1") + ratio)
        else:
            distance = pm_to_decimal(bbo_value, "0")
            raw_price = raw_price - distance if side == "BUY" else raw_price + distance

    tick = pm_to_decimal(tick_size or "0.01", "0.01")
    rounded = _round_pm_price_to_tick(_clamp_pm_price(raw_price, tick), tick, side=side)
    rounded = _clamp_pm_price(rounded, tick)
    return float(rounded) if rounded > DECIMAL_ZERO else None


def _get_snapshot_value(snapshot: Any, key: str, default: Any = None) -> Any:
    if snapshot is None:
        return default
    if isinstance(snapshot, dict):
        return snapshot.get(key, default)
    return getattr(snapshot, key, default)


def _snapshot_to_stats(snapshot: Any) -> Dict[str, Any]:
    return {
        "best_bid": _get_snapshot_value(snapshot, "best_bid"),
        "best_ask": _get_snapshot_value(snapshot, "best_ask"),
        "midpoint": _get_snapshot_value(snapshot, "midpoint"),
        "last_trade_price": _get_snapshot_value(snapshot, "last_trade_price"),
        "tick_size": _get_snapshot_value(snapshot, "tick_size"),
        "min_order_size": _get_snapshot_value(snapshot, "min_order_size"),
    }


def _select_reference_from_snapshot(snapshot: Any, fallback: float = 0.0) -> float:
    for key in ("last_trade_price", "midpoint", "best_bid", "best_ask"):
        value = _get_snapshot_value(snapshot, key)
        numeric = pm_to_float(value, 0.0)
        if numeric > 0:
            return numeric
    return fallback


def _build_limit_preview_request(
    ctx,
    *,
    side: str,
    amount: Any,
    order_mode: str,
    limit_price: float,
) -> PredictionMarketOrderPreviewRequest:
    return PredictionMarketOrderPreviewRequest(
        provider_id=ctx.provider.provider_id,
        account_id=ctx.account_id,
        instrument=PredictionMarketInstrumentInput(
            raw_identifier=ctx.token_id,
            token_id=ctx.token_id,
            outcome=ctx.outcome_side or None,
        ),
        side=side,
        execution_mode="LIMIT",
        validity_type="GTC",
        post_only=True,
        amount=float(amount),
        order_mode=order_mode,
        limit_price=limit_price,
        feed_mode="SAVER",
    )


async def _preview_limit_order(
    task: Dict[str, Any],
    ctx,
    *,
    side: str,
    amount: Any,
    order_mode: str,
    limit_price: float,
    log_tag: str,
):
    request = _build_limit_preview_request(
        ctx,
        side=side,
        amount=amount,
        order_mode=order_mode,
        limit_price=limit_price,
    )
    preview = await asyncio.to_thread(ctx.provider.preview_order, request)
    preview, target_qty, target_notional, target_rule_plan = await pm_apply_preview_target_rules(
        ctx,
        preview,
        side=side,
        amount=amount,
        order_mode=order_mode,
        log_tag=log_tag,
        fetch_position_for_sell=side == "SELL",
    )

    stats = task.setdefault("realtime_stats", {})
    stats.update(
        {
            **_snapshot_to_stats(getattr(preview, "market", None)),
            "current": getattr(preview, "effective_price", None),
            "current_price": getattr(preview, "effective_price", None),
            "order_start_price": getattr(preview, "effective_price", None),
            "limit_price": getattr(preview, "limit_price", limit_price),
            "effective_price": getattr(preview, "effective_price", limit_price),
            "target_qty": float(target_qty),
            "target_shares": float(target_qty),
            "target_notional": float(target_notional),
            "min_notional_required": bool(target_rule_plan.get("min_notional_required", False)),
            "is_sell_all": bool(target_rule_plan.get("is_sell_all", False)),
            "progress_phase": "INIT",
        }
    )
    task["warnings"] = list(getattr(preview, "warnings", []) or [])
    task["target_shares"] = float(target_qty)
    task["target_notional"] = float(target_notional)
    task["limit_price"] = getattr(preview, "limit_price", limit_price)
    pm_touch(task)
    return request, preview, target_qty


async def _cancel_provider_order(task: Dict[str, Any], ctx, order_id: Optional[str], log_tag: str = "") -> None:
    if not order_id:
        return
    try:
        if str(getattr(ctx.provider, "provider_id", "") or "").strip().lower() == "hyperliquid" and ctx.token_id:
            await asyncio.to_thread(
                ctx.provider.cancel_order,
                order_id,
                ctx.account_id,
                log_tag,
                token_id=ctx.token_id,
            )
        else:
            await asyncio.to_thread(ctx.provider.cancel_order, order_id, ctx.account_id, log_tag)
    except Exception as exc:
        pm_mark_hl_rate_limit_risk(task, exc)
        error_text = normalize_prediction_market_submit_error(exc)
        dlog(log_tag or "PM-CHASE", log_message('strategies_pm_chase.cancel_provider_order_01', f"{error_text}"))


async def _fetch_order_detail(task: Dict[str, Any], ctx, order_id: Optional[str], log_tag: str = "") -> Dict[str, Any]:
    if not order_id or not hasattr(ctx.provider, "get_order_details"):
        return {}
    try:
        detail = await asyncio.to_thread(ctx.provider.get_order_details, order_id, ctx.account_id, log_tag)
    except Exception as exc:
        pm_mark_hl_rate_limit_risk(task, exc)
        return {}
    return detail if isinstance(detail, dict) else {}


def _extract_order_status(order_detail: Dict[str, Any]) -> str:
    for key in ("status", "state", "orderStatus"):
        status = str(order_detail.get(key) or "").strip().upper()
        if status:
            return status
    return ""


def _extract_order_avg_price(order_detail: Dict[str, Any]) -> float:
    return pm_extract_order_detail_avg_price(order_detail)


def _mark_chase_final(
    task: Dict[str, Any],
    *,
    side: str,
    order_mode: str,
    target_qty: Decimal,
    filled_qty: Decimal,
    avg_price: float,
    final_status: str,
    fill_state: str,
    progress: str,
    error: str = "",
    log_tag: str = "PM-CHASE",
) -> None:
    stats = task.setdefault("realtime_stats", {})
    fill_ratio = filled_qty / target_qty if target_qty > DECIMAL_ZERO else DECIMAL_ZERO
    stats.update(
        {
            "target_qty": float(target_qty),
            "target_shares": float(target_qty),
            "filled_qty": float(filled_qty),
            "real_filled": float(filled_qty),
            "filled_price": avg_price,
            "avg_price": avg_price,
            "fill_state": fill_state,
            "fill_ratio": float(fill_ratio),
        }
    )
    task["status"] = final_status
    task["progress"] = progress
    task["error"] = error
    task["end_time"] = _utc_now_iso()
    note = build_prediction_market_completion_note(
        side=side,
        execution_mode="LIMIT",
        order_mode=order_mode,
        filled_qty=filled_qty,
        target_qty=target_qty,
    )
    dlog(
        log_tag,
        build_prediction_market_completion_log_message(
            filled_qty,
            target_qty,
            fill_state,
            unit=log_message('strategies_pm_chase.mark_chase_final_01'),
            terminal_status=final_status,
            note=note,
        ),
    )
    pm_touch(task)


async def _wait_for_trigger(
    task_id: str,
    task: Dict[str, Any],
    ctx,
    params: Dict[str, Any],
    cancel_event: asyncio.Event,
    activation_price_type: str,
) -> bool:
    trigger_price = max(0.0, pm_to_float(params.get("triggerPrice") or params.get("trigger_price"), 0.0))
    trigger_condition = str(params.get("triggerCondition") or params.get("trigger_condition") or "").strip()
    trigger_condition = "<=" if trigger_condition == "<=" else ">=" if trigger_condition else ""
    if trigger_price <= 0 or not trigger_condition:
        task["status"] = "RUNNING"
        pm_touch(task)
        return True

    task["status"] = "WAITING"
    dlog(
        f"PM-CHASE-{task_id[-6:]}",
        log_message(
            'strategies_pm_chase.wait_for_trigger_02',
            f"{trigger_condition}",
            f"{pm_format_cents(trigger_price)}",
            f"{activation_price_type}",
        ),
    )
    pm_touch(task)
    while not cancel_event.is_set():
        if consume_skip_builtin_activation(task):
            task["status"] = "RUNNING"
            pm_touch(task)
            return True

        snapshot = await prediction_market_feed.get_stream_snapshot(
            ctx.provider.provider_id,
            ctx.token_id,
            activation_price_type,
        )
        price = pm_select_reference_price(snapshot if isinstance(snapshot, dict) else {}, 0.0)
        stats = task.setdefault("realtime_stats", {})
        stats["current"] = price
        stats["current_price"] = price
        stats["price_type"] = activation_price_type
        stats["activation_price_type"] = activation_price_type
        task["fs"] = await prediction_market_feed.resolve_task_actual_source(task_id)
        if price <= 0:
            task["progress"] = fi18n("ui.backend.text.waiting_market_data")
            pm_touch(task)
            try:
                await asyncio.wait_for(cancel_event.wait(), timeout=PM_CHASE_ORDER_POLL_SECONDS)
            except asyncio.TimeoutError:
                pass
            continue
        if task.get("progress") == fi18n("ui.backend.text.waiting_market_data"):
            task["progress"] = ""
        triggered = price >= trigger_price if trigger_condition == ">=" else price <= trigger_price
        pm_touch(task)
        if triggered:
            dlog(
                f"PM-CHASE-{task_id[-6:]}",
                log_message(
                    'strategies_pm_chase.wait_for_trigger_01',
                    f"{pm_format_cents(price)}",
                    f"{pm_format_cents(trigger_price)}",
                    f"{activation_price_type}",
                ),
            )
            task["status"] = "RUNNING"
            pm_touch(task)
            return True
        try:
            await asyncio.wait_for(cancel_event.wait(), timeout=PM_CHASE_ORDER_POLL_SECONDS)
        except asyncio.TimeoutError:
            pass
    return False


async def _build_market_protection_from_latest_snapshot(
    task: Dict[str, Any],
    ctx,
    *,
    side: str,
    slippage_type: str,
    slippage_value: float,
) -> Optional[float]:
    stats = task.setdefault("realtime_stats", {})
    snapshot_stats = await pm_get_limit_chase_reference_snapshot(ctx, wait_seconds=3.0)
    stats.update(snapshot_stats)
    reference_price = (
        snapshot_stats.get("best_ask")
        if side == "BUY"
        else snapshot_stats.get("best_bid")
    )
    protection = _build_market_price_protection(
        side=side,
        reference_price=reference_price,
        tick_size=snapshot_stats.get("tick_size"),
        slippage_type=slippage_type,
        slippage_value=slippage_value,
    )
    if protection is not None:
        stats["market_price_protection"] = protection
        stats["limit_price"] = protection
        task["limitPrice"] = protection
        task["marketPriceProtection"] = protection
        task["market_price_protection"] = protection
    pm_touch(task)
    return protection


async def _execute_market_fak(
    task_id: str,
    task: Dict[str, Any],
    ctx,
    params: Dict[str, Any],
    cancel_event: asyncio.Event,
    *,
    side: str,
    amount: float,
    order_mode: str,
    slippage_type: str,
    slippage_value: float,
    log_tag: str,
) -> None:
    if cancel_event.is_set():
        return
    protection = await _build_market_protection_from_latest_snapshot(
        task,
        ctx,
        side=side,
        slippage_type=slippage_type,
        slippage_value=slippage_value,
    )
    if slippage_type != "NONE" and protection is None:
        raise ValueError(fi18n("ui.backend.text.pm_effective_limit_price_unavailable"))

    task["executionMode"] = "MARKET"
    task["execution_mode"] = "MARKET"
    task["validityType"] = "FAK"
    task["validity_type"] = "FAK"
    pm_touch(task)

    result = await pm_execute_market_order(
        task_id,
        task,
        ctx,
        side=side,
        shares=amount,
        log_tag=log_tag,
        order_mode=order_mode,
        validity_type="FAK",
        market_price_protection=protection,
        progress_prefix="MARKET_EXECUTION",
    )
    if result["fill_state"] == "FULL":
        pm_mark_task_completed(task, progress="")
        return
    if result["filled_qty"] > 0:
        task["status"] = "PARTIAL"
        task["error"] = fi18n("ui.backend.text.partial_completed")
        pm_touch(task)
        return
    pm_mark_task_failed(task, fi18n("ui.backend.text.not_filled"), progress="")


def _distance_exceeded(
    *,
    current_price: float,
    base_price: float,
    stop_type: str,
    stop_value: float,
) -> Tuple[bool, str]:
    if base_price <= 0 or current_price <= 0 or stop_type not in {"DISTANCE", "RATIO"} or stop_value <= 0:
        return False, ""
    if stop_type == "DISTANCE":
        distance = abs(current_price - base_price)
        if distance > stop_value:
            return True, fi18n(
                "ui.backend.text.pm_chase_distance_exceeded",
                {"p0": pm_format_cents(distance), "p1": pm_format_cents(stop_value)},
            )
        return False, ""
    ratio = abs(current_price - base_price) / base_price * 100.0
    if ratio > stop_value:
        return True, fi18n("ui.backend.text.pm_chase_ratio_exceeded", {"p0": f"{ratio:.2f}", "p1": f"{stop_value:g}"})
    return False, ""


async def _execute_limit_chase(
    task_id: str,
    task: Dict[str, Any],
    ctx,
    cancel_event: asyncio.Event,
    *,
    side: str,
    amount: float,
    order_mode: str,
    chase_interval_minutes: float,
    timeout: int,
    timeout_behavior: str,
    chase_stop_type: str,
    chase_stop_value: float,
    bbo_object: str,
    bbo_type: str,
    bbo_value: float,
    log_tag: str,
) -> None:
    interval_seconds = max(float(chase_interval_minutes or 0.0) * 60.0, 0.05)
    target_qty = DECIMAL_ZERO
    filled_total = DECIMAL_ZERO
    filled_value_total = DECIMAL_ZERO
    current_order_id: Optional[str] = None
    current_order_fill = PMOrderFillLedger()
    last_price: Optional[float] = None
    next_reprice_at = 0.0
    base_price = 0.0
    distance_exceeded_reason = ""
    get_order_details = getattr(ctx.provider, "get_order_details", None)
    loop = asyncio.get_running_loop()
    started_at = loop.time()
    timeout_seconds = max(float(timeout or 0), 0.0)
    normalized_timeout_behavior = (
        "TAKER" if str(timeout_behavior or "").strip().upper() == "TAKER" else "CANCEL"
    )
    timed_out = False
    min_order_size = DECIMAL_ZERO
    share_step = pm_share_step_size_for_provider(ctx.provider.provider_id)

    task["executionMode"] = "LIMIT_CHASE"
    task["execution_mode"] = "LIMIT_CHASE"
    task["validityType"] = "GTC"
    task["validity_type"] = "GTC"
    task["postOnly"] = True
    task["post_only"] = True
    task_params = task.setdefault("params", {})
    if isinstance(task_params, dict):
        task_params["validityType"] = "GTC"
        task_params["validity_type"] = "GTC"
        task_params["postOnly"] = True
        task_params["post_only"] = True
    task["executionVenue"] = "LOCAL"
    task["execution_venue"] = "LOCAL"
    task["chaseBboObject"] = bbo_object
    task["chase_bbo_object"] = bbo_object
    task["chaseBboType"] = bbo_type
    task["chase_bbo_type"] = bbo_type
    task["chaseBboValue"] = bbo_value
    task["chase_bbo_value"] = bbo_value
    stats = task.setdefault("realtime_stats", {})
    stats.update(
        {
            "filled_qty": 0.0,
            "real_filled": 0.0,
            "fill_state": "NONE",
            "chase_interval_minutes": chase_interval_minutes,
            "chase_interval_seconds": interval_seconds,
            "timeout_seconds": timeout_seconds,
            "timeout_behavior": normalized_timeout_behavior,
            "post_only": True,
        }
    )
    pm_touch(task)

    def _remaining_timeout_seconds() -> Optional[float]:
        if timeout_seconds <= 0:
            return None
        return max(timeout_seconds - (loop.time() - started_at), 0.0)

    def _cap_wait_seconds(wait_seconds: float) -> float:
        remaining_timeout = _remaining_timeout_seconds()
        if remaining_timeout is None:
            return max(wait_seconds, 0.05)
        return max(min(wait_seconds, remaining_timeout), 0.05)

    def _remaining_qty() -> Decimal:
        if target_qty <= DECIMAL_ZERO:
            return DECIMAL_ZERO
        return max(DECIMAL_ZERO, target_qty - filled_total)

    async def _apply_order_detail(order_detail: Dict[str, Any]) -> str:
        nonlocal filled_total, filled_value_total
        status = _extract_order_status(order_detail)
        filled_now = extract_prediction_market_order_matched_qty(order_detail)
        avg_price = _extract_order_avg_price(order_detail)
        quantity_delta, value_delta = current_order_fill.record(
            filled_now, avg_price, price_coverage=order_detail.get("filled_size_from_trades"),
        )
        filled_total += quantity_delta
        filled_value_total += value_delta
        stats["filled_qty"] = float(filled_total)
        stats["real_filled"] = float(filled_total)
        stats["filled_price"] = float(filled_value_total / filled_total) if filled_total > 0 and current_order_fill.price_ready else 0.0
        stats["avg_price"] = stats["filled_price"]
        stats["fill_ratio"] = float(filled_total / target_qty) if target_qty > DECIMAL_ZERO else 0.0
        pm_touch(task)
        return status

    async def _reconcile_current_order(*, finalize: bool = False) -> str:
        nonlocal current_order_id, current_order_fill, next_reprice_at
        if not current_order_id:
            return ""
        terminal_statuses = PM_ORDER_DONE_STATUSES | PM_ORDER_CANCELLED_STATUSES | PM_ORDER_FAILED_STATUSES
        async def read_detail():
            return await _fetch_order_detail(task, ctx, current_order_id, log_tag)

        detail = await retry_read(
            read_detail, lambda row: _extract_order_status(row) not in {"", "UNKNOWN"},
            stop=cancel_event, seconds=2 if finalize else None, task_id=log_tag, order_id=current_order_id,
        ) or {}
        status = ""
        if detail:
            status = await _apply_order_detail(detail)
            stats["order_status"] = status
        finalize = finalize or not status
        if finalize and status not in terminal_statuses:
            detail = await confirm_order_cancel(
                lambda: _fetch_order_detail(task, ctx, current_order_id, log_tag),
                lambda: _cancel_provider_order(task, ctx, current_order_id, log_tag),
                lambda row: _extract_order_status(row) in terminal_statuses,
            )
            if detail:
                status = await _apply_order_detail(detail)
                stats["order_status"] = status
        if finalize or status in terminal_statuses:
            async def apply_checked(row):
                nonlocal detail, status
                detail = row
                status = await _apply_order_detail(row)
                stats["order_status"] = status

            def terminal_evidence_ready():
                if not detail or status not in terminal_statuses or not current_order_fill.price_ready:
                    return False
                if current_order_fill.quantity > 0:
                    return extract_prediction_market_order_matched_qty(detail) >= current_order_fill.quantity
                return status not in PM_ORDER_DONE_STATUSES and (
                    explicit_zero_fill(detail) or explicit_zero_fill(detail.get("order"))
                )

            if not await confirm_pm_fill_price(
                lambda: _fetch_order_detail(task, ctx, current_order_id, log_tag),
                apply_checked, terminal_evidence_ready,
            ):
                quantity = current_order_fill.quantity
                average = current_order_fill.value / quantity if quantity and current_order_fill.price_ready else 0
                raise unknown_order(current_order_id, quantity, average)
        if finalize:
            current_order_id = None
            current_order_fill = PMOrderFillLedger()
            next_reprice_at = 0.0
            stats.pop("active_order_id", None)
            pm_touch(task)
        return status

    def _remainder_below_minimum(price):
        remaining = _remaining_qty()
        aligned = (remaining / share_step).to_integral_value(rounding=ROUND_FLOOR) * share_step
        return aligned <= DECIMAL_ZERO or aligned < min_order_size or (
            stats.get("min_notional_required")
            and aligned * pm_to_decimal(price, "0") < pm_min_notional_for_provider(ctx.provider.provider_id)
        )

    try:
        while not cancel_event.is_set():
            if timeout_seconds > 0 and (loop.time() - started_at) >= timeout_seconds:
                timed_out = True
                break

            if current_order_id and callable(get_order_details):
                status = await _reconcile_current_order()
                if not current_order_fill.price_ready:
                    task["progress"] = fi18n("ui.backend.text.pm_order_fill_price_pending", {"order": str(current_order_id)})
                    pm_touch(task)
                    try:
                        await asyncio.wait_for(cancel_event.wait(), timeout=_cap_wait_seconds(PM_CHASE_ORDER_POLL_SECONDS))
                    except asyncio.TimeoutError:
                        pass
                    continue
                if target_qty > DECIMAL_ZERO and filled_total / target_qty >= PM_TASK_COMPLETION_RATIO:
                    avg_price = float(filled_value_total / filled_total) if filled_total > DECIMAL_ZERO and filled_value_total > DECIMAL_ZERO else 0.0
                    _mark_chase_final(
                        task,
                        side=side,
                        order_mode=order_mode,
                        target_qty=target_qty,
                        filled_qty=filled_total,
                        avg_price=avg_price,
                        final_status="COMPLETED",
                        fill_state="FULL",
                        progress="",
                        log_tag=log_tag,
                    )
                    return
                if status in PM_ORDER_DONE_STATUSES:
                    current_order_id = None
                    current_order_fill = PMOrderFillLedger()
                    next_reprice_at = 0.0
                elif status in (PM_ORDER_CANCELLED_STATUSES | PM_ORDER_FAILED_STATUSES):
                    current_order_id = None
                    current_order_fill = PMOrderFillLedger()
                    next_reprice_at = 0.0

            if target_qty > DECIMAL_ZERO and filled_total / target_qty >= PM_TASK_COMPLETION_RATIO:
                avg_price = float(filled_value_total / filled_total) if filled_total > DECIMAL_ZERO and filled_value_total > DECIMAL_ZERO else 0.0
                _mark_chase_final(
                    task,
                    side=side,
                    order_mode=order_mode,
                    target_qty=target_qty,
                    filled_qty=filled_total,
                        avg_price=avg_price,
                        final_status="COMPLETED",
                        fill_state="FULL",
                        progress=fi18n(
                            "ui.backend.text.pm_chase_completed_shares",
                            {"p0": format_prediction_market_qty_text(filled_total)},
                        ),
                        log_tag=log_tag,
                    )
                return

            if current_order_id and asyncio.get_running_loop().time() < next_reprice_at:
                try:
                    wait_seconds = min(
                        PM_CHASE_ORDER_POLL_SECONDS,
                        max(next_reprice_at - loop.time(), 0.05),
                    )
                    await asyncio.wait_for(
                        cancel_event.wait(),
                        timeout=_cap_wait_seconds(wait_seconds),
                    )
                except asyncio.TimeoutError:
                    pass
                continue

            snapshot_stats = await pm_get_limit_chase_reference_snapshot(ctx, wait_seconds=PM_CHASE_POLL_SECONDS)
            stats.update(snapshot_stats)
            quoted_minimum = pm_to_decimal(snapshot_stats.get("min_order_size"), "0")
            if quoted_minimum > DECIMAL_ZERO:
                min_order_size = quoted_minimum
            current_ref = _select_reference_from_snapshot(snapshot_stats)
            stats["current"] = current_ref
            stats["current_price"] = current_ref
            if base_price <= 0 and current_ref > 0:
                base_price = current_ref
                stats["chase_base_price"] = base_price
            task["fs"] = await prediction_market_feed.resolve_task_actual_source(task_id)

            exceeded, reason = _distance_exceeded(
                current_price=current_ref,
                base_price=base_price,
                stop_type=chase_stop_type,
                stop_value=chase_stop_value,
            )
            if exceeded:
                distance_exceeded_reason = reason
                cancel_event.set()
                break

            target_price = _build_chase_limit_price(
                side=side,
                best_bid=snapshot_stats.get("best_bid"),
                best_ask=snapshot_stats.get("best_ask"),
                tick_size=snapshot_stats.get("tick_size"),
                bbo_object=bbo_object,
                bbo_type=bbo_type,
                bbo_value=bbo_value,
            )
            if target_price is None or target_price <= 0:
                pm_touch(task)
                try:
                    await asyncio.wait_for(
                        cancel_event.wait(),
                        timeout=_cap_wait_seconds(PM_CHASE_POLL_SECONDS),
                    )
                except asyncio.TimeoutError:
                    pass
                continue

            if current_order_id and last_price is not None and abs(float(target_price) - float(last_price)) < 1e-12:
                next_reprice_at = asyncio.get_running_loop().time() + interval_seconds
                pm_touch(task)
                continue

            if last_price is not None and _remainder_below_minimum(target_price):
                if current_order_id:
                    next_reprice_at = loop.time() + interval_seconds
                    continue
                if filled_total > DECIMAL_ZERO:
                    break

            if current_order_id:
                await _reconcile_current_order(finalize=True)
                if current_order_id:
                    continue
                if target_qty > DECIMAL_ZERO and filled_total / target_qty >= PM_TASK_COMPLETION_RATIO:
                    continue
                if filled_total > DECIMAL_ZERO and _remainder_below_minimum(target_price):
                    break
            if cancel_event.is_set():
                break

            remaining = _remaining_qty()
            submit_amount = amount if target_qty <= DECIMAL_ZERO else float(remaining if order_mode == "BY_BASE" else remaining * pm_to_decimal(target_price, "0"))
            if target_qty > DECIMAL_ZERO and submit_amount <= 0:
                break

            try:
                request, preview, preview_target_qty = await _preview_limit_order(
                    task,
                    ctx,
                    side=side,
                    amount=submit_amount,
                    order_mode=order_mode,
                    limit_price=target_price,
                    log_tag=log_tag,
                )
            except Exception as exc:
                if filled_total > DECIMAL_ZERO and is_chase_minimum_rejection(exc):
                    break
                raise
            preview_minimum = pm_to_decimal(stats.get("min_order_size"), "0")
            if preview_minimum > DECIMAL_ZERO:
                min_order_size = preview_minimum
            if target_qty <= DECIMAL_ZERO:
                target_qty = preview_target_qty
                stats["target_qty"] = float(target_qty)
                stats["target_shares"] = float(target_qty)
            else:
                preview_target_qty = min(preview_target_qty, _remaining_qty())

            if preview_target_qty <= DECIMAL_ZERO:
                break

            pm_touch(task)
            try:
                response = await submit_order_once(asyncio.to_thread, ctx.provider.submit_order, request, preview, log_tag)
            except FillEvidenceError:
                raise
            except Exception as exc:
                if filled_total > DECIMAL_ZERO and is_chase_minimum_rejection(exc):
                    break
                pm_mark_hl_rate_limit_risk(task, exc)
                error_text = normalize_prediction_market_submit_error(exc)
                if is_post_only_rejection(f"{exc}\n{error_text}", context="pm"):
                    stats["post_only_reject_count"] = int(stats.get("post_only_reject_count") or 0) + 1
                    stats["last_submit_error"] = error_text
                    dlog(
                        log_tag,
                        log_message('strategies_pm_chase.execute_limit_chase_05', f"{pm_format_cents(target_price)}", f"{error_text}"),
                    )
                    pm_touch(task)
                    try:
                        await asyncio.wait_for(
                            cancel_event.wait(),
                            timeout=_cap_wait_seconds(PM_CHASE_QUICK_RETRY_SECONDS),
                        )
                    except asyncio.TimeoutError:
                        pass
                    continue
                if is_prediction_market_non_retryable_submit_error(exc):
                    final_status = "PARTIAL" if filled_total > DECIMAL_ZERO else "FAILED"
                    final_progress = ""
                    dlog(log_tag, log_message('strategies_pm_chase.execute_limit_chase_04', f"{error_text}"))
                    _mark_chase_final(
                        task,
                        side=side,
                        order_mode=order_mode,
                        target_qty=target_qty if target_qty > DECIMAL_ZERO else preview_target_qty,
                        filled_qty=filled_total,
                        avg_price=(
                            float(filled_value_total / filled_total)
                            if filled_total > DECIMAL_ZERO and filled_value_total > DECIMAL_ZERO
                            else 0.0
                        ),
                        final_status=final_status,
                        fill_state="PARTIAL" if filled_total > DECIMAL_ZERO else "NONE",
                        progress=final_progress,
                        error=error_text,
                        log_tag=log_tag,
                    )
                    return
                dlog(log_tag, log_message('strategies_pm_chase.execute_limit_chase_03', f"{error_text}"))
                pm_touch(task)
                try:
                    await asyncio.wait_for(
                        cancel_event.wait(),
                        timeout=_cap_wait_seconds(PM_CHASE_QUICK_RETRY_SECONDS),
                    )
                except asyncio.TimeoutError:
                    pass
                continue

            current_order_id = response.get("provider_order_id") if isinstance(response, dict) else None
            if not current_order_id:
                current_order_id = str(response.get("order_id") or response.get("id") or "") if isinstance(response, dict) else ""
            current_order_id = str(current_order_id or "").strip() or None
            current_order_fill = PMOrderFillLedger()
            last_price = float(target_price)
            next_reprice_at = asyncio.get_running_loop().time() + interval_seconds
            task["provider_order_id"] = current_order_id
            task["response_excerpt"] = response.get("response_excerpt") if isinstance(response, dict) else None
            stats["order_id"] = current_order_id
            stats["active_order_id"] = current_order_id
            stats["limit_price"] = target_price
            dlog(
                log_tag,
                log_message(
                    'strategies_pm_chase.execute_limit_chase_02',
                    f"{pm_format_cents(target_price)}",
                    f"{format_prediction_market_qty_text(preview_target_qty)}",
                ),
            )
            pm_touch(task)
            try:
                await asyncio.wait_for(
                    cancel_event.wait(),
                    timeout=_cap_wait_seconds(PM_CHASE_QUICK_RETRY_SECONDS),
                )
            except asyncio.TimeoutError:
                pass

        if current_order_id:
            await _reconcile_current_order(finalize=True)
            if current_order_id:
                task["status"] = "FAILED"
                task["error"] = fi18n(
                    "ui.backend.text.pm_order_fill_price_pending" if not current_order_fill.price_ready else "ui.backend.text.order_cancel_unconfirmed",
                    {"order": str(current_order_id)},
                )
                task["end_time"] = _utc_now_iso()
                return

        avg_price = float(filled_value_total / filled_total) if filled_total > DECIMAL_ZERO and filled_value_total > DECIMAL_ZERO else 0.0
        if (
            timed_out
            and normalized_timeout_behavior == "TAKER"
            and (target_qty <= DECIMAL_ZERO or _remaining_qty() > DECIMAL_ZERO)
        ):
            remaining_qty = _remaining_qty()
            market_amount = float(remaining_qty)
            market_order_mode = "BY_BASE"
            if target_qty <= DECIMAL_ZERO:
                market_amount = amount
                market_order_mode = order_mode
            if market_amount > 0:
                refill_text = (
                    format_prediction_market_qty_text(remaining_qty)
                    if target_qty > DECIMAL_ZERO
                    else fi18n('ui.backend.text.pm_chase_execute_limit_chase_005')
                )
                dlog(
                    log_tag,
                    log_message('strategies_pm_chase.execute_limit_chase_01', f"{refill_text}"),
                )
                try:
                    result = await pm_execute_market_order(
                        task_id,
                        task,
                        ctx,
                        side=side,
                        shares=market_amount,
                        log_tag=log_tag,
                        order_mode=market_order_mode,
                        validity_type="FAK",
                        market_price_protection=None,
                        progress_prefix="TIMEOUT_MARKET_FALLBACK",
                    )
                except FillEvidenceError as exc:
                    exc.fail_task(task)
                    task["realtime_stats"]["filled_qty"] = float(filled_total) + exc.quantity if exc.quantity > 0 else None
                    task["realtime_stats"].update(avg_price=0.0, filled_price=0.0)
                    task["end_time"] = _utc_now_iso()
                    pm_touch(task)
                    return
                except Exception as exc:
                    if filled_total <= DECIMAL_ZERO or not is_chase_minimum_rejection(exc):
                        raise
                    result = {}
                taker_filled_qty = pm_to_decimal(result.get("filled_qty"), "0")
                taker_avg_price = pm_to_decimal(result.get("avg_price"), "0")
                if taker_filled_qty > DECIMAL_ZERO:
                    filled_total += taker_filled_qty
                    if taker_avg_price > DECIMAL_ZERO:
                        filled_value_total += taker_filled_qty * taker_avg_price
                avg_price = (
                    float(filled_value_total / filled_total)
                    if filled_total > DECIMAL_ZERO and filled_value_total > DECIMAL_ZERO
                    else float(result.get("avg_price") or 0)
                )
                if target_qty > DECIMAL_ZERO and filled_total / target_qty >= PM_TASK_COMPLETION_RATIO:
                    _mark_chase_final(
                        task,
                        side=side,
                        order_mode=order_mode,
                        target_qty=target_qty,
                        filled_qty=filled_total,
                        avg_price=avg_price,
                        final_status="COMPLETED",
                        fill_state="FULL",
                        progress="",
                        log_tag=log_tag,
                    )
                    return

        if timed_out and filled_total <= DECIMAL_ZERO:
            _mark_chase_final(
                task,
                side=side,
                order_mode=order_mode,
                target_qty=target_qty if target_qty > DECIMAL_ZERO else DECIMAL_ZERO,
                filled_qty=filled_total,
                avg_price=avg_price,
                final_status="FAILED",
                fill_state="NONE",
                progress="",
                error=fi18n("ui.backend.text.pm_chase_timeout_order_cancelled"),
                log_tag=log_tag,
            )
        elif filled_total > DECIMAL_ZERO:
            _mark_chase_final(
                task,
                side=side,
                order_mode=order_mode,
                target_qty=target_qty if target_qty > DECIMAL_ZERO else filled_total,
                filled_qty=filled_total,
                avg_price=avg_price,
                final_status="PARTIAL",
                fill_state="PARTIAL",
                progress="",
                error=(
                    fi18n("ui.backend.text.pm_chase_timeout_keep_partial")
                    if timed_out
                    else distance_exceeded_reason or fi18n("ui.backend.text.stopped_partial_filled")
                ),
                log_tag=log_tag,
            )
        elif distance_exceeded_reason:
            _mark_chase_final(
                task,
                side=side,
                order_mode=order_mode,
                target_qty=target_qty if target_qty > DECIMAL_ZERO else DECIMAL_ZERO,
                filled_qty=filled_total,
                avg_price=avg_price,
                final_status="FAILED",
                fill_state="NONE",
                progress="",
                error=distance_exceeded_reason,
                log_tag=log_tag,
            )
        elif cancel_event.is_set():
            _mark_chase_final(
                task,
                side=side,
                order_mode=order_mode,
                target_qty=target_qty if target_qty > DECIMAL_ZERO else DECIMAL_ZERO,
                filled_qty=filled_total,
                avg_price=avg_price,
                final_status="CANCELLED",
                fill_state="NONE",
                progress="",
                error=fi18n("ui.backend.text.pm_order_manual_stopped"),
                log_tag=log_tag,
            )
        else:
            _mark_chase_final(
                task,
                side=side,
                order_mode=order_mode,
                target_qty=target_qty if target_qty > DECIMAL_ZERO else DECIMAL_ZERO,
                filled_qty=filled_total,
                avg_price=avg_price,
                final_status="FAILED",
                fill_state="NONE",
                progress="",
                error=fi18n("ui.backend.text.not_filled"),
                log_tag=log_tag,
            )
    finally:
        if current_order_id:
            try:
                await _reconcile_current_order(finalize=True)
            except FillEvidenceError as exc:
                task["status"] = "FAILED"
                task["error"] = str(exc)
                task["end_time"] = _utc_now_iso()
        if current_order_id:
            stats["active_order_id"] = current_order_id
            task["status"] = "FAILED"
            task["error"] = fi18n(
                "ui.backend.text.pm_order_fill_price_pending" if not current_order_fill.price_ready else "ui.backend.text.order_cancel_unconfirmed",
                {"order": str(current_order_id)},
            )
            task["end_time"] = _utc_now_iso()
        else:
            stats.pop("active_order_id", None)
        pm_touch(task)


async def run(task_id: str, tasks_db: Dict[str, Any], cancel_event: asyncio.Event, **kwargs):
    task = tasks_db.get(task_id)
    if not isinstance(task, dict):
        return

    params = dict(kwargs or {})
    log_tag = f"PM-CHASE-{task_id[-6:]}"
    feed_intent = _extract_feed_intent(task, params)
    try:
        ctx = pm_prepare_context(task_id, task, params, context_label="PM_CHASE")
    except Exception as exc:
        pm_mark_task_failed(task, exc, progress=fi18n("ui.backend.text.startup_validation_failed"), log_tag=log_tag)
        return

    execution_mode = _normalize_execution_mode(params)
    side = pm_get_side(params)
    order_mode = normalize_prediction_market_order_mode(params.get("orderMode") or params.get("order_mode"))
    amount = pm_to_float(params.get("amount"), 0.0)
    chase_interval_minutes = max(0.000001, pm_to_float(params.get("chaseInterval") or params.get("chase_interval"), 1.0))
    raw_stop_type = _normalize_stop_type(params.get("chaseStopType") or params.get("chase_stop_type"))
    raw_stop_value = max(0.0, pm_to_float(params.get("chaseStopValue") or params.get("chase_stop_value"), 0.0))
    bbo_object = _normalize_bbo_object(params)
    bbo_type = _normalize_bbo_type(params)
    bbo_value = _normalize_bbo_value(params)
    limit_chase_timeout, limit_chase_timeout_behavior = get_prediction_market_limit_chase_policy()

    chase_stop_type = raw_stop_type if execution_mode != "MARKET" and raw_stop_value > 0 else "NONE"
    chase_stop_value = raw_stop_value if chase_stop_type != "NONE" else 0.0
    slippage_type = raw_stop_type if execution_mode == "MARKET" and raw_stop_value > 0 else "NONE"
    slippage_value = raw_stop_value if slippage_type != "NONE" else 0.0

    task["side"] = side
    task["orderMode"] = order_mode
    task["order_mode"] = order_mode
    task["marketType"] = PM_MARKET_TYPE
    task["market_type"] = PM_MARKET_TYPE
    task["executionVenue"] = "LOCAL"
    task["execution_venue"] = "LOCAL"
    task["executionMode"] = execution_mode
    task["execution_mode"] = execution_mode
    task["amount"] = amount
    task["chaseInterval"] = chase_interval_minutes
    task["chase_interval"] = chase_interval_minutes
    task["chaseStopType"] = raw_stop_type
    task["chase_stop_type"] = raw_stop_type
    task["chaseStopValue"] = raw_stop_value
    task["chase_stop_value"] = raw_stop_value
    task["chaseBboObject"] = bbo_object
    task["chase_bbo_object"] = bbo_object
    task["chaseBboType"] = bbo_type
    task["chase_bbo_type"] = bbo_type
    task["chaseBboValue"] = bbo_value
    task["chase_bbo_value"] = bbo_value
    task["timeout"] = limit_chase_timeout
    task["timeout_behavior"] = limit_chase_timeout_behavior
    task["validityType"] = "FAK" if execution_mode == "MARKET" else "GTC"
    task["validity_type"] = task["validityType"]
    stats = task.setdefault("realtime_stats", {})
    stats.update(
        {
            "filled_qty": 0.0,
            "real_filled": 0.0,
            "fill_state": "NONE",
            "order_mode": order_mode,
            "execution_mode": execution_mode,
            "market_price_protection": None,
            "limit_price": None,
            "order_start_price": 0.0,
            "timeout_seconds": limit_chase_timeout if execution_mode != "MARKET" else 0,
            "timeout_behavior": limit_chase_timeout_behavior,
        }
    )
    pm_touch(task)

    if amount <= 0:
        pm_mark_task_failed(
            task,
            fi18n("ui.backend.text.pm_order_amount_shares_must_be_positive"),
            progress=fi18n("ui.backend.text.invalid_parameters"),
            log_tag=log_tag,
        )
        return

    trigger_price = max(0.0, pm_to_float(params.get("triggerPrice") or params.get("trigger_price"), 0.0))
    trigger_condition = str(params.get("triggerCondition") or params.get("trigger_condition") or "").strip()
    has_trigger = trigger_price > 0 and bool(trigger_condition)
    activation_price_type = pm_get_activation_price_type(params)
    if has_trigger:
        activation_price_type = pm_apply_activation_price_type(task, params, activation_price_type)
    activation_feed_subscribed = False

    try:
        if has_trigger:
            await pm_subscribe_task_price(task_id, task, ctx, intent=feed_intent, price_type=activation_price_type)
            activation_feed_subscribed = True

        try:
            started = await _wait_for_trigger(
                task_id,
                task,
                ctx,
                params,
                cancel_event,
                activation_price_type,
            )
        finally:
            if activation_feed_subscribed:
                await pm_unsubscribe_task_price(task_id, ctx, price_type=activation_price_type)
                activation_feed_subscribed = False

        if not started or cancel_event.is_set():
            task["status"] = "CANCELLED"
            task["error"] = fi18n("ui.backend.text.pm_order_manual_stopped")
            task["end_time"] = _utc_now_iso()
            pm_touch(task)
            return

        if execution_mode == "MARKET":
            execution_feed_subscribed = False
            try:
                if slippage_type != "NONE":
                    await pm_subscribe_limit_chase_reference_prices(task_id, task, ctx, intent=feed_intent)
                    execution_feed_subscribed = True
                await _execute_market_fak(
                    task_id,
                    task,
                    ctx,
                    params,
                    cancel_event,
                    side=side,
                    amount=amount,
                    order_mode=order_mode,
                    slippage_type=slippage_type,
                    slippage_value=slippage_value,
                    log_tag=log_tag,
                )
            finally:
                if execution_feed_subscribed:
                    await pm_unsubscribe_limit_chase_reference_prices(task_id, ctx)
            return

        execution_feed_subscribed = False
        try:
            await pm_subscribe_limit_chase_reference_prices(task_id, task, ctx, intent=feed_intent)
            execution_feed_subscribed = True
            await _execute_limit_chase(
                task_id,
                task,
                ctx,
                cancel_event,
                side=side,
                amount=amount,
                order_mode=order_mode,
                chase_interval_minutes=chase_interval_minutes,
                timeout=limit_chase_timeout,
                timeout_behavior=limit_chase_timeout_behavior,
                chase_stop_type=chase_stop_type,
                chase_stop_value=chase_stop_value,
                bbo_object=bbo_object,
                bbo_type=bbo_type,
                bbo_value=bbo_value,
                log_tag=log_tag,
            )
        finally:
            if execution_feed_subscribed:
                await pm_unsubscribe_limit_chase_reference_prices(task_id, ctx)
    except FillEvidenceError as exc:
        task["status"] = "FAILED"
        task["error"] = str(exc)
        task["end_time"] = _utc_now_iso()
        pm_touch(task)
    except Exception as exc:
        if float(task.get("realtime_stats", {}).get("filled_qty") or 0) > 0:
            task["status"] = "PARTIAL"
            task["error"] = normalize_prediction_market_submit_error(exc)
            pm_mark_hl_rate_limit_risk(task, exc)
            task["end_time"] = _utc_now_iso()
            pm_touch(task)
        else:
            pm_mark_task_failed(task, exc, progress="", log_tag=log_tag)
    finally:
        if activation_feed_subscribed:
            await pm_unsubscribe_task_price(task_id, ctx, price_type=activation_price_type)
