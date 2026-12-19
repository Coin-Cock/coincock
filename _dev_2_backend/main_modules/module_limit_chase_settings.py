"""LIMIT_CHASE timeout and behavior settings."""

from main_app.log_text import log_message
import json
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
LIMIT_CHASE_SETTINGS_PATH = DATA_DIR / "limit_chase_settings.json"
LIMIT_CHASE_TIMEOUT_MINUTES_DEFAULT = 10
LIMIT_CHASE_TIMEOUT_MINUTES_MIN = 0
LIMIT_CHASE_TIMEOUT_MINUTES_MAX = 1440
LIMIT_CHASE_TIMEOUT_BEHAVIOR_DEFAULT = "CANCEL"
LIMIT_CHASE_TIMEOUT_BEHAVIOR_OPTIONS = {"CANCEL", "TAKER"}
PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_MINUTES_DEFAULT = 0
PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_BEHAVIOR_DEFAULT = "CANCEL"

_limit_chase_timeout_minutes = LIMIT_CHASE_TIMEOUT_MINUTES_DEFAULT
_limit_chase_timeout_behavior = LIMIT_CHASE_TIMEOUT_BEHAVIOR_DEFAULT
_prediction_market_limit_chase_timeout_minutes = (
    PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_MINUTES_DEFAULT
)
_prediction_market_limit_chase_timeout_behavior = (
    PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_BEHAVIOR_DEFAULT
)


def _ensure_parent_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _read_settings_file() -> Dict[str, Any]:
    if not LIMIT_CHASE_SETTINGS_PATH.exists():
        return {}
    try:
        with LIMIT_CHASE_SETTINGS_PATH.open("r", encoding="utf-8") as file_obj:
            payload = json.load(file_obj)
        return payload if isinstance(payload, dict) else {}
    except Exception:
        return {}


def _write_settings_file(payload: Dict[str, Any]) -> None:
    _ensure_parent_dir()
    with LIMIT_CHASE_SETTINGS_PATH.open("w", encoding="utf-8") as file_obj:
        json.dump(payload, file_obj, ensure_ascii=False, indent=2)


def _normalize_timeout_minutes(value: Any, fallback: Optional[int] = None) -> int:
    if fallback is None:
        fallback = _limit_chase_timeout_minutes
    try:
        parsed = int(value)
    except Exception as exc:
        raise ValueError(fi18n("ui.backend.text.limit_chase_timeout_must_be_integer_minutes")) from exc

    if parsed < LIMIT_CHASE_TIMEOUT_MINUTES_MIN:
        raise ValueError(fi18n("ui.backend.text.limit_chase_timeout_cannot_be_negative"))
    if parsed > LIMIT_CHASE_TIMEOUT_MINUTES_MAX:
        raise ValueError(
            fi18n("ui.backend.text.limit_chase_timeout_too_large", {"p0": LIMIT_CHASE_TIMEOUT_MINUTES_MAX})
        )
    return parsed


def _normalize_timeout_behavior(value: Any, fallback: Optional[str] = None) -> str:
    if fallback is None:
        fallback = _limit_chase_timeout_behavior
    normalized = str(value or fallback or LIMIT_CHASE_TIMEOUT_BEHAVIOR_DEFAULT).strip().upper()
    if normalized not in LIMIT_CHASE_TIMEOUT_BEHAVIOR_OPTIONS:
        raise ValueError(fi18n("ui.backend.text.limit_chase_timeout_behavior_invalid"))
    return normalized


def _apply_runtime_settings(
    *,
    timeout_minutes: int,
    timeout_behavior: str,
    prediction_market_timeout_minutes: int,
    prediction_market_timeout_behavior: str,
) -> None:
    global _limit_chase_timeout_minutes, _limit_chase_timeout_behavior
    global _prediction_market_limit_chase_timeout_minutes
    global _prediction_market_limit_chase_timeout_behavior
    _limit_chase_timeout_minutes = int(timeout_minutes)
    _limit_chase_timeout_behavior = str(timeout_behavior).strip().upper()
    _prediction_market_limit_chase_timeout_minutes = int(prediction_market_timeout_minutes)
    _prediction_market_limit_chase_timeout_behavior = (
        str(prediction_market_timeout_behavior).strip().upper()
    )


def bootstrap() -> None:
    payload = _read_settings_file()
    timeout_minutes = payload.get("timeout_minutes", LIMIT_CHASE_TIMEOUT_MINUTES_DEFAULT)
    timeout_behavior = payload.get("timeout_behavior", LIMIT_CHASE_TIMEOUT_BEHAVIOR_DEFAULT)
    prediction_market_timeout_minutes = payload.get(
        "prediction_market_timeout_minutes",
        PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_MINUTES_DEFAULT,
    )
    prediction_market_timeout_behavior = payload.get(
        "prediction_market_timeout_behavior",
        PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_BEHAVIOR_DEFAULT,
    )

    try:
        normalized_timeout_minutes = _normalize_timeout_minutes(timeout_minutes)
    except ValueError:
        normalized_timeout_minutes = LIMIT_CHASE_TIMEOUT_MINUTES_DEFAULT
    try:
        normalized_timeout_behavior = _normalize_timeout_behavior(timeout_behavior)
    except ValueError:
        normalized_timeout_behavior = LIMIT_CHASE_TIMEOUT_BEHAVIOR_DEFAULT
    try:
        normalized_prediction_market_timeout_minutes = _normalize_timeout_minutes(
            prediction_market_timeout_minutes,
            fallback=PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_MINUTES_DEFAULT,
        )
    except ValueError:
        normalized_prediction_market_timeout_minutes = (
            PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_MINUTES_DEFAULT
        )
    try:
        normalized_prediction_market_timeout_behavior = _normalize_timeout_behavior(
            prediction_market_timeout_behavior,
            fallback=PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_BEHAVIOR_DEFAULT,
        )
    except ValueError:
        normalized_prediction_market_timeout_behavior = (
            PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_BEHAVIOR_DEFAULT
        )

    _apply_runtime_settings(
        timeout_minutes=normalized_timeout_minutes,
        timeout_behavior=normalized_timeout_behavior,
        prediction_market_timeout_minutes=normalized_prediction_market_timeout_minutes,
        prediction_market_timeout_behavior=normalized_prediction_market_timeout_behavior,
    )


def build_response() -> Dict[str, Any]:
    return {
        "timeout_minutes": int(_limit_chase_timeout_minutes),
        "timeout_behavior": str(_limit_chase_timeout_behavior),
        "prediction_market_timeout_minutes": int(_prediction_market_limit_chase_timeout_minutes),
        "prediction_market_timeout_behavior": str(
            _prediction_market_limit_chase_timeout_behavior
        ),
    }


def update_settings(
    *,
    timeout_minutes: Optional[Any] = None,
    timeout_behavior: Optional[Any] = None,
    prediction_market_timeout_minutes: Optional[Any] = None,
    prediction_market_timeout_behavior: Optional[Any] = None,
) -> Dict[str, Any]:
    previous_timeout_minutes = int(_limit_chase_timeout_minutes)
    previous_timeout_behavior = str(_limit_chase_timeout_behavior)
    previous_prediction_market_timeout_minutes = int(
        _prediction_market_limit_chase_timeout_minutes
    )
    previous_prediction_market_timeout_behavior = str(
        _prediction_market_limit_chase_timeout_behavior
    )

    next_timeout_minutes = (
        previous_timeout_minutes
        if timeout_minutes is None
        else _normalize_timeout_minutes(timeout_minutes, fallback=previous_timeout_minutes)
    )
    next_timeout_behavior = (
        previous_timeout_behavior
        if timeout_behavior is None
        else _normalize_timeout_behavior(timeout_behavior, fallback=previous_timeout_behavior)
    )
    next_prediction_market_timeout_minutes = (
        previous_prediction_market_timeout_minutes
        if prediction_market_timeout_minutes is None
        else _normalize_timeout_minutes(
            prediction_market_timeout_minutes,
            fallback=previous_prediction_market_timeout_minutes,
        )
    )
    next_prediction_market_timeout_behavior = (
        previous_prediction_market_timeout_behavior
        if prediction_market_timeout_behavior is None
        else _normalize_timeout_behavior(
            prediction_market_timeout_behavior,
            fallback=previous_prediction_market_timeout_behavior,
        )
    )

    if (
        next_timeout_minutes == previous_timeout_minutes
        and next_timeout_behavior == previous_timeout_behavior
        and next_prediction_market_timeout_minutes == previous_prediction_market_timeout_minutes
        and next_prediction_market_timeout_behavior == previous_prediction_market_timeout_behavior
    ):
        return build_response()

    _write_settings_file(
        {
            "timeout_minutes": next_timeout_minutes,
            "timeout_behavior": next_timeout_behavior,
            "prediction_market_timeout_minutes": next_prediction_market_timeout_minutes,
            "prediction_market_timeout_behavior": next_prediction_market_timeout_behavior,
        }
    )
    _apply_runtime_settings(
        timeout_minutes=next_timeout_minutes,
        timeout_behavior=next_timeout_behavior,
        prediction_market_timeout_minutes=next_prediction_market_timeout_minutes,
        prediction_market_timeout_behavior=next_prediction_market_timeout_behavior,
    )

    if next_timeout_minutes != previous_timeout_minutes:
        dlog(
            "SETTINGS",
            log_message(
                'main_modules_module_limit_chase_settings.update_settings_04',
                f"{previous_timeout_minutes}",
                f"{next_timeout_minutes}",
            ),
        )
    if next_timeout_behavior != previous_timeout_behavior:
        previous_behavior_text = fi18n('ui.backend.text.cancel_remaining') if previous_timeout_behavior == "CANCEL" else fi18n('ui.backend.text.module_limit_chase_settings_update_settings_002')
        next_behavior_text = fi18n('ui.backend.text.cancel_remaining') if next_timeout_behavior == "CANCEL" else fi18n('ui.backend.text.module_limit_chase_settings_update_settings_002')
        dlog(
            "SETTINGS",
            log_message(
                'main_modules_module_limit_chase_settings.update_settings_03',
                f"{previous_behavior_text}",
                f"{next_behavior_text}",
            ),
        )
    if next_prediction_market_timeout_minutes != previous_prediction_market_timeout_minutes:
        dlog(
            "SETTINGS",
            (
                log_message(
                    'main_modules_module_limit_chase_settings.update_settings_02',
                    f"{previous_prediction_market_timeout_minutes}",
                    f"{next_prediction_market_timeout_minutes}",
                )
            ),
        )
    if (
        next_prediction_market_timeout_behavior
        != previous_prediction_market_timeout_behavior
    ):
        previous_behavior_text = (
            fi18n('ui.backend.text.cancel_remaining')
            if previous_prediction_market_timeout_behavior == "CANCEL"
            else fi18n('ui.backend.text.module_limit_chase_settings_update_settings_002')
        )
        next_behavior_text = (
            fi18n('ui.backend.text.cancel_remaining')
            if next_prediction_market_timeout_behavior == "CANCEL"
            else fi18n('ui.backend.text.module_limit_chase_settings_update_settings_002')
        )
        dlog(
            "SETTINGS",
            log_message(
                'main_modules_module_limit_chase_settings.update_settings_01',
                f"{previous_behavior_text}",
                f"{next_behavior_text}",
            ),
        )
    return build_response()


def get_limit_chase_policy() -> Tuple[int, str]:
    timeout_minutes = max(int(_limit_chase_timeout_minutes), 0)
    timeout_seconds = timeout_minutes * 60
    timeout_behavior = _normalize_timeout_behavior(_limit_chase_timeout_behavior)
    return timeout_seconds, timeout_behavior


def get_prediction_market_limit_chase_policy() -> Tuple[int, str]:
    timeout_minutes = max(int(_prediction_market_limit_chase_timeout_minutes), 0)
    timeout_seconds = timeout_minutes * 60
    timeout_behavior = _normalize_timeout_behavior(
        _prediction_market_limit_chase_timeout_behavior,
    )
    return timeout_seconds, timeout_behavior


bootstrap()
