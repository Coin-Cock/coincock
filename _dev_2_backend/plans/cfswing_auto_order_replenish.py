import asyncio
from dataclasses import dataclass
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from exchanges.utils import dlog
from main_app.log_text import log_message

from plans.cfswing_slot_merge import is_slot_merging
from plans.PlanTray import (
    TRAY_FILLED_FLAG_KEY,
    TRAY_KIND_CF01_BE,
    TRAY_KIND_CF01_TP,
    TRAY_KIND_CF02_BE,
    TRAY_KIND_CF02_SL,
    TRAY_KIND_CF02_TP,
    TRAY_PLAN_STATE_KEY,
)
from plans.terminal_control import is_plan_stopping


router = APIRouter()
_pending = {}
_order_type_labels = {"tp": "TP", "sl": "SL", "break_even": "BE"}
_auto_order_trays = {
    "plan_both_CFswing01": {
        "tp": (1, TRAY_KIND_CF01_TP),
        "break_even": (2, TRAY_KIND_CF01_BE),
    },
    "plan_both_CFswing02": {
        "sl": (1, TRAY_KIND_CF02_SL),
        "tp": (2, TRAY_KIND_CF02_TP),
        "break_even": (3, TRAY_KIND_CF02_BE),
    },
}


class AutoOrderReplenishRequest(BaseModel):
    strategy: Literal["sl", "tp", "break_even"]
    slot_index: int = Field(ge=0)
    tray_revision: str | None


@dataclass
class PendingReplenishment:
    tray_revision: str | None
    result: asyncio.Future
    started: bool = False


def find_auto_order_tray(parent, slot_index, tray_index, tray_kind):
    return next((
        tray for tray in parent.get("plan_state", {}).get(TRAY_PLAN_STATE_KEY, [])
        if (tray.get("s"), tray.get("i"), tray.get("k")) == (slot_index, tray_index, tray_kind)
    ), {})


def manual_replenish_log(strategy, slot_index, child_id):
    return log_message(
        "plans_cfswing_auto_order_reissue.manual_reissue_log_01",
        slot_index, _order_type_labels[strategy], child_id,
    )


def pending_replenishments(plan_id):
    return dict(_pending.get(plan_id, {}))


def take_replenishment(requests, parent, slot_index, strategy, occupied_tray_kinds):
    request = requests.get((slot_index, strategy))
    if request is None or request.result.done() or parent.get("status") != "RUNNING" or is_plan_stopping(parent):
        return None

    tray_index, tray_kind = _auto_order_trays[parent["strategy_name"]][strategy]
    tray = find_auto_order_tray(parent, slot_index, tray_index, tray_kind)
    if (
        tray_kind in occupied_tray_kinds
        or tray.get("t")
        or tray.get(TRAY_FILLED_FLAG_KEY)
        or tray.get("u") != request.tray_revision
    ):
        return None
    request.started = True
    return requests.pop((slot_index, strategy))


def resolve_replenishment(request, child_id):
    if request is not None and not request.result.done():
        request.result.set_result(child_id)


def reject_remaining_replenishments(requests):
    for request in requests.values():
        resolve_replenishment(request, None)


@router.post("/plans/{plan_id}/slots/reissue-auto-order")
async def replenish_auto_order(plan_id: str, payload: AutoOrderReplenishRequest):
    from main_modules.module_task import ACTIVE_TASKS, CANCELLATION_EVENTS

    parent = ACTIVE_TASKS.get(plan_id)
    if parent is None:
        raise HTTPException(status_code=404, detail="plan_not_found")
    plan_type = parent.get("strategy_name")
    tray_meta = _auto_order_trays.get(plan_type, {}).get(payload.strategy)
    if tray_meta is None:
        raise HTTPException(status_code=400, detail="unsupported_auto_order")
    tray_index, tray_kind = tray_meta
    tag = f"{plan_type.removeprefix('plan_both_').upper()}-{plan_id}"
    if (
        parent.get("status") != "RUNNING"
        or is_plan_stopping(parent, CANCELLATION_EVENTS.get(plan_id))
        or is_slot_merging(parent, payload.slot_index)
    ):
        raise HTTPException(status_code=409, detail="auto_order_unavailable")

    slot_index = payload.slot_index
    key = (slot_index, payload.strategy)
    request = _pending.get(plan_id, {}).get(key)
    tray = find_auto_order_tray(parent, slot_index, tray_index, tray_kind)
    last_replenishment = tray.get("_manual_replenishment")
    if request and payload.tray_revision == request.tray_revision:
        dlog(tag, log_message("plans_cfswing_auto_order_replenish.duplicate_pending", slot_index, tray_index))
    elif last_replenishment and payload.tray_revision == last_replenishment["revision"]:
        child_id = last_replenishment["child_id"]
        dlog(tag, log_message(
            "plans_cfswing_auto_order_replenish.duplicate_completed", slot_index, tray_index, child_id,
        ))
        if tray.get("t") == child_id:
            return {"status": "success", "child_id": child_id}
        raise HTTPException(status_code=409, detail="auto_order_reissue_stale")
    elif tray.get("u") != payload.tray_revision:
        dlog(tag, log_message("plans_cfswing_auto_order_replenish.stale_request", slot_index, tray_index))
        raise HTTPException(status_code=409, detail="auto_order_reissue_stale")
    elif request or tray.get("t") or tray.get(TRAY_FILLED_FLAG_KEY):
        raise HTTPException(status_code=409, detail="auto_order_unavailable")
    else:
        requests = _pending.setdefault(plan_id, {})
        request = PendingReplenishment(payload.tray_revision, asyncio.get_running_loop().create_future())
        requests[key] = request

        def complete_request(result):
            child_id = result.result()
            settled_tray = find_auto_order_tray(parent, slot_index, tray_index, tray_kind)
            if child_id and settled_tray.get("t") == child_id:
                settled_tray["_manual_replenishment"] = {
                    "revision": request.tray_revision,
                    "child_id": child_id,
                }
            if requests.get(key) is request:
                requests.pop(key)
                if not requests:
                    _pending.pop(plan_id, None)

        request.result.add_done_callback(complete_request)

    try:
        child_id = await asyncio.wait_for(asyncio.shield(request.result), timeout=8)
    except asyncio.TimeoutError:
        if request.started:
            raise HTTPException(status_code=504, detail="auto_order_reissue_timeout")
        resolve_replenishment(request, None)
        raise HTTPException(status_code=409, detail="auto_order_unavailable")
    if not child_id:
        raise HTTPException(status_code=409, detail="auto_order_unavailable")
    return {"status": "success", "child_id": child_id}
