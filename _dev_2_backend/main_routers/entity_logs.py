"""On-demand task and plan log snapshots."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Path
from starlette.concurrency import run_in_threadpool

from exchanges.utils import LogManager
from main_app import state
from main_modules.module_entity_logs import build_entity_log_snapshot

router = APIRouter()


@router.get("/system/entity-logs/{kind}/{record_id}")
async def get_entity_logs(kind: Literal["task", "plan"], record_id: str = Path(min_length=1, max_length=128)):
    tasks = {key: {"parent_id": task.get("parent_id")} for key, task in state.ACTIVE_TASKS.items()}
    try:
        return await run_in_threadpool(build_entity_log_snapshot, kind, record_id, tasks, LogManager.instance())
    except (OSError, ValueError):
        raise HTTPException(status_code=500, detail={"code": "ENTITY_LOG_DOWNLOAD_FAILED"}) from None
