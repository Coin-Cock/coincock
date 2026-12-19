
from main_app.frontend_i18n import frontend_i18n as fi18n
import time


BYBIT_TRAIL_ORDER_PREFIX = "BYBIT_TS"


def build_bybit_trailing_order_id(position_idx, side, created_ms=None):
    try:
        pos_idx = int(position_idx)
    except Exception:
        pos_idx = 0
    side_text = str(side or "").strip().lower()
    if side_text not in {"buy", "sell"}:
        raise Exception(fi18n('ui.backend.text.direction_param_invalid'))
    ts_ms = int(created_ms or time.time() * 1000)
    return f"{BYBIT_TRAIL_ORDER_PREFIX}:{pos_idx}:{side_text}:{ts_ms}"


def parse_bybit_trailing_order_id(order_id):
    raw = str(order_id or "").strip()
    if not raw:
        return None
    parts = raw.split(":")
    if len(parts) != 4 or parts[0] != BYBIT_TRAIL_ORDER_PREFIX:
        return None
    try:
        position_idx = int(parts[1])
        side_text = str(parts[2] or "").strip().lower()
        created_ms = int(parts[3])
    except Exception:
        return None
    if side_text not in {"buy", "sell"}:
        return None
    return {
        "position_idx": position_idx,
        "side": side_text,
        "created_ms": created_ms,
    }
