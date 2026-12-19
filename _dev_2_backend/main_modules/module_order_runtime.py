from __future__ import annotations

from main_app.log_text import log_message
import asyncio
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from exchanges.core.symbol_input import build_position_cache_bucket_key
from exchanges.native_clients.base import build_unified_symbol, split_symbol, to_float
from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules.runtime_scene import (
    SCENE_MANUAL_DISCONNECT,
    SCENE_MANUAL_RECONNECT,
    SCENE_SCHEDULED_REFRESH,
    SCENE_STARTUP_INITIALIZATION,
    SCENE_TASK_END_REFRESH,
    is_manual_reconnect_scene,
    normalize_runtime_scene,
)
from predictionMarkets.providers.registry import get_prediction_market_provider, list_prediction_market_providers


ORDER_CACHE: Dict[str, Dict[str, Any]] = {}
ORDER_CACHED_ADAPTERS: Dict[str, Any] = {}
ORDER_CLIENT_STATES: Dict[str, Dict[str, Any]] = {}
ORDER_BUCKET_LOCKS: Dict[str, threading.Lock] = {}
ORDER_BUCKET_TASKS: Dict[str, asyncio.Task] = {}
ORDER_REFRESH_INTERVAL_MINUTES = 60
ORDER_REFRESH_MINUTES_MIN = 1
ORDER_REFRESH_MINUTES_MAX = 24 * 60
ORDER_REFRESH_MAX_CONCURRENCY = 6
ORDER_REFRESH_SEMAPHORE: Optional[threading.Semaphore] = None
ORDER_BUCKET_ACTIVATION_ENABLED: Dict[str, bool] = {}
API_KEYS: Dict[str, Any] = {}

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
ORDER_RUNTIME_SETTINGS_PATH = DATA_DIR / "order_runtime_settings.json"


def _default_get_exchange_adapter(exchange: str, account: str, market_type: str = None):
    raise RuntimeError("module_order_runtime runtime not bound: get_exchange_adapter")


def _default_get_system_shutdown_flag() -> bool:
    return False


get_exchange_adapter = _default_get_exchange_adapter
get_system_shutdown_flag = _default_get_system_shutdown_flag


def set_runtime(
    *,
    order_cache: Dict[str, Dict[str, Any]],
    cached_adapters: Dict[str, Any],
    order_client_states: Dict[str, Dict[str, Any]],
    api_keys: Dict[str, Any],
    get_exchange_adapter_cb,
    get_system_shutdown_flag_cb,
):
    global ORDER_CACHE, ORDER_CACHED_ADAPTERS, ORDER_CLIENT_STATES, API_KEYS
    global get_exchange_adapter, get_system_shutdown_flag

    ORDER_CACHE = order_cache
    ORDER_CACHED_ADAPTERS = cached_adapters
    ORDER_CLIENT_STATES = order_client_states
    API_KEYS = api_keys
    get_exchange_adapter = get_exchange_adapter_cb
    get_system_shutdown_flag = get_system_shutdown_flag_cb or _default_get_system_shutdown_flag


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def order_log(
    action,
    exchange,
    account,
    market_type,
    *,
    symbol=None,
    side=None,
    scene=None,
    error=None,
):
    parts = [
        str(action or "").strip() or log_message('main_modules_module_order_runtime.order_log_07'),
        log_message(
            'main_modules_module_order_runtime.order_log_06',
            f"{str(exchange or '').strip().lower()}",
            f"{str(account or '').strip()}",
        ),
        log_message('main_modules_module_order_runtime.order_log_05', f"{str(market_type or '').strip().upper()}"),
    ]

    symbol_text = str(symbol or "").strip()
    if symbol_text:
        parts.append(log_message('main_modules_module_order_runtime.order_log_04', f"{symbol_text}"))

    side_text = str(side or "").strip().upper()
    if side_text:
        parts.append(log_message('main_modules_module_order_runtime.order_log_03', f"{side_text}"))

    scene_text = str(scene or "").strip()
    if scene_text:
        parts.append(log_message('main_modules_module_order_runtime.order_log_02', f"{scene_text}"))

    error_text = str(error or "").strip()
    if error_text:
        parts.append(log_message('main_modules_module_order_runtime.order_log_01', f"{error_text}"))

    dlog("ORDERS", " | ".join(parts))


def _ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _read_runtime_settings() -> Dict[str, Any]:
    if not ORDER_RUNTIME_SETTINGS_PATH.exists():
        return {}
    try:
        payload = json.loads(ORDER_RUNTIME_SETTINGS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def _normalize_bucket_activation_settings(payload: Any) -> Dict[str, bool]:
    if not isinstance(payload, dict):
        return {}
    normalized: Dict[str, bool] = {}
    for raw_key, raw_value in payload.items():
        key = str(raw_key or "").strip()
        if not key or not isinstance(raw_value, bool):
            continue
        normalized[key] = raw_value
    return normalized


def _write_runtime_settings() -> None:
    _ensure_data_dir()
    ORDER_RUNTIME_SETTINGS_PATH.write_text(
        json.dumps(
            {
                "refresh_interval_minutes": get_refresh_interval_minutes(),
                "bucket_activation_enabled": dict(sorted(ORDER_BUCKET_ACTIVATION_ENABLED.items())),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def _normalize_refresh_interval_minutes(raw_value: Any) -> int:
    try:
        value = int(raw_value)
    except Exception:
        value = ORDER_REFRESH_INTERVAL_MINUTES
    value = max(ORDER_REFRESH_MINUTES_MIN, value)
    return min(value, ORDER_REFRESH_MINUTES_MAX)


def _load_runtime_settings() -> None:
    global ORDER_REFRESH_INTERVAL_MINUTES, ORDER_BUCKET_ACTIVATION_ENABLED
    payload = _read_runtime_settings()
    ORDER_REFRESH_INTERVAL_MINUTES = _normalize_refresh_interval_minutes(payload.get("refresh_interval_minutes"))
    ORDER_BUCKET_ACTIVATION_ENABLED = _normalize_bucket_activation_settings(payload.get("bucket_activation_enabled"))


def _get_saved_bucket_activation_enabled(cache_key: str) -> bool:
    return bool(ORDER_BUCKET_ACTIVATION_ENABLED.get(str(cache_key or "").strip(), False))


def _set_saved_bucket_activation_enabled(cache_key: str, enabled: bool) -> None:
    key = str(cache_key or "").strip()
    if not key:
        return
    next_value = bool(enabled)
    if ORDER_BUCKET_ACTIVATION_ENABLED.get(key) is next_value:
        return
    ORDER_BUCKET_ACTIVATION_ENABLED[key] = next_value
    _write_runtime_settings()


def get_refresh_interval_minutes() -> int:
    return int(ORDER_REFRESH_INTERVAL_MINUTES or 60)


def set_refresh_interval_minutes(minutes: Any) -> int:
    global ORDER_REFRESH_INTERVAL_MINUTES
    value = _normalize_refresh_interval_minutes(minutes)
    if value != ORDER_REFRESH_INTERVAL_MINUTES:
        ORDER_REFRESH_INTERVAL_MINUTES = value
        _write_runtime_settings()
        dlog("SETTINGS", log_message('main_modules_module_order_runtime.set_refresh_interval_minutes_01', f"{value}"))
    return value


def _normalize_market_type_label(market_type: Any) -> str:
    text = str(market_type or "").strip().upper()
    if text in {"FUTURES", "SPOT", "PM"}:
        return text
    return text


def _bucket_key(exchange: str, account: str, market_type: str) -> str:
    exchange_text = str(exchange or "").strip().lower()
    account_text = str(account or "").strip()
    market_text = _normalize_market_type_label(market_type)
    if not exchange_text or not account_text or not market_text:
        return ""
    if exchange_text == "polymarket" or market_text == "PM":
        account_text = account_text.replace("#pm", "").strip()
        return f"PM|{exchange_text}|{account_text}"
    return build_position_cache_bucket_key(exchange_text, account_text, market_text)


def _iter_crypto_accounts():
    for exchange, accounts in (API_KEYS or {}).items():
        exchange_text = str(exchange or "").strip().lower()
        if exchange_text == "polymarket" or not isinstance(accounts, dict):
            continue
        for account_name, details in accounts.items():
            account_text = str(account_name or "").strip()
            if not account_text:
                continue
            yield exchange_text, account_text, details if isinstance(details, dict) else {}


def _iter_pm_accounts():
    polymarket_accounts = API_KEYS.get("polymarket", {}) if isinstance(API_KEYS.get("polymarket"), dict) else {}
    for account_id, details in polymarket_accounts.items():
        account_text = str(account_id or "").strip()
        if not account_text:
            continue
        yield "polymarket", account_text, details if isinstance(details, dict) else {}
    for provider in list_prediction_market_providers():
        provider_id = str(getattr(provider, "provider_id", "") or "").strip().lower()
        if provider_id in {"", "polymarket"}:
            continue
        try:
            summaries = provider.get_catalog_summary().accounts or []
        except Exception:
            continue
        provider_accounts = API_KEYS.get(provider_id, {})
        provider_accounts = provider_accounts if isinstance(provider_accounts, dict) else {}
        for summary in summaries:
            account_text = str(getattr(summary, "id", "") or "").strip()
            if account_text.lower().startswith(f"{provider_id}/"):
                account_text = account_text.split("/", 1)[1].strip()
            if not account_text:
                continue
            details = provider_accounts.get(account_text)
            if not isinstance(details, dict):
                details = {
                    "label": str(getattr(summary, "label", "") or account_text).strip(),
                    "local_account_is_demo": str(getattr(summary, "auth_type_label", "") or "").lower() == "testnet",
                }
            yield provider_id, account_text, details


def _iter_order_buckets():
    for exchange, account, _details in _iter_crypto_accounts():
        for market_type in ("FUTURES", "SPOT"):
            yield exchange, account, market_type
    for exchange, account, _details in _iter_pm_accounts():
        yield exchange, account, "PM"


def _bucket_lock(cache_key: str) -> threading.Lock:
    lock = ORDER_BUCKET_LOCKS.get(cache_key)
    if lock is None:
        lock = threading.Lock()
        ORDER_BUCKET_LOCKS[cache_key] = lock
    return lock


def _refresh_semaphore() -> threading.Semaphore:
    global ORDER_REFRESH_SEMAPHORE
    if ORDER_REFRESH_SEMAPHORE is None:
        ORDER_REFRESH_SEMAPHORE = threading.Semaphore(ORDER_REFRESH_MAX_CONCURRENCY)
    return ORDER_REFRESH_SEMAPHORE


def _ensure_bucket_state(exchange: str, account: str, market_type: str) -> Dict[str, Any]:
    cache_key = _bucket_key(exchange, account, market_type)
    if not cache_key:
        return {}
    state = ORDER_CLIENT_STATES.get(cache_key)
    if state is None:
        state = {
            "bucket_key": cache_key,
            "exchange": exchange,
            "account": account,
            "market_type": _normalize_market_type_label(market_type),
            "activation_enabled": _get_saved_bucket_activation_enabled(cache_key),
            "client_status": "DISCONNECTED",
            "client_connected": False,
            "client_last_connected_at": None,
            "client_last_disconnected_at": None,
            "client_last_scene": "",
            "refresh_status": "IDLE",
            "refresh_in_flight": False,
            "last_refresh_scene": "",
            "last_refresh_started_at": None,
            "last_refresh_finished_at": None,
            "last_refresh_cost_ms": 0,
            "last_order_count": 0,
            "last_error": "",
            "last_error_at": None,
        }
        ORDER_CLIENT_STATES[cache_key] = state
    else:
        state["bucket_key"] = cache_key
        state["exchange"] = exchange
        state["account"] = account
        state["market_type"] = _normalize_market_type_label(market_type)
        if "activation_enabled" not in state:
            state["activation_enabled"] = _get_saved_bucket_activation_enabled(cache_key)
    return state


def _ensure_all_bucket_states() -> None:
    for exchange, account, market_type in _iter_order_buckets():
        _ensure_bucket_state(exchange, account, market_type)


def _readable_account_desc(exchange: str, account: str, details: Dict[str, Any]) -> str:
    if exchange == "polymarket":
        return str(details.get("label") or details.get("desc") or account).strip() or account
    return str(details.get("desc") or details.get("label") or account).strip() or account


def _build_account_item(exchange: str, account: str, details: Dict[str, Any]) -> Dict[str, Any]:
    exchange_text = str(exchange or "").strip().lower()
    account_text = str(account or "").strip()
    return {
        "account_id": f"{exchange_text}/{account_text}",
        "exchange": exchange_text,
        "account": account_text,
        "account_desc": _readable_account_desc(exchange_text, account_text, details),
        "local_account_is_demo": bool(details.get("local_account_is_demo", False)) if isinstance(details, dict) else False,
        "markets": {},
    }


def _build_empty_bucket_payload(exchange: str, account: str, market_type: str, cache_key: str) -> Dict[str, Any]:
    return {
        "bucket_key": cache_key,
        "exchange": exchange,
        "account": account,
        "market_type": _normalize_market_type_label(market_type),
        "updated_at": "",
        "last_order_count": 0,
        "orders": [],
        "order_groups": [],
    }


def _resolve_market_symbol(adapter, market_type: str, raw_symbol: str) -> tuple[str, str, str]:
    raw_symbol = str(raw_symbol or "").strip().upper()
    if not raw_symbol:
        return "", "", ""
    market = None
    if adapter is not None:
        try:
            market = adapter.market(raw_symbol)
        except Exception:
            market = None
    if isinstance(market, dict):
        symbol = str(market.get("symbol") or raw_symbol).strip()
        base = str(market.get("base") or "").strip().upper()
        quote = str(market.get("quote") or "").strip().upper()
        return symbol or raw_symbol, base, quote

    if market_type == "SPOT":
        base, quote = split_symbol(raw_symbol)
        symbol = build_unified_symbol(base, quote, "spot") if base and quote else raw_symbol
        return symbol, base, quote

    base, quote = split_symbol(raw_symbol)
    symbol = build_unified_symbol(base, quote, "swap") if base and quote else raw_symbol
    return symbol, base, quote


def _normalize_side(raw_value: Any) -> str:
    text = str(raw_value or "").strip().upper()
    if text in {"BUY", "SELL"}:
        return text
    if text in {"B", "BID"}:
        return "BUY"
    if text in {"A", "ASK"}:
        return "SELL"
    return text


def _normalize_position_side(raw_value: Any) -> str:
    text = str(raw_value or "").strip().upper()
    if text in {"LONG", "SHORT"}:
        return text
    if text == "1":
        return "LONG"
    if text == "2":
        return "SHORT"
    return text


def _infer_direction(market_type: str, side: str, order: Dict[str, Any], info: Dict[str, Any]) -> str:
    side_text = _normalize_side(side)
    if market_type in {"SPOT", "PM"}:
        return side_text or "UNKNOWN"

    reduce_only = _read_any_truthy_flag(
        order.get("reduceOnly"),
        info.get("reduceOnly"),
        info.get("reduce_only"),
        info.get("close"),
        info.get("is_close"),
    )
    position_side = _normalize_position_side(
        order.get("positionSide")
        or order.get("posSide")
        or order.get("holdSide")
        or info.get("positionSide")
        or info.get("posSide")
        or info.get("holdSide")
        or info.get("positionIdx")
    )
    trade_side = str(order.get("tradeSide") or info.get("tradeSide") or "").strip().upper()
    if trade_side in {"OPEN", "CLOSE"} and position_side in {"LONG", "SHORT"}:
        if trade_side == "OPEN":
            return "OPEN_LONG" if position_side == "LONG" else "OPEN_SHORT"
        return "CLOSE_LONG" if position_side == "LONG" else "CLOSE_SHORT"
    if reduce_only and position_side in {"LONG", "SHORT"}:
        return "CLOSE_LONG" if position_side == "LONG" else "CLOSE_SHORT"
    if side_text == "BUY":
        if reduce_only or position_side == "SHORT":
            return "CLOSE_SHORT"
        return "OPEN_LONG"
    if side_text == "SELL":
        if reduce_only or position_side == "LONG":
            return "CLOSE_LONG"
        return "OPEN_SHORT"
    if position_side == "SHORT":
        return "CLOSE_SHORT" if reduce_only else "OPEN_SHORT"
    if position_side == "LONG":
        return "CLOSE_LONG" if reduce_only else "OPEN_LONG"
    return "UNKNOWN"


def _extract_order_timestamp(order: Dict[str, Any], info: Dict[str, Any]) -> int:
    for key in (
        "timestamp",
        "time",
        "create_time",
        "createTime",
        "update_time",
        "updateTime",
        "createdAt",
        "created_at",
        "ts",
        "T",
        "E",
    ):
        value = order.get(key)
        if value in [None, ""]:
            value = info.get(key)
        numeric = to_float(value, 0.0)
        if numeric > 0:
            return int(numeric)
    return 0


def _is_truthy_flag(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value or "").strip().lower()
    return text in {"1", "true", "yes", "y", "on"}


def _read_any_truthy_flag(*values: Any) -> bool:
    return any(_is_truthy_flag(value) for value in values)


def _effective_time_from_text(raw_value: Any, *, exchange: str) -> str:
    text = str(raw_value or "").strip()
    if not text:
        return ""
    upper = text.upper()
    compact = upper.replace("-", "").replace("_", "").replace(" ", "")
    if compact in {"GTC", "GOODTILLCANCEL", "GOODTILLCANCELLED", "GOODTILCANCEL"}:
        return "GTC"
    if compact in {"GTD", "GTT", "GOODTILLDATE", "GOODTILDATE", "GOODTILLTIME", "GOODTILTIME"}:
        return "GTD"
    if compact == "ALO":
        return "ALO"
    if compact in {"PO", "POSTONLY", "GTX", "POC", "MAKERONLY"}:
        return "ALO" if exchange == "hyperliquid" else "PO"
    return ""


def _normalize_order_effective_time(exchange: str, market_type: str, order: Dict[str, Any], info: Dict[str, Any]) -> str:
    exchange_text = str(exchange or "").strip().lower()
    market_text = _normalize_market_type_label(market_type)
    allowed_values = {
        "SPOT": {"GTC", "PO", "ALO"},
        "FUTURES": {"GTC", "GTD", "PO", "ALO"},
        "PM": {"GTC", "GTD", "ALO"} if exchange_text == "hyperliquid" else {"GTC", "GTD"},
    }.get(market_text, set())

    if market_text != "PM":
        for key in ("postOnly", "post_only", "isPostOnly", "makerOnly", "postOnlyFlag"):
            if _is_truthy_flag(order.get(key)) or _is_truthy_flag(info.get(key)):
                value = "ALO" if exchange_text == "hyperliquid" else "PO"
                return value if value in allowed_values else ""

    text_keys = (
        "effective_time",
        "timeInForce",
        "time_in_force",
        "timeInForceValue",
        "tif",
        "force",
        "ordType",
        "orderType",
        "type",
    )
    for key in text_keys:
        value = _effective_time_from_text(order.get(key), exchange=exchange_text)
        if not value:
            value = _effective_time_from_text(info.get(key), exchange=exchange_text)
        if value:
            return value if value in allowed_values else ""

    if market_text == "PM":
        for key in ("expiration", "expiration_time", "expirationTime", "expires_at", "expiresAt", "end_time", "endTime"):
            raw_value = order.get(key)
            if raw_value in [None, ""]:
                raw_value = info.get(key)
            if raw_value in [None, ""]:
                continue
            numeric = to_float(raw_value, -1.0)
            if numeric == 0:
                return "GTC"
            if numeric > 0:
                return "GTD"

    return ""


def _read_pm_text(raw: Dict[str, Any], info: Dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = raw.get(key)
        if value in [None, ""]:
            value = info.get(key)
        text = str(value or "").strip()
        if text:
            return text
    return ""


def _read_pm_int(raw: Dict[str, Any], info: Dict[str, Any], *keys: str) -> Optional[int]:
    for key in keys:
        value = raw.get(key)
        if value in [None, ""]:
            value = info.get(key)
        if value in [None, ""]:
            continue
        try:
            return int(value)
        except Exception:
            continue
    return None


def _normalize_open_order_row(exchange: str, market_type: str, order: Dict[str, Any], adapter=None) -> Dict[str, Any]:
    raw = dict(order or {})
    info = raw.get("info") if isinstance(raw.get("info"), dict) else raw
    raw_symbol = str(
        raw.get("symbol")
        or info.get("symbol")
        or info.get("contract")
        or info.get("instId")
        or info.get("currency_pair")
        or info.get("market")
        or info.get("asset_id")
        or info.get("assetId")
        or ""
    ).strip().upper()
    symbol, base, quote = _resolve_market_symbol(adapter, market_type, raw_symbol)
    side = _normalize_side(raw.get("side") or info.get("side"))
    quantity = to_float(raw.get("remaining"), 0.0)
    if quantity <= 0:
        quantity = to_float(raw.get("size") or raw.get("amount") or raw.get("qty"), 0.0)
    if quantity <= 0:
        amount = to_float(raw.get("amount") or raw.get("origQty") or raw.get("orderQty") or raw.get("sz"), 0.0)
        filled = to_float(raw.get("filled") or raw.get("executedQty") or raw.get("cumExecQty"), 0.0)
        if amount > 0:
            quantity = max(amount - filled, 0.0)
    price = to_float(raw.get("price") or info.get("price") or info.get("px") or info.get("limitPx"), 0.0)
    average = to_float(raw.get("average") or raw.get("avgPrice") or raw.get("avgPx") or raw.get("fill_price"), 0.0)
    if average <= 0:
        average = to_float(info.get("avgPx") or info.get("cummulativeQuoteQty"), 0.0)
    filled = to_float(raw.get("filled") or info.get("filled") or info.get("accFillSz") or info.get("cumExecQty"), 0.0)
    amount = to_float(raw.get("amount") or info.get("origQty") or info.get("orderQty") or info.get("sz"), 0.0)
    if amount <= 0 and quantity > 0 and filled > 0:
        amount = quantity + filled
    value = price * quantity if price > 0 and quantity > 0 else 0.0
    direction = _infer_direction(market_type, side, raw, info)
    effective_time = _normalize_order_effective_time(exchange, market_type, raw, info)
    token_id = str(
        raw.get("token_id")
        or raw.get("tokenId")
        or raw.get("raw_asset_id")
        or raw.get("rawAssetId")
        or raw.get("asset_id")
        or raw.get("assetId")
        or info.get("token_id")
        or info.get("tokenId")
        or info.get("raw_asset_id")
        or info.get("rawAssetId")
        or info.get("asset_id")
        or info.get("assetId")
        or info.get("market")
        or ""
    ).strip()
    display_symbol = _read_pm_text(raw, info, "display_symbol", "displaySymbol")
    market_title = _read_pm_text(raw, info, "market_title", "marketTitle", "market_question", "marketQuestion")
    market_identifier = _read_pm_text(
        raw,
        info,
        "market_identifier",
        "marketIdentifier",
        "market_slug",
        "marketSlug",
        "event_slug",
        "eventSlug",
    )
    event_identifier = _read_pm_text(raw, info, "event_identifier", "eventIdentifier")
    market_slug = _read_pm_text(raw, info, "market_slug", "marketSlug")
    event_slug = _read_pm_text(raw, info, "event_slug", "eventSlug")
    condition_id = _read_pm_text(raw, info, "condition_id", "conditionId")
    market_group_label = _read_pm_text(raw, info, "market_group_label", "marketGroupLabel")
    market_option_label = _read_pm_text(raw, info, "market_option_label", "marketOptionLabel")
    outcome = _read_pm_text(raw, info, "outcome", "selected_outcome", "selectedOutcome")
    outcome_label_display = _read_pm_text(raw, info, "outcome_label_display", "outcomeLabelDisplay")
    outcome_label_raw = _read_pm_text(raw, info, "outcome_label_raw", "outcomeLabelRaw")
    outcome_index = _read_pm_int(raw, info, "outcome_index", "outcomeIndex", "side_index", "sideIndex")
    return {
        "id": str(raw.get("id") or raw.get("orderId") or raw.get("ordId") or raw.get("algoId") or ""),
        "symbol": symbol,
        "base": base,
        "quote": quote,
        "token_id": token_id,
        "raw_asset_id": _read_pm_text(raw, info, "raw_asset_id", "rawAssetId") or token_id,
        "display_symbol": display_symbol or symbol or token_id,
        "market_title": market_title,
        "market_identifier": market_identifier or token_id,
        "event_identifier": event_identifier or token_id,
        "market_slug": market_slug,
        "event_slug": event_slug,
        "condition_id": condition_id,
        "market_group_label": market_group_label,
        "market_option_label": market_option_label,
        "outcome": outcome,
        "outcome_label_display": outcome_label_display,
        "outcome_label_raw": outcome_label_raw,
        "outcome_index": outcome_index,
        "market_type": _normalize_market_type_label(market_type),
        "exchange": exchange,
        "side": side,
        "direction": direction,
        "price": price,
        "quantity": quantity,
        "margin_mode": (
            info.get({"okx": "tdMode", "gateio": "pos_margin_mode"}.get(exchange, ""))
            if _normalize_market_type_label(market_type) == "FUTURES"
            else None
        ),
        "amount": amount,
        "filled": filled,
        "average": average if average > 0 else None,
        "value": value,
        "effective_time": effective_time,
        "reduceOnly": _read_any_truthy_flag(
            raw.get("reduceOnly"),
            info.get("reduceOnly"),
            info.get("reduce_only"),
        ),
        "status": str(raw.get("status") or info.get("status") or "open").strip(),
        "timestamp": _extract_order_timestamp(raw, info),
        "info": info,
    }


def _normalize_algo_type_text(raw_value: Any) -> str:
    return str(raw_value or "").strip().lower().replace("-", "_").replace(" ", "_")


def _has_nonzero_trigger_value(raw_value: Any) -> bool:
    text = str(raw_value or "").strip()
    if not text:
        return False
    return to_float(text, 0.0) != 0.0


def _collect_order_payload_layers(order: Dict[str, Any]) -> list[Dict[str, Any]]:
    layers: list[Dict[str, Any]] = []

    def _append_layer(value: Any) -> None:
        if not isinstance(value, dict):
            return
        layers.append(value)
        for nested_key in ("info", "order", "resting", "filled", "trigger"):
            nested_value = value.get(nested_key)
            if isinstance(nested_value, dict):
                _append_layer(nested_value)

    _append_layer(dict(order or {}))
    deduped_layers: list[Dict[str, Any]] = []
    seen_ids: set[int] = set()
    for layer in layers:
        marker = id(layer)
        if marker in seen_ids:
            continue
        seen_ids.add(marker)
        deduped_layers.append(layer)
    return deduped_layers


def _is_runtime_supported_open_order(exchange: str, market_type: str, order: Dict[str, Any]) -> bool:
    if _normalize_market_type_label(market_type) == "PM":
        return True

    payload_layers = _collect_order_payload_layers(order)
    raw = payload_layers[0] if payload_layers else dict(order or {})

    raw_type_candidates = [
        layer.get(key)
        for layer in payload_layers
        for key in (
            "type",
            "orderType",
            "ordType",
            "stopOrderType",
            "stop_order_type",
            "planType",
            "plan_type",
            "strategyType",
            "strategy_type",
            "chaseType",
            "maxChaseType",
            "orderFilter",
            "order_filter",
        )
    ]
    normalized_types = {_normalize_algo_type_text(value) for value in raw_type_candidates if str(value or "").strip()}

    blocked_type_tokens = {
        "chase",
        "conditional",
        "cond",
        "trigger",
        "stop_order",
        "stoporder",
        "tpslorder",
        "conditionorder",
        "move_order_stop",
        "trailing_stop",
        "trailing",
        "track_plan",
        "moving_plan",
        "normal_plan",
    }
    if normalized_types & blocked_type_tokens:
        return False

    trigger_value_candidates = [
        layer.get(key)
        for layer in payload_layers
        for key in (
            "triggerPrice",
            "triggerPx",
            "trigger_price",
            "stopPrice",
            "stop_price",
            "stopLossPrice",
            "takeProfitPrice",
            "tpTriggerPx",
            "slTriggerPx",
            "trailingTriggerPrice",
            "trailing_trigger_price",
            "trailingStop",
            "activatePrice",
            "activePx",
            "callbackRatio",
            "callbackSpread",
            "callbackRate",
            "callbackDistance",
            "chaseVal",
            "maxChaseVal",
            "priceRate",
            "trailingPercent",
            "trailingAmount",
        )
    ]
    for value in trigger_value_candidates:
        if _has_nonzero_trigger_value(value):
            return False

    trigger_flag_candidates = [
        layer.get(key)
        for layer in payload_layers
        for key in ("isTrigger", "trigger")
    ]
    for value in trigger_flag_candidates:
        if isinstance(value, bool) and value:
            return False
        text = _normalize_algo_type_text(value)
        if text in {"true", "1", "yes", "on"}:
            return False

    for layer in payload_layers:
        if isinstance(layer.get("trigger"), dict):
            return False

    return True


def _is_price_sort_ascending(direction: str) -> bool:
    return str(direction or "").strip().upper() in {"SELL", "OPEN_SHORT", "CLOSE_LONG"}


def _build_order_group(exchange: str, account: str, market_type: str, order: Dict[str, Any]) -> Dict[str, Any]:
    display_symbol = str(
        order.get("display_symbol")
        or order.get("market_title")
        or order.get("symbol")
        or order.get("token_id")
        or ""
    ).strip()
    direction = str(order.get("direction") or "").strip().upper() or "UNKNOWN"
    if market_type == "PM":
        group_key = f"{exchange}/{account}/PM/{order.get('token_id') or display_symbol}/{direction}"
    else:
        group_key = f"{exchange}/{account}/{market_type}/{order.get('base') or ''}_{order.get('quote') or ''}/{direction}"
    return {
        "group_key": group_key,
        "exchange": exchange,
        "account": account,
        "market_type": _normalize_market_type_label(market_type),
        "symbol": display_symbol,
        "base": str(order.get("base") or "").strip().upper(),
        "quote": str(order.get("quote") or "").strip().upper(),
        "token_id": str(order.get("token_id") or "").strip(),
        "raw_asset_id": str(order.get("raw_asset_id") or "").strip(),
        "display_symbol": display_symbol,
        "market_title": str(order.get("market_title") or "").strip(),
        "market_group_label": str(order.get("market_group_label") or "").strip(),
        "market_option_label": str(order.get("market_option_label") or "").strip(),
        "market_identifier": str(
            order.get("market_identifier")
            or order.get("market_slug")
            or order.get("event_slug")
            or order.get("token_id")
            or ""
        ).strip(),
        "event_identifier": str(order.get("event_identifier") or order.get("token_id") or "").strip(),
        "outcome": str(order.get("outcome") or "").strip(),
        "outcome_label_display": str(order.get("outcome_label_display") or "").strip(),
        "outcome_label_raw": str(order.get("outcome_label_raw") or "").strip(),
        "outcome_index": order.get("outcome_index"),
        "direction": direction,
        "sort_ascending": _is_price_sort_ascending(direction),
        "orders": [],
        "order_count": 0,
        "total_quantity": 0.0,
        "total_value": 0.0,
        "updated_at": "",
        "updated_scene": "",
    }


def _group_orders(
    exchange: str,
    account: str,
    market_type: str,
    orders: list[Dict[str, Any]],
    *,
    updated_at: str = "",
    scene: str = "",
) -> list[Dict[str, Any]]:
    scene_text = normalize_runtime_scene(scene)
    grouped: Dict[str, Dict[str, Any]] = {}
    for order in orders:
        key_order = _build_order_group(exchange, account, market_type, order)
        key = key_order["group_key"]
        group = grouped.get(key)
        if group is None:
            group = key_order
            grouped[key] = group
        group["orders"].append(order)

    groups = []
    for group in grouped.values():
        group["updated_at"] = str(updated_at or "").strip()
        group["updated_scene"] = scene_text
        ascending = bool(group.get("sort_ascending"))
        group["orders"].sort(
            key=lambda row: (
                (row.get("price") or 0.0) if ascending else -(row.get("price") or 0.0),
                row.get("timestamp") or 0,
                str(row.get("id") or ""),
            )
        )
        group["order_count"] = len(group["orders"])
        group["total_quantity"] = round(sum(float(row.get("quantity") or 0.0) for row in group["orders"]), 12)
        group["total_value"] = round(sum(float(row.get("value") or 0.0) for row in group["orders"]), 12)
        groups.append(group)

    groups.sort(
        key=lambda group: (
            str(group.get("symbol") or group.get("token_id") or ""),
            0 if _is_price_sort_ascending(group.get("direction")) else 1,
            str(group.get("direction") or ""),
            str(group.get("group_key") or ""),
        )
    )
    return groups


def _flatten_group_orders(groups: list[Dict[str, Any]]) -> list[Dict[str, Any]]:
    rows = []
    for group in groups:
        rows.extend(group.get("orders") or [])
    return rows


def _build_pm_client(account: Dict[str, Any]):
    from py_clob_client_v2 import ApiCreds, ClobClient, OpenOrderParams

    key = str(account.get("private_key") or "").strip()
    funder = str(account.get("funder") or "").strip()
    api_key = str(account.get("api_key") or "").strip()
    api_secret = str(account.get("api_secret") or "").strip()
    api_passphrase = str(account.get("api_passphrase") or "").strip()
    if not key or not funder or not api_key or not api_secret or not api_passphrase:
        raise ValueError(fi18n("ui.backend.text.pm_local_order_materials_not_ready"))

    creds = ApiCreds(api_key=api_key, api_secret=api_secret, api_passphrase=api_passphrase)
    client = ClobClient(
        host=str(account.get("host") or "").strip(),
        chain_id=int(account.get("chain_id") or 137),
        key=key,
        signature_type=int(account.get("signature_type") or 3),
        funder=funder,
        creds=creds,
    )
    return client, OpenOrderParams


def _resolve_pm_order_market_meta(
    account_id: str,
    token_id: str,
    cache: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    normalized_token_id = str(token_id or "").strip()
    if not normalized_token_id:
        return {}
    cached = cache.get(normalized_token_id)
    if cached is not None:
        return dict(cached)

    meta = {
        "display_symbol": normalized_token_id,
        "market_title": "",
        "market_identifier": normalized_token_id,
        "event_identifier": normalized_token_id,
        "market_slug": "",
        "event_slug": "",
        "condition_id": "",
        "outcome": "",
        "outcome_label_display": "",
        "outcome_label_raw": "",
        "outcome_index": None,
    }

    try:
        from predictionMarkets.providers.registry import get_prediction_market_provider

        provider = get_prediction_market_provider("polymarket")
        if provider is not None:
            parsed = provider.parse_event_markets(normalized_token_id, account_id)
            parsed_items = list(getattr(parsed, "items", []) or [])
            matched_item = None
            for item in parsed_items:
                if str(getattr(item, "token_id", "") or "").strip() == normalized_token_id:
                    matched_item = item
                    break
            if matched_item is None and parsed_items:
                matched_item = parsed_items[0]
            if matched_item is not None:
                market_title = str(
                    getattr(matched_item, "market_question", "")
                    or getattr(matched_item, "event_title", "")
                    or getattr(parsed, "event_title", "")
                    or normalized_token_id
                ).strip()
                market_slug = str(
                    getattr(matched_item, "market_slug", "")
                    or getattr(matched_item, "event_slug", "")
                    or ""
                ).strip()
                event_slug = str(getattr(matched_item, "event_slug", "") or "").strip()
                outcome_label_raw = str(getattr(matched_item, "outcome_label_raw", "") or "").strip()
                outcome_label_display = str(getattr(matched_item, "outcome_label_display", "") or "").strip()
                outcome_index = getattr(matched_item, "outcome_index", None)
                if market_title:
                    meta["market_title"] = market_title
                    meta["display_symbol"] = f"{market_title} [{outcome_label_raw or '--'}]"
                meta["market_identifier"] = market_slug or event_slug or normalized_token_id
                meta["event_identifier"] = normalized_token_id
                meta["market_slug"] = market_slug
                meta["event_slug"] = event_slug
                meta["outcome"] = outcome_label_raw
                meta["outcome_label_display"] = outcome_label_display
                meta["outcome_label_raw"] = outcome_label_raw
                meta["outcome_index"] = outcome_index
    except Exception:
        pass

    cache[normalized_token_id] = dict(meta)
    return dict(meta)


def _fetch_pm_open_orders_sync(exchange: str, account_id: str) -> list[Dict[str, Any]]:
    provider_id = str(exchange or "").strip().lower()
    if provider_id != "polymarket":
        provider = get_prediction_market_provider(provider_id)
        if provider is None:
            raise ValueError(fi18n("ui.backend.text.pm_provider_not_found"))
        fetcher = getattr(provider, "fetch_open_orders", None)
        if not callable(fetcher):
            return []
        return [dict(row) for row in fetcher(account_id) or [] if isinstance(row, dict)]

    accounts = API_KEYS.get("polymarket", {}) if isinstance(API_KEYS.get("polymarket"), dict) else {}
    account = accounts.get(account_id)
    if not isinstance(account, dict):
        raise ValueError(fi18n("ui.backend.text.pm_selected_account_not_found"))
    client, open_order_params_cls = _build_pm_client(account)
    response = client.get_open_orders(open_order_params_cls())
    rows = response if isinstance(response, list) else []
    orders = []
    meta_cache: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        payload = _pm_plain(row)
        if not isinstance(payload, dict):
            continue
        normalized = _normalize_pm_order_row(account_id, payload)
        normalized.update(
            _resolve_pm_order_market_meta(
                account_id,
                str(normalized.get("token_id") or "").strip(),
                meta_cache,
            )
        )
        orders.append(normalized)
    return orders


def _pm_plain(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {key: _pm_plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_pm_plain(item) for item in value]
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        return _pm_plain(to_dict())
    return value


def _normalize_pm_order_row(account_id: str, raw: Dict[str, Any]) -> Dict[str, Any]:
    token_id = str(
        raw.get("asset_id")
        or raw.get("assetId")
        or raw.get("token_id")
        or raw.get("tokenId")
        or raw.get("market")
        or ""
    ).strip()
    side = _normalize_side(raw.get("side") or raw.get("order_side") or raw.get("taker_side"))
    price = to_float(raw.get("price") or raw.get("limit_price") or raw.get("average_price"), 0.0)
    quantity = to_float(raw.get("remaining_size") or raw.get("size") or raw.get("amount"), 0.0)
    amount = to_float(raw.get("original_size") or raw.get("size") or raw.get("amount"), 0.0)
    if quantity <= 0 and amount > 0:
        quantity = amount
    value = price * quantity if price > 0 and quantity > 0 else 0.0
    return {
        "id": str(raw.get("id") or raw.get("order_id") or raw.get("orderId") or raw.get("orderID") or ""),
        "symbol": token_id,
        "base": "",
        "quote": "",
        "token_id": token_id,
        "market_type": "PM",
        "exchange": "polymarket",
        "side": side,
        "direction": side or "UNKNOWN",
        "price": price,
        "quantity": quantity,
        "amount": amount,
        "filled": max(amount - quantity, 0.0) if amount > 0 else 0.0,
        "average": to_float(raw.get("average_price") or raw.get("avg_price"), 0.0) or None,
        "value": value,
        "reduceOnly": False,
        "status": str(raw.get("status") or "open").strip(),
        "timestamp": _extract_order_timestamp(raw, raw),
        "outcome_index": _read_pm_int(raw, raw, "outcome_index", "outcomeIndex", "side_index", "sideIndex"),
        "info": raw,
    }


def _clear_bucket_cache(cache_key: str, state: Dict[str, Any]) -> None:
    ORDER_CACHE.pop(cache_key, None)
    state["refresh_status"] = "IDLE"
    state["refresh_in_flight"] = False
    state["last_refresh_scene"] = ""
    state["last_refresh_started_at"] = None
    state["last_refresh_finished_at"] = None
    state["last_refresh_cost_ms"] = 0
    state["last_order_count"] = 0
    state["last_error"] = ""
    state["last_error_at"] = None


def publish_external_order_snapshot(exchange, account, market_type, orders, adapter, *, scene):
    """发布外部操作已成功获取的完整挂单快照，不改变分区的自动更新开关。"""
    cache_key = _bucket_key(exchange, account, market_type)
    state = _ensure_bucket_state(exchange, account, market_type)
    finished_iso = _now_iso()
    rows = [
        _normalize_open_order_row(exchange, market_type, row, adapter)
        for row in orders if _is_runtime_supported_open_order(exchange, market_type, row)
    ]
    ORDER_CACHE[cache_key] = {
        **_build_empty_bucket_payload(exchange, account, market_type, cache_key),
        "updated_at": finished_iso,
        "last_refresh_scene": scene,
        "last_refresh_finished_at": finished_iso,
        "last_order_count": len(rows),
        "orders": rows,
        "order_groups": _group_orders(
            exchange, account, market_type, rows, updated_at=finished_iso, scene=scene,
        ),
    }
    state.update(
        refresh_status="IDLE",
        last_refresh_scene=scene,
        last_refresh_finished_at=finished_iso,
        last_order_count=len(rows),
        last_error="",
        last_error_at=None,
    )
    dlog("ORDERS", log_message(
        'main_modules_module_order_runtime.publish_external_order_snapshot_01',
        f"{exchange}",
        f"{account}",
        f"{market_type}",
        f"{len(rows)}",
        f"{scene}",
    ))


def _build_bucket_snapshot(exchange: str, account: str, market_type: str) -> Dict[str, Any]:
    cache_key = _bucket_key(exchange, account, market_type)
    state = _ensure_bucket_state(exchange, account, market_type)
    account_desc = ""
    if exchange == "polymarket":
        details = (API_KEYS.get("polymarket", {}) or {}).get(account) or {}
        account_desc = _readable_account_desc(exchange, account, details)
    else:
        details = (API_KEYS.get(exchange) or {}).get(account) if isinstance(API_KEYS.get(exchange), dict) else {}
        account_desc = _readable_account_desc(exchange, account, details if isinstance(details, dict) else {})

    base = {
        "bucket_key": cache_key,
        "exchange": exchange,
        "account": account,
        "account_desc": account_desc,
        "local_account_is_demo": bool((API_KEYS.get(exchange) or {}).get(account, {}).get("local_account_is_demo", False)),
        "market_type": _normalize_market_type_label(market_type),
        "activation_enabled": bool(state.get("activation_enabled", False)),
        "client_status": state.get("client_status", "DISCONNECTED"),
        "client_connected": bool(state.get("client_connected", False)),
        "client_last_connected_at": state.get("client_last_connected_at"),
        "client_last_disconnected_at": state.get("client_last_disconnected_at"),
        "client_last_scene": normalize_runtime_scene(state.get("client_last_scene")),
        "refresh_status": state.get("refresh_status", "IDLE"),
        "refresh_in_flight": bool(state.get("refresh_in_flight", False)),
        "last_refresh_scene": normalize_runtime_scene(state.get("last_refresh_scene")),
        "last_refresh_started_at": state.get("last_refresh_started_at"),
        "last_refresh_finished_at": state.get("last_refresh_finished_at"),
        "last_refresh_cost_ms": int(state.get("last_refresh_cost_ms", 0) or 0),
        "last_order_count": int(state.get("last_order_count", 0) or 0),
        "last_error": state.get("last_error", ""),
        "last_error_at": state.get("last_error_at"),
        "is_busy": bool(ORDER_BUCKET_TASKS.get(cache_key) and not ORDER_BUCKET_TASKS[cache_key].done()),
        "orders": [],
        "order_groups": [],
    }

    cached = ORDER_CACHE.get(cache_key) if isinstance(ORDER_CACHE.get(cache_key), dict) else {}
    if isinstance(cached, dict):
        base["orders"] = cached.get("orders") if isinstance(cached.get("orders"), list) else []
        cached_groups = cached.get("order_groups") if isinstance(cached.get("order_groups"), list) else []
        base["order_groups"] = [
            {**group, "updated_scene": normalize_runtime_scene(group.get("updated_scene"))}
            if isinstance(group, dict)
            else group
            for group in cached_groups
        ]
        base["last_order_count"] = int(cached.get("last_order_count", base["last_order_count"]) or 0)
        base["last_refresh_scene"] = normalize_runtime_scene(
            cached.get("last_refresh_scene") or base["last_refresh_scene"]
        )
        base["last_refresh_started_at"] = cached.get("last_refresh_started_at") or base["last_refresh_started_at"]
        base["last_refresh_finished_at"] = cached.get("last_refresh_finished_at") or base["last_refresh_finished_at"]
        base["last_refresh_cost_ms"] = int(cached.get("last_refresh_cost_ms", base["last_refresh_cost_ms"]) or 0)
        if not base["last_error"]:
            base["last_error"] = str(cached.get("last_error") or "").strip()
            base["last_error_at"] = cached.get("last_error_at")
    return base


def build_bucket_runtime_snapshot(exchange: str, account: str, market_type: str) -> Dict[str, Any]:
    return _build_bucket_snapshot(exchange, account, market_type)


def build_runtime_summary() -> Dict[str, Any]:
    _ensure_all_bucket_states()
    items = []
    account_map: Dict[str, Dict[str, Any]] = {}

    for exchange, accounts in (API_KEYS or {}).items():
        exchange_text = str(exchange or "").strip().lower()
        if exchange_text == "polymarket" or not isinstance(accounts, dict):
            continue
        for account_name, details in accounts.items():
            account_text = str(account_name or "").strip()
            if not account_text:
                continue
            account_item = _build_account_item(
                exchange_text,
                account_text,
                details if isinstance(details, dict) else {},
            )
            for market_type in ("FUTURES", "SPOT"):
                account_item["markets"][market_type] = build_bucket_runtime_snapshot(exchange_text, account_text, market_type)
            account_map[account_item["account_id"]] = account_item
            items.append(account_item)

    for exchange_text, account_text, details in _iter_pm_accounts():
        account_id = f"{exchange_text}/{account_text}"
        account_item = account_map.get(account_id)
        if account_item is None:
            account_item = _build_account_item(
                exchange_text,
                account_text,
                details if isinstance(details, dict) else {},
            )
            account_map[account_id] = account_item
            items.append(account_item)
        account_item.setdefault("markets", {})["PM"] = build_bucket_runtime_snapshot(
            exchange_text,
            account_text,
            "PM",
        )

    items.sort(key=lambda item: (str(item.get("exchange") or ""), str(item.get("account") or "")))
    return {
        "updated_at": _now_iso(),
        "refresh_interval_minutes": get_refresh_interval_minutes(),
        "items": items,
    }


def build_settings_response() -> Dict[str, Any]:
    return {"refresh_interval_minutes": get_refresh_interval_minutes()}


async def _disconnect_bucket_adapter(
    exchange: str,
    account: str,
    market_type: str,
    cache_key: str,
    state: Dict[str, Any],
    *,
    scene: str,
):
    scene = normalize_runtime_scene(scene, default=SCENE_MANUAL_DISCONNECT)
    adapter = ORDER_CACHED_ADAPTERS.get(cache_key)
    if not adapter:
        state["client_status"] = "DISCONNECTED"
        state["client_connected"] = False
        return

    close_error = ""
    try:
        close_client = getattr(adapter, "close_client", None)
        if callable(close_client):
            await close_client()
        else:
            client = getattr(adapter, "client", None)
            close_fn = getattr(client, "close", None)
            if callable(close_fn):
                await close_fn()
    except Exception as exc:
        close_error = str(exc)
    finally:
        ORDER_CACHED_ADAPTERS.pop(cache_key, None)

    state["client_status"] = "DISCONNECTED"
    state["client_connected"] = False
    state["client_last_scene"] = scene
    state["client_last_disconnected_at"] = _now_iso()
    if close_error:
        state["last_error"] = close_error
        state["last_error_at"] = state["client_last_disconnected_at"]
    order_log(log_message('main_modules_module_order_runtime.disconnect_bucket_adapter_01'), exchange, account, market_type, scene=scene, error=close_error)


async def _fetch_crypto_open_orders(adapter) -> list[Dict[str, Any]]:
    fetcher = getattr(adapter, "fetch_open_orders", None)
    if not callable(fetcher):
        client = getattr(adapter, "client", None)
        fetcher = getattr(client, "fetch_open_orders", None)
    if not callable(fetcher):
        raise RuntimeError(fi18n("ui.backend.text.open_orders_query_not_implemented"))
    rows = await fetcher()
    return [dict(row or {}) for row in rows or [] if isinstance(row, dict)]


async def _update_bucket_cache_inner(
    exchange: str,
    account: str,
    market_type: str,
    *,
    scene: str = SCENE_TASK_END_REFRESH,
    reconnect: bool = False,
):
    scene = normalize_runtime_scene(scene, default=SCENE_TASK_END_REFRESH)
    if get_system_shutdown_flag():
        return

    exchange = str(exchange or "").strip().lower()
    account = str(account or "").strip()
    market_type = _normalize_market_type_label(market_type)
    cache_key = _bucket_key(exchange, account, market_type)
    if not cache_key:
        return

    state = _ensure_bucket_state(exchange, account, market_type)
    if not state.get("activation_enabled", False):
        if not is_manual_reconnect_scene(scene):
            return
        state["activation_enabled"] = True
        _set_saved_bucket_activation_enabled(cache_key, True)

    if reconnect and cache_key in ORDER_CACHED_ADAPTERS:
        state["client_status"] = "RECONNECTING"
        await _disconnect_bucket_adapter(exchange, account, market_type, cache_key, state, scene=scene)

    is_prediction_market = exchange == "polymarket" or market_type == "PM"
    adapter = None
    if not is_prediction_market:
        adapter = ORDER_CACHED_ADAPTERS.get(cache_key)
        if adapter is None:
            state["client_status"] = "RECONNECTING" if reconnect else "CONNECTING"
            state["client_connected"] = False
            state["client_last_scene"] = scene
            try:
                adapter = await get_exchange_adapter(exchange, account, market_type=market_type)
                await adapter.init_client()
                ORDER_CACHED_ADAPTERS[cache_key] = adapter
                state["client_status"] = "CONNECTED"
                state["client_connected"] = True
                state["client_last_connected_at"] = _now_iso()
                order_log(log_message('main_modules_module_order_runtime.update_bucket_cache_inner_04'), exchange, account, market_type, scene=scene)
            except Exception as exc:
                finished_iso = _now_iso()
                state["client_status"] = "ERROR"
                state["client_connected"] = False
                state["client_last_scene"] = scene
                state["last_error"] = str(exc)
                state["last_error_at"] = finished_iso
                order_log(log_message('main_modules_module_order_runtime.update_bucket_cache_inner_03'), exchange, account, market_type, scene=scene, error=str(exc))
                return

    started_at = datetime.now(timezone.utc)
    state["refresh_status"] = "REFRESHING"
    state["refresh_in_flight"] = True
    state["last_refresh_scene"] = scene
    state["last_refresh_started_at"] = started_at.isoformat().replace("+00:00", "Z")

    order_log(log_message('main_modules_module_order_runtime.update_bucket_cache_inner_02'), exchange, account, market_type, scene=scene)

    try:
        if is_prediction_market:
            state["client_status"] = "CONNECTING" if not state.get("client_connected") else "CONNECTED"
            state["client_last_scene"] = scene
            orders = await asyncio.to_thread(_fetch_pm_open_orders_sync, exchange, account)
        else:
            orders = await _fetch_crypto_open_orders(adapter)

        finished_at = datetime.now(timezone.utc)
        finished_iso = finished_at.isoformat().replace("+00:00", "Z")
        filtered_orders = [
            row for row in orders if _is_runtime_supported_open_order(exchange, market_type, row)
        ]
        normalized_orders = [
            _normalize_open_order_row(exchange, market_type, row, None if is_prediction_market else adapter)
            for row in filtered_orders
        ]
        groups = _group_orders(
            exchange,
            account,
            market_type,
            normalized_orders,
            updated_at=finished_iso,
            scene=scene,
        )
        ORDER_CACHE[cache_key] = {
            **_build_empty_bucket_payload(exchange, account, market_type, cache_key),
            "updated_at": finished_iso,
            "last_refresh_scene": scene,
            "last_refresh_started_at": state.get("last_refresh_started_at"),
            "last_refresh_finished_at": finished_iso,
            "last_refresh_cost_ms": int((finished_at - started_at).total_seconds() * 1000),
            "last_order_count": len(normalized_orders),
            "orders": normalized_orders,
            "order_groups": groups,
        }
        state["client_status"] = "CONNECTED"
        state["client_connected"] = True
        if state.get("client_last_connected_at") in [None, ""]:
            state["client_last_connected_at"] = finished_iso
        state["refresh_status"] = "IDLE"
        state["refresh_in_flight"] = False
        state["last_refresh_finished_at"] = finished_iso
        state["last_refresh_cost_ms"] = int((finished_at - started_at).total_seconds() * 1000)
        state["last_order_count"] = len(normalized_orders)
        state["last_error"] = ""
        state["last_error_at"] = None
    except Exception as exc:
        finished_at = datetime.now(timezone.utc)
        finished_iso = finished_at.isoformat().replace("+00:00", "Z")
        state["refresh_status"] = "ERROR"
        state["refresh_in_flight"] = False
        state["last_refresh_finished_at"] = finished_iso
        state["last_refresh_cost_ms"] = int((finished_at - started_at).total_seconds() * 1000)
        state["last_error"] = str(exc)
        state["last_error_at"] = finished_iso
        if is_prediction_market:
            state["client_status"] = "ERROR"
            state["client_connected"] = False
        order_log(log_message('main_modules_module_order_runtime.update_bucket_cache_inner_01'), exchange, account, market_type, scene=scene, error=str(exc))


def _update_bucket_cache_sync(
    exchange: str,
    account: str,
    market_type: str,
    *,
    scene: str = SCENE_TASK_END_REFRESH,
    reconnect: bool = False,
):
    scene = normalize_runtime_scene(scene, default=SCENE_TASK_END_REFRESH)
    cache_key = _bucket_key(exchange, account, market_type)
    if not cache_key:
        return

    with _bucket_lock(cache_key):
        with _refresh_semaphore():
            asyncio.run(
                _update_bucket_cache_inner(
                    exchange,
                    account,
                    market_type,
                    scene=scene,
                    reconnect=reconnect,
                )
            )


async def update_account_cache(
    exchange: str,
    account: str,
    market_type: str,
    *,
    scene: str = SCENE_TASK_END_REFRESH,
    reconnect: bool = False,
):
    scene = normalize_runtime_scene(scene, default=SCENE_TASK_END_REFRESH)
    return await asyncio.to_thread(
        _update_bucket_cache_sync,
        exchange,
        account,
        market_type,
        scene=scene,
        reconnect=reconnect,
    )


def schedule_update_account_cache(
    exchange: str,
    account: str,
    market_type: str,
    *,
    scene: str,
    reconnect: bool = False,
) -> str:
    scene = normalize_runtime_scene(scene, default=SCENE_TASK_END_REFRESH)
    exchange = str(exchange or "").strip().lower()
    account = str(account or "").strip()
    market_type = _normalize_market_type_label(market_type)
    cache_key = _bucket_key(exchange, account, market_type)
    if not cache_key:
        return "invalid"

    state = _ensure_bucket_state(exchange, account, market_type)
    if is_manual_reconnect_scene(scene):
        state["activation_enabled"] = True
        _set_saved_bucket_activation_enabled(cache_key, True)
    elif not state.get("activation_enabled", False):
        return "disabled"

    running_task = ORDER_BUCKET_TASKS.get(cache_key)
    if running_task and not running_task.done():
        return "busy"

    task = asyncio.create_task(
        update_account_cache(
            exchange,
            account,
            market_type,
            scene=scene,
            reconnect=reconnect,
        )
    )
    ORDER_BUCKET_TASKS[cache_key] = task

    def _cleanup(done_task: asyncio.Task):
        current = ORDER_BUCKET_TASKS.get(cache_key)
        if current is done_task:
            ORDER_BUCKET_TASKS.pop(cache_key, None)
        try:
            done_task.result()
        except asyncio.CancelledError:
            pass
        except Exception:
            pass

    task.add_done_callback(_cleanup)
    return "scheduled"


def schedule_all_order_buckets(*, scene: str, reconnect: bool = False) -> int:
    _ensure_all_bucket_states()
    scheduled = 0
    for exchange, account, market_type in _iter_order_buckets():
        result = schedule_update_account_cache(exchange, account, market_type, scene=scene, reconnect=reconnect)
        if result == "scheduled":
            scheduled += 1
    return scheduled


async def close_all_cached_clients(*, scene: str = fi18n('ui.backend.text.lifecycle_shutdown_event_003')):
    for exchange, account, market_type in _iter_order_buckets():
        cache_key = _bucket_key(exchange, account, market_type)
        state = _ensure_bucket_state(exchange, account, market_type)
        if cache_key in ORDER_CACHED_ADAPTERS:
            await _disconnect_bucket_adapter(
                exchange,
                account,
                market_type,
                cache_key,
                state,
                scene=scene,
            )


async def background_runtime_loop():
    schedule_all_order_buckets(scene=SCENE_STARTUP_INITIALIZATION, reconnect=False)
    loop = asyncio.get_running_loop()
    last_refresh_at = loop.time()

    while not get_system_shutdown_flag():
        await asyncio.sleep(1)
        interval_seconds = max(ORDER_REFRESH_MINUTES_MIN * 60, int(get_refresh_interval_minutes() or 60) * 60)
        if loop.time() - last_refresh_at < interval_seconds:
            continue
        schedule_all_order_buckets(scene=SCENE_SCHEDULED_REFRESH, reconnect=False)
        last_refresh_at = loop.time()


async def disconnect_bucket_client(
    exchange: str,
    account: str,
    market_type: str,
    *,
    scene: str = SCENE_MANUAL_DISCONNECT,
):
    scene = normalize_runtime_scene(scene, default=SCENE_MANUAL_DISCONNECT)
    exchange = str(exchange or "").strip().lower()
    account = str(account or "").strip()
    market_type = _normalize_market_type_label(market_type)
    cache_key = _bucket_key(exchange, account, market_type)
    if not cache_key:
        return {"status": "invalid"}

    state = _ensure_bucket_state(exchange, account, market_type)
    with _bucket_lock(cache_key):
        state["activation_enabled"] = False
        _set_saved_bucket_activation_enabled(cache_key, False)
        if exchange == "polymarket" or market_type == "PM":
            _clear_bucket_cache(cache_key, state)
            state["client_status"] = "DISCONNECTED"
            state["client_connected"] = False
            state["client_last_scene"] = scene
            state["client_last_disconnected_at"] = _now_iso()
            return {"status": "disconnected"}

        if cache_key not in ORDER_CACHED_ADAPTERS:
            _clear_bucket_cache(cache_key, state)
            state["client_status"] = "DISCONNECTED"
            state["client_connected"] = False
            state["client_last_scene"] = scene
            state["client_last_disconnected_at"] = _now_iso()
            return {"status": "disconnected"}

        await _disconnect_bucket_adapter(
            exchange,
            account,
            market_type,
            cache_key,
            state,
            scene=scene,
        )
        _clear_bucket_cache(cache_key, state)
    return {"status": "disconnected"}


_load_runtime_settings()
