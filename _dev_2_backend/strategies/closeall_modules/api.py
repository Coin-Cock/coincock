"""清仓确认与更新只接受有效的等待确认状态。"""

from main_app.log_text import log_message
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StrictInt

from strategies.closeall import refresh, log

router = APIRouter()


class ConfirmRequest(BaseModel):
    revision: StrictInt


def waiting(task_id):
    from main_modules.module_task import ACTIVE_TASKS, CANCELLATION_EVENTS
    task = ACTIVE_TASKS.get(task_id)
    event = CANCELLATION_EVENTS.get(task_id)
    if not task or task.get("strategy_name") != "closeall":
        raise HTTPException(404, detail={"code": "invalid_task"})
    state = task.get("closeall_state", {})
    if (not event or event.is_set() or task.get("status") != "PAUSED"
            or not state.get("awaitingConfirmation") or state.get("confirmed") or state.get("busy")):
        raise HTTPException(409, detail={"code": "not_ready"})
    return task, state, event


@router.post("/tasks/{task_id}/closeall/update")
async def update_snapshot(task_id: str):
    task, state, event = waiting(task_id)
    try:
        await refresh(task, event)
    except Exception as exc:
        log(task_id, log_message('strategies_closeall_modules_api.update_snapshot_01', f"{exc}"))
        raise HTTPException(409, detail={"code": "scan_failed"}) from None
    return {"closeall_state": state, "status": task["status"]}


@router.post("/tasks/{task_id}/closeall/confirm")
async def confirm_snapshot(task_id: str, payload: ConfirmRequest):
    task, state, event = waiting(task_id)
    if state.get("scanError") or payload.revision != state["revision"]:
        raise HTTPException(409, detail={"code": "not_ready"})
    state["confirmed"] = True
    state["awaitingConfirmation"] = False
    task["status"] = "RUNNING"
    return {"closeall_state": state, "status": task["status"]}
