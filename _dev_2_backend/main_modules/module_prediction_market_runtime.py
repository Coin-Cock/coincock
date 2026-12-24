"""Prediction-market positions runtime for the settings page."""

from __future__ import annotations

from main_app.log_text import log_message
import asyncio
import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.utils import position_log
from main_modules import module_position, module_subscription_data
from main_modules.runtime_scene import (
    SCENE_MANUAL_DISCONNECT,
    SCENE_MANUAL_RECONNECT,
    SCENE_MANUAL_REFRESH,
    SCENE_SCHEDULED_REFRESH,
    SCENE_STARTUP_INITIALIZATION,
    SCENE_TASK_END_REFRESH,
    is_manual_reconnect_scene,
    normalize_runtime_scene,
)
from predictionMarkets.feed_manager import prediction_market_feed
from predictionMarkets.providers.registry import (
    get_prediction_market_provider,
    list_prediction_market_providers,
)


PM_DEFAULT_PROVIDER_ID = "polymarket"
PM_REFERENCE_PRICE_TYPES = {"LAST", "MID", "BEST_BID", "BEST_ASK"}

PM_RUNTIME_CACHE: Dict[str, Dict[str, Any]] = {}
PM_RUNTIME_STATES: Dict[str, Dict[str, Any]] = {}
PM_ACCOUNT_LOCKS: Dict[str, threading.Lock] = {}
PM_ACCOUNT_TASKS: Dict[str, asyncio.Task] = {}
PM_DYNAMIC_RUNTIME_CACHE: Dict[str, Dict[str, Any]] = {}
PM_DYNAMIC_RUNTIME_STATES: Dict[str, Dict[str, Any]] = {}
PM_DYNAMIC_ACCOUNT_LOCKS: Dict[str, threading.Lock] = {}
PM_DYNAMIC_ACCOUNT_TASKS: Dict[str, asyncio.Task] = {}
PM_REFRESH_MAX_CONCURRENCY = 4
PM_REFRESH_SEMAPHORE: Optional[threading.Semaphore] = None

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
PM_RUNTIME_SETTINGS_PATH = DATA_DIR / "prediction_market_runtime_settings.json"
PM_RUNTIME_ACTIVATION_ENABLED: Dict[str, bool] = {}


def _default_get_system_shutdown_flag() -> bool:
    return False


get_system_shutdown_flag = _default_get_system_shutdown_flag


def set_runtime(*, get_system_shutdown_flag_cb):
    global get_system_shutdown_flag
    get_system_shutdown_flag = get_system_shutdown_flag_cb or _default_get_system_shutdown_flag


def _ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _read_runtime_settings() -> Dict[str, Any]:
    if not PM_RUNTIME_SETTINGS_PATH.exists():
        return {}
    try:
        payload = json.loads(PM_RUNTIME_SETTINGS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def _normalize_activation_settings(payload: Any) -> Dict[str, bool]:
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
    PM_RUNTIME_SETTINGS_PATH.write_text(
        json.dumps(
            {"bucket_activation_enabled": dict(sorted(PM_RUNTIME_ACTIVATION_ENABLED.items()))},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def _load_runtime_settings() -> None:
    global PM_RUNTIME_ACTIVATION_ENABLED
    payload = _read_runtime_settings()
    PM_RUNTIME_ACTIVATION_ENABLED = _normalize_activation_settings(payload.get("bucket_activation_enabled"))


def _get_saved_activation_enabled(bucket_key: str) -> bool:
    return bool(PM_RUNTIME_ACTIVATION_ENABLED.get(str(bucket_key or "").strip(), False))


def _set_saved_activation_enabled(bucket_key: str, enabled: bool) -> None:
    key = str(bucket_key or "").strip()
    if not key:
        return
    next_value = bool(enabled)
    if PM_RUNTIME_ACTIVATION_ENABLED.get(key) is next_value:
        return
    PM_RUNTIME_ACTIVATION_ENABLED[key] = next_value
    _write_runtime_settings()


_load_runtime_settings()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _normalize_account_id(value: Any) -> str:
    text = str(value or "").strip()
    lower_text = text.lower()
    if lower_text.startswith(("polymarket/", "hyperliquid/")):
        return text.split("/", 1)[1].strip().replace("#pm", "").strip()
    return text.replace("#pm", "").strip()


def _normalize_provider_id(value: Any) -> str:
    normalized = str(value or "").strip().lower()
    if not normalized or normalized in {"pm", "poly", "polymarket"}:
        return PM_DEFAULT_PROVIDER_ID
    return normalized


def _resolve_provider_id(provider_id: Any = None, account_id: Any = None) -> str:
    explicit = str(provider_id or "").strip().lower()
    if explicit:
        return _normalize_provider_id(explicit)
    account_text = str(account_id or "").strip().lower()
    if account_text.startswith("hyperliquid/"):
        return "hyperliquid"
    return PM_DEFAULT_PROVIDER_ID


def _bucket_key(account_id: str) -> str:
    return f"PM|{account_id}"


def _dynamic_bucket_key(provider_id: str, account_id: str) -> str:
    return f"PM|{provider_id}|{account_id}"


def _dynamic_state_key(provider_id: str, account_id: str) -> str:
    return _dynamic_bucket_key(_normalize_provider_id(provider_id), _normalize_account_id(account_id))


def _get_provider():
    return get_prediction_market_provider(PM_DEFAULT_PROVIDER_ID)


def _get_provider_by_id(provider_id: Any = None):
    return get_prediction_market_provider(_normalize_provider_id(provider_id))


def _provider_runtime_snapshot(provider: Any, account_id: Optional[str] = None, *, scene: str = "") -> Dict[str, Any]:
    scene_text = normalize_runtime_scene(scene, default=SCENE_MANUAL_REFRESH)
    try:
        return provider.build_runtime_snapshot(account_id, scene=scene_text)
    except TypeError as exc:
        if "scene" not in str(exc):
            raise
        return provider.build_runtime_snapshot(account_id)


def _build_dynamic_provider_snapshot(
    provider_id: str,
    account_id: Optional[str] = None,
    *,
    scene: str = SCENE_MANUAL_REFRESH,
) -> Dict[str, Any]:
    provider = _get_provider_by_id(provider_id)
    if provider is None:
        return {"updated_at": "", "refresh_interval_minutes": get_refresh_interval_minutes(), "items": []}
    try:
        return _provider_runtime_snapshot(provider, account_id, scene=scene)
    except Exception:
        return {"updated_at": "", "refresh_interval_minutes": get_refresh_interval_minutes(), "items": []}


def _get_dynamic_provider_label(provider_id: str, account_id: str) -> str:
    provider = _get_provider_by_id(provider_id)
    if provider is None:
        return account_id
    try:
        summary = provider.get_account_summary(account_id)
        label = str(getattr(summary, "label", "") or "").strip()
        if label:
            return label
    except Exception:
        pass
    return account_id


def _get_dynamic_runtime_state(provider_id: str, account_id: str) -> Dict[str, Any]:
    provider = _normalize_provider_id(provider_id)
    account = _normalize_account_id(account_id)
    key = _dynamic_state_key(provider, account)
    state = PM_DYNAMIC_RUNTIME_STATES.get(key)
    if state is None:
        state = {
            "bucket_key": key,
            "provider_id": provider,
            "account": account,
            "activation_enabled": _get_saved_activation_enabled(key),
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
            "last_position_count": 0,
            "last_error": "",
            "last_error_at": None,
        }
        PM_DYNAMIC_RUNTIME_STATES[key] = state
    return state


def _dynamic_account_lock(provider_id: str, account_id: str) -> threading.Lock:
    key = _dynamic_state_key(provider_id, account_id)
    lock = PM_DYNAMIC_ACCOUNT_LOCKS.get(key)
    if lock is None:
        lock = threading.Lock()
        PM_DYNAMIC_ACCOUNT_LOCKS[key] = lock
    return lock


def _dynamic_account_task(provider_id: str, account_id: str) -> Optional[asyncio.Task]:
    return PM_DYNAMIC_ACCOUNT_TASKS.get(_dynamic_state_key(provider_id, account_id))


def _dynamic_account_is_busy(provider_id: str, account_id: str) -> bool:
    task = _dynamic_account_task(provider_id, account_id)
    return bool(task and not task.done())


def _get_dynamic_cached_account_item(provider_id: str, account_id: str) -> Optional[Dict[str, Any]]:
    return PM_DYNAMIC_RUNTIME_CACHE.get(_dynamic_state_key(provider_id, account_id))


def _set_dynamic_cached_account_item(provider_id: str, account_id: str, item: Dict[str, Any]) -> Dict[str, Any]:
    normalized_item = _merge_dynamic_runtime_state(item, provider_id, account_id)
    PM_DYNAMIC_RUNTIME_CACHE[_dynamic_state_key(provider_id, account_id)] = normalized_item
    return normalized_item


def _build_dynamic_empty_account_item(
    provider_id: str,
    account_id: str,
    *,
    label: str = "",
    state: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    provider = _normalize_provider_id(provider_id)
    account = _normalize_account_id(account_id)
    state = state or _get_dynamic_runtime_state(provider, account)
    account_desc = str(label or _get_dynamic_provider_label(provider, account) or account).strip()
    return {
        "account_id": f"{provider}/{account}",
        "exchange": provider,
        "account": account,
        "account_desc": account_desc or account,
        "local_account_is_demo": False,
        "markets": {
            "PM": {
                "bucket_key": _dynamic_bucket_key(provider, account),
                "exchange": provider,
                "account": account,
                "market_type": "PM",
                "activation_enabled": bool(state.get("activation_enabled", False)),
                "client_status": state.get("client_status", "DISCONNECTED"),
                "client_connected": bool(state.get("client_connected", False)),
                "client_last_connected_at": state.get("client_last_connected_at"),
                "client_last_disconnected_at": state.get("client_last_disconnected_at"),
                "client_last_scene": state.get("client_last_scene", ""),
                "refresh_status": state.get("refresh_status", "IDLE"),
                "refresh_in_flight": bool(state.get("refresh_in_flight", False)),
                "last_refresh_scene": state.get("last_refresh_scene", ""),
                "last_refresh_started_at": state.get("last_refresh_started_at"),
                "last_refresh_finished_at": state.get("last_refresh_finished_at"),
                "last_refresh_cost_ms": int(state.get("last_refresh_cost_ms", 0) or 0),
                "last_position_count": int(state.get("last_position_count", 0) or 0),
                "asset_balances": [],
                "last_balance_count": 0,
                "balance_refresh_status": "IDLE",
                "last_balance_error": "",
                "last_balance_error_at": None,
                "last_balance_finished_at": None,
                "position_count": 0,
                "position_value_total": 0.0,
                "value_summary": [],
                "last_error": state.get("last_error", ""),
                "last_error_at": state.get("last_error_at"),
                "is_busy": _dynamic_account_is_busy(provider, account),
                "positions": [],
                "balance_allowance": {},
            }
        },
    }


def _merge_dynamic_runtime_state(item: Dict[str, Any], provider_id: str, account_id: str) -> Dict[str, Any]:
    provider = _normalize_provider_id(provider_id)
    account = _normalize_account_id(account_id)
    state = _get_dynamic_runtime_state(provider, account)
    result = dict(item) if isinstance(item, dict) else _build_dynamic_empty_account_item(provider, account, state=state)
    result["account_id"] = f"{provider}/{account}"
    result["exchange"] = provider
    result["account"] = account
    raw_markets = result.get("markets") if isinstance(result.get("markets"), dict) else {}
    raw_bucket = raw_markets.get("PM") if isinstance(raw_markets.get("PM"), dict) else {}
    positions = raw_bucket.get("positions") if isinstance(raw_bucket.get("positions"), list) else []
    normalized_positions = [
        {**row, "updated_scene": normalize_runtime_scene(row.get("updated_scene"))}
        if isinstance(row, dict)
        else row
        for row in positions
    ]
    asset_balances = raw_bucket.get("asset_balances") if isinstance(raw_bucket.get("asset_balances"), list) else []
    normalized_asset_balances = [
        {**row, "updated_scene": normalize_runtime_scene(row.get("updated_scene"))}
        if isinstance(row, dict)
        else row
        for row in asset_balances
    ]
    merged_bucket = {
        **raw_bucket,
        "bucket_key": _dynamic_bucket_key(provider, account),
        "exchange": provider,
        "account": account,
        "market_type": "PM",
        "activation_enabled": bool(state.get("activation_enabled", False)),
        "client_status": state.get("client_status", raw_bucket.get("client_status", "CONNECTED")),
        "client_connected": bool(state.get("client_connected", raw_bucket.get("client_connected", True))),
        "client_last_connected_at": state.get("client_last_connected_at") or raw_bucket.get("client_last_connected_at"),
        "client_last_disconnected_at": state.get("client_last_disconnected_at"),
        "client_last_scene": normalize_runtime_scene(
            state.get("client_last_scene") or raw_bucket.get("client_last_scene", "")
        ),
        "refresh_status": state.get("refresh_status", raw_bucket.get("refresh_status", "IDLE")),
        "refresh_in_flight": bool(state.get("refresh_in_flight", False)),
        "last_refresh_scene": normalize_runtime_scene(
            state.get("last_refresh_scene") or raw_bucket.get("last_refresh_scene", "")
        ),
        "last_refresh_started_at": state.get("last_refresh_started_at") or raw_bucket.get("last_refresh_started_at"),
        "last_refresh_finished_at": state.get("last_refresh_finished_at") or raw_bucket.get("last_refresh_finished_at"),
        "last_refresh_cost_ms": int(state.get("last_refresh_cost_ms", raw_bucket.get("last_refresh_cost_ms", 0)) or 0),
        "asset_balances": normalized_asset_balances,
        "last_position_count": len(normalized_positions),
        "position_count": len(normalized_positions),
        "positions": normalized_positions,
        "last_error": state.get("last_error", raw_bucket.get("last_error", "")),
        "last_error_at": state.get("last_error_at") or raw_bucket.get("last_error_at"),
        "is_busy": _dynamic_account_is_busy(provider, account),
    }
    result["markets"] = {"PM": merged_bucket}
    return result


def _load_dynamic_provider_account_item(
    provider_id: str,
    account_id: str,
    *,
    scene: str = SCENE_MANUAL_REFRESH,
) -> Dict[str, Any]:
    provider = _get_provider_by_id(provider_id)
    if provider is None:
        raise ValueError(fi18n("ui.backend.text.pm_provider_not_found"))
    normalized = _normalize_account_id(account_id)
    runtime = _provider_runtime_snapshot(provider, normalized, scene=scene)
    for item in runtime.get("items") or []:
        if not isinstance(item, dict):
            continue
        item_account = _normalize_account_id(item.get("account") or item.get("account_id"))
        if item_account == normalized:
            return item
    return _build_dynamic_empty_account_item(provider_id, normalized)


def build_dynamic_provider_account_runtime_snapshot(provider_id: str, account_id: str) -> Dict[str, Any]:
    provider = _normalize_provider_id(provider_id)
    account = _normalize_account_id(account_id)
    state = _get_dynamic_runtime_state(provider, account)
    if not state.get("activation_enabled", False):
        return _build_dynamic_empty_account_item(provider, account, state=state)
    cached = _get_dynamic_cached_account_item(provider, account)
    if isinstance(cached, dict):
        return _merge_dynamic_runtime_state(cached, provider, account)
    return _build_dynamic_empty_account_item(provider, account, state=state)


def _list_dynamic_provider_accounts() -> list[Dict[str, str]]:
    accounts: list[Dict[str, str]] = []
    for provider in list_prediction_market_providers():
        provider_id = str(getattr(provider, "provider_id", "") or "").strip().lower()
        if not provider_id or provider_id == PM_DEFAULT_PROVIDER_ID:
            continue
        try:
            summaries = provider.get_catalog_summary().accounts or []
        except Exception:
            summaries = []
        for summary in summaries:
            account_id = _normalize_account_id(getattr(summary, "id", ""))
            if not account_id:
                continue
            accounts.append({"provider_id": provider_id, "id": account_id})
    return accounts


def _iter_dynamic_provider_items() -> list[Dict[str, Any]]:
    items: list[Dict[str, Any]] = []
    for account in _list_dynamic_provider_accounts():
        provider_id = str(account.get("provider_id") or "").strip()
        account_id = str(account.get("id") or "").strip()
        if provider_id and account_id:
            items.append(build_dynamic_provider_account_runtime_snapshot(provider_id, account_id))
    return items


def _list_provider_accounts() -> list[Dict[str, str]]:
    provider = _get_provider()
    if provider is None:
        return []
    try:
        summaries = provider.get_catalog_summary().accounts or []
    except Exception:
        return []

    items = []
    for summary in summaries:
        account_id = _normalize_account_id(getattr(summary, "id", ""))
        if not account_id:
            continue
        label = str(getattr(summary, "label", "") or account_id).strip() or account_id
        items.append({"id": account_id, "label": label})
    return items


def _build_default_account_state(account_id: str) -> Dict[str, Any]:
    bucket_key = _bucket_key(account_id)
    return {
        "bucket_key": bucket_key,
        "account": account_id,
        "activation_enabled": _get_saved_activation_enabled(bucket_key),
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
        "last_position_count": 0,
        "last_error": "",
        "last_error_at": None,
    }


def _build_empty_account_item(account_id: str, label: str = "") -> Dict[str, Any]:
    return {
        "account_id": f"polymarket/{account_id}",
        "exchange": "polymarket",
        "account": account_id,
        "account_desc": label or account_id,
        "local_account_is_demo": False,
        "markets": {
            "PM": {
                "bucket_key": _bucket_key(account_id),
                "exchange": "polymarket",
                "account": account_id,
                "market_type": "PM",
                "activation_enabled": _get_saved_activation_enabled(_bucket_key(account_id)),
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
                "last_position_count": 0,
                "asset_balances": [],
                "last_balance_count": 0,
                "balance_refresh_status": "IDLE",
                "last_balance_error": "",
                "last_balance_error_at": None,
                "last_balance_finished_at": None,
                "position_count": 0,
                "position_value_total": 0.0,
                "value_summary": [],
                "last_error": "",
                "last_error_at": None,
                "is_busy": False,
                "positions": [],
                "balance_allowance": {},
            }
        },
    }


def _get_account_label(account_id: str) -> str:
    normalized = _normalize_account_id(account_id)
    for item in _list_provider_accounts():
        if item["id"] == normalized:
            return item["label"]
    cached = PM_RUNTIME_CACHE.get(normalized) or {}
    return str(cached.get("account_desc") or normalized).strip() or normalized


def _ensure_account_state(account_id: str) -> Dict[str, Any]:
    normalized = _normalize_account_id(account_id)
    if not normalized:
        return {}
    state = PM_RUNTIME_STATES.get(normalized)
    if state is None:
        state = _build_default_account_state(normalized)
        PM_RUNTIME_STATES[normalized] = state
    else:
        state["bucket_key"] = _bucket_key(normalized)
        state["account"] = normalized
        if "activation_enabled" not in state:
            state["activation_enabled"] = _get_saved_activation_enabled(_bucket_key(normalized))
    return state


def _ensure_all_account_states():
    for item in _list_provider_accounts():
        account_id = item["id"]
        _ensure_account_state(account_id)
        if account_id not in PM_RUNTIME_CACHE:
            PM_RUNTIME_CACHE[account_id] = _build_empty_account_item(account_id, item["label"])


def _account_lock(account_id: str) -> threading.Lock:
    normalized = _normalize_account_id(account_id)
    lock = PM_ACCOUNT_LOCKS.get(normalized)
    if lock is None:
        lock = threading.Lock()
        PM_ACCOUNT_LOCKS[normalized] = lock
    return lock


def _refresh_semaphore() -> threading.Semaphore:
    global PM_REFRESH_SEMAPHORE
    if PM_REFRESH_SEMAPHORE is None:
        PM_REFRESH_SEMAPHORE = threading.Semaphore(PM_REFRESH_MAX_CONCURRENCY)
    return PM_REFRESH_SEMAPHORE


def get_refresh_interval_minutes() -> int:
    return module_position.get_refresh_interval_minutes()


def _normalize_cached_account_item(account_id: str, raw_item: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    base = _build_empty_account_item(account_id, _get_account_label(account_id))
    if not isinstance(raw_item, dict):
        return base

    result = {
        **base,
        **raw_item,
    }
    result["account_id"] = f"polymarket/{account_id}"
    result["exchange"] = "polymarket"
    result["account"] = account_id
    result["account_desc"] = str(raw_item.get("account_desc") or base["account_desc"]).strip() or base["account_desc"]

    raw_markets = raw_item.get("markets") if isinstance(raw_item.get("markets"), dict) else {}
    raw_market = raw_markets.get("PM") if isinstance(raw_markets.get("PM"), dict) else {}
    base_market = base["markets"]["PM"]
    merged_market = {
        **base_market,
        **raw_market,
    }
    merged_market["bucket_key"] = _bucket_key(account_id)
    merged_market["exchange"] = "polymarket"
    merged_market["account"] = account_id
    merged_market["market_type"] = "PM"
    merged_market["positions"] = (
        merged_market["positions"] if isinstance(merged_market.get("positions"), list) else []
    )
    merged_market["value_summary"] = (
        merged_market["value_summary"] if isinstance(merged_market.get("value_summary"), list) else []
    )
    merged_market["asset_balances"] = (
        merged_market["asset_balances"] if isinstance(merged_market.get("asset_balances"), list) else []
    )
    merged_market["last_balance_count"] = int(
        merged_market.get("last_balance_count", len(merged_market["asset_balances"])) or 0
    )
    merged_market["balance_refresh_status"] = str(
        merged_market.get("balance_refresh_status") or "IDLE"
    )
    merged_market["last_balance_error"] = str(merged_market.get("last_balance_error") or "")
    merged_market["last_balance_error_at"] = merged_market.get("last_balance_error_at")
    merged_market["last_balance_finished_at"] = merged_market.get("last_balance_finished_at")
    merged_market["client_last_scene"] = normalize_runtime_scene(merged_market.get("client_last_scene"))
    merged_market["last_refresh_scene"] = normalize_runtime_scene(merged_market.get("last_refresh_scene"))
    merged_market["positions"] = [
        {**row, "updated_scene": normalize_runtime_scene(row.get("updated_scene"))}
        if isinstance(row, dict)
        else row
        for row in merged_market["positions"]
    ]
    merged_market["asset_balances"] = [
        {**row, "updated_scene": normalize_runtime_scene(row.get("updated_scene"))}
        if isinstance(row, dict)
        else row
        for row in merged_market["asset_balances"]
    ]
    merged_market["balance_allowance"] = (
        merged_market["balance_allowance"] if isinstance(merged_market.get("balance_allowance"), dict) else {}
    )
    result["markets"] = {"PM": merged_market}
    return result


def _load_provider_account_item(
    account_id: str,
    *,
    scene: str = SCENE_MANUAL_REFRESH,
) -> Optional[Dict[str, Any]]:
    provider = _get_provider()
    if provider is None:
        return None
    runtime = _provider_runtime_snapshot(provider, account_id, scene=scene)
    items = runtime.get("items") if isinstance(runtime, dict) else []
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict):
                return item
    return _build_empty_account_item(account_id, _get_account_label(account_id))


def _build_minimal_position_row(
    *,
    account_id: str,
    token_id: str,
    shares: float,
    scene: str,
) -> Dict[str, Any]:
    now_iso = _now_iso()
    scene_text = normalize_runtime_scene(scene, default=SCENE_MANUAL_REFRESH)
    return {
        "position_key": token_id,
        "token_id": token_id,
        "market_type": "PM",
        "symbol": token_id,
        "quote_currency": "",
        "hyperliquid_dex_type": "",
        "display_symbol": token_id,
        "market_title": token_id,
        "market_slug": "",
        "event_slug": "",
        "condition_id": "",
        "position_size": shares,
        "long": shares,
        "short": 0.0,
        "avg_price": 0.0,
        "long_entry": 0.0,
        "short_entry": 0.0,
        "current_price": 0.0,
        "last_trade_price": 0.0,
        "midpoint": 0.0,
        "current_value": 0.0,
        "value": 0.0,
        "updated_at": now_iso,
        "updated_scene": scene_text,
        "event_identifier": token_id,
        "market_identifier": token_id,
        "market_ref": "",
        "outcome": "YES",
        "balance_allowance": {
            "user": account_id,
            "balance": 0.0,
            "collateral": 0.0,
            "value": 0.0,
        },
    }


def _upsert_cached_token_position(
    *,
    account_id: str,
    token_id: str,
    shares: float,
    scene: str,
) -> Dict[str, Any]:
    cached = _normalize_cached_account_item(account_id, PM_RUNTIME_CACHE.get(account_id))
    pm_bucket = cached["markets"]["PM"]
    positions = pm_bucket["positions"] if isinstance(pm_bucket.get("positions"), list) else []
    updated_positions = []
    matched_row = None

    for row in positions:
        if not isinstance(row, dict):
            continue
        row_token_id = str(row.get("token_id") or row.get("position_key") or "").strip()
        if row_token_id != token_id:
            updated_positions.append(row)
            continue
        if shares <= 0:
            matched_row = _build_minimal_position_row(
                account_id=account_id,
                token_id=token_id,
                shares=0.0,
                scene=scene,
            )
            continue
        current_price = float(row.get("current_price") or row.get("last_trade_price") or 0.0)
        current_value = current_price * shares if current_price > 0 and shares > 0 else 0.0
        matched_row = {
            **row,
            "position_key": token_id,
            "token_id": token_id,
            "position_size": shares,
            "long": shares,
            "short": 0.0,
            "current_value": current_value,
            "value": current_value,
            "updated_at": _now_iso(),
            "updated_scene": scene,
        }
        updated_positions.append(matched_row)

    if matched_row is None and shares > 0:
        matched_row = _build_minimal_position_row(
            account_id=account_id,
            token_id=token_id,
            shares=shares,
            scene=scene,
        )
        updated_positions.append(matched_row)

    pm_bucket["positions"] = updated_positions
    pm_bucket["position_count"] = len(updated_positions)
    pm_bucket["last_position_count"] = len(updated_positions)
    PM_RUNTIME_CACHE[account_id] = cached
    return matched_row or _build_minimal_position_row(
        account_id=account_id,
        token_id=token_id,
        shares=shares,
        scene=scene,
    )


def _find_cached_token_market_ref(account_id: str, token_id: str) -> str:
    normalized_token_id = str(token_id or "").strip()
    if not normalized_token_id:
        return ""
    cached = _normalize_cached_account_item(account_id, PM_RUNTIME_CACHE.get(account_id))
    positions = (cached.get("markets") or {}).get("PM", {}).get("positions", [])
    for row in positions if isinstance(positions, list) else []:
        if not isinstance(row, dict):
            continue
        row_token_id = str(row.get("token_id") or row.get("position_key") or "").strip()
        if row_token_id != normalized_token_id:
            continue
        return str(
            row.get("condition_id")
            or row.get("conditionId")
            or row.get("market_ref")
            or row.get("market")
            or ""
        ).strip()
    return ""


def _refresh_dynamic_token_position_sync(
    provider_id: str,
    account_id: str,
    token_id: str,
    *,
    scene: str = SCENE_MANUAL_REFRESH,
) -> Dict[str, Any]:
    scene = normalize_runtime_scene(scene, default=SCENE_MANUAL_REFRESH)
    normalized_provider_id = _normalize_provider_id(provider_id)
    normalized = _normalize_account_id(account_id)
    normalized_token_id = str(token_id or "").strip()
    if not normalized or not normalized_token_id:
        return {"status": "invalid", "data": {}}

    provider = _get_provider_by_id(normalized_provider_id)
    if provider is None:
        return {"status": "error", "error": fi18n("ui.backend.text.pm_provider_not_found"), "data": {}}

    try:
        position_log(
            log_message('main_modules_module_prediction_market_runtime.refresh_token_position_sync_02'),
            normalized_provider_id,
            normalized,
            "PM",
            symbol=normalized_token_id,
            scene=scene,
            final_source=log_message('main_modules_module_prediction_market_runtime.refresh_token_position_sync_06'),
            error=log_message('main_modules_module_prediction_market_runtime.refresh_dynamic_token_position_sync_01'),
        )
        shares_decimal = provider.get_position_shares(normalized_token_id, normalized)
        shares = float(shares_decimal or 0)
        runtime = _provider_runtime_snapshot(provider, normalized, scene=scene)
        data = {}
        row = {}
        for item in runtime.get("items") or []:
            if not isinstance(item, dict):
                continue
            item_account = _normalize_account_id(item.get("account") or item.get("account_id"))
            if item_account and item_account != normalized:
                continue
            data = _set_dynamic_cached_account_item(normalized_provider_id, normalized, item)
            positions = (data.get("markets") or {}).get("PM", {}).get("positions", [])
            position_rows = positions if isinstance(positions, list) else []
            for position_row in position_rows:
                if str(position_row.get("token_id") or position_row.get("position_key") or "").strip() == normalized_token_id:
                    row = position_row
                    break
            break
        if not data:
            data = build_dynamic_provider_account_runtime_snapshot(normalized_provider_id, normalized)
            positions = (data.get("markets") or {}).get("PM", {}).get("positions", [])
            position_rows = positions if isinstance(positions, list) else []
            for position_row in position_rows:
                if str(position_row.get("token_id") or position_row.get("position_key") or "").strip() == normalized_token_id:
                    row = position_row
                    break
        position_log(
            log_message('main_modules_module_prediction_market_runtime.refresh_token_position_sync_01'),
            normalized_provider_id,
            normalized,
            "PM",
            symbol=normalized_token_id,
            scene=scene,
            final_source=log_message('main_modules_module_prediction_market_runtime.refresh_token_position_sync_05'),
        )
        return {"status": "ok", "row": row, "shares": shares, "data": data}
    except Exception as exc:
        runtime = _build_dynamic_provider_snapshot(normalized_provider_id, normalized, scene=scene)
        data = (runtime.get("items") or [{}])[0] if runtime.get("items") else {}
        return {"status": "error", "error": str(exc), "data": data}


def _refresh_token_position_sync(
    account_id: str,
    token_id: str,
    *,
    scene: str = SCENE_MANUAL_REFRESH,
    provider_id: str = PM_DEFAULT_PROVIDER_ID,
) -> Dict[str, Any]:
    scene = normalize_runtime_scene(scene, default=SCENE_MANUAL_REFRESH)
    resolved_provider_id = _resolve_provider_id(provider_id, account_id)
    if resolved_provider_id != PM_DEFAULT_PROVIDER_ID:
        return _refresh_dynamic_token_position_sync(
            resolved_provider_id,
            account_id,
            token_id,
            scene=scene,
        )

    normalized = _normalize_account_id(account_id)
    normalized_token_id = str(token_id or "").strip()
    if not normalized or not normalized_token_id:
        return {"status": "invalid", "data": {}}

    provider = _get_provider()
    if provider is None:
        return {"status": "error", "error": fi18n("ui.backend.text.pm_provider_not_found"), "data": {}}

    state = _ensure_account_state(normalized)
    if not state:
        return {"status": "invalid", "data": {}}
    if not state.get("activation_enabled", False):
        return {"status": "disabled", "data": build_account_runtime_snapshot(normalized)}

    with _account_lock(normalized):
        with _refresh_semaphore():
            started_at = datetime.now(timezone.utc)
            state["client_status"] = "CONNECTING" if not state.get("client_connected") else "CONNECTED"
            state["client_last_scene"] = scene
            state["refresh_status"] = "REFRESHING"
            state["refresh_in_flight"] = True
            state["last_refresh_scene"] = scene
            state["last_refresh_started_at"] = started_at.isoformat().replace("+00:00", "Z")
            try:
                market_ref = _find_cached_token_market_ref(normalized, normalized_token_id)
                used_full_fallback = False
                fallback_logged = False
                if not market_ref:
                    resolve_market_ref = getattr(provider, "resolve_position_market_ref", None)
                    if callable(resolve_market_ref):
                        try:
                            market_ref = str(resolve_market_ref(normalized_token_id, normalized) or "").strip()
                        except Exception as exc:
                            position_log(
                                log_message('main_modules_module_prediction_market_runtime.refresh_token_position_sync_03'),
                                resolved_provider_id,
                                normalized,
                                "PM",
                                symbol=normalized_token_id,
                                scene=scene,
                                final_source=log_message('main_modules_module_prediction_market_runtime.refresh_token_position_sync_06'),
                                error=str(exc),
                            )
                            fallback_logged = True
                if not market_ref:
                    used_full_fallback = True
                    if not fallback_logged:
                        position_log(
                            log_message('main_modules_module_prediction_market_runtime.refresh_token_position_sync_02'),
                            resolved_provider_id,
                            normalized,
                            "PM",
                            symbol=normalized_token_id,
                            scene=scene,
                            final_source=log_message('main_modules_module_prediction_market_runtime.refresh_token_position_sync_06'),
                            error=log_message('main_modules_module_prediction_market_runtime.refresh_token_position_sync_07'),
                        )
                try:
                    if market_ref:
                        shares_decimal = provider.get_position_shares(
                            normalized_token_id,
                            normalized,
                            market_ref=market_ref,
                        )
                    else:
                        shares_decimal = provider.get_position_shares(normalized_token_id, normalized)
                except Exception as exc:
                    if market_ref:
                        position_log(
                            log_message('main_modules_module_prediction_market_runtime.refresh_token_position_sync_02'),
                            resolved_provider_id,
                            normalized,
                            "PM",
                            symbol=normalized_token_id,
                            scene=scene,
                            final_source=log_message('main_modules_module_prediction_market_runtime.refresh_token_position_sync_06'),
                            error=str(exc),
                        )
                        used_full_fallback = True
                        shares_decimal = provider.get_position_shares(normalized_token_id, normalized)
                    else:
                        raise
                shares = float(shares_decimal or 0)
                if used_full_fallback:
                    account_item = _load_provider_account_item(normalized, scene=scene)
                    PM_RUNTIME_CACHE[normalized] = _normalize_cached_account_item(normalized, account_item)
                row = _upsert_cached_token_position(
                    account_id=normalized,
                    token_id=normalized_token_id,
                    shares=shares if shares > 0 else 0.0,
                    scene=scene,
                )
                cached = _normalize_cached_account_item(normalized, PM_RUNTIME_CACHE.get(normalized))
                positions = cached["markets"]["PM"]["positions"]
                finished_at = datetime.now(timezone.utc)
                finished_iso = finished_at.isoformat().replace("+00:00", "Z")
                state["client_status"] = "CONNECTED"
                state["client_connected"] = True
                state["client_last_connected_at"] = finished_iso
                state["client_last_scene"] = scene
                state["refresh_status"] = "IDLE"
                state["refresh_in_flight"] = False
                state["last_refresh_finished_at"] = finished_iso
                state["last_refresh_cost_ms"] = int((finished_at - started_at).total_seconds() * 1000)
                state["last_position_count"] = len(positions)
                state["last_error"] = ""
                state["last_error_at"] = None
                position_log(
                    log_message('main_modules_module_prediction_market_runtime.refresh_token_position_sync_01'),
                    resolved_provider_id,
                    normalized,
                    "PM",
                    symbol=normalized_token_id,
                    scene=scene,
                    final_source=log_message('main_modules_module_prediction_market_runtime.refresh_token_position_sync_05') if used_full_fallback else log_message('main_modules_module_prediction_market_runtime.refresh_token_position_sync_04'),
                )
                return {
                    "status": "ok",
                    "row": row,
                    "shares": shares if shares > 0 else 0.0,
                    "data": build_account_runtime_snapshot(normalized),
                }
            except Exception as exc:
                finished_at = datetime.now(timezone.utc)
                finished_iso = finished_at.isoformat().replace("+00:00", "Z")
                state["client_status"] = "ERROR"
                state["client_connected"] = False
                state["client_last_scene"] = scene
                state["refresh_status"] = "ERROR"
                state["refresh_in_flight"] = False
                state["last_refresh_finished_at"] = finished_iso
                state["last_refresh_cost_ms"] = int((finished_at - started_at).total_seconds() * 1000)
                state["last_error"] = str(exc)
                state["last_error_at"] = finished_iso
                return {"status": "error", "error": str(exc), "data": build_account_runtime_snapshot(normalized)}


async def refresh_token_position(
    account_id: str,
    token_id: str,
    *,
    scene: str = SCENE_MANUAL_REFRESH,
    provider_id: str = PM_DEFAULT_PROVIDER_ID,
) -> Dict[str, Any]:
    scene = normalize_runtime_scene(scene, default=SCENE_MANUAL_REFRESH)
    return await asyncio.to_thread(
        _refresh_token_position_sync,
        account_id,
        token_id,
        scene=scene,
        provider_id=provider_id,
    )


def _clear_account_cache(account_id: str, state: Dict[str, Any]) -> None:
    PM_RUNTIME_CACHE[account_id] = _build_empty_account_item(account_id, _get_account_label(account_id))
    state["refresh_status"] = "IDLE"
    state["refresh_in_flight"] = False
    state["last_refresh_scene"] = ""
    state["last_refresh_started_at"] = None
    state["last_refresh_finished_at"] = None
    state["last_refresh_cost_ms"] = 0
    state["last_position_count"] = 0
    state["last_error"] = ""
    state["last_error_at"] = None


async def _update_account_runtime_inner(account_id: str, *, scene: str = SCENE_TASK_END_REFRESH):
    scene = normalize_runtime_scene(scene, default=SCENE_TASK_END_REFRESH)
    if get_system_shutdown_flag():
        return

    normalized = _normalize_account_id(account_id)
    if not normalized:
        return

    state = _ensure_account_state(normalized)
    if not state:
        return

    if not state.get("activation_enabled", False):
        if not is_manual_reconnect_scene(scene):
            return
        state["activation_enabled"] = True
        _set_saved_activation_enabled(_bucket_key(normalized), True)

    started_at = datetime.now(timezone.utc)
    state["client_status"] = "CONNECTING" if not state.get("client_connected") else "CONNECTED"
    state["client_last_scene"] = scene
    state["refresh_status"] = "REFRESHING"
    state["refresh_in_flight"] = True
    state["last_refresh_scene"] = scene
    state["last_refresh_started_at"] = started_at.isoformat().replace("+00:00", "Z")

    try:
        account_item = await asyncio.to_thread(_load_provider_account_item, normalized, scene=scene)
        normalized_item = _normalize_cached_account_item(normalized, account_item)
        PM_RUNTIME_CACHE[normalized] = normalized_item

        positions = normalized_item["markets"]["PM"]["positions"]
        finished_at = datetime.now(timezone.utc)
        finished_iso = finished_at.isoformat().replace("+00:00", "Z")
        state["client_status"] = "CONNECTED"
        state["client_connected"] = True
        state["client_last_connected_at"] = finished_iso
        state["client_last_scene"] = scene
        state["refresh_status"] = "IDLE"
        state["refresh_in_flight"] = False
        state["last_refresh_finished_at"] = finished_iso
        state["last_refresh_cost_ms"] = int((finished_at - started_at).total_seconds() * 1000)
        state["last_position_count"] = len(positions)
        state["last_error"] = ""
        state["last_error_at"] = None
    except Exception as exc:
        finished_at = datetime.now(timezone.utc)
        finished_iso = finished_at.isoformat().replace("+00:00", "Z")
        state["client_status"] = "ERROR"
        state["client_connected"] = False
        state["client_last_scene"] = scene
        state["refresh_status"] = "ERROR"
        state["refresh_in_flight"] = False
        state["last_refresh_finished_at"] = finished_iso
        state["last_refresh_cost_ms"] = int((finished_at - started_at).total_seconds() * 1000)
        state["last_error"] = str(exc)
        state["last_error_at"] = finished_iso


def _update_account_runtime_sync(account_id: str, *, scene: str = SCENE_TASK_END_REFRESH):
    scene = normalize_runtime_scene(scene, default=SCENE_TASK_END_REFRESH)
    normalized = _normalize_account_id(account_id)
    if not normalized:
        return
    with _account_lock(normalized):
        with _refresh_semaphore():
            asyncio.run(_update_account_runtime_inner(normalized, scene=scene))


async def update_account_runtime(account_id: str, *, scene: str = SCENE_TASK_END_REFRESH):
    scene = normalize_runtime_scene(scene, default=SCENE_TASK_END_REFRESH)
    return await asyncio.to_thread(
        _update_account_runtime_sync,
        account_id,
        scene=scene,
    )


def schedule_refresh_account(account_id: str, *, scene: str) -> str:
    scene = normalize_runtime_scene(scene, default=SCENE_MANUAL_REFRESH)
    normalized = _normalize_account_id(account_id)
    if not normalized:
        return "invalid"

    state = _ensure_account_state(normalized)
    if not state:
        return "invalid"

    if is_manual_reconnect_scene(scene):
        state["activation_enabled"] = True
        _set_saved_activation_enabled(_bucket_key(normalized), True)
    elif not state.get("activation_enabled", False):
        return "disabled"

    running_task = PM_ACCOUNT_TASKS.get(normalized)
    if running_task and not running_task.done():
        return "busy"

    task = asyncio.create_task(update_account_runtime(normalized, scene=scene))
    PM_ACCOUNT_TASKS[normalized] = task

    def _cleanup(done_task: asyncio.Task):
        current = PM_ACCOUNT_TASKS.get(normalized)
        if current is done_task:
            PM_ACCOUNT_TASKS.pop(normalized, None)
        try:
            done_task.result()
        except asyncio.CancelledError:
            pass
        except Exception:
            pass

    task.add_done_callback(_cleanup)
    return "scheduled"


def schedule_all_accounts(*, scene: str) -> int:
    _ensure_all_account_states()
    scheduled = 0
    for item in _list_provider_accounts():
        result = schedule_refresh_account(item["id"], scene=scene)
        if result == "scheduled":
            scheduled += 1
    return scheduled


def schedule_refresh_dynamic_provider_account(provider_id: str, account_id: str, *, scene: str) -> str:
    scene = normalize_runtime_scene(scene, default=SCENE_MANUAL_REFRESH)
    provider = _normalize_provider_id(provider_id)
    account = _normalize_account_id(account_id)
    if not provider or not account:
        return "invalid"

    state = _get_dynamic_runtime_state(provider, account)
    key = _dynamic_state_key(provider, account)
    if is_manual_reconnect_scene(scene):
        state["activation_enabled"] = True
        _set_saved_activation_enabled(key, True)
    elif not state.get("activation_enabled", False):
        return "disabled"

    running_task = PM_DYNAMIC_ACCOUNT_TASKS.get(key)
    if running_task and not running_task.done():
        return "busy"

    task = asyncio.create_task(refresh_dynamic_provider_account_runtime(provider, account, scene=scene))
    PM_DYNAMIC_ACCOUNT_TASKS[key] = task

    def _cleanup(done_task: asyncio.Task):
        current = PM_DYNAMIC_ACCOUNT_TASKS.get(key)
        if current is done_task:
            PM_DYNAMIC_ACCOUNT_TASKS.pop(key, None)
        try:
            done_task.result()
        except asyncio.CancelledError:
            pass
        except Exception:
            pass

    task.add_done_callback(_cleanup)
    return "scheduled"


def schedule_all_dynamic_provider_accounts(*, scene: str) -> int:
    scheduled = 0
    for item in _list_dynamic_provider_accounts():
        result = schedule_refresh_dynamic_provider_account(
            item["provider_id"],
            item["id"],
            scene=scene,
        )
        if result == "scheduled":
            scheduled += 1
    return scheduled


async def background_runtime_loop():
    schedule_all_accounts(scene=SCENE_STARTUP_INITIALIZATION)
    schedule_all_dynamic_provider_accounts(scene=SCENE_STARTUP_INITIALIZATION)
    loop = asyncio.get_running_loop()
    last_refresh_at = loop.time()

    while not get_system_shutdown_flag():
        if get_system_shutdown_flag():
            break
        await asyncio.sleep(1)
        interval_seconds = max(60, int(get_refresh_interval_minutes() or 1) * 60)
        if loop.time() - last_refresh_at < interval_seconds:
            continue
        schedule_all_accounts(scene=SCENE_SCHEDULED_REFRESH)
        schedule_all_dynamic_provider_accounts(scene=SCENE_SCHEDULED_REFRESH)
        last_refresh_at = loop.time()


def build_account_runtime_snapshot(account_id: str) -> Dict[str, Any]:
    normalized = _normalize_account_id(account_id)
    if not normalized:
        return _build_empty_account_item("", "")

    _ensure_all_account_states()
    state = _ensure_account_state(normalized)
    cached = _normalize_cached_account_item(normalized, PM_RUNTIME_CACHE.get(normalized))
    pm_bucket = cached["markets"]["PM"]
    positions = pm_bucket["positions"] if isinstance(pm_bucket.get("positions"), list) else []
    value_summary = pm_bucket["value_summary"] if isinstance(pm_bucket.get("value_summary"), list) else []
    asset_balances = pm_bucket["asset_balances"] if isinstance(pm_bucket.get("asset_balances"), list) else []

    running_task = PM_ACCOUNT_TASKS.get(normalized)
    is_busy = bool(running_task and not running_task.done())

    merged_bucket = {
        **pm_bucket,
        "bucket_key": _bucket_key(normalized),
        "exchange": "polymarket",
        "account": normalized,
        "market_type": "PM",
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
        "last_position_count": int(state.get("last_position_count", len(positions)) or 0),
        "asset_balances": asset_balances,
        "last_balance_count": int(pm_bucket.get("last_balance_count", len(asset_balances)) or 0),
        "balance_refresh_status": pm_bucket.get("balance_refresh_status", "IDLE"),
        "last_balance_error": pm_bucket.get("last_balance_error", ""),
        "last_balance_error_at": pm_bucket.get("last_balance_error_at"),
        "last_balance_finished_at": pm_bucket.get("last_balance_finished_at"),
        "position_count": int(pm_bucket.get("position_count", len(positions)) or 0),
        "position_value_total": float(pm_bucket.get("position_value_total", 0.0) or 0.0),
        "value_summary": value_summary,
        "last_error": state.get("last_error", ""),
        "last_error_at": state.get("last_error_at"),
        "is_busy": is_busy,
        "positions": positions,
        "balance_allowance": (
            pm_bucket["balance_allowance"]
            if isinstance(pm_bucket.get("balance_allowance"), dict)
            else (value_summary[0] if value_summary else {})
        ),
    }

    return {
        **cached,
        "account_id": f"polymarket/{normalized}",
        "exchange": "polymarket",
        "account": normalized,
        "markets": {
            "PM": merged_bucket,
        },
    }


def build_runtime_summary() -> Dict[str, Any]:
    _ensure_all_account_states()
    account_ids = []
    for item in _list_provider_accounts():
        if item["id"] not in account_ids:
            account_ids.append(item["id"])
    for account_id in PM_RUNTIME_CACHE.keys():
        if account_id not in account_ids:
            account_ids.append(account_id)

    items = [build_account_runtime_snapshot(account_id) for account_id in account_ids if account_id]
    items.extend(_iter_dynamic_provider_items())
    items.sort(key=lambda item: (str(item.get("exchange") or ""), str(item.get("account") or "")))
    return {
        "updated_at": _now_iso(),
        "refresh_interval_minutes": get_refresh_interval_minutes(),
        "items": items,
    }


def build_prediction_market_runtime_summary() -> Dict[str, Any]:
    return build_runtime_summary()


def _refresh_dynamic_provider_account_runtime_sync(
    provider_id: str,
    account_id: str,
    *,
    scene: str = SCENE_MANUAL_REFRESH,
) -> Dict[str, Any]:
    scene = normalize_runtime_scene(scene, default=SCENE_MANUAL_REFRESH)
    provider = _normalize_provider_id(provider_id)
    account = _normalize_account_id(account_id)
    state = _get_dynamic_runtime_state(provider, account)
    key = _dynamic_state_key(provider, account)
    if is_manual_reconnect_scene(scene):
        state["activation_enabled"] = True
        _set_saved_activation_enabled(key, True)
    elif not state.get("activation_enabled", False):
        return {
            "status": "disabled",
            "data": build_dynamic_provider_account_runtime_snapshot(provider, account),
        }
    with _dynamic_account_lock(provider, account):
        with _refresh_semaphore():
            started_at = datetime.now(timezone.utc)
            state["client_status"] = "CONNECTING" if not state.get("client_connected") else "CONNECTED"
            state["client_last_scene"] = scene
            state["refresh_status"] = "REFRESHING"
            state["refresh_in_flight"] = True
            state["last_refresh_scene"] = scene
            state["last_refresh_started_at"] = started_at.isoformat().replace("+00:00", "Z")
            try:
                item = _load_dynamic_provider_account_item(provider, account, scene=scene)
                normalized_item = _set_dynamic_cached_account_item(provider, account, item)
                finished_at = datetime.now(timezone.utc)
                finished_iso = finished_at.isoformat().replace("+00:00", "Z")
                position_rows = ((normalized_item.get("markets") or {}).get("PM") or {}).get("positions")
                position_count = len(position_rows) if isinstance(position_rows, list) else 0
                state["client_status"] = "CONNECTED"
                state["client_connected"] = True
                state["client_last_connected_at"] = finished_iso
                state["client_last_scene"] = scene
                state["refresh_status"] = "IDLE"
                state["refresh_in_flight"] = False
                state["last_refresh_finished_at"] = finished_iso
                state["last_refresh_cost_ms"] = int((finished_at - started_at).total_seconds() * 1000)
                state["last_position_count"] = position_count
                state["last_error"] = ""
                state["last_error_at"] = None
                return {"status": "ok", "data": build_dynamic_provider_account_runtime_snapshot(provider, account)}
            except Exception as exc:
                finished_at = datetime.now(timezone.utc)
                finished_iso = finished_at.isoformat().replace("+00:00", "Z")
                state["client_status"] = "ERROR"
                state["client_connected"] = False
                state["client_last_scene"] = scene
                state["refresh_status"] = "ERROR"
                state["refresh_in_flight"] = False
                state["last_refresh_finished_at"] = finished_iso
                state["last_refresh_cost_ms"] = int((finished_at - started_at).total_seconds() * 1000)
                state["last_error"] = str(exc)
                state["last_error_at"] = finished_iso
                return {
                    "status": "error",
                    "error": str(exc),
                    "data": build_dynamic_provider_account_runtime_snapshot(provider, account),
                }


async def refresh_dynamic_provider_account_runtime(
    provider_id: str,
    account_id: str,
    *,
    scene: str = SCENE_MANUAL_REFRESH,
) -> Dict[str, Any]:
    scene = normalize_runtime_scene(scene, default=SCENE_MANUAL_REFRESH)
    return await asyncio.to_thread(
        _refresh_dynamic_provider_account_runtime_sync,
        provider_id,
        account_id,
        scene=scene,
    )


def _disconnect_dynamic_provider_account_runtime_sync(
    provider_id: str,
    account_id: str,
    *,
    scene: str = SCENE_MANUAL_DISCONNECT,
) -> Dict[str, Any]:
    scene = normalize_runtime_scene(scene, default=SCENE_MANUAL_DISCONNECT)
    provider = _normalize_provider_id(provider_id)
    account = _normalize_account_id(account_id)
    state = _get_dynamic_runtime_state(provider, account)
    now = _now_iso()
    state["activation_enabled"] = False
    _set_saved_activation_enabled(_dynamic_state_key(provider, account), False)
    state["client_status"] = "DISCONNECTED"
    state["client_connected"] = False
    state["client_last_scene"] = scene
    state["client_last_disconnected_at"] = now
    state["refresh_status"] = "IDLE"
    state["refresh_in_flight"] = False
    state["last_refresh_scene"] = ""
    state["last_refresh_started_at"] = None
    state["last_refresh_finished_at"] = None
    state["last_refresh_cost_ms"] = 0
    state["last_position_count"] = 0
    state["last_error"] = ""
    state["last_error_at"] = None
    PM_DYNAMIC_RUNTIME_CACHE.pop(_dynamic_state_key(provider, account), None)
    return {"status": "disconnected", "data": _build_dynamic_empty_account_item(provider, account, state=state)}


async def disconnect_dynamic_provider_account_runtime(
    provider_id: str,
    account_id: str,
    *,
    scene: str = SCENE_MANUAL_DISCONNECT,
) -> Dict[str, Any]:
    scene = normalize_runtime_scene(scene, default=SCENE_MANUAL_DISCONNECT)
    return await asyncio.to_thread(
        _disconnect_dynamic_provider_account_runtime_sync,
        provider_id,
        account_id,
        scene=scene,
    )


def _disconnect_account_runtime_sync(account_id: str, *, scene: str = SCENE_MANUAL_DISCONNECT) -> Dict[str, Any]:
    scene = normalize_runtime_scene(scene, default=SCENE_MANUAL_DISCONNECT)
    normalized = _normalize_account_id(account_id)
    if not normalized:
        return {"status": "invalid"}

    running_task = PM_ACCOUNT_TASKS.get(normalized)
    if running_task and not running_task.done():
        return {"status": "busy"}

    state = _ensure_account_state(normalized)
    with _account_lock(normalized):
        state["activation_enabled"] = False
        _set_saved_activation_enabled(_bucket_key(normalized), False)
        _clear_account_cache(normalized, state)
        state["client_status"] = "DISCONNECTED"
        state["client_connected"] = False
        state["client_last_scene"] = scene
        state["client_last_disconnected_at"] = _now_iso()
    return {"status": "disconnected"}


async def disconnect_account_runtime(account_id: str, *, scene: str = SCENE_MANUAL_DISCONNECT) -> Dict[str, Any]:
    scene = normalize_runtime_scene(scene, default=SCENE_MANUAL_DISCONNECT)
    return await asyncio.to_thread(
        _disconnect_account_runtime_sync,
        account_id,
        scene=scene,
    )


async def get_prediction_market_reference_price(
    *,
    event_identifier: str,
    provider_id: str = PM_DEFAULT_PROVIDER_ID,
    account_id: Optional[str] = None,
    outcome_side: Optional[str] = None,
    price_type: str = "LAST",
    scene: str = "",
    context_label: str = "",
) -> Dict[str, Any]:
    resolved_provider_id = _resolve_provider_id(provider_id, account_id)
    provider = get_prediction_market_provider(resolved_provider_id)
    if provider is None:
        raise ValueError(fi18n("ui.backend.text.pm_provider_not_found"))
    normalized_price_type = str(price_type or "").strip().upper() or "LAST"
    if normalized_price_type not in PM_REFERENCE_PRICE_TYPES:
        raise ValueError(fi18n("ui.backend.text.pm_price_type_supported_values"))

    resolved = provider.resolve_instrument_identifier(
        str(event_identifier or "").strip(),
        account_id,
        outcome=outcome_side,
    )
    token_id = str(resolved.token_id or "").strip()
    if not token_id:
        raise ValueError(fi18n("ui.backend.text.pm_event_identifier_required"))

    ttl_seconds = module_subscription_data.get_temp_subscription_ttl_seconds()
    owner = (
        "module_prediction_market_runtime.py::get_prediction_market_reference_price::"
        f"scene={str(scene or '').strip()}::context_label={str(context_label or '').strip()}::{token_id}"
    )
    await prediction_market_feed.touch_temporary_subscription(
        resolved_provider_id,
        token_id,
        owner=owner,
        ttl_seconds=ttl_seconds,
        intent="SAVER",
        display_symbol=resolved.market_label_display or resolved.label or token_id,
        price_type=normalized_price_type,
        account_id=account_id or "",
        account_name=account_id or "",
        event_identifier=event_identifier,
        market_identifier=resolved.market_slug,
        raw_asset_id=token_id if resolved_provider_id == "hyperliquid" else "",
        market_group_label=resolved.market_group_label,
        market_option_label=resolved.market_option_label,
        outcome=resolved.selected_outcome,
        outcome_label_display=resolved.outcome_label_display,
        outcome_label_raw=resolved.outcome_label_raw,
    )

    requested_at = time.monotonic()
    payload = await asyncio.to_thread(
        provider.fetch_reference_price,
        token_id,
        account_id,
        normalized_price_type,
        resolved.market_slug,
        resolved.selected_outcome,
    )
    reference_price = float(payload.get("reference_price") or 0)
    await prediction_market_feed.record_reference_price(resolved_provider_id, token_id, payload, "REST", requested_at=requested_at)
    return {
        "provider_id": resolved_provider_id,
        "token_id": token_id,
        "raw_asset_id": token_id if resolved_provider_id == "hyperliquid" else "",
        "label": resolved.label or token_id,
        "reference_price": reference_price,
        "price": reference_price,
        "price_type": payload.get("price_type"),
        "selected_outcome": payload.get("selected_outcome"),
        "selected_source": payload.get("selected_source"),
        "best_bid": payload.get("best_bid"),
        "best_ask": payload.get("best_ask"),
        "midpoint": payload.get("midpoint"),
        "last_trade_price": payload.get("last_trade_price"),
    }
