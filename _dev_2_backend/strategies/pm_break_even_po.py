"""Fixed-price Post-Only execution for prediction-market break-even closing."""

import asyncio
from strategies.order_submission import submit_prepared_order
from decimal import Decimal, ROUND_CEILING
from exchanges.fill_confirmation import FillEvidenceError
from strategies.pm_fill_accounting import merge_pm_fill, require_pm_fill
from methods.method_cancel_confirmation import confirm_order_cancel

from main_app.frontend_i18n import frontend_i18n as fi18n
from predictionMarkets.models import PredictionMarketInstrumentInput, PredictionMarketOrderPreviewRequest
from strategies.pm_shared import (
    PM_TASK_COMPLETION_RATIO,
    pm_apply_preview_target_rules,
    pm_extract_fill_snapshot,
    pm_extract_order_detail_avg_price,
    pm_extract_order_detail_fill_qty,
    pm_mark_task_completed,
    pm_touch,
    pm_utc_now_iso,
)


async def execute_recovery_post_only(task, ctx, cancel_event, *, amount, order_mode, hard_stop, log_tag):
    snapshot = await asyncio.to_thread(ctx.provider.fetch_market_snapshot, ctx.token_id, ctx.account_id)
    tick = Decimal(str(snapshot.tick_size))
    price = (Decimal(str(hard_stop)) / tick).to_integral_value(rounding=ROUND_CEILING) * tick
    request = PredictionMarketOrderPreviewRequest(
        provider_id=ctx.provider.provider_id,
        account_id=ctx.account_id,
        instrument=PredictionMarketInstrumentInput(token_id=ctx.token_id, outcome=ctx.outcome_side or None),
        side="SELL", execution_mode="LIMIT", validity_type="GTC", post_only=True,
        order_mode=order_mode, limit_price=float(price), amount=amount,
    )
    preview = await asyncio.to_thread(ctx.provider.preview_order, request)
    preview, target_qty, _, _ = await pm_apply_preview_target_rules(
        ctx, preview, side="SELL", amount=amount, order_mode=order_mode,
        log_tag=log_tag, fetch_position_for_sell=True,
    )
    stats = task["realtime_stats"]
    stats.update(state="ORDER_PLACED", price_target=float(price), target_qty=float(target_qty), post_only=True)
    task.update(executionMode="LIMIT", execution_mode="LIMIT", postOnly=True, post_only=True,
                validityType="GTC", validity_type="GTC", limit_price=float(price))
    pm_touch(task)
    if cancel_event.is_set():
        return
    response = await submit_prepared_order(asyncio.to_thread, ctx.provider.submit_order, request, preview, log_tag)
    order_id = response.get("provider_order_id")
    filled_qty, avg_price = pm_extract_fill_snapshot(response)
    stats.update(filled_qty=float(filled_qty), filled_price=avg_price, avg_price=avg_price)
    if filled_qty > 0:
        stats["execution_identity"] = "maker"
    task["provider_order_id"] = order_id

    def update_fill(detail):
        nonlocal filled_qty, avg_price
        observed_qty = pm_extract_order_detail_fill_qty(detail)
        filled_qty, avg_price = merge_pm_fill(filled_qty, avg_price, observed_qty, pm_extract_order_detail_avg_price(detail))
        stats.update(filled_qty=float(filled_qty), filled_price=avg_price, avg_price=avg_price)
        if filled_qty > 0:
            stats["execution_identity"] = "maker"
        pm_touch(task)

    async def confirm_fill(expects_fill):
        nonlocal filled_qty, avg_price
        filled_qty, avg_price = await require_pm_fill(
            order_id, filled_qty, avg_price,
            lambda: asyncio.to_thread(ctx.provider.get_order_details, order_id, ctx.account_id, log_tag),
            lambda detail: (pm_extract_order_detail_fill_qty(detail), pm_extract_order_detail_avg_price(detail)),
            expects_fill=expects_fill,
        )
        stats.update(filled_qty=float(filled_qty), filled_price=avg_price, avg_price=avg_price)

    def finish_incomplete(error_key):
        task["status"] = "PARTIAL" if filled_qty > 0 else "FAILED"
        task["error"] = fi18n(error_key)
        task["end_time"] = pm_utc_now_iso()
        pm_touch(task)

    try:
        if not order_id:
            raise ValueError(fi18n("ui.backend.text.break_even_po_order_id_missing"))
        while not cancel_event.is_set():
            detail = await asyncio.to_thread(ctx.provider.get_order_details, order_id, ctx.account_id, log_tag)
            update_fill(detail)
            status = str(detail.get("status") or "").upper()
            stats["exchange_order_status"] = status
            terminal = status in {"CANCELLED", "CANCELED", "EXPIRED", "REJECTED", "INVALID", "FAILED", "FILLED", "CLOSED", "COMPLETED", "MATCHED"}
            if terminal or (target_qty > 0 and filled_qty / target_qty >= PM_TASK_COMPLETION_RATIO):
                await confirm_fill(status in {"FILLED", "CLOSED", "COMPLETED", "MATCHED"} or filled_qty > 0)
            if terminal and filled_qty > 0 and filled_qty / target_qty >= PM_TASK_COMPLETION_RATIO:
                pm_mark_task_completed(task, progress="")
                return
            if status in {"CANCELLED", "CANCELED", "EXPIRED", "REJECTED", "INVALID", "FAILED", "FILLED", "CLOSED", "COMPLETED", "MATCHED"}:
                finish_incomplete("ui.backend.text.partial_completed" if filled_qty > 0 else "ui.backend.text.not_filled")
                return
            await asyncio.sleep(0.8)
    except FillEvidenceError as exc:
        exc.fail_task(task)
        task["end_time"] = pm_utc_now_iso()
        pm_touch(task)
    finally:
        if (cancel_event.is_set() or task.get("status") == "FAILED") and order_id:
            async def cancel_order():
                if ctx.provider.provider_id == "hyperliquid":
                    await asyncio.to_thread(ctx.provider.cancel_order, order_id, ctx.account_id, log_tag, token_id=ctx.token_id)
                else:
                    await asyncio.to_thread(ctx.provider.cancel_order, order_id, ctx.account_id, log_tag)
            if task.get("status") == "FAILED":
                try:
                    await cancel_order()
                except Exception:
                    pass
                return
            try:
                detail = await confirm_order_cancel(
                    lambda: asyncio.to_thread(ctx.provider.get_order_details, order_id, ctx.account_id, log_tag),
                    cancel_order,
                    lambda row: str(row.get("status") or "").upper() in {
                        "FILLED", "CLOSED", "COMPLETED", "MATCHED", "CANCELLED", "CANCELED", "EXPIRED", "REJECTED", "INVALID", "FAILED",
                    },
                )
                if detail is None:
                    raise RuntimeError(fi18n("ui.backend.text.order_cancel_unconfirmed", {"order": str(order_id)}))
                update_fill(detail)
                await confirm_fill(filled_qty > 0 or str(detail.get("status") or "").upper() in {"FILLED", "CLOSED", "COMPLETED", "MATCHED"})
            except FillEvidenceError as exc:
                exc.fail_task(task)
                task["end_time"] = pm_utc_now_iso()
                pm_touch(task)
                return
            except Exception as exc:
                task.update(status="FAILED", error=str(exc), end_time=pm_utc_now_iso())
                pm_touch(task)
                return
            if filled_qty > 0 and filled_qty / target_qty >= PM_TASK_COMPLETION_RATIO:
                pm_mark_task_completed(task, progress="")
            elif filled_qty > 0:
                finish_incomplete("ui.backend.text.pm_order_stopped_after_partial")
            else:
                task.update(status="CANCELLED", end_time=pm_utc_now_iso())
                pm_touch(task)
