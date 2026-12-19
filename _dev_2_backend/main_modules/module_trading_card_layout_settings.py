"""Trading-card layout settings."""

from main_app.log_text import log_message
import json
from pathlib import Path
from typing import Any, Dict, Optional

from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
TRADING_CARD_LAYOUT_SETTINGS_PATH = DATA_DIR / "trading_card_layout_settings.json"

VIEW_MODE_LIST = "LIST"
VIEW_MODE_TILE = "TILE"
VIEW_MODE_OPTIONS = {VIEW_MODE_LIST, VIEW_MODE_TILE}
TASK_VIEW_MODE_DEFAULT = VIEW_MODE_LIST
PLAN_VIEW_MODE_DEFAULT = VIEW_MODE_TILE
TILE_COLUMNS_DEFAULT = 3
TILE_COLUMNS_MIN = 2
TILE_COLUMNS_MAX = 5

_task_view_mode = TASK_VIEW_MODE_DEFAULT
_task_tile_columns = TILE_COLUMNS_DEFAULT
_plan_view_mode = PLAN_VIEW_MODE_DEFAULT
_plan_tile_columns = TILE_COLUMNS_DEFAULT


def _ensure_parent_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _read_settings_file() -> Dict[str, Any]:
    if not TRADING_CARD_LAYOUT_SETTINGS_PATH.exists():
        return {}
    try:
        with TRADING_CARD_LAYOUT_SETTINGS_PATH.open("r", encoding="utf-8") as file_obj:
            payload = json.load(file_obj)
        return payload if isinstance(payload, dict) else {}
    except Exception:
        return {}


def _write_settings_file(payload: Dict[str, Any]) -> None:
    _ensure_parent_dir()
    with TRADING_CARD_LAYOUT_SETTINGS_PATH.open("w", encoding="utf-8") as file_obj:
        json.dump(payload, file_obj, ensure_ascii=False, indent=2)


def _normalize_view_mode(value: Any, fallback: str) -> str:
    normalized = str(value or fallback or VIEW_MODE_LIST).strip().upper()
    if normalized not in VIEW_MODE_OPTIONS:
        raise ValueError(fi18n("ui.backend.text.trading_card_layout_view_mode_invalid"))
    return normalized


def _normalize_tile_columns(value: Any, fallback: int) -> int:
    if value is None:
        return int(fallback)
    try:
        if isinstance(value, bool):
            raise ValueError
        raw_text = str(value).strip()
        if not raw_text or raw_text.startswith(("+", "-")) or "." in raw_text:
            raise ValueError
        parsed = int(raw_text)
    except Exception as exc:
        raise ValueError(fi18n("ui.backend.text.trading_card_layout_columns_must_be_integer")) from exc

    if parsed < TILE_COLUMNS_MIN or parsed > TILE_COLUMNS_MAX:
        raise ValueError(
            fi18n(
                "ui.backend.text.trading_card_layout_columns_out_of_range",
                {"p0": TILE_COLUMNS_MIN, "p1": TILE_COLUMNS_MAX},
            )
        )
    return parsed


def _apply_runtime_settings(
    *,
    task_view_mode: str,
    task_tile_columns: int,
    plan_view_mode: str,
    plan_tile_columns: int,
) -> None:
    global _task_view_mode, _task_tile_columns, _plan_view_mode, _plan_tile_columns
    _task_view_mode = str(task_view_mode).strip().upper()
    _task_tile_columns = int(task_tile_columns)
    _plan_view_mode = str(plan_view_mode).strip().upper()
    _plan_tile_columns = int(plan_tile_columns)


def bootstrap() -> None:
    payload = _read_settings_file()
    try:
        task_view_mode = _normalize_view_mode(payload.get("task_view_mode"), TASK_VIEW_MODE_DEFAULT)
    except ValueError:
        task_view_mode = TASK_VIEW_MODE_DEFAULT
    try:
        task_tile_columns = _normalize_tile_columns(
            payload.get("task_tile_columns"),
            TILE_COLUMNS_DEFAULT,
        )
    except ValueError:
        task_tile_columns = TILE_COLUMNS_DEFAULT
    try:
        plan_view_mode = _normalize_view_mode(payload.get("plan_view_mode"), PLAN_VIEW_MODE_DEFAULT)
    except ValueError:
        plan_view_mode = PLAN_VIEW_MODE_DEFAULT
    try:
        plan_tile_columns = _normalize_tile_columns(
            payload.get("plan_tile_columns"),
            TILE_COLUMNS_DEFAULT,
        )
    except ValueError:
        plan_tile_columns = TILE_COLUMNS_DEFAULT

    _apply_runtime_settings(
        task_view_mode=task_view_mode,
        task_tile_columns=task_tile_columns,
        plan_view_mode=plan_view_mode,
        plan_tile_columns=plan_tile_columns,
    )


def build_response() -> Dict[str, Any]:
    return {
        "task_view_mode": str(_task_view_mode),
        "task_tile_columns": int(_task_tile_columns),
        "plan_view_mode": str(_plan_view_mode),
        "plan_tile_columns": int(_plan_tile_columns),
    }


def update_settings(
    *,
    task_view_mode: Optional[Any] = None,
    task_tile_columns: Optional[Any] = None,
    plan_view_mode: Optional[Any] = None,
    plan_tile_columns: Optional[Any] = None,
) -> Dict[str, Any]:
    previous = build_response()
    next_task_view_mode = (
        previous["task_view_mode"]
        if task_view_mode is None
        else _normalize_view_mode(task_view_mode, previous["task_view_mode"])
    )
    next_task_tile_columns = (
        previous["task_tile_columns"]
        if task_tile_columns is None
        else _normalize_tile_columns(task_tile_columns, previous["task_tile_columns"])
    )
    next_plan_view_mode = (
        previous["plan_view_mode"]
        if plan_view_mode is None
        else _normalize_view_mode(plan_view_mode, previous["plan_view_mode"])
    )
    next_plan_tile_columns = (
        previous["plan_tile_columns"]
        if plan_tile_columns is None
        else _normalize_tile_columns(plan_tile_columns, previous["plan_tile_columns"])
    )

    next_payload = {
        "task_view_mode": next_task_view_mode,
        "task_tile_columns": next_task_tile_columns,
        "plan_view_mode": next_plan_view_mode,
        "plan_tile_columns": next_plan_tile_columns,
    }
    if next_payload == previous:
        return previous

    _write_settings_file(next_payload)
    _apply_runtime_settings(
        task_view_mode=next_task_view_mode,
        task_tile_columns=next_task_tile_columns,
        plan_view_mode=next_plan_view_mode,
        plan_tile_columns=next_plan_tile_columns,
    )

    if next_task_view_mode != previous["task_view_mode"]:
        dlog("SETTINGS", log_message(
            'main_modules_module_trading_card_layout_settings.update_settings_04',
            f"{previous['task_view_mode']}",
            f"{next_task_view_mode}",
        ))
    if next_task_tile_columns != previous["task_tile_columns"]:
        dlog(
            "SETTINGS",
            log_message(
                'main_modules_module_trading_card_layout_settings.update_settings_03',
                f"{previous['task_tile_columns']}",
                f"{next_task_tile_columns}",
            ),
        )
    if next_plan_view_mode != previous["plan_view_mode"]:
        dlog("SETTINGS", log_message(
            'main_modules_module_trading_card_layout_settings.update_settings_02',
            f"{previous['plan_view_mode']}",
            f"{next_plan_view_mode}",
        ))
    if next_plan_tile_columns != previous["plan_tile_columns"]:
        dlog(
            "SETTINGS",
            log_message(
                'main_modules_module_trading_card_layout_settings.update_settings_01',
                f"{previous['plan_tile_columns']}",
                f"{next_plan_tile_columns}",
            ),
        )
    return build_response()


bootstrap()
