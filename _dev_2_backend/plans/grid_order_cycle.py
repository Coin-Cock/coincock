import asyncio
from math import isfinite
from typing import Any, Dict

from main_app.frontend_i18n import frontend_i18n as fi18n
from plans.grid_plan_common import (
    EPSILON,
    _build_terminal_order_reason_text,
    _is_post_only_terminal_reject,
    _to_float,
)
from plans.grid_runtime_intervals import _defer_directional_entry


async def run_grid_order_cycle(
    ctx: Dict[str, Any],
    current_price: float,
    *,
    read_price,
    refresh_stats,
    is_manual_stop_requested,
    resolve_stop_reason,
    poll_terminal_orders,
    check_take_profit_stop_loss,
    settle,
    drop_order,
    sync_fallback,
    record_fill,
    recover_post_only,
    replace_order,
    activate_intervals,
) -> None:
    task = ctx["task"]
    runtime = ctx["runtime"]
    stats = ctx["stats"]
    cancel_event = ctx["cancel_event"]
    pending_price_exit = None
    while True:
        last_price = runtime.get("last_price", current_price)
        quoted_price = await read_price()
        has_fresh_price = isfinite(quoted_price) and quoted_price > 0
        if has_fresh_price:
            current_price = quoted_price
            runtime["last_price"] = current_price
            runtime["running_price"] = current_price
        else:
            current_price = last_price

        refresh_stats(ctx, current_price)

        if is_manual_stop_requested(task) or cancel_event.is_set():
            await settle(
                ctx,
                reason_kind="STOP",
                reason_text=resolve_stop_reason(task),
                current_price=current_price,
            )
            return

        terminal_orders, poll_error = await poll_terminal_orders(ctx, current_price, last_price)
        awaiting_fill = any((interval.get("active_order") or {}).get("fill_evidence_checks") for interval in runtime["intervals"])
        if has_fresh_price and awaiting_fill and ctx["grid_type"] == "NEUTRAL" and pending_price_exit is None:
            pending_price_exit = check_take_profit_stop_loss(ctx, current_price, last_price, price_only=True)
        triggered_exit = None
        if not awaiting_fill:
            triggered_exit = pending_price_exit
            if triggered_exit is None and has_fresh_price:
                triggered_exit = check_take_profit_stop_loss(ctx, current_price, last_price)
        if triggered_exit:
            reason_kind, reason_text = triggered_exit
            await settle(
                ctx,
                reason_kind=reason_kind,
                reason_text=reason_text,
                current_price=current_price,
            )
            return

        if poll_error:
            reason_kind, reason_text = "ERROR", poll_error
            if pending_price_exit:
                reason_kind, trigger_reason = pending_price_exit
                reason_text = fi18n('ui.backend.text.progress_with_summary', {'p0': trigger_reason, 'p1': poll_error})
            await settle(
                ctx,
                reason_kind=reason_kind,
                reason_text=reason_text,
                current_price=current_price,
            )
            return

        if awaiting_fill:
            await asyncio.sleep(1.0)
            continue

        for item in terminal_orders:
            interval = item["interval"]
            order_meta = item["order"]
            snapshot = item["snapshot"]
            interval["active_order"] = None
            await drop_order(ctx["task_id"], ctx, order_meta)
            sync_fallback(stats, order_meta, snapshot)

            filled_coin = _to_float(snapshot.get("filled_coin"), 0.0)
            if filled_coin > EPSILON:
                record_fill(ctx, interval, order_meta, snapshot)

            if snapshot["status"] in {"CANCELLED", "FAILED"}:
                if _is_post_only_terminal_reject(order_meta, snapshot):
                    try:
                        if not has_fresh_price and _defer_directional_entry(runtime, interval, quoted_price):
                            continue
                        await recover_post_only(ctx, interval, order_meta, snapshot)
                        continue
                    except Exception as exc:
                        await settle(
                            ctx,
                            reason_kind="ERROR",
                            reason_text=fi18n('ui.backend.text.plan_both_grid01_run_013', {'p0': str(exc)}),
                            current_price=current_price,
                        )
                        return
                reason_text = _build_terminal_order_reason_text(order_meta, snapshot)
                await settle(
                    ctx,
                    reason_kind="ERROR",
                    reason_text=reason_text,
                    current_price=current_price,
                )
                return

            try:
                if not has_fresh_price and _defer_directional_entry(runtime, interval, quoted_price):
                    continue
                await replace_order(ctx, interval)
            except Exception as exc:
                await settle(
                    ctx,
                    reason_kind="ERROR",
                    reason_text=fi18n('ui.backend.text.plan_both_grid01_run_013', {'p0': str(exc)}),
                    current_price=current_price,
                )
                return

        try:
            if has_fresh_price:
                await activate_intervals(
                    ctx,
                    last_price=last_price,
                    current_price=current_price,
                )
        except Exception as exc:
            await settle(
                ctx,
                reason_kind="ERROR",
                reason_text=fi18n('ui.backend.text.plan_both_grid01_run_013', {'p0': str(exc)}),
                current_price=current_price,
            )
            return

        refresh_stats(ctx, current_price)
        await asyncio.sleep(1.0)
