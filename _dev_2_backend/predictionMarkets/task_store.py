from datetime import datetime, timezone
from typing import Any, Dict, Optional

from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules.module_record_id import (
    PREDICTION_MARKET_ID_SUFFIX,
    take_record_id,
)

from .models import (
    PredictionMarketAlertPreviewRequest,
    PredictionMarketAlertPreviewResponse,
    PredictionMarketFeedMode,
    PredictionMarketOrderPreviewRequest,
    PredictionMarketOrderPreviewResponse,
    PredictionMarketTaskListResponse,
    PredictionMarketTaskRecord,
)


PREDICTION_MARKET_TASKS: Dict[str, Dict[str, Any]] = {}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _next_task_id() -> str:
    return take_record_id(PREDICTION_MARKET_ID_SUFFIX)


def normalize_prediction_market_feed_mode(raw: Any, fallback: str = "SAVER") -> PredictionMarketFeedMode:
    value = str(raw or "").strip().upper()
    if value == "PRECISION":
        return "PRECISION"
    if value == "THRIFTY":
        return "THRIFTY"
    if value == "SAVER":
        return "SAVER"
    fallback_value = str(fallback or "").strip().upper()
    if fallback_value == "PRECISION":
        return "PRECISION"
    if fallback_value == "THRIFTY":
        return "THRIFTY"
    return "SAVER"


def touch_prediction_market_task(task: Dict[str, Any]) -> Dict[str, Any]:
    task["updated_at"] = _utc_now_iso()
    return task


def get_prediction_market_task(task_id: str) -> Optional[Dict[str, Any]]:
    return PREDICTION_MARKET_TASKS.get(str(task_id or "").strip())


def set_prediction_market_task_feed_mode(task: Dict[str, Any], mode: Any) -> PredictionMarketFeedMode:
    normalized_mode = normalize_prediction_market_feed_mode(mode)
    task["feed_mode"] = normalized_mode
    params = task.get("params")
    if not isinstance(params, dict):
        params = {}
        task["params"] = params
    params["feedMode"] = normalized_mode
    params["feed_mode"] = normalized_mode
    return normalized_mode


def get_prediction_market_task_feed_mode(
    task: Optional[Dict[str, Any]],
    fallback: str = "SAVER",
) -> PredictionMarketFeedMode:
    if not isinstance(task, dict):
        return normalize_prediction_market_feed_mode(None, fallback)
    params = task.get("params")
    if isinstance(params, dict):
        return normalize_prediction_market_feed_mode(
            params.get("feedMode") or params.get("feed_mode") or task.get("feed_mode"),
            fallback,
        )
    return normalize_prediction_market_feed_mode(task.get("feed_mode"), fallback)


def serialize_prediction_market_task(task: Dict[str, Any]) -> PredictionMarketTaskRecord:
    return PredictionMarketTaskRecord(**task)


def list_prediction_market_tasks() -> PredictionMarketTaskListResponse:
    items = sorted(
        (serialize_prediction_market_task(task) for task in PREDICTION_MARKET_TASKS.values()),
        key=lambda item: item.created_at,
        reverse=True,
    )
    return PredictionMarketTaskListResponse(items=items)


def create_prediction_market_order_task(
    *,
    status: str,
    provider_label: str,
    account_label: Optional[str],
    payload: PredictionMarketOrderPreviewRequest,
    preview: Optional[PredictionMarketOrderPreviewResponse],
    provider_order_id: Optional[str] = None,
    response_excerpt: Optional[str] = None,
    error_message: Optional[str] = None,
    progress: str = "",
) -> Dict[str, Any]:
    now_iso = _utc_now_iso()
    instrument_label = ""
    token_id = ""
    raw_asset_id = ""

    if preview is not None:
        instrument_label = preview.instrument.label
        token_id = preview.instrument.token_id
        raw_asset_id = preview.instrument.raw_asset_id
    else:
        instrument_label = (
            payload.instrument.raw_identifier
            or payload.instrument.token_id
            or payload.instrument.condition_id
            or payload.instrument.market_slug
            or ""
        )
        token_id = payload.instrument.token_id or ""
        raw_asset_id = token_id if str(payload.provider_id or "").strip().lower() == "hyperliquid" else ""

    task = {
        "task_id": _next_task_id(),
        "task_type": "ORDER",
        "status": status,
        "created_at": now_iso,
        "updated_at": now_iso,
        "provider_id": payload.provider_id,
        "provider_label": provider_label,
        "account_id": payload.account_id,
        "account_label": account_label,
        "title": instrument_label or token_id or "--",
        "subtitle": f"{payload.side} {payload.execution_mode}",
        "feed_mode": normalize_prediction_market_feed_mode(payload.feed_mode, "SAVER"),
        "fs": "-",
        "progress": progress,
        "trigger_signal": False,
        "params": {
            "feedMode": normalize_prediction_market_feed_mode(payload.feed_mode, "SAVER"),
            "feed_mode": normalize_prediction_market_feed_mode(payload.feed_mode, "SAVER"),
            "postOnly": bool(payload.post_only),
            "post_only": bool(payload.post_only),
            "rawAssetId": raw_asset_id,
            "raw_asset_id": raw_asset_id,
        },
        "realtime_stats": {},
        "notifications": {},
        "instrument_label": instrument_label or token_id or "--",
        "token_id": token_id or "--",
        "raw_asset_id": raw_asset_id,
        "side": payload.side,
        "execution_mode": payload.execution_mode,
        "validity_type": payload.validity_type,
        "post_only": bool(payload.post_only),
        "amount": payload.amount,
        "limit_price": preview.limit_price if preview is not None else payload.limit_price,
        "effective_price": preview.effective_price if preview is not None else None,
        "estimated_shares": preview.estimated_shares if preview is not None else None,
        "provider_order_id": provider_order_id,
        "response_excerpt": response_excerpt,
        "error_message": error_message,
        "warnings": list(preview.warnings if preview is not None else []),
    }
    PREDICTION_MARKET_TASKS[task["task_id"]] = task
    return task


def create_prediction_market_alert_task(
    *,
    provider_label: str,
    account_label: Optional[str],
    payload: PredictionMarketAlertPreviewRequest,
    preview: PredictionMarketAlertPreviewResponse,
) -> Dict[str, Any]:
    now_iso = _utc_now_iso()
    title = (
        preview.resolved_tokens[0].label
        if preview.monitor_mode == "SINGLE" and preview.resolved_tokens
        else fi18n("ui.backend.text.formula_alert")
    )
    subtitle = (
        payload.formula.strip()
        if preview.monitor_mode == "FORMULA" and payload.formula
        else f"{payload.trigger_condition} {payload.trigger_value}"
    )
    notifications = {
        "audio": bool(payload.enable_audio),
        "notify": bool(payload.enable_notify),
        "audioFile": payload.audio_file,
    }

    task = {
        "task_id": _next_task_id(),
        "task_type": "ALERT",
        "status": "RUNNING",
        "created_at": now_iso,
        "updated_at": now_iso,
        "provider_id": payload.provider_id,
        "provider_label": provider_label,
        "account_id": payload.account_id,
        "account_label": account_label,
        "title": title,
        "subtitle": subtitle,
        "feed_mode": payload.feed_mode,
        "fs": "-",
        "progress": fi18n("ui.backend.text.monitoring"),
        "trigger_signal": False,
        "params": {
            "monitorMode": payload.monitor_mode,
            "feedMode": payload.feed_mode,
            "feed_mode": payload.feed_mode,
            "formula": payload.formula or "",
            "triggerCondition": payload.trigger_condition,
            "triggerValue": payload.trigger_value,
            "triggerFreq": payload.trigger_freq,
            "isOnce": payload.is_once,
            "expiry": payload.expiry,
            "audioFile": payload.audio_file,
            "resolvedTokens": [item.model_dump() for item in preview.resolved_tokens],
        },
        "realtime_stats": {
            "current": preview.current_value,
            "trigger_count": 0,
        },
        "notifications": notifications,
        "response_excerpt": None,
        "error_message": None,
        "warnings": list(preview.warnings),
    }
    PREDICTION_MARKET_TASKS[task["task_id"]] = task
    return task
