"""Backend process-state catalog; excludes tray and order states."""

from strategies.alert_modules.trigger_count import alert_trigger_limit

STATE_ORDER = (
    "DRAFT", "WAITING_DISPATCH", "PENDING", "WAITING", "EX_WAITING", "RUNNING", "PAUSED",
    "SETTLING", "COMPLETED", "PARTIAL", "CANCELLED", "FAILED",
)
TASK_TYPES = {
    "chase", "limit_in_exchange", "twap", "twbp", "break_even", "trail", "btd",
    "signal", "wick", "cond", "strangle", "flip", "alert", "manual_entry",
    "manual_exit", "controlprocess", "limit",
}
PLAN_TYPES = {
    "plan_both_cfswing01", "plan_both_cfswing02", "plan_both_scaled",
    "plan_both_cpm", "plan_both_handoff", "plan_both_gc",
    "plan_both_grid01", "plan_both_grid02",
}
WAITING_TYPES = {
    "chase", "limit_in_exchange", "limit", "twap", "twbp", "break_even",
    "trail", "btd", "wick", "cond", "strangle", "flip",
}
SETTLING_TYPES = {"twap", "twbp", "btd", "signal", "cond", "flip"}
PARTIAL_TYPES = WAITING_TYPES | {"signal", "controlprocess"}


def has_exchange_activation(kind, params):
    market = str(params.get("marketType") or params.get("market_type") or "FUTURES").upper()
    exchange = str(params.get("exchange") or "").lower()
    if market in {"PM", "PREDICTION_MARKET"} or params.get("instant") is True:
        return False
    if kind == "cond":
        return not (exchange == "hyperliquid" and market == "SPOT")
    if kind == "trail":
        venue = str(params.get("executionVenue") or params.get("execution_venue") or "LOCAL").upper()
        return venue == "EXCHANGE" and (market != "SPOT" or exchange in {"binance", "okx"})
    if kind == "break_even":
        execution = str(params.get("executionType") or "MARKET_MONITOR").upper()
        return execution in {"MARKET_EXCHANGE", "MARKET_EXCHANGE_MARK"} and not (
            exchange == "hyperliquid" and market == "SPOT"
        )
    return False


def process_scope(task):
    if str(task.get("strategy_name", "")).lower() in PLAN_TYPES:
        return "PLAN"
    return "SUB_TASK" if task.get("parent_id") else "TASK"


def possible_process_states(task):
    """Infer the complete state set from strategy, market, alert object, immediate-order mode and parent identity."""
    kind = str(task.get("strategy_name", "")).lower()
    params = task.get("params") or {}
    if kind not in TASK_TYPES | PLAN_TYPES:
        return []
    states = {"PENDING", "RUNNING", "PAUSED", "COMPLETED", "CANCELLED", "FAILED"}
    if kind in PLAN_TYPES:
        states |= {"DRAFT", "SETTLING"}
        if kind not in {"plan_both_cfswing01", "plan_both_cfswing02", "plan_both_gc"}:
            states.add("PARTIAL")
        if kind not in {"plan_both_cfswing01", "plan_both_cfswing02", "plan_both_cpm"}:
            states.add("WAITING")
    elif params.get("instant") is True:
        if kind in {"cond", "trail", "break_even"}:
            states.add("WAITING")
    else:
        if kind in WAITING_TYPES:
            states.add("WAITING")
        if kind in PARTIAL_TYPES:
            states.add("PARTIAL")
        market = str(params.get("marketType", "")).upper()
        if kind in SETTLING_TYPES or (market != "PM" and kind in {"trail", "break_even"}):
            states.add("SETTLING")
        if kind == "alert":
            if alert_trigger_limit(params) > 1:
                states.add("PARTIAL")
            if params.get("alertMode") == "TIMER":
                states.add("WAITING")
    if task.get("parent_id"):
        # Draft children and parent activation prerequisites may target any configured child.
        states |= {"WAITING_DISPATCH", "WAITING"}
    if has_exchange_activation(kind, params):
        states.add("EX_WAITING")
    return [state for state in STATE_ORDER if state in states]
