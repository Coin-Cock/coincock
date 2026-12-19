"""分段委托的任务编排；子单复用交易所限价委托的成交与撤单确认。"""

import asyncio
from math import sqrt
from exchanges.fill_confirmation import positive_fill_value
from exchanges.core.fill_progress import add_priced_fill, complete_fill_average, publish_cumulative_fill
from exchanges.order_errors import is_post_only_rejection
from strategies import limit_in_exchange, pm_limit
from strategies.builtin_activation_control import consume_skip_builtin_activation
from strategies.ladder_allocation import allocate, LadderValidationError
from strategies.ladder_batch import LadderBatch
from strategies.ladder_feed import LadderFeed
from strategies.market_rules import prepare_exchange_market_rules
from strategies.order_submission import submission_handler
from strategies.pm_shared import pm_prepare_market_rules


async def prepare_market_rules(task_id, task, params):
    for field in ("feedMode", "feed_mode", "marketFeedMode", "market_feed_mode"):
        params[field] = "PRECISION"
        if isinstance(task.get("params"), dict):
            task["params"][field] = "PRECISION"
    operation = pm_prepare_market_rules if params["marketType"] == "PM" else prepare_exchange_market_rules
    await operation(task_id, task, params)


def can_skip_builtin_activation(task, tasks_db):
    return limit_in_exchange.can_skip_builtin_activation(task, tasks_db)


def summarize(task, children, rows, row_failures):
    snapshots = []
    priced = {"priced_fill_qty": 0.0, "priced_fill_value": 0.0}
    for (child_id, child), row in zip(children.items(), rows):
        stats = child.get("realtime_stats", {})
        if "priced_fill_qty" in stats:
            priced["priced_fill_qty"] += stats["priced_fill_qty"]
            priced["priced_fill_value"] += stats.get("priced_fill_value", 0.0)
        else:
            add_priced_fill(priced, stats.get("filled_qty"), stats.get("filled_price"))
        row_error = row_failures.get(child_id)
        if row_error is None and child.get("error") and child["status"] in {"FAILED", "CANCELLED", "PARTIAL"}:
            post_only_rejected = child["params"]["postOnly"] and is_post_only_rejection(child["error"], context="limit")
            if post_only_rejected:
                row_error = {"code": "post_only_rejected", "details": []}
            elif child["status"] == "FAILED":
                row_error = {"code": "order_failed", "details": [child["error"]]}
        snapshots.append({**row, "order_id": stats.get("order_id") or child.get("provider_order_id"),
                          "filled_qty": stats.get("filled_qty", 0), "filled_price": stats.get("filled_price", 0),
                          "status": child["status"], "execution_identity": stats.get("execution_identity", ""), "error": row_error})
    filled = sum(positive_fill_value(row["filled_qty"]) for row in snapshots)
    stats = task["realtime_stats"]
    stats.update(rows=snapshots, filled_qty=filled, filled_price=complete_fill_average(
                     filled, priced["priced_fill_qty"], priced["priced_fill_value"]),
                 target_qty=sum(row["quantity"] for row in rows),
                 completed_count=sum(positive_fill_value(row["filled_qty"]) >= row["quantity"] * (1 - 1e-9) for row in snapshots),
                 order_count=len(rows))
    stats.update(priced)
    stats["history_process_fills"] = [
        {"qty": row["filled_qty"], "avg_price": row["filled_price"], "execution_identity": row["execution_identity"]}
        for row in snapshots if positive_fill_value(row["filled_qty"]) > 0
    ]


async def wait_activation(task_id, task, cancel_event, params, runtime_feed):
    trigger = float(params.get("triggerPrice") or 0)
    if trigger <= 0:
        return
    task["status"] = "WAITING"
    while not cancel_event.is_set() and not task.get("_ladder_finish_requested"):
        if consume_skip_builtin_activation(task):
            break
        current = await runtime_feed.read()
        if limit_in_exchange.limit_trigger_hit(current, params["triggerCondition"], trigger):
            break
        await asyncio.sleep(0.5)

async def run(task_id, tasks_db, cancel_event, **params):
    task = tasks_db[task_id]
    task["realtime_stats"] = {"rows": [], "filled_qty": 0, "filled_price": 0, "completed_count": 0, "order_count": 0}
    children, jobs, events, rows = {}, [], [], []
    batch = LadderBatch(task_id, params, task["market_rules"])
    runtime_feed = LadderFeed(task_id, task, params)
    error = None
    interrupted = False
    try:
        rows = allocate(params, task["market_rules"])
        task["realtime_stats"].update(
            rows=[{**row, "order_id": None, "filled_qty": 0, "filled_price": 0, "status": "WAITING"} for row in rows],
            order_count=len(rows), target_qty=sum(row["quantity"] for row in rows),
            limit_price=sqrt(float(params["minPrice"]) * float(params["maxPrice"])), trigger_price=float(params.get("triggerPrice") or 0),
        )
        await runtime_feed.open()
        await wait_activation(task_id, task, cancel_event, params, runtime_feed)
        if cancel_event.is_set() or task.get("_ladder_finish_requested"):
            return
        task["status"] = "RUNNING"
        module = pm_limit if params["marketType"] == "PM" else limit_in_exchange
        for row in rows:
            child_id = f"{task_id}:ladder:{row['index']}"
            child_params = {**params, "amount": str(row["quantity"]), "orderMode": "BY_BASE", "triggerPrice": 0,
                            "limitPrice": row["price"], "limitExecutionMode": "LIMIT", "validityType": "GTC",
                            "timeInForce": "PO" if params["postOnly"] else "GTC"}
            children[child_id] = {"task_id": child_id, "params": child_params, "status": "RUNNING"}
            event = asyncio.Event()
            events.append(event)
            async def execute(child_id=child_id, child_params=child_params, event=event):
                token = submission_handler.set(batch)
                try:
                    await module.run(child_id, children, event, **child_params)
                except asyncio.CancelledError:
                    children[child_id]["status"] = "CANCELLED"
                except Exception as exc:
                    children[child_id]["status"] = "FAILED"
                    children[child_id]["error"] = str(exc)
                    raise
                finally:
                    submission_handler.reset(token)
            jobs.append(asyncio.create_task(execute(), name=child_id))
        while True:
            await runtime_feed.read()
            summarize(task, children, rows, batch.row_failures)
            if cancel_event.is_set() or task.get("_ladder_finish_requested"):
                break
            failed = [child for child in children.values() if child["status"] in {"FAILED", "CANCELLED", "PARTIAL"}]
            if failed:
                error = {"code": "order_failed", "details": []}
                break
            if all(job.done() for job in jobs):
                break
            await asyncio.sleep(0.1)
    except asyncio.CancelledError:
        interrupted = True
    except Exception as exc:
        error = {"code": exc.code if isinstance(exc, LadderValidationError) else "order_failed", "details": [str(exc)]}
    finally:
        # 先阻止新增挂单，等待已经发出的批量请求返回，再批量撤单及逐单确认。
        batch.stopping = True
        if jobs:
            task["status"] = "SETTLING"
            await batch.drain()
            summarize(task, children, rows, batch.row_failures)
            try:
                await batch.cancel(task["realtime_stats"]["rows"])
            except Exception as exc:
                batch.settlement_errors.append(str(exc))
            finally:
                for event in events:
                    event.set()
            results = await asyncio.gather(*jobs, return_exceptions=True)
            failures = [str(value) for value in results if isinstance(value, BaseException)]
            for child in children.values():
                stats = child.get("realtime_stats", {})
                order_id = str(stats.get("order_id") or child.get("provider_order_id") or "")
                settled = batch.settled.get(order_id)
                if settled and settled["filled_qty"] >= positive_fill_value(stats.get("filled_qty")):
                    publish_cumulative_fill(stats, settled["filled_qty"], settled["filled_price"])
            summarize(task, children, rows, batch.row_failures)
            failed_children = [child.get("error", "") for child in children.values() if child["status"] == "FAILED"]
            if params["postOnly"] and any(is_post_only_rejection(child.get("error", ""), context="limit") for child in children.values()):
                batch.post_only_rejected = True
            if failures or failed_children or batch.settlement_errors:
                error = error or {"code": "order_failed", "details": batch.settlement_errors}
        stats = task["realtime_stats"]
        all_filled = bool(rows) and stats["completed_count"] == len(rows)
        if batch.post_only_rejected:
            task["status"] = "FAILED"
            error = {"code": "post_only_rejected", "details": error["details"] if error else []}
        elif all_filled or (task.get("_ladder_finish_requested") and error is None):
            task["status"] = "COMPLETED"
        elif stats["filled_qty"] > 0:
            task["status"] = "PARTIAL"
        elif error:
            task["status"] = "FAILED"
        elif cancel_event.is_set() or interrupted:
            task["status"] = "CANCELLED"
        else:
            task["status"] = "FAILED"
            error = {"code": "order_failed", "details": []}
        if error:
            task["ladder_error"] = error
        await runtime_feed.close()
