"""Runtime maintenance extracted from main.py."""

from main_app.log_text import log_message
import asyncio
import gc
import os
import time
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict

from fastapi import HTTPException
from main_app import lifecycle_audit
from exchanges.core.symbol_input import SUPPORTED_MARKET_TYPES, build_position_cache_bucket_key
from exchanges.utils import dlog, write_system_marker, LOG_MARKER_Y_FUSE_PRE_EXIT, format_log_time_utc
from main_app.state import get_standard_restart_task
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules.task_stop_reason import StopSource, request_task_stop
from main_modules import module_history_processes, module_history_records, module_position, module_record_id
from main_modules import module_debug_settings

ACTIVE_TASKS: Dict[str, Dict[str, Any]] = {}
CANCELLATION_EVENTS: Dict[str, asyncio.Event] = {}
POSITION_CACHE: Dict[str, Dict[str, Any]] = {}
CACHED_ADAPTERS: Dict[str, Any] = {}
API_KEYS: Dict[str, Any] = {}
DELETED_RECORD_TOMBSTONES: Dict[str, float] = {}
HISTORY_CLEANUP_EVALUATE_INTERVAL_SECONDS = 3600
HISTORY_DELETED_TOMBSTONE_TTL_SECONDS = 30
RESERVED_RECORD_ID_AUDIT_INTERVAL_SECONDS = 7 * 24 * 60 * 60
HISTORY_BATCH_DELETE_SYS_TAG = "[SYS]"
HISTORY_BATCH_DELETE_TERMINAL_STATUSES = {"COMPLETED", "CANCELLED", "FAILED", "PARTIAL"}


async def _default_get_exchange_adapter(exchange: str, account: str, market_type: str = None):
    raise RuntimeError("module_runtime runtime not bound: get_exchange_adapter")


class _DefaultFeed:
    async def stop(self):
        return None


async def _default_shutdown_monitor_services():
    return None


FEED: Any = _DefaultFeed()
WATCH_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
shutdown_monitor_services: Callable[[], Awaitable[Any]] = _default_shutdown_monitor_services


def _default_get_system_shutdown_flag() -> bool:
    return False


def _default_set_system_shutdown_flag(value: bool):
    return None


get_exchange_adapter = _default_get_exchange_adapter
get_system_shutdown_flag = _default_get_system_shutdown_flag
set_system_shutdown_flag = _default_set_system_shutdown_flag


def set_runtime(
    *,
    active_tasks: Dict[str, Dict[str, Any]],
    cancellation_events: Dict[str, asyncio.Event],
    position_cache: Dict[str, Dict[str, Any]],
    cached_adapters: Dict[str, Any],
    api_keys: Dict[str, Any],
    get_exchange_adapter_cb: Callable[[str, str], Any],
    feed_obj: Any,
    get_system_shutdown_flag_cb: Callable[[], bool],
    set_system_shutdown_flag_cb: Callable[[bool], None],
    watch_root_dir: str,
    shutdown_monitor_services_cb: Callable[[], Awaitable[Any]] = _default_shutdown_monitor_services,
):
    global ACTIVE_TASKS, CANCELLATION_EVENTS, POSITION_CACHE, CACHED_ADAPTERS, API_KEYS
    global get_exchange_adapter, FEED, get_system_shutdown_flag, set_system_shutdown_flag, WATCH_ROOT_DIR
    global shutdown_monitor_services

    ACTIVE_TASKS = active_tasks
    CANCELLATION_EVENTS = cancellation_events
    POSITION_CACHE = position_cache
    CACHED_ADAPTERS = cached_adapters
    API_KEYS = api_keys
    get_exchange_adapter = get_exchange_adapter_cb
    FEED = feed_obj
    get_system_shutdown_flag = get_system_shutdown_flag_cb
    set_system_shutdown_flag = set_system_shutdown_flag_cb
    WATCH_ROOT_DIR = watch_root_dir
    shutdown_monitor_services = shutdown_monitor_services_cb


async def update_account_cache(exchange: str, account: str, market_type: str):
    return await module_position.update_account_cache(exchange, account, market_type)


async def background_cache_loop():
    return await module_position.background_cache_loop()


def persist_history_snapshot(force: bool = False):
    return module_history_records.persist_snapshot(ACTIVE_TASKS, force=force)


async def persist_history_snapshot_async(force: bool = False):
    snapshot = module_history_records.capture_snapshot(ACTIVE_TASKS)
    return await asyncio.to_thread(module_history_records.write_snapshot, snapshot, force=force)


def restore_history_snapshot():
    restored_tasks = module_history_records.load_snapshot_tasks()
    ACTIVE_TASKS.clear()
    CANCELLATION_EVENTS.clear()
    DELETED_RECORD_TOMBSTONES.clear()
    ACTIVE_TASKS.update(restored_tasks)
    persist_history_snapshot(force=True)
    return {
        "count": len(restored_tasks),
        "task_ids": list(restored_tasks.keys()),
    }


async def apply_history_retention_settings():
    removable_groups = module_history_records.collect_disallowed_terminal_record_groups(ACTIVE_TASKS)
    removed_task_ids = []
    if removable_groups:
        removed_task_ids = _perform_deletion_groups(removable_groups)
    await persist_history_snapshot_async(force=True)
    return {
        "removed_count": len(removed_task_ids),
        "removed_task_ids": removed_task_ids,
}


def delete_immediate_terminal_record_groups(task_id: str):
    removable_groups = module_history_records.collect_immediate_terminal_record_groups(ACTIVE_TASKS, task_id)
    if not removable_groups:
        return {
            "removed_count": 0,
            "removed_task_ids": [],
        }

    removed_task_ids = _perform_deletion_groups(removable_groups, log_expired=True)
    persist_history_snapshot(force=True)
    return {
        "removed_count": len(removed_task_ids),
        "removed_task_ids": removed_task_ids,
    }


def _normalize_history_batch_delete_status(status: Any) -> str:
    normalized_status = str(status or "").strip().upper()
    if normalized_status not in HISTORY_BATCH_DELETE_TERMINAL_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=fi18n("ui.backend.text.history_records_batch_delete_status_invalid", {"p0": normalized_status or "-"}),
        )
    return normalized_status


def _require_history_batch_delete_sys_tag(tag: Any) -> None:
    if str(tag or "").strip() != HISTORY_BATCH_DELETE_SYS_TAG:
        raise HTTPException(
            status_code=400,
            detail=fi18n("ui.backend.text.history_records_batch_delete_sys_tag_required"),
        )


def _deletion_group_anchor_ids(groups: list[Dict[str, Any]]) -> list[str]:
    return [
        str(group.get("anchor_id") or "").strip()
        for group in groups or []
        if isinstance(group, dict) and str(group.get("anchor_id") or "").strip()
    ]


def _append_unique_text(target: list[str], values: list[str]) -> None:
    seen = set(target)
    for value in values:
        normalized = str(value or "").strip()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        target.append(normalized)


def _delete_history_record_groups_ready_first(
    groups: list[Dict[str, Any]],
    *,
    record_type: str,
    status_key: str,
) -> Dict[str, Any]:
    requested_groups = [group for group in groups or [] if isinstance(group, dict)]
    removed_task_ids: list[str] = []
    removed_record_ids: list[str] = []

    def delete_groups(ready_groups: list[Dict[str, Any]]) -> None:
        if not ready_groups:
            return
        removed_ids = _perform_deletion_groups(ready_groups)
        if not removed_ids:
            return
        removed_set = set(removed_ids)
        deleted_anchor_ids = [
            anchor_id
            for anchor_id in _deletion_group_anchor_ids(ready_groups)
            if anchor_id in removed_set
        ]
        _append_unique_text(removed_task_ids, removed_ids)
        _append_unique_text(removed_record_ids, deleted_anchor_ids)

    first_split = module_history_processes.split_deletion_groups_by_recording(
        requested_groups,
        ACTIVE_TASKS,
        record_missing=False,
    )
    delete_groups(first_split.get("ready_groups", []))

    second_split = {"pending_groups": first_split.get("pending_groups", []), "pending_ids": first_split.get("pending_ids", [])}
    if second_split["pending_groups"]:
        second_split = module_history_processes.split_deletion_groups_by_recording(
            second_split["pending_groups"],
            ACTIVE_TASKS,
            record_missing=True,
        )
        delete_groups(second_split.get("ready_groups", []))

    if removed_task_ids:
        persist_history_snapshot(force=True)

    pending_groups = second_split.get("pending_groups", [])
    pending_record_ids = _deletion_group_anchor_ids(pending_groups)
    pending_task_ids = [
        str(item or "").strip()
        for item in second_split.get("pending_ids", [])
        if str(item or "").strip()
    ]
    dlog(
        "SYS",
        (
            log_message(
                'main_modules_module_runtime.delete_history_record_groups_ready_first_01',
                f"{record_type}",
                f"{status_key}",
                f"{len(requested_groups)}",
                f"{len(removed_record_ids)}",
                f"{len(pending_record_ids)}",
            )
        ),
    )
    return {
        "status": "success",
        "record_type": record_type,
        "status_key": status_key,
        "requested_count": len(requested_groups),
        "removed_count": len(removed_record_ids),
        "removed_record_ids": removed_record_ids,
        "removed_task_count": len(removed_task_ids),
        "removed_task_ids": removed_task_ids,
        "pending_count": len(pending_record_ids),
        "pending_record_ids": pending_record_ids,
        "pending_task_ids": pending_task_ids,
    }


async def delete_task_history_records_by_status_api(status: Any, tag: Any) -> Dict[str, Any]:
    _require_history_batch_delete_sys_tag(tag)
    status_key = _normalize_history_batch_delete_status(status)
    groups = module_history_records.collect_status_task_record_groups(ACTIVE_TASKS, status_key)
    return _delete_history_record_groups_ready_first(
        groups,
        record_type="task",
        status_key=status_key,
    )


async def delete_plan_history_records_by_status_api(status: Any, tag: Any) -> Dict[str, Any]:
    _require_history_batch_delete_sys_tag(tag)
    status_key = _normalize_history_batch_delete_status(status)
    groups = module_history_records.collect_status_plan_record_groups(ACTIVE_TASKS, status_key)
    return _delete_history_record_groups_ready_first(
        groups,
        record_type="plan",
        status_key=status_key,
    )


async def cleanup_loop():
    """Apply configured retention, including PARTIAL records; never delete children of an active parent plan."""
    while not get_system_shutdown_flag():
        try:
            await asyncio.sleep(HISTORY_CLEANUP_EVALUATE_INTERVAL_SECONDS)

            now = datetime.now(timezone.utc)
            removable_groups = module_history_records.collect_expired_record_groups(ACTIVE_TASKS, now)

            if not removable_groups:
                pass
            else:
                _perform_deletion_groups(removable_groups, log_expired=True)
                await persist_history_snapshot_async(force=True)

        except Exception as e:
            print(log_message('main_modules_module_runtime.cleanup_loop_01', f"{e}"))


async def manual_cleanup_api():
    """Manual cleanup endpoint."""
    try:
        removable_groups = module_history_records.collect_force_clean_record_groups(ACTIVE_TASKS)
        count = 0
        if removable_groups:
            removed_task_ids = _perform_deletion_groups(removable_groups)
            count = len(removed_task_ids)
        if count > 0:
            gc.collect()
            await persist_history_snapshot_async(force=True)

            print("\n" + "!" * 50)
            print(log_message('main_modules_module_runtime.manual_cleanup_api_03'))
            print(log_message('main_modules_module_runtime.manual_cleanup_api_02'))
            print(log_message('main_modules_module_runtime.manual_cleanup_api_01', f"{count}"))
            print("!" * 50 + "\n")

        return {
            "status": "success",
            "message": fi18n("ui.backend.text.history_records_cleaned", {"p0": count}),
            "count": count,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


def _history_scope_tag(task_id: str, task: Dict[str, Any]) -> str:
    normalized_task_id = str(task_id or "").strip()
    strategy_name = str((task or {}).get("strategy_name") or "").strip()
    if strategy_name.startswith("plan_"):
        prefix_map = {
            "plan_both_Scaled": "SCALED",
            "plan_both_CPM": "CPM",
            "plan_both_CFswing01": "CFSWING01",
            "plan_both_CFswing02": "CFSWING02",
            "plan_both_handoff": "HANDOFF",
            "plan_both_gc": "GC",
            "plan_both_grid01": "GRID01",
            "plan_both_grid02": "GRID02",
        }
        prefix = prefix_map.get(
            strategy_name,
            strategy_name.replace("plan_both_", "").replace("plan_", "").upper() or "PLAN",
        )
        suffix = normalized_task_id or "0000"
        return f"{prefix}-{suffix}"

    prefix_map = {
        "limit_in_exchange": "LIMIT",
        "ladder": "LADDER",
        "controlprocess": "CTRL",
    }
    prefix = prefix_map.get(strategy_name, strategy_name.upper() if strategy_name else "TASK")
    suffix = normalized_task_id or "000000"
    return f"{prefix}-{suffix}"


def _print_history_record_log(task_id: str, task: Dict[str, Any], message: str, *, flush: bool = True):
    now_text = format_log_time_utc()
    scope_tag = _history_scope_tag(task_id, task)
    print(f"[{now_text}] [{scope_tag}] {message}", flush=flush)


def _perform_deletion(keys):
    for k in keys:
        CANCELLATION_EVENTS.pop(k, None)
        if k in ACTIVE_TASKS:
            del ACTIVE_TASKS[k]


def _register_deleted_record_tombstones(record_ids: list[str]):
    if not record_ids:
        return
    now_ts = time.time()
    for record_id in record_ids:
        normalized_id = str(record_id or "").strip()
        if not normalized_id:
            continue
        DELETED_RECORD_TOMBSTONES[normalized_id] = now_ts


def _prune_expired_deleted_tombstones():
    if not DELETED_RECORD_TOMBSTONES:
        return
    expire_before = time.time() - HISTORY_DELETED_TOMBSTONE_TTL_SECONDS
    for record_id in list(DELETED_RECORD_TOMBSTONES.keys()):
        if DELETED_RECORD_TOMBSTONES.get(record_id, 0) <= expire_before:
            DELETED_RECORD_TOMBSTONES.pop(record_id, None)


def _perform_deletion_groups(groups: list[Dict[str, Any]], *, log_expired: bool = False) -> list[str]:
    groups = module_history_processes.ensure_deletion_groups_recorded(groups, ACTIVE_TASKS)
    flattened_ids = []
    for group in groups or []:
        anchor_id = str(group.get("anchor_id") or "").strip()
        anchor_task = group.get("anchor_task") if isinstance(group.get("anchor_task"), dict) else {}
        removed_ids = [str(item or "").strip() for item in group.get("removed_ids", []) if str(item or "").strip()]
        if log_expired and anchor_id and anchor_task:
            _print_history_record_log(anchor_id, anchor_task, log_message('main_modules_module_runtime.perform_deletion_groups_01'))
        flattened_ids.extend(removed_ids)

    if flattened_ids:
        _register_deleted_record_tombstones(flattened_ids)
        _perform_deletion(flattened_ids)
    return flattened_ids


async def internal_file_watcher():
    def scan_files(revision: int) -> Dict[str, float]:
        snapshot = {}
        for root, dirs, files in os.walk(WATCH_ROOT_DIR):
            if not module_debug_settings.is_enabled() or module_debug_settings.get_revision() != revision:
                break
            if "__pycache__" in root or "/." in root:
                continue
            for file in files:
                if file.endswith(".py"):
                    path = os.path.join(root, file)
                    try:
                        mtime = os.stat(path).st_mtime
                        snapshot[path] = mtime
                    except Exception:
                        pass
        return snapshot

    last_mtime = None
    last_revision = None

    while not get_system_shutdown_flag():
        await asyncio.sleep(0.5)
        if get_system_shutdown_flag():
            break
        if not module_debug_settings.is_enabled():
            last_mtime = None
            continue
        try:
            revision = module_debug_settings.get_revision()
            current_mtime = await asyncio.to_thread(scan_files, revision)
            if not module_debug_settings.is_enabled() or module_debug_settings.get_revision() != revision:
                last_mtime = None
                continue
            if last_mtime is None or last_revision != revision:
                last_mtime = current_mtime
                last_revision = revision
                continue
            if current_mtime != last_mtime:
                diff = set(current_mtime.items()) ^ set(last_mtime.items())
                if diff:
                    restart = get_standard_restart_task()
                    if restart is not None and not restart.done():
                        last_mtime = current_mtime
                        continue
                    changed_paths = sorted({item[0] for item in diff})
                    dlog('WATCHER', f"change detected | changed_files={len(changed_paths)}")
                    for p in changed_paths[:8]:
                        dlog('WATCHER', f"  - {p}")
                    if len(changed_paths) > 8:
                        dlog('WATCHER', f"  ... and {len(changed_paths) - 8} more")
                    dlog('WATCHER', "trigger instant kill")
                    await _instant_kill(reason="fuse_file_change")
                    break
                last_mtime = current_mtime
        except asyncio.CancelledError:
            dlog('WATCHER', "watcher cancelled")
            raise
        except Exception:
            dlog('WATCHER', "scan error, keep watching")


async def _instant_kill(*, reason):
    from main_app import power, state
    from strategies.alert_modules.webhook_reservations import clear_webhook_links_on_shutdown

    # Ignore repeated fuse requests once shutdown has begun.
    if get_system_shutdown_flag():
        dlog('SYS', log_message('main_modules_module_runtime.instant_kill_01'))
        return

    dlog('SYS', "step1/10 set shutdown flag")
    set_system_shutdown_flag(True)
    clear_webhook_links_on_shutdown()
    pid = os.getpid()
    dlog('SYS', f"step1/10 done | pid={pid}")

    dlog('SYS', "step2/10 cancel task events")
    event_count = 0
    for tid in ACTIVE_TASKS.keys() | CANCELLATION_EVENTS.keys():
        task = ACTIVE_TASKS.get(tid)
        if task is not None and task.get("status") in HISTORY_BATCH_DELETE_TERMINAL_STATUSES:
            continue
        event = CANCELLATION_EVENTS.get(tid)
        request_task_stop(task, event, StopSource.FORCE_RESTART)
        if event is not None:
            event_count += 1
    dlog('SYS', f"step2/10 done | events={event_count}")

    dlog('SYS', "step3/10 cancel asyncio tasks")
    pending = (power.business_tasks | state.STARTUP_BACKGROUND_TASKS) - {asyncio.current_task()}
    for task in pending:
        task.cancel()
    dlog('SYS', f"step3/10 done | pending_tasks={len(pending)}")

    dlog('SYS', "step4/10 persist history snapshot")
    try:
        await asyncio.wait_for(persist_history_snapshot_async(force=True), timeout=8.0)
        dlog('SYS', "step4/10 done")
    except Exception as e:
        dlog('SYS', f"step4/10 warning | persist snapshot failed: {e}")

    dlog('SYS', "step5/10 stopping market feed")
    try:
        await asyncio.wait_for(FEED.stop(), timeout=1.0)
        dlog('SYS', "step5/10 done")
    except Exception as e:
        dlog('SYS', f"step5/10 warning | FEED.stop() timeout/error: {e}")

    dlog('SYS', log_message('main_modules_module_runtime.instant_kill_stop_monitors'))
    try:
        await asyncio.wait_for(shutdown_monitor_services(), timeout=8.0)
        dlog('SYS', "step5/10 monitor services stopped")
    except Exception as e:
        dlog('SYS', f"step5/10 warning | monitor services stop timeout/error: {e}")

    dlog('SYS', "step7/10 write restart marker Y")
    try:
        write_system_marker(LOG_MARKER_Y_FUSE_PRE_EXIT)
        dlog('SYS', "step7/10 done")
    except Exception as e:
        dlog('SYS', f"step7/10 warning | marker Y write failed: {e}")

    try:
        lifecycle_audit.record_restart(reason)
    finally:
        os._exit(0)




