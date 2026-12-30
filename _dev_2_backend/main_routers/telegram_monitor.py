"""Main backend routes for the Telegram monitor."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from telegram_monitor.telegram_past_search import PastRequest

from telegram_monitor.telegram_monitor_models import (
    TelegramAccountCreateRequest,
    TelegramAccountLayoutRequest,
    TelegramAccountUpdateRequest,
    TelegramAuthCodeRequest,
    TelegramAuthPasswordRequest,
    TelegramAuthStartRequest,
    TelegramLogSettingsRequest,
    TelegramMonitorCardCreateRequest,
    TelegramMonitorCardUpdateRequest,
    TelegramMonitorChatRecordObjectDeleteRequest,
    TelegramMonitorChatRecordSettingsRequest,
    TelegramMonitorGlobalKeywordsRequest,
    TelegramMonitorTaskCreateRequest,
    TelegramMonitorTaskGroupCreateRequest,
    TelegramMonitorTaskGroupLayoutRequest,
    TelegramMonitorTaskGroupUpdateRequest,
    TelegramMonitorTaskUpdateRequest,
)


router = APIRouter()
_service = None


def get_telegram_monitor_service():
    global _service
    if _service is None:
        from telegram_monitor.telegram_monitor_service import telegram_monitor_service

        _service = telegram_monitor_service
    return _service


async def restore_runtime() -> None:
    from telegram_monitor.telegram_monitor_store import telegram_monitor_store

    if telegram_monitor_store.get_telegram_service_state()["runtime_enabled"]:
        await get_telegram_monitor_service().start_telegram_runtime(restore_enabled=True)


async def shutdown_runtime() -> None:
    if _service is not None:
        await _service.stop_telegram_runtime(persist_disabled=False)


@router.get("/telegram-monitor/runtime")
async def get_telegram_monitor_runtime_api() -> Any:
    if _service is not None:
        return await _service.build_telegram_runtime_summary()
    from telegram_monitor.telegram_monitor_store import telegram_monitor_store

    return {
        "status": "stopped", "running": False, "accounts": [],
        "service_state": telegram_monitor_store.get_telegram_service_state(),
    }


@router.post("/telegram-monitor/runtime/start")
async def start_telegram_monitor_runtime_api() -> Any:
    return await get_telegram_monitor_service().start_telegram_runtime()


@router.post("/telegram-monitor/runtime/stop")
async def stop_telegram_monitor_runtime_api() -> Any:
    return await get_telegram_monitor_service().stop_telegram_runtime()


@router.post("/telegram-monitor/runtime/reload")
async def reload_telegram_monitor_runtime_api() -> Any:
    return await get_telegram_monitor_service().reload_telegram_runtime()


@router.get("/telegram-monitor/accounts")
async def list_telegram_monitor_accounts_api() -> Any:
    return get_telegram_monitor_service().build_telegram_accounts_snapshot()


@router.post("/telegram-monitor/accounts")
async def create_telegram_monitor_account_api(payload: TelegramAccountCreateRequest) -> Any:
    return await get_telegram_monitor_service().create_telegram_account(payload)


@router.patch("/telegram-monitor/accounts/{telegram_account_id}")
async def update_telegram_monitor_account_api(
    telegram_account_id: str,
    payload: TelegramAccountUpdateRequest,
) -> Any:
    try:
        return await get_telegram_monitor_service().update_telegram_account(telegram_account_id, payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/telegram-monitor/accounts/{telegram_account_id}")
async def delete_telegram_monitor_account_api(telegram_account_id: str) -> Any:
    try:
        return await get_telegram_monitor_service().delete_telegram_account(telegram_account_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/telegram-monitor/accounts/layout")
async def save_telegram_monitor_account_layout_api(payload: TelegramAccountLayoutRequest) -> Any:
    return get_telegram_monitor_service().save_telegram_account_layout(payload)


@router.post("/telegram-monitor/accounts/{telegram_account_id}/auth/start")
async def start_telegram_monitor_auth_api(
    telegram_account_id: str,
    payload: TelegramAuthStartRequest,
) -> Any:
    try:
        return await get_telegram_monitor_service().start_telegram_auth(telegram_account_id, payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/telegram-monitor/accounts/{telegram_account_id}/auth/code")
async def submit_telegram_monitor_auth_code_api(
    telegram_account_id: str,
    payload: TelegramAuthCodeRequest,
) -> Any:
    try:
        return await get_telegram_monitor_service().submit_telegram_auth_code(telegram_account_id, payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/telegram-monitor/accounts/{telegram_account_id}/auth/password")
async def submit_telegram_monitor_auth_password_api(
    telegram_account_id: str,
    payload: TelegramAuthPasswordRequest,
) -> Any:
    try:
        return await get_telegram_monitor_service().submit_telegram_auth_password(telegram_account_id, payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/telegram-monitor/accounts/{telegram_account_id}/logout")
async def logout_telegram_monitor_account_api(telegram_account_id: str) -> Any:
    try:
        return await get_telegram_monitor_service().logout_telegram_account(telegram_account_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/telegram-monitor/capture/dialogs")
async def list_telegram_monitor_capture_dialogs_api(telegramAccountId: str = Query(default="")) -> Any:
    try:
        return await get_telegram_monitor_service().list_telegram_capture_dialogs(telegramAccountId)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/telegram-monitor/capture/participants")
async def list_telegram_monitor_capture_participants_api(
    telegramAccountId: str = Query(default=""),
    peerId: str = Query(default=""),
) -> Any:
    try:
        return await get_telegram_monitor_service().list_telegram_capture_participants(telegramAccountId, peerId)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/telegram-monitor/capture/topics")
async def list_telegram_monitor_capture_topics_api(
    telegramAccountId: str = Query(default=""),
    peerId: str = Query(default=""),
) -> Any:
    try:
        return await get_telegram_monitor_service().list_telegram_capture_topics(telegramAccountId, peerId)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/telegram-monitor/cards")
async def list_telegram_monitor_cards_api() -> Any:
    return get_telegram_monitor_service().list_telegram_monitor_cards()


@router.post("/telegram-monitor/cards")
async def create_telegram_monitor_card_api(payload: TelegramMonitorCardCreateRequest) -> Any:
    try:
        return await get_telegram_monitor_service().create_telegram_monitor_card(payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/telegram-monitor/cards/{telegram_card_id}")
async def update_telegram_monitor_card_api(
    telegram_card_id: str,
    payload: TelegramMonitorCardUpdateRequest,
) -> Any:
    try:
        return get_telegram_monitor_service().update_telegram_monitor_card(telegram_card_id, payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/telegram-monitor/cards/{telegram_card_id}")
async def delete_telegram_monitor_card_api(telegram_card_id: str, confirm_past: bool = False) -> Any:
    try:
        return get_telegram_monitor_service().delete_telegram_monitor_card(telegram_card_id, confirm_past)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/telegram-monitor/cards/{telegram_card_id}/avatar/download")
async def download_telegram_monitor_card_avatar_api(telegram_card_id: str) -> Any:
    try:
        return await get_telegram_monitor_service().download_telegram_monitor_card_avatar(telegram_card_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/telegram-monitor/cards/{telegram_card_id}/avatar")
async def get_telegram_monitor_card_avatar_api(telegram_card_id: str) -> Any:
    try:
        avatar_file = get_telegram_monitor_service().get_telegram_monitor_card_avatar_file(telegram_card_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(
        str(avatar_file["path"]),
        media_type=str(avatar_file.get("media_type") or "application/octet-stream"),
        headers={"Cache-Control": "no-store"},
    )


@router.put("/telegram-monitor/cards/{telegram_card_id}/avatar")
async def upload_telegram_monitor_card_avatar_api(
    telegram_card_id: str,
    avatar: UploadFile = File(...),
) -> Any:
    try:
        return get_telegram_monitor_service().upload_telegram_monitor_card_avatar(
            telegram_card_id,
            await avatar.read(),
            avatar.content_type,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/telegram-monitor/cards/{telegram_card_id}/avatar")
async def delete_telegram_monitor_card_avatar_api(telegram_card_id: str) -> Any:
    try:
        return get_telegram_monitor_service().delete_telegram_monitor_card_avatar(telegram_card_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/telegram-monitor/logs")
async def get_telegram_monitor_logs_api(after_seq: int = Query(default=-1)) -> Any:
    return get_telegram_monitor_service().get_telegram_logs(after_seq)


@router.post("/telegram-monitor/logs/clear")
async def clear_telegram_monitor_logs_api() -> Any:
    return get_telegram_monitor_service().clear_telegram_logs()


@router.get("/telegram-monitor/log-settings")
async def get_telegram_monitor_log_settings_api() -> Any:
    return get_telegram_monitor_service().build_telegram_log_settings()


@router.post("/telegram-monitor/log-settings")
async def update_telegram_monitor_log_settings_api(payload: TelegramLogSettingsRequest) -> Any:
    return get_telegram_monitor_service().update_telegram_log_settings(payload)


@router.get("/telegram-monitor/global-keywords")
async def get_telegram_monitor_global_keywords_api() -> Any:
    return get_telegram_monitor_service().get_telegram_monitor_global_keywords()


@router.put("/telegram-monitor/global-keywords")
async def update_telegram_monitor_global_keywords_api(payload: TelegramMonitorGlobalKeywordsRequest) -> Any:
    try:
        return get_telegram_monitor_service().update_telegram_monitor_global_keywords(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/telegram-monitor/tasks")
async def list_telegram_monitor_tasks_api() -> Any:
    return get_telegram_monitor_service().build_telegram_monitor_tasks_snapshot()


@router.post("/telegram-monitor/tasks")
async def create_telegram_monitor_task_api(payload: TelegramMonitorTaskCreateRequest) -> Any:
    try:
        return await get_telegram_monitor_service().create_telegram_monitor_task(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/telegram-monitor/tasks/{telegram_monitor_task_id}")
async def update_telegram_monitor_task_api(
    telegram_monitor_task_id: str,
    payload: TelegramMonitorTaskUpdateRequest,
) -> Any:
    try:
        return await get_telegram_monitor_service().update_telegram_monitor_task(telegram_monitor_task_id, payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/telegram-monitor/tasks/{telegram_monitor_task_id}")
async def delete_telegram_monitor_task_api(telegram_monitor_task_id: str) -> Any:
    try:
        return await get_telegram_monitor_service().delete_telegram_monitor_task(telegram_monitor_task_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/telegram-monitor/task-groups")
async def create_telegram_monitor_task_group_api(payload: TelegramMonitorTaskGroupCreateRequest) -> Any:
    return get_telegram_monitor_service().create_telegram_monitor_task_group(payload)


@router.patch("/telegram-monitor/task-groups/{telegram_task_group_id}")
async def update_telegram_monitor_task_group_api(
    telegram_task_group_id: str,
    payload: TelegramMonitorTaskGroupUpdateRequest,
) -> Any:
    try:
        return get_telegram_monitor_service().update_telegram_monitor_task_group(telegram_task_group_id, payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/telegram-monitor/task-groups/{telegram_task_group_id}")
async def delete_telegram_monitor_task_group_api(telegram_task_group_id: str) -> Any:
    try:
        return get_telegram_monitor_service().delete_telegram_monitor_task_group(telegram_task_group_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/telegram-monitor/task-groups/layout")
async def save_telegram_monitor_task_group_layout_api(payload: TelegramMonitorTaskGroupLayoutRequest) -> Any:
    return get_telegram_monitor_service().save_telegram_monitor_task_group_layout(payload)


@router.get("/telegram-monitor/past")
async def telegram_past_status():
    return get_telegram_monitor_service().past.state.copy()


@router.post("/telegram-monitor/past")
async def telegram_past_start(query: PastRequest):
    try:
        return get_telegram_monitor_service().past.start(query)
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc


@router.post("/telegram-monitor/past/stop/{job}")
async def telegram_past_stop(job: str):
    return await get_telegram_monitor_service().past.stop(job)


@router.get("/telegram-monitor/past/{publisher}")
async def telegram_past_page(publisher: str, page: int = Query(1, ge=1), page_size: int = Query(50, ge=0, le=100000),
                             locate_id: str = Query("", max_length=250)):
    return get_telegram_monitor_service().past.store.page(publisher, page, page_size, locate_id)


def _telegram_past_delete(publisher, chat_id=None, message_id=None):
    past = get_telegram_monitor_service().past
    try:
        past.guard(publisher)
    except ValueError as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    return {"deleted": past.store.delete(publisher, chat_id, message_id)}


@router.delete("/telegram-monitor/past/{publisher}")
async def telegram_past_clear(publisher: str):
    return _telegram_past_delete(publisher)


@router.delete("/telegram-monitor/past/{publisher}/{chat_id}/{message_id}")
async def telegram_past_delete(publisher: str, chat_id: int, message_id: int):
    return _telegram_past_delete(publisher, chat_id, message_id)


@router.get("/telegram-monitor/chat-records")
def list_telegram_monitor_chat_records_api(
    telegramAccountId: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=0, le=100000),
    object_key: str = Query(default=""),
    locate_id: str = Query("", max_length=250),
) -> Any:
    return get_telegram_monitor_service().list_telegram_monitor_chat_records(
        telegram_account_id=telegramAccountId,
        page=page,
        page_size=page_size,
        object_key=object_key,
        locate_id=locate_id,
    )


@router.get("/telegram-monitor/chat-record-settings")
def get_telegram_monitor_chat_record_settings_api() -> Any:
    return get_telegram_monitor_service().get_telegram_monitor_chat_record_settings()


@router.put("/telegram-monitor/chat-record-settings")
def update_telegram_monitor_chat_record_settings_api(
    payload: TelegramMonitorChatRecordSettingsRequest,
) -> Any:
    return get_telegram_monitor_service().update_telegram_monitor_chat_record_settings(payload)


@router.delete("/telegram-monitor/chat-records")
def clear_telegram_monitor_chat_records_api() -> Any:
    return get_telegram_monitor_service().clear_telegram_monitor_chat_records()


@router.post("/telegram-monitor/chat-records/delete-by-object")
def delete_telegram_monitor_chat_records_by_object_api(
    payload: TelegramMonitorChatRecordObjectDeleteRequest,
) -> Any:
    return get_telegram_monitor_service().delete_telegram_monitor_chat_records_by_object(payload)


@router.get("/telegram-monitor/chat-records/{telegram_record_id}/file")
def get_telegram_monitor_chat_record_file_api(
    telegram_record_id: str,
    purpose: str = Query(default=""),
) -> Any:
    try:
        file_info = get_telegram_monitor_service().get_telegram_monitor_chat_record_file(telegram_record_id, purpose=purpose)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(
        str(file_info["path"]),
        media_type=str(file_info.get("media_type") or "application/octet-stream"),
        headers={"Cache-Control": "no-store"},
    )


@router.post("/telegram-monitor/chat-records/{telegram_record_id}/file/open-folder")
def open_telegram_monitor_chat_record_file_folder_api(telegram_record_id: str) -> Any:
    try:
        return get_telegram_monitor_service().open_telegram_monitor_chat_record_file_folder(telegram_record_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/telegram-monitor/chat-records/{telegram_record_id}")
def delete_telegram_monitor_chat_record_api(telegram_record_id: str) -> Any:
    return get_telegram_monitor_service().delete_telegram_monitor_chat_record(telegram_record_id)


@router.get("/telegram-monitor/events")
async def list_telegram_monitor_events_api(
    telegramMonitorTaskId: str = Query(default=""),
    limit: int = Query(default=200),
) -> Any:
    return {
        "status": "ok",
        "events": get_telegram_monitor_service().list_telegram_monitor_events(
            telegram_monitor_task_id=telegramMonitorTaskId,
            limit=limit,
        ),
    }
