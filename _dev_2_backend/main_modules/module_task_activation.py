"""Manual activation reuses strategy CTRL validation and requires the parent plan to have unlocked the task."""

import importlib

from strategies.builtin_activation_control import (
    SKIP_BUILTIN_ACTIVATION_CMD_KEY,
    has_builtin_activation_runtime,
)


def can_manually_activate(task_id, task, tasks_db, module_name, cancel_event):
    if (
        not module_name
        or module_name.startswith("plan_")
        or task.get("status") != "WAITING"
        or not has_builtin_activation_runtime(task_id)
        or cancel_event is None
        or cancel_event.is_set()
        or task.get("params", {}).get(SKIP_BUILTIN_ACTIVATION_CMD_KEY) is True
    ):
        return False
    module = importlib.import_module(f"strategies.{module_name}")
    checker = getattr(module, "can_skip_builtin_activation", None)
    if not callable(checker):
        return False
    allowed, _ = checker(task=task, tasks_db=tasks_db)
    return bool(allowed)
