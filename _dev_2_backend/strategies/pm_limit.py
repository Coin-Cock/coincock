"""PM-LIMIT Polymarket limit and market execution."""

from __future__ import annotations

from main_app.log_text import log_message
import asyncio
from exchanges.fill_confirmation import FillEvidenceError, require_confirmed_fill
from exchanges.terminal_order_reason import describe_terminal_order, terminal_order_reason_before_cancel
from strategies.pm_fill_accounting import merge_pm_fill, require_pm_fill
from methods.method_cancel_confirmation import confirm_order_cancel
from strategies.order_submission import submit_prepared_order
from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from typing import Any, Dict, Optional, Tuple

from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n
from methods.method_prediction_market_target import (
    build_prediction_market_completion_log_message,
    build_prediction_market_completion_note,
    build_prediction_market_target_log_message,
    format_prediction_market_qty_text,
    normalize_prediction_market_submit_error,
    normalize_prediction_market_order_mode,
)
from predictionMarkets.feed_manager import prediction_market_feed
from predictionMarkets.models import (
    PredictionMarketInstrumentInput,
    PredictionMarketOrderPreviewRequest,
)
from strategies.builtin_activation_control import consume_skip_builtin_activation
from strategies.pm_shared import (
    pm_prepare_market_rules as prepare_market_rules,
    PM_POLL_INTERVAL_SECONDS,
    PM_TASK_COMPLETION_RATIO,
    pm_apply_activation_price_type,
    pm_apply_preview_target_rules,
    pm_get_event_identifier,
    pm_get_activation_price_type,
    pm_get_provider,
    pm_resolve_provider_id,
    pm_get_selected_token_id,
    pm_get_selected_account,
    pm_get_side,
    pm_mark_hl_rate_limit_risk,
    pm_mark_task_failed,
    pm_prepare_context,
    pm_extract_fill_snapshot,
    pm_extract_order_detail_avg_price,
    pm_extract_order_detail_fill_qty,
    pm_select_reference_price,
    pm_subscribe_task_price,
    pm_to_float,
    pm_touch,
    pm_unsubscribe_task_price,
    pm_utc_now_iso,
)


def _utc_now_iso() -> str:
    return pm_utc_now_iso()


DECIMAL_ZERO = Decimal("0")
PM_TASK_POLL_INTERVAL_SECONDS = PM_POLL_INTERVAL_SECONDS
PM_HANDOFF_POSITION_HINT_MAX_SECONDS = 30.0
PM_HANDOFF_POSITION_RECHECK_ATTEMPTS = 3
PM_HANDOFF_POSITION_RECHECK_SECONDS = 0.4
PM_ORDER_EXTERNAL_CANCEL_STATUSES = {"CANCELLED", "CANCELED", "CANCELED_MARKET_RESOLVED"}
PM_ORDER_EXPIRED_STATUSES = {"EXPIRED"}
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


def _touch(task: Dict[str, Any]) -> Dict[str, Any]:
    return pm_touch(task)


def _normalize_text(value: object) -> str:
    return str(value or "").strip()


def _normalize_event_identifier(raw: object) -> str:
    text = _normalize_text(raw)
    if not text:
        return ""
    if text.isdigit():
        return text
    return text


def _normalize_execution_mode(raw: object) -> str:
    value = str(raw or "").strip().upper()
    return "MARKET" if value == "MARKET" else "LIMIT"


def _normalize_validity_type(raw: object, execution_mode: str, provider_id: str = "") -> str:
    provider = str(provider_id or "").strip().lower()
    value = str(raw or "").strip().upper()
    if execution_mode == "MARKET":
        if provider == "hyperliquid":
            return "IOC"
        return "FAK"
    if provider == "hyperliquid":
        if value in {"ALO", "PO", "POST_ONLY", "POSTONLY", "GTX", "GTC_PO", "GTD_PO"}:
            return "GTC"
        if value == "IOC":
            return "IOC"
        return "GTC"
    if value in {"GTC_PO", "GTD_PO"}:
        return value.replace("_PO", "")
    if value in {"GTC", "GTD", "FOK", "FAK"}:
        return value
    return "GTC"


def _normalize_bool(raw: object) -> bool:
    if isinstance(raw, bool):
        return raw
    return str(raw or "").strip().lower() in {"1", "true", "yes", "on"}


def _normalize_market_slippage_type(raw: object) -> str:
    value = str(raw or "").strip().upper()
    if value in {"DISTANCE", "RATIO"}:
        return value
    return "NONE"


def _parse_positive_float(raw: object) -> float:
    value = pm_to_float(raw, 0.0)
    return value if value > 0 else 0.0


def _parse_local_iso(raw: object) -> Optional[datetime]:
    text = str(raw or "").strip()
    if not text:
        return None
    normalized_text = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        parsed = datetime.fromisoformat(normalized_text)
    except Exception:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def _resolve_handoff_position_hint(params: Dict[str, Any]) -> Decimal:
    try:
        hint_qty = Decimal(str(params.get("_handoff_pm_parent_fill_qty") or "0"))
    except Exception:
        return DECIMAL_ZERO
    if hint_qty <= DECIMAL_ZERO:
        return DECIMAL_ZERO

    created_at = _parse_local_iso(params.get("_handoff_pm_position_hint_created_at"))
    if created_at is None:
        return DECIMAL_ZERO
    age_seconds = (datetime.now(timezone.utc) - created_at).total_seconds()
    if age_seconds < 0 or age_seconds > PM_HANDOFF_POSITION_HINT_MAX_SECONDS:
        return DECIMAL_ZERO
    return hint_qty


def _format_trigger_progress(trigger_condition: str, trigger_price: float, current_price: float) -> str:
    cond_text = fi18n('ui.backend.text.plan_both_grid01_resolve_trigger_compare_symbol_003') if trigger_condition == ">=" else fi18n('ui.backend.text.plan_both_grid01_resolve_trigger_compare_symbol_002')
    return fi18n(
        "ui.backend.text.pm_limit_trigger_progress",
        {"p0": cond_text, "p1": trigger_price, "p2": current_price},
    )


def _build_external_cancel_error(filled_qty: Decimal, target_qty: Decimal) -> str:
    if filled_qty > DECIMAL_ZERO and target_qty > DECIMAL_ZERO:
        return fi18n(
            "ui.backend.text.pm_order_external_cancel_partial",
            {"p0": format_prediction_market_qty_text(filled_qty), "p1": format_prediction_market_qty_text(target_qty)},
        )
    return fi18n("ui.backend.text.pm_order_external_cancelled")


def _select_reference_price(snapshot: Dict[str, Any], fallback: float = 0.0) -> float:
    return pm_select_reference_price(snapshot, fallback)


def _round_pm_price_to_tick(price: Decimal, tick_size: Decimal, *, side: str) -> Decimal:
    if tick_size <= DECIMAL_ZERO:
        tick_size = Decimal("0.01")
    steps = price / tick_size
    rounding = ROUND_FLOOR if side == "BUY" else ROUND_CEILING
    rounded_steps = steps.to_integral_value(rounding=rounding)
    return rounded_steps * tick_size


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

    ref = Decimal(str(reference_price))
    tick = Decimal(str(tick_size or "0.01"))
    if slippage_type == "DISTANCE":
        delta = Decimal(str(slippage_value)) / Decimal("100")
        raw_price = ref + delta if side == "BUY" else ref - delta
    else:
        ratio = Decimal(str(slippage_value)) / Decimal("100")
        raw_price = ref * (Decimal("1") + ratio if side == "BUY" else Decimal("1") - ratio)

    max_price = Decimal("1") - tick
    if raw_price < tick:
        raw_price = tick
    if raw_price > max_price:
        raw_price = max_price

    rounded = _round_pm_price_to_tick(raw_price, tick, side=side)
    if rounded < tick or rounded > max_price:
        return None
    return float(rounded)


def _build_preview_request(
    *,
    provider_id: str,
    account_id: Optional[str],
    event_identifier: str,
    outcome: str,
    side: str,
    amount: float,
    limit_price: Optional[float],
    execution_mode: str,
    validity_type: str,
    post_only: bool,
    expire_at: Optional[datetime],
    feed_mode: str,
    order_mode: str,
    market_price_protection: Optional[float] = None,
) -> PredictionMarketOrderPreviewRequest:
    raw_identifier = _normalize_text(event_identifier)
    token_id = raw_identifier if raw_identifier.isdigit() else None
    payload: Dict[str, Any] = {
        "provider_id": provider_id,
        "account_id": account_id,
        "instrument": PredictionMarketInstrumentInput(
            raw_identifier=raw_identifier,
            token_id=token_id,
            outcome=outcome or None,
        ),
        "side": side,
        "execution_mode": execution_mode,
        "validity_type": validity_type,
        "post_only": bool(post_only),
        "amount": amount,
        "feed_mode": feed_mode,
        "order_mode": order_mode,
    }
    if execution_mode == "LIMIT":
        payload["limit_price"] = limit_price
        payload["expire_at"] = expire_at
    else:
        payload["market_price_protection"] = market_price_protection
    return PredictionMarketOrderPreviewRequest(**payload)


async def run(
    task_id: str,
    tasks_db: Dict[str, Dict[str, Any]],
    cancel_event: asyncio.Event,
    global_cancel_map: Dict[str, asyncio.Event],
    adapter_cache: Dict[str, Any],
    position_cache: Dict[str, Any],
    **params,
):
    task = tasks_db.get(task_id)
    if not isinstance(task, dict):
        return
    log_tag = f"PM-LIMIT-{task_id[-6:]}"

    try:
        provider_id = pm_resolve_provider_id(params, task)
        provider = pm_get_provider(provider_id)
    except Exception as exc:
        task["status"] = "FAILED"
        task["error"] = normalize_prediction_market_submit_error(exc)
        dlog(log_tag, log_message('strategies_pm_limit.run_20', f"{task['error']}"))
        _touch(task)
        return

    account_id = pm_get_selected_account(params, task, strip_provider_prefix=True) or None
    account_summary = provider.get_account_summary(account_id)
    if account_id and account_summary is not None and not account_summary.can_submit:
        task["status"] = "FAILED"
        task["error"] = fi18n("ui.backend.text.pm_selected_account_cannot_submit")
        dlog(log_tag, log_message('strategies_pm_limit.run_20', f"{task['error']}"))
        _touch(task)
        return

    event_identifier = pm_get_event_identifier(params)
    execution_identifier = pm_get_selected_token_id(params, provider_id=provider.provider_id) or event_identifier
    if not execution_identifier:
        task["status"] = "FAILED"
        task["error"] = fi18n("ui.backend.text.pm_event_identifier_required")
        dlog(log_tag, log_message('strategies_pm_limit.run_20', f"{task['error']}"))
        _touch(task)
        return

    side = pm_get_side(params)
    order_mode = normalize_prediction_market_order_mode(params.get("orderMode") or params.get("order_mode"))
    try:
        amount = float(params.get("amount") or 0)
    except Exception:
        amount = 0.0
    limit_price = None
    try:
        raw_limit = (
            params.get("limitPrice")
            if params.get("limitPrice") is not None
            else params.get("limit_price")
        )
        limit_price = float(raw_limit) if raw_limit not in (None, "") else None
    except Exception:
        limit_price = None
    try:
        trigger_price = float(params.get("triggerPrice") or params.get("trigger_price") or 0)
    except Exception:
        trigger_price = 0.0
    trigger_condition = str(params.get("triggerCondition") or params.get("trigger_condition") or ">=").strip()
    trigger_condition = "<=" if trigger_condition == "<=" else ">="
    activation_price_type = pm_get_activation_price_type(params)
    has_price_trigger = trigger_price > 0
    execution_mode = _normalize_execution_mode(params.get("limitExecutionMode") or params.get("limit_execution_mode"))
    raw_validity_type = params.get("validityType") or params.get("validity_type")
    raw_validity_text = str(raw_validity_type or "").strip().upper()
    validity_type = _normalize_validity_type(raw_validity_type, execution_mode, provider.provider_id)
    raw_post_only = _normalize_bool(params.get("postOnly")) or _normalize_bool(params.get("post_only"))
    if provider.provider_id == "hyperliquid":
        post_only = (
            execution_mode == "LIMIT"
            and validity_type == "GTC"
            and (
                raw_validity_text in {"ALO", "PO", "POST_ONLY", "POSTONLY", "GTX", "GTC_PO"}
                or raw_post_only
            )
        )
    else:
        post_only = (
            execution_mode == "LIMIT"
            and (
                raw_validity_text in {"GTC_PO", "GTD_PO"}
                or raw_post_only
            )
        )
    market_slippage_type = _normalize_market_slippage_type(
        params.get("marketSlippageType") or params.get("market_slippage_type")
    )
    market_slippage_value = _parse_positive_float(
        params.get("marketSlippageValue") or params.get("market_slippage_value")
    )
    if execution_mode != "MARKET" or market_slippage_value <= 0:
        market_slippage_type = "NONE"
        market_slippage_value = 0.0
    expire_at_raw = params.get("expireAt") or params.get("expire_at")
    expire_at = _parse_local_iso(expire_at_raw)
    feed_mode = str(task.get("feed_mode") or params.get("feedMode") or "SAVER").strip().upper() or "SAVER"
    if validity_type == "GTD":
        dlog(
            f"PM-LIMIT-{task_id[-6:]}",
            log_message('strategies_pm_limit.run_19').format(repr(expire_at_raw), expire_at.isoformat() if expire_at else None),
        )

    if amount <= 0:
        task["status"] = "FAILED"
        task["error"] = fi18n("ui.backend.text.pm_order_amount_shares_required")
        dlog(log_tag, log_message('strategies_pm_limit.run_18', f"{task['error']}"))
        _touch(task)
        return

    if execution_mode == "LIMIT" and (limit_price is None or limit_price <= 0):
        task["status"] = "FAILED"
        task["error"] = fi18n("ui.backend.text.pm_limit_price_required")
        dlog(log_tag, log_message('strategies_pm_limit.run_18', f"{task['error']}"))
        _touch(task)
        return

    try:
        ctx = pm_prepare_context(
            task_id,
            task,
            params,
            context_label="PM_LIMIT",
            require_can_submit=False,
            load_account_summary=False,
            strip_account_provider_prefix=True,
        )
    except Exception as exc:
        pm_mark_task_failed(
            task,
            exc,
            progress=fi18n("ui.backend.text.startup_validation_failed"),
            log_tag=log_tag,
        )
        return

    provider = ctx.provider
    account_id = ctx.account_id
    ctx.account_label = getattr(account_summary, "label", "") if account_summary is not None else (account_id or "")
    token_id = ctx.token_id
    outcome = ctx.outcome_side

    def _mark_hl_rate_limit(exc: Any) -> None:
        pm_mark_hl_rate_limit_risk(task, exc)

    original_event_identifier = _normalize_event_identifier(
        params.get("originalEventIdentifier")
        or params.get("original_event_identifier")
        or event_identifier
        or ctx.event_identifier
        or "",
    )

    if execution_mode == "MARKET":
        task["subtitle"] = f"{side} {outcome} MARKET"

    resolved_outcome = ctx.outcome_side or outcome
    task["title"] = ctx.display_label or original_event_identifier or execution_identifier
    task["subtitle"] = f"{side} {resolved_outcome or outcome}"
    task["token_id"] = token_id
    task["selectedTokenId"] = token_id
    task["selected_token_id"] = token_id
    task["instrument_label"] = ctx.display_label
    task["market_label_display"] = ctx.market_label_display
    task["market_group_label"] = ctx.market_group_label
    task["market_option_label"] = ctx.market_option_label
    task["market_alias_label"] = ctx.market_option_label or ctx.market_label_display
    task["outcome_label_display"] = ctx.outcome_label_display
    task["outcome_label_raw"] = ctx.outcome_label_raw
    task["side"] = side
    task["order_mode"] = order_mode
    task["orderMode"] = order_mode
    task["eventIdentifier"] = original_event_identifier or event_identifier or ctx.event_identifier
    task["event_identifier"] = task["eventIdentifier"]
    task["originalEventIdentifier"] = original_event_identifier or event_identifier or ctx.event_identifier
    task["original_event_identifier"] = task["originalEventIdentifier"]
    task["outcomeSide"] = resolved_outcome
    task["outcome_side"] = resolved_outcome
    task["execution_mode"] = execution_mode
    task["limitExecutionMode"] = execution_mode
    task["limit_execution_mode"] = execution_mode
    task["validity_type"] = validity_type
    task["validityType"] = validity_type
    task["post_only"] = post_only
    task["postOnly"] = post_only
    task_params = task.setdefault("params", {})
    if isinstance(task_params, dict):
        task_params["validity_type"] = validity_type
        task_params["validityType"] = validity_type
        task_params["post_only"] = post_only
        task_params["postOnly"] = post_only
    task["marketSlippageType"] = market_slippage_type
    task["market_slippage_type"] = market_slippage_type
    task["marketSlippageValue"] = market_slippage_value
    task["market_slippage_value"] = market_slippage_value
    task["triggerPrice"] = trigger_price
    task["trigger_price"] = trigger_price
    task["triggerCondition"] = trigger_condition
    task["trigger_condition"] = trigger_condition
    if has_price_trigger:
        activation_price_type = pm_apply_activation_price_type(task, params, activation_price_type)
    task["amount"] = amount
    task["limit_price"] = limit_price
    task["provider_label"] = getattr(provider, "display_name", task.get("provider_label") or "Polymarket")
    task["provider_id"] = getattr(provider, "provider_id", task.get("provider_id") or "polymarket")
    task["account_id"] = account_id
    task["error"] = ""
    task["trigger_signal"] = False
    task["fs"] = "-"
    if has_price_trigger:
        task["status"] = "WAITING"
        task["progress"] = _format_trigger_progress(trigger_condition, trigger_price, 0)
        dlog(
            log_tag,
            log_message('strategies_pm_limit.run_17', f"{trigger_condition}", f"{trigger_price}", f"{activation_price_type}"),
        )
    else:
        task["status"] = "RUNNING"
    _touch(task)

    preview_request = _build_preview_request(
        provider_id=task["provider_id"],
        account_id=account_id,
        event_identifier=execution_identifier,
        outcome=resolved_outcome,
        side=side,
        amount=amount,
        limit_price=limit_price,
        execution_mode=execution_mode,
        validity_type=validity_type,
        post_only=post_only,
        expire_at=expire_at,
        feed_mode=feed_mode,
        order_mode=order_mode,
    )

    try:
        preview = await asyncio.to_thread(provider.preview_order, preview_request)
    except Exception as exc:
        _mark_hl_rate_limit(exc)
        error_text = normalize_prediction_market_submit_error(exc)
        task["status"] = "FAILED"
        task["error"] = error_text
        dlog(log_tag, log_message('strategies_pm_limit.run_16', f"{error_text}"))
        _touch(task)
        return

    if side == "BUY":
        try:
            preview, target_qty, target_notional, target_rule_plan = await pm_apply_preview_target_rules(
                ctx,
                preview,
                side=side,
                amount=amount,
                order_mode=order_mode,
                log_tag=log_tag,
            )
        except Exception as exc:
            _mark_hl_rate_limit(exc)
            error_text = normalize_prediction_market_submit_error(exc)
            task["status"] = "FAILED"
            task["error"] = error_text
            dlog(log_tag, log_message('strategies_pm_limit.run_16', f"{error_text}"))
            _touch(task)
            return
    else:
        target_rule_plan = {}
        target_qty = Decimal(str(preview.target_shares or preview.estimated_shares or 0))
        target_notional = Decimal(str(preview.target_notional or preview.estimated_notional or 0))
    dlog(log_tag, build_prediction_market_target_log_message(target_qty, log_message('strategies_pm_limit.mark_final_state_01')))

    task["realtime_stats"] = {
        "current": preview.market.last_trade_price or preview.market.midpoint or preview.effective_price,
        "best_bid": preview.market.best_bid,
        "best_ask": preview.market.best_ask,
        "midpoint": preview.market.midpoint,
        "last_trade_price": preview.market.last_trade_price,
        "tick_size": preview.market.tick_size,
        "order_start_price": preview.effective_price,
        "limit_price": preview.limit_price,
        "post_only": post_only,
        "effective_price": preview.effective_price,
        "estimated_shares": preview.estimated_shares,
        "target_qty": float(target_qty),
        "target_notional": float(target_notional),
        "min_notional_required": bool(target_rule_plan.get("min_notional_required", False)),
        "is_sell_all": bool(target_rule_plan.get("is_sell_all", False)),
        "filled_qty": 0.0,
        "filled_price": 0.0,
        "avg_price": 0.0,
        "fill_state": "NONE",
    }
    if has_price_trigger:
        task["realtime_stats"]["activation_price_type"] = activation_price_type
        task["realtime_stats"]["trigger_price_type"] = activation_price_type
    task["warnings"] = list(preview.warnings or [])
    task["order_mode"] = preview.order_mode or order_mode
    task["limit_price"] = preview.limit_price
    task["marketPriceProtection"] = preview.market_price_protection
    task["market_price_protection"] = preview.market_price_protection
    task["effective_price"] = preview.effective_price
    task["estimated_shares"] = preview.target_shares
    task["target_shares"] = preview.target_shares
    task["target_notional"] = preview.target_notional
    task["fs"] = "-"
    _touch(task)

    if token_id:
        await pm_subscribe_task_price(
            task_id,
            task,
            ctx,
            intent=feed_mode,
            event_identifier=task.get("eventIdentifier") or event_identifier,
            price_type=activation_price_type if has_price_trigger else None,
        )

    submitted = False
    provider_order_id = None
    get_order_details = getattr(provider, "get_order_details", None)

    def _mark_final_state(
        final_status: str,
        fill_state: str,
        filled_qty: Decimal,
        progress_text: str,
        avg_price: Optional[float] = None,
    ) -> None:
        avg_price_value = float(avg_price or 0.0)
        completion_note = build_prediction_market_completion_note(
            side=side,
            execution_mode=preview.execution_mode,
            order_mode=preview.order_mode or order_mode,
            filled_qty=filled_qty,
            target_qty=target_qty,
        )
        task["status"] = final_status
        task["progress"] = progress_text
        task["end_time"] = _utc_now_iso()
        task["realtime_stats"]["filled_qty"] = float(filled_qty)
        task["realtime_stats"]["filled_price"] = avg_price_value
        task["realtime_stats"]["avg_price"] = avg_price_value
        task["realtime_stats"]["fill_state"] = fill_state
        task["realtime_stats"]["fill_ratio"] = (
            float(filled_qty / target_qty) if target_qty > DECIMAL_ZERO else 0.0
        )
        dlog(
            log_tag,
            build_prediction_market_completion_log_message(
                filled_qty,
                target_qty,
                fill_state,
                unit=log_message('strategies_pm_limit.mark_final_state_01'),
                terminal_status=final_status,
                note=completion_note,
            ),
        )
        _touch(task)

    try:
        while not cancel_event.is_set():
            current_snapshot = {}
            if token_id:
                current_snapshot = await prediction_market_feed.get_stream_snapshot(
                    provider.provider_id,
                    token_id,
                    activation_price_type if has_price_trigger and not submitted else None,
                )

            snapshot_price = _select_reference_price(current_snapshot, 0.0)
            current_price = snapshot_price or task["realtime_stats"].get("current", 0) or 0
            task["realtime_stats"].update(
                {
                    "current": current_price,
                    "best_bid": current_snapshot.get("best_bid", task["realtime_stats"].get("best_bid")),
                    "best_ask": current_snapshot.get("best_ask", task["realtime_stats"].get("best_ask")),
                    "midpoint": current_snapshot.get("midpoint", task["realtime_stats"].get("midpoint")),
                    "last_trade_price": current_snapshot.get(
                        "last_trade_price",
                        task["realtime_stats"].get("last_trade_price"),
                    ),
                    "price_type": activation_price_type if has_price_trigger and not submitted else current_snapshot.get("price_type", task["realtime_stats"].get("price_type")),
                }
            )
            task["fs"] = await prediction_market_feed.resolve_task_actual_source(task_id) if token_id else "-"

            if not submitted:
                if trigger_price > 0:
                    if consume_skip_builtin_activation(task):
                        task["status"] = "RUNNING"
                        _touch(task)
                    else:
                        is_triggered = False
                        if snapshot_price <= 0:
                            task["status"] = "WAITING"
                            task["progress"] = _format_trigger_progress(
                                trigger_condition,
                                trigger_price,
                                current_price,
                            )
                            _touch(task)
                            await asyncio.sleep(0.4)
                            continue
                        if trigger_condition == ">=":
                            is_triggered = snapshot_price >= trigger_price
                        elif trigger_condition == "<=":
                            is_triggered = snapshot_price <= trigger_price

                        if is_triggered:
                            dlog(
                                log_tag,
                                log_message(
                                    'strategies_pm_limit.run_15',
                                    f"{current_price}",
                                    f"{trigger_price}",
                                    f"{activation_price_type}",
                                ),
                            )
                            task["status"] = "RUNNING"
                        else:
                            task["status"] = "WAITING"
                            task["progress"] = _format_trigger_progress(
                                trigger_condition,
                                trigger_price,
                                current_price,
                            )
                        _touch(task)

                        if not is_triggered:
                            await asyncio.sleep(0.4)
                            continue
                if preview.execution_mode == "MARKET":
                    try:
                        refreshed_preview = await asyncio.to_thread(provider.preview_order, preview_request)
                    except Exception as exc:
                        _mark_hl_rate_limit(exc)
                        error_text = normalize_prediction_market_submit_error(exc)
                        task["status"] = "FAILED"
                        task["error"] = error_text
                        dlog(log_tag, log_message('strategies_pm_limit.run_11', f"{error_text}"))
                        _touch(task)
                        return
                    refreshed_market_price_protection = None
                    if market_slippage_type != "NONE":
                        market_reference_price = (
                            refreshed_preview.market.best_ask
                            if side == "BUY"
                            else refreshed_preview.market.best_bid
                        ) or refreshed_preview.effective_price
                        refreshed_market_price_protection = _build_market_price_protection(
                            side=side,
                            reference_price=market_reference_price,
                            tick_size=refreshed_preview.market.tick_size,
                            slippage_type=market_slippage_type,
                            slippage_value=market_slippage_value,
                        )
                        if refreshed_market_price_protection is None:
                            task["status"] = "FAILED"
                            task["error"] = fi18n("ui.backend.text.pm_slippage_protection_unavailable")
                            dlog(log_tag, log_message('strategies_pm_limit.run_14', f"{task['error']}"))
                            _touch(task)
                            return
                        preview_request = _build_preview_request(
                            provider_id=task["provider_id"],
                            account_id=account_id,
                            event_identifier=execution_identifier,
                            outcome=resolved_outcome,
                            side=side,
                            amount=amount,
                            limit_price=limit_price,
                            execution_mode=execution_mode,
                            validity_type=validity_type,
                            post_only=post_only,
                            expire_at=expire_at,
                            feed_mode=feed_mode,
                            order_mode=order_mode,
                            market_price_protection=refreshed_market_price_protection,
                        )
                        task["marketPriceProtection"] = refreshed_market_price_protection
                        task["market_price_protection"] = refreshed_market_price_protection
                        dlog(
                            log_tag,
                            log_message(
                                'strategies_pm_limit.run_13',
                                f"{refreshed_market_price_protection}",
                                f"{refreshed_preview.market.tick_size}",
                                f"{market_slippage_type}",
                                f"{market_slippage_value}",
                            ),
                        )
                        _touch(task)
                        try:
                            refreshed_preview = await asyncio.to_thread(provider.preview_order, preview_request)
                        except Exception as exc:
                            _mark_hl_rate_limit(exc)
                            error_text = normalize_prediction_market_submit_error(exc)
                            task["status"] = "FAILED"
                            task["error"] = error_text
                            dlog(log_tag, log_message('strategies_pm_limit.run_12', f"{error_text}"))
                            _touch(task)
                            return

                    if side == "BUY":
                        try:
                            refreshed_preview, refreshed_target_qty, refreshed_target_notional, target_rule_plan = (
                                await pm_apply_preview_target_rules(
                                    ctx,
                                    refreshed_preview,
                                    side=side,
                                    amount=amount,
                                    order_mode=order_mode,
                                    log_tag=log_tag,
                                )
                            )
                        except Exception as exc:
                            _mark_hl_rate_limit(exc)
                            error_text = normalize_prediction_market_submit_error(exc)
                            task["status"] = "FAILED"
                            task["error"] = error_text
                            dlog(log_tag, log_message('strategies_pm_limit.run_11', f"{error_text}"))
                            _touch(task)
                            return
                    else:
                        target_rule_plan = {}
                        refreshed_target_qty = Decimal(
                            str(refreshed_preview.target_shares or refreshed_preview.estimated_shares or 0)
                        )
                        refreshed_target_notional = Decimal(
                            str(refreshed_preview.target_notional or refreshed_preview.estimated_notional or 0)
                        )
                    if refreshed_target_qty != target_qty:
                        dlog(
                            log_tag,
                            log_message(
                                'strategies_pm_limit.run_10',
                                f"{format_prediction_market_qty_text(target_qty)}",
                                f"{format_prediction_market_qty_text(refreshed_target_qty)}",
                            ),
                        )
                    preview = refreshed_preview
                    target_qty = refreshed_target_qty
                    target_notional = refreshed_target_notional
                    task["warnings"] = list(preview.warnings or [])
                    task["limit_price"] = preview.limit_price
                    task["marketPriceProtection"] = preview.market_price_protection
                    task["market_price_protection"] = preview.market_price_protection
                    task["effective_price"] = preview.effective_price
                    task["estimated_shares"] = preview.target_shares
                    task["target_shares"] = preview.target_shares
                    task["target_notional"] = preview.target_notional
                    task["realtime_stats"]["effective_price"] = preview.effective_price
                    task["realtime_stats"]["market_price_protection"] = preview.market_price_protection
                    task["realtime_stats"]["estimated_shares"] = preview.estimated_shares
                    task["realtime_stats"]["target_qty"] = float(target_qty)
                    task["realtime_stats"]["target_notional"] = float(target_notional)
                    task["realtime_stats"]["min_notional_required"] = bool(
                        target_rule_plan.get("min_notional_required", False)
                    )
                    task["realtime_stats"]["is_sell_all"] = bool(target_rule_plan.get("is_sell_all", False))
                    _touch(task)

                if side == "SELL":
                    get_position_shares = getattr(provider, "get_position_shares", None)
                    if callable(get_position_shares):
                        try:
                            actual_position_qty = await asyncio.to_thread(
                                get_position_shares,
                                token_id,
                                account_id,
                            )
                        except Exception as exc:
                            _mark_hl_rate_limit(exc)
                            error_text = normalize_prediction_market_submit_error(exc)
                            task["status"] = "FAILED"
                            task["error"] = fi18n(
                                "ui.backend.text.pm_pre_submit_position_check_failed",
                                {"p0": error_text},
                            )
                            dlog(log_tag, log_message('strategies_pm_limit.run_09', f"{error_text}"))
                            _touch(task)
                            return

                        handoff_position_hint = _resolve_handoff_position_hint(params)
                        if actual_position_qty <= DECIMAL_ZERO and handoff_position_hint > DECIMAL_ZERO:
                            for _ in range(PM_HANDOFF_POSITION_RECHECK_ATTEMPTS):
                                await asyncio.sleep(PM_HANDOFF_POSITION_RECHECK_SECONDS)
                                try:
                                    actual_position_qty = await asyncio.to_thread(
                                        get_position_shares,
                                        token_id,
                                        account_id,
                                    )
                                except Exception as exc:
                                    _mark_hl_rate_limit(exc)
                                    actual_position_qty = DECIMAL_ZERO
                                    break
                                if actual_position_qty > DECIMAL_ZERO:
                                    break
                            if actual_position_qty <= DECIMAL_ZERO:
                                actual_position_qty = handoff_position_hint
                                dlog(
                                    log_tag,
                                    log_message('strategies_pm_limit.run_08', f"{format_prediction_market_qty_text(actual_position_qty)}"),
                                )

                        try:
                            preview, target_qty, target_notional, target_rule_plan = (
                                await pm_apply_preview_target_rules(
                                    ctx,
                                    preview,
                                    side=side,
                                    amount=amount,
                                    order_mode=order_mode,
                                    log_tag=log_tag,
                                    actual_position_qty=actual_position_qty,
                                )
                            )
                        except Exception as exc:
                            _mark_hl_rate_limit(exc)
                            error_text = normalize_prediction_market_submit_error(exc)
                            task["status"] = "FAILED"
                            task["error"] = error_text
                            dlog(log_tag, log_message('strategies_pm_limit.run_07', f"{error_text}"))
                            _touch(task)
                            return
                        task["target_shares"] = preview.target_shares
                        task["estimated_shares"] = preview.estimated_shares
                        task["target_notional"] = preview.target_notional
                        task["realtime_stats"]["target_qty"] = float(target_qty)
                        task["realtime_stats"]["estimated_shares"] = preview.estimated_shares
                        task["realtime_stats"]["target_notional"] = float(target_notional)
                        task["realtime_stats"]["min_notional_required"] = bool(
                            target_rule_plan.get("min_notional_required", False)
                        )
                        task["realtime_stats"]["is_sell_all"] = bool(target_rule_plan.get("is_sell_all", False))
                        _touch(task)

                        if target_qty <= DECIMAL_ZERO:
                            task["status"] = "FAILED"
                            task["error"] = fi18n("ui.backend.text.pm_current_position_zero_cannot_sell")
                            dlog(log_tag, log_message('strategies_pm_limit.run_06', f"{task['error']}"))
                            _touch(task)
                            return

                try:
                    response = await submit_prepared_order(asyncio.to_thread, provider.submit_order, preview_request, preview, log_tag)
                except Exception as exc:
                    _mark_hl_rate_limit(exc)
                    error_text = normalize_prediction_market_submit_error(exc)
                    task["status"] = "FAILED"
                    task["error"] = error_text
                    dlog(log_tag, log_message('strategies_pm_limit.run_05', f"{error_text}"))
                    _touch(task)
                    return

                submitted = True
                provider_order_id = response.get("provider_order_id")
                task["provider_order_id"] = provider_order_id
                task["response_excerpt"] = response.get("response_excerpt")
                record_status = str(response.get("record_status") or "LIVE").upper()

                if preview.execution_mode == "MARKET" or record_status == "EXECUTED":
                    filled_qty, filled_avg_price = pm_extract_fill_snapshot(response)
                    if provider_order_id and callable(get_order_details):
                        try:
                            order_detail = await asyncio.to_thread(
                                get_order_details,
                                provider_order_id,
                                account_id,
                                log_tag,
                            )
                        except Exception as exc:
                            _mark_hl_rate_limit(exc)
                            order_detail = {}
                        if isinstance(order_detail, dict) and order_detail:
                            detail_filled_qty = pm_extract_order_detail_fill_qty(order_detail)
                            detail_avg_price = pm_extract_order_detail_avg_price(order_detail)
                            filled_qty, filled_avg_price = merge_pm_fill(filled_qty, filled_avg_price, detail_filled_qty, detail_avg_price)
                    require_confirmed_fill(provider_order_id, filled_qty, filled_avg_price)
                    if filled_qty > DECIMAL_ZERO:
                        final_state = (
                            "COMPLETED"
                            if filled_qty / target_qty >= PM_TASK_COMPLETION_RATIO
                            else "PARTIAL"
                        )
                        _mark_final_state(
                            final_state,
                            "FULL" if final_state == "COMPLETED" else "PARTIAL",
                            filled_qty,
                            "",
                            filled_avg_price,
                        )
                        return
                    _mark_final_state("FAILED", "NONE", DECIMAL_ZERO, fi18n("ui.backend.text.not_filled"), 0.0)
                    return

                task["status"] = "RUNNING"
                task["progress"] = fi18n("ui.backend.text.exchange_order_pending")
                _touch(task)

            if submitted and provider_order_id and callable(get_order_details):
                try:
                    order_detail = await asyncio.to_thread(
                        get_order_details,
                        provider_order_id,
                        account_id,
                        log_tag,
                    )
                except Exception as exc:
                    _mark_hl_rate_limit(exc)
                    order_detail = {}

                if isinstance(order_detail, dict) and order_detail:
                    filled_qty, filled_avg_price = merge_pm_fill(
                        Decimal(str(task["realtime_stats"].get("filled_qty") or 0)),
                        task["realtime_stats"].get("avg_price") or 0,
                        pm_extract_order_detail_fill_qty(order_detail), pm_extract_order_detail_avg_price(order_detail),
                    )
                    order_status = str(order_detail.get("status") or "").strip().upper()
                    done_status = order_status in {"FILLED", "CLOSED", "COMPLETED", "MATCHED", "EXECUTED"}
                    if done_status or order_status in (PM_ORDER_EXTERNAL_CANCEL_STATUSES | PM_ORDER_EXPIRED_STATUSES | PM_ORDER_FAILED_STATUSES) or filled_qty / target_qty >= PM_TASK_COMPLETION_RATIO:
                        filled_qty, filled_avg_price = await require_pm_fill(
                            provider_order_id, filled_qty, filled_avg_price,
                            lambda: asyncio.to_thread(get_order_details, provider_order_id, account_id, log_tag),
                            lambda detail: (pm_extract_order_detail_fill_qty(detail), pm_extract_order_detail_avg_price(detail)),
                            expects_fill=done_status or filled_qty > 0,
                        )
                    task["realtime_stats"]["filled_qty"] = float(filled_qty)
                    task["realtime_stats"]["filled_price"] = filled_avg_price
                    task["realtime_stats"]["avg_price"] = filled_avg_price
                    task["realtime_stats"]["order_status"] = order_status
                    terminal = done_status or order_status in (
                        PM_ORDER_EXTERNAL_CANCEL_STATUSES | PM_ORDER_EXPIRED_STATUSES | PM_ORDER_FAILED_STATUSES
                    )
                    if terminal and filled_qty / target_qty >= PM_TASK_COMPLETION_RATIO:
                        _mark_final_state("COMPLETED", "FULL", filled_qty, "", filled_avg_price)
                        return

                    if order_status in (
                        PM_ORDER_EXTERNAL_CANCEL_STATUSES
                        | PM_ORDER_EXPIRED_STATUSES
                        | PM_ORDER_FAILED_STATUSES
                    ) or done_status:
                        if not done_status:
                            reason = describe_terminal_order(
                                provider_id, order_detail, partial=filled_qty > DECIMAL_ZERO,
                            )
                            if reason:
                                task["exchange_terminal_reason"] = reason
                        if filled_qty > DECIMAL_ZERO:
                            _mark_final_state("PARTIAL", "PARTIAL", filled_qty, "", filled_avg_price)
                            if order_status in PM_ORDER_EXTERNAL_CANCEL_STATUSES:
                                task["error"] = _build_external_cancel_error(filled_qty, target_qty)
                                dlog(log_tag, log_message('strategies_pm_limit.run_04', f"{task['error']}"))
                                _touch(task)
                        else:
                            final_status = (
                                "CANCELLED"
                                if order_status in (
                                    PM_ORDER_EXTERNAL_CANCEL_STATUSES | PM_ORDER_EXPIRED_STATUSES
                                )
                                else "FAILED"
                            )
                            progress_text = (
                                "ORDER_EXTERNAL_CANCELLED"
                                if order_status in PM_ORDER_EXTERNAL_CANCEL_STATUSES
                                else "ORDER_EXPIRED"
                                if order_status in PM_ORDER_EXPIRED_STATUSES
                                else "ORDER_ENDED"
                            )
                            _mark_final_state(final_status, "NONE", filled_qty, "")
                            if order_status in PM_ORDER_EXTERNAL_CANCEL_STATUSES:
                                task["error"] = _build_external_cancel_error(filled_qty, target_qty)
                                dlog(log_tag, f"📍 {progress_text}: {task['error']}")
                                _touch(task)
                        return

            await asyncio.sleep(PM_TASK_POLL_INTERVAL_SECONDS)

    except FillEvidenceError as exc:
        exc.fail_task(task)
        task["end_time"] = _utc_now_iso()
        _touch(task)
    finally:
        if token_id:
            await pm_unsubscribe_task_price(
                task_id,
                ctx,
                price_type=activation_price_type if has_price_trigger else None,
            )

        if (cancel_event.is_set() or task.get("status") == "FAILED") and submitted and provider_order_id:
            final_filled_qty = Decimal(str(task.get("realtime_stats", {}).get("filled_qty") or 0))
            final_avg_price = float(task.get("realtime_stats", {}).get("avg_price") or 0.0)
            async def cancel_final_order():
                if str(getattr(provider, "provider_id", "") or "").strip().lower() == "hyperliquid" and token_id:
                    await asyncio.to_thread(
                        provider.cancel_order,
                        provider_order_id,
                        account_id,
                        log_tag,
                        token_id=token_id,
                    )
                else:
                    await asyncio.to_thread(provider.cancel_order, provider_order_id, account_id, log_tag)
            if task.get("status") == "FAILED":
                try:
                    await cancel_final_order()
                except Exception as exc:
                    _mark_hl_rate_limit(exc)
                    dlog(log_tag, log_message('strategies_pm_limit.run_03', f"{normalize_prediction_market_submit_error(exc)}"))
                return
            async def fetch_final_fill():
                return await asyncio.to_thread(get_order_details, provider_order_id, account_id, log_tag)
            try:
                order_detail = await confirm_order_cancel(fetch_final_fill, cancel_final_order,
                    lambda row: str(row.get("status") or "").upper() in (
                        PM_ORDER_EXTERNAL_CANCEL_STATUSES | PM_ORDER_EXPIRED_STATUSES | PM_ORDER_FAILED_STATUSES
                        | {"FILLED", "MATCHED", "CLOSED", "COMPLETED", "EXECUTED"}
                    ))
                if order_detail is None:
                    raise RuntimeError(fi18n("ui.backend.text.order_cancel_unconfirmed", {"order": str(provider_order_id)}))
                final_filled_qty, final_avg_price = merge_pm_fill(
                    final_filled_qty, final_avg_price,
                    pm_extract_order_detail_fill_qty(order_detail), pm_extract_order_detail_avg_price(order_detail),
                )
                final_filled_qty, final_avg_price = await require_pm_fill(
                    provider_order_id, final_filled_qty, final_avg_price, fetch_final_fill,
                    lambda detail: (pm_extract_order_detail_fill_qty(detail), pm_extract_order_detail_avg_price(detail)),
                    expects_fill=final_filled_qty > 0 or str(order_detail.get("status") or "").upper() in {"FILLED", "MATCHED", "CLOSED", "COMPLETED", "EXECUTED"},
                )
            except FillEvidenceError as exc:
                exc.fail_task(task)
                task["end_time"] = _utc_now_iso()
                _touch(task)
                return
            except Exception as exc:
                task.update(status="FAILED", error=str(exc), end_time=_utc_now_iso())
                _touch(task)
                return
            if str(order_detail.get("status") or "").upper() in (
                PM_ORDER_EXTERNAL_CANCEL_STATUSES | PM_ORDER_EXPIRED_STATUSES | PM_ORDER_FAILED_STATUSES
            ):
                reason = terminal_order_reason_before_cancel(provider_id, order_detail, partial=final_filled_qty > 0)
                if reason:
                    task["exchange_terminal_reason"] = reason
            if final_filled_qty > DECIMAL_ZERO:
                full = final_filled_qty / target_qty >= PM_TASK_COMPLETION_RATIO
                _mark_final_state("COMPLETED" if full else "PARTIAL", "FULL" if full else "PARTIAL", final_filled_qty, "", final_avg_price)
                if not full:
                    task["error"] = fi18n("ui.backend.text.pm_order_stopped_after_partial")
                dlog(log_tag, log_message('strategies_pm_limit.run_02', f"{task.get('error', '')}"))
            else:
                _mark_final_state("CANCELLED", "NONE", final_filled_qty, "", final_avg_price)
                task["error"] = fi18n("ui.backend.text.pm_order_manual_stopped")
                dlog(log_tag, log_message('strategies_pm_limit.run_01', f"{task['error']}"))
