from math import isfinite
from typing import Any, Dict, List, Optional

from main_app.frontend_i18n import frontend_i18n as fi18n
from plans.grid_plan_common import EPSILON, _format_qty, _normalize_price, _to_float, _to_int


def _build_line_prices(lower: float, upper: float, grid_count: int, distribution: str) -> List[float]:
    if lower <= 0 or upper <= lower or grid_count <= 0:
        return []

    if distribution == "GEOM":
        ratio = (upper / lower) ** (1 / grid_count)
        return [_normalize_price(lower * (ratio ** index)) for index in range(grid_count + 1)]

    step = (upper - lower) / grid_count
    return [_normalize_price(lower + step * index) for index in range(grid_count + 1)]


def _choose_neutral_empty_index(line_prices: List[float], current_price: float) -> int:
    if not line_prices:
        return -1
    best_index = 0
    best_distance = float("inf")
    for index, line_price in enumerate(line_prices):
        distance = abs(line_price - current_price)
        if distance < best_distance - EPSILON:
            best_index = index
            best_distance = distance
            continue
        if abs(distance - best_distance) <= EPSILON and line_price >= line_prices[best_index]:
            best_index = index
    return best_index


def _build_interval(index: int, lower_price: float, upper_price: float) -> Dict[str, Any]:
    return {
        "index": index,
        "lower_price": lower_price,
        "upper_price": upper_price,
        "state": "NONE",
        "qty_coin": 0.0,
        "entry_price": 0.0,
        "entry_source": "",
        "active_order": None,
        "family_side": "",
        "deferred_activation_pending": False,
        "deferred_activation_price": 0.0,
    }


def _build_runtime(grid_type: str, line_prices: List[float], current_price: float) -> Dict[str, Any]:
    runtime = {
        "grid_type": grid_type,
        "line_prices": line_prices,
        "intervals": [
            _build_interval(index, line_prices[index], line_prices[index + 1])
            for index in range(max(len(line_prices) - 1, 0))
        ],
        "empty_index": None,
        "last_price": current_price,
        "running_price": current_price,
        "last_trigger_price": current_price,
        "final_reason": "",
        "final_status": "",
        "has_real_child_fill": False,
    }
    _set_neutral_reference(runtime, current_price)
    return runtime


def _set_neutral_reference(runtime: Dict[str, Any], current_price: float) -> None:
    if runtime["grid_type"] != "NEUTRAL" or runtime["empty_index"] is not None:
        return
    if not isfinite(current_price) or current_price <= 0:
        return
    empty_index = _choose_neutral_empty_index(runtime["line_prices"], current_price)
    runtime["empty_index"] = empty_index
    for interval in runtime["intervals"]:
        interval["family_side"] = "LONG" if interval["index"] < empty_index else "SHORT"


def _clear_deferred_activation(interval: Dict[str, Any]) -> None:
    interval["deferred_activation_pending"] = False
    interval["deferred_activation_price"] = 0.0


def _directional_entry_price(grid_type: str, interval: Dict[str, Any]) -> float:
    if grid_type == "LONG":
        return _to_float(interval.get("lower_price"), 0.0)
    if grid_type == "SHORT":
        return _to_float(interval.get("upper_price"), 0.0)
    return 0.0


def _directional_entry_allowed(grid_type: str, entry_price: float, current_price: float) -> bool:
    if not isfinite(current_price) or current_price <= 0 or entry_price <= 0:
        return False
    if grid_type == "LONG":
        return entry_price <= current_price + EPSILON
    return entry_price >= current_price - EPSILON


def _defer_directional_entry(runtime: Dict[str, Any], interval: Dict[str, Any], current_price: float) -> bool:
    grid_type = runtime["grid_type"]
    entry_price = _directional_entry_price(grid_type, interval)
    if entry_price <= 0 or isinstance(interval.get("active_order"), dict):
        return False
    if interval["state"] != "NONE" or _to_float(interval.get("qty_coin"), 0.0) > EPSILON:
        return False
    if _directional_entry_allowed(grid_type, entry_price, current_price):
        return False
    interval["deferred_activation_pending"] = True
    interval["deferred_activation_price"] = entry_price
    return True


def _prepare_directional_activation_markers(runtime: Dict[str, Any], current_price: float) -> None:
    for interval in runtime["intervals"]:
        _clear_deferred_activation(interval)
        _defer_directional_entry(runtime, interval, current_price)


def _get_startup_interval_indices(runtime: Dict[str, Any], current_price: float) -> List[int]:
    grid_type = runtime["grid_type"]
    interval_indices: List[int] = []
    intervals = runtime["intervals"]

    if grid_type in {"LONG", "SHORT"} and len(intervals) == 1:
        interval = intervals[0]
        lower_price = _to_float(interval.get("lower_price"), 0.0)
        upper_price = _to_float(interval.get("upper_price"), 0.0)
        if lower_price > 0 and upper_price > lower_price and lower_price + EPSILON < current_price < upper_price - EPSILON:
            return [0]

    for interval in intervals:
        if grid_type == "LONG" and interval["lower_price"] > current_price + EPSILON:
            interval_indices.append(interval["index"])
        elif grid_type == "SHORT" and interval["upper_price"] < current_price - EPSILON:
            interval_indices.append(interval["index"])
    if grid_type == "SHORT":
        interval_indices.sort(
            key=lambda index: runtime["intervals"][index]["upper_price"],
            reverse=True,
        )
    else:
        interval_indices.sort(key=lambda index: runtime["intervals"][index]["lower_price"])
    return interval_indices


def _collect_deferred_activation_intervals(
    runtime: Dict[str, Any],
    current_price: float,
) -> List[Dict[str, Any]]:
    grid_type = runtime["grid_type"]
    if grid_type not in {"LONG", "SHORT"}:
        return []

    activated: List[Dict[str, Any]] = []
    for interval in runtime["intervals"]:
        if not bool(interval.get("deferred_activation_pending")):
            continue
        if interval["state"] != "NONE" or isinstance(interval.get("active_order"), dict):
            _clear_deferred_activation(interval)
            continue

        trigger_price = _to_float(interval.get("deferred_activation_price"), 0.0)
        if _directional_entry_allowed(grid_type, trigger_price, current_price):
            activated.append(interval)

    if grid_type == "LONG":
        activated.sort(key=lambda item: _to_float(item.get("lower_price"), 0.0))
    else:
        activated.sort(key=lambda item: _to_float(item.get("upper_price"), 0.0), reverse=True)
    return activated


def _compute_create_initial_qty_text(
    runtime: Dict[str, Any],
    create_behavior: str,
    current_price: float,
    per_order_qty: float,
    base_coin: str,
) -> str:
    if create_behavior == "NONE" or per_order_qty <= 0:
        return fi18n('ui.backend.text.module_api_accounts_layout_rows_log_text_003')
    interval_indices = _get_startup_interval_indices(runtime, current_price)
    if not interval_indices:
        return fi18n('ui.backend.text.module_api_accounts_layout_rows_log_text_003')
    return _format_qty(per_order_qty * len(interval_indices), base_coin)


def _build_desired_order(runtime: Dict[str, Any], interval: Dict[str, Any], per_order_qty: float) -> Optional[Dict[str, Any]]:
    grid_type = runtime["grid_type"]
    state = str(interval.get("state") or "NONE").upper()
    lower_price = _to_float(interval.get("lower_price"), 0.0)
    upper_price = _to_float(interval.get("upper_price"), 0.0)
    qty_coin = _to_float(interval.get("qty_coin"), 0.0)
    current_price = _to_float(runtime.get("last_price"), 0.0)
    family_side = str(interval.get("family_side") or "").upper()

    if grid_type == "LONG":
        if state == "LONG" and qty_coin > EPSILON:
            return {
                "side": "SELL",
                "action": "CLOSE",
                "price": upper_price,
                "qty_coin": qty_coin,
                "label": fi18n('ui.backend.text.plan_both_grid01_build_desired_order_001'),
                "position_side": "LONG",
            }
        if not _directional_entry_allowed(grid_type, lower_price, current_price):
            return None
        return {
            "side": "BUY",
            "action": "OPEN",
            "price": lower_price,
            "qty_coin": per_order_qty,
            "label": fi18n('ui.backend.text.plan_both_grid01_build_desired_order_002'),
            "position_side": "LONG",
        }

    if grid_type == "SHORT":
        if state == "SHORT" and qty_coin > EPSILON:
            return {
                "side": "BUY",
                "action": "CLOSE",
                "price": lower_price,
                "qty_coin": qty_coin,
                "label": fi18n('ui.backend.text.plan_both_grid01_build_desired_order_003'),
                "position_side": "SHORT",
            }
        if not _directional_entry_allowed(grid_type, upper_price, current_price):
            return None
        return {
            "side": "SELL",
            "action": "OPEN",
            "price": upper_price,
            "qty_coin": per_order_qty,
            "label": fi18n('ui.backend.text.plan_both_grid01_build_desired_order_004'),
            "position_side": "SHORT",
        }

    if state == "LONG" and qty_coin > EPSILON:
        return {
            "side": "SELL",
            "action": "CLOSE",
            "price": upper_price,
            "qty_coin": qty_coin,
            "label": fi18n('ui.backend.text.plan_both_grid01_build_desired_order_001'),
            "position_side": "LONG",
        }
    if state == "SHORT" and qty_coin > EPSILON:
        return {
            "side": "BUY",
            "action": "CLOSE",
            "price": lower_price,
            "qty_coin": qty_coin,
            "label": fi18n('ui.backend.text.plan_both_grid01_build_desired_order_003'),
            "position_side": "SHORT",
        }
    if family_side == "LONG":
        return {
            "side": "BUY",
            "action": "OPEN",
            "price": lower_price,
            "qty_coin": per_order_qty,
            "label": fi18n('ui.backend.text.plan_both_grid01_build_desired_order_002'),
            "position_side": "LONG",
        }
    if family_side == "SHORT":
        return {
            "side": "SELL",
            "action": "OPEN",
            "price": upper_price,
            "qty_coin": per_order_qty,
            "label": fi18n('ui.backend.text.plan_both_grid01_build_desired_order_004'),
            "position_side": "SHORT",
        }
    return None


def _apply_open_fill(
    interval: Dict[str, Any],
    *,
    position_side: str,
    filled_coin: float,
    avg_price: float,
) -> None:
    if filled_coin <= EPSILON or avg_price <= 0:
        return
    current_qty = _to_float(interval.get("qty_coin"), 0.0)
    current_entry = _to_float(interval.get("entry_price"), 0.0)
    new_qty = current_qty + filled_coin
    if current_qty > EPSILON and current_entry > 0:
        weighted_entry = ((current_entry * current_qty) + (avg_price * filled_coin)) / new_qty
    else:
        weighted_entry = avg_price
    interval["state"] = position_side
    interval["qty_coin"] = round(new_qty, 12)
    interval["entry_price"] = round(weighted_entry, 12)


def _apply_close_fill(stats: Dict[str, Any], interval: Dict[str, Any], filled_coin: float, close_price: float) -> None:
    if filled_coin <= EPSILON or close_price <= 0:
        return
    current_qty = _to_float(interval.get("qty_coin"), 0.0)
    entry_price = _to_float(interval.get("entry_price"), 0.0)
    close_qty = min(current_qty, filled_coin)
    if close_qty <= EPSILON:
        return

    state = str(interval.get("state") or "NONE").upper()
    if state == "LONG":
        profit = (close_price - entry_price) * close_qty
    else:
        profit = (entry_price - close_price) * close_qty
    stats["paired_profit"] = round(_to_float(stats.get("paired_profit"), 0.0) + profit, 12)

    remaining_qty = current_qty - close_qty
    if remaining_qty <= EPSILON:
        interval["state"] = "NONE"
        interval["qty_coin"] = 0.0
        interval["entry_price"] = 0.0
        stats["paired_count"] = _to_int(stats.get("paired_count"), 0) + 1
    else:
        interval["qty_coin"] = round(remaining_qty, 12)


def _allocate_startup_fill(
    runtime: Dict[str, Any],
    interval_indices: List[int],
    total_filled_coin: float,
    avg_price: float,
    per_order_qty: float,
    position_side: str,
) -> float:
    remaining = total_filled_coin
    if total_filled_coin > EPSILON:
        runtime["has_real_child_fill"] = True
    for interval_index in interval_indices:
        if remaining <= EPSILON:
            break
        interval = runtime["intervals"][interval_index]
        allocate_qty = min(per_order_qty, remaining)
        _apply_open_fill(interval, position_side=position_side, filled_coin=allocate_qty, avg_price=avg_price)
        interval["entry_source"] = "CREATE"
        remaining -= allocate_qty
    return max(remaining, 0.0)


def _apply_mass_close_fill(
    stats: Dict[str, Any],
    intervals: List[Dict[str, Any]],
    target_state: str,
    total_filled_coin: float,
    close_price: float,
) -> float:
    remaining = total_filled_coin
    for interval in intervals:
        if remaining <= EPSILON:
            break
        if str(interval.get("state") or "").upper() != target_state:
            continue
        current_qty = _to_float(interval.get("qty_coin"), 0.0)
        if current_qty <= EPSILON:
            continue
        close_qty = min(current_qty, remaining)
        _apply_close_fill(stats, interval, close_qty, close_price)
        remaining -= close_qty
    return max(remaining, 0.0)


async def _activate_deferred_directional_intervals(
    ctx: Dict[str, Any],
    *,
    current_price: float,
    place_interval_order_with_runtime_fallback,
) -> None:
    runtime = ctx["runtime"]
    intervals = _collect_deferred_activation_intervals(runtime, current_price)
    for interval in intervals:
        if ctx["cancel_event"].is_set():
            break
        await place_interval_order_with_runtime_fallback(ctx, interval)
        if isinstance(interval.get("active_order"), dict):
            _clear_deferred_activation(interval)
