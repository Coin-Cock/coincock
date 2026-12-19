"""Prediction-market BTD with independent tracking and shared execution and fill rules."""

from main_app.log_text import log_message
import asyncio
from exchanges.fill_confirmation import FillEvidenceError
from strategies.pm_fill_accounting import fail_pm_fill_task
import math

from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n
from strategies.btd_tracking import BTDTracking, can_skip_btd_activation, validate_btd_params
from strategies.builtin_activation_control import consume_skip_builtin_activation
from strategies.pm_shared import (
    pm_prepare_market_rules as prepare_market_rules,
    pm_apply_activation_price_type, pm_execute_market_order, pm_format_cents,
    pm_get_stream_or_reference_price, pm_is_hyperliquid_provider,
    pm_mark_hl_rate_limit_risk, pm_mark_task_completed, pm_mark_task_failed,
    pm_min_notional_for_provider, pm_prepare_context, pm_subscribe_task_price,
    pm_touch, pm_unsubscribe_task_price,
)

can_skip_builtin_activation = can_skip_btd_activation


def _cancel(task):
    partial = task.get("realtime_stats", {}).get("filled_qty", 0) > 0
    task["status"] = "PARTIAL" if partial else "CANCELLED"
    task["error"] = fi18n("ui.backend.text.manual_stop_partial_filled" if partial else "ui.backend.text.manual_stop")
    pm_touch(task)


async def _wait(cancel_event):
    try:
        await asyncio.wait_for(cancel_event.wait(), timeout=0.8)
    except asyncio.TimeoutError:
        pass


async def run(task_id, tasks_db, cancel_event, **kwargs):
    task = tasks_db[task_id]
    params = dict(kwargs)
    ctx = None
    dynamic_order = None
    subscribed = False
    log_tag = f"PM-BTD-{task_id[-6:]}"
    stats = task.setdefault("realtime_stats", {})
    stats.update({
        "current": 0.0, "current_price": 0.0, "extreme": 0.0, "extreme_price": 0.0,
        "trigger": 0.0, "trigger_price": 0.0, "target_qty": 0.0, "filled_qty": 0.0,
        "filled_price": 0.0, "avg_price": 0.0, "progress_phase": "INIT",
    })
    price_type = params.get("pmTriggerPriceType", "MID")
    try:
        validate_btd_params(params, prediction_market=True)
        if price_type not in {"MID", "LAST"}:
            raise ValueError(fi18n("strategy.strategy_btd.text.invalid_configuration", {"field": "pmTriggerPriceType"}))
        if cancel_event.is_set():
            _cancel(task)
            return
        tracker = BTDTracking(params)
        pm_apply_activation_price_type(task, params, price_type)
        stats["price_type"] = price_type
        ctx = pm_prepare_context(task_id, task, params, context_label="PM_BTD")
        subscribed = True
        await pm_subscribe_task_price(task_id, task, ctx, price_type=price_type)
        task["status"] = "WAITING"
        while not cancel_event.is_set():
            if dynamic_order is not None and await dynamic_order.poll():
                return
            price = float(await pm_get_stream_or_reference_price(
                task_id, task, ctx, scene="PM_BTD_PRICE", context_label="PM_BTD", price_type=price_type,
            ) or 0)
            if not math.isfinite(price) or not 0 < price < 1:
                stats["progress_phase"] = "LOCAL_WAITING_MARKET"
                task["progress"] = fi18n("ui.backend.text.waiting_market_data")
                pm_touch(task)
                await _wait(cancel_event)
                continue
            if cancel_event.is_set():
                break
            fire = tracker.observe(price, skip=not tracker.activated and consume_skip_builtin_activation(task))
            stats.update({
                "current": price, "current_price": price, "initial_price": float(tracker.initial),
                "activation_wait_direction": ("UP" if tracker.highest else "DOWN") if tracker.waits_for_price else "NOW",
                "extreme": float(tracker.extreme), "extreme_price": float(tracker.extreme),
                "trigger": float(tracker.trigger), "trigger_price": float(tracker.trigger),
                "progress_phase": "LOCAL_TRACKING" if tracker.activated else "LOCAL_WAITING",
            })
            task["status"] = "RUNNING" if tracker.activated else "WAITING"
            task["progress"] = fi18n("strategy.strategy_btd.text.tracking_progress", {
                "current": pm_format_cents(price), "extreme": pm_format_cents(tracker.extreme),
                "trigger": pm_format_cents(tracker.trigger),
            }) if tracker.activated else fi18n("ui.backend.text.waiting_activation")
            pm_touch(task)
            if tracker.activated and params["executionMethod"] == "DYNAMIC":
                if dynamic_order is None:
                    from strategies.pm_btd_dynamic import PMBTDDynamicOrder
                    snapshot = await asyncio.to_thread(ctx.provider.fetch_market_snapshot, ctx.token_id, ctx.account_id)
                    dynamic_order = PMBTDDynamicOrder(task_id, task, params, ctx, snapshot, cancel_event)
                await dynamic_order.maintain(tracker.trigger)
                stats["progress_phase"] = "LOCAL_DYNAMIC"
                pm_touch(task)
                if dynamic_order.done:
                    return
            elif fire:
                if cancel_event.is_set():
                    break
                task["status"] = "SETTLING"
                stats["progress_phase"] = "LOCAL_EXECUTING"
                is_hl = pm_is_hyperliquid_provider(ctx.provider.provider_id)
                result = await pm_execute_market_order(
                    task_id, task, ctx, side=params["side"], shares=params["amount"],
                    order_mode=params["orderMode"], log_tag=log_tag, progress_prefix="MARKET_EXECUTION",
                    min_notional=pm_min_notional_for_provider(ctx.provider.provider_id) if is_hl and params["side"] == "BUY" else None,
                )
                stats.update({
                    "target_qty": float(result["target_qty"]), "target_shares": float(result["target_qty"]),
                    "filled_qty": float(result["filled_qty"]), "filled_price": float(result["avg_price"]),
                    "avg_price": float(result["avg_price"]),
                })
                if result["fill_state"] == "FULL":
                    stats["progress_phase"] = "LOCAL_FULL"
                    pm_mark_task_completed(task, progress="")
                elif stats["filled_qty"] > 0:
                    task["status"] = "PARTIAL"
                    stats["progress_phase"] = "LOCAL_PARTIAL"
                    task["error"] = fi18n("ui.backend.text.partial_completed")
                    pm_touch(task)
                elif cancel_event.is_set():
                    _cancel(task)
                else:
                    pm_mark_task_failed(task, fi18n("ui.backend.text.not_filled"), progress="", log_tag=log_tag)
                return
            await _wait(cancel_event)
        _cancel(task)
    except asyncio.CancelledError:
        _cancel(task)
    except FillEvidenceError as exc:
        fail_pm_fill_task(task, exc, known_quantity=dynamic_order.filled if dynamic_order is not None else None)
        pm_mark_task_failed(task, exc, log_tag=log_tag)
    except Exception as exc:
        if stats["filled_qty"] > 0:
            task["status"] = "PARTIAL"
            task["error"] = fi18n("ui.backend.text.execution_exception_partial")
            stats["progress_phase"] = "LOCAL_PARTIAL"
            pm_mark_hl_rate_limit_risk(task, exc)
            pm_touch(task)
        else:
            pm_mark_task_failed(task, exc, progress=fi18n("ui.backend.text.execution_failed"), log_tag=log_tag)
    finally:
        if dynamic_order is not None:
            try:
                await dynamic_order.close()
            except FillEvidenceError as exc:
                fail_pm_fill_task(task, exc, known_quantity=dynamic_order.filled)
            except Exception as exc:
                if not stats.get("fill_evidence_error"):
                    task["status"] = "PARTIAL" if stats["filled_qty"] > 0 else "FAILED"
                    task["error"] = str(exc)
                dlog(log_tag, log_message('strategies_pm_btd.run_02', f"{exc}"))
            pm_touch(task)
        if subscribed and ctx is not None:
            try:
                await pm_unsubscribe_task_price(task_id, ctx, price_type=price_type)
            except Exception as exc:
                dlog(log_tag, log_message('strategies_pm_btd.run_01', f"{exc}"))
