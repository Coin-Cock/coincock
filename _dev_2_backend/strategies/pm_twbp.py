"""Prediction-market TWBP execution."""

from __future__ import annotations
from main_app.log_text import log_message
from exchanges.order_errors import is_insufficient_funds_error

import asyncio
from exchanges.fill_confirmation import FillEvidenceError
from strategies.pm_fill_accounting import fail_pm_fill_task
import random
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, Optional

from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n
from methods.method_prediction_market_target import (
    normalize_prediction_market_order_mode,
    normalize_prediction_market_submit_error,
)
from strategies.twap_terminal import (
    apply_twap_terminal_result,
    build_twap_terminal_log_message,
    build_twap_terminal_result,
    is_cancelled_end_reason,
    should_skip_tail_for_end_reason,
)
from strategies.pm_shared import (
    pm_prepare_market_rules as prepare_market_rules,
    pm_apply_activation_price_type,
    pm_execute_market_order,
    pm_format_shares,
    pm_get_activation_price_type,
    pm_get_side,
    pm_get_stream_or_reference_price,
    pm_is_hyperliquid_provider,
    pm_mark_hl_rate_limit_risk,
    pm_mark_task_failed,
    pm_min_notional_for_provider,
    pm_normalize_provider_id,
    pm_prepare_context,
    pm_round_shares,
    pm_share_step_size_for_provider,
    pm_subscribe_task_price,
    pm_to_decimal,
    pm_to_float,
    pm_touch,
    pm_unsubscribe_task_price,
)
from strategies.builtin_activation_control import consume_skip_builtin_activation
from strategies.twap_activation_timing import TwapActivationTiming
from strategies.pm_time_slice import (
    DECIMAL_ZERO,
    HL_PM_MIN_NOTIONAL,
    HL_PM_STEP_SIZE,
    can_skip_builtin_activation,
    estimate_filled_notional,
    estimate_smart_total,
    format_insufficient_funds_error,
    format_progress_amount,
    is_truthy,
    normalize_chunk_for_rules,
    normalize_randomization_ratio,
    resolve_smart_min_chunk,
    sleep_interruptibly,
    take_pm_force_fill_remaining_request,
    target_unit,
)
from strategies.time_slice_common import normalize_insufficient_funds_behavior


SMART_SPLIT_DYNAMIC_BUFFER = Decimal("1.01")
SMART_SPLIT_MIN_INTERVAL_SECONDS = 0.5


def _sync_twbp_progress(stats: Dict[str, Any], task: Dict[str, Any], order_count: int) -> None:
    task["progress"] = ""


async def _wait_for_start(
    task_id: str,
    task: Dict[str, Any],
    ctx,
    params: Dict[str, Any],
    cancel_event: asyncio.Event,
    activation_price_type: str,
    activation_timing: TwapActivationTiming,
):
    delay_hours = max(0.0, pm_to_float(params.get("delayHours"), 0.0))
    trigger_price = max(0.0, pm_to_float(params.get("triggerPrice") or params.get("trigger_price"), 0.0))
    trigger_condition = str(params.get("triggerCondition") or params.get("trigger_condition") or "").strip()
    trigger_condition = "<=" if trigger_condition == "<=" else ">=" if trigger_condition else ""
    start_at = datetime.now(timezone.utc) + timedelta(hours=delay_hours)
    if delay_hours <= 0 and not (trigger_price > 0 and trigger_condition):
        return ""

    task["status"] = "WAITING"
    task["progress"] = fi18n("ui.backend.text.waiting_trigger_condition")
    if trigger_price > 0 and trigger_condition:
        stats = task.setdefault("realtime_stats", {})
        stats["activation_price_type"] = activation_price_type
        stats["trigger_price_type"] = activation_price_type
        dlog(
            f"PM-TWBP-{task_id[-6:]}",
            log_message('strategies_pm_twbp.wait_for_start_02', f"{trigger_condition}", f"{trigger_price}", f"{activation_price_type}"),
        )
    pm_touch(task)
    while not cancel_event.is_set():
        if consume_skip_builtin_activation(task):
            activation_timing.skip_activation(lambda message: dlog(f"PM-TWBP-{task_id[-6:]}", message))
            task["status"] = "RUNNING"
            task.setdefault("realtime_stats", {})["progress_phase"] = "SKIP_BUILTIN_ACTIVATION"
            task["progress"] = fi18n("ui.backend.text.skip_builtin_activation_started")
            pm_touch(task)
            return ""
        if take_pm_force_fill_remaining_request(task):
            return "force_fill_remaining"
        time_ok = datetime.now(timezone.utc) >= start_at
        price_ok = True
        current_price = 0.0
        if trigger_price > 0 and trigger_condition:
            current_price = await pm_get_stream_or_reference_price(
                task_id,
                task,
                ctx,
                scene="PM_TWBP_TRIGGER",
                context_label="PM_TWBP",
                price_type=activation_price_type,
            )
            price_ok = current_price > 0 and (current_price >= trigger_price if trigger_condition == ">=" else current_price <= trigger_price)
        delay_state = fi18n("ui.backend.text.condition_ok" if time_ok else "ui.backend.text.condition_waiting")
        price_state = fi18n("ui.backend.text.condition_ok" if price_ok else "ui.backend.text.condition_waiting")
        if delay_hours > 0 and trigger_price > 0:
            task["progress"] = fi18n(
                "ui.backend.text.waiting_delay_and_price_condition",
                {"p0": delay_state, "p1": current_price, "p2": trigger_condition, "p3": trigger_price, "p4": price_state},
            )
        elif delay_hours > 0:
            task["progress"] = fi18n("ui.backend.text.waiting_delay_condition", {"p0": delay_state})
        elif trigger_price > 0:
            task["progress"] = fi18n(
                "ui.backend.text.waiting_price_condition",
                {"p0": current_price, "p1": trigger_condition, "p2": trigger_price, "p3": price_state},
            )
        else:
            task["progress"] = fi18n("ui.backend.text.waiting_trigger_condition")
        pm_touch(task)
        if time_ok and price_ok:
            if trigger_price > 0 and trigger_condition:
                dlog(
                    f"PM-TWBP-{task_id[-6:]}",
                    log_message(
                        'strategies_pm_twbp.wait_for_start_01',
                        f"{current_price}",
                        f"{trigger_price}",
                        f"{activation_price_type}",
                    ),
                )
            break
        sleep_result = await sleep_interruptibly(cancel_event, 0.8, task)
        if sleep_result:
            return sleep_result
    if not cancel_event.is_set():
        task["status"] = "RUNNING"
        pm_touch(task)
    return ""


def _price_in_range(price: float, lower: float, upper: float) -> bool:
    if not 0 < price < float("inf"):
        return False
    if lower > 0 and price < lower:
        return False
    if upper > 0 and price > upper:
        return False
    return True


def _update_execution_stats(
    stats: Dict[str, Any],
    *,
    order_mode: str,
    total_amount: Decimal,
    launched_total: Decimal,
    remaining: Decimal,
    filled_total: Decimal,
    filled_notional_total: Decimal,
    target_shares_total: Decimal,
    avg_price: Any = None,
) -> None:
    stats["target_amount"] = float(total_amount)
    stats["target_unit"] = target_unit(order_mode)
    stats["target_qty"] = float(total_amount if order_mode == "BY_BASE" else target_shares_total)
    stats["target_shares"] = stats["target_qty"]
    stats["target_notional"] = float(total_amount) if order_mode == "BY_QUOTE" else 0.0
    stats["filled_qty"] = float(filled_total)
    stats["filled_notional"] = float(filled_notional_total)
    stats["real_filled"] = float(filled_total)
    stats["real_filled_value"] = float(filled_notional_total)
    stats["theo_filled"] = float(launched_total)
    stats["theo_remain"] = float(remaining)
    if avg_price is not None:
        stats["avg_price"] = float(avg_price)


async def run(task_id: str, tasks_db: Dict[str, Any], cancel_event: asyncio.Event, **kwargs):
    task = tasks_db.get(task_id)
    if not isinstance(task, dict):
        return

    params = dict(kwargs or {})
    log_tag = f"PM-TWBP-{task_id[-6:]}"
    trigger_condition_for_start = str(params.get("triggerCondition") or params.get("trigger_condition") or "").strip()
    trigger_condition_for_start = "<=" if trigger_condition_for_start == "<=" else ">=" if trigger_condition_for_start else ""
    has_price_trigger = max(0.0, pm_to_float(params.get("triggerPrice") or params.get("trigger_price"), 0.0)) > 0 and bool(trigger_condition_for_start)
    activation_price_type = pm_get_activation_price_type(params)
    if has_price_trigger:
        activation_price_type = pm_apply_activation_price_type(task, params, activation_price_type)
    active_subscription_price_type = activation_price_type if has_price_trigger else None
    try:
        ctx = pm_prepare_context(task_id, task, params, context_label="PM_TWBP")
        await pm_subscribe_task_price(task_id, task, ctx, price_type=active_subscription_price_type)
    except Exception as exc:
        pm_mark_task_failed(task, exc, progress=fi18n("ui.backend.text.startup_validation_failed"), log_tag=log_tag)
        return

    order_mode = normalize_prediction_market_order_mode(params.get("orderMode") or params.get("order_mode"))
    side = pm_get_side(params)
    provider_id = pm_normalize_provider_id(ctx.provider.provider_id)
    is_hl_provider = pm_is_hyperliquid_provider(provider_id)
    is_poly_provider = not is_hl_provider
    if is_hl_provider:
        step_size = HL_PM_STEP_SIZE
        min_notional = HL_PM_MIN_NOTIONAL
    else:
        step_size = pm_share_step_size_for_provider(provider_id)
        min_notional = pm_min_notional_for_provider(provider_id)
    apply_min_notional_stats = side == "BUY" or is_hl_provider
    apply_share_step_size = order_mode == "BY_BASE"
    total_amount = (
        pm_round_shares(params.get("amount"), step_size)
        if apply_share_step_size
        else pm_to_decimal(params.get("amount"), "0")
    )
    duration_hours = max(0.0, pm_to_float(params.get("duration"), 0.0))
    order_count_param = max(0, int(pm_to_float(params.get("orderCount"), 0) or 0))
    requested_smart_split = is_truthy(params.get("isSmartSplit") or params.get("is_smart_split"))
    is_smart_split = requested_smart_split and not is_poly_provider and order_count_param <= 0
    order_count = max(1, order_count_param or 1)
    randomization_ratio = 0.0 if is_smart_split else normalize_randomization_ratio(params)
    tail_mode = str(params.get("twbpTailMode") or params.get("twbp_tail_mode") or "FILL_REMAINING").strip().upper()
    skip_tail_cleanup = tail_mode == "IGNORE_REMAINING"
    insufficient_funds_behavior = normalize_insufficient_funds_behavior(
        params.get("insufficientFundsBehavior") or params.get("insufficient_funds_behavior")
    )
    continue_on_insufficient_funds = insufficient_funds_behavior == "CONTINUE"
    lower = max(0.0, pm_to_float(params.get("priceRangeLower") or params.get("price_range_lower"), 0.0))
    upper = max(0.0, pm_to_float(params.get("priceRangeUpper") or params.get("price_range_upper"), 0.0))
    if total_amount <= 0:
        pm_mark_task_failed(
            task,
            fi18n("ui.backend.text.order_amount_too_small_min_unit", {"p0": target_unit(order_mode)}),
            progress=fi18n("ui.backend.text.invalid_parameters"),
            log_tag=log_tag,
        )
        await pm_unsubscribe_task_price(task_id, ctx, price_type=active_subscription_price_type)
        return
    if duration_hours <= 0:
        pm_mark_task_failed(
            task,
            fi18n("ui.backend.text.twbp_duration_must_be_positive"),
            progress=fi18n("ui.backend.text.invalid_parameters"),
            log_tag=log_tag,
        )
        await pm_unsubscribe_task_price(task_id, ctx, price_type=active_subscription_price_type)
        return
    if lower < 0 or upper <= 0 or lower >= upper:
        pm_mark_task_failed(
            task,
            fi18n("ui.backend.text.twbp_price_range_invalid"),
            progress=fi18n("ui.backend.text.invalid_parameters"),
            log_tag=log_tag,
        )
        await pm_unsubscribe_task_price(task_id, ctx, price_type=active_subscription_price_type)
        return

    smart_progress_total: Any = "?" if is_smart_split else order_count
    current_interval_seconds = 0.0
    stats = task.setdefault("realtime_stats", {})
    stats.update(
        {
            "target_amount": float(total_amount),
            "target_unit": target_unit(order_mode),
            "target_qty": float(total_amount) if order_mode == "BY_BASE" else 0.0,
            "target_notional": float(total_amount) if order_mode == "BY_QUOTE" else 0.0,
            "filled_qty": 0.0,
            "filled_notional": 0.0,
            "real_filled": 0.0,
            "real_filled_value": 0.0,
            "theo_filled": 0.0,
            "theo_remain": float(total_amount),
            "order_mode": order_mode,
            "placed": 0,
            "finished": 0,
            "success": 0,
            "skipped": 0,
            "decision_evaluated": 0,
            "randomization": float(randomization_ratio * 100.0),
            "twbpTailMode": "IGNORE_REMAINING" if skip_tail_cleanup else "FILL_REMAINING",
            "insufficientFundsBehavior": insufficient_funds_behavior,
            "insufficient_funds_miss_count": 0,
            "minNotional": float(min_notional) if apply_min_notional_stats else 0.0,
            "stepSize": float(step_size) if apply_share_step_size else 0.0,
            "isSmartSplit": is_smart_split,
            "price_range_lower": lower,
            "price_range_upper": upper,
            "twbp_progress_segments": [],
        }
    )
    balance_decision_entries: Dict[int, Dict[str, Any]] = {}
    tail_progress_entries: Dict[int, Dict[str, Any]] = {}

    def register_balance_decision(decision_key: int, qty_dec: Decimal, value_dec: Decimal, launched: bool) -> None:
        balance_decision_entries[decision_key] = {
            "index": int(decision_key),
            "segment_type": "DECISION",
            "theoretical_qty": qty_dec,
            "theoretical_value": value_dec,
            "effective_qty": qty_dec,
            "effective_value": value_dec,
            "real_qty": DECIMAL_ZERO,
            "real_value": DECIMAL_ZERO,
            "base_visible": True,
            "launched": launched,
            "filled": False,
            "resolved": (not launched),
        }

    def resolve_balance_decision(decision_key: int, qty_dec: Decimal, value_dec: Decimal) -> None:
        decision = balance_decision_entries.get(decision_key)
        if not decision:
            return
        decision["real_qty"] = qty_dec
        decision["real_value"] = value_dec
        decision["effective_qty"] = qty_dec
        decision["effective_value"] = value_dec
        decision["filled"] = qty_dec > DECIMAL_ZERO
        decision["resolved"] = True

    def mark_balance_decision_scheduled_miss(decision_key: int) -> None:
        decision = balance_decision_entries.get(decision_key)
        if not decision:
            return
        decision["real_qty"] = DECIMAL_ZERO
        decision["real_value"] = DECIMAL_ZERO
        decision["effective_qty"] = decision["theoretical_qty"]
        decision["effective_value"] = decision["theoretical_value"]
        decision["filled"] = False
        decision["resolved"] = True
        decision["insufficient_funds"] = True

    def register_tail_progress_segment(segment_key: int, qty_dec: Decimal, value_dec: Decimal) -> None:
        tail_progress_entries[segment_key] = {
            "index": int(segment_key),
            "segment_type": "TAIL",
            "theoretical_qty": qty_dec,
            "theoretical_value": value_dec,
            "effective_qty": qty_dec,
            "effective_value": value_dec,
            "real_qty": DECIMAL_ZERO,
            "real_value": DECIMAL_ZERO,
            "base_visible": False,
            "launched": True,
            "filled": False,
            "resolved": False,
        }

    def resolve_tail_progress_segment(segment_key: int, qty_dec: Decimal, value_dec: Decimal) -> None:
        entry = tail_progress_entries.get(segment_key)
        if not entry:
            return
        entry["real_qty"] = qty_dec
        entry["real_value"] = value_dec
        entry["effective_qty"] = qty_dec
        entry["effective_value"] = value_dec
        entry["filled"] = qty_dec > DECIMAL_ZERO
        entry["resolved"] = True

    def build_progress_segments_payload() -> list[Dict[str, Any]]:
        payload = []
        merged_entries = list(balance_decision_entries.values()) + list(tail_progress_entries.values())
        merged_entries.sort(key=lambda entry: int(entry.get("index", 0)))
        for entry in merged_entries:
            is_insufficient_funds_segment = bool(entry.get("insufficient_funds"))
            effective_amount = entry["effective_value"] if order_mode == "BY_QUOTE" else entry["effective_qty"]
            theoretical_amount = entry["theoretical_value"] if order_mode == "BY_QUOTE" else entry["theoretical_qty"]
            real_amount = entry["real_value"] if order_mode == "BY_QUOTE" else entry["real_qty"]
            payload.append(
                {
                    "index": int(entry.get("index", 0)),
                    "segment_type": str(entry.get("segment_type") or "DECISION"),
                    "effective_amount": max(0.0, float(effective_amount)),
                    "theoretical_amount": max(0.0, float(theoretical_amount)),
                    "real_amount": max(0.0, float(real_amount)),
                    "base_visible": bool(entry.get("base_visible")),
                    "launched": bool(entry.get("launched")),
                    "resolved": bool(entry.get("resolved")),
                    "filled": bool(entry.get("filled")),
                    "insufficient_funds": is_insufficient_funds_segment,
                }
            )
        return payload

    def twbp_get_effective_balance_qty() -> Decimal:
        return sum(
            (entry["effective_qty"] for entry in balance_decision_entries.values()),
            DECIMAL_ZERO,
        )

    def twbp_get_effective_balance_value() -> Decimal:
        return sum(
            (entry["effective_value"] for entry in balance_decision_entries.values()),
            DECIMAL_ZERO,
        )

    def twbp_get_scheduled_miss_qty() -> Decimal:
        return sum(
            (
                entry["effective_qty"]
                for entry in balance_decision_entries.values()
                if entry.get("insufficient_funds")
            ),
            DECIMAL_ZERO,
        )

    def twbp_get_scheduled_miss_value() -> Decimal:
        return sum(
            (
                entry["effective_value"]
                for entry in balance_decision_entries.values()
                if entry.get("insufficient_funds")
            ),
            DECIMAL_ZERO,
        )

    def twbp_get_scheduled_miss_count() -> int:
        return sum(
            1
            for entry in balance_decision_entries.values()
            if entry.get("insufficient_funds")
        )

    def get_visible_launched_qty() -> Decimal:
        return sum(
            (
                entry["effective_qty"]
                for entry in list(balance_decision_entries.values()) + list(tail_progress_entries.values())
                if entry.get("launched") and not entry.get("insufficient_funds")
            ),
            DECIMAL_ZERO,
        )

    def get_visible_launched_value() -> Decimal:
        return sum(
            (
                entry["effective_value"]
                for entry in list(balance_decision_entries.values()) + list(tail_progress_entries.values())
                if entry.get("launched") and not entry.get("insufficient_funds")
            ),
            DECIMAL_ZERO,
        )

    def get_visible_balance_qty() -> Decimal:
        return sum(
            (
                entry["effective_qty"]
                for entry in balance_decision_entries.values()
                if not entry.get("insufficient_funds")
            ),
            DECIMAL_ZERO,
        )

    def get_visible_balance_value() -> Decimal:
        return sum(
            (
                entry["effective_value"]
                for entry in balance_decision_entries.values()
                if not entry.get("insufficient_funds")
            ),
            DECIMAL_ZERO,
        )

    def sync_runtime_progress() -> None:
        stats["insufficient_funds_miss_count"] = twbp_get_scheduled_miss_count()
        _sync_twbp_progress(stats, task, order_count)
        avg_price = float(stats.get("avg_price") or 0.0)
        if filled_total > DECIMAL_ZERO:
            avg_price = float(filled_notional_total / filled_total)
        if order_mode == "BY_QUOTE":
            theo_filled = float(get_visible_launched_value())
            real_filled = float(filled_notional_total)
            balance_filled = float(get_visible_balance_value())
        else:
            theo_filled = float(get_visible_launched_qty())
            real_filled = float(filled_total)
            balance_filled = float(get_visible_balance_qty())

        stats["target_amount"] = float(total_amount)
        stats["target_unit"] = target_unit(order_mode)
        stats["target_qty"] = float(total_amount if order_mode == "BY_BASE" else target_shares_total)
        stats["target_shares"] = stats["target_qty"]
        stats["target_notional"] = float(total_amount) if order_mode == "BY_QUOTE" else 0.0
        stats["progress_total"] = smart_progress_total if is_smart_split else order_count
        stats["order_count"] = smart_progress_total if is_smart_split else order_count
        stats["filled_qty"] = float(filled_total)
        stats["filled_notional"] = float(filled_notional_total)
        stats["real_filled"] = real_filled
        stats["real_filled_value"] = float(filled_notional_total)
        stats["theo_filled"] = theo_filled
        stats["theo_remain"] = float(total_amount) - theo_filled
        stats["balance_filled"] = balance_filled
        stats["balance_remain"] = float(total_amount) - balance_filled
        stats["avg_price"] = avg_price
        stats["filled_price"] = avg_price
        stats["unit"] = target_unit(order_mode)
        stats["twbp_decision_evaluated"] = int(stats.get("decision_evaluated", 0) or 0)
        stats["twbp_theoretical_total"] = smart_progress_total if is_smart_split else int(order_count)
        stats["twbp_progress_segments"] = build_progress_segments_payload()

    def build_detail_log(
        decision_no: int,
        *,
        stage_label: str,
        decision_text: str,
        chunk_dec: Decimal,
        current_price: float,
        submit_text: str,
    ) -> str:
        balance_used_qty = twbp_get_effective_balance_qty()
        balance_used_value = twbp_get_effective_balance_value()
        scheduled_miss_qty = twbp_get_scheduled_miss_qty()
        scheduled_miss_value = twbp_get_scheduled_miss_value()
        scheduled_miss_count = twbp_get_scheduled_miss_count()
        if order_mode == "BY_QUOTE":
            balance_used_amount = balance_used_value
            balance_remain_amount = max(DECIMAL_ZERO, total_amount - balance_used_value)
        else:
            balance_used_amount = balance_used_qty
            balance_remain_amount = max(DECIMAL_ZERO, total_amount - balance_used_qty)
        real_qty_text = pm_format_shares(filled_total)
        real_value_text = f"{float(filled_notional_total):.4f} U"
        return (
            log_message(
                'strategies_pm_twbp.build_detail_log_01',
                f"{decision_no}",
                f"{ctx.account_label or ctx.account_id or '--'}",
                f"{side}",
                f"{order_mode}",
                f"{stage_label}",
                f"{current_price:g}",
                f"{lower:g}",
                f"{upper:g}",
                f"{decision_no}",
                f"{smart_progress_total if is_smart_split else order_count}",
                f"{current_interval_seconds:.2f}",
                f"{randomization_ratio * 100:.2f}",
                f"{'IGNORE_REMAINING' if skip_tail_cleanup else 'FILL_REMAINING'}",
                f"{format_progress_amount(order_mode, total_amount, total_amount)}",
                f"{format_progress_amount(order_mode, launched_total, launched_total)}",
                f"{format_progress_amount(order_mode, remaining, remaining)}",
                f"{format_progress_amount(order_mode, balance_used_amount, balance_used_amount)}",
                f"{format_progress_amount(order_mode, balance_remain_amount, balance_remain_amount)}",
                f"{pm_format_shares(scheduled_miss_qty)}",
                f"{float(scheduled_miss_value):.4f}",
                f"{scheduled_miss_count}",
                f"{real_qty_text}",
                f"{real_value_text}",
                f"{decision_text}",
                f"{submit_text}",
            )
        )

    task["side"] = side
    task["orderMode"] = order_mode
    task["order_mode"] = order_mode
    task["executionMode"] = "MARKET"
    task["execution_mode"] = "MARKET"
    task["isSmartSplit"] = is_smart_split
    task["is_smart_split"] = is_smart_split
    task["insufficientFundsBehavior"] = insufficient_funds_behavior
    task["insufficient_funds_behavior"] = insufficient_funds_behavior
    task["progress"] = fi18n("ui.backend.text.pending_start")
    pm_touch(task)
    dlog(
        log_tag,
        (
            log_message(
                'strategies_pm_twbp.run_06',
                f"{ctx.account_label or ctx.account_id or '--'}",
                f"{format_progress_amount(order_mode, total_amount, total_amount)}",
                f"{'SMART' if is_smart_split else 'FIXED'}",
                f"{smart_progress_total if is_smart_split else order_count}",
                f"{provider_id}",
                f"{randomization_ratio * 100:.2f}",
                f"{lower:g}",
                f"{upper:g}",
                f"{'IGNORE_REMAINING' if skip_tail_cleanup else 'FILL_REMAINING'}",
                f"{insufficient_funds_behavior}",
            )
        ),
    )

    try:
        remaining = total_amount
        launched_total = DECIMAL_ZERO
        filled_total = DECIMAL_ZERO
        filled_notional_total = DECIMAL_ZERO
        target_shares_total = DECIMAL_ZERO
        avg_price_last: Optional[float] = None
        current_price = 0.0
        insufficient_funds_stop_reason = ""
        terminal_end_reason = ""

        async def check_unexecutable_remainder() -> bool:
            nonlocal terminal_end_reason
            if terminal_end_reason or force_fill_remaining_requested or cancel_event.is_set():
                return terminal_end_reason == "BELOW_MIN_ORDER"
            if filled_total <= DECIMAL_ZERO:
                return False
            price = await pm_get_stream_or_reference_price(
                task_id, task, ctx, scene="PM_TWBP_REMAINDER",
                context_label="PM_TWBP",
            )
            if price <= 0:
                return False
            result = build_twap_terminal_result(
                strategy_label="PM_TWBP", order_mode=order_mode,
                target_amount=total_amount, filled_qty=filled_total,
                filled_value=filled_notional_total, latest_price=price,
                cancelled_end_reason=False, side=side, is_prediction_market=True,
                prediction_min_notional=min_notional if apply_min_notional_stats else DECIMAL_ZERO,
                prediction_share_step=step_size,
                quantity_unit=fi18n('ui.backend.text.unit_shares'),
            )
            if result["status"] != "COMPLETED":
                return False
            terminal_end_reason = "BELOW_MIN_ORDER"
            dlog(log_tag, build_twap_terminal_log_message(
                result, unit="U" if order_mode == "BY_QUOTE" else log_message('strategies_pm_twbp.run_16'),
                reason_label=log_message('strategies_pm_twbp.check_unexecutable_remainder_01'),
            ))
            return True

        activation_timing = TwapActivationTiming(
            task, duration_hours, max(0.0, pm_to_float(params.get("delayHours"), 0.0))
        )
        start_result = await _wait_for_start(
            task_id,
            task,
            ctx,
            params,
            cancel_event,
            activation_price_type,
            activation_timing,
        )
        force_fill_remaining_requested = start_result == "force_fill_remaining"
        if has_price_trigger and not cancel_event.is_set() and active_subscription_price_type is not None:
            await pm_unsubscribe_task_price(task_id, ctx, price_type=active_subscription_price_type)
            active_subscription_price_type = None
            await pm_subscribe_task_price(task_id, task, ctx)
        if cancel_event.is_set():
            terminal_end_reason = "MANUAL"
        task["status"] = "SETTLING" if force_fill_remaining_requested else "RUNNING"
        pm_touch(task)

        total_seconds = activation_timing.duration_seconds
        end_time = activation_timing.end_time or datetime.now(timezone.utc) + timedelta(seconds=total_seconds)
        base_interval_seconds = (total_seconds / order_count) if (not is_smart_split and order_count > 1) else 0.0
        index = 1
        while (is_smart_split or index <= order_count) and not cancel_event.is_set() and not force_fill_remaining_requested:
            now = datetime.now(timezone.utc)
            time_left = (end_time - now).total_seconds()
            if time_left <= 0:
                break
            if take_pm_force_fill_remaining_request(task):
                force_fill_remaining_requested = True
                break
            if remaining <= DECIMAL_ZERO:
                break
            if await check_unexecutable_remainder():
                break
            current_price = await pm_get_stream_or_reference_price(
                task_id,
                task,
                ctx,
                scene="PM_TWBP_RANGE",
                context_label="PM_TWBP",
            )
            if current_price <= 0:
                task["progress"] = fi18n("ui.backend.text.waiting_market_data")
                pm_touch(task)
                result = await sleep_interruptibly(cancel_event, min(time_left, 0.4), task)
                force_fill_remaining_requested = result == "force_fill_remaining"
                continue
            if task.get("progress") == fi18n("ui.backend.text.waiting_market_data"):
                task["progress"] = ""

            if is_smart_split:
                smart_min_chunk = resolve_smart_min_chunk(
                    order_mode=order_mode,
                    min_notional=min_notional,
                    step_size=step_size,
                    current_price=current_price,
                )
                min_required = smart_min_chunk * Decimal("0.9")
                if index > 1 and min_required > DECIMAL_ZERO and remaining < min_required:
                    break
                slice_chunk = smart_min_chunk * SMART_SPLIT_DYNAMIC_BUFFER
                if slice_chunk <= DECIMAL_ZERO:
                    slice_chunk = remaining
                chunks_left = remaining / slice_chunk if slice_chunk > DECIMAL_ZERO else Decimal("1")
                if chunks_left < Decimal("1"):
                    chunks_left = Decimal("1")
                calc_interval = float(time_left) / float(chunks_left)
                if calc_interval < SMART_SPLIT_MIN_INTERVAL_SECONDS:
                    current_interval_seconds = SMART_SPLIT_MIN_INTERVAL_SECONDS
                    max_ops = max(float(time_left) / SMART_SPLIT_MIN_INTERVAL_SECONDS, 1.0)
                    raw_chunk = remaining / Decimal(str(max_ops))
                else:
                    current_interval_seconds = calc_interval
                    raw_chunk = min(slice_chunk, remaining)
                chunk = normalize_chunk_for_rules(
                    raw_chunk,
                    remaining,
                    order_mode=order_mode,
                    step_size=step_size,
                    min_chunk=smart_min_chunk,
                )
                smart_progress_total = estimate_smart_total(total_amount, launched_total + chunk, index)
            else:
                rounds_left = order_count - index + 1
                raw_chunk = remaining / Decimal(str(rounds_left))
                chunk = (
                    pm_round_shares(raw_chunk, step_size)
                    if apply_share_step_size
                    else raw_chunk
                )
                if index == order_count or chunk <= 0:
                    chunk = (
                        pm_round_shares(remaining, step_size)
                        if apply_share_step_size
                        else remaining
                    )
                current_interval_seconds = base_interval_seconds
            if chunk <= 0:
                break
            launched_total += chunk
            remaining = max(DECIMAL_ZERO, remaining - chunk)
            stats["theo_filled"] = float(launched_total)
            stats["theo_remain"] = float(remaining)

            if not _price_in_range(current_price, lower, upper):
                stats["skipped"] = int(stats.get("skipped", 0) or 0) + 1
                stats["decision_evaluated"] = index
                decision_qty = chunk if order_mode == "BY_BASE" else (chunk / Decimal(str(current_price)) if current_price > 0 else DECIMAL_ZERO)
                decision_value = chunk if order_mode == "BY_QUOTE" else (chunk * Decimal(str(current_price)) if current_price > 0 else DECIMAL_ZERO)
                register_balance_decision(index, decision_qty, decision_value, False)
                dlog(
                    log_tag,
                    build_detail_log(
                        index,
                        stage_label=log_message('strategies_pm_twbp.run_14'),
                        decision_text=log_message('strategies_pm_twbp.run_13'),
                        chunk_dec=chunk,
                        current_price=current_price,
                        submit_text=log_message('strategies_pm_twbp.run_12'),
                    ),
                )
                sync_runtime_progress()
                pm_touch(task)
                index += 1
                has_next_round = (
                    remaining > DECIMAL_ZERO
                    and (
                        (is_smart_split and (end_time - datetime.now(timezone.utc)).total_seconds() > 0)
                        or ((not is_smart_split) and index <= order_count)
                    )
                )
                if has_next_round and current_interval_seconds > 0:
                    interval_seconds = current_interval_seconds
                    if randomization_ratio > 0:
                        jitter = random.uniform(-randomization_ratio, randomization_ratio)
                        interval_seconds = max(0.0, current_interval_seconds * (1.0 + jitter))
                    interval_seconds = min(
                        interval_seconds,
                        max(0.0, (end_time - datetime.now(timezone.utc)).total_seconds()),
                    )
                    sleep_result = await sleep_interruptibly(cancel_event, interval_seconds, task)
                    if sleep_result == "force_fill_remaining":
                        force_fill_remaining_requested = True
                        break
                continue

            stats["placed"] = int(stats.get("placed", 0) or 0) + 1
            stats["decision_evaluated"] = index
            decision_qty = chunk if order_mode == "BY_BASE" else (chunk / Decimal(str(current_price)) if current_price > 0 else DECIMAL_ZERO)
            decision_value = chunk if order_mode == "BY_QUOTE" else (chunk * Decimal(str(current_price)) if current_price > 0 else DECIMAL_ZERO)
            register_balance_decision(index, decision_qty, decision_value, True)
            dlog(
                log_tag,
                build_detail_log(
                    index,
                    stage_label=log_message('strategies_pm_twbp.run_11'),
                    decision_text=log_message('strategies_pm_twbp.run_10'),
                    chunk_dec=chunk,
                    current_price=current_price,
                    submit_text=log_message('strategies_pm_twbp.run_07'),
                ),
            )
            sync_runtime_progress()
            pm_touch(task)
            try:
                result = await pm_execute_market_order(
                    task_id,
                    task,
                    ctx,
                    side=side,
                    shares=chunk,
                    order_mode=order_mode,
                    log_tag=log_tag,
                    progress_prefix="MARKET_EXECUTION",
                    min_notional=min_notional if side == "BUY" else None,
                )
            except Exception as exc:
                if isinstance(exc, FillEvidenceError):
                    raise
                is_insufficient_funds = is_insufficient_funds_error(exc, context="pm", normalize=normalize_prediction_market_submit_error)
                if is_insufficient_funds and not continue_on_insufficient_funds:
                    remaining += chunk
                    launched_total = max(DECIMAL_ZERO, launched_total - chunk)
                    stats["theo_filled"] = float(launched_total)
                    stats["theo_remain"] = float(remaining)
                if is_insufficient_funds:
                    mark_balance_decision_scheduled_miss(index)
                else:
                    resolve_balance_decision(index, DECIMAL_ZERO, DECIMAL_ZERO)
                sync_runtime_progress()
                pm_touch(task)
                if is_insufficient_funds:
                    insufficient_funds_stop_reason = format_insufficient_funds_error(exc)
                    if continue_on_insufficient_funds:
                        dlog(
                            log_tag,
                            log_message('strategies_pm_twbp.run_05', f"{insufficient_funds_stop_reason}"),
                        )
                    else:
                        terminal_end_reason = "INSUFFICIENT_FUNDS_STOP"
                        dlog(log_tag, log_message('strategies_pm_twbp.run_04', f"{insufficient_funds_stop_reason}"))
                        break
                    index += 1
                    has_next_round = (
                        remaining > DECIMAL_ZERO
                        and (
                            (is_smart_split and (end_time - datetime.now(timezone.utc)).total_seconds() > 0)
                            or ((not is_smart_split) and index <= order_count)
                        )
                    )
                    if has_next_round and current_interval_seconds > 0:
                        interval_seconds = current_interval_seconds
                        if randomization_ratio > 0:
                            jitter = random.uniform(-randomization_ratio, randomization_ratio)
                            interval_seconds = max(0.0, current_interval_seconds * (1.0 + jitter))
                        interval_seconds = min(
                            interval_seconds,
                            max(0.0, (end_time - datetime.now(timezone.utc)).total_seconds()),
                        )
                        sleep_result = await sleep_interruptibly(cancel_event, interval_seconds, task)
                        if sleep_result == "force_fill_remaining":
                            force_fill_remaining_requested = True
                            break
                    continue
                raise
            filled = pm_to_decimal(result["filled_qty"], "0")
            result_target_qty = pm_to_decimal(result["target_qty"], "0")
            target_shares_total += result_target_qty
            filled_notional = estimate_filled_notional(filled, result["avg_price"])
            if order_mode == "BY_BASE" and filled < chunk:
                refund = chunk - filled
                remaining += refund
                launched_total = max(DECIMAL_ZERO, launched_total - refund)
            elif order_mode == "BY_QUOTE" and filled_notional < chunk:
                refund = chunk - filled_notional
                remaining += refund
                launched_total = max(DECIMAL_ZERO, launched_total - refund)
            filled_total += filled
            filled_notional_total += filled_notional
            resolve_balance_decision(index, filled, filled_notional)
            avg_price_last = float(result["avg_price"])
            stats["finished"] = int(stats.get("finished", 0) or 0) + 1
            stats["success"] = int(stats.get("success", 0) or 0) + (1 if filled > 0 else 0)
            _update_execution_stats(
                stats,
                order_mode=order_mode,
                total_amount=total_amount,
                launched_total=launched_total,
                remaining=remaining,
                filled_total=filled_total,
                filled_notional_total=filled_notional_total,
                target_shares_total=target_shares_total,
                avg_price=avg_price_last,
            )
            sync_runtime_progress()
            pm_touch(task)
            index += 1

            if await check_unexecutable_remainder():
                break
            has_next_round = (
                remaining > DECIMAL_ZERO
                and (
                    (is_smart_split and (end_time - datetime.now(timezone.utc)).total_seconds() > 0)
                    or ((not is_smart_split) and index <= order_count)
                )
            )
            if has_next_round and current_interval_seconds > 0:
                interval_seconds = current_interval_seconds
                if randomization_ratio > 0:
                    jitter = random.uniform(-randomization_ratio, randomization_ratio)
                    interval_seconds = max(0.0, current_interval_seconds * (1.0 + jitter))
                interval_seconds = min(
                    interval_seconds,
                    max(0.0, (end_time - datetime.now(timezone.utc)).total_seconds()),
                )
                sleep_result = await sleep_interruptibly(cancel_event, interval_seconds, task)
                if sleep_result == "force_fill_remaining":
                    force_fill_remaining_requested = True
                    break

        if cancel_event.is_set() and not terminal_end_reason:
            terminal_end_reason = "MANUAL"
        if insufficient_funds_stop_reason and not continue_on_insufficient_funds and not terminal_end_reason:
            terminal_end_reason = "INSUFFICIENT_FUNDS_STOP"

        if not cancel_event.is_set() and not force_fill_remaining_requested and not terminal_end_reason:
            wait_seconds = (end_time - datetime.now(timezone.utc)).total_seconds()
            if wait_seconds > 0:
                task["progress"] = ""
                stats["progress_phase"] = "WAITING_TAIL_WINDOW"
                pm_touch(task)
                sleep_result = await sleep_interruptibly(cancel_event, wait_seconds, task)
                if sleep_result == "force_fill_remaining":
                    force_fill_remaining_requested = True

        task["status"] = "SETTLING"
        task["progress"] = fi18n("ui.backend.text.settling")
        stats["progress_phase"] = "SETTLING"
        sync_runtime_progress()
        pm_touch(task)

        if cancel_event.is_set() and not terminal_end_reason:
            terminal_end_reason = "MANUAL"
        skip_tail_for_cancelled_reason = should_skip_tail_for_end_reason(
            terminal_end_reason,
            force_fill_remaining_requested,
        )
        effective_skip_tail_cleanup = (skip_tail_cleanup and not force_fill_remaining_requested) or skip_tail_for_cancelled_reason or terminal_end_reason == "BELOW_MIN_ORDER"
        if skip_tail_for_cancelled_reason:
            dlog(log_tag, log_message('strategies_pm_twbp.run_03'))
        actual_progress_value = filled_total if order_mode == "BY_BASE" else filled_notional_total
        tail_remaining = max(DECIMAL_ZERO, total_amount - actual_progress_value)
        if not effective_skip_tail_cleanup and tail_remaining > DECIMAL_ZERO:
            current_price = await pm_get_stream_or_reference_price(
                task_id,
                task,
                ctx,
                scene="PM_TWBP_TAIL",
                context_label="PM_TWBP",
            )
            if is_smart_split and not force_fill_remaining_requested:
                tail_min_chunk = resolve_smart_min_chunk(
                    order_mode=order_mode,
                    min_notional=min_notional,
                    step_size=step_size,
                    current_price=current_price,
                )
                if tail_min_chunk > DECIMAL_ZERO and tail_remaining < tail_min_chunk * Decimal("0.9"):
                    dlog(
                        log_tag,
                        (
                            log_message(
                                'strategies_pm_twbp.run_02',
                                f"{format_progress_amount(order_mode, tail_remaining, tail_remaining)}",
                                f"{format_progress_amount(order_mode, tail_min_chunk, tail_min_chunk)}",
                            )
                        ),
                    )
                    tail_remaining = DECIMAL_ZERO
            if _price_in_range(current_price, lower, upper):
                tail_chunk = (
                    pm_round_shares(tail_remaining, step_size)
                    if apply_share_step_size
                    else tail_remaining
                )
                if tail_chunk > DECIMAL_ZERO:
                    tail_index = len(balance_decision_entries) + len(tail_progress_entries) + 1
                    stats["placed"] = tail_index
                    stats["decision_evaluated"] = max(int(stats.get("decision_evaluated", 0) or 0), tail_index)
                    launched_total += tail_chunk
                    remaining = max(DECIMAL_ZERO, total_amount - launched_total)
                    stats["theo_filled"] = float(launched_total)
                    stats["theo_remain"] = float(remaining)
                    register_tail_progress_segment(
                        tail_index,
                        tail_chunk if order_mode == "BY_BASE" else DECIMAL_ZERO,
                        tail_chunk if order_mode == "BY_QUOTE" else DECIMAL_ZERO,
                    )
                    dlog(
                        log_tag,
                        build_detail_log(
                            tail_index,
                            stage_label=log_message('strategies_pm_twbp.run_09'),
                            decision_text=log_message('strategies_pm_twbp.run_08'),
                            chunk_dec=tail_chunk,
                            current_price=current_price,
                            submit_text=log_message('strategies_pm_twbp.run_07'),
                        ),
                    )
                    sync_runtime_progress()
                    pm_touch(task)
                    tail_order_succeeded = False
                    try:
                        result = await pm_execute_market_order(
                            task_id,
                            task,
                            ctx,
                            side=side,
                            shares=tail_chunk,
                            order_mode=order_mode,
                            log_tag=log_tag,
                            progress_prefix="MARKET_EXECUTION",
                            min_notional=min_notional if side == "BUY" else None,
                        )
                    except Exception as exc:
                        if isinstance(exc, FillEvidenceError):
                            raise
                        is_insufficient_funds = is_insufficient_funds_error(exc, context="pm", normalize=normalize_prediction_market_submit_error)
                        if is_insufficient_funds:
                            remaining += tail_chunk
                            launched_total = max(DECIMAL_ZERO, launched_total - tail_chunk)
                            stats["theo_filled"] = float(launched_total)
                            stats["theo_remain"] = float(remaining)
                            insufficient_funds_stop_reason = format_insufficient_funds_error(exc)
                        resolve_tail_progress_segment(tail_index, DECIMAL_ZERO, DECIMAL_ZERO)
                        sync_runtime_progress()
                        pm_touch(task)
                        if is_insufficient_funds and not continue_on_insufficient_funds:
                            terminal_end_reason = terminal_end_reason or "INSUFFICIENT_FUNDS_STOP"
                        if is_insufficient_funds:
                            dlog(
                                log_tag,
                                log_message('strategies_pm_twbp.run_01', f"{insufficient_funds_stop_reason}"),
                            )
                        else:
                            raise
                    else:
                        tail_order_succeeded = True
                    if tail_order_succeeded:
                        filled = pm_to_decimal(result["filled_qty"], "0")
                        result_target_qty = pm_to_decimal(result["target_qty"], "0")
                        target_shares_total += result_target_qty
                        filled_notional = estimate_filled_notional(
                            filled,
                            result["avg_price"],
                        )
                        if order_mode == "BY_BASE" and filled < tail_chunk:
                            refund = tail_chunk - filled
                            remaining += refund
                            launched_total = max(DECIMAL_ZERO, launched_total - refund)
                        elif order_mode == "BY_QUOTE" and filled_notional < tail_chunk:
                            refund = tail_chunk - filled_notional
                            remaining += refund
                            launched_total = max(DECIMAL_ZERO, launched_total - refund)
                        launched_total = min(launched_total, total_amount)
                        remaining = max(DECIMAL_ZERO, total_amount - launched_total)
                        filled_total += filled
                        filled_notional_total += filled_notional
                        resolve_tail_progress_segment(tail_index, filled, filled_notional)
                        avg_price_last = float(result["avg_price"])
                        stats["finished"] = tail_index
                        stats["success"] = int(stats.get("success", 0) or 0) + (1 if filled > 0 else 0)
                        _update_execution_stats(
                            stats,
                            order_mode=order_mode,
                            total_amount=total_amount,
                            launched_total=launched_total,
                            remaining=remaining,
                            filled_total=filled_total,
                            filled_notional_total=filled_notional_total,
                            target_shares_total=target_shares_total,
                            avg_price=avg_price_last,
                        )
                        sync_runtime_progress()
                        pm_touch(task)
            else:
                stats["skipped"] = int(stats.get("skipped", 0) or 0) + 1
                stats["decision_evaluated"] = max(int(stats.get("decision_evaluated", 0) or 0), order_count)
                sync_runtime_progress()
                pm_touch(task)

        latest_price_for_terminal = await pm_get_stream_or_reference_price(
            task_id,
            task,
            ctx,
            scene="PM_TWBP_TERMINAL",
            context_label="PM_TWBP",
        )
        terminal_result = build_twap_terminal_result(
            strategy_label="PM-TWBP",
            order_mode=order_mode,
            target_amount=total_amount,
            filled_qty=filled_total,
            filled_value=filled_notional_total,
            latest_price=latest_price_for_terminal,
            cancelled_end_reason=is_cancelled_end_reason(terminal_end_reason),
            side=side,
            is_prediction_market=True,
            prediction_min_notional=min_notional if apply_min_notional_stats else DECIMAL_ZERO,
            prediction_share_step=step_size,
            quantity_unit=fi18n('ui.backend.text.unit_shares'),
        )
        dlog(
            log_tag,
            build_twap_terminal_log_message(
                terminal_result,
                unit="U" if order_mode == "BY_QUOTE" else log_message('strategies_pm_twbp.run_16'),
                reason_label=terminal_end_reason or log_message('strategies_pm_twbp.run_15'),
            ),
        )
        apply_twap_terminal_result(
            task,
            terminal_result,
            error_banner=insufficient_funds_stop_reason,
            sync_progress=sync_runtime_progress,
        )
        pm_touch(task)
    except FillEvidenceError as exc:
        sync_runtime_progress()
        fail_pm_fill_task(task, exc, known_quantity=filled_total + Decimal(str(exc.quantity)))
        pm_mark_task_failed(task, exc, log_tag=log_tag)
    except Exception as exc:
        if float(task.get("realtime_stats", {}).get("filled_qty") or 0) > 0:
            task["status"] = "PARTIAL"
            task["error"] = normalize_prediction_market_submit_error(exc)
            pm_mark_hl_rate_limit_risk(task, exc)
            sync_runtime_progress()
            pm_touch(task)
        else:
            pm_mark_task_failed(task, exc, progress=fi18n("ui.backend.text.execution_failed"), log_tag=log_tag)
    finally:
        await pm_unsubscribe_task_price(task_id, ctx, price_type=active_subscription_price_type)
