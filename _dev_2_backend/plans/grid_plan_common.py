from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from main_app.frontend_i18n import frontend_i18n as fi18n, frontend_i18n_error_text
from plans.grid_fill_evidence import grid_terminal_fill_error, grid_terminal_fill_missing


EPSILON = 1e-10


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        text = str(value).strip()
        if text == "":
            return default
        return float(text)
    except Exception:
        return default


def _to_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value))
    except Exception:
        return default


def _normalize_grid_type(raw: Any) -> str:
    value = str(raw or "").strip().upper()
    return value if value in {"LONG", "SHORT", "NEUTRAL"} else "NEUTRAL"


def _normalize_distribution(raw: Any) -> str:
    value = str(raw or "").strip().upper()
    return value if value in {"ARITH", "GEOM"} else "ARITH"


def _normalize_condition_mode(raw: Any, valid_modes: List[str]) -> str:
    value = str(raw or "").strip().upper()
    return value if value in valid_modes else "NONE"


def _normalize_price(value: float) -> float:
    if value <= 0:
        return 0.0
    try:
        return float(f"{value:.10f}".rstrip("0").rstrip("."))
    except Exception:
        return value


def _format_price(value: float) -> str:
    if value <= 0:
        return "--"
    return str(_normalize_price(value))


def _format_signed_metric(value: float, suffix: str = "") -> str:
    abs_text = _format_price(abs(value))
    if abs_text == "--":
        abs_text = "0"
    sign = "+" if value >= 0 else "-"
    return f"{sign}{abs_text}{suffix}"


def _resolve_trigger_compare_symbol(reason_kind: str, metric_mode: str, grid_type: str) -> str:
    normalized_reason = str(reason_kind or "").strip().upper()
    normalized_mode = str(metric_mode or "").strip().upper()
    normalized_grid_type = str(grid_type or "").strip().upper()

    if normalized_mode == "PRICE" and normalized_grid_type == "NEUTRAL":
        return fi18n('ui.backend.text.plan_both_grid01_resolve_trigger_compare_symbol_001')

    if normalized_reason == "TP":
        if normalized_mode == "PRICE" and normalized_grid_type == "SHORT":
            return fi18n('ui.backend.text.plan_both_grid01_resolve_trigger_compare_symbol_002')
        return fi18n('ui.backend.text.plan_both_grid01_resolve_trigger_compare_symbol_003')

    if normalized_mode == "PRICE" and normalized_grid_type == "SHORT":
        return fi18n('ui.backend.text.plan_both_grid01_resolve_trigger_compare_symbol_003')
    return fi18n('ui.backend.text.plan_both_grid01_resolve_trigger_compare_symbol_002')


def _build_trigger_reason(
    reason_kind: str,
    metric_label: str,
    actual_text: str,
    compare_symbol: str,
    target_text: str,
) -> str:
    prefix = fi18n('ui.backend.text.plan_both_grid01_build_trigger_reason_001') if str(reason_kind or "").upper() == "TP" else fi18n('ui.backend.text.plan_both_grid01_build_trigger_reason_002')
    return fi18n('ui.backend.text.plan_both_grid01_build_trigger_reason_003', {'p0': str(prefix), 'p1': str(metric_label), 'p2': str(actual_text), 'p3': str(compare_symbol), 'p4': str(target_text)})


def _format_qty(value: float, base_coin: str) -> str:
    if abs(value) <= EPSILON:
        return fi18n('ui.backend.text.module_api_accounts_layout_rows_log_text_003')
    qty_text = f"{abs(value):.8f}".rstrip("0").rstrip(".")
    sign = "-" if value < 0 else ""
    return f"{sign}{qty_text} {base_coin}".strip()


def _chunk_list(items: List[Any], chunk_size: int) -> List[List[Any]]:
    if chunk_size <= 0:
        return [items[:]] if items else []
    return [items[index:index + chunk_size] for index in range(0, len(items), chunk_size)]


def _normalize_execution_identity(raw_value: Any) -> str:
    if isinstance(raw_value, bool):
        return "maker" if raw_value else "taker"
    text = str(raw_value or "").strip().lower().replace("-", "_").replace(" ", "_")
    if not text:
        return ""
    if text in {"maker", "m"}:
        return "maker"
    if text in {"taker", "t"}:
        return "taker"
    if "maker" in text:
        return "maker"
    if "taker" in text or "take" in text:
        return "taker"
    return ""


def _extract_execution_identity(*payloads: Any) -> str:
    candidate_keys = (
        "execution_identity",
        "takerOrMaker",
        "taker_or_maker",
        "liquidity",
        "liquidityRole",
        "liquidity_role",
        "tradeRole",
        "trade_role",
        "role",
        "execType",
        "exec_type",
        "isMaker",
        "is_maker",
        "m",
    )
    for payload in payloads:
        if not isinstance(payload, dict):
            continue
        for key in candidate_keys:
            if key not in payload:
                continue
            execution_identity = _normalize_execution_identity(payload.get(key))
            if execution_identity:
                return execution_identity
    return ""


def _now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _is_post_only_reject_error(exc: Exception) -> bool:
    raw = str(exc or "")
    lower = frontend_i18n_error_text(raw).lower()
    if not lower:
        return False
    markers = [
        "post only",
        "post-only",
        "post_only",
        "post_only_fill_cancel",
        "post only fill cancel",
        "only maker",
        "could not be executed as maker",
        "would immediately match and take",
        "order_poc_immediate",
        "maker, the post only order will be rejected",
        "post only order",
        "would take liquidity",
        "would be filled immediately",
        "postonlywilltakeliquidity",
        "ec_postonlywilltakeliquidity",
        "[51006]",
        "[5022]",
        "code=-5022",
    ]
    return any(marker in lower for marker in markers)


def _is_post_only_terminal_reject(order_meta: Dict[str, Any], snapshot: Dict[str, Any]) -> bool:
    if not bool(order_meta.get("post_only")):
        return False
    if _to_float(snapshot.get("filled_coin"), 0.0) > EPSILON:
        return False

    status_text = str(snapshot.get("status") or "").strip().upper()
    if status_text not in {"CANCELLED", "FAILED"}:
        return False

    combined_reason_text = " | ".join(
        part
        for part in [
            str(snapshot.get("terminal_reason") or "").strip(),
            str(snapshot.get("raw_status") or "").strip(),
            str(snapshot.get("source") or "").strip(),
        ]
        if part
    )
    if _is_post_only_reject_error(Exception(combined_reason_text)):
        return True

    raw_status_text = str(snapshot.get("raw_status") or "").strip().lower()
    terminal_reason_text = str(snapshot.get("terminal_reason") or "").strip().lower()
    if raw_status_text in {"ioccancelrejected", "order_poc_immediate"}:
        return True
    if terminal_reason_text in {
        "ioc",
        "poc",
        "post_only",
        "post-only",
        "post only",
        "post_only_fill_cancel",
        "postonlywilltakeliquidity",
        "ec_postonlywilltakeliquidity",
    }:
        return True

    if status_text == "CANCELLED" and not terminal_reason_text and raw_status_text in {"canceled", "cancelled", "rejected"}:
        return True

    return False


def _format_trigger_symbol(raw: str) -> str:
    if raw == ">=":
        return fi18n('ui.backend.text.plan_both_grid01_resolve_trigger_compare_symbol_003')
    if raw == "<=":
        return fi18n('ui.backend.text.plan_both_grid01_resolve_trigger_compare_symbol_002')
    return str(raw or "")


def _split_symbol(raw_symbol: str, raw_quote: str) -> Tuple[str, str, str]:
    symbol = str(raw_symbol or "").strip().upper()
    quote = str(raw_quote or "").strip().upper()
    if "/" in symbol:
        base, quote_from_symbol = symbol.split("/", 1)
        return base, quote_from_symbol, f"{base}/{quote_from_symbol}"
    if "-" in symbol:
        base, quote_from_symbol = symbol.split("-", 1)
        return base, quote_from_symbol, f"{base}/{quote_from_symbol}"
    return symbol, quote, f"{symbol}/{quote}" if symbol and quote else symbol


def _build_terminal_order_reason_text(order_meta: Dict[str, Any], snapshot: Dict[str, Any]) -> str:
    label = str(order_meta.get("label") or "--").strip()
    price_text = _format_price(_to_float(order_meta.get("price"), 0.0))
    order_id_text = str(snapshot.get("order_id") or order_meta.get("order_id") or "").strip()
    status_text = str(snapshot.get("status") or "UNKNOWN").strip().upper()
    raw_status_text = str(snapshot.get("raw_status") or "").strip()
    source_text = str(snapshot.get("source") or "").strip().upper()
    terminal_reason = str(snapshot.get("terminal_reason") or "").strip()

    detail_parts = []
    if raw_status_text:
        detail_parts.append(fi18n('ui.backend.text.plan_both_grid01_build_terminal_order_reason_text_001', {'p0': str(raw_status_text)}))
    if terminal_reason:
        detail_parts.append(fi18n('ui.backend.text.plan_both_grid01_build_terminal_order_reason_text_002', {'p0': str(terminal_reason)}))
    if source_text:
        detail_parts.append(fi18n('ui.backend.text.plan_both_grid01_build_terminal_order_reason_text_003', {'p0': str(source_text)}))

    detail_text = " | ".join(detail_parts)
    order_text = f"{label} @{price_text}"
    if order_id_text:
        order_text += fi18n('ui.backend.text.plan_both_grid01_build_terminal_order_reason_text_004', {'p0': str(order_id_text)})
    if detail_text:
        return fi18n('ui.backend.text.plan_both_grid01_build_terminal_order_reason_text_005', {'p0': str(order_text), 'p1': str(status_text), 'p2': str(detail_text)})
    return fi18n('ui.backend.text.plan_both_grid01_build_terminal_order_reason_text_006', {'p0': str(order_text), 'p1': str(status_text)})


def _sort_terminal_orders(
    terminal_orders: List[Dict[str, Any]],
    current_price: float,
    last_price: float,
) -> List[Dict[str, Any]]:
    is_upward = current_price >= last_price - EPSILON

    def sort_key(item: Dict[str, Any]):
        order_meta = item["order"]
        side = str(order_meta.get("side") or "").upper()
        price = _to_float(order_meta.get("price"), 0.0)
        if is_upward:
            side_rank = 0 if side == "SELL" else 1
            price_rank = price if side == "SELL" else -price
        else:
            side_rank = 0 if side == "BUY" else 1
            price_rank = -price if side == "BUY" else price
        return (side_rank, price_rank, order_meta.get("interval_index", 0))

    return sorted(terminal_orders, key=sort_key)


def _append_history_process_fill(
    stats: Dict[str, Any],
    *,
    direction: str,
    filled_coin: float,
    avg_price: float,
) -> None:
    if filled_coin <= EPSILON or avg_price <= 0:
        return
    fills = stats.setdefault("history_process_fills", [])
    if not isinstance(fills, list):
        fills = []
        stats["history_process_fills"] = fills
    fills.append(
        {
            "direction": direction,
            "qty": float(filled_coin),
            "avg_price": float(avg_price),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
    )


def _did_cross(last_price: float, current_price: float, target_price: float) -> bool:
    if target_price <= 0:
        return False
    if last_price <= 0:
        return abs(current_price - target_price) <= EPSILON
    lower = min(last_price, current_price)
    upper = max(last_price, current_price)
    return target_price >= lower - EPSILON and target_price <= upper + EPSILON


def _check_take_profit_stop_loss(
    ctx: Dict[str, Any], current_price: float, last_price: float, *, price_only: bool = False,
    resolve_runtime_control_config,
) -> Optional[Tuple[str, str]]:
    stats = ctx["stats"]
    grid_type = ctx["grid_type"]
    pnl_amount = _to_float(stats.get("pnl_amount"), 0.0)
    return_rate = _to_float(stats.get("return_rate"), 0.0)
    control_config = resolve_runtime_control_config(ctx)

    take_profit_mode = control_config["take_profit_mode"]
    take_profit_value = control_config["take_profit_value"]
    if take_profit_mode == "PRICE" and take_profit_value > 0:
        if grid_type == "LONG" and current_price >= take_profit_value - EPSILON:
            return "TP", _build_trigger_reason(
                "TP",
                fi18n('ui.backend.text.plan_both_grid01_check_take_profit_stop_loss_001'),
                _format_price(current_price),
                _resolve_trigger_compare_symbol("TP", "PRICE", grid_type),
                _format_price(take_profit_value),
            )
        if grid_type == "SHORT" and current_price <= take_profit_value + EPSILON:
            return "TP", _build_trigger_reason(
                "TP",
                fi18n('ui.backend.text.plan_both_grid01_check_take_profit_stop_loss_001'),
                _format_price(current_price),
                _resolve_trigger_compare_symbol("TP", "PRICE", grid_type),
                _format_price(take_profit_value),
            )
        if grid_type == "NEUTRAL" and _did_cross(last_price, current_price, take_profit_value):
            return "TP", _build_trigger_reason(
                "TP",
                fi18n('ui.backend.text.plan_both_grid01_check_take_profit_stop_loss_001'),
                _format_price(current_price),
                _resolve_trigger_compare_symbol("TP", "PRICE", grid_type),
                _format_price(take_profit_value),
            )
    elif not price_only and take_profit_mode == "PROFIT" and take_profit_value > 0:
        if pnl_amount >= take_profit_value - EPSILON:
            return "TP", _build_trigger_reason(
                "TP",
                fi18n('ui.backend.text.plan_both_grid01_check_take_profit_stop_loss_002'),
                _format_signed_metric(pnl_amount, "U"),
                _resolve_trigger_compare_symbol("TP", "PROFIT", grid_type),
                _format_signed_metric(take_profit_value, "U"),
            )
    elif not price_only and take_profit_mode == "ROI" and take_profit_value > 0:
        if return_rate >= take_profit_value - EPSILON:
            return "TP", _build_trigger_reason(
                "TP",
                fi18n('ui.backend.text.plan_both_grid01_check_take_profit_stop_loss_003'),
                _format_signed_metric(return_rate, "%"),
                _resolve_trigger_compare_symbol("TP", "ROI", grid_type),
                _format_signed_metric(take_profit_value, "%"),
            )

    stop_loss_mode = control_config["stop_loss_mode"]
    stop_loss_value = control_config["stop_loss_value"]
    if stop_loss_mode == "PRICE" and stop_loss_value > 0:
        if grid_type == "LONG" and current_price <= stop_loss_value + EPSILON:
            return "SL", _build_trigger_reason(
                "SL",
                fi18n('ui.backend.text.plan_both_grid01_check_take_profit_stop_loss_001'),
                _format_price(current_price),
                _resolve_trigger_compare_symbol("SL", "PRICE", grid_type),
                _format_price(stop_loss_value),
            )
        if grid_type == "SHORT" and current_price >= stop_loss_value - EPSILON:
            return "SL", _build_trigger_reason(
                "SL",
                fi18n('ui.backend.text.plan_both_grid01_check_take_profit_stop_loss_001'),
                _format_price(current_price),
                _resolve_trigger_compare_symbol("SL", "PRICE", grid_type),
                _format_price(stop_loss_value),
            )
        if grid_type == "NEUTRAL" and _did_cross(last_price, current_price, stop_loss_value):
            return "SL", _build_trigger_reason(
                "SL",
                fi18n('ui.backend.text.plan_both_grid01_check_take_profit_stop_loss_001'),
                _format_price(current_price),
                _resolve_trigger_compare_symbol("SL", "PRICE", grid_type),
                _format_price(stop_loss_value),
            )
    elif not price_only and stop_loss_mode == "LOSS" and stop_loss_value > 0:
        if pnl_amount <= -stop_loss_value + EPSILON:
            return "SL", _build_trigger_reason(
                "SL",
                fi18n('ui.backend.text.plan_both_grid01_check_take_profit_stop_loss_002'),
                _format_signed_metric(pnl_amount, "U"),
                _resolve_trigger_compare_symbol("SL", "LOSS", grid_type),
                _format_signed_metric(-stop_loss_value, "U"),
            )
    elif not price_only and stop_loss_mode == "ROI" and stop_loss_value > 0:
        if return_rate <= -stop_loss_value + EPSILON:
            return "SL", _build_trigger_reason(
                "SL",
                fi18n('ui.backend.text.plan_both_grid01_check_take_profit_stop_loss_003'),
                _format_signed_metric(return_rate, "%"),
                _resolve_trigger_compare_symbol("SL", "ROI", grid_type),
                _format_signed_metric(-stop_loss_value, "%"),
            )

    return None


async def _seed_grid_orders(ctx: Dict[str, Any], *, batch_place_seed_orders, prepare_interval_order_payload) -> None:
    prepared_orders: List[Dict[str, Any]] = []
    for interval in ctx["runtime"]["intervals"]:
        prepared = prepare_interval_order_payload(ctx, interval)
        if prepared is not None:
            prepared_orders.append(prepared)
    if not prepared_orders:
        return
    await batch_place_seed_orders(ctx, prepared_orders)


async def _poll_terminal_grid_orders(ctx: Dict[str, Any], current_price: float, last_price: float, *, fetch_order_snapshot) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    terminal_orders: List[Dict[str, Any]] = []
    for interval in ctx["runtime"]["intervals"]:
        order_meta = interval.get("active_order")
        if not isinstance(order_meta, dict):
            continue

        snapshot = await fetch_order_snapshot(ctx, order_meta)
        if grid_terminal_fill_missing(snapshot):
            order_meta["fill_evidence_checks"] = order_meta.get("fill_evidence_checks", 0) + 1
            if order_meta["fill_evidence_checks"] >= 3:
                return terminal_orders, grid_terminal_fill_error(order_meta, snapshot)
            continue
        order_meta.pop("fill_evidence_checks", None)
        if snapshot["status"] == "POLL_ERROR":
            if _to_int(order_meta.get("poll_failures"), 0) >= 3:
                return [], fi18n('ui.backend.text.plan_both_grid01_poll_terminal_grid_orders_001', {'p0': str(snapshot.get('reason') or order_meta.get('label'))})
            continue

        if snapshot["status"] in {"FILLED", "CANCELLED", "FAILED"}:
            terminal_orders.append(
                {
                    "interval": interval,
                    "order": order_meta,
                    "snapshot": snapshot,
                }
            )
        elif snapshot["status"] == "UNKNOWN":
            order_meta["poll_failures"] = _to_int(order_meta.get("poll_failures"), 0) + 1
            if _to_int(order_meta.get("poll_failures"), 0) >= 3:
                return [], fi18n('ui.backend.text.plan_both_grid01_poll_terminal_grid_orders_002', {'p0': str(order_meta.get('label')), 'p1': str(_format_price(_to_float(order_meta.get('price'), 0.0)))})

    return _sort_terminal_orders(terminal_orders, current_price, last_price), None


def _resolve_settling_reason_prefix(reason_kind: str, reason_text: str) -> str:
    normalized_kind = str(reason_kind or "").strip().upper()
    if normalized_kind == "STOP":
        return fi18n('ui.backend.text.plan_both_grid01_resolve_settling_reason_prefix_001')
    if normalized_kind == "TP":
        return fi18n('ui.backend.text.plan_both_grid01_build_trigger_reason_001')
    if normalized_kind == "SL":
        return fi18n('ui.backend.text.plan_both_grid01_build_trigger_reason_002')

    concise_text = str(reason_text or "").strip()
    if not concise_text:
        return fi18n('ui.backend.text.plan_both_grid01_resolve_settling_reason_prefix_002')

    concise_text = concise_text.splitlines()[0].strip()
    concise_text = concise_text.split(fi18n('ui.backend.text.module_plan_summarize_tray_update_actions_001'), 1)[0].strip()
    for separator in (fi18n('ui.backend.text.grid01_error_text_split_prefix_and_detail_001'), ":"):
        if separator in concise_text:
            left_part = concise_text.split(separator, 1)[0].strip()
            if left_part:
                concise_text = left_part
                break

    return concise_text or fi18n('ui.backend.text.plan_both_grid01_resolve_settling_reason_prefix_002')


def _resolve_final_progress_reason_prefix(reason_kind: str, reason_text: str) -> str:
    normalized_kind = str(reason_kind or "").strip().upper()
    if normalized_kind == "STOP":
        return fi18n('ui.backend.text.manual_stop')
    if normalized_kind == "TP":
        return fi18n('ui.backend.text.plan_both_grid01_build_trigger_reason_001')
    if normalized_kind == "SL":
        return fi18n('ui.backend.text.plan_both_grid01_build_trigger_reason_002')

    detailed_text = str(reason_text or "").strip()
    if not detailed_text:
        return fi18n('ui.backend.text.plan_both_grid01_resolve_settling_reason_prefix_002')

    detailed_text = detailed_text.splitlines()[0].strip()
    detailed_text = detailed_text.split(fi18n('ui.backend.text.module_plan_summarize_tray_update_actions_001'), 1)[0].strip()
    return detailed_text or fi18n('ui.backend.text.plan_both_grid01_resolve_settling_reason_prefix_002')


def _get_total_open_position_qty(intervals: List[Dict[str, Any]]) -> float:
    return sum(
        _to_float(interval.get("qty_coin"), 0.0)
        for interval in intervals
        if str(interval.get("state") or "").upper() in {"LONG", "SHORT"}
    )


def _format_qty_value(value: float) -> str:
    qty_text = f"{abs(_to_float(value, 0.0)):.8f}".rstrip("0").rstrip(".")
    return qty_text or "0"


def _format_close_fraction_text(filled_qty: float, target_qty: float, base_coin: str) -> str:
    return f"{_format_qty_value(filled_qty)}/{_format_qty_value(target_qty)} {base_coin}".strip()


def _has_real_child_fill(runtime: Dict[str, Any]) -> bool:
    return bool(runtime.get("has_real_child_fill"))


def _is_cancelled_by_request(ctx: Dict[str, Any], reason_kind: str, *, is_manual_stop_requested) -> bool:
    normalized_kind = str(reason_kind or "").strip().upper()
    if normalized_kind in {"STOP", "WAITING_CANCELLED"}:
        return True

    task = ctx.get("task") if isinstance(ctx, dict) else None
    if isinstance(task, dict) and is_manual_stop_requested(task):
        return True

    cancel_event = ctx.get("cancel_event") if isinstance(ctx, dict) else None
    return bool(hasattr(cancel_event, "is_set") and cancel_event.is_set())


def _resolve_final_status_by_position(ctx: Dict[str, Any], reason_kind: str, *, is_manual_stop_requested) -> str:
    runtime = ctx["runtime"]
    if not _has_real_child_fill(runtime):
        return "CANCELLED" if _is_cancelled_by_request(ctx, reason_kind, is_manual_stop_requested=is_manual_stop_requested) else "FAILED"

    remaining_qty = _get_total_open_position_qty(runtime["intervals"])
    return "PARTIAL" if remaining_qty > EPSILON else "COMPLETED"


def _format_settle_close_qty_text(intervals: List[Dict[str, Any]], base_coin: str) -> str:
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

    if long_qty > EPSILON and short_qty > EPSILON:
        return fi18n('ui.backend.text.plan_both_grid01_format_settle_close_qty_text_001', {'p0': str(_format_qty(long_qty, base_coin)), 'p1': str(_format_qty(short_qty, base_coin))})
    if long_qty > EPSILON:
        return _format_qty(long_qty, base_coin)
    if short_qty > EPSILON:
        return _format_qty(short_qty, base_coin)
    return f"0 {base_coin}".strip()


async def _finalize_waiting_cancelled(ctx: Dict[str, Any], reason: str, current_price: float, *, refresh_runtime_stats) -> None:
    refresh_runtime_stats(ctx, current_price)
    ctx["stats"]["buy_orders"] = []
    ctx["stats"]["sell_orders"] = []
    ctx["task"]["status"] = "CANCELLED"
    ctx["task"]["progress"] = reason
    ctx["task"]["error"] = reason
    ctx["runtime"]["final_reason"] = reason
    ctx["runtime"]["final_status"] = "CANCELLED"


async def _finalize_waiting_failed(ctx: Dict[str, Any], reason: str, current_price: float, *, refresh_runtime_stats) -> None:
    refresh_runtime_stats(ctx, current_price)
    ctx["stats"]["buy_orders"] = []
    ctx["stats"]["sell_orders"] = []
    ctx["task"]["status"] = "FAILED"
    ctx["task"]["progress"] = reason
    ctx["task"]["error"] = reason
    ctx["runtime"]["final_reason"] = reason
    ctx["runtime"]["final_status"] = "FAILED"
