"""Strategy execution, plan and task control endpoints."""

from typing import Any, Dict

from fastapi import APIRouter, BackgroundTasks, Depends

from main_app.schemas import (
    DispatchRequest,
    DraftPlanCreateRequest,
    DraftPlanStartRequest,
    HistoryRecordBatchDeleteRequest,
    MassCloseRequest,
    PlanTerminalCloseTranscriptionRequest,
    ScaledSlotCopyRequest,
    TaskAliasUpdateRequest,
    TaskFeedModeRequest,
    UpdatePlanParamsRequest,
)
from main_modules import module_plan, module_plan_draft, module_runtime, module_strategy, module_task
from main_modules.module_form import form_as_dict
from plans import plan_CPM_terminal_close_transcription
from plans import plan_both_Scaled
from plans.cpm_spot_cost import router as cpm_spot_cost_router
from plans.cfswing_slot_merge import router as cfswing_slot_merge_router
from plans.cfswing_pnl_price import router as cfswing_pnl_price_router
from plans.cfswing_auto_order_replenish import router as cfswing_auto_order_replenish_router
from plans import plan_both_handoff_api
from strategies.alert_modules.process_state_api import router as process_state_router
from strategies.alert_modules.position_quantity_api import router as position_quantity_router
from strategies.closeall_modules.api import router as closeall_router
from strategies.ladder_api import router as ladder_router
from hotkeys.api import router as hotkeys_router
from tools.bulk_parameters.api import router as bulk_parameters_router


router = APIRouter()
router.include_router(hotkeys_router)
router.include_router(bulk_parameters_router)
router.include_router(plan_both_handoff_api.router)
router.include_router(process_state_router)
router.include_router(position_quantity_router)
router.include_router(closeall_router)
router.include_router(ladder_router)
router.include_router(cpm_spot_cost_router)
router.include_router(cfswing_slot_merge_router)
router.include_router(cfswing_pnl_price_router)
router.include_router(cfswing_auto_order_replenish_router)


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


@router.post("/execute_strategy")
async def execute_strategy_api(background_tasks: BackgroundTasks, strategy_params: Dict[str, Any] = Depends(form_as_dict)):
    return await module_strategy.execute_strategy(background_tasks, strategy_params)


@router.post("/plans/draft")
async def create_draft_plan_api(payload: DraftPlanCreateRequest):
    return module_plan_draft.create_draft_plan(
        plan_type=payload.type,
        params=payload.params,
        slots=payload.slots or [],
        client_create_key=payload.client_create_key,
    )


@router.post("/plans/{plan_id}/start")
async def start_draft_plan_api(
    plan_id: str,
    payload: DraftPlanStartRequest,
    background_tasks: BackgroundTasks,
):
    runtime_params = _build_draft_plan_start_runtime_params(payload)
    response = module_plan_draft.start_draft_plan(plan_id=plan_id, runtime_params=runtime_params)
    dispatch_result = await module_plan.dispatch_waiting_plan_children(
        plan_id,
        background_tasks,
    )
    response.update(dispatch_result)
    return response


@router.patch("/plans/{plan_id}/params")
async def update_plan_params(
    plan_id: str,
    payload: UpdatePlanParamsRequest,
    background_tasks: BackgroundTasks,
):
    return await module_plan.update_plan_params(plan_id, payload, background_tasks)


@router.delete("/plans/{plan_id}/slots/{slot_index}")
async def remove_plan_slot(plan_id: str, slot_index: int):
    return await module_plan.remove_plan_slot(plan_id, slot_index)


@router.post("/plans/{plan_id}/slots/{slot_index}/dispatch")
async def dispatch_plan_slot(plan_id: str, slot_index: int):
    return await module_plan.dispatch_plan_slot(plan_id, slot_index)


@router.delete("/plans/{plan_id}")
async def delete_plan_record(plan_id: str):
    return await module_plan.delete_plan_record_api(plan_id)


@router.post("/plans/history-records/delete-by-status")
async def delete_plan_history_records_by_status(payload: HistoryRecordBatchDeleteRequest):
    return await module_runtime.delete_plan_history_records_by_status_api(payload.status, payload.tag)


@router.post("/plans/{plan_id}/scaled/finalize")
async def finalize_scaled_plan(plan_id: str):
    return await module_plan.finalize_scaled_plan(plan_id)


@router.post("/plans/{plan_id}/scaled/slots/copy")
async def copy_scaled_plan_slot(
    plan_id: str,
    payload: ScaledSlotCopyRequest,
    background_tasks: BackgroundTasks,
):
    return await plan_both_Scaled.copy_scaled_plan_slot_api(
        plan_id=plan_id,
        payload=payload,
        tasks_db=module_plan.ACTIVE_TASKS,
        cancellation_events=module_plan.CANCELLATION_EVENTS,
        dispatch_child_callback=module_plan.dispatch_plan_child,
        background_tasks=background_tasks,
    )


@router.post("/plans/{plan_id}/gc/finalize")
async def finalize_gc_plan(plan_id: str):
    return await module_plan.finalize_gc_plan(plan_id)


@router.get("/plans/{plan_id}/terminal-close-transcription")
async def preview_terminal_close_transcription(plan_id: str):
    return plan_CPM_terminal_close_transcription.preview_terminal_close_transcription(
        tasks_db=module_plan.ACTIVE_TASKS, source_plan_id=plan_id,
    )


@router.post("/plans/{plan_id}/terminal-close-transcription")
async def create_terminal_close_transcription_draft(
    plan_id: str,
    payload: PlanTerminalCloseTranscriptionRequest,
):
    return plan_CPM_terminal_close_transcription.create_terminal_close_transcription_draft(
        tasks_db=module_plan.ACTIVE_TASKS,
        source_plan_id=plan_id,
        execution_mode=payload.execution_mode or "CHASE",
        target_plan_type=payload.target_plan_type,
        merge_positions=payload.merge_positions,
    )


@router.post("/plans/{plan_id}/dispatch")
async def dispatch_plan_child(plan_id: str, payload: DispatchRequest, background_tasks: BackgroundTasks):
    return await module_plan.dispatch_plan_child(plan_id, payload, background_tasks)


@router.post("/tasks/{task_id}/pause")
async def pause_task_api(task_id: str):
    return await module_task.pause_task_api(task_id)


@router.post("/tasks/{task_id}/resume")
async def resume_task_api(task_id: str):
    return await module_task.resume_task_api(task_id)


@router.patch("/tasks/{task_id}/feed_mode")
async def set_task_feed_mode_api(task_id: str, payload: TaskFeedModeRequest):
    mode = (
        payload.mode
        or payload.feed_mode
        or payload.feedMode
        or payload.market_feed_mode
        or payload.marketFeedMode
    )
    return await module_task.set_task_feed_mode_api(task_id, mode)


@router.patch("/tasks/{task_id}/alias")
async def update_task_alias_api(task_id: str, payload: TaskAliasUpdateRequest):
    return await module_task.update_task_alias_api(task_id, payload.alias)


@router.post("/tasks/{task_id}/manual_trigger_cpm")
async def manual_trigger_cpm(task_id: str):
    return await module_task.manual_trigger_cpm(task_id)


@router.post("/tasks/{task_id}/mass_close")
async def mass_close_plan(task_id: str, req: MassCloseRequest):
    return await module_task.mass_close_plan(task_id, req)


@router.post("/tasks/{task_id}/force_fill_remaining")
async def force_fill_remaining_task_api(task_id: str):
    return await module_task.force_fill_remaining_task_api(task_id)


@router.post("/tasks/{task_id}/manual_activate")
async def manual_activate_task_api(task_id: str):
    return await module_task.manual_activate_task_api(task_id)


@router.post("/tasks/{task_id}/cancel")
async def cancel_task_api(task_id: str):
    return await module_task.cancel_task_api(task_id)


@router.delete("/tasks/{task_id}")
async def delete_task_record(task_id: str):
    return await module_task.delete_task_record_api(task_id)


@router.post("/tasks/history-records/delete-by-status")
async def delete_task_history_records_by_status(payload: HistoryRecordBatchDeleteRequest):
    return await module_runtime.delete_task_history_records_by_status_api(payload.status, payload.tag)


@router.post("/tasks/{task_id}/ack_alert")
async def acknowledge_alert_api(task_id: str):
    return await module_task.acknowledge_alert_api(task_id)


@router.get("/tasks")
async def get_tasks_status(active_only: bool = False):
    return await module_task.get_tasks_status(active_only=active_only)
