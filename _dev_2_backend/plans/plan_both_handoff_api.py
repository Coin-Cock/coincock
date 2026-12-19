"""Handoff-specific plan API."""

from functools import partial
from typing import Any, Dict, Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException

from main_app.schemas import DraftPlanStartRequest
from main_modules import module_plan, module_plan_draft, module_task
from main_modules.task_stop_reason import StopSource
from plans import plan_both_handoff


router = APIRouter()


def _build_draft_plan_start_runtime_params(payload: DraftPlanStartRequest) -> Dict[str, Any]:
    payload_updates = (
        payload.model_dump(exclude_unset=True, by_alias=True)
        if hasattr(payload, "model_dump")
        else payload.dict(exclude_unset=True, by_alias=True)
    )
    runtime_params = {
        "exchange": payload.exchange,
        "account": payload.account,
        "account_desc": payload.account_desc,
        "feedMode": payload.feedMode or payload.feed_mode,
        "marketFeedMode": payload.marketFeedMode or payload.market_feed_mode,
        "hyperliquidDexType": payload.hyperliquidDexType or payload.hyperliquid_dex_type,
    }
    for key, value in payload_updates.items():
        if value is not None:
            runtime_params[key] = value
    return runtime_params


@router.post("/plans/handoff/{root_plan_id}/start-tree")
async def start_handoff_tree_api(
    root_plan_id: str,
    payload: DraftPlanStartRequest,
    background_tasks: BackgroundTasks,
):
    runtime_params = _build_draft_plan_start_runtime_params(payload)
    return await plan_both_handoff.start_handoff_tree(
        root_plan_id=root_plan_id,
        runtime_params=runtime_params,
        background_tasks=background_tasks,
        tasks_db=module_plan_draft.ACTIVE_TASKS,
        start_plan_cb=module_plan_draft.start_draft_plan,
        dispatch_children_cb=module_plan.dispatch_waiting_plan_children,
    )


@router.delete("/plans/handoff/{root_plan_id}/draft-root")
async def delete_handoff_draft_root_plan_api(root_plan_id: str):
    return await plan_both_handoff.delete_handoff_draft_root_plan(
        root_plan_id=root_plan_id,
        tasks_db=module_plan.ACTIVE_TASKS,
        cancel_plan_cb=partial(module_task.cancel_task_api, source=StopSource.PLAN_PREREQUISITE),
        delete_plan_cb=module_plan.delete_plan_record_api,
    )


@router.get("/plans/handoff/pm-price-tick-size")
async def get_handoff_pm_price_tick_size_api(
    event_identifier: str,
    account: Optional[str] = None,
    outcome_side: Optional[str] = None,
    provider_id: Optional[str] = None,
):
    try:
        return await plan_both_handoff.get_handoff_pm_price_tick_size(
            event_identifier,
            account,
            outcome_side,
            provider_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
