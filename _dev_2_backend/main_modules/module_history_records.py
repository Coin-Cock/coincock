"""Historical task and plan retention settings and snapshot persistence."""

from main_app.log_text import log_message
import json
from datetime import datetime, timezone
from itertools import count
from pathlib import Path
from threading import Lock
from typing import Any, Dict, List, Optional, Set

from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules.task_execution_state import RUNNERS
from main_modules import trading_archive_store as archive
from strategies.alert_modules.trigger_count import settle_alert_task

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
HISTORY_RECORD_SETTINGS_PATH = DATA_DIR / "history_record_settings.json"

RETENTION_OPTION_TASK = "TASK"
RETENTION_OPTION_PLAN = "PLAN"
RETENTION_OPTION_ORDER = [RETENTION_OPTION_TASK, RETENTION_OPTION_PLAN]

TERMINAL_TASK_STATUSES = {"COMPLETED", "CANCELLED", "FAILED", "PARTIAL"}
DEFAULT_RESTART_RETENTION: List[str] = [RETENTION_OPTION_TASK, RETENTION_OPTION_PLAN]
DEFAULT_TASK_CLEANUP_DAYS = 15
DEFAULT_PLAN_CLEANUP_DAYS = 15
MAX_CLEANUP_DAYS = 3650

HISTORY_RETENTION_DAYS_KEY = "_history_retention_days"
HISTORY_RETENTION_KIND_KEY = "_history_retention_kind"

_history_restart_retention = list(DEFAULT_RESTART_RETENTION)
_history_task_cleanup_days = int(DEFAULT_TASK_CLEANUP_DAYS)
_history_plan_cleanup_days = int(DEFAULT_PLAN_CLEANUP_DAYS)
_snapshot_lock = Lock()
_snapshot_generation = count(1)
_written_snapshot_generation = 0


def _ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _read_json_file(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def _write_json_file(path: Path, payload: Dict[str, Any]) -> None:
    _ensure_data_dir()
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _normalize_restart_retention(raw_value: Any) -> List[str]:
    if raw_value is None:
        normalized_input: List[str] = list(_history_restart_retention)
    elif isinstance(raw_value, (list, tuple, set)):
        normalized_input = [str(item or "").strip().upper() for item in raw_value]
    else:
        normalized_input = [str(raw_value or "").strip().upper()]

    result: List[str] = []
    for option in RETENTION_OPTION_ORDER:
        if option in normalized_input and option not in result:
            result.append(option)
    return result


def _normalize_cleanup_days(raw_value: Any, fallback: int) -> int:
    if raw_value is None:
        return int(fallback)
    try:
        cleanup_days = int(raw_value)
    except Exception as exc:
        raise ValueError(fi18n("ui.backend.text.history_retention_days_must_be_integer")) from exc
    if cleanup_days < 0:
        raise ValueError(fi18n("ui.backend.text.history_retention_days_cannot_be_negative"))
    if cleanup_days > MAX_CLEANUP_DAYS:
        raise ValueError(
            fi18n("ui.backend.text.history_retention_days_too_large", {"p0": MAX_CLEANUP_DAYS})
        )
    return cleanup_days


def _sanitize_jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat()
    if isinstance(value, dict):
        return {str(key): _sanitize_jsonable(val) for key, val in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_sanitize_jsonable(item) for item in value]
    return str(value)


def _is_plan_root(task: Dict[str, Any]) -> bool:
    return str(task.get("strategy_name") or "").strip().startswith("plan_")


def _is_child_task(task: Dict[str, Any]) -> bool:
    return bool(str(task.get("parent_id") or "").strip())


def _is_standalone_task(task: Dict[str, Any]) -> bool:
    return not _is_plan_root(task) and not _is_child_task(task)


def _is_terminal_status(status: Any) -> bool:
    return str(status or "").strip().upper() in TERMINAL_TASK_STATUSES


def _collect_plan_child_ids(tasks_by_id: Dict[str, Dict[str, Any]], plan_id: str) -> List[str]:
    return sorted(
        str(task_id)
        for task_id, task in tasks_by_id.items()
        if str(task.get("parent_id") or "").strip() == str(plan_id or "").strip()
    )


def _set_task_retention_metadata(task: Dict[str, Any], retention_kind: str, retention_days: int) -> None:
    if not isinstance(task, dict):
        return
    task[HISTORY_RETENTION_KIND_KEY] = retention_kind
    task[HISTORY_RETENTION_DAYS_KEY] = int(retention_days)


def _get_task_retention_days(task: Dict[str, Any], fallback_days: int) -> int:
    raw_value = task.get(HISTORY_RETENTION_DAYS_KEY) if isinstance(task, dict) else None
    return _normalize_cleanup_days(raw_value, fallback_days)


def _stamp_standalone_task_retention(task: Dict[str, Any]) -> None:
    final_days = _get_task_retention_days(task, get_task_cleanup_days())
    _set_task_retention_metadata(task, RETENTION_OPTION_TASK, final_days)


def _stamp_plan_retention(tasks_by_id: Dict[str, Dict[str, Any]], plan_id: str, retention_days: Optional[int] = None) -> None:
    normalized_plan_id = str(plan_id or "").strip()
    if not normalized_plan_id:
        return

    plan_task = tasks_by_id.get(normalized_plan_id)
    if not isinstance(plan_task, dict):
        return

    final_days = _normalize_cleanup_days(
        retention_days,
        _get_task_retention_days(plan_task, get_plan_cleanup_days()),
    )
    _set_task_retention_metadata(plan_task, RETENTION_OPTION_PLAN, final_days)

    for child_id in _collect_plan_child_ids(tasks_by_id, normalized_plan_id):
        child_task = tasks_by_id.get(child_id)
        if not isinstance(child_task, dict):
            continue
        _set_task_retention_metadata(child_task, RETENTION_OPTION_PLAN, final_days)


def stamp_terminal_retention_metadata(task_id: str, tasks_by_id: Dict[str, Dict[str, Any]]) -> None:
    task = tasks_by_id.get(str(task_id or "").strip())
    if not isinstance(task, dict):
        return
    if not _is_terminal_status(task.get("status")):
        return
    if HISTORY_RETENTION_DAYS_KEY in task:
        return

    if _is_standalone_task(task):
        _stamp_standalone_task_retention(task)
        return

    if _is_plan_root(task):
        _stamp_plan_retention(tasks_by_id, str(task.get("task_id") or task_id))
        return


def _build_snapshot_keep_ids(tasks_by_id: Dict[str, Dict[str, Any]]) -> Set[str]:
    keep_ids: Set[str] = set()

    if is_task_restart_retention_enabled():
        for task_id, task in tasks_by_id.items():
            if _is_standalone_task(task):
                keep_ids.add(str(task_id))

    if is_plan_restart_retention_enabled():
        for task_id, task in tasks_by_id.items():
            if _is_plan_root(task):
                keep_ids.add(str(task_id))
        for task_id, task in tasks_by_id.items():
            parent_id = str(task.get("parent_id") or "").strip()
            if parent_id and parent_id in keep_ids:
                keep_ids.add(str(task_id))

    return keep_ids


def _snapshot_task(task_id: str, task: Dict[str, Any]) -> Dict[str, Any]:
    executing = task_id in RUNNERS
    snapshot = capture_task_record(task)
    if executing and _is_terminal_status(snapshot.get("status")):
        snapshot["status"] = "SETTLING"
        snapshot.pop("end_time", None)
    return snapshot


def capture_task_record(task: Dict[str, Any]) -> Dict[str, Any]:
    return _sanitize_jsonable(task)


def _sorted_snapshot_tasks(tasks_by_id: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    keep_ids = _build_snapshot_keep_ids(tasks_by_id)
    ordered_items = sorted(
        (
            (task_id, _snapshot_task(task_id, task))
            for task_id, task in tasks_by_id.items()
            if str(task_id) in keep_ids
        ),
        key=lambda item: (
            str((item[1] or {}).get("creation_time") or ""),
            str(item[0]),
        ),
    )
    return [task for _, task in ordered_items]


def _build_snapshot_payload(tasks_by_id: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    return {
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "tasks": _sorted_snapshot_tasks(tasks_by_id),
    }


def _normalize_loaded_task(task: Dict[str, Any], now_iso: str) -> Dict[str, Any]:
    normalized = _sanitize_jsonable(task)
    if not isinstance(normalized, dict):
        normalized = {}

    task_id = str(normalized.get("task_id") or "").strip()
    if not task_id:
        return {}

    normalized["task_id"] = task_id
    if not isinstance(normalized.get("params"), dict):
        normalized["params"] = {}
    if _is_plan_root(normalized) and not isinstance(normalized.get("plan_state"), dict):
        normalized["plan_state"] = {"tr": []}
    normalized["trigger_signal"] = False

    current_status = str(normalized.get("status") or "").strip().upper()
    if current_status not in TERMINAL_TASK_STATUSES:
        normalized["status"] = "CANCELLED"
        settle_alert_task(normalized, cancelled=True)
        normalized["progress"] = fi18n("ui.backend.text.task_finished_after_service_restart")
        normalized["end_time"] = now_iso
        normalized["error"] = fi18n("ui.backend.text.task_restored_after_restart_was_running")
    elif not str(normalized.get("end_time") or "").strip():
        normalized["end_time"] = now_iso

    return normalized


def _parse_end_time(task: Dict[str, Any]) -> Optional[datetime]:
    end_time_text = str(task.get("end_time") or "").strip()
    if not end_time_text:
        return None
    try:
        return datetime.fromisoformat(end_time_text.replace("Z", "+00:00"))
    except Exception:
        return None


def _build_record_group(anchor_id: str, anchor_task: Dict[str, Any], removed_ids: List[str]) -> Dict[str, Any]:
    return {
        "anchor_id": str(anchor_id),
        "anchor_task": anchor_task,
        "removed_ids": [str(item) for item in removed_ids],
    }


def collect_disallowed_terminal_record_groups(tasks_by_id: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    groups: List[Dict[str, Any]] = []
    processed_ids: Set[str] = set()

    for task_id, task in tasks_by_id.items():
        normalized_task_id = str(task_id)
        if normalized_task_id in processed_ids:
            continue
        if not _is_terminal_status(task.get("status")):
            continue

        if _is_standalone_task(task):
            if not is_task_restart_retention_enabled():
                groups.append(_build_record_group(normalized_task_id, task, [normalized_task_id]))
                processed_ids.add(normalized_task_id)
            continue

        if _is_plan_root(task):
            if not is_plan_restart_retention_enabled():
                removed_ids = [normalized_task_id, *_collect_plan_child_ids(tasks_by_id, normalized_task_id)]
                groups.append(_build_record_group(normalized_task_id, task, removed_ids))
                processed_ids.update(removed_ids)
            continue

        parent_id = str(task.get("parent_id") or "").strip()
        parent_task = tasks_by_id.get(parent_id)
        if not isinstance(parent_task, dict):
            groups.append(_build_record_group(normalized_task_id, task, [normalized_task_id]))
            processed_ids.add(normalized_task_id)

    return groups


def collect_expired_record_groups(tasks_by_id: Dict[str, Dict[str, Any]], now: datetime) -> List[Dict[str, Any]]:
    groups: List[Dict[str, Any]] = []
    processed_ids: Set[str] = set()

    for task_id, task in tasks_by_id.items():
        normalized_task_id = str(task_id)
        if normalized_task_id in processed_ids:
            continue
        if not _is_terminal_status(task.get("status")):
            continue

        if _is_standalone_task(task):
            end_at = _parse_end_time(task)
            if not end_at:
                continue
            threshold_days = _get_task_retention_days(task, get_task_cleanup_days())
            if (now - end_at).total_seconds() < threshold_days * 24 * 60 * 60:
                continue
            groups.append(_build_record_group(normalized_task_id, task, [normalized_task_id]))
            processed_ids.add(normalized_task_id)
            continue

        if _is_plan_root(task):
            end_at = _parse_end_time(task)
            if not end_at:
                continue
            threshold_days = _get_task_retention_days(task, get_plan_cleanup_days())
            if (now - end_at).total_seconds() < threshold_days * 24 * 60 * 60:
                continue
            removed_ids = [normalized_task_id, *_collect_plan_child_ids(tasks_by_id, normalized_task_id)]
            groups.append(_build_record_group(normalized_task_id, task, removed_ids))
            processed_ids.update(removed_ids)
            continue

        parent_id = str(task.get("parent_id") or "").strip()
        parent_task = tasks_by_id.get(parent_id)
        if isinstance(parent_task, dict) and _is_plan_root(parent_task):
            continue

        end_at = _parse_end_time(task)
        if not end_at:
            continue
        threshold_days = _get_task_retention_days(task, get_task_cleanup_days())
        if (now - end_at).total_seconds() < threshold_days * 24 * 60 * 60:
            continue
        groups.append(_build_record_group(normalized_task_id, task, [normalized_task_id]))
        processed_ids.add(normalized_task_id)

    return groups


def collect_force_clean_record_groups(tasks_by_id: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    groups: List[Dict[str, Any]] = []
    processed_ids: Set[str] = set()

    for task_id, task in tasks_by_id.items():
        normalized_task_id = str(task_id)
        if normalized_task_id in processed_ids:
            continue
        if not _is_terminal_status(task.get("status")):
            continue

        if _is_standalone_task(task):
            groups.append(_build_record_group(normalized_task_id, task, [normalized_task_id]))
            processed_ids.add(normalized_task_id)
            continue

        if _is_plan_root(task):
            removed_ids = [normalized_task_id, *_collect_plan_child_ids(tasks_by_id, normalized_task_id)]
            groups.append(_build_record_group(normalized_task_id, task, removed_ids))
            processed_ids.update(removed_ids)
            continue

        parent_id = str(task.get("parent_id") or "").strip()
        parent_task = tasks_by_id.get(parent_id)
        if isinstance(parent_task, dict) and _is_plan_root(parent_task):
            continue

        groups.append(_build_record_group(normalized_task_id, task, [normalized_task_id]))
        processed_ids.add(normalized_task_id)

    return groups


def collect_status_task_record_groups(
    tasks_by_id: Dict[str, Dict[str, Any]],
    status: str,
) -> List[Dict[str, Any]]:
    normalized_status = str(status or "").strip().upper()
    if normalized_status not in TERMINAL_TASK_STATUSES:
        return []

    groups: List[Dict[str, Any]] = []
    for task_id, task in tasks_by_id.items():
        normalized_task_id = str(task_id)
        if not isinstance(task, dict):
            continue
        if not _is_standalone_task(task):
            continue
        if str(task.get("status") or "").strip().upper() != normalized_status:
            continue
        groups.append(_build_record_group(normalized_task_id, task, [normalized_task_id]))
    return groups


def collect_status_plan_record_groups(
    tasks_by_id: Dict[str, Dict[str, Any]],
    status: str,
) -> List[Dict[str, Any]]:
    normalized_status = str(status or "").strip().upper()
    if normalized_status not in TERMINAL_TASK_STATUSES:
        return []

    groups: List[Dict[str, Any]] = []
    processed_ids: Set[str] = set()
    for task_id, task in tasks_by_id.items():
        normalized_task_id = str(task_id)
        if normalized_task_id in processed_ids:
            continue
        if not isinstance(task, dict):
            continue
        if not _is_plan_root(task):
            continue
        if str(task.get("status") or "").strip().upper() != normalized_status:
            continue

        child_ids = _collect_plan_child_ids(tasks_by_id, normalized_task_id)
        active_child_ids = [
            child_id
            for child_id in child_ids
            if not _is_terminal_status((tasks_by_id.get(child_id) or {}).get("status"))
        ]
        if active_child_ids:
            continue

        removed_ids = [normalized_task_id, *child_ids]
        groups.append(_build_record_group(normalized_task_id, task, removed_ids))
        processed_ids.update(removed_ids)
    return groups


def collect_immediate_terminal_record_groups(
    tasks_by_id: Dict[str, Dict[str, Any]],
    task_id: str,
) -> List[Dict[str, Any]]:
    normalized_task_id = str(task_id or "").strip()
    task = tasks_by_id.get(normalized_task_id)
    if not isinstance(task, dict):
        return []
    if not _is_terminal_status(task.get("status")):
        return []

    if _is_standalone_task(task):
        if _get_task_retention_days(task, get_task_cleanup_days()) == 0:
            return [_build_record_group(normalized_task_id, task, [normalized_task_id])]
        return []

    if _is_plan_root(task):
        if _get_task_retention_days(task, get_plan_cleanup_days()) == 0:
            removed_ids = [normalized_task_id, *_collect_plan_child_ids(tasks_by_id, normalized_task_id)]
            return [_build_record_group(normalized_task_id, task, removed_ids)]
        return []

    return []


def bootstrap() -> None:
    global _history_restart_retention, _history_task_cleanup_days, _history_plan_cleanup_days

    payload = _read_json_file(HISTORY_RECORD_SETTINGS_PATH)
    _history_restart_retention = _normalize_restart_retention(
        payload.get("restart_retention", DEFAULT_RESTART_RETENTION)
    )
    _history_task_cleanup_days = _normalize_cleanup_days(
        payload.get("task_cleanup_days"),
        DEFAULT_TASK_CLEANUP_DAYS,
    )
    _history_plan_cleanup_days = _normalize_cleanup_days(
        payload.get("plan_cleanup_days"),
        DEFAULT_PLAN_CLEANUP_DAYS,
    )


def build_response() -> Dict[str, Any]:
    return {
        "restart_retention": list(_history_restart_retention),
        "task_cleanup_days": int(_history_task_cleanup_days),
        "plan_cleanup_days": int(_history_plan_cleanup_days),
        "retain_task_history": is_task_restart_retention_enabled(),
        "retain_plan_history": is_plan_restart_retention_enabled(),
    }


def update_settings(
    *,
    restart_retention: Any = None,
    task_cleanup_days: Any = None,
    plan_cleanup_days: Any = None,
) -> Dict[str, Any]:
    global _history_restart_retention, _history_task_cleanup_days, _history_plan_cleanup_days

    next_restart_retention = _normalize_restart_retention(restart_retention)
    next_task_cleanup_days = _normalize_cleanup_days(task_cleanup_days, _history_task_cleanup_days)
    next_plan_cleanup_days = _normalize_cleanup_days(plan_cleanup_days, _history_plan_cleanup_days)
    previous_restart_retention = list(_history_restart_retention)
    previous_task_cleanup_days = int(_history_task_cleanup_days)
    previous_plan_cleanup_days = int(_history_plan_cleanup_days)

    payload = {
        "restart_retention": next_restart_retention,
        "task_cleanup_days": next_task_cleanup_days,
        "plan_cleanup_days": next_plan_cleanup_days,
    }
    _write_json_file(HISTORY_RECORD_SETTINGS_PATH, payload)

    _history_restart_retention = next_restart_retention
    _history_task_cleanup_days = next_task_cleanup_days
    _history_plan_cleanup_days = next_plan_cleanup_days

    if previous_restart_retention != next_restart_retention:
        dlog(
            "SETTINGS",
            log_message(
                'main_modules_module_history_records.update_settings_03',
                f"{','.join(previous_restart_retention) or 'NONE'}",
                f"{','.join(next_restart_retention) or 'NONE'}",
            ),
        )
    if previous_task_cleanup_days != next_task_cleanup_days:
        dlog(
            "SETTINGS",
            log_message(
                'main_modules_module_history_records.update_settings_02',
                f"{previous_task_cleanup_days}",
                f"{next_task_cleanup_days}",
            ),
        )
    if previous_plan_cleanup_days != next_plan_cleanup_days:
        dlog(
            "SETTINGS",
            log_message(
                'main_modules_module_history_records.update_settings_01',
                f"{previous_plan_cleanup_days}",
                f"{next_plan_cleanup_days}",
            ),
        )

    return build_response()


def is_task_restart_retention_enabled() -> bool:
    return RETENTION_OPTION_TASK in _history_restart_retention


def is_plan_restart_retention_enabled() -> bool:
    return RETENTION_OPTION_PLAN in _history_restart_retention


def get_task_cleanup_days() -> int:
    return int(_history_task_cleanup_days)


def get_plan_cleanup_days() -> int:
    return int(_history_plan_cleanup_days)


def load_snapshot_tasks() -> Dict[str, Dict[str, Any]]:
    raw_tasks = archive.rows("task_snapshots")

    raw_map: Dict[str, Dict[str, Any]] = {}
    for item in raw_tasks:
        if not isinstance(item, dict):
            continue
        task_id = str(item.get("task_id") or "").strip()
        if not task_id:
            continue
        raw_map[task_id] = item

    keep_ids = _build_snapshot_keep_ids(raw_map)
    now_iso = datetime.now(timezone.utc).isoformat()
    restored: Dict[str, Dict[str, Any]] = {}
    interrupted_plan_ids: List[str] = []
    interrupted_record_ids: List[str] = []
    for task_id in keep_ids:
        raw_task = raw_map.get(task_id) or {}
        restored_task = _normalize_loaded_task(raw_task, now_iso)
        if restored_task:
            restored[task_id] = restored_task
            if not _is_terminal_status(raw_task.get("status")):
                interrupted_record_ids.append(task_id)
                if _is_plan_root(raw_task):
                    interrupted_plan_ids.append(task_id)

    if interrupted_plan_ids:
        from plans.PlanTray import export_plan_trays_to_plan_state
        from plans.plan_CPM_terminal_close_transcription import finalize_terminal_close_transcription_flags

        for plan_id in interrupted_plan_ids:
            export_plan_trays_to_plan_state(restored, plan_id, finalize=True)
            finalize_terminal_close_transcription_flags(restored, plan_id)

    for task_id in interrupted_record_ids:
        stamp_terminal_retention_metadata(task_id, restored)
    return restored


def capture_snapshot(tasks_by_id: Dict[str, Dict[str, Any]]) -> tuple[int, List[Dict[str, Any]]]:
    """Capture on the task-owning event loop before dispatching a write."""
    return next(_snapshot_generation), _build_snapshot_payload(tasks_by_id)["tasks"]


def write_snapshot(snapshot: tuple[int, List[Dict[str, Any]]], *, force: bool = False) -> Dict[str, Any]:
    global _written_snapshot_generation
    generation, tasks = snapshot
    with _snapshot_lock:
        if generation <= _written_snapshot_generation:
            return {"saved": False, "count": len(tasks), "status": "superseded"}
        changed = archive.replace("task_snapshots", ((task["task_id"], task) for task in tasks))
        _written_snapshot_generation = generation
        return {"saved": changed or bool(force and tasks), "count": len(tasks),
                "status": "written" if changed else "unchanged"}


def persist_snapshot(tasks_by_id: Dict[str, Dict[str, Any]], *, force: bool = False) -> Dict[str, Any]:
    return write_snapshot(capture_snapshot(tasks_by_id), force=force)


bootstrap()
