"""历史进程批量删除条件与匹配规则。"""
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

from fastapi import HTTPException
from main_modules.module_history_direction_codes import ALL_DIRECTION_CODES, DIRECTION_UNKNOWN

DIMENSIONS = {"terminal_status", "category", "direction", "task_type", "account", "time"}


def record_filter_values(record: Dict[str, Any], dimension: str) -> Set[str]:
    if dimension == "terminal_status":
        return {str(record.get("status") or "")}
    if dimension == "direction":
        fills = record.get("fills") or []
        directions = {str(fill.get("direction") or "") for fill in fills} if fills else {str(record.get("direction") or "")}
        return directions & (ALL_DIRECTION_CODES | {DIRECTION_UNKNOWN})
    if dimension == "account":
        return {json.dumps([
            str(record.get("exchange") or ""),
            str(record.get("account_id") or record.get("source_account_id") or record.get("account") or ""),
        ], ensure_ascii=False)}
    return {str(record.get(dimension) or "")}


def _utc_boundary(value: Any) -> datetime:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError("timezone required")
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail={"code": "history_delete_invalid_filter"})


def select_record_ids(
    records: List[Dict[str, Any]], criteria: Dict[str, Any], requested_ids: Optional[List[str]] = None,
) -> Set[str]:
    dimension = criteria.get("dimension")
    if dimension not in DIMENSIONS:
        raise HTTPException(status_code=400, detail={"code": "history_delete_invalid_filter"})
    if dimension == "time":
        start = _utc_boundary(criteria.get("start_time"))
        end = _utc_boundary(criteria.get("end_time"))
        if start > end:
            raise HTTPException(status_code=400, detail={"code": "history_delete_invalid_filter"})
    else:
        values = criteria.get("values")
        if not isinstance(values, list) or not values or any(not isinstance(value, str) or not value for value in values):
            raise HTTPException(status_code=400, detail={"code": "history_delete_invalid_filter"})
        values = set(values)
    requested = set(requested_ids) if requested_ids is not None else None
    selected = set()
    for record in records:
        record_id = record["id"]
        if requested is not None and record_id not in requested:
            continue
        if dimension == "time":
            matched = start <= _utc_boundary(record.get("record_time")) <= end
        else:
            matched = bool(record_filter_values(record, dimension).intersection(values))
        if matched:
            selected.add(record_id)
    return selected
