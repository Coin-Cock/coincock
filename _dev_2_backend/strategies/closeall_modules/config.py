"""清仓配置校验，拒绝无效配置和不适用的计划槽位。"""

import json
import math
import re

from main_app.frontend_i18n import frontend_i18n

PREFIX = "strategy.strategy_closeall."
EXCHANGES = {"binance", "okx", "bybit", "bitget", "gateio", "hyperliquid"}
BASES = {"unconditional", "quote", "value", "profit", "loss", "exclude"}


def failure(code):
    return ValueError(frontend_i18n(PREFIX + code))


def quotes(exchange, market):
    if exchange == "hyperliquid":
        return ["USDC"]
    if market == "FUTURES" and exchange in {"okx", "gateio"}:
        return ["USDT"]
    return ["USDT", "USDC"]


def locked_unit(exchange, market):
    units = quotes(exchange, market)
    return units[0] if len(units) == 1 else None


def finite_number(value):
    if isinstance(value, bool):
        raise failure("invalid_config")
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        raise failure("invalid_config") from None
    if not math.isfinite(number) or number < 0:
        raise failure("invalid_config")
    return number


def validate(params, parent=None):
    exchange, market = params.get("exchange"), params.get("marketType")
    if exchange not in EXCHANGES or market not in {"SPOT", "FUTURES"} or not params.get("account"):
        raise failure("invalid_target")
    config = params.get("closeAllConfig")
    if isinstance(config, str):
        try:
            config = json.loads(config)
        except (ValueError, TypeError):
            raise failure("invalid_config") from None
    if not isinstance(config, dict):
        raise failure("invalid_config")
    bases = config.get("bases")
    if (not isinstance(bases, list) or not bases or any(item not in BASES for item in bases)
            or len(set(bases)) != len(bases)
            or ("unconditional" in bases and len(bases) != 1)):
        raise failure("invalid_config")
    if "quote" in bases and (market != "FUTURES" or len(quotes(exchange, market)) != 2):
        raise failure("invalid_config")
    if config.get("quote") not in quotes(exchange, market):
        raise failure("invalid_config")
    if config.get("direction") not in ({"SELL"} if market == "SPOT" else {"LONG", "SHORT"}):
        raise failure("invalid_config")
    if config.get("execution") not in {"CHASE", "MARKET"} or not isinstance(config.get("confirm"), bool):
        raise failure("invalid_config")
    for name in ("value", "profit", "loss"):
        if name not in bases:
            continue
        rule = config.get(name)
        if not isinstance(rule, dict) or rule.get("condition") not in {">=", "<="}:
            raise failure("invalid_config")
        finite_number(rule.get("threshold"))
        if rule.get("unit") not in {"USDT", "USDC"}:
            raise failure("invalid_config")
        unit = locked_unit(exchange, market)
        if unit and rule["unit"] != unit:
            raise failure("invalid_config")
        if name != "value":
            if rule.get("priceType") not in {"LAST", "MARK"}:
                raise failure("invalid_config")
            if market == "SPOT" and rule["priceType"] != "LAST":
                raise failure("invalid_config")
    excluded = config.get("excluded")
    if not isinstance(excluded, list) or any(not isinstance(item, str) or not re.fullmatch(r"[A-Z0-9][A-Z0-9._-]*", item) for item in excluded):
        raise failure("invalid_config")
    if parent:
        strategy = parent.get("strategy_name")
        if strategy == "plan_both_handoff":
            if parent.get("params", {}).get("handoffType") != "CUSTOM":
                raise failure("invalid_slot")
        elif strategy != "plan_both_gc":
            raise failure("invalid_slot")
    return config


def passes(value, rule):
    threshold = finite_number(rule["threshold"])
    return value >= threshold if rule["condition"] == ">=" else value <= threshold
