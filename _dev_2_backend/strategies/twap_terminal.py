from __future__ import annotations

from main_app.log_text import log_message
from decimal import Decimal, ROUND_CEILING
from typing import Any, Callable, Dict

from exchanges.quantity import adjust_coin_quantity_dec
from main_app.frontend_i18n import frontend_i18n as fi18n
from methods.method_fill_target import format_fill_qty_text, resolve_fill_target_rule


DECIMAL_ZERO = Decimal("0")
PM_MIN_NOTIONAL = Decimal("1")
PM_SHARE_STEP = Decimal("0.01")


def to_decimal(value: Any, default: str = "0") -> Decimal:
    try:
        if isinstance(value, Decimal):
            return value
        text = str(default if value in [None, ""] else value).strip()
        return Decimal(text or default)
    except Exception:
        return Decimal(str(default))


def is_cancelled_end_reason(reason: str) -> bool:
    return str(reason or "").strip().upper() in {"SYSTEM", "MANUAL", "PLAN", "CONTROL", "INSUFFICIENT_FUNDS_STOP"}


def should_skip_tail_for_end_reason(reason: str, force_fill_remaining_requested: bool) -> bool:
    return is_cancelled_end_reason(reason) and not bool(force_fill_remaining_requested)


def _ceil_to_step(value: Decimal, step: Decimal) -> Decimal:
    value = to_decimal(value)
    step = to_decimal(step)
    if value <= 0:
        return DECIMAL_ZERO
    if step <= 0:
        return value
    units = (value / step).to_integral_value(rounding=ROUND_CEILING)
    if units <= 0:
        return DECIMAL_ZERO
    return units * step


def _format_amount(value: Decimal, unit: str) -> str:
    unit_text = str(unit or "").strip()
    suffix = f" {unit_text}" if unit_text else ""
    return f"{format_fill_qty_text(value)}{suffix}"


def _resolve_exchange_min_order(
    adapter: Any,
    *,
    exchange_id: Any,
    market_type: Any,
    action: Any,
    market_info: Dict[str, Any],
    latest_price: Any,
) -> Dict[str, Decimal]:
    rule = resolve_fill_target_rule(exchange_id, market_type, action)
    price_dec = to_decimal(latest_price)
    step_dec = to_decimal((market_info or {}).get("step_size"))
    min_size_dec = to_decimal((market_info or {}).get("min_size"))
    min_notional_dec = to_decimal((market_info or {}).get("min_notional"))

    required_qty_before_step = DECIMAL_ZERO
    step_qty = DECIMAL_ZERO
    min_size_qty = DECIMAL_ZERO
    min_notional_qty = DECIMAL_ZERO
    if rule.get("need_step_size") and step_dec > 0:
        step_qty = step_dec
        required_qty_before_step = max(required_qty_before_step, step_qty)
    if rule.get("need_min_size") and min_size_dec > 0:
        min_size_qty = min_size_dec
        required_qty_before_step = max(required_qty_before_step, min_size_qty)
    if rule.get("need_min_notional") and min_notional_dec > 0 and price_dec > 0:
        min_notional_qty = min_notional_dec / price_dec
        required_qty_before_step = max(required_qty_before_step, min_notional_qty)

    min_qty_dec = DECIMAL_ZERO
    if required_qty_before_step > 0:
        min_qty_dec = adjust_coin_quantity_dec(
            adapter,
            required_qty_before_step,
            market_info=market_info,
            round_mode="ceil",
        )
        min_qty_dec = max(DECIMAL_ZERO, min_qty_dec)

    return {
        "min_qty": min_qty_dec,
        "min_value": min_qty_dec * price_dec if price_dec > 0 else DECIMAL_ZERO,
        "step_qty": step_qty,
        "min_size_qty": min_size_qty,
        "min_notional_qty": min_notional_qty,
        "min_notional": min_notional_dec if rule.get("need_min_notional") else DECIMAL_ZERO,
    }


def _format_exchange_rule_note(order_data: Dict[str, Decimal], quantity_unit: str) -> str:
    return (
        fi18n('ui.backend.text.twap_terminal_format_exchange_rule_note_001', {'p0': str(_format_amount(order_data.get('min_qty'), quantity_unit)), 'p1': str(_format_amount(order_data.get('step_qty'), quantity_unit)), 'p2': str(_format_amount(order_data.get('min_size_qty'), quantity_unit)), 'p3': str(_format_amount(order_data.get('min_notional_qty'), quantity_unit)), 'p4': str(_format_amount(order_data.get('min_notional'), 'U'))})
    )


def _resolve_exchange_threshold(
    adapter: Any,
    *,
    exchange_id: Any,
    market_type: Any,
    action: Any,
    market_info: Dict[str, Any],
    latest_price: Any,
    order_mode: str,
) -> tuple[Decimal, str, Dict[str, Decimal]]:
    latest_price_dec = to_decimal(latest_price)
    order_data = _resolve_exchange_min_order(
        adapter,
        exchange_id=exchange_id,
        market_type=market_type,
        action=action,
        market_info=market_info,
        latest_price=latest_price_dec,
    )
    if str(order_mode or "").strip().upper() == "BY_QUOTE":
        return order_data["min_value"], "U", order_data
    return order_data["min_qty"], fi18n('ui.backend.text.adapter_build_market_info_002'), order_data


def _resolve_pm_threshold(
    *,
    side: Any,
    order_mode: str,
    latest_price: Any,
    min_notional: Decimal,
    share_step: Decimal,
) -> tuple[Decimal, str, str]:
    side_up = str(side or "").strip().upper()
    mode_up = str(order_mode or "").strip().upper()
    latest_price_dec = to_decimal(latest_price)
    rule_note = log_message(
        'strategies_twap_terminal.resolve_pm_threshold_01',
        f"{format_fill_qty_text(min_notional)}",
        f"{format_fill_qty_text(share_step)}",
    )
    if mode_up == "BY_QUOTE":
        if side_up == "SELL" and min_notional <= 0:
            return share_step, fi18n('ui.backend.text.twap_terminal_resolve_pm_threshold_001'), fi18n('ui.backend.text.twap_terminal_resolve_pm_threshold_002')
        min_value = _ceil_to_step(max(share_step, min_notional / latest_price_dec), share_step) * latest_price_dec if latest_price_dec > 0 else DECIMAL_ZERO
        return min_value, "U", rule_note
    if side_up == "SELL" and min_notional <= 0:
        return share_step, fi18n('ui.backend.text.unit_shares'), fi18n('ui.backend.text.twap_terminal_resolve_pm_threshold_004')
    min_buy_shares = (
        DECIMAL_ZERO
        if latest_price_dec <= 0
        else _ceil_to_step(max(share_step, min_notional / latest_price_dec), share_step)
    )
    return min_buy_shares, fi18n('ui.backend.text.unit_shares'), rule_note


def build_twap_terminal_result(
    *,
    strategy_label: str,
    order_mode: str,
    target_amount: Any,
    filled_qty: Any,
    filled_value: Any,
    latest_price: Any,
    cancelled_end_reason: bool,
    adapter: Any = None,
    exchange_id: Any = None,
    market_type: Any = None,
    action: Any = None,
    side: Any = None,
    market_info: Dict[str, Any] | None = None,
    is_prediction_market: bool = False,
    prediction_min_notional: Decimal = PM_MIN_NOTIONAL,
    prediction_share_step: Decimal = PM_SHARE_STEP,
    quantity_unit: str = fi18n('ui.backend.text.adapter_build_market_info_002'),
) -> Dict[str, Any]:
    mode_up = str(order_mode or "").strip().upper()
    filled_qty_dec = to_decimal(filled_qty)
    filled_value_dec = to_decimal(filled_value)
    target_dec = to_decimal(target_amount)
    actual_progress_dec = filled_value_dec if mode_up == "BY_QUOTE" else filled_qty_dec
    remaining_dec = max(DECIMAL_ZERO, target_dec - actual_progress_dec)
    latest_price_dec = to_decimal(latest_price)

    threshold_dec = DECIMAL_ZERO
    threshold_unit = "U" if mode_up == "BY_QUOTE" else quantity_unit
    detail_note = ""
    compare_remaining_dec = remaining_dec
    compare_threshold_dec = DECIMAL_ZERO
    if is_prediction_market:
        if mode_up == "BY_QUOTE" and str(side or "").strip().upper() == "SELL" and prediction_min_notional <= 0:
            if remaining_dec > DECIMAL_ZERO and latest_price_dec <= 0:
                compare_remaining_dec = prediction_share_step
                detail_note = fi18n('ui.backend.text.twap_terminal_pm_quote_sell_missing_price')
            else:
                compare_remaining_dec = (
                    DECIMAL_ZERO if remaining_dec <= DECIMAL_ZERO else remaining_dec / latest_price_dec
                )
                detail_note = fi18n('ui.backend.text.twap_terminal_resolve_pm_threshold_002')
            compare_threshold_dec = prediction_share_step
            threshold_dec = prediction_share_step
            threshold_unit = fi18n('ui.backend.text.unit_shares')
        else:
            threshold_dec, threshold_unit, detail_note = _resolve_pm_threshold(
                side=side,
                order_mode=mode_up,
                latest_price=latest_price_dec,
                min_notional=prediction_min_notional,
                share_step=prediction_share_step,
            )
            compare_threshold_dec = threshold_dec
    else:
        threshold_dec, threshold_unit, order_data = _resolve_exchange_threshold(
            adapter,
            exchange_id=exchange_id,
            market_type=market_type,
            action=action,
            market_info=market_info or {},
            latest_price=latest_price_dec,
            order_mode=mode_up,
        )
        compare_threshold_dec = threshold_dec
        detail_note = _format_exchange_rule_note(order_data, quantity_unit)

    if actual_progress_dec > DECIMAL_ZERO:
        if compare_remaining_dec <= DECIMAL_ZERO or compare_remaining_dec < compare_threshold_dec:
            terminal_status = "COMPLETED"
            fill_state = "FULL"
        else:
            terminal_status = "PARTIAL"
            fill_state = "PARTIAL"
    elif cancelled_end_reason:
        terminal_status = "CANCELLED"
        fill_state = "NONE"
    else:
        terminal_status = "FAILED"
        fill_state = "NONE"

    return {
        "status": terminal_status,
        "fill_state": fill_state,
        "target_amount": target_dec,
        "actual_progress": actual_progress_dec,
        "remaining": remaining_dec,
        "threshold": threshold_dec,
        "threshold_unit": threshold_unit,
        "compare_remaining": compare_remaining_dec,
        "compare_threshold": compare_threshold_dec,
        "latest_price": latest_price_dec,
        "note": detail_note,
        "progress": fi18n("ui.backend.text.completed") if terminal_status == "COMPLETED" else (
            fi18n("ui.backend.text.stopped") if terminal_status == "CANCELLED" else (
                fi18n("ui.backend.text.partial_completed") if terminal_status == "PARTIAL" else fi18n("ui.backend.text.not_filled")
            )
        ),
    }


def build_twap_terminal_log_message(result: Dict[str, Any], *, unit: str, reason_label: str = "") -> str:
    reason_text = str(reason_label or "").strip() or log_message('strategies_twap_terminal.build_twap_terminal_log_message_03')
    note_text = str(result.get("note") or "").strip()
    note_line = log_message('strategies_twap_terminal.build_twap_terminal_log_message_02', f"{note_text}") if note_text else ""
    return (
        log_message('strategies_twap_terminal.build_twap_terminal_log_message_01').format(reason_text, _format_amount(to_decimal(result.get('target_amount')), unit), _format_amount(to_decimal(result.get('actual_progress')), unit), _format_amount(to_decimal(result.get('remaining')), unit), _format_amount(to_decimal(result.get('threshold')), result.get('threshold_unit') or unit), _format_amount(to_decimal(result.get('compare_remaining')), result.get('threshold_unit') or unit), _format_amount(to_decimal(result.get('compare_threshold')), result.get('threshold_unit') or unit), _format_amount(to_decimal(result.get('latest_price')), 'U'), result.get('status'), note_line)
    )


def apply_twap_terminal_result(
    task: Dict[str, Any],
    result: Dict[str, Any],
    *,
    error_banner: str = "",
    sync_progress: Callable[[], None] | None = None,
) -> None:
    status = str(result.get("status") or "FAILED").strip().upper()
    task["status"] = status
    if sync_progress:
        sync_progress()
    else:
        task["progress"] = str(result.get("progress") or "")
    banner_text = str(error_banner or "").strip()
    if status in {"PARTIAL", "FAILED", "CANCELLED"} and banner_text:
        task["error"] = banner_text
    elif status in {"PARTIAL", "FAILED"} and not task.get("error"):
        task["error"] = (
            fi18n("ui.backend.text.twap_not_fully_filled")
            if status == "PARTIAL"
            else fi18n("ui.backend.text.not_filled")
        )
    elif status == "COMPLETED" and not banner_text:
        task.pop("error", None)
    elif banner_text:
        task["error"] = banner_text
