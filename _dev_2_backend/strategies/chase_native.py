"""原生 CHASE 的交易所专属参数解析，数量和状态仍走 CHASE 统一生命周期。"""

import math

from main_app.frontend_i18n import frontend_i18n as fi18n


def supports_native_chase(exchange):
    return str(exchange).strip().lower() in {"okx", "gateio", "gate"}


def gate_native_chase_config(params):
    stop_type = params.get("gateNativeStopType", "DISTANCE")
    target = params.get("gateNativeChaseObject", "BBO_PRICE")
    gap_type = params.get("gateNativeChaseType", "DISTANCE")
    if stop_type not in {"NONE", "DISTANCE", "PRICE"} or target not in {"BBO_PRICE", "BBO_DISTANCE"} or gap_type not in {"DISTANCE", "RATIO"}:
        raise ValueError(fi18n("ui.backend.text.gate_native_chase_invalid"))

    def number(key):
        raw = params.get(key, "")
        try:
            value = 0.0 if raw in (None, "") else float(raw)
        except (ValueError, TypeError) as exc:
            raise ValueError(fi18n("ui.backend.text.gate_native_chase_invalid")) from exc
        if not math.isfinite(value) or value < 0:
            raise ValueError(fi18n("ui.backend.text.gate_native_chase_invalid"))
        return value

    stop_value = 0.0 if stop_type == "NONE" else number("gateNativeStopValue")
    gap_value = number("gateNativeChaseValue") if target == "BBO_DISTANCE" else 0.0
    if target == "BBO_DISTANCE" and gap_value <= 0:
        raise ValueError(fi18n("ui.backend.text.gate_native_chase_invalid"))
    return {
        "chase_stop_type": stop_type,
        "chase_stop_value": stop_value,
        "native_chase_type": "ratio" if gap_type == "RATIO" else "distance",
        "native_chase_value": gap_value,
    }
