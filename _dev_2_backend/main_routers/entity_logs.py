"""On-demand task and plan log snapshots."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Path
from starlette.concurrency import run_in_threadpool

from exchanges.utils import LogManager
from discord_monitor.discord_monitor_log import discord_monitor_log_manager
from discord_monitor.discord_monitor_paths import DISCORD_MONITOR_LOG_PATH
from main_app import state
from main_app.rotating_json_logs import RotatingJsonLogs
from main_modules.module_entity_logs import build_entity_log_snapshot, build_monitor_log_snapshot
from telegram_monitor.telegram_monitor_log import telegram_monitor_log_manager
from telegram_monitor.telegram_monitor_paths import TELEGRAM_MONITOR_LOG_PATH
from twitter_monitor.twitter_monitor_log import twitter_monitor_log_manager
from twitter_monitor.twitter_monitor_paths import TWITTER_MONITOR_LOG_PATH

router = APIRouter()
MONITOR_LOGS = {
    "twitter": ("TWITTER-TASK", twitter_monitor_log_manager.get_twitter_logs, TWITTER_MONITOR_LOG_PATH),
    "telegram": ("TG-TASK", telegram_monitor_log_manager.get_telegram_logs, TELEGRAM_MONITOR_LOG_PATH),
    "discord": ("DISCORD-TASK", discord_monitor_log_manager.get_discord_logs, DISCORD_MONITOR_LOG_PATH),
}


@router.get("/system/entity-logs/{kind}/{record_id}")
async def get_entity_logs(
    kind: Literal["task", "plan", "twitter", "telegram", "discord"],
    record_id: str = Path(min_length=1, max_length=128),
    recent: bool = False,
):
    try:
        if kind in MONITOR_LOGS:
            prefix, get_logs, path = MONITOR_LOGS[kind]
            task_id = record_id.upper() if kind == "discord" else record_id.lower()
            return await run_in_threadpool(
                build_monitor_log_snapshot, f"{prefix}-{task_id}", get_logs,
                RotatingJsonLogs(path), recent,
            )
        tasks = {key: {"parent_id": task.get("parent_id")} for key, task in state.ACTIVE_TASKS.items()}
        return await run_in_threadpool(build_entity_log_snapshot, kind, record_id, tasks, LogManager.instance())
    except (OSError, ValueError):
        raise HTTPException(status_code=500, detail={"code": "ENTITY_LOG_DOWNLOAD_FAILED"}) from None
