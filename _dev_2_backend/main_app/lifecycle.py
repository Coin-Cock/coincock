"""FastAPI lifecycle and restart coordination."""
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n, frontend_i18n_keys
from main_modules.task_stop_reason import StopSource, request_task_stop


import asyncio
import os
import time
import traceback
from typing import Dict, List

from fastapi import HTTPException

from exchanges.order_outcome import IN_FLIGHT_ORDER_SUBMISSIONS
from exchanges.utils import dlog, write_system_marker, LOG_MARKER_X_BOOT_START, LOG_MARKER_Y_FUSE_PRE_EXIT
from main_app import lifecycle_audit, power, state
from main_modules.trading_auth_failure import RUNNERS
from main_modules import (
    module_binance_usdc_pairs,
    module_bayes_statistics,
    module_history_processes,
    module_history_records,
    module_hyperliquid_hip3,
    module_order_runtime,
    module_plan,
    module_position,
    module_position_stats,
    module_prediction_market_runtime,
    module_restart_log_ack,
    module_runtime,
    module_system_stats,
    module_task,
)
from market_feed import feed
from predictionMarkets.feed_manager import prediction_market_feed
from main_routers import discord_monitor, telegram_monitor, twitter_monitor
from strategies.alert_modules.webhook_reservations import clear_webhook_links, clear_webhook_links_on_shutdown


def spawn_startup_background_task(coro):
    task = asyncio.create_task(coro)
    state.STARTUP_BACKGROUND_TASKS.add(task)
    task.add_done_callback(lambda finished_task: state.STARTUP_BACKGROUND_TASKS.discard(finished_task))
    return task


async def startup_sync_binance_usdc_pairs_background():
    try:
        await module_binance_usdc_pairs.sync_pairs_from_binance_on_startup()
    except Exception as exc:
        dlog("SETTINGS", log_message('main_app_lifecycle.startup_sync_binance_usdc_pairs_background_01', f"{exc}"))


async def startup_bootstrap_hyperliquid_hip3_background():
    try:
        await module_hyperliquid_hip3.bootstrap()
    except Exception as exc:
        dlog("SETTINGS", log_message('main_app_lifecycle.startup_bootstrap_hyperliquid_hip3_background_01', f"{exc}"))


async def startup_telegram_monitor_background():
    try:
        await telegram_monitor.restore_runtime()
    except Exception as exc:
        dlog("TG-SYS", log_message('main_app_lifecycle.startup_telegram_monitor_background_01', f"{exc}"))


async def startup_discord_monitor_background():
    try:
        await discord_monitor.restore_runtime()
    except Exception as exc:
        dlog("DISCORD-SYS", log_message('main_app_lifecycle.startup_discord_monitor_background_01', f"{exc}"))


async def startup_twitter_monitor_background():
    try:
        await twitter_monitor.restore_runtime()
    except Exception as exc:
        dlog("TWITTER-SYS", log_message('main_app_lifecycle.startup_twitter_monitor_background_01', f"{exc}"))


async def shutdown_monitor_services():
    results = await asyncio.gather(
        telegram_monitor.shutdown_runtime(),
        discord_monitor.shutdown_runtime(),
        twitter_monitor.shutdown_runtime(),
        return_exceptions=True,
    )
    for result in results:
        if isinstance(result, BaseException):
            raise result


async def background_cache_loop():
    return await module_position.background_cache_loop()


async def cleanup_loop():
    return await module_runtime.cleanup_loop()


async def manual_cleanup_api():
    return await module_runtime.manual_cleanup_api()


async def internal_file_watcher():
    return await module_runtime.internal_file_watcher()


async def instant_kill(*, reason):
    return await module_runtime._instant_kill(reason=reason)


def is_standard_restart_running() -> bool:
    task = state.get_standard_restart_task()
    return task is not None and not task.done()


def abort_standard_restart_for_instant_restart() -> bool:
    if not is_standard_restart_running():
        return False

    print(log_message('main_app_lifecycle.abort_standard_restart_for_instant_restart_01'))
    task = state.get_standard_restart_task()
    if task is not None:
        task.cancel()
    return True


def collect_active_trading_task_ids() -> List[str]:
    active_items = []
    for task_id, task in list(state.ACTIVE_TASKS.items()):
        status_upper = str((task or {}).get("status") or "").strip().upper()
        if status_upper in state.TRADING_TERMINAL_STATUSES:
            continue
        active_items.append((str(task_id), task))

    active_items.sort(
        key=lambda item: (
            1 if str((item[1] or {}).get("parent_id") or "").strip() else 0,
            str((item[1] or {}).get("creation_time") or (item[1] or {}).get("created_at") or ""),
            item[0],
        )
    )
    return [task_id for task_id, _ in active_items]


async def request_trading_task_cancel_for_shutdown(task_id: str, source: StopSource):
    try:
        task = state.ACTIVE_TASKS.get(task_id)
        if task is not None:
            task['_graceful_restart_settle'] = True
        await module_task.cancel_task_api(task_id, source=source)
    except Exception as exc:
        task = state.ACTIVE_TASKS.get(task_id)
        if not task or str(task.get("status") or "").strip().upper() in state.TRADING_TERMINAL_STATUSES:
            return
        rejected = isinstance(exc, HTTPException)
        detail = str(exc.detail) if rejected else str(exc)
        if source == StopSource.POWER_OFF:
            power.log_step("off_cancel_error", p0=task_id, p1=detail)
        else:
            key = (
                "main_app_lifecycle.request_trading_task_cancel_for_standard_restart_02" if rejected
                else "main_app_lifecycle.request_trading_task_cancel_for_standard_restart_01"
            )
            print(log_message(key, task_id, detail))


def pending_trading_shutdown_work(trading_runners, current_task):
    return {
        work for work in trading_runners | power.business_executor_work | IN_FLIGHT_ORDER_SUBMISSIONS
        if work is not current_task and not work.done()
    }


def unconfirmed_trading_orders(tasks):
    blocking_keys = {
        "ui.backend.text.order_outcome_unknown",
        "ui.backend.text.order_cancel_unconfirmed",
        "ui.backend.text.grid_order_settlement_unconfirmed",
    }
    return {
        task_id for task_id, task in tasks.items()
        if (task.get("realtime_stats") or {}).get("order_outcome") == "UNKNOWN"
        or frontend_i18n_keys(task.get("error")) & blocking_keys
    }


async def settle_trading_before_shutdown(source: StopSource):
    power_off = source == StopSource.POWER_OFF
    current_task = asyncio.current_task()
    next_trading_retry_at: Dict[str, float] = {}
    trading_runners = set(RUNNERS.values())
    observed_tasks = dict(state.ACTIVE_TASKS)
    reported_unresolved = set()
    waiting_for_finalizers = False

    try:
        await power.drain_inflight_requests(commands_only=not power_off)
        while True:
            trading_runners.update(RUNNERS.values())
            observed_tasks.update(state.ACTIVE_TASKS)
            active_trading_task_ids = collect_active_trading_task_ids()

            # Some tasks publish a terminal status before their exchange call has returned.
            for task_id, runner in list(RUNNERS.items()):
                task = state.ACTIVE_TASKS.get(task_id)
                event = state.CANCELLATION_EVENTS.get(task_id)
                if (not runner.done() and task
                        and task.get("status") in state.TRADING_TERMINAL_STATUSES):
                    task["_graceful_restart_settle"] = True
                    if event is not None and not event.is_set():
                        request_task_stop(task, event, source)

            if not active_trading_task_ids:
                pending = pending_trading_shutdown_work(trading_runners, current_task)
                if pending:
                    if not waiting_for_finalizers:
                        if power_off:
                            power.log_step("off_settling", p0=len(pending))
                        else:
                            print(log_message('main_app_lifecycle.run_standard_restart_finalizers', len(pending)))
                        waiting_for_finalizers = True
                    await asyncio.wait(pending, timeout=state.STANDARD_RESTART_POLL_INTERVAL_SECONDS)
                    continue
                unresolved = unconfirmed_trading_orders(observed_tasks)
                if unresolved:
                    if unresolved != reported_unresolved:
                        task_ids = ", ".join(sorted(unresolved))
                        if power_off:
                            power.log_step("off_unresolved", p0=task_ids)
                        else:
                            print(log_message('main_app_lifecycle.run_standard_restart_unresolved', task_ids))
                        reported_unresolved = unresolved
                    await asyncio.sleep(state.STANDARD_RESTART_POLL_INTERVAL_SECONDS)
                    continue
                if power_off:
                    power.log_step("off_records")
                else:
                    print(log_message('main_app_lifecycle.run_standard_restart_04'))
                terminal_records = {
                    task_id: module_history_records.capture_task_record(task)
                    for task_id, task in state.ACTIVE_TASKS.items()
                    if module_history_processes.is_record_required(task_id, state.ACTIVE_TASKS)
                }
                await asyncio.to_thread(module_history_processes.record_all_due_terminal_records, terminal_records)
                trading_runners.update(RUNNERS.values())
                observed_tasks.update(state.ACTIVE_TASKS)
                if (pending_trading_shutdown_work(trading_runners, current_task)
                        or collect_active_trading_task_ids()
                        or unconfirmed_trading_orders(observed_tasks)):
                    continue
                return

            now_monotonic = time.monotonic()
            trading_cancel_request_ids = [
                task_id
                for task_id in active_trading_task_ids
                if now_monotonic >= next_trading_retry_at.get(task_id, 0)
            ]

            if trading_cancel_request_ids:
                if power_off:
                    power.log_step("off_wait", p0=len(active_trading_task_ids), p1=len(trading_cancel_request_ids))
                else:
                    print(
                        log_message(
                            'main_app_lifecycle.run_standard_restart_03',
                            f"{len(active_trading_task_ids)}",
                            f"{len(trading_cancel_request_ids)}",
                        )
                    )

                for task_id in trading_cancel_request_ids:
                    next_trading_retry_at[task_id] = (
                        now_monotonic + state.STANDARD_RESTART_CANCEL_RETRY_SECONDS
                    )

                await asyncio.gather(
                    *(request_trading_task_cancel_for_shutdown(task_id, source) for task_id in trading_cancel_request_ids),
                    return_exceptions=True,
                )

            await asyncio.sleep(state.STANDARD_RESTART_POLL_INTERVAL_SECONDS)
    finally:
        for task in observed_tasks.values():
            task.pop('_graceful_restart_settle', None)


async def run_standard_restart(reason, request_service_shutdown):
    current_task = asyncio.current_task()
    print(log_message('main_app_lifecycle.run_standard_restart_06'))
    print(log_message('main_app_lifecycle.run_standard_restart_05'))

    try:
        await settle_trading_before_shutdown(StopSource.GRACEFUL_RESTART)
        await module_restart_log_ack.wait_before_disconnect()
        if request_service_shutdown is None:
            await shutdown_event()
            record_standard_restart_exit(reason)
            os._exit(0)
        state.set_system_shutdown_flag(True)
        request_service_shutdown(lambda: record_standard_restart_exit(reason))
    except asyncio.CancelledError:
        print(log_message('main_app_lifecycle.run_standard_restart_02'))
        module_restart_log_ack.reset_all_state()
        raise
    except Exception as exc:
        print(log_message('main_app_lifecycle.run_standard_restart_01', f"{exc}"))
        traceback.print_exc()
        module_restart_log_ack.reset_all_state()
        raise
    finally:
        if state.get_standard_restart_task() is current_task:
            state.set_standard_restart_task(None)


def record_standard_restart_exit(reason):
    lifecycle_audit.record_restart(reason)
    try:
        write_system_marker(LOG_MARKER_Y_FUSE_PRE_EXIT)
    except OSError as exc:
        dlog("SYS", log_message("lifecycle_audit.write_failed", exc))


def start_standard_restart(reason, request_service_shutdown):
    if is_standard_restart_running():
        print(log_message('main_app_lifecycle.start_standard_restart_01'))
        return False

    module_restart_log_ack.reset_all_state()
    state.set_standard_restart_task(asyncio.create_task(run_standard_restart(reason, request_service_shutdown)))
    return True


async def startup_event():
    from main_app.power import business_context
    token = business_context.set(True)
    try:
        await start_business_services()
    finally:
        business_context.reset(token)


async def start_business_services():
    clear_webhook_links()
    from market_rules.store import store as market_rule_store, background_loop as market_rule_loop
    market_rule_store.bootstrap()
    spawn_startup_background_task(market_rule_loop())
    state.set_system_shutdown_flag(False)
    spawn_startup_background_task(module_system_stats.sample_loop())
    # Precise restart marker X: write before startup logs.
    write_system_marker(LOG_MARKER_X_BOOT_START)
    print(log_message('main_app_lifecycle.start_business_services_02', f"{os.getpid()}"))
    history_bootstrap = module_history_processes.bootstrap()
    restored_history = module_runtime.restore_history_snapshot()
    from main_modules.module_record_id import initialize_record_id_pools
    from predictionMarkets.task_store import PREDICTION_MARKET_TASKS
    initialize_record_id_pools((*state.ACTIVE_TASKS, *PREDICTION_MARKET_TASKS, *history_bootstrap["occupied_ids"]))
    module_plan._export_all_plan_trays()
    module_history_processes.record_all_due_terminal_records(state.ACTIVE_TASKS)
    module_bayes_statistics.bootstrap()
    if restored_history.get("count", 0) > 0:
        print(log_message('main_app_lifecycle.start_business_services_01', f"{restored_history.get('count', 0)}"))
    await feed.start()
    await prediction_market_feed.start()
    module_hyperliquid_hip3.start_background_refresh_loop()
    spawn_startup_background_task(startup_sync_binance_usdc_pairs_background())
    spawn_startup_background_task(startup_bootstrap_hyperliquid_hip3_background())
    asyncio.create_task(background_cache_loop())
    asyncio.create_task(module_order_runtime.background_runtime_loop())
    asyncio.create_task(module_prediction_market_runtime.background_runtime_loop())
    asyncio.create_task(module_position_stats.background_runtime_loop())
    asyncio.create_task(cleanup_loop())
    asyncio.create_task(internal_file_watcher())
    spawn_startup_background_task(startup_telegram_monitor_background())
    spawn_startup_background_task(startup_discord_monitor_background())
    spawn_startup_background_task(startup_twitter_monitor_background())


async def shutdown_event(*, power_off=False):
    from main_app.power import log_step
    state.set_system_shutdown_flag(True)
    clear_webhook_links_on_shutdown()
    if not power_off and not module_restart_log_ack.should_suppress_shutdown_event_logs():
        print(log_message('main_app_lifecycle.shutdown_event_02', f"{os.getpid()}"))
    if state.STARTUP_BACKGROUND_TASKS:
        for task in list(state.STARTUP_BACKGROUND_TASKS):
            task.cancel()
        try:
            await asyncio.wait(list(state.STARTUP_BACKGROUND_TASKS), timeout=1.0)
        except Exception:
            pass
        state.STARTUP_BACKGROUND_TASKS.clear()
    for tid in list(state.CANCELLATION_EVENTS.keys()):
        task = state.ACTIVE_TASKS.get(tid)
        if task is not None and task.get("status") in state.TRADING_TERMINAL_STATUSES:
            continue
        request_task_stop(
            task, state.CANCELLATION_EVENTS[tid],
            StopSource.POWER_OFF if power_off else StopSource.SERVICE_SHUTDOWN,
        )

    # Close all cached adapter connections.
    if power_off:
        log_step("off_clients")
    elif not module_restart_log_ack.should_suppress_shutdown_event_logs():
        print(log_message('main_app_lifecycle.shutdown_event_01'))
    await module_order_runtime.close_all_cached_clients(scene=fi18n('ui.backend.text.lifecycle_shutdown_event_003'))
    await module_position.close_all_cached_clients(scene=fi18n('ui.backend.text.lifecycle_shutdown_event_003'))
    state.ORDER_CACHED_ADAPTERS.clear()
    state.CACHED_ADAPTERS.clear()

    if power_off:
        log_step("off_market")
    try:
        if power_off:
            await feed.stop()
        else:
            await asyncio.wait_for(feed.stop(), timeout=1.0)
    except Exception:
        if power_off:
            raise
    try:
        if power_off:
            await prediction_market_feed.stop()
        else:
            await asyncio.wait_for(prediction_market_feed.stop(), timeout=1.0)
    except Exception:
        if power_off:
            raise
    if power_off:
        log_step("off_registry")
    await module_hyperliquid_hip3.shutdown()
    if power_off:
        log_step("off_monitors")
    try:
        await shutdown_monitor_services()
    except Exception:
        if power_off:
            raise
    if not power_off:
        await module_runtime.persist_history_snapshot_async(force=True)
        module_restart_log_ack.mark_shutdown_event_completed()

