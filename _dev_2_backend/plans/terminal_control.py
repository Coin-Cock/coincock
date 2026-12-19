"""Settle children before publishing a plan terminal state without selecting its business outcome."""

import asyncio
from datetime import datetime, timezone

from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules.task_execution_state import RUNNERS
from main_modules.task_stop_reason import SYSTEM_STOPS, StopSource, request_task_stop


TERMINAL_STATUSES = {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED"}


def is_plan_stopping(task, cancel_event=None):
    return (
        bool(task.get("_plan_terminalizing"))
        or str(task.get("status") or "").upper() in TERMINAL_STATUSES
        or (cancel_event is not None and cancel_event.is_set())
    )


def request_children_cancel(task_id, tasks_db, cancel_map):
    active_ids = []
    parent_source = tasks_db[task_id].get("stop_source")
    source = parent_source if parent_source in SYSTEM_STOPS else StopSource.PLAN
    for child_id, child in list(tasks_db.items()):
        if child.get("parent_id") != task_id:
            continue
        if str(child.get("status") or "").upper() in TERMINAL_STATUSES:
            if child_id in RUNNERS:
                active_ids.append(child_id)
            continue
        active_ids.append(child_id)
        event = cancel_map.get(child_id)
        if event is not None:
            request_task_stop(child, event, source)
        elif child.get("_draft_child") is True and not child.get("start_time"):
            # Saved, undispatched drafts have no executor and require no trade settlement.
            request_task_stop(child, None, source)
            child["status"] = "CANCELLED"
            child["end_time"] = datetime.now(timezone.utc).isoformat()
            active_ids.pop()
    return active_ids


async def wait_for_plan_children(task_id, tasks_db, cancel_map):
    task = tasks_db[task_id]
    task["_plan_terminalizing"] = True
    task.pop("end_time", None)
    if str(task.get("status") or "").upper() not in TERMINAL_STATUSES:
        task["status"] = "SETTLING"
    while True:
        active_ids = request_children_cancel(task_id, tasks_db, cancel_map)
        if not active_ids:
            return
        task["status"] = "SETTLING"
        task["progress"] = fi18n(
            "ui.backend.text.plan_waiting_children_terminal", {"p0": len(active_ids)}
        )
        await asyncio.sleep(0.2)


async def finish_plan(task_id, tasks_db, cancel_map, status):
    await wait_for_plan_children(task_id, tasks_db, cancel_map)
    task = tasks_db[task_id]
    task["status"] = "FAILED" if task.get("_prereq_stop_error") else status
    if task.get("_prereq_stop_error"):
        task["error"] = task["_prereq_stop_error"]


def request_prerequisite_stop(task_id, task, cancel_map, tasks_db, prereq_id):
    if str(task.get("params", {}).get("prereq_id") or "").strip() != str(prereq_id).strip():
        return False
    if str(task.get("status") or "").upper() not in {"RUNNING", "WAITING", "PENDING", "PAUSED", "SETTLING"}:
        return False
    if task.get("_prereq_stop_error"):
        return False
    task["_prereq_stop_error"] = fi18n(
        "ui.backend.text.prereq_plan_stopped_cascade", {"p0": str(prereq_id)[:6]}
    )
    task["_plan_terminalizing"] = True
    task["status"] = "SETTLING"
    task["error"] = task["_prereq_stop_error"]
    request_task_stop(task, cancel_map.get(task_id), StopSource.PLAN_PREREQUISITE)
    request_children_cancel(task_id, tasks_db, cancel_map)
    return True
