"""清仓：冻结筛选快照，支持多次更新和一次性确认执行。"""

from main_app.log_text import log_message
import asyncio
from datetime import datetime, timezone
from decimal import Decimal

import order_driver
from exchanges.core.order_margin_mode import order_margin_mode
from exchanges.fill_confirmation import FillEvidenceError
from exchanges.quantity import adjust_coin_quantity
from exchanges.utils import get_exchange_adapter
from main_modules.module_limit_chase_settings import get_limit_chase_policy
from strategies.closeall_modules.config import validate
from strategies.closeall_modules.snapshot import Snapshot
from strategies.closeall_modules.results import failure_message, finalize, history_stats, record_result


async def settle_order(cancel_event, **kwargs):
    operation = asyncio.create_task(order_driver.execute_order(cancel_event=cancel_event, **kwargs))
    while True:
        try:
            return await asyncio.shield(operation)
        except asyncio.CancelledError:
            # 先通知执行器撤单并归集在途成交，再由清仓分支判定终态。
            cancel_event.set()
            if operation.cancelled():
                raise


def log(task_id, message):
    print(f"[CLOSEALL-{task_id[-6:]}] {message}", flush=True)


async def execute_position(task, config, row, adapter, cancel_event):
    params = task["params"]
    symbol = row["marketInfo"]["symbol"]
    direction = "short" if row["direction"] == "SHORT" else "long"
    targets = row["marginModes"]
    targets = [(mode, detail[direction]) for mode, detail in targets.items()] if targets else [(None, row["quantity"])]
    timeout, timeout_behavior = get_limit_chase_policy()
    requested = 0.0
    processed = 0
    row["fills"] = []
    for mode, snapshot_quantity in targets:
        if cancel_event.is_set():
            break
        token = order_margin_mode.set({"margin_mode": mode} if mode else None)
        try:
            if mode:
                await adapter.close_client()
                adapter.margin_mode = mode
                await adapter.init_client()
            long_qty, short_qty = await adapter.fetch_position(symbol)
            available = short_qty if direction == "short" else long_qty
            remaining = float(Decimal(str(row["quantity"])) - Decimal(str(requested)))
            amount = adjust_coin_quantity(adapter, min(snapshot_quantity, remaining, max(float(available), 0.0)), row["marketInfo"])
            if amount <= 0:
                processed += 1
                continue
            requested = float(Decimal(str(requested)) + Decimal(str(amount)))
            result = await settle_order(cancel_event,
                exchange=params["exchange"], client=adapter.client, symbol=symbol,
                side="BUY" if direction == "short" else "SELL", action="CLOSE", amount=amount,
                mode="LIMIT_CHASE" if config["execution"] == "CHASE" else "MARKET",
                market_type=params["marketType"], timeout=timeout, timeout_behavior=timeout_behavior,
                task_id=task["task_id"], chase_interval=1.0,
                account_name=params["account"], reference_symbol=row["symbol"],
                feed_intent=params.get("feedMode"),
            )
            record_result(row, result)
            processed += 1
        finally:
            order_margin_mode.reset(token)
    row["requested"] = requested
    row["status"] = ("EMPTY" if requested == 0 else "COMPLETED" if processed == len(targets) and row["filled"] >= requested * (1 - 1e-9)
                     else "PARTIAL" if row["filled"] > 0 else "FAILED")


async def refresh(task, cancel_event):
    state = task["closeall_state"]
    state["busy"] = True
    try:
        config = validate(task["params"])
        rows = await Snapshot(task["params"], config, lambda message: log(task["task_id"], message), cancel_event).run()
        if cancel_event.is_set() or task["status"] not in {"RUNNING", "PAUSED"}:
            raise InterruptedError()
        # 整份快照原子替换；确认只执行这一份结果。
        state.update(rows=rows, revision=state["revision"] + 1, scanError=False)
    except Exception:
        state["scanError"] = True
        raise
    finally:
        state["busy"] = False


async def execute_rows(task, config, cancel_event):
    params, rows = task["params"], task["closeall_state"]["rows"]
    market = params["marketType"]
    adapter = await get_exchange_adapter(params["exchange"], params["account"], market_type=market)
    try:
        await adapter.init_client()
        for row in rows:
            if cancel_event.is_set():
                break
            row["status"] = "RUNNING"
            try:
                await execute_position(task, config, row, adapter, cancel_event)
                log(task["task_id"], log_message(
                    'strategies_closeall.execute_rows_02',
                    f"{row['pair']}",
                    f"{row['filled']:g}",
                    f"{row['status']}",
                ))
            except FillEvidenceError as exc:
                row["status"] = "FAILED"
                row["failure"] = failure_message(exc)
                row["unconfirmed_order_id"] = exc.order_id
                raise
            except Exception as exc:
                row["status"] = "PARTIAL" if row["filled"] > 0 else "FAILED"
                row["failure"] = failure_message(exc)
                log(task["task_id"], log_message('strategies_closeall.execute_rows_01', f"{row['pair']}", f"{exc}"))
    finally:
        await adapter.close_client()


async def run(task_id, tasks_db, cancel_event, **params):
    task = tasks_db[task_id]
    parent = tasks_db.get(task.get("parent_id"))
    config = validate(params, parent)
    task["params"]["closeAllConfig"] = config
    state = task["closeall_state"] = {
        "rows": [], "busy": True, "revision": 0, "confirmed": False,
        "awaitingConfirmation": False, "scanError": False,
    }
    execution_started = False
    fill_error = None
    task["progress"] = ""
    try:
        task["status"] = "RUNNING"
        await refresh(task, cancel_event)
        if not state["rows"]:
            return
        if config["confirm"]:
            state["awaitingConfirmation"] = True
            task["status"] = "PAUSED"
            while not state["confirmed"] and not cancel_event.is_set():
                await asyncio.sleep(0.1)
        if cancel_event.is_set():
            task["status"] = "CANCELLED"
            return
        state["awaitingConfirmation"] = False
        task["status"] = "RUNNING"
        task["start_time"] = datetime.now(timezone.utc).isoformat()
        execution_started = True
        # 多标的任务不继承父计划的单品种保证金模式。
        token = order_margin_mode.set(None)
        try:
            await execute_rows(task, config, cancel_event)
        finally:
            order_margin_mode.reset(token)
    except (InterruptedError, asyncio.CancelledError):
        cancel_event.set()
    except FillEvidenceError as exc:
        fill_error = exc
        state["failure"] = failure_message(exc)
    except Exception as exc:
        from main_app.frontend_i18n import frontend_i18n
        log(task_id, log_message('strategies_closeall.run_01', f"{exc}"))
        state["failure"] = failure_message(exc) if execution_started else frontend_i18n("strategy.strategy_closeall.scan_failed")
    finally:
        finalize(task, cancel_event.is_set())
        state["awaitingConfirmation"] = False
        state["busy"] = False
        task["end_time"] = datetime.now(timezone.utc).isoformat()
        task["realtime_stats"] = history_stats(task)
        if fill_error is not None:
            # 逐品种的成交明细已单独保存，不能用某一子单的数量替换任务汇总。
            task.update(status="FAILED", error=str(fill_error))
