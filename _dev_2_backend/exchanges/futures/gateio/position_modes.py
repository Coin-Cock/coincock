"""保留 Gate 各保证金模式的仓位明细及合计。"""

from exchanges.futures.position_metrics import build_empty_position_cache_row, merge_directional_position_margin
from exchanges.core.order_margin_mode import require_margin_mode


def build_position_row():
    return {**build_empty_position_cache_row(), "margin_modes": {}}


def add_position(row, position, contract_size):
    quantity = abs(float(position["contracts"])) * contract_size
    if quantity <= 0:
        return
    info = position["info"]
    mode = require_margin_mode(info.get("pos_margin_mode"))
    side = "short" if position["side"] == "short" or float(info.get("size") or 0) < 0 else "long"
    entry = float(position.get("entryPrice") or info.get("entry_price") or 0)
    detail = row["margin_modes"].setdefault(mode, build_empty_position_cache_row())
    for target in (row, detail):
        previous = float(target[side])
        total = previous + quantity
        target[f"{side}_entry"] = (previous * target[f"{side}_entry"] + quantity * entry) / total
        target[side] = total
        merge_directional_position_margin(target, side=side, position=position)
