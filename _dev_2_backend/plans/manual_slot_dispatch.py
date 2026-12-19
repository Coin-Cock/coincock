"""Manual configured-task dispatch for CF01, CF02 and GC."""

from fastapi import HTTPException

from plans.terminal_control import is_plan_stopping


_dispatching_slots = set()


def can_auto_dispatch_children(parent_task, slot_index=None):
    return (
        parent_task.get("status") == "RUNNING"
        and not is_plan_stopping(parent_task)
        and (
            parent_task["params"].get("autoDispatch") is True
            or any(
                slot.get("autoDispatch") is True
                and (slot_index is None or slot["index"] == slot_index)
                for slot in parent_task.get("plan_state", {}).get("slots", [])
            )
        )
    )


def should_queue_child(parent_task, strategy_config):
    if strategy_config.get("_is_automated") is True:
        return False
    return not can_auto_dispatch_children(parent_task, strategy_config["_si"])


async def dispatch_slot_children(*, parent_task, slot_index, dispatch_callback):
    if parent_task.get("status") != "RUNNING" or is_plan_stopping(parent_task):
        raise HTTPException(400, detail={"code": "plan_not_running"})
    slot = next(
        (item for item in parent_task.get("plan_state", {}).get("slots", [])
         if int(item["index"]) == slot_index),
        None,
    )
    if slot is None:
        raise HTTPException(400, detail={"code": "slot_not_found"})
    if slot.get("isLocked"):
        raise HTTPException(400, detail={"code": "slot_locked"})
    key = (parent_task["task_id"], slot_index)
    if key in _dispatching_slots:
        raise HTTPException(400, detail={"code": "dispatch_in_progress"})
    if slot.get("autoDispatch") is True:
        return {"dispatch_count": 0, "dispatched_children": []}
    _dispatching_slots.add(key)
    try:
        result = await dispatch_callback()
        if result["dispatch_count"] > 0:
            # GC 提交子任务时会重建仓位对象，需要更新当前仓位。
            current_slot = next(
                item for item in parent_task["plan_state"]["slots"]
                if item["index"] == slot_index
            )
            current_slot["autoDispatch"] = True
        return result
    finally:
        _dispatching_slots.remove(key)


async def dispatch_ready_children(plan_id):
    # Release the draft when the plan actually starts, including CTRL-triggered starts.
    from main_modules.module_plan import dispatch_waiting_plan_children

    return await dispatch_waiting_plan_children(plan_id)
