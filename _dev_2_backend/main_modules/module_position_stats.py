"""Authoritative backend holdings statistics for the asset overview."""

from main_app.log_text import log_message
import asyncio
import json
import re
import time
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any, Dict, Iterable, List, Optional

from exchanges.core.symbol_input import build_exchange_symbol_input
from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules import module_api_accounts, module_market, module_position
from main_modules.position_stats_equity_store import EquitySnapshotStore
from main_modules.runtime_scene import (
    SCENE_POSITION_STATS_AUTO_QUERY,
    SCENE_POSITION_STATS_MANUAL_REFRESH,
)
from main_modules.position_stats_fiat_value import (
    POSITION_STATS_FIAT_VALUE_SYMBOLS,
    POSITION_STATS_MAINSTREAM_STABLECOIN_SYMBOLS as MAINSTREAM_STABLECOIN_SYMBOLS,
    POSITION_STATS_VALUE_SYMBOL_QUOTE_SUFFIXES,
    component_fiat_route_price_key as _component_fiat_route_price_key,
    custom_binding_fiat_route_owner_key as _custom_binding_fiat_route_owner_key,
    custom_binding_fiat_route_price_key as _custom_binding_fiat_route_price_key,
    fiat_exposure_unit_price as _fiat_exposure_unit_price,
    fiat_route_owner_key as _fiat_route_owner_key,
    fiat_route_pairs as _fiat_route_pairs,
    fiat_value_route as _fiat_value_route,
    is_position_stats_fiat_symbol as _is_position_stats_fiat_symbol,
    position_stats_spot_symbol_input as _position_stats_spot_symbol_input,
    position_stats_value_unit_symbols_for_scope,
)
from main_modules.position_stats_total_equity import calculate_position_stats_total_equity

SOURCE_KIND_RUNTIME = "runtime"
SOURCE_KIND_CUSTOM = "custom"
ASSET_CLASS_CRYPTO = "CRYPTO"
ASSET_CLASS_TRADFI = "TRADFI"
ASSET_CLASS_PREDICTION_MARKET = "PREDICTION_MARKET"
MARKET_TAG_SPOT = "SPOT"
MARKET_TAG_PERP = "PERP"
MARKET_TAG_PRED = "PRED"
MARKET_TAG_PM = "PredictionMarket"
DIRECTION_LONG = "LONG"
DIRECTION_SHORT = "SHORT"
DIRECTION_YES = "YES"
DIRECTION_NO = "NO"
AGGREGATION_DEGREES = {"low", "medium", "high", "maximum"}
STABLECOIN_VALUE_SCOPE_USDC = "usdc"
STABLECOIN_VALUE_SCOPE_USDC_USDT = "usdc_usdt"
STABLECOIN_VALUE_SCOPE_MAINSTREAM = "mainstream_stablecoins"
STABLECOIN_VALUE_SCOPES = {
    STABLECOIN_VALUE_SCOPE_USDC,
    STABLECOIN_VALUE_SCOPE_USDC_USDT,
    STABLECOIN_VALUE_SCOPE_MAINSTREAM,
}
STABLECOIN_USDT_FALLBACK_SYMBOLS = MAINSTREAM_STABLECOIN_SYMBOLS - {"USDC", "USDT"}
FRESHNESS_LEVELS = {"A", "B", "C", "D"}
CUSTOM_BINDING_FRESHNESS_LEVELS = {"A", "B", "C"}
FRESHNESS_INTENT = {"A": "THRIFTY", "B": "SAVER", "C": "PRECISION"}
FRESHNESS_POSITION_INTERVAL_SECONDS = {"B": 15 * 60, "C": 5}
ASSET_FILTER_MODE_BLACKLIST = "blacklist"
ASSET_FILTER_MODE_WHITELIST = "whitelist"
ASSET_FILTER_MODES = {ASSET_FILTER_MODE_BLACKLIST, ASSET_FILTER_MODE_WHITELIST}
POSITION_STATS_CUSTOM_SECTION_ID = "__position-stats-custom-section__"
POSITION_STATS_HIDDEN_SMALL_SECTION_ID = "__position-stats-hidden-small-section__"
POSITION_STATS_AGGREGATE_PREFIX = "aggregate"
POSITION_STATS_TEXT_MAX_LENGTH = 32
POSITION_STATS_ASSET_FILTER_SYMBOL_MAX_LENGTH = 128
POSITION_STATS_MANUAL_SCENE = SCENE_POSITION_STATS_MANUAL_REFRESH
POSITION_STATS_AUTO_SCENE = SCENE_POSITION_STATS_AUTO_QUERY
POSITION_STATS_OWNER_PREFIX = "POSITION_STATS"
POSITION_STATS_RUNTIME_SOURCE_LABEL_KEY = "ui.app.text.position_stats_source_runtime"
POSITION_STATS_ORDER_SOURCE_LABEL_KEY = "ui.app.text.position_stats_source_order"
POSITION_STATS_CUSTOM_SOURCE_LABEL_KEY = "ui.app.text.position_stats_source_custom"
POSITION_STATS_BALANCE_TOOLTIP_KEY = "ui.app.text.position_stats_breakdown_perp_balance_tooltip_param0"
POSITION_STATS_OPEN_ORDER_TOOLTIP_KEY = "ui.app.text.position_stats_breakdown_open_order_quote_tooltip_param0"
POSITION_STATS_OPEN_ORDER_QUOTE_FOCUS_KIND = "OPEN_ORDER_QUOTE"
DEFAULT_SPOT_QUOTE = "USDT"
HYPERLIQUID_SPOT_QUOTE = "USDC"
HYPERLIQUID_OUTCOME_RAW_ASSET_OFFSET = 100_000_000
POSITION_STATS_EXPOSURE_UNIT = "USDC"
POSITION_STATS_EXPOSURE_RATE_SYMBOL = "USDC"
POSITION_STATS_EXPOSURE_RATE_QUOTE = "USDT"
POSITION_STATS_VISUAL_METRIC_KEYS = (
    "netAsset",
    "remainingLiquidity",
    "grossExposure",
    "netExposure",
    "leverage",
    "futuresMarginUsed",
    "openOrderFundsUsed",
    "positionCount",
    "pnl",
    "profitLossRatio",
)
POSITION_STATS_VISUAL_METRIC_KEY_SET = set(POSITION_STATS_VISUAL_METRIC_KEYS)
POSITION_STATS_NET_ASSET_LABEL_KEYS = {
    "ui.app.text.position_stats_visual_metric_net_asset",
    "ui.app.text.position_stats_visual_metric_total_equity",
}
POSITION_STATS_VISUAL_SCOPE_ALL = "ALL"
POSITION_STATS_VISUAL_SCOPE_CHECKED = "CHECKED"
POSITION_STATS_VISUAL_SCOPES = {
    POSITION_STATS_VISUAL_SCOPE_ALL,
    POSITION_STATS_VISUAL_SCOPE_CHECKED,
}
POSITION_STATS_DEFAULT_HIDDEN_SMALL_THRESHOLD = 5.0

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
STATE_PATH = DATA_DIR / "position_stats_state.json"
EQUITY_SNAPSHOTS = EquitySnapshotStore(DATA_DIR / "position_stats_equity.sqlite3")
STATE_LOCK = RLock()
EQUITY_SNAPSHOT_CAPTURE_WINDOW_SECONDS = 90

API_KEYS: Dict[str, Any] = {}
POSITION_CACHE: Dict[str, Dict[str, Any]] = {}
FEED: Any = None
PM_FEED: Any = None
get_exchange_adapter = None
get_system_shutdown_flag = lambda: False
is_bucket_activation_enabled = lambda exchange, account, market_type: True
build_pm_runtime_summary = None
build_order_runtime_summary = None


def set_runtime(
    *,
    api_keys: Dict[str, Any],
    position_cache: Dict[str, Dict[str, Any]],
    feed_obj: Any,
    pm_feed_obj: Any = None,
    get_exchange_adapter_cb,
    is_bucket_activation_enabled_cb,
    get_system_shutdown_flag_cb,
    build_pm_runtime_summary_cb=None,
    build_order_runtime_summary_cb=None,
):
    global API_KEYS, POSITION_CACHE, FEED, PM_FEED, get_exchange_adapter
    global is_bucket_activation_enabled, get_system_shutdown_flag, build_pm_runtime_summary
    global build_order_runtime_summary

    API_KEYS = api_keys
    POSITION_CACHE = position_cache
    FEED = feed_obj
    PM_FEED = pm_feed_obj
    get_exchange_adapter = get_exchange_adapter_cb
    is_bucket_activation_enabled = is_bucket_activation_enabled_cb
    get_system_shutdown_flag = get_system_shutdown_flag_cb
    build_pm_runtime_summary = build_pm_runtime_summary_cb
    build_order_runtime_summary = build_order_runtime_summary_cb


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _text(value: Any) -> str:
    return str(value or "").strip()


def _upper(value: Any) -> str:
    return _text(value).upper()


def _number(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        parsed = float(value)
    except Exception:
        return None
    return parsed if parsed == parsed and parsed not in {float("inf"), float("-inf")} else None


def _safe_list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def _safe_dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _section_order_text(sections: Iterable[Any]) -> str:
    return " > ".join(
        _text(_safe_dict(section).get("id"))
        for section in sections or []
        if _text(_safe_dict(section).get("id"))
    )


def _clip_text(value: Any) -> str:
    return _text(value)[:POSITION_STATS_TEXT_MAX_LENGTH]


def _clip_asset_filter_symbol(value: Any) -> str:
    return _text(value)[:POSITION_STATS_ASSET_FILTER_SYMBOL_MAX_LENGTH]


def _default_asset_filter() -> Dict[str, Any]:
    return {
        "mode": ASSET_FILTER_MODE_BLACKLIST,
        "blacklist": [],
        "whitelist": [],
    }


def _normalize_asset_filter_mode(value: Any) -> str:
    normalized = _text(value).lower()
    return normalized if normalized in ASSET_FILTER_MODES else ASSET_FILTER_MODE_BLACKLIST


def _normalize_asset_filter_items(value: Any) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for item in _safe_list(value):
        data = _safe_dict(item)
        account_id = _text(data.get("account_id") or data.get("accountId"))
        symbol = _clip_asset_filter_symbol(data.get("symbol"))
        if not account_id or not symbol:
            continue
        key = (account_id, symbol.casefold())
        if key in seen:
            continue
        seen.add(key)
        rows.append({"account_id": account_id, "symbol": symbol})
    return rows


def _normalize_asset_filter(value: Any) -> Dict[str, Any]:
    data = _safe_dict(value)
    return {
        "mode": _normalize_asset_filter_mode(data.get("mode")),
        "blacklist": _normalize_asset_filter_items(data.get("blacklist")),
        "whitelist": _normalize_asset_filter_items(data.get("whitelist")),
    }


def _normalize_symbol_token(value: Any) -> str:
    return _upper(value).replace("-", "").replace("_", "").replace("/", "").replace(" ", "")


def _is_mainstream_stablecoin_exact_name(value: Any) -> bool:
    return _upper(value) in MAINSTREAM_STABLECOIN_SYMBOLS or _is_position_stats_fiat_symbol(value)


def _normalize_aggregation_degree(value: Any) -> str:
    normalized = _text(value).lower()
    return normalized if normalized in AGGREGATION_DEGREES else "low"


def _normalize_stablecoin_value_scope(value: Any) -> str:
    normalized = _text(value).lower()
    return normalized if normalized in STABLECOIN_VALUE_SCOPES else STABLECOIN_VALUE_SCOPE_USDC


def _normalize_freshness(value: Any) -> str:
    normalized = _text(value).upper()
    return normalized if normalized in FRESHNESS_LEVELS else "A"


def _normalize_custom_binding_freshness(value: Any) -> str:
    normalized = _text(value).upper()
    return normalized if normalized in CUSTOM_BINDING_FRESHNESS_LEVELS else "A"


def _normalize_hidden_small_threshold(value: Any) -> float:
    numeric = _number(value)
    if numeric is None or numeric < 0:
        return 0.0
    return float(numeric)


def _default_visual_metrics_layout() -> List[Dict[str, Any]]:
    return [{"key": key, "visible": True} for key in POSITION_STATS_VISUAL_METRIC_KEYS]


def _normalize_net_asset_label_key(value: Any) -> str:
    label_key = _text(value)
    if label_key in POSITION_STATS_NET_ASSET_LABEL_KEYS:
        return label_key
    return "ui.app.text.position_stats_visual_metric_net_asset"


def _normalize_visual_scope(value: Any) -> str:
    normalized = _text(value).upper()
    return normalized if normalized in POSITION_STATS_VISUAL_SCOPES else POSITION_STATS_VISUAL_SCOPE_ALL


def _normalize_visual_metrics_layout(value: Any) -> List[Dict[str, Any]]:
    normalized_rows: List[Dict[str, Any]] = []
    seen = set()
    for item in _safe_list(value):
        item_data = _safe_dict(item)
        key = _text(item_data.get("key"))
        if key not in POSITION_STATS_VISUAL_METRIC_KEY_SET or key in seen:
            continue
        seen.add(key)
        normalized_item = {
            "key": key,
            "visible": bool(item_data.get("visible", True)),
        }
        if key == "netAsset":
            normalized_item["netAssetLabelKey"] = _normalize_net_asset_label_key(
                item_data.get("netAssetLabelKey")
            )
        normalized_rows.append(normalized_item)
    for key in POSITION_STATS_VISUAL_METRIC_KEYS:
        if key in seen:
            continue
        normalized_item = {"key": key, "visible": True}
        if key == "netAsset":
            normalized_item["netAssetLabelKey"] = _normalize_net_asset_label_key(None)
        normalized_rows.append(normalized_item)
    return normalized_rows


def _normalize_section_display_orders(value: Any) -> Dict[str, List[str]]:
    source = _safe_dict(value)
    normalized: Dict[str, List[str]] = {}
    for degree, item_ids in source.items():
        normalized_degree = _normalize_aggregation_degree(degree)
        ordered_ids: List[str] = []
        seen = set()
        for item_id in _safe_list(item_ids):
            normalized_id = _text(item_id)
            if not normalized_id or normalized_id in seen:
                continue
            seen.add(normalized_id)
            ordered_ids.append(normalized_id)
        normalized[normalized_degree] = ordered_ids
    return normalized


def _normalize_hidden_small_orders(value: Any) -> Dict[str, List[str]]:
    return _normalize_section_display_orders(value)


def _normalize_custom_section_orders(value: Any) -> Dict[str, List[str]]:
    return _normalize_section_display_orders(value)


def _normalize_asset_class(value: Any) -> str:
    normalized = _upper(value)
    if normalized == ASSET_CLASS_CRYPTO:
        return ASSET_CLASS_CRYPTO
    if normalized in {ASSET_CLASS_PREDICTION_MARKET, "PREDICTIONMARKET"}:
        return ASSET_CLASS_PREDICTION_MARKET
    return ASSET_CLASS_TRADFI


def _normalize_market_tag(value: Any) -> str:
    normalized = _upper(value)
    if normalized == MARKET_TAG_PERP:
        return MARKET_TAG_PERP
    if normalized in {"FUTURES", "SWAP", "PERPETUAL"}:
        return MARKET_TAG_PERP
    if normalized in {MARKET_TAG_PRED, "PM", _upper(MARKET_TAG_PM)}:
        return MARKET_TAG_PRED
    return MARKET_TAG_SPOT


def _is_prediction_market_market_tag(value: Any) -> bool:
    return _normalize_market_tag(value) == MARKET_TAG_PRED


def _normalize_direction(value: Any) -> str:
    normalized = _upper(value)
    if normalized == DIRECTION_SHORT:
        return DIRECTION_SHORT
    if normalized == DIRECTION_NO:
        return DIRECTION_NO
    if normalized == DIRECTION_YES:
        return DIRECTION_YES
    return DIRECTION_LONG


def _is_prediction_market_asset_class(value: Any) -> bool:
    return _normalize_asset_class(value) == ASSET_CLASS_PREDICTION_MARKET


def _is_prediction_market_component(component: Dict[str, Any]) -> bool:
    return (
        _is_prediction_market_asset_class(component.get("assetClass"))
        or _text(component.get("marketType")).upper() == "PM"
        or _is_prediction_market_market_tag(component.get("marketTag"))
    )


def _is_position_balance_component(component: Dict[str, Any]) -> bool:
    return bool(component.get("isPositionBalance"))


def _is_earn_position_component(component: Dict[str, Any]) -> bool:
    return bool(component.get("isEarnPosition"))


def _is_open_order_quote_component(component: Dict[str, Any]) -> bool:
    return bool(component.get("isOpenOrderQuote"))


def _default_section(index: int = 1) -> Dict[str, Any]:
    return {"id": f"section-{index}", "title": "", "item_ids": [], "collapsed": False}


def _next_default_section_index(sections: Iterable[Any]) -> int:
    used = set()
    for section in sections or []:
        data = _safe_dict(section)
        section_id = _text(data.get("id"))
        id_match = re.fullmatch(r"section-(\d+)", section_id)
        if id_match:
            used.add(int(id_match.group(1)))
    index = 1
    while index in used:
        index += 1
    return index


def _default_state() -> Dict[str, Any]:
    return {
        "version": 1,
        "account_enabled": {},
        "aggregation_degree": "low",
        "stablecoin_value_scope": STABLECOIN_VALUE_SCOPE_USDC,
        "include_stablecoin_value_in_chart": True,
        "visual_panel_visible": True,
        "equity_snapshot_chart_visible": True,
        "visual_scope": POSITION_STATS_VISUAL_SCOPE_ALL,
        "asset_filter": _default_asset_filter(),
        "hidden_small_threshold": POSITION_STATS_DEFAULT_HIDDEN_SMALL_THRESHOLD,
        "visual_metrics_layout": _default_visual_metrics_layout(),
        "next_section_index": 2,
        "next_custom_item_index": 1,
        "sections": [_default_section(1)],
        "items": {},
        "item_checked": {},
        "item_freshness": {},
        "price_snapshots": {},
        "subscription_refs": {},
        "auto_refresh_at": {},
        "hidden_small_orders": {},
        "custom_section_orders": {},
        "hidden_small_membership": {},
    }


def _read_state() -> Dict[str, Any]:
    with STATE_LOCK:
        return _read_state_unlocked()


def _read_state_unlocked() -> Dict[str, Any]:
    if not STATE_PATH.exists():
        return _default_state()
    try:
        payload = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return _default_state()
    return _normalize_state(payload)


def _write_state(state: Dict[str, Any]) -> None:
    with STATE_LOCK:
        _write_state_unlocked(state)


def _write_state_unlocked(state: Dict[str, Any]) -> None:
    _ensure_data_dir()
    payload = json.dumps(_normalize_state(state), ensure_ascii=False, indent=2)
    temp_path = STATE_PATH.with_name(f"{STATE_PATH.name}.tmp")
    temp_path.write_text(payload, encoding="utf-8")
    temp_path.replace(STATE_PATH)


def _update_state(mutator) -> Any:
    with STATE_LOCK:
        state = _read_state_unlocked()
        original_state = deepcopy(state)
        result = mutator(state)
        if state != original_state:
            _write_state_unlocked(state)
        return result


def _update_state_fields(updates: Dict[str, Any]) -> None:
    """在锁内比较需要替换的字段，避免复制与本次更新无关的状态。"""
    with STATE_LOCK:
        state = _read_state_unlocked()
        if all(key in state and state[key] == value for key, value in updates.items()):
            return
        state.update(updates)
        _write_state_unlocked(state)


def _normalize_state(raw: Any) -> Dict[str, Any]:
    defaults = _default_state()
    source = raw if isinstance(raw, dict) else {}
    sections = []
    for index, section in enumerate(_safe_list(source.get("sections")), start=1):
        section_id = _text(_safe_dict(section).get("id")) or f"section-{index}"
        sections.append(
            {
                "id": section_id,
                "title": _clip_text(_safe_dict(section).get("title")),
                "item_ids": [_text(item) for item in _safe_list(_safe_dict(section).get("item_ids")) if _text(item)],
                "collapsed": bool(_safe_dict(section).get("collapsed")),
            }
        )
    if not sections:
        sections = defaults["sections"]

    items = {}
    for item_id, item in _safe_dict(source.get("items")).items():
        normalized_id = _text(item_id)
        normalized = _normalize_custom_item({**_safe_dict(item), "id": normalized_id})
        if normalized:
            items[normalized_id] = normalized

    return {
        **defaults,
        "account_enabled": {
            _text(key): bool(value)
            for key, value in _safe_dict(source.get("account_enabled")).items()
            if _text(key)
        },
        "aggregation_degree": _normalize_aggregation_degree(source.get("aggregation_degree")),
        "stablecoin_value_scope": _normalize_stablecoin_value_scope(source.get("stablecoin_value_scope")),
        "include_stablecoin_value_in_chart": bool(
            source.get("include_stablecoin_value_in_chart", defaults["include_stablecoin_value_in_chart"])
        ),
        "visual_panel_visible": bool(source.get("visual_panel_visible", defaults["visual_panel_visible"])),
        "equity_snapshot_chart_visible": bool(
            source.get("equity_snapshot_chart_visible", defaults["equity_snapshot_chart_visible"])
        ),
        "visual_scope": _normalize_visual_scope(source.get("visual_scope")),
        "asset_filter": _normalize_asset_filter(source.get("asset_filter")),
        "hidden_small_threshold": _normalize_hidden_small_threshold(
            source.get("hidden_small_threshold", defaults["hidden_small_threshold"])
        ),
        "visual_metrics_layout": _normalize_visual_metrics_layout(source.get("visual_metrics_layout")),
        "next_section_index": max(1, int(source.get("next_section_index") or defaults["next_section_index"])),
        "next_custom_item_index": max(1, int(source.get("next_custom_item_index") or defaults["next_custom_item_index"])),
        "sections": sections,
        "items": items,
        "item_checked": {
            _text(key): bool(value)
            for key, value in _safe_dict(source.get("item_checked")).items()
            if _text(key)
        },
        "item_freshness": {
            _text(key): _normalize_freshness(value)
            for key, value in _safe_dict(source.get("item_freshness")).items()
            if _text(key)
        },
        "price_snapshots": _normalize_price_snapshots(source.get("price_snapshots")),
        "subscription_refs": {
            _text(key): _safe_dict(value)
            for key, value in _safe_dict(source.get("subscription_refs")).items()
            if _text(key)
        },
        "auto_refresh_at": {
            _text(key): float(value or 0)
            for key, value in _safe_dict(source.get("auto_refresh_at")).items()
            if _text(key)
        },
        "hidden_small_orders": _normalize_hidden_small_orders(source.get("hidden_small_orders")),
        "custom_section_orders": _normalize_custom_section_orders(source.get("custom_section_orders")),
        "hidden_small_membership": {
            _text(key): bool(value)
            for key, value in _safe_dict(source.get("hidden_small_membership")).items()
            if _text(key)
        },
    }


def _normalize_custom_item(item: Dict[str, Any]) -> Dict[str, Any]:
    item_id = _text(item.get("id"))
    if not item_id:
        return {}
    asset_class = _normalize_asset_class(item.get("assetClass") or item.get("asset_class"))
    market_tag = _normalize_market_tag(item.get("marketTag") or item.get("market_tag"))
    name = _clip_text(item.get("name"))
    if _is_mainstream_stablecoin_exact_name(name):
        market_tag = MARKET_TAG_SPOT
    direction = _normalize_direction(item.get("direction"))
    if asset_class == ASSET_CLASS_PREDICTION_MARKET:
        market_tag = MARKET_TAG_SPOT if market_tag == MARKET_TAG_SPOT else MARKET_TAG_PRED
        direction = DIRECTION_LONG if market_tag == MARKET_TAG_SPOT else DIRECTION_NO if direction == DIRECTION_NO else DIRECTION_YES
    elif direction not in {DIRECTION_LONG, DIRECTION_SHORT}:
        direction = DIRECTION_LONG
    binding = _normalize_custom_price_binding(item.get("priceBinding") or item.get("price_binding"))
    leverage_text = (
        "1"
        if _is_custom_item_leverage_locked(asset_class, market_tag)
        else _text(item.get("leverageText")) or "1"
    )
    return {
        "id": item_id,
        "kind": SOURCE_KIND_CUSTOM,
        "assetClass": asset_class,
        "marketTag": market_tag,
        "direction": direction,
        "name": name,
        "remark": _clip_text(item.get("remark")),
        "exposureText": _text(item.get("exposureText")),
        "quantityText": _text(item.get("quantityText")),
        "leverageText": leverage_text,
        "pnlText": _text(item.get("pnlText")),
        "avgPriceText": _text(item.get("avgPriceText")),
        "latestPriceText": _text(item.get("latestPriceText") or item.get("latest_price_text")),
        "priceBinding": binding,
        "updatedAt": _text(item.get("updatedAt")),
    }


def _is_custom_item_leverage_locked(asset_class: str, market_tag: str) -> bool:
    return asset_class == ASSET_CLASS_PREDICTION_MARKET or market_tag == MARKET_TAG_SPOT


def _parse_custom_name_symbols(value: Any) -> Dict[str, str]:
    raw = _clip_text(value)
    normalized = _normalize_symbol_token(raw)
    if not normalized:
        return {"rawName": raw, "pairSymbol": "", "baseSymbol": "", "identityTag": ""}
    if normalized == "BFUSD":
        return {"rawName": raw, "pairSymbol": "", "baseSymbol": normalized, "identityTag": normalized}
    for quote in POSITION_STATS_VALUE_SYMBOL_QUOTE_SUFFIXES:
        if normalized.endswith(quote) and len(normalized) > len(quote):
            base = normalized[: -len(quote)]
            return {
                "rawName": raw,
                "pairSymbol": normalized,
                "baseSymbol": base,
                "identityTag": base,
            }
    return {
        "rawName": raw,
        "pairSymbol": "",
        "baseSymbol": normalized,
        "identityTag": normalized,
    }


def _normalize_custom_price_binding(raw: Any) -> Dict[str, Any]:
    source = _safe_dict(raw)
    enabled = bool(source.get("enabled"))
    if not enabled:
        return {"enabled": False}
    asset_class = _normalize_asset_class(source.get("assetClass") or source.get("asset_class"))
    market_tag = _normalize_market_tag(source.get("marketTag") or source.get("market_tag"))
    if asset_class == ASSET_CLASS_PREDICTION_MARKET:
        market_tag = MARKET_TAG_PRED if market_tag != MARKET_TAG_SPOT else MARKET_TAG_SPOT
    else:
        asset_class = ASSET_CLASS_CRYPTO
        if market_tag == MARKET_TAG_PRED:
            market_tag = MARKET_TAG_PERP
    exchange = _text(source.get("exchange")).lower()
    account = _text(source.get("account"))
    symbol = _text(source.get("symbol")) if market_tag == MARKET_TAG_PRED else _upper(source.get("symbol"))
    subscription_symbol = _text(source.get("subscriptionSymbol") or source.get("subscription_symbol"))
    quote_currency = _upper(source.get("quoteCurrency") or source.get("quote_currency"))
    market_type = _text(source.get("marketType") or source.get("market_type"))
    if market_tag == MARKET_TAG_PRED:
        exchange = exchange if exchange in {"polymarket", "hyperliquid"} else "polymarket"
        market_type = "PM"
        quote_currency = ""
    elif market_type not in {"SPOT", "FUTURES"}:
        market_type = "SPOT" if market_tag == MARKET_TAG_SPOT else "FUTURES"
    if not exchange or not symbol:
        return {"enabled": False}
    if _is_spot_direct_exposure_symbol(exchange, symbol) and market_tag == MARKET_TAG_SPOT:
        quote_currency = ""
    elif market_tag != MARKET_TAG_PRED and not quote_currency:
        quote_currency = _spot_quote(exchange)
    price_type = _upper(source.get("priceType") or source.get("price_type")) or "LAST"
    hyperliquid_dex_type = _text(source.get("hyperliquidDexType") or source.get("hyperliquid_dex_type"))
    if exchange != "hyperliquid":
        hyperliquid_dex_type = ""
    return {
        "enabled": True,
        "freshness": _normalize_custom_binding_freshness(source.get("freshness")),
        "sourceFeedId": _text(source.get("sourceFeedId") or source.get("source_feed_id") or source.get("feedId") or source.get("feed_id")),
        "assetClass": asset_class,
        "marketTag": market_tag,
        "exchange": exchange,
        "account": account,
        "marketType": market_type,
        "symbol": symbol,
        "subscriptionSymbol": subscription_symbol,
        "quoteCurrency": quote_currency,
        "priceType": price_type,
        "priceEnv": _text(source.get("priceEnv") or source.get("price_env")),
        "hyperliquidDexType": hyperliquid_dex_type,
        "eventIdentifier": _text(source.get("eventIdentifier") or source.get("event_identifier")),
        "rawAssetId": _text(source.get("rawAssetId") or source.get("raw_asset_id")),
        "marketIdentifier": _text(source.get("marketIdentifier") or source.get("market_identifier")),
        "marketGroupLabel": _text(source.get("marketGroupLabel") or source.get("market_group_label")),
        "marketOptionLabel": _text(source.get("marketOptionLabel") or source.get("market_option_label")),
        "outcomeSide": _text(source.get("outcomeSide") or source.get("outcome_side")).upper(),
        "outcomeLabelDisplay": _text(source.get("outcomeLabelDisplay") or source.get("outcome_label_display")),
        "outcomeLabelRaw": _text(source.get("outcomeLabelRaw") or source.get("outcome_label_raw")),
        "displaySymbol": _text(source.get("displaySymbol") or source.get("display_symbol")),
        "verifiedAt": _text(source.get("verifiedAt") or source.get("verified_at")),
        "lastPrice": _number(source.get("lastPrice") or source.get("last_price")),
        "lastPriceUpdatedAt": _text(source.get("lastPriceUpdatedAt") or source.get("last_price_updated_at")),
    }


def _normalize_price_snapshots(raw: Any) -> Dict[str, Dict[str, Any]]:
    snapshots = {}
    for key, value in _safe_dict(raw).items():
        price = _number(_safe_dict(value).get("price"))
        if not price or price <= 0:
            continue
        snapshots[_text(key)] = {
            "price": price,
            "updatedAt": _text(_safe_dict(value).get("updatedAt")),
            "updatedTs": float(_safe_dict(value).get("updatedTs") or 0),
        }
    return snapshots


def _parse_updated_at_ts(value: Any) -> float:
    text = _text(value)
    if not text:
        return 0.0
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except Exception:
        return 0.0


def _iso_from_ts(timestamp: Any) -> str:
    try:
        parsed = float(timestamp or 0)
    except Exception:
        return ""
    if parsed <= 0:
        return ""
    return datetime.fromtimestamp(parsed, timezone.utc).isoformat().replace("+00:00", "Z")


def _latest_updated_at(values: Iterable[Any]) -> str:
    latest_text = ""
    latest_ts = 0.0
    for value in values:
        text = _text(value)
        ts = _parse_updated_at_ts(text)
        if ts > latest_ts:
            latest_text = text
            latest_ts = ts
    return latest_text


def _exchange_label_key(exchange: Any) -> str:
    mapping = {
        "binance": "ui.app.text.position_stats_exchange_binance",
        "okx": "ui.app.text.position_stats_exchange_okx",
        "bybit": "ui.app.text.position_stats_exchange_bybit",
        "bitget": "ui.app.text.position_stats_exchange_bitget",
        "gateio": "ui.app.text.position_stats_exchange_gateio",
        "hyperliquid": "ui.app.text.position_stats_exchange_hyperliquid",
        "polymarket": "ui.app.text.position_stats_exchange_polymarket",
    }
    normalized = _text(exchange).lower()
    return mapping.get(normalized, "")


def _exchange_label_fallback(exchange: Any) -> str:
    normalized = _text(exchange).lower()
    fallback = {
        "binance": "Binance",
        "okx": "OKX",
        "bybit": "Bybit",
        "bitget": "Bitget",
        "gateio": "Gate.io",
        "hyperliquid": "Hyperliquid",
        "polymarket": "Polymarket",
    }
    return fallback.get(normalized, normalized.upper() or "--")


def _market_type_label(value: Any, market_tag: Any = "") -> str:
    normalized = _text(value).upper()
    normalized_market_tag = _normalize_market_tag(market_tag)
    if normalized == "SPOT" or normalized_market_tag == MARKET_TAG_SPOT:
        return "SPOT"
    if normalized in {"PM", MARKET_TAG_PRED, _upper(MARKET_TAG_PM)} or normalized_market_tag == MARKET_TAG_PRED:
        return MARKET_TAG_PRED
    return "PERP"


def _component_symbol_label(component: Dict[str, Any]) -> str:
    explicit_symbol_label = _text(component.get("symbolLabel"))
    if explicit_symbol_label:
        return explicit_symbol_label
    market_tag = _text(component.get("marketTag"))
    display_name = _text(component.get("displayName"))
    display_symbol = _text(component.get("displaySymbol"))
    symbol = _upper(component.get("symbol"))
    quote = _upper(component.get("quoteCurrency"))
    if _is_prediction_market_component(component) and not _is_position_balance_component(component):
        return display_name or _text(component.get("symbol")) or "--"
    if market_tag == MARKET_TAG_SPOT:
        return display_symbol or symbol or "--"
    if symbol and quote:
        return f"{symbol}-{quote}"
    return display_name or symbol or "--"


def _asset_filter_key(account_id: Any, symbol: Any) -> tuple[str, str]:
    return (_text(account_id), _text(symbol).casefold())


def _asset_filter_item_keys(items: Iterable[Any]) -> set[tuple[str, str]]:
    return {
        _asset_filter_key(_safe_dict(item).get("account_id"), _safe_dict(item).get("symbol"))
        for item in items or []
        if _text(_safe_dict(item).get("account_id")) and _text(_safe_dict(item).get("symbol"))
    }


def _asset_filter_component_key(component: Dict[str, Any]) -> tuple[str, str]:
    account_id = _text(component.get("accountId") or component.get("account"))
    return _asset_filter_key(account_id, _component_symbol_label(component))


def _asset_filter_allows_component(asset_filter: Dict[str, Any], component: Dict[str, Any]) -> bool:
    mode = _normalize_asset_filter_mode(asset_filter.get("mode"))
    if mode == ASSET_FILTER_MODE_WHITELIST:
        keys = _asset_filter_item_keys(_safe_list(asset_filter.get("whitelist")))
        if not keys:
            return True
        return _asset_filter_component_key(component) in keys
    keys = _asset_filter_item_keys(_safe_list(asset_filter.get("blacklist")))
    if not keys:
        return True
    return _asset_filter_component_key(component) not in keys


def _filter_runtime_entries_by_asset_filter(
    entries: Iterable[Dict[str, Any]],
    state: Dict[str, Any],
) -> List[Dict[str, Any]]:
    asset_filter = _normalize_asset_filter(state.get("asset_filter"))
    filtered_entries: List[Dict[str, Any]] = []
    for entry in entries or []:
        data = _safe_dict(entry)
        components = [
            component
            for component in _safe_list(data.get("components"))
            if _asset_filter_allows_component(asset_filter, _safe_dict(component))
        ]
        if not components:
            continue
        filtered_entries.append({**data, "components": components})
    return filtered_entries


def _component_position_symbol(component: Dict[str, Any]) -> str:
    return _upper(component.get("positionSymbol") or component.get("symbol"))


def _has_distinct_position_symbol(component: Dict[str, Any]) -> bool:
    position_symbol = _component_position_symbol(component)
    symbol = _upper(component.get("symbol"))
    return bool(position_symbol and symbol and position_symbol != symbol)


def _runtime_focus_key(
    exchange: Any,
    account_id: Any,
    market_type: Any,
    symbol: Any,
    direction: Any = "",
    *,
    is_account_balance: bool = False,
    is_earn_position: bool = False,
    account_type: Any = "",
) -> str:
    raw_market_type = _text(market_type).upper()
    normalized_market_type = "PM" if raw_market_type == "PM" else _market_type_label(market_type)
    normalized_symbol = _text(symbol) if normalized_market_type == "PM" else _upper(symbol)
    parts = [
        _text(exchange).lower(),
        _text(account_id),
        normalized_market_type,
        normalized_symbol,
    ]
    if normalized_market_type in {"FUTURES", "PERP"} and not is_account_balance:
        parts.append(_text(direction).upper())
    if is_account_balance:
        parts.extend(["BALANCE", _text(account_type)])
    if is_earn_position:
        parts.extend(["EARN", _text(account_type)])
    return "|".join(parts)


def _open_order_quote_focus_key(
    exchange: Any,
    account_id: Any,
    market_type: Any,
    symbol: Any,
) -> str:
    base_key = _runtime_focus_key(exchange, account_id, market_type, symbol)
    return "|".join([base_key, POSITION_STATS_OPEN_ORDER_QUOTE_FOCUS_KIND]) if base_key else ""


def _account_display(account_item: Dict[str, Any]) -> str:
    desc = _text(account_item.get("account_desc"))
    account = _text(account_item.get("account"))
    return desc or account or "--"


def _format_asset_class_tag(asset_class: str) -> str:
    if asset_class == ASSET_CLASS_CRYPTO:
        return "Crypto"
    if asset_class == ASSET_CLASS_PREDICTION_MARKET:
        return MARKET_TAG_PM
    return "TradFi"


def _spot_quote(exchange: Any) -> str:
    return HYPERLIQUID_SPOT_QUOTE if _text(exchange).lower() in {"hyperliquid", "hl"} else DEFAULT_SPOT_QUOTE


def _is_hyperliquid_exchange(exchange: Any) -> bool:
    return _text(exchange).lower() in {"hyperliquid", "hl"}


def _hyperliquid_outcome_raw_asset_id(symbol: Any) -> str:
    text = _text(symbol)
    if not text.startswith(("+", "#")):
        return ""
    try:
        encoding = int(text[1:])
    except Exception:
        return ""
    if encoding < 0:
        return ""
    return str(HYPERLIQUID_OUTCOME_RAW_ASSET_OFFSET + encoding)


def _is_binance_earn_spot_symbol(exchange: Any, is_demo_account: Any, symbol: Any) -> bool:
    normalized_symbol = _upper(symbol)
    return (
        _text(exchange).lower() == "binance"
        and not bool(is_demo_account)
        and normalized_symbol.startswith("LD")
        and normalized_symbol != "LDO"
    )


def _is_exposure_unit_symbol(symbol: Any) -> bool:
    return _upper(symbol) == POSITION_STATS_EXPOSURE_UNIT


def _is_exposure_rate_pair(symbol: Any, quote_currency: Any) -> bool:
    return _upper(symbol) == POSITION_STATS_EXPOSURE_RATE_SYMBOL and _upper(quote_currency) == POSITION_STATS_EXPOSURE_RATE_QUOTE


def _position_stats_value_unit_symbols_for_scope(scope: Any) -> set[str]:
    normalized = _normalize_stablecoin_value_scope(scope)
    return position_stats_value_unit_symbols_for_scope(normalized, MAINSTREAM_STABLECOIN_SYMBOLS)


def current_account_balance_value_unit_symbols() -> set[str]:
    return _position_stats_value_unit_symbols_for_scope(_read_state()["stablecoin_value_scope"])


def _is_position_stats_value_unit_symbol(symbol: Any, state: Optional[Dict[str, Any]] = None) -> bool:
    scope = _safe_dict(state).get("stablecoin_value_scope") if state is not None else STABLECOIN_VALUE_SCOPE_MAINSTREAM
    return _upper(symbol) in _position_stats_value_unit_symbols_for_scope(scope)


def _can_fallback_stablecoin_usdt_price(component: Dict[str, Any]) -> bool:
    return (
        _is_crypto_spot_component(component)
        and not _is_hyperliquid_exchange(component.get("exchange"))
        and _upper(component.get("symbol")) in STABLECOIN_USDT_FALLBACK_SYMBOLS
        and _component_pricing_quote(component) == DEFAULT_SPOT_QUOTE
    )


def _requires_exposure_rate_conversion(exchange: Any, quote_currency: Any) -> bool:
    return not _is_hyperliquid_exchange(exchange) and _upper(quote_currency) == DEFAULT_SPOT_QUOTE


def _component_pricing_quote(component: Dict[str, Any]) -> str:
    quote = _upper(component.get("quoteCurrency"))
    if quote:
        return quote
    if _is_crypto_spot_component(component):
        return _spot_quote(component.get("exchange"))
    return ""


def _component_exposure_rate_price_key(component: Dict[str, Any]) -> str:
    if not _requires_exposure_rate_conversion(component.get("exchange"), _component_pricing_quote(component)):
        return ""
    return "|".join(
        [
            _text(component.get("exchange")).lower(),
            _text(component.get("account")),
            MARKET_TAG_SPOT,
            POSITION_STATS_EXPOSURE_RATE_SYMBOL,
            POSITION_STATS_EXPOSURE_RATE_QUOTE,
            "",
        ]
    )


def _component_fiat_value_route(component: Dict[str, Any]) -> Dict[str, Any]:
    if not _is_crypto_spot_component(component):
        return {}
    return _fiat_value_route(component.get("exchange"), component.get("symbol"))


def _binding_fiat_value_route(binding: Dict[str, Any]) -> Dict[str, Any]:
    if (
        _normalize_asset_class(binding.get("assetClass")) != ASSET_CLASS_CRYPTO
        or _normalize_market_tag(binding.get("marketTag")) != MARKET_TAG_SPOT
    ):
        return {}
    return _fiat_value_route(binding.get("exchange"), binding.get("symbol"))


def _custom_binding_exposure_rate_price_key(item_id: str, binding: Dict[str, Any]) -> str:
    if not _requires_exposure_rate_conversion(binding.get("exchange"), _text(binding.get("quoteCurrency"))):
        return ""
    return "|".join(
        [
            "custom-rate",
            _text(item_id),
            _text(binding.get("exchange")).lower(),
            _text(binding.get("account")),
            "SPOT",
            POSITION_STATS_EXPOSURE_RATE_SYMBOL,
            POSITION_STATS_EXPOSURE_RATE_QUOTE,
            "LAST",
            "",
        ]
    )


def _is_crypto_spot_component(component: Dict[str, Any]) -> bool:
    return _normalize_asset_class(component.get("assetClass")) == ASSET_CLASS_CRYPTO and (
        _text(component.get("marketTag")) == MARKET_TAG_SPOT
        or _text(component.get("marketType")).upper() == "SPOT"
    )


def _is_spot_direct_exposure_symbol(exchange: Any, symbol: Any) -> bool:
    normalized_symbol = _upper(symbol)
    if normalized_symbol == POSITION_STATS_EXPOSURE_UNIT:
        return True
    return _is_hyperliquid_exchange(exchange) and normalized_symbol == HYPERLIQUID_SPOT_QUOTE


def _is_spot_direct_exposure_component(component: Dict[str, Any]) -> bool:
    return _is_crypto_spot_component(component) and _is_spot_direct_exposure_symbol(
        component.get("exchange"),
        component.get("symbol"),
    )


def _is_spot_direct_exposure_binding(binding: Dict[str, Any]) -> bool:
    return (
        _normalize_asset_class(binding.get("assetClass")) == ASSET_CLASS_CRYPTO
        and _normalize_market_tag(binding.get("marketTag")) == MARKET_TAG_SPOT
        and _is_spot_direct_exposure_symbol(binding.get("exchange"), binding.get("symbol"))
    )


def _is_spot_rate_only_symbol(exchange: Any, symbol: Any) -> bool:
    return not _is_hyperliquid_exchange(exchange) and _upper(symbol) == DEFAULT_SPOT_QUOTE


def _is_spot_rate_only_component(component: Dict[str, Any], state: Optional[Dict[str, Any]] = None) -> bool:
    if not _is_crypto_spot_component(component):
        return False
    symbol = _upper(component.get("symbol"))
    if _is_spot_rate_only_symbol(component.get("exchange"), symbol):
        return True
    return _is_position_stats_value_unit_symbol(symbol, state) and bool(_component_fiat_value_route(component))


def _is_spot_rate_only_binding(binding: Dict[str, Any], state: Optional[Dict[str, Any]] = None) -> bool:
    if (
        _normalize_asset_class(binding.get("assetClass")) != ASSET_CLASS_CRYPTO
        or _normalize_market_tag(binding.get("marketTag")) != MARKET_TAG_SPOT
    ):
        return False
    symbol = _upper(binding.get("symbol"))
    if _is_spot_rate_only_symbol(binding.get("exchange"), symbol):
        return True
    return _is_position_stats_value_unit_symbol(symbol, state) and bool(_binding_fiat_value_route(binding))


def _component_subscription_quote(component: Dict[str, Any]) -> str:
    if _is_spot_direct_exposure_component(component):
        return ""
    if _is_spot_rate_only_component(component):
        return ""
    quote = _upper(component.get("quoteCurrency"))
    if quote or not _is_crypto_spot_component(component):
        return quote
    return _spot_quote(component.get("exchange"))


def _source_key(component: Dict[str, Any]) -> str:
    market_tag = _normalize_market_tag(component.get("marketTag"))
    if market_tag == MARKET_TAG_PRED:
        symbol_part = _text(component.get("symbol"))
    elif market_tag == MARKET_TAG_SPOT:
        symbol_part = _upper(component.get("symbol"))
    else:
        symbol_part = f"{_upper(component.get('symbol'))}{_upper(component.get('quoteCurrency'))}"
    return "|".join(
        [
            _normalize_asset_class(component.get("assetClass")),
            market_tag,
            _text(component.get("direction")),
            symbol_part,
        ]
    )


def _price_key(component: Dict[str, Any]) -> str:
    quote_currency = _component_subscription_quote(component)
    return "|".join(
        [
            _text(component.get("exchange")).lower(),
            _text(component.get("account")),
            _text(component.get("marketTag")),
            _upper(component.get("symbol")),
            quote_currency,
            _text(component.get("hyperliquidDexType")).lower(),
        ]
    )


def _custom_binding_price_key(item_id: str, binding: Dict[str, Any]) -> str:
    market_tag = _normalize_market_tag(binding.get("marketTag"))
    return "|".join(
        [
            "custom",
            _text(item_id),
            _text(binding.get("exchange")).lower(),
            _text(binding.get("account")),
            _text(binding.get("marketType")),
            _text(binding.get("symbol")) if market_tag == MARKET_TAG_PRED else _text(binding.get("symbol")).upper(),
            _text(binding.get("subscriptionSymbol")),
            _text(binding.get("quoteCurrency")).upper(),
            _text(binding.get("priceType")).upper(),
            _text(binding.get("hyperliquidDexType")).lower(),
        ]
    )


def _custom_binding_owner_key(item_id: str, binding: Dict[str, Any]) -> str:
    return "::".join(
        [
            POSITION_STATS_OWNER_PREFIX,
            "CUSTOM",
            _text(item_id),
            _text(binding.get("exchange")).lower(),
            _text(binding.get("account")),
            _text(binding.get("marketType")),
            _text(binding.get("symbol")),
            _text(binding.get("subscriptionSymbol")),
            _text(binding.get("quoteCurrency")),
            _text(binding.get("priceType")).upper(),
            _text(binding.get("hyperliquidDexType")).lower(),
        ]
    )


def _custom_binding_ws_symbol(binding: Dict[str, Any]) -> str:
    if _is_prediction_market_market_tag(binding.get("marketTag")):
        return _text(binding.get("symbol"))
    if _is_exposure_unit_symbol(binding.get("symbol")) and _normalize_market_tag(binding.get("marketTag")) == MARKET_TAG_SPOT:
        return ""
    if _is_spot_rate_only_binding(binding):
        return ""
    subscription_symbol = _text(binding.get("subscriptionSymbol"))
    if subscription_symbol:
        return subscription_symbol
    return build_exchange_symbol_input(
        binding.get("exchange"),
        binding.get("symbol"),
        binding.get("quoteCurrency") or _spot_quote(binding.get("exchange")),
        hyperliquid_dex_type=binding.get("hyperliquidDexType"),
        market_type=binding.get("marketType"),
    )


def _subscription_ref_matches(left: Dict[str, Any], right: Dict[str, Any]) -> bool:
    keys = (
        "exchange",
        "account",
        "market_type",
        "symbol",
        "intent",
        "price_type",
        "price_env",
        "provider",
    )
    return all(_text(left.get(key)) == _text(right.get(key)) for key in keys)


def _pm_price_from_snapshot(snapshot: Dict[str, Any], price_type: Any) -> Optional[float]:
    normalized = _upper(price_type) or "LAST"
    key_map = {
        "BEST_BID": ("best_bid", "midpoint", "current_value"),
        "BEST_ASK": ("best_ask", "midpoint", "current_value"),
        "MID": ("midpoint", "current_value", "last_trade_price"),
        "LAST": ("last_trade_price", "current_value", "midpoint"),
    }
    for key in key_map.get(normalized, key_map["LAST"]):
        price = _number(_safe_dict(snapshot).get(key))
        if price is not None and price > 0:
            return price
    return None


def _existing_subscription_price(payload: Dict[str, Any]) -> Optional[float]:
    price_type = _upper(payload.get("priceType") or payload.get("price_type")) or "LAST"
    keys = (
        ("bestBid", "best_bid", "currentPrice", "current_price", "price", "lastPrice", "last_price")
        if price_type == "BEST_BID"
        else ("bestAsk", "best_ask", "currentPrice", "current_price", "price", "lastPrice", "last_price")
        if price_type == "BEST_ASK"
        else ("midpoint", "currentPrice", "current_price", "price", "lastPrice", "last_price")
        if price_type == "MID"
        else ("currentPrice", "current_price", "price", "lastPrice", "last_price", "lastTradePrice", "last_trade_price")
    )
    for key in keys:
        price = _number(payload.get(key))
        if price is not None and price > 0:
            return price
    return None


def _binding_from_existing_subscription_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    market_type = _text(payload.get("marketType") or payload.get("market_type")).upper()
    exchange = _text(payload.get("exchange")).lower()
    price_type = _upper(payload.get("priceType") or payload.get("price_type")) or "LAST"
    feed_id = _text(payload.get("feedId") or payload.get("feed_id"))
    price_env = _text(payload.get("priceEnv") or payload.get("price_env"))
    account = _text(
        payload.get("account")
        or payload.get("accountName")
        or payload.get("account_name")
        or payload.get("accountId")
        or payload.get("account_id")
    )
    account_id = _text(payload.get("accountId") or payload.get("account_id"))
    if account_id and (not exchange or not account) and "/" in account_id:
        exchange_from_id, account_from_id = account_id.split("/", 1)
        exchange = exchange or exchange_from_id.lower()
        account = account or account_from_id.strip()
    if market_type == "PM" or exchange in {"polymarket", "hyperliquid"}:
        provider = exchange if exchange in {"polymarket", "hyperliquid"} else "polymarket"
        token_id = _text(
            payload.get("tokenId")
            or payload.get("token_id")
            or payload.get("rawAssetId")
            or payload.get("raw_asset_id")
            or payload.get("symbol")
            or payload.get("eventIdentifier")
            or payload.get("event_identifier")
        )
        if not token_id:
            raise ValueError(fi18n("ui.backend.text.position_stats_subscription_pm_token_missing"))
        raw_asset_id = _text(payload.get("rawAssetId") or payload.get("raw_asset_id"))
        if provider == "hyperliquid" and not raw_asset_id:
            raw_asset_id = token_id
        return {
            "enabled": True,
            "freshness": "A",
            "assetClass": ASSET_CLASS_PREDICTION_MARKET,
            "marketTag": MARKET_TAG_PRED,
            "exchange": provider,
            "account": account,
            "marketType": "PM",
            "symbol": token_id,
            "subscriptionSymbol": token_id,
            "rawAssetId": raw_asset_id,
            "quoteCurrency": "",
            "priceType": price_type,
            "provider": provider,
            "sourceFeedId": feed_id,
            "priceEnv": price_env,
            "eventIdentifier": _text(payload.get("eventIdentifier") or payload.get("event_identifier") or token_id),
            "marketIdentifier": _text(payload.get("marketIdentifier") or payload.get("market_identifier")),
            "marketGroupLabel": _text(payload.get("marketGroupLabel") or payload.get("market_group_label")),
            "marketOptionLabel": _text(payload.get("marketOptionLabel") or payload.get("market_option_label")),
            "outcomeSide": _text(payload.get("outcomeSide") or payload.get("outcome_side")).upper(),
            "outcomeLabelDisplay": _text(payload.get("outcomeLabelDisplay") or payload.get("outcome_label_display")),
            "outcomeLabelRaw": _text(payload.get("outcomeLabelRaw") or payload.get("outcome_label_raw")),
            "displaySymbol": _text(payload.get("displaySymbol") or payload.get("display_symbol") or token_id),
            "verifiedAt": _now_iso(),
        }

    if market_type not in {"SPOT", "FUTURES"}:
        market_type = "FUTURES"
    symbol_input = _text(payload.get("symbol") or payload.get("displaySymbol") or payload.get("display_symbol"))
    raw_subscription_symbol = symbol_input
    quote_currency = _upper(payload.get("quoteCurrency") or payload.get("quote_currency"))
    symbol = _upper(symbol_input)
    if "/" in symbol:
        parts = symbol.split("/", 1)
        symbol = _upper(parts[0])
        quote_currency = quote_currency or _upper(parts[1])
    elif "_" in symbol:
        parts = symbol.split("_", 1)
        symbol = _upper(parts[0])
        quote_currency = quote_currency or _upper(parts[1])
    elif "-" in symbol:
        parts = symbol.split("-", 1)
        symbol = _upper(parts[0])
        quote_currency = quote_currency or _upper(parts[1])
    if not quote_currency:
        for quote in POSITION_STATS_VALUE_SYMBOL_QUOTE_SUFFIXES:
            if symbol.endswith(quote) and len(symbol) > len(quote):
                symbol = symbol[: -len(quote)]
                quote_currency = quote
                break
    if not exchange or not symbol:
        raise ValueError(fi18n("ui.backend.text.position_stats_subscription_exchange_symbol_missing"))
    market_tag = MARKET_TAG_SPOT if market_type == "SPOT" else MARKET_TAG_PERP
    if _is_spot_direct_exposure_symbol(exchange, symbol) and market_tag == MARKET_TAG_SPOT:
        quote_currency = ""
    else:
        quote_currency = quote_currency or _spot_quote(exchange)
    hyperliquid_dex_type = _text(payload.get("hyperliquidDexType") or payload.get("hyperliquid_dex_type"))
    return {
        "enabled": True,
        "freshness": "A",
        "assetClass": ASSET_CLASS_CRYPTO,
        "marketTag": market_tag,
        "exchange": exchange,
        "account": account,
        "marketType": market_type,
        "symbol": symbol,
        "subscriptionSymbol": raw_subscription_symbol,
        "quoteCurrency": quote_currency,
        "priceType": price_type,
        "sourceFeedId": feed_id,
        "priceEnv": price_env,
        "hyperliquidDexType": hyperliquid_dex_type if exchange == "hyperliquid" else "",
        "displaySymbol": _text(payload.get("displaySymbol") or payload.get("display_symbol")) or (
            f"{symbol}/{quote_currency}" if market_type == "SPOT" else f"{symbol}-{quote_currency}"
        ),
        "verifiedAt": _now_iso(),
    }


def _custom_item_base_symbol_from_state(item_id: str) -> str:
    item = _safe_dict(_safe_dict(_read_state().get("items")).get(_text(item_id)))
    return _custom_base_symbol(item)


def _align_custom_binding_to_item_value_unit(item_id: str, binding: Dict[str, Any]) -> Dict[str, Any]:
    base_symbol = _custom_item_base_symbol_from_state(item_id)
    if base_symbol not in POSITION_STATS_FIAT_VALUE_SYMBOLS:
        return binding
    if (
        _normalize_asset_class(binding.get("assetClass")) != ASSET_CLASS_CRYPTO
        or _normalize_market_tag(binding.get("marketTag")) != MARKET_TAG_SPOT
    ):
        return binding
    exchange = binding.get("exchange")
    if not _fiat_value_route(exchange, base_symbol):
        return binding
    return _normalize_custom_price_binding(
        {
            **binding,
            "symbol": base_symbol,
            "quoteCurrency": _spot_quote(exchange),
            "marketTag": MARKET_TAG_SPOT,
            "marketType": "SPOT",
            "displaySymbol": base_symbol,
            "lastPrice": None,
            "lastPriceUpdatedAt": "",
        }
    )


def _push_component(aggregate_map: Dict[str, Dict[str, Any]], component: Dict[str, Any]) -> None:
    qty = _number(component.get("quantityAbs"))
    if not component.get("symbol") or qty is None or qty <= 0:
        return
    if _is_crypto_spot_component(component) and not _upper(component.get("quoteCurrency")):
        component["quoteCurrency"] = _component_subscription_quote(component)
    source_key = _source_key(component)
    component["sourceKey"] = source_key
    component["componentPriceKey"] = component.get("componentPriceKey") or _price_key(component)
    if source_key not in aggregate_map:
        market_tag = _normalize_market_tag(component.get("marketTag"))
        is_prediction_outcome = _normalize_asset_class(component.get("assetClass")) == ASSET_CLASS_PREDICTION_MARKET and market_tag == MARKET_TAG_PRED
        display_name = (
            _text(component.get("displayName"))
            or (
                _text(component.get("symbol"))
                if is_prediction_outcome
                else _upper(component.get("symbol"))
                if market_tag == MARKET_TAG_SPOT
                else f"{_upper(component.get('symbol'))}-{_upper(component.get('quoteCurrency'))}"
            )
        )
        aggregate_map[source_key] = {
            "sourceKey": source_key,
            "kind": SOURCE_KIND_RUNTIME,
            "assetClass": _normalize_asset_class(component.get("assetClass")),
            "marketTag": market_tag,
            "direction": _text(component.get("direction")),
            "displayName": display_name,
            "baseSymbol": _text(component.get("symbol")) if is_prediction_outcome else _upper(component.get("symbol")),
            "pairSymbol": (
                _text(component.get("symbol"))
                if is_prediction_outcome
                else _upper(component.get("symbol"))
                if market_tag == MARKET_TAG_SPOT
                else f"{_upper(component.get('symbol'))}{_upper(component.get('quoteCurrency'))}"
            ),
            "symbolTag": (
                _text(component.get("symbolTag"))
                or (
                    _text(component.get("symbol"))
                    if is_prediction_outcome
                    else _upper(component.get("symbol"))
                    if market_tag == MARKET_TAG_SPOT
                    else f"{_upper(component.get('symbol'))}{_upper(component.get('quoteCurrency'))}"
                )
            ),
            "components": [],
        }
    aggregate_map[source_key]["components"].append(component)


def _prediction_direction(row: Dict[str, Any]) -> str:
    raw_text = _upper(row.get("outcome_label_raw") or row.get("outcome") or row.get("outcome_label_display"))
    display_text = _upper(row.get("outcome_label_display"))
    try:
        index_value = int(row.get("outcome_index"))
    except Exception:
        index_value = 0
    if raw_text == DIRECTION_NO or display_text == DIRECTION_NO or index_value == 1:
        return DIRECTION_NO
    return DIRECTION_YES


def _runtime_account_items() -> List[Dict[str, Any]]:
    summary = module_position.build_runtime_summary()
    items = _safe_list(summary.get("items"))
    deduped: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        key = _text(item.get("account_id")) or "|".join(
            [_text(item.get("exchange")).lower(), _text(item.get("account"))]
        )
        if key in seen_ids:
            continue
        seen_ids.add(key)
        deduped.append(item)
    return deduped


def _order_runtime_account_items() -> List[Dict[str, Any]]:
    if not callable(build_order_runtime_summary):
        return []
    try:
        summary = build_order_runtime_summary() or {}
    except Exception:
        return []
    return _safe_list(_safe_dict(summary).get("items"))


def _accumulate_open_order_quote_component(
    grouped: Dict[str, Dict[str, Any]],
    *,
    asset_class: str,
    symbol: str,
    value: float,
    exchange: str,
    account: str,
    account_id: str,
    account_desc: str,
    updated_at: str,
) -> None:
    normalized_symbol = _upper(symbol)
    if not normalized_symbol or value <= 0:
        return
    group_key = "|".join([asset_class, normalized_symbol])
    group = grouped.setdefault(
        group_key,
        {
            "assetClass": asset_class,
            "symbol": normalized_symbol,
            "quantity": 0.0,
            "sourceValues": {},
            "sourceDetails": {},
            "updatedAtList": [],
        },
    )
    source_key = "|".join([exchange, account_id or account])
    group["quantity"] += value
    group["sourceValues"][source_key] = group["sourceValues"].get(source_key, 0.0) + value
    group["sourceDetails"][source_key] = {
        "exchange": exchange,
        "account": account,
        "accountId": account_id,
        "accountDesc": account_desc,
    }
    if updated_at:
        group["updatedAtList"].append(updated_at)


def _should_include_open_order_quote_row(exchange: str, market_type: str, row_data: Dict[str, Any]) -> bool:
    normalized_exchange = _text(exchange).lower()
    normalized_market_type = _text(market_type).upper()
    direction = _text(row_data.get("direction") or row_data.get("side")).upper()
    if normalized_market_type == "PM" or normalized_exchange in {"polymarket", "hyperliquid"}:
        return direction == "BUY"
    if normalized_market_type == "SPOT":
        return direction == "BUY"
    if normalized_market_type == "FUTURES":
        return direction in {"OPEN_LONG", "OPEN_SHORT"}
    return False


def _representative_open_order_source(group: Dict[str, Any]) -> Dict[str, Any]:
    source_values = _safe_dict(group.get("sourceValues"))
    source_details = _safe_dict(group.get("sourceDetails"))
    if not source_values:
        return {}
    source_key = sorted(
        source_values.keys(),
        key=lambda key: (
            -float(source_values.get(key) or 0.0),
            _text(_safe_dict(source_details.get(key)).get("exchange")),
            _text(_safe_dict(source_details.get(key)).get("accountId")),
            _text(_safe_dict(source_details.get(key)).get("account")),
        ),
    )[0]
    return _safe_dict(source_details.get(source_key))


def _build_open_order_quote_components(account_enabled: Dict[str, Any]) -> List[Dict[str, Any]]:
    grouped: Dict[str, Dict[str, Any]] = {}
    for account_item in _order_runtime_account_items():
        account_id = _text(account_item.get("account_id"))
        if not account_id or not bool(account_enabled.get(account_id, False)):
            continue
        exchange = _text(account_item.get("exchange")).lower()
        account = _text(account_item.get("account"))
        account_desc = _text(account_item.get("account_desc") or account_id)
        markets = _safe_dict(account_item.get("markets"))
        market_types = tuple(market_type for market_type in ("FUTURES", "SPOT", "PM") if market_type in markets)

        for market_type in market_types:
            bucket = _safe_dict(markets.get(market_type))
            if not bucket.get("client_connected"):
                continue
            updated_at = _text(bucket.get("last_refresh_finished_at") or bucket.get("last_refresh_started_at"))
            for row in _safe_list(bucket.get("orders")):
                row_data = _safe_dict(row)
                if not _should_include_open_order_quote_row(exchange, market_type, row_data):
                    continue
                value = _number(row_data.get("value"))
                if value is None or value <= 0:
                    continue
                if market_type == "PM":
                    asset_class = ASSET_CLASS_PREDICTION_MARKET
                    symbol = POSITION_STATS_EXPOSURE_UNIT
                else:
                    asset_class = ASSET_CLASS_CRYPTO
                    symbol = _upper(row_data.get("quote"))
                _accumulate_open_order_quote_component(
                    grouped,
                    asset_class=asset_class,
                    symbol=symbol,
                    value=abs(float(value)),
                    exchange=exchange,
                    account=account,
                    account_id=account_id,
                    account_desc=account_desc,
                    updated_at=updated_at,
                )

    components = []
    for group in grouped.values():
        source = _representative_open_order_source(group)
        symbol = _upper(group.get("symbol"))
        quantity = abs(float(group.get("quantity") or 0.0))
        if not source or not symbol or quantity <= 0:
            continue
        asset_class = _normalize_asset_class(group.get("assetClass"))
        is_prediction_market = asset_class == ASSET_CLASS_PREDICTION_MARKET
        component = {
            "assetClass": asset_class,
            "exchange": _text(source.get("exchange")).lower(),
            "account": _text(source.get("account")),
            "accountId": _text(source.get("accountId")),
            "accountDesc": _text(source.get("accountDesc") or source.get("accountId")),
            "marketTag": MARKET_TAG_SPOT,
            "marketType": "SPOT",
            "focusMarketType": "PM" if is_prediction_market else "SPOT",
            "direction": DIRECTION_LONG,
            "symbol": symbol,
            "positionSymbol": symbol,
            "displaySymbol": symbol,
            "quoteCurrency": "" if is_prediction_market else DEFAULT_SPOT_QUOTE,
            "hyperliquidDexType": "",
            "quantityAbs": quantity,
            "signedQuantity": quantity,
            "avgPrice": None,
            "margin": 0,
            "updatedAt": _latest_updated_at(group.get("updatedAtList") or []),
            "isOpenOrderQuote": True,
            "openOrderQuote": symbol,
            "sourceLabel": "",
            "sourceLabelKey": POSITION_STATS_ORDER_SOURCE_LABEL_KEY,
        }
        if is_prediction_market:
            component.update(
                {
                    "currentValue": quantity,
                    "pnl": None,
                    "componentPriceKey": "",
                    "currentPrice": 1,
                    "symbolTag": symbol,
                }
            )
        components.append(component)

    components.sort(key=lambda item: (_format_asset_class_tag(item.get("assetClass")), _upper(item.get("symbol"))))
    return components


def _build_runtime_entries(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    aggregate_map: Dict[str, Dict[str, Any]] = {}
    account_enabled = _safe_dict(state.get("account_enabled"))

    for account_item in _runtime_account_items():
        account_id = _text(account_item.get("account_id"))
        if not account_id or not bool(account_enabled.get(account_id, False)):
            continue
        exchange = _text(account_item.get("exchange")).lower()
        is_hl_exchange = _is_hyperliquid_exchange(exchange)
        account = _text(account_item.get("account"))
        account_desc = _text(account_item.get("account_desc") or account_id)
        is_demo_account = bool(account_item.get("local_account_is_demo", False))
        markets = _safe_dict(account_item.get("markets"))
        pm_bucket = _safe_dict(markets.get("PM"))
        pm_position_token_ids: set[str] = set()
        if pm_bucket.get("client_connected"):
            for row in _safe_list(pm_bucket.get("positions")):
                row_data = _safe_dict(row)
                token_id = _text(
                    row_data.get("raw_asset_id")
                    or row_data.get("rawAssetId")
                    or row_data.get("token_id")
                    or row_data.get("position_key")
                )
                if token_id:
                    pm_position_token_ids.add(token_id)

        futures_bucket = _safe_dict(markets.get("FUTURES"))
        if futures_bucket.get("client_connected"):
            for row in _safe_list(futures_bucket.get("positions")):
                symbol = _upper(_safe_dict(row).get("symbol"))
                quote = _upper(_safe_dict(row).get("quote_currency"))
                dex_type = _text(_safe_dict(row).get("hyperliquid_dex_type"))
                updated_at = _text(_safe_dict(row).get("updated_at"))
                long_qty = abs(float(_safe_dict(row).get("long") or 0))
                short_qty = abs(float(_safe_dict(row).get("short") or 0))
                _push_component(
                    aggregate_map,
                    {
                        "assetClass": ASSET_CLASS_CRYPTO,
                        "exchange": exchange,
                        "account": account,
                        "accountId": account_id,
                        "accountDesc": account_desc,
                        "marketTag": MARKET_TAG_PERP,
                        "marketType": "FUTURES",
                        "direction": DIRECTION_LONG,
                        "symbol": symbol,
                        "quoteCurrency": quote,
                        "hyperliquidDexType": dex_type,
                        "quantityAbs": long_qty,
                        "signedQuantity": long_qty,
                        "avgPrice": _number(_safe_dict(row).get("long_entry")),
                        "margin": _number(_safe_dict(row).get("long_margin")),
                        "updatedAt": updated_at,
                    },
                )
                _push_component(
                    aggregate_map,
                    {
                        "assetClass": ASSET_CLASS_CRYPTO,
                        "exchange": exchange,
                        "account": account,
                        "accountId": account_id,
                        "accountDesc": account_desc,
                        "marketTag": MARKET_TAG_PERP,
                        "marketType": "FUTURES",
                        "direction": DIRECTION_SHORT,
                        "symbol": symbol,
                        "quoteCurrency": quote,
                        "hyperliquidDexType": dex_type,
                        "quantityAbs": short_qty,
                        "signedQuantity": -short_qty,
                        "avgPrice": _number(_safe_dict(row).get("short_entry")),
                        "margin": _number(_safe_dict(row).get("short_margin")),
                        "updatedAt": updated_at,
                    },
                )

        for balance_market_type in ("SPOT", "FUTURES"):
            balance_bucket = _safe_dict(markets.get(balance_market_type))
            if not balance_bucket.get("client_connected"):
                continue
            for row in _safe_list(balance_bucket.get("asset_balances")):
                row_data = _safe_dict(row)
                symbol = _upper(row_data.get("asset"))
                if _is_position_stats_value_unit_symbol(symbol, state) != (balance_market_type == "FUTURES"):
                    continue
                amount_key = "available_amount" if _is_position_stats_value_unit_symbol(symbol, state) else "total_amount"
                amount = _number(row_data[amount_key])
                quantity = abs(float(amount or 0))
                _push_component(
                    aggregate_map,
                    {
                        "assetClass": ASSET_CLASS_CRYPTO,
                        "exchange": exchange,
                        "account": account,
                        "accountId": account_id,
                        "accountDesc": account_desc,
                        "marketTag": MARKET_TAG_SPOT,
                        "marketType": "SPOT",
                        "direction": DIRECTION_LONG,
                        "symbol": symbol,
                        "positionSymbol": symbol,
                        "displaySymbol": symbol,
                        "quoteCurrency": _spot_quote(exchange),
                        "hyperliquidDexType": "",
                        "quantityAbs": quantity,
                        "signedQuantity": quantity,
                        "avgPrice": (
                            _number(row_data.get("avg_price"))
                            if not _is_position_stats_value_unit_symbol(symbol, state)
                            else None
                        ),
                        "margin": 0,
                        "updatedAt": _text(row_data.get("updated_at")),
                        "isPositionBalance": True,
                        "positionRefreshMarketType": balance_market_type,
                        "positionBalanceAccountType": _text(row_data.get("account_type")),
                        "positionBalanceAccountTypeLabel": _text(row_data.get("account_type_label")),
                    },
                )

        spot_bucket = _safe_dict(markets.get("SPOT"))
        if spot_bucket.get("client_connected"):
            for row in _safe_list(spot_bucket.get("positions")):
                row_data = _safe_dict(row)
                raw_symbol_text = _text(row_data.get("symbol"))
                outcome_raw_asset_id = (
                    _hyperliquid_outcome_raw_asset_id(raw_symbol_text)
                    if is_hl_exchange
                    else ""
                )
                if outcome_raw_asset_id:
                    if outcome_raw_asset_id in pm_position_token_ids:
                        continue
                    quantity = abs(float(row_data.get("long") or 0))
                    updated_at = _text(row_data.get("updated_at"))
                    _push_component(
                        aggregate_map,
                        {
                            "assetClass": ASSET_CLASS_PREDICTION_MARKET,
                            "exchange": exchange,
                            "account": account,
                            "accountId": account_id,
                            "accountDesc": account_desc,
                            "marketTag": MARKET_TAG_PRED,
                            "marketType": "PM",
                            "direction": DIRECTION_LONG,
                            "symbol": outcome_raw_asset_id,
                            "symbolLabel": outcome_raw_asset_id,
                            "positionSymbol": outcome_raw_asset_id,
                            "displaySymbol": outcome_raw_asset_id,
                            "quoteCurrency": "",
                            "hyperliquidDexType": "",
                            "quantityAbs": quantity,
                            "signedQuantity": quantity,
                            "avgPrice": None,
                            "margin": 0,
                            "currentValue": None,
                            "pnl": None,
                            "displayName": outcome_raw_asset_id,
                            "symbolTag": outcome_raw_asset_id,
                            "componentPriceKey": "",
                            "currentPrice": None,
                            "updatedAt": updated_at,
                        },
                    )
                    continue

                raw_symbol = _upper(raw_symbol_text)
                if _is_binance_earn_spot_symbol(
                    exchange,
                    is_demo_account,
                    raw_symbol,
                ):
                    continue
                symbol = raw_symbol
                quantity = abs(float(_safe_dict(row).get("long") or 0))
                updated_at = _text(_safe_dict(row).get("updated_at"))
                _push_component(
                    aggregate_map,
                    {
                        "assetClass": ASSET_CLASS_CRYPTO,
                        "exchange": exchange,
                        "account": account,
                        "accountId": account_id,
                        "accountDesc": account_desc,
                        "marketTag": MARKET_TAG_SPOT,
                        "marketType": "SPOT",
                        "direction": DIRECTION_LONG,
                        "symbol": symbol,
                        "positionSymbol": raw_symbol,
                        "displaySymbol": "",
                        "positionRefreshMarketType": "SPOT" if spot_bucket.get("position_data_uses_separate_cache") else "",
                        "quoteCurrency": _spot_quote(exchange),
                        "hyperliquidDexType": "",
                        "quantityAbs": quantity,
                        "signedQuantity": quantity,
                        "avgPrice": _number(
                            _safe_dict(row).get("avg_price")
                            if _safe_dict(row).get("avg_price") is not None
                            else _safe_dict(row).get("long_entry")
                        ),
                        "margin": 0,
                        "updatedAt": updated_at,
                    },
                )

            for row in _safe_list(spot_bucket.get("earn_positions")):
                row_data = _safe_dict(row)
                if _text(row_data.get("category")).upper() == "ONCHAIN":
                    continue
                symbol = _upper(row_data.get("asset"))
                amount = _number(row_data.get("amount"))
                if amount is None:
                    amount = _number(_text(row_data.get("amount_text")).replace(",", ""))
                quantity = abs(float(amount or 0))
                position_key = _text(row_data.get("position_key"))
                display_name = _text(row_data.get("display_name"))
                _push_component(
                    aggregate_map,
                    {
                        "assetClass": ASSET_CLASS_CRYPTO,
                        "exchange": exchange,
                        "account": account,
                        "accountId": account_id,
                        "accountDesc": account_desc,
                        "marketTag": MARKET_TAG_SPOT,
                        "marketType": "SPOT",
                        "direction": DIRECTION_LONG,
                        "symbol": symbol,
                        "positionSymbol": symbol,
                        "displaySymbol": symbol,
                        "quoteCurrency": _spot_quote(exchange),
                        "hyperliquidDexType": "",
                        "quantityAbs": quantity,
                        "signedQuantity": quantity,
                        "avgPrice": None,
                        "margin": 0,
                        "updatedAt": _text(row_data.get("updated_at")),
                        "isEarnPosition": True,
                        "earnNature": _text(row_data.get("earnNature") or row_data.get("earn_nature")).upper(),
                        "earnPositionKey": position_key,
                        "positionBalanceAccountType": _text(row_data.get("account_type")) or "earn",
                        "positionBalanceAccountTypeLabel": display_name or _text(row_data.get("account_type_label")),
                    },
                )

        if pm_bucket.get("client_connected"):
            for row in _safe_list(pm_bucket.get("positions")):
                row_data = _safe_dict(row)
                token_id = _text(
                    row_data.get("raw_asset_id")
                    or row_data.get("rawAssetId")
                    or row_data.get("token_id")
                    or row_data.get("position_key")
                )
                quantity = float(row_data.get("position_size") if row_data.get("position_size") is not None else row_data.get("long") or 0)
                avg_price = _number(row_data.get("avg_price") if row_data.get("avg_price") is not None else row_data.get("long_entry"))
                current_price = _number(row_data.get("current_price") or row_data.get("last_trade_price") or row_data.get("midpoint"))
                raw_current_value = _number(row_data.get("current_value") or row_data.get("value"))
                current_value = raw_current_value if raw_current_value is not None else (current_price * quantity if current_price is not None else None)
                avg_value = avg_price * quantity if avg_price is not None else None
                _push_component(
                    aggregate_map,
                    {
                        "assetClass": ASSET_CLASS_PREDICTION_MARKET,
                        "exchange": exchange,
                        "account": account,
                        "accountId": account_id,
                        "accountDesc": account_desc,
                        "marketTag": MARKET_TAG_PRED,
                        "marketType": "PM",
                        "direction": DIRECTION_LONG if is_hl_exchange else _prediction_direction(row_data),
                        "symbol": token_id,
                        "symbolLabel": token_id,
                        "positionSymbol": token_id,
                        "displaySymbol": token_id,
                        "quoteCurrency": "",
                        "hyperliquidDexType": "",
                        "quantityAbs": abs(quantity),
                        "signedQuantity": abs(quantity),
                        "avgPrice": avg_price,
                        "margin": 0,
                        "currentValue": current_value,
                        "pnl": current_value - avg_value if current_value is not None and avg_value is not None else None,
                        "displayName": _text(
                            row_data.get("market_title")
                            or row_data.get("display_symbol")
                            or row_data.get("market_identifier")
                            or token_id
                        ),
                        "symbolTag": token_id,
                        "componentPriceKey": "",
                        "currentPrice": current_price,
                        "updatedAt": _text(row_data.get("updated_at")),
                    },
                )

            for row in _safe_list(pm_bucket.get("asset_balances")):
                row_data = _safe_dict(row)
                symbol = _upper(row_data.get("asset"))
                amount = _number(row_data.get("amount"))
                if amount is None:
                    amount = _number(_text(row_data.get("amount_text")).replace(",", ""))
                quantity = abs(float(amount or 0))
                _push_component(
                    aggregate_map,
                    {
                        "assetClass": ASSET_CLASS_PREDICTION_MARKET,
                        "exchange": exchange,
                        "account": account,
                        "accountId": account_id,
                        "accountDesc": account_desc,
                        "marketTag": MARKET_TAG_SPOT,
                        "marketType": "SPOT",
                        "focusMarketType": "PM",
                        "direction": DIRECTION_LONG,
                        "symbol": symbol,
                        "quoteCurrency": "",
                        "hyperliquidDexType": "",
                        "quantityAbs": quantity,
                        "signedQuantity": quantity,
                        "avgPrice": None,
                        "margin": 0,
                        "currentValue": quantity,
                        "pnl": None,
                        "displayName": symbol,
                        "symbolTag": symbol,
                        "componentPriceKey": "",
                        "currentPrice": 1,
                        "updatedAt": _text(row_data.get("updated_at")),
                        "isPositionBalance": True,
                        "positionBalanceAccountType": _text(row_data.get("account_type")),
                        "positionBalanceAccountTypeLabel": _text(row_data.get("account_type_label")),
                    },
                )

    for component in _build_open_order_quote_components(account_enabled):
        _push_component(aggregate_map, component)

    entries = _filter_runtime_entries_by_asset_filter(aggregate_map.values(), state)
    entries.sort(key=lambda item: (item.get("marketTag") or "", item.get("displayName") or "", item.get("direction") or ""))
    return entries


def _registered_runtime_item_ids(state: Dict[str, Any], runtime_entries: List[Dict[str, Any]]) -> set[str]:
    return {f"runtime:{entry['sourceKey']}" for entry in runtime_entries}


def _ensure_state_layout(state: Dict[str, Any], runtime_entries: List[Dict[str, Any]]) -> Dict[str, Any]:
    state = _normalize_state(state)
    runtime_item_ids = _registered_runtime_item_ids(state, runtime_entries)
    existing_custom_ids = set(_safe_dict(state.get("items")).keys())
    valid_ids = runtime_item_ids | existing_custom_ids

    if not _safe_list(state.get("sections")):
        state["sections"] = [_default_section(1)]
    cleaned_sections = []
    attached = set()
    for section in _safe_list(state.get("sections")):
        section_data = {
            **section,
            "item_ids": [],
        }
        for item_id in _safe_list(section.get("item_ids")):
            normalized = _text(item_id)
            if not normalized or normalized not in valid_ids or normalized in attached:
                continue
            section_data["item_ids"].append(normalized)
            attached.add(normalized)
        cleaned_sections.append(section_data)
    if not cleaned_sections:
        cleaned_sections = [_default_section(1)]

    first_section = cleaned_sections[0]
    for item_id in sorted(runtime_item_ids):
        if item_id not in attached:
            first_section["item_ids"].append(item_id)
            attached.add(item_id)
    for item_id in sorted(existing_custom_ids):
        if item_id not in attached:
            first_section["item_ids"].insert(0, item_id)
            attached.add(item_id)

    state["sections"] = cleaned_sections
    state["item_checked"] = {
        key: bool(value)
        for key, value in _safe_dict(state.get("item_checked")).items()
        if key in valid_ids or key.startswith(f"{POSITION_STATS_AGGREGATE_PREFIX}:")
    }
    state["item_freshness"] = {
        key: _normalize_freshness(value)
        for key, value in _safe_dict(state.get("item_freshness")).items()
        if key in valid_ids or key.startswith(f"{POSITION_STATS_AGGREGATE_PREFIX}:")
    }
    return state


def _prepare_runtime_state(
    state: Dict[str, Any], runtime_entries: Optional[List[Dict[str, Any]]] = None,
) -> tuple[List[Dict[str, Any]], Dict[str, Any], Optional[List[Dict[str, Any]]]]:
    if runtime_entries is None:
        runtime_entries = _build_runtime_entries(state)
    next_state = _ensure_state_layout(state, runtime_entries)
    display_sections = _build_display_sections_for_state(next_state, runtime_entries)
    freshness_changed = _sync_hidden_small_membership_and_freshness(next_state, display_sections)
    bindings_changed = _apply_custom_binding_snapshots(next_state)
    if freshness_changed or bindings_changed:
        display_sections = None
    return runtime_entries, next_state, display_sections


def _sync_runtime_state() -> tuple[Dict[str, Any], List[Dict[str, Any]], Optional[List[Dict[str, Any]]]]:
    with STATE_LOCK:
        state = _read_state_unlocked()
        runtime_entries, next_state, display_sections = _prepare_runtime_state(state)
        if next_state != state:
            _write_state_unlocked(next_state)
            # Reapply state rules to the saved layout before serving the response.
            return next_state, runtime_entries, None
        return state, runtime_entries, display_sections


def _snapshot_price(component: Dict[str, Any], state: Dict[str, Any]) -> Optional[float]:
    price_key = _text(component.get("componentPriceKey"))
    snapshot = _safe_dict(_safe_dict(state.get("price_snapshots")).get(price_key))
    price = _number(snapshot.get("price"))
    if price and price > 0:
        return price
    return _number(component.get("currentPrice"))


def _snapshot_price_by_key(price_key: Any, state: Dict[str, Any]) -> Optional[float]:
    snapshot = _safe_dict(_safe_dict(state.get("price_snapshots")).get(_text(price_key)))
    price = _number(snapshot.get("price"))
    return price if price and price > 0 else None


def _usdc_usdt_rate_price(component: Dict[str, Any], state: Dict[str, Any]) -> Optional[float]:
    rate_price = _snapshot_price_by_key(_component_exposure_rate_price_key(component), state)
    return rate_price if rate_price is not None and rate_price > 0 else None


def _usdc_usdt_rate_price_for_binding(item_id: str, binding: Dict[str, Any], state: Dict[str, Any]) -> Optional[float]:
    rate_price = _snapshot_price_by_key(_custom_binding_exposure_rate_price_key(item_id, binding), state)
    return rate_price if rate_price is not None and rate_price > 0 else None


def _fiat_exposure_unit_price_for_component(component: Dict[str, Any], state: Dict[str, Any]) -> Optional[float]:
    route = _component_fiat_value_route(component)
    if not _text(route.get("kind")):
        return None
    usdc_usdt = _usdc_usdt_rate_price(component, state)
    route_prices = {
        route_name: _snapshot_price_by_key(_component_fiat_route_price_key(component, route_base, route_quote), state)
        for route_name, route_base, route_quote in _fiat_route_pairs(route)
    }
    return _fiat_exposure_unit_price(route, usdc_usdt, route_prices)


def _fiat_exposure_unit_price_for_binding(
    item_id: str,
    binding: Dict[str, Any],
    state: Dict[str, Any],
) -> Optional[float]:
    route = _binding_fiat_value_route(binding)
    if not _text(route.get("kind")):
        return None
    usdc_usdt = _usdc_usdt_rate_price_for_binding(item_id, binding, state)
    route_prices = {
        route_name: _snapshot_price_by_key(
            _custom_binding_fiat_route_price_key(item_id, binding, route_base, route_quote),
            state,
        )
        for route_name, route_base, route_quote in _fiat_route_pairs(route)
    }
    return _fiat_exposure_unit_price(route, usdc_usdt, route_prices)


def _exposure_unit_price_for_component(component: Dict[str, Any], state: Dict[str, Any]) -> Optional[float]:
    if _is_prediction_market_component(component):
        return _number(component.get("currentPrice"))

    latest_price = _snapshot_price(component, state)
    symbol = _upper(component.get("symbol"))
    exchange = component.get("exchange")
    quote_currency = _component_pricing_quote(component)

    if _is_exposure_unit_symbol(symbol):
        return 1.0

    if _component_fiat_value_route(component):
        return _fiat_exposure_unit_price_for_component(component, state)

    if _is_spot_rate_only_component(component, state):
        rate_price = _snapshot_price_by_key(_component_exposure_rate_price_key(component), state)
        if rate_price is None or rate_price <= 0:
            return None
        return 1.0 / rate_price

    if _is_exposure_rate_pair(symbol, quote_currency):
        return latest_price

    if (latest_price is None or latest_price <= 0) and _can_fallback_stablecoin_usdt_price(component):
        latest_price = 1.0

    if latest_price is None or latest_price <= 0:
        return None

    if not _requires_exposure_rate_conversion(exchange, quote_currency):
        return latest_price

    rate_price = _snapshot_price_by_key(_component_exposure_rate_price_key(component), state)
    if rate_price is None or rate_price <= 0:
        return None
    return latest_price / rate_price


def _latest_price_in_exposure_unit_for_binding(
    item_id: str,
    binding: Dict[str, Any],
    latest_price: Any,
    state: Dict[str, Any],
) -> Optional[float]:
    market_tag = _normalize_market_tag(binding.get("marketTag"))
    if market_tag == MARKET_TAG_PRED:
        price = _number(latest_price)
        return price if price and price > 0 else None

    symbol = _upper(binding.get("symbol"))
    quote_currency = _upper(binding.get("quoteCurrency"))
    exchange = binding.get("exchange")
    price = _number(latest_price)

    if _is_exposure_unit_symbol(symbol):
        return 1.0

    if _binding_fiat_value_route(binding):
        return _fiat_exposure_unit_price_for_binding(item_id, binding, state)

    if _is_spot_rate_only_binding(binding, state):
        rate_price = _snapshot_price_by_key(_custom_binding_exposure_rate_price_key(item_id, binding), state)
        if rate_price is None or rate_price <= 0:
            return None
        return 1.0 / rate_price

    if _is_exposure_rate_pair(symbol, quote_currency):
        return price if price and price > 0 else None

    if price is None or price <= 0:
        return None

    if not _requires_exposure_rate_conversion(exchange, quote_currency):
        return price

    rate_price = _snapshot_price_by_key(_custom_binding_exposure_rate_price_key(item_id, binding), state)
    if rate_price is None or rate_price <= 0:
        return None
    return price / rate_price


def _component_updated_at(component: Dict[str, Any], state: Dict[str, Any]) -> str:
    snapshot = _safe_dict(_safe_dict(state.get("price_snapshots")).get(_text(component.get("componentPriceKey"))))
    rate_snapshot = _safe_dict(
        _safe_dict(state.get("price_snapshots")).get(_component_exposure_rate_price_key(component))
    )
    fiat_route_updated_at = []
    for _, route_base, route_quote in _fiat_route_pairs(_component_fiat_value_route(component)):
        route_snapshot = _safe_dict(
            _safe_dict(state.get("price_snapshots")).get(
                _component_fiat_route_price_key(component, route_base, route_quote)
            )
        )
        fiat_route_updated_at.append(route_snapshot.get("updatedAt"))
    return _latest_updated_at(
        [component.get("updatedAt"), snapshot.get("updatedAt"), rate_snapshot.get("updatedAt")]
        + fiat_route_updated_at
    )


def _entry_metrics_from_components(components: List[Dict[str, Any]], market_tag: str, state: Dict[str, Any]) -> Dict[str, Any]:
    total_quantity = 0.0
    total_notional = 0.0
    total_margin = 0.0
    total_pnl = 0.0
    has_complete_exposure = bool(components)
    has_complete_quantity = bool(components)
    has_any_pnl = False
    has_complete_margin = True
    has_any_margin = False
    all_prediction_market_components = bool(components)

    for component in components:
        if not _is_prediction_market_component(component):
            all_prediction_market_components = False
        signed_qty = float(component.get("signedQuantity") or 0)
        total_quantity += signed_qty
        if _is_prediction_market_component(component):
            exposure = _number(component.get("currentValue"))
            pnl = _number(component.get("pnl"))
            if exposure is None:
                has_complete_exposure = False
            else:
                total_notional += exposure
            if pnl is not None:
                has_any_pnl = True
                total_pnl += pnl
            continue

        latest_price = _snapshot_price(component, state)
        exposure_unit_price = _exposure_unit_price_for_component(component, state)
        if exposure_unit_price is None or exposure_unit_price <= 0:
            has_complete_exposure = False
        else:
            if market_tag == MARKET_TAG_SPOT:
                total_notional += abs(signed_qty) * exposure_unit_price
            else:
                total_notional += signed_qty * exposure_unit_price

        if market_tag == MARKET_TAG_PERP:
            margin = _number(component.get("margin"))
            if margin is not None and margin > 0:
                total_margin += margin
                has_any_margin = True
            else:
                has_complete_margin = False

            avg_price = _number(component.get("avgPrice"))
            quantity_abs = abs(float(component.get("quantityAbs") or 0))
            if avg_price is not None and avg_price > 0 and exposure_unit_price is not None and exposure_unit_price > 0:
                has_any_pnl = True
                if component.get("direction") == DIRECTION_SHORT:
                    total_pnl += (avg_price - exposure_unit_price) * quantity_abs
                else:
                    total_pnl += (exposure_unit_price - avg_price) * quantity_abs
        elif market_tag == MARKET_TAG_SPOT:
            avg_price = _number(component.get("avgPrice"))
            quantity_abs = abs(float(component.get("quantityAbs") or 0))
            if avg_price is not None and avg_price > 0 and exposure_unit_price is not None and exposure_unit_price > 0:
                has_any_pnl = True
                total_pnl += (exposure_unit_price - avg_price) * quantity_abs
        else:
            continue

    leverage = 1 if market_tag == MARKET_TAG_SPOT or all_prediction_market_components else None
    if market_tag == MARKET_TAG_PERP and has_complete_margin and has_any_margin and has_complete_exposure and total_margin > 0:
        leverage = abs(total_notional) / max(total_margin, 1e-12)

    return {
        "exposure": total_notional if has_complete_exposure else None,
        "quantity": total_quantity if has_complete_quantity else None,
        "pnl": total_pnl if has_any_pnl else None,
        "leverage": leverage,
    }


def _parse_metric_text(value: Any) -> Optional[float]:
    text = _text(value).replace(",", "").replace(" ", "")
    text = text[:-1] if text.lower().endswith(("u", "x")) else text
    return _number(text)


def _custom_metrics(item: Dict[str, Any], state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    binding = _safe_dict(item.get("priceBinding"))
    asset_class = _normalize_asset_class(item.get("assetClass") or binding.get("assetClass"))
    if binding.get("enabled"):
        quantity = _parse_metric_text(item.get("quantityText"))
        avg_price = _parse_metric_text(item.get("avgPriceText"))
        latest_price = _number(binding.get("lastPrice"))
        leverage = _parse_metric_text(item.get("leverageText"))
        direction = _normalize_direction(item.get("direction"))
        market_tag = _normalize_market_tag(item.get("marketTag") or binding.get("marketTag"))
        is_prediction_market_event = _normalize_market_tag(binding.get("marketTag")) == MARKET_TAG_PRED
        if market_tag == MARKET_TAG_SPOT or is_prediction_market_event:
            leverage = 1
        exposure = None
        pnl = None
        uses_directional_pnl = (
            market_tag == MARKET_TAG_PERP
            and asset_class in {ASSET_CLASS_CRYPTO, ASSET_CLASS_TRADFI}
            and not is_prediction_market_event
        )
        signed_quantity = -abs(quantity) if quantity is not None and uses_directional_pnl and direction == DIRECTION_SHORT else abs(quantity) if quantity is not None else None
        exposure_unit_price = _latest_price_in_exposure_unit_for_binding(
            _text(item.get("id")),
            binding,
            latest_price,
            state or _read_state(),
        )
        if quantity is not None and exposure_unit_price is not None and exposure_unit_price > 0:
            exposure_abs = abs(signed_quantity) * exposure_unit_price
            exposure = exposure_abs if market_tag == MARKET_TAG_SPOT or is_prediction_market_event else signed_quantity * exposure_unit_price
            if avg_price is not None and avg_price > 0:
                pnl = (avg_price - exposure_unit_price) * abs(quantity) if uses_directional_pnl and signed_quantity < 0 else (exposure_unit_price - avg_price) * abs(quantity)
        return {
            "exposure": exposure,
            "quantity": (-abs(quantity) if uses_directional_pnl and direction == DIRECTION_SHORT else abs(quantity)) if quantity is not None else None,
            "pnl": pnl,
            "leverage": leverage,
        }
    quantity = _parse_metric_text(item.get("quantityText"))
    avg_price = _parse_metric_text(item.get("avgPriceText"))
    latest_price = _parse_metric_text(item.get("latestPriceText"))
    leverage = _parse_metric_text(item.get("leverageText"))
    direction = _normalize_direction(item.get("direction"))
    market_tag = _normalize_market_tag(item.get("marketTag"))
    is_prediction_market_item = asset_class == ASSET_CLASS_PREDICTION_MARKET
    if market_tag == MARKET_TAG_SPOT or is_prediction_market_item:
        leverage = 1
    uses_directional_pnl = market_tag == MARKET_TAG_PERP and asset_class in {ASSET_CLASS_CRYPTO, ASSET_CLASS_TRADFI}
    signed_quantity = -abs(quantity) if quantity is not None and uses_directional_pnl and direction == DIRECTION_SHORT else abs(quantity) if quantity is not None else None
    exposure = None
    pnl = None
    if quantity is not None and latest_price is not None and latest_price > 0:
        exposure_abs = abs(quantity) * latest_price
        exposure = exposure_abs if market_tag == MARKET_TAG_SPOT or is_prediction_market_item else signed_quantity * latest_price
        if avg_price is not None and avg_price > 0:
            pnl = (avg_price - latest_price) * abs(quantity) if uses_directional_pnl and signed_quantity < 0 else (latest_price - avg_price) * abs(quantity)
    return {
        "exposure": exposure,
        "quantity": (-abs(quantity) if uses_directional_pnl and direction == DIRECTION_SHORT else abs(quantity)) if quantity is not None else None,
        "pnl": pnl,
        "leverage": leverage,
    }


def _sum_metrics(metric_items: List[Dict[str, Any]]) -> Dict[str, Any]:
    total_exposure = 0.0
    total_quantity = 0.0
    total_pnl = 0.0
    total_margin = 0.0
    weighted_base = 0.0
    has_complete_exposure = bool(metric_items)
    has_complete_quantity = bool(metric_items)
    has_any_pnl = False
    has_complete_leverage = bool(metric_items)
    has_any_leverage = False

    for item in metric_items:
        exposure = _number(item.get("exposure"))
        quantity = _number(item.get("quantity"))
        pnl = _number(item.get("pnl"))
        leverage = _number(item.get("leverage"))
        if exposure is None:
            has_complete_exposure = False
            has_complete_leverage = False
        else:
            total_exposure += exposure
        if quantity is None:
            has_complete_quantity = False
        else:
            total_quantity += quantity
        if pnl is not None:
            has_any_pnl = True
            total_pnl += pnl
        if exposure is not None and leverage is not None and leverage > 0:
            weighted_base += abs(exposure)
            total_margin += abs(exposure) / leverage
            has_any_leverage = True
        else:
            has_complete_leverage = False

    return {
        "exposure": total_exposure if has_complete_exposure else None,
        "quantity": total_quantity if has_complete_quantity else None,
        "pnl": total_pnl if has_any_pnl else None,
        "leverage": weighted_base / total_margin if has_complete_leverage and has_any_leverage and total_margin > 0 else None,
    }


def _merge_price_snapshots(price_snapshots: Dict[str, Dict[str, Any]]) -> None:
    normalized = _normalize_price_snapshots(price_snapshots)
    if not normalized:
        return
    def mutator(state: Dict[str, Any]) -> None:
        state.setdefault("price_snapshots", {}).update(normalized)
        _apply_custom_binding_snapshots(state)

    _update_state(mutator)


def _apply_custom_binding_snapshots(state: Dict[str, Any]) -> bool:
    snapshots = _safe_dict(state.get("price_snapshots"))
    changed = False
    for item_id, item in list(_safe_dict(state.get("items")).items()):
        binding = _safe_dict(_safe_dict(item).get("priceBinding"))
        if not binding.get("enabled"):
            continue
        snapshot = _safe_dict(snapshots.get(_custom_binding_price_key(item_id, binding)))
        price = _number(snapshot.get("price"))
        updated_at = _text(snapshot.get("updatedAt"))
        if (price is None or price <= 0) and _binding_fiat_value_route(binding):
            price = _fiat_exposure_unit_price_for_binding(item_id, binding, state)
            updated_at = _latest_updated_at(
                _safe_dict(snapshots.get(_custom_binding_fiat_route_price_key(item_id, binding, route_base, route_quote))).get("updatedAt")
                for _, route_base, route_quote in _fiat_route_pairs(_binding_fiat_value_route(binding))
            )
        if price is None or price <= 0:
            continue
        next_binding = {
            **binding,
            "lastPrice": price,
            "lastPriceUpdatedAt": updated_at or _now_iso(),
        }
        if _safe_dict(item).get("priceBinding") != next_binding:
            state["items"][item_id] = {**_safe_dict(item), "priceBinding": next_binding}
            changed = True
    if changed:
        state["items"] = {
            item_id: _normalize_custom_item(item)
            for item_id, item in _safe_dict(state.get("items")).items()
            if _text(item_id)
        }
    return changed


def _mark_auto_refresh_at(item_id: str, timestamp: float) -> None:
    normalized_id = _text(item_id)
    if not normalized_id:
        return
    with STATE_LOCK:
        state = _read_state_unlocked()
        refresh_times = state.setdefault("auto_refresh_at", {})
        next_timestamp = float(timestamp or time.time())
        if normalized_id in refresh_times and refresh_times[normalized_id] == next_timestamp:
            return
        refresh_times[normalized_id] = next_timestamp
        _write_state_unlocked(state)


def _exposure_direction(exposure: Any) -> str:
    numeric = _number(exposure)
    if numeric is None or numeric == 0:
        return "--"
    return DIRECTION_LONG if numeric > 0 else DIRECTION_SHORT


def _stripe_class(market_tag: str, direction: str) -> str:
    if direction in {DIRECTION_YES, DIRECTION_NO}:
        return "is-prediction-no" if direction == DIRECTION_NO else "is-prediction-yes"
    if market_tag == MARKET_TAG_SPOT:
        return "is-spot"
    return "is-short" if direction == DIRECTION_SHORT else "is-long"


def _item_freshness(state: Dict[str, Any], item_id: str) -> str:
    return _normalize_freshness(_safe_dict(state.get("item_freshness")).get(item_id))


def _item_checked(state: Dict[str, Any], item_id: str) -> bool:
    return _safe_dict(state.get("item_checked")).get(item_id, True) is not False


def _aggregate_item_checked(state: Dict[str, Any], aggregate_id: str, source_ids: List[str]) -> bool:
    checked_map = _safe_dict(state.get("item_checked"))
    if aggregate_id in checked_map:
        return checked_map.get(aggregate_id) is not False
    return True


def _format_number(value: Any, decimals: int = 2, signed: bool = False) -> str:
    numeric = _number(value)
    if numeric is None:
        return "--"
    text = f"{numeric:.{decimals}f}".rstrip("0").rstrip(".")
    if not text or text == "-0":
        text = "0"
    if signed and numeric > 0:
        return f"+{text}"
    return text


def _format_exposure(value: Any) -> str:
    return _format_number(value, 2, signed=True)


def _format_quantity(value: Any) -> str:
    return _format_number(value, 8, signed=True)


def _format_leverage(value: Any) -> str:
    numeric = _number(value)
    if numeric is None or numeric <= 0:
        return "--"
    return f"{_format_number(numeric, 2)}x"


def _format_avg_price(value: Any) -> str:
    return _format_number(value, 8)


def _format_margin(value: Any) -> str:
    numeric = _number(value)
    if numeric is None:
        return "--"
    return _append_usd_unit(_format_number(numeric, 2))


def _append_usd_unit(text: str) -> str:
    if not text or text == "--":
        return text
    return text if text.lower().endswith("u") else f"{text} U"


def _metric_display(item: Dict[str, Any], key: str) -> str:
    if item.get("kind") == SOURCE_KIND_CUSTOM:
        metrics = _safe_dict(item.get("metrics"))
        raw = _safe_dict(item.get("raw"))
        if _safe_dict(raw.get("priceBinding")).get("enabled"):
            if key == "exposure":
                return _append_usd_unit(_format_exposure(metrics.get("exposure")))
            if key == "quantity":
                return _format_quantity(metrics.get("quantity"))
            if key == "leverage":
                return _format_leverage(metrics.get("leverage"))
            return _append_usd_unit(_format_number(metrics.get(key), 2, signed=True))
        raw_text = _text(metrics.get(key))
        if not raw_text:
            return ""
        if key == "leverage":
            return raw_text if raw_text.lower().endswith("x") else f"{raw_text}x"
        if key in {"exposure", "pnl"}:
            return _append_usd_unit(raw_text)
        return raw_text
    metrics = _safe_dict(item.get("metrics"))
    if key == "exposure":
        return _append_usd_unit(_format_exposure(metrics.get("exposure")))
    if key == "quantity":
        return _format_quantity(metrics.get("quantity"))
    if key == "leverage":
        return _format_leverage(metrics.get("leverage"))
    return _append_usd_unit(_format_number(metrics.get(key), 2, signed=True))


def _metric_keys(item: Dict[str, Any]) -> List[str]:
    base = ["exposure", "quantity", "leverage", "pnl"]
    if item.get("kind") != SOURCE_KIND_CUSTOM:
        return base
    if _safe_dict(_safe_dict(item.get("raw")).get("priceBinding")).get("enabled"):
        return base
    return [key for key in base if _text(_safe_dict(item.get("metrics")).get(key))]


def _metric_items(item: Dict[str, Any]) -> List[Dict[str, str]]:
    rows = []
    for key in _metric_keys(item):
        value = _metric_display(item, key)
        if value:
            rows.append({"key": key, "labelKey": f"ui.app.text.position_stats_metric_{key}", "value": value})
    return rows


def _source_label_key_from_components(components: Iterable[Dict[str, Any]]) -> str:
    component_list = [_safe_dict(component) for component in components]
    if component_list and all(_is_open_order_quote_component(component) for component in component_list):
        return POSITION_STATS_ORDER_SOURCE_LABEL_KEY
    return POSITION_STATS_RUNTIME_SOURCE_LABEL_KEY


def _component_row(source_key: str, component: Dict[str, Any], index: int, state: Dict[str, Any]) -> Dict[str, Any]:
    metrics = _entry_metrics_from_components([component], _text(component.get("marketTag")), state)
    asset_class = _normalize_asset_class(component.get("assetClass"))
    market_tag = _normalize_market_tag(component.get("marketTag"))
    avg_price_value = _number(component.get("avgPrice"))
    margin_value = _number(component.get("margin")) if asset_class == ASSET_CLASS_CRYPTO and market_tag == MARKET_TAG_PERP else 0.0
    raw_market_type = _text(component.get("focusMarketType") or component.get("marketType"))
    market_type = _market_type_label(raw_market_type, market_tag)
    focus_market_type = raw_market_type if raw_market_type.upper() == "PM" else market_type
    market_type_tooltip_key = ""
    market_type_tooltip_params = {}
    if _is_open_order_quote_component(component) and market_type == MARKET_TAG_SPOT:
        quote_symbol = _upper(component.get("openOrderQuote") or component.get("symbol")) or POSITION_STATS_EXPOSURE_UNIT
        market_type = "SPOT (OO)"
        focus_market_type = raw_market_type if raw_market_type.upper() == "PM" else MARKET_TAG_SPOT
        market_type_tooltip_key = POSITION_STATS_OPEN_ORDER_TOOLTIP_KEY
        market_type_tooltip_params = {"p0": quote_symbol}
    elif _is_earn_position_component(component) and market_type == MARKET_TAG_SPOT:
        focus_market_type = MARKET_TAG_SPOT
        account_type_label = _text(component.get("positionBalanceAccountTypeLabel"))
        if account_type_label:
            market_type_tooltip_key = POSITION_STATS_BALANCE_TOOLTIP_KEY
            market_type_tooltip_params = {"p0": account_type_label}
    elif _is_position_balance_component(component) and market_type == MARKET_TAG_SPOT:
        focus_market_type = (
            "PM" if raw_market_type.upper() == "PM"
            else "FUTURES" if _is_position_stats_value_unit_symbol(component.get("symbol"), state)
            else "SPOT"
        )
        account_type_label = _text(component.get("positionBalanceAccountTypeLabel"))
        if account_type_label:
            market_type_tooltip_key = POSITION_STATS_BALANCE_TOOLTIP_KEY
            market_type_tooltip_params = {"p0": account_type_label}
    position_symbol = _text(component.get("positionSymbol") or component.get("symbol"))
    focus_key = (
        _open_order_quote_focus_key(
            component.get("exchange"),
            component.get("accountId") or component.get("account"),
            focus_market_type,
            position_symbol,
        )
        if _is_open_order_quote_component(component)
        else _runtime_focus_key(
            component.get("exchange"),
            component.get("accountId") or component.get("account"),
            focus_market_type,
            position_symbol,
            component.get("direction"),
            is_account_balance=_is_position_balance_component(component),
            is_earn_position=_is_earn_position_component(component),
            account_type=component.get("positionBalanceAccountType"),
        )
    )
    return {
        "id": "::".join(
            [
                source_key,
                _text(component.get("exchange")),
                _text(component.get("account")),
                position_symbol,
                _text(component.get("direction")),
                str(index),
            ]
        ),
        "exchangeLabel": _exchange_label_fallback(component.get("exchange")),
        "exchangeLabelKey": _exchange_label_key(component.get("exchange")),
        "accountNameLabel": _text(component.get("accountDesc") or component.get("accountId") or component.get("account")) or "--",
        "assetClass": asset_class,
        "assetClassLabel": _format_asset_class_tag(asset_class),
        "marketTag": market_tag,
        "marketTypeLabel": market_type,
        "marketTypeTooltip": "",
        "marketTypeTooltipKey": market_type_tooltip_key,
        "marketTypeTooltipParams": market_type_tooltip_params,
        "direction": _text(component.get("direction")),
        "positionBalanceAccountTypeLabel": _text(component.get("positionBalanceAccountTypeLabel")),
        "symbolLabel": _component_symbol_label(component),
        "exposureText": _format_exposure(metrics.get("exposure")),
        "exposureValue": metrics.get("exposure"),
        "quantityText": _format_quantity(metrics.get("quantity")),
        "quantityValue": metrics.get("quantity"),
        "leverageText": _format_leverage(metrics.get("leverage")),
        "leverageValue": metrics.get("leverage"),
        "pnlText": _format_number(metrics.get("pnl"), 2, signed=True),
        "pnlValue": metrics.get("pnl"),
        "marginText": _format_margin(margin_value),
        "marginValue": margin_value,
        "avgPriceText": _format_avg_price(avg_price_value),
        "avgPriceValue": avg_price_value,
        "sourceLabel": "",
        "sourceLabelKey": _text(component.get("sourceLabelKey")) or POSITION_STATS_RUNTIME_SOURCE_LABEL_KEY,
        "isOpenOrderQuote": _is_open_order_quote_component(component),
        "isPositionBalance": _is_position_balance_component(component),
        "isEarnPosition": _is_earn_position_component(component),
        "earnNature": _text(component.get("earnNature")),
        "baseSymbol": _upper(component.get("symbol")),
        "focusKey": focus_key,
        "updatedAt": _component_updated_at(component, state),
    }


def _runtime_display_item(entry: Dict[str, Any], state: Dict[str, Any]) -> Dict[str, Any]:
    item_id = f"runtime:{entry['sourceKey']}"
    components = _safe_list(entry.get("components"))
    metrics = _entry_metrics_from_components(_safe_list(entry.get("components")), _text(entry.get("marketTag")), state)
    market_tag = _text(entry.get("marketTag"))
    tags = [_format_asset_class_tag(_text(entry.get("assetClass"))), market_tag, _text(entry.get("direction")), _text(entry.get("symbolTag"))]
    item = {
        "id": item_id,
        "kind": SOURCE_KIND_RUNTIME,
        "checked": _item_checked(state, item_id),
        "freshness": _item_freshness(state, item_id),
        "direction": _text(entry.get("direction")),
        "displayName": _text(entry.get("displayName")) or "--",
        "marketTag": market_tag,
        "assetClass": _text(entry.get("assetClass")),
        "baseSymbol": _text(entry.get("baseSymbol")),
        "pairSymbol": _text(entry.get("pairSymbol")),
        "tags": tags,
        "sourceLabel": "",
        "sourceLabelKey": _source_label_key_from_components(components),
        "updatedAt": _latest_updated_at(_component_updated_at(component, state) for component in components),
        "stripeClass": _stripe_class(market_tag, _text(entry.get("direction"))),
        "metrics": metrics,
        "editable": False,
        "aggregateSourceItemIds": [item_id],
        "runtimeContributionRows": [
            _component_row(entry["sourceKey"], component, index, state)
            for index, component in enumerate(components)
        ],
        "customContributionRows": [],
        "components": components,
    }
    item["metricItems"] = _metric_items(item)
    return item


def _custom_display_item(item: Dict[str, Any], state: Dict[str, Any], *, checked: Optional[bool] = None) -> Dict[str, Any]:
    market_tag = _normalize_market_tag(item.get("marketTag"))
    asset_class = _normalize_asset_class(item.get("assetClass"))
    direction = _normalize_direction(item.get("direction"))
    name = _clip_text(item.get("name"))
    identity = _custom_identity(item)
    tags = [_format_asset_class_tag(asset_class), market_tag, direction, identity]
    metrics = _custom_metrics(item, state)
    binding = _safe_dict(item.get("priceBinding"))
    binding_enabled = bool(binding.get("enabled"))
    binding_freshness = _normalize_custom_binding_freshness(binding.get("freshness")) if binding_enabled else "D"
    effective_checked = False if checked is None else bool(checked)
    display = {
        "id": _text(item.get("id")),
        "kind": SOURCE_KIND_CUSTOM,
        "checked": effective_checked,
        "participatesInAggregation": True,
        "freshness": binding_freshness if binding_enabled else "D",
        "hasPriceBinding": binding_enabled,
        "bindingFreshness": binding_freshness,
        "priceBinding": binding,
        "direction": direction,
        "marketTag": market_tag,
        "assetClass": asset_class,
        "displayName": name or "--",
        "displayRemark": _clip_text(item.get("remark")),
        "baseSymbol": _custom_base_symbol(item),
        "pairSymbol": _custom_pair_symbol(item),
        "tags": tags,
        "sourceLabel": "",
        "sourceLabelKey": POSITION_STATS_CUSTOM_SOURCE_LABEL_KEY,
        "updatedAt": _text(item.get("updatedAt")),
        "stripeClass": _stripe_class(market_tag, direction),
        "metrics": metrics,
        "editable": True,
        "raw": item,
    }
    display["metricItems"] = _metric_items(display)
    return display


def _custom_identity(item: Dict[str, Any]) -> str:
    return _parse_custom_name_symbols(item.get("name")).get("identityTag") or "--"


def _custom_base_symbol(item: Dict[str, Any]) -> str:
    return _parse_custom_name_symbols(item.get("name")).get("baseSymbol") or ""


def _custom_pair_symbol(item: Dict[str, Any]) -> str:
    return _parse_custom_name_symbols(item.get("name")).get("pairSymbol") or ""


def _display_base_symbol(item: Dict[str, Any]) -> str:
    return _upper(item.get("baseSymbol") or item.get("displayName") or "")


def _display_pair_symbol(item: Dict[str, Any]) -> str:
    return _normalize_symbol_token(item.get("pairSymbol") or item.get("displayName"))


def _runtime_aggregation_key(item: Dict[str, Any], degree: str) -> str:
    base = _display_base_symbol(item)
    pair = _display_pair_symbol(item)
    if not base or not pair:
        return ""
    if degree == "low":
        direction = _text(item.get("direction"))
        market_tag = _text(item.get("marketTag"))
        symbol = pair if market_tag != MARKET_TAG_SPOT else base
        return "|".join([item.get("assetClass"), market_tag, direction, symbol])
    if degree == "medium":
        return "|".join([item.get("assetClass"), item.get("marketTag"), pair])
    if degree == "high":
        return "|".join([item.get("marketTag"), base])
    if degree == "maximum":
        return "|".join([base])
    return item.get("id")


def _custom_aggregation_key(item: Dict[str, Any], degree: str) -> str:
    if not _text(item.get("displayName")) or not _text(_safe_dict(item.get("raw")).get("name")):
        return ""
    base = _display_base_symbol(item)
    pair = _display_pair_symbol(item)
    if not base:
        return ""
    if degree == "low":
        direction = _normalize_direction(item.get("direction"))
        market_tag = _normalize_market_tag(item.get("marketTag"))
        symbol = pair if market_tag != MARKET_TAG_SPOT and pair else base
        return "|".join([item.get("assetClass"), market_tag, direction, symbol])
    if degree == "medium":
        if not pair:
            return ""
        return "|".join([item.get("assetClass"), item.get("marketTag"), pair])
    if degree == "high":
        return "|".join([item.get("marketTag"), base])
    if degree == "maximum":
        return "|".join([base])
    return ""


def _aggregate_tags(seed: Dict[str, Any], degree: str, metrics: Dict[str, Any]) -> List[str]:
    exposure_direction = _exposure_direction(metrics.get("exposure"))
    if seed.get("assetClass") == ASSET_CLASS_PREDICTION_MARKET:
        exposure_direction = _text(seed.get("direction")) or exposure_direction
    base = _display_base_symbol(seed) or "--"
    symbol_tag = base
    if degree == "maximum":
        return [_format_asset_class_tag(seed.get("assetClass")), exposure_direction, base]
    if degree == "high":
        return [_format_asset_class_tag(seed.get("assetClass")), seed.get("marketTag"), exposure_direction, base]
    return [_format_asset_class_tag(seed.get("assetClass")), seed.get("marketTag"), exposure_direction, symbol_tag]


def _custom_contribution_row(item: Dict[str, Any]) -> Dict[str, Any]:
    binding = _safe_dict(_safe_dict(item.get("raw")).get("priceBinding"))
    market_tag = _normalize_market_tag(item.get("marketTag"))
    asset_class = _normalize_asset_class(item.get("assetClass"))
    metrics = _safe_dict(item.get("metrics"))
    parsed_exposure = _parse_metric_text(metrics.get("exposure"))
    parsed_quantity = _parse_metric_text(metrics.get("quantity"))
    parsed_leverage = _parse_metric_text(metrics.get("leverage"))
    parsed_pnl = _parse_metric_text(metrics.get("pnl"))
    parsed_avg_price = _parse_metric_text(_safe_dict(item.get("raw")).get("avgPriceText"))
    parsed_latest_price = _parse_metric_text(_safe_dict(item.get("raw")).get("latestPriceText"))
    margin_value = (
        abs(parsed_avg_price * parsed_quantity) / parsed_leverage
        if parsed_avg_price is not None and parsed_quantity is not None and parsed_leverage is not None and parsed_leverage > 0
        else None
    )
    return {
        "id": item.get("id"),
        "itemId": item.get("id"),
        "remarkLabel": item.get("displayRemark") or item.get("displayName") or "--",
        "assetClass": asset_class,
        "assetClassLabel": _format_asset_class_tag(asset_class),
        "marketTag": market_tag,
        "marketTypeLabel": _market_type_label(
            MARKET_TAG_PRED if market_tag == MARKET_TAG_PRED else "SPOT" if market_tag == MARKET_TAG_SPOT else "PERP",
            market_tag,
        ),
        "direction": _normalize_direction(item.get("direction")),
        "symbolLabel": item.get("displayName") or item.get("pairSymbol") or item.get("baseSymbol") or "--",
        "exposureText": _format_exposure(parsed_exposure) if parsed_exposure is not None else "--",
        "exposureValue": parsed_exposure,
        "quantityText": _metric_display(item, "quantity") or "--",
        "quantityValue": parsed_quantity,
        "leverageText": _metric_display(item, "leverage") or "--",
        "leverageValue": parsed_leverage,
        "pnlText": _format_number(parsed_pnl, 2, signed=True) if parsed_pnl is not None else "--",
        "pnlValue": parsed_pnl,
        "marginText": _format_margin(margin_value),
        "marginValue": margin_value,
        "avgPriceText": _format_avg_price(parsed_avg_price),
        "avgPriceValue": parsed_avg_price,
        "latestPriceText": _format_avg_price(parsed_latest_price),
        "latestPriceValue": parsed_latest_price,
        "sourceLabel": "",
        "sourceLabelKey": item.get("sourceLabelKey"),
        "updatedAt": item.get("updatedAt"),
        "hasPriceBinding": bool(binding.get("enabled")),
    }


def _aggregate_total_contribution_exposure(display_item: Dict[str, Any]) -> Optional[float]:
    total = 0.0
    has_value = False
    for row in _safe_list(display_item.get("runtimeContributionRows")):
        numeric = _parse_metric_text(_safe_dict(row).get("exposureText"))
        if numeric is None:
            continue
        has_value = True
        total += abs(numeric)
    for row in _safe_list(display_item.get("customContributionRows")):
        numeric = _parse_metric_text(_safe_dict(row).get("exposureText"))
        if numeric is None:
            continue
        has_value = True
        total += abs(numeric)
    if has_value:
        return total
    exposure = _number(_safe_dict(display_item.get("metrics")).get("exposure"))
    if exposure is None:
        return None
    return abs(exposure)


def _is_hidden_small_item(display_item: Dict[str, Any], threshold: float) -> bool:
    if threshold <= 0:
        return False
    if display_item.get("kind") != SOURCE_KIND_RUNTIME:
        return False
    total_exposure = _aggregate_total_contribution_exposure(display_item)
    if total_exposure is None:
        return False
    return total_exposure <= threshold


def _hidden_small_display_item(item: Dict[str, Any]) -> Dict[str, Any]:
    return {
        **item,
        "checked": False,
        "hiddenSmall": True,
        "checkboxDisabled": True,
        "dragLockedToSectionId": POSITION_STATS_HIDDEN_SMALL_SECTION_ID,
        "sourceSectionId": _text(item.get("sourceSectionId")),
        "smallExposureTotal": _aggregate_total_contribution_exposure(item),
    }


def _build_hidden_small_display_section(
    hidden_items: List[Dict[str, Any]],
    degree: str,
    state: Dict[str, Any],
) -> Dict[str, Any]:
    order_map = {
        item_id: index
        for index, item_id in enumerate(
            _safe_dict(state.get("hidden_small_orders")).get(_normalize_aggregation_degree(degree), [])
        )
    }
    ordered_items = sorted(
        hidden_items,
        key=lambda item: (
            order_map.get(_text(item.get("id")), 10**9),
            _text(item.get("sourceSectionId")),
            _text(item.get("displayName")),
            _text(item.get("id")),
        ),
    )
    return {
        "id": POSITION_STATS_HIDDEN_SMALL_SECTION_ID,
        "title": "",
        "itemIds": [_text(item.get("id")) for item in ordered_items if _text(item.get("id"))],
        "isCustomSection": False,
        "isHiddenSmallSection": True,
        "canEditTitle": False,
        "canAddCustomItem": False,
        "canMoveSection": False,
        "canCollapseSection": True,
        "collapsed": False,
        "items": ordered_items,
    }


def _order_custom_section_items(
    custom_items: List[Dict[str, Any]],
    degree: str,
    state: Dict[str, Any],
) -> List[Dict[str, Any]]:
    order_map = {
        item_id: index
        for index, item_id in enumerate(
            _safe_dict(state.get("custom_section_orders")).get(_normalize_aggregation_degree(degree), [])
        )
    }
    return sorted(
        custom_items,
        key=lambda item: (
            order_map.get(_text(item.get("id")), 10**9),
            -_display_item_abs_exposure(item),
            _text(item.get("displayName")),
            _text(item.get("id")),
        ),
    )


def _build_aggregate_item(
    aggregate_key: str,
    runtime_items: List[Dict[str, Any]],
    custom_items: List[Dict[str, Any]],
    degree: str,
    state: Dict[str, Any],
) -> Dict[str, Any]:
    included_runtime_items = list(runtime_items)
    included_custom_items = [
        item
        for item in custom_items
        if item.get("participatesInAggregation") is not False
    ]
    seed = included_runtime_items[0] if included_runtime_items else included_custom_items[0]
    aggregate_id = f"{POSITION_STATS_AGGREGATE_PREFIX}:{degree}:{aggregate_key}"
    source_ids = [
        item.get("id")
        for item in (included_runtime_items if included_runtime_items else included_custom_items)
    ]
    aggregate_checked = _aggregate_item_checked(state, aggregate_id, source_ids)
    metric_items = [
        _safe_dict(item.get("metrics"))
        for item in included_runtime_items
    ] + [_custom_metrics(_safe_dict(item.get("raw")), state) for item in included_custom_items]
    metrics = _sum_metrics(metric_items)
    if seed.get("assetClass") == ASSET_CLASS_PREDICTION_MARKET and seed.get("marketTag") == MARKET_TAG_PRED:
        display_name = seed.get("displayName") or _display_base_symbol(seed)
    else:
        display_name = (
            _display_pair_symbol(seed)
            if degree in {"low", "medium"} and seed.get("marketTag") != MARKET_TAG_SPOT
            else (_display_base_symbol(seed) or seed.get("displayName"))
        )
    item = {
        "id": aggregate_id,
        "kind": SOURCE_KIND_RUNTIME,
        "checked": aggregate_checked,
        "freshness": _item_freshness(state, aggregate_id),
        "direction": _exposure_direction(metrics.get("exposure")),
        "displayName": display_name,
        "marketTag": "" if degree == "maximum" else seed.get("marketTag"),
        "assetClass": seed.get("assetClass"),
        "baseSymbol": _display_base_symbol(seed),
        "pairSymbol": _display_pair_symbol(seed),
        "tags": _aggregate_tags(seed, degree, metrics),
        "sourceLabel": "",
        "sourceLabelKey": POSITION_STATS_RUNTIME_SOURCE_LABEL_KEY,
        "updatedAt": _latest_updated_at(
            [item.get("updatedAt") for item in included_runtime_items]
            + [item.get("updatedAt") for item in included_custom_items]
        ),
        "stripeClass": "is-short" if _exposure_direction(metrics.get("exposure")) == DIRECTION_SHORT else seed.get("stripeClass"),
        "metrics": metrics,
        "editable": False,
        "aggregateSourceItemIds": source_ids,
        "runtimeContributionRows": [
            row
            for runtime_item in included_runtime_items
            for row in _safe_list(runtime_item.get("runtimeContributionRows"))
        ],
        "customContributionRows": [_custom_contribution_row(item) for item in included_custom_items],
        "components": [
            component
            for runtime_item in included_runtime_items
            for component in _safe_list(runtime_item.get("components"))
        ],
    }
    if included_runtime_items and not included_custom_items:
        item["sourceLabelKey"] = _source_label_key_from_components(item["components"])
    item["metricItems"] = _metric_items(item)
    return item


def _account_options(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    options = []
    seen = set()
    for item in _runtime_account_items():
        account_id = _text(item.get("account_id"))
        if not account_id or account_id in seen:
            continue
        seen.add(account_id)
        options.append(
            {
                "id": account_id,
                "name": _account_display(item),
                "exchange": _text(item.get("exchange")).lower(),
                "account": _text(item.get("account")),
                "account_desc": _text(item.get("account_desc")),
                "local_account_is_demo": bool(item.get("local_account_is_demo", False)),
                "enabled": bool(_safe_dict(state.get("account_enabled")).get(account_id, False)),
            }
        )
    options.sort(key=lambda item: (item["exchange"], item["account"]))
    return module_api_accounts.apply_account_layout(options)


def _build_base_sections(state: Dict[str, Any], runtime_entries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    runtime_items = {f"runtime:{entry['sourceKey']}": _runtime_display_item(entry, state) for entry in runtime_entries}
    custom_items = {
        item_id: _custom_display_item(item, state)
        for item_id, item in _safe_dict(state.get("items")).items()
    }
    item_map = {**runtime_items, **custom_items}
    sections = []
    for section in _safe_list(state.get("sections")):
        display_items = [
            item_map[item_id]
            for item_id in _safe_list(section.get("item_ids"))
            if item_id in item_map
        ]
        sections.append(
            {
                "id": _text(section.get("id")),
                "title": _text(section.get("title")),
                "itemIds": [item["id"] for item in display_items],
                "collapsed": bool(section.get("collapsed")),
                "isCustomSection": False,
                "canEditTitle": True,
                "canAddCustomItem": False,
                "canMoveSection": True,
                "canCollapseSection": True,
                "items": display_items,
            }
        )
    return sections


def _visible_runtime_sections(base_sections: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    next_sections = []
    for section in base_sections:
        runtime_only_items = [
            item
            for item in _safe_list(section.get("items"))
            if _safe_dict(item).get("kind") == SOURCE_KIND_RUNTIME
        ]
        next_sections.append(
            {
                **section,
                "itemIds": [_text(item.get("id")) for item in runtime_only_items if _text(item.get("id"))],
                "items": runtime_only_items,
            }
        )
    return next_sections


def _build_custom_display_section(custom_items: List[Dict[str, Any]]) -> Dict[str, Any]:
    ordered_items = list(custom_items)
    return {
        "id": POSITION_STATS_CUSTOM_SECTION_ID,
        "title": "",
        "itemIds": [item.get("id") for item in ordered_items],
        "isCustomSection": True,
        "isHiddenSmallSection": False,
        "canEditTitle": False,
        "canAddCustomItem": True,
        "canMoveSection": False,
        "canCollapseSection": True,
        "collapsed": False,
        "items": ordered_items,
    }


def _split_hidden_small_sections(
    display_sections: List[Dict[str, Any]],
    degree: str,
    state: Dict[str, Any],
) -> List[Dict[str, Any]]:
    hidden_small_threshold = _normalize_hidden_small_threshold(state.get("hidden_small_threshold"))
    if hidden_small_threshold <= 0:
        return display_sections
    next_sections = []
    hidden_small_items: List[Dict[str, Any]] = []
    for section in display_sections:
        section_items = _safe_list(section.get("items"))
        visible_items = []
        for item in section_items:
            if _is_hidden_small_item(item, hidden_small_threshold):
                hidden_small_items.append(
                    _hidden_small_display_item({**item, "sourceSectionId": section.get("id")})
                )
                continue
            visible_items.append(item)
        next_sections.append(
            {
                **section,
                "itemIds": [_text(item.get("id")) for item in visible_items if _text(item.get("id"))],
                "items": visible_items,
            }
        )
    if hidden_small_items:
        next_sections.append(_build_hidden_small_display_section(hidden_small_items, degree, state))
    return next_sections


def _sync_hidden_small_membership_and_freshness(
    state: Dict[str, Any],
    display_sections: List[Dict[str, Any]],
) -> int:
    previous_membership = {
        _text(key): bool(value)
        for key, value in _safe_dict(state.get("hidden_small_membership")).items()
        if _text(key)
    }
    next_membership: Dict[str, bool] = {}
    freshness_map = state.setdefault("item_freshness", {})
    changed_count = 0

    for section in _safe_list(display_sections):
        if not _safe_dict(section).get("isHiddenSmallSection"):
            continue
        for item in _safe_list(_safe_dict(section).get("items")):
            item_id = _text(_safe_dict(item).get("id"))
            if not item_id:
                continue
            next_membership[item_id] = True
            was_hidden_small = previous_membership.get(item_id, False)
            if was_hidden_small:
                continue
            target_ids = [item_id]
            target_ids.extend(_display_item_source_ids({"sections": display_sections}, item_id))
            for target_id in target_ids:
                normalized_target_id = _text(target_id)
                if not normalized_target_id:
                    continue
                if _normalize_freshness(freshness_map.get(normalized_target_id)) != "A":
                    changed_count += 1
                freshness_map[normalized_target_id] = "A"

    state["hidden_small_membership"] = next_membership
    return changed_count


def _build_secondary_sections(base_sections: List[Dict[str, Any]], degree: str, state: Dict[str, Any]) -> List[Dict[str, Any]]:
    custom_items = []
    custom_by_key: Dict[str, List[Dict[str, Any]]] = {}
    custom_owner_section_id: Dict[str, str] = {}
    section_order_map = {
        _text(section.get("id")): index
        for index, section in enumerate(base_sections)
        if _text(section.get("id"))
    }
    for section in base_sections:
        section_id = _text(section.get("id"))
        for item in _safe_list(section.get("items")):
            if item.get("kind") != SOURCE_KIND_CUSTOM:
                continue
            normalized = {**item, "sourceSectionId": section_id}
            custom_items.append(normalized)
            key = _custom_aggregation_key(normalized, degree)
            if not key:
                continue
            custom_by_key.setdefault(key, []).append(normalized)
            current_owner_section_id = custom_owner_section_id.get(key)
            if not current_owner_section_id:
                custom_owner_section_id[key] = section_id
                continue
            if section_order_map.get(section_id, 10**9) < section_order_map.get(current_owner_section_id, 10**9):
                custom_owner_section_id[key] = section_id

    if degree == "maximum":
        aggregate_map: Dict[str, List[Dict[str, Any]]] = {}
        aggregate_owner_section_id: Dict[str, str] = {}
        for section in base_sections:
            section_id = _text(section.get("id"))
            for item in _safe_list(section.get("items")):
                if item.get("kind") != SOURCE_KIND_RUNTIME:
                    continue
                normalized_runtime_item = {**item, "sourceSectionId": section_id}
                key = _runtime_aggregation_key(normalized_runtime_item, degree)
                if not key:
                    continue
                aggregate_map.setdefault(key, []).append(normalized_runtime_item)
                current_owner_section_id = aggregate_owner_section_id.get(key)
                if not current_owner_section_id:
                    aggregate_owner_section_id[key] = section_id
                    continue
                if section_order_map.get(section_id, 10**9) < section_order_map.get(current_owner_section_id, 10**9):
                    aggregate_owner_section_id[key] = section_id

        section_display_items_map: Dict[str, List[Dict[str, Any]]] = {
            _text(section.get("id")): []
            for section in base_sections
            if _text(section.get("id"))
        }
        for key, runtime_items in aggregate_map.items():
            aggregate_item = _build_aggregate_item(
                key,
                runtime_items,
                custom_by_key.get(key, []),
                degree,
                state,
            )
            owner_section_id = _text(aggregate_owner_section_id.get(key))
            if not owner_section_id and base_sections:
                owner_section_id = _text(_safe_dict(base_sections[0]).get("id"))
            section_display_items_map.setdefault(owner_section_id, []).append(aggregate_item)

        for key, custom_only_items in custom_by_key.items():
            if key in aggregate_map:
                continue
            aggregate_item = _build_aggregate_item(key, [], custom_only_items, degree, state)
            owner_section_id = _text(custom_owner_section_id.get(key))
            if not owner_section_id and base_sections:
                owner_section_id = _text(_safe_dict(base_sections[0]).get("id"))
            section_display_items_map.setdefault(owner_section_id, []).append(aggregate_item)

        sections = []
        for section in base_sections:
            section_id = _text(section.get("id"))
            display_items = section_display_items_map.get(section_id, [])
            sections.append(
                {
                    **section,
                    "isHiddenSmallSection": False,
                    "canAddCustomItem": False,
                    "itemIds": [item.get("id") for item in display_items] if display_items else [],
                    "items": display_items,
                }
            )
        sections.append(_build_custom_display_section(_order_custom_section_items(custom_items, degree, state)))
        return sections

    runtime_keys_with_aggregate = set()
    for section in base_sections:
        for item in _safe_list(section.get("items")):
            if item.get("kind") != SOURCE_KIND_RUNTIME:
                continue
            key = _runtime_aggregation_key(item, degree)
            if key:
                runtime_keys_with_aggregate.add(key)

    sections = []
    for section in base_sections:
        section_id = _text(section.get("id"))
        aggregate_map: Dict[str, List[Dict[str, Any]]] = {}
        for item in _safe_list(section.get("items")):
            if item.get("kind") != SOURCE_KIND_RUNTIME:
                continue
            key = _runtime_aggregation_key(item, degree)
            if key:
                aggregate_map.setdefault(key, []).append(item)
        display_items = []
        for key, runtime_items in aggregate_map.items():
            display_items.append(
                _build_aggregate_item(
                    key,
                    runtime_items,
                    custom_by_key.get(key, []),
                    degree,
                    state,
                )
            )
        for key, custom_only_items in custom_by_key.items():
            if key in runtime_keys_with_aggregate or not custom_only_items:
                continue
            owner_section_id = _text(custom_owner_section_id.get(key))
            if not owner_section_id and base_sections:
                owner_section_id = _text(_safe_dict(base_sections[0]).get("id"))
            if owner_section_id != section_id:
                continue
            display_items.append(_build_aggregate_item(key, [], custom_only_items, degree, state))
        sections.append(
            {
                **section,
                "isHiddenSmallSection": False,
                "canAddCustomItem": False,
                "itemIds": [item.get("id") for item in display_items] if display_items else _safe_list(section.get("itemIds")),
                "items": display_items,
            }
        )
    sections.append(_build_custom_display_section(_order_custom_section_items(custom_items, degree, state)))
    return sections


def _build_display_sections_for_state(
    state: Dict[str, Any],
    runtime_entries: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    degree = _normalize_aggregation_degree(state.get("aggregation_degree"))
    base_sections = _build_base_sections(state, runtime_entries)
    display_sections = _build_secondary_sections(base_sections, degree, state)
    display_sections = [
        section
        for section in display_sections
        if _text(_safe_dict(section).get("id")) != POSITION_STATS_CUSTOM_SECTION_ID
    ]
    display_sections = _visible_runtime_sections(display_sections)
    display_sections.append(
        _build_custom_display_section(
            _order_custom_section_items(
                [
                    _custom_display_item(item, state)
                    for item in _safe_dict(state.get("items")).values()
                    if _safe_dict(item)
                ],
                degree,
                state,
            )
        )
    )
    return _split_hidden_small_sections(display_sections, degree, state)


def _runtime_payload(
    state: Dict[str, Any], *, display_sections: Optional[List[Dict[str, Any]]] = None,
    runtime_entries: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    if display_sections is None:
        runtime_entries, state, display_sections = _prepare_runtime_state(state, runtime_entries)
        if display_sections is None:
            display_sections = _build_display_sections_for_state(state, runtime_entries)
    degree = _normalize_aggregation_degree(state.get("aggregation_degree"))
    all_items = [item for section in display_sections for item in _safe_list(section.get("items"))]
    return {
        "updated_at": _now_iso(),
        "aggregation_degree": degree,
        "stablecoin_value_scope": _normalize_stablecoin_value_scope(state.get("stablecoin_value_scope")),
        "include_stablecoin_value_in_chart": bool(
            state.get("include_stablecoin_value_in_chart", True)
        ),
        "visual_panel_visible": bool(state.get("visual_panel_visible", True)),
        "equity_snapshot_chart_visible": bool(state.get("equity_snapshot_chart_visible", True)),
        "visual_scope": _normalize_visual_scope(state.get("visual_scope")),
        "asset_filter": _normalize_asset_filter(state.get("asset_filter")),
        "hidden_small_threshold": _normalize_hidden_small_threshold(state.get("hidden_small_threshold")),
        "visual_metrics_layout": _normalize_visual_metrics_layout(state.get("visual_metrics_layout")),
        "account_options": _account_options(state),
        "sections": display_sections,
        "items": all_items,
        "has_runtime_items": any(item.get("kind") == SOURCE_KIND_RUNTIME for item in all_items),
    }


def build_runtime_summary() -> Dict[str, Any]:
    state, runtime_entries, display_sections = _sync_runtime_state()
    payload = _runtime_payload(state, runtime_entries=runtime_entries, display_sections=display_sections)
    payload["equity_snapshots"] = EQUITY_SNAPSHOTS.records()
    return payload


def _find_account_label(account_id: str) -> str:
    for item in _runtime_account_items():
        if _text(item.get("account_id")) == account_id:
            return _account_display(item)
    return account_id


def update_account_scope(account_id: str, enabled: bool) -> Dict[str, Any]:
    normalized = _text(account_id)
    if not normalized:
        raise ValueError(fi18n("ui.backend.text.position_stats_account_missing"))
    next_enabled = bool(enabled)
    current = _update_state(
        lambda state: _update_account_scope_in_state(state, normalized, next_enabled)
    )
    if current != next_enabled:
        dlog(
            "HOLDINGS",
            log_message(
                'main_modules_module_position_stats.update_account_scope_01',
                f"{_find_account_label(normalized)}",
                f"{'yes' if current else 'no'}",
                f"{'yes' if next_enabled else 'no'}",
            ),
        )
    return build_runtime_summary()


def add_section() -> Dict[str, Any]:
    section = _update_state(_add_section_in_state)
    dlog("HOLDINGS", log_message('main_modules_module_position_stats.add_section_01', f"{section['title']}"))
    payload = build_runtime_summary()
    payload["created_section_id"] = section["id"]
    return payload


def update_section(section_id: str, title: str) -> Dict[str, Any]:
    normalized_id = _text(section_id)
    next_title = _clip_text(title)
    if not normalized_id or not next_title:
        raise ValueError(fi18n("ui.backend.text.position_stats_section_or_title_missing"))
    result = _update_state(lambda state: _update_section_in_state(state, normalized_id, next_title))
    if result.get("changed"):
        dlog(
            "HOLDINGS",
            log_message(
                'main_modules_module_position_stats.update_section_01',
                f"{result.get('old_title') or normalized_id}",
                f"{result.get('old_title') or '--'}",
                f"{next_title}",
            ),
        )
    return build_runtime_summary()


def delete_section(section_id: str) -> Dict[str, Any]:
    normalized_id = _text(section_id)
    if not normalized_id:
        raise ValueError(fi18n("ui.backend.text.position_stats_section_missing"))
    section = _update_state(lambda state: _delete_section_in_state(state, normalized_id))
    if not section:
        return build_runtime_summary()
    dlog("HOLDINGS", log_message(
        'main_modules_module_position_stats.delete_section_01',
        f"{_text(section.get('title')) or normalized_id}",
    ))
    return build_runtime_summary()


def update_section_collapsed(section_id: str, collapsed: bool) -> Dict[str, Any]:
    normalized_id = _text(section_id)
    if not normalized_id:
        raise ValueError(fi18n("ui.backend.text.position_stats_section_missing"))
    result = _update_state(
        lambda state: _set_section_collapsed_in_state(state, normalized_id, bool(collapsed))
    )
    if result.get("changed"):
        section = _safe_dict(result.get("section"))
        dlog(
            "HOLDINGS",
            log_message(
                'main_modules_module_position_stats.update_section_collapsed_01',
                f"{_text(section.get('title')) or normalized_id}",
                f"{log_message('main_modules_module_position_stats.update_section_collapsed_03') if result.get('old_collapsed') else log_message('main_modules_module_position_stats.update_section_collapsed_02')}",
                f"{log_message('main_modules_module_position_stats.update_section_collapsed_03') if collapsed else log_message('main_modules_module_position_stats.update_section_collapsed_02')}",
            ),
        )
    return build_runtime_summary()


def move_section(section_id: str, target_section_id: str = "", placement: str = "after") -> Dict[str, Any]:
    normalized_id = _text(section_id)
    if not normalized_id:
        raise ValueError(fi18n("ui.backend.text.position_stats_section_missing"))
    normalized_target = _text(target_section_id)
    normalized_placement = _text(placement) or "after"
    result = _update_state(
        lambda state: _move_section_in_state(
            state,
            normalized_id,
            normalized_target,
            normalized_placement,
        )
    )
    summary = build_runtime_summary()
    order_text = _section_order_text(_safe_list(summary.get("sections")))
    if result.get("changed"):
        section = _safe_dict(result.get("section"))
        dlog(
            "HOLDINGS",
            log_message(
                'main_modules_module_position_stats.move_section_02',
                f"{_text(section.get('title')) or normalized_id}",
                f"{int(result.get('old_index') or 0) + 1}",
                f"{int(result.get('new_index') or 0) + 1}",
                f"{normalized_target or log_message('main_modules_module_position_stats.move_item_02')}",
                f"{normalized_placement}",
                f"{order_text}",
            ),
        )
    else:
        dlog(
            "HOLDINGS",
            log_message(
                'main_modules_module_position_stats.move_section_01',
                f"{normalized_id}",
                f"{normalized_target or log_message('main_modules_module_position_stats.move_item_02')}",
                f"{normalized_placement}",
                f"{order_text}",
            ),
        )
    return summary


def add_custom_item(section_id: str = "") -> Dict[str, Any]:
    item_id = _update_state(lambda state: _add_custom_item_in_state(state, section_id))
    dlog("HOLDINGS", log_message('main_modules_module_position_stats.add_custom_item_01', f"{item_id}"))
    payload = build_runtime_summary()
    payload["created_item_id"] = item_id
    return payload


def update_custom_item(item_id: str, patch: Dict[str, Any]) -> Dict[str, Any]:
    normalized_id = _text(item_id)
    if not normalized_id:
        raise ValueError(fi18n("ui.backend.text.position_stats_custom_item_missing"))
    _update_state(lambda state: _update_custom_item_in_state(state, normalized_id, patch))
    dlog("HOLDINGS", log_message('main_modules_module_position_stats.update_custom_item_01', f"{normalized_id}"))
    return build_runtime_summary()


async def delete_custom_item(item_id: str) -> Dict[str, Any]:
    normalized_id = _text(item_id)
    removed_binding_enabled = _update_state(
        lambda state: _delete_custom_item_in_state(state, normalized_id)
    )
    if removed_binding_enabled is not None:
        dlog("HOLDINGS", log_message('main_modules_module_position_stats.delete_custom_item_01', f"{normalized_id}"))
        if removed_binding_enabled:
            await sync_price_subscriptions()
    return build_runtime_summary()


def _set_display_item_checked_state(
    state: Dict[str, Any],
    payload: Dict[str, Any],
    item_id: str,
    checked: bool,
) -> Dict[str, Any]:
    normalized_id = _text(item_id)
    item = _safe_dict(_runtime_item_by_id(payload, normalized_id))
    if not normalized_id or not item:
        return {"exists": False, "changed": False, "old_checked": False, "source_ids": []}
    source_ids = [
        _text(source_id)
        for source_id in _safe_list(item.get("aggregateSourceItemIds"))
        if _text(source_id)
    ]
    if not source_ids:
        source_ids = [normalized_id]
    old_checked = item.get("checked") is not False
    next_checked = bool(checked)
    checked_map = state.setdefault("item_checked", {})
    checked_map[normalized_id] = next_checked
    for source_id in source_ids:
        checked_map[source_id] = next_checked
    return {
        "exists": True,
        "changed": old_checked != next_checked,
        "old_checked": old_checked,
        "source_ids": source_ids,
    }


def _update_account_scope_in_state(state: Dict[str, Any], account_id: str, enabled: bool) -> bool:
    current = bool(_safe_dict(state.get("account_enabled")).get(account_id, False))
    account_enabled = state.setdefault("account_enabled", {})
    if enabled:
        account_enabled[account_id] = True
    else:
        account_enabled.pop(account_id, None)
    return current


def _add_section_in_state(state: Dict[str, Any]) -> Dict[str, Any]:
    index = _next_default_section_index(state.get("sections") or [])
    section = _default_section(index)
    state.setdefault("sections", []).append(section)
    state["next_section_index"] = _next_default_section_index(state.get("sections") or [])
    return section


def _update_section_in_state(state: Dict[str, Any], section_id: str, title: str) -> Dict[str, Any]:
    for section in state["sections"]:
        if section["id"] != section_id:
            continue
        old_title = _text(section.get("title"))
        section["title"] = title
        return {"changed": old_title != title, "old_title": old_title}
    raise ValueError(fi18n("ui.backend.text.position_stats_group_not_found"))


def _delete_section_in_state(state: Dict[str, Any], section_id: str) -> Optional[Dict[str, Any]]:
    section = next((item for item in state["sections"] if item.get("id") == section_id), None)
    if not section:
        return None
    if _safe_list(section.get("item_ids")):
        raise ValueError(fi18n("ui.backend.text.position_stats_only_empty_section_deletable"))
    state["sections"] = [item for item in state["sections"] if item.get("id") != section_id]
    return section


def _set_section_collapsed_in_state(state: Dict[str, Any], section_id: str, collapsed: bool) -> Dict[str, Any]:
    for section in state["sections"]:
        if section.get("id") != section_id:
            continue
        old_collapsed = bool(section.get("collapsed"))
        next_collapsed = bool(collapsed)
        section["collapsed"] = next_collapsed
        return {
            "changed": old_collapsed != next_collapsed,
            "old_collapsed": old_collapsed,
            "section": section,
        }
    raise ValueError(fi18n("ui.backend.text.position_stats_group_not_found"))


def _move_section_in_state(
    state: Dict[str, Any],
    section_id: str,
    target_section_id: str = "",
    placement: str = "after",
) -> Dict[str, Any]:
    sections = _safe_list(state.get("sections"))
    moving_section = next((item for item in sections if item.get("id") == section_id), None)
    if not moving_section:
        raise ValueError(fi18n("ui.backend.text.position_stats_group_not_found"))
    remaining = [item for item in sections if item.get("id") != section_id]
    normalized_target = _text(target_section_id)
    insert_index = len(remaining)
    if normalized_target:
        target_index = next(
            (index for index, item in enumerate(remaining) if item.get("id") == normalized_target),
            None,
        )
        if target_index is None:
            raise ValueError(fi18n("ui.backend.text.position_stats_target_group_not_found"))
        insert_index = target_index if placement == "before" else target_index + 1
    remaining[insert_index:insert_index] = [moving_section]
    old_index = next((index for index, item in enumerate(sections) if item.get("id") == section_id), -1)
    new_index = next((index for index, item in enumerate(remaining) if item.get("id") == section_id), -1)
    state["sections"] = remaining
    return {
        "changed": old_index != new_index,
        "old_index": old_index,
        "new_index": new_index,
        "section": moving_section,
    }


def _resolve_new_custom_item_defaults(state: Dict[str, Any]) -> Dict[str, Any]:
    items = [item for item in _safe_dict(state.get("items")).values() if _safe_dict(item)]

    def resolve_majority(field_name: str, fallback: str, normalizer) -> str:
        counter: Dict[str, int] = {}
        for item in items:
            normalized = normalizer(_safe_dict(item).get(field_name))
            if not normalized:
                continue
            counter[normalized] = counter.get(normalized, 0) + 1
        if not counter:
            return fallback
        max_count = max(counter.values())
        winners = [key for key, count in counter.items() if count == max_count]
        if len(winners) != 1:
            return fallback
        return winners[0]

    return {
        "assetClass": resolve_majority("assetClass", ASSET_CLASS_CRYPTO, _normalize_asset_class),
        "marketTag": resolve_majority("marketTag", MARKET_TAG_PERP, _normalize_market_tag),
        "direction": resolve_majority("direction", DIRECTION_LONG, _normalize_direction),
    }


def _add_custom_item_in_state(state: Dict[str, Any], section_id: str) -> str:
    target_section_id = _text(section_id)
    if target_section_id == POSITION_STATS_CUSTOM_SECTION_ID:
        target_section_id = ""
    if not target_section_id:
        target_section_id = _text(_safe_list(state.get("sections"))[0].get("id"))
    section = next((item for item in state["sections"] if item.get("id") == target_section_id), None)
    if not section:
        raise ValueError(fi18n("ui.backend.text.position_stats_target_section_not_found"))
    index = int(state.get("next_custom_item_index") or 1)
    item_id = f"custom-{index}"
    custom_defaults = _resolve_new_custom_item_defaults(state)
    custom_item = _normalize_custom_item({**custom_defaults, "id": item_id, "updatedAt": _now_iso()})
    state.setdefault("items", {})[item_id] = custom_item
    section["item_ids"] = [item_id, *_safe_list(section.get("item_ids"))]
    degree = _normalize_aggregation_degree(state.get("aggregation_degree"))
    current_custom_order = [
        item_id,
        *[
            _text(existing_item_id)
            for existing_item_id in _safe_dict(state.get("custom_section_orders")).get(degree, [])
            if _text(existing_item_id) and _text(existing_item_id) != item_id
        ],
    ]
    state.setdefault("custom_section_orders", {})[degree] = current_custom_order
    state["next_custom_item_index"] = index + 1
    return item_id


def _update_custom_item_in_state(state: Dict[str, Any], item_id: str, patch: Dict[str, Any]) -> None:
    current = _safe_dict(state.get("items")).get(item_id)
    if not current:
        raise ValueError(fi18n("ui.backend.text.position_stats_custom_item_not_found"))
    patch_data = _safe_dict(patch)
    if _safe_dict(patch_data.get("priceBinding") or current.get("priceBinding")).get("enabled"):
        patch_data = {**patch_data, "latestPriceText": ""}
    next_item = _normalize_custom_item({**current, **patch_data, "id": item_id, "updatedAt": _now_iso()})
    state["items"][item_id] = next_item


def _delete_custom_item_in_state(state: Dict[str, Any], item_id: str) -> Optional[bool]:
    if item_id not in state["items"]:
        return None
    old_item = _safe_dict(state["items"].get(item_id))
    binding = _safe_dict(old_item.get("priceBinding"))
    state["items"].pop(item_id, None)
    if binding.get("enabled"):
        state.setdefault("price_snapshots", {}).pop(_custom_binding_price_key(item_id, binding), None)
    for section in state["sections"]:
        section["item_ids"] = [item for item in _safe_list(section.get("item_ids")) if item != item_id]
    return bool(binding.get("enabled"))


def _update_item_freshness_in_state(state: Dict[str, Any], item_id: str, freshness: str) -> str:
    old = _item_freshness(state, item_id)
    state.setdefault("item_freshness", {})[item_id] = freshness
    return old


def _update_custom_item_binding_freshness_in_state(state: Dict[str, Any], item_id: str, freshness: str) -> str:
    item = _safe_dict(state.get("items")).get(item_id)
    if not item:
        raise ValueError(fi18n("ui.backend.text.position_stats_custom_item_not_found"))
    binding = _safe_dict(item.get("priceBinding"))
    if not binding.get("enabled"):
        raise ValueError(fi18n("ui.backend.text.position_stats_custom_item_subscription_missing"))
    old = _normalize_custom_binding_freshness(binding.get("freshness"))
    binding["freshness"] = freshness
    state["items"][item_id] = _normalize_custom_item({**item, "priceBinding": binding, "updatedAt": _now_iso()})
    return old


def _unbind_custom_item_subscription_reference_in_state(state: Dict[str, Any], item_id: str) -> bool:
    item = _safe_dict(state.get("items")).get(item_id)
    if not item:
        raise ValueError(fi18n("ui.backend.text.position_stats_custom_item_not_found"))
    binding = _safe_dict(item.get("priceBinding"))
    if not binding.get("enabled"):
        return False
    price_key = _custom_binding_price_key(item_id, binding)
    next_item = _normalize_custom_item({
        **item,
        "priceBinding": {"enabled": False},
        "updatedAt": _now_iso(),
    })
    state["items"][item_id] = next_item
    state.setdefault("price_snapshots", {}).pop(price_key, None)
    return True


def _bind_custom_item_existing_subscription_in_state(
    state: Dict[str, Any],
    item_id: str,
    binding: Dict[str, Any],
    price: Optional[float],
    now_iso: str,
) -> None:
    item = _safe_dict(state.get("items")).get(item_id)
    if not item:
        raise ValueError(fi18n("ui.backend.text.position_stats_custom_item_not_found"))
    next_item = _normalize_custom_item({
        **item,
        "latestPriceText": "",
        "priceBinding": binding,
        "updatedAt": now_iso,
    })
    state["items"][item_id] = next_item
    price_key = _custom_binding_price_key(item_id, binding)
    if price is not None:
        state.setdefault("price_snapshots", {})[price_key] = {
            "price": price,
            "updatedAt": _text(binding.get("lastPriceUpdatedAt")) or now_iso,
            "updatedTs": time.time(),
        }


def _update_item_checked_in_state(state: Dict[str, Any], item_id: str, checked: bool) -> Dict[str, Any]:
    runtime_payload = _runtime_payload(state)
    display_item = _safe_dict(_runtime_item_by_id(runtime_payload, item_id))
    if display_item.get("hiddenSmall"):
        return {
            "exists": True,
            "blocked": True,
            "changed": False,
            "old_checked": False,
            "source_ids": _display_item_source_ids(runtime_payload, item_id),
        }
    _, next_state, _ = _prepare_runtime_state(state)
    state.clear()
    state.update(next_state)
    return _set_display_item_checked_state(state, runtime_payload, item_id, checked)


def _update_section_checked_in_state(state: Dict[str, Any], section_id: str, checked: bool) -> Dict[str, Any]:
    runtime_payload = _runtime_payload(state)
    _, next_state, _ = _prepare_runtime_state(state)
    state.clear()
    state.update(next_state)
    display_section = next(
        (
            item
            for item in _safe_list(runtime_payload.get("sections"))
            if _text(item.get("id")) == section_id
        ),
        None,
    )
    if not display_section:
        return {"exists": False, "has_items": False, "display_section": None}
    display_items = _safe_list(display_section.get("items"))
    if not display_items:
        return {"exists": True, "has_items": False, "display_section": display_section}
    if display_section.get("isHiddenSmallSection"):
        return {
            "exists": True,
            "has_items": False,
            "blocked": True,
            "display_section": display_section,
        }
    next_checked = bool(checked)
    changed_count = 0
    affected_source_ids = set()
    for item in display_items:
        result = _set_display_item_checked_state(state, runtime_payload, item.get("id"), next_checked)
        if not result.get("exists"):
            continue
        if result.get("changed"):
            changed_count += 1
        affected_source_ids.update(result.get("source_ids") or [])
    return {
        "exists": True,
        "has_items": True,
        "display_section": display_section,
        "display_item_count": len(display_items),
        "affected_source_count": len(affected_source_ids),
        "changed_count": changed_count,
    }


def _move_item_in_state(
    state: Dict[str, Any],
    item_id: str,
    section_id: str,
    target_item_id: str = "",
    placement: str = "after",
) -> Dict[str, Any]:
    runtime_payload = _runtime_payload(state)
    display_item = _safe_dict(_runtime_item_by_id(runtime_payload, item_id))
    source_section_id = _text(display_item.get("sourceSectionId"))
    if display_item.get("hiddenSmall"):
        if _text(section_id) != POSITION_STATS_HIDDEN_SMALL_SECTION_ID:
            raise ValueError(fi18n("ui.backend.text.position_stats_dust_asset_move_only_within_dust"))
        current_degree = _normalize_aggregation_degree(state.get("aggregation_degree"))
        next_order = [
            _text(item.get("id"))
            for item in _safe_list(
                _safe_dict(
                    next(
                        (
                            section
                            for section in _safe_list(runtime_payload.get("sections"))
                            if _text(_safe_dict(section).get("id")) == POSITION_STATS_HIDDEN_SMALL_SECTION_ID
                        ),
                        {},
                    )
                ).get("items")
            )
            if _text(_safe_dict(item).get("id")) and _text(_safe_dict(item).get("id")) != _text(item_id)
        ]
        insert_index = len(next_order)
        normalized_target_item_id = _text(target_item_id)
        if normalized_target_item_id and normalized_target_item_id in next_order:
            insert_index = next_order.index(normalized_target_item_id)
            if _text(placement) != "before":
                insert_index += 1
        next_order[insert_index:insert_index] = [_text(item_id)]
        state.setdefault("hidden_small_orders", {})[current_degree] = next_order
        return {
            "source_ids": _display_item_source_ids(runtime_payload, item_id),
            "target_anchor_id": normalized_target_item_id,
            "insert_index": insert_index,
            "changed": True,
            "hidden_small_reorder": True,
            "source_section_id": source_section_id,
        }
    _, next_state, _ = _prepare_runtime_state(state)
    state.clear()
    state.update(next_state)
    source_ids = _display_item_source_ids(runtime_payload, item_id)
    if not source_ids:
        return {"source_ids": []}
    target_source_ids = _display_item_source_ids(runtime_payload, target_item_id) if target_item_id else []
    target_anchor_id = ""
    if target_source_ids:
        target_anchor_id = target_source_ids[0] if placement == "before" else target_source_ids[-1]
    target_section = next((item for item in state["sections"] if item.get("id") == section_id), None)
    if not target_section:
        raise ValueError(fi18n("ui.backend.text.position_stats_target_section_not_found"))
    old_layout = [
        {
            "section_id": _text(section.get("id")),
            "item_ids": [_text(entry) for entry in _safe_list(section.get("item_ids")) if _text(entry)],
        }
        for section in state["sections"]
    ]
    for section in state["sections"]:
        section["item_ids"] = [
            entry
            for entry in _safe_list(section.get("item_ids"))
            if entry not in source_ids
        ]
    target_ids = _safe_list(target_section.get("item_ids"))
    insert_index = len(target_ids)
    if target_anchor_id and target_anchor_id in target_ids:
        insert_index = target_ids.index(target_anchor_id)
        if placement != "before":
            insert_index += 1
    target_ids[insert_index:insert_index] = source_ids
    target_section["item_ids"] = target_ids
    next_layout = [
        {
            "section_id": _text(section.get("id")),
            "item_ids": [_text(entry) for entry in _safe_list(section.get("item_ids")) if _text(entry)],
        }
        for section in state["sections"]
    ]
    return {
        "source_ids": source_ids,
        "target_anchor_id": target_anchor_id,
        "insert_index": insert_index,
        "changed": old_layout != next_layout,
        "source_section_id": source_section_id,
    }


def _update_aggregation_degree_in_state(state: Dict[str, Any], new_degree: str) -> str:
    old_degree = _normalize_aggregation_degree(state.get("aggregation_degree"))
    state["aggregation_degree"] = new_degree
    return old_degree


def _update_stablecoin_value_scope_in_state(state: Dict[str, Any], new_scope: str) -> str:
    old_scope = _normalize_stablecoin_value_scope(state.get("stablecoin_value_scope"))
    state["stablecoin_value_scope"] = new_scope
    return old_scope


def _update_include_stablecoin_value_in_chart_in_state(state: Dict[str, Any], new_value: bool) -> bool:
    old_value = bool(state.get("include_stablecoin_value_in_chart", True))
    state["include_stablecoin_value_in_chart"] = bool(new_value)
    return old_value


def _update_visual_panel_visible_in_state(state: Dict[str, Any], new_value: bool) -> bool:
    old_value = bool(state.get("visual_panel_visible", True))
    state["visual_panel_visible"] = bool(new_value)
    return old_value


def _update_equity_snapshot_chart_visible_in_state(state: Dict[str, Any], new_value: bool) -> bool:
    old_value = bool(state.get("equity_snapshot_chart_visible", True))
    state["equity_snapshot_chart_visible"] = bool(new_value)
    return old_value


def _update_visual_scope_in_state(state: Dict[str, Any], new_scope: str) -> str:
    old_scope = _normalize_visual_scope(state.get("visual_scope"))
    state["visual_scope"] = new_scope
    return old_scope


def _update_asset_filter_in_state(state: Dict[str, Any], value: Any) -> Dict[str, Any]:
    old_filter = _normalize_asset_filter(state.get("asset_filter"))
    next_filter = _normalize_asset_filter(value)
    state["asset_filter"] = next_filter
    return {
        "old_filter": old_filter,
        "new_filter": next_filter,
        "changed": old_filter != next_filter,
    }


def _update_visual_metrics_layout_in_state(state: Dict[str, Any], layout: Any) -> Dict[str, Any]:
    old_layout = _normalize_visual_metrics_layout(state.get("visual_metrics_layout"))
    next_layout = _normalize_visual_metrics_layout(layout)
    state["visual_metrics_layout"] = next_layout
    return {
        "old_layout": old_layout,
        "new_layout": next_layout,
        "changed": old_layout != next_layout,
    }


def _clear_hidden_small_checked_in_state(state: Dict[str, Any]) -> int:
    payload = _runtime_payload(state)
    changed_count = 0
    checked_map = state.setdefault("item_checked", {})
    for section in _safe_list(payload.get("sections")):
        if not _safe_dict(section).get("isHiddenSmallSection"):
            continue
        for item in _safe_list(_safe_dict(section).get("items")):
            item_id = _text(_safe_dict(item).get("id"))
            source_ids = _display_item_source_ids(payload, item_id)
            for source_id in [item_id, *source_ids]:
                if checked_map.get(source_id, True) is not False:
                    checked_map[source_id] = False
                    changed_count += 1
    return changed_count


def _update_hidden_small_threshold_in_state(state: Dict[str, Any], value: Any) -> Dict[str, Any]:
    next_value = _normalize_hidden_small_threshold(value)
    old_value = _normalize_hidden_small_threshold(state.get("hidden_small_threshold"))
    state["hidden_small_threshold"] = next_value
    unchecked_count = _clear_hidden_small_checked_in_state(state)
    runtime_entries = _build_runtime_entries(state)
    display_sections = _build_display_sections_for_state(state, runtime_entries)
    freshness_reset_count = _sync_hidden_small_membership_and_freshness(state, display_sections)
    return {
        "old_value": old_value,
        "new_value": next_value,
        "changed": old_value != next_value,
        "unchecked_count": unchecked_count,
        "freshness_reset_count": freshness_reset_count,
    }


def update_item_checked(item_id: str, checked: bool) -> Dict[str, Any]:
    normalized_id = _text(item_id)
    if not normalized_id:
        raise ValueError(fi18n("ui.backend.text.position_stats_item_missing"))
    update_result = _update_state(
        lambda state: _update_item_checked_in_state(state, normalized_id, checked)
    )
    result = _safe_dict(update_result)
    if not result.get("exists"):
        raise ValueError(fi18n("ui.backend.text.position_stats_item_not_found"))
    if result.get("blocked"):
        raise ValueError(fi18n("ui.backend.text.position_stats_dust_asset_item_select_unsupported"))
    if result.get("changed"):
        next_checked = bool(checked)
        dlog(
            "HOLDINGS",
            log_message(
                'main_modules_module_position_stats.update_item_checked_01',
                f"{normalized_id}",
                f"{'yes' if result.get('old_checked') else 'no'}",
                f"{'yes' if next_checked else 'no'}",
            ),
        )
    return build_runtime_summary()


def update_section_checked(section_id: str, checked: bool) -> Dict[str, Any]:
    normalized_section_id = _text(section_id)
    if not normalized_section_id:
        raise ValueError(fi18n("ui.backend.text.position_stats_group_missing"))
    update_result = _update_state(
        lambda state: _update_section_checked_in_state(state, normalized_section_id, checked)
    )
    display_section = _safe_dict(update_result.get("display_section"))
    if not display_section:
        raise ValueError(fi18n("ui.backend.text.position_stats_group_not_found"))
    if not update_result.get("exists"):
        raise ValueError(fi18n("ui.backend.text.position_stats_group_not_found"))
    if update_result.get("blocked"):
        raise ValueError(fi18n("ui.backend.text.position_stats_dust_section_batch_select_unsupported"))
    if not update_result.get("has_items"):
        raise ValueError(fi18n("ui.backend.text.position_stats_group_no_operable_items"))
    next_checked = bool(checked)
    dlog(
        "HOLDINGS",
        log_message(
            'main_modules_module_position_stats.update_section_checked_01',
            f"{_text(display_section.get('title')) or normalized_section_id}",
            f"{'yes' if next_checked else 'no'}",
            f"{int(update_result.get('display_item_count') or 0)}",
            f"{int(update_result.get('affected_source_count') or 0)}",
            f"{int(update_result.get('changed_count') or 0)}",
        ),
    )
    return build_runtime_summary()


def move_item(item_id: str, section_id: str, target_item_id: str = "", placement: str = "after") -> Dict[str, Any]:
    normalized_item_id = _text(item_id)
    normalized_section_id = _text(section_id)
    if not normalized_item_id or not normalized_section_id:
        raise ValueError(fi18n("ui.backend.text.position_stats_item_or_target_section_missing"))
    normalized_target_item_id = _text(target_item_id)
    normalized_placement = _text(placement) or "after"
    result = _update_state(
        lambda state: _move_item_in_state(
            state,
            normalized_item_id,
            normalized_section_id,
            normalized_target_item_id,
            normalized_placement,
        )
    )
    source_ids = _safe_list(_safe_dict(result).get("source_ids"))
    if not source_ids:
        raise ValueError(fi18n("ui.backend.text.position_stats_item_not_found"))
    summary = build_runtime_summary()
    section = next(
        (
            item
            for item in _safe_list(summary.get("sections"))
            if _text(_safe_dict(item).get("id")) == normalized_section_id
        ),
        None,
    )
    item_order = " > ".join(
        _text(item.get("id"))
        for item in _safe_list(_safe_dict(section).get("items"))
        if _text(_safe_dict(item).get("id"))
    )
    dlog(
        "HOLDINGS",
        log_message(
            'main_modules_module_position_stats.move_item_01',
            f"{normalized_item_id}",
            f"{normalized_section_id}",
            f"{normalized_target_item_id or log_message('main_modules_module_position_stats.move_item_02')}",
            f"{normalized_placement}",
            f"{len(source_ids)}",
            f"{item_order}",
        ),
    )
    return summary


def _section_layout_snapshot(sections: Iterable[Any]) -> List[Dict[str, Any]]:
    return [
        {
            "section_id": _text(_safe_dict(section).get("id")),
            "item_ids": [
                _text(item_id)
                for item_id in _safe_list(_safe_dict(section).get("item_ids"))
                if _text(item_id)
            ],
        }
        for section in sections or []
    ]


def _display_item_layout_ids(payload: Dict[str, Any], item_id: str) -> List[str]:
    target_item = _safe_dict(_runtime_item_by_id(payload, item_id))
    ordered_ids: List[str] = []
    seen_ids = set()

    def append_id(candidate: Any) -> None:
        normalized = _text(candidate)
        if not normalized or normalized in seen_ids:
            return
        seen_ids.add(normalized)
        ordered_ids.append(normalized)

    for source_id in _display_item_source_ids(payload, item_id):
        append_id(source_id)
    for row in _safe_list(target_item.get("customContributionRows")):
        append_id(_safe_dict(row).get("itemId"))
    if not ordered_ids and target_item:
        append_id(target_item.get("id"))
    return ordered_ids


def _display_item_contribution_rows(display_item: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [
        _safe_dict(row)
        for row in _safe_list(display_item.get("runtimeContributionRows"))
    ] + [
        _safe_dict(row)
        for row in _safe_list(display_item.get("customContributionRows"))
    ]


def _display_item_all_prediction_market(display_item: Dict[str, Any]) -> bool:
    rows = _display_item_contribution_rows(display_item)
    if rows:
        return all(
            _normalize_asset_class(row.get("assetClass")) == ASSET_CLASS_PREDICTION_MARKET
            for row in rows
        )
    return _normalize_asset_class(display_item.get("assetClass")) == ASSET_CLASS_PREDICTION_MARKET


def _display_item_market_tag(display_item: Dict[str, Any]) -> str:
    if _display_item_all_prediction_market(display_item):
        return MARKET_TAG_PM
    raw = _text(display_item.get("marketTag"))
    upper = raw.upper()
    if upper == MARKET_TAG_SPOT:
        return MARKET_TAG_SPOT
    if upper == MARKET_TAG_PERP:
        return MARKET_TAG_PERP
    if upper == MARKET_TAG_PRED or raw == MARKET_TAG_PM or upper == MARKET_TAG_PM.upper():
        return MARKET_TAG_PM
    return ""


def _display_item_abs_exposure(display_item: Dict[str, Any]) -> float:
    exposure = _number(_safe_dict(display_item.get("metrics")).get("exposure"))
    return abs(exposure) if exposure is not None else 0.0


def _market_layout_specs() -> List[Dict[str, str]]:
    return [
        {"id": "section-market-perp", "title": "Crypto - Perp", "market_tag": MARKET_TAG_PERP},
        {"id": "section-market-pm", "title": "Prediction Market", "market_tag": MARKET_TAG_PM},
        {"id": "section-market-spot", "title": "Crypto - Spot", "market_tag": MARKET_TAG_SPOT},
    ]


def _repartition_by_market_tag_in_state(state: Dict[str, Any]) -> Dict[str, Any]:
    runtime_payload = _runtime_payload(state)
    degree = _normalize_aggregation_degree(state.get("aggregation_degree"))
    _, next_state, _ = _prepare_runtime_state(state)
    state.clear()
    state.update(next_state)
    old_layout = _section_layout_snapshot(state.get("sections"))
    next_sections_by_id = {
        spec["id"]: {
            "id": spec["id"],
            "title": spec["title"],
            "item_ids": [],
            "collapsed": False,
        }
        for spec in _market_layout_specs()
    }
    next_section_id_by_market_tag = {
        spec["market_tag"]: spec["id"]
        for spec in _market_layout_specs()
    }
    assigned_ids = set()
    display_item_count = 0
    source_count = 0
    special_order_changed = False
    custom_section = next(
        (
            _safe_dict(section)
            for section in _safe_list(runtime_payload.get("sections"))
            if _safe_dict(section).get("isCustomSection")
        ),
        {},
    )
    hidden_small_section = next(
        (
            _safe_dict(section)
            for section in _safe_list(runtime_payload.get("sections"))
            if _safe_dict(section).get("isHiddenSmallSection")
        ),
        {},
    )
    current_custom_order = [
        _text(_safe_dict(item).get("id"))
        for item in _safe_list(custom_section.get("items"))
        if _text(_safe_dict(item).get("id"))
    ]
    current_hidden_small_order = [
        _text(_safe_dict(item).get("id"))
        for item in _safe_list(hidden_small_section.get("items"))
        if _text(_safe_dict(item).get("id"))
    ]
    if current_custom_order:
        previous_custom_order = list(_safe_dict(state.get("custom_section_orders")).get(degree, []))
        state.setdefault("custom_section_orders", {})[degree] = current_custom_order
        if previous_custom_order != current_custom_order:
            special_order_changed = True
    if current_hidden_small_order:
        previous_hidden_small_order = list(_safe_dict(state.get("hidden_small_orders")).get(degree, []))
        state.setdefault("hidden_small_orders", {})[degree] = current_hidden_small_order
        if previous_hidden_small_order != current_hidden_small_order:
            special_order_changed = True

    def append_display_item(display_item: Dict[str, Any], *, count_stats: bool) -> None:
        nonlocal display_item_count, source_count
        market_tag = _display_item_market_tag(display_item)
        target_section_id = next_section_id_by_market_tag.get(market_tag)
        if not target_section_id:
            return
        source_ids = [
            source_id
            for source_id in _display_item_layout_ids(runtime_payload, display_item.get("id"))
            if source_id and source_id not in assigned_ids
        ]
        if not source_ids:
            return
        next_sections_by_id[target_section_id]["item_ids"].extend(source_ids)
        assigned_ids.update(source_ids)
        if count_stats:
            display_item_count += 1
            source_count += len(source_ids)

    normal_sections = [
        _safe_dict(section)
        for section in _safe_list(runtime_payload.get("sections"))
        if not _safe_dict(section).get("isCustomSection")
        and not _safe_dict(section).get("isHiddenSmallSection")
    ]
    for section in normal_sections:
        for item in _safe_list(section.get("items")):
            append_display_item(_safe_dict(item), count_stats=True)

    if degree == "low":
        for item in _safe_list(custom_section.get("items")):
            append_display_item(_safe_dict(item), count_stats=True)
    else:
        for item in _safe_list(custom_section.get("items")):
            append_display_item(_safe_dict(item), count_stats=False)
    for item in _safe_list(hidden_small_section.get("items")):
        append_display_item(_safe_dict(item), count_stats=False)

    remaining_ids: List[str] = []
    for section in _safe_list(state.get("sections")):
        for item_id in _safe_list(_safe_dict(section).get("item_ids")):
            normalized = _text(item_id)
            if not normalized or normalized in assigned_ids:
                continue
            assigned_ids.add(normalized)
            remaining_ids.append(normalized)
    if remaining_ids:
        next_sections_by_id["section-market-spot"]["item_ids"].extend(remaining_ids)

    next_sections = [next_sections_by_id[spec["id"]] for spec in _market_layout_specs()]
    state["sections"] = next_sections
    new_layout = _section_layout_snapshot(state.get("sections"))
    return {
        "changed": old_layout != new_layout or special_order_changed,
        "section_count": len(next_sections),
        "display_item_count": display_item_count,
        "source_count": source_count,
    }


def _sort_by_abs_exposure_in_state(state: Dict[str, Any]) -> Dict[str, Any]:
    runtime_payload = _runtime_payload(state)
    degree = _normalize_aggregation_degree(state.get("aggregation_degree"))
    _, next_state, _ = _prepare_runtime_state(state)
    state.clear()
    state.update(next_state)
    old_layout = _section_layout_snapshot(state.get("sections"))
    special_order_changed = False
    display_sections_by_id = {
        _text(_safe_dict(section).get("id")): _safe_dict(section)
        for section in _safe_list(runtime_payload.get("sections"))
        if not _safe_dict(section).get("isCustomSection")
        and not _safe_dict(section).get("isHiddenSmallSection")
    }
    custom_section = next(
        (
            _safe_dict(section)
            for section in _safe_list(runtime_payload.get("sections"))
            if _safe_dict(section).get("isCustomSection")
        ),
        {},
    )
    hidden_small_section = next(
        (
            _safe_dict(section)
            for section in _safe_list(runtime_payload.get("sections"))
            if _safe_dict(section).get("isHiddenSmallSection")
        ),
        {},
    )
    changed_section_count = 0
    display_item_count = 0
    source_count = 0
    for section in _safe_list(state.get("sections")):
        section_data = _safe_dict(section)
        section_id = _text(section_data.get("id"))
        display_section = display_sections_by_id.get(section_id)
        if not display_section:
            continue
        display_items = [_safe_dict(item) for item in _safe_list(display_section.get("items"))]
        if not display_items:
            continue
        original_ids = [
            _text(item_id)
            for item_id in _safe_list(section_data.get("item_ids"))
            if _text(item_id)
        ]
        if not original_ids:
            continue
        original_id_set = set(original_ids)
        ordered_display_items = sorted(
            display_items,
            key=lambda item: (
                -_display_item_abs_exposure(item),
                _text(item.get("displayName")),
                _text(item.get("id")),
            ),
        )
        next_ids: List[str] = []
        touched_ids = set()
        for item in ordered_display_items:
            display_item_count += 1
            for source_id in _display_item_layout_ids(runtime_payload, item.get("id")):
                if source_id not in original_id_set or source_id in touched_ids:
                    continue
                touched_ids.add(source_id)
                next_ids.append(source_id)
                source_count += 1
        next_ids.extend(item_id for item_id in original_ids if item_id not in touched_ids)
        if next_ids != original_ids:
            section["item_ids"] = next_ids
            changed_section_count += 1
    custom_items = [_safe_dict(item) for item in _safe_list(custom_section.get("items"))]
    if custom_items:
        ordered_custom_items = sorted(
            custom_items,
            key=lambda item: (
                -_display_item_abs_exposure(item),
                _text(item.get("displayName")),
                _text(item.get("id")),
            ),
        )
        next_custom_order = [_text(item.get("id")) for item in ordered_custom_items if _text(item.get("id"))]
        previous_custom_order = list(
            _safe_dict(state.get("custom_section_orders")).get(degree, [])
        )
        state.setdefault("custom_section_orders", {})[degree] = next_custom_order
        if next_custom_order != previous_custom_order:
            changed_section_count += 1
            special_order_changed = True
        display_item_count += len(ordered_custom_items)
        source_count += len(ordered_custom_items)
    hidden_small_items = [_safe_dict(item) for item in _safe_list(hidden_small_section.get("items"))]
    if hidden_small_items:
        ordered_hidden_small_items = sorted(
            hidden_small_items,
            key=lambda item: (
                -_display_item_abs_exposure(item),
                _text(item.get("displayName")),
                _text(item.get("id")),
            ),
        )
        next_hidden_small_order = [
            _text(item.get("id")) for item in ordered_hidden_small_items if _text(item.get("id"))
        ]
        previous_hidden_small_order = list(
            _safe_dict(state.get("hidden_small_orders")).get(degree, [])
        )
        state.setdefault("hidden_small_orders", {})[degree] = next_hidden_small_order
        if next_hidden_small_order != previous_hidden_small_order:
            changed_section_count += 1
            special_order_changed = True
        display_item_count += len(ordered_hidden_small_items)
        source_count += sum(
            len(_display_item_layout_ids(runtime_payload, _text(item.get("id")))) or 1
            for item in ordered_hidden_small_items
        )
    new_layout = _section_layout_snapshot(state.get("sections"))
    return {
        "changed": old_layout != new_layout or special_order_changed,
        "section_count": changed_section_count,
        "display_item_count": display_item_count,
        "source_count": source_count,
    }


def repartition_by_market_tag() -> Dict[str, Any]:
    result = _safe_dict(_update_state(_repartition_by_market_tag_in_state))
    summary = build_runtime_summary()
    layout_result = fi18n('ui.backend.text.module_position_stats_repartition_by_market_tag_001') if result.get("changed") else fi18n('ui.backend.text.module_position_stats_repartition_by_market_tag_002')
    dlog(
        "HOLDINGS",
        log_message(
            'main_modules_module_position_stats.repartition_by_market_tag_01',
            f"{int(result.get('section_count') or 0)}",
            f"{int(result.get('display_item_count') or 0)}",
            f"{int(result.get('source_count') or 0)}",
            f"{layout_result}",
        ),
    )
    return summary


def sort_by_abs_exposure() -> Dict[str, Any]:
    result = _safe_dict(_update_state(_sort_by_abs_exposure_in_state))
    summary = build_runtime_summary()
    layout_result = fi18n('ui.backend.text.module_position_stats_repartition_by_market_tag_001') if result.get("changed") else fi18n('ui.backend.text.module_position_stats_repartition_by_market_tag_002')
    dlog(
        "HOLDINGS",
        log_message(
            'main_modules_module_position_stats.sort_by_abs_exposure_01',
            f"{int(result.get('section_count') or 0)}",
            f"{int(result.get('display_item_count') or 0)}",
            f"{int(result.get('source_count') or 0)}",
            f"{layout_result}",
        ),
    )
    return summary


async def update_aggregation_degree(value: str) -> Dict[str, Any]:
    new = _normalize_aggregation_degree(value)
    if _text(value).lower() not in AGGREGATION_DEGREES:
        raise ValueError(fi18n("ui.backend.text.position_aggregation_degree_invalid"))
    old = _update_state(lambda state: _update_aggregation_degree_in_state(state, new))
    if old != new:
        dlog("HOLDINGS", log_message('main_modules_module_position_stats.update_aggregation_degree_01', f"{old}", f"{new}"))
        await sync_price_subscriptions()
    return build_runtime_summary()


def update_stablecoin_value_scope(value: str) -> Dict[str, Any]:
    new = _normalize_stablecoin_value_scope(value)
    if _text(value).lower() not in STABLECOIN_VALUE_SCOPES:
        raise ValueError(fi18n("ui.backend.text.position_stats_value_unit_scope_invalid"))
    old = _update_state(lambda state: _update_stablecoin_value_scope_in_state(state, new))
    if old != new:
        dlog("HOLDINGS", log_message('main_modules_module_position_stats.update_stablecoin_value_scope_01', f"{old}", f"{new}"))
    return build_runtime_summary()


def update_include_stablecoin_value_in_chart(value: Any) -> Dict[str, Any]:
    new = bool(value)
    old = _update_state(lambda state: _update_include_stablecoin_value_in_chart_in_state(state, new))
    if old != new:
        dlog("HOLDINGS", log_message(
            'main_modules_module_position_stats.update_include_stablecoin_value_in_chart_01',
            f"{log_message('main_modules_module_position_stats.update_equity_snapshot_chart_visible_03') if old else log_message('main_modules_module_position_stats.update_equity_snapshot_chart_visible_02')}",
            f"{log_message('main_modules_module_position_stats.update_equity_snapshot_chart_visible_03') if new else log_message('main_modules_module_position_stats.update_equity_snapshot_chart_visible_02')}",
        ))
    return build_runtime_summary()


def update_visual_panel_visible(value: Any) -> Dict[str, Any]:
    new = bool(value)
    old = _update_state(lambda state: _update_visual_panel_visible_in_state(state, new))
    if old != new:
        dlog("HOLDINGS", log_message(
            'main_modules_module_position_stats.update_visual_panel_visible_01',
            f"{log_message('main_modules_module_position_stats.update_equity_snapshot_chart_visible_03') if old else log_message('main_modules_module_position_stats.update_equity_snapshot_chart_visible_02')}",
            f"{log_message('main_modules_module_position_stats.update_equity_snapshot_chart_visible_03') if new else log_message('main_modules_module_position_stats.update_equity_snapshot_chart_visible_02')}",
        ))
    return build_runtime_summary()


def update_equity_snapshot_chart_visible(value: Any) -> Dict[str, Any]:
    new = bool(value)
    old = _update_state(lambda state: _update_equity_snapshot_chart_visible_in_state(state, new))
    if old != new:
        dlog("HOLDINGS", log_message(
            'main_modules_module_position_stats.update_equity_snapshot_chart_visible_01',
            f"{log_message('main_modules_module_position_stats.update_equity_snapshot_chart_visible_03') if old else log_message('main_modules_module_position_stats.update_equity_snapshot_chart_visible_02')}",
            f"{log_message('main_modules_module_position_stats.update_equity_snapshot_chart_visible_03') if new else log_message('main_modules_module_position_stats.update_equity_snapshot_chart_visible_02')}",
        ))
    return build_runtime_summary()


def update_visual_scope(value: Any) -> Dict[str, Any]:
    new = _normalize_visual_scope(value)
    if _text(value).upper() not in POSITION_STATS_VISUAL_SCOPES:
        raise ValueError(fi18n("ui.backend.text.position_stats_visual_scope_invalid"))
    old = _update_state(lambda state: _update_visual_scope_in_state(state, new))
    if old != new:
        dlog("HOLDINGS", log_message('main_modules_module_position_stats.update_visual_scope_01', f"{old}", f"{new}"))
    return build_runtime_summary()


async def update_asset_filter(value: Any) -> Dict[str, Any]:
    data = _safe_dict(value)
    raw_mode = _text(data.get("mode")).lower()
    if raw_mode not in ASSET_FILTER_MODES:
        raise ValueError(fi18n("ui.backend.text.position_stats_asset_filter_mode_invalid"))
    result = _safe_dict(_update_state(lambda state: _update_asset_filter_in_state(state, data)))
    if result.get("changed"):
        next_filter = _normalize_asset_filter(result.get("new_filter"))
        dlog(
            "HOLDINGS",
            log_message(
                'main_modules_module_position_stats.update_asset_filter_01',
                f"{next_filter.get('mode')}",
                f"{len(_safe_list(next_filter.get('blacklist')))}",
                f"{len(_safe_list(next_filter.get('whitelist')))}",
            ),
        )
        await sync_price_subscriptions()
    return build_runtime_summary()


def clear_equity_snapshots() -> Dict[str, Any]:
    removed_count = EQUITY_SNAPSHOTS.clear()
    dlog("HOLDINGS", log_message(
        'main_modules_module_position_stats.clear_equity_snapshots_01',
        f"{removed_count}",
    ))
    return build_runtime_summary()


def reset_equity_snapshots_from_date(start_date: Any) -> Dict[str, Any]:
    normalized_date = _text(start_date)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", normalized_date):
        raise ValueError(fi18n("ui.backend.text.position_stats_equity_snapshot_date_invalid"))
    removed_count, remaining_count = EQUITY_SNAPSHOTS.keep_from(normalized_date)
    dlog(
        "HOLDINGS",
        log_message(
            'main_modules_module_position_stats.reset_equity_snapshots_from_date_01',
            f"{normalized_date}",
            f"{removed_count}",
            f"{remaining_count}",
        ),
    )
    return build_runtime_summary()


def update_visual_metrics_layout(layout: Any) -> Dict[str, Any]:
    result = _safe_dict(_update_state(lambda state: _update_visual_metrics_layout_in_state(state, layout)))
    if result.get("changed"):
        new_layout = _safe_list(result.get("new_layout"))
        visible_count = sum(1 for item in new_layout if _safe_dict(item).get("visible") is not False)
        order_text = " > ".join(_text(_safe_dict(item).get("key")) for item in new_layout if _text(_safe_dict(item).get("key")))
        dlog(
            "HOLDINGS",
            log_message(
                'main_modules_module_position_stats.update_visual_metrics_layout_01',
                f"{visible_count}",
                f"{len(new_layout)}",
                f"{order_text}",
            ),
        )
    return build_runtime_summary()


async def update_hidden_small_threshold(value: Any) -> Dict[str, Any]:
    result = _safe_dict(_update_state(lambda state: _update_hidden_small_threshold_in_state(state, value)))
    if result.get("changed"):
        dlog(
            "HOLDINGS",
            log_message(
                'main_modules_module_position_stats.update_hidden_small_threshold_01',
                f"{result.get('old_value', 0)}",
                f"{result.get('new_value', 0)}",
                f"{int(result.get('unchecked_count') or 0)}",
                f"{int(result.get('freshness_reset_count') or 0)}",
            ),
        )
        await sync_price_subscriptions()
    return build_runtime_summary()


def _owner_key(item_id: str, component: Dict[str, Any]) -> str:
    quote_currency = _component_subscription_quote(component)
    return "::".join(
        [
            POSITION_STATS_OWNER_PREFIX,
            _text(item_id),
            _text(component.get("exchange")),
            _text(component.get("account")),
            _text(component.get("marketType") or component.get("marketTag")),
            _text(component.get("symbol")),
            quote_currency,
            _text(component.get("hyperliquidDexType")),
        ]
    )


def _subscription_component_key(component: Dict[str, Any]) -> str:
    quote_currency = _component_subscription_quote(component)
    symbol = _component_position_symbol(component) if _is_crypto_spot_component(component) else _text(component.get("symbol"))
    return "|".join(
        [
            _text(component.get("exchange")),
            _text(component.get("account")),
            _text(component.get("positionRefreshMarketType") or component.get("marketType") or "FUTURES"),
            symbol,
            quote_currency,
            _text(component.get("hyperliquidDexType")),
        ]
    )


def _exposure_rate_owner_key(item_id: str, component: Dict[str, Any]) -> str:
    if _is_spot_direct_exposure_component(component):
        return ""
    if not _requires_exposure_rate_conversion(component.get("exchange"), _component_pricing_quote(component)):
        return ""
    return "::".join(
        [
            POSITION_STATS_OWNER_PREFIX,
            _text(item_id),
            _text(component.get("exchange")),
            _text(component.get("account")),
            "SPOT",
            POSITION_STATS_EXPOSURE_RATE_SYMBOL,
            POSITION_STATS_EXPOSURE_RATE_QUOTE,
            "",
            "EXPOSURE_RATE",
        ]
    )


def _custom_binding_exposure_rate_owner_key(item_id: str, binding: Dict[str, Any]) -> str:
    if not _requires_exposure_rate_conversion(binding.get("exchange"), _text(binding.get("quoteCurrency"))):
        return ""
    return "::".join(
        [
            POSITION_STATS_OWNER_PREFIX,
            "CUSTOM",
            _text(item_id),
            _text(binding.get("exchange")).lower(),
            _text(binding.get("account")),
            "SPOT",
            POSITION_STATS_EXPOSURE_RATE_SYMBOL,
            POSITION_STATS_EXPOSURE_RATE_QUOTE,
            "LAST",
            "EXPOSURE_RATE",
        ]
    )


def _iter_runtime_items(payload: Dict[str, Any]) -> Iterable[Dict[str, Any]]:
    for section in _safe_list(payload.get("sections")):
        for item in _safe_list(section.get("items")):
            if item.get("kind") == SOURCE_KIND_RUNTIME:
                yield item


def _active_subscription_targets(state: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    payload = _runtime_payload(state)
    targets = {}
    for item in _iter_runtime_items(payload):
        freshness = _normalize_freshness(item.get("freshness"))
        intent = FRESHNESS_INTENT.get(freshness)
        if not intent:
            continue
        for component in _safe_list(item.get("components")):
            if _is_prediction_market_component(component) or component.get("marketTag") == "":
                continue
            rate_owner = _exposure_rate_owner_key(item.get("id"), component)
            if rate_owner:
                rate_symbol = _position_stats_spot_symbol_input(
                    component.get("exchange"),
                    POSITION_STATS_EXPOSURE_RATE_SYMBOL,
                    POSITION_STATS_EXPOSURE_RATE_QUOTE,
                )
                if rate_symbol:
                    targets[rate_owner] = {
                        "owner": rate_owner,
                        "exchange": _text(component.get("exchange")),
                        "account": _text(component.get("account")),
                        "market_type": "SPOT",
                        "symbol": rate_symbol,
                        "intent": intent,
                        "price_key": _component_exposure_rate_price_key(component),
                        "price_type": "LAST",
                    }
            route = _component_fiat_value_route(component)
            for route_name, route_base, route_quote in _fiat_route_pairs(route):
                route_symbol = _position_stats_spot_symbol_input(component.get("exchange"), route_base, route_quote)
                if not route_symbol:
                    continue
                route_owner = _fiat_route_owner_key(item.get("id"), component, route_name, route_base, route_quote)
                targets[route_owner] = {
                    "owner": route_owner,
                    "exchange": _text(component.get("exchange")),
                    "account": _text(component.get("account")),
                    "market_type": "SPOT",
                    "symbol": route_symbol,
                    "intent": intent,
                    "price_key": _component_fiat_route_price_key(component, route_base, route_quote),
                    "price_type": "LAST",
                }
            if _is_spot_direct_exposure_component(component) or _is_spot_rate_only_component(component, state):
                continue
            quote_currency = _component_subscription_quote(component)
            ws_symbol = build_exchange_symbol_input(
                component.get("exchange"),
                component.get("symbol"),
                quote_currency,
                hyperliquid_dex_type=component.get("hyperliquidDexType"),
                market_type=component.get("marketType"),
            )
            if not ws_symbol:
                continue
            owner = _owner_key(item.get("id"), component)
            targets[owner] = {
                "owner": owner,
                "exchange": _text(component.get("exchange")),
                "account": _text(component.get("account")),
                "market_type": _text(component.get("marketType") or "FUTURES"),
                "symbol": ws_symbol,
                "intent": intent,
                "price_key": _text(component.get("componentPriceKey")),
            }
    for item_id, item in _safe_dict(state.get("items")).items():
        binding = _safe_dict(_safe_dict(item).get("priceBinding"))
        if not binding.get("enabled"):
            continue
        if _is_spot_direct_exposure_binding(binding):
            continue
        intent = FRESHNESS_INTENT.get(_normalize_custom_binding_freshness(binding.get("freshness")), "THRIFTY")
        owner = _custom_binding_owner_key(item_id, binding)
        price_key = _custom_binding_price_key(item_id, binding)
        if _is_prediction_market_market_tag(binding.get("marketTag")):
            provider = _text(binding.get("provider") or binding.get("exchange") or "polymarket").lower()
            if provider not in {"polymarket", "hyperliquid"}:
                provider = "polymarket"
            raw_asset_id = _text(binding.get("rawAssetId") or binding.get("raw_asset_id"))
            if provider == "hyperliquid" and not raw_asset_id:
                raw_asset_id = _text(binding.get("symbol"))
            targets[owner] = {
                "owner": owner,
                "exchange": provider,
                "account": _text(binding.get("account")),
                "market_type": "PM",
                "symbol": _text(binding.get("symbol")),
                "raw_asset_id": raw_asset_id,
                "source_feed_id": _text(binding.get("sourceFeedId")),
                "intent": intent,
                "price_key": price_key,
                "price_type": _text(binding.get("priceType")) or "LAST",
                "provider": provider,
                "display_symbol": _text(binding.get("displaySymbol")) or _text(item.get("name")) or _text(binding.get("symbol")),
                "event_identifier": _text(binding.get("eventIdentifier")) or _text(binding.get("symbol")),
                "market_identifier": _text(binding.get("marketIdentifier")),
                "market_group_label": _text(binding.get("marketGroupLabel")),
                "market_option_label": _text(binding.get("marketOptionLabel")),
                "outcome": _text(binding.get("outcomeSide")),
                "outcome_label_display": _text(binding.get("outcomeLabelDisplay")),
                "outcome_label_raw": _text(binding.get("outcomeLabelRaw")),
            }
            continue
        rate_owner = _custom_binding_exposure_rate_owner_key(item_id, binding)
        if rate_owner:
            rate_symbol = _position_stats_spot_symbol_input(
                binding.get("exchange"),
                POSITION_STATS_EXPOSURE_RATE_SYMBOL,
                POSITION_STATS_EXPOSURE_RATE_QUOTE,
            )
            if rate_symbol:
                targets[rate_owner] = {
                    "owner": rate_owner,
                    "exchange": _text(binding.get("exchange")),
                    "account": _text(binding.get("account")),
                    "market_type": "SPOT",
                    "symbol": rate_symbol,
                    "intent": intent,
                    "price_key": _custom_binding_exposure_rate_price_key(item_id, binding),
                    "price_type": "LAST",
                }
        route = _binding_fiat_value_route(binding)
        for route_name, route_base, route_quote in _fiat_route_pairs(route):
            route_symbol = _position_stats_spot_symbol_input(binding.get("exchange"), route_base, route_quote)
            if not route_symbol:
                continue
            route_owner = _custom_binding_fiat_route_owner_key(item_id, binding, route_name, route_base, route_quote)
            targets[route_owner] = {
                "owner": route_owner,
                "exchange": _text(binding.get("exchange")),
                "account": _text(binding.get("account")),
                "market_type": "SPOT",
                "symbol": route_symbol,
                "intent": intent,
                "price_key": _custom_binding_fiat_route_price_key(item_id, binding, route_base, route_quote),
                "price_type": "LAST",
            }
        ws_symbol = _custom_binding_ws_symbol(binding)
        if not ws_symbol:
            continue
        targets[owner] = {
            "owner": owner,
            "exchange": _text(binding.get("exchange")),
            "account": _text(binding.get("account")),
            "market_type": _text(binding.get("marketType") or "FUTURES"),
            "symbol": ws_symbol,
            "source_feed_id": _text(binding.get("sourceFeedId")),
            "intent": intent,
            "price_key": price_key,
            "price_type": _text(binding.get("priceType")) or "LAST",
            "price_env": _text(binding.get("priceEnv")) or None,
        }
    return targets


async def _subscribe_target(target: Dict[str, Any]) -> None:
    if _text(target.get("market_type")).upper() == "PM":
        if PM_FEED is None:
            return
        await PM_FEED.subscribe(
            _text(target.get("provider") or "polymarket"),
            target["symbol"],
            owner=target["owner"],
            intent=target["intent"],
            display_symbol=target.get("display_symbol") or target["symbol"],
            price_type=target.get("price_type") or "LAST",
            account_id=target.get("account") or "",
            account_name=target.get("account") or "",
            event_identifier=target.get("event_identifier") or target["symbol"],
            market_identifier=target.get("market_identifier") or "",
            raw_asset_id=target.get("raw_asset_id") or "",
            market_group_label=target.get("market_group_label") or "",
            market_option_label=target.get("market_option_label") or "",
            outcome=target.get("outcome") or "",
            outcome_label_display=target.get("outcome_label_display") or "",
            outcome_label_raw=target.get("outcome_label_raw") or "",
        )
        return
    if FEED is None:
        return
    await FEED.subscribe(
        target["exchange"],
        target["symbol"],
        owner=target["owner"],
        market_type=target["market_type"],
        intent=target["intent"],
        account_name=target.get("account") or "",
        price_type=target.get("price_type") or None,
        price_env=target.get("price_env") or None,
    )


async def _unsubscribe_target(target: Dict[str, Any]) -> None:
    if _text(target.get("market_type")).upper() == "PM":
        if PM_FEED is None:
            return
        await PM_FEED.unsubscribe(
            _text(target.get("provider") or "polymarket"),
            target["symbol"],
            owner=target["owner"],
        )
        return
    if FEED is None:
        return
    await FEED.unsubscribe(
        target["exchange"],
        target["symbol"],
        owner=target["owner"],
        market_type=target["market_type"],
        account_name=target.get("account") or "",
        price_type=target.get("price_type") or None,
        price_env=target.get("price_env") or None,
    )


async def sync_price_subscriptions() -> None:
    state = _read_state()
    current = {
        key: _safe_dict(value)
        for key, value in _safe_dict(state.get("subscription_refs")).items()
        if key
    }
    targets = _active_subscription_targets(state)

    for owner, previous in current.items():
        target = targets.get(owner)
        if target and _subscription_ref_matches(previous, target):
            continue
        await _unsubscribe_target(previous)

    for owner, target in targets.items():
        previous = current.get(owner)
        if previous and _subscription_ref_matches(previous, target):
            continue
        await _subscribe_target(target)

    _update_state_fields({"subscription_refs": targets})


async def _sync_subscription_price_snapshots() -> None:
    if FEED is None and PM_FEED is None:
        return
    state = _read_state()
    targets = _active_subscription_targets(state)
    existing_snapshots = _safe_dict(state.get("price_snapshots"))
    next_snapshots: Dict[str, Dict[str, Any]] = {}

    for target in targets.values():
        price_key = _text(target.get("price_key"))
        if not price_key:
            continue
        try:
            if _text(target.get("market_type")).upper() == "PM":
                if PM_FEED is None:
                    continue
                snapshot = await PM_FEED.get_stream_snapshot(
                    _text(target.get("provider") or "polymarket"),
                    target.get("symbol"),
                    target.get("price_type") or "LAST",
                )
                price = float(_pm_price_from_snapshot(_safe_dict(snapshot), target.get("price_type")) or 0.0)
            else:
                if FEED is None:
                    continue
                if _text(target.get("price_type")):
                    price = float(
                        await FEED.get_price_by_type(
                            target.get("exchange"),
                            target.get("symbol"),
                            price_type=target.get("price_type"),
                            market_type=target.get("market_type"),
                            account_name=target.get("account") or "",
                        )
                        or 0.0
                    )
                else:
                    price = float(
                        await FEED.get_price(
                            target.get("exchange"),
                            target.get("symbol"),
                            market_type=target.get("market_type"),
                            account_name=target.get("account") or "",
                        )
                        or 0.0
                    )
        except Exception:
            continue
        if price <= 0:
            continue
        current_price = _number(_safe_dict(existing_snapshots.get(price_key)).get("price"))
        if current_price is not None and abs(current_price - price) <= 1e-12:
            continue
        snapshot_updated_at = ""
        if _text(target.get("market_type")).upper() == "PM":
            try:
                snapshot_updated_at = _iso_from_ts(_safe_dict(snapshot).get("updated_at"))
            except Exception:
                snapshot_updated_at = ""
        next_snapshots[price_key] = {
            "price": price,
            "updatedAt": snapshot_updated_at or _now_iso(),
            "updatedTs": time.time(),
        }

    _merge_price_snapshots(next_snapshots)


async def update_item_freshness(item_id: str, freshness: str) -> Dict[str, Any]:
    normalized_id = _text(item_id)
    normalized_freshness = _normalize_freshness(freshness)
    if not normalized_id:
        raise ValueError(fi18n("ui.backend.text.position_stats_item_missing"))
    if _text(freshness).upper() not in FRESHNESS_LEVELS:
        raise ValueError(fi18n("ui.backend.text.position_stats_data_freshness_invalid"))
    if not _runtime_item_exists(normalized_id):
        raise ValueError(fi18n("ui.backend.text.position_stats_item_not_found"))
    old = _update_state(
        lambda state: _update_item_freshness_in_state(state, normalized_id, normalized_freshness)
    )
    if old != normalized_freshness:
        dlog("HOLDINGS", log_message(
            'main_modules_module_position_stats.update_item_freshness_01',
            f"{normalized_id}",
            f"{old}",
            f"{normalized_freshness}",
        ))
    await sync_price_subscriptions()
    return build_runtime_summary()


async def update_custom_item_binding_freshness(item_id: str, freshness: str) -> Dict[str, Any]:
    normalized_id = _text(item_id)
    normalized_freshness = _normalize_custom_binding_freshness(freshness)
    if not normalized_id:
        raise ValueError(fi18n("ui.backend.text.position_stats_custom_item_missing"))
    if _text(freshness).upper() not in CUSTOM_BINDING_FRESHNESS_LEVELS:
        raise ValueError(fi18n("ui.backend.text.position_stats_data_freshness_invalid"))
    old = _update_state(
        lambda state: _update_custom_item_binding_freshness_in_state(state, normalized_id, normalized_freshness)
    )
    if old != normalized_freshness:
        dlog("HOLDINGS", log_message(
            'main_modules_module_position_stats.update_custom_item_binding_freshness_01',
            f"{normalized_id}",
            f"{old}",
            f"{normalized_freshness}",
        ))
    await sync_price_subscriptions()
    return build_runtime_summary()


async def unbind_custom_item_subscription_reference(item_id: str) -> Dict[str, Any]:
    normalized_id = _text(item_id)
    if not normalized_id:
        raise ValueError(fi18n("ui.backend.text.position_stats_custom_item_missing"))
    removed = _update_state(
        lambda state: _unbind_custom_item_subscription_reference_in_state(state, normalized_id)
    )
    if removed is False:
        return build_runtime_summary()
    dlog("HOLDINGS", log_message('main_modules_module_position_stats.unbind_custom_item_subscription_reference_01', f"{normalized_id}"))
    await sync_price_subscriptions()
    return build_runtime_summary()


def _find_runtime_item(item_id: str) -> Optional[Dict[str, Any]]:
    payload = build_runtime_summary()
    target_id = _text(item_id)
    for item in _safe_list(payload.get("items")):
        if _text(item.get("id")) == target_id:
            return item
    return None


def _runtime_item_exists(item_id: str) -> bool:
    target_id = _text(item_id)
    if not target_id:
        return False
    return any(_text(item.get("id")) == target_id for item in _safe_list(build_runtime_summary().get("items")))


def _runtime_item_by_id(payload: Dict[str, Any], item_id: str) -> Optional[Dict[str, Any]]:
    target_id = _text(item_id)
    if not target_id:
        return None
    for item in _safe_list(payload.get("items")):
        if _text(item.get("id")) == target_id:
            return item
    return None


async def bind_custom_item_existing_subscription(item_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    normalized_id = _text(item_id)
    if not normalized_id:
        raise ValueError(fi18n("ui.backend.text.position_stats_custom_item_missing"))
    binding = _normalize_custom_price_binding(_binding_from_existing_subscription_payload(payload))
    binding = _align_custom_binding_to_item_value_unit(normalized_id, binding)
    if not binding.get("enabled"):
        raise ValueError(fi18n("ui.backend.text.position_stats_subscription_item_cannot_bind"))
    price = None if _binding_fiat_value_route(binding) else _existing_subscription_price(payload)
    now_iso = _now_iso()
    if price is not None:
        binding = {
            **binding,
            "lastPrice": price,
            "lastPriceUpdatedAt": _text(payload.get("updatedAt") or payload.get("updated_at")) or now_iso,
        }
    _update_state(
        lambda state: _bind_custom_item_existing_subscription_in_state(
            state,
            normalized_id,
            binding,
            price,
            now_iso,
        )
    )
    feed_id = _text(payload.get("feedId") or payload.get("feed_id"))
    dlog(
        "HOLDINGS",
        log_message('main_modules_module_position_stats.bind_custom_item_existing_subscription_01', f"{normalized_id}")
        + (f" | {feed_id}" if feed_id else ""),
    )
    await sync_price_subscriptions()
    payload_out = build_runtime_summary()
    payload_out["bound_item_id"] = normalized_id
    return payload_out


async def _fetch_position_stats_spot_price(
    exchange: Any,
    account: Any,
    base_symbol: Any,
    quote_currency: Any,
    *,
    scene: str,
) -> Optional[float]:
    ws_symbol = _position_stats_spot_symbol_input(exchange, base_symbol, quote_currency)
    if not ws_symbol:
        return None
    subscribed_price = 0.0
    try:
        if FEED is not None:
            subscribed_price = float(
                await FEED.get_price(
                    exchange,
                    ws_symbol,
                    market_type="SPOT",
                    account_name=account,
                    price_type="LAST",
                )
                or 0.0
            )
    except Exception:
        subscribed_price = 0.0
    if subscribed_price > 0:
        return subscribed_price
    try:
        adapter = await get_exchange_adapter(
            _text(exchange).lower(),
            _text(account),
            market_type="SPOT",
        )
        get_rest_price_fn = getattr(adapter, "get_rest_price", None)
        if callable(get_rest_price_fn):
            return float(await get_rest_price_fn(ws_symbol, market_type="SPOT") or 0.0) or None
    except Exception as exc:
        try:
            dlog(
                "HOLDINGS",
                log_message(
                    'main_modules_module_position_stats.fetch_position_stats_spot_price_01',
                    f"{exchange}",
                    f"{ws_symbol}",
                    f"{scene}",
                    f"{exc}",
                ),
            )
        except Exception:
            pass
    return None


async def _refresh_fiat_route_prices_for_component(
    component: Dict[str, Any],
    state: Dict[str, Any],
    *,
    scene: str,
) -> bool:
    route = _component_fiat_value_route(component)
    pairs = _fiat_route_pairs(route)
    if not pairs:
        return True
    ok = True
    for _, route_base, route_quote in pairs:
        price = await _fetch_position_stats_spot_price(
            component.get("exchange"),
            component.get("account"),
            route_base,
            route_quote,
            scene=scene,
        )
        if price is None or price <= 0:
            ok = False
            continue
        state.setdefault("price_snapshots", {})[_component_fiat_route_price_key(component, route_base, route_quote)] = {
            "price": price,
            "updatedAt": _now_iso(),
            "updatedTs": time.time(),
        }
    return ok


def _display_item_source_ids(payload: Dict[str, Any], item_id: str) -> List[str]:
    target_id = _text(item_id)
    if not target_id:
        return []
    item = _runtime_item_by_id(payload, target_id)
    source_ids = [
        _text(source_id)
        for source_id in _safe_list(_safe_dict(item).get("aggregateSourceItemIds"))
        if _text(source_id)
    ]
    if source_ids:
        return source_ids
    if item:
        return [target_id]
    return []


async def _refresh_component_price(component: Dict[str, Any], state: Dict[str, Any], *, scene: str) -> bool:
    if _is_open_order_quote_component(component) and _is_prediction_market_component(component):
        return True
    if _is_prediction_market_component(component):
        return False
    if _is_spot_direct_exposure_component(component):
        return False
    route_prices_ok = await _refresh_fiat_route_prices_for_component(component, state, scene=scene)
    if not _is_spot_rate_only_component(component, state):
        try:
            response = await module_market.get_realtime_price_direct(
                get_exchange_adapter,
                component.get("exchange"),
                component.get("account"),
                component.get("symbol"),
                component.get("quoteCurrency") or _spot_quote(component.get("exchange")),
                market_type=component.get("marketType"),
                hyperliquid_dex_type=component.get("hyperliquidDexType"),
                scene=scene,
                context_label=fi18n('ui.backend.text.module_position_stats_refresh_component_price_001'),
            )
        except Exception:
            if _can_fallback_stablecoin_usdt_price(component):
                response = {"price": 1.0}
            else:
                return False
        direct_price = _number(_safe_dict(response).get("price"))
        if direct_price is None or direct_price <= 0:
            if _can_fallback_stablecoin_usdt_price(component):
                direct_price = 1.0
            else:
                return False

        ws_symbol = build_exchange_symbol_input(
            component.get("exchange"),
            component.get("symbol"),
            component.get("quoteCurrency") or _spot_quote(component.get("exchange")),
            hyperliquid_dex_type=component.get("hyperliquidDexType"),
            market_type=component.get("marketType"),
        )
        subscribed_price = 0.0
        try:
            if FEED is not None and ws_symbol:
                subscribed_price = float(
                    await FEED.get_price(
                        component.get("exchange"),
                        ws_symbol,
                        market_type=component.get("marketType"),
                        account_name=component.get("account"),
                    )
                    or 0.0
                )
        except Exception:
            subscribed_price = 0.0

        price = subscribed_price if subscribed_price > 0 else direct_price
        price_key = _text(component.get("componentPriceKey"))
        if not price_key:
            return False
        state.setdefault("price_snapshots", {})[price_key] = {
            "price": price,
            "updatedAt": _now_iso(),
            "updatedTs": time.time(),
        }
    rate_price_key = _component_exposure_rate_price_key(component)
    if rate_price_key:
        try:
            rate_response = await module_market.get_realtime_price_direct(
                get_exchange_adapter,
                component.get("exchange"),
                component.get("account"),
                POSITION_STATS_EXPOSURE_RATE_SYMBOL,
                POSITION_STATS_EXPOSURE_RATE_QUOTE,
                market_type="SPOT",
                scene=scene,
                context_label=fi18n('ui.backend.text.module_position_stats_refresh_component_price_001'),
            )
            rate_direct_price = _number(_safe_dict(rate_response).get("price"))
        except Exception:
            rate_direct_price = None
        rate_ws_symbol = build_exchange_symbol_input(
            component.get("exchange"),
            POSITION_STATS_EXPOSURE_RATE_SYMBOL,
            POSITION_STATS_EXPOSURE_RATE_QUOTE,
            market_type="SPOT",
        )
        rate_subscribed_price = 0.0
        try:
            if FEED is not None and rate_ws_symbol:
                rate_subscribed_price = float(
                    await FEED.get_price(
                        component.get("exchange"),
                        rate_ws_symbol,
                        market_type="SPOT",
                        account_name=component.get("account"),
                    )
                    or 0.0
                )
        except Exception:
            rate_subscribed_price = 0.0
        rate_price = rate_subscribed_price if rate_subscribed_price > 0 else (rate_direct_price or 0.0)
        if rate_price > 0:
            state.setdefault("price_snapshots", {})[rate_price_key] = {
                "price": rate_price,
                "updatedAt": _now_iso(),
                "updatedTs": time.time(),
            }
    return (not _is_spot_rate_only_component(component, state) or bool(rate_price_key)) and route_prices_ok


def _completed_full_position_refresh_token(bucket_key: str):
    """仅允许本轮复用完整成功且未被替换的账户快照；部分失败仍执行原有查询。"""
    state = module_position.POSITION_CLIENT_STATES.get(bucket_key, {})
    if get_system_shutdown_flag() or not state.get("client_connected"):
        return None
    if any(state.get(key) != "IDLE" for key in (
        "refresh_status", "balance_refresh_status", "earn_refresh_status",
    )):
        return None
    finished_at = state.get("last_refresh_finished_at")
    cache = POSITION_CACHE.get(bucket_key)
    if not finished_at or cache is None:
        return None
    return finished_at, cache


async def _refresh_component_position(
    component: Dict[str, Any], *, scene: str, completed_full_refreshes=None,
) -> bool:
    if _is_open_order_quote_component(component):
        return True
    if _is_prediction_market_component(component):
        return False
    refresh_market_type = _text(component.get("positionRefreshMarketType"))
    market_type = refresh_market_type or _text(component.get("marketType") or "FUTURES")
    if not is_bucket_activation_enabled(component.get("exchange"), component.get("account"), market_type):
        return False
    if refresh_market_type or _is_spot_direct_exposure_component(component) or (
        market_type == "SPOT" and _has_distinct_position_symbol(component)
    ):
        if completed_full_refreshes is not None:
            from exchanges.core.symbol_input import build_position_cache_bucket_key
            bucket_key = build_position_cache_bucket_key(
                component.get("exchange"), component.get("account"), market_type,
            )
            before = _completed_full_position_refresh_token(bucket_key)
            completed = completed_full_refreshes.get(bucket_key)
            if before is not None and completed is not None:
                if before[0] == completed[0] and before[1] is completed[1]:
                    return True
        try:
            await module_position.update_account_cache(
                _text(component.get("exchange")).lower(),
                _text(component.get("account")),
                market_type,
                scene=scene,
            )
        except Exception:
            return False
        if completed_full_refreshes is not None:
            after = _completed_full_position_refresh_token(bucket_key)
            if after is not None and (before is None or after[0] != before[0]):
                completed_full_refreshes[bucket_key] = after
        return True
    side = component.get("direction") if market_type != "SPOT" else ""
    try:
        result = await module_market.refresh_single_position_cache(
            API_KEYS,
            FEED,
            get_exchange_adapter,
            POSITION_CACHE,
            is_bucket_activation_enabled,
            component.get("exchange"),
            component.get("account"),
            component.get("symbol"),
            component.get("quoteCurrency") or _spot_quote(component.get("exchange")),
            market_type=market_type,
            hyperliquid_dex_type=component.get("hyperliquidDexType"),
            position_side=side,
            scene=scene,
        )
    except Exception:
        return False
    return _safe_dict(result).get("status") != "error"


async def refresh_item(item_id: str, *, scene: str = POSITION_STATS_MANUAL_SCENE) -> Dict[str, Any]:
    item = _find_runtime_item(item_id)
    if not item:
        raise ValueError(fi18n("ui.backend.text.position_stats_item_not_found"))
    price_state = {"price_snapshots": {}}
    price_success = 0
    price_failed = 0
    position_success = 0
    position_failed = 0
    seen_position_components = set()

    for component in _safe_list(item.get("components")):
        if _is_prediction_market_component(component):
            continue
        if not _is_spot_direct_exposure_component(component):
            if await _refresh_component_price(component, price_state, scene=scene):
                price_success += 1
            else:
                price_failed += 1
        component_key = _subscription_component_key(component)
        if component_key in seen_position_components:
            continue
        seen_position_components.add(component_key)
        if await _refresh_component_position(component, scene=scene):
            position_success += 1
        else:
            position_failed += 1

    _merge_price_snapshots(_safe_dict(price_state.get("price_snapshots")))
    dlog(
        "HOLDINGS",
        log_message(
            'main_modules_module_position_stats.refresh_item_01',
            f"{item_id}",
            f"{price_success}",
            f"{price_failed}",
            f"{position_success}",
            f"{position_failed}",
        ),
    )
    payload = build_runtime_summary()
    payload["refresh_result"] = {
        "price_success": price_success,
        "price_failed": price_failed,
        "position_success": position_success,
        "position_failed": position_failed,
    }
    return payload


def _equity_snapshot_date(now: Optional[datetime] = None) -> str:
    current = now or datetime.now(timezone.utc)
    return current.strftime("%Y-%m-%d")


def _is_equity_snapshot_capture_time(now: datetime) -> bool:
    seconds_since_midnight = now.hour * 3600 + now.minute * 60 + now.second
    return 0 <= seconds_since_midnight < EQUITY_SNAPSHOT_CAPTURE_WINDOW_SECONDS


async def _capture_daily_equity_snapshot_if_due() -> None:
    now = datetime.now(timezone.utc)
    if not _is_equity_snapshot_capture_time(now):
        return
    snapshot_date = _equity_snapshot_date(now)
    if await asyncio.to_thread(EQUITY_SNAPSHOTS.contains, snapshot_date):
        return
    state, runtime_entries, display_sections = _sync_runtime_state()
    payload = _runtime_payload(state, runtime_entries=runtime_entries, display_sections=display_sections)
    visual_scope = _normalize_visual_scope(payload.get("visual_scope"))
    total_equity = calculate_position_stats_total_equity(
        _safe_list(payload.get("sections")),
        stablecoin_value_scope=_text(payload.get("stablecoin_value_scope")) or STABLECOIN_VALUE_SCOPE_USDC,
        checked_only=visual_scope == POSITION_STATS_VISUAL_SCOPE_CHECKED,
    )
    enabled_accounts = [
        account for account in payload["account_options"] if account.get("enabled") is True
    ]
    account_ids = [_text(account.get("id")) for account in enabled_accounts if _text(account.get("id"))]
    account_names = [_text(account.get("name")) for account in enabled_accounts if _text(account.get("name"))]
    added = await asyncio.to_thread(
        EQUITY_SNAPSHOTS.add,
        {
            "date": snapshot_date,
            "timestamp": now.isoformat().replace("+00:00", "Z"),
            "total_equity": float(total_equity),
            "visual_scope": visual_scope,
            "account_ids": account_ids,
            "account_names": account_names,
        },
    )
    if added:
        dlog(
            "HOLDINGS",
            log_message(
                'main_modules_module_position_stats.capture_daily_equity_snapshot_if_due_01',
                f"{snapshot_date}",
                f"{len(account_ids)}",
                visual_scope,
                f"{total_equity:.2f}",
            ),
        )


async def _auto_refresh_due_items() -> None:
    state = _read_state()
    payload = _runtime_payload(state)
    now_ts = time.time()
    completed_full_refreshes = {}
    for item in _iter_runtime_items(payload):
        freshness = _normalize_freshness(item.get("freshness"))
        interval = FRESHNESS_POSITION_INTERVAL_SECONDS.get(freshness)
        if not interval:
            continue
        item_id = _text(item.get("id"))
        last_ts = float(_safe_dict(state.get("auto_refresh_at")).get(item_id) or 0)
        if now_ts - last_ts < interval:
            continue
        _mark_auto_refresh_at(item_id, now_ts)
        state.setdefault("auto_refresh_at", {})[item_id] = now_ts
        for component in _safe_list(item.get("components")):
            await _refresh_component_position(
                component, scene=POSITION_STATS_AUTO_SCENE,
                completed_full_refreshes=completed_full_refreshes,
            )


async def background_runtime_loop() -> None:
    await sync_price_subscriptions()
    while not get_system_shutdown_flag():
        try:
            await sync_price_subscriptions()
            await _sync_subscription_price_snapshots()
            await _capture_daily_equity_snapshot_if_due()
            await _auto_refresh_due_items()
        except Exception as exc:
            dlog("HOLDINGS", log_message('main_modules_module_position_stats.background_runtime_loop_01', f"{exc}"))
        await asyncio.sleep(1)
