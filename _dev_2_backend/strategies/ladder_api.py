"""分段委托预测市场规则与提前完成控制。"""

from fastapi import APIRouter, HTTPException
from uuid import uuid4
from datetime import datetime, timezone
from strategies.builtin_activation_control import has_builtin_activation_runtime
from strategies.ladder import prepare_market_rules
from strategies.market_rules import begin_task_market_rules, end_task_market_rules

router = APIRouter()


@router.post("/ladder/market-rules")
async def market_rules(params: dict):
    if params.get("marketType") != "PM":
        raise HTTPException(status_code=400, detail={"code": "invalid_market"})
    task = {}
    rule_request_id = f"ladder-rules-{uuid4().hex}"
    token = begin_task_market_rules(rule_request_id, "ladder")
    try:
        await prepare_market_rules(rule_request_id, task, params)
        return {"rules": task["market_rules"]}
    except Exception:
        raise HTTPException(status_code=503, detail={"code": "rules_unavailable"})
    finally:
        end_task_market_rules(token)


@router.post("/tasks/{task_id}/ladder/finalize")
async def finalize(task_id: str):
    from main_modules.module_task import ACTIVE_TASKS, CANCELLATION_EVENTS
    task = ACTIVE_TASKS.get(task_id)
    if not task or task.get("strategy_name") != "ladder":
        raise HTTPException(status_code=404, detail={"code": "invalid_task"})
    if task.get("status") not in {"WAITING", "RUNNING"}:
        raise HTTPException(status_code=409, detail={"code": "not_ready"})
    event = CANCELLATION_EVENTS.get(task_id)
    if event is None or event.is_set():
        raise HTTPException(status_code=409, detail={"code": "not_ready"})
    task["_ladder_finish_requested"] = True
    if not has_builtin_activation_runtime(task_id):
        task["status"] = "COMPLETED"
        task["end_time"] = datetime.now(timezone.utc).isoformat()
        event.set()
    else:
        task["status"] = "SETTLING"
    return {"status": task["status"]}
