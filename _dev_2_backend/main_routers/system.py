"""System, health, logging and restart endpoints."""

from main_app.log_text import log_message
import asyncio
import os
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from typing import Literal

from exchanges.utils import LogManager
from main_app import lifecycle, lifecycle_audit, state
from main_app import power
from main_app.software_update import info as software_update_info
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_app.schemas import StandardRestartLogsAckRequest
from main_app.two_step_verification import require_two_step
from main_app.version_release_notes import parse_release_blocks
from main_routers.entity_logs import router as entity_logs_router
from main_modules import (
    module_hyperliquid_hip3,
    module_market,
    module_restart_log_ack,
    module_system_log_settings,
)


router = APIRouter()
router.include_router(entity_logs_router)
BACKEND_DIRECTORY = Path(__file__).resolve().parents[1]
VERSION_INFO_PATH = BACKEND_DIRECTORY.parent / "version"
VERSION_RELEASE_INFO_PATH = Path(os.environ.get("COINCOCK_VERSION_RELEASE_FILE", BACKEND_DIRECTORY / "version_release"))


def read_current_version_text():
    if not VERSION_INFO_PATH.is_file():
        return ""
    lines = VERSION_INFO_PATH.read_text(encoding="utf-8").splitlines()
    return lines[0].strip() if lines else ""


def read_version_release_blocks(content_version=None, include_latest_content=False):
    return parse_release_blocks(
        VERSION_RELEASE_INFO_PATH.read_text(encoding="utf-8-sig"),
        content_version=content_version,
        include_latest_content=include_latest_content,
    )


def read_version_info_payload():
    release_blocks = read_version_release_blocks(include_latest_content=True)
    return {
        "version_text": release_blocks[0]["version"] if release_blocks else "",
        "current_version_text": read_current_version_text(),
        "release_blocks": release_blocks,
    }


@router.get("/")
def read_root():
    return module_market.read_root(
        system_shutdown_flag=state.get_system_shutdown_flag(),
        boot_session_id=state.BOOT_SESSION_ID,
    )


@router.get("/system/health")
def system_health():
    return module_market.read_root(
        system_shutdown_flag=state.get_system_shutdown_flag(),
        boot_session_id=state.BOOT_SESSION_ID,
    )


def standard_restart_waiting():
    task = state.get_standard_restart_task()
    return (
        power.power_state == "on"
        and not state.get_system_shutdown_flag()
        and task is not None
        and not task.done()
        and not task.cancelling()
    )


@router.get("/system/power")
async def get_system_power(after_seq: int | None = None, stream_id: str | None = None):
    payload = power.status()
    payload["standard_restart_waiting"] = standard_restart_waiting()
    if power.power_state == "updating":
        payload["update_progress"] = software_update_info()["progress"]
    if after_seq is not None and power.power_state in {"off", "error"} and module_system_log_settings.is_transport_enabled():
        payload.update(LogManager.instance().get_logs(after_seq, stream_id=stream_id))
    return payload


@router.post("/system/power/off")
async def power_off(request: Request):
    require_two_step(request)
    if not power.start_power_off():
        raise HTTPException(status_code=409, detail={"code": "POWER_TRANSITION_BUSY"})
    return power.status()


@router.post("/system/power/on")
async def power_on():
    if not power.start_power_on():
        raise HTTPException(status_code=409, detail={"code": "POWER_TRANSITION_BUSY"})
    return power.status()


@router.get("/system/version-info")
def get_system_version_info():
    return read_version_info_payload()


@router.get("/system/version-release-block")
def get_system_version_release_block(version: str):
    for block in read_version_release_blocks(content_version=version):
        if block["version"] == version:
            return block

    raise HTTPException(status_code=404, detail={"code": "VERSION_RELEASE_BLOCK_NOT_FOUND"})


@router.get("/accounts")
async def get_accounts():
    return await module_market.get_accounts()


@router.get("/system/logs")
async def get_system_logs(after_seq: int = -1, stream_id: str | None = None):
    """Fetch incremental logs."""
    if not module_system_log_settings.is_transport_enabled():
        return {
            "items": [],
            "max_seq": module_system_log_settings.build_response(LogManager.instance()).get("max_seq", 0),
        }
    return LogManager.instance().get_logs(after_seq, stream_id=stream_id)


@router.post("/system/logs/clear")
async def clear_system_logs():
    """Clear all logs."""
    LogManager.instance().clear_logs()
    return {"status": "success", "message": fi18n("ui.backend.text.system_logs_cleared")}


@router.get("/system/lifecycle/logs")
def get_lifecycle_logs(after_seq: int = -1):
    return lifecycle_audit.read_logs(after_seq)


@router.post("/system/restart/standard/logs_ack")
async def ack_standard_restart_logs(payload: StandardRestartLogsAckRequest):
    return module_restart_log_ack.ack(payload.received_seq)


@router.post("/system/restart")
async def restart_service_api(request: Request):
    if not standard_restart_waiting():
        raise HTTPException(status_code=409, detail={"code": "STANDARD_RESTART_NOT_WAITING"})
    require_two_step(request)
    lifecycle.abort_standard_restart_for_instant_restart()
    print(log_message('main_routers_system.restart_service_api_01'))
    asyncio.create_task(lifecycle.instant_kill(reason="fuse_button"))
    return {"status": "success", "message": fi18n("ui.backend.text.restart_instant_submitted")}


@router.post("/system/restart/standard")
async def restart_service_standard_api(
    request: Request, source: Literal["button", "debug_enabled"] = "button",
):
    if power.power_state == "off":
        power.start_power_on()
        return power.status()
    if state.get_system_shutdown_flag():
        raise HTTPException(status_code=409, detail={"code": "SYSTEM_RESTART_IN_PROGRESS"})
    require_two_step(request)
    started = lifecycle.start_standard_restart(
        f"standard_{source}", getattr(request.app.state, "request_service_shutdown", None),
    )
    if started:
        return {
            "status": "success",
            "message": fi18n("ui.backend.text.restart_standard_started"),
            "wait_for_frontend_log_ack": module_restart_log_ack.should_wait_for_frontend_log_ack(),
        }
    return {
        "status": "success",
        "message": fi18n("ui.backend.text.restart_standard_waiting"),
        "wait_for_frontend_log_ack": module_restart_log_ack.should_wait_for_frontend_log_ack(),
    }


@router.post("/system/cleanup_finished")
async def manual_cleanup_api():
    return await lifecycle.manual_cleanup_api()


@router.get("/hyperliquid/hip3-markets")
async def get_hyperliquid_hip3_markets():
    return module_hyperliquid_hip3.get_catalog()


@router.post("/hyperliquid/hip3-markets/refresh")
async def refresh_hyperliquid_hip3_markets():
    return await module_hyperliquid_hip3.refresh_catalog()
