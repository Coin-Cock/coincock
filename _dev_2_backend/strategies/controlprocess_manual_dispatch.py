"""CTRL manual plan-position dispatch counts success only after actual release."""

import asyncio

from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules import module_plan
from plans.terminal_control import is_plan_stopping


PLAN_TYPES = {"plan_both_gc", "plan_both_cfswing01", "plan_both_cfswing02"}


def _unavailable_reason(target, tasks_db):
    plan = tasks_db.get(target["target_plan_id"])
    if (not isinstance(plan, dict)
            or str(plan.get("strategy_name", "")).lower() not in PLAN_TYPES
            or plan.get("params", {}).get("autoDispatch") is not False):
        return "control_slot_requires_manual_plan"
    if plan.get("status") != "RUNNING" or is_plan_stopping(plan):
        return "control_slot_requires_running_plan"
    slot = next((item for item in plan.get("plan_state", {}).get("slots", [])
                 if item["index"] == target["target_slot_index"]), None)
    if slot is None:
        return "control_slot_not_found"
    if slot.get("isLocked"):
        return "control_slot_locked"
    return ""


async def run_manual_dispatch(task, targets, tasks_db, cancel_event):
    successes = []
    failures = []
    unique_targets = {}
    for target in targets:
        unique_targets.setdefault((target["target_plan_id"], target["target_slot_index"]), target)
    targets = list(unique_targets.values())

    def cancelled():
        return cancel_event.is_set() or task.get("status") == "CANCELLED"

    def record_failure(target, reason):
        failures.append({"id": target["id"], "error": fi18n(f"ui.backend.text.{reason}", {
            "p0": target["display_name"],
        })})

    try:
        for target in targets:
            if cancelled():
                break
            if (target["target_action_type"] != "PLAN_SLOT_DISPATCH"
                    or not target["target_plan_id"] or target["target_slot_index"] is None):
                record_failure(target, "control_slot_invalid_target")
                continue
            if (task.get("parent_id") == target["target_plan_id"]
                    and task.get("params", {}).get("_si") == target["target_slot_index"]):
                record_failure(target, "control_slot_cannot_dispatch_self")
                continue
            reason = _unavailable_reason(target, tasks_db)
            if reason:
                record_failure(target, reason)
                continue
            try:
                result = await module_plan.dispatch_plan_slot(
                    target["target_plan_id"], target["target_slot_index"],
                )
                if result["dispatch_count"] > 0:
                    successes.append(target["id"])
                else:
                    record_failure(target, "control_slot_no_waiting_tasks")
            except Exception as exc:
                code = getattr(exc, "detail", {})
                reason = {
                    "plan_not_running": "control_slot_requires_running_plan",
                    "slot_not_found": "control_slot_not_found",
                    "slot_locked": "control_slot_locked",
                    "dispatch_in_progress": "control_slot_dispatch_in_progress",
                }.get(code.get("code") if isinstance(code, dict) else "", "control_slot_dispatch_failed")
                record_failure(target, reason)
    except asyncio.CancelledError:
        cancel_event.set()
    finally:
        if task.get("target_invalidated_by_merge"):
            return
        total = len(targets)
        success_count = len(successes)
        task["realtime_stats"] = {
            "controlled_total": total,
            "controlled_success": success_count,
            "controlled_success_ids": successes,
            "controlled_failed": len(failures),
            "controlled_failed_items": failures,
            "controlled_pending": total - success_count - len(failures),
        }
        if total and success_count == total:
            status = "COMPLETED"
        elif success_count:
            status = "PARTIAL"
        elif cancelled():
            status = "CANCELLED"
        else:
            status = "FAILED"
        task["status"] = status
        task["progress"] = fi18n("ui.backend.text.control_slot_dispatch_summary", {
            "p0": success_count, "p1": total,
        })
        if status == "FAILED":
            task["error"] = failures[0]["error"] if failures else fi18n("ui.backend.text.control_targets_missing")
        elif status == "PARTIAL":
            task["error"] = (failures[0]["error"] if failures
                             else fi18n("ui.backend.text.control_slot_cancelled_remaining"))
        else:
            task.pop("error", None)
