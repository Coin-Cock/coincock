"""Main backend routes for the Twitter monitor."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from twitter_monitor.twitter_monitor_models import (
    TwitterAccountCreateRequest,
    TwitterAccountLayoutRequest,
    TwitterAccountUpdateRequest,
    TwitterMonitorCardGenerateRequest,
    TwitterMonitorCardUpdateRequest,
    TwitterMonitorChatRecordSettingsRequest,
    TwitterMonitorGlobalKeywordsRequest,
    TwitterMonitorTaskCreateRequest,
    TwitterMonitorTaskFormLayoutRequest,
    TwitterMonitorTaskGroupCreateRequest,
    TwitterMonitorTaskGroupLayoutRequest,
    TwitterMonitorTaskGroupUpdateRequest,
    TwitterMonitorTaskUpdateRequest,
    TwitterLogSettingsRequest,
)


router = APIRouter()
_service = None


def get_twitter_monitor_service():
    global _service
    if _service is None:
        from twitter_monitor.twitter_monitor_service import twitter_monitor_service

        _service = twitter_monitor_service
    return _service


async def restore_runtime() -> None:
    from twitter_monitor.twitter_monitor_store import twitter_monitor_store

    if twitter_monitor_store.get_twitter_service_state()["runtime_enabled"]:
        await get_twitter_monitor_service().start_twitter_runtime(restore_enabled=True)


async def shutdown_runtime() -> None:
    if _service is not None:
        await _service.stop_twitter_runtime(persist_disabled=False)


@router.get("/twitter-monitor/runtime")
async def get_twitter_monitor_runtime_api() -> Any:
    if _service is not None:
        return await _service.build_twitter_runtime_summary()
    from twitter_monitor.twitter_monitor_store import twitter_monitor_store

    return {
        "status": "stopped", "running": False, "accounts": [],
        "service_state": twitter_monitor_store.get_twitter_service_state(),
    }


@router.post("/twitter-monitor/runtime/start")
async def start_twitter_monitor_runtime_api() -> Any:
    return await get_twitter_monitor_service().start_twitter_runtime()


@router.post("/twitter-monitor/runtime/stop")
async def stop_twitter_monitor_runtime_api() -> Any:
    return await get_twitter_monitor_service().stop_twitter_runtime()


@router.post("/twitter-monitor/runtime/reload")
async def reload_twitter_monitor_runtime_api() -> Any:
    return await get_twitter_monitor_service().reload_twitter_runtime()


@router.get("/twitter-monitor/accounts")
async def list_twitter_monitor_accounts_api() -> Any:
    return get_twitter_monitor_service().build_twitter_accounts_snapshot()


@router.post("/twitter-monitor/accounts")
async def create_twitter_monitor_account_api(payload: TwitterAccountCreateRequest) -> Any:
    try:
        return await get_twitter_monitor_service().create_twitter_account(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/twitter-monitor/accounts/{twitter_account_id}")
async def update_twitter_monitor_account_api(
    twitter_account_id: str,
    payload: TwitterAccountUpdateRequest,
) -> Any:
    try:
        return await get_twitter_monitor_service().update_twitter_account(twitter_account_id, payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/twitter-monitor/accounts/{twitter_account_id}")
async def delete_twitter_monitor_account_api(twitter_account_id: str) -> Any:
    try:
        return await get_twitter_monitor_service().delete_twitter_account(twitter_account_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/twitter-monitor/accounts/layout")
async def save_twitter_monitor_account_layout_api(payload: TwitterAccountLayoutRequest) -> Any:
    return get_twitter_monitor_service().save_twitter_account_layout(payload)


@router.get("/twitter-monitor/cards")
async def list_twitter_monitor_cards_api() -> Any:
    return get_twitter_monitor_service().list_twitter_monitor_cards()


@router.post("/twitter-monitor/cards/generate")
async def generate_twitter_monitor_card_api(payload: TwitterMonitorCardGenerateRequest) -> Any:
    try:
        return await get_twitter_monitor_service().generate_twitter_monitor_card(payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/twitter-monitor/cards/{twitter_card_id}/refresh")
async def refresh_twitter_monitor_card_api(twitter_card_id: str) -> Any:
    try:
        return await get_twitter_monitor_service().refresh_twitter_monitor_card(twitter_card_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/twitter-monitor/cards/{twitter_card_id}/avatar")
async def get_twitter_monitor_card_avatar_api(twitter_card_id: str) -> Any:
    try:
        avatar_file = get_twitter_monitor_service().get_twitter_monitor_card_avatar_file(twitter_card_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(
        str(avatar_file["path"]),
        media_type=str(avatar_file.get("media_type") or "application/octet-stream"),
        headers={"Cache-Control": "no-store"},
    )


@router.patch("/twitter-monitor/cards/{twitter_card_id}")
async def update_twitter_monitor_card_api(
    twitter_card_id: str,
    payload: TwitterMonitorCardUpdateRequest,
) -> Any:
    try:
        return await get_twitter_monitor_service().update_twitter_monitor_card(twitter_card_id, payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/twitter-monitor/cards/{twitter_card_id}")
async def delete_twitter_monitor_card_api(twitter_card_id: str) -> Any:
    try:
        return await get_twitter_monitor_service().delete_twitter_monitor_card(twitter_card_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/twitter-monitor/tasks")
async def list_twitter_monitor_tasks_api() -> Any:
    return get_twitter_monitor_service().build_twitter_monitor_tasks_snapshot()


@router.get("/twitter-monitor/global-keywords")
async def get_twitter_monitor_global_keywords_api() -> Any:
    return get_twitter_monitor_service().get_twitter_monitor_global_keywords()


@router.put("/twitter-monitor/global-keywords")
async def update_twitter_monitor_global_keywords_api(payload: TwitterMonitorGlobalKeywordsRequest) -> Any:
    return get_twitter_monitor_service().update_twitter_monitor_global_keywords(payload)


@router.post("/twitter-monitor/tasks")
async def create_twitter_monitor_task_api(payload: TwitterMonitorTaskCreateRequest) -> Any:
    try:
        return await get_twitter_monitor_service().create_twitter_monitor_task(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/twitter-monitor/tasks/{twitter_monitor_task_id}")
async def update_twitter_monitor_task_api(
    twitter_monitor_task_id: str,
    payload: TwitterMonitorTaskUpdateRequest,
) -> Any:
    try:
        return await get_twitter_monitor_service().update_twitter_monitor_task(twitter_monitor_task_id, payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/twitter-monitor/tasks/{twitter_monitor_task_id}")
async def delete_twitter_monitor_task_api(twitter_monitor_task_id: str) -> Any:
    try:
        return await get_twitter_monitor_service().delete_twitter_monitor_task(twitter_monitor_task_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/twitter-monitor/task-groups")
async def create_twitter_monitor_task_group_api(payload: TwitterMonitorTaskGroupCreateRequest) -> Any:
    return get_twitter_monitor_service().create_twitter_monitor_task_group(payload)


@router.patch("/twitter-monitor/task-groups/{twitter_task_group_id}")
async def update_twitter_monitor_task_group_api(
    twitter_task_group_id: str,
    payload: TwitterMonitorTaskGroupUpdateRequest,
) -> Any:
    try:
        return get_twitter_monitor_service().update_twitter_monitor_task_group(twitter_task_group_id, payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/twitter-monitor/task-groups/{twitter_task_group_id}")
async def delete_twitter_monitor_task_group_api(twitter_task_group_id: str) -> Any:
    try:
        return get_twitter_monitor_service().delete_twitter_monitor_task_group(twitter_task_group_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/twitter-monitor/task-groups/layout")
async def save_twitter_monitor_task_group_layout_api(payload: TwitterMonitorTaskGroupLayoutRequest) -> Any:
    return get_twitter_monitor_service().save_twitter_monitor_task_group_layout(payload)


@router.get("/twitter-monitor/task-form-layout")
async def get_twitter_monitor_task_form_layout_api() -> Any:
    return get_twitter_monitor_service().get_twitter_monitor_task_form_layout()


@router.put("/twitter-monitor/task-form-layout")
async def update_twitter_monitor_task_form_layout_api(payload: TwitterMonitorTaskFormLayoutRequest) -> Any:
    return get_twitter_monitor_service().update_twitter_monitor_task_form_layout(payload)


@router.get("/twitter-monitor/chat-records")
def list_twitter_monitor_chat_records_api(
    twitterAccountId: str = Query(default=""),
    limit: int = Query(default=500),
) -> Any:
    return get_twitter_monitor_service().list_twitter_monitor_chat_records(
        twitter_account_id=twitterAccountId,
        limit=limit,
    )


@router.get("/twitter-monitor/chat-record-settings")
def get_twitter_monitor_chat_record_settings_api() -> Any:
    return get_twitter_monitor_service().get_twitter_monitor_chat_record_settings()


@router.put("/twitter-monitor/chat-record-settings")
def update_twitter_monitor_chat_record_settings_api(
    payload: TwitterMonitorChatRecordSettingsRequest,
) -> Any:
    return get_twitter_monitor_service().update_twitter_monitor_chat_record_settings(payload)


@router.delete("/twitter-monitor/chat-records")
def clear_twitter_monitor_chat_records_api() -> Any:
    return get_twitter_monitor_service().clear_twitter_monitor_chat_records()


@router.delete("/twitter-monitor/chat-records/{twitter_record_id}")
def delete_twitter_monitor_chat_record_api(twitter_record_id: str) -> Any:
    return get_twitter_monitor_service().delete_twitter_monitor_chat_record(twitter_record_id)


@router.get("/twitter-monitor/events")
async def list_twitter_monitor_events_api(
    twitterMonitorTaskId: str = Query(default=""),
    limit: int = Query(default=200),
) -> Any:
    return {
        "status": "ok",
        "events": get_twitter_monitor_service().list_twitter_monitor_events(
            twitter_monitor_task_id=twitterMonitorTaskId,
            limit=limit,
        ),
    }


@router.get("/twitter-monitor/logs")
async def get_twitter_monitor_logs_api(after_seq: int = Query(default=-1)) -> Any:
    return get_twitter_monitor_service().get_twitter_logs(after_seq)


@router.post("/twitter-monitor/logs/clear")
async def clear_twitter_monitor_logs_api() -> Any:
    return get_twitter_monitor_service().clear_twitter_logs()


@router.get("/twitter-monitor/log-settings")
async def get_twitter_monitor_log_settings_api() -> Any:
    return get_twitter_monitor_service().build_twitter_log_settings()


@router.post("/twitter-monitor/log-settings")
async def update_twitter_monitor_log_settings_api(payload: TwitterLogSettingsRequest) -> Any:
    return get_twitter_monitor_service().update_twitter_log_settings(payload)

