"""调试模式设置：仅控制后端源码变动检查。"""

from main_app.log_text import log_message
import json
from pathlib import Path
from exchanges.utils import dlog


SETTINGS_PATH = Path(__file__).resolve().parents[1] / "data" / "debug_settings.json"
_enabled = False
_revision = 0


def bootstrap():
    global _enabled
    if SETTINGS_PATH.exists():
        payload = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        if type(payload["enabled"]) is not bool:
            raise ValueError("Invalid debug mode setting")
        _enabled = payload["enabled"]


def is_enabled():
    return _enabled


def get_revision():
    return _revision


def build_response():
    return {"enabled": _enabled}


def update_settings(enabled: bool):
    global _enabled, _revision
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(
        json.dumps({"enabled": enabled}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if enabled != _enabled:
        _enabled = enabled
        _revision += 1
        dlog("SETTINGS", log_message(
            'main_modules_module_debug_settings.update_settings_01',
            f"{log_message('main_modules_module_debug_settings.update_settings_03') if enabled else log_message('main_modules_module_debug_settings.update_settings_02')}",
        ))
    return build_response()


bootstrap()
