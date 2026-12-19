"""Preserve margin-mode details for each contract and provide combined statistics."""

from exchanges.futures.position_metrics import build_empty_position_cache_row, merge_directional_position_margin
from exchanges.core.order_margin_mode import require_margin_mode


def add_position(row, position, contract_size):
    side = position["side"]
    if side not in {"long", "short"}:
        return
    mode = require_margin_mode(position["info"].get("mgnMode"))
    modes = row.setdefault("margin_modes", {})
    detail = modes.setdefault(mode, build_empty_position_cache_row())
    quantity = float(position["contracts"]) * contract_size
    previous = float(detail[side])
    total = previous + quantity
    entry = float(position.get("entryPrice") or 0)
    detail[f"{side}_entry"] = (previous * detail[f"{side}_entry"] + quantity * entry) / total if total else 0.0
    detail[side] = total
    merge_directional_position_margin(detail, side=side, position=position)


def summarize_modes(modes):
    row = build_empty_position_cache_row()
    row["margin_modes"] = modes
    for side in ("long", "short"):
        quantity = sum(float(detail.get(side) or 0) for detail in modes.values())
        row[side] = quantity
        value = sum(float(detail.get(side) or 0) * float(detail.get(f"{side}_entry") or 0) for detail in modes.values())
        row[f"{side}_entry"] = value / quantity if quantity else 0.0
        margins = [detail.get(f"{side}_margin") for detail in modes.values() if detail.get(f"{side}_margin") is not None]
        row[f"{side}_margin"] = sum(float(value) for value in margins) if margins else None
    return row


def merge_snapshot(previous, snapshot):
    if snapshot["margin_mode"] is None:
        return summarize_modes(snapshot["margin_modes"])
    modes = dict(previous.get("margin_modes") or {})
    mode = snapshot["margin_mode"]
    detail = dict(modes.get(mode) or build_empty_position_cache_row())
    incoming = snapshot["margin_modes"][mode]
    side = snapshot.get("position_side")
    for direction in ("long", "short"):
        if side in {"long", "short"} and direction != side:
            continue
        for key in (direction, f"{direction}_entry", f"{direction}_margin"):
            detail[key] = incoming[key]
    modes[mode] = detail
    return summarize_modes(modes)
