"""Frontend color-style settings."""

from main_app.log_text import log_message
import json
from pathlib import Path
from typing import Any, Dict, Optional

from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
COLOR_STYLE_SETTINGS_PATH = DATA_DIR / "color_style_settings.json"

COLOR_STYLE_DIRECTION_GREEN_UP_RED_DOWN = "GREEN_UP_RED_DOWN"
COLOR_STYLE_DIRECTION_RED_UP_GREEN_DOWN = "RED_UP_GREEN_DOWN"
COLOR_STYLE_DIRECTION_DEFAULT = COLOR_STYLE_DIRECTION_GREEN_UP_RED_DOWN
COLOR_STYLE_DIRECTION_OPTIONS = {
    COLOR_STYLE_DIRECTION_GREEN_UP_RED_DOWN,
    COLOR_STYLE_DIRECTION_RED_UP_GREEN_DOWN,
}

COLOR_STYLE_PALETTE_CLASSIC = "CLASSIC"
COLOR_STYLE_PALETTE_COLORBLIND = "COLORBLIND"
COLOR_STYLE_PALETTE_DEFAULT = COLOR_STYLE_PALETTE_CLASSIC
COLOR_STYLE_PALETTE_OPTIONS = {
    COLOR_STYLE_PALETTE_CLASSIC,
    COLOR_STYLE_PALETTE_COLORBLIND,
}

_color_style_direction = COLOR_STYLE_DIRECTION_DEFAULT
_color_style_palette = COLOR_STYLE_PALETTE_DEFAULT


def _ensure_parent_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _read_settings_file() -> Dict[str, Any]:
    if not COLOR_STYLE_SETTINGS_PATH.exists():
        return {}
    try:
        with COLOR_STYLE_SETTINGS_PATH.open("r", encoding="utf-8") as file_obj:
            payload = json.load(file_obj)
        return payload if isinstance(payload, dict) else {}
    except Exception:
        return {}


def _write_settings_file(payload: Dict[str, Any]) -> None:
    _ensure_parent_dir()
    with COLOR_STYLE_SETTINGS_PATH.open("w", encoding="utf-8") as file_obj:
        json.dump(payload, file_obj, ensure_ascii=False, indent=2)


def _normalize_direction_mode(value: Any, fallback: Optional[str] = None) -> str:
    if fallback is None:
        fallback = _color_style_direction
    normalized = str(value or fallback or COLOR_STYLE_DIRECTION_DEFAULT).strip().upper()
    if normalized not in COLOR_STYLE_DIRECTION_OPTIONS:
        raise ValueError(fi18n("ui.backend.text.color_direction_mode_invalid"))
    return normalized


def _normalize_palette_mode(value: Any, fallback: Optional[str] = None) -> str:
    if fallback is None:
        fallback = _color_style_palette
    normalized = str(value or fallback or COLOR_STYLE_PALETTE_DEFAULT).strip().upper()
    if normalized not in COLOR_STYLE_PALETTE_OPTIONS:
        raise ValueError(fi18n("ui.backend.text.color_palette_mode_invalid"))
    return normalized


def _apply_runtime_settings(*, direction_mode: str, palette_mode: str) -> None:
    global _color_style_direction, _color_style_palette
    _color_style_direction = _normalize_direction_mode(direction_mode, COLOR_STYLE_DIRECTION_DEFAULT)
    _color_style_palette = _normalize_palette_mode(palette_mode, COLOR_STYLE_PALETTE_DEFAULT)


def _format_direction_mode(mode: str) -> str:
    normalized = _normalize_direction_mode(mode, COLOR_STYLE_DIRECTION_DEFAULT)
    if normalized == COLOR_STYLE_DIRECTION_RED_UP_GREEN_DOWN:
        return fi18n('ui.backend.text.module_color_style_settings_format_direction_mode_001')
    return fi18n('ui.backend.text.module_color_style_settings_format_direction_mode_002')


def _format_palette_mode(mode: str) -> str:
    normalized = _normalize_palette_mode(mode, COLOR_STYLE_PALETTE_DEFAULT)
    if normalized == COLOR_STYLE_PALETTE_COLORBLIND:
        return fi18n('ui.backend.text.module_color_style_settings_format_palette_mode_001')
    return fi18n('ui.backend.text.module_color_style_settings_format_palette_mode_002')


def bootstrap() -> None:
    payload = _read_settings_file()
    direction_mode = payload.get("direction_mode", COLOR_STYLE_DIRECTION_DEFAULT)
    palette_mode = payload.get("palette_mode", COLOR_STYLE_PALETTE_DEFAULT)

    try:
        normalized_direction_mode = _normalize_direction_mode(direction_mode, COLOR_STYLE_DIRECTION_DEFAULT)
    except ValueError:
        normalized_direction_mode = COLOR_STYLE_DIRECTION_DEFAULT
    try:
        normalized_palette_mode = _normalize_palette_mode(palette_mode, COLOR_STYLE_PALETTE_DEFAULT)
    except ValueError:
        normalized_palette_mode = COLOR_STYLE_PALETTE_DEFAULT

    _apply_runtime_settings(
        direction_mode=normalized_direction_mode,
        palette_mode=normalized_palette_mode,
    )


def build_response() -> Dict[str, Any]:
    return {
        "direction_mode": _normalize_direction_mode(_color_style_direction, COLOR_STYLE_DIRECTION_DEFAULT),
        "palette_mode": _normalize_palette_mode(_color_style_palette, COLOR_STYLE_PALETTE_DEFAULT),
    }


def update_settings(
    *,
    direction_mode: Optional[Any] = None,
    palette_mode: Optional[Any] = None,
) -> Dict[str, Any]:
    previous_direction_mode = _normalize_direction_mode(
        _color_style_direction,
        COLOR_STYLE_DIRECTION_DEFAULT,
    )
    previous_palette_mode = _normalize_palette_mode(
        _color_style_palette,
        COLOR_STYLE_PALETTE_DEFAULT,
    )

    next_direction_mode = (
        previous_direction_mode
        if direction_mode is None
        else _normalize_direction_mode(direction_mode, previous_direction_mode)
    )
    next_palette_mode = (
        previous_palette_mode
        if palette_mode is None
        else _normalize_palette_mode(palette_mode, previous_palette_mode)
    )

    if (
        next_direction_mode == previous_direction_mode
        and next_palette_mode == previous_palette_mode
    ):
        return build_response()

    _write_settings_file(
        {
            "direction_mode": next_direction_mode,
            "palette_mode": next_palette_mode,
        }
    )
    _apply_runtime_settings(
        direction_mode=next_direction_mode,
        palette_mode=next_palette_mode,
    )

    if next_direction_mode != previous_direction_mode:
        dlog(
            "SETTINGS",
            log_message(
                'main_modules_module_color_style_settings.update_settings_02',
                f"{_format_direction_mode(previous_direction_mode)}",
                f"{_format_direction_mode(next_direction_mode)}",
            ),
        )
    if next_palette_mode != previous_palette_mode:
        dlog(
            "SETTINGS",
            log_message(
                'main_modules_module_color_style_settings.update_settings_01',
                f"{_format_palette_mode(previous_palette_mode)}",
                f"{_format_palette_mode(next_palette_mode)}",
            ),
        )

    return build_response()


bootstrap()
