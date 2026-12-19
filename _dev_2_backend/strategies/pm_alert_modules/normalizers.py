from main_app.frontend_i18n import frontend_i18n as fi18n
from strategies.alert_modules.threshold import ALERT_CROSS_CONDITIONS


PM_ALERT_SUPPORTED_PRICE_TYPES = {"LAST", "MID", "BEST_BID", "BEST_ASK"}


def normalize_pm_alert_text(value: object) -> str:
    return str(value or "").strip()


def normalize_pm_alert_bool(value: object, fallback: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return fallback
    text = str(value).strip().lower()
    if text in {"true", "1", "yes", "y", "on"}:
        return True
    if text in {"false", "0", "no", "n", "off", ""}:
        return False
    return fallback


def normalize_pm_alert_mode(raw: object) -> str:
    value = normalize_pm_alert_text(raw).upper()
    if value == "PM_AVERAGE":
        return value
    if value == "PM_VOLATILITY":
        return "PM_VOLATILITY"
    return "PM_PRICE"


def normalize_pm_alert_price_type(raw: object) -> str:
    value = normalize_pm_alert_text(raw).upper()
    if not value:
        return "LAST"
    if value in PM_ALERT_SUPPORTED_PRICE_TYPES:
        return value
    raise ValueError(fi18n("ui.backend.text.pm_price_type_supported_values"))


def normalize_pm_alert_volatility_direction(raw: object) -> str:
    value = normalize_pm_alert_text(raw).upper()
    if value in {"UP", "DOWN", "ANY"}:
        return value
    return "DOWN"


def normalize_pm_alert_volatility_window(raw: object, fallback: float = 60.0) -> float:
    try:
        parsed = float(raw)
    except Exception:
        return fallback
    return parsed if parsed > 0 else fallback


def normalize_pm_alert_trigger_condition(raw: object, alert_mode: str) -> str:
    value = normalize_pm_alert_text(raw)
    if alert_mode == "PM_VOLATILITY":
        return ">="
    if value in {">=", "<="} | ALERT_CROSS_CONDITIONS:
        return value
    return ">="
