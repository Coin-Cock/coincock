"""Profit/loss ledger persistence and API operations."""

from main_app.log_text import log_message
import json
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Set, Tuple

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n, parse_frontend_i18n
from main_modules.module_profit_loss_order_pnl_matcher import build_order_pnl_records
from main_modules import trading_archive_store as archive

PROFIT_LOSS_LEDGERS_VERSION = 1
PROFIT_LOSS_LEDGER_VIEW_LEDGER = "ledger"
PROFIT_LOSS_LEDGER_VIEW_ALL = "all"
PROFIT_LOSS_LEDGER_VIEW_LABEL = "label"
PROFIT_LOSS_LEDGER_RECORDS_PAGE_SIZE_DEFAULT = 20
LEDGER_ALIAS_MAX_LENGTH = 32
RECORD_ALIAS_MAX_LENGTH = 128
ORDER_PNL_FIFO_ALIAS_KEY = "ui.backend.text.profit_loss_order_pnl_fifo_alias"
AUTO_RECORD_ALIAS_KEYS = {
    "ui.backend.text.profit_loss_auto_fee_alias",
    "ui.backend.text.profit_loss_auto_order_pnl_alias",
    ORDER_PNL_FIFO_ALIAS_KEY,
}
LEDGER_LABEL_NAME_MAX_LENGTH = 24
LEDGER_LABEL_COLOR_VALUES = {
    "red",
    "orange",
    "yellow",
    "light_green",
    "cyan",
    "blue",
    "pink",
    "black",
    "white",
    "gray",
}
SYSTEM_LEDGER_KEY_ORDER_PNL = "order_pnl"
SYSTEM_LEDGER_KEY_FEE = "fee"
SYSTEM_LEDGER_SPECS = (
    {
        "id": "__system_order_pnl__",
        "key": SYSTEM_LEDGER_KEY_ORDER_PNL,
        "alias": fi18n('ui.backend.text.module_profit_loss_ledgers_text_001'),
    },
    {
        "id": "__system_fee__",
        "key": SYSTEM_LEDGER_KEY_FEE,
        "alias": fi18n('ui.backend.text.module_profit_loss_ledgers_text_002'),
    },
)
SYSTEM_LEDGER_ID_TO_SPEC = {str(item["id"]): item for item in SYSTEM_LEDGER_SPECS}
SYSTEM_LEDGER_KEY_TO_SPEC = {str(item["key"]): item for item in SYSTEM_LEDGER_SPECS}
SYSTEM_LEDGER_KEY_ORDER = {
    str(item["key"]): index
    for index, item in enumerate(SYSTEM_LEDGER_SPECS)
}
AUTO_FEE_LABEL_COLOR_ACCOUNT = "blue"
AUTO_FEE_LABEL_COLOR_CATEGORY = "cyan"
ORDER_PNL_LABEL_COLOR_DIRECTION = "blue"
ORDER_PNL_DIRECTION_LABEL_KEYS = {
    f"pnl:{direction.lower()}": f"ui.backend.text.profit_loss_order_pnl_direction_{direction.lower()}"
    for direction in (
        "SELL", "CLOSE_LONG", "CLOSE_SHORT", "SELL_YES", "SELL_NO", "GRID_LONG", "GRID_SHORT", "GRID_NEUTRAL",
    )
}

def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_iso_datetime(value: Any, field_label: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise ValueError(fi18n(f"ui.backend.text.profit_loss_{field_label}_required"))
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except Exception as exc:
        raise ValueError(fi18n(f"ui.backend.text.profit_loss_{field_label}_format_invalid")) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()


def _normalize_alias(value: Any, field_label: str, max_length: int) -> str:
    alias = str(value or "").replace("\r", " ").replace("\n", " ").strip()
    if not alias:
        raise ValueError(fi18n(f"ui.backend.text.profit_loss_{field_label}_required"))
    if len(alias) > max_length:
        raise ValueError(
            fi18n(f"ui.backend.text.profit_loss_{field_label}_too_long", {"p0": max_length})
        )
    return alias


def _normalize_label_name(value: Any) -> str:
    return _normalize_alias(value, "label_name", LEDGER_LABEL_NAME_MAX_LENGTH)


def _normalize_persisted_record_alias(value: Any) -> str:
    payload = parse_frontend_i18n(value)
    if payload and payload.get("key") in AUTO_RECORD_ALIAS_KEYS:
        # 自动别名保存的是完整国际化消息，协议编码不属于人工输入的文字长度。
        return str(value)
    return _normalize_alias(value, "record_alias", RECORD_ALIAS_MAX_LENGTH)


def _normalize_label_color(value: Any) -> str:
    color = str(value or "").strip()
    if color not in LEDGER_LABEL_COLOR_VALUES:
        raise ValueError(fi18n("ui.backend.text.profit_loss_label_color_invalid"))
    return color


def _normalize_include_in_all_stats(value: Any, *, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    raise ValueError(fi18n("ui.backend.text.profit_loss_include_in_all_stats_invalid"))


def _is_label_selectable(label: Dict[str, Any]) -> bool:
    return label.get("is_selectable") is not False


def _collect_selectable_label_ids(labels: List[Dict[str, Any]]) -> set:
    return {
        str(label.get("id") or "").strip()
        for label in labels or []
        if (
            isinstance(label, dict)
            and str(label.get("id") or "").strip()
            and _is_label_selectable(label)
        )
    }


def _collect_record_editable_label_ids(
    labels: List[Dict[str, Any]],
    current_label_ids: List[str],
) -> set:
    selectable_ids = _collect_selectable_label_ids(labels)
    historical_ids = {str(label_id or "").strip() for label_id in current_label_ids if str(label_id or "").strip()}
    return selectable_ids | historical_ids


def _normalize_record_label_ids(
    value: Any,
    available_label_ids: set,
    *,
    strict: bool,
) -> List[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(fi18n("ui.backend.text.profit_loss_record_labels_format_invalid"))

    normalized_ids: List[str] = []
    for raw_label_id in value:
        label_id = str(raw_label_id or "").strip()
        if not label_id or label_id in normalized_ids:
            continue
        if label_id not in available_label_ids:
            if strict:
                raise ValueError(fi18n("ui.backend.text.profit_loss_label_not_found"))
            continue
        normalized_ids.append(label_id)
    return normalized_ids


def _normalize_amount_text(value: Any, field_label: str, *, allow_negative: bool) -> str:
    text = "" if value is None else str(value).strip()
    if not text:
        raise ValueError(fi18n(f"ui.backend.text.profit_loss_{field_label}_required"))

    try:
        decimal_value = Decimal(text)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(fi18n(f"ui.backend.text.profit_loss_{field_label}_must_be_valid_number")) from exc

    if not decimal_value.is_finite():
        raise ValueError(fi18n(f"ui.backend.text.profit_loss_{field_label}_must_be_valid_number"))
    if not allow_negative and decimal_value < 0:
        raise ValueError(fi18n(f"ui.backend.text.profit_loss_{field_label}_cannot_be_negative"))

    normalized = format(decimal_value.normalize(), "f")
    if "." in normalized:
        normalized = normalized.rstrip("0").rstrip(".")
    if normalized in {"", "-0"}:
        normalized = "0"
    return normalized


def _amount_text_to_decimal(value: Any) -> Decimal:
    try:
        return Decimal(str(value or "0").strip() or "0")
    except (InvalidOperation, ValueError):
        return Decimal("0")


def _amount_text_to_number(value: Any) -> float:
    return float(_amount_text_to_decimal(value))


def _format_signed_amount_text(value: Any) -> str:
    amount = _amount_text_to_decimal(value)
    if amount == 0:
        return "0"
    normalized = format(amount.copy_abs().normalize(), "f")
    if "." in normalized:
        normalized = normalized.rstrip("0").rstrip(".")
    sign = "+" if amount > 0 else "-"
    return f"{sign}{normalized}"


def _is_system_ledger_id(ledger_id: Any) -> bool:
    return str(ledger_id or "").strip() in SYSTEM_LEDGER_ID_TO_SPEC


def _is_system_ledger_item(item: Dict[str, Any]) -> bool:
    return _is_system_ledger_id((item or {}).get("id"))


def _resolve_system_ledger_spec(item: Dict[str, Any]) -> Optional[Dict[str, str]]:
    return SYSTEM_LEDGER_ID_TO_SPEC.get(str((item or {}).get("id") or "").strip())


def _build_system_ledger_item(spec: Dict[str, str], now_iso: str) -> Dict[str, Any]:
    return {
        "id": str(spec.get("id") or ""),
        "alias": str(spec.get("alias") or ""),
        "initial_capital": "0",
        "include_in_all_stats": True,
        "labels": [],
        "records": [],
        "created_at": now_iso,
        "updated_at": now_iso,
        "is_system": True,
        "system_key": str(spec.get("key") or ""),
    }


def _ensure_system_ledgers_unlocked(items: List[Dict[str, Any]]) -> bool:
    now_iso = _utc_now_iso()
    changed = False
    items_by_id = {str(item.get("id") or "").strip(): item for item in items if isinstance(item, dict)}
    for spec in SYSTEM_LEDGER_SPECS:
        ledger_id = str(spec.get("id") or "").strip()
        target = items_by_id.get(ledger_id)
        if target is None:
            items.append(_build_system_ledger_item(spec, now_iso))
            changed = True
            continue
        if target.get("alias") != spec.get("alias"):
            target["alias"] = str(spec.get("alias") or "")
            changed = True
        if target.get("is_system") is not True:
            target["is_system"] = True
            changed = True
        if target.get("system_key") != spec.get("key"):
            target["system_key"] = str(spec.get("key") or "")
            changed = True
    return changed


def _read_state_unlocked() -> List[Dict[str, Any]]:
    source_items = archive.rows("ledgers")

    normalized_items: List[Dict[str, Any]] = []
    now_iso = _utc_now_iso()
    for raw_item in source_items:
        if not isinstance(raw_item, dict):
            continue

        ledger_id = str(raw_item.get("id") or "").strip()
        if not ledger_id:
            continue

        system_spec = SYSTEM_LEDGER_ID_TO_SPEC.get(ledger_id)
        try:
            alias = (
                str(system_spec.get("alias") or "")
                if system_spec is not None
                else _normalize_alias(raw_item.get("alias"), "ledger_alias", LEDGER_ALIAS_MAX_LENGTH)
            )
            initial_capital = _normalize_amount_text(
                raw_item.get("initial_capital", "0"),
                "initial_capital",
                allow_negative=False,
            )
            include_in_all_stats = _normalize_include_in_all_stats(
                raw_item.get("include_in_all_stats"),
                default=True,
            )
        except ValueError:
            continue

        labels: List[Dict[str, Any]] = []
        label_ids = set()
        label_names = set()
        raw_labels = raw_item.get("labels")
        if isinstance(raw_labels, list):
            for raw_label in raw_labels:
                if not isinstance(raw_label, dict):
                    continue
                label_id = str(raw_label.get("id") or "").strip()
                if not label_id or label_id in label_ids:
                    continue
                try:
                    label_name = _normalize_label_name(raw_label.get("name"))
                    label_color = _normalize_label_color(raw_label.get("color"))
                except ValueError:
                    continue
                normalized_label_name = label_name.casefold()
                if normalized_label_name in label_names:
                    continue
                label_created_at = str(raw_label.get("created_at") or "").strip() or now_iso
                label_updated_at = str(raw_label.get("updated_at") or "").strip() or label_created_at
                labels.append(
                    {
                        "id": label_id,
                        "name": label_name,
                        "color": label_color,
                        "is_selectable": raw_label.get("is_selectable") is not False,
                        "created_at": label_created_at,
                        "updated_at": label_updated_at,
                    }
                )
                label_ids.add(label_id)
                label_names.add(normalized_label_name)

        records: List[Dict[str, Any]] = []
        raw_records = archive.rows("ledger_records", ledger_id)
        if isinstance(raw_records, list):
            for raw_record in raw_records:
                if not isinstance(raw_record, dict):
                    continue
                record_id = str(raw_record.get("id") or "").strip()
                if not record_id:
                    continue
                try:
                    record_alias = _normalize_persisted_record_alias(raw_record.get("alias"))
                    realized_pnl = _normalize_amount_text(
                        raw_record.get("realized_pnl", "0"),
                        "realized_pnl",
                        allow_negative=True,
                    )
                except ValueError:
                    continue

                created_at = str(raw_record.get("created_at") or "").strip() or now_iso
                updated_at = str(raw_record.get("updated_at") or "").strip() or created_at
                record_label_ids = _normalize_record_label_ids(
                    raw_record.get("label_ids"),
                    label_ids,
                    strict=False,
                )
                records.append(
                    {
                        "id": record_id,
                        "alias": record_alias,
                        "realized_pnl": realized_pnl,
                        "label_ids": record_label_ids,
                        "created_at": created_at,
                        "updated_at": updated_at,
                        "source_history_record_id": str(raw_record.get("source_history_record_id") or "").strip(),
                        "source_history_order_pnl_key": str(raw_record.get("source_history_order_pnl_key") or "").strip(),
                        "source_history_order_pnl_fill_sequence": str(raw_record.get("source_history_order_pnl_fill_sequence") or "").strip(),
                    }
                )

        created_at = str(raw_item.get("created_at") or "").strip() or now_iso
        updated_at = str(raw_item.get("updated_at") or "").strip() or created_at
        normalized_items.append(
            {
                "id": ledger_id,
                "alias": alias,
                "initial_capital": initial_capital,
                "include_in_all_stats": include_in_all_stats,
                "labels": labels,
                "records": records,
                "created_at": created_at,
                "updated_at": updated_at,
                "is_system": system_spec is not None or raw_item.get("is_system") is True,
                "system_key": str(system_spec.get("key") or "") if system_spec is not None else str(raw_item.get("system_key") or "").strip(),
            }
        )

    return normalized_items


def _write_state_unlocked(items: List[Dict[str, Any]]) -> None:
    with archive.transaction():
        archive.replace("ledgers", ((item["id"], _ledger_metadata(item)) for item in items))
        current_ids = {item["id"] for item in items}
        for ledger_id in archive.partitions("ledger_records") - current_ids:
            archive.replace("ledger_records", (), ledger_id)
        for item in items:
            archive.replace("ledger_records", ((row["id"], row) for row in item["records"]), item["id"])


def _ledger_metadata(item):
    return {key: value for key, value in item.items() if key != "records"}


def _read_system_ledger_for_archive(key):
    ledger_id = SYSTEM_LEDGER_KEY_TO_SPEC[key]["id"]
    item = archive.get("ledgers", ledger_id)
    if item is not None:
        return item
    items = archive.rows("ledgers")
    _ensure_system_ledgers_unlocked(items)
    for ledger in items:
        archive.put("ledgers", ledger["id"], _ledger_metadata(ledger))
    return _find_ledger_item_or_none(items, ledger_id)


def _save_automatic_records(ledger, records, now_iso):
    ledger["updated_at"] = now_iso
    archive.put("ledgers", ledger["id"], _ledger_metadata(ledger))
    for record in records:
        archive.put("ledger_records", record["id"], record, ledger["id"])


def _read_state_with_system_ledgers_unlocked() -> List[Dict[str, Any]]:
    items = _read_state_unlocked()
    if _ensure_system_ledgers_unlocked(items):
        _write_state_unlocked(items)
    return items


def _format_decimal_text(value: Decimal) -> str:
    text = format(value.normalize(), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in {"", "-0"}:
        return "0"
    return text


def _normalize_page_number(value: Any) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return 1
    return max(1, parsed)


def _normalize_page_size(value: Any) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return PROFIT_LOSS_LEDGER_RECORDS_PAGE_SIZE_DEFAULT
    return max(1, parsed)


def _normalize_view(value: Any) -> str:
    view = str(value or "").strip().lower()
    if view in {PROFIT_LOSS_LEDGER_VIEW_ALL, PROFIT_LOSS_LEDGER_VIEW_LABEL}:
        return view
    return PROFIT_LOSS_LEDGER_VIEW_LEDGER


def _normalize_search_keyword(value: Any) -> str:
    return str(value or "").strip().casefold()


def _normalize_label_key(value: Any) -> str:
    return str(value or "").strip().casefold()


def _parse_label_keys(value: Any) -> List[str]:
    if isinstance(value, list):
        source = value
    else:
        text = str(value or "").strip()
        if not text:
            source = []
        else:
            try:
                parsed = json.loads(text)
            except Exception:
                parsed = text.split(",")
            source = parsed if isinstance(parsed, list) else []

    normalized_keys = []
    for item in source:
        normalized = _normalize_label_key(item)
        if normalized and normalized not in normalized_keys:
            normalized_keys.append(normalized)
    return normalized_keys


def _parse_record_datetime(value: Any) -> Optional[datetime]:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except Exception:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _record_sort_timestamp_ms(record: Dict[str, Any]) -> int:
    parsed = _parse_record_datetime(record.get("created_at"))
    if not parsed:
        return 0
    return int(parsed.timestamp() * 1000)


def _sort_aggregate_records(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return sorted(
        items,
        key=lambda item: (
            _record_sort_timestamp_ms(item),
            str(item.get("source_key") or ""),
        ),
        reverse=True,
    )


def _build_label_record_counts(records: List[Dict[str, Any]]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for record in records or []:
        if not isinstance(record, dict):
            continue
        for label_id in record.get("label_ids") or []:
            normalized_label_id = str(label_id or "").strip()
            if not normalized_label_id:
                continue
            counts[normalized_label_id] = counts.get(normalized_label_id, 0) + 1
    return counts


def _build_label_response(label: Dict[str, Any], label_record_counts: Optional[Dict[str, int]] = None) -> Dict[str, Any]:
    label_id = str(label.get("id") or "")
    name = str(label.get("name") or "")
    translation = ORDER_PNL_DIRECTION_LABEL_KEYS.get(name)
    return {
        "id": label_id,
        "name": fi18n(translation) if translation else name,
        "key": _normalize_label_key(name),
        "color": str(label.get("color") or ""),
        "is_selectable": _is_label_selectable(label),
        "record_count": int((label_record_counts or {}).get(label_id, 0)),
        "created_at": str(label.get("created_at") or ""),
        "updated_at": str(label.get("updated_at") or ""),
    }


def _build_record_response(record: Dict[str, Any]) -> Dict[str, Any]:
    realized_pnl_text = str(record.get("realized_pnl") or "0")
    return {
        "id": str(record.get("id") or ""),
        "alias": str(record.get("alias") or ""),
        "realized_pnl": _amount_text_to_number(realized_pnl_text),
        "realized_pnl_text": realized_pnl_text,
        "label_ids": [str(label_id) for label_id in record.get("label_ids") or [] if str(label_id or "").strip()],
        "created_at": str(record.get("created_at") or ""),
        "updated_at": str(record.get("updated_at") or ""),
    }


def _build_stats_payload(initial_capital: Any, records: List[Dict[str, Any]]) -> Dict[str, Any]:
    initial_capital_decimal = _amount_text_to_decimal(initial_capital)
    total_realized_pnl = Decimal("0")
    positive_count = 0
    loss_count = 0
    profit_abs_sum = Decimal("0")
    loss_abs_sum = Decimal("0")

    for record in records or []:
        if not isinstance(record, dict):
            continue
        realized_pnl = _amount_text_to_decimal(record.get("realized_pnl"))
        total_realized_pnl += realized_pnl
        if realized_pnl > 0:
            positive_count += 1
            profit_abs_sum += realized_pnl
        elif realized_pnl < 0:
            loss_count += 1
            loss_abs_sum += abs(realized_pnl)

    current_capital = initial_capital_decimal + total_realized_pnl
    return {
        "initial_capital": float(initial_capital_decimal),
        "initial_capital_text": _format_decimal_text(initial_capital_decimal),
        "total_realized_pnl": float(total_realized_pnl),
        "total_realized_pnl_text": _format_decimal_text(total_realized_pnl),
        "current_capital": float(current_capital),
        "current_capital_text": _format_decimal_text(current_capital),
        "record_count": len([record for record in records or [] if isinstance(record, dict)]),
        "positive_count": positive_count,
        "loss_count": loss_count,
        "profit_abs_sum": float(profit_abs_sum),
        "profit_abs_sum_text": _format_decimal_text(profit_abs_sum),
        "loss_abs_sum": float(loss_abs_sum),
        "loss_abs_sum_text": _format_decimal_text(loss_abs_sum),
    }


def _build_ledger_response(
    item: Dict[str, Any],
    *,
    records: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    source_records = [record for record in item.get("records") or [] if isinstance(record, dict)]
    response_records = [
        _build_record_response(record)
        for record in (records if records is not None else [])
        if isinstance(record, dict)
    ]
    stats = _build_stats_payload(item.get("initial_capital"), source_records)
    label_record_counts = _build_label_record_counts(source_records)

    return {
        "id": str(item.get("id") or ""),
        "alias": str(item.get("alias") or ""),
        "is_system": _is_system_ledger_item(item),
        "system_key": str(item.get("system_key") or ""),
        "initial_capital": stats["initial_capital"],
        "initial_capital_text": str(item.get("initial_capital") or "0"),
        "include_in_all_stats": _normalize_include_in_all_stats(
            item.get("include_in_all_stats"),
            default=True,
        ),
        "total_realized_pnl": stats["total_realized_pnl"],
        "total_realized_pnl_text": stats["total_realized_pnl_text"],
        "current_capital": stats["current_capital"],
        "current_capital_text": stats["current_capital_text"],
        "record_count": stats["record_count"],
        "positive_count": stats["positive_count"],
        "loss_count": stats["loss_count"],
        "profit_abs_sum": stats["profit_abs_sum"],
        "profit_abs_sum_text": stats["profit_abs_sum_text"],
        "loss_abs_sum": stats["loss_abs_sum"],
        "loss_abs_sum_text": stats["loss_abs_sum_text"],
        "created_at": str(item.get("created_at") or ""),
        "updated_at": str(item.get("updated_at") or ""),
        "labels": [
            _build_label_response(label, label_record_counts)
            for label in item.get("labels") or []
            if isinstance(label, dict)
        ],
        "records": response_records,
    }


def _sort_ledgers_by_recent_update(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    system_items = [
        item
        for item in items
        if isinstance(item, dict) and _is_system_ledger_item(item)
    ]
    regular_items = [
        item
        for item in items
        if isinstance(item, dict) and not _is_system_ledger_item(item)
    ]
    system_items.sort(
        key=lambda item: SYSTEM_LEDGER_KEY_ORDER.get(str(item.get("system_key") or ""), 10_000)
    )
    regular_items.sort(key=lambda item: str(item.get("updated_at") or ""), reverse=True)
    return [*system_items, *regular_items]


def _resolve_active_ledger_id(
    items: List[Dict[str, Any]],
    preferred_ledger_id: Optional[str] = None,
) -> str:
    normalized_preferred = str(preferred_ledger_id or "").strip()
    if normalized_preferred and any(str(item.get("id") or "") == normalized_preferred for item in items):
        return normalized_preferred
    if not items:
        return ""
    return str(items[0].get("id") or "")


def _find_ledger_item_or_none(items: List[Dict[str, Any]], ledger_id: Any) -> Optional[Dict[str, Any]]:
    normalized_id = str(ledger_id or "").strip()
    if not normalized_id:
        return None
    for item in items:
        if str(item.get("id") or "") == normalized_id:
            return item
    return None


def _build_records_desc(item: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [
        record
        for record in reversed(list(item.get("records") or []))
        if isinstance(record, dict)
    ]


def _build_labels_by_id(item: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    return {
        str(label.get("id") or "").strip(): label
        for label in item.get("labels") or []
        if isinstance(label, dict) and str(label.get("id") or "").strip()
    }


def _record_matches_search(
    record: Dict[str, Any],
    labels_by_id: Dict[str, Dict[str, Any]],
    keyword: str,
    search_label_keys: frozenset[str] = frozenset(),
) -> bool:
    if not keyword:
        return True
    if keyword in str(record.get("alias") or "").casefold():
        return True
    for label_id in record.get("label_ids") or []:
        label = labels_by_id.get(str(label_id or "").strip())
        if label:
            label_key = _normalize_label_key(label.get("name"))
            if keyword in label_key or label_key in search_label_keys:
                return True
    return False


def _filter_records_by_search(
    records: List[Dict[str, Any]],
    labels_by_id: Dict[str, Dict[str, Any]],
    keyword: str,
    search_label_keys: frozenset[str],
) -> List[Dict[str, Any]]:
    if not keyword:
        return records
    return [record for record in records if _record_matches_search(record, labels_by_id, keyword, search_label_keys)]


def _paginate_items(
    items: List[Any],
    page: int,
    page_size: int,
    *,
    target_record_id: Any = None,
) -> Tuple[List[Any], Dict[str, int]]:
    total_records = len(items)
    total_pages = max(1, (total_records + page_size - 1) // page_size)
    resolved_page = _normalize_page_number(page)

    normalized_target_record_id = str(target_record_id or "").strip()
    if normalized_target_record_id:
        for index, item in enumerate(items):
            item_record_id = str((item or {}).get("id") or "").strip() if isinstance(item, dict) else ""
            if item_record_id == normalized_target_record_id:
                resolved_page = (index // page_size) + 1
                break

    resolved_page = min(max(1, resolved_page), total_pages)
    start_index = (resolved_page - 1) * page_size
    end_index = start_index + page_size
    return items[start_index:end_index], {
        "page": resolved_page,
        "page_size": page_size,
        "total_records": total_records,
        "total_pages": total_pages,
    }


def _build_empty_record_page(page: int, page_size: int) -> Dict[str, Any]:
    return {
        "page": _normalize_page_number(page),
        "page_size": _normalize_page_size(page_size),
        "total_records": 0,
        "total_pages": 1,
        "unfiltered_total_records": 0,
        "records": [],
    }


def _build_aggregate_record_response(
    ledger: Dict[str, Any],
    record: Dict[str, Any],
    labels_by_id: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    ledger_id = str(ledger.get("id") or "").strip()
    record_response = _build_record_response(record)
    record_id = str(record_response.get("id") or "").strip()
    record_label_ids = [
        str(label_id or "").strip()
        for label_id in record.get("label_ids") or []
        if str(label_id or "").strip()
    ]
    return {
        **record_response,
        "source_key": f"{ledger_id}:{record_id}",
        "source_ledger_id": ledger_id,
        "source_ledger_alias": str(ledger.get("alias") or "").strip(),
        "resolved_labels": [
            _build_label_response(labels_by_id[label_id])
            for label_id in record_label_ids
            if label_id in labels_by_id
        ],
        "sort_timestamp": _record_sort_timestamp_ms(record),
    }


def _build_all_aggregate_records(
    items: List[Dict[str, Any]],
    *,
    keyword: str,
    search_label_keys: frozenset[str] = frozenset(),
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Decimal]:
    aggregate_records: List[Dict[str, Any]] = []
    raw_records: List[Dict[str, Any]] = []
    initial_capital_total = Decimal("0")

    for ledger in items:
        if _normalize_include_in_all_stats(ledger.get("include_in_all_stats"), default=True) is False:
            continue
        initial_capital_total += _amount_text_to_decimal(ledger.get("initial_capital"))
        labels_by_id = _build_labels_by_id(ledger)
        for record in ledger.get("records") or []:
            if not isinstance(record, dict):
                continue
            raw_records.append(record)
            if _record_matches_search(record, labels_by_id, keyword, search_label_keys):
                aggregate_records.append(_build_aggregate_record_response(ledger, record, labels_by_id))

    return _sort_aggregate_records(aggregate_records), raw_records, initial_capital_total


def _build_label_key_to_ids(ledger: Dict[str, Any]) -> Dict[str, List[str]]:
    label_key_to_ids: Dict[str, List[str]] = {}
    for label in ledger.get("labels") or []:
        if not isinstance(label, dict):
            continue
        label_id = str(label.get("id") or "").strip()
        label_key = _normalize_label_key(label.get("name"))
        if not label_id or not label_key:
            continue
        label_key_to_ids.setdefault(label_key, []).append(label_id)
    return label_key_to_ids


def _record_has_all_label_groups(record: Dict[str, Any], required_label_id_groups: List[List[str]]) -> bool:
    record_label_ids = {
        str(label_id or "").strip()
        for label_id in record.get("label_ids") or []
        if str(label_id or "").strip()
    }
    if not required_label_id_groups:
        return False
    return all(any(label_id in record_label_ids for label_id in group) for group in required_label_id_groups)


def _build_label_aggregate_records(
    items: List[Dict[str, Any]],
    *,
    label_keys: List[str],
    keyword: str,
    search_label_keys: frozenset[str] = frozenset(),
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Decimal]:
    if not label_keys:
        return [], [], Decimal("0")

    aggregate_records: List[Dict[str, Any]] = []
    raw_records: List[Dict[str, Any]] = []
    initial_capital_total = Decimal("0")

    for ledger in items:
        label_key_to_ids = _build_label_key_to_ids(ledger)
        required_label_id_groups = [label_key_to_ids.get(label_key, []) for label_key in label_keys]
        if any(not group for group in required_label_id_groups):
            continue

        labels_by_id = _build_labels_by_id(ledger)
        matched_records = [
            record
            for record in ledger.get("records") or []
            if isinstance(record, dict) and _record_has_all_label_groups(record, required_label_id_groups)
        ]
        if not matched_records:
            continue

        initial_capital_total += _amount_text_to_decimal(ledger.get("initial_capital"))
        raw_records.extend(matched_records)
        for record in matched_records:
            if _record_matches_search(record, labels_by_id, keyword, search_label_keys):
                aggregate_records.append(_build_aggregate_record_response(ledger, record, labels_by_id))

    return _sort_aggregate_records(aggregate_records), raw_records, initial_capital_total


def _build_chart_points(records: List[Dict[str, Any]], initial_capital: Any) -> List[Dict[str, Any]]:
    record_points = []
    for record in records or []:
        if not isinstance(record, dict):
            continue
        parsed = _parse_record_datetime(record.get("created_at"))
        if not parsed:
            continue
        record_points.append((parsed, _amount_text_to_decimal(record.get("realized_pnl"))))

    if not record_points:
        return []

    record_points.sort(key=lambda item: item[0])
    initial_capital_decimal = _amount_text_to_decimal(initial_capital)
    start_date = record_points[0][0].date()
    end_date = datetime.now(timezone.utc).date()
    cursor = start_date
    record_index = 0
    cumulative_pnl = Decimal("0")
    points: List[Dict[str, Any]] = []

    while cursor <= end_date:
        day_start = datetime(cursor.year, cursor.month, cursor.day, tzinfo=timezone.utc)
        while record_index < len(record_points) and record_points[record_index][0] <= day_start:
            cumulative_pnl += record_points[record_index][1]
            record_index += 1
        roi = (
            (cumulative_pnl / initial_capital_decimal) * Decimal("100")
            if initial_capital_decimal > 0
            else Decimal("0")
        )
        points.append(
            {
                "timestamp": int(day_start.timestamp() * 1000),
                "pnl": float(cumulative_pnl),
                "pnl_text": _format_decimal_text(cumulative_pnl),
                "roi": float(roi),
                "roi_text": _format_decimal_text(roi),
            }
        )
        cursor = cursor + timedelta(days=1)

    return points


def _build_export_item(item: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "alias": str(item.get("alias") or ""),
        "initial_capital_text": str(item.get("initial_capital") or "0"),
        "include_in_all_stats": _normalize_include_in_all_stats(
            item.get("include_in_all_stats"),
            default=True,
        ),
        "created_at": str(item.get("created_at") or ""),
        "updated_at": str(item.get("updated_at") or ""),
        "labels": [
            {
                "id": str(label.get("id") or ""),
                "name": str(label.get("name") or ""),
                "color": str(label.get("color") or ""),
                "is_selectable": _is_label_selectable(label),
                "created_at": str(label.get("created_at") or ""),
                "updated_at": str(label.get("updated_at") or ""),
            }
            for label in item.get("labels") or []
            if isinstance(label, dict)
        ],
        "records": [
            {
                "alias": str(record.get("alias") or ""),
                "realized_pnl_text": str(record.get("realized_pnl") or "0"),
                "label_ids": [
                    str(label_id)
                    for label_id in record.get("label_ids") or []
                    if str(label_id or "").strip()
                ],
                "created_at": str(record.get("created_at") or ""),
                "updated_at": str(record.get("updated_at") or ""),
            }
            for record in _build_records_desc(item)
        ],
    }


def _build_response_from_items(
    items: List[Dict[str, Any]],
    *,
    active_ledger_id: Optional[str] = None,
    view: Any = PROFIT_LOSS_LEDGER_VIEW_LEDGER,
    page: Any = 1,
    page_size: Any = PROFIT_LOSS_LEDGER_RECORDS_PAGE_SIZE_DEFAULT,
    search: Any = "",
    search_label_keys: Any = None,
    label_keys: Any = None,
    target_record_id: Any = None,
) -> Dict[str, Any]:
    sorted_items = _sort_ledgers_by_recent_update(items)
    normalized_view = _normalize_view(view)
    normalized_page = _normalize_page_number(page)
    normalized_page_size = _normalize_page_size(page_size)
    keyword = _normalize_search_keyword(search)
    localized_label_keys = frozenset(_parse_label_keys(search_label_keys)).intersection(ORDER_PNL_DIRECTION_LABEL_KEYS)
    normalized_label_keys = _parse_label_keys(label_keys)
    resolved_active_ledger_id = _resolve_active_ledger_id(sorted_items, active_ledger_id)
    records_by_ledger_id: Dict[str, List[Dict[str, Any]]] = {}
    record_page = _build_empty_record_page(normalized_page, normalized_page_size)
    view_summary = _build_stats_payload("0", [])
    chart_points: List[Dict[str, Any]] = []

    if normalized_view == PROFIT_LOSS_LEDGER_VIEW_LEDGER:
        active_item = _find_ledger_item_or_none(sorted_items, resolved_active_ledger_id)
        if active_item is not None:
            labels_by_id = _build_labels_by_id(active_item)
            all_records_desc = _build_records_desc(active_item)
            filtered_records = _filter_records_by_search(all_records_desc, labels_by_id, keyword, localized_label_keys)
            page_records, page_meta = _paginate_items(
                filtered_records,
                normalized_page,
                normalized_page_size,
                target_record_id=target_record_id,
            )
            records_by_ledger_id[resolved_active_ledger_id] = page_records
            record_page = {
                **page_meta,
                "unfiltered_total_records": len(all_records_desc),
                "records": [_build_record_response(record) for record in page_records],
            }
            raw_records = [
                record
                for record in active_item.get("records") or []
                if isinstance(record, dict)
            ]
            view_summary = _build_stats_payload(active_item.get("initial_capital"), raw_records)
            chart_points = _build_chart_points(raw_records, active_item.get("initial_capital"))
    elif normalized_view == PROFIT_LOSS_LEDGER_VIEW_ALL:
        aggregate_records, raw_records, initial_capital_total = _build_all_aggregate_records(
            sorted_items,
            keyword=keyword,
            search_label_keys=localized_label_keys,
        )
        page_records, page_meta = _paginate_items(
            aggregate_records,
            normalized_page,
            normalized_page_size,
        )
        record_page = {
            **page_meta,
            "unfiltered_total_records": len(raw_records),
            "records": page_records,
        }
        view_summary = _build_stats_payload(initial_capital_total, raw_records)
        chart_points = _build_chart_points(raw_records, initial_capital_total)
    else:
        aggregate_records, raw_records, initial_capital_total = _build_label_aggregate_records(
            sorted_items,
            label_keys=normalized_label_keys,
            keyword=keyword,
            search_label_keys=localized_label_keys,
        )
        page_records, page_meta = _paginate_items(
            aggregate_records,
            normalized_page,
            normalized_page_size,
        )
        record_page = {
            **page_meta,
            "unfiltered_total_records": len(raw_records),
            "records": page_records,
        }
        view_summary = _build_stats_payload(initial_capital_total, raw_records)
        chart_points = _build_chart_points(raw_records, initial_capital_total)

    return {
        "items": [
            _build_ledger_response(
                item,
                records=records_by_ledger_id.get(str(item.get("id") or "").strip(), []),
            )
            for item in sorted_items
        ],
        "active_ledger_id": resolved_active_ledger_id,
        "view": normalized_view,
        "record_page": record_page,
        "view_summary": view_summary,
        "chart_points": chart_points,
        "label_keys": normalized_label_keys,
        "search": str(search or "").strip(),
    }


def _find_ledger_index(items: List[Dict[str, Any]], ledger_id: Any) -> Tuple[int, Dict[str, Any]]:
    normalized_id = str(ledger_id or "").strip()
    for index, item in enumerate(items):
        if str(item.get("id") or "") == normalized_id:
            return index, item
    raise ValueError(fi18n("ui.backend.text.profit_loss_ledger_not_found"))


def _find_record_index(records: List[Dict[str, Any]], record_id: Any) -> Tuple[int, Dict[str, Any]]:
    normalized_id = str(record_id or "").strip()
    for index, item in enumerate(records):
        if str(item.get("id") or "") == normalized_id:
            return index, item
    raise ValueError(fi18n("ui.backend.text.profit_loss_record_not_found"))


def _find_label_index(labels: List[Dict[str, Any]], label_id: Any) -> Tuple[int, Dict[str, Any]]:
    normalized_id = str(label_id or "").strip()
    for index, item in enumerate(labels):
        if str(item.get("id") or "") == normalized_id:
            return index, item
    raise ValueError(fi18n("ui.backend.text.profit_loss_label_not_found"))


def _ensure_unique_ledger_alias(items: List[Dict[str, Any]], alias: str, *, exclude_ledger_id: str = "") -> None:
    normalized_alias = str(alias or "").strip().casefold()
    normalized_exclude_id = str(exclude_ledger_id or "").strip()
    for item in items:
        current_id = str(item.get("id") or "").strip()
        if current_id == normalized_exclude_id:
            continue
        current_alias = str(item.get("alias") or "").strip()
        if current_alias.casefold() == normalized_alias:
            raise ValueError(fi18n("ui.backend.text.profit_loss_ledger_alias_exists"))


def _ensure_unique_label_name(labels: List[Dict[str, Any]], name: str) -> None:
    normalized_name = str(name or "").strip().casefold()
    for item in labels:
        current_name = str(item.get("name") or "").strip()
        if current_name.casefold() == normalized_name:
            raise ValueError(fi18n("ui.backend.text.profit_loss_label_name_exists"))


def _find_label_by_name(labels: List[Dict[str, Any]], name: str) -> Optional[Dict[str, Any]]:
    normalized_name = str(name or "").strip().casefold()
    for item in labels:
        current_name = str(item.get("name") or "").strip()
        if current_name.casefold() == normalized_name:
            return item
    return None


def _ensure_system_ledger_title_editable(item: Dict[str, Any], alias: Any) -> None:
    if alias is not None and _is_system_ledger_item(item):
        raise ValueError(fi18n("ui.backend.text.profit_loss_system_ledger_title_locked"))


def _ensure_ledger_deletable(item: Dict[str, Any]) -> None:
    if _is_system_ledger_item(item):
        raise ValueError(fi18n("ui.backend.text.profit_loss_system_ledger_delete_forbidden"))


def _build_import_alias(base_alias: str, items: List[Dict[str, Any]]) -> str:
    raw_seed = str(base_alias or "").strip() or "Imported ledger"
    seed = f"(Imported) {raw_seed}"
    existing_aliases = {str(item.get("alias") or "").strip().casefold() for item in items}
    if seed.casefold() not in existing_aliases:
        return seed

    suffix_index = 1
    while True:
        prefix = f"(Imported {suffix_index}) "
        trimmed_seed = raw_seed[: max(1, LEDGER_ALIAS_MAX_LENGTH - len(prefix))]
        candidate = f"{prefix}{trimmed_seed}"
        if candidate.casefold() not in existing_aliases:
            return candidate
        suffix_index += 1


def _normalize_auto_text(value: Any, max_length: int) -> str:
    text = str(value or "").replace("\r", " ").replace("\n", " ").strip()
    if len(text) > max_length:
        return text[:max_length].strip()
    return text


def _build_auto_fee_alias(history_record: Dict[str, Any]) -> str:
    instrument = _normalize_auto_text(history_record.get("instrument") or "--", RECORD_ALIAS_MAX_LENGTH)
    direction = _normalize_auto_text(history_record.get("direction") or "", RECORD_ALIAS_MAX_LENGTH)
    detail = " ".join(part for part in (instrument, direction) if part and part != "--")
    return fi18n("ui.backend.text.profit_loss_auto_fee_alias", {"detail": _normalize_auto_text(detail or '--', RECORD_ALIAS_MAX_LENGTH - 4)})


def _order_pnl_direction_text(direction: str) -> str:
    action, _, outcome = direction.partition("_")
    if outcome in {"YES", "NO"}:
        return fi18n("ui.backend.text.profit_loss_order_pnl_prediction_direction", {
            "direction": fi18n(f"ui.app.text.settings_order_data_direction_{action.lower()}"),
            "outcome": outcome,
        })
    return fi18n(f"ui.app.text.settings_order_data_direction_{direction.lower()}")


def _build_auto_order_pnl_alias(matched_record: Dict[str, Any]) -> str:
    if str(matched_record.get("source_kind") or "").strip().upper() == "GRID_PLAN":
        instrument = _normalize_auto_text(matched_record.get("instrument") or "--", 64)
        task_type = _normalize_auto_text(matched_record.get("task_type") or "grid", RECORD_ALIAS_MAX_LENGTH)
        detail = " ".join(part for part in (instrument, task_type, "paired_profit") if part and part != "--")
        return fi18n("ui.backend.text.profit_loss_auto_fee_alias", {"detail": _normalize_auto_text(detail or '--', RECORD_ALIAS_MAX_LENGTH - 4)})

    instrument = matched_record["instrument"]
    exit_direction = _order_pnl_direction_text(matched_record["direction"])
    source_details = {True: [], False: []}
    for source in matched_record["sources"]:
        reference = source["reference"]
        source_instrument = source["instrument"]
        detail = fi18n(
            "ui.backend.text.profit_loss_order_pnl_source_earlier" if source["earlier"]
            else "ui.backend.text.profit_loss_order_pnl_source_later",
            {
                "reference": reference,
                "instrument": f" {source_instrument}" if source_instrument != instrument else "",
                "direction": _order_pnl_direction_text(source["direction"]),
                "quantity": _format_decimal_text(source["quantity"]),
            },
        )
        if source["remaining_quantity"] > 0:
            detail += fi18n("ui.backend.text.profit_loss_order_pnl_source_remaining", {
                "reference": reference,
                "total": _format_decimal_text(source["total_quantity"]),
                "remaining": _format_decimal_text(source["remaining_quantity"]),
                "exit_direction": exit_direction,
            })
        source_details[source["earlier"]].append(detail)

    groups = ["; ".join(details) for details in source_details.values() if details]

    return fi18n(ORDER_PNL_FIFO_ALIAS_KEY, {
        "instrument": instrument,
        "exit_direction": exit_direction,
        "quantity": _format_decimal_text(matched_record["matched_qty"]),
        "reference": matched_record["source_reference"],
        "entry_direction": _order_pnl_direction_text(matched_record["sources"][0]["direction"]),
        "sources": " —— ".join(groups),
    })


def _is_grid_history_record(record: Dict[str, Any]) -> bool:
    task_type = str(record.get("task_type") or "").strip().lower()
    return (
        str(record.get("source_kind") or "").strip().upper() == "GRID_PLAN"
        or task_type in {"grid01", "grid02", "plan_both_grid01", "plan_both_grid02"}
    )


def _build_grid_order_pnl_records(
    history_records: List[Dict[str, Any]],
    existing_source_keys: Set[str],
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    used_source_keys = set(existing_source_keys)
    for record in history_records:
        if not isinstance(record, dict) or not _is_grid_history_record(record):
            continue
        source_id = str(record.get("id") or "").strip()
        if not source_id:
            continue
        source_key = f"{source_id}#grid_paired_profit"
        if source_key in used_source_keys:
            continue
        grid_summary = record.get("grid_summary") if isinstance(record.get("grid_summary"), dict) else {}
        paired_profit = _amount_text_to_decimal(grid_summary.get("paired_profit"))
        used_source_keys.add(source_key)
        results.append(
            {
                "source_kind": "GRID_PLAN",
                "source_history_record_id": source_id,
                "fill_sequence": "grid",
                "source_history_order_pnl_key": source_key,
                "direction": record.get("direction"),
                "category": str(record.get("category") or ""),
                "instrument": str(record.get("instrument") or ""),
                "record_time": record.get("record_time"),
                "realized_pnl": paired_profit,
                "matched_qty": Decimal("0"),
                "entry_avg_price": Decimal("0"),
                "exit_avg_price": Decimal("0"),
                "task_type": str(record.get("task_type") or ""),
            }
        )
    return results


def _resolve_history_fee_amount_text(record: Dict[str, Any]) -> str:
    sort_values = record.get("sort_values") if isinstance(record.get("sort_values"), dict) else {}
    raw_fee = sort_values.get("estimated_fee")
    if raw_fee in (None, ""):
        raw_fee = record.get("estimated_fee")
    if raw_fee in (None, ""):
        raw_fee = sum(
            _amount_text_to_decimal(fill.get("estimated_fee"))
            for fill in record.get("fills") or []
            if isinstance(fill, dict)
        )
    fee_amount = _amount_text_to_decimal(raw_fee)
    if fee_amount == 0:
        return ""
    return _format_decimal_text(-fee_amount.copy_abs())


def _find_or_create_auto_label_id_unlocked(
    labels: List[Dict[str, Any]],
    *,
    name: Any,
    color: str,
    now_iso: str,
) -> str:
    normalized_name = _normalize_label_name(_normalize_auto_text(name, LEDGER_LABEL_NAME_MAX_LENGTH))
    existing_label = _find_label_by_name(labels, normalized_name)
    if existing_label is not None:
        if existing_label.get("is_selectable") is not True:
            existing_label["is_selectable"] = True
            existing_label["updated_at"] = now_iso
        return str(existing_label.get("id") or "").strip()

    label_id = uuid.uuid4().hex
    labels.append(
        {
            "id": label_id,
            "name": normalized_name,
            "color": _normalize_label_color(color),
            "is_selectable": True,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
    )
    return label_id


def _resolve_auto_history_label_ids_unlocked(
    ledger: Dict[str, Any],
    record: Dict[str, Any],
    now_iso: str,
) -> List[str]:
    labels = ledger.setdefault("labels", [])
    label_specs = (
        (record.get("account"), AUTO_FEE_LABEL_COLOR_ACCOUNT),
        (record.get("category"), AUTO_FEE_LABEL_COLOR_CATEGORY),
    )
    label_ids: List[str] = []
    for raw_name, color in label_specs:
        name = _normalize_auto_text(raw_name, LEDGER_LABEL_NAME_MAX_LENGTH)
        if not name or name == "--":
            continue
        label_id = _find_or_create_auto_label_id_unlocked(
            labels,
            name=name,
            color=color,
            now_iso=now_iso,
        )
        if label_id and label_id not in label_ids:
            label_ids.append(label_id)
    return label_ids


def _resolve_auto_fee_label_ids_unlocked(
    ledger: Dict[str, Any],
    record: Dict[str, Any],
    now_iso: str,
) -> List[str]:
    return _resolve_auto_history_label_ids_unlocked(ledger, record, now_iso)


def _resolve_order_pnl_label_ids(ledger: Dict[str, Any], record: Dict[str, Any], now_iso: str) -> List[str]:
    labels = ledger.setdefault("labels", [])
    category = _normalize_auto_text(record.get("category"), LEDGER_LABEL_NAME_MAX_LENGTH)
    direction = f"pnl:{str(record.get('direction') or '').lower()}"
    label_ids = []
    if category:
        label_ids.append(_find_or_create_auto_label_id_unlocked(
            labels, name=category, color=AUTO_FEE_LABEL_COLOR_CATEGORY, now_iso=now_iso,
        ))
    if direction in ORDER_PNL_DIRECTION_LABEL_KEYS:
        label_ids.append(_find_or_create_auto_label_id_unlocked(
            labels, name=direction, color=ORDER_PNL_LABEL_COLOR_DIRECTION, now_iso=now_iso,
        ))
    return label_ids


def _normalize_auto_history_record_time(record: Dict[str, Any], now_iso: str) -> str:
    raw_time = record.get("record_time") or record.get("created_at") or now_iso
    try:
        return _normalize_iso_datetime(raw_time, "record_time")
    except ValueError:
        return now_iso


def _normalize_auto_fee_record_time(record: Dict[str, Any], now_iso: str) -> str:
    return _normalize_auto_history_record_time(record, now_iso)


def record_history_fee_records(history_records: Any) -> Dict[str, Any]:
    source_records = [
        item for item in (history_records if isinstance(history_records, list) else [])
        if isinstance(item, dict)
    ]
    if not source_records:
        return {"created_count": 0}

    created_count = 0
    created_ids: List[str] = []
    ledger_alias = SYSTEM_LEDGER_KEY_TO_SPEC[SYSTEM_LEDGER_KEY_FEE]["alias"]
    with archive.transaction():
        fee_ledger = _read_system_ledger_for_archive(SYSTEM_LEDGER_KEY_FEE)
        records = []
        source_ids = {str(item.get("id") or "").strip() for item in source_records}
        existing_source_ids = {
            item["source_history_record_id"]
            for item in archive.ledger_records_by_source(fee_ledger["id"], source_ids)
        }
        now_iso = _utc_now_iso()
        for history_record in source_records:
            source_id = str(history_record.get("id") or "").strip()
            if source_id and source_id in existing_source_ids:
                continue

            realized_pnl = _resolve_history_fee_amount_text(history_record)
            if not realized_pnl:
                continue

            alias = _build_auto_fee_alias(history_record)
            created_at = _normalize_auto_fee_record_time(history_record, now_iso)
            record_id = uuid.uuid4().hex
            label_ids = _resolve_auto_fee_label_ids_unlocked(fee_ledger, history_record, now_iso)
            record_item = {
                "id": record_id,
                "alias": alias,
                "realized_pnl": realized_pnl,
                "label_ids": label_ids,
                "created_at": created_at,
                "updated_at": now_iso,
                "source_history_record_id": source_id,
            }
            records.append(record_item)
            if source_id:
                existing_source_ids.add(source_id)
            created_count += 1
            created_ids.append(record_id)

        if created_count > 0:
            _save_automatic_records(fee_ledger, records, now_iso)

    if created_count > 0:
        archive.after_commit(lambda: dlog(
            "RECORD",
            log_message('main_modules_module_profit_loss_ledgers.record_history_fee_records_01', f"{ledger_alias}", f"{created_count}"),
        ))
    return {"created_count": created_count, "created_ids": created_ids}


def record_history_order_pnl_records(all_history_records: Any, new_history_records: Any) -> Dict[str, Any]:
    source_all_records = [
        item for item in (all_history_records if isinstance(all_history_records, list) else [])
        if isinstance(item, dict)
    ]
    source_new_records = [
        item for item in (new_history_records if isinstance(new_history_records, list) else [])
        if isinstance(item, dict)
    ]
    if not source_new_records:
        return {"created_count": 0}

    created_count = 0
    created_ids: List[str] = []
    ledger_alias = SYSTEM_LEDGER_KEY_TO_SPEC[SYSTEM_LEDGER_KEY_ORDER_PNL]["alias"]
    with archive.transaction():
        order_pnl_ledger = _read_system_ledger_for_archive(SYSTEM_LEDGER_KEY_ORDER_PNL)
        records = []
        matched_records = _build_grid_order_pnl_records(source_new_records, set()) + build_order_pnl_records(
            source_all_records, source_new_records,
        )
        if not matched_records:
            return {"created_count": 0, "created_ids": []}
        source_ids = {item["source_history_record_id"] for item in matched_records}
        existing_source_keys = {
            item["source_history_order_pnl_key"]
            for item in archive.ledger_records_by_source(order_pnl_ledger["id"], source_ids)
            if item.get("source_history_order_pnl_key")
        }

        now_iso = _utc_now_iso()
        for matched_record in matched_records:
            source_key = str(matched_record.get("source_history_order_pnl_key") or "").strip()
            if not source_key or source_key in existing_source_keys or archive.get("order_pnl_deleted", source_key) is not None:
                continue

            realized_pnl = _normalize_amount_text(
                _format_decimal_text(_amount_text_to_decimal(matched_record.get("realized_pnl"))),
                "realized_pnl",
                allow_negative=True,
            )
            alias = _build_auto_order_pnl_alias(matched_record)
            created_at = _normalize_auto_history_record_time(matched_record, now_iso)
            record_id = uuid.uuid4().hex
            label_ids = _resolve_order_pnl_label_ids(order_pnl_ledger, matched_record, now_iso)
            records.append(
                {
                    "id": record_id,
                    "alias": alias,
                    "realized_pnl": realized_pnl,
                    "label_ids": label_ids,
                    "created_at": created_at,
                    "updated_at": now_iso,
                    "source_history_record_id": str(matched_record.get("source_history_record_id") or "").strip(),
                    "source_history_order_pnl_key": source_key,
                    "source_history_order_pnl_fill_sequence": str(matched_record.get("fill_sequence") or "").strip(),
                }
            )
            existing_source_keys.add(source_key)
            created_count += 1
            created_ids.append(record_id)

        if created_count > 0:
            _save_automatic_records(order_pnl_ledger, records, now_iso)

    if created_count > 0:
        archive.after_commit(lambda: dlog(
            "RECORD",
            log_message(
                'main_modules_module_profit_loss_ledgers.record_history_order_pnl_records_01',
                f"{ledger_alias}",
                f"{created_count}",
            ),
        ))
    return {"created_count": created_count, "created_ids": created_ids}


def list_ledgers(
    *,
    active_ledger_id: Any = None,
    view: Any = PROFIT_LOSS_LEDGER_VIEW_LEDGER,
    page: Any = 1,
    page_size: Any = PROFIT_LOSS_LEDGER_RECORDS_PAGE_SIZE_DEFAULT,
    search: Any = "",
    search_label_keys: Any = None,
    label_keys: Any = None,
    target_record_id: Any = None,
) -> Dict[str, Any]:
    with archive.transaction():
        items = _read_state_with_system_ledgers_unlocked()
        return _build_response_from_items(
            items,
            active_ledger_id=active_ledger_id,
            view=view,
            page=page,
            page_size=page_size,
            search=search,
            search_label_keys=search_label_keys,
            label_keys=label_keys,
            target_record_id=target_record_id,
        )


def export_ledgers(*, ledger_id: Any = None, scope: Any = "all") -> Dict[str, Any]:
    normalized_scope = "single" if str(scope or "").strip().lower() == "single" else "all"
    with archive.transaction():
        items = _sort_ledgers_by_recent_update(_read_state_with_system_ledgers_unlocked())
        if normalized_scope == "single":
            target_item = _find_ledger_item_or_none(items, ledger_id)
            if target_item is None:
                raise ValueError(fi18n("ui.backend.text.profit_loss_ledger_not_found"))
            export_items = [target_item]
        else:
            export_items = items
        return {
            "version": PROFIT_LOSS_LEDGERS_VERSION,
            "scope": normalized_scope,
            "exported_at": _utc_now_iso(),
            "items": [_build_export_item(item) for item in export_items],
        }


def create_ledger(alias: Any, *, initial_capital: Any = None) -> Dict[str, Any]:
    normalized_alias = _normalize_alias(alias, "ledger_alias", LEDGER_ALIAS_MAX_LENGTH)
    normalized_initial_capital = _normalize_amount_text(
        0 if initial_capital is None else initial_capital,
        "initial_capital",
        allow_negative=False,
    )
    now_iso = _utc_now_iso()

    with archive.transaction():
        items = _read_state_with_system_ledgers_unlocked()
        _ensure_unique_ledger_alias(items, normalized_alias)
        ledger_id = uuid.uuid4().hex
        items.append(
            {
                "id": ledger_id,
                "alias": normalized_alias,
                "initial_capital": normalized_initial_capital,
                "include_in_all_stats": True,
                "labels": [],
                "records": [],
                "created_at": now_iso,
                "updated_at": now_iso,
            }
        )
        _write_state_unlocked(items)
        response = _build_response_from_items(items, active_ledger_id=ledger_id)

    dlog("SETTINGS", log_message('main_modules_module_profit_loss_ledgers.create_ledger_01', f"{normalized_alias}"))
    return response


def update_ledger(
    ledger_id: Any,
    *,
    alias: Any = None,
    initial_capital: Any = None,
    include_in_all_stats: Optional[bool] = None,
) -> Dict[str, Any]:
    normalized_ledger_id = str(ledger_id or "").strip()

    with archive.transaction():
        items = _read_state_with_system_ledgers_unlocked()
        _, target_item = _find_ledger_index(items, normalized_ledger_id)
        _ensure_system_ledger_title_editable(target_item, alias)

        current_alias = str(target_item.get("alias") or "")
        current_initial_capital = str(target_item.get("initial_capital") or "0")
        current_include_in_all_stats = _normalize_include_in_all_stats(
            target_item.get("include_in_all_stats"),
            default=True,
        )
        next_alias = current_alias
        next_initial_capital = current_initial_capital
        next_include_in_all_stats = current_include_in_all_stats

        if alias is not None:
            next_alias = _normalize_alias(alias, "ledger_alias", LEDGER_ALIAS_MAX_LENGTH)
            _ensure_unique_ledger_alias(items, next_alias, exclude_ledger_id=normalized_ledger_id)

        if initial_capital is not None:
            next_initial_capital = _normalize_amount_text(
                initial_capital,
                "initial_capital",
                allow_negative=False,
            )

        if include_in_all_stats is not None:
            next_include_in_all_stats = _normalize_include_in_all_stats(
                include_in_all_stats,
                default=current_include_in_all_stats,
            )

        if (
            next_alias != current_alias
            or next_initial_capital != current_initial_capital
            or next_include_in_all_stats != current_include_in_all_stats
        ):
            target_item["alias"] = next_alias
            target_item["initial_capital"] = next_initial_capital
            target_item["include_in_all_stats"] = next_include_in_all_stats
            target_item["updated_at"] = _utc_now_iso()
            _write_state_unlocked(items)

        response = _build_response_from_items(items, active_ledger_id=normalized_ledger_id)

    if alias is not None and next_alias != current_alias:
        dlog("RECORD", log_message('main_modules_module_profit_loss_ledgers.update_ledger_03', f"{current_alias}", f"{next_alias}"))
    if initial_capital is not None and next_initial_capital != current_initial_capital:
        dlog(
            "SETTINGS",
            log_message(
                'main_modules_module_profit_loss_ledgers.update_ledger_02',
                f"{next_alias}",
                f"{current_initial_capital}",
                f"{next_initial_capital}",
            ),
        )
    if (
        include_in_all_stats is not None
        and next_include_in_all_stats != current_include_in_all_stats
    ):
        dlog(
            "RECORD",
            log_message(
                'main_modules_module_profit_loss_ledgers.update_ledger_01',
                f"{next_alias}",
                f"{log_message('main_modules_module_profit_loss_ledgers.update_ledger_05') if current_include_in_all_stats else log_message('main_modules_module_profit_loss_ledgers.update_ledger_04')}",
                f"{log_message('main_modules_module_profit_loss_ledgers.update_ledger_05') if next_include_in_all_stats else log_message('main_modules_module_profit_loss_ledgers.update_ledger_04')}",
            ),
        )
    return response


def delete_ledger(ledger_id: Any) -> Dict[str, Any]:
    normalized_ledger_id = str(ledger_id or "").strip()

    with archive.transaction():
        items = _read_state_with_system_ledgers_unlocked()
        ledger_index, target_item = _find_ledger_index(items, normalized_ledger_id)
        _ensure_ledger_deletable(target_item)
        deleted_alias = str(target_item.get("alias") or "")
        deleted_record_count = len(target_item.get("records") or [])
        del items[ledger_index]
        _write_state_unlocked(items)
        response = _build_response_from_items(items)
        response["deleted"] = True
        response["deleted_id"] = normalized_ledger_id

    dlog("RECORD", log_message('main_modules_module_profit_loss_ledgers.delete_ledger_01', f"{deleted_alias}", f"{deleted_record_count}"))
    return response


def add_record(ledger_id: Any, *, alias: Any, realized_pnl: Any, label_ids: Any = None) -> Dict[str, Any]:
    normalized_ledger_id = str(ledger_id or "").strip()
    normalized_alias = _normalize_alias(alias, "record_alias", RECORD_ALIAS_MAX_LENGTH)
    normalized_realized_pnl = _normalize_amount_text(
        realized_pnl,
        "realized_pnl",
        allow_negative=True,
    )

    with archive.transaction():
        items = _read_state_with_system_ledgers_unlocked()
        _, target_item = _find_ledger_index(items, normalized_ledger_id)
        available_label_ids = _collect_selectable_label_ids(target_item.get("labels") or [])
        normalized_label_ids = _normalize_record_label_ids(label_ids, available_label_ids, strict=True)
        now_iso = _utc_now_iso()
        record_id = uuid.uuid4().hex
        target_item.setdefault("records", []).append(
            {
                "id": record_id,
                "alias": normalized_alias,
                "realized_pnl": normalized_realized_pnl,
                "label_ids": normalized_label_ids,
                "created_at": now_iso,
                "updated_at": now_iso,
            }
        )
        target_item["updated_at"] = now_iso
        ledger_alias = str(target_item.get("alias") or "")
        _write_state_unlocked(items)
        response = _build_response_from_items(items, active_ledger_id=normalized_ledger_id)
        response["created_record_id"] = record_id

    dlog(
        "RECORD",
        log_message(
            'main_modules_module_profit_loss_ledgers.add_record_01',
            f"{ledger_alias}",
            f"{normalized_alias}",
            f"{_format_signed_amount_text(normalized_realized_pnl)}",
        ),
    )
    return response


def add_label(ledger_id: Any, *, name: Any, color: Any) -> Dict[str, Any]:
    normalized_ledger_id = str(ledger_id or "").strip()
    normalized_name = _normalize_label_name(name)
    normalized_color = _normalize_label_color(color)

    with archive.transaction():
        items = _read_state_with_system_ledgers_unlocked()
        _, target_item = _find_ledger_index(items, normalized_ledger_id)
        labels = target_item.setdefault("labels", [])
        now_iso = _utc_now_iso()
        existing_label = _find_label_by_name(labels, normalized_name)
        if existing_label is not None:
            if _is_label_selectable(existing_label):
                raise ValueError(fi18n("ui.backend.text.profit_loss_label_name_exists"))
            existing_label["color"] = normalized_color
            existing_label["is_selectable"] = True
            existing_label["updated_at"] = now_iso
            label_id = str(existing_label.get("id") or "")
        else:
            label_id = uuid.uuid4().hex
            labels.append(
                {
                    "id": label_id,
                    "name": normalized_name,
                    "color": normalized_color,
                    "is_selectable": True,
                    "created_at": now_iso,
                    "updated_at": now_iso,
                }
            )
        target_item["updated_at"] = now_iso
        ledger_alias = str(target_item.get("alias") or "")
        _write_state_unlocked(items)
        response = _build_response_from_items(items, active_ledger_id=normalized_ledger_id)
        response["created_label_id"] = label_id

    dlog(
        "RECORD",
        log_message(
            'main_modules_module_profit_loss_ledgers.add_label_01',
            f"{ledger_alias}",
            f"{normalized_name}",
            f"{normalized_color}",
        ),
    )
    return response


def delete_label(ledger_id: Any, label_id: Any) -> Dict[str, Any]:
    normalized_ledger_id = str(ledger_id or "").strip()
    normalized_label_id = str(label_id or "").strip()

    with archive.transaction():
        items = _read_state_with_system_ledgers_unlocked()
        _, target_item = _find_ledger_index(items, normalized_ledger_id)
        labels = target_item.setdefault("labels", [])
        _, label_item = _find_label_index(labels, normalized_label_id)
        deleted_name = str(label_item.get("name") or "")
        occupied_record_count = 0
        for record_item in target_item.setdefault("records", []):
            if not isinstance(record_item, dict):
                continue
            current_label_ids = [str(item) for item in record_item.get("label_ids") or []]
            if normalized_label_id in current_label_ids:
                occupied_record_count += 1

        now_iso = _utc_now_iso()
        label_item["is_selectable"] = False
        label_item["updated_at"] = now_iso
        target_item["updated_at"] = now_iso
        ledger_alias = str(target_item.get("alias") or "")
        _write_state_unlocked(items)
        response = _build_response_from_items(items, active_ledger_id=normalized_ledger_id)
        response["deleted"] = True
        response["deleted_label_id"] = normalized_label_id

    dlog(
        "RECORD",
        log_message(
            'main_modules_module_profit_loss_ledgers.delete_label_01',
            f"{ledger_alias}",
            f"{deleted_name}",
            f"{occupied_record_count}",
        ),
    )
    return response


def rename_record(ledger_id: Any, record_id: Any, *, alias: Any) -> Dict[str, Any]:
    normalized_ledger_id = str(ledger_id or "").strip()
    normalized_alias = _normalize_alias(alias, "record_alias", RECORD_ALIAS_MAX_LENGTH)

    with archive.transaction():
        items = _read_state_with_system_ledgers_unlocked()
        _, target_item = _find_ledger_index(items, normalized_ledger_id)
        records = target_item.setdefault("records", [])
        _, record_item = _find_record_index(records, record_id)
        previous_alias = str(record_item.get("alias") or "")
        if previous_alias != normalized_alias:
            now_iso = _utc_now_iso()
            record_item["alias"] = normalized_alias
            record_item["updated_at"] = now_iso
            target_item["updated_at"] = now_iso
            _write_state_unlocked(items)
        response = _build_response_from_items(items, active_ledger_id=normalized_ledger_id)
        ledger_alias = str(target_item.get("alias") or "")

    if previous_alias != normalized_alias:
        dlog(
            "RECORD",
            log_message(
                'main_modules_module_profit_loss_ledgers.rename_record_01',
                f"{ledger_alias}",
                f"{previous_alias}",
                f"{normalized_alias}",
            ),
        )
    return response


def update_record(
    ledger_id: Any,
    record_id: Any,
    *,
    alias: Any = None,
    realized_pnl: Any = None,
    created_at: Any = None,
    label_ids: Any = None,
) -> Dict[str, Any]:
    normalized_ledger_id = str(ledger_id or "").strip()

    with archive.transaction():
        items = _read_state_with_system_ledgers_unlocked()
        _, target_item = _find_ledger_index(items, normalized_ledger_id)
        records = target_item.setdefault("records", [])
        _, record_item = _find_record_index(records, record_id)

        previous_alias = str(record_item.get("alias") or "")
        previous_realized_pnl = str(record_item.get("realized_pnl") or "0")
        previous_created_at = str(record_item.get("created_at") or "")
        previous_label_ids = [str(item) for item in record_item.get("label_ids") or []]

        next_alias = previous_alias
        next_realized_pnl = previous_realized_pnl
        next_created_at = previous_created_at
        next_label_ids = previous_label_ids

        if alias is not None:
            next_alias = _normalize_alias(alias, "record_alias", RECORD_ALIAS_MAX_LENGTH)
        if realized_pnl is not None:
            next_realized_pnl = _normalize_amount_text(
                realized_pnl,
                "realized_pnl",
                allow_negative=True,
            )
        if created_at is not None:
            next_created_at = _normalize_iso_datetime(created_at, "record_time")
        if label_ids is not None:
            label_name_by_id = {
                str(label.get("id") or "").strip(): str(label.get("name") or "").strip()
                for label in target_item.get("labels") or []
                if isinstance(label, dict) and str(label.get("id") or "").strip()
            }
            available_label_ids = _collect_record_editable_label_ids(
                target_item.get("labels") or [],
                previous_label_ids,
            )
            next_label_ids = _normalize_record_label_ids(label_ids, available_label_ids, strict=True)
        else:
            label_name_by_id = {}

        has_changed = (
            next_alias != previous_alias
            or next_realized_pnl != previous_realized_pnl
            or next_created_at != previous_created_at
            or next_label_ids != previous_label_ids
        )
        if has_changed:
            now_iso = _utc_now_iso()
            record_item["alias"] = next_alias
            record_item["realized_pnl"] = next_realized_pnl
            record_item["created_at"] = next_created_at
            record_item["label_ids"] = next_label_ids
            record_item["updated_at"] = now_iso
            target_item["updated_at"] = now_iso
            _write_state_unlocked(items)

        response = _build_response_from_items(items, active_ledger_id=normalized_ledger_id)
        ledger_alias = str(target_item.get("alias") or "")

    if has_changed:
        changes = []
        if next_alias != previous_alias:
            changes.append(fi18n('ui.backend.text.module_profit_loss_ledgers_update_record_001', {'p0': str(previous_alias), 'p1': str(next_alias)}))
        if next_realized_pnl != previous_realized_pnl:
            changes.append(
                fi18n('ui.backend.text.module_profit_loss_ledgers_update_record_002', {'p0': str(_format_signed_amount_text(previous_realized_pnl)), 'p1': str(_format_signed_amount_text(next_realized_pnl))})
            )
        if next_created_at != previous_created_at:
            changes.append(fi18n('ui.backend.text.module_profit_loss_ledgers_update_record_003', {'p0': str(previous_created_at), 'p1': str(next_created_at)}))
        if next_label_ids != previous_label_ids:
            added_label_names = [
                label_name_by_id.get(label_id, label_id)
                for label_id in next_label_ids
                if label_id not in previous_label_ids
            ]
            removed_label_names = [
                label_name_by_id.get(label_id, label_id)
                for label_id in previous_label_ids
                if label_id not in next_label_ids
            ]
            if added_label_names:
                changes.append(fi18n('ui.backend.text.module_profit_loss_ledgers_update_record_004', {'p0': str(','.join(added_label_names))}))
            if removed_label_names:
                changes.append(fi18n('ui.backend.text.module_profit_loss_ledgers_update_record_005', {'p0': str(','.join(removed_label_names))}))
        dlog(
            "RECORD",
            log_message(
                'main_modules_module_profit_loss_ledgers.update_record_01',
                f"{ledger_alias}",
                f"{next_alias or previous_alias}",
                f"{' | '.join(changes)}",
            ),
        )
    return response


def delete_record(ledger_id: Any, record_id: Any) -> Dict[str, Any]:
    normalized_ledger_id = str(ledger_id or "").strip()

    with archive.transaction():
        items = _read_state_with_system_ledgers_unlocked()
        _, target_item = _find_ledger_index(items, normalized_ledger_id)
        records = target_item.setdefault("records", [])
        record_index, record_item = _find_record_index(records, record_id)
        deleted_alias = str(record_item.get("alias") or "")
        deleted_realized_pnl = str(record_item.get("realized_pnl") or "0")
        source_key = str(record_item.get("source_history_order_pnl_key") or "").strip()
        if target_item.get("system_key") == SYSTEM_LEDGER_KEY_ORDER_PNL and source_key:
            archive.put("order_pnl_deleted", source_key, True)
        del records[record_index]
        target_item["updated_at"] = _utc_now_iso()
        ledger_alias = str(target_item.get("alias") or "")
        _write_state_unlocked(items)
        response = _build_response_from_items(items, active_ledger_id=normalized_ledger_id)
        response["deleted"] = True
        response["deleted_record_id"] = str(record_id or "").strip()

    dlog(
        "RECORD",
        log_message(
            'main_modules_module_profit_loss_ledgers.delete_record_01',
            f"{ledger_alias}",
            f"{deleted_alias}",
            f"{_format_signed_amount_text(deleted_realized_pnl)}",
        ),
    )
    return response


def normalize_import_ledger(raw_item, items):
    alias = _normalize_alias(raw_item.get("alias"), "ledger_alias", LEDGER_ALIAS_MAX_LENGTH)
    created_at = _normalize_iso_datetime(raw_item["created_at"], "ledger_created_time") if raw_item.get("created_at") is not None else _utc_now_iso()
    updated_at = _normalize_iso_datetime(raw_item["updated_at"], "ledger_updated_time") if raw_item.get("updated_at") is not None else created_at
    return {
        "id": uuid.uuid4().hex,
        "alias": _build_import_alias(alias, items),
        "initial_capital": _normalize_amount_text(
            raw_item.get("initial_capital_text", raw_item.get("initial_capital", "0")),
            "initial_capital", allow_negative=False,
        ),
        "include_in_all_stats": _normalize_include_in_all_stats(raw_item.get("include_in_all_stats"), default=True),
        "labels": [],
        "created_at": created_at,
        "updated_at": updated_at,
    }


def normalize_import_labels(rows, labels, label_ids):
    names = {_normalize_label_name(item["name"]).casefold() for item in labels}
    for raw in rows:
        source_id = str(raw.get("id") or "").strip()
        if not source_id or source_id in label_ids:
            continue
        name = _normalize_label_name(raw.get("name"))
        name_key = name.casefold()
        if name_key in names:
            _ensure_unique_label_name(labels, name)
        created_at = _normalize_iso_datetime(raw["created_at"], "label_created_time") if raw.get("created_at") is not None else _utc_now_iso()
        updated_at = _normalize_iso_datetime(raw["updated_at"], "label_updated_time") if raw.get("updated_at") is not None else created_at
        labels.append({
            "id": source_id, "name": name, "color": _normalize_label_color(raw.get("color")),
            "is_selectable": raw.get("is_selectable") is not False,
            "created_at": created_at, "updated_at": updated_at,
        })
        label_ids.add(source_id)
        names.add(name_key)


def normalize_import_record(raw, label_ids):
    created_at = _normalize_iso_datetime(raw["created_at"], "record_time") if raw.get("created_at") is not None else _utc_now_iso()
    updated_at = _normalize_iso_datetime(raw["updated_at"], "record_updated_time") if raw.get("updated_at") is not None else created_at
    return {
        "id": uuid.uuid4().hex,
        "alias": _normalize_persisted_record_alias(raw.get("alias")),
        "realized_pnl": _normalize_amount_text(
            raw.get("realized_pnl_text", raw.get("realized_pnl", "0")), "realized_pnl", allow_negative=True,
        ),
        "label_ids": _normalize_record_label_ids(raw.get("label_ids"), label_ids, strict=True),
        "created_at": created_at,
        "updated_at": updated_at,
    }


def import_ledger_batches(batches):
    with archive.transaction():
        items = archive.rows("ledgers")
        if _ensure_system_ledgers_unlocked(items):
            for item in items:
                archive.put("ledgers", item["id"], _ledger_metadata(item))

        current = None
        label_ids = set()
        record_count = total_records = imported_count = 0
        for kind, rows in batches:
            if kind == "ledger":
                if current is not None:
                    finish_import_ledger(current, record_count)
                current = normalize_import_ledger(rows[0], items)
                items.append(current)
                label_ids = set()
                record_count = 0
                imported_count += 1
            elif current is None or (kind == "labels" and record_count):
                raise ValueError(fi18n("ui.backend.text.profit_loss_import_content_empty"))
            elif kind == "labels":
                normalize_import_labels(rows, current["labels"], label_ids)
            else:
                for row in rows:
                    record = normalize_import_record(row, label_ids)
                    archive.put("ledger_records", record["id"], record, current["id"])
                record_count += len(rows)
                total_records += len(rows)

        if current is None:
            raise ValueError(fi18n("ui.backend.text.profit_loss_import_content_empty"))
        finish_import_ledger(current, record_count)
        return {"active_ledger_id": current["id"], "imported_count": imported_count,
                "imported_record_count": total_records}


def finish_import_ledger(ledger, record_count):
    archive.put("ledgers", ledger["id"], ledger)
    archive.after_commit(lambda: dlog(
        "RECORD", log_message("main_modules_module_profit_loss_ledgers.import_ledgers_01", ledger["alias"], str(record_count)),
    ))


class ProfitLossLedgerCreateRequest(BaseModel):
    alias: str
    initial_capital: Optional[Any] = None
    initialCapital: Optional[Any] = None


class ProfitLossLedgerUpdateRequest(BaseModel):
    alias: Optional[str] = None
    initial_capital: Optional[Any] = None
    initialCapital: Optional[Any] = None
    include_in_all_stats: Optional[bool] = None
    includeInAllStats: Optional[bool] = None


class ProfitLossLedgerRecordCreateRequest(BaseModel):
    alias: str
    realized_pnl: Optional[Any] = None
    realizedPnl: Optional[Any] = None
    label_ids: Optional[List[str]] = None
    labelIds: Optional[List[str]] = None


class ProfitLossLedgerLabelCreateRequest(BaseModel):
    name: str
    color: str


class ProfitLossLedgerRecordAliasUpdateRequest(BaseModel):
    alias: str


class ProfitLossLedgerRecordUpdateRequest(BaseModel):
    alias: Optional[str] = None
    realized_pnl: Optional[Any] = None
    realizedPnl: Optional[Any] = None
    created_at: Optional[str] = None
    createdAt: Optional[str] = None
    label_ids: Optional[List[str]] = None
    labelIds: Optional[List[str]] = None


def _error_to_status_code(detail: str) -> int:
    if detail in {
        fi18n("ui.backend.text.profit_loss_ledger_not_found"),
        fi18n("ui.backend.text.profit_loss_record_not_found"),
        fi18n("ui.backend.text.profit_loss_label_not_found"),
    }:
        return 404
    if detail in {
        fi18n("ui.backend.text.profit_loss_ledger_alias_exists"),
        fi18n("ui.backend.text.profit_loss_label_name_exists"),
    }:
        return 409
    return 400


router = APIRouter()


@router.get("/account/profit-loss-ledgers")
def list_profit_loss_ledgers_api(
    ledger_id: Optional[str] = None,
    view: str = PROFIT_LOSS_LEDGER_VIEW_LEDGER,
    page: int = 1,
    page_size: int = PROFIT_LOSS_LEDGER_RECORDS_PAGE_SIZE_DEFAULT,
    search: str = "",
    search_label_keys: Optional[str] = None,
    label_keys: Optional[str] = None,
    target_record_id: Optional[str] = None,
):
    return list_ledgers(
        active_ledger_id=ledger_id,
        view=view,
        page=page,
        page_size=page_size,
        search=search,
        search_label_keys=search_label_keys,
        label_keys=label_keys,
        target_record_id=target_record_id,
    )


@router.get("/account/profit-loss-ledgers/export")
def export_profit_loss_ledgers_api(
    ledger_id: Optional[str] = None,
    scope: str = "all",
):
    try:
        return export_ledgers(ledger_id=ledger_id, scope=scope)
    except ValueError as exc:
        detail = str(exc)
        raise HTTPException(status_code=_error_to_status_code(detail), detail=detail) from exc


@router.post("/account/profit-loss-ledgers")
def create_profit_loss_ledger_api(payload: ProfitLossLedgerCreateRequest):
    initial_capital = payload.initial_capital
    if initial_capital is None:
        initial_capital = payload.initialCapital

    try:
        return create_ledger(
            payload.alias,
            initial_capital=initial_capital,
        )
    except ValueError as exc:
        detail = str(exc)
        raise HTTPException(status_code=_error_to_status_code(detail), detail=detail) from exc


@router.patch("/account/profit-loss-ledgers/{ledger_id}")
def update_profit_loss_ledger_api(ledger_id: str, payload: ProfitLossLedgerUpdateRequest):
    initial_capital = payload.initial_capital
    if initial_capital is None:
        initial_capital = payload.initialCapital
    include_in_all_stats = payload.include_in_all_stats
    if include_in_all_stats is None:
        include_in_all_stats = payload.includeInAllStats

    if payload.alias is None and initial_capital is None and include_in_all_stats is None:
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.update_fields_missing"))

    try:
        return update_ledger(
            ledger_id,
            alias=payload.alias,
            initial_capital=initial_capital,
            include_in_all_stats=include_in_all_stats,
        )
    except ValueError as exc:
        detail = str(exc)
        raise HTTPException(status_code=_error_to_status_code(detail), detail=detail) from exc


@router.delete("/account/profit-loss-ledgers/{ledger_id}")
def delete_profit_loss_ledger_api(ledger_id: str):
    try:
        return delete_ledger(ledger_id)
    except ValueError as exc:
        detail = str(exc)
        raise HTTPException(status_code=_error_to_status_code(detail), detail=detail) from exc


@router.post("/account/profit-loss-ledgers/{ledger_id}/records")
def create_profit_loss_ledger_record_api(
    ledger_id: str,
    payload: ProfitLossLedgerRecordCreateRequest,
):
    realized_pnl = payload.realized_pnl
    if realized_pnl is None:
        realized_pnl = payload.realizedPnl
    if realized_pnl is None:
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.profit_loss_realized_pnl_missing"))
    label_ids = payload.label_ids
    if label_ids is None:
        label_ids = payload.labelIds

    try:
        return add_record(
            ledger_id,
            alias=payload.alias,
            realized_pnl=realized_pnl,
            label_ids=label_ids,
        )
    except ValueError as exc:
        detail = str(exc)
        raise HTTPException(status_code=_error_to_status_code(detail), detail=detail) from exc


@router.post("/account/profit-loss-ledgers/{ledger_id}/labels")
def create_profit_loss_ledger_label_api(
    ledger_id: str,
    payload: ProfitLossLedgerLabelCreateRequest,
):
    try:
        return add_label(
            ledger_id,
            name=payload.name,
            color=payload.color,
        )
    except ValueError as exc:
        detail = str(exc)
        raise HTTPException(status_code=_error_to_status_code(detail), detail=detail) from exc


@router.delete("/account/profit-loss-ledgers/{ledger_id}/labels/{label_id}")
def delete_profit_loss_ledger_label_api(ledger_id: str, label_id: str):
    try:
        return delete_label(ledger_id, label_id)
    except ValueError as exc:
        detail = str(exc)
        raise HTTPException(status_code=_error_to_status_code(detail), detail=detail) from exc


@router.patch("/account/profit-loss-ledgers/{ledger_id}/records/{record_id}")
def update_profit_loss_ledger_record_api(
    ledger_id: str,
    record_id: str,
    payload: ProfitLossLedgerRecordUpdateRequest,
):
    realized_pnl = payload.realized_pnl
    if realized_pnl is None:
        realized_pnl = payload.realizedPnl

    created_at = payload.created_at
    if created_at is None:
        created_at = payload.createdAt

    label_ids = payload.label_ids
    if label_ids is None:
        label_ids = payload.labelIds

    if payload.alias is None and realized_pnl is None and created_at is None and label_ids is None:
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.update_fields_missing"))

    try:
        return update_record(
            ledger_id,
            record_id,
            alias=payload.alias,
            realized_pnl=realized_pnl,
            created_at=created_at,
            label_ids=label_ids,
        )
    except ValueError as exc:
        detail = str(exc)
        raise HTTPException(status_code=_error_to_status_code(detail), detail=detail) from exc


@router.delete("/account/profit-loss-ledgers/{ledger_id}/records/{record_id}")
def delete_profit_loss_ledger_record_api(ledger_id: str, record_id: str):
    try:
        return delete_record(ledger_id, record_id)
    except ValueError as exc:
        detail = str(exc)
        raise HTTPException(status_code=_error_to_status_code(detail), detail=detail) from exc
