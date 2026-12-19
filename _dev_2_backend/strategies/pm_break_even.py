"""Prediction-market BreakEven execution."""

from __future__ import annotations

import asyncio
from exchanges.fill_confirmation import FillEvidenceError
from strategies.pm_fill_accounting import fail_pm_fill_task
from typing import Any, Dict

from main_app.frontend_i18n import frontend_i18n as fi18n
from strategies.pm_shared import (
    pm_prepare_market_rules as prepare_market_rules,
    pm_execute_market_order,
    pm_format_cents,
    pm_get_runtime_position_row,
    pm_get_stream_or_reference_price,
    pm_mark_task_completed,
    pm_mark_hl_rate_limit_risk,
    pm_mark_task_failed,
    pm_is_hyperliquid_provider,
    pm_min_notional_for_provider,
    pm_position_row_avg_price,
    pm_position_row_shares,
    pm_prepare_context,
    pm_subscribe_task_price,
    pm_to_float,
    pm_touch,
    pm_utc_now_iso,
    pm_unsubscribe_task_price,
)
from strategies.builtin_activation_control import consume_skip_builtin_activation
from strategies.pm_break_even_po import execute_recovery_post_only
from methods.method_prediction_market_target import (
    normalize_prediction_market_order_mode,
    normalize_prediction_market_submit_error,
)

PM_BREAK_EVEN_PRICE_TYPE_DEFAULT = "LAST"
PM_BREAK_EVEN_SUPPORTED_PRICE_TYPES = {"LAST", "MID"}


def _is_tracking_mode(params: Dict[str, Any]) -> bool:
    execution_type = str(params.get("executionType") or params.get("execution_type") or "MARKET_MONITOR").strip().upper()
    return execution_type == "MARKET_MONITOR"


def _normalize_price_type(params: Dict[str, Any]) -> str:
    price_type = str(
        params.get("pmPriceType")
        or params.get("pm_price_type")
        or params.get("priceType")
        or params.get("price_type")
        or PM_BREAK_EVEN_PRICE_TYPE_DEFAULT
    ).strip().upper()
    return price_type if price_type in PM_BREAK_EVEN_SUPPORTED_PRICE_TYPES else PM_BREAK_EVEN_PRICE_TYPE_DEFAULT


def _sync_price_type_fields(target: Dict[str, Any], price_type: str) -> None:
    target["pmPriceType"] = price_type
    target["pm_price_type"] = price_type
    target["priceType"] = price_type
    target["price_type"] = price_type


def _normalize_trigger_type(params: Dict[str, Any]) -> str:
    trigger_type = str(params.get("triggerType") or params.get("trigger_type") or "ROI").strip().upper()
    if trigger_type in {"IMMEDIATE", "RECOVERY_CLOSE"}:
        return trigger_type
    return "ROI"


def _normalize_order_mode(params: Dict[str, Any]) -> str:
    amount_type = str(params.get("amountType") or params.get("amount_type") or "").strip().upper()
    if amount_type == "U":
        return "BY_QUOTE"
    if amount_type == "COIN":
        return "BY_BASE"
    return normalize_prediction_market_order_mode(params.get("orderMode") or params.get("order_mode"))


def _normalize_premium_type(params: Dict[str, Any]) -> str:
    premium_type = str(params.get("premiumType") or params.get("premium_type") or "SMART").strip().upper()
    if premium_type == "MANUAL":
        return "MANUAL"
    return "SMART"


def can_skip_builtin_activation(task: dict, tasks_db: dict) -> tuple[bool, str]:
    if str(task.get("status") or "").upper() != "WAITING":
        return False, fi18n("ui.backend.text.builtin_activation_not_waiting")
    params = task.get("params", {}) or {}
    trigger_type = _normalize_trigger_type(params)
    try:
        has_price = float(params.get("triggerPrice") or params.get("trigger_price") or 0) > 0
    except Exception:
        has_price = False
    try:
        has_roi = float(params.get("triggerRoi") or params.get("trigger_roi") or 0) > 0
    except Exception:
        has_roi = False
    if trigger_type == "ROI" and (has_price or has_roi):
        return True, fi18n("ui.backend.text.builtin_activation_skip_price_available")
    return False, fi18n("ui.backend.text.builtin_activation_none_available")


async def run(task_id: str, tasks_db: Dict[str, Any], cancel_event: asyncio.Event, **kwargs):
    task = tasks_db.get(task_id)
    if not isinstance(task, dict):
        return

    params = dict(kwargs or {})
    price_type = _normalize_price_type(params)
    _sync_price_type_fields(params, price_type)
    task_params = task.get("params")
    if isinstance(task_params, dict):
        _sync_price_type_fields(task_params, price_type)
    log_tag = f"PM-BE-{task_id[-6:]}"
    try:
        ctx = pm_prepare_context(task_id, task, params, context_label="PM_BREAK_EVEN")
        await pm_subscribe_task_price(task_id, task, ctx, price_type=price_type)
    except Exception as exc:
        pm_mark_task_failed(task, exc, progress=fi18n("ui.backend.text.startup_validation_failed"), log_tag=log_tag)
        return

    amount = pm_to_float(params.get("amount"), 0.0)
    order_mode = _normalize_order_mode(params)
    is_hl_provider = pm_is_hyperliquid_provider(ctx.provider.provider_id)
    provider_min_notional = pm_min_notional_for_provider(ctx.provider.provider_id) if is_hl_provider else None
    trigger_type = _normalize_trigger_type(params)
    trigger_roi = max(0.0, pm_to_float(params.get("triggerRoi") or params.get("trigger_roi"), 0.0)) / 100.0
    is_post_only = str(params.get("executionType") or params.get("execution_type") or "").upper() == "LIMIT_EXCHANGE_PO"
    trigger_price = max(0.0, pm_to_float(params.get("triggerPrice") or params.get("trigger_price"), 0.0))
    premium_type = _normalize_premium_type(params)
    premium_rate_pct = max(0.0, pm_to_float(params.get("premiumRate") or params.get("premium_rate"), 0.0))
    task["side"] = "SELL"
    task["closeSide"] = "LONG"
    task["close_side"] = "LONG"
    task.setdefault("params", {})["closeSide"] = "LONG"
    task["params"]["close_side"] = "LONG"
    task["orderMode"] = order_mode
    task["order_mode"] = order_mode
    task["executionMode"] = "MARKET"
    task["execution_mode"] = "MARKET"
    task["executionType"] = "LIMIT_EXCHANGE_PO" if is_post_only else "MARKET_MONITOR" if _is_tracking_mode(params) else "MARKET_NORMAL"
    task["execution_type"] = task["executionType"]
    _sync_price_type_fields(task, price_type)
    task["premiumType"] = premium_type
    task["premium_type"] = premium_type
    task["premiumRate"] = premium_rate_pct
    task["premium_rate"] = premium_rate_pct
    task["status"] = "RUNNING"
    stats = task.setdefault("realtime_stats", {})

    row = pm_get_runtime_position_row(
        ctx.account_id or "",
        ctx.token_id,
        provider_id=ctx.provider.provider_id,
    )
    position_shares = pm_position_row_shares(row)
    entry_price = pm_position_row_avg_price(row)
    hard_stop = entry_price * (1.0 + premium_rate_pct / 100.0)
    if amount <= 0 and position_shares > 0:
        amount = float(position_shares)
    stats.update(
        {
            "current_price": 0.0,
            "state": "WAITING_TRIGGER",
            "entry_price": entry_price,
            "hard_stop": hard_stop,
            "target_stop_price": hard_stop,
            "trigger_price": trigger_price,
            "trigger_type": trigger_type,
            "trigger_roi": trigger_roi * 100.0,
            "position_shares": float(position_shares),
            "target_qty": float(amount),
            "filled_qty": 0.0,
            "filled_price": None,
            "extreme_price": None,
            "dynamic_stop": None,
            "price_type": price_type,
            "price_target": hard_stop,
        }
    )
    if is_hl_provider:
        stats["minNotional"] = float(provider_min_notional or 0)
    pm_touch(task)

    if amount <= 0:
        pm_mark_task_failed(
            task,
            fi18n("ui.backend.text.pm_order_shares_must_be_positive"),
            progress=fi18n("ui.backend.text.invalid_parameters"),
            log_tag=log_tag,
        )
        await pm_unsubscribe_task_price(task_id, ctx, price_type=price_type)
        return
    if hard_stop <= 0:
        pm_mark_task_failed(
            task,
            fi18n("ui.backend.text.pm_position_avg_price_missing"),
            progress=fi18n("ui.backend.text.position_validation_failed"),
            log_tag=log_tag,
        )
        await pm_unsubscribe_task_price(task_id, ctx, price_type=price_type)
        return

    try:
        if is_post_only:
            if trigger_type != "RECOVERY_CLOSE":
                raise ValueError(fi18n("ui.backend.text.break_even_po_recovery_only"))
            await execute_recovery_post_only(
                task, ctx, cancel_event, amount=amount, order_mode=order_mode,
                hard_stop=hard_stop, log_tag=log_tag,
            )
            return
        tracking = _is_tracking_mode(params)
        if trigger_type == "ROI":
            target_trigger_price = trigger_price if trigger_price > 0 else entry_price * (1.0 + trigger_roi)
            activated = target_trigger_price <= 0
        elif trigger_type == "RECOVERY_CLOSE":
            target_trigger_price = hard_stop
            activated = True
            tracking = False
        else:
            target_trigger_price = 0.0
            activated = True
        extreme_price = 0.0
        trailing_distance = 0.0
        if not activated:
            task["status"] = "WAITING"
            stats["state"] = "WAITING_TRIGGER"
            stats["trigger_price"] = target_trigger_price
            pm_touch(task)

        while not cancel_event.is_set():
            if not activated and consume_skip_builtin_activation(task):
                activated = True
                task["status"] = "RUNNING"
                stats["state"] = "MONITORING_FIXED"
                pm_touch(task)

            price = await pm_get_stream_or_reference_price(
                task_id,
                task,
                ctx,
                scene="PM_BREAK_EVEN_PRICE",
                context_label="PM_BREAK_EVEN",
                price_type=price_type,
            )
            if price <= 0:
                pm_touch(task)
                await asyncio.sleep(0.8)
                continue

            stats["current_price"] = price
            if not activated:
                activated = price >= target_trigger_price
                stats["state"] = "WAITING_TRIGGER"
                stats["trigger_price"] = target_trigger_price
                pm_touch(task)
                if not activated:
                    await asyncio.sleep(0.8)
                    continue
                task["status"] = "RUNNING"
                stats["state"] = "TRACKING_PROFIT" if tracking else "MONITORING_FIXED"
                trailing_distance = max(0.0, price - hard_stop)
                pm_touch(task)

            if not tracking:
                should_sell = price >= hard_stop if trigger_type == "RECOVERY_CLOSE" else price <= hard_stop
                stats["state"] = "MONITORING_RECOVERY_CLOSE" if trigger_type == "RECOVERY_CLOSE" else "MONITORING_FIXED"
                stats["target_stop_price"] = hard_stop
                stats["price_target"] = hard_stop
            else:
                if extreme_price <= 0:
                    extreme_price = price
                    if trailing_distance <= 0:
                        trailing_distance = max(0.0, price - hard_stop)
                extreme_price = max(extreme_price, price)
                dynamic_stop = hard_stop
                if trailing_distance > 0:
                    dynamic_stop = max(hard_stop, extreme_price - trailing_distance)
                stats["state"] = "TRACKING_PROFIT"
                stats["extreme_price"] = extreme_price
                stats["trailing_distance"] = trailing_distance
                stats["dynamic_stop"] = dynamic_stop
                stats["target_stop_price"] = hard_stop
                stats["price_target"] = dynamic_stop
                should_sell = price <= dynamic_stop
            pm_touch(task)

            if should_sell:
                result = await pm_execute_market_order(
                    task_id,
                    task,
                    ctx,
                    side="SELL",
                    shares=amount,
                    order_mode=order_mode,
                    log_tag=log_tag,
                    progress_prefix="MARKET_EXECUTION",
                    min_notional=None,
                )
                if result["fill_state"] == "FULL":
                    stats["filled_qty"] = float(result["filled_qty"] or 0)
                    stats["filled_price"] = float(result.get("avg_price") or 0)
                    stats["avg_price"] = stats["filled_price"]
                    pm_mark_task_completed(task, progress="")
                    return
                if result["filled_qty"] > 0:
                    task["status"] = "PARTIAL"
                    stats["filled_qty"] = float(result["filled_qty"] or 0)
                    stats["filled_price"] = float(result.get("avg_price") or 0)
                    stats["avg_price"] = stats["filled_price"]
                    task["error"] = fi18n("ui.backend.text.partial_completed")
                    task["end_time"] = pm_utc_now_iso()
                    pm_touch(task)
                    return
                pm_mark_task_failed(task, fi18n("ui.backend.text.not_filled"), progress="", log_tag=log_tag)
                return

            await asyncio.sleep(0.8)
    except FillEvidenceError as exc:
        fail_pm_fill_task(task, exc)
        pm_mark_task_failed(task, exc, log_tag=log_tag)
    except Exception as exc:
        if float(task.get("realtime_stats", {}).get("filled_qty") or 0) > 0:
            task["status"] = "PARTIAL"
            task["error"] = normalize_prediction_market_submit_error(exc)
            pm_mark_hl_rate_limit_risk(task, exc)
            task["end_time"] = pm_utc_now_iso()
            pm_touch(task)
        else:
            pm_mark_task_failed(task, exc, progress="", log_tag=log_tag)
    finally:
        await pm_unsubscribe_task_price(task_id, ctx, price_type=price_type)
