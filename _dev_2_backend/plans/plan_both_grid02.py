
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n, frontend_i18n_keys, frontend_i18n_error_text
from exchanges.core.auth_failure import ExchangeAuthFailure
import asyncio
import math
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple

from exchanges.utils import dlog
from methods.method_prediction_market_target import (
    HYPERLIQUID_PM_MIN_NOTIONAL,
    HYPERLIQUID_PM_STEP_SIZE,
)
from plans.grid02_batch_payloads import (
    build_grid02_batch_cancel_request,
    build_grid02_batch_place_request,
    execute_grid02_batch_cancel,
    execute_grid02_batch_place,
)
from plans.grid02_order_ws import grid02_order_ws_hub
from plans.grid_fill_evidence import grid_terminal_fill_missing, reconcile_grid_snapshot
from plans.grid_order_cycle import run_grid_order_cycle
from plans.grid_order_settlement import settle_grid_orders
from plans.grid_plan_common import (
    EPSILON,
    _append_history_process_fill,
    _build_terminal_order_reason_text,
    _check_take_profit_stop_loss as _shared_check_take_profit_stop_loss,
    _chunk_list,
    _extract_execution_identity,
    _finalize_waiting_cancelled as _shared_finalize_waiting_cancelled,
    _finalize_waiting_failed as _shared_finalize_waiting_failed,
    _format_close_fraction_text,
    _format_price,
    _format_qty,
    _format_settle_close_qty_text,
    _format_trigger_symbol,
    _get_total_open_position_qty,
    _has_real_child_fill,
    _is_cancelled_by_request as _shared_is_cancelled_by_request,
    _is_post_only_reject_error,
    _normalize_condition_mode,
    _normalize_distribution,
    _normalize_execution_identity,
    _normalize_grid_type,
    _normalize_price,
    _now_text,
    _poll_terminal_grid_orders as _shared_poll_terminal_grid_orders,
    _resolve_final_progress_reason_prefix,
    _resolve_final_status_by_position as _shared_resolve_final_status_by_position,
    _resolve_settling_reason_prefix,
    _seed_grid_orders as _shared_seed_grid_orders,
    _split_symbol,
    _to_float,
    _to_int,
)
from plans.grid_runtime_intervals import (
    _activate_deferred_directional_intervals as _shared_activate_deferred_directional_intervals,
    _allocate_startup_fill,
    _apply_close_fill,
    _apply_mass_close_fill,
    _apply_open_fill,
    _build_desired_order,
    _build_line_prices,
    _build_runtime,
    _compute_create_initial_qty_text,
    _defer_directional_entry,
    _get_startup_interval_indices,
    _prepare_directional_activation_markers,
)
from exchanges.fill_confirmation import FillEvidenceError, unknown_order
from exchanges.order_outcome import is_confirmed_rejection
from plans.terminal_control import TERMINAL_STATUSES, finish_plan
from plans.grid02_prediction_market_semantics import (
    Grid02PredictionMarketAdapter,
    convert_grid02_semantic_order_to_actual,
    is_prediction_market_grid02,
    normalize_grid02_pm_account,
    normalize_grid02_pm_outcome,
    normalize_grid02_pm_provider,
    normalize_grid02_pm_price_range,
    resolve_grid02_prediction_market_context,
)
from strategies.builtin_activation_control import consume_skip_builtin_activation
from strategies.pm_shared import pm_apply_activation_price_type, pm_get_activation_price_type
from main_modules.module_history_direction_codes import prediction_direction


GRID02_PM_MAKER_MIN_SIZE = 5.0
GRID02_PM_CREATE_MARKET_MIN_NOTIONAL_RETRY_STEP = 0.01
GRID02_PM_CREATE_MARKET_MIN_NOTIONAL_RETRY_MAX_EXTRA = 0.1
GRID02_PM_CREATE_MARKET_EXTRA_CLOSE_MAX_RETRIES = 10
GRID02_PM_PO_SAME_PRICE_RETRIES = 5
GRID02_PM_PO_REPRICE_MAX_TICKS = 10
GRID02_PM_PO_SAME_PRICE_WINDOW_SECONDS = 5.0


def can_skip_builtin_activation(task: Dict[str, Any], tasks_db: Dict[str, Any]) -> tuple[bool, str]:
    if str(task.get("status") or "").upper() != "WAITING":
        return False, fi18n('ui.backend.text.plan_both_scaled_can_skip_builtin_activation_001')
    params = task.get("params", {}) or {}
    has_price = _to_float(params.get("triggerPrice") or params.get("trigger_price"), 0.0) > 0
    if has_price:
        return True, fi18n('ui.backend.text.plan_both_scaled_can_skip_builtin_activation_002')
    return False, fi18n('ui.backend.text.plan_both_scaled_can_skip_builtin_activation_003')


def _grid02_log_tag(task_id: str) -> str:
    return f"GRID02-{str(task_id or '')}"


def _log(task_id: str, message: str):
    dlog(_grid02_log_tag(task_id), message)


def _to_decimal(value: Any, default: str = "0") -> Decimal:
    try:
        if value is None:
            return Decimal(default)
        text = str(value).strip()
        if not text:
            return Decimal(default)
        return Decimal(text)
    except (InvalidOperation, ValueError, TypeError):
        return Decimal(default)


def _normalize_create_behavior(raw: Any) -> str:
    value = str(raw or "").strip().upper()
    return value if value in {"NONE", "MARKET"} else "NONE"


def _normalize_execution_method(raw: Any) -> str:
    return "MARKET"


def _normalize_terminate_behavior(raw: Any) -> str:
    value = str(raw or "").strip().upper()
    if value in {"KEEP_POSITION", "MARKET_CLOSE_ALL"}:
        return value
    return "KEEP_POSITION"


def _resolve_execution_method_text(execution_method: str) -> str:
    return fi18n('ui.backend.text.market_order_style')


def _resolve_runtime_control_config(ctx: Dict[str, Any]) -> Dict[str, Any]:
    task = ctx.get("task") if isinstance(ctx, dict) else None
    params = task.get("params") if isinstance(task, dict) else None
    if not isinstance(params, dict):
        return {
            "take_profit_mode": "NONE",
            "take_profit_value": 0.0,
            "take_profit_execution": "MARKET",
            "stop_loss_mode": "NONE",
            "stop_loss_value": 0.0,
            "stop_loss_execution": "MARKET",
            "terminate_behavior": "KEEP_POSITION",
        }

    take_profit_value = _to_float(
        params.get("takeProfitValue") or params.get("take_profit_value"),
        0.0,
    )
    take_profit_mode = _normalize_condition_mode(
        params.get("takeProfitMode") or params.get("take_profit_mode"),
        ["NONE", "PRICE", "PROFIT", "ROI"],
    )
    if take_profit_value <= 0:
        take_profit_mode = "NONE"

    stop_loss_value = _to_float(
        params.get("stopLossValue") or params.get("stop_loss_value"),
        0.0,
    )
    stop_loss_mode = _normalize_condition_mode(
        params.get("stopLossMode") or params.get("stop_loss_mode"),
        ["NONE", "PRICE", "LOSS", "ROI"],
    )
    if stop_loss_value <= 0:
        stop_loss_mode = "NONE"

    terminate_behavior = _normalize_terminate_behavior(
        params.get("terminateBehavior") or params.get("terminate_behavior")
    )
    return {
        "take_profit_mode": take_profit_mode,
        "take_profit_value": take_profit_value,
        "take_profit_execution": "MARKET",
        "stop_loss_mode": stop_loss_mode,
        "stop_loss_value": stop_loss_value,
        "stop_loss_execution": "MARKET",
        "terminate_behavior": terminate_behavior,
    }


def _floor_to_step(value: float, step: Any) -> float:
    numeric = _to_float(value, 0.0)
    step_value = _to_float(step, 0.0)
    if numeric <= 0:
        return 0.0
    if step_value <= 0:
        return numeric
    steps = int((numeric + EPSILON) / step_value)
    return _normalize_price(steps * step_value)


def _ceil_to_step(value: float, step: Any) -> float:
    numeric = _to_float(value, 0.0)
    step_value = _to_float(step, 0.0)
    if numeric <= 0:
        return 0.0
    if step_value <= 0:
        return _normalize_price(numeric)
    steps = math.ceil(max(numeric - EPSILON, 0.0) / step_value)
    return _normalize_price(steps * step_value)


def _ceil_to_decimals(value: float, decimals: int) -> float:
    numeric = _to_float(value, 0.0)
    if numeric <= 0:
        return 0.0
    factor = 10 ** max(int(decimals), 0)
    return _normalize_price(math.ceil(numeric * factor - EPSILON) / factor)


def _resolve_pm_open_fund_price(axis_price: float, family_side: str) -> float:
    if axis_price <= 0:
        return 0.0
    if str(family_side or "").upper() == "SHORT":
        return max(0.0, _normalize_price(1.0 - axis_price))
    return axis_price


def _compute_pm_open_fund_sum(line_prices: List[float], grid_type: str) -> float:
    if len(line_prices) < 2:
        return 0.0

    normalized_type = str(grid_type or "").upper()
    if normalized_type == "LONG":
        return sum(_resolve_pm_open_fund_price(price, "LONG") for price in line_prices[:-1])
    if normalized_type == "SHORT":
        return sum(_resolve_pm_open_fund_price(price, "SHORT") for price in line_prices[1:])
    if normalized_type != "NEUTRAL":
        return 0.0

    max_fund_sum = 0.0
    for empty_index in range(len(line_prices)):
        fund_sum = 0.0
        for interval_index in range(len(line_prices) - 1):
            if interval_index < empty_index:
                fund_sum += _resolve_pm_open_fund_price(line_prices[interval_index], "LONG")
            else:
                fund_sum += _resolve_pm_open_fund_price(line_prices[interval_index + 1], "SHORT")
        if fund_sum > max_fund_sum:
            max_fund_sum = fund_sum
    return max_fund_sum


def _iter_pm_open_fund_price_groups(line_prices: List[float], grid_type: str) -> List[List[float]]:
    if len(line_prices) < 2:
        return []

    normalized_type = str(grid_type or "").upper()
    if normalized_type == "LONG":
        return [[_resolve_pm_open_fund_price(price, "LONG") for price in line_prices[:-1]]]
    if normalized_type == "SHORT":
        return [[_resolve_pm_open_fund_price(price, "SHORT") for price in line_prices[1:]]]
    if normalized_type != "NEUTRAL":
        return []

    groups: List[List[float]] = []
    for empty_index in range(len(line_prices)):
        group: List[float] = []
        for interval_index in range(len(line_prices) - 1):
            if interval_index < empty_index:
                group.append(_resolve_pm_open_fund_price(line_prices[interval_index], "LONG"))
            else:
                group.append(_resolve_pm_open_fund_price(line_prices[interval_index + 1], "SHORT"))
        groups.append(group)
    return groups


def _compute_pm_market_rule_requirement(
    line_prices: List[float],
    grid_type: str,
    *,
    step_size: Any,
    min_size: float,
    min_notional: float,
) -> Dict[str, float]:
    step_value = _to_float(step_size, 0.0)
    min_size_value = _to_float(min_size, 0.0)
    min_notional_value = _to_float(min_notional, 0.0)
    best = {
        "open_fund_sum": 0.0,
        "required_per_order_qty": 0.0,
        "minimum_investment": 0.0,
    }

    for raw_group in _iter_pm_open_fund_price_groups(line_prices, grid_type):
        group = [price for price in raw_group if price > EPSILON]
        if not group:
            continue
        required_qty = step_value if step_value > 0 else 0.0
        if min_size_value > 0:
            required_qty = max(required_qty, _ceil_to_step(min_size_value, step_value))
        if min_notional_value > 0:
            for fund_price in group:
                required_qty = max(required_qty, _ceil_to_step(min_notional_value / fund_price, step_value))

        open_fund_sum = sum(group)
        minimum_investment = required_qty * open_fund_sum if required_qty > 0 else 0.0
        if (
            minimum_investment > best["minimum_investment"] + EPSILON
            or (
                abs(minimum_investment - best["minimum_investment"]) <= EPSILON
                and required_qty > best["required_per_order_qty"] + EPSILON
            )
            or (
                abs(minimum_investment - best["minimum_investment"]) <= EPSILON
                and abs(required_qty - best["required_per_order_qty"]) <= EPSILON
                and open_fund_sum > best["open_fund_sum"] + EPSILON
            )
        ):
            best = {
                "open_fund_sum": open_fund_sum,
                "required_per_order_qty": _normalize_price(required_qty),
                "minimum_investment": minimum_investment,
            }

    return best


def _is_pm_market_buy_amount_below_min_error(exc: Exception) -> bool:
    keys = frontend_i18n_keys(exc)
    if any(key.startswith("ui.backend.text.pm_market_buy_amount_below_min") for key in keys):
        return True
    if keys & {
        "ui.backend.text.provider_format_polymarket_min_market_buy_amount_error_001",
        "ui.backend.text.provider_format_polymarket_min_market_buy_amount_error_002",
        "ui.backend.text.plan_both_grid02_execute_create_market_order_with_min_notional_retry_004",
    }:
        return True
    combined_text = frontend_i18n_error_text(exc).strip().lower()
    if not combined_text:
        return False
    if "pm_market_buy_amount_below_min" in combined_text:
        return True
    if "invalid amount for a marketable buy order" in combined_text and "min size" in combined_text:
        return True
    return "marketable buy order" in combined_text and "min size" in combined_text


def _append_fallback_record(
    stats: Dict[str, Any],
    *,
    reason_text: str,
    action_text: str,
    qty_coin: float,
    base_coin: str,
    grid_price: float,
    record_type: str = "",
    nominal_side: str = "",
    nominal_action: str = "",
    nominal_label: str = "",
) -> str:
    records = stats.setdefault("fallback_records", [])
    record_id = f"fb_{int(datetime.now().timestamp() * 1000)}_{len(records)}"
    records.insert(
        0,
        {
            "record_id": record_id,
            "time": _now_text(),
            "reason": reason_text,
            "action": action_text,
            "qty_text": _format_qty(qty_coin, base_coin),
            "grid_price_text": _format_price(grid_price),
            "grid_price": float(grid_price),
            "actual_price_text": "--",
            "actual_price": 0.0,
            "actual_identity": fi18n('ui.backend.text.plan_both_grid01_append_fallback_record_001'),
            "actual_order_price": 0.0,
            "effective_axis_price": float(grid_price),
            "price_offset_ticks": 0,
            "price_offset_cents": 0.0,
            "show_price_offset": False,
            "record_type": str(record_type or ""),
            "nominal_side": str(nominal_side or ""),
            "nominal_action": str(nominal_action or ""),
            "nominal_label": str(nominal_label or ""),
            "actual_side": "",
            "actual_outcome": "",
            "status": "PENDING",
        },
    )
    if len(records) > 20:
        del records[20:]
    return record_id


def _update_fallback_record(
    stats: Dict[str, Any],
    record_id: str,
    *,
    actual_price_text: Optional[str] = None,
    actual_price: Optional[float] = None,
    actual_identity: Optional[str] = None,
    actual_order_price: Optional[float] = None,
    effective_axis_price: Optional[float] = None,
    price_offset_ticks: Optional[int] = None,
    price_offset_cents: Optional[float] = None,
    actual_side: Optional[str] = None,
    actual_outcome: Optional[str] = None,
    show_price_offset: Optional[bool] = None,
    status: Optional[str] = None,
) -> None:
    if not record_id:
        return
    records = stats.get("fallback_records")
    if not isinstance(records, list):
        return
    for record in records:
        if not isinstance(record, dict):
            continue
        if str(record.get("record_id") or "") != str(record_id):
            continue
        if actual_price_text is not None:
            record["actual_price_text"] = actual_price_text
        if actual_price is not None:
            record["actual_price"] = float(actual_price)
        if actual_identity is not None:
            record["actual_identity"] = actual_identity
        if actual_order_price is not None:
            record["actual_order_price"] = float(actual_order_price)
        if effective_axis_price is not None:
            record["effective_axis_price"] = float(effective_axis_price)
        if price_offset_ticks is not None:
            record["price_offset_ticks"] = int(price_offset_ticks)
        if price_offset_cents is not None:
            record["price_offset_cents"] = float(price_offset_cents)
        if actual_side is not None:
            record["actual_side"] = str(actual_side or "")
        if actual_outcome is not None:
            record["actual_outcome"] = str(actual_outcome or "")
        if show_price_offset is not None:
            record["show_price_offset"] = bool(show_price_offset)
        if status is not None:
            record["status"] = status
        return


def _pm_order_conversion(ctx: Dict[str, Any], desired: Dict[str, Any]) -> Dict[str, Any]:
    pm_context = ctx.get("pm_context")
    if pm_context is None:
        raise Exception(fi18n('ui.backend.text.plan_both_grid02_pm_order_conversion_001'))
    return convert_grid02_semantic_order_to_actual(pm_context, desired)


def _pm_axis_from_actual_price(conversion: Dict[str, Any], actual_price: Decimal) -> Decimal:
    position_side = str(conversion.get("position_side") or "").strip().upper()
    if position_side == "SHORT":
        return Decimal("1") - actual_price
    return actual_price


def _prepare_pm_post_only_attempt_desired(
    ctx: Dict[str, Any],
    desired: Dict[str, Any],
    *,
    extra_offset_ticks: int,
) -> Optional[Dict[str, Any]]:
    conversion = _pm_order_conversion(ctx, desired)
    tick = _to_decimal(conversion.get("tick_size") or ctx.get("tick_size"), "0.01")
    if tick <= Decimal("0"):
        raise Exception(fi18n('ui.backend.text.plan_both_grid02_prepare_pm_post_only_attempt_desired_001'))

    base_actual_price = _to_decimal(conversion.get("actual_price"), "0")
    if base_actual_price <= Decimal("0") or base_actual_price >= Decimal("1"):
        return None

    actual_side = str(conversion.get("actual_side") or "").strip().upper()
    direction = Decimal("-1") if actual_side == "BUY" else Decimal("1")
    target_actual_price = base_actual_price + (Decimal(int(extra_offset_ticks)) * tick * direction)
    if target_actual_price <= Decimal("0") or target_actual_price >= Decimal("1"):
        return None

    target_axis_price = _pm_axis_from_actual_price(conversion, target_actual_price)
    if target_axis_price <= Decimal("0") or target_axis_price >= Decimal("1"):
        return None

    original_axis_price = _to_decimal(
        desired.get("pm_original_axis_price")
        or desired.get("grid_price")
        or desired.get("price"),
        "0",
    )
    base_offset_ticks = _to_int(desired.get("pm_price_offset_ticks"), 0)
    total_offset_ticks = max(0, base_offset_ticks + int(extra_offset_ticks))
    if total_offset_ticks > GRID02_PM_PO_REPRICE_MAX_TICKS:
        return None
    offset_cents = Decimal(total_offset_ticks) * tick * Decimal("100")

    attempt_desired = dict(desired)
    attempt_desired["price"] = float(target_axis_price)
    attempt_desired["pm_original_axis_price"] = float(original_axis_price)
    attempt_desired["pm_effective_axis_price"] = float(target_axis_price)
    attempt_desired["pm_price_offset_ticks"] = total_offset_ticks
    attempt_desired["pm_price_offset_cents"] = float(abs(offset_cents))
    attempt_desired["pm_actual_price"] = float(target_actual_price)
    attempt_desired["pm_actual_side"] = actual_side
    attempt_desired["pm_actual_outcome"] = str(conversion.get("actual_outcome") or "")
    return attempt_desired


def _update_pm_post_only_record_from_desired(
    ctx: Dict[str, Any],
    record_id: str,
    desired: Dict[str, Any],
    *,
    actual_identity: str,
    status: str,
) -> None:
    if not record_id:
        return
    _update_fallback_record(
        ctx["stats"],
        record_id,
        actual_price_text=_format_price(_to_float(desired.get("pm_effective_axis_price"), _to_float(desired.get("price"), 0.0))),
        actual_price=_to_float(desired.get("pm_effective_axis_price"), _to_float(desired.get("price"), 0.0)),
        actual_order_price=_to_float(desired.get("pm_actual_price"), 0.0),
        effective_axis_price=_to_float(desired.get("pm_effective_axis_price"), _to_float(desired.get("price"), 0.0)),
        price_offset_ticks=_to_int(desired.get("pm_price_offset_ticks"), 0),
        price_offset_cents=_to_float(desired.get("pm_price_offset_cents"), 0.0),
        actual_side=str(desired.get("pm_actual_side") or ""),
        actual_outcome=str(desired.get("pm_actual_outcome") or ""),
        actual_identity=actual_identity,
        show_price_offset=True,
        status=status,
    )


def _update_pm_post_only_record_from_order(
    ctx: Dict[str, Any],
    record_id: str,
    order_meta: Dict[str, Any],
    *,
    status: str,
) -> None:
    if not record_id:
        return
    effective_axis_price = _to_float(
        order_meta.get("effective_axis_price"),
        _to_float(order_meta.get("price"), 0.0),
    )
    _update_fallback_record(
        ctx["stats"],
        record_id,
        actual_price_text=_format_price(effective_axis_price),
        actual_price=effective_axis_price,
        actual_order_price=_to_float(order_meta.get("actual_price"), 0.0),
        effective_axis_price=effective_axis_price,
        price_offset_ticks=_to_int(order_meta.get("price_offset_ticks"), 0),
        price_offset_cents=_to_float(order_meta.get("price_offset_cents"), 0.0),
        actual_side=str(order_meta.get("actual_side") or ""),
        actual_outcome=str(order_meta.get("actual_outcome") or ""),
        actual_identity=str(order_meta.get("execution_identity") or "maker"),
        show_price_offset=True,
        status=status,
    )


async def _submit_pm_post_only_reprice(
    ctx: Dict[str, Any],
    interval: Dict[str, Any],
    desired: Dict[str, Any],
    *,
    reason_text: str,
    initial_error: Optional[Exception] = None,
) -> None:
    original_axis_price = _to_float(
        desired.get("pm_original_axis_price")
        or desired.get("grid_price")
        or desired.get("price"),
        0.0,
    )
    base_desired = dict(desired)
    base_desired["pm_original_axis_price"] = original_axis_price
    base_desired["pm_price_offset_ticks"] = _to_int(desired.get("pm_price_offset_ticks"), 0)
    base_desired["pm_price_offset_cents"] = _to_float(desired.get("pm_price_offset_cents"), 0.0)

    fallback_record_id = _append_fallback_record(
        ctx["stats"],
        reason_text=reason_text,
        action_text=fi18n('ui.backend.text.plan_both_grid02_submit_pm_post_only_reprice_001'),
        qty_coin=_to_float(desired.get("qty_coin"), 0.0),
        base_coin=ctx["base_coin"],
        grid_price=original_axis_price,
        record_type="PM_POST_ONLY_REPRICE",
        nominal_side=str(desired.get("side") or ""),
        nominal_action=str(desired.get("action") or ""),
        nominal_label=str(desired.get("label") or ""),
    )

    last_error: Optional[Exception] = initial_error
    retry_delay = GRID02_PM_PO_SAME_PRICE_WINDOW_SECONDS / max(GRID02_PM_PO_SAME_PRICE_RETRIES, 1)

    for attempt_index in range(1, GRID02_PM_PO_SAME_PRICE_RETRIES + 1):
        attempt_desired = _prepare_pm_post_only_attempt_desired(ctx, base_desired, extra_offset_ticks=0)
        if attempt_desired is None:
            break
        _update_pm_post_only_record_from_desired(
            ctx,
            fallback_record_id,
            attempt_desired,
            actual_identity=fi18n('ui.backend.text.plan_both_grid02_submit_pm_post_only_reprice_002'),
            status="PENDING",
        )
        try:
            order_meta = await _submit_interval_order(
                ctx,
                interval,
                attempt_desired,
                post_only=True,
                time_in_force="GTC",
                execution_identity="maker",
                fallback_record_id=fallback_record_id,
            )
            _update_pm_post_only_record_from_order(ctx, fallback_record_id, order_meta, status="PENDING")
            _log(
                ctx["task_id"],
                log_message(
                    'plans_plan_both_grid02.submit_pm_post_only_reprice_02',
                    f"{attempt_desired.get('label') or '--'}",
                    f"{attempt_index}",
                ),
            )
            return
        except Exception as exc:
            if not _is_post_only_reject_error(exc):
                _update_fallback_record(ctx["stats"], fallback_record_id, actual_identity=fi18n('ui.backend.text.plan_both_grid02_submit_pm_post_only_reprice_004'), status="FAILED")
                raise
            last_error = exc
            if attempt_index < GRID02_PM_PO_SAME_PRICE_RETRIES:
                await asyncio.sleep(retry_delay)

    for offset_ticks in range(1, GRID02_PM_PO_REPRICE_MAX_TICKS + 1):
        attempt_desired = _prepare_pm_post_only_attempt_desired(
            ctx,
            base_desired,
            extra_offset_ticks=offset_ticks,
        )
        if attempt_desired is None:
            break
        _update_pm_post_only_record_from_desired(
            ctx,
            fallback_record_id,
            attempt_desired,
            actual_identity=fi18n('ui.backend.text.plan_both_grid02_submit_pm_post_only_reprice_005'),
            status="PENDING",
        )
        try:
            order_meta = await _submit_interval_order(
                ctx,
                interval,
                attempt_desired,
                post_only=True,
                time_in_force="GTC",
                execution_identity="maker",
                fallback_record_id=fallback_record_id,
            )
            _update_pm_post_only_record_from_order(ctx, fallback_record_id, order_meta, status="PENDING")
            _log(
                ctx["task_id"],
                log_message(
                    'plans_plan_both_grid02.submit_pm_post_only_reprice_01',
                    f"{attempt_desired.get('label') or '--'}",
                    f"{_to_float(attempt_desired.get('pm_price_offset_cents'), 0.0):g}",
                ),
            )
            return
        except Exception as exc:
            if not _is_post_only_reject_error(exc):
                _update_fallback_record(ctx["stats"], fallback_record_id, actual_identity=fi18n('ui.backend.text.plan_both_grid02_submit_pm_post_only_reprice_007'), status="FAILED")
                raise
            last_error = exc

    _update_fallback_record(ctx["stats"], fallback_record_id, actual_identity=fi18n('ui.backend.text.plan_both_grid02_submit_pm_post_only_reprice_007'), status="FAILED")
    raise Exception(fi18n('ui.backend.text.plan_both_grid02_submit_pm_post_only_reprice_009', {'p0': str(last_error or fi18n('ui.backend.text.plan_both_grid02_submit_pm_post_only_reprice_008'))}))


async def _submit_hl_post_only_gtc_fallback(
    ctx: Dict[str, Any],
    interval: Dict[str, Any],
    desired: Dict[str, Any],
    *,
    reason_text: str,
    initial_error: Optional[Exception] = None,
) -> None:
    fallback_record_id = _append_fallback_record(
        ctx["stats"],
        reason_text=reason_text,
        action_text=fi18n('ui.backend.text.plan_both_grid01_place_interval_order_002'),
        qty_coin=_to_float(desired.get("qty_coin"), 0.0),
        base_coin=ctx["base_coin"],
        grid_price=_to_float(desired.get("price"), 0.0),
        record_type="HL_POST_ONLY_GTC_FALLBACK",
        nominal_side=str(desired.get("side") or ""),
        nominal_action=str(desired.get("action") or ""),
        nominal_label=str(desired.get("label") or ""),
    )
    try:
        await _submit_interval_order(
            ctx,
            interval,
            desired,
            post_only=False,
            time_in_force="GTC",
            execution_identity="taker",
            fallback_record_id=fallback_record_id,
        )
        _log(
            ctx["task_id"],
            log_message(
                'plans_plan_both_grid02.submit_hl_post_only_gtc_fallback_01',
                f"{desired.get('label') or '--'}",
                f"{_format_qty(_to_float(desired.get('qty_coin'), 0.0), ctx['base_coin'])}",
                f"{_format_price(_to_float(desired.get('price'), 0.0))}",
            ),
        )
        return
    except Exception as fallback_exc:
        _update_fallback_record(
            ctx["stats"],
            fallback_record_id,
            actual_identity=fi18n('ui.backend.text.plan_both_grid01_place_interval_order_004'),
            status="FAILED",
        )
        prefix = str(initial_error or reason_text or fi18n('ui.backend.text.plan_both_grid01_place_interval_order_001'))
        raise Exception(fi18n('ui.backend.text.plan_both_grid01_place_interval_order_005', {'p0': str(prefix), 'p1': str(fallback_exc)})) from fallback_exc


async def _submit_post_only_fallback(
    ctx: Dict[str, Any],
    interval: Dict[str, Any],
    desired: Dict[str, Any],
    *,
    reason_text: str,
    initial_error: Optional[Exception] = None,
) -> None:
    provider_id = str(ctx.get("exchange") or "").strip().lower()
    if provider_id == "hyperliquid":
        await _submit_hl_post_only_gtc_fallback(
            ctx,
            interval,
            desired,
            reason_text=reason_text,
            initial_error=initial_error,
        )
        return

    if provider_id == "polymarket":
        await _submit_pm_post_only_reprice(
            ctx,
            interval,
            desired,
            reason_text=reason_text,
            initial_error=initial_error,
        )
        return

    raise Exception(fi18n('ui.backend.text.plan_both_grid02_submit_post_only_fallback_001', {'p0': str(provider_id or '--')}))


def _sync_fallback_record_from_terminal(
    stats: Dict[str, Any],
    order_meta: Dict[str, Any],
    snapshot: Dict[str, Any],
) -> None:
    record_id = str(order_meta.get("fallback_record_id") or "").strip()
    if not record_id:
        return
    status = str(snapshot.get("status") or "").upper()
    avg_price = _to_float(snapshot.get("avg_price"), 0.0)
    actual_price_text = _format_price(avg_price) if avg_price > 0 else "--"
    if status == "FILLED":
        _update_fallback_record(
            stats,
            record_id,
            actual_price_text=actual_price_text,
            actual_price=avg_price,
            actual_identity=_extract_execution_identity(snapshot, order_meta) or str(order_meta.get("execution_identity") or "taker"),
            status="FILLED",
        )
        return
    if status in {"CANCELLED", "FAILED"}:
        _update_fallback_record(
            stats,
            record_id,
            actual_price_text=actual_price_text,
            actual_price=avg_price,
            actual_identity=fi18n('ui.backend.text.not_filled'),
            status=status,
        )


def _log_grid_fill(ctx: Dict[str, Any], order_meta: Dict[str, Any], snapshot: Dict[str, Any]) -> None:
    filled_coin = _to_float(snapshot.get("filled_coin"), 0.0)
    avg_price = _to_float(snapshot.get("avg_price"), 0.0)
    if filled_coin <= EPSILON or avg_price <= 0:
        return

    interval_index = _to_int(order_meta.get("interval_index"), -1)
    interval_text = log_message('plans_plan_both_grid02.log_grid_fill_02', f"{interval_index}") if interval_index >= 0 else ""
    label = str(order_meta.get("label") or "--")
    qty_text = _format_qty(filled_coin, ctx["base_coin"])
    price_text = _format_price(avg_price)
    _log(ctx["task_id"], log_message(
        'plans_plan_both_grid02.log_grid_fill_01',
        f"{interval_text}",
        f"{label}",
        f"{qty_text}",
        f"{price_text}",
    ))


def _ensure_stats(task: Dict[str, Any]) -> Dict[str, Any]:
    stats = task.get("realtime_stats")
    if not isinstance(stats, dict):
        stats = {}
        task["realtime_stats"] = stats
    stats.setdefault("paired_count", 0)
    stats.setdefault("unpaired_pnl", 0.0)
    stats.setdefault("paired_profit", 0.0)
    stats.setdefault("pnl_amount", 0.0)
    stats.setdefault("return_rate", 0.0)
    stats.setdefault("current_position_qty", 0.0)
    stats.setdefault("current_long_position_qty", 0.0)
    stats.setdefault("current_short_position_qty", 0.0)
    stats.setdefault("current_position_total_qty", 0.0)
    stats.setdefault("full_position_qty", 0.0)
    stats.setdefault("current_position_ratio_pct", 0.0)
    stats.setdefault("current_position_total_ratio_pct", 0.0)
    stats.setdefault("current_long_position_ratio_pct", 0.0)
    stats.setdefault("current_short_position_ratio_pct", 0.0)
    stats.setdefault("current_price", 0.0)
    stats.setdefault("buy_orders", [])
    stats.setdefault("sell_orders", [])
    stats.setdefault("fallback_records", [])
    stats.setdefault("create_initial_qty_text", fi18n('ui.backend.text.module_api_accounts_layout_rows_log_text_003'))
    return stats


def _refresh_derived_stats(stats: Dict[str, Any], investment_amount: float) -> None:
    paired_profit = _to_float(stats.get("paired_profit"), 0.0)
    unpaired_pnl = _to_float(stats.get("unpaired_pnl"), 0.0)

    pnl_amount = paired_profit + unpaired_pnl
    stats["pnl_amount"] = round(pnl_amount, 12)

    if investment_amount > 0:
        return_rate = (pnl_amount / investment_amount) * 100.0
    else:
        return_rate = 0.0
    stats["return_rate"] = round(return_rate, 12)


def _resolve_neutral_family_full_position_qty(
    runtime: Dict[str, Any],
    per_order_qty: float,
) -> Tuple[float, float]:
    if per_order_qty <= EPSILON:
        return 0.0, 0.0

    if str(runtime.get("grid_type") or "").upper() != "NEUTRAL":
        return 0.0, 0.0

    long_family_count = 0
    short_family_count = 0
    for interval in runtime.get("intervals") or []:
        family_side = str(interval.get("family_side") or "").upper()
        if family_side == "LONG":
            long_family_count += 1
        elif family_side == "SHORT":
            short_family_count += 1

    return (
        round(per_order_qty * long_family_count, 12),
        round(per_order_qty * short_family_count, 12),
    )


def _resolve_full_position_qty(
    runtime: Dict[str, Any],
    per_order_qty: float,
    current_position_qty: float,
) -> float:
    if per_order_qty <= EPSILON:
        return 0.0

    intervals = runtime.get("intervals") or []
    grid_type = str(runtime.get("grid_type") or "").upper()

    if grid_type in {"LONG", "SHORT"}:
        return round(per_order_qty * len(intervals), 12)

    if grid_type != "NEUTRAL":
        return 0.0

    long_full_qty, short_full_qty = _resolve_neutral_family_full_position_qty(
        runtime,
        per_order_qty,
    )

    if current_position_qty > EPSILON:
        return long_full_qty
    if current_position_qty < -EPSILON:
        return short_full_qty
    return max(long_full_qty, short_full_qty)


def _resolve_history_process_direction(side: Any, outcome: Any) -> str:
    return prediction_direction(side, outcome)


def _apply_grid_fill(
    runtime: Dict[str, Any],
    stats: Dict[str, Any],
    interval: Dict[str, Any],
    order_meta: Dict[str, Any],
    snapshot: Dict[str, Any],
) -> None:
    filled_coin = _to_float(snapshot.get("filled_coin"), 0.0)
    avg_price = _to_float(snapshot.get("avg_price"), 0.0)
    if filled_coin <= EPSILON:
        return
    runtime["has_real_child_fill"] = True

    side = str(order_meta.get("side") or "").upper()
    action = str(order_meta.get("action") or "").upper()
    position_side = str(order_meta.get("position_side") or "").upper()
    actual_side = str(order_meta.get("actual_side") or side).upper()
    actual_outcome = str(order_meta.get("actual_outcome") or order_meta.get("outcome") or "").upper()
    _append_history_process_fill(
        stats,
        direction=_resolve_history_process_direction(actual_side, actual_outcome),
        filled_coin=filled_coin,
        avg_price=avg_price,
    )

    if action == "OPEN":
        _apply_open_fill(interval, position_side=position_side, filled_coin=filled_coin, avg_price=avg_price)
        interval["entry_source"] = str(order_meta.get("label") or "")
    else:
        _apply_close_fill(stats, interval, filled_coin, avg_price)

    if runtime["grid_type"] == "NEUTRAL":
        if side == "BUY":
            runtime["empty_index"] = interval["index"]
        elif side == "SELL":
            runtime["empty_index"] = interval["index"] + 1


def _rebuild_order_book(ctx: Dict[str, Any]) -> None:
    stats, runtime = ctx["stats"], ctx["runtime"]
    signature = []
    for interval in runtime["intervals"]:
        order = interval.get("active_order")
        if not isinstance(order, dict):
            continue
        grid_price = _to_float(order.get("grid_price") or order.get("price"), 0.0)
        signature.append((
            str(order.get("side") or "").upper(), grid_price,
            _to_float(order.get("effective_axis_price"), grid_price),
            bool(order.get("has_price_offset")), _to_int(order.get("price_offset_ticks"), 0),
            _to_float(order.get("price_offset_cents"), 0.0), str(order.get("label") or "--"),
            str(order.get("nominal_side") or order.get("side") or ""),
            str(order.get("nominal_action") or order.get("action") or ""),
            str(order.get("nominal_label") or order.get("label") or "--"),
            str(order.get("position_side") or ""), str(order.get("actual_side") or ""),
            str(order.get("actual_outcome") or ""), _to_float(order.get("actual_price"), 0.0),
            str(order.get("actual_token_id") or ""), str(order.get("order_id") or ""),
        ))
    signature = tuple(signature)
    cached = ctx.get("_order_book_view_cache")
    if (cached is not None and cached[0] == signature
            and stats.get("buy_orders") is cached[1] and stats.get("sell_orders") is cached[2]):
        return
    buy_orders: List[Dict[str, Any]] = []
    sell_orders: List[Dict[str, Any]] = []
    for (side, grid_price, effective_axis_price, has_price_offset, price_offset_ticks,
         price_offset_cents, label, nominal_side, nominal_action, nominal_label,
         position_side, actual_side, actual_outcome, actual_price, actual_token_id, order_id) in signature:
        item = {
            "price": _format_price(grid_price),
            "price_value": grid_price,
            "grid_price": grid_price,
            "effective_axis_price": effective_axis_price,
            "has_price_offset": has_price_offset,
            "price_offset_ticks": price_offset_ticks,
            "price_offset_cents": price_offset_cents,
            "action": label,
            "nominal_side": nominal_side,
            "nominal_action": nominal_action,
            "nominal_label": nominal_label,
            "position_side": position_side,
            "actual_side": actual_side,
            "actual_outcome": actual_outcome,
            "actual_price": actual_price,
            "actual_token_id": actual_token_id,
            "order_id": order_id,
        }
        if side == "BUY":
            buy_orders.append(item)
        elif side == "SELL":
            sell_orders.append(item)
    buy_orders.sort(key=lambda item: _to_float(item["price_value"], 0.0), reverse=True)
    sell_orders.sort(key=lambda item: _to_float(item["price_value"], 0.0))
    stats["buy_orders"] = buy_orders
    stats["sell_orders"] = sell_orders
    ctx["_order_book_view_cache"] = (signature, buy_orders, sell_orders)


def _refresh_runtime_stats(ctx: Dict[str, Any], current_price: float) -> None:
    stats = ctx["stats"]
    runtime = ctx["runtime"]
    stats["current_price"] = current_price

    net_qty = 0.0
    long_position_qty = 0.0
    short_position_qty = 0.0
    unrealized_pnl = 0.0
    for interval in runtime["intervals"]:
        qty_coin = _to_float(interval.get("qty_coin"), 0.0)
        if qty_coin <= EPSILON:
            continue
        state = str(interval.get("state") or "NONE").upper()
        entry_price = _to_float(interval.get("entry_price"), 0.0)
        if entry_price <= 0:
            continue
        if state == "LONG":
            long_position_qty += qty_coin
            net_qty += qty_coin
            unrealized_pnl += (current_price - entry_price) * qty_coin
        elif state == "SHORT":
            short_position_qty += qty_coin
            net_qty -= qty_coin
            unrealized_pnl += (entry_price - current_price) * qty_coin

    total_position_qty = long_position_qty + short_position_qty
    stats["current_position_qty"] = round(net_qty, 12)
    stats["current_long_position_qty"] = round(long_position_qty, 12)
    stats["current_short_position_qty"] = round(short_position_qty, 12)
    stats["current_position_total_qty"] = round(total_position_qty, 12)
    per_order_qty = _to_float(ctx.get("per_order_qty"), 0.0)
    full_position_qty = _resolve_full_position_qty(runtime, per_order_qty, net_qty)
    long_family_full_qty, short_family_full_qty = _resolve_neutral_family_full_position_qty(
        runtime,
        per_order_qty,
    )
    grid_type = str(runtime.get("grid_type") or "").upper()
    total_full_position_qty = (
        long_family_full_qty + short_family_full_qty
        if grid_type == "NEUTRAL"
        else full_position_qty
    )
    stats["full_position_qty"] = round(full_position_qty, 12)
    if full_position_qty > EPSILON:
        stats["current_position_ratio_pct"] = round((abs(net_qty) / full_position_qty) * 100.0, 12)
    else:
        stats["current_position_ratio_pct"] = 0.0
    stats["current_position_total_ratio_pct"] = (
        round((total_position_qty / total_full_position_qty) * 100.0, 12)
        if total_full_position_qty > EPSILON
        else 0.0
    )
    stats["current_long_position_ratio_pct"] = (
        round((long_position_qty / long_family_full_qty) * 100.0, 12)
        if long_family_full_qty > EPSILON
        else 0.0
    )
    stats["current_short_position_ratio_pct"] = (
        round((short_position_qty / short_family_full_qty) * 100.0, 12)
        if short_family_full_qty > EPSILON
        else 0.0
    )
    stats["unpaired_pnl"] = round(unrealized_pnl, 12)
    stats["create_initial_qty_text"] = _compute_create_initial_qty_text(
        runtime,
        ctx["create_behavior"],
        current_price,
        ctx["per_order_qty"],
        ctx["base_coin"],
    )
    _refresh_derived_stats(stats, ctx["investment_amount"])
    _rebuild_order_book(ctx)


async def _resolve_market_context(
    exchange: str,
    account: str,
    base_coin: str,
    quote_coin: str,
    *,
    market_type: str = "",
    selected_token_id: str = "",
    outcome_side: str = "",
    provider_id: str = "",
):
    if not is_prediction_market_grid02(exchange, market_type):
        raise Exception(fi18n('ui.backend.text.plan_both_grid02_resolve_market_context_001'))
    pm_ctx = await resolve_grid02_prediction_market_context(
        token_id=selected_token_id or base_coin,
        account_id=normalize_grid02_pm_account(account),
        outcome_side=normalize_grid02_pm_outcome(outcome_side),
        provider_id=provider_id or exchange,
    )
    adapter = Grid02PredictionMarketAdapter(pm_ctx)
    market_info = adapter.build_market_info()
    return adapter, pm_ctx.axis_token_id, pm_ctx.axis_token_id, market_info


async def _get_current_price(
    exchange: str,
    ws_symbol: str,
    full_symbol: str,
    adapter: Any,
    task_id: str,
    price_type: str = "MID",
    *,
    refresh: bool = False,
) -> float:
    price_type_text = "LAST" if str(price_type or "").strip().upper() == "LAST" else "MID"
    if price_type_text == "LAST":
        get_last_price = getattr(adapter, "get_last_price", None)
        if callable(get_last_price):
            try:
                last_price = _to_float(await get_last_price(full_symbol), 0.0)
            except Exception:
                last_price = 0.0
            if last_price > 0:
                return last_price
        return 0.0

    get_mid_price = getattr(adapter, "get_mid_price", None)
    if refresh:
        get_mid_price = getattr(adapter, "refresh_mid_price", get_mid_price)
    if callable(get_mid_price):
        try:
            mid_price = _to_float(await get_mid_price(full_symbol), 0.0)
        except Exception:
            mid_price = 0.0
        return mid_price if mid_price > 0 else 0.0
    return 0.0


def _build_waiting_progress(ctx: Dict[str, Any], current_price: float) -> Tuple[str, bool]:
    has_price_trigger = ctx["trigger_price"] > 0

    if has_price_trigger:
        progress = fi18n('ui.backend.text.plan_both_grid01_build_waiting_progress_001', {'p0': str(_format_trigger_symbol(ctx['trigger_condition'])), 'p1': str(_format_price(ctx['trigger_price'])), 'p2': str(_format_price(current_price))})
        if ctx["trigger_condition"] == ">=" and current_price >= ctx["trigger_price"] > 0:
            return progress, True
        if ctx["trigger_condition"] == "<=" and 0 < current_price <= ctx["trigger_price"]:
            return progress, True
        return progress, False

    return "", True


def _check_take_profit_stop_loss(
    ctx: Dict[str, Any], current_price: float, last_price: float, *, price_only: bool = False,
) -> Optional[Tuple[str, str]]:
    return _shared_check_take_profit_stop_loss(
        ctx,
        current_price,
        last_price,
        price_only=price_only,
        resolve_runtime_control_config=_resolve_runtime_control_config,
    )


async def _fetch_order_snapshot(
    ctx: Dict[str, Any], order_meta: Dict[str, Any], *, force_rest: bool = False,
) -> Dict[str, Any]:
    adapter = ctx["adapter"]

    ws_snapshot = await grid02_order_ws_hub.get_snapshot(ctx["task_id"], ctx, order_meta)
    rest_sync_generation = (ws_snapshot or {}).get("rest_sync_generation")
    if ws_snapshot and "status" in ws_snapshot:
        ws_result = {
            "status": str(ws_snapshot.get("status") or "UNKNOWN"),
            "avg_price": _to_float(ws_snapshot.get("avg_price"), 0.0),
            "filled_coin": _to_float(ws_snapshot.get("filled_coin"), 0.0),
            "quantity_reported": ws_snapshot.get("quantity_reported", True),
            "execution_identity": _normalize_execution_identity(ws_snapshot.get("execution_identity")),
            "raw_status": str(ws_snapshot.get("raw_status") or "").strip(),
            "terminal_reason": str(ws_snapshot.get("terminal_reason") or "").strip(),
            "source": str(ws_snapshot.get("source") or "WS").strip().upper(),
            "order_id": str(order_meta.get("order_id") or "").strip(),
        }
        ws_result = reconcile_grid_snapshot(order_meta, ws_result)
        if not force_rest and rest_sync_generation is None and not grid_terminal_fill_missing(ws_result):
            order_meta["poll_failures"] = 0
            return ws_result

    if hasattr(adapter, "fetch_grid_order_snapshot"):
        snapshot = await adapter.fetch_grid_order_snapshot(order_meta, _grid02_log_tag(ctx["task_id"]))
        snapshot = reconcile_grid_snapshot(order_meta, snapshot, rest_sync_generation=rest_sync_generation)
        if snapshot.get("status") == "POLL_ERROR":
            order_meta["poll_failures"] = _to_int(order_meta.get("poll_failures"), 0) + 1
        elif snapshot.get("status") != "UNKNOWN":
            order_meta["poll_failures"] = 0
        return snapshot

    order_meta["poll_failures"] = _to_int(order_meta.get("poll_failures"), 0) + 1
    return {"status": "POLL_ERROR", "reason": fi18n('ui.backend.text.plan_both_grid02_fetch_order_snapshot_001'), "filled_coin": 0.0, "avg_price": 0.0}


async def _place_interval_order(ctx: Dict[str, Any], interval: Dict[str, Any]) -> None:
    desired = _build_desired_order(ctx["runtime"], interval, ctx["per_order_qty"])
    if not desired:
        interval["active_order"] = None
        return

    try:
        await _submit_interval_order(
            ctx,
            interval,
            desired,
            post_only=True,
            time_in_force="GTC",
            execution_identity="maker",
        )
        return
    except Exception as exc:
        if not _is_post_only_reject_error(exc):
            raise
        await _submit_post_only_fallback(
            ctx,
            interval,
            desired,
            reason_text=fi18n('ui.backend.text.plan_both_grid01_place_interval_order_001'),
            initial_error=exc,
        )
        return


async def _submit_interval_order(
    ctx: Dict[str, Any],
    interval: Dict[str, Any],
    desired: Dict[str, Any],
    *,
    post_only: bool,
    time_in_force: str,
    execution_identity: str,
    fallback_record_id: str = "",
) -> Dict[str, Any]:
    qty_coin = _to_float(desired.get("qty_coin"), 0.0)
    if qty_coin <= EPSILON:
        interval["active_order"] = None
        return {}

    actual_order = await ctx["adapter"].place_grid_limit_order(
        desired,
        qty_coin,
        _grid02_log_tag(ctx["task_id"]),
        post_only=post_only,
    )
    price = _to_float(actual_order.get("axis_price"), _to_float(desired.get("price"), 0.0))
    qty_coin_aligned = _to_float(actual_order.get("qty_coin"), qty_coin)
    order_qty = _to_float(actual_order.get("order_qty"), qty_coin_aligned)
    order_id = str(actual_order.get("order_id") or "").strip()
    if not order_id:
        raise Exception(fi18n('ui.backend.text.plan_both_grid02_submit_interval_order_001'))
    if qty_coin_aligned <= EPSILON or order_qty <= EPSILON:
        raise Exception(fi18n('ui.backend.text.plan_both_grid01_submit_interval_order_001'))
    actual_post_only = bool(actual_order.get("post_only", post_only))
    grid_price = _to_float(desired.get("pm_original_axis_price") or desired.get("grid_price"), price)
    effective_axis_price = _to_float(actual_order.get("effective_axis_price"), price)
    price_offset_ticks = _to_int(desired.get("pm_price_offset_ticks"), 0)
    price_offset_cents = _to_float(desired.get("pm_price_offset_cents"), 0.0)
    interval["active_order"] = {
        "order_id": order_id,
        "interval_index": interval["index"],
        "side": desired["side"],
        "nominal_side": desired["side"],
        "action": desired["action"],
        "nominal_action": desired["action"],
        "price": grid_price,
        "grid_price": grid_price,
        "effective_axis_price": effective_axis_price,
        "qty_coin": qty_coin_aligned,
        "order_qty": order_qty,
        "label": desired["label"],
        "nominal_label": desired["label"],
        "position_side": desired["position_side"],
        "post_only": actual_post_only,
        "execution_identity": str(execution_identity or "maker"),
        "fallback_record_id": str(fallback_record_id or ""),
        "poll_failures": 0,
        "price_offset_ticks": price_offset_ticks,
        "price_offset_cents": price_offset_cents,
        "has_price_offset": price_offset_ticks > 0,
        "actual_token_id": str(actual_order.get("actual_token_id") or ""),
        "actual_outcome": str(actual_order.get("actual_outcome") or ""),
        "actual_side": str(actual_order.get("actual_side") or ""),
        "actual_price": _to_float(actual_order.get("actual_price"), 0.0),
        "axis_token_id": str(actual_order.get("axis_token_id") or ""),
        "axis_outcome": str(actual_order.get("axis_outcome") or ""),
        "condition_id": str(getattr(ctx.get("pm_context"), "condition_id", "") or ""),
    }
    await grid02_order_ws_hub.watch_order(ctx["task_id"], ctx, interval["active_order"])
    return interval["active_order"]


def _prepare_interval_order_payload(
    ctx: Dict[str, Any],
    interval: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    desired = _build_desired_order(ctx["runtime"], interval, ctx["per_order_qty"])
    if not desired:
        interval["active_order"] = None
        return None

    qty_coin = _to_float(desired.get("qty_coin"), 0.0)
    if qty_coin <= EPSILON:
        interval["active_order"] = None
        return None

    price = _normalize_price(_to_float(desired.get("price"), 0.0))
    qty_coin_aligned = _floor_to_step(qty_coin, ctx.get("step_size"))
    order_qty = qty_coin_aligned
    if order_qty <= 0 or qty_coin_aligned <= EPSILON or price <= 0:
        raise Exception(fi18n('ui.backend.text.plan_both_grid01_submit_interval_order_001'))

    return {
        "interval": interval,
        "desired": desired,
        "price": price,
        "qty_coin_aligned": qty_coin_aligned,
        "order_qty": order_qty,
    }


def _extract_batch_order_id_from_result(exchange: str, item: Any) -> str:
    if not isinstance(item, dict):
        return ""
    return str(
        item.get("provider_order_id")
        or item.get("order_id")
        or item.get("orderID")
        or item.get("orderId")
        or item.get("id")
        or ""
    ).strip()


def _extract_batch_items(exchange: str, response: Any) -> List[Dict[str, Any]]:
    if isinstance(response, list):
        return [row if isinstance(row, dict) else {"raw_response": row} for row in response]
    if not isinstance(response, dict):
        return []
    rows = response.get("results") or response.get("data") or response.get("orders") or []
    return [row if isinstance(row, dict) else {"raw_response": row} for row in rows] if isinstance(rows, list) else []


def _is_batch_result_success(exchange: str, item: Any) -> bool:
    if not isinstance(item, dict):
        return False
    if item.get("success") is False:
        return False
    status = str(item.get("status") or "").strip().lower()
    if status in {"failed", "rejected", "error"}:
        return False
    if item.get("errorMsg") or item.get("error"):
        return False
    return bool(_extract_batch_order_id_from_result(exchange, item))


def _batch_result_error_text(exchange: str, item: Any) -> str:
    if not isinstance(item, dict):
        return str(item)
    return str(item.get("errorMsg") or item.get("error") or item.get("message") or item)


def _extract_polymarket_cancelled_order_ids(response: Any, expected_ids: List[str]) -> set:
    if isinstance(response, dict):
        rows = response.get("canceled") or response.get("cancelled") or response.get("order_ids") or []
        if isinstance(rows, list):
            return {str(order_id or "").strip() for order_id in rows if str(order_id or "").strip()}
        if response.get("success") is True:
            return {str(order_id or "").strip() for order_id in expected_ids if str(order_id or "").strip()}
    if isinstance(response, list):
        return {str(order_id or "").strip() for order_id in response if str(order_id or "").strip()}
    return set()


def _extract_polymarket_not_cancelled_order_ids(response: Any) -> Dict[str, str]:
    if not isinstance(response, dict):
        return {}
    raw_map = response.get("not_canceled") or response.get("not_cancelled") or response.get("failed") or {}
    if isinstance(raw_map, dict):
        return {
            str(order_id or "").strip(): str(reason or "").strip()
            for order_id, reason in raw_map.items()
            if str(order_id or "").strip()
        }
    if isinstance(raw_map, list):
        result: Dict[str, str] = {}
        for row in raw_map:
            if not isinstance(row, dict):
                continue
            order_id = str(row.get("orderID") or row.get("orderId") or row.get("id") or "").strip()
            if not order_id:
                continue
            result[order_id] = str(row.get("errorMsg") or row.get("error") or row.get("message") or row).strip()
        return result
    return {}


def _is_batch_post_only_reject(exchange: str, item: Any) -> bool:
    error = ValueError(_batch_result_error_text(exchange, item))
    return is_confirmed_rejection(error) and _is_post_only_reject_error(error)


async def _submit_batch_post_only_reprice(ctx: Dict[str, Any], item: Dict[str, Any]) -> None:
    if str(ctx.get("exchange") or "").strip().lower() != "polymarket":
        raise Exception(fi18n('ui.backend.text.plan_both_grid02_submit_batch_post_only_reprice_001'))
    await _submit_pm_post_only_reprice(
        ctx,
        item["interval"],
        item["desired"],
        reason_text=fi18n('ui.backend.text.plan_both_grid02_submit_batch_post_only_reprice_002'),
    )


def _set_pm_batch_active_order(
    ctx: Dict[str, Any],
    item: Dict[str, Any],
    result: Dict[str, Any],
) -> Dict[str, Any]:
    desired = item["desired"]
    interval = item["interval"]
    price = _to_float(result.get("axis_price"), _to_float(desired.get("price"), 0.0))
    qty_coin_aligned = _to_float(result.get("qty_coin"), _to_float(item.get("qty_coin_aligned"), 0.0))
    order_qty = _to_float(result.get("order_qty"), _to_float(item.get("order_qty"), qty_coin_aligned))
    order_id = _extract_batch_order_id_from_result(ctx.get("exchange"), result)
    if not order_id:
        raise Exception(fi18n('ui.backend.text.plan_both_grid02_set_pm_batch_active_order_001', {'p0': str(result)}))
    if qty_coin_aligned <= EPSILON or order_qty <= EPSILON:
        raise Exception(fi18n('ui.backend.text.plan_both_grid02_set_pm_batch_active_order_002'))

    grid_price = _to_float(desired.get("pm_original_axis_price") or desired.get("grid_price"), price)
    effective_axis_price = _to_float(result.get("effective_axis_price"), price)
    price_offset_ticks = _to_int(desired.get("pm_price_offset_ticks"), 0)
    price_offset_cents = _to_float(desired.get("pm_price_offset_cents"), 0.0)
    interval["active_order"] = {
        "order_id": order_id,
        "interval_index": interval["index"],
        "side": desired["side"],
        "nominal_side": desired["side"],
        "action": desired["action"],
        "nominal_action": desired["action"],
        "price": grid_price,
        "grid_price": grid_price,
        "effective_axis_price": effective_axis_price,
        "qty_coin": qty_coin_aligned,
        "order_qty": order_qty,
        "label": desired["label"],
        "nominal_label": desired["label"],
        "position_side": desired["position_side"],
        "post_only": bool(result.get("post_only", True)),
        "execution_identity": "maker",
        "fallback_record_id": "",
        "poll_failures": 0,
        "price_offset_ticks": price_offset_ticks,
        "price_offset_cents": price_offset_cents,
        "has_price_offset": price_offset_ticks > 0,
        "actual_token_id": str(result.get("actual_token_id") or ""),
        "actual_outcome": str(result.get("actual_outcome") or ""),
        "actual_side": str(result.get("actual_side") or ""),
        "actual_price": _to_float(result.get("actual_price"), 0.0),
        "axis_token_id": str(result.get("axis_token_id") or ""),
        "axis_outcome": str(result.get("axis_outcome") or ""),
        "condition_id": str(getattr(ctx.get("pm_context"), "condition_id", "") or ""),
    }
    return interval["active_order"]


async def _batch_place_seed_orders(ctx: Dict[str, Any], prepared_orders: List[Dict[str, Any]]) -> None:
    if not prepared_orders:
        return
    client = getattr(ctx["adapter"], "client", None)
    exchange = str(ctx.get("exchange") or "").strip().lower()
    symbol = ctx["full_symbol"]

    async def _watch_registered(order_items: List[Dict[str, Any]]) -> None:
        for order_item in order_items:
            await grid02_order_ws_hub.watch_order(
                ctx["task_id"],
                ctx,
                order_item["interval"]["active_order"],
            )

    if exchange == "hyperliquid":
        for item in prepared_orders:
            interval = item["interval"]
            desired = item["desired"]
            try:
                await _submit_interval_order(
                    ctx,
                    interval,
                    desired,
                    post_only=True,
                    time_in_force="GTC",
                    execution_identity="maker",
                )
            except Exception as exc:
                if not _is_post_only_reject_error(exc):
                    raise
                await _submit_hl_post_only_gtc_fallback(
                    ctx,
                    interval,
                    desired,
                    reason_text=fi18n('ui.backend.text.plan_both_grid02_submit_batch_post_only_reprice_002'),
                    initial_error=exc,
                )
        return

    if exchange != "polymarket":
        results = await ctx["adapter"].place_grid_limit_orders(prepared_orders, _grid02_log_tag(ctx["task_id"]))
        if len(results) != len(prepared_orders):
            raise unknown_order()
        unresolved = False
        for item, result in zip(prepared_orders, results):
            if not _extract_batch_order_id_from_result(exchange, result):
                unresolved = True
                continue
            _set_pm_batch_active_order(ctx, item, result)
        if unresolved:
            raise unknown_order()
        await _watch_registered(prepared_orders)
        return

    if client is None:
        raise Exception(fi18n('ui.backend.text.plan_both_grid02_batch_place_seed_orders_002'))

    for chunk in _chunk_list(prepared_orders, 15):
        request = build_grid02_batch_place_request(exchange, client, symbol, chunk, ctx["task_id"])
        resting_items: List[Dict[str, Any]] = []
        fallback_items: List[Dict[str, Any]] = []
        response = await execute_grid02_batch_place(exchange, client, request)
        rows = _extract_batch_items(exchange, response)
        if len(rows) != len(chunk):
            raise unknown_order()
        failures = []
        for item, result in zip(chunk, rows):
            if not _is_batch_result_success(exchange, result):
                if _is_batch_post_only_reject(exchange, result):
                    fallback_items.append(item)
                    continue
                failures.append(result)
                continue
            _set_pm_batch_active_order(ctx, item, result)
            resting_items.append(item)
        await _watch_registered(resting_items)
        for result in failures:
            error = ValueError(_batch_result_error_text(exchange, result))
            if not is_confirmed_rejection(error):
                raise unknown_order(_extract_batch_order_id_from_result(exchange, result)) from error
        if failures:
            raise ValueError(_batch_result_error_text(exchange, failures[0]))
        for item in fallback_items:
            await _submit_batch_post_only_reprice(ctx, item)
    return

async def _seed_grid_orders(ctx: Dict[str, Any]) -> None:
    return await _shared_seed_grid_orders(ctx, batch_place_seed_orders=_batch_place_seed_orders, prepare_interval_order_payload=_prepare_interval_order_payload)


async def _batch_cancel_grid_orders(
    ctx: Dict[str, Any], cancellable_items: List[Dict[str, Any]], handled_ids: set,
) -> None:
    client = getattr(ctx["adapter"], "client", None)
    exchange = str(ctx.get("exchange") or "").strip().lower()
    symbol = ctx["full_symbol"]
    if exchange != "polymarket":
        return

    if client is None:
        raise Exception(fi18n('ui.backend.text.plan_both_grid02_batch_cancel_grid_orders_001'))

    for chunk in _chunk_list(cancellable_items, 50):
        request = build_grid02_batch_cancel_request(exchange, client, symbol, chunk, ctx["task_id"])
        response = await execute_grid02_batch_cancel(exchange, client, request)
        expected_ids = [str(item["order"].get("order_id") or "") for item in chunk]
        cancelled_ids = _extract_polymarket_cancelled_order_ids(response, expected_ids)
        not_cancelled = _extract_polymarket_not_cancelled_order_ids(response)
        for item in chunk:
            order_id = str(item["order"].get("order_id") or "")
            if order_id in cancelled_ids:
                handled_ids.add(order_id)
                continue
            item["cancel_error"] = not_cancelled.get(order_id)

async def _activate_deferred_directional_intervals(
    ctx: Dict[str, Any],
    *,
    last_price: float,
    current_price: float,
) -> None:
    return await _shared_activate_deferred_directional_intervals(ctx, current_price=current_price, place_interval_order_with_runtime_fallback=_place_interval_order_with_runtime_fallback)


async def _place_interval_order_with_runtime_fallback(ctx: Dict[str, Any], interval: Dict[str, Any]) -> None:
    desired = _build_desired_order(ctx["runtime"], interval, ctx["per_order_qty"])
    if not desired:
        _defer_directional_entry(ctx["runtime"], interval, ctx["runtime"]["last_price"])
        return

    try:
        await _submit_interval_order(
            ctx,
            interval,
            desired,
            post_only=True,
            time_in_force="GTC",
            execution_identity="maker",
        )
        return
    except Exception as exc:
        if not _is_post_only_reject_error(exc):
            raise
        await _submit_post_only_fallback(
            ctx,
            interval,
            desired,
            reason_text=fi18n('ui.backend.text.plan_both_grid01_place_interval_order_001'),
            initial_error=exc,
        )
        return


async def _submit_terminal_post_only_reprice(
    ctx: Dict[str, Any],
    interval: Dict[str, Any],
    order_meta: Dict[str, Any],
    snapshot: Dict[str, Any],
) -> None:
    desired = _build_desired_order(ctx["runtime"], interval, ctx["per_order_qty"])
    if not desired:
        _defer_directional_entry(ctx["runtime"], interval, ctx["runtime"]["last_price"])
        return

    effective_axis_price = _to_float(order_meta.get("effective_axis_price"), 0.0)
    if effective_axis_price > EPSILON:
        desired = dict(desired)
        desired["price"] = effective_axis_price
    desired["pm_original_axis_price"] = _to_float(
        order_meta.get("grid_price") or order_meta.get("price") or desired.get("price"),
        _to_float(desired.get("price"), 0.0),
    )
    desired["pm_price_offset_ticks"] = _to_int(order_meta.get("price_offset_ticks"), 0)
    desired["pm_price_offset_cents"] = _to_float(order_meta.get("price_offset_cents"), 0.0)

    await _submit_post_only_fallback(
        ctx,
        interval,
        desired,
        reason_text=fi18n('ui.backend.text.plan_both_grid01_submit_terminal_post_only_gtc_fallback_001'),
        initial_error=Exception(_build_terminal_order_reason_text(order_meta, snapshot)),
    )


async def _poll_terminal_grid_orders(ctx: Dict[str, Any], current_price: float, last_price: float) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    return await _shared_poll_terminal_grid_orders(ctx, current_price, last_price, fetch_order_snapshot=_fetch_order_snapshot)


async def _cancel_all_grid_orders(ctx: Dict[str, Any]) -> Tuple[List[str], int, int]:
    async def cancel_one(order_meta):
        symbol = str(order_meta.get("actual_token_id") or ctx["full_symbol"])
        await ctx["adapter"].cancel_order(symbol, order_meta["order_id"], task_id=ctx["task_id"])

    async def record_terminal(interval, order_meta, snapshot):
        _sync_fallback_record_from_terminal(ctx["stats"], order_meta, snapshot)
        if _to_float(snapshot.get("filled_coin"), 0.0) > EPSILON:
            _apply_grid_fill(ctx["runtime"], ctx["stats"], interval, order_meta, snapshot)
            _log_grid_fill(ctx, order_meta, snapshot)
        interval["active_order"] = None
        await grid02_order_ws_hub.drop_order(ctx["task_id"], ctx, order_meta)

    return await settle_grid_orders(
        ctx["runtime"]["intervals"],
        batch_cancel=lambda items, handled_ids: _batch_cancel_grid_orders(ctx, items, handled_ids),
        cancel_one=cancel_one,
        fetch_snapshot=lambda order, **kwargs: _fetch_order_snapshot(ctx, order, **kwargs),
        record_terminal=record_terminal,
        log_batch_error=lambda exc: _log(ctx["task_id"], log_message('plans_plan_both_grid02.cancel_all_grid_orders_01', str(exc))),
    )


async def _execute_direct_order(
    ctx: Dict[str, Any],
    *,
    side: str,
    action: str,
    qty_coin: float,
    execution_method: str,
    reason_label: str,
) -> Tuple[float, float]:
    if qty_coin <= EPSILON:
        return 0.0, 0.0

    try:
        filled_coin, avg_price = await ctx["adapter"].execute_direct_order(
            side=side,
            action=action,
            qty_coin=qty_coin,
            log_tag=_grid02_log_tag(ctx["task_id"]),
        )
    except FillEvidenceError:
        ctx["unconfirmed_grid_fill"] = True
        raise
    if filled_coin > EPSILON and avg_price > 0:
        qty_text = _format_qty(filled_coin, ctx["base_coin"])
        price_text = _format_price(avg_price)
        method_text = _resolve_execution_method_text(execution_method)
        _log(ctx["task_id"], log_message(
            'plans_plan_both_grid02.execute_direct_order_01',
            f"{reason_label}",
            f"{qty_text}",
            f"{price_text}",
            f"{method_text}",
        ))
        params = ctx["task"].get("params") if isinstance(ctx.get("task"), dict) else {}
        outcome = params.get("outcomeSide") or params.get("outcome_side") if isinstance(params, dict) else ""
        _append_history_process_fill(
            ctx["stats"],
            direction=_resolve_history_process_direction(side, outcome),
            filled_coin=filled_coin,
            avg_price=avg_price,
        )
    return filled_coin, avg_price


async def _execute_create_market_order_with_min_notional_retry(
    ctx: Dict[str, Any],
    *,
    side: str,
    qty_coin: float,
) -> Tuple[float, float, float]:
    retry_step = max(
        _to_float(ctx.get("step_size"), 0.0),
        GRID02_PM_CREATE_MARKET_MIN_NOTIONAL_RETRY_STEP,
    )
    retry_step = _normalize_price(retry_step)
    max_extra_qty = GRID02_PM_CREATE_MARKET_MIN_NOTIONAL_RETRY_MAX_EXTRA
    max_retry_count = int(math.floor((max_extra_qty + EPSILON) / retry_step))
    last_error: Optional[Exception] = None

    for retry_index in range(max_retry_count + 1):
        extra_qty = _normalize_price(retry_step * retry_index)
        submit_qty = _normalize_price(qty_coin + extra_qty)
        if extra_qty > EPSILON:
            _log(
                ctx["task_id"],
                (
                    log_message(
                        'plans_plan_both_grid02.execute_create_market_order_with_min_notional_retry_03',
                        f"{_format_qty(extra_qty, ctx['base_coin'])}",
                        f"{_format_qty(submit_qty, ctx['base_coin'])}",
                    )
                ),
            )
        try:
            filled_coin, avg_price = await _execute_direct_order(
                ctx,
                side=side,
                action="OPEN",
                qty_coin=submit_qty,
                execution_method=ctx["create_behavior"],
                reason_label=fi18n('ui.backend.text.plan_both_grid01_execute_create_behavior_004'),
            )
            if extra_qty > EPSILON:
                _log(
                    ctx["task_id"],
                    (
                        log_message(
                            'plans_plan_both_grid02.execute_create_market_order_with_min_notional_retry_02',
                            f"{_format_qty(extra_qty, ctx['base_coin'])}",
                            f"{_format_qty(filled_coin, ctx['base_coin'])}",
                        )
                    ),
                )
            return filled_coin, avg_price, extra_qty
        except Exception as exc:
            if not _is_pm_market_buy_amount_below_min_error(exc):
                raise
            last_error = exc
            _log(
                ctx["task_id"],
                log_message(
                    'plans_plan_both_grid02.execute_create_market_order_with_min_notional_retry_01',
                    f"{_format_qty(submit_qty, ctx['base_coin'])}",
                    f"{exc}",
                ),
            )
            if retry_index >= max_retry_count:
                break

    raise last_error or Exception(fi18n('ui.backend.text.plan_both_grid02_execute_create_market_order_with_min_notional_retry_004'))


def _record_create_market_extra_position_for_settlement(
    ctx: Dict[str, Any],
    extra_close: Dict[str, Any],
    remaining_qty: float,
) -> None:
    interval_indices = extra_close.get("interval_indices") or []
    if remaining_qty <= EPSILON or not interval_indices:
        return
    interval = ctx["runtime"]["intervals"][interval_indices[-1]]
    position_side = str(extra_close.get("position_side") or "").strip().upper()
    entry_price = _to_float(extra_close.get("entry_price"), 0.0)
    if position_side not in {"LONG", "SHORT"} or entry_price <= 0:
        return
    _apply_open_fill(interval, position_side=position_side, filled_coin=remaining_qty, avg_price=entry_price)
    interval["entry_source"] = str(interval.get("entry_source") or "CREATE_EXTRA")
    _log(
        ctx["task_id"],
        log_message(
            'plans_plan_both_grid02.record_create_market_extra_position_for_settlement_01',
            f"{_format_qty(remaining_qty, ctx['base_coin'])}",
        ),
    )


async def _close_create_market_extra_position(ctx: Dict[str, Any], extra_close: Optional[Dict[str, Any]]) -> None:
    if not isinstance(extra_close, dict):
        return
    remaining_qty = _to_float(extra_close.get("qty_coin"), 0.0)
    if remaining_qty <= EPSILON:
        return

    close_side = str(extra_close.get("close_side") or "").strip().upper()
    if close_side not in {"BUY", "SELL"}:
        raise Exception(fi18n('ui.backend.text.plan_both_grid02_close_create_market_extra_position_001'))

    max_retries = GRID02_PM_CREATE_MARKET_EXTRA_CLOSE_MAX_RETRIES
    total_attempts = max_retries + 1
    last_error: Optional[Exception] = None
    ctx["task"]["status"] = "PENDING"
    ctx["task"]["progress"] = fi18n('ui.backend.text.plan_both_grid02_close_create_market_extra_position_002', {'p0': str(_format_qty(remaining_qty, ctx['base_coin']))})

    for attempt_index in range(total_attempts):
        attempt_text = fi18n('ui.backend.text.plan_both_grid02_close_create_market_extra_position_003') if attempt_index == 0 else fi18n('ui.backend.text.plan_both_grid02_close_create_market_extra_position_004', {'p0': str(attempt_index), 'p1': str(max_retries)})
        _log(
            ctx["task_id"],
            log_message(
                'plans_plan_both_grid02.close_create_market_extra_position_04',
                f"{attempt_text}",
                f"{_format_qty(remaining_qty, ctx['base_coin'])}",
            ),
        )
        try:
            filled_coin, avg_price = await _execute_direct_order(
                ctx,
                side=close_side,
                action="CLOSE",
                qty_coin=remaining_qty,
                execution_method="MARKET",
                reason_label=fi18n('ui.backend.text.plan_both_grid02_close_create_market_extra_position_006'),
            )
            if filled_coin <= EPSILON or avg_price <= 0:
                raise Exception(fi18n('ui.backend.text.not_filled'))
            remaining_qty = _normalize_price(max(0.0, remaining_qty - filled_coin))
            extra_close["remaining_qty"] = remaining_qty
            if remaining_qty <= EPSILON:
                _log(ctx["task_id"], log_message('plans_plan_both_grid02.close_create_market_extra_position_03'))
                return
            last_error = Exception(fi18n('ui.backend.text.plan_both_grid02_close_create_market_extra_position_008', {'p0': str(_format_qty(remaining_qty, ctx['base_coin']))}))
            _log(
                ctx["task_id"],
                log_message(
                    'plans_plan_both_grid02.close_create_market_extra_position_02',
                    f"{_format_qty(remaining_qty, ctx['base_coin'])}",
                ),
            )
        except FillEvidenceError:
            raise
        except Exception as exc:
            last_error = exc
            extra_close["remaining_qty"] = remaining_qty
            _log(
                ctx["task_id"],
                log_message(
                    'plans_plan_both_grid02.close_create_market_extra_position_01',
                    f"{attempt_text}",
                    f"{_format_qty(remaining_qty, ctx['base_coin'])}",
                    f"{exc}",
                ),
            )

        if attempt_index < total_attempts - 1:
            await asyncio.sleep(0.5)

    _record_create_market_extra_position_for_settlement(ctx, extra_close, remaining_qty)
    raise Exception(
        fi18n('ui.backend.text.plan_both_grid02_close_create_market_extra_position_011', {'p0': str(max_retries), 'p1': str(_format_qty(remaining_qty, ctx['base_coin'])), 'p2': str(last_error)})
    )


async def _execute_create_behavior(ctx: Dict[str, Any], current_price: float) -> Optional[Dict[str, Any]]:
    runtime = ctx["runtime"]
    interval_indices = _get_startup_interval_indices(runtime, current_price)
    if not interval_indices or ctx["create_behavior"] == "NONE":
        return None

    total_qty = ctx["per_order_qty"] * len(interval_indices)
    create_qty_text = _format_qty(total_qty, ctx["base_coin"])
    behavior_text = fi18n('ui.backend.text.plan_both_grid01_execute_create_behavior_001')
    ctx["task"]["status"] = "PENDING"
    ctx["task"]["progress"] = fi18n('ui.backend.text.plan_both_grid01_execute_create_behavior_003', {'p0': str(behavior_text), 'p1': str(create_qty_text)})

    side = "BUY" if ctx["grid_type"] == "LONG" else "SELL"
    position_side = "LONG" if ctx["grid_type"] == "LONG" else "SHORT"
    min_notional = _to_float(ctx.get("min_notional"), 0.0)
    if min_notional > EPSILON and ctx.get("exchange") == "hyperliquid":
        taker_price = current_price if ctx["grid_type"] == "LONG" else max(0.0, 1.0 - current_price)
        if taker_price <= EPSILON:
            raise Exception(fi18n('ui.backend.text.plan_both_grid02_execute_create_behavior_001'))
        required_total_qty = _ceil_to_step(min_notional / taker_price, ctx.get("step_size"))
        if total_qty + EPSILON < required_total_qty:
            raise Exception(
                fi18n('ui.backend.text.plan_both_grid02_execute_create_behavior_002', {'p0': format(min_notional, f'g'), 'p1': str(ctx['quote_currency']), 'p2': str(_format_qty(required_total_qty, ctx['base_coin']))})
            )
    if ctx.get("exchange") == "polymarket":
        filled_coin, avg_price, extra_qty = await _execute_create_market_order_with_min_notional_retry(
            ctx,
            side=side,
            qty_coin=total_qty,
        )
    else:
        filled_coin, avg_price = await _execute_direct_order(
            ctx,
            side=side,
            action="OPEN",
            qty_coin=total_qty,
            execution_method=ctx["create_behavior"],
            reason_label=fi18n('ui.backend.text.plan_both_grid01_execute_create_behavior_004'),
        )
        extra_qty = 0.0
    if filled_coin <= EPSILON or avg_price <= 0:
        raise Exception(fi18n('ui.backend.text.plan_both_grid01_execute_create_behavior_005'))
    if extra_qty > EPSILON:
        _log(ctx["task_id"], log_message('plans_plan_both_grid02.execute_create_behavior_03', f"{extra_qty:g}"))

    startup_fill_qty = min(filled_coin, total_qty)
    leftover_qty = _allocate_startup_fill(
        runtime,
        interval_indices,
        startup_fill_qty,
        avg_price,
        ctx["per_order_qty"],
        position_side,
    )
    if leftover_qty > EPSILON:
        _log(ctx["task_id"], log_message('plans_plan_both_grid02.execute_create_behavior_02', f"{leftover_qty:.8f}"))
    if filled_coin + EPSILON < total_qty:
        raise Exception(
            fi18n('ui.backend.text.plan_both_grid02_execute_create_behavior_004', {'p0': str(_format_qty(filled_coin, ctx['base_coin'])), 'p1': str(_format_qty(total_qty, ctx['base_coin']))})
        )

    extra_filled_qty = _normalize_price(max(0.0, filled_coin - total_qty))
    if ctx.get("exchange") != "polymarket" or extra_filled_qty <= EPSILON:
        return None

    close_side = "SELL" if position_side == "LONG" else "BUY"
    _log(
        ctx["task_id"],
        log_message('plans_plan_both_grid02.execute_create_behavior_01', f"{_format_qty(extra_filled_qty, ctx['base_coin'])}"),
    )
    return {
        "qty_coin": extra_filled_qty,
        "remaining_qty": extra_filled_qty,
        "position_side": position_side,
        "close_side": close_side,
        "entry_price": avg_price,
        "interval_indices": list(interval_indices),
    }


async def _close_all_positions(
    ctx: Dict[str, Any],
    *,
    execution_method: str,
    reason_label: str,
) -> List[str]:
    errors: List[str] = []
    runtime = ctx["runtime"]
    intervals = runtime["intervals"]

    long_qty = sum(
        _to_float(interval.get("qty_coin"), 0.0)
        for interval in intervals
        if str(interval.get("state") or "").upper() == "LONG"
    )
    short_qty = sum(
        _to_float(interval.get("qty_coin"), 0.0)
        for interval in intervals
        if str(interval.get("state") or "").upper() == "SHORT"
    )

    if long_qty > EPSILON:
        try:
            filled_coin, avg_price = await _execute_direct_order(
                ctx,
                side="SELL",
                action="CLOSE",
                qty_coin=long_qty,
                execution_method=execution_method,
                reason_label=fi18n('ui.backend.text.plan_both_grid01_close_all_positions_001', {'p0': str(reason_label)}),
            )
            if filled_coin <= EPSILON or avg_price <= 0:
                errors.append(fi18n('ui.backend.text.plan_both_grid01_close_all_positions_002', {'p0': str(reason_label)}))
            else:
                remaining = _apply_mass_close_fill(ctx["stats"], intervals, "LONG", filled_coin, avg_price)
                if remaining > EPSILON:
                    errors.append(fi18n('ui.backend.text.plan_both_grid01_close_all_positions_003', {'p0': str(reason_label), 'p1': format(remaining, f'.8f'), 'p2': str(ctx['base_coin'])}))
        except Exception as exc:
            errors.append(fi18n('ui.backend.text.plan_both_grid01_close_all_positions_004', {'p0': str(reason_label), 'p1': str(exc)}))

    if short_qty > EPSILON:
        try:
            filled_coin, avg_price = await _execute_direct_order(
                ctx,
                side="BUY",
                action="CLOSE",
                qty_coin=short_qty,
                execution_method=execution_method,
                reason_label=fi18n('ui.backend.text.plan_both_grid01_close_all_positions_005', {'p0': str(reason_label)}),
            )
            if filled_coin <= EPSILON or avg_price <= 0:
                errors.append(fi18n('ui.backend.text.plan_both_grid01_close_all_positions_006', {'p0': str(reason_label)}))
            else:
                remaining = _apply_mass_close_fill(ctx["stats"], intervals, "SHORT", filled_coin, avg_price)
                if remaining > EPSILON:
                    errors.append(fi18n('ui.backend.text.plan_both_grid01_close_all_positions_007', {'p0': str(reason_label), 'p1': format(remaining, f'.8f'), 'p2': str(ctx['base_coin'])}))
        except Exception as exc:
            errors.append(fi18n('ui.backend.text.plan_both_grid01_close_all_positions_008', {'p0': str(reason_label), 'p1': str(exc)}))

    return errors


def _is_manual_stop_requested(task: Dict[str, Any]) -> bool:
    return bool(task.get("_grid02_manual_stop_requested"))


def _resolve_stop_reason(task: Dict[str, Any], default_reason: str = fi18n('ui.backend.text.plan_both_grid01_resolve_stop_reason_001')) -> str:
    text = str(task.get("_grid02_manual_stop_reason") or "").strip()
    return text or default_reason


def _build_terminate_close_final_progress(
    ctx: Dict[str, Any],
    *,
    reason_kind: str,
    reason_text: str,
    execution_method: str,
    target_qty: float,
    close_errors: List[str],
) -> str:
    remaining_qty = _get_total_open_position_qty(ctx["runtime"]["intervals"])
    filled_qty = max(0.0, target_qty - remaining_qty)
    result_text = fi18n('ui.backend.text.completed') if remaining_qty <= EPSILON else fi18n('ui.backend.text.plan_both_grid01_build_terminate_close_final_progress_001')
    execution_text = fi18n('ui.backend.text.market_order_style')
    reason_prefix = _resolve_final_progress_reason_prefix(reason_kind, reason_text)
    fraction_text = _format_close_fraction_text(filled_qty, target_qty, ctx["base_coin"])
    return fi18n('ui.backend.text.plan_both_grid01_build_terminate_close_final_progress_002', {'p0': str(reason_prefix), 'p1': str(result_text), 'p2': str(execution_text), 'p3': str(fraction_text)})


def _is_cancelled_by_request(ctx: Dict[str, Any], reason_kind: str) -> bool:
    return _shared_is_cancelled_by_request(ctx, reason_kind, is_manual_stop_requested=_is_manual_stop_requested)


def _resolve_final_status_by_position(ctx: Dict[str, Any], reason_kind: str) -> str:
    return _shared_resolve_final_status_by_position(ctx, reason_kind, is_manual_stop_requested=_is_manual_stop_requested)


def _build_settling_close_progress(
    ctx: Dict[str, Any],
    reason_kind: str,
    reason_prefix: str,
    control_config: Optional[Dict[str, Any]] = None,
) -> str:
    if not isinstance(control_config, dict):
        control_config = _resolve_runtime_control_config(ctx)
    qty_text = _format_settle_close_qty_text(ctx["runtime"]["intervals"], ctx["base_coin"])

    if reason_kind == "TP":
        return fi18n('ui.backend.text.plan_both_grid02_build_settling_close_progress_001', {'p0': str(reason_prefix), 'p1': str(qty_text)})
    if reason_kind == "SL":
        return fi18n('ui.backend.text.plan_both_grid02_build_settling_close_progress_002', {'p0': str(reason_prefix), 'p1': str(qty_text)})
    if control_config["terminate_behavior"] == "MARKET_CLOSE_ALL":
        return fi18n('ui.backend.text.plan_both_grid01_build_settling_close_progress_003', {'p0': str(reason_prefix), 'p1': str(qty_text)})
    return fi18n('ui.backend.text.plan_both_grid01_build_settling_close_progress_005', {'p0': str(reason_prefix)})


async def _finalize_waiting_cancelled(ctx: Dict[str, Any], reason: str, current_price: float) -> None:
    return await _shared_finalize_waiting_cancelled(ctx, reason, current_price, refresh_runtime_stats=_refresh_runtime_stats)


async def _finalize_waiting_failed(ctx: Dict[str, Any], reason: str, current_price: float) -> None:
    return await _shared_finalize_waiting_failed(ctx, reason, current_price, refresh_runtime_stats=_refresh_runtime_stats)


async def _settle_and_finalize(
    ctx: Dict[str, Any],
    *,
    reason_kind: str,
    reason_text: str,
    current_price: float,
) -> None:
    task = ctx["task"]
    runtime = ctx["runtime"]
    settle_reason_prefix = _resolve_settling_reason_prefix(reason_kind, reason_text)
    control_config = _resolve_runtime_control_config(ctx)

    task["status"] = "SETTLING"
    task["progress"] = fi18n('ui.backend.text.plan_both_grid02_settle_and_finalize_001', {'p0': str(settle_reason_prefix)})
    _log(ctx["task_id"], log_message('plans_plan_both_grid02.settle_and_finalize_04', f"{reason_kind}", f"{reason_text}"))

    cancel_errors, cancel_attempts, confirmed_orders = await _cancel_all_grid_orders(ctx)
    if cancel_attempts > 0:
        if cancel_errors:
            _log(ctx["task_id"], log_message(
                'plans_plan_both_grid02.settle_and_finalize_03',
                f"{confirmed_orders}",
                f"{len(cancel_errors)}",
            ))
        else:
            _log(ctx["task_id"], log_message('plans_plan_both_grid02.settle_and_finalize_02', f"{confirmed_orders}"))

    close_errors: List[str] = []
    final_progress_override: Optional[str] = None
    settlement_unconfirmed = bool(cancel_errors or ctx.get("unconfirmed_grid_fill"))
    if settlement_unconfirmed:
        task["progress"] = reason_text
    elif reason_kind == "TP":
        task["progress"] = _build_settling_close_progress(ctx, reason_kind, settle_reason_prefix, control_config)
        close_errors = await _close_all_positions(
            ctx,
            execution_method=control_config["take_profit_execution"],
            reason_label=fi18n('ui.backend.text.plan_both_grid01_settle_and_finalize_005'),
        )
    elif reason_kind == "SL":
        task["progress"] = _build_settling_close_progress(ctx, reason_kind, settle_reason_prefix, control_config)
        close_errors = await _close_all_positions(
            ctx,
            execution_method=control_config["stop_loss_execution"],
            reason_label=fi18n('ui.backend.text.plan_both_grid01_settle_and_finalize_006'),
        )
    elif control_config["terminate_behavior"] == "MARKET_CLOSE_ALL":
        terminate_target_qty = _get_total_open_position_qty(runtime["intervals"])
        task["progress"] = _build_settling_close_progress(ctx, reason_kind, settle_reason_prefix, control_config)
        close_errors = await _close_all_positions(
            ctx,
            execution_method="MARKET",
            reason_label=fi18n('ui.backend.text.plan_both_grid01_settle_and_finalize_007'),
        )
        final_progress_override = _build_terminate_close_final_progress(
            ctx,
            reason_kind=reason_kind,
            reason_text=reason_text,
            execution_method="MARKET",
            target_qty=terminate_target_qty,
            close_errors=close_errors,
        )
    else:
        task["progress"] = _build_settling_close_progress(ctx, reason_kind, settle_reason_prefix, control_config)

    _refresh_runtime_stats(ctx, current_price)

    final_errors = cancel_errors + close_errors
    final_status = "FAILED" if settlement_unconfirmed else _resolve_final_status_by_position(ctx, reason_kind)
    final_reason = reason_text if not final_errors else fi18n('ui.backend.text.progress_with_summary', {'p0': str(reason_text), 'p1': str(fi18n('ui.backend.text.module_plan_summarize_tray_update_actions_001').join(final_errors))})
    if final_status in {"FAILED", "PARTIAL", "CANCELLED"}:
        task["error"] = final_reason
    else:
        task["error"] = None

    task["status"] = final_status
    final_progress = final_progress_override if _has_real_child_fill(runtime) and final_progress_override else final_reason
    task["progress"] = final_progress
    runtime["final_reason"] = final_progress
    runtime["final_status"] = final_status
    _log(ctx["task_id"], log_message('plans_plan_both_grid02.settle_and_finalize_01', f"{final_status}", f"{task['progress']}"))


def _record_grid_cycle_fill(ctx, interval, order_meta, snapshot):
    _apply_grid_fill(ctx["runtime"], ctx["stats"], interval, order_meta, snapshot)
    _log_grid_fill(ctx, order_meta, snapshot)


async def run(task_id: str, tasks_db: dict, cancel_event: asyncio.Event, **kwargs):
    task = tasks_db[task_id]
    if task.get("status") in TERMINAL_STATUSES:
        return
    if cancel_event.is_set():
        await finish_plan(task_id, tasks_db, kwargs.get("global_cancel_map", {}), "CANCELLED")
        return
    stats = _ensure_stats(task)

    exchange = str(kwargs.get("exchange") or "").strip().lower()
    account = str(kwargs.get("account") or "").strip()
    market_type = str(kwargs.get("marketType") or kwargs.get("market_type") or "").strip().upper()
    provider_id = normalize_grid02_pm_provider(
        kwargs.get("provider_id") or kwargs.get("providerId") or exchange,
        account,
    )
    if not is_prediction_market_grid02(exchange, market_type):
        task["status"] = "FAILED"
        task["error"] = fi18n('ui.backend.text.plan_both_grid02_resolve_market_context_001')
        task["progress"] = fi18n('ui.backend.text.plan_both_grid01_run_002')
        return
    exchange = provider_id
    account = normalize_grid02_pm_account(account)
    market_type = "PM"
    quote_currency = str(kwargs.get("quote_currency") or kwargs.get("quoteCurrency") or "").strip().upper()
    selected_token_id = str(
        kwargs.get("selectedTokenId")
        or kwargs.get("selected_token_id")
        or kwargs.get("tokenId")
        or kwargs.get("token_id")
        or kwargs.get("symbol")
        or ""
    ).strip()
    outcome_side = normalize_grid02_pm_outcome(kwargs.get("outcomeSide") or kwargs.get("outcome_side"))
    base_coin, quote_coin, normalized_symbol = _split_symbol(selected_token_id, quote_currency)
    if quote_coin:
        quote_currency = quote_coin
    quote_currency = quote_currency or "USDC"
    normalized_symbol = selected_token_id or normalized_symbol

    task.setdefault("params", {})
    task["params"]["symbol"] = normalized_symbol

    lower_price = _to_float(kwargs.get("priceLower") or kwargs.get("price_lower"), 0.0)
    upper_price = _to_float(kwargs.get("priceUpper") or kwargs.get("price_upper"), 0.0)
    lower_price, upper_price = normalize_grid02_pm_price_range(lower_price, upper_price)
    grid_count = _to_int(kwargs.get("gridCount") or kwargs.get("grid_count"), 0)
    distribution = _normalize_distribution(kwargs.get("gridDistribution") or kwargs.get("grid_distribution"))
    grid_type = _normalize_grid_type(kwargs.get("gridType") or kwargs.get("grid_type"))
    create_behavior = _normalize_create_behavior(kwargs.get("createBehavior") or kwargs.get("create_behavior"))
    terminate_behavior = _normalize_terminate_behavior(
        kwargs.get("terminateBehavior") or kwargs.get("terminate_behavior")
    )

    investment_amount = _to_float(
        kwargs.get("investmentAmount")
        or kwargs.get("investment_amount")
        or task.get("params", {}).get("investmentAmount")
        or task.get("params", {}).get("investment_amount"),
        0.0,
    )
    per_order_qty = _to_float(kwargs.get("perOrderQty") or kwargs.get("per_order_qty"), 0.0)

    trigger_price = _to_float(kwargs.get("triggerPrice") or kwargs.get("trigger_price"), 0.0)
    trigger_price = normalize_grid02_pm_price_range(trigger_price, trigger_price)[0] if trigger_price > 0 else 0.0
    trigger_condition = str(kwargs.get("triggerCondition") or kwargs.get("trigger_condition") or ">=").strip()
    has_price_trigger = trigger_price > 0
    activation_price_type = pm_get_activation_price_type(kwargs)
    if has_price_trigger:
        activation_price_type = pm_apply_activation_price_type(task, kwargs, activation_price_type)

    take_profit_mode = _normalize_condition_mode(
        kwargs.get("takeProfitMode") or kwargs.get("take_profit_mode"),
        ["NONE", "PRICE", "PROFIT", "ROI"],
    )
    take_profit_value = _to_float(kwargs.get("takeProfitValue") or kwargs.get("take_profit_value"), 0.0)
    stop_loss_mode = _normalize_condition_mode(
        kwargs.get("stopLossMode") or kwargs.get("stop_loss_mode"),
        ["NONE", "PRICE", "LOSS", "ROI"],
    )
    stop_loss_value = _to_float(kwargs.get("stopLossValue") or kwargs.get("stop_loss_value"), 0.0)
    if take_profit_mode == "PRICE" and take_profit_value > 0:
        take_profit_value = normalize_grid02_pm_price_range(take_profit_value, take_profit_value)[0]
    if stop_loss_mode == "PRICE" and stop_loss_value > 0:
        stop_loss_value = normalize_grid02_pm_price_range(stop_loss_value, stop_loss_value)[0]
    take_profit_execution = _normalize_execution_method(
        kwargs.get("takeProfitExecution") or kwargs.get("take_profit_execution")
    )
    stop_loss_execution = _normalize_execution_method(
        kwargs.get("stopLossExecution") or kwargs.get("stop_loss_execution")
    )
    take_profit_execution = "MARKET"
    stop_loss_execution = "MARKET"

    task["params"]["takeProfitExecution"] = take_profit_execution
    task["params"]["takeProfitExecutionText"] = _resolve_execution_method_text(take_profit_execution)
    task["params"]["stopLossExecution"] = stop_loss_execution
    task["params"]["stopLossExecutionText"] = _resolve_execution_method_text(stop_loss_execution)
    task["params"]["terminateBehavior"] = terminate_behavior

    line_prices = _build_line_prices(lower_price, upper_price, grid_count, distribution)
    task["params"]["linePrices"] = line_prices
    task["params"]["gridType"] = grid_type
    task["params"]["gridDistribution"] = distribution
    task["params"]["marketType"] = "PM"
    task["params"]["market_type"] = "PM"
    task["params"]["exchange"] = provider_id
    task["params"]["providerId"] = provider_id
    task["params"]["provider_id"] = provider_id
    task["params"]["account"] = account
    task["params"]["selectedTokenId"] = selected_token_id or normalized_symbol
    task["params"]["selected_token_id"] = task["params"]["selectedTokenId"]
    task["params"]["outcomeSide"] = outcome_side
    task["params"]["outcome_side"] = outcome_side
    if grid_type == "NEUTRAL":
        task["params"]["createBehavior"] = "NONE"
        create_behavior = "NONE"
    else:
        task["params"]["createBehavior"] = create_behavior

    if (
        not exchange
        or not account
        or not base_coin
        or not quote_currency
        or len(line_prices) < 2
        or per_order_qty <= 0
        or investment_amount <= 0
    ):
        task["status"] = "FAILED"
        task["error"] = fi18n('ui.backend.text.plan_both_grid02_run_001')
        task["progress"] = fi18n('ui.backend.text.plan_both_grid01_run_002')
        return

    adapter = None
    ws_symbol = ""
    runtime: Optional[Dict[str, Any]] = None
    ctx: Optional[Dict[str, Any]] = None

    try:
        task["status"] = "PENDING"
        task["progress"] = fi18n('ui.backend.text.plan_both_grid01_run_003')
        adapter, ws_symbol, full_symbol, market_info = await _resolve_market_context(
            exchange,
            account,
            base_coin,
            quote_currency,
            market_type=market_type,
            selected_token_id=selected_token_id or normalized_symbol,
            outcome_side=outcome_side,
            provider_id=provider_id,
        )
        pm_ctx = getattr(adapter, "pm_context", None)
        if pm_ctx is not None:
            provider_id = pm_ctx.provider_id
            task["params"]["exchange"] = pm_ctx.provider_id
            task["params"]["providerId"] = pm_ctx.provider_id
            task["params"]["provider_id"] = pm_ctx.provider_id
            task["params"]["selectedTokenId"] = pm_ctx.axis_token_id
            task["params"]["selected_token_id"] = pm_ctx.axis_token_id
            if pm_ctx.provider_id == "hyperliquid":
                task["params"]["rawAssetId"] = pm_ctx.axis_token_id
                task["params"]["raw_asset_id"] = pm_ctx.axis_token_id
            task["params"]["outcomeSide"] = pm_ctx.axis_outcome
            task["params"]["outcome_side"] = pm_ctx.axis_outcome
            task["params"]["oppositeTokenId"] = pm_ctx.opposite_token_id
            task["params"]["opposite_token_id"] = pm_ctx.opposite_token_id
            task["params"]["oppositeOutcomeSide"] = pm_ctx.opposite_outcome
            task["params"]["opposite_outcome_side"] = pm_ctx.opposite_outcome
            task["params"]["marketLabelDisplay"] = pm_ctx.market_label_display
            task["params"]["market_label_display"] = pm_ctx.market_label_display
            task["params"]["marketGroupLabel"] = pm_ctx.market_group_label
            task["params"]["market_group_label"] = pm_ctx.market_group_label
            task["params"]["marketOptionLabel"] = pm_ctx.market_option_label
            task["params"]["market_option_label"] = pm_ctx.market_option_label
            task["token_id"] = pm_ctx.axis_token_id
            task["outcomeSide"] = pm_ctx.axis_outcome
            task["outcome_side"] = pm_ctx.axis_outcome
            task["marketType"] = "PM"
            task["market_type"] = "PM"
            task["exchange"] = pm_ctx.provider_id
            task["provider_id"] = pm_ctx.provider_id
            normalized_symbol = pm_ctx.axis_token_id
            base_coin = pm_ctx.axis_outcome or "PM"
        step_size = str(market_info.get("step_size") or kwargs.get("stepSize") or kwargs.get("step_size") or "0")
        tick_size = str(market_info.get("tick_size") or kwargs.get("tickSize") or kwargs.get("tick_size") or "0")
        min_notional = _to_float(
            market_info.get("min_notional") or kwargs.get("minNotional") or kwargs.get("min_notional"),
            0.0,
        )
        min_size = _to_float(
            market_info.get("min_size") or kwargs.get("minSize") or kwargs.get("min_size"),
            0.0,
        )
        if provider_id == "hyperliquid":
            step_size = str(HYPERLIQUID_PM_STEP_SIZE)
            min_notional = max(min_notional, float(HYPERLIQUID_PM_MIN_NOTIONAL))
            min_size = 0.0
        else:
            min_notional = 0.0
            min_size = _ceil_to_step(max(min_size, GRID02_PM_MAKER_MIN_SIZE), step_size)

        market_rule_requirement = _compute_pm_market_rule_requirement(
            line_prices,
            grid_type,
            step_size=step_size,
            min_size=min_size,
            min_notional=min_notional,
        )
        required_per_order_qty = market_rule_requirement["required_per_order_qty"]
        max_open_fund_sum = market_rule_requirement["open_fund_sum"] or _compute_pm_open_fund_sum(line_prices, grid_type)
        minimum_investment = _ceil_to_decimals(market_rule_requirement["minimum_investment"], 2)
        allocated_investment = _ceil_to_decimals(per_order_qty * max_open_fund_sum, 2)
        if per_order_qty + EPSILON < required_per_order_qty:
            task["status"] = "FAILED"
            if provider_id == "hyperliquid":
                task["error"] = (
                    fi18n('ui.backend.text.plan_both_grid02_run_002', {'p0': format(min_notional, f'g'), 'p1': str(quote_currency), 'p2': format(required_per_order_qty, f'g')})
                )
            else:
                task["error"] = fi18n('ui.backend.text.plan_both_grid02_run_003', {'p0': format(required_per_order_qty, f'g')})
            task["progress"] = fi18n('ui.backend.text.plan_both_grid01_run_002')
            return
        if minimum_investment > 0 and investment_amount + EPSILON < minimum_investment:
            task["status"] = "FAILED"
            task["error"] = fi18n('ui.backend.text.plan_both_grid02_run_004', {'p0': format(minimum_investment, f'g'), 'p1': str(quote_currency)})
            task["progress"] = fi18n('ui.backend.text.plan_both_grid01_run_002')
            return
        if allocated_investment > 0 and investment_amount + EPSILON < allocated_investment:
            task["status"] = "FAILED"
            task["error"] = fi18n('ui.backend.text.plan_both_grid02_run_005', {'p0': format(allocated_investment, f'g'), 'p1': str(quote_currency)})
            task["progress"] = fi18n('ui.backend.text.plan_both_grid01_run_002')
            return

        task["params"]["stepSize"] = step_size
        task["params"]["tickSize"] = tick_size
        task["params"]["minNotional"] = min_notional
        task["params"]["minSize"] = min_size

        await adapter.subscribe_price(task_id, price_type="MID")
        if has_price_trigger and activation_price_type != "MID":
            await adapter.subscribe_price(task_id, price_type=activation_price_type)

        current_price = await _get_current_price(exchange, ws_symbol, full_symbol, adapter, task_id, refresh=True)
        if current_price <= 0:
            task["status"] = "FAILED"
            task["error"] = fi18n('ui.backend.text.plan_both_grid02_run_006')
            task["progress"] = fi18n('ui.backend.text.plan_both_grid02_run_007')
            return
        runtime = _build_runtime(grid_type, line_prices, current_price)
        task["_grid02_runtime"] = runtime

        ctx = {
            "task_id": task_id,
            "task": task,
            "stats": stats,
            "runtime": runtime,
            "adapter": adapter,
            "market_info": market_info,
            "cancel_event": cancel_event,
            "exchange": exchange,
            "account": account,
            "market_type": market_type,
            "pm_context": pm_ctx,
            "ws_symbol": ws_symbol,
            "full_symbol": full_symbol,
            "base_coin": base_coin,
            "quote_currency": quote_currency,
            "grid_type": grid_type,
            "lower_price": lower_price,
            "upper_price": upper_price,
            "investment_amount": investment_amount,
            "per_order_qty": per_order_qty,
            "step_size": step_size,
            "min_size": min_size,
            "min_notional": min_notional,
            "tick_size": tick_size,
            "create_behavior": create_behavior,
            "trigger_price": trigger_price,
            "trigger_condition": trigger_condition,
            "activation_price_type": activation_price_type,
        }
        _log(
            task_id,
            log_message('plans_plan_both_grid02.run_04', f"{normalized_symbol}", f"{lower_price}", f"{upper_price}", f"{grid_type}")
            + (f" | activation_price_type={activation_price_type}" if has_price_trigger else ""),
        )

        if current_price > 0:
            runtime["last_price"] = current_price
            runtime["running_price"] = current_price
        _refresh_runtime_stats(ctx, current_price)

        if has_price_trigger and not cancel_event.is_set():
            task["status"] = "WAITING"
            stats["activation_price_type"] = activation_price_type
            stats["trigger_price_type"] = activation_price_type
            _log(
                task_id,
                log_message('plans_plan_both_grid02.run_03', f"{trigger_condition}", f"{trigger_price}", f"{activation_price_type}"),
            )
            while True:
                if _is_manual_stop_requested(task) or cancel_event.is_set():
                    await _finalize_waiting_cancelled(ctx, _resolve_stop_reason(task), current_price)
                    return
                if consume_skip_builtin_activation(task):
                    task["status"] = "RUNNING"
                    task["progress"] = fi18n('ui.backend.text.flip_skip_builtin_activation_started')
                    break
                current_price = await _get_current_price(
                    exchange,
                    ws_symbol,
                    full_symbol,
                    adapter,
                    task_id,
                    price_type=activation_price_type,
                )
                if current_price > 0 and activation_price_type == "MID":
                    runtime["last_price"] = current_price
                    runtime["running_price"] = current_price
                _refresh_runtime_stats(ctx, runtime["last_price"])

                if _is_manual_stop_requested(task) or cancel_event.is_set():
                    await _finalize_waiting_cancelled(ctx, _resolve_stop_reason(task), current_price)
                    return

                progress_text, triggered = _build_waiting_progress(ctx, current_price)
                task["progress"] = progress_text if current_price > 0 else fi18n("ui.backend.text.waiting_market_data")
                stats["activation_current_price"] = current_price
                stats["activation_price_type"] = activation_price_type
                stats["trigger_price_type"] = activation_price_type
                if triggered:
                    _log(
                        task_id,
                        log_message('plans_plan_both_grid02.run_02', f"{current_price}", f"{trigger_price}", f"{activation_price_type}"),
                    )
                    break
                await asyncio.sleep(1.0)

        if _is_manual_stop_requested(task) or cancel_event.is_set():
            await _finalize_waiting_cancelled(ctx, _resolve_stop_reason(task), runtime.get("last_price", current_price))
            return

        current_price = await _get_current_price(exchange, ws_symbol, full_symbol, adapter, task_id, refresh=True)
        if _is_manual_stop_requested(task) or cancel_event.is_set():
            await _finalize_waiting_cancelled(ctx, _resolve_stop_reason(task), current_price)
            return
        if current_price <= 0:
            await _finalize_waiting_failed(ctx, fi18n('ui.backend.text.plan_both_grid02_run_006'), current_price)
            return
        runtime["last_price"] = current_price
        runtime["running_price"] = current_price
        _refresh_runtime_stats(ctx, current_price)

        if grid_type != "NEUTRAL" and create_behavior == "MARKET":
            try:
                extra_close = await _execute_create_behavior(ctx, current_price)
                _refresh_runtime_stats(ctx, current_price)
            except Exception as exc:
                reason_text = str(exc)
                if not frontend_i18n_keys(reason_text) & {
                    "ui.backend.text.plan_both_grid01_execute_create_behavior_005",
                    "ui.backend.text.plan_both_grid01_run_009",
                    "ui.backend.text.plan_both_grid02_execute_create_market_order_with_min_notional_retry_004",
                    "ui.backend.text.plan_both_grid02_execute_create_behavior_001",
                    "ui.backend.text.plan_both_grid02_execute_create_behavior_002",
                    "ui.backend.text.plan_both_grid02_execute_create_behavior_004",
                }:
                    reason_text = fi18n('ui.backend.text.plan_both_grid01_run_009', {'p0': str(reason_text)})
                await _settle_and_finalize(
                    ctx,
                    reason_kind="ERROR",
                    reason_text=reason_text,
                    current_price=current_price,
                )
                return
            try:
                await _close_create_market_extra_position(ctx, extra_close)
                _refresh_runtime_stats(ctx, current_price)
            except Exception as exc:
                reason_text = str(exc)
                if not frontend_i18n_keys(reason_text) & {
                    "ui.backend.text.plan_both_grid02_close_create_market_extra_position_001",
                    "ui.backend.text.plan_both_grid02_close_create_market_extra_position_011",
                    "ui.backend.text.plan_both_grid02_run_013",
                }:
                    reason_text = fi18n('ui.backend.text.plan_both_grid02_run_013', {'p0': str(reason_text)})
                await _settle_and_finalize(
                    ctx,
                    reason_kind="ERROR",
                    reason_text=reason_text,
                    current_price=current_price,
                )
                return

        _prepare_directional_activation_markers(runtime, current_price)

        if _is_manual_stop_requested(task) or cancel_event.is_set():
            await _settle_and_finalize(
                ctx,
                reason_kind="STOP",
                reason_text=_resolve_stop_reason(task),
                current_price=current_price,
            )
            return

        task["status"] = "PENDING"
        task["progress"] = fi18n('ui.backend.text.plan_both_grid02_run_014')
        if not task.get("start_time"):
            task["start_time"] = datetime.now(timezone.utc).isoformat()

        try:
            await _seed_grid_orders(ctx)
        except Exception as exc:
            await _settle_and_finalize(
                ctx,
                reason_kind="ERROR",
                reason_text=fi18n('ui.backend.text.plan_both_grid01_run_011', {'p0': str(exc)}),
                current_price=current_price,
            )
            return

        if _is_manual_stop_requested(task) or cancel_event.is_set():
            await _settle_and_finalize(
                ctx, reason_kind="STOP", reason_text=_resolve_stop_reason(task), current_price=current_price,
            )
            return
        _refresh_runtime_stats(ctx, current_price)
        task["status"] = "RUNNING"
        task["progress"] = fi18n('ui.backend.text.plan_both_grid01_run_012')

        await run_grid_order_cycle(
            ctx,
            current_price,
            read_price=lambda: _get_current_price(exchange, ws_symbol, full_symbol, adapter, task_id),
            refresh_stats=_refresh_runtime_stats,
            is_manual_stop_requested=_is_manual_stop_requested,
            resolve_stop_reason=_resolve_stop_reason,
            poll_terminal_orders=_poll_terminal_grid_orders,
            check_take_profit_stop_loss=_check_take_profit_stop_loss,
            settle=_settle_and_finalize,
            drop_order=grid02_order_ws_hub.drop_order,
            sync_fallback=_sync_fallback_record_from_terminal,
            record_fill=_record_grid_cycle_fill,
            recover_post_only=_submit_terminal_post_only_reprice,
            replace_order=_place_interval_order_with_runtime_fallback,
            activate_intervals=_activate_deferred_directional_intervals,
        )

    except (Exception, ExchangeAuthFailure) as exc:
        current_price = 0.0
        if runtime:
            current_price = _to_float(runtime.get("running_price"), 0.0) or _to_float(runtime.get("last_price"), 0.0)

        current_status = str(task.get("status") or "").upper()
        if ctx and current_status == "WAITING":
            if _is_manual_stop_requested(task) or cancel_event.is_set():
                await _finalize_waiting_cancelled(ctx, _resolve_stop_reason(task), current_price)
            else:
                await _finalize_waiting_failed(ctx, fi18n('ui.backend.text.plan_both_grid01_run_014', {'p0': str(exc)}), current_price)
        elif ctx and (current_status in {"PENDING", "RUNNING", "SETTLING"} or isinstance(exc, ExchangeAuthFailure)):
            await _settle_and_finalize(
                ctx,
                reason_kind="ERROR",
                reason_text=fi18n('ui.backend.text.plan_both_grid01_run_014', {'p0': str(exc)}),
                current_price=current_price,
            )
        else:
            task["status"] = "FAILED"
            task["error"] = fi18n('ui.backend.text.plan_both_grid02_run_015', {'p0': str(exc)})
            task["progress"] = fi18n('ui.backend.text.plan_both_grid01_run_016')
        _log(task_id, log_message('plans_plan_both_grid02.run_01', f"{exc}"))

    finally:
        try:
            await grid02_order_ws_hub.release_task(task_id)
        except (Exception, asyncio.CancelledError):
            pass
        if adapter and hasattr(adapter, "unsubscribe_price"):
            try:
                await adapter.unsubscribe_price(task_id)
            except Exception:
                pass
        if adapter:
            try:
                await adapter.close_client()
            except Exception:
                pass
