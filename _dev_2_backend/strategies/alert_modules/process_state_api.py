"""Object and state options for process-state alerts."""

from fastapi import APIRouter
from main_app.state import ACTIVE_TASKS, TRADING_TERMINAL_STATUSES
from strategies.alert_modules.process_state_catalog import possible_process_states, process_scope

router = APIRouter()


@router.get("/alerts/process-state/targets")
async def process_state_targets():
    result = []
    for task_id, task in list(ACTIVE_TASKS.items()):
        if task.get("status") in TRADING_TERMINAL_STATUSES:
            continue
        states = possible_process_states(task)
        if not states or task.get("_deleted"):
            continue
        params = task.get("params") or {}
        alias_key = "planAlias" if process_scope(task) == "PLAN" else "taskAlias"
        result.append({
            "id": task_id, "scope": process_scope(task),
            "strategyName": task["strategy_name"], "status": task.get("status"),
            "states": states,
            "alias": params.get(alias_key) or task.get(alias_key) or "",
        })
    return result
