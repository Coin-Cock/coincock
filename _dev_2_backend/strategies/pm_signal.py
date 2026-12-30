"""Prediction-market Signal execution."""

from __future__ import annotations
from main_app.log_text import log_message
from strategies.alert_modules.trigger_count import new_signal_triggers, start_signal_listening
from exchanges.order_errors import is_insufficient_funds_error

import asyncio
from exchanges.fill_confirmation import FillEvidenceError
from exchanges.core.fill_progress import add_priced_fill, complete_fill_average
from strategies.pm_fill_accounting import fail_pm_fill_task
from typing import Any, Dict

from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n
from methods.method_prediction_market_target import (
    is_prediction_market_non_retryable_submit_error,
    normalize_prediction_market_order_mode,
    normalize_prediction_market_submit_error,
)
from strategies.pm_shared import (
    pm_prepare_market_rules as prepare_market_rules,
    pm_execute_market_order,
    pm_get_side,
    pm_mark_task_completed,
    pm_mark_hl_rate_limit_risk,
    pm_mark_task_failed,
    pm_is_hyperliquid_provider,
    pm_min_notional_for_provider,
    pm_prepare_context,
    pm_to_float,
    pm_touch,
)


def _ensure_stats(task: Dict[str, Any]) -> Dict[str, Any]:
    stats = task.setdefault("realtime_stats", {})
    stats.setdefault("trigger_count", 0)
    stats.setdefault("actual_order_count", 0)
    stats.setdefault("insufficient_funds_miss_count", 0)
    stats.setdefault("insufficient_funds_child_records", {})
    stats.setdefault("completed_child_count", 0)
    stats.setdefault("inflight_count", 0)
    stats.setdefault("filled_qty", 0.0)
    stats.setdefault("signal_filled_value_total", 0.0)
    stats.setdefault("target_qty", 0.0)
    stats.setdefault("signal_target_qty_total", 0.0)
    stats.setdefault("filled_child_count", 0)
    stats.setdefault("avg_price", 0.0)
    stats.setdefault("filled_price", 0.0)
    stats.setdefault("child_results", {})
    return stats


def _to_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return default


def _build_execution_summary(stats: Dict[str, Any], fallback_trigger_count: int = 0) -> str:
    total_count = _to_int(stats.get("trigger_count"), fallback_trigger_count)
    actual_count = _to_int(stats.get("actual_order_count"), 0)
    miss_count = _to_int(stats.get("insufficient_funds_miss_count"), 0)
    if miss_count > 0:
        return fi18n(
            "ui.backend.text.pm_signal_execution_summary_with_miss",
            {"p0": total_count, "p1": actual_count, "p2": miss_count},
        )
    return fi18n("ui.backend.text.pm_signal_execution_summary", {"p0": total_count, "p1": actual_count})


def _merge_progress_with_summary(progress: str, summary: str) -> str:
    progress_text = str(progress or "").strip()
    summary_text = str(summary or "").strip()
    if not progress_text:
        return summary_text
    if not summary_text or summary_text in progress_text:
        return progress_text
    return fi18n("ui.backend.text.progress_with_summary", {"p0": progress_text, "p1": summary_text})


def _record_child_result(
    stats: Dict[str, Any],
    count_idx: int,
    *,
    fill_state: str,
    filled_qty: Any = 0.0,
    target_qty: Any = 0.0,
    avg_price: Any = 0.0,
    error: Any = "",
    actual_order: bool = True,
) -> None:
    child_results = stats.setdefault("child_results", {})
    if not isinstance(child_results, dict):
        child_results = {}
        stats["child_results"] = child_results
    child_results[f"child_{count_idx}"] = {
        "fill_state": str(fill_state or "NONE").strip().upper(),
        "filled_qty": float(pm_to_float(filled_qty, 0.0)),
        "target_qty": float(pm_to_float(target_qty, 0.0)),
        "avg_price": float(pm_to_float(avg_price, 0.0)),
        "error": str(error or "").strip(),
    }
    if actual_order:
        stats["actual_order_count"] = _to_int(stats.get("actual_order_count"), 0) + 1
    filled_qty_float = float(pm_to_float(filled_qty, 0.0))
    target_qty_float = float(pm_to_float(target_qty, 0.0))
    if filled_qty_float > 0:
        stats["filled_child_count"] = _to_int(stats.get("filled_child_count"), 0) + 1
    priced = {"priced_fill_qty": 0.0, "priced_fill_value": 0.0}
    for row in child_results.values():
        add_priced_fill(priced, row["filled_qty"], row["avg_price"])
    stats["filled_qty"] = sum(row["filled_qty"] for row in child_results.values())
    stats["signal_filled_value_total"] = priced["priced_fill_value"]
    weighted_avg_price = complete_fill_average(
        stats["filled_qty"], priced["priced_fill_qty"], priced["priced_fill_value"],
    )
    stats.update(priced, avg_price=weighted_avg_price, filled_price=weighted_avg_price)
    if actual_order and target_qty_float > 0:
        stats["signal_target_qty_total"] = float(stats.get("signal_target_qty_total") or 0.0) + target_qty_float
        stats["target_qty"] = float(stats.get("signal_target_qty_total") or 0.0)




def _record_insufficient_funds_miss(
    stats: Dict[str, Any],
    count_idx: int,
    *,
    error_text: str,
) -> None:
    miss_records = stats.setdefault("insufficient_funds_child_records", {})
    if not isinstance(miss_records, dict):
        miss_records = {}
        stats["insufficient_funds_child_records"] = miss_records
    miss_records[f"child_{count_idx}"] = {
        "label": fi18n("ui.backend.text.child_order_number", {"p0": count_idx}),
        "error": str(error_text or fi18n("ui.backend.text.insufficient_funds")).strip(),
    }
    stats["insufficient_funds_miss_count"] = len(miss_records)
    stats["last_insufficient_funds_error"] = str(error_text or "").strip()
    stats["resume_after_insufficient_funds"] = True
    _record_child_result(
        stats,
        count_idx,
        fill_state="INSUFFICIENT_FUNDS",
        filled_qty=0.0,
        target_qty=0.0,
        error=error_text,
        actual_order=False,
    )


def _build_child_error_summary(stats: Dict[str, Any]) -> str:
    child_results = stats.get("child_results")
    if not isinstance(child_results, dict):
        return ""
    parts = []
    for key in sorted(child_results.keys()):
        row = child_results.get(key) or {}
        state = str(row.get("fill_state") or "").strip().upper()
        if state in {"FULL", "INSUFFICIENT_FUNDS"}:
            continue
        label = fi18n("ui.backend.text.child_order_number", {"p0": key.replace("child_", "")})
        error_text = str(row.get("error") or "").strip()
        if error_text:
            parts.append(fi18n("ui.backend.text.pm_signal_child_error_line", {"p0": label, "p1": error_text}))
        else:
            parts.append(
                fi18n(
                    "ui.backend.text.pm_signal_child_fill_line",
                    {"p0": label, "p1": f"{row.get('filled_qty', 0):g}", "p2": f"{row.get('target_qty', 0):g}"},
                )
            )
    return fi18n("ui.backend.text.pm_signal_child_error_summary", {"p0": parts})


async def _execute_one(task_id: str, tasks_db: Dict[str, Any], cancel_event: asyncio.Event, ctx, params: Dict[str, Any], count_idx: int):
    task = tasks_db[task_id]
    stats = _ensure_stats(task)
    side = pm_get_side(params)
    amount = pm_to_float(params.get("amount"), 0.0)
    order_mode = normalize_prediction_market_order_mode(params.get("orderMode") or params.get("order_mode"))
    is_hl_provider = pm_is_hyperliquid_provider(ctx.provider.provider_id)
    provider_min_notional = pm_min_notional_for_provider(ctx.provider.provider_id) if is_hl_provider else None
    try:
        result = await pm_execute_market_order(
            task_id,
            task,
            ctx,
            side=side,
            shares=amount,
            order_mode=order_mode,
            log_tag=f"PM-SIGNAL-{task_id[-6:]}_{count_idx}",
            progress_prefix="MARKET_EXECUTION",
            min_notional=provider_min_notional if is_hl_provider and side == "BUY" else None,
        )
        stats["completed_child_count"] = int(stats.get("completed_child_count", 0) or 0) + 1
        stats["inflight_count"] = max(int(stats.get("inflight_count", 0) or 0) - 1, 0)
        stats["last_completion_state"] = result["fill_state"]
        stats["last_filled_qty"] = float(result["filled_qty"])
        stats["last_filled_price"] = float(result["avg_price"])
        _record_child_result(
            stats,
            count_idx,
            fill_state=result["fill_state"],
            filled_qty=result["filled_qty"],
            target_qty=result["target_qty"],
            avg_price=result["avg_price"],
        )
        pm_touch(task)
    except FillEvidenceError as exc:
        stats["completed_child_count"] = int(stats.get("completed_child_count", 0) or 0) + 1
        stats["inflight_count"] = max(int(stats.get("inflight_count", 0) or 0) - 1, 0)
        stats.setdefault("fill_evidence_failures", []).append({"order_id": exc.order_id, "quantity": exc.quantity, "average": exc.average})
        _record_child_result(stats, count_idx, fill_state="UNCONFIRMED", filled_qty=exc.quantity, error=str(exc))
        pm_touch(task)
    except Exception as exc:
        pm_mark_hl_rate_limit_risk(task, exc)
        error_text = normalize_prediction_market_submit_error(exc)
        stats["completed_child_count"] = int(stats.get("completed_child_count", 0) or 0) + 1
        stats["inflight_count"] = max(int(stats.get("inflight_count", 0) or 0) - 1, 0)
        if is_insufficient_funds_error(exc, error_text, context="pm_signal"):
            _record_insufficient_funds_miss(stats, count_idx, error_text=error_text)
            dlog(
                f"PM-SIGNAL-{task_id[-6:]}",
                log_message('strategies_pm_signal.execute_one_02', f"{count_idx}", f"{error_text}"),
            )
            pm_touch(task)
            return
        if is_prediction_market_non_retryable_submit_error(exc):
            stats["non_retryable_submit_error"] = error_text
        _record_child_result(stats, count_idx, fill_state="FAILED", error=error_text, actual_order=False)
        task["error"] = error_text
        dlog(f"PM-SIGNAL-{task_id[-6:]}", log_message('strategies_pm_signal.execute_one_01', f"{count_idx}", f"{error_text}"))
        pm_touch(task)


async def run(task_id: str, tasks_db: Dict[str, Any], cancel_event: asyncio.Event, **kwargs):
    task = tasks_db.get(task_id)
    if not isinstance(task, dict):
        return

    params = dict(kwargs or {})
    log_tag = f"PM-SIGNAL-{task_id[-6:]}"
    try:
        ctx = pm_prepare_context(task_id, task, params, context_label="PM_SIGNAL")
    except Exception as exc:
        pm_mark_task_failed(task, exc, progress=fi18n("ui.backend.text.startup_validation_failed"), log_tag=log_tag)
        return

    target_task_id = str(params.get("targetTaskId") or "").strip()
    trigger_limit_mode = str(params.get("triggerLimitMode") or "ONCE").strip().upper()
    max_trigger_count = int(pm_to_float(params.get("maxTriggerCount"), 1) or 1)
    initial_pause = bool(params.get("initialPause", False))
    if initial_pause:
        task["status"] = "PAUSED"
        task["progress"] = fi18n("ui.backend.text.paused")
    else:
        task["status"] = "RUNNING"
        task["progress"] = fi18n("ui.backend.text.pm_signal_listening")
    task["side"] = pm_get_side(params)
    order_mode = normalize_prediction_market_order_mode(params.get("orderMode") or params.get("order_mode"))
    task["orderMode"] = order_mode
    task["order_mode"] = order_mode
    task["executionMode"] = "MARKET"
    task["execution_mode"] = "MARKET"
    pm_touch(task)

    start_signal_listening(task, tasks_db.get(target_task_id, {}))
    triggered_count = 0
    child_tasks = []
    listening_closed = False

    try:
        while not cancel_event.is_set():
            stats = _ensure_stats(task)
            if stats.get("fill_evidence_failures"):
                break
            if stats.get("non_retryable_submit_error"):
                task["progress"] = fi18n("ui.backend.text.pm_signal_platform_rejected_stop_listening")
                pm_touch(task)
                break
            if listening_closed:
                if stats.pop("resume_after_insufficient_funds", False):
                    if trigger_limit_mode in {"ONCE", "NUM"}:
                        continue
                    listening_closed = False
                    start_signal_listening(task, tasks_db.get(target_task_id, {}))
                    if str(task.get("status") or "").upper() != "PAUSED":
                        task["status"] = "RUNNING"
                    miss_count = int(stats.get("insufficient_funds_miss_count", 0) or 0)
                    task["progress"] = (
                        fi18n("ui.backend.text.pm_signal_insufficient_funds_continue", {"p0": miss_count})
                        if miss_count > 0
                        else fi18n("ui.backend.text.triggered_count_continue_listening", {"p0": triggered_count})
                    )
                    pm_touch(task)
                    continue
                completed_child_count = int(stats.get("completed_child_count", 0) or 0)
                inflight_count = int(stats.get("inflight_count", 0) or 0)
                if completed_child_count >= triggered_count and inflight_count <= 0:
                    break
                task["progress"] = (
                    fi18n(
                        "ui.backend.text.settling_waiting_child_tasks",
                        {"p0": completed_child_count, "p1": triggered_count},
                    )
                )
                pm_touch(task)
                await asyncio.sleep(0.3)
                continue
            stats.pop("resume_after_insufficient_funds", None)
            if str(task.get("status") or "").upper() == "PAUSED":
                task["progress"] = fi18n("ui.backend.text.paused")
                pm_touch(task)
                await asyncio.sleep(0.5)
                continue

            target_task = tasks_db.get(target_task_id)
            if not isinstance(target_task, dict):
                if child_tasks:
                    task["progress"] = fi18n(
                        "ui.backend.text.pm_signal_target_missing_waiting_children",
                        {"p0": triggered_count},
                    )
                    break
                pm_mark_task_failed(
                    task,
                    fi18n("ui.backend.text.pm_signal_source_missing_or_deleted"),
                    progress=fi18n("ui.backend.text.pm_signal_source_missing"),
                    log_tag=log_tag,
                )
                return

            target_status = str(target_task.get("status") or "").upper()
            for _ in new_signal_triggers(task, target_task):
                fire_idx = triggered_count + 1
                stats["trigger_count"] = fire_idx
                stats["inflight_count"] = int(stats.get("inflight_count", 0) or 0) + 1
                task["progress"] = fi18n("ui.backend.text.pm_signal_trigger_ordering", {"p0": fire_idx})
                pm_touch(task)
                child_tasks.append(
                    asyncio.create_task(_execute_one(task_id, tasks_db, cancel_event, ctx, params, fire_idx))
                )

                if trigger_limit_mode == "ONCE":
                    listening_closed = True
                if trigger_limit_mode == "NUM" and fire_idx >= max_trigger_count:
                    listening_closed = True
                triggered_count = fire_idx
                if listening_closed:
                    task["status"] = "SETTLING"
                    pm_touch(task)
                    break
            if listening_closed:
                continue

            if target_status not in {"RUNNING", "PAUSED", "COMPLETED"}:
                if triggered_count > 0:
                    task["progress"] = fi18n(
                        "ui.backend.text.pm_signal_source_stopped_waiting_children",
                        {"p0": target_status},
                    )
                    break
                pm_mark_task_failed(
                    task,
                    fi18n("ui.backend.text.pm_signal_source_stopped", {"p0": target_status}),
                    progress=fi18n("ui.backend.text.pm_signal_source_stopped_progress"),
                    log_tag=log_tag,
                )
                return
            if target_status == "COMPLETED":
                if triggered_count > 0:
                    task["progress"] = fi18n(
                        "ui.backend.text.pm_signal_source_completed_waiting_children",
                        {"p0": triggered_count},
                    )
                    break
                pm_mark_task_completed(task, progress=fi18n("ui.backend.text.pm_signal_source_completed_no_trigger"))
                return

            if triggered_count > 0:
                task["progress"] = fi18n("ui.backend.text.triggered_count_continue_listening", {"p0": triggered_count})
                pm_touch(task)
            await asyncio.sleep(0.5)

        if child_tasks:
            await asyncio.gather(*child_tasks, return_exceptions=True)

        stats = _ensure_stats(task)
        if stats.get("fill_evidence_failures"):
            errors = [FillEvidenceError(**row) for row in stats.pop("fill_evidence_failures")]
            records = stats.get("child_results", {})
            total = sum(float(row.get("filled_qty") or 0) for row in records.values())
            fail_pm_fill_task(task, errors[0], known_quantity=total)
            if any(error.quantity <= 0 for error in errors):
                stats["filled_qty"] = None
            pm_mark_task_failed(task, errors[0], log_tag=log_tag)
            return
        if cancel_event.is_set():
            if float(stats.get("filled_qty") or 0) > 0:
                task["status"] = "PARTIAL"
                task["progress"] = fi18n("ui.backend.text.stopped_filled_shares", {"p0": f"{stats.get('filled_qty', 0):g}"})
                task["error"] = fi18n("ui.backend.text.manual_stop_partial_filled")
            else:
                task["status"] = "CANCELLED"
                task["progress"] = fi18n("ui.backend.text.stopped")
                task["error"] = fi18n("ui.backend.text.manual_stop")
            pm_touch(task)
            return

        child_results = stats.get("child_results") if isinstance(stats.get("child_results"), dict) else {}
        required_child_results = {
            key: row
            for key, row in child_results.items()
            if str((row or {}).get("fill_state") or "").strip().upper() != "INSUFFICIENT_FUNDS"
        }
        has_child_results = bool(required_child_results)
        all_full = has_child_results and all(
            str((row or {}).get("fill_state") or "").strip().upper() == "FULL"
            for row in required_child_results.values()
        )
        any_filled = float(stats.get("filled_qty") or 0) > 0
        miss_count = int(stats.get("insufficient_funds_miss_count", 0) or 0)
        error_summary = _build_child_error_summary(stats)
        execution_summary = _build_execution_summary(stats, triggered_count)
        if all_full and miss_count <= 0:
            pm_mark_task_completed(task, progress=execution_summary)
        elif stats.get("non_retryable_submit_error") and not any_filled:
            pm_mark_task_failed(
                task,
                stats.get("non_retryable_submit_error"),
                progress=_merge_progress_with_summary(
                    fi18n("ui.backend.text.pm_signal_order_rejected"),
                    execution_summary,
                ),
                log_tag=log_tag,
            )
        elif any_filled or has_child_results or miss_count > 0:
            partial_reason = (
                fi18n("ui.backend.text.pm_signal_partial_insufficient_funds")
                if miss_count > 0
                else fi18n("ui.backend.text.pm_signal_partial_child_not_full")
            )
            task["status"] = "PARTIAL"
            task["progress"] = _merge_progress_with_summary(partial_reason, execution_summary)
            task["error"] = error_summary or task.get("error") or partial_reason
            pm_touch(task)
        else:
            pm_mark_task_completed(task, progress=fi18n("ui.backend.text.pm_signal_not_triggered"))
    finally:
        pm_touch(task)
