"""CPM spot cost eligibility and configuration checks."""

import math
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from exchanges.core.symbol_input import normalize_symbol_base
from main_modules import module_position
from main_modules.task_stop_reason import StopSource, request_task_stop

router = APIRouter()
TERMINAL_STATUSES = {"CANCELLED", "FAILED", "COMPLETED", "PARTIAL"}
MISSING_COST_CODE = "CPM_SPOT_AVG_REQUIRED"


def requires_spot_cost(parent_task, trigger_type=None):
    params = parent_task.get("params") or {}
    return (
        parent_task.get("strategy_name") == "plan_both_CPM"
        and str(params.get("cpmMode") or "CLOSE").upper() != "OPEN"
        and str(trigger_type or params.get("cpmTriggerType") or "PNL").upper() == "PNL"
    )


def spot_identity(parent_task, child_params):
    parent_params = parent_task.get("params") or {}
    exchange = str(child_params.get("exchange") or parent_params.get("exchange") or "").strip().lower()
    account = str(child_params.get("account") or parent_params.get("account") or "").strip()
    symbol = str(child_params.get("symbol") or "").strip().upper()
    quote = str(child_params.get("quoteCurrency") or child_params.get("quote_currency") or "").strip().upper()
    base = normalize_symbol_base(symbol)
    if "/" in symbol or "_" in symbol:
        separator = "/" if "/" in symbol else "_"
        quote = symbol.split(separator, 1)[1].split(":", 1)[0]
    else:
        for suffix in dict.fromkeys([quote, "FDUSD", "USDT", "USDC", "USDH", "BUSD"]):
            if suffix and symbol.endswith(suffix) and len(symbol) > len(suffix):
                base = symbol[:-len(suffix)]
                quote = suffix
                break
    return exchange, account, base, quote


def saved_spot_cost(exchange, account, base):
    value = module_position.get_saved_spot_avg_price(exchange, account, base)
    return value if value is not None and math.isfinite(float(value)) and float(value) > 0 else None


def missing_child_cost(parent_task, child_params, *, trigger_type=None, task_id=None):
    if not requires_spot_cost(parent_task, trigger_type) or child_params.get("strategy_name") == "alert":
        return None
    if str(child_params.get("marketType") or child_params.get("market_type") or "").upper() != "SPOT":
        return None
    exchange, account, base, quote = spot_identity(parent_task, child_params)
    if saved_spot_cost(exchange, account, base) is not None:
        return None
    return {"task_id": task_id, "exchange": exchange, "account": account, "base": base, "quote": quote}


def reject_missing_cost(items):
    if items:
        raise HTTPException(409, detail={"code": MISSING_COST_CODE, "items": items})


def validate_child_configuration(*, parent_task, child_params):
    missing = missing_child_cost(parent_task, child_params)
    reject_missing_cost([missing] if missing else [])


def invalid_children(parent_task, tasks_db, *, trigger_type="PNL"):
    result = []
    for task_id, child in list(tasks_db.items()):
        if child.get("parent_id") != parent_task.get("task_id") or child.get("status") in TERMINAL_STATUSES:
            continue
        params = {**(child.get("params") or {}), "strategy_name": child.get("strategy_name")}
        missing = missing_child_cost(parent_task, params, trigger_type=trigger_type, task_id=task_id)
        if missing:
            result.append(missing)
    return result


def validate_params_update(parent_task, tasks_db, payload):
    trigger_type = getattr(payload, "cpm_trigger_type", None)
    if requires_spot_cost(parent_task, trigger_type):
        if trigger_type is not None:
            reject_missing_cost(invalid_children(parent_task, tasks_db, trigger_type=trigger_type))
        for update in getattr(payload, "child_updates", None) or []:
            if not isinstance(update, dict):
                continue
            child = tasks_db.get(str(update.get("task_id") or ""), {})
            params = {**(child.get("params") or {}), **(update.get("params") or {})}
            params.setdefault("strategy_name", child.get("strategy_name"))
            missing = missing_child_cost(parent_task, params, trigger_type=trigger_type)
            reject_missing_cost([missing] if missing else [])


class SpotCostCheckRequest(BaseModel):
    strategy_config: dict | None = None
    confirmed_task_ids: list[str] | None = None


@router.post("/plans/{plan_id}/cpm/spot-cost-check")
async def check_spot_cost(plan_id: str, payload: SpotCostCheckRequest):
    from main_modules import module_plan, module_task
    from plans.PlanTray import apply_tray_updates, export_plan_trays_to_plan_state

    parent = module_plan.ACTIVE_TASKS.get(plan_id)
    if not parent or parent.get("strategy_name") != "plan_both_CPM":
        raise HTTPException(404, detail={"code": "CPM_PLAN_NOT_FOUND"})
    if parent.get("status") in TERMINAL_STATUSES:
        raise HTTPException(409, detail={"code": "CPM_PLAN_TERMINAL"})
    if payload.strategy_config is not None:
        missing = missing_child_cost(parent, payload.strategy_config)
        return {"items": [missing] if missing else []}

    items = invalid_children(parent, module_plan.ACTIVE_TASKS)
    if payload.confirmed_task_ids is None:
        return {"items": items}
    confirmed = set(payload.confirmed_task_ids)
    reject_missing_cost([item for item in items if item["task_id"] not in confirmed])
    cancelled_ids = []
    task_statuses = {}
    for item in items:
        task_id = item["task_id"]
        child = module_plan.ACTIVE_TASKS[task_id]
        if child.get("_draft_child") and not child.get("start_time"):
            request_task_stop(child, None, StopSource.PLAN)
            child["status"] = "CANCELLED"
            child["end_time"] = datetime.now(timezone.utc).isoformat()
        else:
            await module_task.cancel_task_api(task_id, source=StopSource.PLAN)
        if child.get("status") not in TERMINAL_STATUSES:
            reject_missing_cost([item])
        task_statuses[task_id] = child["status"]
        if child["status"] in {"COMPLETED", "PARTIAL"}:
            continue
        params = child.get("params") or {}
        apply_tray_updates(module_plan.ACTIVE_TASKS, plan_id, [{
            "o": "d", "s": params.get("_si"), "i": params.get("_ti"), "k": params.get("_tk"),
        }])
        cancelled_ids.append(task_id)
    export_plan_trays_to_plan_state(module_plan.ACTIVE_TASKS, plan_id)
    return {"items": [], "cancelled_task_ids": cancelled_ids, "task_statuses": task_statuses}
