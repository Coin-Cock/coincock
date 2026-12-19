from __future__ import annotations

from typing import Any, Dict


SKIP_EXTERNAL_ACTIVATION_CMD_KEY = "_skip_external_activation_cmd"


def _ensure_params(task: Dict[str, Any]) -> Dict[str, Any]:
    params = task.get("params")
    if not isinstance(params, dict):
        params = {}
        task["params"] = params
    return params


def request_skip_external_activation(task: Dict[str, Any]) -> bool:
    if not isinstance(task, dict):
        return False
    params = _ensure_params(task)
    params[SKIP_EXTERNAL_ACTIVATION_CMD_KEY] = True
    task["params"] = params
    return True


def consume_skip_external_activation(task: Dict[str, Any]) -> bool:
    if not isinstance(task, dict):
        return False
    params = _ensure_params(task)
    if params.get(SKIP_EXTERNAL_ACTIVATION_CMD_KEY) is not True:
        return False
    params[SKIP_EXTERNAL_ACTIVATION_CMD_KEY] = False
    task["params"] = params
    return True


def has_non_blank_prereq(params: Dict[str, Any]) -> bool:
    if not isinstance(params, dict):
        return False
    prereq = str(params.get("prereq_id") or "").strip()
    return prereq not in {"", "NONE", "null", "undefined"}
