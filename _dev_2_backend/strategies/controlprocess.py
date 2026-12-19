from main_app.log_text import log_message
import asyncio
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Tuple

from exchanges.utils import dlog
from main_modules import module_plan
from main_modules import module_plan_draft
from main_modules import module_task
from main_modules.task_stop_reason import StopSource
from main_app.frontend_i18n import frontend_i18n as fi18n

CONTROL_PROCESS_TYPES = {
    "GENERAL_STOP",
    "GENERAL_START_PLAN",
    "GENERAL_DISPATCH_PLAN_SLOTS",
    "GENERAL_SKIP_BUILTIN_ACTIVATION",
    "HANDOFF_SKIP_EXTERNAL_ACTIVATION",
    "TWAP_FORCE_FILL_REMAINING",
    "CFSWING_FULL_CHASE",
    "CFSWING_FULL_MARKET",
    "CPM_UNCONDITIONAL_TRIGGER",
    "GC_FINALIZE",
}

TERMINAL_STATUSES = {"COMPLETED", "PARTIAL", "CANCELLED", "FAILED"}
RUNNING_STATUSES = {"RUNNING"}
TWAP_FORCE_FILL_REMAINING_STATUSES = {"RUNNING", "WAITING", "WAITING_DISPATCH"}
CPM_ACTIVE_STATUSES = {"RUNNING", "PAUSED", "PENDING"}
EXTERNAL_ACTIVATION_PLAN_TYPES = {"plan_both_handoff", "plan_both_gc"}


def _normalize_control_type(value: Any) -> str:
    normalized = str(value or "").strip().upper()
    return normalized if normalized in CONTROL_PROCESS_TYPES else ""


def _normalize_status(value: Any) -> str:
    return str(value or "").strip().upper()


def _normalize_strategy_name(value: Any) -> str:
    return str(value or "").strip().lower()


def _has_non_blank_prereq(params: Any) -> bool:
    if not isinstance(params, dict):
        return False
    prereq = str(params.get("prereq_id") or "").strip()
    return prereq not in {"", "NONE", "null", "undefined"}


def _normalize_slot_index(value: Any) -> Optional[int]:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None


def _extract_targets(raw_targets: Any) -> List[Dict[str, Any]]:
    result: List[Dict[str, Any]] = []
    seen_ids = set()

    for item in raw_targets if isinstance(raw_targets, list) else []:
        if not isinstance(item, dict):
            continue
        target_id = str(item.get("id") or item.get("task_id") or "").strip()
        if not target_id or target_id in seen_ids:
            continue
        seen_ids.add(target_id)
        result.append(
            {
                "id": target_id,
                "display_name": str(item.get("displayName") or item.get("alias") or target_id).strip()
                or target_id,
                "target_action_type": str(item.get("targetActionType") or "DIRECT").strip().upper(),
                "target_plan_id": str(item.get("targetPlanId") or item.get("parent_plan_id") or "").strip(),
                "target_slot_index": _normalize_slot_index(
                    item.get("targetSlotIndex") if "targetSlotIndex" in item else item.get("slot_index")
                ),
            }
        )

    return result


def _snapshot_target_status(target_id: str, tasks_db: Dict[str, Any]) -> str:
    target = tasks_db.get(target_id)
    if not isinstance(target, dict):
        return ""
    return _normalize_status(target.get("status"))


def _collect_plan_children(plan_id: str, tasks_db: Dict[str, Any]) -> List[Tuple[str, Dict[str, Any]]]:
    children: List[Tuple[str, Dict[str, Any]]] = []
    for child_id, child in tasks_db.items():
        if not isinstance(child, dict):
            continue
        if child.get("parent_id") != plan_id:
            continue
        children.append((str(child_id or "").strip(), child))
    return children


def _are_all_gc_children_terminal(plan_id: str, tasks_db: Dict[str, Any]) -> bool:
    children = _collect_plan_children(plan_id, tasks_db)
    if not children:
        return False
    for _, child in children:
        if _normalize_status(child.get("status")) not in TERMINAL_STATUSES:
            return False
    return True


async def _start_draft_plan(plan_id: str, tasks_db: Dict[str, Any]) -> None:
    plan_task = tasks_db.get(plan_id)
    if not isinstance(plan_task, dict):
        raise ValueError(fi18n("ui.backend.text.plan_not_found"))
    if _normalize_status(plan_task.get("status")) != "DRAFT":
        raise ValueError(fi18n("ui.backend.text.only_draft_plan_can_start"))

    plan_params = plan_task.get("params")
    if not isinstance(plan_params, dict):
        plan_params = {}
        plan_task["params"] = plan_params

    runtime_params = {
        "exchange": plan_params.get("exchange"),
        "account": plan_params.get("account"),
        "account_desc": plan_params.get("account_desc"),
        "feedMode": plan_params.get("feedMode")
        or plan_params.get("feed_mode")
        or plan_params.get("marketFeedMode")
        or plan_params.get("market_feed_mode"),
        "marketFeedMode": plan_params.get("marketFeedMode") or plan_params.get("market_feed_mode"),
        "hyperliquidDexType": plan_params.get("hyperliquidDexType") or plan_params.get("hyperliquid_dex_type"),
    }

    module_plan_draft.start_draft_plan(plan_id=plan_id, runtime_params=runtime_params)


def _extract_error_text(exc: Exception) -> str:
    detail = getattr(exc, "detail", None)
    return str(detail) if detail else (str(exc) or exc.__class__.__name__)


def _is_control_task_cancelled(task: Dict[str, Any], cancel_event: asyncio.Event) -> bool:
    if cancel_event.is_set():
        return True
    return _normalize_status(task.get("status")) == "CANCELLED"


async def _execute_control_command(control_type: str, target: Dict[str, Any], tasks_db: Dict[str, Any]):
    target_id = str(target.get("id") or "").strip()
    target_action_type = str(target.get("target_action_type") or "DIRECT").strip().upper()
    target_plan_id = str(target.get("target_plan_id") or "").strip()
    target_slot_index = _normalize_slot_index(target.get("target_slot_index"))

    if control_type == "GENERAL_STOP":
        return await module_task.cancel_task_api(target_id, source=StopSource.CONTROL)
    if control_type == "GENERAL_START_PLAN":
        return await _start_draft_plan(target_id, tasks_db)
    if control_type == "GENERAL_SKIP_BUILTIN_ACTIVATION":
        return await module_task.skip_builtin_activation_api(target_id)
    if control_type == "HANDOFF_SKIP_EXTERNAL_ACTIVATION":
        return await module_task.skip_external_activation_api(target_id)
    if control_type == "TWAP_FORCE_FILL_REMAINING":
        return await module_task.force_fill_remaining_task_api(target_id)
    if control_type == "CFSWING_FULL_CHASE":
        if target_action_type == "CF_SLOT_MASS_CLOSE" and target_plan_id and target_slot_index is not None:
            return await module_task.mass_close_plan(
                target_plan_id,
                SimpleNamespace(mode="CHASE", slot_index=target_slot_index),
            )
        return await module_task.mass_close_plan(target_id, SimpleNamespace(mode="CHASE"))
    if control_type == "CFSWING_FULL_MARKET":
        if target_action_type == "CF_SLOT_MASS_CLOSE" and target_plan_id and target_slot_index is not None:
            return await module_task.mass_close_plan(
                target_plan_id,
                SimpleNamespace(mode="MARKET", slot_index=target_slot_index),
            )
        return await module_task.mass_close_plan(target_id, SimpleNamespace(mode="MARKET"))
    if control_type == "CPM_UNCONDITIONAL_TRIGGER":
        return await module_task.manual_trigger_cpm(target_id)
    if control_type == "GC_FINALIZE":
        return await module_plan.finalize_gc_plan(target_id)
    raise ValueError(fi18n("ui.backend.text.unknown_control_type", {"p0": control_type}))


def _resolve_target_effective_status(
    control_type: str,
    target: Dict[str, Any],
    tasks_db: Dict[str, Any],
) -> str:
    target_id = str(target.get("id") or "").strip()
    target_action_type = str(target.get("target_action_type") or "DIRECT").strip().upper()
    target_plan_id = str(target.get("target_plan_id") or "").strip()

    if control_type in {"CFSWING_FULL_CHASE", "CFSWING_FULL_MARKET"} and target_action_type == "CF_SLOT_MASS_CLOSE":
        return _snapshot_target_status(target_plan_id, tasks_db)
    return _snapshot_target_status(target_id, tasks_db)


def _is_target_state_eligible(
    control_type: str,
    target: Dict[str, Any],
    tasks_db: Dict[str, Any],
) -> Tuple[bool, str]:
    target_id = str(target.get("id") or "").strip()
    effective_status = _resolve_target_effective_status(control_type, target, tasks_db)

    if control_type == "GENERAL_STOP":
        return (
            bool(effective_status) and effective_status not in TERMINAL_STATUSES,
            fi18n("ui.backend.text.control_state_requires_non_terminal", {"p0": effective_status or "--"}),
        )
    if control_type == "GENERAL_START_PLAN":
        return (
            effective_status == "DRAFT",
            fi18n("ui.backend.text.control_state_requires_draft", {"p0": effective_status or "--"}),
        )
    if control_type == "GENERAL_SKIP_BUILTIN_ACTIVATION":
        return (
            effective_status == "WAITING",
            fi18n("ui.backend.text.control_state_requires_waiting_activation", {"p0": effective_status or "--"}),
        )
    if control_type == "HANDOFF_SKIP_EXTERNAL_ACTIVATION":
        target_task = tasks_db.get(target_id)
        params = target_task.get("params") if isinstance(target_task, dict) else {}
        strategy_name = _normalize_strategy_name(target_task.get("strategy_name") if isinstance(target_task, dict) else "")
        return (
            effective_status == "WAITING"
            and strategy_name in EXTERNAL_ACTIVATION_PLAN_TYPES
            and _has_non_blank_prereq(params),
            fi18n(
                "ui.backend.text.control_state_requires_external_activation_waiting",
                {"p0": effective_status or "--"},
            ),
        )
    if control_type == "TWAP_FORCE_FILL_REMAINING":
        return (
            effective_status in TWAP_FORCE_FILL_REMAINING_STATUSES,
            fi18n("ui.backend.text.control_state_requires_twap_force_fill_status", {"p0": effective_status or "--"}),
        )
    if control_type in {"CFSWING_FULL_CHASE", "CFSWING_FULL_MARKET"}:
        return (
            effective_status in RUNNING_STATUSES,
            fi18n("ui.backend.text.control_state_requires_running", {"p0": effective_status or "--"}),
        )
    if control_type == "CPM_UNCONDITIONAL_TRIGGER":
        return (
            effective_status in CPM_ACTIVE_STATUSES,
            fi18n("ui.backend.text.control_state_requires_cpm_active", {"p0": effective_status or "--"}),
        )
    if control_type == "GC_FINALIZE":
        return (
            _are_all_gc_children_terminal(target_id, tasks_db),
            fi18n("ui.backend.text.control_all_children_terminal_required"),
        )
    return False, fi18n("ui.backend.text.unknown_control_type", {"p0": control_type})


def _normalize_dispatch_targets(
    control_type: str,
    targets: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, str]]]:
    if control_type not in {"CFSWING_FULL_CHASE", "CFSWING_FULL_MARKET"}:
        return targets, []

    full_plan_target_ids = {
        str(target.get("id") or "").strip()
        for target in targets
        if str(target.get("target_action_type") or "DIRECT").strip().upper() != "CF_SLOT_MASS_CLOSE"
    }

    normalized_targets: List[Dict[str, Any]] = []
    skipped_items: List[Dict[str, str]] = []
    seen_target_keys = set()

    for target in targets:
        target_id = str(target.get("id") or "").strip()
        target_action_type = str(target.get("target_action_type") or "DIRECT").strip().upper()
        target_plan_id = str(target.get("target_plan_id") or "").strip()
        target_slot_index = _normalize_slot_index(target.get("target_slot_index"))
        display_name = str(target.get("display_name") or target_id).strip() or target_id

        if target_action_type == "CF_SLOT_MASS_CLOSE":
            if target_plan_id and target_plan_id in full_plan_target_ids:
                skipped_items.append(
                    {
                        "id": target_id,
                        "error": fi18n(
                            "ui.backend.text.control_plan_full_close_skipped_slot",
                            {"p0": target_plan_id},
                        ),
                    }
                )
                continue

            dedupe_key = f"{target_plan_id}|{target_slot_index}|{control_type}"
            if dedupe_key in seen_target_keys:
                skipped_items.append(
                    {
                        "id": target_id,
                        "error": fi18n(
                            "ui.backend.text.control_duplicate_same_slot_skipped",
                            {"p0": display_name},
                        ),
                    }
                )
                continue
            seen_target_keys.add(dedupe_key)
        else:
            dedupe_key = f"{target_id}|{control_type}"
            if dedupe_key in seen_target_keys:
                skipped_items.append(
                    {
                        "id": target_id,
                        "error": fi18n(
                            "ui.backend.text.control_duplicate_target_skipped",
                            {"p0": display_name},
                        ),
                    }
                )
                continue
            seen_target_keys.add(dedupe_key)

        normalized_targets.append(target)

    return normalized_targets, skipped_items


async def run(task_id: str, tasks_db: Dict[str, Any], cancel_event: asyncio.Event, **kwargs):
    if tasks_db.get(task_id, {}).get("target_invalidated_by_merge"):
        return
    task = tasks_db.get(task_id)
    if not isinstance(task, dict):
        return

    control_type = _normalize_control_type(kwargs.get("controlType") or kwargs.get("control_type"))
    targets = _extract_targets(kwargs.get("controlTargets") or kwargs.get("control_targets"))
    log_tag = f"CTRL-{task_id}"

    if not control_type:
        dlog(log_tag, log_message('strategies_controlprocess.run_12'))
        task["status"] = "FAILED"
        task["progress"] = fi18n("ui.backend.text.control_failed_invalid_type")
        task["error"] = fi18n("ui.backend.text.control_type_invalid")
        return

    if control_type == "GENERAL_DISPATCH_PLAN_SLOTS":
        from strategies.controlprocess_manual_dispatch import run_manual_dispatch

        await run_manual_dispatch(task, targets, tasks_db, cancel_event)
        return

    if not targets:
        dlog(log_tag, log_message('strategies_controlprocess.run_11'))
        task["status"] = "FAILED"
        task["progress"] = fi18n("ui.backend.text.control_failed_targets_missing")
        task["error"] = fi18n("ui.backend.text.control_targets_missing")
        return

    matched_ids: List[str] = []
    command_success_ids: List[str] = []
    failed_items: List[Dict[str, str]] = []
    state_mismatch_items: List[Dict[str, str]] = []
    dispatch_targets, skipped_items = _normalize_dispatch_targets(control_type, targets)
    task["progress"] = fi18n(
        "ui.backend.text.control_running_progress",
        {"p0": 0, "p1": len(dispatch_targets)},
    )
    dlog(
        log_tag,
        log_message('strategies_controlprocess.run_10', f"{control_type}", f"{len(targets)}", f"{len(dispatch_targets)}")
        + (log_message('strategies_controlprocess.run_09', f"{len(skipped_items)}") if skipped_items else ""),
    )

    for target in dispatch_targets:
        target_id = str(target.get("id") or "").strip()
        if target_id == task_id:
            failed_items.append({"id": target_id, "error": fi18n("ui.backend.text.control_cannot_control_self")})
    pre_failed_target_count = len(failed_items)

    dispatch_targets = [
        target for target in dispatch_targets if str(target.get("id") or "").strip() != task_id
    ]

    if _is_control_task_cancelled(task, cancel_event):
        dlog(log_tag, log_message('strategies_controlprocess.run_08'))
        task["status"] = "CANCELLED"
        task["progress"] = fi18n(
            "ui.backend.text.control_cancelled_progress",
            {"p0": 0, "p1": len(dispatch_targets)},
        )
        task.pop("error", None)
        return

    for skipped_item in skipped_items:
        dlog(log_tag, log_message('strategies_controlprocess.run_07', f"{skipped_item['id']}", f"{skipped_item['error']}"))

    async def _run_single_target(target: Dict[str, Any]):
        target_id = str(target.get("id") or "").strip()
        display_name = str(target.get("display_name") or target_id).strip() or target_id
        matched, reason = _is_target_state_eligible(control_type, target, tasks_db)
        try:
            await _execute_control_command(control_type, target, tasks_db)
            if matched:
                dlog(log_tag, log_message(
                    'strategies_controlprocess.run_single_target_03',
                    f"{display_name}",
                    f"{target_id}",
                    f"{reason}",
                ))
            else:
                dlog(log_tag, log_message(
                    'strategies_controlprocess.run_single_target_02',
                    f"{display_name}",
                    f"{target_id}",
                    f"{reason}",
                ))
                state_mismatch_items.append({"id": target_id, "error": reason})
            return {"id": target_id, "ok": True, "matched": matched, "state_reason": reason}
        except Exception as exc:
            error_text = _extract_error_text(exc)
            dlog(log_tag, log_message(
                'strategies_controlprocess.run_single_target_01',
                f"{display_name}",
                f"{target_id}",
                f"{error_text}",
            ))
            if not matched:
                state_mismatch_items.append({"id": target_id, "error": reason})
            return {
                "id": target_id,
                "ok": False,
                "matched": matched,
                "state_reason": reason,
                "error": error_text,
            }

    dispatch_results = await asyncio.gather(
        *[_run_single_target(target) for target in dispatch_targets],
        return_exceptions=False,
    )
    if task.get("target_invalidated_by_merge"):
        return

    for result in dispatch_results:
        if result.get("matched"):
            matched_ids.append(result["id"])
        if result.get("ok"):
            command_success_ids.append(result["id"])
        else:
            failed_items.append({"id": result["id"], "error": result.get("error") or fi18n("ui.backend.text.control_failed")})

    eligible_target_count = len(dispatch_targets)
    effective_target_count = eligible_target_count + pre_failed_target_count

    task["realtime_stats"] = {
        "controlled_total": len(targets),
        "controlled_dispatched": len(dispatch_targets),
        "controlled_effective": effective_target_count,
        "controlled_success": len(command_success_ids),
        "controlled_eligible": len(matched_ids),
        "controlled_failed": len(failed_items),
        "controlled_pending": 0,
        "controlled_skipped": len(skipped_items),
        "controlled_success_ids": command_success_ids,
        "controlled_eligible_ids": matched_ids,
        "controlled_failed_items": failed_items,
        "controlled_state_mismatch_items": state_mismatch_items,
        "controlled_skipped_items": skipped_items,
    }

    if _is_control_task_cancelled(task, cancel_event):
        dlog(
            log_tag,
            log_message('strategies_controlprocess.run_06', f"{len(matched_ids)}", f"{len(command_success_ids)}", f"{len(failed_items)}")
            + (log_message('strategies_controlprocess.run_01', f"{len(skipped_items)}") if skipped_items else ""),
        )
        task["status"] = "CANCELLED"
        task["progress"] = fi18n(
            "ui.backend.text.control_cancelled_summary",
            {
                "p0": len(matched_ids),
                "p1": len(command_success_ids),
                "p2": len(failed_items),
                "p3": len(skipped_items),
            },
        )
        task.pop("error", None)
        return

    if effective_target_count <= 0:
        dlog(
            log_tag,
            log_message('strategies_controlprocess.run_05')
            + (log_message('strategies_controlprocess.run_01', f"{len(skipped_items)}") if skipped_items else ""),
        )
        task["status"] = "FAILED"
        task["progress"] = fi18n("ui.backend.text.control_no_executable_targets", {"p0": len(skipped_items)})
        task["error"] = fi18n("ui.backend.text.control_no_executable_targets", {"p0": len(skipped_items)})
        return

    has_problem_items = bool(pre_failed_target_count or failed_items or state_mismatch_items)

    if (
        effective_target_count > 0
        and not has_problem_items
        and len(matched_ids) == eligible_target_count
        and len(command_success_ids) == eligible_target_count
    ):
        dlog(
            log_tag,
            log_message(
                'strategies_controlprocess.run_04',
                f"{len(matched_ids)}",
                f"{len(command_success_ids)}",
                f"{effective_target_count}",
            )
            + (log_message('strategies_controlprocess.run_01', f"{len(skipped_items)}") if skipped_items else ""),
        )
        task["status"] = "COMPLETED"
        task["progress"] = fi18n(
            "ui.backend.text.control_completed_summary",
            {
                "p0": len(matched_ids),
                "p1": effective_target_count,
                "p2": len(skipped_items),
            },
        )
        task.pop("error", None)
        return

    if matched_ids and (len(matched_ids) < effective_target_count or len(command_success_ids) < effective_target_count or has_problem_items):
        dlog(
            log_tag,
            log_message(
                'strategies_controlprocess.run_03',
                f"{len(matched_ids)}",
                f"{len(command_success_ids)}",
                f"{effective_target_count - len(matched_ids)}",
            )
            + (log_message('strategies_controlprocess.run_01', f"{len(skipped_items)}") if skipped_items else ""),
        )
        task["status"] = "PARTIAL"
        task["progress"] = fi18n(
            "ui.backend.text.control_partial_summary",
            {
                "p0": len(matched_ids),
                "p1": len(command_success_ids),
                "p2": len(skipped_items),
            },
        )
        task["error"] = (
            fi18n("ui.backend.text.control_failed_items_summary")
            if failed_items
            else (
                fi18n("ui.backend.text.control_state_mismatch_summary")
                if state_mismatch_items
                else fi18n("ui.backend.text.control_partial_state_mismatch_default")
            )
        )
        return

    dlog(
        log_tag,
        log_message('strategies_controlprocess.run_02', f"{len(matched_ids)}", f"{len(command_success_ids)}", f"{effective_target_count}")
        + (log_message('strategies_controlprocess.run_01', f"{len(skipped_items)}") if skipped_items else ""),
    )
    task["status"] = "FAILED"
    task["progress"] = fi18n(
        "ui.backend.text.control_failed_summary",
        {
            "p0": len(matched_ids),
            "p1": effective_target_count,
            "p2": len(skipped_items),
        },
    )
    task["error"] = (
        fi18n("ui.backend.text.control_failed_items_summary")
        if failed_items
        else (
            fi18n("ui.backend.text.control_state_mismatch_summary")
            if state_mismatch_items
            else fi18n("ui.backend.text.control_all_targets_state_mismatch")
        )
    )
