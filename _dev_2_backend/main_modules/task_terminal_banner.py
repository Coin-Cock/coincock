"""Build the terminal banner from the task outcome, its stop source and order evidence."""

import re

from exchanges.terminal_order_reason import describe_order_error, describe_terminal_order
from main_app.frontend_i18n import (
    FRONTEND_I18N_TOKEN_RE, frontend_i18n as fi18n, frontend_i18n_key,
    parse_frontend_i18n,
)
from main_modules.task_stop_reason import StopSource


_SOURCE_KEYS = {
    StopSource.USER: "manual_stop",
    StopSource.PLAN: "terminal_stop_plan",
    StopSource.PLAN_PREREQUISITE: "terminal_stop_prerequisite",
    StopSource.PLAN_OCO: "terminal_stop_oco",
    StopSource.PLAN_REPLACE: "terminal_stop_replaced",
    StopSource.PLAN_DISABLED: "terminal_stop_disabled",
    StopSource.PLAN_SLOT_MERGE: "terminal_stop_slot_merge",
    StopSource.PLAN_CLOSE_POSITIONS: "terminal_stop_close_positions",
    StopSource.CONTROL: "terminal_stop_control",
    StopSource.GRACEFUL_RESTART: "terminal_stop_graceful_restart",
    StopSource.FORCE_RESTART: "system_restart_force_stopped",
    StopSource.POWER_OFF: "terminal_stop_power_off",
    StopSource.SERVICE_SHUTDOWN: "terminal_stop_service_shutdown",
}

_MANUAL_KEYS = {
    "manual_stop", "manual_stop_partial_filled", "manual_stop_triggered_count",
    "manual_stop_amount", "manual_stop_partial_amount", "manual_cancel",
    "manual_cancel_order_partial", "pm_order_manual_stopped",
}
_GENERIC_STOP_KEYS = {
    "stopped", "stopped_partial_filled", "stopped_filled_shares",
    "pm_order_stopped_after_partial", "pm_alert_stopped",
    "plan_both_grid01_resolve_stop_reason_001",
}
_PLAN_NOT_STARTED_KEYS = {
    "plan_cancelled_child_not_started", "plan_cancelled_cpm_gated_child_not_started",
    "plan_cancelled_gc_gated_child_not_started", "plan_cancelled_handoff_gated_child_not_started",
}
_RAW_PARAMETERS = {
    "ui.backend.text": {
        "adapter_init_failed": ("p0",),
        "alert_scheduled_time_parse_failed": ("p0",),
        "calculation_failed": ("p0",),
        "strategy_execution_crashed": ("p0",),
        "strategy_exception_stopped": ("p0",),
        "flip_refill_failed_with_reason": ("p1",),
        "flip_submit_failed_with_reason": ("p1",),
        "gate_native_chase_error": ("p1",),
        "hl_outcome_meta_fetch_failed": ("p0",),
        "pm_pre_submit_position_check_failed": ("p0",),
        "pm_signal_child_error_line": ("p1",),
        "pm_signal_child_error_summary": ("p0",),
        "signal_child_order_exception_end": ("p1",),
        "strangle_local_exec_exception": ("p1",),
        "strangle_place_order_exception": ("p0",),
        "strangle_place_order_failed_with_reason": ("p0",),
        "progress_with_summary": ("p0", "p1"),
        "plan_both_grid01_run_005": ("p0",),
        "plan_both_grid01_run_015": ("p0",),
        "plan_both_grid01_submit_terminal_post_only_gtc_fallback_003": ("p1",),
        "plan_both_grid02_run_015": ("p0",),
        "terminal_stop_with_outcome": ("p1",),
    },
    "strategy.instant": {"failure_reason": ("reason",)},
}
_RAW_SHAPE = (
    r"(?:\b(?:retCode|sCode|status_code|error_message|Traceback)\b|"
    r"\b(?:API|HTTP|Runtime|Connection|Timeout|Value)Error\b|\{\s*['\"]|<html\b)"
)


def _text(key, params=None):
    return fi18n(f"ui.backend.text.{key}", params)


def task_stop_text(task):
    key = _SOURCE_KEYS.get(task.get("stop_source"))
    return _text(key) if key else ""


def _partial_order_banner(reason, error):
    name = frontend_i18n_key(error).removeprefix("ui.backend.text.")
    if name == "limit_fok_unexpected_partial":
        return _text("terminal_stop_with_outcome", {"p0": reason, "p1": error})
    if name in {"pm_order_external_cancel_partial", "manual_stop_partial_amount"}:
        params = parse_frontend_i18n(error)["params"]
        return _text("terminal_stop_partial_amount", {"p0": reason, "p1": params["p0"], "p2": params["p1"]})
    return _text("terminal_order_partial", {"p0": reason})


def _clean_terminal_text(value, exchange, *, reason=False, unknown="terminal_unclassified_detail"):
    if isinstance(value, list):
        return [_clean_terminal_text(item, exchange, reason=reason, unknown=unknown) for item in value]
    if not isinstance(value, str):
        return value
    payload = parse_frontend_i18n(value)
    if payload:
        key = payload["key"]
        namespace, _, name = key.rpartition(".")
        raw_parameters = _RAW_PARAMETERS.get(namespace, {}).get(name, ())
        params = payload.get("params") or {}
        if name == "pm_insufficient_position_or_allowance_detail":
            detail = describe_order_error(exchange, params.get("p0"))
            return detail or _text("pm_insufficient_position_or_allowance")
        if name in {
            "plan_both_grid01_build_terminal_order_reason_text_005",
            "plan_both_grid01_build_terminal_order_reason_text_006",
        }:
            snapshot = {}
            for token in FRONTEND_I18N_TOKEN_RE.findall(params.get("p2", "")):
                part = parse_frontend_i18n(token)
                if part and part["key"].endswith("_001"):
                    snapshot["raw_status"] = part["params"]["p0"]
                elif part and part["key"].endswith("_002"):
                    snapshot["terminal_reason"] = part["params"]["p0"]
            detail = describe_terminal_order(exchange, snapshot)
            if not detail:
                detail = _text("terminal_cancel_source_unknown_order" if params["p1"] == "CANCELLED" else unknown)
            return _text("terminal_child_order_outcome", {"p0": params["p0"], "p1": detail})
        cleaned = {
            name: _clean_terminal_text(item, exchange, reason=name in raw_parameters, unknown=unknown)
            for name, item in params.items()
        }
        return fi18n(key, cleaned)

    matches = list(FRONTEND_I18N_TOKEN_RE.finditer(value))
    if matches:
        # Some summaries join several localized fragments with display separators.
        fragments = FRONTEND_I18N_TOKEN_RE.split(value)
        fragments[0] = re.sub(r"^(?:[⚡⏰]\s*)?\d{2}:\d{2}:\d{2}\s+", "", fragments[0])
        if all(not chunk.strip(" \r\n\t|/-＋+,:：()[]") for chunk in fragments):
            return FRONTEND_I18N_TOKEN_RE.sub(
                lambda match: _clean_terminal_text(match.group(), exchange, unknown=unknown), value,
            )
    if reason or matches or len(value) > 240 or re.search(_RAW_SHAPE, value, re.I):
        return describe_order_error(exchange, value) or describe_terminal_order(
            exchange, {"terminal_reason": value},
        ) or _text(unknown)
    return value


def _stop_banner(task, status, source, error):
    if source is None or status not in {"CANCELLED", "PARTIAL"}:
        return error
    payload = parse_frontend_i18n(error)
    name = frontend_i18n_key(error).removeprefix("ui.backend.text.")
    if task.get("exchange_terminal_reason"):
        return error
    stop_text = task_stop_text(task)
    if source == StopSource.FORCE_RESTART and status == "CANCELLED":
        stats = task.get("realtime_stats") or {}
        triggers = stats.get("trigger_count") or 0
        filled = stats.get("filled_qty") or 0
        if isinstance(triggers, (int, float)) and triggers > 0:
            return _text("terminal_stop_triggered_count", {"p0": stop_text, "p1": triggers})
        if isinstance(filled, (int, float)) and filled > 0:
            return _text("terminal_stop_partial_filled", {"p0": stop_text})
        return stop_text
    if error == stop_text and status == "CANCELLED":
        return error
    if name == "task_restored_after_restart_was_running":
        return stop_text
    if status == "CANCELLED" and (
        name.endswith("_triggered") or name.startswith(("alert_trigger_", "alert_notification_"))
    ):
        return stop_text
    if name in _PLAN_NOT_STARTED_KEYS and source == StopSource.PLAN:
        return error
    if source == StopSource.USER and name in _MANUAL_KEYS:
        return error
    if status == "CANCELLED":
        if name in {"linked_alert_cancelled", "prereq_plan_stopped_cascade", "plan_cpm_mode_switch_auto_cleared"}:
            return error
        if name in _PLAN_NOT_STARTED_KEYS:
            return _text("terminal_stop_not_started", {"p0": stop_text})
        if name == "manual_stop_amount":
            params = payload["params"]
            return _text("terminal_stop_amount", {"p0": stop_text, "p1": params["p0"], "p2": params["p1"]})
        if error and name not in _MANUAL_KEYS | _GENERIC_STOP_KEYS:
            return _text("terminal_stop_with_outcome", {"p0": stop_text, "p1": error})
        return stop_text

    if name in _MANUAL_KEYS | _GENERIC_STOP_KEYS or not error or error == stop_text:
        params = (payload or {}).get("params", {})
        if name == "manual_stop_triggered_count":
            return _text("terminal_stop_triggered_count", {"p0": stop_text, "p1": params["p0"]})
        if name == "manual_stop_partial_amount":
            return _text("terminal_stop_partial_amount", {"p0": stop_text, "p1": params["p0"], "p2": params["p1"]})
        if name == "stopped_filled_shares":
            return _text("terminal_stop_filled_shares", {"p0": stop_text, "p1": params["p0"]})
        stats = task.get("realtime_stats") or {}
        filled = stats.get("filled_qty") or 0
        triggers = stats.get("trigger_count") or 0
        if isinstance(triggers, (int, float)) and triggers > 0:
            return _text("terminal_stop_triggered_count", {"p0": stop_text, "p1": triggers})
        if name in {"manual_stop_partial_filled", "manual_cancel_order_partial", "pm_order_stopped_after_partial"} or (
            isinstance(filled, (int, float)) and filled > 0
        ):
            return _text("terminal_stop_partial_filled", {"p0": stop_text})
        return _text("terminal_stop_partial", {"p0": stop_text})
    if name in {"linked_alert_cancelled_triggered_count", "prereq_plan_stopped_cascade"}:
        return error
    return _text("terminal_stop_with_outcome", {"p0": stop_text, "p1": error})


def with_terminal_banner(task):
    status = task.get("status")
    if status not in {"CANCELLED", "PARTIAL", "FAILED", "COMPLETED"}:
        return task
    params = task.get("params") or {}
    exchange = task.get("provider_id") or params.get("provider_id") or params.get("providerId") or params.get("exchange")
    error = task.get("error")
    if status != "COMPLETED" and task.get("exchange_terminal_reason"):
        reason = task["exchange_terminal_reason"]
        error = _partial_order_banner(reason, error) if status == "PARTIAL" else reason
    error = _stop_banner(task, status, task.get("stop_source"), error)
    if error:
        unknown = "terminal_unclassified_detail" if parse_frontend_i18n(error) else {
            "CANCELLED": "terminal_cancel_source_unknown",
            "COMPLETED": "terminal_unclassified_detail",
            "PARTIAL": "terminal_partial_reason_unknown",
        }.get(status, "terminal_unclassified_failure")
        error = _clean_terminal_text(error, exchange, reason=True, unknown=unknown)
    elif status == "CANCELLED":
        error = _text("terminal_cancel_source_unknown")
    elif status == "FAILED":
        error = _text("terminal_unclassified_failure")
    elif status == "PARTIAL":
        error = _text("partial_completed")
    return {**task, "terminal_banner": error}
