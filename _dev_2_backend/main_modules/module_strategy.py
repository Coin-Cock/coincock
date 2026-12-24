"""Strategy execution extracted from main.py."""

from main_app.log_text import log_message
import asyncio
import importlib
import traceback
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional

import exchanges.utils as exchange_utils
from exchanges.core.order_margin_mode import with_order_margin_mode, inherit_order_margin_mode
from exchanges.contract_order_rules import ContractOrderRulesError
from fastapi import BackgroundTasks, HTTPException

from exchanges.core.account import load_account_details
from exchanges.core.auth_failure import ExchangeAuthFailure, auth_failure_handler
from exchanges.fill_confirmation import order_outcome_scope
from main_modules.trading_auth_failure import RUNNERS, build_auth_failure_handler, preserve_auth_failure
from strategies.alert_modules.start_validation import reject_expired_alert_start
from strategies.alert_modules.trigger_count import settle_alert_task
from strategies.builtin_activation_control import builtin_activation_runtime
from strategies.market_rules import begin_task_market_rules, end_task_market_rules, prepare_task_market_rules
from plans.terminal_control import is_plan_stopping, wait_for_plan_children
from plans.cfswing_partial_auto_order import finalize_partial_auto_order
from plans.plan_CPM_terminal_close_transcription import finalize_terminal_close_transcription_flags
from exchanges.core.symbol_input import (
    HYPERLIQUID_MAINNET_DEX,
    SUPPORTED_QUOTE_CURRENCIES,
    get_supported_market_type_text,
    get_supported_quote_currency_text,
    normalize_market_type,
    normalize_exchange_id,
    normalize_exchange_symbol_identity,
)
from exchanges.futures.hyperliquid.hip3_registry import hyperliquid_hip3_registry
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules import (
    module_alert_composite_parent_child_control,
    module_history_processes,
    module_history_records,
    module_market,
    module_position,
    module_prediction_market_runtime,
    module_runtime,
)
from main_modules.module_record_id import (
    consume_requested_record_id,
    take_record_id,
    resolve_runtime_record_suffix,
)
from main_modules.runtime_scene import SCENE_TASK_END_REFRESH
from plans.PlanTray import (
    export_plan_trays_to_plan_state,
    normalize_child_tray_params,
    update_task_status as update_tray_task_status,
)

ACTIVE_TASKS: Dict[str, Dict[str, Any]] = {}
CANCELLATION_EVENTS: Dict[str, asyncio.Event] = {}
POSITION_CACHE: Dict[str, Dict[str, Any]] = {}
CACHED_ADAPTERS: Dict[str, Any] = {}

# Read shutdown state dynamically for current boolean evaluations.
class _ShutdownProxy:
    def __init__(self, getter: Callable[[], bool]):
        self._getter = getter

    def __bool__(self):
        try:
            return bool(self._getter())
        except Exception:
            return False


SYSTEM_SHUTDOWN_FLAG: Any = False
_active_order_outcomes = {}


def _noop_sync_child_task_tray(parent_plan_id: str, child_task_id: str, default_slot_index: Optional[int] = None):
    return None


async def _noop_update_account_cache(exchange: str, account: str, market_type: str):
    return None


_sync_child_task_tray = _noop_sync_child_task_tray
update_account_cache = _noop_update_account_cache

SCALED_SEGMENT_PARAM_MODES = {
    "GENERIC_TRIGGER",
    "LIMIT_PRICE",
    "COND_LIMIT_PRICE",
    "BE_ROI",
    "WICK_OFFSET",
}
SUPPORTED_FEED_MODES = {"THRIFTY", "SAVER", "PRECISION", "NONE"}
ALERT_MARKET_TYPE_FUTURES_ONLY_MODES = {"FUNDING"}
ALERT_MARKET_TYPE_HIDDEN_MODES = {
    "WEBHOOK",
    "PROCESS_STATE",
    "TIMER",
    "SCHEDULED_TIME",
    "COMPOSITE_ARITHMETIC",
    "COMPOSITE_LOGIC",
    "SOCIAL_MEDIA",
}
ALERT_SUPPORTED_PRICE_TYPES = {"LAST", "MARK", "INDEX", "MID", "ORACLE", "BEST_BID", "BEST_ASK"}
ALERT_PRICE_TYPE_RELEVANT_MODES = {"SINGLE", "AVERAGE", "VOLATILITY_SINGLE", "VOLATILITY_FORMULA", "RELATIVE_STRENGTH"}
PM_ALERT_MODES = {"PM_PRICE", "PM_AVERAGE", "PM_VOLATILITY"}
SM_ALERT_MODES = {"SOCIAL_MEDIA"}
PM_ALERT_PRICE_TYPES = {"LAST", "MID", "BEST_BID", "BEST_ASK"}
PM_SWITCHABLE_STRATEGY_MODULE_MAP = {
    "alert": "pm_alert",
    "break_even": "pm_break_even",
    "chase": "pm_chase",
    "limit": "pm_limit",
    "limit_in_exchange": "pm_limit",
    "cond": "pm_cond",
    "trail": "pm_trail",
    "btd": "pm_btd",
    "twap": "pm_twap",
    "twbp": "pm_twbp",
    "signal": "pm_signal",
    "wick": "pm_wick",
}
TASK_END_REFRESH_TERMINAL_STATUSES = {"COMPLETED", "FAILED", "CANCELLED", "PARTIAL", "EMPTY", "EXPIRED"}
TASK_END_REFRESH_EXCLUDED_STRATEGIES = {
    "alert",
    "pm_alert",
    "sm_alert",
    "manual_entry",
    "manual_exit",
    "ctrl",
    "controlprocess",
}


def normalize_scaled_segment_param_mode(raw: Any, fallback: str = "GENERIC_TRIGGER") -> str:
    val = str(raw or "").strip().upper()
    if val in SCALED_SEGMENT_PARAM_MODES:
        return val
    return fallback


def normalize_feed_mode(raw: Any, fallback: str = "SAVER") -> str:
    mode = str(raw or "").strip().upper()
    if mode in SUPPORTED_FEED_MODES:
        return mode
    fallback_mode = str(fallback or "").strip().upper()
    if fallback_mode in SUPPORTED_FEED_MODES:
        return fallback_mode
    return "SAVER"


def get_default_feed_mode() -> str:
    return normalize_feed_mode(getattr(exchange_utils, "FEED_MODE", "SAVER"))


def _normalize_runtime_market_type(raw: Any) -> str:
    text = str(raw or "").strip().upper()
    if text in {"PM", "PREDICTION_MARKET"}:
        return "PM"
    if text in {"SPOT", "CASH"}:
        return "SPOT"
    if text in {"FUTURES", "FUTURE", "SWAP", "PERP", "PERPETUAL", "CONTRACT"}:
        return "FUTURES"
    return ""


def _is_prediction_market_strategy_params(params: Any) -> bool:
    if not isinstance(params, dict):
        return False
    market_type = _normalize_runtime_market_type(
        params.get("marketType") or params.get("market_type"),
    )
    return market_type == "PM"


def _is_social_media_alert_params(strategy_name: Any, params: Any) -> bool:
    if str(strategy_name or "").strip().lower() != "alert":
        return False
    if not isinstance(params, dict):
        return False
    alert_mode = str(params.get("alertMode") or params.get("alert_mode") or "").strip().upper()
    return alert_mode in SM_ALERT_MODES


def _resolve_strategy_runtime_module_name(strategy_name: Any, params: Any) -> str:
    from strategies.alert_modules.position_quantity_data import is_position_quantity_alert
    from strategies.alert_modules.webhook import uses_native_event_runtime
    normalized_strategy_name = str(strategy_name or "").strip()
    if is_position_quantity_alert(normalized_strategy_name, params):
        return "alert"
    if uses_native_event_runtime(normalized_strategy_name, params):
        return "alert"
    if _is_social_media_alert_params(normalized_strategy_name, params):
        return "sm_alert"
    if _is_prediction_market_strategy_params(params):
        return PM_SWITCHABLE_STRATEGY_MODULE_MAP.get(normalized_strategy_name, normalized_strategy_name)
    return normalized_strategy_name


def _normalize_alert_market_type(
    params: Dict[str, Any],
    *,
    strategy_name: Optional[str] = None,
    context_label: str,
) -> None:
    if not isinstance(params, dict):
        return
    normalized_strategy_name = str(strategy_name or params.get("strategy_name") or "").strip().lower()
    if normalized_strategy_name != "alert":
        return

    alert_mode = str(
        params.get("pmAlertMode")
        or params.get("pm_alert_mode")
        or params.get("alertMode")
        or params.get("alert_mode")
        or "SINGLE"
    ).strip().upper()
    params["alertMode"] = alert_mode
    params["alert_mode"] = alert_mode

    from strategies.alert_modules.webhook import uses_native_event_runtime
    if uses_native_event_runtime(normalized_strategy_name, params):
        params.pop("marketType", None)
        params.pop("market_type", None)
        return

    raw_pm_market_type = _normalize_runtime_market_type(params.get("marketType") or params.get("market_type"))
    if alert_mode in PM_ALERT_MODES or raw_pm_market_type == "PM":
        params["marketType"] = "PM"
        params["market_type"] = "PM"
        return

    raw_market_type = str(params.get("marketType") or params.get("market_type") or "").strip().upper()
    market_type = normalize_market_type(raw_market_type)
    if raw_market_type and not market_type:
        raise HTTPException(
            status_code=400,
            detail=fi18n(
                "ui.backend.text.alert_market_type_invalid_supported",
                {"p0": get_supported_market_type_text()},
            ),
        )

    if alert_mode in ALERT_MARKET_TYPE_HIDDEN_MODES:
        params.pop("marketType", None)
        params.pop("market_type", None)
        return

    if alert_mode in ALERT_MARKET_TYPE_FUTURES_ONLY_MODES:
        params["marketType"] = "FUTURES"
        params["market_type"] = "FUTURES"
        return

    if not market_type:
        raise HTTPException(
            status_code=400,
            detail=fi18n("ui.backend.text.alert_symbol_info_missing_market_type"),
        )

    params["marketType"] = market_type
    params["market_type"] = market_type


def _normalize_alert_price_type(
    params: Dict[str, Any],
    *,
    strategy_name: Optional[str] = None,
) -> None:
    if not isinstance(params, dict):
        return
    normalized_strategy_name = str(strategy_name or params.get("strategy_name") or "").strip().lower()
    if normalized_strategy_name != "alert":
        return
    raw_price_type = str(
        params.get("pmPriceType")
        or params.get("pm_price_type")
        or params.get("priceType")
        or params.get("price_type")
        or ""
    ).strip().upper() or "LAST"
    market_type = _normalize_runtime_market_type(params.get("marketType") or params.get("market_type"))
    alert_mode = str(
        params.get("pmAlertMode")
        or params.get("pm_alert_mode")
        or params.get("alertMode")
        or params.get("alert_mode")
        or ""
    ).strip().upper()
    if market_type == "PM" or alert_mode in PM_ALERT_MODES:
        price_type = raw_price_type
        params["pmPriceType"] = price_type
        params["pm_price_type"] = price_type
    else:
        price_type = raw_price_type
    params["priceType"] = price_type
    params["price_type"] = price_type


def _alert_requires_forced_precision(params: Dict[str, Any], *, strategy_name: Optional[str] = None) -> bool:
    if not isinstance(params, dict):
        return False
    normalized_strategy_name = str(strategy_name or params.get("strategy_name") or "").strip().lower()
    if normalized_strategy_name == "ladder":
        return True
    if normalized_strategy_name != "alert":
        return False
    exchange_id = str(params.get("exchange") or "").strip().lower()
    if exchange_id != "hyperliquid":
        return False
    alert_mode = str(params.get("alertMode") or params.get("alert_mode") or "SINGLE").strip().upper()
    if alert_mode not in ALERT_PRICE_TYPE_RELEVANT_MODES:
        return False
    price_type = str(params.get("priceType") or params.get("price_type") or "LAST").strip().upper()
    return price_type == "LAST"


def _inject_parent_trading_pair_fields(params: Dict[str, Any], parent_params: Optional[Dict[str, Any]] = None) -> None:
    if not isinstance(params, dict):
        return
    if not isinstance(parent_params, dict):
        return

    parent_exchange = normalize_exchange_id(parent_params.get("exchange"))
    current_exchange = normalize_exchange_id(params.get("exchange"))
    if not current_exchange and parent_exchange:
        params["exchange"] = parent_exchange
        current_exchange = parent_exchange

    if not params.get("symbol") and parent_params.get("symbol"):
        params["symbol"] = parent_params.get("symbol")
    if not params.get("quote_currency") and parent_params.get("quote_currency"):
        params["quote_currency"] = parent_params.get("quote_currency")
    if not params.get("quoteCurrency") and parent_params.get("quoteCurrency"):
        params["quoteCurrency"] = parent_params.get("quoteCurrency")
    has_quote_unit_snapshot = (
        "convenient_quote_unit_enabled" in params
        or "convenientQuoteUnitEnabled" in params
    )
    if not has_quote_unit_snapshot:
        if "convenient_quote_unit_enabled" in parent_params:
            params["convenient_quote_unit_enabled"] = parent_params.get(
                "convenient_quote_unit_enabled",
            )
            params["convenientQuoteUnitEnabled"] = params["convenient_quote_unit_enabled"]
        elif "convenientQuoteUnitEnabled" in parent_params:
            params["convenientQuoteUnitEnabled"] = parent_params.get(
                "convenientQuoteUnitEnabled",
            )
            params["convenient_quote_unit_enabled"] = params["convenientQuoteUnitEnabled"]
    elif "convenient_quote_unit_enabled" in params and "convenientQuoteUnitEnabled" not in params:
        params["convenientQuoteUnitEnabled"] = params["convenient_quote_unit_enabled"]
    elif "convenientQuoteUnitEnabled" in params and "convenient_quote_unit_enabled" not in params:
        params["convenient_quote_unit_enabled"] = params["convenientQuoteUnitEnabled"]
    if not params.get("account") and parent_params.get("account"):
        params["account"] = parent_params.get("account")
    if not params.get("account_desc") and parent_params.get("account_desc"):
        params["account_desc"] = parent_params.get("account_desc")
    if not params.get("marketType") and parent_params.get("marketType"):
        params["marketType"] = parent_params.get("marketType")
    if not params.get("market_type") and parent_params.get("market_type"):
        params["market_type"] = parent_params.get("market_type")
    if current_exchange != "hyperliquid":
        return
    if parent_exchange != "hyperliquid":
        return
    if not params.get("hyperliquid_dex_type") and parent_params.get("hyperliquid_dex_type"):
        params["hyperliquid_dex_type"] = parent_params.get("hyperliquid_dex_type")
    if not params.get("hyperliquidDexType") and parent_params.get("hyperliquidDexType"):
        params["hyperliquidDexType"] = parent_params.get("hyperliquidDexType")


def _validate_exchange_symbol_identity(
    params: Dict[str, Any],
    *,
    context_label: str,
    strategy_name: Optional[str] = None,
) -> None:
    if not isinstance(params, dict):
        return
    strategy_name = str(strategy_name or params.get("strategy_name") or "").strip().lower()
    if _is_prediction_market_strategy_params(params):
        params["marketType"] = "PM"
        params["market_type"] = "PM"
        return
    if strategy_name in {"alert", "controlprocess", "closeall", "plan_both_gc", "plan_both_cpm"}:
        # Alert, GC and CPM root tasks orchestrate multiple symbols and skip single-symbol order validation.
        return
    if (
        strategy_name == "plan_both_handoff"
        and str(params.get("handoffType") or "").strip().upper() == "CUSTOM"
    ):
        # HANDOFF-CUSTOM roots orchestrate relays without binding a single symbol.
        return

    identity = normalize_exchange_symbol_identity(
        params.get("exchange"),
        params.get("symbol"),
        params.get("quote_currency") or params.get("quoteCurrency"),
        hyperliquid_dex_type=params.get("hyperliquid_dex_type") or params.get("hyperliquidDexType"),
    )
    exchange_id = identity["exchange"]
    symbol_base = identity["symbol"]
    quote_currency = identity["quote_currency"]
    dex_type = identity["hyperliquid_dex_type"]
    raw_market_type = str(params.get("marketType") or params.get("market_type") or "").strip().upper()
    raw_quote_currency = str(params.get("quote_currency") or params.get("quoteCurrency") or "").strip().upper()
    market_type = normalize_market_type(raw_market_type)
    allows_missing_market_type = strategy_name == "plan_both_scaled"

    if raw_market_type and not market_type:
        raise HTTPException(
            status_code=400,
            detail=fi18n(
                "ui.backend.text.market_type_invalid_supported",
                {"p0": get_supported_market_type_text()},
            ),
        )

    if raw_quote_currency and not quote_currency:
        raise HTTPException(
            status_code=400,
            detail=fi18n(
                "ui.backend.text.quote_currency_invalid_supported",
                {"p0": get_supported_quote_currency_text()},
            ),
        )

    if not symbol_base or not quote_currency:
        raise HTTPException(
            status_code=400,
            detail=fi18n(
                "ui.backend.text.symbol_info_missing_symbol_quote_currency"
                if allows_missing_market_type
                else "ui.backend.text.symbol_info_missing_required_fields"
            ),
        )

    params["symbol"] = symbol_base
    params["quote_currency"] = quote_currency
    params["quoteCurrency"] = quote_currency

    if market_type:
        params["marketType"] = market_type
        params["market_type"] = market_type
    else:
        params.pop("marketType", None)
        params.pop("market_type", None)
        if not allows_missing_market_type:
            raise HTTPException(
                status_code=400,
                detail=fi18n("ui.backend.text.symbol_info_missing_required_fields"),
            )

    if exchange_id != "hyperliquid":
        return

    if market_type == "SPOT":
        params.pop("hyperliquid_dex_type", None)
        params.pop("hyperliquidDexType", None)
        return

    account_name = str(params.get("account") or "").strip()
    account_details = load_account_details(exchange_id, account_name) if account_name else {}
    hyperliquid_network = "testnet" if bool(account_details.get("local_account_is_demo")) else "mainnet"

    if not dex_type:
        raise HTTPException(
            status_code=400,
            detail=fi18n(
                "ui.backend.text.hyperliquid_symbol_info_missing_symbol_quote_dex"
                if allows_missing_market_type
                else "ui.backend.text.hyperliquid_symbol_info_missing_required_fields"
            ),
        )

    params["hyperliquid_dex_type"] = dex_type
    params["hyperliquidDexType"] = dex_type

    if dex_type != HYPERLIQUID_MAINNET_DEX:
        entry = hyperliquid_hip3_registry.resolve_symbol_entry(
            symbol_base,
            hyperliquid_network,
            quote_symbol=quote_currency,
            dex_name=dex_type,
        )
        if not entry:
            raise HTTPException(
                status_code=400,
                detail=fi18n(
                    "ui.backend.text.hyperliquid_hip3_symbol_not_found_testnet"
                    if hyperliquid_network == "testnet"
                    else "ui.backend.text.hyperliquid_hip3_symbol_not_found_mainnet",
                    {"p0": symbol_base, "p1": quote_currency, "p2": dex_type},
                ),
            )
        params["feedMode"] = "SAVER"
        params["feed_mode"] = "SAVER"
        params["marketFeedMode"] = "SAVER"
        params["market_feed_mode"] = "SAVER"


def _strategy_scope_tag(task_id: str, strategy_name: Optional[str]) -> str:
    normalized_task_id = str(task_id or "").strip()
    name = str(strategy_name or "").strip()
    if name.startswith("plan_"):
        plan_prefitwitter_map = {
            "plan_both_Scaled": "SCALED",
            "plan_both_CPM": "CPM",
            "plan_both_CFswing01": "CFSWING01",
            "plan_both_CFswing02": "CFSWING02",
            "plan_both_handoff": "HANDOFF",
            "plan_both_gc": "GC",
        }
        prefix = plan_prefitwitter_map.get(
            name,
            name.replace("plan_both_", "").replace("plan_", "").upper() or "PLAN",
        )
        suffix = normalized_task_id or "0000"
        return f"{prefix}-{suffix}"
    task_prefitwitter_map = {
        "limit_in_exchange": "LIMIT",
        "ladder": "LADDER",
        "sm_alert": "SM-ALERT",
        "pm_break_even": "PM-BE",
        "pm_chase": "PM-CHASE",
        "pm_cond": "PM-COND",
        "pm_signal": "PM-SIGNAL",
        "pm_trail": "PM-TRAIL",
        "pm_btd": "PM-BTD",
        "pm_twap": "PM-TWAP",
        "pm_twbp": "PM-TWBP",
        "pm_wick": "PM-WICK",
        "controlprocess": "CTRL",
    }
    prefix = task_prefitwitter_map.get(name, name.upper() if name else "TASK")
    suffix = normalized_task_id or "000000"
    return f"{prefix}-{suffix}"


def _strategy_requires_no_feed(params: Dict[str, Any], strategy_name: Optional[str] = None) -> bool:
    name = str(strategy_name or (params or {}).get("strategy_name") or "").strip().lower()
    from strategies.alert_modules.webhook import requires_no_market_feed
    if requires_no_market_feed({"strategy_name": name, "params": params}):
        return True
    return name in {"signal", "pm_signal"}


def _print_strategy_scoped(task_id: str, strategy_name: Optional[str], message: str, *, flush: bool = True):
    t_str = exchange_utils.format_log_time_utc()
    scope_tag = _strategy_scope_tag(task_id, strategy_name)
    print(f"[{t_str}] [{scope_tag}] {message}", flush=flush)


def _mark_pre_run_cancelled_task(task_id: str, strategy_name: Optional[str], progress: str) -> None:
    task = ACTIVE_TASKS.get(task_id)
    if not isinstance(task, dict):
        return
    current_status = str(task.get("status") or "").upper()
    if current_status in {"COMPLETED", "FAILED", "PARTIAL", "CANCELLED"}:
        return
    task["status"] = "CANCELLED"
    task["progress"] = progress
    if not task.get("error"):
        task["error"] = fi18n("ui.backend.text.plan_cancelled_child_not_started")
    _print_strategy_scoped(task_id, strategy_name, progress)


def _first_non_empty_text(*values: Any) -> str:
    for value in values:
        text = str(value or "").strip()
        if text:
            return text
    return ""


def _task_value(task: Dict[str, Any], params: Dict[str, Any], *keys: str) -> Any:
    for source in (task, params):
        if not isinstance(source, dict):
            continue
        for key in keys:
            if key in source and source.get(key) not in (None, ""):
                return source.get(key)
    return ""


def _split_trading_symbol(raw_symbol: Any) -> tuple[str, str]:
    text = str(raw_symbol or "").strip()
    if not text:
        return "", ""
    if ":" in text:
        left, right = text.split(":", 1)
        if (
            right.strip().upper() in SUPPORTED_QUOTE_CURRENCIES
            and not any(separator in left for separator in ("/", "_", "-"))
        ):
            return left.strip(), right.strip()
        text = left.strip() if any(separator in left for separator in ("/", "_", "-")) else right.strip()
    for separator in ("/", "_", "-"):
        if separator not in text:
            continue
        base, quote_tail = text.split(separator, 1)
        quote = quote_tail.split(separator, 1)[0]
        return base.strip(), quote.strip()
    upper_text = text.upper()
    for quote in sorted(SUPPORTED_QUOTE_CURRENCIES, key=len, reverse=True):
        if upper_text.endswith(quote) and len(upper_text) > len(quote):
            return text[: -len(quote)].strip(), quote
    return text, ""


def _normalize_task_end_position_side(value: Any) -> str:
    text = str(value or "").strip().upper()
    if text in {"LONG", "OPEN_LONG", "CLOSE_LONG", "DUO"}:
        return "LONG"
    if text in {"SHORT", "OPEN_SHORT", "CLOSE_SHORT", "KONG"}:
        return "SHORT"
    return ""


def _resolve_task_end_position_side(params: Dict[str, Any], market_type: str) -> str:
    if market_type != "FUTURES" or not isinstance(params, dict):
        return ""

    explicit = _normalize_task_end_position_side(
        params.get("positionSide")
        or params.get("position_side")
        or params.get("posSide")
        or params.get("pos_side")
    )
    if explicit:
        return explicit

    action = str(
        params.get("futuresAction")
        or params.get("futures_action")
        or params.get("positionAction")
        or params.get("position_action")
        or params.get("action")
        or ""
    ).strip().upper()
    side = str(
        params.get("futuresSide")
        or params.get("futures_side")
        or params.get("orderSide")
        or params.get("order_side")
        or params.get("side")
        or ""
    ).strip().upper()

    if side in {"LONG", "SHORT"}:
        return side
    if action in {"OPEN", "ENTRY", "ENTER", "ADD"}:
        if side == "BUY":
            return "LONG"
        if side == "SELL":
            return "SHORT"
    if action in {"CLOSE", "EXIT", "REDUCE"}:
        if side == "BUY":
            return "SHORT"
        if side == "SELL":
            return "LONG"
    return _normalize_task_end_position_side(params.get("direction"))


def _task_end_refresh_allowed(strategy_name: Any, runtime_strategy_name: Any) -> bool:
    names = {
        str(strategy_name or "").strip().lower(),
        str(runtime_strategy_name or "").strip().lower(),
    }
    return not any(name in TASK_END_REFRESH_EXCLUDED_STRATEGIES for name in names if name)


def _resolve_task_end_crypto_target(
    task: Dict[str, Any],
    params: Dict[str, Any],
    *,
    market_type: str,
) -> Dict[str, str]:
    exchange = normalize_exchange_id(_task_value(task, params, "exchange", "exchange_id", "exchangeId"))
    account = str(_task_value(task, params, "account", "account_name", "accountName") or "").strip()
    dex_type = str(
        _task_value(
            task,
            params,
            "hyperliquid_dex_type",
            "hyperliquidDexType",
            "dexType",
        )
        or ""
    ).strip().lower()

    raw_symbol = _task_value(
        task,
        params,
        "symbol",
        "base",
        "baseSymbol",
        "base_symbol",
        "coin",
        "asset",
        "api_sym",
    )
    split_base, split_quote = _split_trading_symbol(raw_symbol)
    raw_quote = _task_value(
        task,
        params,
        "quote_currency",
        "quoteCurrency",
        "quote",
        "quoteSymbol",
        "quote_symbol",
    )
    identity = normalize_exchange_symbol_identity(
        exchange,
        split_base,
        raw_quote or split_quote,
        hyperliquid_dex_type=dex_type,
    )
    position_side = _resolve_task_end_position_side(params, market_type)
    return {
        "exchange": identity["exchange"],
        "account": account,
        "symbol": identity["symbol"],
        "quote_currency": identity["quote_currency"],
        "hyperliquid_dex_type": identity["hyperliquid_dex_type"],
        "position_side": position_side,
    }


def _resolve_task_end_pm_target(task: Dict[str, Any], params: Dict[str, Any]) -> Dict[str, str]:
    provider_id = _first_non_empty_text(
        _task_value(task, params, "provider_id", "providerId"),
        _task_value(task, params, "exchange"),
    ).lower()
    account = _first_non_empty_text(
        _task_value(task, params, "account_id", "accountId"),
        _task_value(task, params, "account"),
    )
    token_id = _first_non_empty_text(
        _task_value(
            task,
            params,
            "actual_token_id",
            "actualTokenId",
            "selectedTokenId",
            "selected_token_id",
            "token_id",
            "tokenId",
            "rawAssetId",
            "raw_asset_id",
        )
    )
    if not token_id:
        event_identifier = _first_non_empty_text(
            _task_value(task, params, "eventIdentifier", "event_identifier", "instrumentRaw", "instrument_raw")
        )
        if event_identifier.isdigit():
            token_id = event_identifier
    return {
        "provider_id": provider_id,
        "account": account,
        "token_id": token_id,
    }


async def _refresh_task_end_position_if_needed(
    task_id: str,
    strategy_name: Any,
    runtime_strategy_name: Any,
    params: Dict[str, Any],
) -> None:
    task = ACTIVE_TASKS.get(task_id)
    if not isinstance(task, dict):
        return
    final_status = str(task.get("status") or "").strip().upper()
    if final_status not in TASK_END_REFRESH_TERMINAL_STATUSES:
        return
    if not _task_end_refresh_allowed(strategy_name, runtime_strategy_name):
        return

    task_params = task.get("params") if isinstance(task.get("params"), dict) else params
    if not isinstance(task_params, dict):
        task_params = {}
    market_type = _normalize_runtime_market_type(
        _task_value(task, task_params, "marketType", "market_type", "market")
    )
    if not market_type and str(runtime_strategy_name or "").strip().lower().startswith("pm_"):
        market_type = "PM"
    if market_type == "PM":
        target = _resolve_task_end_pm_target(task, task_params)
        account = target["account"]
        token_id = target["token_id"]
        log_provider = target["provider_id"] or (
            "hyperliquid" if account.lower().startswith("hyperliquid/") else "polymarket"
        )
        if not account or not token_id:
            exchange_utils.position_log(
                log_message('main_modules_module_strategy.refresh_task_end_position_if_needed_02'),
                log_provider,
                account,
                "PM",
                symbol=token_id,
                scene=SCENE_TASK_END_REFRESH,
                error=log_message('main_modules_module_strategy.refresh_task_end_position_if_needed_04'),
            )
            return
        try:
            result = await module_prediction_market_runtime.refresh_token_position(
                account,
                token_id,
                provider_id=target["provider_id"],
                scene=SCENE_TASK_END_REFRESH,
            )
            if isinstance(result, dict) and result.get("status") not in {"ok", "disabled"}:
                exchange_utils.position_log(
                    log_message('main_modules_module_strategy.refresh_task_end_position_if_needed_01'),
                    log_provider,
                    account,
                    "PM",
                    symbol=token_id,
                    scene=SCENE_TASK_END_REFRESH,
                    error=result.get("error") or result.get("message") or result.get("status"),
                )
        except Exception as exc:
            exchange_utils.position_log(
                log_message('main_modules_module_strategy.refresh_task_end_position_if_needed_01'),
                log_provider,
                account,
                "PM",
                symbol=token_id,
                scene=SCENE_TASK_END_REFRESH,
                error=str(exc),
            )
        return

    if market_type not in {"FUTURES", "SPOT"}:
        return

    target = _resolve_task_end_crypto_target(task, task_params, market_type=market_type)
    if not (target["exchange"] and target["account"] and target["symbol"] and target["quote_currency"]):
        exchange_utils.position_log(
            log_message('main_modules_module_strategy.refresh_task_end_position_if_needed_02'),
            target["exchange"],
            target["account"],
            market_type,
            symbol=target["symbol"],
            side=target["position_side"],
            scene=SCENE_TASK_END_REFRESH,
            error=log_message('main_modules_module_strategy.refresh_task_end_position_if_needed_03'),
        )
        return
    try:
        result = await module_market.refresh_single_position_cache(
            module_runtime.API_KEYS,
            module_runtime.FEED,
            module_runtime.get_exchange_adapter,
            POSITION_CACHE,
            module_position.is_bucket_activation_enabled,
            target["exchange"],
            target["account"],
            target["symbol"],
            target["quote_currency"],
            market_type=market_type,
            hyperliquid_dex_type=target["hyperliquid_dex_type"],
            position_side=target["position_side"],
            scene=SCENE_TASK_END_REFRESH,
        )
        if isinstance(result, dict) and result.get("status") != "ok":
            exchange_utils.position_log(
                log_message('main_modules_module_strategy.refresh_task_end_position_if_needed_01'),
                target["exchange"],
                target["account"],
                market_type,
                symbol=target["symbol"],
                side=target["position_side"],
                scene=SCENE_TASK_END_REFRESH,
                error=result.get("message") or result.get("error") or result.get("status"),
            )
    except Exception as exc:
        exchange_utils.position_log(
            log_message('main_modules_module_strategy.refresh_task_end_position_if_needed_01'),
            target["exchange"],
            target["account"],
            market_type,
            symbol=target["symbol"],
            side=target["position_side"],
            scene=SCENE_TASK_END_REFRESH,
            error=str(exc),
        )


def resolve_feed_mode_from_params(params: Dict[str, Any], fallback: str = "SAVER") -> str:
    if not isinstance(params, dict):
        return normalize_feed_mode(None, fallback)
    return normalize_feed_mode(
        params.get("feedMode")
        or params.get("feed_mode")
        or params.get("marketFeedMode")
        or params.get("market_feed_mode"),
        fallback,
    )


def ensure_params_feed_mode(params: Dict[str, Any], fallback: str = "SAVER") -> str:
    from strategies.alert_modules.position_quantity_data import is_position_quantity_alert
    normalized_mode = resolve_feed_mode_from_params(params, fallback=fallback)
    if not isinstance(params, dict):
        return normalized_mode
    if is_position_quantity_alert(params.get("strategy_name"), params):
        normalized_mode = "SAVER"
    elif _strategy_requires_no_feed(params, strategy_name=params.get("strategy_name")):
        normalized_mode = "NONE"
    elif _alert_requires_forced_precision(params, strategy_name=params.get("strategy_name")):
        normalized_mode = "PRECISION"
    params["feedMode"] = normalized_mode
    params["feed_mode"] = normalized_mode
    params["marketFeedMode"] = normalized_mode
    params["market_feed_mode"] = normalized_mode
    return normalized_mode


def set_runtime(
    *,
    active_tasks: Dict[str, Dict[str, Any]],
    cancellation_events: Dict[str, asyncio.Event],
    position_cache: Dict[str, Dict[str, Any]],
    cached_adapters: Dict[str, Any],
    system_shutdown_flag_getter: Callable[[], bool],
    sync_child_task_tray_cb: Callable[[str, str, Optional[int]], None],
    update_account_cache_cb: Callable[[str, str, str], Any],
):
    global ACTIVE_TASKS, CANCELLATION_EVENTS, POSITION_CACHE, CACHED_ADAPTERS
    global SYSTEM_SHUTDOWN_FLAG, _sync_child_task_tray, update_account_cache

    ACTIVE_TASKS = active_tasks
    CANCELLATION_EVENTS = cancellation_events
    POSITION_CACHE = position_cache
    CACHED_ADAPTERS = cached_adapters
    module_alert_composite_parent_child_control.alert_composite_set_active_tasks_store(active_tasks)
    SYSTEM_SHUTDOWN_FLAG = _ShutdownProxy(system_shutdown_flag_getter)
    _sync_child_task_tray = sync_child_task_tray_cb
    update_account_cache = update_account_cache_cb


@with_order_margin_mode
async def run_strategy_wrapper(task_id: str, strategy_name: str, params: Dict[str, Any], parent_id: str = None):
    runner = asyncio.current_task()
    RUNNERS[task_id] = runner
    try:
        await _run_strategy(task_id, strategy_name, params, parent_id)
    finally:
        if RUNNERS.get(task_id) is runner:
            RUNNERS.pop(task_id, None)


async def _run_strategy(task_id: str, strategy_name: str, params: Dict[str, Any], parent_id: str):
    task = ACTIVE_TASKS.get(task_id)
    if task is None or task.get("status") == "WAITING_DISPATCH":
        return
    if task.get("status") == "CANCELLED":
        CANCELLATION_EVENTS.pop(task_id, None)
        module_history_records.stamp_terminal_retention_metadata(task_id, ACTIVE_TASKS)
        return
    if SYSTEM_SHUTDOWN_FLAG: return
    runtime_strategy_name = _resolve_strategy_runtime_module_name(strategy_name, params)
    parent_mode_fallback = get_default_feed_mode()
    parent_params = {}
    if parent_id and parent_id in ACTIVE_TASKS:
        parent_params = ACTIVE_TASKS[parent_id].get("params", {}) or {}
        parent_mode_fallback = resolve_feed_mode_from_params(
            parent_params,
            fallback=parent_mode_fallback,
        )
    _inject_parent_trading_pair_fields(params, parent_params=parent_params)
    inherit_order_margin_mode(params, parent_params)
    if runtime_strategy_name not in {"pm_limit", "pm_cond", "pm_alert", "pm_break_even", "pm_chase", "pm_trail", "pm_btd", "pm_twap", "pm_twbp", "pm_signal", "pm_wick"}:
        _normalize_alert_market_type(
            params,
            strategy_name=strategy_name,
            context_label=fi18n('ui.backend.text.module_strategy_run_strategy_wrapper_001') if parent_id else fi18n('ui.backend.text.module_strategy_run_strategy_wrapper_002'),
        )
        _normalize_alert_price_type(params, strategy_name=strategy_name)
    _validate_exchange_symbol_identity(
        params,
        context_label=fi18n('ui.backend.text.module_strategy_run_strategy_wrapper_001') if parent_id else fi18n('ui.backend.text.module_strategy_run_strategy_wrapper_002'),
        strategy_name=strategy_name,
    )
    ensure_params_feed_mode(params, fallback=parent_mode_fallback)

    # Calculate state.
    target_status = 'PENDING'
    if runtime_strategy_name in {'alert', 'pm_alert', 'sm_alert'}:
        target_status = 'RUNNING'
    elif runtime_strategy_name in {'signal', 'pm_signal'}:
        target_status = 'PAUSED' if params.get('initialPause', False) else 'RUNNING'
        target_id = params.get('targetTaskId')
        if target_id and target_id in ACTIVE_TASKS:
            if ACTIVE_TASKS[target_id].get('status') == 'PAUSED':
                target_status = 'PAUSED'
    elif strategy_name.startswith('plan_'):
        # Default to RUNNING.
        target_status = 'RUNNING'
        if strategy_name == 'plan_both_CPM':
            cpm_trigger_type = str(params.get('cpmTriggerType', 'PNL') or 'PNL').upper()
            if cpm_trigger_type == 'PNL':
                target_status = 'PENDING'
        elif strategy_name == 'plan_both_handoff':
            prereq = params.get('prereq_id')
            if prereq and str(prereq).strip() not in ["NONE", "", "null", "undefined"]:
                target_status = 'WAITING'
            else:
                handoff_type = str(params.get('handoffType') or params.get('handoff_type') or '').strip().upper()
                try:
                    has_plan_trigger = float(params.get('triggerPrice', 0) or params.get('trigger_price', 0) or 0) > 0
                except Exception:
                    has_plan_trigger = False
                if handoff_type == 'BRACKET' and has_plan_trigger:
                    target_status = 'WAITING'
        elif strategy_name == 'plan_both_gc':
            prereq = params.get('prereq_id')
            if prereq and str(prereq).strip() not in ["NONE", "", "null", "undefined"]:
                target_status = 'WAITING'
        elif strategy_name in {'plan_both_grid01', 'plan_both_grid02'}:
            has_price_trigger = False
            has_rsi_trigger = False
            try:
                has_price_trigger = float(params.get('triggerPrice', 0) or 0) > 0
            except Exception:
                has_price_trigger = False
            try:
                has_rsi_trigger = (
                    str(params.get('rsiMode') or '').strip().upper() not in {"", "NONE"}
                    and float(params.get('rsiThreshold', 0) or 0) > 0
                )
            except Exception:
                has_rsi_trigger = False

            grid_type = str(params.get('gridType') or params.get('grid_type') or '').strip().upper()
            create_behavior = str(
                params.get('createBehavior') or params.get('create_behavior') or ''
            ).strip().upper()
            if has_price_trigger or has_rsi_trigger:
                target_status = 'WAITING'
            elif grid_type != 'NEUTRAL' and create_behavior not in {'', 'NONE'}:
                target_status = 'PENDING'
            else:
                target_status = 'RUNNING'
        # SCALED starts in WAITING when configured with a price trigger.
        elif strategy_name == 'plan_both_Scaled':
            trigger_price_raw = params.get('triggerPrice', 0)
            try:
                if float(trigger_price_raw) > 0:
                    target_status = 'WAITING'
            except:
                pass
    
    # Update state safely.
    if task_id in ACTIVE_TASKS:
        if parent_id: ACTIVE_TASKS[task_id]['parent_id'] = parent_id
        
        current_status = ACTIVE_TASKS[task_id].get('status')
        if current_status == 'PENDING':
            ACTIVE_TASKS[task_id]['status'] = target_status
        elif current_status == 'WAITING' and target_status == 'RUNNING':
            pass 

    # Inject launchers.
    async def internal_launcher(strat, p, pid):
        cid = take_record_id("t")
        parent_plan = ACTIVE_TASKS.get(pid, {})
        if is_plan_stopping(parent_plan, CANCELLATION_EVENTS.get(pid)):
            raise RuntimeError(fi18n('ui.backend.text.plan_stopping_dispatch_rejected'))
        parent_plan_type = str(parent_plan.get("strategy_name") or "")
        parent_feed_mode = resolve_feed_mode_from_params(
            parent_plan.get("params", {}),
            fallback=get_default_feed_mode(),
        )
        normalized_params = p.copy() if isinstance(p, dict) else {}
        inherit_order_margin_mode(normalized_params, parent_plan.get("params", {}) or {})
        _inject_parent_trading_pair_fields(normalized_params, parent_params=parent_plan.get("params", {}) or {})
        _normalize_alert_market_type(
            normalized_params,
            strategy_name=strat,
            context_label=fi18n('ui.backend.text.module_strategy_internal_launcher_001'),
        )
        _normalize_alert_price_type(normalized_params, strategy_name=strat)
        _validate_exchange_symbol_identity(normalized_params, context_label=fi18n('ui.backend.text.module_strategy_internal_launcher_001'), strategy_name=strat)
        ensure_params_feed_mode(normalized_params, fallback=parent_feed_mode)
        normalize_child_tray_params(
            parent_plan_type,
            normalized_params,
            parent_plan_params=parent_plan.get("params", {}) or {},
        )

        ACTIVE_TASKS[cid] = {
            "task_id": cid, "strategy_name": strat, "status": "PENDING",
            "params": normalized_params, "progress": fi18n("ui.backend.text.auto_deriving"), "error": None,
            "creation_time": datetime.now(timezone.utc).isoformat(),
            "parent_id": pid
        }
        CANCELLATION_EVENTS[cid] = asyncio.Event()
        if str(parent_plan_type).startswith("plan_"):
            _sync_child_task_tray(pid, cid)
        asyncio.create_task(run_strategy_wrapper(cid, strat, normalized_params, pid))
        return cid

    if strategy_name.startswith('plan_'):
        params['launcher'] = internal_launcher
    # ==========================================================

    def safe_parse(key, type_func, default_val):
        val = params.get(key)
        if type_func == bool: 
            if isinstance(val, bool): return val
            return str(val).lower() == 'true'
        if val is None or str(val).strip() == '' or str(val).lower() == 'nan': 
            return default_val
        try: return type_func(val)
        except (ValueError, TypeError): return default_val

    def clamp_non_negative_param(key, *, keep_none=False, to_int=False):
        if key not in params:
            return

        value = params.get(key)
        if value is None:
            if not keep_none:
                params[key] = 0 if to_int else 0.0
            return

        try:
            numeric = float(value)
        except (TypeError, ValueError):
            if keep_none:
                params[key] = None
            else:
                params[key] = 0 if to_int else 0.0
            return

        if numeric < 0:
            numeric = 0.0

        params[key] = int(numeric) if to_int else float(numeric)

    # Parse parameters.
    params['amount'] = safe_parse('amount', float, 0.0)
    params['duration'] = safe_parse('duration', float, 0.0)
    params['orderCount'] = safe_parse('orderCount', int, 0)
    params['triggerPrice'] = safe_parse('triggerPrice', float, 0.0)
    alert_mode_raw = str(
        params.get('pmAlertMode')
        or params.get('pm_alert_mode')
        or params.get('alertMode')
        or params.get('alert_mode')
        or 'SINGLE'
    ).strip().upper()
    if strategy_name == 'alert' and alert_mode_raw in {'AVERAGE', 'PM_AVERAGE'}:
        from strategies.alert_modules.average_price import AlertAveragePrice, validate_average_condition, validate_average_sample_delay
        average_config = AlertAveragePrice(params.get('averageWindowSeconds'), params.get('averageEvaluationMode'))
        validate_average_condition(average_config, params.get('triggerCondition'))
        params['averageWindowSeconds'] = average_config.window
        params['queryDelayMs'] = validate_average_sample_delay(params.get('queryDelayMs'))

    if strategy_name == 'alert' and alert_mode_raw == 'VOLATILITY_SINGLE':
        from strategies.alert_modules.price_volatility import validate_price_volatility_unit
        validate_price_volatility_unit(params.get('priceVolatilityUnit'))

    if strategy_name == 'alert' and runtime_strategy_name not in {'pm_alert', 'sm_alert'}:
        params['alertMode'] = alert_mode_raw
        alert_price_type_raw = str(
            params.get('priceType') or params.get('price_type') or ''
        ).strip().upper() or 'LAST'
        params['priceType'] = alert_price_type_raw
        params['price_type'] = params['priceType']
    elif runtime_strategy_name == 'pm_alert':
        params['alertMode'] = alert_mode_raw
        params['alert_mode'] = alert_mode_raw
        params['pmAlertMode'] = alert_mode_raw
        params['pm_alert_mode'] = alert_mode_raw
        pm_price_type_raw = str(
            params.get('pmPriceType')
            or params.get('pm_price_type')
            or params.get('priceType')
            or params.get('price_type')
            or ''
        ).strip().upper() or 'LAST'
        params['pmPriceType'] = pm_price_type_raw
        params['pm_price_type'] = params['pmPriceType']
        params['priceType'] = params['pmPriceType']
        params['price_type'] = params['pmPriceType']
        params['eventIdentifier'] = str(
            params.get('eventIdentifier') or params.get('event_identifier') or params.get('symbol') or ''
        ).strip()
        params['event_identifier'] = params['eventIdentifier']
        outcome_side_raw = str(params.get('outcomeSide') or params.get('outcome_side') or '').strip().upper()
        params['outcomeSide'] = 'NO' if outcome_side_raw == 'NO' else 'YES' if outcome_side_raw == 'YES' else ''
        params['outcome_side'] = params['outcomeSide']
    elif runtime_strategy_name == 'sm_alert':
        params['alertMode'] = alert_mode_raw
        params['alert_mode'] = alert_mode_raw
        params['feedMode'] = "NONE"
        params['feed_mode'] = "NONE"
        params['marketFeedMode'] = "NONE"
        params['market_feed_mode'] = "NONE"
        social_media_platform_raw = str(
            params.get('socialMediaPlatform')
            or params.get('social_media_platform')
            or ''
        ).strip().upper()
        params['socialMediaPlatform'] = social_media_platform_raw
        params['social_media_platform'] = social_media_platform_raw
        telegram_monitor_task_id_raw = str(
            params.get('telegramMonitorTaskId')
            or params.get('telegram_monitor_task_id')
            or ''
        ).strip()
        params['telegramMonitorTaskId'] = telegram_monitor_task_id_raw
        params['telegram_monitor_task_id'] = telegram_monitor_task_id_raw
        telegram_monitor_task_label_raw = str(
            params.get('telegramMonitorTaskLabel')
            or params.get('telegram_monitor_task_label')
            or ''
        ).strip()
        params['telegramMonitorTaskLabel'] = telegram_monitor_task_label_raw
        params['telegram_monitor_task_label'] = telegram_monitor_task_label_raw
        twitter_monitor_task_id_raw = str(
            params.get('twitterMonitorTaskId')
            or params.get('twitter_monitor_task_id')
            or ''
        ).strip()
        params['twitterMonitorTaskId'] = twitter_monitor_task_id_raw
        params['twitter_monitor_task_id'] = twitter_monitor_task_id_raw
        twitter_monitor_task_label_raw = str(
            params.get('twitterMonitorTaskLabel')
            or params.get('twitter_monitor_task_label')
            or ''
        ).strip()
        params['twitterMonitorTaskLabel'] = twitter_monitor_task_label_raw
        params['twitter_monitor_task_label'] = twitter_monitor_task_label_raw
        discord_monitor_task_id_raw = str(
            params.get('discordMonitorTaskId')
            or params.get('discord_monitor_task_id')
            or ''
        ).strip()
        params['discordMonitorTaskId'] = discord_monitor_task_id_raw
        params['discord_monitor_task_id'] = discord_monitor_task_id_raw
        discord_monitor_task_label_raw = str(
            params.get('discordMonitorTaskLabel')
            or params.get('discord_monitor_task_label')
            or ''
        ).strip()
        params['discordMonitorTaskLabel'] = discord_monitor_task_label_raw
        params['discord_monitor_task_label'] = discord_monitor_task_label_raw
    if strategy_name == 'alert' and alert_mode_raw == 'TIMER':
        if params.get('timerInitialTrigger') is None:
            params['timerInitialTrigger'] = params.get('timer_initial_trigger')
        params['timerInitialTrigger'] = safe_parse('timerInitialTrigger', bool, False)
        params['timer_initial_trigger'] = params['timerInitialTrigger']
    params['triggerCondition'] = str(params.get('triggerCondition', '>='))
    insufficient_funds_behavior_raw = str(
        params.get('insufficientFundsBehavior')
        or params.get('insufficient_funds_behavior')
        or 'STOP'
    ).strip().upper()
    params['insufficientFundsBehavior'] = (
        'CONTINUE' if insufficient_funds_behavior_raw == 'CONTINUE' else 'STOP'
    )
    params['insufficient_funds_behavior'] = params['insufficientFundsBehavior']
    trigger_price_ref_raw = str(
        params.get('strangleTriggerPriceRef') or params.get('triggerPriceRef') or ''
    ).strip().upper()
    params['triggerPriceRef'] = (
        trigger_price_ref_raw if trigger_price_ref_raw in ['MARK', 'LAST', 'INDEX'] else ''
    )
    params['strangleTriggerPriceRef'] = params['triggerPriceRef']
    params['chaseInterval'] = safe_parse('chaseInterval', float, 1.0)
    params['chaseStopType'] = str(params.get('chaseStopType', 'NONE'))
    params['chaseStopValue'] = safe_parse('chaseStopValue', float, 0.0)
    oktwitter_native_object_raw = str(params.get('okxNativeChaseObject', '') or '').strip().upper()
    params['okxNativeChaseObject'] = (
        oktwitter_native_object_raw if oktwitter_native_object_raw in ['BBO_PRICE', 'BBO_DISTANCE'] else ''
    )
    oktwitter_native_type_raw = str(params.get('okxNativeChaseType', 'DISTANCE') or 'DISTANCE').strip().upper()
    params['okxNativeChaseType'] = 'RATIO' if oktwitter_native_type_raw == 'RATIO' else 'DISTANCE'
    params['okxNativeChaseValue'] = safe_parse('okxNativeChaseValue', float, 0.0)
    params['delayHours'] = safe_parse('delayHours', float, 0.0)
    params['activationPrice'] = safe_parse('activationPrice', float, 0.0)
    params['callbackRate'] = safe_parse('callbackRate', float, 1.0)
    callback_mode_raw = str(params.get('callbackMode', 'PCT') or 'PCT').strip().upper()
    params['callbackMode'] = 'DIST' if callback_mode_raw == 'DIST' else 'PCT'
    params['callbackDistance'] = safe_parse('callbackDistance', float, 0.0)
    if params['callbackDistance'] < 0:
        params['callbackDistance'] = 0.0
    execution_venue_raw = str(
        params.get('executionVenue', params.get('execution_venue', 'LOCAL')) or 'LOCAL'
    ).strip().upper()
    params['executionVenue'] = 'EXCHANGE' if execution_venue_raw == 'EXCHANGE' else 'LOCAL'
    params['limitPrice'] = safe_parse('limitPrice', float, 0.0)
    params['orderPrice'] = safe_parse('orderPrice', float, 0.0)
    order_type_raw = str(params.get('orderType', 'LIMIT') or 'LIMIT').strip().upper()
    params['orderType'] = 'MARKET' if order_type_raw == 'MARKET' else 'LIMIT'
    params['postOnly'] = safe_parse('postOnly', bool, False)
    tif_raw = str(params.get('timeInForce', 'GTC') or 'GTC').strip().upper()
    if tif_raw in ['POST_ONLY', 'POSTONLY', 'GTX']:
        tif_raw = 'PO'
    if tif_raw not in ['GTC', 'IOC', 'FOK', 'PO', 'ALO']:
        tif_raw = 'GTC'
    params['timeInForce'] = tif_raw
    limit_execution_mode_raw = str(
        params.get('limitExecutionMode', params.get('limit_execution_mode', 'LIMIT')) or 'LIMIT'
    ).strip().upper()
    params['limitExecutionMode'] = 'MARKET' if limit_execution_mode_raw == 'MARKET' else 'LIMIT'
    params['limit_execution_mode'] = params['limitExecutionMode']
    market_slippage_type_raw = str(
        params.get('marketSlippageType', params.get('market_slippage_type', 'NONE')) or 'NONE'
    ).strip().upper()
    if market_slippage_type_raw not in ['DISTANCE', 'RATIO']:
        market_slippage_type_raw = 'NONE'
    params['marketSlippageValue'] = safe_parse('marketSlippageValue', float, 0.0)
    if params['marketSlippageValue'] <= 0:
        market_slippage_type_raw = 'NONE'
        params['marketSlippageValue'] = 0.0
    params['marketSlippageType'] = market_slippage_type_raw
    params['market_slippage_type'] = params['marketSlippageType']
    params['market_slippage_value'] = params['marketSlippageValue']
    params['forwardTakeProfitPrice'] = safe_parse('forwardTakeProfitPrice', float, 0.0)
    forward_be_method_raw = str(params.get('forwardBeMethod', 'NONE') or 'NONE').strip().upper()
    reverse_be_method_raw = str(params.get('reverseBeMethod', 'NONE') or 'NONE').strip().upper()
    reverse_stop_method_raw = str(params.get('reverseStopMethod', 'NONE') or 'NONE').strip().upper()
    valid_flip_methods = {'NONE', 'MARKET_MONITOR', 'CHASE_MONITOR', 'MARKET_EXCHANGE', 'MARKET_NORMAL', 'CHASE_NORMAL'}
    params['forwardBeMethod'] = forward_be_method_raw if forward_be_method_raw in valid_flip_methods else 'NONE'
    params['stopLossPrice'] = safe_parse('stopLossPrice', float, 0.0)
    params['reverseRatio'] = safe_parse('reverseRatio', float, 100.0)
    params['forwardBeRoi'] = safe_parse('forwardBeRoi', float, 0.0)
    params['reverseBeMethod'] = reverse_be_method_raw if reverse_be_method_raw in valid_flip_methods else 'NONE'
    params['reverseBeRoi'] = safe_parse('reverseBeRoi', float, 0.0)
    params['reverseTakeProfitPrice'] = safe_parse('reverseTakeProfitPrice', float, 0.0)
    params['reverseStopMethod'] = reverse_stop_method_raw if reverse_stop_method_raw in valid_flip_methods else 'NONE'
    params['reverseStopPrice'] = safe_parse('reverseStopPrice', float, 0.0)
    if strategy_name != 'alert' or alert_mode_raw != 'PROCESS_STATE':
        params['triggerFreq'] = safe_parse('triggerFreq', float, 15.0)
    params['queryDelayMs'] = safe_parse('queryDelayMs', int, 1000)
    params['fetchDelaySeconds'] = safe_parse('fetchDelaySeconds', float, 0.0)
    params['calcDelayMs'] = safe_parse('calcDelayMs', int, 200)
    params['query_delay_ms'] = params['queryDelayMs']
    params['fetch_delay_seconds'] = params['fetchDelaySeconds']
    params['calc_delay_ms'] = params['calcDelayMs']
    params['isOnce'] = safe_parse('isOnce', bool, False)
    if strategy_name == 'alert' and alert_mode_raw == 'COMPOSITE_LOGIC':
        params['isOnce'] = True
        params['triggerCondition'] = '>='
        params['triggerPrice'] = 1.0
    params['enableAudio'] = safe_parse('enableAudio', bool, True)
    params['enableNotify'] = safe_parse('enableNotify', bool, True)
    params['entryPrice'] = safe_parse('entryPrice', float, 0.0)
    params['triggerRoi'] = safe_parse('triggerRoi', float, 0.0)
    params['premiumRate'] = safe_parse('premiumRate', float, 0.05)
    params['maxTriggerCount'] = safe_parse('maxTriggerCount', int, 1)
    params['initialPause'] = safe_parse('initialPause', bool, False)
    params['strangleDistance'] = safe_parse('strangleDistance', float, 1.5)
    params['strangleLongAmount'] = safe_parse('strangleLongAmount', float, params['amount'])
    params['strangleShortAmount'] = safe_parse('strangleShortAmount', float, params['amount'])
    params['strangleOCO'] = safe_parse('strangleOCO', bool, True)
    strangle_execution_type_raw = str(params.get('strangleExecutionType', 'EXCHANGE') or 'EXCHANGE').strip().upper()
    params['strangleExecutionType'] = (
        strangle_execution_type_raw if strangle_execution_type_raw in {'EXCHANGE', 'LOCAL', 'LOCAL_MARKET'} else 'EXCHANGE'
    )
    params['rsiMode'] = str(params.get('rsiMode', 'NONE'))

    if (
        strategy_name == 'alert'
        and alert_mode_raw in ['COMPOSITE_ARITHMETIC', 'COMPOSITE_LOGIC']
        and task_id in ACTIVE_TASKS
    ):
        composite_child_sync_count = module_alert_composite_parent_child_control.alert_composite_sync_direct_child_statuses_from_parent(
            task_id,
            ACTIVE_TASKS[task_id].get('status'),
            alert_composite_force_all_non_terminal_children=True,
        )
        if composite_child_sync_count > 0:
            _print_strategy_scoped(
                task_id,
                strategy_name,
                fi18n('ui.backend.text.module_strategy_run_strategy_wrapper_003', {'p0': str(composite_child_sync_count)}),
            )
    params['rsiTimeframe'] = str(params.get('rsiTimeframe', '1m'))
    params['rsiThreshold'] = safe_parse('rsiThreshold', float, 30.0)
    params['volumeTimeframe'] = str(params.get('volumeTimeframe') or params.get('volume_timeframe') or '15m')
    params['volume_timeframe'] = params['volumeTimeframe']
    params['volumeThreshold'] = safe_parse('volumeThreshold', float, 0.0)
    params['volume_threshold'] = params['volumeThreshold']
    params['volumeUnit'] = str(params.get('volumeUnit') or params.get('volume_unit') or 'BASE').strip().upper()
    params['volume_unit'] = params['volumeUnit']
    if strategy_name == 'trail' and params.get('executionVenue') == 'EXCHANGE':
        trail_trigger_price_ref_raw = str(params.get('triggerPriceRef') or 'LAST').strip().upper()
        params['triggerPriceRef'] = (
            trail_trigger_price_ref_raw if trail_trigger_price_ref_raw in ['MARK', 'LAST'] else 'LAST'
        )
        params['executionMethod'] = 'MARKET'
        params['executionMode'] = 'MARKET'
        params['rsiMode'] = 'NONE'
        params['rsiThreshold'] = 0.0
    if strategy_name == 'chase':
        params.pop('timeout', None)
        params.pop('timeoutBehavior', None)
        params.pop('timeout_behavior', None)
    params['timerInterval'] = safe_parse('timerInterval', float, 0.0)
    if strategy_name == 'alert' and alert_mode_raw == 'SCHEDULED_TIME':
        scheduled_time_mode_raw = str(
            params.get('scheduledTimeMode') or params.get('scheduled_time_mode') or 'ONCE'
        ).strip().upper()
        params['scheduledTimeMode'] = (
            scheduled_time_mode_raw
            if scheduled_time_mode_raw in {
                'ONCE',
                'DAILY_TIME',
                'HOURLY_MINUTE',
                'MONTHLY_DAY_TIME',
                'YEARLY_DATE_TIME',
            }
            else 'ONCE'
        )
        params['scheduled_time_mode'] = params['scheduledTimeMode']
        params['scheduledMonth'] = str(
            params.get('scheduledMonth') or params.get('scheduled_month') or ''
        ).strip()
        params['scheduled_month'] = params['scheduledMonth']
        params['scheduledDay'] = str(
            params.get('scheduledDay') or params.get('scheduled_day') or ''
        ).strip()
        params['scheduled_day'] = params['scheduledDay']
        params['scheduledHour'] = str(
            params.get('scheduledHour') or params.get('scheduled_hour') or ''
        ).strip()
        params['scheduled_hour'] = params['scheduledHour']
        params['scheduledMinute'] = str(
            params.get('scheduledMinute') or params.get('scheduled_minute') or ''
        ).strip()
        params['scheduled_minute'] = params['scheduledMinute']
        params['scheduledTimeZone'] = str(
            params.get('scheduledTimeZone') or params.get('scheduled_time_zone') or ''
        ).strip()
        params['scheduled_time_zone'] = params['scheduledTimeZone']
    
    # Wick parameters
    if strategy_name == 'wick':
        _print_strategy_scoped(
            task_id,
            strategy_name,
            "DEBUG [run_strategy_wrapper] RAW PARAMS: "
            f"offset={params.get('offsetMode')} pct={params.get('offsetPct')} dist={params.get('offsetDistance')} "
            f"price_req={params.get('priceReqCondition')} {params.get('priceReqValue')} "
            f"basis={params.get('priceReqBasis') or params.get('price_req_basis')} "
            f"s1_en={params.get('s1_enable')} s2_en={params.get('s2_enable')}"
        )
    
    params['offsetPct'] = safe_parse('offsetPct', float, 1.0)
    offset_mode_raw = str(params.get('offsetMode', 'PCT') or 'PCT').strip().upper()
    params['offsetMode'] = 'DIST' if offset_mode_raw == 'DIST' else 'PCT'
    params['offsetDistance'] = safe_parse('offsetDistance', float, 0.0)
    params['frequency'] = safe_parse('frequency', float, 3.0)
    price_req_basis = str(
        params.get('priceReqBasis', params.get('price_req_basis', 'ORDER_PRICE')) or 'ORDER_PRICE'
    ).strip().upper()
    params['priceReqBasis'] = price_req_basis if price_req_basis in ['ORDER_PRICE', 'CHECK_PRICE'] else 'ORDER_PRICE'
    price_req_condition = str(params.get('priceReqCondition', '>=') or '>=').strip()
    params['priceReqCondition'] = price_req_condition if price_req_condition in ['>=', '<='] else '>='
    params['priceReqValue'] = safe_parse('priceReqValue', float, None)
    
    # Wick Steps (S1/S2)
    for prefix in ['s1', 's2']:
        params[f'{prefix}_enable'] = safe_parse(f'{prefix}_enable', bool, False)
        # print(f"DEBUG [run_strategy_wrapper] PARSED {prefix}_enable: {params[f'{prefix}_enable']}")
        
        params[f'{prefix}_rsi_tf'] = str(params.get(f'{prefix}_rsi_tf', '15m'))
        params[f'{prefix}_rsi_val'] = safe_parse(f'{prefix}_rsi_val', float, 0.0)
        params[f'{prefix}_amount'] = safe_parse(f'{prefix}_amount', float, 0.0)
        
        params[f'{prefix}_rb_enable'] = safe_parse(f'{prefix}_rb_enable', bool, False)
        params[f'{prefix}_rb_ratio'] = safe_parse(f'{prefix}_rb_ratio', float, 0.0)
        params[f'{prefix}_rb_amount'] = safe_parse(f'{prefix}_rb_amount', float, 0.0)
    
    raw_action = params.get('flipAction')
    raw_snake = params.get('flip_action')
    if (not raw_action or raw_action == 'OPEN') and raw_snake: params['flipAction'] = raw_snake
    elif not params.get('flipAction'): params['flipAction'] = 'OPEN'
    
    params['minPrice'] = safe_parse('minPrice', float, 0.0)
    params['maxPrice'] = safe_parse('maxPrice', float, 0.0)
    params['totalAmount'] = safe_parse('totalAmount', float, 0.0)
    params['segmentParamMode'] = normalize_scaled_segment_param_mode(
        params.get('segmentParamMode', 'GENERIC_TRIGGER')
    )

    # Require nonnegative prices, amounts, quantities, intervals and ratios.
    non_negative_float_keys = [
        'amount',
        'duration',
        'triggerPrice',
        'chaseInterval',
        'chaseStopValue',
        'okxNativeChaseValue',
        'delayHours',
        'activationPrice',
        'callbackRate',
        'callbackDistance',
        'limitPrice',
        'orderPrice',
        'forwardTakeProfitPrice',
        'stopLossPrice',
        'reverseRatio',
        'forwardBeRoi',
        'reverseBeRoi',
        'reverseTakeProfitPrice',
        'reverseStopPrice',
        'triggerFreq',
        'entryPrice',
        'triggerRoi',
        'premiumRate',
        'strangleDistance',
        'strangleLongAmount',
        'strangleShortAmount',
        'rsiThreshold',
        'volumeThreshold',
        'timerInterval',
        'offsetPct',
        'offsetDistance',
        'frequency',
        'minPrice',
        'maxPrice',
        'totalAmount',
    ]
    allow_negative_alert_trigger = strategy_name == 'alert' and alert_mode_raw in ['FUNDING']
    for key in non_negative_float_keys:
        if key == 'triggerPrice' and allow_negative_alert_trigger:
            continue
        clamp_non_negative_param(key)

    # Keep optional blanks unconstrained; clamp negative values to zero.
    clamp_non_negative_param('priceReqValue', keep_none=True)

    # Nonnegative integer parameters
    for key in ['orderCount', 'maxTriggerCount', 'queryDelayMs', 'calcDelayMs']:
        clamp_non_negative_param(key, to_int=True)

    clamp_non_negative_param('fetchDelaySeconds')

    if strategy_name == 'alert':
        if alert_mode_raw in ['SINGLE', 'AVERAGE', 'VOLATILITY_SINGLE', 'VOLATILITY_FORMULA']:
            if int(params.get('queryDelayMs', 0) or 0) <= 0:
                params['queryDelayMs'] = 1000
        elif alert_mode_raw == 'FUNDING':
            if float(params.get('fetchDelaySeconds', 0.0) or 0.0) <= 0:
                params['fetchDelaySeconds'] = 60.0
        elif alert_mode_raw == 'RSI':
            if float(params.get('fetchDelaySeconds', 0.0) or 0.0) <= 0:
                params['fetchDelaySeconds'] = 3.0
        elif alert_mode_raw in ['VOLUME', 'VOLUME_VOLATILITY_SINGLE']:
            if float(params.get('fetchDelaySeconds', 0.0) or 0.0) <= 0:
                params['fetchDelaySeconds'] = 3.0
        elif alert_mode_raw in ['COMPOSITE_ARITHMETIC', 'COMPOSITE_LOGIC']:
            if int(params.get('calcDelayMs', 0) or 0) <= 0:
                params['calcDelayMs'] = 200
        elif alert_mode_raw == 'SOCIAL_MEDIA':
            if int(params.get('queryDelayMs', 0) or 0) <= 0:
                params['queryDelayMs'] = 1000
    elif runtime_strategy_name == 'pm_alert':
        if int(params.get('queryDelayMs', 0) or 0) <= 0:
            params['queryDelayMs'] = 1000
    params['query_delay_ms'] = params['queryDelayMs']
    params['fetch_delay_seconds'] = params['fetchDelaySeconds']
    params['calc_delay_ms'] = params['calcDelayMs']

    # WICK step parameters
    for prefix in ['s1', 's2']:
        for suffix in ['rsi_val', 'amount', 'rb_ratio', 'rb_amount']:
            clamp_non_negative_param(f'{prefix}_{suffix}')

    if strategy_name == 'chase' and params.get('executionMode') == 'MARKET':
        params.pop('executionVenue', None)
        params.pop('execution_venue', None)
        params.pop('chaseInterval', None)
        params.pop('chase_interval', None)
        params.pop('okxNativeChaseObject', None)
        params.pop('oktwitter_native_chase_object', None)
        params.pop('okxNativeChaseType', None)
        params.pop('oktwitter_native_chase_type', None)
        params.pop('okxNativeChaseValue', None)
        params.pop('oktwitter_native_chase_value', None)

    # Apply these prechecks only outside Plan, Signal and Alert strategies.
    if not strategy_name.startswith('plan_') and runtime_strategy_name not in {'signal', 'pm_signal', 'alert', 'pm_alert', 'sm_alert'}:
        new_status = None
        trigger_price = params['triggerPrice']
        delay_hours = params['delayHours']
        
        # Lock CPM/GC children in WAITING using the parent dispatch marker.
        if params.get('_cpm_waiting') is True:
            new_status = 'WAITING'
        elif params.get('_gc_waiting') is True:
            new_status = 'WAITING'
        elif runtime_strategy_name == 'break_even' or runtime_strategy_name == 'pm_break_even':
            new_status = 'WAITING'
        elif runtime_strategy_name == 'strangle':
            if trigger_price > 0: new_status = 'WAITING'
            else: new_status = 'RUNNING'
        elif (runtime_strategy_name in ['twap', 'pm_twap'] and trigger_price > 0):
            new_status = 'WAITING'
        elif (runtime_strategy_name in ['twbp', 'pm_twbp'] and trigger_price > 0):
            new_status = 'WAITING'
        elif (runtime_strategy_name in ['chase', 'pm_chase', 'flip', 'ladder', 'limit_in_exchange', 'pm_limit', 'cond', 'pm_cond', 'pm_signal', 'pm_wick'] and trigger_price > 0):
            new_status = 'WAITING'
        elif (runtime_strategy_name in ['twap', 'pm_twap'] and delay_hours > 0):
            new_status = 'WAITING'
        elif (runtime_strategy_name in ['twbp', 'pm_twbp'] and delay_hours > 0):
            new_status = 'WAITING'
        elif (runtime_strategy_name in ['trail', 'pm_trail', 'btd', 'pm_btd']):
            new_status = 'WAITING'

        # Determine Wick state.
        elif runtime_strategy_name == 'wick':
            if trigger_price > 0: new_status = 'WAITING'
            else: new_status = 'RUNNING'
        
        if new_status: ACTIVE_TASKS[task_id]['status'] = new_status


    current_status = ACTIVE_TASKS[task_id]['status']
    if current_status not in ['WAITING', 'PENDING', 'PAUSED']:
        ACTIVE_TASKS[task_id]['start_time'] = datetime.now(timezone.utc).isoformat()
    
    cancel_event = CANCELLATION_EVENTS[task_id]
    outcome = {
        "loop": asyncio.get_running_loop(),
        "cancel_event": cancel_event,
        "error": None,
        "task": task,
        "parent": _active_order_outcomes.get(parent_id or task.get("parent_id")),
    }
    _active_order_outcomes[task_id] = outcome
    market_rules_token = begin_task_market_rules(task_id, runtime_strategy_name)
    try:
        if strategy_name.startswith('plan_'):
            module_path = f"plans.{strategy_name}"
        elif strategy_name in ['tp', 'sl']: 
            module_path = f"triggers.{strategy_name}"
        else:
            module_path = f"strategies.{runtime_strategy_name}"

        if reject_expired_alert_start(ACTIVE_TASKS[task_id], strategy_name, params):
            return

        strategy_module = importlib.import_module(module_path)
        strategy_function = getattr(strategy_module, "run")

        await prepare_task_market_rules(
            strategy_module, task_id, ACTIVE_TASKS[task_id], params, cancel_event,
        )

        # CPM children wait for the parent trigger.
        # The CPM parent unlocks tasks marked _cpm_waiting=True.
        if params.get('_cpm_waiting') is True:
            ACTIVE_TASKS[task_id]['status'] = 'WAITING'
            ACTIVE_TASKS[task_id]['progress'] = fi18n("ui.backend.text.waiting_cpm_trigger")
            
            # Wait for the CPM loop to set RUNNING.
            while not cancel_event.is_set():
                current_status = ACTIVE_TASKS[task_id].get('status')
                if current_status == 'RUNNING':
                    # Continue execution after CPM triggers.
                    break
                elif current_status not in ['WAITING', 'PENDING']:
                    # Exit on unexpected states such as CANCELLED.
                    return
                await asyncio.sleep(0.5)
            
            if cancel_event.is_set():
                _mark_pre_run_cancelled_task(
                    task_id,
                    runtime_strategy_name,
                    fi18n("ui.backend.text.plan_cancelled_cpm_gated_child_not_started"),
                )
                return

        # Keep GC children in WAITING while the parent is waiting for prerequisites.
        if params.get('_gc_waiting') is True:
            ACTIVE_TASKS[task_id]['status'] = 'WAITING'
            gc_wait_reason = str(params.get('_gc_wait_reason') or '').upper()
            if gc_wait_reason == 'PLAN_PREREQ':
                ACTIVE_TASKS[task_id]['progress'] = fi18n("ui.backend.text.waiting_gc_prereq_trigger")
            else:
                ACTIVE_TASKS[task_id]['progress'] = fi18n("ui.backend.text.waiting_gc_unlock")

            while not cancel_event.is_set():
                current_status = ACTIVE_TASKS[task_id].get('status')
                if current_status == 'RUNNING':
                    break
                if current_status not in ['WAITING', 'PENDING']:
                    return
                await asyncio.sleep(0.5)

            if cancel_event.is_set():
                _mark_pre_run_cancelled_task(
                    task_id,
                    runtime_strategy_name,
                    fi18n("ui.backend.text.plan_cancelled_gc_gated_child_not_started"),
                )
                return

        # Create real Handoff children first; the parent unlocks them when conditions are met.
        if params.get('_handoff_waiting') is True:
            ACTIVE_TASKS[task_id]['status'] = 'WAITING'
            wait_reason = str(params.get('_handoff_wait_reason') or '').upper()
            if wait_reason == 'PLAN_UNLOCK':
                ACTIVE_TASKS[task_id]['progress'] = fi18n("ui.backend.text.waiting_handoff_prereq")
            elif wait_reason == 'HEAD_COMPLETE':
                ACTIVE_TASKS[task_id]['progress'] = fi18n("ui.backend.text.waiting_handoff_head_complete")
            else:
                ACTIVE_TASKS[task_id]['progress'] = fi18n("ui.backend.text.waiting_handoff_unlock")

            while not cancel_event.is_set():
                current_status = ACTIVE_TASKS[task_id].get('status')
                if current_status == 'RUNNING':
                    break
                if current_status not in ['WAITING', 'PENDING']:
                    return
                await asyncio.sleep(0.5)

            if cancel_event.is_set():
                _mark_pre_run_cancelled_task(
                    task_id,
                    runtime_strategy_name,
                    fi18n("ui.backend.text.plan_cancelled_handoff_gated_child_not_started"),
                )
                return

        # Use the latest params after unlocking, including Handoff pre-start parameter updates.
        live_task = ACTIVE_TASKS.get(task_id, {})
        live_params = live_task.get('params') if isinstance(live_task, dict) else None
        run_params = (live_params if isinstance(live_params, dict) else params).copy()
        await prepare_task_market_rules(
            strategy_module, task_id, ACTIVE_TASKS[task_id], run_params, cancel_event,
        )
        if run_params.get('instant') is True:
            run_params['_instant_source'] = runtime_strategy_name
            strategy_function = importlib.import_module('strategies.instant').run
        if strategy_name.startswith('plan_') and 'launcher' in params and 'launcher' not in run_params:
            run_params['launcher'] = params['launcher']
        ensure_params_feed_mode(run_params, fallback=get_default_feed_mode())
        if 'task_id' in run_params:
            del run_params['task_id']
        runtime_log_tag = exchange_utils.build_task_runtime_log_tag(runtime_strategy_name, task_id)
        runtime_log_token = exchange_utils.set_runtime_log_tag(runtime_log_tag)
        auth_token = auth_failure_handler.set(
            build_auth_failure_handler(task_id, ACTIVE_TASKS, CANCELLATION_EVENTS)
        )
        outcome_token = order_outcome_scope.set(outcome)
        try:
            with builtin_activation_runtime(task_id):
                await strategy_function(
                    task_id=task_id,
                    tasks_db=ACTIVE_TASKS,
                    cancel_event=cancel_event,
                    global_cancel_map=CANCELLATION_EVENTS,
                    adapter_cache=CACHED_ADAPTERS,
                    position_cache=POSITION_CACHE,
                    **run_params
                )
        finally:
            order_outcome_scope.reset(outcome_token)
            auth_failure_handler.reset(auth_token)
            exchange_utils.reset_runtime_log_tag(runtime_log_token)

        if strategy_name.startswith('plan_'):
            await wait_for_plan_children(task_id, ACTIVE_TASKS, CANCELLATION_EVENTS)
            ACTIVE_TASKS[task_id].pop('_plan_terminalizing', None)
        
        # Finalize state after strategy execution.
        if not cancel_event.is_set() and not SYSTEM_SHUTDOWN_FLAG:
            current_status = ACTIVE_TASKS[task_id].get('status')
            if current_status in ['RUNNING', 'SETTLING', 'PENDING', 'WAITING', 'EX_WAITING']:
                ACTIVE_TASKS[task_id]['status'] = 'COMPLETED'

        elif cancel_event.is_set():
            current_task = ACTIVE_TASKS.get(task_id)
            if not isinstance(current_task, dict):
                return
            current_status = current_task.get('status')
            if current_status not in ['COMPLETED', 'FAILED', 'PARTIAL', 'CANCELLED']:
                # Determine PARTIAL state from execution results.
                stats = current_task.get('realtime_stats', {})
                is_partial = False
                trigger_msg = ""
                
                # 1. Signal Logic
                trig_cnt = stats.get('trigger_count', 0)
                if runtime_strategy_name in {'signal', 'pm_signal'} and trig_cnt > 0: 
                    is_partial = True
                    trigger_msg = trig_cnt

                # 2. TWAP Logic
                if runtime_strategy_name in {'twap', 'pm_twap'} and stats.get('filled_qty', 0) > 0: is_partial = True
                if runtime_strategy_name in {'twbp', 'pm_twbp'} and stats.get('filled_qty', 0) > 0: is_partial = True
                
                # A single filled Strangle leg counts as PARTIAL.
                if strategy_name == 'strangle':
                    if stats.get('filled_qty', 0) > 0 or stats.get('first_filled_side'): is_partial = True

                # 4. Flip Logic (Phase > 1 or have entry)
                if strategy_name == 'flip':
                    if stats.get('phase', 1) > 1 or stats.get('p1_qty', 0) > 0: is_partial = True

                # 5. Wick Logic (Any fill)
                if strategy_name == 'wick':
                    if stats.get('filled_qty', 0) > 0: is_partial = True
                if runtime_strategy_name in ['limit_in_exchange', 'cond', 'pm_limit', 'pm_cond', 'pm_break_even', 'pm_chase', 'pm_trail', 'btd', 'pm_btd', 'pm_wick']:
                    if stats.get('filled_qty', 0) > 0: is_partial = True

                if is_partial:
                     current_task['status'] = 'PARTIAL'
                     if not current_task.get('error'):
                        current_task['error'] = (
                            fi18n("ui.backend.text.manual_stop_triggered_count", {"p0": trigger_msg})
                            if trigger_msg
                            else fi18n("ui.backend.text.manual_stop_partial_filled")
                        )
                else:
                    current_task['status'] = 'CANCELLED'
                    if not current_task.get('error'):
                        current_task['error'] = fi18n("ui.backend.text.manual_stop")

    except BaseException as e: 
        if strategy_name.startswith('plan_') and task_id in ACTIVE_TASKS:
            await wait_for_plan_children(task_id, ACTIVE_TASKS, CANCELLATION_EVENTS)
            ACTIVE_TASKS[task_id].pop('_plan_terminalizing', None)
        if isinstance(e, ExchangeAuthFailure) or preserve_auth_failure(ACTIVE_TASKS.get(task_id, {})):
            preserve_auth_failure(ACTIVE_TASKS.get(task_id, {}))
        elif isinstance(e, ContractOrderRulesError):
            current_task = ACTIVE_TASKS.get(task_id)
            if current_task is not None:
                current_task.update(status="FAILED", error=str(e))
        elif isinstance(e, asyncio.CancelledError):
            _print_strategy_scoped(task_id, strategy_name, fi18n('ui.backend.text.module_strategy_run_strategy_wrapper_004'))
            current_task = ACTIVE_TASKS.get(task_id)
            if current_task is not None and current_task["status"] not in {"COMPLETED", "FAILED", "PARTIAL", "CANCELLED"}:
                current_task["status"] = "CANCELLED"
                current_task["error"] = None
        else:
            error_message = fi18n("ui.backend.text.strategy_execution_crashed", {"p0": str(e)})
            _print_strategy_scoped(task_id, strategy_name, fi18n('ui.backend.text.module_strategy_run_strategy_wrapper_005', {'p0': str(e)}))
            traceback.print_exc()
            
            # Determine PARTIAL state after exceptions.
            # Mark PARTIAL when execution fails after funds have entered the market.
            current_task = ACTIVE_TASKS.get(task_id)
            if not isinstance(current_task, dict):
                return
            stats = current_task.get('realtime_stats', {})
            is_partial_crash = False

            if runtime_strategy_name in {'twap', 'pm_twap'} and stats.get('filled_qty', 0) > 0: is_partial_crash = True
            elif runtime_strategy_name in {'twbp', 'pm_twbp'} and stats.get('filled_qty', 0) > 0: is_partial_crash = True
            elif strategy_name == 'strangle' and (stats.get('filled_qty', 0) > 0 or stats.get('first_filled_side')): is_partial_crash = True
            elif strategy_name == 'flip' and (stats.get('phase', 1) > 1 or stats.get('p1_qty', 0) > 0): is_partial_crash = True
            elif strategy_name == 'wick' and stats.get('filled_qty', 0) > 0: is_partial_crash = True
            elif runtime_strategy_name in ['limit_in_exchange', 'cond', 'pm_limit', 'pm_cond', 'pm_break_even', 'pm_chase', 'pm_trail', 'btd', 'pm_btd', 'pm_wick'] and stats.get('filled_qty', 0) > 0: is_partial_crash = True
            
            if is_partial_crash:
                current_task['status'] = 'PARTIAL'
                current_task['error'] = fi18n("ui.backend.text.strategy_exception_stopped", {"p0": str(e)})
            else:
                current_task['status'] = 'FAILED'
                current_task['error'] = error_message
    finally:
        end_task_market_rules(market_rules_token)
        try:
            current_task = ACTIVE_TASKS.get(task_id)
            if isinstance(current_task, dict):
                if current_task.get('params', {}).get('instant') is True:
                    from strategies.instant import finalize
                    finalize(current_task)
                auth_failed = preserve_auth_failure(current_task)
                settle_alert_task(current_task, cancelled=cancel_event.is_set())
                current_task['end_time'] = datetime.now(timezone.utc).isoformat()
                if outcome["error"] is not None:
                    outcome["error"].fail_task(current_task)
                finalize_partial_auto_order(ACTIVE_TASKS, current_task)
                module_history_records.stamp_terminal_retention_metadata(task_id, ACTIVE_TASKS)
                if strategy_name.startswith('plan_'):
                    export_plan_trays_to_plan_state(ACTIVE_TASKS, task_id, finalize=True)
                    finalize_terminal_close_transcription_flags(ACTIVE_TASKS, task_id)
                update_tray_task_status(ACTIVE_TASKS, task_id, current_task.get('status'))
                parent_id = current_task.get('parent_id')
                if parent_id:
                    export_plan_trays_to_plan_state(ACTIVE_TASKS, parent_id)
        finally:
            _active_order_outcomes.pop(task_id, None)
        if isinstance(current_task, dict):
            if not auth_failed and current_task.get('params', {}).get('instant') is not True:
                await _refresh_task_end_position_if_needed(
                    task_id,
                    strategy_name,
                    runtime_strategy_name,
                    params,
                )
            current_task = ACTIVE_TASKS.get(task_id)
        archive_failed = False
        try:
            if isinstance(current_task, dict):
                records = {task_id: module_history_records.capture_task_record(current_task)}
                await asyncio.to_thread(module_history_processes.record_terminal_process, task_id, records)
        except Exception as exc:
            archive_failed = True
            exchange_utils.dlog("HISTORY", log_message("main_modules_module_strategy.archive_terminal_process_failed", task_id, exc))
        finally:
            CANCELLATION_EVENTS.pop(task_id, None)
        delete_result = {} if archive_failed else module_runtime.delete_immediate_terminal_record_groups(task_id)
        if RUNNERS.get(task_id) is asyncio.current_task():
            RUNNERS.pop(task_id, None)
        if int(delete_result.get('removed_count', 0) or 0) <= 0:
            await module_runtime.persist_history_snapshot_async(force=True)


async def execute_strategy(background_tasks: BackgroundTasks, strategy_params: Dict[str, Any]):
    if SYSTEM_SHUTDOWN_FLAG: 
        raise HTTPException(status_code=503, detail="System is restarting, please wait...")
        
    strategy_name = strategy_params.get("strategy_name")
    runtime_strategy_name = _resolve_strategy_runtime_module_name(strategy_name, strategy_params)
    if str(strategy_name or "").startswith("plan_"):
        raise HTTPException(status_code=400, detail="plan root creation moved to /plans/draft")
    _normalize_alert_market_type(strategy_params, strategy_name=strategy_name, context_label=fi18n('ui.backend.text.module_strategy_execute_strategy_001'))
    _normalize_alert_price_type(strategy_params, strategy_name=strategy_name)
    _validate_exchange_symbol_identity(strategy_params, context_label=fi18n('ui.backend.text.module_strategy_execute_strategy_001'))
    ensure_params_feed_mode(strategy_params, fallback=get_default_feed_mode())

    expected_suffix = resolve_runtime_record_suffix(strategy_name)
    requested_task_id = (
        strategy_params.pop("requested_task_id", None)
        or strategy_params.pop("requestedTaskId", None)
    )
    from strategies.alert_modules.webhook_reservations import prepare_submission, finish_submission
    prepare_submission(strategy_name, strategy_params, requested_task_id)
    try:
        task_id = consume_requested_record_id(
            requested_task_id,
            suffix=expected_suffix,
            occupied_ids=ACTIVE_TASKS.keys(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    
    init_status = "PENDING"
    try:
        init_trigger_price = float(strategy_params.get('triggerPrice', 0) or 0)
    except Exception:
        init_trigger_price = 0.0
    try:
        init_delay_hours = float(strategy_params.get('delayHours', 0) or 0)
    except Exception:
        init_delay_hours = 0.0
    if strategy_name == 'plan_both_handoff':
        prereq = strategy_params.get('prereq_id')
        if prereq and str(prereq).strip() not in ["NONE", "", "null", "undefined"]:
            init_status = "WAITING"
            _print_strategy_scoped(task_id, strategy_name, fi18n('ui.backend.text.module_strategy_execute_strategy_002'))
        else:
            handoff_type = str(
                strategy_params.get('handoffType') or strategy_params.get('handoff_type') or ''
            ).strip().upper()
            try:
                has_plan_trigger = (
                    float(strategy_params.get('triggerPrice', 0) or strategy_params.get('trigger_price', 0) or 0) > 0
                )
            except Exception:
                has_plan_trigger = False
            if handoff_type == 'BRACKET' and has_plan_trigger:
                init_status = "WAITING"
    if strategy_name == 'plan_both_gc':
        prereq = strategy_params.get('prereq_id')
        if prereq and str(prereq).strip() not in ["NONE", "", "null", "undefined"]:
            init_status = "WAITING"
            _print_strategy_scoped(task_id, strategy_name, fi18n('ui.backend.text.module_strategy_execute_strategy_002'))
    if strategy_name in {'plan_both_grid01', 'plan_both_grid02'}:
        has_price_trigger = False
        has_rsi_trigger = False
        try:
            has_price_trigger = float(strategy_params.get('triggerPrice', 0) or 0) > 0
        except Exception:
            has_price_trigger = False
        try:
            has_rsi_trigger = (
                str(strategy_params.get('rsiMode') or '').strip().upper() not in {"", "NONE"}
                and float(strategy_params.get('rsiThreshold', 0) or 0) > 0
            )
        except Exception:
            has_rsi_trigger = False
        if has_price_trigger or has_rsi_trigger:
            init_status = "WAITING"
    if runtime_strategy_name in {'pm_limit', 'pm_cond'} and init_trigger_price > 0:
        init_status = "WAITING"
    elif runtime_strategy_name == 'pm_break_even':
        init_status = "WAITING"
    elif runtime_strategy_name == 'pm_chase' and init_trigger_price > 0:
        init_status = "WAITING"
    elif runtime_strategy_name == 'pm_wick' and init_trigger_price > 0:
        init_status = "WAITING"
    elif runtime_strategy_name in {'pm_trail', 'btd', 'pm_btd'}:
        init_status = "WAITING"
    elif runtime_strategy_name in {'pm_twap', 'pm_twbp'} and (init_trigger_price > 0 or init_delay_hours > 0):
        init_status = "WAITING"
    elif runtime_strategy_name == 'pm_signal':
        init_status = "PAUSED" if strategy_params.get('initialPause', False) else "RUNNING"

    if runtime_strategy_name in {"alert", "pm_alert", "sm_alert"}:
        from strategies.alert_modules.trigger_count import alert_trigger_limit
        try:
            strategy_params["alertTriggerLimit"] = alert_trigger_limit(strategy_params)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    if strategy_name == "alert" and strategy_params.get("alertMode") == "PROCESS_STATE":
        from strategies.alert_modules.process_state import validate_process_state, ProcessStateValidationError
        try:
            validate_process_state(strategy_params, ACTIVE_TASKS, task_id)
        except ProcessStateValidationError as exc:
            _print_strategy_scoped(task_id, strategy_name, fi18n('ui.backend.text.module_strategy_execute_strategy_003', {'p0': str(exc.reason)}))
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    from strategies.alert_modules.position_quantity_data import is_position_quantity_alert, validate_position_quantity
    if is_position_quantity_alert(strategy_name, strategy_params):
        try:
            validate_position_quantity(strategy_params)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    finish_submission(strategy_name, strategy_params)
    ACTIVE_TASKS[task_id] = {
        "task_id": task_id, "strategy_name": strategy_name, "status": init_status,
        "params": strategy_params, "progress": fi18n("ui.backend.text.initializing"), "error": None, 
        "creation_time": datetime.now(timezone.utc).isoformat(), 
        "start_time": None, "end_time": None, "trigger_signal": False, "notifications": {}
    }
    if strategy_name and strategy_name.startswith('plan_'):
        ACTIVE_TASKS[task_id]['plan_state'] = {"tr": []}
    reject_expired_alert_start(ACTIVE_TASKS[task_id], strategy_name, strategy_params)
    CANCELLATION_EVENTS[task_id] = asyncio.Event()
    background_tasks.add_task(run_strategy_wrapper, task_id, strategy_name, strategy_params)
    task_snapshot = {
        **ACTIVE_TASKS[task_id],
        "params": dict(ACTIVE_TASKS[task_id].get("params") or {}),
        "notifications": dict(ACTIVE_TASKS[task_id].get("notifications") or {}),
    }
    return {
        "status": "success",
        "message": fi18n("ui.backend.text.strategy_submitted", {"p0": strategy_name}),
        "task_id": task_id,
        "task": task_snapshot,
    }

