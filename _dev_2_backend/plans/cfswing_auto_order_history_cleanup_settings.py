"""CFswing automatic-order history cleanup settings."""


from main_app.log_text import log_message
import json
from pathlib import Path
from typing import Any, Dict, Optional

from exchanges.utils import dlog

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
CFSWING_AUTO_ORDER_HISTORY_CLEANUP_SETTINGS_PATH = (
    DATA_DIR / "cfswing_auto_order_history_cleanup_settings.json"
)
CFSWING_AUTO_CLEAR_INVALID_AUTO_ORDER_HISTORY_DEFAULT = True

_auto_clear_invalid_auto_order_history = (
    CFSWING_AUTO_CLEAR_INVALID_AUTO_ORDER_HISTORY_DEFAULT
)


def _ensure_parent_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _read_settings_file() -> Dict[str, Any]:
    if not CFSWING_AUTO_ORDER_HISTORY_CLEANUP_SETTINGS_PATH.exists():
        return {}
    try:
        with CFSWING_AUTO_ORDER_HISTORY_CLEANUP_SETTINGS_PATH.open(
            "r",
            encoding="utf-8",
        ) as file_obj:
            payload = json.load(file_obj)
        return payload if isinstance(payload, dict) else {}
    except Exception:
        return {}


def _write_settings_file(payload: Dict[str, Any]) -> None:
    _ensure_parent_dir()
    with CFSWING_AUTO_ORDER_HISTORY_CLEANUP_SETTINGS_PATH.open(
        "w",
        encoding="utf-8",
    ) as file_obj:
        json.dump(payload, file_obj, ensure_ascii=False, indent=2)


def _normalize_enabled(value: Any, fallback: Optional[bool] = None) -> bool:
    if fallback is None:
        fallback = _auto_clear_invalid_auto_order_history
    if value is None:
        return bool(fallback)
    if isinstance(value, bool):
        return value
    normalized = str(value).strip().lower()
    if normalized in {"true", "1", "yes", "on"}:
        return True
    if normalized in {"false", "0", "no", "off"}:
        return False
    return bool(fallback)


def _apply_runtime_settings(*, auto_clear_invalid_auto_order_history: bool) -> None:
    global _auto_clear_invalid_auto_order_history
    _auto_clear_invalid_auto_order_history = bool(auto_clear_invalid_auto_order_history)


def bootstrap() -> None:
    payload = _read_settings_file()
    _apply_runtime_settings(
        auto_clear_invalid_auto_order_history=_normalize_enabled(
            payload.get("auto_clear_invalid_auto_order_history"),
            CFSWING_AUTO_CLEAR_INVALID_AUTO_ORDER_HISTORY_DEFAULT,
        )
    )


def build_response() -> Dict[str, Any]:
    return {
        "auto_clear_invalid_auto_order_history": bool(
            _auto_clear_invalid_auto_order_history
        )
    }


def update_settings(
    *,
    auto_clear_invalid_auto_order_history: Optional[Any] = None,
) -> Dict[str, Any]:
    previous_enabled = bool(_auto_clear_invalid_auto_order_history)
    next_enabled = _normalize_enabled(
        auto_clear_invalid_auto_order_history,
        previous_enabled,
    )

    if next_enabled == previous_enabled:
        return build_response()

    _write_settings_file(
        {
            "auto_clear_invalid_auto_order_history": next_enabled,
        }
    )
    _apply_runtime_settings(
        auto_clear_invalid_auto_order_history=next_enabled,
    )

    dlog(
        "SETTINGS",
        log_message(
            'plans_cfswing_auto_order_history_cleanup_settings.update_settings_01',
            f"{log_message('plans_cfswing_auto_order_history_cleanup_settings.update_settings_03') if previous_enabled else log_message('plans_cfswing_auto_order_history_cleanup_settings.update_settings_02')}",
            f"{log_message('plans_cfswing_auto_order_history_cleanup_settings.update_settings_03') if next_enabled else log_message('plans_cfswing_auto_order_history_cleanup_settings.update_settings_02')}",
        ),
    )
    return build_response()


def is_auto_clear_invalid_auto_order_history_enabled() -> bool:
    return bool(_auto_clear_invalid_auto_order_history)


bootstrap()
