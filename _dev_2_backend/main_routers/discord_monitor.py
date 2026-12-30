"""Main backend routes for the Discord monitor."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from discord_monitor.discord_monitor_models import (
    DiscordAccountCreateRequest,
    DiscordAccountLayoutRequest,
    DiscordAccountUpdateRequest,
    DiscordLogSettingsRequest,
    DiscordMonitorCardCreateRequest,
    DiscordMonitorCardUpdateRequest,
    DiscordMonitorChatRecordObjectDeleteRequest,
    DiscordMonitorChatRecordSettingsRequest,
    DiscordMonitorGlobalKeywordsRequest,
    DiscordMonitorTaskCreateRequest,
    DiscordMonitorTaskGroupCreateRequest,
    DiscordMonitorTaskGroupLayoutRequest,
    DiscordMonitorTaskGroupUpdateRequest,
    DiscordMonitorTaskUpdateRequest,
)


def _raise_service_error(exc: Exception) -> None:
    if isinstance(exc, KeyError):
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if isinstance(exc, ValueError):
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    raise exc


router = APIRouter()
_service = None


def get_discord_monitor_service():
    global _service
    if _service is None:
        from discord_monitor.discord_monitor_service import discord_monitor_service

        _service = discord_monitor_service
    return _service


async def restore_runtime() -> None:
    from discord_monitor.discord_monitor_store import discord_monitor_store

    if discord_monitor_store.get_discord_service_state()["runtime_enabled"]:
        await get_discord_monitor_service().start_discord_runtime(restore_enabled=True)


async def shutdown_runtime() -> None:
    if _service is not None:
        await _service.stop_discord_runtime(persist_disabled=False)


@router.get("/discord-monitor/runtime")
async def get_discord_monitor_runtime_api() -> Any:
    if _service is not None:
        return await _service.build_discord_runtime_summary()
    from discord_monitor.discord_monitor_store import discord_monitor_store

    return {
        "status": "stopped", "running": False, "accounts": [],
        "service_state": discord_monitor_store.get_discord_service_state(),
    }


@router.post("/discord-monitor/runtime/start")
async def start_discord_monitor_runtime_api() -> Any:
    return await get_discord_monitor_service().start_discord_runtime()


@router.post("/discord-monitor/runtime/stop")
async def stop_discord_monitor_runtime_api() -> Any:
    return await get_discord_monitor_service().stop_discord_runtime()


@router.post("/discord-monitor/runtime/reload")
async def reload_discord_monitor_runtime_api() -> Any:
    return await get_discord_monitor_service().reload_discord_runtime()


@router.get("/discord-monitor/accounts")
async def list_discord_monitor_accounts_api() -> Any:
    return get_discord_monitor_service().build_discord_accounts_snapshot()


@router.post("/discord-monitor/accounts")
async def create_discord_monitor_account_api(payload: DiscordAccountCreateRequest) -> Any:
    try:
        return await get_discord_monitor_service().create_discord_account(payload)
    except Exception as exc:
        _raise_service_error(exc)


@router.patch("/discord-monitor/accounts/{discord_account_id}")
async def update_discord_monitor_account_api(discord_account_id: str, payload: DiscordAccountUpdateRequest) -> Any:
    try:
        return await get_discord_monitor_service().update_discord_account(discord_account_id, payload)
    except Exception as exc:
        _raise_service_error(exc)


@router.delete("/discord-monitor/accounts/{discord_account_id}")
async def delete_discord_monitor_account_api(discord_account_id: str) -> Any:
    try:
        return await get_discord_monitor_service().delete_discord_account(discord_account_id)
    except Exception as exc:
        _raise_service_error(exc)


@router.put("/discord-monitor/accounts/layout")
async def save_discord_monitor_account_layout_api(payload: DiscordAccountLayoutRequest) -> Any:
    return get_discord_monitor_service().save_discord_account_layout(payload)


@router.get("/discord-monitor/capture/guilds")
async def list_discord_capture_guilds_api(discordAccountId: str = Query(default="")) -> Any:
    try:
        return await get_discord_monitor_service().list_discord_capture_guilds(discordAccountId)
    except Exception as exc:
        _raise_service_error(exc)


@router.get("/discord-monitor/capture/channels")
async def list_discord_capture_channels_api(
    discordAccountId: str = Query(default=""),
    guildId: str = Query(default=""),
) -> Any:
    try:
        return await get_discord_monitor_service().list_discord_capture_channels(discordAccountId, guildId)
    except Exception as exc:
        _raise_service_error(exc)


@router.get("/discord-monitor/capture/members")
async def list_discord_capture_members_api(
    discordAccountId: str = Query(default=""),
    guildId: str = Query(default=""),
) -> Any:
    try:
        return await get_discord_monitor_service().list_discord_capture_members(discordAccountId, guildId)
    except Exception as exc:
        _raise_service_error(exc)


@router.get("/discord-monitor/cards")
async def list_discord_monitor_cards_api() -> Any:
    return get_discord_monitor_service().list_discord_monitor_cards()


@router.post("/discord-monitor/cards")
async def create_discord_monitor_card_api(payload: DiscordMonitorCardCreateRequest) -> Any:
    try:
        return await get_discord_monitor_service().create_discord_monitor_card(payload)
    except Exception as exc:
        _raise_service_error(exc)


@router.patch("/discord-monitor/cards/{discord_card_id}")
async def update_discord_monitor_card_api(discord_card_id: str, payload: DiscordMonitorCardUpdateRequest) -> Any:
    try:
        return get_discord_monitor_service().update_discord_monitor_card(discord_card_id, payload)
    except Exception as exc:
        _raise_service_error(exc)


@router.delete("/discord-monitor/cards/{discord_card_id}")
async def delete_discord_monitor_card_api(discord_card_id: str) -> Any:
    try:
        return get_discord_monitor_service().delete_discord_monitor_card(discord_card_id)
    except Exception as exc:
        _raise_service_error(exc)


@router.post("/discord-monitor/cards/{discord_card_id}/avatar/download")
async def download_discord_monitor_card_avatar_api(discord_card_id: str) -> Any:
    try:
        return await get_discord_monitor_service().download_discord_monitor_card_avatar(discord_card_id)
    except Exception as exc:
        _raise_service_error(exc)


@router.get("/discord-monitor/cards/{discord_card_id}/avatar")
async def get_discord_monitor_card_avatar_api(discord_card_id: str) -> Any:
    try:
        file_info = get_discord_monitor_service().get_discord_monitor_card_avatar_file(discord_card_id)
    except Exception as exc:
        _raise_service_error(exc)
    return FileResponse(
        str(file_info["path"]),
        media_type=str(file_info.get("media_type") or "application/octet-stream"),
        headers={"Cache-Control": "no-store"},
    )


@router.put("/discord-monitor/cards/{discord_card_id}/avatar")
async def upload_discord_monitor_card_avatar_api(discord_card_id: str, avatar: UploadFile = File(...)) -> Any:
    try:
        return get_discord_monitor_service().upload_discord_monitor_card_avatar(
            discord_card_id,
            await avatar.read(),
            avatar.content_type,
        )
    except Exception as exc:
        _raise_service_error(exc)


@router.delete("/discord-monitor/cards/{discord_card_id}/avatar")
async def delete_discord_monitor_card_avatar_api(discord_card_id: str) -> Any:
    try:
        return get_discord_monitor_service().delete_discord_monitor_card_avatar(discord_card_id)
    except Exception as exc:
        _raise_service_error(exc)


@router.get("/discord-monitor/logs")
async def get_discord_monitor_logs_api(after_seq: int = Query(default=-1)) -> Any:
    return get_discord_monitor_service().get_discord_logs(after_seq)


@router.post("/discord-monitor/logs/clear")
async def clear_discord_monitor_logs_api() -> Any:
    return get_discord_monitor_service().clear_discord_logs()


@router.get("/discord-monitor/log-settings")
async def get_discord_monitor_log_settings_api() -> Any:
    return get_discord_monitor_service().build_discord_log_settings()


@router.post("/discord-monitor/log-settings")
async def update_discord_monitor_log_settings_api(payload: DiscordLogSettingsRequest) -> Any:
    return get_discord_monitor_service().update_discord_log_settings(payload)


@router.get("/discord-monitor/global-keywords")
async def get_discord_monitor_global_keywords_api() -> Any:
    return get_discord_monitor_service().get_discord_monitor_global_keywords()


@router.put("/discord-monitor/global-keywords")
async def update_discord_monitor_global_keywords_api(payload: DiscordMonitorGlobalKeywordsRequest) -> Any:
    try:
        return get_discord_monitor_service().update_discord_monitor_global_keywords(payload)
    except ValueError as exc:
        _raise_service_error(exc)


@router.get("/discord-monitor/tasks")
async def list_discord_monitor_tasks_api() -> Any:
    return get_discord_monitor_service().build_discord_monitor_tasks_snapshot()


@router.post("/discord-monitor/tasks")
async def create_discord_monitor_task_api(payload: DiscordMonitorTaskCreateRequest) -> Any:
    try:
        return await get_discord_monitor_service().create_discord_monitor_task(payload)
    except Exception as exc:
        _raise_service_error(exc)


@router.patch("/discord-monitor/tasks/{discord_monitor_task_id}")
async def update_discord_monitor_task_api(discord_monitor_task_id: str, payload: DiscordMonitorTaskUpdateRequest) -> Any:
    try:
        return await get_discord_monitor_service().update_discord_monitor_task(discord_monitor_task_id, payload)
    except Exception as exc:
        _raise_service_error(exc)


@router.delete("/discord-monitor/tasks/{discord_monitor_task_id}")
async def delete_discord_monitor_task_api(discord_monitor_task_id: str) -> Any:
    try:
        return await get_discord_monitor_service().delete_discord_monitor_task(discord_monitor_task_id)
    except Exception as exc:
        _raise_service_error(exc)


@router.post("/discord-monitor/task-groups")
async def create_discord_monitor_task_group_api(payload: DiscordMonitorTaskGroupCreateRequest) -> Any:
    return get_discord_monitor_service().create_discord_monitor_task_group(payload)


@router.patch("/discord-monitor/task-groups/{discord_task_group_id}")
async def update_discord_monitor_task_group_api(
    discord_task_group_id: str,
    payload: DiscordMonitorTaskGroupUpdateRequest,
) -> Any:
    try:
        return get_discord_monitor_service().update_discord_monitor_task_group(discord_task_group_id, payload)
    except Exception as exc:
        _raise_service_error(exc)


@router.delete("/discord-monitor/task-groups/{discord_task_group_id}")
async def delete_discord_monitor_task_group_api(discord_task_group_id: str) -> Any:
    try:
        return get_discord_monitor_service().delete_discord_monitor_task_group(discord_task_group_id)
    except Exception as exc:
        _raise_service_error(exc)


@router.put("/discord-monitor/task-groups/layout")
async def save_discord_monitor_task_group_layout_api(payload: DiscordMonitorTaskGroupLayoutRequest) -> Any:
    return get_discord_monitor_service().save_discord_monitor_task_group_layout(payload)


@router.get("/discord-monitor/chat-records")
def list_discord_monitor_chat_records_api(
    discordAccountId: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=0, le=100000),
) -> Any:
    return get_discord_monitor_service().list_discord_monitor_chat_records(discordAccountId, page, page_size)


@router.get("/discord-monitor/chat-record-settings")
def get_discord_monitor_chat_record_settings_api() -> Any:
    return get_discord_monitor_service().get_discord_monitor_chat_record_settings()


@router.put("/discord-monitor/chat-record-settings")
def update_discord_monitor_chat_record_settings_api(payload: DiscordMonitorChatRecordSettingsRequest) -> Any:
    return get_discord_monitor_service().update_discord_monitor_chat_record_settings(payload)


@router.delete("/discord-monitor/chat-records")
def clear_discord_monitor_chat_records_api() -> Any:
    return get_discord_monitor_service().clear_discord_monitor_chat_records()


@router.post("/discord-monitor/chat-records/delete-by-object")
def delete_discord_monitor_chat_records_by_object_api(payload: DiscordMonitorChatRecordObjectDeleteRequest) -> Any:
    return get_discord_monitor_service().delete_discord_monitor_chat_records_by_object(payload)


@router.get("/discord-monitor/chat-records/{discord_record_id}/file")
def get_discord_monitor_chat_record_file_api(
    discord_record_id: str,
    purpose: str = Query(default=""),
    attachmentIndex: int = Query(default=0, ge=0),
) -> Any:
    try:
        file_info = get_discord_monitor_service().get_discord_monitor_chat_record_file(
            discord_record_id,
            purpose,
            attachment_index=attachmentIndex,
        )
    except Exception as exc:
        _raise_service_error(exc)
    return FileResponse(
        str(file_info["path"]),
        media_type=str(file_info.get("media_type") or "application/octet-stream"),
        headers={"Cache-Control": "no-store"},
    )


@router.delete("/discord-monitor/chat-records/{discord_record_id}")
def delete_discord_monitor_chat_record_api(discord_record_id: str) -> Any:
    return get_discord_monitor_service().delete_discord_monitor_chat_record(discord_record_id)


@router.get("/discord-monitor/events")
async def list_discord_monitor_events_api(
    discordMonitorTaskId: str = Query(default=""),
    limit: int = Query(default=200),
) -> Any:
    return {
        "status": "ok",
        "events": get_discord_monitor_service().list_discord_monitor_events(discordMonitorTaskId, limit),
    }
