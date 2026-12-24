"""Prediction-market Wick execution."""

from __future__ import annotations
from main_app.log_text import log_message
from exchanges.order_errors import is_post_only_rejection

import asyncio
from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from typing import Any, Dict, Optional

from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n
from methods.method_cancel_confirmation import confirm_order_cancel
from exchanges.order_recovery import retry_read
from strategies.pm_fill_accounting import PMOrderFillLedger, confirm_pm_fill_price
from exchanges.fill_confirmation import FillEvidenceError, explicit_zero_fill, unknown_order
from exchanges.order_outcome import submit_order_once
from methods.method_child_rollup import upsert_child_step
from methods.method_prediction_market_target import (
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
from strategies.builtin_activation_control import consume_skip_builtin_activation
from strategies.pm_shared import (
    pm_prepare_market_rules as prepare_market_rules,
    PM_MARKET_TYPE,
    PM_TASK_COMPLETION_RATIO,
    pm_apply_activation_price_type,
    pm_apply_preview_target_rules,
    pm_extract_order_detail_avg_price,
    pm_format_cents,
    pm_get_activation_price_type,
    pm_get_stream_or_reference_price,
    pm_mark_hl_rate_limit_risk,
    pm_mark_task_failed,
    pm_prepare_context,
    pm_subscribe_task_price,
    pm_to_decimal,
    pm_to_float,
    pm_touch,
    pm_unsubscribe_task_price,
)


DECIMAL_ZERO = Decimal("0")
PM_WICK_POLL_SECONDS = 0.4
PM_WICK_QUICK_RETRY_SECONDS = 0.15
PM_WICK_LIMIT_VALIDITY_TYPE = "GTC"
PM_WICK_PHASE1_POST_ONLY = True
PM_WICK_PHASE2_POST_ONLY = False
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




def _to_bool(value: Any) -> bool:
    return value is True or str(value).strip().lower() == "true"


def _positive_float(value: Any, default: float = 0.0) -> float:
    try:
        parsed = float(value)
    except Exception:
        return default
    return parsed if parsed > 0 else default


def _normalize_scenario(value: Any) -> str:
    return "PUMP" if str(value or "").strip().upper() == "PUMP" else "DIP"


def _normalize_offset_mode(value: Any) -> str:
    return "DIST" if str(value or "").strip().upper() == "DIST" else "PCT"


def _round_pm_price_to_tick(price: Decimal, tick_size: Decimal, *, side: str) -> Decimal:
    if tick_size <= DECIMAL_ZERO:
        tick_size = Decimal("0.01")
    rounding = ROUND_FLOOR if side == "BUY" else ROUND_CEILING
    return (price / tick_size).to_integral_value(rounding=rounding) * tick_size


def _clamp_pm_price(price: Decimal, tick_size: Decimal) -> Decimal:
    tick = tick_size if tick_size > DECIMAL_ZERO else Decimal("0.01")
    max_price = Decimal("1") - tick
    if price < tick:
        return tick
    if price > max_price:
        return max_price
    return price


def _snapshot_value(snapshot: Any, key: str, default: Any = None) -> Any:
    if isinstance(snapshot, dict):
        return snapshot.get(key, default)
    return getattr(snapshot, key, default)


def _snapshot_to_stats(snapshot: Any) -> Dict[str, Any]:
    return {
        "best_bid": _snapshot_value(snapshot, "best_bid"),
        "best_ask": _snapshot_value(snapshot, "best_ask"),
        "midpoint": _snapshot_value(snapshot, "midpoint"),
        "last_trade_price": _snapshot_value(snapshot, "last_trade_price"),
        "tick_size": _snapshot_value(snapshot, "tick_size"),
        "min_order_size": _snapshot_value(snapshot, "min_order_size"),
    }


def _select_reference_from_snapshot(snapshot: Any, fallback: float = 0.0) -> float:
    for key in ("last_trade_price", "midpoint", "best_bid", "best_ask"):
        numeric = pm_to_float(_snapshot_value(snapshot, key), 0.0)
        if numeric > 0:
            return numeric
    return fallback


async def _fetch_market_snapshot(ctx) -> Any:
    return await asyncio.to_thread(ctx.provider.fetch_market_snapshot, ctx.token_id, ctx.account_id)


def _build_limit_preview_request(
    ctx,
    *,
    side: str,
    amount: Any,
    order_mode: str,
    limit_price: float,
    post_only: bool,
) -> PredictionMarketOrderPreviewRequest:
    return PredictionMarketOrderPreviewRequest(
        provider_id=ctx.provider.provider_id,
        account_id=ctx.account_id,
        instrument=PredictionMarketInstrumentInput(
            raw_identifier=ctx.token_id,
            token_id=ctx.token_id,
            outcome=ctx.outcome_side or None,
        ),
        side="SELL" if str(side or "").strip().upper() == "SELL" else "BUY",
        execution_mode="LIMIT",
        validity_type=PM_WICK_LIMIT_VALIDITY_TYPE,
        post_only=post_only,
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
    post_only: bool,
    log_tag: str,
):
    request = _build_limit_preview_request(
        ctx,
        side=side,
        amount=amount,
        order_mode=order_mode,
        limit_price=limit_price,
        post_only=post_only,
    )
    preview = await asyncio.to_thread(ctx.provider.preview_order, request)
    preview, target_qty, _target_notional, _target_rule_plan = await pm_apply_preview_target_rules(
        ctx,
        preview,
        side=side,
        amount=amount,
        order_mode=order_mode,
        log_tag=log_tag,
        fetch_position_for_sell=side == "SELL",
    )

    task["warnings"] = list(getattr(preview, "warnings", []) or [])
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
        pass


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


def _parse_step(params: Dict[str, Any], prefix: str) -> Dict[str, Any]:
    return {
        "enable": _to_bool(params.get(f"{prefix}_enable")),
        "amount": _positive_float(params.get(f"{prefix}_amount"), 0.0),
        "rb_enable": _to_bool(params.get(f"{prefix}_rb_enable")),
        "rb_ratio": _positive_float(params.get(f"{prefix}_rb_ratio"), 0.0) / 100.0,
        "rb_amount": _positive_float(params.get(f"{prefix}_rb_amount"), 0.0),
    }


def _step_label(scenario: str, phase_idx: int) -> str:
    if scenario == "DIP":
        return (
            fi18n("ui.backend.text.wick_step_spot_buy")
            if phase_idx == 1
            else fi18n("ui.backend.text.wick_step_rebound_spot_sell")
        )
    return (
        fi18n("ui.backend.text.wick_step_spot_sell")
        if phase_idx == 1
        else fi18n("ui.backend.text.wick_step_rebound_spot_buy_back")
    )


def _classify_fill(filled_qty: Decimal, target_qty: Decimal) -> str:
    if filled_qty <= DECIMAL_ZERO:
        return "NONE"
    if target_qty > DECIMAL_ZERO and filled_qty / target_qty >= PM_TASK_COMPLETION_RATIO:
        return "FULL"
    return "PARTIAL"


async def _wait_for_trigger(
    task_id: str,
    task: Dict[str, Any],
    ctx,
    params: Dict[str, Any],
    cancel_event: asyncio.Event,
    activation_price_type: str,
) -> bool:
    trigger_price = max(0.0, pm_to_float(params.get("triggerPrice") or params.get("trigger_price"), 0.0))
    trigger_condition = "<=" if str(params.get("triggerCondition") or "").strip() == "<=" else ">="
    if trigger_price <= 0:
        task["status"] = "RUNNING"
        pm_touch(task)
        return True

    task["status"] = "WAITING"
    task.setdefault("realtime_stats", {})["activation_price_type"] = activation_price_type
    task.setdefault("realtime_stats", {})["trigger_price_type"] = activation_price_type
    dlog(
        f"PM-WICK-{task_id[-6:]}",
        log_message(
            'strategies_pm_wick.wait_for_trigger_02',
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
        stats = task.setdefault("realtime_stats", {})
        price = await pm_get_stream_or_reference_price(
            task_id,
            task,
            ctx,
            scene="PM_WICK_TRIGGER",
            context_label="PM_WICK",
            price_type=activation_price_type,
        )
        stats["current"] = price
        stats["current_price"] = price
        stats["activation_price_type"] = activation_price_type
        stats["trigger_price_type"] = activation_price_type
        task["fs"] = await prediction_market_feed.resolve_task_actual_source(task_id)
        if price <= 0:
            task["progress"] = fi18n("ui.backend.text.waiting_market_data")
        elif task.get("progress") == fi18n("ui.backend.text.waiting_market_data"):
            task["progress"] = ""
        pm_touch(task)
        if price > 0 and (price >= trigger_price if trigger_condition == ">=" else price <= trigger_price):
            dlog(
                f"PM-WICK-{task_id[-6:]}",
                log_message(
                    'strategies_pm_wick.wait_for_trigger_01',
                    f"{pm_format_cents(price)}",
                    f"{pm_format_cents(trigger_price)}",
                    f"{activation_price_type}",
                ),
            )
            task["status"] = "RUNNING"
            pm_touch(task)
            return True
        try:
            await asyncio.wait_for(cancel_event.wait(), timeout=PM_WICK_POLL_SECONDS)
        except asyncio.TimeoutError:
            pass
    return False


async def run(task_id: str, tasks_db: Dict[str, Any], cancel_event: asyncio.Event, **kwargs):
    task = tasks_db.get(task_id)
    if not isinstance(task, dict):
        return

    params = dict(kwargs or {})
    log_tag = f"PM-WICK-{task_id[-6:]}"
    has_price_trigger = max(0.0, pm_to_float(params.get("triggerPrice") or params.get("trigger_price"), 0.0)) > 0
    activation_price_type = pm_get_activation_price_type(params)
    if has_price_trigger:
        activation_price_type = pm_apply_activation_price_type(task, params, activation_price_type)
    active_subscription_price_type = activation_price_type if has_price_trigger else None
    try:
        ctx = pm_prepare_context(task_id, task, params, context_label="PM_WICK")
        await pm_subscribe_task_price(task_id, task, ctx, price_type=active_subscription_price_type)
    except Exception as exc:
        pm_mark_task_failed(task, exc, progress=fi18n("ui.backend.text.startup_validation_failed"), log_tag=log_tag)
        return

    scenario = _normalize_scenario(params.get("scenario"))
    offset_mode = _normalize_offset_mode(params.get("offsetMode"))
    try:
        offset_rate = float(params.get("offsetPct", 1.0)) / 100.0
    except Exception:
        offset_rate = 0.0
    try:
        offset_distance = float(params.get("offsetDistance", 0.0) or 0.0)
    except Exception:
        offset_distance = 0.0
    swim_interval = max(1.0, _positive_float(params.get("frequency"), 3.0))
    order_mode = normalize_prediction_market_order_mode(params.get("orderMode") or params.get("order_mode"))
    price_req_condition = "<=" if str(params.get("priceReqCondition") or "").strip() == "<=" else ">="
    price_req_basis = str(params.get("priceReqBasis") or "ORDER_PRICE").strip().upper()
    price_req_basis = "CHECK_PRICE" if price_req_basis == "CHECK_PRICE" else "ORDER_PRICE"
    price_req_value = None
    if str(params.get("priceReqValue") or "").strip():
        price_req_value = pm_to_float(params.get("priceReqValue"), 0.0)

    if offset_mode == "PCT" and offset_rate <= 0:
        pm_mark_task_failed(task, fi18n("ui.backend.text.wick_offset_pct_must_be_positive"), log_tag=log_tag)
        await pm_unsubscribe_task_price(task_id, ctx, price_type=active_subscription_price_type)
        return
    if offset_mode == "DIST" and offset_distance <= 0:
        pm_mark_task_failed(task, fi18n("ui.backend.text.wick_offset_distance_must_be_positive"), log_tag=log_tag)
        await pm_unsubscribe_task_price(task_id, ctx, price_type=active_subscription_price_type)
        return

    path_key = "S2" if scenario == "DIP" else "S1"
    path_config = {"S1": _parse_step(params, "s1"), "S2": _parse_step(params, "s2")}
    disabled_key = "S1" if scenario == "DIP" else "S2"
    path_config[disabled_key]["enable"] = False
    path_config[disabled_key]["rb_enable"] = False
    cfg = path_config[path_key]
    invalid_steps = []
    if cfg["enable"] and cfg["amount"] <= 0:
        invalid_steps.append(f"{path_key}-Phase1")
    if cfg["enable"] and cfg["rb_enable"] and cfg["rb_amount"] <= 0:
        invalid_steps.append(f"{path_key}-Phase2")
    if not cfg["enable"]:
        invalid_steps.append(path_key)
    if invalid_steps:
        pm_mark_task_failed(
            task,
            fi18n("ui.backend.text.wick_enabled_steps_missing_amount", {"p0": ", ".join(invalid_steps)}),
            progress=fi18n("ui.backend.text.invalid_parameters"),
            log_tag=log_tag,
        )
        await pm_unsubscribe_task_price(task_id, ctx, price_type=active_subscription_price_type)
        return

    state = {
        "phase": 1,
        "oid": None,
        "order_fill": PMOrderFillLedger(),
        "p1_target_qty": DECIMAL_ZERO,
        "rb_target_qty": DECIMAL_ZERO,
        "p1_order_price": 0.0,
        "rb_order_price": 0.0,
        "order_price_by_id": {},
        "filled_qty": DECIMAL_ZERO,
        "filled_value": DECIMAL_ZERO,
        "avg_price": 0.0,
        "rb_filled_qty": DECIMAL_ZERO,
        "rb_filled_value": DECIMAL_ZERO,
        "rb_avg_price": 0.0,
        "last_price": 0.0,
    }
    stats = task.setdefault("realtime_stats", {})
    stats.update(
        {
            "current_price": 0.0,
            "filled_qty": 0.0,
            "filled_price": 0.0,
            "s1_filled_qty": 0.0,
            "s1_filled_price": 0.0,
            "s2_filled_qty": 0.0,
            "s2_filled_price": 0.0,
            "s1_rb_filled_qty": 0.0,
            "s1_rb_filled_price": 0.0,
            "s2_rb_filled_qty": 0.0,
            "s2_rb_filled_price": 0.0,
            "s1_phase": 1,
            "s2_phase": 1,
            "s1_progress_steps": [],
            "s2_progress_steps": [],
            "child_step_records": {},
            "order_mode": order_mode,
            "market_type": PM_MARKET_TYPE,
        }
    )
    task["marketType"] = PM_MARKET_TYPE
    task["market_type"] = PM_MARKET_TYPE
    task["orderMode"] = order_mode
    task["order_mode"] = order_mode
    task["executionMode"] = "LIMIT"
    task["execution_mode"] = "LIMIT"
    task["validityType"] = PM_WICK_LIMIT_VALIDITY_TYPE
    task["validity_type"] = PM_WICK_LIMIT_VALIDITY_TYPE
    pm_touch(task)

    def remember_order_price(order_id: str, price: float) -> float:
        order_key = str(order_id or "").strip()
        if not order_key:
            return 0.0
        try:
            price_value = float(price or 0.0)
        except Exception:
            return 0.0
        if price_value <= 0:
            return 0.0
        order_prices = state.setdefault("order_price_by_id", {})
        if isinstance(order_prices, dict):
            order_prices[order_key] = price_value
        return price_value

    def get_order_price(order_id: str) -> float:
        order_key = str(order_id or "").strip()
        order_prices = state.get("order_price_by_id")
        if not order_key or not isinstance(order_prices, dict):
            return 0.0
        try:
            price_value = float(order_prices.get(order_key) or 0.0)
        except Exception:
            return 0.0
        return price_value if price_value > 0 else 0.0

    def record_child_step(
        phase_idx: int,
        actual_qty: Decimal,
        target_qty: Decimal,
        avg_price: float,
        order_price: float = 0.0,
    ):
        record_key = f"{path_key}_P{phase_idx}"
        upsert_child_step(
            stats["child_step_records"],
            record_key,
            label=_step_label(scenario, phase_idx),
            actual_qty=float(actual_qty),
            target_qty=float(target_qty),
            unit=fi18n("ui.app.text.prediction_markets_shares_unit"),
            state=_classify_fill(actual_qty, target_qty),
        )
        record = stats["child_step_records"].get(record_key)
        if isinstance(record, dict):
            record["avg_price"] = float(avg_price or 0.0)
            record["order_price"] = float(order_price or 0.0)
            record["path"] = "ENTRY" if scenario == "DIP" else "EXIT"
            record["phase_idx"] = int(phase_idx)
            record["operation"] = (
                "OPEN"
                if (scenario == "DIP" and phase_idx == 1) or (scenario == "PUMP" and phase_idx == 2)
                else "CLOSE"
            )

    def update_progress_steps():
        steps = []
        steps.append(
            {
                "key": f"{path_key}_P1",
                "path": "ENTRY" if scenario == "DIP" else "EXIT",
                "phase_idx": 1,
                "operation": "OPEN" if scenario == "DIP" else "CLOSE",
                "state": _classify_fill(state["filled_qty"], state["p1_target_qty"]),
                "actual_qty": float(state["filled_qty"]),
                "target_qty": float(state["p1_target_qty"]),
                "avg_price": float(state["avg_price"] or 0.0),
                "order_price": float(state["p1_order_price"] or 0.0)
                if state["filled_qty"] > DECIMAL_ZERO
                else 0.0,
            }
        )
        if cfg["rb_enable"]:
            steps.append(
                {
                    "key": f"{path_key}_P2",
                    "path": "ENTRY" if scenario == "DIP" else "EXIT",
                    "phase_idx": 2,
                    "operation": "CLOSE" if scenario == "DIP" else "OPEN",
                    "state": _classify_fill(state["rb_filled_qty"], state["rb_target_qty"]),
                    "actual_qty": float(state["rb_filled_qty"]),
                    "target_qty": float(state["rb_target_qty"]),
                    "avg_price": float(state["rb_avg_price"] or 0.0),
                    "order_price": float(state["rb_order_price"] or 0.0)
                    if state["rb_filled_qty"] > DECIMAL_ZERO
                    else 0.0,
                }
            )
        stats[f"{path_key.lower()}_progress_steps"] = steps
        stats[f"{path_key.lower()}_phase"] = state["phase"]
        stats[f"{path_key.lower()}_filled_qty"] = float(state["filled_qty"])
        stats[f"{path_key.lower()}_filled_price"] = float(state["avg_price"] or 0.0)
        stats[f"{path_key.lower()}_rb_filled_qty"] = float(state["rb_filled_qty"])
        stats[f"{path_key.lower()}_rb_filled_price"] = float(state["rb_avg_price"] or 0.0)
        stats["filled_qty"] = float(state["filled_qty"] + state["rb_filled_qty"])
        stats["filled_price"] = state["avg_price"] or state["rb_avg_price"] or 0.0
        pm_touch(task)

    async def apply_order_detail(detail):
        matched = extract_prediction_market_order_matched_qty(detail)
        quantity_delta, value_delta = state["order_fill"].record(
            matched, _extract_order_avg_price(detail),
            price_coverage=detail.get("filled_size_from_trades"),
        )
        qty_key, value_key, price_key = (
            ("filled_qty", "filled_value", "avg_price") if state["phase"] == 1
            else ("rb_filled_qty", "rb_filled_value", "rb_avg_price")
        )
        state[qty_key] += quantity_delta
        state[value_key] += value_delta
        state[price_key] = float(state[value_key] / state[qty_key]) if state[qty_key] > 0 and state["order_fill"].price_ready else 0.0
        update_progress_steps()

    async def reconcile_order(*, finalize: bool = False) -> str:
        if not state["oid"]:
            return ""
        terminal_statuses = PM_ORDER_DONE_STATUSES | PM_ORDER_CANCELLED_STATUSES | PM_ORDER_FAILED_STATUSES
        async def read_detail():
            return await _fetch_order_detail(task, ctx, state["oid"], log_tag)

        detail = await retry_read(
            read_detail, lambda row: _extract_order_status(row) not in {"", "UNKNOWN"},
            stop=cancel_event, seconds=2 if finalize else None, task_id=log_tag, order_id=state["oid"],
        ) or {}
        status = _extract_order_status(detail) if detail else ""
        if (finalize or not status) and status not in terminal_statuses:
            confirmed = await confirm_order_cancel(
                lambda: _fetch_order_detail(task, ctx, state["oid"], log_tag),
                lambda: _cancel_provider_order(task, ctx, state["oid"], log_tag),
                lambda row: _extract_order_status(row) in terminal_statuses,
            )
            if confirmed is not None:
                detail = confirmed
                status = _extract_order_status(detail)
            else:
                detail = await retry_read(
                    read_detail, lambda row: _extract_order_status(row) in terminal_statuses,
                    stop=cancel_event, task_id=log_tag, order_id=state["oid"],
                )
                if not detail:
                    raise unknown_order(state["oid"], state["order_fill"].quantity)
                status = _extract_order_status(detail)
        if detail:
            await apply_order_detail(detail)
        if status in terminal_statuses:
            ledger = state["order_fill"]

            async def apply_checked(row):
                nonlocal detail, status
                detail = row
                status = _extract_order_status(row)
                await apply_order_detail(row)

            def terminal_evidence_ready():
                if status not in terminal_statuses or not ledger.price_ready:
                    return False
                if ledger.quantity > 0:
                    return extract_prediction_market_order_matched_qty(detail) >= ledger.quantity
                return status not in PM_ORDER_DONE_STATUSES and (
                    explicit_zero_fill(detail) or explicit_zero_fill(detail.get("order"))
                )

            if not await confirm_pm_fill_price(
                lambda: _fetch_order_detail(task, ctx, state["oid"], log_tag),
                apply_checked, terminal_evidence_ready,
            ):
                average = ledger.value / ledger.quantity if ledger.quantity and ledger.price_ready else 0
                raise unknown_order(state["oid"], ledger.quantity, average)
            current_order_id = state["oid"]
            phase_idx = 1 if state["phase"] == 1 else 2
            actual_qty = state["filled_qty"] if phase_idx == 1 else state["rb_filled_qty"]
            target_qty = state["p1_target_qty"] if phase_idx == 1 else state["rb_target_qty"]
            avg_price = state["avg_price"] if phase_idx == 1 else state["rb_avg_price"]
            order_price = get_order_price(current_order_id)
            if phase_idx == 1:
                state["p1_order_price"] = order_price
            else:
                state["rb_order_price"] = order_price
            state["oid"] = None
            state["order_fill"] = PMOrderFillLedger()
            if actual_qty > DECIMAL_ZERO:
                record_child_step(phase_idx, actual_qty, target_qty, avg_price, order_price)
                state["phase"] = 2 if phase_idx == 1 else 3
            update_progress_steps()
        return status

    def build_target_price(current_price: float, side: str, phase_idx: int) -> float:
        tick = pm_to_decimal(stats.get("tick_size") or "0.01", "0.01")
        if phase_idx == 1:
            base = pm_to_decimal(current_price, "0")
            raw = base - pm_to_decimal(offset_distance, "0") if scenario == "DIP" and offset_mode == "DIST" else None
            if raw is None and scenario == "PUMP" and offset_mode == "DIST":
                raw = base + pm_to_decimal(offset_distance, "0")
            if raw is None:
                ratio = pm_to_decimal(offset_rate, "0")
                raw = base * (Decimal("1") - ratio if scenario == "DIP" else Decimal("1") + ratio)
        else:
            base = pm_to_decimal(state["avg_price"], "0")
            ratio = pm_to_decimal(cfg["rb_ratio"], "0")
            raw = base * (Decimal("1") + ratio if scenario == "DIP" else Decimal("1") - ratio)
        rounded = _round_pm_price_to_tick(_clamp_pm_price(raw, tick), tick, side=side)
        return float(_clamp_pm_price(rounded, tick))

    async def submit_limit(side: str, amount: float, target_price: float, *, post_only: bool, phase_idx: int) -> bool:
        request, preview, target_qty = await _preview_limit_order(
            task,
            ctx,
            side=side,
            amount=amount,
            order_mode=order_mode,
            limit_price=target_price,
            post_only=post_only,
            log_tag=log_tag,
        )
        if phase_idx == 1:
            state["p1_target_qty"] = target_qty
        else:
            state["rb_target_qty"] = target_qty
        try:
            response = await submit_order_once(asyncio.to_thread, ctx.provider.submit_order, request, preview, log_tag)
        except FillEvidenceError:
            raise
        except Exception as exc:
            pm_mark_hl_rate_limit_risk(task, exc)
            error_text = normalize_prediction_market_submit_error(exc)
            if post_only and is_post_only_rejection(f"{exc}\n{error_text}", context="pm"):
                stats["post_only_reject_count"] = int(stats.get("post_only_reject_count") or 0) + 1
                stats["last_submit_error"] = error_text
                dlog(
                    log_tag,
                    log_message('strategies_pm_wick.submit_limit_02', f"{pm_format_cents(target_price)}", f"{error_text}"),
                )
                pm_touch(task)
                return False
            raise
        order_id = response.get("provider_order_id") if isinstance(response, dict) else None
        if not order_id and isinstance(response, dict):
            order_id = response.get("order_id") or response.get("id")
        state["oid"] = str(order_id or "").strip() or None
        if state["oid"]:
            remember_order_price(state["oid"], target_price)
        state["order_fill"] = PMOrderFillLedger()
        state["last_price"] = target_price
        task["provider_order_id"] = state["oid"]
        task["response_excerpt"] = response.get("response_excerpt") if isinstance(response, dict) else None
        stats["active_order_id"] = state["oid"]
        stats["limit_price"] = target_price
        dlog(log_tag, log_message(
            'strategies_pm_wick.submit_limit_01',
            f"{pm_format_cents(target_price)}",
            f"{format_prediction_market_qty_text(target_qty)}",
        ))
        update_progress_steps()
        return bool(state["oid"])

    try:
        started = await _wait_for_trigger(
            task_id,
            task,
            ctx,
            params,
            cancel_event,
            activation_price_type,
        )
        if not started:
            return
        task["progress"] = fi18n("ui.backend.text.wick_running")
        pm_touch(task)
        next_swim_at = 0.0
        loop = asyncio.get_running_loop()
        while not cancel_event.is_set():
            snapshot = await _fetch_market_snapshot(ctx)
            stats.update(_snapshot_to_stats(snapshot))
            current_price = _select_reference_from_snapshot(snapshot, stats.get("current_price") or 0.0)
            stats["current"] = current_price
            stats["current_price"] = current_price
            task["fs"] = await prediction_market_feed.resolve_task_actual_source(task_id)

            if state["oid"]:
                await reconcile_order()
            if state["phase"] >= 3:
                task["status"] = "COMPLETED"
                task["progress"] = fi18n("ui.backend.text.completed")
                task["end_time"] = _utc_now_iso()
                pm_touch(task)
                return

            if state["phase"] == 1 and current_price > 0 and loop.time() >= next_swim_at:
                side = "BUY" if scenario == "DIP" else "SELL"
                target_price = build_target_price(current_price, side, 1)
                basis_price = current_price if price_req_basis == "CHECK_PRICE" else target_price
                price_req_ok = True
                if price_req_value is not None:
                    price_req_ok = basis_price >= price_req_value if price_req_condition == ">=" else basis_price <= price_req_value
                if not price_req_ok:
                    if state["oid"]:
                        await reconcile_order(finalize=True)
                    next_swim_at = loop.time() + swim_interval
                else:
                    if state["oid"] and abs(float(state["last_price"] or 0.0) - target_price) > 1e-12:
                        await reconcile_order(finalize=True)
                    if not state["oid"] and state["phase"] == 1:
                        submitted = await submit_limit(
                            side,
                            cfg["amount"],
                            target_price,
                            post_only=PM_WICK_PHASE1_POST_ONLY,
                            phase_idx=1,
                        )
                        if not submitted:
                            try:
                                await asyncio.wait_for(cancel_event.wait(), timeout=PM_WICK_QUICK_RETRY_SECONDS)
                            except asyncio.TimeoutError:
                                pass
                            next_swim_at = 0.0
                            continue
                    next_swim_at = loop.time() + swim_interval

            if state["phase"] == 2:
                if not cfg["rb_enable"]:
                    state["phase"] = 3
                    update_progress_steps()
                    continue
                if not state["oid"] and state["avg_price"] > 0:
                    side = "SELL" if scenario == "DIP" else "BUY"
                    target_price = build_target_price(current_price, side, 2)
                    await submit_limit(
                        side,
                        cfg["rb_amount"],
                        target_price,
                        post_only=PM_WICK_PHASE2_POST_ONLY,
                        phase_idx=2,
                    )

            pm_touch(task)
            try:
                await asyncio.wait_for(cancel_event.wait(), timeout=PM_WICK_POLL_SECONDS)
            except asyncio.TimeoutError:
                pass
    except FillEvidenceError as exc:
        task["status"] = "FAILED"
        task["error"] = str(exc)
        task["end_time"] = _utc_now_iso()
        update_progress_steps()
    except Exception as exc:
        if state["filled_qty"] + state["rb_filled_qty"] > DECIMAL_ZERO:
            task["status"] = "PARTIAL"
            task["error"] = normalize_prediction_market_submit_error(exc)
            pm_mark_hl_rate_limit_risk(task, exc)
            task["end_time"] = _utc_now_iso()
            update_progress_steps()
        else:
            if is_prediction_market_non_retryable_submit_error(exc):
                dlog(log_tag, log_message('strategies_pm_wick.run_01', f"{normalize_prediction_market_submit_error(exc)}"))
            pm_mark_task_failed(task, exc, progress="", log_tag=log_tag)
    finally:
        if state["oid"]:
            try:
                await reconcile_order(finalize=True)
            except FillEvidenceError as exc:
                task["status"] = "FAILED"
                task["error"] = str(exc)
                task["end_time"] = _utc_now_iso()
                update_progress_steps()
        if state["oid"]:
            stats["active_order_id"] = state["oid"]
            task["status"] = "FAILED"
            task["error"] = fi18n(
                "ui.backend.text.pm_order_fill_price_pending" if not state["order_fill"].price_ready else "ui.backend.text.order_cancel_unconfirmed",
                {"order": str(state["oid"])},
            )
            task["end_time"] = _utc_now_iso()
        else:
            stats.pop("active_order_id", None)
        if cancel_event.is_set() and str(task.get("status") or "").upper() not in {"COMPLETED", "FAILED", "PARTIAL"}:
            if state["filled_qty"] + state["rb_filled_qty"] > DECIMAL_ZERO:
                task["status"] = "PARTIAL"
                task["error"] = fi18n("ui.backend.text.manual_stop_partial_filled")
            else:
                task["status"] = "CANCELLED"
                task["error"] = fi18n("ui.backend.text.pm_order_manual_stopped")
            task["end_time"] = _utc_now_iso()
        pm_touch(task)
        await pm_unsubscribe_task_price(task_id, ctx, price_type=active_subscription_price_type)
