from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Dict


SKIP_BUILTIN_ACTIVATION_CMD_KEY = "_skip_builtin_activation_cmd"
_ACTIVATION_RUNTIME_TASKS: set[str] = set()


@contextmanager
def builtin_activation_runtime(task_id: str):
    """Allow manual activation only during strategy execution, excluding waits for parent unlocking."""
    _ACTIVATION_RUNTIME_TASKS.add(task_id)
    try:
        yield
    finally:
        _ACTIVATION_RUNTIME_TASKS.discard(task_id)


def has_builtin_activation_runtime(task_id: str) -> bool:
    return task_id in _ACTIVATION_RUNTIME_TASKS


def _ensure_params(task: Dict[str, Any]) -> Dict[str, Any]:
    params = task.get("params")
    if not isinstance(params, dict):
        params = {}
        task["params"] = params
    return params


def request_skip_builtin_activation(task: Dict[str, Any]) -> bool:
    if not isinstance(task, dict):
        return False
    params = _ensure_params(task)
    params[SKIP_BUILTIN_ACTIVATION_CMD_KEY] = True
    task["params"] = params
    return True


def consume_skip_builtin_activation(task: Dict[str, Any]) -> bool:
    if not isinstance(task, dict):
        return False
    params = _ensure_params(task)
    if params.get(SKIP_BUILTIN_ACTIVATION_CMD_KEY) is not True:
        return False
    params[SKIP_BUILTIN_ACTIVATION_CMD_KEY] = False
    task["params"] = params
    return True


def has_delay_hours(params: Dict[str, Any]) -> bool:
    if not isinstance(params, dict):
        return False
    try:
        return float(params.get("delayHours", 0) or params.get("delay_hours", 0) or 0) > 0
    except Exception:
        return False


def has_trigger_price(params: Dict[str, Any]) -> bool:
    if not isinstance(params, dict):
        return False
    try:
        return float(params.get("triggerPrice", 0) or params.get("trigger_price", 0) or 0) > 0
    except Exception:
        return False


def has_rsi_activation(params: Dict[str, Any]) -> bool:
    if not isinstance(params, dict):
        return False
    rsi_mode = str(params.get("rsiMode") or params.get("rsi_mode") or "NONE").strip().upper()
    if rsi_mode not in {"<=", ">="}:
        return False
    try:
        return float(params.get("rsiThreshold", 0) or params.get("rsi_threshold", 0) or 0) > 0
    except Exception:
        return False


def has_non_blank_prereq(params: Dict[str, Any]) -> bool:
    if not isinstance(params, dict):
        return False
    prereq = str(params.get("prereq_id") or "").strip()
    return prereq not in {"", "NONE", "null", "undefined"}
