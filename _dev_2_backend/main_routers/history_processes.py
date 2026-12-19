"""Asset-overview historical process endpoints."""

from fastapi import APIRouter, HTTPException
from typing import List, Literal, Optional
from pydantic import BaseModel, Field

from main_app.schemas import (
    HistoryProcessColumnsRequest,
    HistoryProcessSettingsRequest,
    HistoryProcessSortRequest,
)
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules import module_history_processes


router = APIRouter()


class HistoryDeletionFilter(BaseModel):
    dimension: Literal["terminal_status", "category", "direction", "task_type", "account", "time"]
    values: List[str] = Field(default_factory=list)
    start_time: Optional[str] = None
    end_time: Optional[str] = None


class HistoryDeletionRequest(HistoryDeletionFilter):
    record_ids: List[str]


@router.get("/history-processes")
def get_history_processes_api(page: int = 1, page_size: int = 50, manual_refresh: bool = False):
    return module_history_processes.build_page_response(page, page_size, manual_refresh=manual_refresh)


@router.get("/history-processes/settings")
def get_history_process_settings_api():
    return module_history_processes.build_settings_response()


@router.delete("/history-processes")
def delete_history_processes_api(payload: HistoryDeletionRequest):
    return module_history_processes.delete_records(
        criteria=payload.model_dump(exclude={"record_ids"}), record_ids=payload.record_ids,
    )


@router.get("/history-processes/deletion-options")
def get_history_deletion_options_api():
    return module_history_processes.build_deletion_options()


@router.post("/history-processes/deletion-preview")
def preview_history_deletion_api(payload: HistoryDeletionFilter):
    return module_history_processes.preview_deletion(payload.model_dump())


@router.delete("/history-processes/records/{record_id}")
def delete_history_process_api(record_id: str, confirm_references: bool = False):
    return module_history_processes.delete_records(record_id, confirm_references=confirm_references)


@router.post("/history-processes/settings")
def update_history_process_settings_api(payload: HistoryProcessSettingsRequest):
    record_demo_trades = payload.record_demo_trades
    if record_demo_trades is None:
        record_demo_trades = payload.recordDemoTrades
    if record_demo_trades is None:
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.history_process_settings_missing"))
    return module_history_processes.update_settings(
        record_demo_trades,
        delete_demo_records=bool(payload.delete_demo_records or payload.deleteDemoRecords),
    )


@router.post("/history-processes/columns")
def update_history_process_columns_api(payload: HistoryProcessColumnsRequest):
    columns = payload.columns
    if columns is None:
        columns = payload.column_order
    if columns is None:
        columns = payload.columnOrder
    return module_history_processes.update_column_order(columns)


@router.post("/history-processes/sort")
def update_history_process_sort_api(payload: HistoryProcessSortRequest):
    sort_key = payload.key or payload.sort_key or payload.sortKey
    page_size = payload.page_size if payload.page_size is not None else payload.pageSize
    return module_history_processes.update_sort_state(
        sort_key,
        payload.direction,
        page=payload.page or 1,
        page_size=page_size or 50,
    )
