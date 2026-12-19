
from main_app.log_text import log_message
import json
import os
from typing import Any, Dict, Optional

from exchanges.utils import LogManager, dlog

SYSTEM_LOG_SETTINGS_FILE = os.path.join(os.getcwd(), "data", "system_log_settings.json")
SYSTEM_LOG_RECORD_ENABLED_DEFAULT = True
SYSTEM_LOG_TRANSPORT_ENABLED_DEFAULT = True

_system_log_record_enabled = SYSTEM_LOG_RECORD_ENABLED_DEFAULT
_system_log_transport_enabled = SYSTEM_LOG_TRANSPORT_ENABLED_DEFAULT


def _ensure_parent_dir() -> None:
    parent_dir = os.path.dirname(SYSTEM_LOG_SETTINGS_FILE)
    if parent_dir and not os.path.exists(parent_dir):
        os.makedirs(parent_dir, exist_ok=True)


def _read_settings_file() -> Dict[str, Any]:
    if not os.path.exists(SYSTEM_LOG_SETTINGS_FILE):
        return {}
    try:
        with open(SYSTEM_LOG_SETTINGS_FILE, "r", encoding="utf-8") as file_obj:
            payload = json.load(file_obj)
        return payload if isinstance(payload, dict) else {}
    except Exception:
        return {}


def _write_settings_file(payload: Dict[str, Any]) -> None:
    _ensure_parent_dir()
    with open(SYSTEM_LOG_SETTINGS_FILE, "w", encoding="utf-8") as file_obj:
        json.dump(payload, file_obj, ensure_ascii=False, indent=2)


def _read_current_max_seq(log_manager: Optional[LogManager] = None) -> int:
    manager = log_manager or LogManager.instance()
    snapshot = manager.get_logs(10**18)
    max_seq = snapshot.get("max_seq", 0) if isinstance(snapshot, dict) else 0
    try:
        return max(0, int(max_seq))
    except Exception:
        return 0


def _normalize_settings(
    record_enabled: Optional[bool] = None,
    transport_enabled: Optional[bool] = None,
) -> Dict[str, bool]:
    next_record_enabled = (
        _system_log_record_enabled if record_enabled is None else bool(record_enabled)
    )
    next_transport_enabled = (
        _system_log_transport_enabled if transport_enabled is None else bool(transport_enabled)
    )

    if not next_record_enabled:
        next_transport_enabled = False
    if next_transport_enabled:
        next_record_enabled = True

    return {
        "record_enabled": next_record_enabled,
        "transport_enabled": next_transport_enabled,
    }


def _apply_runtime_settings(settings: Dict[str, bool], log_manager: Optional[LogManager] = None) -> None:
    global _system_log_record_enabled, _system_log_transport_enabled

    _system_log_record_enabled = bool(settings.get("record_enabled", SYSTEM_LOG_RECORD_ENABLED_DEFAULT))
    _system_log_transport_enabled = bool(
        settings.get("transport_enabled", SYSTEM_LOG_TRANSPORT_ENABLED_DEFAULT)
    )

    manager = log_manager or LogManager.instance()
    manager.set_record_enabled(_system_log_record_enabled)
    manager.set_transport_enabled(_system_log_transport_enabled)


def bootstrap() -> None:
    payload = _read_settings_file()
    settings = _normalize_settings(
        record_enabled=payload.get(
            "record_enabled",
            SYSTEM_LOG_RECORD_ENABLED_DEFAULT,
        ),
        transport_enabled=payload.get(
            "transport_enabled",
            payload.get(
                "record_enabled",
                SYSTEM_LOG_TRANSPORT_ENABLED_DEFAULT,
            ),
        ),
    )
    _apply_runtime_settings(settings)


def is_record_enabled() -> bool:
    return bool(_system_log_record_enabled)


def is_transport_enabled() -> bool:
    return bool(_system_log_transport_enabled)


def build_response(log_manager: Optional[LogManager] = None) -> Dict[str, Any]:
    return {
        "record_enabled": is_record_enabled(),
        "transport_enabled": is_transport_enabled(),
        "max_seq": _read_current_max_seq(log_manager),
    }


def update_settings(
    record_enabled: Optional[bool] = None,
    transport_enabled: Optional[bool] = None,
    log_manager: Optional[LogManager] = None,
) -> Dict[str, Any]:
    settings = _normalize_settings(
        record_enabled=record_enabled,
        transport_enabled=transport_enabled,
    )
    previous_record_enabled = is_record_enabled()
    previous_transport_enabled = is_transport_enabled()

    _write_settings_file(settings)
    _apply_runtime_settings(settings, log_manager=log_manager)

    if settings["record_enabled"] != previous_record_enabled and settings["record_enabled"]:
        dlog("SETTINGS", log_message('main_modules_module_system_log_settings.update_settings_03'))
    if settings["transport_enabled"] != previous_transport_enabled and settings["record_enabled"]:
        dlog("SETTINGS", log_message(
            'main_modules_module_system_log_settings.update_settings_02',
            f"{log_message('main_modules_module_system_log_settings.update_settings_05') if settings['transport_enabled'] else log_message('main_modules_module_system_log_settings.update_settings_04')}",
        ))
    if previous_record_enabled and not settings["record_enabled"]:
        dlog("SETTINGS", log_message('main_modules_module_system_log_settings.update_settings_01'))

    return build_response(log_manager)


bootstrap()
