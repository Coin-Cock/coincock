import asyncio

from main_app.frontend_i18n import frontend_i18n as fi18n
from methods.method_cancel_confirmation import settling_for_graceful_restart
from plans.grid_fill_evidence import (
    FINAL_GRID_ORDER_STATUSES,
    grid_terminal_fill_error,
    grid_terminal_fill_missing,
    reconcile_grid_snapshot,
)


async def settle_grid_orders(
    intervals, *, batch_cancel, cancel_one, fetch_snapshot, record_terminal,
    log_batch_error,
):
    """Stop live orders and book each final cumulative fill exactly once."""
    pending = []
    for interval in intervals:
        order = interval.get("active_order")
        if not isinstance(order, dict):
            continue
        snapshot = order.get("reconciled_snapshot") or {}
        if snapshot.get("status") in FINAL_GRID_ORDER_STATUSES and not grid_terminal_fill_missing(snapshot):
            await record_terminal(interval, order, snapshot)
        else:
            pending.append({"interval": interval, "order": order})

    attempted = len(pending)
    if not attempted:
        return [], 0, 0

    acknowledged = set()
    try:
        await batch_cancel(pending, acknowledged)
    except Exception as exc:
        log_batch_error(exc)

    for item in pending:
        order = item["order"]
        if str(order["order_id"]) not in acknowledged and "cancel_snapshot" not in item:
            try:
                snapshot = await cancel_one(order)
                if snapshot is not None:
                    item["cancel_snapshot"] = snapshot
            except Exception as exc:
                item["cancel_error"] = str(exc)

    attempt = 0
    while pending and (attempt < 3 or settling_for_graceful_restart()):
        if attempt:
            await asyncio.sleep(0.5)
        unresolved = []
        for item in pending:
            order = item["order"]
            snapshot = item.pop("cancel_snapshot", None)
            if snapshot is not None:
                snapshot = reconcile_grid_snapshot(order, snapshot)
            if snapshot is None or grid_terminal_fill_missing(snapshot):
                try:
                    snapshot = await fetch_snapshot(order, force_rest=True)
                except Exception as exc:
                    snapshot = {"status": "POLL_ERROR", "reason": str(exc)}
                if snapshot["status"] in {"POLL_ERROR", "UNKNOWN"}:
                    confirmed = order.get("reconciled_snapshot") or {}
                    if confirmed.get("status") in FINAL_GRID_ORDER_STATUSES:
                        snapshot = confirmed
            if snapshot["status"] in FINAL_GRID_ORDER_STATUSES and not grid_terminal_fill_missing(snapshot):
                await record_terminal(item["interval"], order, snapshot)
            else:
                item["last_snapshot"] = snapshot
                unresolved.append(item)
        pending = unresolved
        attempt += 1
        if attempt >= 3 and settling_for_graceful_restart():
            for item in pending:
                if item["last_snapshot"]["status"] in FINAL_GRID_ORDER_STATUSES:
                    continue
                try:
                    snapshot = await cancel_one(item["order"])
                    if snapshot is not None:
                        item["cancel_snapshot"] = snapshot
                except Exception as exc:
                    item["cancel_error"] = str(exc)

    errors = [
        _describe_unconfirmed(item["order"], item["last_snapshot"], item.get("cancel_error"))
        for item in pending
    ]
    return errors, attempted, attempted - len(pending)


def _describe_unconfirmed(order, snapshot, cancel_error):
    if grid_terminal_fill_missing(snapshot):
        return grid_terminal_fill_error(order, snapshot)
    return fi18n('ui.backend.text.grid_order_settlement_unconfirmed', {
        "p0": str(order["order_id"]),
        "p1": str(cancel_error or snapshot.get("reason") or snapshot.get("raw_status") or snapshot["status"]),
    })
