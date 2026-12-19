"""CF01/02 仓位合并：由计划循环在新一轮统计前串行提交。"""

from main_app.log_text import log_message
import base64
import binascii
import json
import hashlib
import secrets
import time
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StrictInt

from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules.module_record_id import take_record_id
from main_modules.task_execution_state import RUNNERS
from main_modules.task_stop_reason import StopSource, request_task_stop
from plans.PlanTray import bind_task, export_plan_trays_to_plan_state
from plans.cfswing_common import as_bool, is_entry_order_like
from plans.cfswing_fill_accounting import read_child_fill
from plans.terminal_control import is_plan_stopping

router = APIRouter()
PLAN_TYPES = {"plan_both_CFswing01", "plan_both_CFswing02"}
TERMINAL = {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED"}
_pending = {}
_operations = {}
MERGE_WAIT_SECONDS = 180


def is_slot_merging(parent, slot_index=None):
    context = parent.get("plan_state", {}).get("slot_merge_context", {})
    return bool(context.get("active") and (slot_index is None or slot_index in context["slot_indices"]))


def _snapshot(slots, children):
    grouped = {slot["index"]: [] for slot in slots}
    for child_id, row in children.items():
        index = row.get("params", {}).get("_si")
        if index in grouped:
            grouped[index].append(child_id)
    return [[slot["index"] for slot in slots], [[slot["index"], hashlib.sha256(
        json.dumps(slot, sort_keys=True, ensure_ascii=True).encode("utf-8")
    ).hexdigest(), sorted(grouped[slot["index"]])] for slot in slots]]


class MergeRequest(BaseModel):
    slot_indices: list[StrictInt]
    revision: StrictInt
    selection_token: str


def reject(code, **details):
    raise HTTPException(409, detail={"code": code, **details})


def build_merge_preview(plan_id, tasks_db):
    parent = tasks_db.get(plan_id)
    if not parent or parent.get("strategy_name") not in PLAN_TYPES:
        reject("merge_plan_unavailable")
    if parent.get("status") != "RUNNING" or is_plan_stopping(parent):
        reject("merge_plan_unavailable")
    state = parent["plan_state"]
    slots = sorted(state["slots"], key=lambda row: row["index"])
    children = {key: row for key, row in tasks_db.items() if row.get("parent_id") == plan_id}
    snapshot = _snapshot(slots, children)
    token = base64.urlsafe_b64encode(json.dumps(snapshot, ensure_ascii=True).encode("utf-8")).decode("ascii")
    return {
        "selection_token": token,
        "plan_state": {"slots": [{"index": slot["index"], "title": slot.get("title", ""),
                                 "has_pending_config": bool(slot.get("tasks"))} for slot in slots],
                       "slots_data": {str(slot["index"]): {key: state.get("slots_data", {}).get(str(slot["index"]), {}).get(key, 0)
                                      for key in ("net_qty", "avg_price")} for slot in slots},
                       "slot_merge_revision": state.get("slot_merge_revision", 0)},
        "tasks": {key: {"task_id": key, "parent_id": plan_id,
                        "status": "SETTLING" if key in RUNNERS and row.get("status") in TERMINAL else row.get("status"),
                        "params": {"_si": row.get("params", {}).get("_si")}}
                  for key, row in children.items()},
    }


@router.get("/plans/{plan_id}/slots/merge-preview")
async def get_merge_preview(plan_id: str):
    from main_modules.module_plan import ACTIVE_TASKS

    return build_merge_preview(plan_id, ACTIVE_TASKS)


@router.post("/plans/{plan_id}/slots/merge")
async def request_merge(plan_id: str, payload: MergeRequest):
    from main_modules.module_plan import ACTIVE_TASKS

    parent = ACTIVE_TASKS.get(plan_id)
    if not parent or parent.get("strategy_name") not in PLAN_TYPES:
        reject("merge_plan_unavailable")
    if parent.get("status") != "RUNNING" or is_plan_stopping(parent):
        reject("merge_plan_unavailable")
    if plan_id in _pending and _pending[plan_id]["status"] not in {"COMPLETED", "FAILED"}:
        reject("merge_in_progress")
    _validate_selection(plan_id, payload, ACTIVE_TASKS)
    operation = {"operation_id": secrets.token_hex(8), "status": "QUEUED", "payload": payload,
                 "deadline": time.monotonic() + MERGE_WAIT_SECONDS}
    _pending[plan_id] = operation
    _operations[(plan_id, operation["operation_id"])] = operation
    return {"operation_id": operation["operation_id"], "status": operation["status"]}


@router.get("/plans/{plan_id}/slots/merge-status/{operation_id}")
async def get_merge_status(plan_id: str, operation_id: str):
    operation = _operations.get((plan_id, operation_id))
    if not operation:
        raise HTTPException(404, detail={"code": "merge_operation_missing"})
    return {key: operation[key] for key in ("operation_id", "status", "result", "error") if key in operation}


def abort_pending_merge(plan_id, tasks_db):
    operation = _pending.get(plan_id)
    if operation and operation["status"] not in {"COMPLETED", "FAILED"}:
        operation.update(status="FAILED", error={"code": "merge_plan_unavailable"})
    if plan_id in tasks_db:
        tasks_db[plan_id].get("plan_state", {}).pop("slot_merge_context", None)


def process_pending_merge(plan_id, tasks_db, events, logic):
    operation = _pending.get(plan_id)
    if operation is None or operation["status"] in {"COMPLETED", "FAILED"}:
        return
    payload = operation["payload"]
    try:
        parent, state, selected, slot_map, children = _validate_selection(plan_id, payload, tasks_db)
        if time.monotonic() > operation["deadline"]:
            reject("merge_timeout")
        if operation["status"] == "QUEUED":
            state["slot_merge_context"] = {"active": True, "slot_indices": selected}
            operation["status"] = "CANCELLING"
            logic["dlog"](f"CFSWING-{plan_id}", log_message(
                'plans_cfswing_slot_merge.process_pending_merge_03',
                f"{selected}",
                f"{selected[0]}",
            ))
        waiting = []
        for row in children:
            child_id = row["task_id"]
            if row.get("status") not in TERMINAL:
                if row.get("status") in {"WAITING_DISPATCH", "WAITING_CONFIG"} and child_id not in RUNNERS:
                    request_task_stop(row, None, StopSource.PLAN_SLOT_MERGE)
                    row.update(status="CANCELLED", end_time=datetime.now(timezone.utc).isoformat())
                else:
                    event = events.get(child_id)
                    if event is None:
                        reject("merge_cancel_unavailable", task_id=child_id)
                    request_task_stop(row, event, StopSource.PLAN_SLOT_MERGE)
                    operation.setdefault("cancel_requested", set()).add(child_id)
                    waiting.append(child_id)
            if child_id in RUNNERS:
                waiting.append(child_id)
            elif row.get("status") == "FAILED" and child_id in operation.get("cancel_requested", set()):
                reject("merge_cancel_unavailable", task_id=child_id)
        if waiting:
            if operation.get("waiting") != sorted(set(waiting)):
                operation["waiting"] = sorted(set(waiting))
                logic["dlog"](f"CFSWING-{plan_id}", log_message(
                    'plans_cfswing_slot_merge.process_pending_merge_02',
                    f"{operation['waiting']}",
                ))
            return
        operation["status"] = "WAITING_DATA"
        result = merge_slots(plan_id, payload, tasks_db, events, logic)
    except Exception as exc:
        if isinstance(exc, HTTPException) and isinstance(exc.detail, dict) and exc.detail.get("code") == "merge_data_incomplete":
            if time.monotonic() <= operation["deadline"]:
                operation["status"] = "WAITING_DATA"
                return
        logic["dlog"](f"CFSWING-{plan_id}", log_message(
            'plans_cfswing_slot_merge.process_pending_merge_01',
            f"{getattr(exc, 'detail', str(exc))}",
        ))
        operation.update(status="FAILED", error=exc.detail if isinstance(exc, HTTPException) and isinstance(exc.detail, dict) else {"code": "merge_failed"})
        if plan_id in tasks_db:
            tasks_db[plan_id]["plan_state"].pop("slot_merge_context", None)
    else:
        operation.update(status="COMPLETED", result=result)
        tasks_db[plan_id]["plan_state"].pop("slot_merge_context", None)


def _account(children, old_state, direction):
    """沿用计划逐笔统计语义，直接读取终态成交，避免引用上一轮快照。"""
    entry = cost = closed = close_value = Decimal("0")
    realized = Decimal(str(old_state.get("merge_realized_pnl", 0)))
    long = direction in {"LONG", "OPEN_LONG"}
    for child in sorted(children, key=lambda row: row.get("creation_time") or "0"):
        params = child.get("params", {})
        wick = child.get("strategy_name", "").lower() == "wick"
        if child.get("status") == "FAILED" and child.get("error"):
            error = str(child["error"])
            if any(key in error for key in ("order_fill_missing_", "order_cancel_unconfirmed", "order_outcome_unknown")):
                reject("merge_data_incomplete")
        if wick:
            if as_bool(params.get("s2_enable")):
                opening, priced_opening, opening_cost = read_child_fill(child, wick_step="s2")
                if opening != priced_opening:
                    reject("merge_data_incomplete")
                entry += opening
                cost += opening_cost
            if not as_bool(params.get("s1_enable")):
                continue
            qty, priced_qty, value = read_child_fill(child, wick_step="s1")
        else:
            qty, priced_qty, value = read_child_fill(child)
            if qty != priced_qty or (
                qty == 0 and child.get("status") == "COMPLETED" and Decimal(str(params.get("amount") or 0)) > 0
            ):
                reject("merge_data_incomplete")
            if is_entry_order_like(params, "LONG" if long else "SHORT"):
                entry += qty
                cost += value
                continue
            if not (str(params.get("action", "")).upper() == "CLOSE"
                    or str(params.get("_tk", "")) in {"ct", "cb", "2t", "2b", "2s", "cx", "2x"}
                    or str(params.get("side", "")).upper() == ("SELL" if long else "BUY")):
                continue
        if qty > 0:
            if qty != priced_qty or value <= 0 or closed + qty > entry:
                reject("merge_data_incomplete")
            avg = cost / entry if entry else Decimal("0")
            price = value / qty
            realized += (price - avg if long else avg - price) * qty
            closed += qty
            close_value += value
    remaining = entry - closed
    if not all(value.is_finite() for value in (entry, cost, closed, close_value, realized)) or remaining < 0 or (entry > 0 and cost <= 0):
        reject("merge_data_incomplete")
    return {
        "qty": remaining, "price": cost / entry if entry else Decimal("0"), "realized": realized,
        "closed": closed + Decimal(str(old_state.get("merge_closed_qty", 0))),
        "close_value": close_value + Decimal(str(old_state.get("merge_closed_value", 0))),
    }


def _validate_selection(plan_id, payload, tasks_db):
    parent = tasks_db[plan_id]
    state = parent["plan_state"]
    if parent.get("status") != "RUNNING" or is_plan_stopping(parent):
        reject("merge_plan_unavailable")
    if payload.revision != state.get("slot_merge_revision", 0):
        reject("merge_state_changed", reason="revision", expected=state.get("slot_merge_revision", 0), received=payload.revision)
    selected = sorted(set(payload.slot_indices))
    if len(selected) < 2 or len(selected) != len(payload.slot_indices):
        reject("merge_selection_invalid")
    slots = sorted(state["slots"], key=lambda row: row["index"])
    if len({slot["index"] for slot in slots}) != len(slots):
        reject("merge_state_changed", reason="duplicate_slot_indices")
    slot_map = {slot["index"]: slot for slot in slots}
    if any(index not in slot_map for index in selected):
        reject("merge_state_changed", reason="selected_slot_missing")
    if parent.get("command") or parent.get("command_queue") or state.get("mass_close_context", {}).get("active"):
        reject("merge_close_in_progress")
    children = [row for row in tasks_db.values() if row.get("parent_id") == plan_id]
    if any(row.get("params", {}).get("_si") not in {*slot_map, 99999, None} for row in children):
        reject("merge_state_changed", reason="unassigned_children", tasks=[row["task_id"] for row in children
            if row.get("params", {}).get("_si") not in {*slot_map, 99999, None}])
    affected_children = [row for row in children if row.get("params", {}).get("_si") in selected]
    snapshot = _snapshot(slots, {row["task_id"]: row for row in children})
    expected = [snapshot[0], [row for row in snapshot[1] if row[0] in selected]]
    submitted_slots = {}
    try:
        submitted = json.loads(base64.b64decode(payload.selection_token, altchars=b"-_", validate=True).decode("utf-8"))
        if not isinstance(submitted, list) or len(submitted) != 2 or not isinstance(submitted[1], list):
            raise ValueError("Invalid merge snapshot")
        if any(not isinstance(row, list) or len(row) != 3 for row in submitted[1]):
            raise ValueError("Invalid merge slot snapshot")
        submitted_slots = {row[0]: row for row in submitted[1]}
        matches_selection = [submitted[0], [submitted_slots[index] for index in selected]] == expected
    except (ValueError, TypeError, KeyError, IndexError, binascii.Error):
        matches_selection = False
    if not matches_selection:
        reject("merge_state_changed", reason="selection_snapshot",
               expected_task_ids={row[0]: row[2] for row in expected[1]},
               received_task_ids={index: submitted_slots[index][2] for index in selected
                                  if index in submitted_slots and len(submitted_slots[index]) == 3})
    data = state.get("slots_data", {})
    if any(value.get("slot_mass_close_context", {}).get("active")
           or value.get("manual_close_mode") in {"CHASE", "MARKET"} for value in data.values()):
        reject("merge_close_in_progress")
    return parent, state, selected, slot_map, affected_children


def merge_slots(plan_id, payload, tasks_db, events, logic):
    parent, state, selected, slot_map, affected_children = _validate_selection(plan_id, payload, tasks_db)
    slots = sorted(state["slots"], key=lambda row: row["index"])
    children = [row for row in tasks_db.values() if row.get("parent_id") == plan_id]
    data = state.get("slots_data", {})
    if any(row.get("status") not in TERMINAL or row["task_id"] in RUNNERS for row in affected_children):
        reject("merge_data_incomplete")
    direction = parent["params"]["direction"]
    accounts = {index: _account(
        [row for row in affected_children if row["params"]["_si"] == index],
        data.get(str(index), {}), direction,
    ) for index in selected}
    qty = sum((row["qty"] for row in accounts.values()), Decimal("0"))
    price = sum((row["qty"] * row["price"] for row in accounts.values()), Decimal("0")) / qty if qty else Decimal("0")
    realized = sum((row["realized"] for row in accounts.values()), Decimal("0"))
    if qty > 0 and not slot_map[selected[0]].get("auto_close_orders_paused", False) and parent["strategy_name"].endswith("02"):
        targets = logic["cfs02_resolve_slot_targets"](
            float(price), slot_map[selected[0]], direction in {"LONG", "OPEN_LONG"},
            logic["cfs02_get_plan_baseline_mode"](parent["params"]),
        )
        if any(targets[key] is None or targets[key] <= 0 for key in ("sl_price", "sl_ratio", "tp_price", "tp_ratio")):
            reject("merge_protection_invalid")
    removed = set(selected[1:])
    survivors = [slot for slot in slots if slot["index"] not in removed]
    mapping = {slot["index"]: index + 1 for index, slot in enumerate(survivors)}
    mapping[99999] = 99999
    affected = set(selected) | {old for old, new in mapping.items() if old != new}
    target = mapping[selected[0]]
    new_slots = deepcopy(survivors)
    new_data = {str(mapping[int(key)]): deepcopy(value) for key, value in data.items() if int(key) in mapping}
    for old, new in mapping.items():
        if str(new) in new_data:
            new_data[str(new)]["index"] = new
    for slot in new_slots:
        old = slot["index"]
        slot["index"] = mapping[old]
        if old == selected[0]:
            slot.update(tasks=[], status="RUNNING")
            if qty == 0:
                slot["isLocked"] = True
            slot["quota"] = float(sum((Decimal(str(slot_map[index].get("quota") or 0)) for index in selected), Decimal("0")))
    new_data[str(target)] = {
        "index": target,
        "net_qty": float(qty), "pnl_net_qty": float(qty), "avg_price": float(price),
        "realized_pnl": float(realized),
        "merge_realized_pnl": float(realized),
        "merge_closed_qty": float(sum(row["closed"] for row in accounts.values())),
        "merge_closed_value": float(sum(row["close_value"] for row in accounts.values())),
        "auto_derived": False, "active_dynamic_orders": {}, "entry_ended": True,
        "entry_status": "COMPLETED", "entry_filled": float(qty), "close_filled": 0,
        "auto_close_orders_paused": slot_map[selected[0]].get("auto_close_orders_paused", False),
        "merge_closed": qty == 0,
    }
    now = datetime.now(timezone.utc).isoformat()
    child_id = take_record_id("t")
    for slot in new_slots:
        if slot["index"] == target and slot.get("title_auto") is True:
            slot["title_refresh_entry_id"] = child_id
    kind = "ce" if parent["strategy_name"].endswith("01") else "2e"
    params = {**parent["params"], "strategy_name": "manual_entry", "_si": target,
              "_ti": 0, "_tk": kind, "action": "OPEN", "futuresAction": "OPEN",
              "side": "BUY" if direction in {"LONG", "OPEN_LONG"} else "SELL",
              "amount": float(qty), "entry_price": float(price), "orderMode": "BY_BASE"}
    params["symbol"] = parent["params"]["symbol"].split("/")[0]
    params["futuresSide"] = params["side"]
    manual = {"task_id": child_id, "parent_id": plan_id, "strategy_name": "manual_entry",
              "status": "COMPLETED", "params": params, "creation_time": now, "end_time": now,
              "progress": fi18n("ui.backend.text.manual_entry_recorded", {"p0": float(qty), "p1": float(price)}),
              "realtime_stats": {"filled_qty": float(qty), "filled_price": float(price),
                                 "real_filled": float(qty), "avg_price": float(price), "fee": 0,
                                 "filled_direction": direction, "actual_filled_direction": direction,
                                 "fee_currency": parent["params"].get("quote_currency", "")}}
    # 先保全历史进程；失败时尚未改动任何仓位和子任务。
    from main_modules import module_history_processes
    module_history_processes.ensure_records_ready_before_delete(
        [row["task_id"] for row in affected_children], tasks_db,
    )
    new_state = {**state, "slots": new_slots, "slots_data": new_data,
                 "slot_merge_revision": payload.revision + 1,
                 "tr": [dict(tray, s=mapping[tray["s"]]) for tray in state.get("tr", [])
                        if tray["s"] not in selected and tray["s"] in mapping]}
    new_state.pop("slot_merge_context", None)
    staged = dict(tasks_db)
    staged[plan_id] = {**parent, "plan_state": new_state}
    for row in affected_children:
        staged.pop(row["task_id"], None)
    for row in children:
        old = row.get("params", {}).get("_si")
        if old in mapping and old not in selected:
            staged[row["task_id"]] = {**row, "params": {**row["params"], "_si": mapping[old]}}
    staged[child_id] = manual
    bind_task(staged, plan_id, target, 0, kind, child_id, "COMPLETED")
    export_plan_trays_to_plan_state(staged, plan_id)
    invalidated = []
    deleted_ids = {child["task_id"] for child in affected_children}
    for row in list(staged.values()):
        if row.get("strategy_name") != "controlprocess" or row.get("status") in TERMINAL:
            continue
        targets = row.get("params", {}).get("controlTargets", [])
        if any((item.get("targetPlanId") == plan_id and item.get("targetSlotIndex") in affected)
               or item.get("id") in deleted_ids for item in targets):
            staged[row["task_id"]] = {**row, "status": "FAILED", "end_time": now,
                "target_invalidated_by_merge": True,
                "error": fi18n("ui.backend.text.cf_merge_target_lost"),
                "progress": fi18n("ui.backend.text.cf_merge_target_lost")}
            invalidated.append(row["task_id"])
    # 持久化失败时不发布任何内存改动；提交阶段不让出事件循环。
    from main_modules import module_history_records, module_runtime
    for ctrl_id in invalidated:
        module_history_records.stamp_terminal_retention_metadata(ctrl_id, staged)
    module_history_records.persist_snapshot(staged, force=True)
    for old_id in deleted_ids:
        tasks_db.pop(old_id)
        events.pop(old_id, None)
    module_runtime._register_deleted_record_tombstones(sorted(deleted_ids))
    for task_key, row in staged.items():
        previous = tasks_db.get(task_key)
        if previous is not None and previous is not row:
            previous.update(row)
        elif previous is None:
            tasks_db[task_key] = row
    for ctrl_id in invalidated:
        event = events.get(ctrl_id)
        if event is not None:
            event.set()
    result = {"slot_index": target, "quantity": float(qty), "average_price": float(price),
              "realized_pnl": float(realized), "mapping": mapping, "invalidated_ctrl": invalidated}
    logic["dlog"](f"CFSWING-{plan_id}", log_message(
        'plans_cfswing_slot_merge.merge_slots_01',
        f"{accounts}",
        f"{sorted(removed, reverse=True)}",
        f"{result}",
        f"{selected[0]}",
        f"{slot_map[selected[0]]}",
        f"{[row['task_id'] for row in affected_children]}",
        f"{child_id}",
    ))
    return result
