"""Soft power lifecycle and business activity isolation."""

import asyncio
import contextvars
import uuid

from main_modules.task_stop_reason import StopSource

from fastapi.responses import JSONResponse

from exchanges.utils import dlog
from main_app import state
from main_app.frontend_i18n import frontend_i18n
from main_app.log_text import log_message


power_state = "on"
power_task = None
business_tasks = set()
business_requests = set()
business_commands = set()
business_executor_work = set()
business_context = contextvars.ContextVar("business_activity", default=False)
CONTROL_ROUTES = {
    ("GET", "/ready"),
    ("GET", "/system/power"), ("POST", "/system/power/on"),
    ("GET", "/system/update/status"), ("POST", "/system/update/install"),
    ("POST", "/system/update/frontend-result"),
    ("GET", "/system/lifecycle/logs"),
    ("GET", "/authorization/session"), ("POST", "/authorization/session"),
    ("DELETE", "/authorization/session"), ("POST", "/authorization/pair"),
    ("PUT", "/authorization/presence"),
    ("GET", "/authorization/grants"), ("POST", "/authorization/grants/revoke-shared"),
    ("GET", "/authorization/profile"),
    ("GET", "/notification-center/read-receipts"), ("PUT", "/notification-center/read-receipts"),
    ("GET", "/authorization/two-step"), ("POST", "/authorization/two-step/verify"),
    ("POST", "/authorization/two-step/setup"), ("POST", "/authorization/two-step/confirm"),
    ("POST", "/authorization/two-step/disable"),
}
OFF_START_ROUTES = {("POST", "/system/restart/standard")}
RESTART_CONTROL_ROUTES = OFF_START_ROUTES | {
    ("POST", "/system/restart"),
    ("POST", "/system/restart/standard/logs_ack"),
}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def install_task_tracking():
    loop = asyncio.get_running_loop()
    previous_factory = loop.get_task_factory()
    previous_executor = loop.run_in_executor

    def factory(loop, coro, **kwargs):
        task = (
            previous_factory(loop, coro, **kwargs)
            if previous_factory else asyncio.Task(coro, loop=loop, **kwargs)
        )
        context = kwargs.get("context")
        tracked = context.get(business_context, False) if context is not None else business_context.get()
        if tracked:
            business_tasks.add(task)
            task.add_done_callback(business_tasks.discard)
        return task

    loop.set_task_factory(factory)

    def run_in_executor(executor, func, *args):
        future = previous_executor(executor, func, *args)
        if not business_context.get():
            return future
        # A cancelled asyncio task cannot stop an already running SDK thread.
        # Preserve its completion so connections are closed only after it finishes.
        business_executor_work.add(future)
        future.add_done_callback(business_executor_work.discard)
        return asyncio.shield(future)

    loop.run_in_executor = run_in_executor


def status():
    return {"power_state": power_state, "boot_id": state.BOOT_SESSION_ID}


class PowerGate:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] not in {"http", "websocket"}:
            return await self.app(scope, receive, send)
        route = (scope.get("method"), scope.get("path"))
        control = route in CONTROL_ROUTES or (power_state == "off" and route in OFF_START_ROUTES)
        shutdown_logs = power_state in {"shutting_down", "updating"} and route == ("GET", "/system/logs")
        if power_state != "on" and not control and not shutdown_logs and scope.get("method") != "OPTIONS":
            if scope["type"] == "websocket":
                return await send({"type": "websocket.close", "code": 1013})
            response = JSONResponse(status_code=503, content={"detail": {"code": "SYSTEM_POWER_OFF", **status()}})
            return await response(scope, receive, send)
        is_mutation = scope["type"] == "http" and route[0] not in SAFE_METHODS
        restart = state.get_standard_restart_task()
        if (
            restart is not None and not restart.done()
            and (is_mutation or scope["type"] == "websocket")
            and not control and route not in RESTART_CONTROL_ROUTES
        ):
            if scope["type"] == "websocket":
                return await send({"type": "websocket.close", "code": 1013})
            response = JSONResponse(
                status_code=503, content={"detail": frontend_i18n("ui.backend.text.restart_standard_waiting")},
            )
            return await response(scope, receive, send)
        task = asyncio.current_task()
        business = not control and scope.get("path") not in {
            "/system/logs", "/system/power/off", "/system/update/download",
        }
        token = business_context.set(business)
        if business:
            if scope["type"] == "websocket":
                business_tasks.add(task)
            else:
                business_requests.add(task)
                if is_mutation and route not in RESTART_CONTROL_ROUTES:
                    business_commands.add(task)

        async def tracked_send(message):
            await send(message)
            if business and message["type"] == "http.response.body" and not message.get("more_body", False):
                # Starlette background strategies keep running in the request task
                # after its response. Drain only command submission, then let the
                # normal task cancellation protocol settle the background strategy.
                business_requests.discard(task)
                business_commands.discard(task)
                business_tasks.add(task)

        try:
            await self.app(scope, receive, tracked_send)
        finally:
            if business:
                business_requests.discard(task)
                business_commands.discard(task)
                business_tasks.discard(task)
            business_context.reset(token)


def log_step(step, **params):
    dlog("POWER", log_message(f"power.{step}", **params))


async def cancel_business_activity():
    # Repeat because cancellation finalizers may briefly create child tasks.
    while True:
        tasks = (business_tasks | business_requests) - {asyncio.current_task()}
        pending = [task for task in tasks if not task.done()]
        if not pending:
            return
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)


async def quiesce_for_update(report=None):
    global power_state
    from main_app import lifecycle
    from main_modules import module_runtime

    try:
        log_step("off_start")
        await lifecycle.settle_trading_before_shutdown(StopSource.POWER_OFF)
        if report:
            report("draining_background", 15)
        log_step("off_background")
        state.set_system_shutdown_flag(True)
        await cancel_business_activity()
        if business_executor_work:
            await asyncio.gather(*list(business_executor_work), return_exceptions=True)
        if report:
            report("stopping_services", 25)
        log_step("off_services")
        await lifecycle.shutdown_event(power_off=True)
        if report:
            report("saving_snapshot", 35)
        log_step("off_snapshot")
        await asyncio.to_thread(module_runtime.persist_history_snapshot, force=True)
        log_step("off_done")
        return True
    except Exception as exc:
        # Keep the gate closed after partial cleanup; restarting business would be unsafe.
        power_state = "error"
        log_step("error", p0=str(exc))
        return False


async def run_power_off():
    global power_state
    if await quiesce_for_update():
        power_state = "off"


async def drain_inflight_requests(*, commands_only=False):
    # Let admitted commands finish their submission/commit before stopping tasks.
    requests = business_commands if commands_only else business_requests
    while any(not task.done() for task in requests):
        await asyncio.sleep(0.01)


def start_power_off():
    global power_state, power_task
    from main_app import lifecycle

    if power_state != "on" or lifecycle.is_standard_restart_running() or state.get_system_shutdown_flag():
        return False
    power_state = "shutting_down"
    power_task = asyncio.create_task(run_power_off())
    return True


async def run_power_on():
    global power_state
    from main_app import lifecycle

    try:
        log_step("on_start")
        await cancel_business_activity()
        await lifecycle.startup_event()
        state.BOOT_SESSION_ID = str(uuid.uuid4())[:8]
        log_step("on_done")
        power_state = "on"
    except Exception as exc:
        state.set_system_shutdown_flag(True)
        power_state = "error"
        log_step("error", p0=str(exc))
        try:
            await cancel_business_activity()
            if business_executor_work:
                await asyncio.gather(*list(business_executor_work), return_exceptions=True)
            await lifecycle.shutdown_event(power_off=True)
        except Exception as cleanup_exc:
            log_step("error", p0=str(cleanup_exc))


def start_power_on():
    global power_state, power_task
    if power_state != "off":
        return False
    power_state = "starting"
    power_task = asyncio.create_task(run_power_on())
    return True
