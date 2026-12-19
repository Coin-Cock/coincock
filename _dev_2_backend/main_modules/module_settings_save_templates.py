"""Saved settings template storage."""

from main_app.log_text import log_message
import json
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
SETTINGS_SAVE_TEMPLATES_PATH = DATA_DIR / "settings_save_templates.json"
SETTINGS_SAVE_TEMPLATES_VERSION = 1
SETTINGS_SAVE_TEMPLATE_ALIAS_MAX_LENGTH = 32


def _ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_alias(value: Any) -> str:
    alias = str(value or "").replace("\r", " ").replace("\n", " ").strip()
    if not alias:
        raise ValueError(fi18n("ui.backend.text.settings_template_alias_required"))
    if len(alias) > SETTINGS_SAVE_TEMPLATE_ALIAS_MAX_LENGTH:
        raise ValueError(
            fi18n(
                "ui.backend.text.settings_template_alias_too_long",
                {"p0": SETTINGS_SAVE_TEMPLATE_ALIAS_MAX_LENGTH},
            )
        )
    return alias


def _sanitize_jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {str(key): _sanitize_jsonable(val) for key, val in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_sanitize_jsonable(item) for item in value]
    return str(value)


def _normalize_snapshot(snapshot: Any) -> Dict[str, Any]:
    if not isinstance(snapshot, dict):
        raise ValueError(fi18n("ui.backend.text.settings_template_snapshot_must_be_object"))
    sanitized = _sanitize_jsonable(snapshot)
    if not isinstance(sanitized, dict):
        raise ValueError(fi18n("ui.backend.text.settings_template_snapshot_invalid"))
    return sanitized


def _normalize_template_id(value: Any) -> str:
    template_id = str(value or "").strip()
    if not template_id:
        raise ValueError(fi18n("ui.backend.text.settings_template_not_found"))
    return template_id


def _build_state_payload(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {
        "version": SETTINGS_SAVE_TEMPLATES_VERSION,
        "items": deepcopy(items),
    }


def _write_state(items: List[Dict[str, Any]]) -> None:
    _ensure_data_dir()
    SETTINGS_SAVE_TEMPLATES_PATH.write_text(
        json.dumps(_build_state_payload(items), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _sort_items(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return sorted(
        deepcopy(items),
        key=lambda item: (
            str(item.get("updated_at") or ""),
            str(item.get("created_at") or ""),
            str(item.get("id") or ""),
        ),
        reverse=True,
    )


def _read_state() -> List[Dict[str, Any]]:
    if not SETTINGS_SAVE_TEMPLATES_PATH.exists():
        return []
    try:
        payload = json.loads(SETTINGS_SAVE_TEMPLATES_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []

    source_items = payload.get("items") if isinstance(payload, dict) else []
    items: List[Dict[str, Any]] = []
    if not isinstance(source_items, list):
        return items

    for raw_item in source_items:
        if not isinstance(raw_item, dict):
            continue
        try:
            template_id = _normalize_template_id(raw_item.get("id"))
            alias = _normalize_alias(raw_item.get("alias"))
            snapshot = _normalize_snapshot(raw_item.get("snapshot"))
        except ValueError:
            continue

        created_at = str(raw_item.get("created_at") or "").strip() or _utc_now_iso()
        updated_at = str(raw_item.get("updated_at") or "").strip() or created_at
        items.append(
            {
                "id": template_id,
                "alias": alias,
                "snapshot": snapshot,
                "created_at": created_at,
                "updated_at": updated_at,
            }
        )
    return _sort_items(items)


def _build_template_summary(item: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": str(item.get("id") or ""),
        "alias": str(item.get("alias") or ""),
        "created_at": str(item.get("created_at") or ""),
        "updated_at": str(item.get("updated_at") or ""),
    }


def list_templates() -> Dict[str, Any]:
    items = _read_state()
    return {
        "items": [_build_template_summary(item) for item in items],
    }


def get_template(template_id: Any) -> Dict[str, Any]:
    normalized_id = _normalize_template_id(template_id)
    for item in _read_state():
        if str(item.get("id") or "") != normalized_id:
            continue
        return {
            **_build_template_summary(item),
            "snapshot": deepcopy(item.get("snapshot") or {}),
        }
    raise ValueError(fi18n("ui.backend.text.settings_template_not_found"))


def save_template(alias: Any, snapshot: Any, *, overwrite: bool = False) -> Dict[str, Any]:
    normalized_alias = _normalize_alias(alias)
    normalized_snapshot = _normalize_snapshot(snapshot)
    alias_compare = normalized_alias.casefold()
    items = _read_state()
    now_iso = _utc_now_iso()

    for index, item in enumerate(items):
        current_alias = str(item.get("alias") or "").strip()
        if current_alias.casefold() != alias_compare:
            continue
        if not overwrite:
            raise ValueError(fi18n("ui.backend.text.settings_template_alias_exists"))

        next_item = {
            **item,
            "alias": normalized_alias,
            "snapshot": normalized_snapshot,
            "updated_at": now_iso,
        }
        items[index] = next_item
        sorted_items = _sort_items(items)
        _write_state(sorted_items)
        dlog("SETTINGS", log_message('main_modules_module_settings_save_templates.save_template_02', f"{normalized_alias}"))
        return {
            **_build_template_summary(next_item),
            "snapshot": deepcopy(next_item["snapshot"]),
        }

    next_item = {
        "id": uuid.uuid4().hex,
        "alias": normalized_alias,
        "snapshot": normalized_snapshot,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    sorted_items = _sort_items([*items, next_item])
    _write_state(sorted_items)
    dlog("SETTINGS", log_message('main_modules_module_settings_save_templates.save_template_01', f"{normalized_alias}"))
    return {
        **_build_template_summary(next_item),
        "snapshot": deepcopy(next_item["snapshot"]),
    }


def delete_template(template_id: Any) -> Dict[str, Any]:
    normalized_id = _normalize_template_id(template_id)
    items = _read_state()
    remaining: List[Dict[str, Any]] = []
    deleted_item: Optional[Dict[str, Any]] = None

    for item in items:
        if str(item.get("id") or "") == normalized_id:
            deleted_item = item
            continue
        remaining.append(item)

    if deleted_item is None:
        raise ValueError(fi18n("ui.backend.text.settings_template_not_found"))

    sorted_items = _sort_items(remaining)
    _write_state(sorted_items)
    alias = str(deleted_item.get("alias") or "").strip()
    dlog("SETTINGS", log_message('main_modules_module_settings_save_templates.delete_template_01', f"{alias}"))
    return {
        "deleted": True,
        "id": normalized_id,
        "alias": alias,
    }
