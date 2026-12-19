"""Position clients and cache runtime."""

from main_app.log_text import log_message
import asyncio
import json
import math
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from exchanges.core.symbol_input import SUPPORTED_MARKET_TYPES, build_position_cache_bucket_key
from exchanges.utils import dlog, position_log
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules.module_position_account_balances import (
    POSITION_BALANCE_ACCOUNT_CONFIG,
    fetch_bucket_account_asset_balances,
)
from main_modules.module_position_earn_positions import fetch_spot_earn_positions
from main_modules.runtime_scene import (
    SCENE_EARN_REDEEM_REFRESH,
    SCENE_MANUAL_DISCONNECT,
    SCENE_MANUAL_RECONNECT,
    SCENE_SCHEDULED_REFRESH,
    SCENE_STARTUP_INITIALIZATION,
    SCENE_TASK_END_REFRESH,
    is_manual_reconnect_scene,
    normalize_runtime_scene,
)

POSITION_CACHE: Dict[str, Dict[str, Any]] = {}
CACHED_ADAPTERS: Dict[str, Any] = {}
POSITION_CLIENT_STATES: Dict[str, Dict[str, Any]] = {}
API_KEYS: Dict[str, Any] = {}


async def _default_get_exchange_adapter(exchange: str, account: str, market_type: str = None):
    raise RuntimeError("module_position runtime not bound: get_exchange_adapter")


def _default_get_system_shutdown_flag() -> bool:
    return False


get_exchange_adapter = _default_get_exchange_adapter
get_system_shutdown_flag = _default_get_system_shutdown_flag

POSITION_BUCKET_LOCKS: Dict[str, threading.Lock] = {}
POSITION_BUCKET_TASKS: Dict[str, asyncio.Task] = {}
POSITION_REFRESH_INTERVAL_SECONDS = 3600
POSITION_REFRESH_INTERVAL_MIN_SECONDS = 60
POSITION_REFRESH_INTERVAL_MAX_SECONDS = 24 * 60 * 60
POSITION_REFRESH_MAX_CONCURRENCY = 6
POSITION_REFRESH_SEMAPHORE: Optional[threading.Semaphore] = None
POSITION_AGGREGATION_DEGREE = "low"
POSITION_AGGREGATION_DEGREE_VALUES = {"low", "medium", "high", "maximum"}
POSITION_BUCKET_ACTIVATION_ENABLED: Dict[str, bool] = {}
HYPERLIQUID_OUTCOME_SPOT_SYMBOL_PREFIXES = ("+", "#")
PREDICTION_MARKET_EXCHANGES = {"polymarket"}

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
POSITION_RUNTIME_SETTINGS_PATH = DATA_DIR / "position_runtime_settings.json"
POSITION_SPOT_AVG_PRICES_PATH = DATA_DIR / "position_spot_avg_prices.json"
POSITION_SPOT_AVG_PRICES: Dict[str, float] = {}
POSITION_SPOT_AVG_PRICES_LOCK = threading.Lock()


def _ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _normalize_refresh_interval_seconds(raw_value: Any) -> int:
    try:
        value = int(raw_value)
    except Exception:
        value = POSITION_REFRESH_INTERVAL_SECONDS
    value = max(POSITION_REFRESH_INTERVAL_MIN_SECONDS, value)
    return min(value, POSITION_REFRESH_INTERVAL_MAX_SECONDS)


def _normalize_aggregation_degree(raw_value: Any) -> str:
    value = str(raw_value or "").strip().lower()
    if value in POSITION_AGGREGATION_DEGREE_VALUES:
        return value
    return "low"


def _read_runtime_settings() -> Dict[str, Any]:
    if not POSITION_RUNTIME_SETTINGS_PATH.exists():
        return {}
    try:
        payload = json.loads(POSITION_RUNTIME_SETTINGS_PATH.read_text(encoding="utf-8"))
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
    POSITION_RUNTIME_SETTINGS_PATH.write_text(
        json.dumps(
            {
                "refresh_interval_minutes": get_refresh_interval_minutes(),
                "aggregation_degree": get_aggregation_degree(),
                "bucket_activation_enabled": dict(sorted(POSITION_BUCKET_ACTIVATION_ENABLED.items())),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def _normalize_spot_avg_price_storage(payload: Any) -> Dict[str, float]:
    if not isinstance(payload, dict):
        return {}
    normalized: Dict[str, float] = {}
    for raw_key, raw_value in payload.items():
        key = str(raw_key or "").strip()
        if not key:
            continue
        try:
            numeric = float(raw_value)
        except Exception:
            continue
        if not math.isfinite(numeric) or numeric < 0:
            continue
        normalized[key] = numeric
    return normalized


def _read_spot_avg_prices() -> Dict[str, float]:
    if not POSITION_SPOT_AVG_PRICES_PATH.exists():
        return {}
    try:
        payload = json.loads(POSITION_SPOT_AVG_PRICES_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return _normalize_spot_avg_price_storage(payload)


def _write_spot_avg_prices() -> None:
    _ensure_data_dir()
    POSITION_SPOT_AVG_PRICES_PATH.write_text(
        json.dumps(POSITION_SPOT_AVG_PRICES, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _load_spot_avg_prices() -> None:
    global POSITION_SPOT_AVG_PRICES
    POSITION_SPOT_AVG_PRICES = _read_spot_avg_prices()


def _load_runtime_settings() -> None:
    global POSITION_REFRESH_INTERVAL_SECONDS, POSITION_AGGREGATION_DEGREE, POSITION_BUCKET_ACTIVATION_ENABLED

    payload = _read_runtime_settings()
    raw_minutes = payload.get("refresh_interval_minutes")
    try:
        minutes = int(raw_minutes)
    except Exception:
        minutes = max(1, POSITION_REFRESH_INTERVAL_SECONDS // 60)
    POSITION_REFRESH_INTERVAL_SECONDS = _normalize_refresh_interval_seconds(minutes * 60)
    POSITION_AGGREGATION_DEGREE = _normalize_aggregation_degree(payload.get("aggregation_degree"))
    POSITION_BUCKET_ACTIVATION_ENABLED = _normalize_bucket_activation_settings(payload.get("bucket_activation_enabled"))


def _get_saved_bucket_activation_enabled(cache_key: str) -> bool:
    return bool(POSITION_BUCKET_ACTIVATION_ENABLED.get(str(cache_key or "").strip(), False))


def _set_saved_bucket_activation_enabled(cache_key: str, enabled: bool) -> None:
    key = str(cache_key or "").strip()
    if not key:
        return
    next_value = bool(enabled)
    if POSITION_BUCKET_ACTIVATION_ENABLED.get(key) is next_value:
        return
    POSITION_BUCKET_ACTIVATION_ENABLED[key] = next_value
    _write_runtime_settings()


def _spot_avg_price_storage_key(exchange: str, account: str, symbol: str) -> str:
    normalized_exchange = str(exchange or "").strip().lower()
    normalized_account = str(account or "").strip()
    normalized_symbol = str(symbol or "").strip().upper()
    if not normalized_exchange or not normalized_account or not normalized_symbol:
        return ""
    return f"{normalized_exchange}/{normalized_account}/{normalized_symbol}"


def _normalize_spot_avg_price_value(value: Any) -> float:
    try:
        numeric = float(value)
    except Exception as exc:
        raise ValueError(fi18n("ui.backend.text.spot_avg_price_must_be_number")) from exc
    if not math.isfinite(numeric):
        raise ValueError(fi18n("ui.backend.text.spot_avg_price_must_be_finite"))
    if numeric < 0:
        raise ValueError(fi18n("ui.backend.text.spot_avg_price_cannot_be_negative"))
    return numeric


def _format_spot_avg_price_log_value(value: Any) -> str:
    if value is None:
        return log_message('main_modules_module_position.format_spot_avg_price_log_value_01')
    try:
        numeric = float(value)
    except Exception:
        return log_message('main_modules_module_position.format_spot_avg_price_log_value_01')
    if not math.isfinite(numeric):
        return log_message('main_modules_module_position.format_spot_avg_price_log_value_01')
    return f"{numeric:.12f}".rstrip("0").rstrip(".") or "0"


def set_runtime(
    *,
    position_cache: Dict[str, Dict[str, Any]],
    cached_adapters: Dict[str, Any],
    position_client_states: Dict[str, Dict[str, Any]],
    api_keys: Dict[str, Any],
    get_exchange_adapter_cb: Callable[[str, str], Any],
    get_system_shutdown_flag_cb: Callable[[], bool],
):
    global POSITION_CACHE, CACHED_ADAPTERS, POSITION_CLIENT_STATES, API_KEYS
    global get_exchange_adapter, get_system_shutdown_flag

    POSITION_CACHE = position_cache
    CACHED_ADAPTERS = cached_adapters
    POSITION_CLIENT_STATES = position_client_states
    API_KEYS = api_keys
    get_exchange_adapter = get_exchange_adapter_cb
    get_system_shutdown_flag = get_system_shutdown_flag_cb


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _normalize_market_type_label(market_type: str) -> str:
    text = str(market_type or "").strip().upper()
    return text if text in SUPPORTED_MARKET_TYPES else text


def _is_prediction_market_exchange(exchange: Any) -> bool:
    return str(exchange or "").strip().lower() in PREDICTION_MARKET_EXCHANGES


def _iter_position_buckets():
    for exchange, accounts in (API_KEYS or {}).items():
        exchange_text = str(exchange or "").strip().lower()
        if _is_prediction_market_exchange(exchange_text) or not isinstance(accounts, dict):
            continue
        for account in accounts.keys():
            account_text = str(account or "").strip()
            if not account_text:
                continue
            for market_type in SUPPORTED_MARKET_TYPES:
                yield exchange_text, account_text, market_type


def _bucket_lock(cache_key: str) -> threading.Lock:
    lock = POSITION_BUCKET_LOCKS.get(cache_key)
    if lock is None:
        lock = threading.Lock()
        POSITION_BUCKET_LOCKS[cache_key] = lock
    return lock


def _refresh_semaphore() -> threading.Semaphore:
    global POSITION_REFRESH_SEMAPHORE
    if POSITION_REFRESH_SEMAPHORE is None:
        POSITION_REFRESH_SEMAPHORE = threading.Semaphore(POSITION_REFRESH_MAX_CONCURRENCY)
    return POSITION_REFRESH_SEMAPHORE


def _build_default_bucket_state(exchange: str, account: str, market_type: str, cache_key: str) -> Dict[str, Any]:
    return {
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
        "last_position_count": 0,
        "position_data_cache": {},
        "asset_balances": [],
        "balance_refresh_status": "IDLE",
        "last_balance_count": 0,
        "last_balance_error": "",
        "last_balance_error_at": None,
        "last_balance_finished_at": None,
        "earn_positions": [],
        "earn_refresh_status": "IDLE",
        "last_earn_count": 0,
        "last_earn_error": "",
        "last_earn_error_at": None,
        "last_earn_finished_at": None,
        "last_error": "",
        "last_error_at": None,
        "last_target_position_key": "",
        "last_target_position_updated_at": None,
        "last_target_position_scene": "",
    }


def _ensure_bucket_state(exchange: str, account: str, market_type: str) -> Dict[str, Any]:
    cache_key = build_position_cache_bucket_key(exchange, account, market_type)
    if not cache_key:
        return {}

    state = POSITION_CLIENT_STATES.get(cache_key)
    if state is None:
        state = _build_default_bucket_state(exchange, account, market_type, cache_key)
        POSITION_CLIENT_STATES[cache_key] = state
    else:
        state["exchange"] = exchange
        state["account"] = account
        state["market_type"] = _normalize_market_type_label(market_type)
        state["bucket_key"] = cache_key
        if "activation_enabled" not in state:
            state["activation_enabled"] = _get_saved_bucket_activation_enabled(cache_key)
        if "asset_balances" not in state or not isinstance(state.get("asset_balances"), list):
            state["asset_balances"] = []
        state.setdefault("balance_refresh_status", "IDLE")
        state.setdefault("last_balance_count", 0)
        state.setdefault("last_balance_error", "")
        state.setdefault("last_balance_error_at", None)
        state.setdefault("last_balance_finished_at", None)
        if "earn_positions" not in state or not isinstance(state.get("earn_positions"), list):
            state["earn_positions"] = []
        state.setdefault("earn_refresh_status", "IDLE")
        state.setdefault("last_earn_count", 0)
        state.setdefault("last_earn_error", "")
        state.setdefault("last_earn_error_at", None)
        state.setdefault("last_earn_finished_at", None)
    return state


def _ensure_all_bucket_states():
    for exchange, account, market_type in _iter_position_buckets():
        _ensure_bucket_state(exchange, account, market_type)


def is_bucket_activation_enabled(exchange: str, account: str, market_type: str) -> bool:
    state = _ensure_bucket_state(exchange, account, market_type)
    return bool(state.get("activation_enabled", False))


def get_saved_spot_avg_price(exchange: str, account: str, symbol: str) -> Optional[float]:
    storage_key = _spot_avg_price_storage_key(exchange, account, symbol)
    if not storage_key:
        return None
    return POSITION_SPOT_AVG_PRICES.get(storage_key)


def set_saved_spot_avg_price(exchange: str, account: str, symbol: str, avg_price: Any) -> Dict[str, Any]:
    normalized_exchange = str(exchange or "").strip().lower()
    normalized_account = str(account or "").strip()
    normalized_symbol = str(symbol or "").strip().upper()
    storage_key = _spot_avg_price_storage_key(normalized_exchange, normalized_account, normalized_symbol)
    if not storage_key:
        raise ValueError(fi18n("ui.backend.text.position_spot_avg_price_identity_missing"))
    clear_value = avg_price is None or avg_price == ""
    normalized_avg_price = None if clear_value else _normalize_spot_avg_price_value(avg_price)
    with POSITION_SPOT_AVG_PRICES_LOCK:
        previous_value = POSITION_SPOT_AVG_PRICES.get(storage_key)
        changed = False
        if clear_value:
            if storage_key in POSITION_SPOT_AVG_PRICES:
                del POSITION_SPOT_AVG_PRICES[storage_key]
                changed = True
        else:
            changed = previous_value is None or abs(previous_value - normalized_avg_price) > 1e-12
            POSITION_SPOT_AVG_PRICES[storage_key] = normalized_avg_price
        _write_spot_avg_prices()
    if changed:
        dlog(
            "POSITION",
            " | ".join(
                [
                    log_message('main_modules_module_position.set_saved_spot_avg_price_05'),
                    log_message(
                        'main_modules_module_position.set_saved_spot_avg_price_04',
                        f"{normalized_exchange}",
                        f"{normalized_account}",
                    ),
                    log_message('main_modules_module_position.set_saved_spot_avg_price_03'),
                    log_message('main_modules_module_position.set_saved_spot_avg_price_02', f"{normalized_symbol}"),
                    log_message(
                        'main_modules_module_position.set_saved_spot_avg_price_01',
                        f"{_format_spot_avg_price_log_value(previous_value)}",
                        f"{_format_spot_avg_price_log_value(normalized_avg_price)}",
                    ),
                ]
            ),
        )
    return {
        "exchange": normalized_exchange,
        "account": normalized_account,
        "symbol": normalized_symbol,
        "avg_price": normalized_avg_price,
        "previous_avg_price": previous_value,
        "changed": changed,
    }


def get_refresh_interval_minutes() -> int:
    interval_seconds = int(POSITION_REFRESH_INTERVAL_SECONDS or 0)
    interval_seconds = max(POSITION_REFRESH_INTERVAL_MIN_SECONDS, interval_seconds)
    return max(1, interval_seconds // 60)


def get_aggregation_degree() -> str:
    return _normalize_aggregation_degree(POSITION_AGGREGATION_DEGREE)


def set_refresh_interval_minutes(minutes: int) -> int:
    global POSITION_REFRESH_INTERVAL_SECONDS

    try:
        value = int(minutes)
    except Exception as exc:
        raise ValueError(fi18n("ui.backend.text.position_refresh_interval_must_be_positive_integer_minutes")) from exc

    if value < 1:
        raise ValueError(fi18n("ui.backend.text.position_refresh_interval_min_one_minute"))

    next_seconds = value * 60
    if next_seconds > POSITION_REFRESH_INTERVAL_MAX_SECONDS:
        raise ValueError(fi18n("ui.backend.text.position_refresh_interval_max_1440_minutes"))

    POSITION_REFRESH_INTERVAL_SECONDS = _normalize_refresh_interval_seconds(next_seconds)
    _write_runtime_settings()
    current_minutes = get_refresh_interval_minutes()
    dlog("SETTINGS", log_message('main_modules_module_position.set_refresh_interval_minutes_01', f"{current_minutes}"))
    return current_minutes


def set_aggregation_degree(value: Any) -> str:
    global POSITION_AGGREGATION_DEGREE

    normalized = str(value or "").strip().lower()
    if normalized not in POSITION_AGGREGATION_DEGREE_VALUES:
        raise ValueError(fi18n("ui.backend.text.position_aggregation_degree_invalid"))

    POSITION_AGGREGATION_DEGREE = normalized
    _write_runtime_settings()
    dlog("SETTINGS", log_message('main_modules_module_position.set_aggregation_degree_01', f"{normalized}"))
    return get_aggregation_degree()


def _set_adapter_log_context(adapter: Any, *, scene: str, mode: str, symbol: str = "", side: str = ""):
    setter = getattr(adapter, "set_position_log_context", None)
    if callable(setter):
        setter(scene=scene, mode=mode, symbol=symbol, side=side)


def _decorate_cache_entries(raw_data: Optional[Dict[str, Any]], updated_at: str, scene: str) -> Dict[str, Dict[str, Any]]:
    if not isinstance(raw_data, dict):
        return {}

    scene_text = normalize_runtime_scene(scene)
    decorated = {}
    for key, row in raw_data.items():
        if not isinstance(row, dict):
            continue
        entry = dict(row)
        entry["_updated_at"] = updated_at
        entry["_updated_scene"] = scene_text
        decorated[str(key)] = entry
    return decorated


def publish_external_position_snapshot(exchange, account, market_type, rows, *, scene):
    """发布外部操作已成功获取的完整持仓快照，不改变分区的自动更新开关。"""
    cache_key = build_position_cache_bucket_key(exchange, account, market_type)
    state = _ensure_bucket_state(exchange, account, market_type)
    finished_iso = _now_iso()
    POSITION_CACHE[cache_key] = _decorate_cache_entries(rows, finished_iso, scene)
    state.update(
        refresh_status="IDLE",
        last_refresh_scene=scene,
        last_refresh_finished_at=finished_iso,
        last_position_count=len(rows),
        last_error="",
        last_error_at=None,
    )
    dlog("POSITION", log_message(
        'main_modules_module_position.publish_external_position_snapshot_01',
        f"{exchange}",
        f"{account}",
        f"{market_type}",
        f"{len(rows)}",
        f"{scene}",
    ))


def _clear_bucket_cache(cache_key: str, state: Dict[str, Any]):
    if cache_key in POSITION_CACHE:
        POSITION_CACHE.pop(cache_key, None)
    state["refresh_status"] = "IDLE"
    state["refresh_in_flight"] = False
    state["last_refresh_scene"] = ""
    state["last_refresh_started_at"] = None
    state["last_refresh_finished_at"] = None
    state["last_refresh_cost_ms"] = 0
    state["last_position_count"] = 0
    state["position_data_cache"] = {}
    state["asset_balances"] = []
    state["balance_refresh_status"] = "IDLE"
    state["last_balance_count"] = 0
    state["last_balance_error"] = ""
    state["last_balance_error_at"] = None
    state["last_balance_finished_at"] = None
    state["earn_positions"] = []
    state["earn_refresh_status"] = "IDLE"
    state["last_earn_count"] = 0
    state["last_earn_error"] = ""
    state["last_earn_error_at"] = None
    state["last_earn_finished_at"] = None
    state["last_target_position_key"] = ""
    state["last_target_position_updated_at"] = None
    state["last_target_position_scene"] = ""


def mark_target_position_scene(
    exchange: str,
    account: str,
    market_type: str,
    position_key: str,
    updated_at: str,
    scene: str,
):
    state = _ensure_bucket_state(exchange, account, market_type)
    state["last_target_position_key"] = str(position_key or "").strip()
    state["last_target_position_updated_at"] = str(updated_at or "").strip() or None
    state["last_target_position_scene"] = normalize_runtime_scene(scene)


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
    adapter = CACHED_ADAPTERS.get(cache_key)
    if not adapter:
        state["client_status"] = "DISCONNECTED"
        state["client_connected"] = False
        return

    close_error = ""
    try:
        await adapter.close_client()
    except Exception as exc:
        close_error = str(exc)
    finally:
        if cache_key in CACHED_ADAPTERS:
            del CACHED_ADAPTERS[cache_key]

    state["client_status"] = "DISCONNECTED"
    state["client_connected"] = False
    state["client_last_scene"] = scene
    state["client_last_disconnected_at"] = _now_iso()
    if close_error:
        state["last_error"] = close_error
        state["last_error_at"] = state["client_last_disconnected_at"]

    position_log(
        log_message('main_modules_module_position.disconnect_bucket_adapter_01'),
        exchange,
        account,
        market_type,
        scene=scene,
        error=close_error,
    )


def store_account_asset_balances(exchange, account, rows, *, updated_at, asset=None):
    """将本次查询覆盖的余额同步给两个展示分区，不改动其他数据。"""
    for market_type in ("SPOT", "FUTURES"):
        state = _ensure_bucket_state(exchange, account, market_type)
        fresh_rows = [dict(row) for row in rows]
        if asset is not None:
            fresh_rows = [
                dict(row) for row in state["asset_balances"]
                if str(row.get("asset") or "").upper() != asset
            ] + fresh_rows
        patch = {"asset_balances": fresh_rows, "last_balance_count": len(fresh_rows)}
        if asset is None:
            patch.update(
                balance_refresh_status="IDLE",
                last_balance_error="",
                last_balance_error_at=None,
                last_balance_finished_at=updated_at,
            )
        state.update(patch)


async def _update_account_cache_inner(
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
    cache_key = build_position_cache_bucket_key(exchange, account, market_type)
    if not cache_key:
        return

    state = _ensure_bucket_state(exchange, account, market_type)
    if get_system_shutdown_flag():
        return

    if not state.get("activation_enabled", False):
        if not is_manual_reconnect_scene(scene):
            return
        state["activation_enabled"] = True
        _set_saved_bucket_activation_enabled(cache_key, True)

    adapter = CACHED_ADAPTERS.get(cache_key)
    if reconnect and adapter:
        state["client_status"] = "RECONNECTING"
        await _disconnect_bucket_adapter(
            exchange,
            account,
            market_type,
            cache_key,
            state,
            scene=scene,
        )
        adapter = None

    if adapter is None:
        state["client_status"] = "RECONNECTING" if reconnect else "CONNECTING"
        state["client_connected"] = False
        state["client_last_scene"] = scene
        try:
            adapter = await get_exchange_adapter(exchange, account, market_type=market_type)
            await adapter.init_client()
            CACHED_ADAPTERS[cache_key] = adapter
            state["client_status"] = "CONNECTED"
            state["client_connected"] = True
            state["client_last_scene"] = scene
            state["client_last_connected_at"] = _now_iso()
            position_log(log_message('main_modules_module_position.refresh_spot_earn_positions_inner_04'), exchange, account, market_type, scene=scene)
        except Exception as exc:
            state["client_status"] = "ERROR"
            state["client_connected"] = False
            state["client_last_scene"] = scene
            state["last_error"] = str(exc)
            state["last_error_at"] = _now_iso()
            position_log(
                log_message('main_modules_module_position.refresh_spot_earn_positions_inner_03'),
                exchange,
                account,
                market_type,
                scene=scene,
                error=str(exc),
            )
            return

    started_at = datetime.now(timezone.utc)
    state["refresh_status"] = "REFRESHING"
    state["refresh_in_flight"] = True
    state["last_refresh_scene"] = scene
    state["last_refresh_started_at"] = started_at.isoformat().replace("+00:00", "Z")

    try:
        _set_adapter_log_context(adapter, scene=scene, mode="full")
        fresh_data = await adapter.fetch_all_positions_cache()
        finished_at = datetime.now(timezone.utc)
        finished_iso = finished_at.isoformat().replace("+00:00", "Z")
        decorated = _decorate_cache_entries(fresh_data, finished_iso, scene)
        POSITION_CACHE[cache_key] = decorated
        separate_position_data = None
        if adapter.position_data_uses_separate_cache:
            separate_position_data = await adapter.fetch_position_data_cache()
        if separate_position_data is not None:
            state["position_data_cache"] = _decorate_cache_entries(separate_position_data, finished_iso, scene)
        state["refresh_status"] = "IDLE"
        state["refresh_in_flight"] = False
        state["last_refresh_finished_at"] = finished_iso
        state["last_refresh_cost_ms"] = int((finished_at - started_at).total_seconds() * 1000)
        state["last_position_count"] = len(separate_position_data) if separate_position_data is not None else len(decorated)
        state["last_error"] = ""
        state["last_error_at"] = None
        state["client_status"] = "CONNECTED"
        state["client_connected"] = True
        if market_type in {"SPOT", "FUTURES"} and exchange in POSITION_BALANCE_ACCOUNT_CONFIG:
            state["balance_refresh_status"] = "REFRESHING"
            try:
                asset_balances = await fetch_bucket_account_asset_balances(
                    exchange,
                    account,
                    market_type,
                    adapter,
                    get_adapter=get_exchange_adapter,
                    updated_at=finished_iso,
                    scene=scene,
                )
                store_account_asset_balances(
                    exchange, account, asset_balances, updated_at=finished_iso,
                )
            except Exception as balance_exc:
                state["asset_balances"] = []
                state["last_balance_count"] = 0
                state["balance_refresh_status"] = "ERROR"
                state["last_balance_error"] = str(balance_exc)
                state["last_balance_error_at"] = finished_iso
                state["last_balance_finished_at"] = finished_iso
                position_log(
                    log_message('main_modules_module_position.update_account_cache_inner_02'),
                    exchange,
                    account,
                    market_type,
                    scene=scene,
                    error=str(balance_exc),
                )
        if market_type == "SPOT":
            state["earn_refresh_status"] = "REFRESHING"
            try:
                earn_positions = await fetch_spot_earn_positions(
                    exchange,
                    account,
                    adapter,
                    updated_at=finished_iso,
                    scene=scene,
                )
                state["earn_positions"] = earn_positions
                state["last_earn_count"] = len(earn_positions)
                state["earn_refresh_status"] = "IDLE"
                state["last_earn_error"] = ""
                state["last_earn_error_at"] = None
                state["last_earn_finished_at"] = finished_iso
            except Exception as earn_exc:
                state["earn_positions"] = []
                state["last_earn_count"] = 0
                state["earn_refresh_status"] = "ERROR"
                state["last_earn_error"] = str(earn_exc)
                state["last_earn_error_at"] = finished_iso
                state["last_earn_finished_at"] = finished_iso
                position_log(
                    log_message('main_modules_module_position.refresh_spot_earn_positions_inner_01'),
                    exchange,
                    account,
                    market_type,
                    scene=scene,
                    error=str(earn_exc),
                )
    except Exception as exc:
        finished_at = datetime.now(timezone.utc)
        finished_iso = finished_at.isoformat().replace("+00:00", "Z")
        state["refresh_status"] = "ERROR"
        state["refresh_in_flight"] = False
        state["last_refresh_finished_at"] = finished_iso
        state["last_refresh_cost_ms"] = int((finished_at - started_at).total_seconds() * 1000)
        state["last_error"] = str(exc)
        state["last_error_at"] = finished_iso
        position_log(
            log_message('main_modules_module_position.update_account_cache_inner_01'),
            exchange,
            account,
            market_type,
            scene=scene,
            error=str(exc),
        )


def _update_account_cache_sync(
    exchange: str,
    account: str,
    market_type: str,
    *,
    scene: str = SCENE_TASK_END_REFRESH,
    reconnect: bool = False,
):
    scene = normalize_runtime_scene(scene, default=SCENE_TASK_END_REFRESH)
    cache_key = build_position_cache_bucket_key(exchange, account, market_type)
    if not cache_key:
        return

    with _bucket_lock(cache_key):
        with _refresh_semaphore():
            asyncio.run(
                _update_account_cache_inner(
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
        _update_account_cache_sync,
        exchange,
        account,
        market_type,
        scene=scene,
        reconnect=reconnect,
    )


async def _refresh_spot_earn_positions_inner(
    exchange: str,
    account: str,
    *,
    scene: str = SCENE_EARN_REDEEM_REFRESH,
):
    scene = normalize_runtime_scene(scene, default=SCENE_EARN_REDEEM_REFRESH)
    if get_system_shutdown_flag():
        return

    exchange = str(exchange or "").strip().lower()
    account = str(account or "").strip()
    market_type = "SPOT"
    cache_key = build_position_cache_bucket_key(exchange, account, market_type)
    if not cache_key:
        return

    state = _ensure_bucket_state(exchange, account, market_type)
    if not state.get("activation_enabled", False):
        return

    adapter = CACHED_ADAPTERS.get(cache_key)
    if adapter is None:
        state["client_status"] = "CONNECTING"
        state["client_connected"] = False
        state["client_last_scene"] = scene
        try:
            adapter = await get_exchange_adapter(exchange, account, market_type=market_type)
            await adapter.init_client()
            CACHED_ADAPTERS[cache_key] = adapter
            state["client_status"] = "CONNECTED"
            state["client_connected"] = True
            state["client_last_scene"] = scene
            state["client_last_connected_at"] = _now_iso()
            position_log(log_message('main_modules_module_position.refresh_spot_earn_positions_inner_04'), exchange, account, market_type, scene=scene)
        except Exception as exc:
            finished_iso = _now_iso()
            state["client_status"] = "ERROR"
            state["client_connected"] = False
            state["client_last_scene"] = scene
            state["earn_refresh_status"] = "ERROR"
            state["last_earn_error"] = str(exc)
            state["last_earn_error_at"] = finished_iso
            state["last_earn_finished_at"] = finished_iso
            state["last_error"] = str(exc)
            state["last_error_at"] = finished_iso
            position_log(
                log_message('main_modules_module_position.refresh_spot_earn_positions_inner_03'),
                exchange,
                account,
                market_type,
                scene=scene,
                error=str(exc),
            )
            return

    state["earn_refresh_status"] = "REFRESHING"
    try:
        finished_iso = _now_iso()
        earn_positions = await fetch_spot_earn_positions(
            exchange,
            account,
            adapter,
            updated_at=finished_iso,
            scene=scene,
        )
        state["earn_positions"] = earn_positions
        state["last_earn_count"] = len(earn_positions)
        state["earn_refresh_status"] = "IDLE"
        state["last_earn_error"] = ""
        state["last_earn_error_at"] = None
        state["last_earn_finished_at"] = finished_iso
        state["last_error"] = ""
        state["last_error_at"] = None
        state["client_status"] = "CONNECTED"
        state["client_connected"] = True
        state["client_last_scene"] = scene
        position_log(
            log_message('main_modules_module_position.refresh_spot_earn_positions_inner_02'),
            exchange,
            account,
            market_type,
            scene=scene,
        )
    except Exception as exc:
        finished_iso = _now_iso()
        state["last_earn_count"] = len(state.get("earn_positions") or [])
        state["earn_refresh_status"] = "ERROR"
        state["last_earn_error"] = str(exc)
        state["last_earn_error_at"] = finished_iso
        state["last_earn_finished_at"] = finished_iso
        position_log(
            log_message('main_modules_module_position.refresh_spot_earn_positions_inner_01'),
            exchange,
            account,
            market_type,
            scene=scene,
            error=str(exc),
        )


def _refresh_spot_earn_positions_sync(
    exchange: str,
    account: str,
    *,
    scene: str = SCENE_EARN_REDEEM_REFRESH,
):
    scene = normalize_runtime_scene(scene, default=SCENE_EARN_REDEEM_REFRESH)
    cache_key = build_position_cache_bucket_key(exchange, account, "SPOT")
    if not cache_key:
        return

    with _bucket_lock(cache_key):
        with _refresh_semaphore():
            asyncio.run(
                _refresh_spot_earn_positions_inner(
                    exchange,
                    account,
                    scene=scene,
                )
            )


async def refresh_spot_earn_positions(
    exchange: str,
    account: str,
    *,
    scene: str = SCENE_EARN_REDEEM_REFRESH,
):
    scene = normalize_runtime_scene(scene, default=SCENE_EARN_REDEEM_REFRESH)
    return await asyncio.to_thread(
        _refresh_spot_earn_positions_sync,
        exchange,
        account,
        scene=scene,
    )


def schedule_refresh_spot_earn_positions(
    exchange: str,
    account: str,
    *,
    scene: str = SCENE_EARN_REDEEM_REFRESH,
) -> str:
    scene = normalize_runtime_scene(scene, default=SCENE_EARN_REDEEM_REFRESH)
    exchange = str(exchange or "").strip().lower()
    account = str(account or "").strip()
    market_type = "SPOT"
    cache_key = build_position_cache_bucket_key(exchange, account, market_type)
    if not cache_key:
        return "invalid"

    state = _ensure_bucket_state(exchange, account, market_type)
    if not state.get("activation_enabled", False):
        return "disabled"

    running_task = POSITION_BUCKET_TASKS.get(cache_key)
    if running_task and not running_task.done():
        return "busy"

    state["earn_refresh_status"] = "REFRESHING"
    state["client_last_scene"] = scene
    if cache_key not in CACHED_ADAPTERS:
        state["client_status"] = "CONNECTING"
        state["client_connected"] = False

    task = asyncio.create_task(
        refresh_spot_earn_positions(
            exchange,
            account,
            scene=scene,
        )
    )
    POSITION_BUCKET_TASKS[cache_key] = task

    def _cleanup(done_task: asyncio.Task):
        current = POSITION_BUCKET_TASKS.get(cache_key)
        if current is done_task:
            POSITION_BUCKET_TASKS.pop(cache_key, None)
        try:
            done_task.result()
        except asyncio.CancelledError:
            pass
        except Exception:
            pass

    task.add_done_callback(_cleanup)
    return "scheduled"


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
    cache_key = build_position_cache_bucket_key(exchange, account, market_type)
    if not cache_key:
        return "invalid"

    state = _ensure_bucket_state(exchange, account, market_type)
    if is_manual_reconnect_scene(scene):
        state["activation_enabled"] = True
        _set_saved_bucket_activation_enabled(cache_key, True)
    elif not state.get("activation_enabled", False):
        return "disabled"

    running_task = POSITION_BUCKET_TASKS.get(cache_key)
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
    POSITION_BUCKET_TASKS[cache_key] = task

    def _cleanup(done_task: asyncio.Task):
        current = POSITION_BUCKET_TASKS.get(cache_key)
        if current is done_task:
            POSITION_BUCKET_TASKS.pop(cache_key, None)
        try:
            done_task.result()
        except asyncio.CancelledError:
            pass
        except Exception:
            pass

    task.add_done_callback(_cleanup)
    return "scheduled"


def schedule_all_position_buckets(*, scene: str, reconnect: bool = False) -> int:
    _ensure_all_bucket_states()
    scheduled = 0
    for exchange, account, market_type in _iter_position_buckets():
        result = schedule_update_account_cache(
            exchange,
            account,
            market_type,
            scene=scene,
            reconnect=reconnect,
        )
        if result == "scheduled":
            scheduled += 1
    return scheduled


async def background_cache_loop():
    schedule_all_position_buckets(scene=SCENE_STARTUP_INITIALIZATION, reconnect=False)
    loop = asyncio.get_running_loop()
    last_refresh_at = loop.time()

    while not get_system_shutdown_flag():
        if get_system_shutdown_flag():
            break
        await asyncio.sleep(1)
        interval_seconds = max(
            POSITION_REFRESH_INTERVAL_MIN_SECONDS,
            int(POSITION_REFRESH_INTERVAL_SECONDS or POSITION_REFRESH_INTERVAL_MIN_SECONDS),
        )
        if loop.time() - last_refresh_at < interval_seconds:
            continue
        schedule_all_position_buckets(scene=SCENE_SCHEDULED_REFRESH, reconnect=False)
        last_refresh_at = loop.time()


def _parse_position_item(position_key: str, row: Dict[str, Any]) -> Dict[str, Any]:
    market_part, _, raw_core = str(position_key or "").partition("|")
    dex_type = ""
    core = raw_core
    if ":" in core:
        dex_type, core = core.split(":", 1)

    symbol = core
    quote_currency = ""
    if "_" in core:
        symbol, quote_currency = core.split("_", 1)

    display_symbol = symbol
    if quote_currency:
        display_symbol = f"{symbol}/{quote_currency}"
    if dex_type:
        display_symbol = f"{display_symbol} [{dex_type}]"

    market_type = str(market_part or "").strip().upper()
    item = {
        "position_key": str(position_key or ""),
        "market_type": market_type,
        "symbol": str(symbol or "").strip().upper(),
        "quote_currency": str(quote_currency or "").strip().upper(),
        "hyperliquid_dex_type": str(dex_type or "").strip().lower(),
        "display_symbol": display_symbol,
        "long": float(row.get("long", 0.0) or 0.0),
        "short": float(row.get("short", 0.0) or 0.0),
        "updated_at": row.get("_updated_at"),
        "updated_scene": normalize_runtime_scene(row.get("_updated_scene")),
    }
    if market_type != "SPOT":
        if "margin_modes" in row:
            item["margin_modes"] = row["margin_modes"]
        item["long_entry"] = float(row.get("long_entry", 0.0) or 0.0)
        item["short_entry"] = float(row.get("short_entry", 0.0) or 0.0)
        item["long_margin"] = _read_optional_float(row.get("long_margin"))
        item["short_margin"] = _read_optional_float(row.get("short_margin"))
    return item


def _read_optional_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        numeric = float(value)
    except Exception:
        return None
    return numeric


def _is_binance_earn_spot_symbol(exchange: str, is_demo_account: bool, symbol: Any) -> bool:
    normalized_symbol = str(symbol or "").strip().upper()
    return (
        str(exchange or "").strip().lower() == "binance"
        and not bool(is_demo_account)
        and normalized_symbol.startswith("LD")
        and normalized_symbol != "LDO"
    )


def _is_hyperliquid_outcome_spot_symbol(exchange: str, symbol: Any) -> bool:
    if str(exchange or "").strip().lower() not in {"hyperliquid", "hl"}:
        return False
    text = str(symbol or "").strip()
    return len(text) > 1 and text.startswith(HYPERLIQUID_OUTCOME_SPOT_SYMBOL_PREFIXES) and text[1:].isdigit()


def _canonical_pm_runtime_account_id(item: Dict[str, Any]) -> str:
    exchange = str(item.get("exchange") or "").strip().lower()
    account = str(item.get("account") or "").strip()
    account_id = str(item.get("account_id") or "").strip()
    if not account and "/" in account_id:
        account = account_id.split("/", 1)[1].strip()
    return f"{exchange}/{account}" if exchange and account else account_id


def _attach_pm_runtime_item(
    account_map: Dict[str, Dict[str, Any]],
    items: list[Dict[str, Any]],
    pm_item: Dict[str, Any],
) -> None:
    exchange = str(pm_item.get("exchange") or "").strip().lower()
    if exchange == "polymarket":
        items.append(pm_item)
        return

    account_id = _canonical_pm_runtime_account_id(pm_item)
    if not account_id:
        return
    account = str(pm_item.get("account") or "").strip()
    account_desc = str(pm_item.get("account_desc") or "").strip()
    account_item = account_map.get(account_id)
    if account_item is None:
        account_item = {
            **pm_item,
            "account_id": account_id,
            "exchange": exchange,
            "account": account or (account_id.split("/", 1)[1] if "/" in account_id else account_id),
            "account_desc": account_desc,
            "markets": {},
        }
        account_map[account_id] = account_item
        items.append(account_item)

    pm_bucket = (pm_item.get("markets") or {}).get("PM")
    if isinstance(pm_bucket, dict):
        account_item.setdefault("markets", {})["PM"] = {
            **pm_bucket,
            "account_id": account_id,
            "exchange": exchange,
            "account": account_item.get("account"),
            "market_type": "PM",
        }


def build_bucket_runtime_snapshot(exchange: str, account: str, market_type: str) -> Dict[str, Any]:
    exchange = str(exchange or "").strip().lower()
    account = str(account or "").strip()
    market_type = _normalize_market_type_label(market_type)
    cache_key = build_position_cache_bucket_key(exchange, account, market_type)
    state = _ensure_bucket_state(exchange, account, market_type)
    cache_rows = POSITION_CACHE.get(cache_key, {}) if cache_key else {}
    adapter = CACHED_ADAPTERS.get(cache_key)
    separate_position_data = bool(adapter and adapter.position_data_uses_separate_cache)
    if separate_position_data:
        cache_rows = state["position_data_cache"]
    account_details = (API_KEYS or {}).get(exchange, {}).get(account, {})
    is_demo_account = bool(account_details.get("local_account_is_demo", False)) if isinstance(account_details, dict) else False

    positions = []
    fallback_scene = normalize_runtime_scene(state.get("last_refresh_scene") or state.get("client_last_scene"))
    target_scene_key = str(state.get("last_target_position_key") or "").strip()
    target_scene_updated_at = str(state.get("last_target_position_updated_at") or "").strip()
    target_scene_text = normalize_runtime_scene(state.get("last_target_position_scene"))
    if isinstance(cache_rows, dict):
        for key, row in cache_rows.items():
            if not isinstance(row, dict):
                continue
            row_data = dict(row)
            if (
                target_scene_key
                and target_scene_text
                and str(key or "").strip() == target_scene_key
                and str(row_data.get("_updated_at") or "").strip() == target_scene_updated_at
            ):
                row_data["_updated_scene"] = target_scene_text
            elif not str(row_data.get("_updated_scene") or "").strip() and fallback_scene:
                row_data["_updated_scene"] = fallback_scene
            item = _parse_position_item(key, row_data)
            if market_type == "SPOT" and _is_binance_earn_spot_symbol(exchange, is_demo_account, item.get("symbol")):
                continue
            if market_type == "SPOT" and _is_hyperliquid_outcome_spot_symbol(exchange, item.get("symbol")):
                continue
            if market_type == "SPOT":
                saved_avg_price = get_saved_spot_avg_price(exchange, account, item.get("symbol"))
                item["avg_price"] = saved_avg_price
                item["long_entry"] = float(saved_avg_price) if saved_avg_price is not None else None
                item["short_entry"] = None
            positions.append(item)
    positions.sort(key=lambda item: (item["symbol"], item["quote_currency"], item["hyperliquid_dex_type"]))

    trading_positions = []
    if separate_position_data:
        for key, row in POSITION_CACHE.get(cache_key, {}).items():
            item = _parse_position_item(key, row)
            saved_avg_price = get_saved_spot_avg_price(exchange, account, item["symbol"])
            item["avg_price"] = saved_avg_price
            item["long_entry"] = saved_avg_price
            item["short_entry"] = None
            trading_positions.append(item)

    running_task = POSITION_BUCKET_TASKS.get(cache_key)
    is_busy = bool(running_task and not running_task.done())
    asset_balances = [
        {**row, "avg_price": get_saved_spot_avg_price(exchange, account, row.get("asset"))}
        for row in state.get("asset_balances", [])
    ]

    return {
        "bucket_key": cache_key,
        "exchange": exchange,
        "account": account,
        "market_type": market_type,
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
        "last_position_count": int(state.get("last_position_count", 0) or 0),
        "position_data_uses_separate_cache": separate_position_data,
        "trading_positions": trading_positions,
        "asset_balances": asset_balances,
        "last_balance_count": int(state.get("last_balance_count", 0) or 0),
        "balance_refresh_status": state.get("balance_refresh_status", "IDLE"),
        "last_balance_error": state.get("last_balance_error", ""),
        "last_balance_error_at": state.get("last_balance_error_at"),
        "last_balance_finished_at": state.get("last_balance_finished_at"),
        "earn_positions": state.get("earn_positions") if isinstance(state.get("earn_positions"), list) else [],
        "last_earn_count": int(state.get("last_earn_count", 0) or 0),
        "earn_refresh_status": state.get("earn_refresh_status", "IDLE"),
        "last_earn_error": state.get("last_earn_error", ""),
        "last_earn_error_at": state.get("last_earn_error_at"),
        "last_earn_finished_at": state.get("last_earn_finished_at"),
        "last_error": state.get("last_error", ""),
        "last_error_at": state.get("last_error_at"),
        "is_busy": is_busy,
        "positions": positions,
    }


def build_runtime_summary() -> Dict[str, Any]:
    _ensure_all_bucket_states()
    items = []
    account_map: Dict[str, Dict[str, Any]] = {}
    for exchange, accounts in (API_KEYS or {}).items():
        exchange_text = str(exchange or "").strip().lower()
        if _is_prediction_market_exchange(exchange_text) or not isinstance(accounts, dict):
            continue
        for account_name, details in accounts.items():
            account_text = str(account_name or "").strip()
            desc = details.get("desc") if isinstance(details, dict) else ""
            account_item = {
                "account_id": f"{exchange_text}/{account_text}",
                "exchange": exchange_text,
                "account": account_text,
                "account_desc": str(desc or "").strip(),
                "local_account_is_demo": bool(details.get("local_account_is_demo", False))
                if isinstance(details, dict)
                else False,
                "markets": {},
            }
            for market_type in SUPPORTED_MARKET_TYPES:
                account_item["markets"][market_type] = build_bucket_runtime_snapshot(
                    exchange_text,
                    account_text,
                    market_type,
                )
            account_map[account_item["account_id"]] = account_item
            items.append(account_item)

    try:
        from main_modules import module_prediction_market_runtime

        pm_summary = module_prediction_market_runtime.build_prediction_market_runtime_summary()
        for item in pm_summary.get("items") or []:
            if isinstance(item, dict):
                _attach_pm_runtime_item(account_map, items, item)
    except Exception:
        pass

    items.sort(key=lambda item: (item["exchange"], item["account"]))
    return {
        "updated_at": _now_iso(),
        "refresh_interval_minutes": get_refresh_interval_minutes(),
        "aggregation_degree": get_aggregation_degree(),
        "items": items,
    }


def build_settings_response() -> Dict[str, Any]:
    return {
        "refresh_interval_minutes": get_refresh_interval_minutes(),
        "aggregation_degree": get_aggregation_degree(),
    }


async def close_all_cached_clients(*, scene: str = fi18n('ui.backend.text.lifecycle_shutdown_event_003')):
    for exchange, account, market_type in _iter_position_buckets():
        cache_key = build_position_cache_bucket_key(exchange, account, market_type)
        state = _ensure_bucket_state(exchange, account, market_type)
        if cache_key in CACHED_ADAPTERS:
            await _disconnect_bucket_adapter(
                exchange,
                account,
                market_type,
                cache_key,
                state,
                scene=scene,
            )


def _disconnect_bucket_client_sync(exchange: str, account: str, market_type: str, *, scene: str = SCENE_MANUAL_DISCONNECT):
    scene = normalize_runtime_scene(scene, default=SCENE_MANUAL_DISCONNECT)
    exchange = str(exchange or "").strip().lower()
    account = str(account or "").strip()
    market_type = _normalize_market_type_label(market_type)
    cache_key = build_position_cache_bucket_key(exchange, account, market_type)
    if not cache_key:
        return {"status": "invalid"}

    running_task = POSITION_BUCKET_TASKS.get(cache_key)
    if running_task and not running_task.done():
        return {"status": "busy"}

    state = _ensure_bucket_state(exchange, account, market_type)
    with _bucket_lock(cache_key):
        state["activation_enabled"] = False
        _set_saved_bucket_activation_enabled(cache_key, False)
        if cache_key not in CACHED_ADAPTERS:
            _clear_bucket_cache(cache_key, state)
            state["client_status"] = "DISCONNECTED"
            state["client_connected"] = False
            state["client_last_scene"] = scene
            return {"status": "disconnected"}
        asyncio.run(
            _disconnect_bucket_adapter(
                exchange,
                account,
                market_type,
                cache_key,
                state,
                scene=scene,
            )
        )
        _clear_bucket_cache(cache_key, state)
    return {"status": "disconnected"}


_load_runtime_settings()
_load_spot_avg_prices()


async def disconnect_bucket_client(
    exchange: str,
    account: str,
    market_type: str,
    *,
    scene: str = SCENE_MANUAL_DISCONNECT,
):
    scene = normalize_runtime_scene(scene, default=SCENE_MANUAL_DISCONNECT)
    return await asyncio.to_thread(
        _disconnect_bucket_client_sync,
        exchange,
        account,
        market_type,
        scene=scene,
    )
