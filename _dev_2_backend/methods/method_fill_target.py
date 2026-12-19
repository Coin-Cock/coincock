from main_app.log_text import log_message
from decimal import Decimal, ROUND_FLOOR

from exchanges.quantity import adjust_coin_quantity_dec
from main_app.frontend_i18n import frontend_i18n as fi18n
from methods.method_fill_completion import FILL_COMPARE_EPSILON, has_reached_fill_target


def _to_decimal(value, default="0"):
    try:
        if isinstance(value, Decimal):
            return value
        text = str(default if value in [None, ""] else value).strip()
        if not text:
            text = str(default)
        return Decimal(text)
    except Exception:
        return Decimal(str(default))


def format_fill_qty_text(value):
    try:
        text = format(_to_decimal(value, "0"), "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return text or "0"
    except Exception:
        return str(value)


def extract_fill_qty_unit(symbol_or_base, fallback=fi18n('ui.backend.text.adapter_build_market_info_002')):
    text = str(symbol_or_base or "").strip().upper()
    if not text:
        return fallback
    for sep in ["/", "_", ":"]:
        if sep in text:
            left = text.split(sep)[0].strip()
            if left:
                return left
    return text


def build_fill_target_log_message(target_qty, unit=None):
    if unit is None:
        unit = log_message("methods_method_fill_target.coin_unit")
    return log_message('methods_method_fill_target.build_fill_target_log_message_01', f"{format_fill_qty_text(target_qty)}", f"{unit}")


def build_fill_completion_log_message(actual_qty, target_qty, fill_state, unit=None, terminal_status=None):
    if unit is None:
        unit = log_message("methods_method_fill_target.coin_unit")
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
    return (
        log_message(
            'methods_method_fill_target.build_fill_completion_log_message_01',
            f"{format_fill_qty_text(actual_qty)}",
            f"{unit}",
            f"{format_fill_qty_text(target_qty)}",
            f"{unit}",
            f"{percent_text}",
            f"{compare_text}",
            f"{terminal_status}",
        )
    )


def build_min_order_block_error(
    target_amount,
    order_mode,
    current_price,
    *,
    market_info=None,
    fill_target_rule=None,
):
    target_dec = _to_decimal(target_amount, "0")
    mode_up = str(order_mode or "").strip().upper()
    price_dec = _to_decimal(current_price, "0")
    step_dec = _to_decimal((market_info or {}).get("step_size"), "0")
    min_notional_dec = _to_decimal((market_info or {}).get("min_notional"), "0")
    min_size_dec = _to_decimal((market_info or {}).get("min_size"), "0")
    rule = fill_target_rule or {}

    need_min_notional = bool(rule.get("need_min_notional"))
    need_min_size = bool(rule.get("need_min_size"))

    if mode_up == "BY_QUOTE":
        target_value_dec = target_dec
    else:
        target_value_dec = target_dec * price_dec if price_dec > 0 else Decimal("0")

    step_value_dec = step_dec * price_dec if step_dec > 0 and price_dec > 0 else Decimal("0")
    size_floor_qty_dec = max(step_dec, min_size_dec) if need_min_size and min_size_dec > 0 else Decimal("0")
    size_value_dec = size_floor_qty_dec * price_dec if size_floor_qty_dec > 0 and price_dec > 0 else Decimal("0")

    dominant = "STEP"
    required_value_dec = step_value_dec
    if need_min_size and size_value_dec > required_value_dec:
        dominant = "MIN_SIZE"
        required_value_dec = size_value_dec
    if need_min_notional and min_notional_dec > required_value_dec:
        dominant = "MIN_NOTIONAL"
        required_value_dec = min_notional_dec

    if dominant == "MIN_NOTIONAL":
        if mode_up == "BY_QUOTE":
            return fi18n(
                "ui.backend.text.min_order_quote_below_min_notional",
                {"p0": f"{target_value_dec:.6f}", "p1": f"{min_notional_dec:.6f}"},
            )
        return fi18n(
            "ui.backend.text.min_order_base_below_min_notional",
            {
                "p0": format_fill_qty_text(target_dec),
                "p1": f"{target_value_dec:.6f}",
                "p2": f"{min_notional_dec:.6f}",
            },
        )

    if dominant == "MIN_SIZE":
        qty_text = format_fill_qty_text(size_floor_qty_dec)
        if mode_up == "BY_QUOTE":
            return fi18n(
                "ui.backend.text.min_order_quote_below_min_size",
                {"p0": f"{target_value_dec:.6f}", "p1": qty_text, "p2": f"{required_value_dec:.6f}"},
            )
        return fi18n(
            "ui.backend.text.min_order_base_below_min_size",
            {
                "p0": format_fill_qty_text(target_dec),
                "p1": f"{target_value_dec:.6f}",
                "p2": qty_text,
                "p3": f"{required_value_dec:.6f}",
            },
        )

    qty_text = format_fill_qty_text(step_dec)
    if mode_up == "BY_QUOTE":
        return fi18n(
            "ui.backend.text.min_order_quote_below_step",
            {"p0": f"{target_value_dec:.6f}", "p1": qty_text, "p2": f"{required_value_dec:.6f}"},
        )
    return fi18n(
        "ui.backend.text.min_order_base_below_step",
        {
            "p0": format_fill_qty_text(target_dec),
            "p1": f"{target_value_dec:.6f}",
            "p2": qty_text,
            "p3": f"{required_value_dec:.6f}",
        },
    )


def _coin_step_epsilon(market_info=None):
    step_dec = _to_decimal((market_info or {}).get("step_size"), "0")
    if step_dec <= 0:
        return FILL_COMPARE_EPSILON
    return min(step_dec / Decimal("1000"), FILL_COMPARE_EPSILON)


def _step_snap_tolerance(step_dec):
    step_dec = _to_decimal(step_dec, "0")
    if step_dec <= 0:
        return FILL_COMPARE_EPSILON
    return max(FILL_COMPARE_EPSILON, step_dec / Decimal("100000"))


def _snap_near_step_boundary(quantity_dec, step_dec):
    quantity_dec = _to_decimal(quantity_dec, "0")
    step_dec = _to_decimal(step_dec, "0")
    if quantity_dec <= 0 or step_dec <= 0:
        return quantity_dec

    tolerance_dec = _step_snap_tolerance(step_dec)
    units_floor = (quantity_dec / step_dec).to_integral_value(rounding=ROUND_FLOOR)
    lower_dec = units_floor * step_dec
    upper_dec = lower_dec + step_dec

    if lower_dec > 0 and abs(quantity_dec - lower_dec) <= tolerance_dec:
        return lower_dec
    if abs(upper_dec - quantity_dec) <= tolerance_dec:
        return upper_dec
    return quantity_dec


def normalize_exchange_for_fill_target(exchange_id):
    ex = str(exchange_id or "").strip().lower()
    alias_map = {
        "bn": "binance",
        "gate": "gateio",
    }
    return alias_map.get(ex, ex)


def normalize_market_type_for_fill_target(market_type):
    value = str(market_type or "").strip().upper()
    if value in {"SPOT", "CASH"}:
        return "SPOT"
    return "FUTURES"


def normalize_action_for_fill_target(action):
    return str(action or "").strip().upper()


def resolve_fill_target_rule(exchange_id, market_type, action=None):
    ex = normalize_exchange_for_fill_target(exchange_id)
    market = normalize_market_type_for_fill_target(market_type)
    action_up = normalize_action_for_fill_target(action)

    rule = {
        "need_step_size": True,
        "need_min_notional": False,
        "need_min_size": False,
    }

    if market == "FUTURES":
        if action_up == "CLOSE":
            return rule
        if ex in {"binance", "bybit", "bitget", "hyperliquid"}:
            rule["need_min_notional"] = True
        return rule

    if ex in {"binance", "bybit", "bitget", "gateio", "hyperliquid"}:
        rule["need_min_notional"] = True
    if ex == "okx":
        rule["need_min_size"] = True
    return rule


def normalize_coin_fill_qty(adapter, coin_qty, market_info=None):
    qty_dec = _to_decimal(coin_qty, "0")
    if qty_dec <= 0:
        return 0.0
    step_dec = _to_decimal((market_info or {}).get("step_size"), "0")
    qty_dec = _snap_near_step_boundary(qty_dec, step_dec)
    normalized = adjust_coin_quantity_dec(
        adapter,
        qty_dec + _coin_step_epsilon(market_info),
        market_info=market_info,
    )
    if normalized <= 0:
        return 0.0
    return float(normalized)


def build_fill_target(
    adapter,
    requested_coin_qty,
    *,
    exchange_id=None,
    market_type=None,
    action=None,
    market_info=None,
    reference_price=0.0,
):
    requested_dec = _to_decimal(requested_coin_qty, "0")
    if requested_dec <= 0:
        return {
            "requested_coin_qty": 0.0,
            "step_aligned_coin_qty": 0.0,
            "target_coin_qty": 0.0,
            "min_notional": 0.0,
            "min_size": 0.0,
            "min_notional_ok": True,
            "min_size_ok": True,
            "reference_price": 0.0,
            "rule": resolve_fill_target_rule(exchange_id, market_type, action),
        }

    rule = resolve_fill_target_rule(exchange_id, market_type, action)
    aligned_dec = _to_decimal(
        normalize_coin_fill_qty(adapter, requested_dec, market_info=market_info),
        "0",
    )
    if aligned_dec > requested_dec:
        aligned_dec = requested_dec

    min_notional_dec = _to_decimal((market_info or {}).get("min_notional"), "0")
    min_size_dec = _to_decimal((market_info or {}).get("min_size"), "0")
    reference_price_dec = _to_decimal(reference_price, "0")
    min_notional_ok = True
    min_size_ok = True
    target_dec = aligned_dec

    if rule["need_min_size"] and aligned_dec > 0 and min_size_dec > 0:
        min_size_ok = aligned_dec + FILL_COMPARE_EPSILON >= min_size_dec
        if not min_size_ok:
            target_dec = Decimal("0")

    if rule["need_min_notional"] and target_dec > 0 and min_notional_dec > 0:
        min_notional_ok = (
            reference_price_dec > 0
            and (target_dec * reference_price_dec + FILL_COMPARE_EPSILON) >= min_notional_dec
        )
        if not min_notional_ok:
            target_dec = Decimal("0")

    return {
        "requested_coin_qty": float(requested_dec),
        "step_aligned_coin_qty": float(aligned_dec),
        "target_coin_qty": float(target_dec),
        "min_notional": float(min_notional_dec),
        "min_size": float(min_size_dec),
        "min_notional_ok": bool(min_notional_ok),
        "min_size_ok": bool(min_size_ok),
        "reference_price": float(reference_price_dec),
        "rule": rule,
    }


def is_full_fill(
    adapter,
    filled_coin_qty,
    target_coin_qty,
    *,
    market_info=None,
):
    filled_dec = _to_decimal(filled_coin_qty, "0")
    target_dec = _to_decimal(target_coin_qty, "0")
    if filled_dec <= 0:
        return False
    if target_dec <= 0:
        return False
    return has_reached_fill_target(filled_dec, target_dec)


def classify_fill_completion(
    adapter,
    filled_coin_qty,
    target_coin_qty,
    *,
    market_info=None,
):
    filled_dec = _to_decimal(filled_coin_qty, "0")
    if filled_dec <= 0:
        return "NONE"
    if is_full_fill(
        adapter,
        filled_coin_qty,
        target_coin_qty,
        market_info=market_info,
    ):
        return "FULL"
    return "PARTIAL"
