"""Record what requested a task stop before waking its executor."""

from enum import StrEnum


class StopSource(StrEnum):
    USER = "user"
    PLAN = "plan"
    PLAN_PREREQUISITE = "plan_prerequisite"
    PLAN_OCO = "plan_oco"
    PLAN_REPLACE = "plan_replace"
    PLAN_DISABLED = "plan_disabled"
    PLAN_SLOT_MERGE = "plan_slot_merge"
    PLAN_CLOSE_POSITIONS = "plan_close_positions"
    CONTROL = "control"
    GRACEFUL_RESTART = "graceful_restart"
    FORCE_RESTART = "force_restart"
    POWER_OFF = "power_off"
    SERVICE_SHUTDOWN = "service_shutdown"


SYSTEM_STOPS = {
    StopSource.GRACEFUL_RESTART, StopSource.FORCE_RESTART,
    StopSource.POWER_OFF, StopSource.SERVICE_SHUTDOWN,
}


def request_task_stop(task, event, source):
    if task is not None:
        # Force restart interrupts ongoing settlement. Other callers preserve the first request.
        if source == StopSource.FORCE_RESTART:
            task["stop_source"] = source
        else:
            task.setdefault("stop_source", source)
    if event is not None:
        event.set()
