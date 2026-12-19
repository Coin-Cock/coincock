"""Prediction-market Trail execution."""

from __future__ import annotations

from main_app.log_text import log_message
import asyncio
from exchanges.fill_confirmation import FillEvidenceError
from strategies.pm_fill_accounting import fail_pm_fill_task
from typing import Any, Dict

from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n
from strategies.pm_shared import (
    pm_prepare_market_rules as prepare_market_rules,
    pm_apply_activation_price_type,
    pm_execute_market_order,
    pm_format_cents,
    pm_get_side,
    pm_get_stream_or_reference_price,
    pm_get_trail_activation_price_type,
    pm_mark_task_completed,
    pm_mark_hl_rate_limit_risk,
    pm_mark_task_failed,
    pm_is_hyperliquid_provider,
    pm_min_notional_for_provider,
    pm_prepare_context,
    pm_subscribe_task_price,
    pm_to_float,
    pm_touch,
    pm_unsubscribe_task_price,
)
from strategies.builtin_activation_control import consume_skip_builtin_activation
from methods.method_prediction_market_target import (
    normalize_prediction_market_order_mode,
    normalize_prediction_market_submit_error,
)

PM_TRAIL_DEFAULT_PRICE_TYPE = "MID"


def _apply_trail_price_type(task: Dict[str, Any], params: Dict[str, Any], price_type: str) -> str:
    normalized = pm_apply_activation_price_type(task, params, price_type)
    nested_params = task.get("params") if isinstance(task, dict) else None
    for target in (task, params, nested_params):
        if isinstance(target, dict):
            target["pmPriceType"] = normalized
            target["pm_price_type"] = normalized
            target["priceType"] = normalized
            target["price_type"] = normalized
            target["triggerPriceRef"] = normalized
            target["trigger_price_ref"] = normalized
    stats = task.setdefault("realtime_stats", {})
    if isinstance(stats, dict):
        stats["price_type"] = normalized
        stats["activation_price_type"] = normalized
        stats["trigger_price_type"] = normalized
    return normalized


def _activation_wait_direction(activation_price: float, current_price: float) -> str:
    if activation_price <= 0:
        return "NOW"
    if activation_price > current_price:
        return "UP"
    if activation_price < current_price:
        return "DOWN"
    return "NOW"


def _callback_distance(params: Dict[str, Any], base_price: float) -> float:
    mode = str(params.get("callbackMode") or params.get("callback_mode") or "PCT").strip().upper()
    if mode == "DIST":
        return max(0.0, pm_to_float(params.get("callbackDistance") or params.get("callback_distance"), 0.0))
    rate = max(0.0, pm_to_float(params.get("callbackRate") or params.get("callback_rate"), 0.0)) / 100.0
    return max(0.0, base_price * rate)


def can_skip_builtin_activation(task: dict, tasks_db: dict) -> tuple[bool, str]:
    if str(task.get("status") or "").upper() != "WAITING":
        return False, fi18n("ui.backend.text.builtin_activation_not_waiting")
    params = task.get("params", {}) or {}
    try:
        has_activation_price = float(params.get("activationPrice") or params.get("activation_price") or 0) > 0
    except Exception:
        has_activation_price = False
    return (
        (True, fi18n("ui.backend.text.builtin_activation_skip_price_available"))
        if has_activation_price
        else (False, fi18n("ui.backend.text.builtin_activation_none_available"))
    )


async def run(task_id: str, tasks_db: Dict[str, Any], cancel_event: asyncio.Event, **kwargs):
    task = tasks_db.get(task_id)
    if not isinstance(task, dict):
        return

    params = dict(kwargs or {})
    log_tag = f"PM-TRAIL-{task_id[-6:]}"
    trail_price_type = pm_get_trail_activation_price_type(params, default=PM_TRAIL_DEFAULT_PRICE_TYPE)
    trail_price_type = _apply_trail_price_type(task, params, trail_price_type)
    try:
        ctx = pm_prepare_context(task_id, task, params, context_label="PM_TRAIL")
        await pm_subscribe_task_price(task_id, task, ctx, price_type=trail_price_type)
    except Exception as exc:
        pm_mark_task_failed(task, exc, progress=fi18n("ui.backend.text.startup_validation_failed"), log_tag=log_tag)
        return

    side = pm_get_side(params)
    amount = pm_to_float(params.get("amount"), 0.0)
    order_mode = normalize_prediction_market_order_mode(params.get("orderMode") or params.get("order_mode"))
    is_hl_provider = pm_is_hyperliquid_provider(ctx.provider.provider_id)
    provider_min_notional = pm_min_notional_for_provider(ctx.provider.provider_id) if is_hl_provider else None
    activation_price = max(0.0, pm_to_float(params.get("activationPrice") or params.get("activation_price"), 0.0))
    task["side"] = side
    task["orderMode"] = order_mode
    task["order_mode"] = order_mode
    task["executionVenue"] = "LOCAL"
    task["execution_venue"] = "LOCAL"
    task["executionMethod"] = "MARKET"
    task["execution_method"] = "MARKET"
    _apply_trail_price_type(task, params, trail_price_type)
    task["status"] = "RUNNING" if activation_price <= 0 else "WAITING"
    task["progress"] = (
        fi18n("ui.backend.text.pm_trail_local_tracking_latest")
        if activation_price <= 0
        else fi18n("ui.backend.text.waiting_activation")
    )
    stats = task.setdefault("realtime_stats", {})
    stats.update(
        {
            "current": 0.0,
            "current_price": 0.0,
            "extreme": 0.0,
            "extreme_price": 0.0,
            "trigger": 0.0,
            "trigger_price": 0.0,
            "filled_qty": 0.0,
            "filled_price": 0.0,
            "target_qty": 0.0,
            "price_type": trail_price_type,
            "activation_price_type": trail_price_type,
            "trigger_price_type": trail_price_type,
            "progress_phase": "LOCAL_WAITING" if activation_price > 0 else "LOCAL_TRACKING",
        }
    )
    dlog(
        log_tag,
        log_message('strategies_pm_trail.run_03', f"{trail_price_type}")
        + (f" | activation={pm_format_cents(activation_price)}" if activation_price > 0 else ""),
    )
    pm_touch(task)

    try:
        activated = activation_price <= 0
        activation_direction = ""
        extreme_price = 0.0
        trigger_price = 0.0
        while not cancel_event.is_set():
            if not activated and consume_skip_builtin_activation(task):
                activated = True
                task["status"] = "RUNNING"
                stats["progress_phase"] = "LOCAL_SKIP_ACTIVATION"
                task["progress"] = fi18n("ui.backend.text.skip_builtin_activation_started")
                pm_touch(task)

            price = await pm_get_stream_or_reference_price(
                task_id,
                task,
                ctx,
                scene="PM_TRAIL_PRICE",
                context_label="PM_TRAIL",
                price_type=trail_price_type,
            )
            if price <= 0:
                stats["progress_phase"] = "LOCAL_WAITING_MARKET"
                task["progress"] = fi18n("ui.backend.text.waiting_market_data")
                pm_touch(task)
                await asyncio.sleep(0.8)
                continue

            if not activated:
                if activation_direction not in {"UP", "DOWN", "NOW"}:
                    activation_direction = _activation_wait_direction(activation_price, price)
                if activation_direction == "UP":
                    activated = price >= activation_price
                elif activation_direction == "DOWN":
                    activated = price <= activation_price
                else:
                    activated = True
                trigger_condition = fi18n('ui.backend.text.plan_both_grid01_resolve_trigger_compare_symbol_003') if activation_direction == "UP" else fi18n('ui.backend.text.plan_both_grid01_resolve_trigger_compare_symbol_002') if activation_direction == "DOWN" else "="
                task["status"] = "RUNNING" if activated else "WAITING"
                stats["current"] = price
                stats["current_price"] = price
                stats["progress_phase"] = "LOCAL_TRACKING" if activated else "LOCAL_WAITING"
                task["progress"] = fi18n(
                    "ui.backend.text.pm_trail_waiting_activation_progress",
                    {"p0": pm_format_cents(price), "p1": trigger_condition, "p2": pm_format_cents(activation_price)},
                )
                pm_touch(task)
                if activated:
                    dlog(
                        log_tag,
                        log_message(
                            'strategies_pm_trail.run_02',
                            f"{pm_format_cents(price)}",
                            f"{pm_format_cents(activation_price)}",
                            f"{trail_price_type}",
                        ),
                    )
                if not activated:
                    await asyncio.sleep(0.8)
                    continue

            task["status"] = "RUNNING"
            if extreme_price <= 0:
                extreme_price = price
            if side == "BUY":
                extreme_price = min(extreme_price, price)
            else:
                extreme_price = max(extreme_price, price)

            distance = _callback_distance(params, extreme_price)
            if distance <= 0:
                raise ValueError(fi18n("ui.backend.text.callback_distance_must_be_positive"))
            trigger_price = extreme_price + distance if side == "BUY" else max(0.0, extreme_price - distance)
            stats.update(
                {
                    "current": price,
                    "current_price": price,
                    "extreme": extreme_price,
                    "extreme_price": extreme_price,
                    "trigger": trigger_price,
                    "trigger_price": trigger_price,
                    "callback_distance": distance,
                    "progress_phase": "LOCAL_TRACKING",
                }
            )
            task["progress"] = fi18n(
                "ui.backend.text.pm_trail_tracking_progress",
                {"p0": pm_format_cents(price), "p1": pm_format_cents(extreme_price), "p2": pm_format_cents(trigger_price)},
            )
            pm_touch(task)

            should_fire = price >= trigger_price if side == "BUY" else price <= trigger_price
            if should_fire:
                dlog(
                    log_tag,
                    log_message(
                        'strategies_pm_trail.run_01',
                        f"{pm_format_cents(price)}",
                        f"{pm_format_cents(trigger_price)}",
                        f"{trail_price_type}",
                    ),
                )
                result = await pm_execute_market_order(
                    task_id,
                    task,
                    ctx,
                    side=side,
                    shares=amount,
                    order_mode=order_mode,
                    log_tag=log_tag,
                    progress_prefix="MARKET_EXECUTION",
                    min_notional=provider_min_notional if is_hl_provider and side == "BUY" else None,
                )
                stats["target_qty"] = float(result["target_qty"])
                stats["target_shares"] = float(result["target_qty"])
                stats["filled_price"] = float(result["avg_price"])
                stats["avg_price"] = float(result["avg_price"])
                if result["fill_state"] == "FULL":
                    stats["progress_phase"] = "LOCAL_FULL"
                    pm_mark_task_completed(task, progress="")
                    return
                if result["filled_qty"] > 0:
                    task["status"] = "PARTIAL"
                    stats["progress_phase"] = "LOCAL_PARTIAL"
                    task["progress"] = ""
                    task["error"] = fi18n("ui.backend.text.partial_completed")
                    pm_touch(task)
                    return
                pm_mark_task_failed(
                    task,
                    fi18n("ui.backend.text.not_filled"),
                    progress=fi18n("ui.backend.text.pm_trail_triggered_not_filled"),
                    log_tag=log_tag,
                )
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
            task.setdefault("realtime_stats", {})["progress_phase"] = "LOCAL_PARTIAL"
            task["progress"] = ""
            pm_touch(task)
        else:
            pm_mark_task_failed(task, exc, progress=fi18n("ui.backend.text.execution_failed"), log_tag=log_tag)
    finally:
        await pm_unsubscribe_task_price(task_id, ctx, price_type=trail_price_type)
