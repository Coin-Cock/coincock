"""Order history records, sorting, and column-order persistence."""

from main_app.log_text import log_message
import json
import math
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

from fastapi import HTTPException

from exchanges.core import extract_execution_identity, load_account_details, normalize_execution_identity
from exchanges.core.fill_progress import add_priced_fill, complete_fill_average
from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules import module_bayes_statistics, module_fee_rate_settings, module_profit_loss_ledgers
from main_modules import trading_archive_store as archive
from main_modules.module_profit_loss_order_pnl_matcher import history_match_keys
from main_modules.module_history_process_deletion import record_filter_values, select_record_ids
from main_modules.module_history_direction_codes import (
    DIRECTION_GRID_LONG,
    DIRECTION_GRID_NEUTRAL,
    DIRECTION_GRID_SHORT,
    DIRECTION_UNKNOWN,
    normalize_direction_code,
    prediction_direction,
    resolve_perp_direction,
    spot_direction,
)
from predictionMarkets.providers.polymarket.config import load_polymarket_accounts


TERMINAL_STATUSES = {"COMPLETED", "CANCELLED", "FAILED", "PARTIAL"}
GRID_PLAN_STRATEGIES = {"plan_both_grid01", "plan_both_grid02"}
GRID_PLAN_TASK_TYPES = {
    "plan_both_grid01": "grid01",
    "plan_both_grid02": "grid02",
}
NON_ORDER_STRATEGIES = {"alert", "pm_alert", "controlprocess", "manual_entry", "manual_exit", "m_entry", "m_exit"}
ACCOUNT_NATURE_LIVE = "LIVE"
ACCOUNT_NATURE_DEMO = "DEMO"
DEFAULT_SETTINGS = {
    "record_demo_trades": False,
}

CATEGORY_CRYPTO_SPOT = "CryptoSpot"
CATEGORY_CRYPTO_PERP = "CryptoPerp"
CATEGORY_PRED_MKT = "PredMkt"
CATEGORY_NON_ORDER = "NON-ORDER"

DEFAULT_COLUMN_ORDER = [
    "identity",
    "terminal_status",
    "category",
    "instrument",
    "direction",
    "filled_qty",
    "avg_price",
    "filled_value",
    "execution_identity",
    "estimated_fee",
    "task_type",
    "process_source",
    "account",
    "record_time",
]

DEFAULT_SORT_STATE = {"key": "record_time", "direction": "desc"}
SORTABLE_COLUMNS = {
    "category",
    "terminal_status",
    "instrument",
    "filled_qty",
    "avg_price",
    "filled_value",
    "execution_identity",
    "estimated_fee",
    "task_type",
    "process_source",
    "account",
    "record_time",
}

TERMINAL_STATUS_SORT_ORDERS = {
    "asc": {"COMPLETED": 0, "PARTIAL": 1, "CANCELLED": 2, "FAILED": 3},
    "desc": {"FAILED": 0, "CANCELLED": 1, "PARTIAL": 2, "COMPLETED": 3},
}

PROCESS_SOURCE_SORT_ORDERS = {
    "asc": {"INDEPENDENT_TASK": 0, "CHILD_TASK": 1, "PLAN": 2},
    "desc": {"PLAN": 0, "INDEPENDENT_TASK": 1, "CHILD_TASK": 2},
}

_state_lock = archive.LOCK


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_payload_unlocked() -> Dict[str, Any]:
    with archive.transaction():
        return {
            **_read_settings_unlocked(),
            "records": archive.rows("history_processes"),
            "deleted_record_ids": archive.rows("history_deleted"),
        }


def _read_settings_unlocked() -> Dict[str, Any]:
    return _normalize_payload(archive.get("history_settings", "settings") or {})


def _write_payload_unlocked(payload: Dict[str, Any]) -> None:
    normalized = _normalize_payload(payload)
    normalized.pop("records")
    normalized.pop("deleted_record_ids")
    archive.put("history_settings", "settings", normalized)


def _normalize_column_order(value: Any) -> List[str]:
    if not isinstance(value, list):
        return list(DEFAULT_COLUMN_ORDER)
    seen = set()
    result = []
    valid = set(DEFAULT_COLUMN_ORDER)
    for item in value:
        key = str(item or "").strip()
        if key in valid and key not in seen:
            seen.add(key)
            result.append(key)
    for key in DEFAULT_COLUMN_ORDER:
        if key not in seen:
            default_index = DEFAULT_COLUMN_ORDER.index(key)
            insert_at = len(result)
            for previous_key in reversed(DEFAULT_COLUMN_ORDER[:default_index]):
                if previous_key in result:
                    insert_at = result.index(previous_key) + 1
                    break
            result.insert(insert_at, key)
    return result


def _normalize_sort_state(value: Any) -> Dict[str, str]:
    raw = value if isinstance(value, dict) else {}
    key = str(raw.get("key") or DEFAULT_SORT_STATE["key"]).strip()
    direction = str(raw.get("direction") or DEFAULT_SORT_STATE["direction"]).strip().lower()
    if key not in SORTABLE_COLUMNS:
        key = DEFAULT_SORT_STATE["key"]
    if direction not in {"asc", "desc"}:
        direction = DEFAULT_SORT_STATE["direction"]
    return {"key": key, "direction": direction}


def _normalize_settings(value: Any) -> Dict[str, Any]:
    raw = value if isinstance(value, dict) else {}
    return {
        "record_demo_trades": bool(raw.get("record_demo_trades", DEFAULT_SETTINGS["record_demo_trades"])),
    }


def _normalize_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    records = payload.get("records")
    return {
        "records": [item for item in records if isinstance(item, dict)] if isinstance(records, list) else [],
        "column_order": _normalize_column_order(payload.get("column_order")),
        "sort_state": _normalize_sort_state(payload.get("sort_state")),
        "settings": _normalize_settings(payload.get("settings")),
        "updated_at": str(payload.get("updated_at") or ""),
        "deleted_record_ids": list(payload.get("deleted_record_ids", [])),
    }


def bootstrap() -> Dict[str, Any]:
    with _state_lock:
        payload = _read_payload_unlocked()
        _write_payload_unlocked(payload)
    occupied_ids = {
        str(record.get(field) or "").strip()
        for record in payload["records"]
        for field in ("source_task_id", "source_parent_id")
    }
    occupied_ids.update(str(value).rpartition(":")[2] for value in payload["deleted_record_ids"])
    occupied_ids.discard("")
    return {"count": len(payload["records"]), "occupied_ids": occupied_ids}


def _task_id(task_id: Any, task: Dict[str, Any]) -> str:
    return str((task or {}).get("task_id") or task_id or "").strip()


def _strategy_name(task: Dict[str, Any]) -> str:
    return str((task or {}).get("strategy_name") or "").strip()


def _is_terminal(task: Dict[str, Any]) -> bool:
    return str((task or {}).get("status") or "").strip().upper() in TERMINAL_STATUSES


def _is_plan_root(task: Dict[str, Any]) -> bool:
    return _strategy_name(task).startswith("plan_")


def is_record_required(task_id: str, tasks_by_id: Dict[str, Dict[str, Any]]) -> bool:
    task = tasks_by_id.get(str(task_id or "").strip())
    if not isinstance(task, dict) or not _is_terminal(task):
        return False
    if (task.get("params") or {}).get("instant") is True:
        return False
    strategy_name = _strategy_name(task)
    if _is_plan_root(task):
        return strategy_name in GRID_PLAN_STRATEGIES
    return True


def _record_key(task_id: str, task: Dict[str, Any]) -> str:
    source_kind = "grid_plan" if _strategy_name(task) in GRID_PLAN_STRATEGIES else "task"
    return f"{source_kind}:{_task_id(task_id, task)}"


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        text = str(value).strip()
        if not text:
            return default
        number = float(text)
        return number if math.isfinite(number) else default
    except Exception:
        return default


def _optional_fee(value: Any) -> Any:
    if value is None:
        return ""
    text = str(value).strip()
    if text == "" or text == "--":
        return ""
    numeric = _to_float(text, math.nan)
    return numeric if math.isfinite(numeric) else ""


def _first_text(*values: Any) -> str:
    for value in values:
        text = str(value or "").strip()
        if text:
            return text
    return ""


def _params(task: Dict[str, Any]) -> Dict[str, Any]:
    params = task.get("params")
    return params if isinstance(params, dict) else {}


def _split_account_ref(exchange: Any, account: Any) -> Tuple[str, str]:
    exchange_text = str(exchange or "").strip().lower()
    account_text = str(account or "").strip()
    if "/" in account_text:
        left, right = account_text.split("/", 1)
        if left.strip() and right.strip():
            return left.strip().lower(), right.strip()
    return exchange_text, account_text


def _resolve_account_display_name(exchange: Any, account: Any) -> str:
    exchange_text, account_text = _split_account_ref(exchange, account)
    if not account_text:
        return ""
    if exchange_text == "polymarket":
        try:
            details = (load_polymarket_accounts() or {}).get(account_text) or {}
        except Exception:
            details = {}
        label = str(details.get("label") or "").strip() if isinstance(details, dict) else ""
        return label or account_text

    try:
        details = load_account_details(exchange_text, account_text)
    except Exception:
        details = {}
    desc = str(details.get("desc") or "").strip() if isinstance(details, dict) else ""
    return desc or account_text


def _truthy_account_flag(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value or "").strip().lower()
    return text in {"1", "true", "yes", "y", "on", "demo", "testnet"}


def _account_details_indicate_demo(details: Dict[str, Any]) -> bool:
    if not isinstance(details, dict):
        return False
    return any(
        _truthy_account_flag(details.get(key))
        for key in ("local_account_is_demo", "is_demo", "is_testnet", "demo", "testnet")
    )


def _resolve_account_nature(exchange: Any, account: Any) -> str:
    exchange_text, account_text = _split_account_ref(exchange, account)
    if not account_text:
        return ACCOUNT_NATURE_LIVE
    if exchange_text == "polymarket":
        try:
            details = (load_polymarket_accounts() or {}).get(account_text) or {}
        except Exception:
            details = {}
        return ACCOUNT_NATURE_DEMO if _account_details_indicate_demo(details) else ACCOUNT_NATURE_LIVE
    try:
        details = load_account_details(exchange_text, account_text)
    except Exception:
        details = {}
    return ACCOUNT_NATURE_DEMO if _account_details_indicate_demo(details) else ACCOUNT_NATURE_LIVE


def _resolve_task_account_nature(task: Dict[str, Any]) -> str:
    params = _params(task)
    exchange = _first_text(params.get("exchange"), task.get("exchange")).lower()
    account_id = _first_text(params.get("account"), params.get("account_id"), task.get("account"), task.get("account_id"))
    return _resolve_account_nature(exchange, account_id)


def _record_demo_trades_enabled(payload: Dict[str, Any]) -> bool:
    return bool(_normalize_settings(payload.get("settings")).get("record_demo_trades"))


def _is_record_required_with_settings(
    task_id: str,
    tasks_by_id: Dict[str, Dict[str, Any]],
    payload: Dict[str, Any],
) -> bool:
    task = tasks_by_id.get(str(task_id or "").strip())
    if not isinstance(task, dict) or not is_record_required(task_id, tasks_by_id):
        return False
    if _record_demo_trades_enabled(payload):
        return True
    return _resolve_task_account_nature(task) != ACCOUNT_NATURE_DEMO


def _source_text(*values: Any) -> str:
    for value in values:
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return ""


def _resolve_process_source(
    strategy_name: str,
    params: Dict[str, Any],
    task: Dict[str, Any],
) -> Dict[str, str]:
    normalized_strategy = str(strategy_name or "").strip().lower()
    parent_id = _source_text(task.get("parent_id"))
    if parent_id:
        return {
            "kind": "CHILD_TASK",
            "parent_id": parent_id,
            "slot": _source_text(params.get("_si"), params.get("slot_index"), task.get("_si"), task.get("slot_index")),
            "tray": _source_text(params.get("_ti"), params.get("task_index"), params.get("tray_index"), task.get("_ti"), task.get("task_index")),
            "tray_kind": _source_text(params.get("_tk"), params.get("tray_kind"), task.get("_tk"), task.get("tray_kind")),
        }
    if normalized_strategy in GRID_PLAN_STRATEGIES:
        return {"kind": "PLAN", "parent_id": "", "slot": "", "tray": "", "tray_kind": ""}
    return {"kind": "INDEPENDENT_TASK", "parent_id": "", "slot": "", "tray": "", "tray_kind": ""}


def _market_type(params: Dict[str, Any], task: Dict[str, Any]) -> str:
    return _first_text(
        params.get("marketType"),
        params.get("market_type"),
        task.get("market_type"),
    ).upper()


def _fee_market_key(category: str) -> str:
    if category == CATEGORY_CRYPTO_SPOT:
        return "spot"
    if category == CATEGORY_PRED_MKT:
        return "prediction"
    return "futures"


def _normalize_fee_exchange_id(value: Any) -> str:
    text = str(value or "").strip().lower()
    if text in {"gate", "gateio"}:
        return "gateio"
    if text in {"hl", "hyperliquid"}:
        return "hyperliquid"
    if text in {"poly", "polymarket"}:
        return "polymarket"
    if text.startswith("binance"):
        return "binance"
    return text


def _quote_from_symbol_text(value: Any) -> str:
    text = str(value or "").strip().upper()
    if not text:
        return ""
    for separator in ("/", "-"):
        if separator in text:
            tail = text.rsplit(separator, 1)[-1].strip()
            if tail:
                return tail
    for suffix in ("USDT", "USDC", "USD"):
        if text.endswith(suffix) and len(text) > len(suffix):
            return suffix
    return ""


def _resolve_fee_quote_label(
    category: str,
    params: Optional[Dict[str, Any]] = None,
    task: Optional[Dict[str, Any]] = None,
    record: Optional[Dict[str, Any]] = None,
) -> str:
    if category == CATEGORY_PRED_MKT:
        return "USDC"
    source_params = params if isinstance(params, dict) else {}
    source_task = task if isinstance(task, dict) else {}
    source_record = record if isinstance(record, dict) else {}
    direct = _first_text(
        source_params.get("quote_currency"),
        source_params.get("quoteCurrency"),
        source_params.get("settle"),
        source_params.get("settleCoin"),
        source_params.get("settle_coin"),
        source_params.get("marginCoin"),
        source_params.get("margin_coin"),
        source_params.get("quoteAsset"),
        source_task.get("quote_currency"),
        source_task.get("quoteCurrency"),
        source_record.get("quote_currency"),
    ).upper()
    if direct:
        return direct
    return _quote_from_symbol_text(
        _first_text(
            source_record.get("instrument"),
            source_params.get("symbol"),
            source_task.get("symbol"),
        )
    )


def _execution_method_identity(method: Any) -> str:
    text = str(method or "").strip().upper()
    if not text:
        return ""
    if "MARKET" in text:
        return "taker"
    if "CHASE" in text:
        return "maker"
    return ""


def _task_execution_method(params: Dict[str, Any], task: Dict[str, Any]) -> str:
    return _first_text(
        params.get("executionMode"),
        params.get("execution_mode"),
        params.get("executionMethod"),
        params.get("execution_method"),
        task.get("executionMode"),
        task.get("execution_mode"),
    )


def _strangle_execution_identity(params: Dict[str, Any], task: Dict[str, Any]) -> str:
    text = _first_text(
        params.get("strangleExecutionType"),
        params.get("strangle_execution_type"),
        task.get("strangleExecutionType"),
        task.get("strangle_execution_type"),
    ).upper()
    if text in {"EXCHANGE", "LOCAL_MARKET"}:
        return "taker"
    if text == "LOCAL":
        return "maker"
    return ""


def _resolve_category(strategy_name: str, params: Dict[str, Any], task: Dict[str, Any]) -> str:
    normalized_strategy = str(strategy_name or "").strip().lower()
    if normalized_strategy in NON_ORDER_STRATEGIES:
        return CATEGORY_NON_ORDER
    if normalized_strategy == "plan_both_grid01":
        return CATEGORY_CRYPTO_PERP
    if normalized_strategy == "plan_both_grid02":
        return CATEGORY_PRED_MKT
    exchange = _first_text(params.get("exchange"), task.get("exchange")).lower()
    market_type = _market_type(params, task)
    if normalized_strategy.startswith("pm_") or market_type == "PM" or exchange == "polymarket":
        return CATEGORY_PRED_MKT
    if market_type == "SPOT":
        return CATEGORY_CRYPTO_SPOT
    return CATEGORY_CRYPTO_PERP


def _resolve_instrument(category: str, params: Dict[str, Any]) -> str:
    if category == CATEGORY_NON_ORDER:
        return "--"
    if category == CATEGORY_PRED_MKT:
        return _first_text(
            params.get("selectedTokenId"),
            params.get("selected_token_id"),
            params.get("tokenId"),
            params.get("token_id"),
            params.get("rawAssetId"),
            params.get("raw_asset_id"),
            params.get("eventIdentifier"),
            params.get("event_identifier"),
            params.get("marketLabelDisplay"),
            params.get("market_label_display"),
            params.get("symbol"),
        ) or "--"
    symbol = _first_text(params.get("symbol")).upper()
    quote = _first_text(params.get("quote_currency"), params.get("quoteCurrency")).upper()
    if not symbol:
        return "--"
    if "/" in symbol or "-" in symbol or not quote:
        return symbol
    return f"{symbol}/{quote}" if category == CATEGORY_CRYPTO_SPOT else f"{symbol}-{quote}"


def _resolve_perp_direction(params: Dict[str, Any], stats: Optional[Dict[str, Any]] = None) -> str:
    stats = stats if isinstance(stats, dict) else {}
    explicit_direction = _first_text(
        stats.get("actual_filled_direction"),
        stats.get("filled_direction"),
        params.get("actual_filled_direction"),
        params.get("filled_direction"),
    )
    action = _first_text(
        params.get("futuresAction"),
        params.get("futures_action"),
        params.get("positionAction"),
        params.get("position_action"),
        params.get("action"),
    )
    side = _first_text(
        params.get("orderSide"),
        params.get("order_side"),
        params.get("side"),
        params.get("futuresSide"),
        params.get("futures_side"),
    )
    position_side = _first_text(
        params.get("positionSide"),
        params.get("position_side"),
        params.get("posSide"),
        params.get("pos_side"),
    )
    return resolve_perp_direction(
        action=action,
        side=side,
        explicit_direction=explicit_direction,
        close_side=_first_text(params.get("closeSide"), params.get("close_side")),
        position_side=position_side,
    )


def _resolve_direction(category: str, params: Dict[str, Any], stats: Optional[Dict[str, Any]] = None) -> str:
    if category == CATEGORY_NON_ORDER:
        return DIRECTION_UNKNOWN
    side = _first_text(params.get("side")).upper()
    if category == CATEGORY_CRYPTO_SPOT:
        return spot_direction(side)
    if category == CATEGORY_PRED_MKT:
        return prediction_direction(side, _first_text(params.get("outcomeSide"), params.get("outcome_side")))
    return _resolve_perp_direction(params, stats)


def _grid_type(params: Dict[str, Any], stats: Optional[Dict[str, Any]] = None) -> str:
    source_stats = stats if isinstance(stats, dict) else {}
    return _first_text(
        params.get("gridType"),
        params.get("grid_type"),
        source_stats.get("grid_type"),
    ).upper()


def _grid_direction(params: Dict[str, Any], stats: Optional[Dict[str, Any]] = None) -> str:
    grid_type = _grid_type(params, stats)
    if grid_type == "LONG":
        return DIRECTION_GRID_LONG
    if grid_type == "SHORT":
        return DIRECTION_GRID_SHORT
    if grid_type == "NEUTRAL":
        return DIRECTION_GRID_NEUTRAL
    return DIRECTION_UNKNOWN


def _grid_plan_fee_total(stats: Dict[str, Any]) -> float:
    return _to_float(
        _first_text(
            stats.get("realized_fee"),
            stats.get("fee_total"),
            stats.get("estimated_fee"),
        ),
        0.0,
    )


def _grid_plan_fills(params: Dict[str, Any], task: Dict[str, Any], fallback_direction: str) -> List[Dict[str, Any]]:
    stats = task.get("realtime_stats") if isinstance(task.get("realtime_stats"), dict) else {}
    return [
        {
            "sequence": 1,
            "direction": _grid_direction(params, stats) or fallback_direction or DIRECTION_UNKNOWN,
            "qty": "",
            "avg_price": "",
            "execution_identity": "",
            "estimated_fee": _grid_plan_fee_total(stats),
        }
    ]


def _op_direction(category: str, operation: str, side: str, outcome: str = "") -> str:
    if category == CATEGORY_CRYPTO_SPOT:
        return spot_direction(side)
    if category == CATEGORY_PRED_MKT:
        return prediction_direction(side, outcome)
    return resolve_perp_direction(action=operation, side=side)


def _strangle_step_direction(step_key: str, category: str) -> str:
    key = str(step_key or "").upper()
    if key == "LONG":
        return _op_direction(category, "OPEN", "BUY")
    if key == "SHORT":
        return _op_direction(category, "OPEN", "SELL")
    if key == "EMERGENCY_CLOSE_LONG":
        return _op_direction(category, "CLOSE", "SELL")
    if key == "EMERGENCY_CLOSE_SHORT":
        return _op_direction(category, "CLOSE", "BUY")
    return DIRECTION_UNKNOWN


def _flip_step_direction(step_key: str, stats: Dict[str, Any], category: str) -> str:
    init_side = str(stats.get("cfg_init_side") or "BUY").strip().upper()
    init_action = str(stats.get("cfg_init_action") or "OPEN").strip().upper()
    reverse_side = "SELL" if init_side == "BUY" else "BUY"
    close_init_side = "SELL" if init_side == "BUY" else "BUY"
    close_reverse_side = "SELL" if reverse_side == "BUY" else "BUY"
    key = str(step_key or "").upper()
    if key == "P1_OPEN":
        return _op_direction(category, init_action, init_side)
    if key in {"P1_TP", "P1_BE", "P1_SL"}:
        return _op_direction(category, "CLOSE", close_init_side)
    if key == "P2_OPEN":
        return _op_direction(category, "OPEN", reverse_side)
    if key in {"P2_TP", "P2_BE", "P2_SL"}:
        return _op_direction(category, "CLOSE", close_reverse_side)
    return "--"


def _wick_step_direction(step_key: str, step: Dict[str, Any], params: Dict[str, Any], category: str) -> str:
    scenario = str(params.get("scenario") or "DIP").strip().upper()
    key = str(step_key or "").upper()
    phase_idx = int(_to_float(step.get("phase_idx"), 1))
    if category == CATEGORY_CRYPTO_SPOT:
        side = "BUY" if (scenario == "DIP" and phase_idx == 1) or (scenario == "PUMP" and phase_idx == 2) else "SELL"
        return _op_direction(category, "", side)
    if key.startswith("S1"):
        if scenario == "DIP":
            return _op_direction(category, "CLOSE", "BUY") if phase_idx == 1 else _op_direction(category, "OPEN", "SELL")
        return _op_direction(category, "CLOSE", "SELL") if phase_idx == 1 else _op_direction(category, "OPEN", "BUY")
    if scenario == "DIP":
        return _op_direction(category, "OPEN", "BUY") if phase_idx == 1 else _op_direction(category, "CLOSE", "SELL")
    return _op_direction(category, "OPEN", "SELL") if phase_idx == 1 else _op_direction(category, "CLOSE", "BUY")


def _history_fill(item: Dict[str, Any], fallback_direction: str, sequence: int) -> Dict[str, Any]:
    qty = _to_float(_first_text(item.get("qty"), item.get("filled_qty"), item.get("filled_coin"), item.get("actual_qty")))
    avg_price = _to_float(_first_text(item.get("avg_price"), item.get("price"), item.get("filled_price")))
    direction = normalize_direction_code(item.get("direction")) or normalize_direction_code(fallback_direction) or DIRECTION_UNKNOWN
    return {
        "sequence": sequence,
        "direction": direction,
        "qty": qty,
        "avg_price": avg_price,
        "execution_identity": extract_execution_identity(item),
        "instrument": str(item.get("instrument") or ""),
        "quote_currency": str(item.get("quote_currency") or ""),
        "estimated_fee": _optional_fee(
            item.get("estimated_fee")
            if item.get("estimated_fee") is not None
            else item.get("fee")
            if item.get("fee") is not None
            else item.get("fee_value")
        ),
    }


def _extract_fills(strategy_name: str, category: str, params: Dict[str, Any], task: Dict[str, Any], fallback_direction: str) -> List[Dict[str, Any]]:
    if category == CATEGORY_NON_ORDER:
        return []
    if str(strategy_name or "").strip().lower() in GRID_PLAN_STRATEGIES:
        return _grid_plan_fills(params, task, fallback_direction)
    stats = task.get("realtime_stats") if isinstance(task.get("realtime_stats"), dict) else {}
    history_fills = stats.get("history_process_fills")
    if isinstance(history_fills, list):
        return [
            _history_fill(item, fallback_direction, index + 1)
            for index, item in enumerate(history_fills)
            if isinstance(item, dict) and _to_float(_first_text(item.get("qty"), item.get("filled_qty"), item.get("filled_coin"), item.get("actual_qty"))) > 0
        ]

    child_records = stats.get("child_step_records")
    if isinstance(child_records, dict) and child_records:
        fills = []
        steps = list(child_records.items())
        if strategy_name == "strangle" and stats.get("oco_recovery"):
            first_side = stats.get("first_filled_side")
            steps.sort(key=lambda item: item[0] != first_side)
        for index, (step_key, step) in enumerate(steps, start=1):
            if not isinstance(step, dict) or step.get("executed") is False:
                continue
            qty = _to_float(step.get("actual_qty"))
            if qty <= 0:
                continue
            if strategy_name == "flip":
                direction = _flip_step_direction(step_key, stats, category)
            elif strategy_name == "wick":
                direction = _wick_step_direction(step_key, step, params, category)
            elif strategy_name == "strangle":
                direction = _strangle_step_direction(step_key, category)
            else:
                direction = fallback_direction
            direction = normalize_direction_code(direction) or DIRECTION_UNKNOWN
            fills.append(
                {
                    "sequence": index,
                    "direction": direction,
                    "qty": qty,
                    "avg_price": _to_float(_first_text(step.get("avg_price"), step.get("order_price"))),
                    "execution_identity": extract_execution_identity(step),
                    "estimated_fee": _optional_fee(
                        step.get("estimated_fee")
                        if step.get("estimated_fee") is not None
                        else step.get("fee")
                        if step.get("fee") is not None
                        else step.get("fee_value")
                    ),
                }
            )
            if strategy_name == "strangle" and step.get("fill_role"):
                fills[-1]["fill_role"] = step["fill_role"]
        return fills

    qty = _to_float(_first_text(stats.get("filled_qty"), task.get("filled_qty")))
    avg_price = _to_float(_first_text(stats.get("avg_price"), stats.get("filled_price"), task.get("avg_price")))
    if qty <= 0:
        return []
    return [
        {
            "sequence": 1,
            "direction": normalize_direction_code(fallback_direction) or DIRECTION_UNKNOWN,
            "qty": qty,
            "avg_price": avg_price,
            "execution_identity": extract_execution_identity(stats, task),
            "estimated_fee": _optional_fee(
                stats.get("estimated_fee")
                if stats.get("estimated_fee") is not None
                else stats.get("fee")
                if stats.get("fee") is not None
                else task.get("fee")
            ),
        }
    ]


def _fee_value_missing(value: Any) -> bool:
    return value is None or str(value).strip() in {"", "--"}


def _row_supports_fee_market(row: Dict[str, Any], market_key: str) -> bool:
    return isinstance(row.get(market_key), dict)


def _resolve_fee_rate_percent(
    exchange: Any,
    quote_label: Any,
    market_key: str,
    side_key: str,
) -> Optional[float]:
    exchange_id = _normalize_fee_exchange_id(exchange)
    side = str(side_key or "").strip().lower()
    if not exchange_id or side not in {"maker", "taker"}:
        return None
    try:
        rows = module_fee_rate_settings.build_response().get("rows")
    except Exception:
        rows = []
    if not isinstance(rows, list):
        return None

    quote = str(quote_label or "").strip().upper()
    target_row = None
    for row in rows:
        if not isinstance(row, dict) or not _row_supports_fee_market(row, market_key):
            continue
        if str(row.get("exchange_id") or "").strip().lower() != exchange_id:
            continue
        settle = str(row.get("settle_label") or "").strip().upper()
        if market_key == "prediction":
            if settle == "USDC":
                target_row = row
                break
            if target_row is None:
                target_row = row
            continue
        if exchange_id == "hyperliquid":
            if settle == "ALL":
                target_row = row
                break
            continue
        if quote and settle == quote:
            target_row = row
            break

    if target_row is None:
        return None
    numeric = _to_float((target_row.get(market_key) or {}).get(side), -1.0)
    return numeric if numeric >= 0 else None


def _apply_estimated_fee_from_settings(
    record: Dict[str, Any],
    params: Optional[Dict[str, Any]] = None,
    task: Optional[Dict[str, Any]] = None,
) -> None:
    fills = record.get("fills")
    if not isinstance(fills, list) or not fills:
        return
    category = str(record.get("category") or "").strip()
    if category == CATEGORY_NON_ORDER:
        return
    market_key = _fee_market_key(category)
    quote_label = _resolve_fee_quote_label(category, params=params, task=task, record=record)
    exchange_id = record.get("exchange")
    for fill in fills:
        if not isinstance(fill, dict) or not _fee_value_missing(fill.get("estimated_fee")):
            continue
        identity = normalize_execution_identity(fill.get("execution_identity"))
        if identity not in {"maker", "taker"}:
            continue
        qty = _to_float(fill.get("qty"), 0.0)
        avg_price = _to_float(fill.get("avg_price"), 0.0)
        if qty <= 0 or avg_price <= 0:
            continue
        fill_quote = str(fill.get("quote_currency") or quote_label)
        fee_rate_pct = _resolve_fee_rate_percent(exchange_id, fill_quote, market_key, identity)
        if fee_rate_pct is None:
            continue
        fill["estimated_fee"] = qty * avg_price * fee_rate_pct / 100.0


def _apply_identity_and_fee_rules(
    strategy_name: str,
    params: Dict[str, Any],
    task: Dict[str, Any],
    fills: List[Dict[str, Any]],
) -> None:
    normalized_strategy = str(strategy_name or "").strip().lower()
    if normalized_strategy in GRID_PLAN_STRATEGIES:
        return
    if normalized_strategy in {"twap", "twbp", "signal"}:
        identity = _execution_method_identity(_task_execution_method(params, task))
    elif normalized_strategy in {"trail", "btd"}:
        identity = _execution_method_identity(_task_execution_method(params, task))
    elif normalized_strategy == "strangle":
        identity = _strangle_execution_identity(params, task)
    else:
        identity = ""
    if not identity:
        return
    for fill in fills:
        fill["execution_identity"] = identity


def _grid_summary(strategy_name: str, params: Dict[str, Any], stats: Dict[str, Any], fills: List[Dict[str, Any]]) -> Dict[str, Any]:
    if strategy_name not in GRID_PLAN_STRATEGIES:
        return {}
    grid_type = _grid_type(params, stats)
    if grid_type not in {"LONG", "SHORT", "NEUTRAL"}:
        return {}
    gross_pnl = _to_float(stats.get("pnl_amount"))
    fee_total = _grid_plan_fee_total(stats)
    realized_pnl = gross_pnl - fee_total
    return {
        "grid_type": grid_type,
        "gross_pnl": gross_pnl,
        "fee_total": fee_total,
        "realized_pnl": realized_pnl,
        "paired_profit": _to_float(stats.get("paired_profit")),
        "unpaired_pnl": _to_float(stats.get("unpaired_pnl")),
        "return_rate": _to_float(stats.get("return_rate")),
    }


def _build_record(task_id: str, task: Dict[str, Any]) -> Dict[str, Any]:
    params = _params(task)
    strategy_name = _strategy_name(task)
    category = _resolve_category(strategy_name, params, task)
    stats = task.get("realtime_stats") if isinstance(task.get("realtime_stats"), dict) else {}
    normalized_strategy = str(strategy_name or "").strip().lower()
    direction = (
        _grid_direction(params, stats)
        if normalized_strategy in GRID_PLAN_STRATEGIES
        else _resolve_direction(category, params, stats)
    )
    fills = _extract_fills(strategy_name, category, params, task, direction)
    _apply_identity_and_fee_rules(strategy_name, params, task, fills)
    exchange = _first_text(params.get("exchange"), task.get("exchange")).lower()
    instrument = _resolve_instrument(category, params)
    fill_instruments = list(dict.fromkeys(str(fill["instrument"]) for fill in fills if fill.get("instrument")))
    if fill_instruments:
        instrument = " / ".join(fill_instruments)
    fee_record_context = {"exchange": exchange, "category": category, "instrument": instrument, "fills": fills}
    _apply_estimated_fee_from_settings(fee_record_context, params=params, task=task)
    filled_qty_total = sum(_to_float(item.get("qty")) for item in fills)
    priced = {"priced_fill_qty": 0.0, "priced_fill_value": 0.0}
    for item in fills:
        add_priced_fill(priced, _to_float(item.get("qty")), _to_float(item.get("avg_price")))
    filled_value_total = priced["priced_fill_value"]
    estimated_fee_total = sum(_to_float(item.get("estimated_fee")) for item in fills)
    avg_price_for_sort = complete_fill_average(filled_qty_total, priced["priced_fill_qty"], filled_value_total)
    source_id = _task_id(task_id, task)
    account_id = _first_text(params.get("account"), params.get("account_id"), task.get("account"), task.get("account_id"))
    account_nature = _resolve_account_nature(exchange, account_id)
    record_time = _first_text(task.get("end_time"), task.get("updated_at"), task.get("creation_time")) or _now_iso()
    process_start_time = _first_text(task.get("start_time"), task.get("creation_time"), task.get("created_at")) or record_time
    grid_summary = _grid_summary(strategy_name, params, stats, fills)
    return {
        "id": _record_key(source_id, task),
        "source_task_id": source_id,
        "source_parent_id": _first_text(task.get("parent_id")),
        "source_kind": "GRID_PLAN" if strategy_name in GRID_PLAN_STRATEGIES else "TASK",
        "exchange": exchange,
        "account": _resolve_account_display_name(exchange, account_id),
        "account_id": account_id,
        "account_nature": account_nature,
        "category": category,
        "instrument": instrument,
        "direction": direction,
        "task_type": GRID_PLAN_TASK_TYPES.get(normalized_strategy, strategy_name),
        "process_source": _resolve_process_source(strategy_name, params, task),
        "status": str(task.get("status") or "").strip().upper(),
        "process_start_time": process_start_time,
        "record_time": record_time,
        "created_at": _now_iso(),
        "fills": fills,
        "grid_summary": grid_summary,
        "sort_values": {
            "filled_qty": filled_qty_total,
            "avg_price": avg_price_for_sort,
            "filled_value": filled_value_total,
            "estimated_fee": estimated_fee_total,
        },
    }


def _record_due_terminal_records_unlocked(tasks_by_id: Dict[str, Dict[str, Any]], task_ids: Optional[Iterable[str]] = None) -> Tuple[int, List[str]]:
    candidate_ids = [str(item or "").strip() for item in task_ids] if task_ids is not None else list(tasks_by_id.keys())
    added_records: List[Dict[str, Any]] = []
    pnl_keys = set()
    bayes_keys = set()
    with archive.transaction():
        payload = _read_settings_unlocked()
        for task_id in candidate_ids:
            task = tasks_by_id.get(task_id)
            if not isinstance(task, dict) or not _is_record_required_with_settings(task_id, tasks_by_id, payload):
                continue
            if _is_recorded_unlocked(task_id, task):
                continue
            record = _build_record(task_id, task)
            record_pnl_keys = history_match_keys(record)
            record_bayes_keys = module_bayes_statistics.history_match_keys(record)
            archive.put_history(record, record_pnl_keys | record_bayes_keys, _parse_record_time(record["record_time"]).timestamp())
            pnl_keys.update(record_pnl_keys)
            bayes_keys.update(record_bayes_keys)
            added_records.append(record)
        if added_records:
            payload["updated_at"] = _now_iso()
            _write_payload_unlocked(payload)
            module_profit_loss_ledgers.record_history_fee_records(added_records)
            module_profit_loss_ledgers.record_history_order_pnl_records(archive.matching_history(pnl_keys), added_records)
            if bayes_keys:
                module_bayes_statistics.record_history_samples(bayes_keys)
    added_ids = [record["id"] for record in added_records]
    if added_ids:
        dlog("HISTORY", log_message(
            'main_modules_module_history_processes.record_due_terminal_records_unlocked_04',
            f"{len(added_ids)}",
            f"{','.join(added_ids[:8])}",
        ))
    return len(added_ids), added_ids


def record_due_terminal_records(tasks_by_id: Dict[str, Dict[str, Any]], task_ids: Optional[Iterable[str]] = None) -> Dict[str, Any]:
    with _state_lock:
        count, added_ids = _record_due_terminal_records_unlocked(tasks_by_id, task_ids)
    return {"recorded_count": count, "recorded_ids": added_ids}


def record_terminal_process(task_id: str, tasks_by_id: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    return record_due_terminal_records(tasks_by_id, [task_id])


def record_all_due_terminal_records(tasks_by_id: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    return record_due_terminal_records(tasks_by_id)


def _is_recorded_unlocked(task_id: str, task: Dict[str, Any]) -> bool:
    record_id = _record_key(task_id, task)
    return archive.get("history_deleted", record_id) is not None or archive.get("history_processes", record_id) is not None


def ensure_records_ready_before_delete(record_ids: Iterable[str], tasks_by_id: Dict[str, Dict[str, Any]]) -> None:
    normalized_ids = [str(item or "").strip() for item in record_ids if str(item or "").strip()]
    if not normalized_ids:
        return
    with _state_lock:
        _record_due_terminal_records_unlocked(tasks_by_id, normalized_ids)
        payload = _read_settings_unlocked()
        missing = []
        for task_id in normalized_ids:
            task = tasks_by_id.get(task_id)
            if not isinstance(task, dict) or not _is_record_required_with_settings(task_id, tasks_by_id, payload):
                continue
            if not _is_recorded_unlocked(task_id, task):
                missing.append(task_id)
    if missing:
        raise HTTPException(
            status_code=409,
            detail=fi18n("ui.backend.text.history_process_record_pending_delete_later"),
        )


def split_deletion_groups_by_recording(
    groups: List[Dict[str, Any]],
    tasks_by_id: Dict[str, Dict[str, Any]],
    *,
    record_missing: bool = False,
) -> Dict[str, Any]:
    normalized_groups = [group for group in groups or [] if isinstance(group, dict)]
    record_ids = [
        str(item or "").strip()
        for group in normalized_groups
        for item in group.get("removed_ids", [])
        if str(item or "").strip()
    ]
    if not record_ids:
        return {
            "ready_groups": normalized_groups,
            "pending_groups": [],
            "pending_ids": [],
        }

    with _state_lock:
        if record_missing:
            try:
                _record_due_terminal_records_unlocked(tasks_by_id, record_ids)
            except Exception as exc:
                dlog("HISTORY", log_message('main_modules_module_history_processes.split_deletion_groups_by_recording_01', f"{exc}"))

        payload = _read_settings_unlocked()
        ready_groups: List[Dict[str, Any]] = []
        pending_groups: List[Dict[str, Any]] = []
        pending_ids: List[str] = []
        seen_pending_ids = set()

        for group in normalized_groups:
            removed_ids = [
                str(item or "").strip()
                for item in group.get("removed_ids", [])
                if str(item or "").strip()
            ]
            blocked_ids = []
            for task_id in removed_ids:
                task = tasks_by_id.get(task_id)
                if not isinstance(task, dict) or not _is_record_required_with_settings(task_id, tasks_by_id, payload):
                    continue
                if not _is_recorded_unlocked(task_id, task):
                    blocked_ids.append(task_id)
            if blocked_ids:
                pending_groups.append(group)
                for task_id in blocked_ids:
                    if task_id in seen_pending_ids:
                        continue
                    seen_pending_ids.add(task_id)
                    pending_ids.append(task_id)
                continue
            ready_groups.append(group)

    return {
        "ready_groups": ready_groups,
        "pending_groups": pending_groups,
        "pending_ids": pending_ids,
    }


def ensure_deletion_groups_recorded(
    groups: List[Dict[str, Any]],
    tasks_by_id: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    normalized_groups = [group for group in groups or [] if isinstance(group, dict)]
    record_ids = [
        str(item or "").strip()
        for group in normalized_groups
        for item in group.get("removed_ids", [])
        if str(item or "").strip()
    ]
    if not record_ids:
        return normalized_groups

    with _state_lock:
        try:
            _record_due_terminal_records_unlocked(tasks_by_id, record_ids)
        except Exception as exc:
            dlog("HISTORY", log_message('main_modules_module_history_processes.ensure_deletion_groups_recorded_02', f"{exc}"))
            return []

        payload = _read_settings_unlocked()
        kept_groups: List[Dict[str, Any]] = []
        for group in normalized_groups:
            removed_ids = [str(item or "").strip() for item in group.get("removed_ids", []) if str(item or "").strip()]
            blocked_ids = []
            for task_id in removed_ids:
                task = tasks_by_id.get(task_id)
                if not isinstance(task, dict) or not _is_record_required_with_settings(task_id, tasks_by_id, payload):
                    continue
                if not _is_recorded_unlocked(task_id, task):
                    blocked_ids.append(task_id)
            if blocked_ids:
                dlog("HISTORY", log_message(
                    'main_modules_module_history_processes.ensure_deletion_groups_recorded_01',
                    f"{','.join(blocked_ids[:8])}",
                ))
                continue
            kept_groups.append(group)
        return kept_groups


def _parse_record_time(value: Any) -> datetime:
    text = str(value or "").strip()
    if not text:
        return datetime.fromtimestamp(0, tz=timezone.utc)
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except Exception:
        return datetime.fromtimestamp(0, tz=timezone.utc)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _first_char_rank(value: Any) -> int:
    text = str(value or "").strip().lower()
    if not text:
        return 10_000
    first = text[0]
    if first.isdigit():
        return ord(first) - ord("0")
    if "a" <= first <= "z":
        return 10 + ord(first) - ord("a")
    return 1_000 + ord(first)


def _sort_number(record: Dict[str, Any], key: str) -> float:
    sort_values = record.get("sort_values")
    if isinstance(sort_values, dict):
        return _to_float(sort_values.get(key))
    if key == "filled_value":
        return sum(_to_float(item.get("qty")) * _to_float(item.get("avg_price")) for item in record.get("fills", []) if isinstance(item, dict))
    return 0.0


def _record_time_desc_key(record: Dict[str, Any]) -> float:
    return -_parse_record_time(record.get("record_time")).timestamp()


def _terminal_status_rank(record: Dict[str, Any], direction: str) -> int:
    status = str(record.get("status") or "").strip().upper()
    rank_map = TERMINAL_STATUS_SORT_ORDERS.get(direction, TERMINAL_STATUS_SORT_ORDERS["asc"])
    return rank_map.get(status, 10_000)


def _process_source_rank(record: Dict[str, Any], direction: str) -> int:
    source = record.get("process_source")
    kind = str(source.get("kind") if isinstance(source, dict) else "").strip().upper()
    rank_map = PROCESS_SOURCE_SORT_ORDERS.get(direction, PROCESS_SOURCE_SORT_ORDERS["asc"])
    return rank_map.get(kind, 10_000)


def _normalize_account_nature(value: Any) -> str:
    text = str(value or "").strip().upper()
    if text in {ACCOUNT_NATURE_LIVE, ACCOUNT_NATURE_DEMO}:
        return text
    return ""


def _resolve_history_record_account_nature(record: Dict[str, Any]) -> str:
    explicit = _normalize_account_nature(record.get("account_nature"))
    if explicit:
        return explicit
    account_id = _first_text(record.get("account_id"), record.get("source_account_id"), record.get("account"))
    return _resolve_account_nature(record.get("exchange"), account_id)


def _response_record(record: Dict[str, Any]) -> Dict[str, Any]:
    item = dict(record)
    fills = item.get("fills")
    if isinstance(fills, list):
        item["fills"] = [dict(fill) if isinstance(fill, dict) else fill for fill in fills]
        _apply_estimated_fee_from_settings(item)
        sort_values = dict(item.get("sort_values") if isinstance(item.get("sort_values"), dict) else {})
        sort_values["estimated_fee"] = sum(
            _to_float(fill.get("estimated_fee"))
            for fill in item.get("fills", [])
            if isinstance(fill, dict)
        )
        item["sort_values"] = sort_values
    account_id = _first_text(item.get("account_id"), item.get("source_account_id"), item.get("account"))
    display_name = _resolve_account_display_name(item.get("exchange"), account_id)
    if display_name:
        item["account"] = display_name
    if account_id:
        item["account_id"] = account_id
    return item


def _sorted_records(records: List[Dict[str, Any]], sort_state: Dict[str, str]) -> List[Dict[str, Any]]:
    key = str(sort_state.get("key") or DEFAULT_SORT_STATE["key"]).strip()
    direction = str(sort_state.get("direction") or DEFAULT_SORT_STATE["direction"]).lower()
    reverse = direction == "desc"

    if key == "category":
        counts: Dict[str, int] = {}
        for record in records:
            category = str(record.get("category") or "")
            counts[category] = counts.get(category, 0) + 1
        return sorted(
            records,
            key=lambda record: (
                counts.get(str(record.get("category") or ""), 0) * (-1 if reverse else 1),
                _record_time_desc_key(record),
                str(record.get("id") or ""),
            ),
        )

    if key == "terminal_status":
        return sorted(
            records,
            key=lambda record: (
                _terminal_status_rank(record, direction),
                _record_time_desc_key(record),
                str(record.get("id") or ""),
            ),
        )

    if key in {"instrument", "task_type"}:
        return sorted(
            records,
            key=lambda record: (
                _first_char_rank(record.get(key)) * (-1 if reverse else 1),
                _record_time_desc_key(record),
                str(record.get("id") or ""),
            ),
        )

    if key in {"filled_qty", "avg_price", "filled_value", "estimated_fee"}:
        return sorted(
            records,
            key=lambda record: (
                _sort_number(record, key),
                -_parse_record_time(record.get("record_time")).timestamp(),
                str(record.get("id") or ""),
            ),
            reverse=reverse,
        )

    if key == "execution_identity":
        rank_map = (
            {"taker": 0, "maker": 1, "mixed": 2, "": 3}
            if reverse
            else {"maker": 0, "taker": 1, "mixed": 2, "": 3}
        )

        def identity_rank(record: Dict[str, Any]) -> int:
            fills = record.get("fills")
            if isinstance(fills, list):
                for fill in fills:
                    if not isinstance(fill, dict):
                        continue
                    identity = normalize_execution_identity(fill.get("execution_identity"))
                    if identity:
                        return rank_map.get(identity, 3)
            return 3

        return sorted(
            records,
            key=lambda record: (
                identity_rank(record),
                _record_time_desc_key(record),
                str(record.get("id") or ""),
            ),
        )

    if key == "process_source":
        return sorted(
            records,
            key=lambda record: (
                _process_source_rank(record, direction),
                _record_time_desc_key(record),
                str(record.get("id") or ""),
            ),
        )

    if key == "account":
        return sorted(
            records,
            key=lambda record: (
                len(str(record.get("account") or "")),
                _record_time_desc_key(record),
                str(record.get("id") or ""),
            ),
            reverse=reverse,
        )

    return sorted(
        records,
        key=lambda record: (
            _parse_record_time(record.get("record_time")).timestamp(),
            str(record.get("id") or ""),
        ),
        reverse=reverse,
    )


def _normalize_page(page: Any) -> int:
    try:
        parsed = int(page)
    except Exception:
        parsed = 1
    return max(1, parsed)


def _normalize_page_size(page_size: Any) -> int:
    try:
        parsed = int(page_size)
    except Exception:
        parsed = 50
    return min(500, max(1, parsed))


def _settings_response(payload: Dict[str, Any]) -> Dict[str, Any]:
    return _normalize_settings(payload.get("settings"))


def build_page_response(page: Any = 1, page_size: Any = 50, manual_refresh: Any = False) -> Dict[str, Any]:
    normalized_page = _normalize_page(page)
    normalized_page_size = _normalize_page_size(page_size)
    with archive.transaction():
        payload = _read_settings_unlocked()
        sort_state = payload["sort_state"]
        total = archive.history_count()
        total_pages = max(1, math.ceil(total / normalized_page_size))
        normalized_page = min(normalized_page, total_pages)
        start = (normalized_page - 1) * normalized_page_size
        if sort_state["key"] == "record_time":
            page_records = [
                _response_record(record) for record in archive.history_page(
                    sort_state["direction"] == "desc", normalized_page_size, start,
                )
            ]
        else:
            records = [_response_record(record) for record in archive.rows("history_processes")]
            page_records = _sorted_records(records, sort_state)[start:start + normalized_page_size]
    if bool(manual_refresh):
        dlog("HISTORY", log_message(
            'main_modules_module_history_processes.build_page_response_01',
            f"{normalized_page}",
            f"{normalized_page_size}",
        ))
    return {
        "records": page_records,
        "pagination": {
            "page": normalized_page,
            "page_size": normalized_page_size,
            "total": total,
            "total_pages": total_pages,
        },
        "column_order": payload.get("column_order", list(DEFAULT_COLUMN_ORDER)),
        "sort_state": payload.get("sort_state", dict(DEFAULT_SORT_STATE)),
        "settings": _settings_response(payload),
    }


def build_deletion_options() -> Dict[str, Any]:
    with _state_lock:
        records = _read_payload_unlocked()["records"]
    options = {}
    for dimension in ("terminal_status", "category", "direction", "task_type", "account"):
        found = {}
        for record in records:
            for value in record_filter_values(record, dimension):
                if not value or value in found:
                    continue
                item = {"value": value}
                if dimension == "account":
                    exchange, account_id = json.loads(value)
                    item.update(exchange=exchange, account_name=_resolve_account_display_name(exchange, account_id) or account_id)
                found[value] = item
        options[dimension] = sorted(found.values(), key=lambda item: item["value"])
    return {"options": options}


def preview_deletion(criteria: Dict[str, Any]) -> Dict[str, Any]:
    with _state_lock:
        ids = select_record_ids(_read_payload_unlocked()["records"], criteria)
    return {"record_ids": sorted(ids), "count": len(ids)}


def delete_records(
    record_id: Optional[str] = None, confirm_references: bool = False,
    *, criteria: Optional[Dict[str, Any]] = None, record_ids: Optional[List[str]] = None,
) -> Dict[str, Any]:
    with archive.transaction():
        payload = _read_settings_unlocked()
        if record_id is None:
            if criteria is None or record_ids is None:
                raise HTTPException(status_code=400, detail={"code": "history_delete_invalid_filter"})
            records = archive.rows("history_processes")
            deleted_ids = select_record_ids(records, criteria, record_ids)
            deleted_records = [record for record in records if record["id"] in deleted_ids]
        else:
            record = archive.get("history_processes", record_id)
            if record is None:
                raise HTTPException(status_code=404, detail={"code": "history_record_not_found"})
            deleted_records = [record]
            deleted_ids = {record_id}
        payload["updated_at"] = _now_iso()
        def persist_history():
            archive.delete_history(deleted_ids)
            _write_payload_unlocked(payload)

        module_bayes_statistics.apply_history_deletion(
            deleted_records, confirm_references=confirm_references or record_id is None,
            persist_history=persist_history,
        )
    if record_id is not None:
        dlog("HISTORY", log_message('main_modules_module_history_processes.delete_records_02').format(record_id, len(deleted_ids)))
    else:
        dlog("HISTORY", log_message('main_modules_module_history_processes.delete_records_01').format(json.dumps(criteria, ensure_ascii=False), len(deleted_ids), ','.join(sorted(deleted_ids))))
    return {"deleted_count": len(deleted_ids)}


def build_settings_response() -> Dict[str, Any]:
    with _state_lock:
        payload = _read_settings_unlocked()
    return {"settings": _settings_response(payload)}


def update_settings(record_demo_trades: Any, delete_demo_records: Any = False) -> Dict[str, Any]:
    next_enabled = bool(record_demo_trades)
    should_delete_demo_records = bool(delete_demo_records)
    deleted_count = 0
    with archive.transaction():
        payload = _read_settings_unlocked()
        previous_enabled = _record_demo_trades_enabled(payload)
        settings = _normalize_settings(payload.get("settings"))
        settings["record_demo_trades"] = next_enabled
        payload["settings"] = settings
        payload["updated_at"] = _now_iso()
        if should_delete_demo_records:
            records = archive.rows("history_processes")
            deleted_ids = {
                record["id"] for record in records if _resolve_history_record_account_nature(record) == ACCOUNT_NATURE_DEMO
            }
            deleted_count = len(deleted_ids)
            archive.delete_history(deleted_ids)
            if deleted_ids:
                module_bayes_statistics.record_history_samples({
                    group for record in records if record["id"] in deleted_ids
                    for group in module_bayes_statistics.history_match_keys(record)
                })
        _write_payload_unlocked(payload)
    previous_text = fi18n('ui.backend.text.module_history_processes_update_settings_001') if previous_enabled else fi18n('ui.backend.text.module_history_processes_update_settings_002')
    next_text = fi18n('ui.backend.text.module_history_processes_update_settings_001') if next_enabled else fi18n('ui.backend.text.module_history_processes_update_settings_002')
    dlog("HISTORY", log_message('main_modules_module_history_processes.update_settings_02', f"{previous_text}", f"{next_text}"))
    if should_delete_demo_records:
        dlog("HISTORY", log_message('main_modules_module_history_processes.update_settings_01', f"{deleted_count}"))
    return {
        "status": "success",
        "settings": {"record_demo_trades": next_enabled},
        "deleted_demo_records_count": deleted_count,
    }


def update_column_order(columns: Any) -> Dict[str, Any]:
    next_order = _normalize_column_order(columns)
    with archive.transaction():
        payload = _read_settings_unlocked()
        previous_order = payload.get("column_order", list(DEFAULT_COLUMN_ORDER))
        payload["column_order"] = next_order
        payload["updated_at"] = _now_iso()
        _write_payload_unlocked(payload)
    if previous_order != next_order:
        dlog("HISTORY", log_message('main_modules_module_history_processes.update_column_order_01', f"{'>'.join(next_order)}"))
    return {"status": "success", "column_order": next_order}


def update_sort_state(key: Any, direction: Any, page: Any = 1, page_size: Any = 50) -> Dict[str, Any]:
    next_key = str(key or "").strip()
    next_direction = str(direction or "").strip().lower()
    if next_key not in SORTABLE_COLUMNS:
        return build_page_response(page, page_size)
    if next_direction not in {"asc", "desc"}:
        next_direction = "desc" if next_key == "record_time" else "asc"

    with archive.transaction():
        payload = _read_settings_unlocked()
        previous_state = payload.get("sort_state", dict(DEFAULT_SORT_STATE))
        payload["sort_state"] = {"key": next_key, "direction": next_direction}
        payload["updated_at"] = _now_iso()
        _write_payload_unlocked(payload)
    if previous_state != {"key": next_key, "direction": next_direction}:
        dlog("HISTORY", log_message('main_modules_module_history_processes.update_sort_state_01', f"{next_key}", f"{next_direction}"))
    return build_page_response(page, page_size)
