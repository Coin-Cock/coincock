from typing import Any, Dict

from main_app.frontend_i18n import frontend_i18n as fi18n


def select_pm_alert_price(snapshot: Dict[str, Any], price_type: str, fallback: float = 0.0) -> float:
    key_map = {
        "LAST": "last_trade_price",
        "MID": "midpoint",
        "BEST_BID": "best_bid",
        "BEST_ASK": "best_ask",
    }
    key = key_map.get(price_type)
    if not key:
        raise ValueError(fi18n("ui.backend.text.pm_price_type_supported_values"))
    value = snapshot.get(key)
    try:
        numeric = float(value)
    except Exception:
        return fallback
    return numeric if numeric > 0 else fallback


def build_pm_alert_initial_stats(price_type: str, volatility_window: float) -> Dict[str, Any]:
    return {
        "current": 0.0,
        "last_price": 0.0,
        "best_bid": None,
        "best_ask": None,
        "midpoint": None,
        "last_trade_price": None,
        "trigger_count": 0,
        "price_type": price_type,
        "volatility_window": volatility_window,
    }


def update_pm_alert_price_stats(task: Dict[str, Any], price_payload: Dict[str, Any], current_value: float) -> None:
    task["realtime_stats"].update(
        {
            "current": current_value,
            "best_bid": price_payload.get("best_bid"),
            "best_ask": price_payload.get("best_ask"),
            "midpoint": price_payload.get("midpoint"),
            "last_trade_price": price_payload.get("last_trade_price"),
        }
    )
