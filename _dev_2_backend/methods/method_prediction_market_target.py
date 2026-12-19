from main_app.log_text import log_message
from decimal import Decimal, InvalidOperation, ROUND_DOWN
from exchanges.order_errors import is_insufficient_funds_error
import ast
import re
from typing import Any, Dict, Optional, Tuple

from main_app.frontend_i18n import (
    frontend_i18n as fi18n,
    frontend_i18n_keys,
    frontend_i18n_error_text,
)

POLYMARKET_MARKET_SELL_SIZE_STEP = Decimal("0.01")
HYPERLIQUID_PM_MIN_NOTIONAL = Decimal("10")
HYPERLIQUID_PM_STEP_SIZE = Decimal("1")


def _to_decimal(value: Any, default: str = "0") -> Decimal:
    try:
        if isinstance(value, Decimal):
            return value
        text = str(default if value in [None, ""] else value).strip()
        if not text:
            text = str(default)
        return Decimal(text)
    except Exception:
        return Decimal(str(default))


def format_prediction_market_qty_text(value: Any) -> str:
    try:
        text = format(_to_decimal(value, "0"), "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return text or "0"
    except Exception:
        return str(value)


def normalize_prediction_market_order_mode(raw: object) -> str:
    value = str(raw or "").strip().upper()
    return "BY_BASE" if value == "BY_BASE" else "BY_QUOTE"


def floor_prediction_market_quantity_to_tick(quantity: Any, tick_size: Any) -> Decimal:
    quantity_dec = _to_decimal(quantity, "0")
    tick_size_dec = _to_decimal(tick_size, "0")
    if quantity_dec <= 0:
        return Decimal("0")
    if tick_size_dec <= 0:
        return quantity_dec
    units = (quantity_dec / tick_size_dec).to_integral_value(rounding=ROUND_DOWN)
    return units * tick_size_dec


def floor_prediction_market_market_sell_size(quantity: Any) -> Decimal:
    quantity_dec = _to_decimal(quantity, "0")
    if quantity_dec <= 0:
        return Decimal("0")
    units = (quantity_dec / POLYMARKET_MARKET_SELL_SIZE_STEP).to_integral_value(rounding=ROUND_DOWN)
    return units * POLYMARKET_MARKET_SELL_SIZE_STEP


def build_prediction_market_completion_note(
    *,
    side: Any,
    execution_mode: Any,
    order_mode: Any,
    filled_qty: Any,
    target_qty: Any,
) -> str:
    side_norm = str(side or "").strip().upper()
    execution_mode_norm = str(execution_mode or "").strip().upper()
    order_mode_norm = normalize_prediction_market_order_mode(order_mode)
    filled_dec = _to_decimal(filled_qty, "0")
    target_dec = _to_decimal(target_qty, "0")
    sdk_signed_dec = floor_prediction_market_market_sell_size(target_dec)

    if (
        side_norm == "SELL"
        and execution_mode_norm == "MARKET"
        and order_mode_norm == "BY_BASE"
        and target_dec > sdk_signed_dec > 0
    ):
        return (
            fi18n('ui.backend.text.method_prediction_market_target_build_prediction_market_completion_note_001', {'p0': str(format_prediction_market_qty_text(target_dec)), 'p1': str(format_prediction_market_qty_text(sdk_signed_dec))})
        )
    if (
        side_norm == "BUY"
        and execution_mode_norm == "MARKET"
        and order_mode_norm == "BY_BASE"
        and filled_dec > target_dec > 0
    ):
        return (
            fi18n('ui.backend.text.method_prediction_market_target_build_prediction_market_completion_note_002')
        )
    return ""


def build_prediction_market_target_plan(
    *,
    amount: Any,
    order_mode: Any,
    reference_price: Any,
    tick_size: Any,
) -> Dict[str, Decimal]:
    amount_dec = _to_decimal(amount, "0")
    reference_price_dec = _to_decimal(reference_price, "0")
    tick_size_dec = _to_decimal(tick_size, "0")
    order_mode_norm = normalize_prediction_market_order_mode(order_mode)

    if order_mode_norm == "BY_BASE":
        raw_target_qty = amount_dec
    else:
        if reference_price_dec <= 0:
            raise ValueError(fi18n("ui.backend.text.pm_reference_price_invalid_for_quote_order"))
        raw_target_qty = amount_dec / reference_price_dec

    target_qty = floor_prediction_market_quantity_to_tick(raw_target_qty, tick_size_dec)
    if target_qty <= 0:
        raise ValueError(fi18n("ui.backend.text.pm_target_shares_zero_after_tick"))

    return {
        "order_mode": order_mode_norm,
        "amount": amount_dec,
        "raw_target_qty": raw_target_qty,
        "raw_target_shares": raw_target_qty,
        "target_qty": target_qty,
        "target_shares": target_qty,
        "target_notional": target_qty * reference_price_dec if reference_price_dec > 0 else Decimal("0"),
        "reference_price": reference_price_dec,
        "tick_size": tick_size_dec,
    }


def build_hyperliquid_prediction_market_target_plan(
    *,
    amount: Any,
    order_mode: Any,
    reference_price: Any,
    side: Any,
    actual_position_qty: Any = None,
) -> Dict[str, Any]:
    amount_dec = _to_decimal(amount, "0")
    reference_price_dec = _to_decimal(reference_price, "0")
    order_mode_norm = normalize_prediction_market_order_mode(order_mode)
    side_norm = str(side or "").strip().upper()

    if order_mode_norm == "BY_BASE":
        raw_target_qty = amount_dec
    else:
        if reference_price_dec <= 0:
            raise ValueError(fi18n("ui.backend.text.pm_reference_price_invalid_for_quote_order"))
        raw_target_qty = amount_dec / reference_price_dec

    target_qty = floor_prediction_market_quantity_to_tick(raw_target_qty, HYPERLIQUID_PM_STEP_SIZE)
    actual_qty = None
    is_sell_all = False
    if side_norm == "SELL" and actual_position_qty is not None:
        actual_qty = floor_prediction_market_quantity_to_tick(actual_position_qty, HYPERLIQUID_PM_STEP_SIZE)
        if actual_qty < 0:
            actual_qty = Decimal("0")
        if target_qty >= actual_qty:
            target_qty = actual_qty
            is_sell_all = True

    target_notional = target_qty * reference_price_dec if reference_price_dec > 0 else Decimal("0")
    min_notional_required = not (side_norm == "SELL" and is_sell_all)
    min_notional_ok = (
        not min_notional_required
        or HYPERLIQUID_PM_MIN_NOTIONAL <= 0
        or target_notional >= HYPERLIQUID_PM_MIN_NOTIONAL
    )

    return {
        "provider_id": "hyperliquid",
        "order_mode": order_mode_norm,
        "side": side_norm,
        "amount": amount_dec,
        "raw_target_qty": raw_target_qty,
        "raw_target_shares": raw_target_qty,
        "target_qty": target_qty,
        "target_shares": target_qty,
        "target_notional": target_notional,
        "reference_price": reference_price_dec,
        "tick_size": HYPERLIQUID_PM_STEP_SIZE,
        "step_size": HYPERLIQUID_PM_STEP_SIZE,
        "min_notional": HYPERLIQUID_PM_MIN_NOTIONAL,
        "min_notional_required": min_notional_required,
        "min_notional_ok": min_notional_ok,
        "actual_position_qty": actual_qty,
        "is_sell_all": is_sell_all,
    }


def apply_prediction_market_target_plan_to_preview(preview: Any, plan: Dict[str, Any]) -> Any:
    target_qty = _to_decimal(plan.get("target_shares"), "0")
    target_notional = _to_decimal(plan.get("target_notional"), "0")
    update = {
        "target_shares": float(target_qty),
        "estimated_shares": float(target_qty),
        "target_notional": float(target_notional),
        "estimated_notional": float(target_notional),
    }
    if str(getattr(preview, "execution_mode", "") or "").strip().upper() == "MARKET":
        update["market_order_input_amount"] = float(target_qty)
    return _copy_prediction_market_preview(preview, update)


def extract_prediction_market_order_matched_qty(order_detail: Dict[str, Any]) -> Decimal:
    quantities = [Decimal("0")]
    for key in (
        "size_matched",
        "sizeMatched",
        "matchedSize",
        "filled_size",
        "filledSize",
        "filled_size_from_trades",
        "matched_amount",
        "matchedAmount",
        "filled",
        "filledQty",
        "filled_qty",
        "totalSz",
        "total_sz",
    ):
        raw_value = order_detail.get(key)
        if raw_value in (None, ""):
            continue
        try:
            numeric = Decimal(str(raw_value))
        except Exception:
            continue
        if numeric.is_finite() and numeric > 0:
            quantities.append(numeric)
    if order_detail.get("origSz") not in (None, "") and order_detail.get("sz") not in (None, ""):
        try:
            original_qty = Decimal(str(order_detail["origSz"]))
            remaining_qty = Decimal(str(order_detail["sz"]))
        except InvalidOperation:
            pass
        else:
            if original_qty.is_finite() and remaining_qty.is_finite() and 0 <= remaining_qty < original_qty:
                quantities.append(original_qty - remaining_qty)
    return max(quantities)


def _copy_prediction_market_preview(preview: Any, update: Dict[str, Any]) -> Any:
    if hasattr(preview, "model_copy"):
        return preview.model_copy(update=update)
    if hasattr(preview, "copy"):
        return preview.copy(update=update)
    return preview


def cap_prediction_market_sell_preview_to_position(
    preview: Any,
    actual_position_qty: Any,
) -> Tuple[Any, Decimal, Optional[str]]:
    target_qty = _to_decimal(getattr(preview, "target_shares", None), "0")
    if target_qty <= 0:
        target_qty = _to_decimal(getattr(preview, "estimated_shares", None), "0")
    actual_qty = _to_decimal(actual_position_qty, "0")
    if actual_qty < 0:
        actual_qty = Decimal("0")
    if target_qty <= 0 or target_qty <= actual_qty:
        return preview, target_qty, None

    effective_price = _to_decimal(getattr(preview, "effective_price", None), "0")
    target_notional = actual_qty * effective_price if effective_price > 0 else Decimal("0")
    update = {
        "target_shares": float(actual_qty),
        "estimated_shares": float(actual_qty),
    }
    if target_notional > 0:
        update["target_notional"] = float(target_notional)
        update["estimated_notional"] = float(target_notional)
    if str(getattr(preview, "execution_mode", "") or "").strip().upper() == "MARKET":
        update["market_order_input_amount"] = float(actual_qty)

    adjusted_preview = _copy_prediction_market_preview(preview, update)
    log_message = (
        fi18n('ui.backend.text.method_prediction_market_target_cap_prediction_market_sell_preview_to_position_001', {'p0': str(format_prediction_market_qty_text(target_qty)), 'p1': str(format_prediction_market_qty_text(actual_qty)), 'p2': str(format_prediction_market_qty_text(actual_qty))})
    )
    return adjusted_preview, actual_qty, log_message


def _extract_prediction_market_error_text(error: Any) -> str:
    if isinstance(error, dict):
        for key in ("error", "errorMsg", "message", "status"):
            value = error.get(key)
            if value in (None, ""):
                continue
            if isinstance(value, dict):
                nested = _extract_prediction_market_error_text(value)
                if nested:
                    return nested
            return str(value).strip()
        return str(error).strip()

    text = str(error or "").strip()
    if "error_message=" not in text:
        return text

    payload_text = text.split("error_message=", 1)[1].strip()
    if payload_text.endswith("]"):
        payload_text = payload_text[:-1].strip()
    try:
        payload = ast.literal_eval(payload_text)
    except Exception:
        payload = None
    if isinstance(payload, dict):
        nested = _extract_prediction_market_error_text(payload)
        if nested:
            return nested

    for key in ("error", "errorMsg", "message"):
        match = re.search(
            rf"['\"]{key}['\"]\s*:\s*(['\"])(.*?)\1",
            payload_text,
            re.DOTALL,
        )
        if match:
            return match.group(2).strip()
    return text


def normalize_prediction_market_submit_error(error: Any) -> str:
    text = _extract_prediction_market_error_text(error)
    lower_text = text.lower()
    if "couldn't be fully filled" in lower_text and "fok" in lower_text:
        return fi18n("ui.backend.text.pm_fok_not_fully_filled")
    size_below_min_match = re.search(
        r"size\s*\(\s*([0-9]+(?:\.[0-9]+)?)\s*\)\s*lower than the minimum:\s*([0-9]+(?:\.[0-9]+)?)",
        lower_text,
    )
    if size_below_min_match:
        current_text = format_prediction_market_qty_text(size_below_min_match.group(1))
        min_text = format_prediction_market_qty_text(size_below_min_match.group(2))
        return fi18n(
            "ui.backend.text.pm_order_shares_below_min_current",
            {"p0": current_text, "p1": min_text},
        )
    if "invalid amount for a marketable buy order" in lower_text and "min size" in lower_text:
        current_match = re.search(
            r"marketable buy order \(\$?([0-9]+(?:\.[0-9]+)?)\)",
            lower_text,
        )
        min_match = re.search(r"min size:\s*\$?([0-9]+(?:\.[0-9]+)?)", lower_text)
        current_text = current_match.group(1) if current_match else ""
        min_text = min_match.group(1) if min_match else "1"
        if current_text:
            return fi18n(
                "ui.backend.text.pm_market_buy_amount_below_min_current",
                {"p0": current_text, "p1": min_text},
            )
        return fi18n("ui.backend.text.pm_market_buy_amount_below_min", {"p0": min_text})
    if "order size below minimum" in lower_text or "invalid_order_min_size" in lower_text:
        min_match = re.search(r"minimum(?:\s+size)?[:=\s]+\$?([0-9]+(?:\.[0-9]+)?)", lower_text)
        min_text = min_match.group(1) if min_match else ""
        if min_text:
            return fi18n("ui.backend.text.pm_order_shares_below_min", {"p0": min_text})
        return fi18n("ui.backend.text.pm_order_shares_below_min_no_value")
    if "min size" in lower_text and (
        "invalid amount" in lower_text
        or "minimum size" in lower_text
        or "below" in lower_text
    ):
        min_match = re.search(r"min size:\s*\$?([0-9]+(?:\.[0-9]+)?)", lower_text)
        min_text = min_match.group(1) if min_match else ""
        if min_text:
            return fi18n("ui.backend.text.pm_order_quantity_below_min", {"p0": min_text})
        return fi18n("ui.backend.text.pm_order_quantity_below_min_no_value")
    if is_insufficient_funds_error(text, context="pm_submission"):
        return fi18n(
            "ui.backend.text.pm_insufficient_position_or_allowance_detail",
            {"p0": text},
        )
    return text or fi18n("ui.backend.text.submit_failed")


def is_prediction_market_non_retryable_submit_error(error: Any) -> bool:
    raw_text = _extract_prediction_market_error_text(error)
    normalized_text = normalize_prediction_market_submit_error(error)
    if frontend_i18n_keys([raw_text, normalized_text]) & {
        "ui.backend.text.pm_order_shares_below_min_current",
        "ui.backend.text.pm_market_buy_amount_below_min_current",
        "ui.backend.text.pm_market_buy_amount_below_min",
        "ui.backend.text.pm_order_shares_below_min",
        "ui.backend.text.pm_order_shares_below_min_no_value",
        "ui.backend.text.pm_order_quantity_below_min",
        "ui.backend.text.pm_order_quantity_below_min_no_value",
        "ui.backend.text.pm_insufficient_position_or_allowance",
        "ui.backend.text.pm_insufficient_position_or_allowance_detail",
        "ui.backend.text.pm_current_position_zero_cannot_sell",
        "ui.backend.text.pm_selected_account_private_key_missing",
        "ui.backend.text.provider_format_polymarket_min_market_buy_amount_error_001",
        "ui.backend.text.provider_format_polymarket_min_market_buy_amount_error_002",
        "ui.backend.text.plan_both_grid02_execute_create_market_order_with_min_notional_retry_004",
    }:
        return True
    combined_text = frontend_i18n_error_text([raw_text, normalized_text]).lower()
    if not combined_text.strip():
        return False

    if "lower than the minimum" in combined_text:
        return True
    if "order size below minimum" in combined_text:
        return True
    if "invalid_order_min_size" in combined_text:
        return True
    if "invalid amount for a marketable buy order" in combined_text and "min size" in combined_text:
        return True
    if "min size" in combined_text and (
        "invalid amount" in combined_text
        or "minimum size" in combined_text
        or "below" in combined_text
    ):
        return True
    if is_insufficient_funds_error(raw_text, normalized_text, context="pm_submission"):
        return True
    return False


def build_prediction_market_target_log_message(target_qty: Any, unit: Optional[str] = None) -> str:
    if unit is None:
        unit = log_message("methods_method_prediction_market_target.share_unit")
    return log_message(
        'methods_method_prediction_market_target.build_prediction_market_target_log_message_01',
        f"{format_prediction_market_qty_text(target_qty)}",
        f"{unit}",
    )


def build_prediction_market_completion_log_message(
    actual_qty: Any,
    target_qty: Any,
    fill_state: str,
    *,
    unit: Optional[str] = None,
    terminal_status: Optional[str] = None,
    note: Optional[str] = None,
) -> str:
    if unit is None:
        unit = log_message("methods_method_prediction_market_target.share_unit")
    normalized_state = str(fill_state or "").strip().upper() or "UNKNOWN"
    actual_dec = _to_decimal(actual_qty, "0")
    target_dec = _to_decimal(target_qty, "0")
    percent_text = "0.0000%"
    if target_dec > 0:
        percent_dec = (actual_dec / target_dec) * Decimal("100")
        percent_text = f"{percent_dec:.4f}%"
    compare_text = '≥ 99.8%' if normalized_state == "FULL" else "< 99.8%"
    if terminal_status in [None, ""]:
        if normalized_state == "FULL":
            terminal_status = "COMPLETED"
        elif normalized_state == "PARTIAL":
            terminal_status = "PARTIAL"
        else:
            terminal_status = "FAILED"
    message = (
        log_message(
            'methods_method_prediction_market_target.build_prediction_market_completion_log_message_02',
            f"{format_prediction_market_qty_text(actual_qty)}",
            f"{unit}",
            f"{format_prediction_market_qty_text(target_qty)}",
            f"{unit}",
            f"{percent_text}",
            f"{compare_text}",
            f"{terminal_status}",
        )
    )
    note_text = str(note or "").strip()
    if note_text:
        message = log_message(
            'methods_method_prediction_market_target.build_prediction_market_completion_log_message_01',
            f"{message}",
            f"{note_text}",
        )
    return message
