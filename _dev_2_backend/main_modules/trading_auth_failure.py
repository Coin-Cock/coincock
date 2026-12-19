"""Terminate only the runtime encountering authentication failure, preserving its failed state and banner."""


from main_app.log_text import log_message
import asyncio
from datetime import datetime, timezone

from exchanges.core.auth_failure import AUTH_FAILURE_CODE
from main_app.frontend_i18n import frontend_i18n
from main_modules.task_execution_state import RUNNERS


def build_auth_failure_handler(task_id, tasks_db, cancel_map):
    loop = asyncio.get_running_loop()

    def handle(exchange_id):
        try:
            current_loop = asyncio.get_running_loop()
        except RuntimeError:
            current_loop = None
        if current_loop is loop:
            fail_trading_task(task_id, tasks_db, cancel_map, exchange_id)
        else:
            # Prediction-market SDK calls run in workers; state changes and cancellation return to the owning event loop.
            loop.call_soon_threadsafe(fail_trading_task, task_id, tasks_db, cancel_map, exchange_id)
    return handle


def preserve_auth_failure(task):
    if task.get("failure_code") != AUTH_FAILURE_CODE:
        return False
    task["status"] = "SETTLING" if task.get("_plan_terminalizing") else "FAILED"
    task["error"] = frontend_i18n("ui.backend.text.exchange_auth_failed")
    task["progress"] = task["error"]
    return True


def fail_trading_task(task_id, tasks_db, cancel_map, exchange_id):
    task = tasks_db.get(task_id)
    if not isinstance(task, dict):
        return
    task["failure_code"] = AUTH_FAILURE_CODE
    if str(task.get("strategy_name") or "").startswith("plan_"):
        task["_plan_terminalizing"] = True
    preserve_auth_failure(task)
    if not task.get("_plan_terminalizing"):
        task["end_time"] = datetime.now(timezone.utc).isoformat()
    event = cancel_map.get(task_id)
    if event is not None:
        event.set()
    # Interrupt only this runtime's executor, including concurrent submission fragments.
    runner = RUNNERS.get(task_id)
    if runner is not None and runner is not asyncio.current_task() and not runner.done():
        runner.cancel()
    print(log_message('main_modules_trading_auth_failure.fail_trading_task_01', f"{exchange_id}", f"{task_id}"), flush=True)
