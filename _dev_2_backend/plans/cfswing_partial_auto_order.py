from methods.method_fill_completion import has_reached_fill_target
from plans.PlanTray import (
    TRAY_FILLED_FLAG_KEY,
    TRAY_KIND_CF01_BE,
    TRAY_KIND_CF01_EXIT,
    TRAY_KIND_CF01_TP,
    TRAY_KIND_CF02_BE,
    TRAY_KIND_CF02_EXIT,
    TRAY_KIND_CF02_SL,
    TRAY_KIND_CF02_TP,
    bind_task,
    list_plan_trays,
    recycle_tray,
)
from plans.cfswing_fill_accounting import CfSwingSlotFills, ZERO, positive_fill_number, read_child_fill


_AUTO_TRAYS = {
    TRAY_KIND_CF01_TP: (TRAY_KIND_CF01_EXIT, "tp", "TP"),
    TRAY_KIND_CF01_BE: (TRAY_KIND_CF01_EXIT, "break_even", "BE"),
    TRAY_KIND_CF02_SL: (TRAY_KIND_CF02_EXIT, "sl", "SL"),
    TRAY_KIND_CF02_TP: (TRAY_KIND_CF02_EXIT, "tp", "TP"),
    TRAY_KIND_CF02_BE: (TRAY_KIND_CF02_EXIT, "break_even", "BE"),
}
_PARTIAL_AUTO_ORDER_TRANSFERS = "_partial_auto_order_transfers"
REPLACING_AUTO_ORDER = "_replacing_auto_order"


def _enabled(value):
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def remaining_auto_order_quantity(child):
    target = positive_fill_number(child["params"].get("amount"))
    return float(max(0, target - read_child_fill(child)[0]))


def read_cfswing_close_fill(child, direction, *, tray_kind=None):
    params = child["params"]
    if child.get("strategy_name") == "wick":
        return read_child_fill(child, wick_step="s1") if _enabled(params.get("s1_enable")) else (ZERO, ZERO, ZERO)
    if _enabled(params.get("is_entry_order")):
        return ZERO, ZERO, ZERO

    action = str(params.get("action", "")).upper()
    is_auto = _enabled(params.get("_is_automated"))
    if action == "CLOSE" or (is_auto and (tray_kind or params.get("_tk")) in _AUTO_TRAYS):
        return read_child_fill(child)

    close_side = {"LONG": "SELL", "OPEN_LONG": "SELL", "SHORT": "BUY", "OPEN_SHORT": "BUY"}.get(direction)
    side = str(params.get("side") or child.get("side") or "").upper()
    if not is_auto and action != "OPEN" and side == close_side:
        return read_child_fill(child)
    return ZERO, ZERO, ZERO


def _record_slot_close_fills(tasks_db, plan_id, slot_index, slot_state):
    plan = tasks_db[plan_id]
    direction = str(plan["params"].get("direction", "")).upper()
    fills = CfSwingSlotFills(ZERO, direction in {"LONG", "OPEN_LONG"})
    for task in tasks_db.values():
        if task.get("parent_id") == plan_id and task["params"].get("_si") == slot_index:
            fills.add_close(read_cfswing_close_fill(task, direction))
    slot_state["close_filled"] = float(fills.close_qty)
    slot_state["close_avg_price"] = float(fills.close_avg)


def finalize_partial_auto_order(tasks_db, child):
    replacing = child.pop(REPLACING_AUTO_ORDER, False)
    if not child.get("parent_id") or child.get("status") not in {"PARTIAL", "CANCELLED"}:
        return
    params = child.get("params") or {}
    source_kind = params.get("_tk")
    tray_type = _AUTO_TRAYS.get(source_kind)
    if not tray_type or not _enabled(params.get("_is_automated")):
        return

    quantity, _, _ = read_child_fill(child)
    if not quantity:
        return
    if child["status"] == "CANCELLED" and has_reached_fill_target(quantity, params.get("amount")):
        return

    manual_kind, strategy, label = tray_type
    plan_id = child["parent_id"]
    slot_index, source_index = params["_si"], params["_ti"]
    child_id = child["task_id"]
    trays = list_plan_trays(tasks_db, plan_id)
    source = next(
        (
            tray for tray in trays if (tray["s"], tray["i"], tray["k"], tray.get("t"))
            == (slot_index, source_index, source_kind, child_id)
        ),
        None,
    )
    if source is None:
        return
    destination_index = max(
        (tray["i"] for tray in trays if tray["s"] == slot_index and tray["k"] == manual_kind),
        default=100,
    ) + 1

    slot_state = tasks_db[plan_id]["plan_state"].get("slots_data", {}).get(str(slot_index))
    if slot_state is not None:
        _record_slot_close_fills(tasks_db, plan_id, slot_index, slot_state)
    bind_task(tasks_db, plan_id, slot_index, destination_index, manual_kind, child_id, "PARTIAL")
    params.update(_ti=destination_index, _tk=manual_kind)
    child["status"] = "PARTIAL"
    source.pop(TRAY_FILLED_FLAG_KEY, None)
    source.pop("_manual_replenishment", None)
    recycle_tray(tasks_db, plan_id, slot_index, source_index, source_kind)

    if not replacing and slot_state and strategy in slot_state.get("strategy_states", {}):
        transfers = slot_state.setdefault(_PARTIAL_AUTO_ORDER_TRANSFERS, {})
        transfers[strategy] = transfers.get(strategy, 0.0) + float(quantity)

    from exchanges.utils import build_task_runtime_log_tag, dlog
    from main_app.log_text import log_message

    dlog(
        build_task_runtime_log_tag(child["strategy_name"], child_id),
        log_message(
            "plans_cfswing_partial_auto_order.transfer", slot_index, label, source_index, destination_index,
        ),
    )


def account_for_auto_order_transfers(slot_state):
    transfers = slot_state.pop(_PARTIAL_AUTO_ORDER_TRANSFERS, {})
    for strategy, quantity in transfers.items():
        strategy_state = slot_state["strategy_states"][strategy]
        strategy_state["last_spawn_qty"] = max(0.0, strategy_state["last_spawn_qty"] - quantity)
        if strategy == "tp":
            slot_state["tp_switch_pending"] = False
