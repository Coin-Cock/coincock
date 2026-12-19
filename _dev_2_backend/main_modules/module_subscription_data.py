from main_app.log_text import log_message
import json
import os
import re
from typing import Any, Dict, Optional

from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n

ACTIVE_TASKS: Dict[str, Dict[str, Any]] = {}

SUBSCRIPTION_DATA_SETTINGS_FILE = os.path.join(os.getcwd(), "data", "subscription_data_settings.json")
SUBSCRIPTION_DATA_ENABLED_DEFAULT = False
SUBSCRIPTION_DATA_REFRESH_INTERVAL_SECONDS_DEFAULT = 5
SUBSCRIPTION_DATA_REFRESH_INTERVAL_MIN_SECONDS = 1
SUBSCRIPTION_DATA_REFRESH_INTERVAL_MAX_SECONDS = 3600
SUBSCRIPTION_DATA_REST_FAST_INTERVAL_SECONDS_DEFAULT = 1.0
SUBSCRIPTION_DATA_REST_FAST_INTERVAL_MIN_SECONDS = 0.1
SUBSCRIPTION_DATA_REST_FAST_INTERVAL_MAX_SECONDS = 3600.0
SUBSCRIPTION_DATA_REST_SLOW_INTERVAL_SECONDS_DEFAULT = 60.0
SUBSCRIPTION_DATA_REST_SLOW_INTERVAL_MIN_SECONDS = 0.1
SUBSCRIPTION_DATA_REST_SLOW_INTERVAL_MAX_SECONDS = 3600.0
SUBSCRIPTION_DATA_TEMP_TTL_SECONDS_DEFAULT = 15
SUBSCRIPTION_DATA_TEMP_TTL_MIN_SECONDS = 1
SUBSCRIPTION_DATA_TEMP_TTL_MAX_SECONDS = 3600

_subscription_data_enabled = SUBSCRIPTION_DATA_ENABLED_DEFAULT
_subscription_data_refresh_interval_seconds = SUBSCRIPTION_DATA_REFRESH_INTERVAL_SECONDS_DEFAULT
_subscription_data_rest_fast_interval_seconds = SUBSCRIPTION_DATA_REST_FAST_INTERVAL_SECONDS_DEFAULT
_subscription_data_rest_slow_interval_seconds = SUBSCRIPTION_DATA_REST_SLOW_INTERVAL_SECONDS_DEFAULT
_subscription_data_temp_ttl_seconds = SUBSCRIPTION_DATA_TEMP_TTL_SECONDS_DEFAULT

_TASK_STRATEGY_LABELS = {
    "alert": "ALERT",
    "break_even": "BE",
    "chase": "CHASE",
    "cond": "COND",
    "controlprocess": "CTRL",
    "flip": "FLIP",
    "limit": "LIMIT",
    "limit_in_exchange": "LIMIT_EX",
    "ladder": "LADDER",
    "manual_entry": "MANUAL",
    "manual_exit": "MANUAL",
    "pm_alert": "PM-ALERT",
    "pm_break_even": "PM-BE",
    "pm_chase": "PM-CHASE",
    "pm_limit": "PM-LIMIT",
    "pm_signal": "PM-SIGNAL",
    "pm_trail": "PM-TRAIL",
    "pm_btd": "PM-BTD",
    "pm_twap": "PM-TWAP",
    "pm_twbp": "PM-TWBP",
    "pm_wick": "PM-WICK",
    "signal": "SIGNAL",
    "strangle": "STRANGLE",
    "trail": "TRAIL",
    "btd": "BTD",
    "twap": "TWAP",
    "twbp": "TWBP",
    "wick": "WICK",
    "plan_both_Scaled": "SCALED",
    "plan_both_CPM": "CPM",
    "plan_both_CFswing01": "CF01",
    "plan_both_CFswing02": "CF02",
    "plan_both_handoff": "HANDOFF",
    "plan_both_gc": "GC",
    "plan_both_grid01": "GRID01",
    "plan_both_grid02": "GRID02",
}

_PM_SWITCHABLE_STRATEGY_LABELS = {
    "alert": "PM-ALERT",
    "break_even": "PM-BE",
    "chase": "PM-CHASE",
    "limit": "PM-LIMIT",
    "signal": "PM-SIGNAL",
    "trail": "PM-TRAIL",
    "btd": "PM-BTD",
    "twap": "PM-TWAP",
    "twbp": "PM-TWBP",
    "wick": "PM-WICK",
}


def set_runtime(*, active_tasks: Dict[str, Dict[str, Any]]):
    global ACTIVE_TASKS
    ACTIVE_TASKS = active_tasks


def _ensure_parent_dir() -> None:
    parent_dir = os.path.dirname(SUBSCRIPTION_DATA_SETTINGS_FILE)
    if parent_dir and not os.path.exists(parent_dir):
        os.makedirs(parent_dir, exist_ok=True)


def _read_settings_file() -> Dict[str, Any]:
    if not os.path.exists(SUBSCRIPTION_DATA_SETTINGS_FILE):
        return {}
    try:
        with open(SUBSCRIPTION_DATA_SETTINGS_FILE, "r", encoding="utf-8") as file_obj:
            payload = json.load(file_obj)
        return payload if isinstance(payload, dict) else {}
    except Exception:
        return {}


def _write_settings_file(payload: Dict[str, Any]) -> None:
    _ensure_parent_dir()
    with open(SUBSCRIPTION_DATA_SETTINGS_FILE, "w", encoding="utf-8") as file_obj:
        json.dump(payload, file_obj, ensure_ascii=False, indent=2)


def _normalize_enabled(value: Optional[bool]) -> bool:
    if value is None:
        return SUBSCRIPTION_DATA_ENABLED_DEFAULT
    return bool(value)


def _normalize_refresh_interval_seconds(value: Any) -> int:
    try:
        parsed = int(value)
    except Exception as exc:
        raise ValueError(fi18n("ui.backend.text.subscription_refresh_interval_must_be_positive_integer_seconds")) from exc

    if parsed < SUBSCRIPTION_DATA_REFRESH_INTERVAL_MIN_SECONDS:
        raise ValueError(
            fi18n(
                "ui.backend.text.subscription_refresh_interval_min_seconds",
                {"p0": SUBSCRIPTION_DATA_REFRESH_INTERVAL_MIN_SECONDS},
            )
        )
    if parsed > SUBSCRIPTION_DATA_REFRESH_INTERVAL_MAX_SECONDS:
        raise ValueError(
            fi18n(
                "ui.backend.text.subscription_refresh_interval_max_seconds",
                {"p0": SUBSCRIPTION_DATA_REFRESH_INTERVAL_MAX_SECONDS},
            )
        )
    return parsed


def _normalize_temp_subscription_ttl_seconds(value: Any) -> int:
    try:
        parsed = int(value)
    except Exception as exc:
        raise ValueError(fi18n("ui.backend.text.temp_subscription_ttl_must_be_positive_integer_seconds")) from exc

    if parsed < SUBSCRIPTION_DATA_TEMP_TTL_MIN_SECONDS:
        raise ValueError(
            fi18n(
                "ui.backend.text.temp_subscription_ttl_min_seconds",
                {"p0": SUBSCRIPTION_DATA_TEMP_TTL_MIN_SECONDS},
            )
        )
    if parsed > SUBSCRIPTION_DATA_TEMP_TTL_MAX_SECONDS:
        raise ValueError(
            fi18n(
                "ui.backend.text.temp_subscription_ttl_max_seconds",
                {"p0": SUBSCRIPTION_DATA_TEMP_TTL_MAX_SECONDS},
            )
        )
    return parsed


def _normalize_rest_api_interval_seconds(value: Any, *, label: str, min_seconds: float, max_seconds: float) -> float:
    try:
        parsed = round(float(value), 1)
    except Exception as exc:
        raise ValueError(
            fi18n(
                "ui.backend.text.rest_api_interval_must_be_number_seconds",
                {"p0": label, "p1": min_seconds},
            )
        ) from exc

    if parsed < min_seconds:
        raise ValueError(
            fi18n("ui.backend.text.rest_api_interval_min_seconds", {"p0": label, "p1": min_seconds})
        )
    if parsed > max_seconds:
        raise ValueError(
            fi18n("ui.backend.text.rest_api_interval_max_seconds", {"p0": label, "p1": max_seconds})
        )
    return parsed


def _normalize_rest_fast_interval_seconds(value: Any) -> float:
    return _normalize_rest_api_interval_seconds(
        value,
        label="REST API (FAST)",
        min_seconds=SUBSCRIPTION_DATA_REST_FAST_INTERVAL_MIN_SECONDS,
        max_seconds=SUBSCRIPTION_DATA_REST_FAST_INTERVAL_MAX_SECONDS,
    )


def _normalize_rest_slow_interval_seconds(value: Any) -> float:
    return _normalize_rest_api_interval_seconds(
        value,
        label="REST API (SLOW)",
        min_seconds=SUBSCRIPTION_DATA_REST_SLOW_INTERVAL_MIN_SECONDS,
        max_seconds=SUBSCRIPTION_DATA_REST_SLOW_INTERVAL_MAX_SECONDS,
    )


def _normalize_settings(
    *,
    enabled: Optional[bool] = None,
    refresh_interval_seconds: Any = None,
    rest_fast_interval_seconds: Any = None,
    rest_slow_interval_seconds: Any = None,
    temp_subscription_ttl_seconds: Any = None,
) -> Dict[str, Any]:
    next_enabled = _subscription_data_enabled if enabled is None else _normalize_enabled(enabled)
    next_refresh_interval_seconds = (
        _subscription_data_refresh_interval_seconds
        if refresh_interval_seconds is None
        else _normalize_refresh_interval_seconds(refresh_interval_seconds)
    )
    next_temp_subscription_ttl_seconds = (
        _subscription_data_temp_ttl_seconds
        if temp_subscription_ttl_seconds is None
        else _normalize_temp_subscription_ttl_seconds(temp_subscription_ttl_seconds)
    )
    next_rest_fast_interval_seconds = (
        _subscription_data_rest_fast_interval_seconds
        if rest_fast_interval_seconds is None
        else _normalize_rest_fast_interval_seconds(rest_fast_interval_seconds)
    )
    next_rest_slow_interval_seconds = (
        _subscription_data_rest_slow_interval_seconds
        if rest_slow_interval_seconds is None
        else _normalize_rest_slow_interval_seconds(rest_slow_interval_seconds)
    )
    return {
        "enabled": next_enabled,
        "refresh_interval_seconds": next_refresh_interval_seconds,
        "rest_fast_interval_seconds": next_rest_fast_interval_seconds,
        "rest_slow_interval_seconds": next_rest_slow_interval_seconds,
        "temp_subscription_ttl_seconds": next_temp_subscription_ttl_seconds,
    }


def _apply_runtime_settings(settings: Dict[str, Any]) -> None:
    global _subscription_data_enabled, _subscription_data_refresh_interval_seconds
    global _subscription_data_rest_fast_interval_seconds, _subscription_data_rest_slow_interval_seconds
    global _subscription_data_temp_ttl_seconds
    _subscription_data_enabled = bool(
        settings.get("enabled", SUBSCRIPTION_DATA_ENABLED_DEFAULT)
    )
    _subscription_data_refresh_interval_seconds = _normalize_refresh_interval_seconds(
        settings.get(
            "refresh_interval_seconds",
            SUBSCRIPTION_DATA_REFRESH_INTERVAL_SECONDS_DEFAULT,
        )
    )
    _subscription_data_temp_ttl_seconds = _normalize_temp_subscription_ttl_seconds(
        settings.get(
            "temp_subscription_ttl_seconds",
            SUBSCRIPTION_DATA_TEMP_TTL_SECONDS_DEFAULT,
        )
    )
    _subscription_data_rest_fast_interval_seconds = _normalize_rest_fast_interval_seconds(
        settings.get(
            "rest_fast_interval_seconds",
            SUBSCRIPTION_DATA_REST_FAST_INTERVAL_SECONDS_DEFAULT,
        )
    )
    _subscription_data_rest_slow_interval_seconds = _normalize_rest_slow_interval_seconds(
        settings.get(
            "rest_slow_interval_seconds",
            SUBSCRIPTION_DATA_REST_SLOW_INTERVAL_SECONDS_DEFAULT,
        )
    )


def bootstrap() -> None:
    payload = _read_settings_file()
    settings = _normalize_settings(
        enabled=payload.get("enabled", SUBSCRIPTION_DATA_ENABLED_DEFAULT),
        refresh_interval_seconds=payload.get(
            "refresh_interval_seconds",
            SUBSCRIPTION_DATA_REFRESH_INTERVAL_SECONDS_DEFAULT,
        ),
        rest_fast_interval_seconds=payload.get(
            "rest_fast_interval_seconds",
            SUBSCRIPTION_DATA_REST_FAST_INTERVAL_SECONDS_DEFAULT,
        ),
        rest_slow_interval_seconds=payload.get(
            "rest_slow_interval_seconds",
            SUBSCRIPTION_DATA_REST_SLOW_INTERVAL_SECONDS_DEFAULT,
        ),
        temp_subscription_ttl_seconds=payload.get(
            "temp_subscription_ttl_seconds",
            SUBSCRIPTION_DATA_TEMP_TTL_SECONDS_DEFAULT,
        ),
    )
    _apply_runtime_settings(settings)


def is_enabled() -> bool:
    return bool(_subscription_data_enabled)


def get_refresh_interval_seconds() -> int:
    return int(_subscription_data_refresh_interval_seconds)


def get_temp_subscription_ttl_seconds() -> int:
    return int(_subscription_data_temp_ttl_seconds)


def get_rest_fast_interval_seconds() -> float:
    return float(_subscription_data_rest_fast_interval_seconds)


def get_rest_slow_interval_seconds() -> float:
    return float(_subscription_data_rest_slow_interval_seconds)


def build_settings_response() -> Dict[str, Any]:
    return {
        "enabled": is_enabled(),
        "refresh_interval_seconds": get_refresh_interval_seconds(),
        "rest_fast_interval_seconds": get_rest_fast_interval_seconds(),
        "rest_slow_interval_seconds": get_rest_slow_interval_seconds(),
        "temp_subscription_ttl_seconds": get_temp_subscription_ttl_seconds(),
    }


def update_settings(
    *,
    enabled: Optional[bool] = None,
    refresh_interval_seconds: Any = None,
    rest_fast_interval_seconds: Any = None,
    rest_slow_interval_seconds: Any = None,
    temp_subscription_ttl_seconds: Any = None,
) -> Dict[str, Any]:
    previous_enabled = is_enabled()
    previous_interval = get_refresh_interval_seconds()
    previous_rest_fast_interval = get_rest_fast_interval_seconds()
    previous_rest_slow_interval = get_rest_slow_interval_seconds()
    previous_temp_ttl = get_temp_subscription_ttl_seconds()
    settings = _normalize_settings(
        enabled=enabled,
        refresh_interval_seconds=refresh_interval_seconds,
        rest_fast_interval_seconds=rest_fast_interval_seconds,
        rest_slow_interval_seconds=rest_slow_interval_seconds,
        temp_subscription_ttl_seconds=temp_subscription_ttl_seconds,
    )
    _write_settings_file(settings)
    _apply_runtime_settings(settings)

    if settings["enabled"] != previous_enabled:
        dlog("SETTINGS", log_message(
            'main_modules_module_subscription_data.update_settings_05',
            f"{log_message('main_modules_module_subscription_data.update_settings_07') if settings['enabled'] else log_message('main_modules_module_subscription_data.update_settings_06')}",
        ))
    if settings["refresh_interval_seconds"] != previous_interval:
        dlog(
            "SETTINGS",
            log_message('main_modules_module_subscription_data.update_settings_04', f"{settings['refresh_interval_seconds']}"),
        )
    if settings["rest_fast_interval_seconds"] != previous_rest_fast_interval:
        dlog(
            "SETTINGS",
            log_message('main_modules_module_subscription_data.update_settings_03', f"{settings['rest_fast_interval_seconds']}"),
        )
    if settings["rest_slow_interval_seconds"] != previous_rest_slow_interval:
        dlog(
            "SETTINGS",
            log_message('main_modules_module_subscription_data.update_settings_02', f"{settings['rest_slow_interval_seconds']}"),
        )
    if settings["temp_subscription_ttl_seconds"] != previous_temp_ttl:
        dlog(
            "SETTINGS",
            log_message('main_modules_module_subscription_data.update_settings_01', f"{settings['temp_subscription_ttl_seconds']}"),
        )
    return build_settings_response()


def _extract_task_id_from_text(text: Any) -> str:
    raw = str(text or "").strip()
    if not raw:
        return ""
    patterns = (
        r"task_id=([0-9A-Za-z_-]{4,})",
        r"taskId=([0-9A-Za-z_-]{4,})",
        r"TASK:([0-9A-Za-z_-]{4,})",
    )
    for pattern in patterns:
        match = re.search(pattern, raw)
        if match:
            return str(match.group(1) or "").strip()
    return ""


def _is_prediction_market_task(task: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(task, dict):
        return False
    params = task.get("params")
    if not isinstance(params, dict):
        params = {}
    market_type = _normalize_market_type(
        params.get("marketType")
        or params.get("market_type")
        or task.get("marketType")
        or task.get("market_type")
    )
    return market_type == "PM"


def _format_task_strategy_label(strategy_name: Any, task: Optional[Dict[str, Any]] = None) -> str:
    raw = str(strategy_name or "").strip()
    if not raw:
        return "TASK"
    if _is_prediction_market_task(task):
        return _PM_SWITCHABLE_STRATEGY_LABELS.get(raw, _TASK_STRATEGY_LABELS.get(raw, raw.upper()))
    return _TASK_STRATEGY_LABELS.get(raw, raw.replace("plan_both_", "").replace("plan_", "").upper())


def _normalize_market_type(value: Any) -> str:
    text = str(value or "").strip().upper()
    if text in {"PM", "PREDICTION_MARKET"}:
        return "PM"
    if text in {"SPOT", "CASH"}:
        return "SPOT"
    if text in {"FUTURES", "FUTURE", "SWAP", "PERP", "PERPETUAL", "CONTRACT"}:
        return "FUTURES"
    return ""


def _normalize_direction(value: Any) -> str:
    text = str(value or "").strip().upper()
    if text in {"LONG", "BUY"}:
        return "LONG"
    if text in {"SHORT", "SELL"}:
        return "SHORT"
    return "UNKNOWN"


def _infer_task_direction(task: Optional[Dict[str, Any]]) -> str:
    if not isinstance(task, dict):
        return "UNKNOWN"

    params = task.get("params")
    if not isinstance(params, dict):
        params = {}

    for key in (
        "positionSide",
        "position_side",
        "closeSide",
        "close_side",
        "futuresSide",
        "futures_side",
        "planSide",
        "plan_side",
        "side_text",
    ):
        direction = _normalize_direction(params.get(key) or task.get(key))
        if direction != "UNKNOWN":
            return direction

    market_type = _normalize_market_type(
        params.get("marketType")
        or params.get("market_type")
        or task.get("market_type")
        or task.get("marketType")
    )
    if market_type == "SPOT":
        return "UNKNOWN"

    direction = _normalize_direction(params.get("side") or task.get("side"))
    if direction != "UNKNOWN":
        return direction
    return "UNKNOWN"


def _strip_pm_outcome_suffix(text: Any) -> str:
    raw = str(text or "").strip()
    if not raw:
        return ""
    return re.sub(r"\s+\[[^\[\]]+\]\s*$", "", raw).strip()


def _resolve_prediction_market_stream_display_symbol(task: Optional[Dict[str, Any]]) -> str:
    if not isinstance(task, dict):
        return ""
    strategy_name = str(task.get("strategy_name") or "").strip().lower()
    if not (strategy_name.startswith("pm_") or _is_prediction_market_task(task)):
        return ""
    for value in (
        task.get("title"),
        task.get("instrument_label"),
        task.get("market_label_display"),
    ):
        text = _strip_pm_outcome_suffix(value)
        if text:
            return text
    return ""


def _summarize_owner_text(owner_text: Any) -> Dict[str, str]:
    raw = str(owner_text or "").strip()
    if not raw:
        return {
            "title": fi18n("ui.backend.text.subscription_reference_temporary"),
            "detail": fi18n("ui.backend.text.subscription_reference_source_unmarked"),
        }

    price_scene_map = {
        "TRAIL_FORM_CURRENT_PRICE": "ui.backend.text.subscription_price_scene_trail_form_current_price",
        "BTD_FORM_CURRENT_PRICE": "strategy.strategy_btd.text.price_scene",
        "STRANGLE_FORM_CURRENT_PRICE": "ui.backend.text.subscription_price_scene_strangle_form_current_price",
        "MANUAL_ENTRY_FORM_CURRENT_PRICE": "ui.backend.text.subscription_price_scene_manual_entry_current_price",
        "LIMIT_IN_EX_FORM_PRICE_BACKGROUND": "ui.backend.text.subscription_price_scene_limit_in_ex_price_background",
        "FLIP_FORM_PNL_ESTIMATE": "ui.backend.text.subscription_price_scene_flip_pnl_estimate",
        "STRATEGY_FORM_PRICE_LINKAGE": "ui.backend.text.subscription_price_scene_strategy_form_linkage",
        "ALERT_PRICE_PREVIEW": "ui.backend.text.subscription_price_scene_alert_price_preview",
        "PM_ALERT_PRICE_PREVIEW": "ui.backend.text.subscription_price_scene_pm_alert_price_preview",
        "PLAN_HANDOFF_CURRENT_PRICE": "ui.backend.text.subscription_price_scene_plan_handoff_current_price",
        "PLAN_SCALED_DRAFT_PRICE": "ui.backend.text.subscription_price_scene_plan_scaled_draft_price",
        "PLAN_SCALED_SLOT_TRIGGER_ALIGN": "ui.backend.text.subscription_price_scene_plan_scaled_slot_trigger_align",
        "PLAN_CFSWING01_REALTIME_PRICE": "ui.backend.text.subscription_price_scene_plan_cfswing01_realtime_price",
        "PLAN_CFSWING02_REALTIME_PRICE": "ui.backend.text.subscription_price_scene_plan_cfswing02_realtime_price",
    }
    price_scene_match = re.search(r"scene=([0-9A-Za-z_-]+)", raw)
    context_label_match = re.search(r"context_label=(.*?)::", raw)
    if "module_market.py::get_realtime_price" in raw:
        scene_key = str(price_scene_match.group(1) or "").strip().upper() if price_scene_match else ""
        context_label = (
            str(context_label_match.group(1) or "").strip() if context_label_match else ""
        )
        detail_key = price_scene_map.get(scene_key, "ui.backend.text.subscription_price_scene_unmarked")
        detail = fi18n(detail_key, {"p0": context_label})
        return {
            "title": fi18n("ui.backend.text.subscription_reference_realtime_price_api"),
            "detail": detail,
        }

    summary_map = {
        "module_market.py::get_funding_rate": (
            "ui.backend.text.subscription_reference_funding_rate_api",
            "ui.backend.text.subscription_reference_read_funding_rate",
        ),
        "module_market.py::get_rsi": (
            "ui.backend.text.subscription_reference_rsi_api",
            "ui.backend.text.subscription_reference_read_rsi",
        ),
        "module_market.py::get_volume": (
            "ui.backend.text.subscription_reference_volume_api",
            "ui.backend.text.subscription_reference_read_volume",
        ),
        "module_prediction_market_runtime.py::get_prediction_market_reference_price": (
            "ui.backend.text.subscription_reference_pm_realtime_price_api",
            "ui.backend.text.subscription_reference_read_pm_price",
        ),
    }
    for pattern, texts in summary_map.items():
        if pattern in raw:
            return {
                "title": fi18n(texts[0]),
                "detail": fi18n(texts[1]),
            }

    caller = raw.split("|", 1)[0].strip()
    if "::" in caller:
        file_part, func_part = caller.rsplit("::", 1)
        file_name = os.path.basename(file_part.split(":", 1)[0]).replace(".py", "")
        func_name = func_part.strip()
        if file_name and func_name:
            return {
                "title": f"{file_name}.{func_name}",
                "detail": fi18n("ui.backend.text.subscription_reference_caller"),
            }

    return {
        "title": raw[:64],
        "detail": fi18n("ui.backend.text.subscription_reference_caller"),
    }


def _build_task_reference_payload(
    task_id: str,
    *,
    ref_type: str,
    count: int,
) -> Dict[str, Any]:
    task = ACTIVE_TASKS.get(task_id) or {}
    strategy_name = str(task.get("strategy_name") or "").strip()
    parent_id = str(task.get("parent_id") or "").strip()
    status = str(task.get("status") or "").strip().upper()
    strategy_label = _format_task_strategy_label(strategy_name, task)

    if strategy_name.startswith("plan_"):
        display_task_id = task_id or "0000"
        title = fi18n("ui.backend.text.subscription_reference_plan_title", {"p0": display_task_id})
        detail_parts = [strategy_label]
    elif parent_id:
        display_task_id = task_id or "000000"
        display_parent_id = parent_id or "0000"
        title = fi18n(
            "ui.backend.text.subscription_reference_child_task_title",
            {"p0": display_task_id, "p1": display_parent_id},
        )
        detail_parts = [strategy_label]
    else:
        display_task_id = task_id or "000000"
        title = fi18n("ui.backend.text.subscription_reference_task_title", {"p0": display_task_id})
        detail_parts = [strategy_label]

    if status:
        detail_parts.append(status)

    return {
        "type": "TASK",
        "title": title,
        "detail": fi18n('ui.backend.text.module_subscription_data_build_task_reference_payload_001').join(detail_parts),
        "count": max(1, int(count or 0)),
        "task_id": task_id,
        "plan_id": parent_id if parent_id else (task_id if strategy_name.startswith("plan_") else ""),
        "direction": _infer_task_direction(task),
        "is_temporary": ref_type == "TEMP",
        "stream_display_symbol": _resolve_prediction_market_stream_display_symbol(task),
    }


def build_reference_snapshot(reference: Dict[str, Any], stream: Dict[str, Any]) -> Dict[str, Any]:
    ref_type = str(reference.get("ref_type") or "").strip().upper()
    count = max(1, int(reference.get("count", 1) or 1))
    owner_key = str(reference.get("owner_key") or "").strip()
    owner_text = str(reference.get("owner_text") or owner_key).strip()
    task_id = str(reference.get("task_id") or "").strip() or _extract_task_id_from_text(owner_text)

    if (
        owner_key.startswith("CALLER:POSITION_STATS::")
        or owner_text.startswith("CALLER:POSITION_STATS::")
        or owner_key.startswith("POSITION_STATS::")
        or owner_text.startswith("POSITION_STATS::")
    ):
        payload = {
            "type": "POSITION_STATS_AGGREGATE",
            "title": fi18n("ui.backend.text.subscription_reference_position_stats_aggregate"),
            "detail": fi18n("ui.backend.text.subscription_reference_position_stats_detail"),
            "count": count,
            "task_id": "",
            "plan_id": "",
            "direction": "UNKNOWN",
            "is_temporary": False,
        }
    elif task_id:
        payload = _build_task_reference_payload(task_id, ref_type=ref_type, count=count)
    else:
        summary = _summarize_owner_text(owner_text)
        payload = {
            "type": "TEMP" if ref_type == "TEMP" else "CALLER",
            "title": summary["title"],
            "detail": summary["detail"],
            "count": count,
            "task_id": "",
            "plan_id": "",
            "direction": "UNKNOWN",
            "is_temporary": ref_type == "TEMP",
        }

    if ref_type == "TEMP":
        ttl_seconds = reference.get("ttl_remaining_seconds")
        if ttl_seconds is not None:
            try:
                ttl_value = max(0.0, float(ttl_seconds))
            except Exception:
                ttl_value = 0.0
            payload["detail"] = fi18n('ui.backend.text.module_subscription_data_build_reference_snapshot_001', {'p0': str(payload['detail']), 'p1': format(ttl_value, f'.1f')})

    payload["owner_key"] = owner_key
    payload["owner_text"] = owner_text
    payload["intent"] = str(
        reference.get("intent") or ("SAVER" if ref_type == "TEMP" else "")
    ).strip().upper()
    payload["stream_symbol"] = stream.get("symbol") or ""
    return payload


async def build_runtime_summary(feed: Any) -> Dict[str, Any]:
    return await feed.build_subscription_runtime_summary(resolve_reference_cb=build_reference_snapshot)


bootstrap()
