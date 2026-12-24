from main_app.log_text import log_message
from exchanges.core.auth_failure import ExchangeAuthFailure
import asyncio
from datetime import datetime, timezone
from math import isfinite
from typing import Any, Dict, List, Optional, Tuple

import order_driver
from exchanges.fill_units import payload_filled_coin, payload_filled_driver
from exchanges.quantity import adjust_coin_quantity, coin_to_driver_quantity, driver_to_coin_quantity
from exchanges.core.symbol_input import build_exchange_symbol_input
from exchanges.utils import adjust_price, dlog, get_exchange_adapter
from market_feed import feed
from methods.method_rsi import calculate_kline_rsi
from main_app.frontend_i18n import frontend_i18n as fi18n
from plans.grid01_batch_payloads import (
    build_grid01_batch_cancel_request,
    build_grid01_batch_place_request,
    execute_grid01_batch_cancel,
    execute_grid01_batch_place,
)
from plans.grid01_error_text import normalize_grid01_reason_text
from plans.grid01_order_ws import grid01_order_ws_hub
from plans.grid_fill_evidence import (
    grid_quantity_reported, grid_terminal_fill_missing, reconcile_grid_snapshot,
)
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
    _set_neutral_reference,
)
from exchanges.core.fill_progress import complete_fill_average, execution_priced_fill
from exchanges.fill_confirmation import FillEvidenceError, require_confirmed_fill, unknown_order
from exchanges.order_outcome import is_confirmed_rejection
from plans.terminal_control import TERMINAL_STATUSES, finish_plan
from strategies.builtin_activation_control import consume_skip_builtin_activation
from main_modules.module_history_direction_codes import resolve_perp_direction


GRID01_LIMIT_CHASE_TIMEOUT_SECONDS = 10 * 60
GRID01_LIMIT_CHASE_TIMEOUT_BEHAVIOR = "TAKER"
GRID01_START_PRICE_WAIT_SECONDS = 15.0
GRID01_START_PRICE_REQUEST_SECONDS = 5.0


def can_skip_builtin_activation(task: Dict[str, Any], tasks_db: Dict[str, Any]) -> tuple[bool, str]:
    if str(task.get("status") or "").upper() != "WAITING":
        return False, fi18n('ui.backend.text.plan_both_scaled_can_skip_builtin_activation_001')
    params = task.get("params", {}) or {}
    has_price = _to_float(params.get("triggerPrice") or params.get("trigger_price"), 0.0) > 0
    rsi_mode = str(params.get("rsiMode") or params.get("rsi_mode") or "NONE").strip().upper()
    has_rsi = rsi_mode in {"<=", ">="} and _to_float(params.get("rsiThreshold") or params.get("rsi_threshold"), 0.0) > 0
    if has_price or has_rsi:
        return True, fi18n('ui.backend.text.plan_both_grid01_can_skip_builtin_activation_001')
    return False, fi18n('ui.backend.text.plan_both_scaled_can_skip_builtin_activation_003')


def _grid01_log_tag(task_id: str) -> str:
    return f"GRID01-{str(task_id or '')}"


def _log(task_id: str, message: str):
    dlog(_grid01_log_tag(task_id), message)


def _resolve_leverage_text(raw: Any) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    if _to_float(text, 0.0) <= 0:
        return ""
    return text


def _normalize_create_behavior(raw: Any) -> str:
    value = str(raw or "").strip().upper()
    return value if value in {"NONE", "MARKET", "CHASE"} else "NONE"


def _normalize_execution_method(raw: Any, fallback: str = "MARKET") -> str:
    value = str(raw or "").strip().upper()
    return value if value in {"MARKET", "CHASE"} else fallback


def _normalize_terminate_behavior(raw: Any) -> str:
    value = str(raw or "").strip().upper()
    if value in {"KEEP_POSITION", "MARKET_CLOSE_ALL", "CHASE_CLOSE_ALL"}:
        return value
    return "KEEP_POSITION"


def _resolve_execution_method_text(execution_method: str) -> str:
    return fi18n('ui.backend.text.plan_both_grid01_resolve_execution_method_text_001') if execution_method == "CHASE" else fi18n('ui.backend.text.market_order_style')


def _resolve_runtime_control_config(ctx: Dict[str, Any]) -> Dict[str, Any]:
    task = ctx.get("task") if isinstance(ctx, dict) else None
    params = task.get("params") if isinstance(task, dict) else None
    if not isinstance(params, dict):
        return {
            "take_profit_mode": "NONE",
            "take_profit_value": 0.0,
            "take_profit_execution": "CHASE",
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

    return {
        "take_profit_mode": take_profit_mode,
        "take_profit_value": take_profit_value,
        "take_profit_execution": _normalize_execution_method(
            params.get("takeProfitExecution") or params.get("take_profit_execution"),
            "CHASE",
        ),
        "stop_loss_mode": stop_loss_mode,
        "stop_loss_value": stop_loss_value,
        "stop_loss_execution": _normalize_execution_method(
            params.get("stopLossExecution") or params.get("stop_loss_execution"),
            "MARKET",
        ),
        "terminate_behavior": _normalize_terminate_behavior(
            params.get("terminateBehavior") or params.get("terminate_behavior")
        ),
    }


def _resolve_grid_fill_fee_rate_pct(
    ctx: Dict[str, Any],
    order_meta: Dict[str, Any],
    snapshot: Dict[str, Any],
) -> float:
    execution_identity = _extract_execution_identity(snapshot, order_meta)
    if execution_identity == "taker":
        return _to_float(ctx.get("taker_fee_rate"), 0.0)
    if execution_identity == "maker":
        return _to_float(ctx.get("maker_fee_rate"), 0.0)
    return _to_float(order_meta.get("fee_rate_pct"), _to_float(ctx.get("maker_fee_rate"), 0.0))


def _extract_text_by_keys(*payloads: Any, keys: Tuple[str, ...]) -> str:
    for payload in payloads:
        if not isinstance(payload, dict):
            continue
        for key in keys:
            text = str(payload.get(key) or "").strip()
            if text:
                return text
    return ""


def _extract_int_by_keys(*payloads: Any, keys: Tuple[str, ...]) -> int:
    for payload in payloads:
        if not isinstance(payload, dict):
            continue
        for key in keys:
            value = payload.get(key)
            if value in (None, ""):
                continue
            try:
                return int(str(value).strip())
            except Exception:
                continue
    return 0


def _is_bitget_post_only_force_value(value: Any) -> bool:
    text = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
    return text in {"post_only", "postonly", "po", "gtx", "maker_only"}


def _is_bitget_post_only_immediate_cancel(
    order_meta: Dict[str, Any],
    snapshot: Dict[str, Any],
    *payloads: Any,
) -> bool:
    if not bool(order_meta.get("post_only")):
        return False
    if _to_float(snapshot.get("filled_coin"), 0.0) > EPSILON:
        return False

    status_text = str(snapshot.get("status") or "").strip().upper()
    if status_text not in {"CANCELLED", "FAILED"}:
        return False

    terminal_reason = str(snapshot.get("terminal_reason") or "").strip().lower()
    if terminal_reason and terminal_reason not in {"normal_cancel", "cancelled", "canceled"}:
        return False

    force_text = _extract_text_by_keys(*payloads, keys=("force", "timeInForceValue", "timeInForce"))
    if not _is_bitget_post_only_force_value(force_text):
        return False

    cancel_reason = _extract_text_by_keys(
        *payloads,
        keys=(
            "cancelReasonDesc",
            "cancel_reason_desc",
            "cancelReason",
            "cancel_reason",
            "statusMessage",
            "status_message",
        ),
    ).strip().lower()
    if cancel_reason and _is_post_only_reject_error(Exception(cancel_reason)):
        return True
    if cancel_reason not in {"", "normal_cancel", "cancelled", "canceled"}:
        return False

    created_ms = _extract_int_by_keys(*payloads, keys=("cTime", "ctime", "createTime", "createdTime"))
    updated_ms = _extract_int_by_keys(*payloads, keys=("uTime", "utime", "updateTime", "updatedTime"))
    if created_ms > 0 and updated_ms >= created_ms:
        return (updated_ms - created_ms) <= 3000
    return False


async def _refine_bitget_terminal_snapshot(
    ctx: Dict[str, Any],
    order_meta: Dict[str, Any],
    snapshot: Dict[str, Any],
) -> Dict[str, Any]:
    exchange = str(ctx.get("exchange") or "").strip().lower()
    if exchange != "bitget":
        return snapshot

    status_text = str(snapshot.get("status") or "").strip().upper()
    if status_text not in {"CANCELLED", "FAILED"}:
        return snapshot
    if not bool(order_meta.get("post_only")):
        return snapshot
    if _to_float(snapshot.get("filled_coin"), 0.0) > EPSILON:
        return snapshot

    terminal_reason = str(snapshot.get("terminal_reason") or "").strip()
    if terminal_reason and _is_post_only_reject_error(Exception(terminal_reason)):
        return snapshot
    if str(snapshot.get("source") or "").strip().upper() != "WS":
        return snapshot
    if str(terminal_reason or "").strip().lower() not in {"", "normal_cancel", "cancelled", "canceled"}:
        return snapshot

    adapter = ctx["adapter"]
    symbol = ctx["full_symbol"]
    order_id = str(order_meta.get("order_id") or "").strip()
    try:
        detail_order = await adapter.fetch_order(order_id, symbol)
    except Exception:
        return snapshot

    if not isinstance(detail_order, dict):
        return snapshot
    detail_info = detail_order.get("info") if isinstance(detail_order, dict) else None
    detail_snapshot = {
        "status": _normalize_order_status(detail_order.get("status")) if isinstance(detail_order, dict) else status_text,
        "avg_price": _to_float(detail_order.get("average"), 0.0),
        "filled_coin": payload_filled_coin(detail_order, market_info=ctx.get("market_info")),
        "execution_identity": _extract_execution_identity(detail_order, detail_info),
        "raw_status": str((detail_order.get("status") if isinstance(detail_order, dict) else "") or "").strip(),
        "terminal_reason": _extract_terminal_reason_text(detail_order, detail_info),
        "source": "REST",
        "order_id": order_id,
    }
    if _is_bitget_post_only_immediate_cancel(order_meta, detail_snapshot, detail_order, detail_info):
        merged = dict(snapshot)
        merged.update(detail_snapshot)
        merged["status"] = detail_snapshot.get("status") or merged.get("status")
        merged["terminal_reason"] = "bitget_post_only_fill_cancel"
        merged["source"] = "WS+REST"
        return merged

    if detail_snapshot.get("terminal_reason") and _is_post_only_reject_error(Exception(detail_snapshot["terminal_reason"])):
        merged = dict(snapshot)
        merged.update(detail_snapshot)
        merged["source"] = "WS+REST"
        return merged

    return snapshot


def _append_fallback_record(
    stats: Dict[str, Any],
    *,
    reason_text: str,
    action_text: str,
    qty_coin: float,
    base_coin: str,
    grid_price: float,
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
            "actual_price_text": "--",
            "actual_identity": fi18n('ui.backend.text.plan_both_grid01_append_fallback_record_001'),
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
    actual_identity: Optional[str] = None,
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
        if actual_identity is not None:
            record["actual_identity"] = actual_identity
        if status is not None:
            record["status"] = status
        return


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
            actual_identity=_extract_execution_identity(snapshot, order_meta) or str(order_meta.get("execution_identity") or "taker"),
            status="FILLED",
        )
        return
    if status in {"CANCELLED", "FAILED"}:
        _update_fallback_record(
            stats,
            record_id,
            actual_price_text=actual_price_text,
            actual_identity=fi18n('ui.backend.text.not_filled'),
            status=status,
        )


def _log_grid_fill(ctx: Dict[str, Any], order_meta: Dict[str, Any], snapshot: Dict[str, Any]) -> None:
    filled_coin = _to_float(snapshot.get("filled_coin"), 0.0)
    avg_price = _to_float(snapshot.get("avg_price"), 0.0)
    if filled_coin <= EPSILON or avg_price <= 0:
        return

    interval_index = _to_int(order_meta.get("interval_index"), -1)
    interval_text = log_message('plans_plan_both_grid01.log_grid_fill_02', f"{interval_index}") if interval_index >= 0 else ""
    label = str(order_meta.get("label") or "--")
    qty_text = _format_qty(filled_coin, ctx["base_coin"])
    price_text = _format_price(avg_price)
    _log(ctx["task_id"], log_message(
        'plans_plan_both_grid01.log_grid_fill_01',
        f"{interval_text}",
        f"{label}",
        f"{qty_text}",
        f"{price_text}",
    ))


def _resolve_kline_symbol(exchange: str, ws_symbol: str, full_symbol: str) -> str:
    if exchange in {"binance", "bitget", "okx", "hyperliquid"}:
        return ws_symbol
    return full_symbol


def _ensure_stats(task: Dict[str, Any]) -> Dict[str, Any]:
    stats = task.get("realtime_stats")
    if not isinstance(stats, dict):
        stats = {}
        task["realtime_stats"] = stats
    stats.setdefault("paired_count", 0)
    stats.setdefault("realized_fee", 0.0)
    stats.setdefault("unpaired_pnl", 0.0)
    stats.setdefault("paired_profit", 0.0)
    stats.setdefault("pnl_amount", 0.0)
    stats.setdefault("return_rate", 0.0)
    stats.setdefault("current_position_qty", 0.0)
    stats.setdefault("full_position_qty", 0.0)
    stats.setdefault("current_position_ratio_pct", 0.0)
    stats.setdefault("current_price", 0.0)
    stats.setdefault("current_rsi", None)
    stats.setdefault("theoretical_liq_price", 0.0)
    stats.setdefault("theoretical_liq_text", "--")
    stats.setdefault("theoretical_liq_in_range", False)
    stats.setdefault("buy_orders", [])
    stats.setdefault("sell_orders", [])
    stats.setdefault("fallback_records", [])
    stats.setdefault("create_initial_qty_text", fi18n('ui.backend.text.module_api_accounts_layout_rows_log_text_003'))
    return stats


def _refresh_derived_stats(stats: Dict[str, Any], investment_amount: float) -> None:
    paired_profit = _to_float(stats.get("paired_profit"), 0.0)
    unpaired_pnl = _to_float(stats.get("unpaired_pnl"), 0.0)
    realized_fee = _to_float(stats.get("realized_fee"), 0.0)

    pnl_amount = paired_profit + unpaired_pnl
    stats["pnl_amount"] = round(pnl_amount, 12)

    if investment_amount > 0:
        return_rate = ((pnl_amount - realized_fee) / investment_amount) * 100.0
    else:
        return_rate = 0.0
    stats["return_rate"] = round(return_rate, 12)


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

    long_family_count = 0
    short_family_count = 0
    for interval in intervals:
        family_side = str(interval.get("family_side") or "").upper()
        if family_side == "LONG":
            long_family_count += 1
        elif family_side == "SHORT":
            short_family_count += 1

    if current_position_qty > EPSILON:
        return round(per_order_qty * long_family_count, 12)
    if current_position_qty < -EPSILON:
        return round(per_order_qty * short_family_count, 12)
    return round(per_order_qty * max(long_family_count, short_family_count), 12)


def _refresh_theoretical_liq_stats(
    stats: Dict[str, Any],
    *,
    grid_type: str,
    current_price: float,
    lower_price: float,
    upper_price: float,
    investment_amount: float,
) -> None:
    stats["theoretical_liq_price"] = 0.0
    stats["theoretical_liq_text"] = "--"
    stats["theoretical_liq_in_range"] = False

    if grid_type not in {"LONG", "SHORT"}:
        return
    if current_price <= 0 or investment_amount <= 0:
        return

    current_position_qty = _to_float(stats.get("current_position_qty"), 0.0)
    if grid_type == "LONG" and current_position_qty <= 0:
        return
    if grid_type == "SHORT" and current_position_qty >= 0:
        return

    pnl_slope = current_position_qty
    if abs(pnl_slope) <= EPSILON:
        return

    paired_profit = _to_float(stats.get("paired_profit"), 0.0)
    unpaired_pnl = _to_float(stats.get("unpaired_pnl"), 0.0)
    realized_fee = _to_float(stats.get("realized_fee"), 0.0)
    theoretical_liq_price = current_price + (
        realized_fee - investment_amount - paired_profit - unpaired_pnl
    ) / pnl_slope

    operator = ">" if grid_type == "LONG" else "<"
    if theoretical_liq_price <= 0:
        stats["theoretical_liq_text"] = f"{operator} 0"
        return

    normalized_liq_price = _normalize_price(theoretical_liq_price)
    stats["theoretical_liq_price"] = normalized_liq_price
    stats["theoretical_liq_text"] = f"{operator} {_format_price(normalized_liq_price)}"
    stats["theoretical_liq_in_range"] = (
        lower_price > 0
        and upper_price > 0
        and normalized_liq_price >= lower_price - EPSILON
        and normalized_liq_price <= upper_price + EPSILON
    )


def _normalize_order_status(raw: Any) -> str:
    text = str(raw or "").strip().upper()
    if text in {"OPEN", "NEW", "LIVE", "PENDING", "PARTIALLY_FILLED", "PARTIAL"}:
        return "PENDING"
    if text in {"CLOSED", "FILLED", "TRIGGERED", "EFFECTIVE"}:
        return "FILLED"
    if text in {"CANCELED", "CANCELLED", "EXPIRED", "DEACTIVATED"}:
        return "CANCELLED"
    if text in {"REJECTED", "FAILED", "ORDER_FAILED"}:
        return "FAILED"
    return "UNKNOWN"


def _extract_terminal_reason_text(*payloads: Any) -> str:
    for payload in payloads:
        if not isinstance(payload, dict):
            continue
        cancel_reason_desc = str(
            payload.get("cancelReasonDesc")
            or payload.get("cancel_reason_desc")
            or payload.get("cancelSourceReason")
            or payload.get("cancel_source_reason")
            or ""
        ).strip()
        if cancel_reason_desc:
            return cancel_reason_desc

        cancel_source = str(payload.get("cancelSource") or payload.get("cancel_source") or "").strip()
        if cancel_source == "31":
            return "31:post_only_will_take_liquidity"
        if cancel_source:
            return f"cancel:{cancel_source}"

    candidate_keys = (
        "finish_as",
        "finishAs",
        "cancelReason",
        "cancel_reason",
        "rejectReason",
        "reject_reason",
        "reason",
        "reasonMsg",
        "reason_msg",
        "error",
        "errorMsg",
        "error_msg",
        "message",
        "msg",
        "statusMessage",
        "status_message",
        "cancelType",
        "cancel_type",
    )
    for payload in payloads:
        if not isinstance(payload, dict):
            continue
        for key in candidate_keys:
            value = payload.get(key)
            text = str(value or "").strip()
            if text:
                return text
    return ""


def _add_fee(stats: Dict[str, Any], qty_coin: float, fill_price: float, fee_rate_pct: float) -> None:
    if qty_coin <= EPSILON or fill_price <= 0 or fee_rate_pct <= 0:
        return
    fee_value = qty_coin * fill_price * (fee_rate_pct / 100.0)
    stats["realized_fee"] = round(_to_float(stats.get("realized_fee"), 0.0) + fee_value, 12)


def _resolve_history_process_direction(action: Any, side: Any, position_side: Any = "") -> str:
    return resolve_perp_direction(
        action=action,
        side=side,
        position_side=position_side,
    )


def _apply_grid_fill(
    runtime: Dict[str, Any],
    stats: Dict[str, Any],
    interval: Dict[str, Any],
    order_meta: Dict[str, Any],
    snapshot: Dict[str, Any],
    fee_rate_pct: float,
) -> None:
    filled_coin = _to_float(snapshot.get("filled_coin"), 0.0)
    avg_price = _to_float(snapshot.get("avg_price"), 0.0)
    if filled_coin <= EPSILON:
        return
    runtime["has_real_child_fill"] = True

    side = str(order_meta.get("side") or "").upper()
    action = str(order_meta.get("action") or "").upper()
    position_side = str(order_meta.get("position_side") or "").upper()
    _append_history_process_fill(
        stats,
        direction=_resolve_history_process_direction(action, side, position_side),
        filled_coin=filled_coin,
        avg_price=avg_price,
    )

    if action == "OPEN":
        _apply_open_fill(interval, position_side=position_side, filled_coin=filled_coin, avg_price=avg_price)
        interval["entry_source"] = str(order_meta.get("label") or "")
    else:
        _apply_close_fill(stats, interval, filled_coin, avg_price)

    _add_fee(stats, filled_coin, avg_price, fee_rate_pct)

    if runtime["grid_type"] == "NEUTRAL":
        if side == "BUY":
            runtime["empty_index"] = interval["index"]
        elif side == "SELL":
            runtime["empty_index"] = interval["index"] + 1


def _rebuild_order_book(ctx: Dict[str, Any]) -> None:
    stats, runtime = ctx["stats"], ctx["runtime"]
    signature = tuple(
        (str(order.get("side") or "").upper(),
         _to_float(order.get("price"), 0.0), str(order.get("label") or "--"))
        for interval in runtime["intervals"]
        if isinstance(order := interval.get("active_order"), dict)
    )
    cached = ctx.get("_order_book_view_cache")
    if (cached is not None and cached[0] == signature
            and stats.get("buy_orders") is cached[1] and stats.get("sell_orders") is cached[2]):
        return
    buy_orders: List[Dict[str, str]] = []
    sell_orders: List[Dict[str, str]] = []
    for side, price, label in signature:
        item = {
            "price": _format_price(price),
            "action": label,
        }
        if side == "BUY":
            buy_orders.append(item)
        elif side == "SELL":
            sell_orders.append(item)
    buy_orders.sort(key=lambda item: _to_float(item["price"], 0.0), reverse=True)
    sell_orders.sort(key=lambda item: _to_float(item["price"], 0.0))
    stats["buy_orders"] = buy_orders
    stats["sell_orders"] = sell_orders
    ctx["_order_book_view_cache"] = (signature, buy_orders, sell_orders)


def _refresh_runtime_stats(ctx: Dict[str, Any], current_price: float) -> None:
    stats = ctx["stats"]
    runtime = ctx["runtime"]
    stats["current_price"] = current_price

    net_qty = 0.0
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
            net_qty += qty_coin
            unrealized_pnl += (current_price - entry_price) * qty_coin
        elif state == "SHORT":
            net_qty -= qty_coin
            unrealized_pnl += (entry_price - current_price) * qty_coin

    stats["current_position_qty"] = round(net_qty, 12)
    full_position_qty = _resolve_full_position_qty(runtime, _to_float(ctx.get("per_order_qty"), 0.0), net_qty)
    stats["full_position_qty"] = round(full_position_qty, 12)
    if full_position_qty > EPSILON:
        stats["current_position_ratio_pct"] = round((abs(net_qty) / full_position_qty) * 100.0, 12)
    else:
        stats["current_position_ratio_pct"] = 0.0
    stats["unpaired_pnl"] = round(unrealized_pnl, 12)
    stats["create_initial_qty_text"] = _compute_create_initial_qty_text(
        runtime,
        ctx["create_behavior"],
        current_price,
        ctx["per_order_qty"],
        ctx["base_coin"],
    )
    _refresh_derived_stats(stats, ctx["investment_amount"])
    _refresh_theoretical_liq_stats(
        stats,
        grid_type=ctx["grid_type"],
        current_price=current_price,
        lower_price=ctx["lower_price"],
        upper_price=ctx["upper_price"],
        investment_amount=ctx["investment_amount"],
    )
    _rebuild_order_book(ctx)


async def _resolve_market_context(
    exchange: str,
    account: str,
    base_coin: str,
    quote_coin: str,
    *,
    hyperliquid_dex_type: str = "",
):
    ws_symbol = build_exchange_symbol_input(
        exchange,
        base_coin,
        quote_coin,
        hyperliquid_dex_type=hyperliquid_dex_type,
    )
    adapter = await get_exchange_adapter(exchange, account, market_type="FUTURES")
    await adapter.init_client()
    market_info = await adapter.get_market_info(ws_symbol)
    full_symbol = market_info.get("symbol") or ws_symbol
    return adapter, ws_symbol, full_symbol, market_info


async def _apply_initial_leverage(adapter: Any, full_symbol: str, leverage_text: str, task_id: str) -> None:
    normalized_text = _resolve_leverage_text(leverage_text)
    if not normalized_text:
        return
    _log(task_id, log_message('plans_plan_both_grid01.apply_initial_leverage_02', f"{full_symbol}", f"{normalized_text}"))
    await adapter.set_leverage(full_symbol, normalized_text)
    _log(task_id, log_message('plans_plan_both_grid01.apply_initial_leverage_01', f"{full_symbol}", f"{normalized_text}"))


async def _get_current_price(
    exchange: str, ws_symbol: str, full_symbol: str, adapter: Any, task_id: str, *, source_timeout=None,
) -> float:
    current_price = 0.0
    try:
        async with asyncio.timeout(source_timeout):
            current_price = _to_float(await feed.get_price(exchange, ws_symbol, task_id=task_id, price_type="LAST"), 0.0)
    except Exception:
        current_price = 0.0
    if isfinite(current_price) and current_price > 0:
        return current_price
    get_rest_price = getattr(adapter, "get_rest_price", None)
    if not callable(get_rest_price):
        return 0.0
    for symbol in dict.fromkeys((full_symbol, ws_symbol)):
        if not symbol:
            continue
        try:
            async with asyncio.timeout(source_timeout):
                fallback_price = _to_float(await get_rest_price(symbol), 0.0)
        except Exception:
            fallback_price = 0.0
        if isfinite(fallback_price) and fallback_price > 0:
            return fallback_price
    return 0.0


async def _read_grid01_start_price(read_price, cancel_event, timeout):
    if cancel_event.is_set():
        return 0.0
    try:
        async with asyncio.timeout(timeout) as deadline:
            async def wake_on_stop():
                await cancel_event.wait()
                if not deadline.expired():
                    deadline.reschedule(asyncio.get_running_loop().time())

            watcher = asyncio.create_task(wake_on_stop())
            try:
                price = await read_price()
                return price if isfinite(price) and price > 0 else 0.0
            finally:
                watcher.cancel()
    except TimeoutError:
        return 0.0


async def _wait_grid01_start_price(read_price, cancel_event, *, deadline=None):
    loop = asyncio.get_running_loop()
    if deadline is None:
        deadline = loop.time() + GRID01_START_PRICE_WAIT_SECONDS
    while not cancel_event.is_set():
        remaining = deadline - loop.time()
        if remaining <= 0:
            break
        price = await _read_grid01_start_price(
            read_price, cancel_event, min(remaining, GRID01_START_PRICE_REQUEST_SECONDS),
        )
        if price > 0:
            return price
        try:
            await asyncio.wait_for(cancel_event.wait(), min(0.5, max(0.0, deadline - loop.time())))
        except TimeoutError:
            pass
    return 0.0


async def _get_current_rsi(adapter: Any, kline_symbol: str, timeframe: str) -> Optional[float]:
    try:
        klines = await adapter.get_klines(kline_symbol, timeframe, 200)
        value = calculate_kline_rsi(klines)
        return round(value, 2) if value is not None else None
    except Exception:
        return None


def _build_waiting_progress(ctx: Dict[str, Any], current_price: float, current_rsi: Optional[float]) -> Tuple[str, bool]:
    has_price_trigger = ctx["trigger_price"] > 0
    has_rsi_trigger = ctx["rsi_mode"] in {"<=", ">="} and ctx["rsi_threshold"] > 0

    if has_price_trigger:
        progress = fi18n('ui.backend.text.plan_both_grid01_build_waiting_progress_001', {'p0': str(_format_trigger_symbol(ctx['trigger_condition'])), 'p1': str(_format_price(ctx['trigger_price'])), 'p2': str(_format_price(current_price))})
        if ctx["trigger_condition"] == ">=" and current_price >= ctx["trigger_price"] > 0:
            return progress, True
        if ctx["trigger_condition"] == "<=" and 0 < current_price <= ctx["trigger_price"]:
            return progress, True
        return progress, False

    if has_rsi_trigger:
        if current_rsi is None:
            return fi18n("ui.backend.text.kline_data_insufficient"), False
        progress = (
            fi18n('ui.backend.text.plan_both_grid01_build_waiting_progress_002', {'p0': str(ctx['rsi_timeframe']), 'p1': str(_format_trigger_symbol(ctx['rsi_mode'])), 'p2': str(_format_price(ctx['rsi_threshold'])), 'p3': str(_format_price(current_rsi))})
        )
        if ctx["rsi_mode"] == ">=" and current_rsi >= ctx["rsi_threshold"] > 0:
            return progress, True
        if ctx["rsi_mode"] == "<=" and current_rsi <= ctx["rsi_threshold"]:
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
    symbol = ctx["full_symbol"]
    order_id = order_meta["order_id"]

    ws_snapshot = await grid01_order_ws_hub.get_snapshot(ctx["task_id"], ctx, order_meta)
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
        ws_result = await _refine_bitget_terminal_snapshot(ctx, order_meta, ws_result)
        ws_result = reconcile_grid_snapshot(order_meta, ws_result)
        if not force_rest and rest_sync_generation is None and not grid_terminal_fill_missing(ws_result):
            order_meta["poll_failures"] = 0
            return ws_result

    try:
        if hasattr(adapter, "fetch_order"):
            order = await adapter.fetch_order(order_id, symbol)
        else:
            try:
                order = await adapter.client.fetch_order(order_id, symbol)
            except Exception:
                order = await adapter.get_order_status(symbol, order_id)
    except Exception as exc:
        order_meta["poll_failures"] = _to_int(order_meta.get("poll_failures"), 0) + 1
        return reconcile_grid_snapshot(
            order_meta, {"status": "POLL_ERROR", "reason": str(exc), "filled_coin": 0.0, "avg_price": 0.0},
        )

    raw_status = order.get("status") or "UNKNOWN"
    avg_price = _to_float(order.get("average") or order.get("avg_price"), 0.0)
    filled_order_qty = payload_filled_driver(order)
    filled_coin_explicit = payload_filled_coin(order, market_info=ctx.get("market_info"))

    normalized_status = _normalize_order_status(raw_status)
    filled_coin = filled_coin_explicit if filled_coin_explicit > 0 else driver_to_coin_quantity(
        ctx["adapter"],
        filled_order_qty,
        market_info=ctx.get("market_info"),
    )
    if normalized_status != "UNKNOWN":
        order_meta["poll_failures"] = 0
    rest_result = {
        "status": normalized_status,
        "avg_price": avg_price,
        "filled_coin": filled_coin,
        "execution_identity": _extract_execution_identity(order, order.get("info") if isinstance(order, dict) else None),
        "raw_status": str(raw_status or "").strip(),
        "terminal_reason": _extract_terminal_reason_text(order, order.get("info") if isinstance(order, dict) else None),
        "source": "REST",
        "order_id": str(order_id or "").strip(),
    }
    if ctx["exchange"] == "binance" and isinstance(order.get("info"), dict):
        rest_result["quantity_reported"] = grid_quantity_reported(order["info"].get("executedQty"))
    return reconcile_grid_snapshot(order_meta, rest_result, rest_sync_generation=rest_sync_generation)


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
            fee_rate_pct=ctx["maker_fee_rate"],
        )
        return
    except Exception as exc:
        if not _is_post_only_reject_error(exc):
            raise

        fallback_record_id = _append_fallback_record(
            ctx["stats"],
            reason_text=fi18n('ui.backend.text.plan_both_grid01_place_interval_order_001'),
            action_text=fi18n('ui.backend.text.plan_both_grid01_place_interval_order_002'),
            qty_coin=_to_float(desired.get("qty_coin"), 0.0),
            base_coin=ctx["base_coin"],
            grid_price=_to_float(desired.get("price"), 0.0),
        )
        try:
            await _submit_interval_order(
                ctx,
                interval,
                desired,
                post_only=False,
                time_in_force="GTC",
                execution_identity="taker",
                fee_rate_pct=ctx["taker_fee_rate"],
                fallback_record_id=fallback_record_id,
            )
            _log(
                ctx["task_id"],
                log_message(
                    'plans_plan_both_grid01.place_interval_order_with_runtime_fallback_01',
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
            raise Exception(fi18n('ui.backend.text.plan_both_grid01_place_interval_order_005', {'p0': str(exc), 'p1': str(fallback_exc)}))


async def _submit_interval_order(
    ctx: Dict[str, Any],
    interval: Dict[str, Any],
    desired: Dict[str, Any],
    *,
    post_only: bool,
    time_in_force: str,
    execution_identity: str,
    fee_rate_pct: float,
    fallback_record_id: str = "",
) -> Dict[str, Any]:
    qty_coin = _to_float(desired.get("qty_coin"), 0.0)
    if qty_coin <= EPSILON:
        interval["active_order"] = None
        return {}

    price = adjust_price(_to_float(desired.get("price"), 0.0), ctx["tick_size"])
    qty_coin_aligned = adjust_coin_quantity(
        ctx["adapter"],
        qty_coin,
        market_info=ctx.get("market_info"),
        round_mode="floor",
    )
    order_qty = coin_to_driver_quantity(
        ctx["adapter"],
        qty_coin_aligned,
        market_info=ctx.get("market_info"),
        round_mode="floor",
    )
    if order_qty <= 0 or qty_coin_aligned <= EPSILON or price <= 0:
        raise Exception(fi18n('ui.backend.text.plan_both_grid01_submit_interval_order_001'))

    submit_kwargs: Dict[str, Any] = {}
    if post_only:
        submit_kwargs["postOnly"] = True
    else:
        submit_kwargs["timeInForce"] = str(time_in_force or "GTC").upper()

    order_id = await ctx["adapter"].place_limit_common(
        ctx["full_symbol"],
        desired["side"],
        qty_coin_aligned,
        price,
        action=desired["action"],
        **submit_kwargs,
    )
    interval["active_order"] = {
        "order_id": str(order_id),
        "interval_index": interval["index"],
        "side": desired["side"],
        "action": desired["action"],
        "price": price,
        "qty_coin": qty_coin_aligned,
        "order_qty": order_qty,
        "label": desired["label"],
        "position_side": desired["position_side"],
        "post_only": bool(post_only),
        "execution_identity": str(execution_identity or ""),
        "fee_rate_pct": _to_float(fee_rate_pct, 0.0),
        "fallback_record_id": str(fallback_record_id or ""),
        "poll_failures": 0,
    }
    await grid01_order_ws_hub.watch_order(ctx["task_id"], ctx, interval["active_order"])
    return interval["active_order"]


def _set_interval_active_order(
    ctx: Dict[str, Any],
    interval: Dict[str, Any],
    desired: Dict[str, Any],
    *,
    order_id: Any,
    price: float,
    qty_coin_aligned: float,
    order_qty: float,
    post_only: bool,
    execution_identity: str,
    fee_rate_pct: float,
    fallback_record_id: str = "",
) -> Dict[str, Any]:
    interval["active_order"] = {
        "order_id": str(order_id),
        "interval_index": interval["index"],
        "side": desired["side"],
        "action": desired["action"],
        "price": price,
        "qty_coin": qty_coin_aligned,
        "order_qty": order_qty,
        "label": desired["label"],
        "position_side": desired["position_side"],
        "post_only": bool(post_only),
        "execution_identity": str(execution_identity or ""),
        "fee_rate_pct": _to_float(fee_rate_pct, 0.0),
        "fallback_record_id": str(fallback_record_id or ""),
        "poll_failures": 0,
    }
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

    price = adjust_price(_to_float(desired.get("price"), 0.0), ctx["tick_size"])
    qty_coin_aligned = adjust_coin_quantity(
        ctx["adapter"],
        qty_coin,
        market_info=ctx.get("market_info"),
        round_mode="floor",
    )
    order_qty = coin_to_driver_quantity(
        ctx["adapter"],
        qty_coin_aligned,
        market_info=ctx.get("market_info"),
        round_mode="floor",
    )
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
    normalized_exchange = str(exchange or "").strip().lower()
    if not isinstance(item, dict):
        return ""

    if normalized_exchange == "hyperliquid":
        response = item.get("response") or {}
        data = response.get("data") or {}
        statuses = data.get("statuses") or []
        first = statuses[0] if statuses else {}
        resting = first.get("resting") if isinstance(first, dict) else {}
        if isinstance(resting, dict):
            return str(resting.get("oid") or "")
        return ""

    if normalized_exchange == "bybit":
        return str(item.get("orderId") or item.get("order_id") or item.get("id") or "")

    if normalized_exchange == "okx":
        return str(item.get("ordId") or item.get("orderId") or item.get("id") or "")

    if normalized_exchange == "binance":
        return str(item.get("orderId") or item.get("id") or "")

    if normalized_exchange == "gateio":
        return str(item.get("id") or item.get("order_id") or "")

    if normalized_exchange == "bitget":
        return str(item.get("orderId") or item.get("id") or "")

    return str(item.get("orderId") or item.get("ordId") or item.get("id") or "")


def _extract_batch_items(exchange: str, response: Any) -> List[Dict[str, Any]]:
    normalized_exchange = str(exchange or "").strip().lower()
    if normalized_exchange == "bybit":
        result = (response or {}).get("result") or {}
        rows = result.get("list") or result.get("result") or []
        ext_rows = ((response or {}).get("retExtInfo") or {}).get("list") or []
        merged: List[Dict[str, Any]] = []
        if isinstance(rows, list):
            for index, row in enumerate(rows):
                row_dict = row if isinstance(row, dict) else {}
                ext_dict = ext_rows[index] if isinstance(ext_rows, list) and index < len(ext_rows) and isinstance(ext_rows[index], dict) else {}
                merged.append({**row_dict, **ext_dict})
        return merged
    if normalized_exchange == "bitget":
        data = (response or {}).get("data") or {}
        if isinstance(data, list):
            return data
        rows = (
            data.get("successList")
            or data.get("orderInfo")
            or data.get("resultList")
            or data.get("list")
            or []
        )
        return rows if isinstance(rows, list) else []
    if normalized_exchange == "gateio":
        rows = response if isinstance(response, list) else []
        normalized_rows: List[Dict[str, Any]] = []
        for row in rows:
            if isinstance(row, dict):
                normalized_rows.append(row)
                continue
            to_dict = getattr(row, "to_dict", None)
            if callable(to_dict):
                try:
                    row_dict = to_dict()
                except Exception:
                    row_dict = {}
                normalized_rows.append(row_dict if isinstance(row_dict, dict) else {})
                continue
            row_dict = {
                key: getattr(row, key)
                for key in dir(row)
                if not key.startswith("_") and not callable(getattr(row, key))
            } if row is not None else {}
            normalized_rows.append(row_dict if isinstance(row_dict, dict) else {})
        return normalized_rows
    if normalized_exchange == "hyperliquid":
        statuses = (((response or {}).get("response") or {}).get("data") or {}).get("statuses") or []
        return statuses if isinstance(statuses, list) else []
    data = (response or {}).get("data") or []
    return data if isinstance(data, list) else []


def _is_batch_result_success(exchange: str, item: Any) -> bool:
    normalized_exchange = str(exchange or "").strip().lower()
    if not isinstance(item, dict):
        return False
    if normalized_exchange == "gateio":
        return bool(item.get("succeeded"))
    if normalized_exchange == "okx":
        return str(item.get("sCode") or "").strip() in {"", "0"}
    if normalized_exchange == "bybit":
        return str(item.get("code") or item.get("retCode") or "0").strip() in {"", "0"}
    if normalized_exchange == "bitget":
        return str(item.get("code") or item.get("errorCode") or "0").strip() in {"", "0", "00000"}
    if normalized_exchange == "hyperliquid":
        resting = item.get("resting") if isinstance(item, dict) else None
        filled = item.get("filled") if isinstance(item, dict) else None
        return isinstance(resting, dict) or isinstance(filled, dict)
    return True


def _batch_result_error_text(exchange: str, item: Any) -> str:
    if not isinstance(item, dict):
        return str(item)
    normalized_exchange = str(exchange or "").strip().lower()
    if normalized_exchange == "gateio":
        return str(item.get("label") or item.get("message") or item)
    if normalized_exchange == "okx":
        return str(item.get("sMsg") or item)
    if normalized_exchange == "bybit":
        return str(item.get("msg") or item.get("retMsg") or item)
    if normalized_exchange == "bitget":
        return str(item.get("msg") or item.get("errorMsg") or item)
    if normalized_exchange == "hyperliquid":
        return str(item.get("error") or item)
    return str(item.get("msg") or item.get("message") or item)


def _should_batch_fallback_to_gtc(exchange: str, item: Any) -> bool:
    error = ValueError(f"{_batch_result_error_text(exchange, item)} {item!r}")
    return is_confirmed_rejection(error) and _is_post_only_reject_error(error)


def _check_batch_placement_failures(exchange, failures):
    for result in failures:
        error = ValueError(f"{_batch_result_error_text(exchange, result)} {result!r}")
        if not is_confirmed_rejection(error):
            raise unknown_order(_extract_batch_order_id_from_result(exchange, result)) from error
    if failures:
        raise ValueError(_batch_result_error_text(exchange, failures[0]))


async def _submit_batch_gtc_fallback(ctx: Dict[str, Any], item: Dict[str, Any]) -> None:
    desired = item["desired"]
    fallback_record_id = _append_fallback_record(
        ctx["stats"],
        reason_text=fi18n('ui.backend.text.plan_both_grid01_place_interval_order_001'),
        action_text=fi18n('ui.backend.text.plan_both_grid01_place_interval_order_002'),
        qty_coin=_to_float(desired.get("qty_coin"), 0.0),
        base_coin=ctx["base_coin"],
        grid_price=_to_float(desired.get("price"), 0.0),
    )
    try:
        await _submit_interval_order(
            ctx,
            item["interval"],
            desired,
            post_only=False,
            time_in_force="GTC",
            execution_identity="taker",
            fee_rate_pct=ctx["taker_fee_rate"],
            fallback_record_id=fallback_record_id,
        )
        _log(
            ctx["task_id"],
            log_message(
                'plans_plan_both_grid01.submit_batch_gtc_fallback_01',
                f"{desired.get('label') or '--'}",
                f"{_format_qty(_to_float(desired.get('qty_coin'), 0.0), ctx['base_coin'])}",
                f"{_format_price(_to_float(desired.get('price'), 0.0))}",
            ),
        )
    except Exception as fallback_exc:
        _update_fallback_record(
            ctx["stats"],
            fallback_record_id,
            actual_identity=fi18n('ui.backend.text.plan_both_grid01_place_interval_order_004'),
            status="FAILED",
        )
        raise Exception(fi18n('ui.backend.text.plan_both_grid01_submit_batch_gtc_fallback_002', {'p0': str(fallback_exc)})) from fallback_exc


async def _batch_place_seed_orders(ctx: Dict[str, Any], prepared_orders: List[Dict[str, Any]]) -> None:
    if not prepared_orders:
        return
    client = getattr(ctx["adapter"], "client", None)
    exchange = str(ctx.get("exchange") or "").strip().lower()
    symbol = ctx["full_symbol"]

    async def _watch_registered(order_items: List[Dict[str, Any]]) -> None:
        for order_item in order_items:
            await grid01_order_ws_hub.watch_order(
                ctx["task_id"],
                ctx,
                order_item["interval"]["active_order"],
            )

    if exchange == "binance" and client is not None:
        for chunk in _chunk_list(prepared_orders, 5):
            request = build_grid01_batch_place_request(exchange, client, symbol, chunk, ctx["task_id"])
            resting_items: List[Dict[str, Any]] = []
            fallback_items: List[Dict[str, Any]] = []
            failures = []
            response = await execute_grid01_batch_place(exchange, client, request)
            if not isinstance(response, list) or len(response) != len(chunk):
                raise unknown_order()
            for item, result in zip(chunk, response):
                order_id = _extract_batch_order_id_from_result(exchange, result)
                if not order_id and _should_batch_fallback_to_gtc(exchange, result):
                    fallback_items.append(item)
                    continue
                if not order_id:
                    failures.append(result)
                    continue
                _set_interval_active_order(
                    ctx,
                    item["interval"],
                    item["desired"],
                    order_id=order_id,
                    price=item["price"],
                    qty_coin_aligned=item["qty_coin_aligned"],
                    order_qty=item["order_qty"],
                    post_only=True,
                    execution_identity="maker",
                    fee_rate_pct=ctx["maker_fee_rate"],
                )
                resting_items.append(item)
            await _watch_registered(resting_items)
            _check_batch_placement_failures(exchange, failures)
            for item in fallback_items:
                await _submit_batch_gtc_fallback(ctx, item)
        return

    if exchange == "okx" and client is not None:
        for chunk in _chunk_list(prepared_orders, 20):
            request = build_grid01_batch_place_request(exchange, client, symbol, chunk, ctx["task_id"])
            resting_items: List[Dict[str, Any]] = []
            fallback_items: List[Dict[str, Any]] = []
            failures = []
            response = await execute_grid01_batch_place(exchange, client, request)
            data = response.get("data") if isinstance(response, dict) else None
            if not isinstance(data, list) or len(data) != len(chunk):
                raise unknown_order()
            for item, result in zip(chunk, data):
                if not isinstance(result, dict):
                    failures.append(result)
                    continue
                detail_code = str(result.get("sCode") or "").strip()
                if detail_code not in {"", "0"}:
                    if _should_batch_fallback_to_gtc(exchange, result):
                        fallback_items.append(item)
                        continue
                    failures.append(result)
                    continue
                order_id = _extract_batch_order_id_from_result(exchange, result)
                if not order_id:
                    failures.append(result)
                    continue
                _set_interval_active_order(
                    ctx,
                    item["interval"],
                    item["desired"],
                    order_id=order_id,
                    price=item["price"],
                    qty_coin_aligned=item["qty_coin_aligned"],
                    order_qty=item["order_qty"],
                    post_only=True,
                    execution_identity="maker",
                    fee_rate_pct=ctx["maker_fee_rate"],
                )
                resting_items.append(item)
            await _watch_registered(resting_items)
            _check_batch_placement_failures(exchange, failures)
            for item in fallback_items:
                await _submit_batch_gtc_fallback(ctx, item)
        return

    if exchange == "bybit" and client is not None:
        for chunk in _chunk_list(prepared_orders, 10):
            request = build_grid01_batch_place_request(exchange, client, symbol, chunk, ctx["task_id"])
            resting_items: List[Dict[str, Any]] = []
            fallback_items: List[Dict[str, Any]] = []
            failures = []
            response = await execute_grid01_batch_place(exchange, client, request)
            rows = _extract_batch_items(exchange, response)
            if len(rows) != len(chunk):
                raise unknown_order()
            for item, result in zip(chunk, rows):
                if not _is_batch_result_success(exchange, result):
                    if _should_batch_fallback_to_gtc(exchange, result):
                        fallback_items.append(item)
                        continue
                    failures.append(result)
                    continue
                order_id = _extract_batch_order_id_from_result(exchange, result)
                if not order_id:
                    failures.append(result)
                    continue
                _set_interval_active_order(
                    ctx,
                    item["interval"],
                    item["desired"],
                    order_id=order_id,
                    price=item["price"],
                    qty_coin_aligned=item["qty_coin_aligned"],
                    order_qty=item["order_qty"],
                    post_only=True,
                    execution_identity="maker",
                    fee_rate_pct=ctx["maker_fee_rate"],
                )
                resting_items.append(item)
            await _watch_registered(resting_items)
            _check_batch_placement_failures(exchange, failures)
            for item in fallback_items:
                await _submit_batch_gtc_fallback(ctx, item)
        return

    if exchange == "gateio" and client is not None:
        for chunk in _chunk_list(prepared_orders, 10):
            request = build_grid01_batch_place_request(exchange, client, symbol, chunk, ctx["task_id"])
            resting_items: List[Dict[str, Any]] = []
            fallback_items: List[Dict[str, Any]] = []
            failures = []
            response = await execute_grid01_batch_place(exchange, client, request)
            rows = _extract_batch_items(exchange, response)
            if len(rows) != len(chunk):
                raise unknown_order()
            for item, result in zip(chunk, rows):
                result_dict = result if isinstance(result, dict) else {}
                if not _is_batch_result_success(exchange, result_dict):
                    if _should_batch_fallback_to_gtc(exchange, result_dict):
                        fallback_items.append(item)
                        continue
                    failures.append(result_dict)
                    continue
                order_id = _extract_batch_order_id_from_result(exchange, result_dict)
                if not order_id:
                    failures.append(result_dict)
                    continue
                _set_interval_active_order(
                    ctx,
                    item["interval"],
                    item["desired"],
                    order_id=order_id,
                    price=item["price"],
                    qty_coin_aligned=item["qty_coin_aligned"],
                    order_qty=item["order_qty"],
                    post_only=True,
                    execution_identity="maker",
                    fee_rate_pct=ctx["maker_fee_rate"],
                )
                resting_items.append(item)
            await _watch_registered(resting_items)
            _check_batch_placement_failures(exchange, failures)
            for item in fallback_items:
                await _submit_batch_gtc_fallback(ctx, item)
        return

    if exchange == "bitget" and client is not None:
        for chunk in _chunk_list(prepared_orders, 50):
            request = build_grid01_batch_place_request(exchange, client, symbol, chunk, ctx["task_id"])
            resting_items: List[Dict[str, Any]] = []
            fallback_items: List[Dict[str, Any]] = []
            failures = []
            response = await execute_grid01_batch_place(exchange, client, request)
            client_oid_map = request["client_oid_map"]
            data = response.get("data") if isinstance(response, dict) else None
            if not isinstance(data, dict):
                raise unknown_order()
            success_rows = data.get("successList") or data.get("orderInfo") or []
            failed_rows = data.get("failureList") or []
            if not isinstance(success_rows, list) or not isinstance(failed_rows, list):
                raise unknown_order()
            seen_client_oids = set()
            for result in success_rows:
                if not isinstance(result, dict):
                    continue
                client_oid = str(result.get("clientOid") or "").strip()
                item = client_oid_map.get(client_oid)
                if item is None:
                    continue
                seen_client_oids.add(client_oid)
                order_id = _extract_batch_order_id_from_result(exchange, result)
                if not order_id:
                    failures.append(result)
                    continue
                _set_interval_active_order(
                    ctx,
                    item["interval"],
                    item["desired"],
                    order_id=order_id,
                    price=item["price"],
                    qty_coin_aligned=item["qty_coin_aligned"],
                    order_qty=item["order_qty"],
                    post_only=True,
                    execution_identity="maker",
                    fee_rate_pct=ctx["maker_fee_rate"],
                )
                resting_items.append(item)
            for result in failed_rows:
                if not isinstance(result, dict):
                    continue
                client_oid = str(result.get("clientOid") or "").strip()
                item = client_oid_map.get(client_oid)
                if item is None:
                    continue
                seen_client_oids.add(client_oid)
                if _should_batch_fallback_to_gtc(exchange, result):
                    fallback_items.append(item)
                    continue
                failures.append(result)
            if len(seen_client_oids) != len(chunk):
                failures.append(None)
            await _watch_registered(resting_items)
            _check_batch_placement_failures(exchange, failures)
            for item in fallback_items:
                await _submit_batch_gtc_fallback(ctx, item)
        return

    if exchange == "hyperliquid" and client is not None:
        for chunk in _chunk_list(prepared_orders, 20):
            request = build_grid01_batch_place_request(exchange, client, symbol, chunk, ctx["task_id"])
            resting_items: List[Dict[str, Any]] = []
            fallback_items: List[Dict[str, Any]] = []
            failures = []
            response = await execute_grid01_batch_place(exchange, client, request)
            rows = _extract_batch_items(exchange, response)
            if len(rows) != len(chunk):
                raise unknown_order()
            for item, result in zip(chunk, rows):
                if not _is_batch_result_success(exchange, result):
                    if _should_batch_fallback_to_gtc(exchange, result):
                        fallback_items.append(item)
                        continue
                    failures.append(result)
                    continue
                order_id = _extract_batch_order_id_from_result(exchange, {"response": {"data": {"statuses": [result]}}})
                if not order_id:
                    order_id = _extract_batch_order_id_from_result(exchange, result)
                if not order_id:
                    failures.append(result)
                    continue
                _set_interval_active_order(
                    ctx,
                    item["interval"],
                    item["desired"],
                    order_id=order_id,
                    price=item["price"],
                    qty_coin_aligned=item["qty_coin_aligned"],
                    order_qty=item["order_qty"],
                    post_only=True,
                    execution_identity="maker",
                    fee_rate_pct=ctx["maker_fee_rate"],
                )
                resting_items.append(item)
            await _watch_registered(resting_items)
            _check_batch_placement_failures(exchange, failures)
            for item in fallback_items:
                await _submit_batch_gtc_fallback(ctx, item)
        return

    raise Exception(fi18n('ui.backend.text.plan_both_grid01_batch_place_seed_orders_014', {'p0': str(exchange or fi18n('ui.backend.text.grid01_batch_payloads_build_grid01_batch_place_request_001'))}))


async def _seed_grid_orders(ctx: Dict[str, Any]) -> None:
    return await _shared_seed_grid_orders(ctx, batch_place_seed_orders=_batch_place_seed_orders, prepare_interval_order_payload=_prepare_interval_order_payload)


def _binance_cancel_snapshot(ctx, order_id, response):
    if not isinstance(response, dict) or str(response.get("orderId") or "") != order_id:
        return None
    raw_status = response.get("status")
    executed_qty = _to_float(response.get("executedQty"), -1.0)
    if _normalize_order_status(raw_status) != "CANCELLED" or not 0 <= executed_qty < float("inf"):
        return None
    return {
        "status": "CANCELLED",
        "filled_coin": driver_to_coin_quantity(ctx["adapter"], executed_qty, market_info=ctx.get("market_info")),
        "avg_price": _to_float(response.get("avgPrice"), 0.0),
        "raw_status": str(raw_status),
        "order_id": order_id,
    }


async def _batch_cancel_grid_orders(
    ctx: Dict[str, Any], cancellable_items: List[Dict[str, Any]], handled_ids: set,
) -> None:
    client = getattr(ctx["adapter"], "client", None)
    exchange = str(ctx.get("exchange") or "").strip().lower()
    symbol = ctx["full_symbol"]

    if exchange == "binance" and client is not None:
        for chunk in _chunk_list(cancellable_items, 10):
            request = build_grid01_batch_cancel_request(exchange, client, symbol, chunk)
            response = await execute_grid01_batch_cancel(exchange, client, request)
            rows = response if isinstance(response, list) else []
            items_by_id = {str(item["order"]["order_id"]): item for item in chunk}
            for result in rows:
                if not isinstance(result, dict) or str(result.get("code") or "").strip() not in {"", "0"}:
                    continue
                order_id = str(result.get("orderId") or "")
                item = items_by_id.get(order_id)
                if item is None or _normalize_order_status(result.get("status")) != "CANCELLED":
                    continue
                handled_ids.add(order_id)
                item["cancel_snapshot"] = _binance_cancel_snapshot(ctx, order_id, result)
        return

    if exchange == "okx" and client is not None:
        for chunk in _chunk_list(cancellable_items, 20):
            request = build_grid01_batch_cancel_request(exchange, client, symbol, chunk)
            response = await execute_grid01_batch_cancel(exchange, client, request)
            rows = _extract_batch_items(exchange, response)
            if len(rows) != len(chunk):
                raise Exception(fi18n('ui.backend.text.plan_both_grid01_batch_cancel_grid_orders_002'))
            for item, result in zip(chunk, rows):
                if not _is_batch_result_success(exchange, result):
                    continue
                handled_ids.add(str(item["order"]["order_id"]))
        return

    if exchange == "bybit" and client is not None:
        for chunk in _chunk_list(cancellable_items, 10):
            request = build_grid01_batch_cancel_request(exchange, client, symbol, chunk)
            response = await execute_grid01_batch_cancel(exchange, client, request)
            rows = _extract_batch_items(exchange, response)
            if len(rows) != len(chunk):
                raise Exception(fi18n('ui.backend.text.plan_both_grid01_batch_cancel_grid_orders_003'))
            for item, result in zip(chunk, rows):
                if not _is_batch_result_success(exchange, result):
                    continue
                handled_ids.add(str(item["order"]["order_id"]))
        return

    if exchange == "gateio" and client is not None:
        for chunk in _chunk_list(cancellable_items, 20):
            request = build_grid01_batch_cancel_request(exchange, client, symbol, chunk)
            response = await execute_grid01_batch_cancel(exchange, client, request)
            rows = response if isinstance(response, list) else []
            if len(rows) != len(chunk):
                raise Exception(fi18n('ui.backend.text.plan_both_grid01_batch_cancel_grid_orders_004'))
            for item, result in zip(chunk, rows):
                result_dict = result if isinstance(result, dict) else {}
                if not bool(result_dict.get("succeeded")):
                    continue
                handled_ids.add(str(item["order"]["order_id"]))
        return

    if exchange == "bitget" and client is not None:
        for chunk in _chunk_list(cancellable_items, 50):
            request = build_grid01_batch_cancel_request(exchange, client, symbol, chunk)
            response = await execute_grid01_batch_cancel(exchange, client, request)
            data = (response or {}).get("data") or {}
            success_rows = data.get("successList") or data.get("orderInfo") or []
            failed_rows = data.get("failureList") or []
            failed_map = {str((row or {}).get("orderId") or (row or {}).get("id") or ""): row for row in failed_rows if isinstance(row, dict)}
            for item in chunk:
                order_id = str(item["order"]["order_id"])
                if order_id in failed_map:
                    continue
                if success_rows:
                    success_ids = {str((row or {}).get("orderId") or (row or {}).get("id") or "") for row in success_rows if isinstance(row, dict)}
                    if order_id not in success_ids:
                        continue
                handled_ids.add(order_id)
        return

    if exchange == "hyperliquid" and client is not None:
        exchange_api = client._ensure_exchange()
        market = client.market(symbol)
        coin = client._market_coin(market)
        for chunk in _chunk_list(cancellable_items, 20):
            request = [{"coin": coin, "oid": int(item["order"]["order_id"]) if str(item["order"]["order_id"]).isdigit() else item["order"]["order_id"]} for item in chunk]
            response = await client._call_with_rate_limit_retry(exchange_api.bulk_cancel, request, label="grid01BulkCancel")
            statuses = (((response or {}).get("response") or {}).get("data") or {}).get("statuses") or []
            if len(statuses) != len(chunk):
                raise Exception(fi18n('ui.backend.text.plan_both_grid01_batch_cancel_grid_orders_005'))
            for item, result in zip(chunk, statuses):
                if not isinstance(result, str) or "success" not in result.lower():
                    continue
                handled_ids.add(str(item["order"]["order_id"]))
        return

    raise Exception(fi18n('ui.backend.text.plan_both_grid01_batch_cancel_grid_orders_006', {'p0': str(exchange or fi18n('ui.backend.text.grid01_batch_payloads_build_grid01_batch_place_request_001'))}))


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
            fee_rate_pct=ctx["maker_fee_rate"],
        )
        return
    except Exception as exc:
        if not _is_post_only_reject_error(exc):
            raise

        fallback_record_id = _append_fallback_record(
            ctx["stats"],
            reason_text=fi18n('ui.backend.text.plan_both_grid01_place_interval_order_001'),
            action_text=fi18n('ui.backend.text.plan_both_grid01_place_interval_order_002'),
            qty_coin=_to_float(desired.get("qty_coin"), 0.0),
            base_coin=ctx["base_coin"],
            grid_price=_to_float(desired.get("price"), 0.0),
        )
        try:
            await _submit_interval_order(
                ctx,
                interval,
                desired,
                post_only=False,
                time_in_force="GTC",
                execution_identity="taker",
                fee_rate_pct=ctx["taker_fee_rate"],
                fallback_record_id=fallback_record_id,
            )
            _log(
                ctx["task_id"],
                log_message(
                    'plans_plan_both_grid01.place_interval_order_with_runtime_fallback_01',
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
            raise Exception(fi18n('ui.backend.text.plan_both_grid01_place_interval_order_005', {'p0': str(exc), 'p1': str(fallback_exc)}))


async def _submit_terminal_post_only_gtc_fallback(
    ctx: Dict[str, Any],
    interval: Dict[str, Any],
    order_meta: Dict[str, Any],
    snapshot: Dict[str, Any],
) -> None:
    desired = _build_desired_order(ctx["runtime"], interval, ctx["per_order_qty"])
    if not desired:
        _defer_directional_entry(ctx["runtime"], interval, ctx["runtime"]["last_price"])
        return

    fallback_record_id = _append_fallback_record(
        ctx["stats"],
        reason_text=fi18n('ui.backend.text.plan_both_grid01_submit_terminal_post_only_gtc_fallback_001'),
        action_text=fi18n('ui.backend.text.plan_both_grid01_place_interval_order_002'),
        qty_coin=_to_float(desired.get("qty_coin"), 0.0),
        base_coin=ctx["base_coin"],
        grid_price=_to_float(desired.get("price"), 0.0),
    )
    try:
        await _submit_interval_order(
            ctx,
            interval,
            desired,
            post_only=False,
            time_in_force="GTC",
            execution_identity="taker",
            fee_rate_pct=ctx["taker_fee_rate"],
            fallback_record_id=fallback_record_id,
        )
        _log(
            ctx["task_id"],
            log_message(
                'plans_plan_both_grid01.submit_terminal_post_only_gtc_fallback_01',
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
        raise Exception(
            fi18n('ui.backend.text.plan_both_grid01_submit_terminal_post_only_gtc_fallback_003', {'p0': str(_build_terminal_order_reason_text(order_meta, snapshot)), 'p1': str(fallback_exc)})
        ) from fallback_exc


async def _poll_terminal_grid_orders(ctx: Dict[str, Any], current_price: float, last_price: float) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    return await _shared_poll_terminal_grid_orders(ctx, current_price, last_price, fetch_order_snapshot=_fetch_order_snapshot)


async def _cancel_all_grid_orders(ctx: Dict[str, Any]) -> Tuple[List[str], int, int]:
    async def cancel_one(order_meta):
        kwargs = {"task_id": ctx["task_id"]} if ctx["exchange"] in {"bybit", "okx", "hyperliquid"} else {}
        response = await ctx["adapter"].cancel_order(ctx["full_symbol"], order_meta["order_id"], **kwargs)
        if ctx["exchange"] == "binance":
            return _binance_cancel_snapshot(ctx, str(order_meta["order_id"]), response)
        return None

    async def record_terminal(interval, order_meta, snapshot):
        _sync_fallback_record_from_terminal(ctx["stats"], order_meta, snapshot)
        if _to_float(snapshot.get("filled_coin"), 0.0) > EPSILON:
            _apply_grid_fill(
                ctx["runtime"], ctx["stats"], interval, order_meta, snapshot,
                _resolve_grid_fill_fee_rate_pct(ctx, order_meta, snapshot),
            )
            _log_grid_fill(ctx, order_meta, snapshot)
        interval["active_order"] = None
        await grid01_order_ws_hub.drop_order(ctx["task_id"], ctx, order_meta)

    return await settle_grid_orders(
        ctx["runtime"]["intervals"],
        batch_cancel=lambda items, handled_ids: _batch_cancel_grid_orders(ctx, items, handled_ids),
        cancel_one=cancel_one,
        fetch_snapshot=lambda order, **kwargs: _fetch_order_snapshot(ctx, order, **kwargs),
        record_terminal=record_terminal,
        log_batch_error=lambda exc: _log(ctx["task_id"], log_message('plans_plan_both_grid01.cancel_all_grid_orders_01', str(exc))),
    )


async def _execute_direct_order(
    ctx: Dict[str, Any],
    *,
    side: str,
    action: str,
    qty_coin: float,
    execution_method: str,
    reason_label: str,
    use_cancel_event: bool = True,
) -> Tuple[float, float]:
    if qty_coin <= EPSILON:
        return 0.0, 0.0

    driver_cancel_event = ctx["cancel_event"] if use_cancel_event else asyncio.Event()
    qty_coin_aligned = adjust_coin_quantity(
        ctx["adapter"],
        qty_coin,
        market_info=ctx.get("market_info"),
        round_mode="floor",
    )
    if qty_coin_aligned <= EPSILON:
        return 0.0, 0.0

    driver_mode = "LIMIT_CHASE" if execution_method == "CHASE" else "MARKET"
    execution = await order_driver.execute_order(
        exchange=ctx["exchange"],
        client=ctx["adapter"].client,
        symbol=ctx["full_symbol"],
        side=side,
        action=action,
        amount=qty_coin_aligned,
        mode=driver_mode,
        market_type="FUTURES",
        timeout=GRID01_LIMIT_CHASE_TIMEOUT_SECONDS,
        timeout_behavior=GRID01_LIMIT_CHASE_TIMEOUT_BEHAVIOR,
        step_size=ctx["step_size"],
        tick_size=ctx["tick_size"],
        task_id=_grid01_log_tag(ctx["task_id"]),
        cancel_event=driver_cancel_event,
        chase_interval=1.0,
        feed_task_id=ctx["task_id"],
        account_name=ctx.get("account"),
        reference_symbol=ctx.get("ws_symbol") or ctx["full_symbol"],
    )
    filled_order_qty, _ = execution
    filled_coin = _to_float(filled_order_qty, 0.0)
    priced_qty, priced_value = execution_priced_fill(execution)
    avg_price = complete_fill_average(filled_coin, priced_qty, priced_value)
    if filled_coin > EPSILON and not avg_price:
        ctx["unconfirmed_grid_fill"] = True
        require_confirmed_fill(None, filled_coin, avg_price)
    if filled_coin > EPSILON and avg_price > 0:
        qty_text = _format_qty(filled_coin, ctx["base_coin"])
        price_text = _format_price(avg_price)
        method_text = _resolve_execution_method_text(execution_method)
        _log(ctx["task_id"], log_message(
            'plans_plan_both_grid01.execute_direct_order_01',
            f"{reason_label}",
            f"{qty_text}",
            f"{price_text}",
            f"{method_text}",
        ))
        _append_history_process_fill(
            ctx["stats"],
            direction=_resolve_history_process_direction(action, side),
            filled_coin=filled_coin,
            avg_price=avg_price,
        )
    return filled_coin, avg_price


async def _execute_create_behavior(ctx: Dict[str, Any], current_price: float) -> None:
    runtime = ctx["runtime"]
    interval_indices = _get_startup_interval_indices(runtime, current_price)
    if not interval_indices or ctx["create_behavior"] == "NONE":
        return

    total_qty = ctx["per_order_qty"] * len(interval_indices)
    create_qty_text = _format_qty(total_qty, ctx["base_coin"])
    behavior_text = fi18n('ui.backend.text.plan_both_grid01_execute_create_behavior_001') if ctx["create_behavior"] == "MARKET" else fi18n('ui.backend.text.plan_both_grid01_execute_create_behavior_002')
    ctx["task"]["status"] = "PENDING"
    ctx["task"]["progress"] = fi18n('ui.backend.text.plan_both_grid01_execute_create_behavior_003', {'p0': str(behavior_text), 'p1': str(create_qty_text)})

    side = "BUY" if ctx["grid_type"] == "LONG" else "SELL"
    position_side = "LONG" if ctx["grid_type"] == "LONG" else "SHORT"
    fee_rate_pct = ctx["maker_fee_rate"] if ctx["create_behavior"] == "CHASE" else ctx["taker_fee_rate"]
    filled_coin, avg_price = await _execute_direct_order(
        ctx,
        side=side,
        action="OPEN",
        qty_coin=total_qty,
        execution_method=ctx["create_behavior"],
        reason_label=fi18n('ui.backend.text.plan_both_grid01_execute_create_behavior_004'),
    )
    if filled_coin <= EPSILON or avg_price <= 0:
        raise Exception(fi18n('ui.backend.text.plan_both_grid01_execute_create_behavior_005'))

    _add_fee(ctx["stats"], filled_coin, avg_price, fee_rate_pct)
    leftover_qty = _allocate_startup_fill(
        runtime,
        interval_indices,
        filled_coin,
        avg_price,
        ctx["per_order_qty"],
        position_side,
    )
    if leftover_qty > EPSILON:
        _log(ctx["task_id"], log_message('plans_plan_both_grid01.execute_create_behavior_01', f"{leftover_qty:.8f}"))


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

    fee_rate_pct = ctx["maker_fee_rate"] if execution_method == "CHASE" else ctx["taker_fee_rate"]

    if long_qty > EPSILON:
        try:
            filled_coin, avg_price = await _execute_direct_order(
                ctx,
                side="SELL",
                action="CLOSE",
                qty_coin=long_qty,
                execution_method=execution_method,
                reason_label=fi18n('ui.backend.text.plan_both_grid01_close_all_positions_001', {'p0': str(reason_label)}),
                use_cancel_event=False,
            )
            if filled_coin <= EPSILON or avg_price <= 0:
                errors.append(fi18n('ui.backend.text.plan_both_grid01_close_all_positions_002', {'p0': str(reason_label)}))
            else:
                _add_fee(ctx["stats"], filled_coin, avg_price, fee_rate_pct)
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
                use_cancel_event=False,
            )
            if filled_coin <= EPSILON or avg_price <= 0:
                errors.append(fi18n('ui.backend.text.plan_both_grid01_close_all_positions_006', {'p0': str(reason_label)}))
            else:
                _add_fee(ctx["stats"], filled_coin, avg_price, fee_rate_pct)
                remaining = _apply_mass_close_fill(ctx["stats"], intervals, "SHORT", filled_coin, avg_price)
                if remaining > EPSILON:
                    errors.append(fi18n('ui.backend.text.plan_both_grid01_close_all_positions_007', {'p0': str(reason_label), 'p1': format(remaining, f'.8f'), 'p2': str(ctx['base_coin'])}))
        except Exception as exc:
            errors.append(fi18n('ui.backend.text.plan_both_grid01_close_all_positions_008', {'p0': str(reason_label), 'p1': str(exc)}))

    return errors


def _is_manual_stop_requested(task: Dict[str, Any]) -> bool:
    return bool(task.get("_grid01_manual_stop_requested"))


def _resolve_stop_reason(task: Dict[str, Any], default_reason: str = fi18n('ui.backend.text.plan_both_grid01_resolve_stop_reason_001')) -> str:
    text = str(task.get("_grid01_manual_stop_reason") or "").strip()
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
    execution_text = fi18n('ui.backend.text.strangle_local_chase_exec') if str(execution_method or "").strip().upper() == "CHASE" else fi18n('ui.backend.text.market_order_style')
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
        execution_text = fi18n('ui.backend.text.strangle_local_chase_exec') if control_config["take_profit_execution"] == "CHASE" else fi18n('ui.backend.text.market_order_style')
        return fi18n('ui.backend.text.plan_both_grid01_build_settling_close_progress_001', {'p0': str(reason_prefix), 'p1': str(execution_text), 'p2': str(qty_text)})
    if reason_kind == "SL":
        execution_text = fi18n('ui.backend.text.strangle_local_chase_exec') if control_config["stop_loss_execution"] == "CHASE" else fi18n('ui.backend.text.market_order_style')
        return fi18n('ui.backend.text.plan_both_grid01_build_settling_close_progress_002', {'p0': str(reason_prefix), 'p1': str(execution_text), 'p2': str(qty_text)})
    if control_config["terminate_behavior"] == "MARKET_CLOSE_ALL":
        return fi18n('ui.backend.text.plan_both_grid01_build_settling_close_progress_003', {'p0': str(reason_prefix), 'p1': str(qty_text)})
    if control_config["terminate_behavior"] == "CHASE_CLOSE_ALL":
        return fi18n('ui.backend.text.plan_both_grid01_build_settling_close_progress_004', {'p0': str(reason_prefix), 'p1': str(qty_text)})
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
    reason_text = normalize_grid01_reason_text(ctx.get("exchange"), reason_text)
    settle_reason_prefix = _resolve_settling_reason_prefix(reason_kind, reason_text)
    control_config = _resolve_runtime_control_config(ctx)

    task["status"] = "SETTLING"
    task["progress"] = fi18n('ui.backend.text.plan_both_grid01_settle_and_finalize_001', {'p0': str(settle_reason_prefix)})
    _log(ctx["task_id"], log_message('plans_plan_both_grid01.settle_and_finalize_04', f"{reason_kind}", f"{reason_text}"))

    cancel_errors, cancel_attempts, confirmed_orders = await _cancel_all_grid_orders(ctx)
    if cancel_attempts > 0:
        if cancel_errors:
            _log(ctx["task_id"], log_message(
                'plans_plan_both_grid01.settle_and_finalize_03',
                f"{confirmed_orders}",
                f"{len(cancel_errors)}",
            ))
        else:
            _log(ctx["task_id"], log_message('plans_plan_both_grid01.settle_and_finalize_02', f"{confirmed_orders}"))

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
    elif control_config["terminate_behavior"] == "CHASE_CLOSE_ALL":
        terminate_target_qty = _get_total_open_position_qty(runtime["intervals"])
        task["progress"] = _build_settling_close_progress(ctx, reason_kind, settle_reason_prefix, control_config)
        close_errors = await _close_all_positions(
            ctx,
            execution_method="CHASE",
            reason_label=fi18n('ui.backend.text.plan_both_grid01_settle_and_finalize_008'),
        )
        final_progress_override = _build_terminate_close_final_progress(
            ctx,
            reason_kind=reason_kind,
            reason_text=reason_text,
            execution_method="CHASE",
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
    _log(ctx["task_id"], log_message('plans_plan_both_grid01.settle_and_finalize_01', f"{final_status}", f"{task['progress']}"))


def _record_grid_cycle_fill(ctx, interval, order_meta, snapshot):
    _apply_grid_fill(
        ctx["runtime"], ctx["stats"], interval, order_meta, snapshot,
        _resolve_grid_fill_fee_rate_pct(ctx, order_meta, snapshot),
    )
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
    quote_currency = str(kwargs.get("quote_currency") or kwargs.get("quoteCurrency") or "").strip().upper()
    base_coin, quote_coin, normalized_symbol = _split_symbol(kwargs.get("symbol"), quote_currency)
    if quote_coin:
        quote_currency = quote_coin

    task.setdefault("params", {})
    task["params"]["symbol"] = normalized_symbol

    lower_price = _to_float(kwargs.get("priceLower") or kwargs.get("price_lower"), 0.0)
    upper_price = _to_float(kwargs.get("priceUpper") or kwargs.get("price_upper"), 0.0)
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
    maker_fee_rate = _to_float(kwargs.get("makerFeeRate") or kwargs.get("maker_fee_rate"), 0.0)
    taker_fee_rate = _to_float(kwargs.get("takerFeeRate") or kwargs.get("taker_fee_rate"), maker_fee_rate)
    leverage_text = _resolve_leverage_text(
        kwargs.get("leverage")
        or kwargs.get("leverageText")
        or kwargs.get("leverage_text")
        or task.get("params", {}).get("leverage")
    )

    trigger_price = _to_float(kwargs.get("triggerPrice") or kwargs.get("trigger_price"), 0.0)
    trigger_condition = str(kwargs.get("triggerCondition") or kwargs.get("trigger_condition") or ">=").strip()
    rsi_mode = str(kwargs.get("rsiMode") or kwargs.get("rsi_mode") or "NONE").strip().upper()
    rsi_threshold = _to_float(kwargs.get("rsiThreshold") or kwargs.get("rsi_threshold"), 0.0)
    rsi_timeframe = str(kwargs.get("rsiTimeframe") or kwargs.get("rsi_timeframe") or "15m").strip()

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
    take_profit_execution = _normalize_execution_method(
        kwargs.get("takeProfitExecution") or kwargs.get("take_profit_execution"),
        "CHASE",
    )
    stop_loss_execution = _normalize_execution_method(
        kwargs.get("stopLossExecution") or kwargs.get("stop_loss_execution"),
        "MARKET",
    )

    task["params"]["takeProfitExecution"] = take_profit_execution
    task["params"]["takeProfitExecutionText"] = _resolve_execution_method_text(take_profit_execution)
    task["params"]["stopLossExecution"] = stop_loss_execution
    task["params"]["stopLossExecutionText"] = _resolve_execution_method_text(stop_loss_execution)
    task["params"]["terminateBehavior"] = terminate_behavior
    if leverage_text:
        task["params"]["leverage"] = leverage_text

    line_prices = _build_line_prices(lower_price, upper_price, grid_count, distribution)
    task["params"]["linePrices"] = line_prices
    task["params"]["gridType"] = grid_type
    task["params"]["gridDistribution"] = distribution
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
        task["error"] = fi18n('ui.backend.text.plan_both_grid01_run_001')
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
            hyperliquid_dex_type=kwargs.get("hyperliquid_dex_type") or kwargs.get("hyperliquidDexType") or "",
        )
        if leverage_text:
            task["progress"] = fi18n('ui.backend.text.plan_both_grid01_run_004')
            try:
                await _apply_initial_leverage(adapter, full_symbol, leverage_text, task_id)
            except Exception as exc:
                task["status"] = "FAILED"
                task["error"] = fi18n('ui.backend.text.plan_both_grid01_run_005', {'p0': str(exc)})
                task["progress"] = fi18n('ui.backend.text.plan_both_grid01_run_006')
                _log(task_id, log_message('plans_plan_both_grid01.run_03', f"{exc}"))
                return
        await feed.subscribe(exchange, ws_symbol)

        step_size = str(market_info.get("step_size") or kwargs.get("stepSize") or kwargs.get("step_size") or "0")
        tick_size = str(market_info.get("tick_size") or kwargs.get("tickSize") or kwargs.get("tick_size") or "0")
        min_notional = _to_float(
            market_info.get("min_notional") or kwargs.get("minNotional") or kwargs.get("min_notional"),
            0.0,
        )
        contract_size = _to_float(
            market_info.get("contract_size") or kwargs.get("contractSize") or kwargs.get("contract_size"),
            1.0,
        )

        task["params"]["stepSize"] = step_size
        task["params"]["tickSize"] = tick_size
        task["params"]["minNotional"] = min_notional
        task["params"]["contractSize"] = contract_size

        async def read_start_price():
            return await _get_current_price(
                exchange, ws_symbol, full_symbol, adapter, task_id,
                source_timeout=GRID01_START_PRICE_REQUEST_SECONDS / 3,
            )

        has_price_trigger = trigger_price > 0
        has_rsi_trigger = rsi_mode in {"<=", ">="} and rsi_threshold > 0
        has_activation = has_price_trigger or has_rsi_trigger
        start_price_deadline = None if has_activation else asyncio.get_running_loop().time() + GRID01_START_PRICE_WAIT_SECONDS
        current_price = await _read_grid01_start_price(
            read_start_price, cancel_event, min(GRID01_START_PRICE_REQUEST_SECONDS, GRID01_START_PRICE_WAIT_SECONDS),
        )
        runtime = _build_runtime(grid_type, line_prices, current_price)
        task["_grid01_runtime"] = runtime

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
            "ws_symbol": ws_symbol,
            "full_symbol": full_symbol,
            "kline_symbol": _resolve_kline_symbol(exchange, ws_symbol, full_symbol),
            "base_coin": base_coin,
            "quote_currency": quote_currency,
            "grid_type": grid_type,
            "lower_price": lower_price,
            "upper_price": upper_price,
            "investment_amount": investment_amount,
            "per_order_qty": per_order_qty,
            "maker_fee_rate": maker_fee_rate,
            "taker_fee_rate": taker_fee_rate,
            "step_size": step_size,
            "tick_size": tick_size,
            "contract_size": contract_size,
            "create_behavior": create_behavior,
            "trigger_price": trigger_price,
            "trigger_condition": trigger_condition,
            "rsi_mode": rsi_mode,
            "rsi_threshold": rsi_threshold,
            "rsi_timeframe": rsi_timeframe,
        }
        _log(task_id, log_message(
            'plans_plan_both_grid01.run_02',
            f"{normalized_symbol}",
            f"{lower_price}",
            f"{upper_price}",
            f"{grid_type}",
        ))

        _refresh_runtime_stats(ctx, current_price)

        if has_activation and not cancel_event.is_set():
            task["status"] = "WAITING"
            while True:
                if _is_manual_stop_requested(task) or cancel_event.is_set():
                    await _finalize_waiting_cancelled(ctx, _resolve_stop_reason(task), current_price)
                    return
                if consume_skip_builtin_activation(task):
                    task["status"] = "RUNNING"
                    task["progress"] = fi18n('ui.backend.text.flip_skip_builtin_activation_started')
                    break
                current_price = await _read_grid01_start_price(
                    read_start_price, cancel_event, GRID01_START_PRICE_REQUEST_SECONDS,
                )
                if current_price > 0:
                    _set_neutral_reference(runtime, current_price)
                    runtime["last_price"] = current_price
                    runtime["running_price"] = current_price
                current_rsi = None
                if has_rsi_trigger:
                    current_rsi = await _get_current_rsi(adapter, ctx["kline_symbol"], rsi_timeframe)
                    stats["current_rsi"] = current_rsi

                _refresh_runtime_stats(ctx, current_price)

                if _is_manual_stop_requested(task) or cancel_event.is_set():
                    await _finalize_waiting_cancelled(ctx, _resolve_stop_reason(task), current_price)
                    return

                progress_text, triggered = _build_waiting_progress(ctx, current_price, current_rsi)
                task["progress"] = progress_text
                if triggered:
                    break
                await asyncio.sleep(1.0)

        if _is_manual_stop_requested(task) or cancel_event.is_set():
            await _finalize_waiting_cancelled(ctx, _resolve_stop_reason(task), runtime.get("last_price", current_price))
            return

        task["status"] = "PENDING"
        task["progress"] = fi18n('ui.backend.text.grid01_waiting_start_price')
        current_price = await _wait_grid01_start_price(read_start_price, cancel_event, deadline=start_price_deadline)
        if _is_manual_stop_requested(task) or cancel_event.is_set():
            await _finalize_waiting_cancelled(ctx, _resolve_stop_reason(task), current_price)
            return
        if current_price <= 0:
            await _finalize_waiting_failed(ctx, fi18n('ui.backend.text.grid01_start_price_unavailable'), current_price)
            return
        _set_neutral_reference(runtime, current_price)
        runtime["last_price"] = current_price
        runtime["running_price"] = current_price
        runtime["last_trigger_price"] = current_price
        _refresh_runtime_stats(ctx, current_price)

        if grid_type != "NEUTRAL" and create_behavior in {"MARKET", "CHASE"}:
            try:
                await _execute_create_behavior(ctx, current_price)
                _refresh_runtime_stats(ctx, current_price)
            except Exception as exc:
                await _settle_and_finalize(
                    ctx,
                    reason_kind="ERROR",
                    reason_text=fi18n('ui.backend.text.plan_both_grid01_run_009', {'p0': str(exc)}),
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
        task["progress"] = fi18n('ui.backend.text.plan_both_grid01_run_010')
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
            drop_order=grid01_order_ws_hub.drop_order,
            sync_fallback=_sync_fallback_record_from_terminal,
            record_fill=_record_grid_cycle_fill,
            recover_post_only=_submit_terminal_post_only_gtc_fallback,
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
            if isinstance(exc, FillEvidenceError):
                ctx["unconfirmed_grid_fill"] = True
            await _settle_and_finalize(
                ctx,
                reason_kind="ERROR",
                reason_text=fi18n('ui.backend.text.plan_both_grid01_run_014', {'p0': str(exc)}),
                current_price=current_price,
            )
        else:
            task["status"] = "FAILED"
            task["error"] = fi18n('ui.backend.text.plan_both_grid01_run_015', {'p0': str(exc)})
            task["progress"] = fi18n('ui.backend.text.plan_both_grid01_run_016')
        _log(task_id, log_message('plans_plan_both_grid01.run_01', f"{exc}"))

    finally:
        try:
            await grid01_order_ws_hub.release_task(task_id)
        except (Exception, asyncio.CancelledError):
            pass
        if exchange and ws_symbol:
            try:
                await feed.unsubscribe(exchange, ws_symbol)
            except Exception:
                pass
        if adapter:
            try:
                await adapter.close_client()
            except Exception:
                pass
