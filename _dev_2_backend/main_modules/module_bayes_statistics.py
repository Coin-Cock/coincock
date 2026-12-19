"""Bayesian models, pooled samples and complete-trade aggregation."""

from main_app.log_text import log_message
import hashlib
import math
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, localcontext
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

from fastapi import HTTPException

from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules import trading_archive_store as archive
from main_modules.module_history_direction_codes import (
    DIRECTION_BUY,
    DIRECTION_BUY_NO,
    DIRECTION_BUY_YES,
    DIRECTION_CLOSE_LONG,
    DIRECTION_CLOSE_SHORT,
    DIRECTION_OPEN_LONG,
    DIRECTION_OPEN_SHORT,
    DIRECTION_SELL,
    DIRECTION_SELL_NO,
    DIRECTION_SELL_YES,
)


BAYES_STATISTICS_VERSION = 1

CATEGORY_CRYPTO_SPOT = "CryptoSpot"
CATEGORY_CRYPTO_PERP = "CryptoPerp"
CATEGORY_PRED_MKT = "PredMkt"

MARKET_TYPE_FUTURES = "FUTURES"
MARKET_TYPE_SPOT = "SPOT"
MARKET_TYPE_PM = "PM"

CLOSE_LOOP_LONG = "LONG"
CLOSE_LOOP_SHORT = "SHORT"
CLOSE_LOOP_BUY_SELL = "BUY_SELL"

ENTRY = "entry"
EXIT = "exit"
PNL_SPOT_LIKE = "spot_like"
PNL_SHORT = "short"

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 500
NICKNAME_MAX_LENGTH = 32

_state_lock = archive.LOCK


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_decimal(value: Any) -> Decimal:
    try:
        decimal_value = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, AttributeError):
        return Decimal("0")
    if not decimal_value.is_finite():
        return Decimal("0")
    return decimal_value


def _format_decimal(value: Any) -> str:
    decimal_value = _to_decimal(value)
    if decimal_value == 0:
        return "0"
    normalized = decimal_value.normalize()
    text = format(normalized, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _decimal_to_float(value: Any) -> float:
    try:
        number = float(_to_decimal(value))
    except Exception:
        return 0.0
    return number if math.isfinite(number) else 0.0


def _sequence_sort_value(value: Any, fallback: int) -> Tuple[int, int]:
    try:
        number = int(Decimal(str(value).strip()))
    except (InvalidOperation, ValueError, AttributeError):
        number = fallback
    return number, fallback


def _normalize_market_type(value: Any) -> str:
    text = str(value or "").strip().upper()
    if text in {MARKET_TYPE_FUTURES, "PERP", "PERPETUAL", "CRYPTO_PERP", "CRYPTOPERP"}:
        return MARKET_TYPE_FUTURES
    if text in {MARKET_TYPE_SPOT, "CRYPTO_SPOT", "CRYPTOSPOT"}:
        return MARKET_TYPE_SPOT
    if text in {MARKET_TYPE_PM, "PRED_MKT", "PREDMKT", "PREDICTION"}:
        return MARKET_TYPE_PM
    return ""


def _category_market_type(category: Any) -> str:
    text = str(category or "").strip()
    if text == CATEGORY_CRYPTO_PERP:
        return MARKET_TYPE_FUTURES
    if text == CATEGORY_CRYPTO_SPOT:
        return MARKET_TYPE_SPOT
    if text == CATEGORY_PRED_MKT:
        return MARKET_TYPE_PM
    return ""


def _normalize_crypto_instrument(value: Any, separator: str) -> str:
    text = str(value or "").strip().upper()
    if not text:
        return ""
    for current_separator in ("/", "-", "_"):
        if current_separator in text:
            left, right = text.split(current_separator, 1)
            base = left.strip()
            quote = right.split(current_separator, 1)[0].split(":", 1)[0].strip()
            return f"{base}{separator}{quote}" if base and quote else ""
    for quote in ("USDT", "USDC", "USD"):
        if text.endswith(quote) and len(text) > len(quote):
            return f"{text[:-len(quote)].strip()}{separator}{quote}"
    return text


def _normalize_sample_instrument(market_type: Any, value: Any) -> str:
    normalized_market_type = _normalize_market_type(market_type)
    if normalized_market_type == MARKET_TYPE_SPOT:
        return _normalize_crypto_instrument(value, "/")
    if normalized_market_type == MARKET_TYPE_FUTURES:
        return _normalize_crypto_instrument(value, "-")
    if normalized_market_type == MARKET_TYPE_PM:
        return str(value or "").strip()
    return ""


def _normalize_close_loop_type(market_type: Any, value: Any) -> str:
    normalized_market_type = _normalize_market_type(market_type)
    text = str(value or "").strip()
    text_upper = text.upper()
    if normalized_market_type == MARKET_TYPE_SPOT:
        return CLOSE_LOOP_BUY_SELL
    if normalized_market_type == MARKET_TYPE_PM:
        return CLOSE_LOOP_BUY_SELL
    if normalized_market_type == MARKET_TYPE_FUTURES:
        if text_upper == CLOSE_LOOP_LONG:
            return CLOSE_LOOP_LONG
        if text_upper == CLOSE_LOOP_SHORT:
            return CLOSE_LOOP_SHORT
    return ""


def _range_key(item: Dict[str, Any]) -> str:
    return "|".join(
        [
            str(item.get("market_type") or ""),
            str(item.get("instrument_key") or ""),
            str(item.get("close_loop_type") or ""),
        ]
    )


def _normalize_sample_range(raw: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(raw, dict):
        return None
    market_type = _normalize_market_type(raw.get("market_type"))
    instrument = _normalize_sample_instrument(
        market_type,
        raw.get("instrument") or raw.get("instrument_key"),
    )
    close_loop_type = _normalize_close_loop_type(market_type, raw.get("close_loop_type"))
    if not market_type or not instrument or not close_loop_type:
        return None
    return {
        "market_type": market_type,
        "instrument": instrument,
        "instrument_key": instrument,
        "close_loop_type": close_loop_type,
    }


def _normalize_sample_ranges(raw_ranges: Any) -> List[Dict[str, Any]]:
    seen: Set[str] = set()
    result: List[Dict[str, Any]] = []
    for raw_item in raw_ranges if isinstance(raw_ranges, list) else []:
        item = _normalize_sample_range(raw_item)
        if not item:
            continue
        key = _range_key(item)
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


def _normalize_non_negative_int(value: Any) -> int:
    try:
        number = int(Decimal(str(value).strip()))
    except (InvalidOperation, ValueError, AttributeError):
        return 0
    return max(0, number)


def _normalize_win_rate(value: Any) -> float:
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError, AttributeError):
        return 0.0
    if not math.isfinite(number):
        return 0.0
    return min(100.0, max(0.0, number))


def _normalize_sample_id_list(value: Any, valid_ids: Optional[Set[str]] = None) -> List[str]:
    seen: Set[str] = set()
    result: List[str] = []
    for raw_item in value if isinstance(value, list) else []:
        sample_id = str(raw_item or "").strip()
        if not sample_id or sample_id in seen:
            continue
        if valid_ids is not None and sample_id not in valid_ids:
            continue
        seen.add(sample_id)
        result.append(sample_id)
    return result


def _normalize_model(raw: Any, valid_sample_ids: Optional[Set[str]] = None) -> Optional[Dict[str, Any]]:
    if not isinstance(raw, dict):
        return None
    model_id = str(raw.get("id") or "").strip()
    if not model_id:
        return None
    nickname = str(raw.get("nickname") or "").strip()[:NICKNAME_MAX_LENGTH]
    if not nickname:
        nickname = model_id
    return {
        "id": model_id,
        "nickname": nickname,
        "note": str(raw.get("note") or ""),
        "sample_ranges": _normalize_sample_ranges(raw.get("sample_ranges")),
        "prior_sample_size": _normalize_non_negative_int(raw.get("prior_sample_size")),
        "prior_win_rate": _normalize_win_rate(raw.get("prior_win_rate")),
        "active": bool(raw.get("active")),
        "sample_ids": _normalize_sample_id_list(raw.get("sample_ids"), valid_sample_ids),
        "created_at": str(raw.get("created_at") or ""),
        "updated_at": str(raw.get("updated_at") or ""),
    }


def _normalize_sample(raw: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(raw, dict):
        return None
    sample_id = str(raw.get("id") or "").strip()
    if not sample_id:
        return None
    market_type = _normalize_market_type(raw.get("market_type"))
    instrument = _normalize_sample_instrument(
        market_type,
        raw.get("instrument") or raw.get("instrument_key"),
    )
    close_loop_type = _normalize_close_loop_type(market_type, raw.get("close_loop_type"))
    if not market_type or not instrument or not close_loop_type:
        return None
    realized_pnl = _format_decimal(raw.get("realized_pnl"))
    fee_total = _format_decimal(raw.get("fee_total"))
    gross_pnl = _format_decimal(raw.get("gross_pnl"))
    end_time = str(raw.get("end_time") or "")
    return {
        "id": sample_id,
        "category": str(raw.get("category") or ""),
        "market_type": market_type,
        "instrument": instrument,
        "instrument_key": instrument,
        "close_loop_type": close_loop_type,
        "realized_pnl": realized_pnl,
        "realized_pnl_value": _decimal_to_float(realized_pnl),
        "gross_pnl": gross_pnl,
        "gross_pnl_value": _decimal_to_float(gross_pnl),
        "fee_total": fee_total,
        "fee_total_value": _decimal_to_float(fee_total),
        "start_time": str(raw.get("start_time") or ""),
        "end_time": end_time,
        "source_refs": [dict(item) for item in raw.get("source_refs", []) if isinstance(item, dict)]
        if isinstance(raw.get("source_refs"), list)
        else [],
        "created_at": end_time,
    }


def _normalize_payload(payload: Any) -> Dict[str, Any]:
    raw_payload = payload if isinstance(payload, dict) else {}
    raw_samples = raw_payload.get("samples")
    samples = []
    for raw_sample in raw_samples if isinstance(raw_samples, list) else []:
        sample = _normalize_sample(raw_sample)
        if sample:
            samples.append(sample)
    valid_sample_ids = {sample["id"] for sample in samples}
    models = []
    for raw_model in raw_payload.get("models", []) if isinstance(raw_payload.get("models"), list) else []:
        model = _normalize_model(raw_model, valid_sample_ids)
        if model:
            models.append(model)
    valid_model_ids = {model["id"] for model in models}
    model_order = []
    seen_model_ids: Set[str] = set()
    for raw_id in raw_payload.get("model_order", []) if isinstance(raw_payload.get("model_order"), list) else []:
        model_id = str(raw_id or "").strip()
        if model_id in valid_model_ids and model_id not in seen_model_ids:
            seen_model_ids.add(model_id)
            model_order.append(model_id)
    for model in models:
        if model["id"] not in seen_model_ids:
            model_order.append(model["id"])
            seen_model_ids.add(model["id"])
    return {
        "version": BAYES_STATISTICS_VERSION,
        "models": models,
        "model_order": model_order,
        "samples": samples,
        "updated_at": str(raw_payload.get("updated_at") or ""),
    }


def _read_payload_unlocked() -> Dict[str, Any]:
    with archive.transaction():
        payload = archive.get("bayes_settings", "settings") or {}
        payload["models"] = archive.rows("bayes_models")
        payload["samples"] = [
            sample for group in archive.partitions("bayes_samples")
            for sample in archive.rows("bayes_samples", group)
        ]
        return _normalize_payload(payload)


def _write_payload_unlocked(payload: Dict[str, Any]) -> None:
    normalized = _normalize_payload(payload)
    normalized.pop("samples")
    models = normalized.pop("models")
    with archive.transaction():
        archive.put("bayes_settings", "settings", normalized)
        archive.replace("bayes_models", ((model["id"], model) for model in models))


def history_match_keys(record):
    return {
        "\x1f".join(("bayes", event["market_type"], event["instrument"]))
        for event in _iter_fill_events([record])
    }


def _source_key(history_record_id: str, fill_sequence: str) -> str:
    return f"{history_record_id}#{fill_sequence}"


def _is_grid_history_record(record: Dict[str, Any]) -> bool:
    return (
        str(record.get("source_kind") or "").strip().upper() == "GRID_PLAN"
        or str(record.get("task_type") or "").strip().lower() in {"plan_both_grid01", "plan_both_grid02"}
    )


def _time_sort_value(value: Any, fallback: int) -> Tuple[int, float, int]:
    text = str(value or "").strip()
    if not text:
        return 1, 0.0, fallback
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except Exception:
        return 1, 0.0, fallback
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return 0, parsed.astimezone(timezone.utc).timestamp(), fallback


def _direction_role(category: str, direction: str) -> Optional[Tuple[str, str, str, str]]:
    if category == CATEGORY_CRYPTO_SPOT:
        if direction == DIRECTION_BUY:
            return ENTRY, "spot", PNL_SPOT_LIKE, CLOSE_LOOP_BUY_SELL
        if direction == DIRECTION_SELL:
            return EXIT, "spot", PNL_SPOT_LIKE, CLOSE_LOOP_BUY_SELL
        return None

    if category == CATEGORY_CRYPTO_PERP:
        if direction == DIRECTION_OPEN_LONG:
            return ENTRY, "perp_long", PNL_SPOT_LIKE, CLOSE_LOOP_LONG
        if direction == DIRECTION_CLOSE_LONG:
            return EXIT, "perp_long", PNL_SPOT_LIKE, CLOSE_LOOP_LONG
        if direction == DIRECTION_OPEN_SHORT:
            return ENTRY, "perp_short", PNL_SHORT, CLOSE_LOOP_SHORT
        if direction == DIRECTION_CLOSE_SHORT:
            return EXIT, "perp_short", PNL_SHORT, CLOSE_LOOP_SHORT
        return None

    if category == CATEGORY_PRED_MKT:
        if direction == DIRECTION_BUY_YES:
            return ENTRY, "pred_yes", PNL_SPOT_LIKE, CLOSE_LOOP_BUY_SELL
        if direction == DIRECTION_SELL_YES:
            return EXIT, "pred_yes", PNL_SPOT_LIKE, CLOSE_LOOP_BUY_SELL
        if direction == DIRECTION_BUY_NO:
            return ENTRY, "pred_no", PNL_SPOT_LIKE, CLOSE_LOOP_BUY_SELL
        if direction == DIRECTION_SELL_NO:
            return EXIT, "pred_no", PNL_SPOT_LIKE, CLOSE_LOOP_BUY_SELL
    return None


def _iter_fill_events(history_records: Iterable[Dict[str, Any]]) -> Iterable[Dict[str, Any]]:
    events: List[Dict[str, Any]] = []
    for record_index, record in enumerate(history_records):
        if not isinstance(record, dict):
            continue
        if _is_grid_history_record(record):
            continue
        source_record_id = str(record.get("id") or "").strip()
        category = str(record.get("category") or "").strip()
        market_type = _category_market_type(category)
        instrument = _normalize_sample_instrument(market_type, record.get("instrument"))
        fills = record.get("fills")
        if not source_record_id or not category or not market_type or not instrument or not isinstance(fills, list):
            continue
        sortable_fills = [
            (fill_index, fill)
            for fill_index, fill in enumerate(fills)
            if isinstance(fill, dict)
        ]
        sortable_fills.sort(key=lambda item: _sequence_sort_value(item[1].get("sequence"), item[0]))

        for fill_index, fill in sortable_fills:
            sequence = str(fill.get("sequence") or fill_index + 1).strip()
            direction = str(fill.get("direction") or record.get("direction") or "").strip()
            qty = _to_decimal(fill.get("qty"))
            avg_price = _to_decimal(fill.get("avg_price"))
            if qty <= 0 or avg_price <= 0:
                continue
            role = _direction_role(category, direction)
            if role is None:
                continue
            record_time = str(record.get("record_time") or "")
            events.append(
                {
                    "time_sort_value": _time_sort_value(record_time, record_index),
                    "fill_sort_value": _sequence_sort_value(fill.get("sequence"), fill_index),
                    "record_index": record_index,
                    "source_history_record_id": source_record_id,
                    "fill_sequence": sequence,
                    "source_key": _source_key(source_record_id, sequence),
                    "category": category,
                    "market_type": market_type,
                    "instrument": instrument,
                    "record_time": record_time,
                    "direction": direction,
                    "qty": qty,
                    "avg_price": avg_price,
                    "estimated_fee": _to_decimal(fill.get("estimated_fee")),
                    "side": role[0],
                    "position_key": role[1],
                    "pnl_mode": role[2],
                    "close_loop_type": role[3],
                }
            )
    events.sort(
        key=lambda item: (
            item.get("time_sort_value", (1, 0.0, 0)),
            item.get("record_index", 0),
            item.get("fill_sort_value", (0, 0)),
        )
    )
    for event in events:
        event.pop("time_sort_value", None)
        event.pop("fill_sort_value", None)
        yield event


def _apply_entry(pool: Dict[str, Any], event: Dict[str, Any]) -> None:
    qty = event["qty"]
    avg_price = event["avg_price"]
    pool["qty"] += qty
    pool["cost"] += qty * avg_price
    pool["fee_total"] += event["estimated_fee"]
    pool["source_keys"].append(str(event.get("source_key") or ""))
    pool["source_refs"].append(
        {
            "history_record_id": str(event.get("source_history_record_id") or ""),
            "fill_sequence": str(event.get("fill_sequence") or ""),
            "role": ENTRY,
            "qty": _format_decimal(qty),
            "matched_qty": _format_decimal(qty),
            "avg_price": _format_decimal(avg_price),
            "fee": _format_decimal(event["estimated_fee"]),
        }
    )


def _consume_exit(pool: Dict[str, Any], event: Dict[str, Any]) -> bool:
    current_qty = pool["qty"]
    if current_qty <= 0:
        return False
    exit_qty = event["qty"]
    matched_qty = exit_qty if exit_qty <= current_qty else current_qty
    if matched_qty <= 0:
        return False
    if matched_qty == current_qty:
        matched_cost = pool["cost"]
    else:
        with localcontext() as context:
            context.prec = 50
            matched_cost = pool["cost"] * matched_qty / current_qty
    exit_value = event["avg_price"] * matched_qty
    if event.get("pnl_mode") == PNL_SHORT:
        realized_pnl = matched_cost - exit_value
    else:
        realized_pnl = exit_value - matched_cost
    fee_fraction = matched_qty / exit_qty if exit_qty > 0 else Decimal("0")
    fee_included = event["estimated_fee"] * fee_fraction

    pool["qty"] = current_qty - matched_qty
    pool["cost"] = Decimal("0") if pool["qty"] <= 0 else pool["cost"] - matched_cost
    pool["gross_pnl"] += realized_pnl
    pool["fee_total"] += fee_included
    pool["source_keys"].append(str(event.get("source_key") or ""))
    pool["source_refs"].append(
        {
            "history_record_id": str(event.get("source_history_record_id") or ""),
            "fill_sequence": str(event.get("fill_sequence") or ""),
            "role": EXIT,
            "qty": _format_decimal(exit_qty),
            "matched_qty": _format_decimal(matched_qty),
            "avg_price": _format_decimal(event["avg_price"]),
            "fee": _format_decimal(fee_included),
        }
    )
    pool["end_time"] = str(event.get("record_time") or "")
    return True


def _create_pool(event: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "category": str(event.get("category") or ""),
        "market_type": str(event.get("market_type") or ""),
        "instrument": str(event.get("instrument") or ""),
        "instrument_key": str(event.get("instrument") or ""),
        "close_loop_type": str(event.get("close_loop_type") or ""),
        "pnl_mode": str(event.get("pnl_mode") or ""),
        "qty": Decimal("0"),
        "cost": Decimal("0"),
        "gross_pnl": Decimal("0"),
        "fee_total": Decimal("0"),
        "start_time": str(event.get("record_time") or ""),
        "end_time": "",
        "source_refs": [],
        "source_keys": [],
    }


def _sample_id_from_pool(pool: Dict[str, Any]) -> str:
    source_keys = [str(item or "") for item in pool.get("source_keys", []) if str(item or "")]
    basis = "|".join(
        [
            str(pool.get("category") or ""),
            str(pool.get("instrument_key") or ""),
            str(pool.get("close_loop_type") or ""),
            *source_keys,
        ]
    )
    digest = hashlib.sha1(basis.encode("utf-8")).hexdigest()[:18]
    return f"bayes_sample_{digest}"


def _sample_from_pool(pool: Dict[str, Any]) -> Dict[str, Any]:
    gross_pnl = _to_decimal(pool.get("gross_pnl"))
    fee_total = _to_decimal(pool.get("fee_total"))
    realized_pnl = gross_pnl - fee_total
    end_time = str(pool.get("end_time") or "")
    return {
        "id": _sample_id_from_pool(pool),
        "category": str(pool.get("category") or ""),
        "market_type": str(pool.get("market_type") or ""),
        "instrument": str(pool.get("instrument") or ""),
        "instrument_key": str(pool.get("instrument_key") or ""),
        "close_loop_type": str(pool.get("close_loop_type") or ""),
        "gross_pnl": _format_decimal(gross_pnl),
        "gross_pnl_value": _decimal_to_float(gross_pnl),
        "fee_total": _format_decimal(fee_total),
        "fee_total_value": _decimal_to_float(fee_total),
        "realized_pnl": _format_decimal(realized_pnl),
        "realized_pnl_value": _decimal_to_float(realized_pnl),
        "start_time": str(pool.get("start_time") or ""),
        "end_time": end_time,
        "source_refs": [dict(item) for item in pool.get("source_refs", []) if isinstance(item, dict)],
        "created_at": end_time,
    }


def build_samples_from_history_records(history_records: Any) -> List[Dict[str, Any]]:
    source_records = [
        item
        for item in (history_records if isinstance(history_records, list) else [])
        if isinstance(item, dict)
    ]
    pools: Dict[Tuple[str, str, str, str], Dict[str, Any]] = {}
    samples: List[Dict[str, Any]] = []

    for event in _iter_fill_events(source_records):
        pool_key = (
            str(event.get("category") or ""),
            str(event.get("instrument") or ""),
            str(event.get("position_key") or ""),
            str(event.get("close_loop_type") or ""),
        )
        if event.get("side") == ENTRY:
            pool = pools.get(pool_key)
            if pool is None:
                pool = _create_pool(event)
                pools[pool_key] = pool
            _apply_entry(pool, event)
            continue

        pool = pools.get(pool_key)
        if pool is None:
            continue
        if not _consume_exit(pool, event):
            continue
        if pool["qty"] <= 0:
            samples.append(_sample_from_pool(pool))
            pools.pop(pool_key, None)

    samples.sort(key=lambda item: (str(item.get("end_time") or ""), str(item.get("id") or "")), reverse=True)
    seen_ids: Set[str] = set()
    result: List[Dict[str, Any]] = []
    for sample in samples:
        sample_id = str(sample.get("id") or "")
        if not sample_id or sample_id in seen_ids:
            continue
        seen_ids.add(sample_id)
        result.append(sample)
    return result


def _sample_matches_range(sample: Dict[str, Any], sample_range: Dict[str, Any]) -> bool:
    return (
        str(sample.get("market_type") or "") == str(sample_range.get("market_type") or "")
        and str(sample.get("instrument_key") or "") == str(sample_range.get("instrument_key") or "")
        and str(sample.get("close_loop_type") or "") == str(sample_range.get("close_loop_type") or "")
    )


def _sample_matches_model(sample: Dict[str, Any], model: Dict[str, Any]) -> bool:
    return any(
        _sample_matches_range(sample, sample_range)
        for sample_range in model.get("sample_ranges", [])
        if isinstance(sample_range, dict)
    )


def apply_history_deletion(
    deleted_records: List[Dict[str, Any]], *, confirm_references: bool, persist_history: Callable[[], None],
) -> None:
    groups = {group for record in deleted_records for group in history_match_keys(record)}
    deleted_ids = {record["id"] for record in deleted_records}
    with archive.transaction():
        if groups and not confirm_references:
            affected_samples = {
                sample["id"] for group in groups for sample in archive.rows("bayes_samples", group)
                if any(ref.get("history_record_id") in deleted_ids for ref in sample["source_refs"])
            }
            referenced_by = [
                {"id": model["id"], "nickname": model["nickname"]}
                for model in archive.rows("bayes_models") if affected_samples.intersection(model["sample_ids"])
            ]
            if referenced_by:
                raise HTTPException(status_code=409, detail={
                    "code": "history_record_referenced", "models": referenced_by,
                })
        persist_history()
        if groups:
            record_history_samples(groups)


def _model_stats(model: Dict[str, Any], sample_by_id: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    sample_ids = _normalize_sample_id_list(model.get("sample_ids"), set(sample_by_id.keys()))
    actual_sample_count = len(sample_ids)
    wins = sum(1 for sample_id in sample_ids if _to_decimal(sample_by_id[sample_id].get("realized_pnl")) > 0)
    prior_sample_size = _normalize_non_negative_int(model.get("prior_sample_size"))
    prior_win_rate = _normalize_win_rate(model.get("prior_win_rate"))
    prior_wins = Decimal(str(prior_sample_size)) * Decimal(str(prior_win_rate)) / Decimal("100")
    current_sample_count = prior_sample_size + actual_sample_count
    if current_sample_count <= 0:
        current_win_rate = Decimal("0")
    else:
        current_win_rate = (prior_wins + Decimal(str(wins))) * Decimal("100") / Decimal(str(current_sample_count))
    actual_win_rate = (
        Decimal(str(wins)) * Decimal("100") / Decimal(str(actual_sample_count))
        if actual_sample_count > 0
        else Decimal("0")
    )
    return {
        "actual_sample_count": actual_sample_count,
        "win_count": wins,
        "actual_win_rate": _decimal_to_float(actual_win_rate),
        "current_sample_count": current_sample_count,
        "current_win_rate": _decimal_to_float(current_win_rate),
    }


def _response_sample(sample: Dict[str, Any], referenced_by: Optional[List[str]] = None) -> Dict[str, Any]:
    item = dict(sample)
    item["realized_pnl_value"] = _decimal_to_float(item.get("realized_pnl"))
    item["gross_pnl_value"] = _decimal_to_float(item.get("gross_pnl"))
    item["fee_total_value"] = _decimal_to_float(item.get("fee_total"))
    item["referenced_by"] = list(referenced_by or [])
    return item


def _response_model(model: Dict[str, Any], sample_by_id: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    sample_ids = _normalize_sample_id_list(model.get("sample_ids"), set(sample_by_id.keys()))
    model_samples = [_response_sample(sample_by_id[sample_id]) for sample_id in sample_ids if sample_id in sample_by_id]
    model_samples.sort(key=lambda item: (str(item.get("end_time") or ""), str(item.get("id") or "")), reverse=True)
    item = dict(model)
    item["sample_ids"] = sample_ids
    item["samples"] = model_samples
    item["stats"] = _model_stats(item, sample_by_id)
    return item


def _build_response_unlocked(payload: Dict[str, Any], page: Any = 1, page_size: Any = DEFAULT_PAGE_SIZE) -> Dict[str, Any]:
    normalized_page = _normalize_page(page)
    normalized_page_size = _normalize_page_size(page_size)
    sample_by_id = {
        sample["id"]: sample
        for sample in payload.get("samples", [])
        if isinstance(sample, dict) and str(sample.get("id") or "")
    }
    model_by_id = {
        model["id"]: model
        for model in payload.get("models", [])
        if isinstance(model, dict) and str(model.get("id") or "")
    }
    ordered_model_ids = [
        model_id
        for model_id in payload.get("model_order", [])
        if model_id in model_by_id
    ] + [
        model_id
        for model_id in model_by_id
        if model_id not in set(payload.get("model_order", []))
    ]
    samples = [
        sample
        for sample in payload.get("samples", [])
        if isinstance(sample, dict) and sample.get("id") in sample_by_id
    ]
    samples.sort(key=lambda item: (str(item.get("end_time") or ""), str(item.get("id") or "")), reverse=True)
    total = len(samples)
    total_pages = max(1, math.ceil(total / normalized_page_size))
    normalized_page = min(normalized_page, total_pages)
    start = (normalized_page - 1) * normalized_page_size
    end = start + normalized_page_size
    page_samples = samples[start:end]
    sample_references: Dict[str, List[str]] = {sample["id"]: [] for sample in page_samples}
    for model_id in ordered_model_ids:
        model = model_by_id[model_id]
        for sample_id in model.get("sample_ids", []):
            if sample_id in sample_references:
                sample_references[sample_id].append(str(model.get("nickname") or model_id))
    return {
        "models": [_response_model(model_by_id[model_id], sample_by_id) for model_id in ordered_model_ids],
        "model_order": ordered_model_ids,
        "samples": [_response_sample(sample, sample_references[sample["id"]]) for sample in page_samples],
        "pagination": {
            "page": normalized_page,
            "page_size": normalized_page_size,
            "total": total,
            "total_pages": total_pages,
        },
        "updated_at": str(payload.get("updated_at") or ""),
    }


def _normalize_page(page: Any) -> int:
    try:
        parsed = int(page)
    except Exception:
        parsed = 1
    return max(1, parsed)


def _normalize_page_size(page_size: Any) -> int:
    try:
        parsed = int(page_size)
    except Exception:
        parsed = DEFAULT_PAGE_SIZE
    return min(MAX_PAGE_SIZE, max(1, parsed))


def bootstrap() -> Dict[str, Any]:
    return {"new_sample_count": 0, "sample_count": archive.count("bayes_samples")}


def record_history_samples(groups: set[str]) -> Dict[str, Any]:
    with archive.transaction():
        added = []
        removed = set()
        changed = False
        for group in sorted(groups):
            previous_ids = {sample["id"] for sample in archive.rows("bayes_samples", group)}
            samples = build_samples_from_history_records(archive.matching_history([group]))
            next_ids = {sample["id"] for sample in samples}
            added.extend(sample for sample in samples if sample["id"] not in previous_ids)
            removed.update(previous_ids - next_ids)
            changed |= archive.replace("bayes_samples", ((sample["id"], sample) for sample in samples), group)
        if added or removed:
            added.sort(key=lambda item: (item["end_time"], item["id"]), reverse=True)
            now = _now_iso()
            for model in archive.rows("bayes_models"):
                previous_ids = model["sample_ids"]
                sample_ids = [sample_id for sample_id in previous_ids if sample_id not in removed]
                if model.get("active"):
                    seen = set(sample_ids)
                    sample_ids.extend(sample["id"] for sample in added if (
                        sample["id"] not in seen and _sample_matches_model(sample, model)
                    ))
                if sample_ids != previous_ids:
                    model.update(sample_ids=sample_ids, updated_at=now)
                    archive.put("bayes_models", model["id"], model)
        if changed:
            settings = archive.get("bayes_settings", "settings") or {}
            settings["updated_at"] = _now_iso()
            archive.put("bayes_settings", "settings", settings)
        result = {"new_sample_count": len(added), "sample_count": archive.count("bayes_samples")}
    if result.get("new_sample_count", 0) > 0:
        archive.after_commit(lambda: dlog(
            "BAYES",
            log_message(
                'main_modules_module_bayes_statistics.record_history_samples_01',
                f"{result['new_sample_count']}",
                f"{result['sample_count']}",
            ),
        ))
    return result


def build_page_response(page: Any = 1, page_size: Any = DEFAULT_PAGE_SIZE) -> Dict[str, Any]:
    with _state_lock:
        payload = _read_payload_unlocked()
        return _build_response_unlocked(payload, page=page, page_size=page_size)


def locate_sample_position(sample_id: Any, page_size: Any = DEFAULT_PAGE_SIZE) -> Dict[str, Any]:
    normalized_sample_id = str(sample_id or "").strip()
    normalized_page_size = _normalize_page_size(page_size)
    if not normalized_sample_id:
        raise HTTPException(status_code=404, detail=fi18n("ui.backend.text.bayes_sample_not_found"))
    with _state_lock:
        payload = _read_payload_unlocked()
        samples = [
            sample
            for sample in payload.get("samples", [])
            if isinstance(sample, dict) and str(sample.get("id") or "")
        ]
    samples.sort(key=lambda item: (str(item.get("end_time") or ""), str(item.get("id") or "")), reverse=True)
    for index, sample in enumerate(samples):
        if str(sample.get("id") or "") != normalized_sample_id:
            continue
        return {
            "sample_id": normalized_sample_id,
            "page": index // normalized_page_size + 1,
            "index": index,
            "page_size": normalized_page_size,
            "total": len(samples),
        }
    raise HTTPException(status_code=404, detail=fi18n("ui.backend.text.bayes_sample_not_found"))


def _build_model_id(nickname: str) -> str:
    basis = f"{nickname}|{_now_iso()}"
    digest = hashlib.sha1(basis.encode("utf-8")).hexdigest()[:16]
    return f"bayes_model_{digest}"


def _normalize_model_payload(payload: Dict[str, Any], *, existing_model: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    raw_nickname = payload.get("nickname")
    nickname = str(raw_nickname if raw_nickname is not None else existing_model.get("nickname") if existing_model else "").strip()
    if not nickname:
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.bayes_model_nickname_required"))
    if len(nickname) > NICKNAME_MAX_LENGTH:
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.bayes_model_nickname_too_long"))
    raw_ranges = payload.get("sample_ranges")
    if raw_ranges is None and existing_model is not None:
        sample_ranges = deepcopy(existing_model.get("sample_ranges", []))
    else:
        sample_ranges = _normalize_sample_ranges(raw_ranges)
    if raw_ranges is not None and not sample_ranges:
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.bayes_model_sample_ranges_required"))
    prior_sample_size = (
        _normalize_non_negative_int(payload.get("prior_sample_size"))
        if payload.get("prior_sample_size") is not None
        else _normalize_non_negative_int(existing_model.get("prior_sample_size") if existing_model else 0)
    )
    prior_win_rate = (
        _normalize_win_rate(payload.get("prior_win_rate"))
        if payload.get("prior_win_rate") is not None
        else _normalize_win_rate(existing_model.get("prior_win_rate") if existing_model else 0)
    )
    active = bool(payload.get("active")) if payload.get("active") is not None else bool(existing_model.get("active")) if existing_model else False
    return {
        "nickname": nickname,
        "note": str(payload.get("note") if payload.get("note") is not None else existing_model.get("note") if existing_model else ""),
        "sample_ranges": sample_ranges,
        "prior_sample_size": prior_sample_size,
        "prior_win_rate": prior_win_rate,
        "active": active,
    }


def create_model(payload: Dict[str, Any]) -> Dict[str, Any]:
    with _state_lock:
        state_payload = _read_payload_unlocked()
        sample_ids = {
            sample["id"]
            for sample in state_payload.get("samples", [])
            if isinstance(sample, dict) and str(sample.get("id") or "")
        }
        model_payload = _normalize_model_payload(payload or {})
        now_iso = _now_iso()
        model = {
            "id": _build_model_id(model_payload["nickname"]),
            **model_payload,
            "sample_ids": [],
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        state_payload["models"].append(model)
        state_payload["model_order"].append(model["id"])
        state_payload["updated_at"] = now_iso
        state_payload = _normalize_payload(state_payload)
        _write_payload_unlocked(state_payload)
        response = _build_response_unlocked(state_payload)
    dlog("BAYES", log_message(
        'main_modules_module_bayes_statistics.create_model_01',
        f"{model['id']}",
        f"{model['nickname']}",
        f"{model['active']}",
    ))
    return response


def update_model(model_id: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
    normalized_model_id = str(model_id or "").strip()
    with _state_lock:
        state_payload = _read_payload_unlocked()
        models = state_payload.get("models", [])
        target_index = next(
            (index for index, item in enumerate(models) if str(item.get("id") or "") == normalized_model_id),
            -1,
        )
        if target_index < 0:
            raise HTTPException(status_code=404, detail=fi18n("ui.backend.text.bayes_model_not_found"))
        previous_model = models[target_index]
        model_payload = _normalize_model_payload(payload or {}, existing_model=previous_model)
        next_model = {
            **previous_model,
            **model_payload,
            "updated_at": _now_iso(),
        }
        models[target_index] = next_model
        state_payload["models"] = models
        state_payload["updated_at"] = next_model["updated_at"]
        state_payload = _normalize_payload(state_payload)
        _write_payload_unlocked(state_payload)
        response = _build_response_unlocked(state_payload)
    dlog(
        "BAYES",
        log_message(
            'main_modules_module_bayes_statistics.update_model_01',
            f"{normalized_model_id}",
            f"{next_model['nickname']}",
            f"{next_model['active']}",
        ),
    )
    return response


def delete_model(model_id: Any) -> Dict[str, Any]:
    normalized_model_id = str(model_id or "").strip()
    with _state_lock:
        state_payload = _read_payload_unlocked()
        previous_count = len(state_payload.get("models", []))
        deleted_model = next(
            (item for item in state_payload.get("models", []) if str(item.get("id") or "") == normalized_model_id),
            None,
        )
        state_payload["models"] = [
            item
            for item in state_payload.get("models", [])
            if str(item.get("id") or "") != normalized_model_id
        ]
        if len(state_payload["models"]) == previous_count:
            raise HTTPException(status_code=404, detail=fi18n("ui.backend.text.bayes_model_not_found"))
        state_payload["model_order"] = [
            item
            for item in state_payload.get("model_order", [])
            if str(item or "") != normalized_model_id
        ]
        state_payload["updated_at"] = _now_iso()
        state_payload = _normalize_payload(state_payload)
        _write_payload_unlocked(state_payload)
        response = _build_response_unlocked(state_payload)
    dlog(
        "BAYES",
        log_message(
            'main_modules_module_bayes_statistics.delete_model_01',
            f"{normalized_model_id}",
            f"{str((deleted_model or {}).get('nickname') or '')}",
        ),
    )
    return response


def update_model_layout(model_order: Any) -> Dict[str, Any]:
    with _state_lock:
        state_payload = _read_payload_unlocked()
        valid_ids = {
            str(model.get("id") or "")
            for model in state_payload.get("models", [])
            if isinstance(model, dict) and str(model.get("id") or "")
        }
        next_order: List[str] = []
        seen: Set[str] = set()
        for raw_id in model_order if isinstance(model_order, list) else []:
            model_id = str(raw_id or "").strip()
            if model_id in valid_ids and model_id not in seen:
                next_order.append(model_id)
                seen.add(model_id)
        for model_id in valid_ids:
            if model_id not in seen:
                next_order.append(model_id)
        previous_order = list(state_payload.get("model_order", []))
        state_payload["model_order"] = next_order
        state_payload["updated_at"] = _now_iso()
        state_payload = _normalize_payload(state_payload)
        _write_payload_unlocked(state_payload)
        response = _build_response_unlocked(state_payload)
    dlog(
        "BAYES",
        log_message(
            'main_modules_module_bayes_statistics.update_model_layout_01',
            f"{','.join(previous_order)}",
            f"{','.join(next_order)}",
        ),
    )
    return response


def add_model_sample(model_id: Any, sample_id: Any) -> Dict[str, Any]:
    normalized_model_id = str(model_id or "").strip()
    normalized_sample_id = str(sample_id or "").strip()
    with _state_lock:
        state_payload = _read_payload_unlocked()
        sample_ids = {
            sample["id"]
            for sample in state_payload.get("samples", [])
            if isinstance(sample, dict) and str(sample.get("id") or "")
        }
        if normalized_sample_id not in sample_ids:
            raise HTTPException(status_code=404, detail=fi18n("ui.backend.text.bayes_sample_not_found"))
        matched_model = None
        for model in state_payload.get("models", []):
            if str(model.get("id") or "") == normalized_model_id:
                matched_model = model
                break
        if matched_model is None:
            raise HTTPException(status_code=404, detail=fi18n("ui.backend.text.bayes_model_not_found"))
        sample_ids_for_model = _normalize_sample_id_list(matched_model.get("sample_ids"), sample_ids)
        if normalized_sample_id not in sample_ids_for_model:
            sample_ids_for_model.append(normalized_sample_id)
        matched_model["sample_ids"] = sample_ids_for_model
        matched_model["updated_at"] = _now_iso()
        state_payload["updated_at"] = matched_model["updated_at"]
        state_payload = _normalize_payload(state_payload)
        _write_payload_unlocked(state_payload)
        response = _build_response_unlocked(state_payload)
    dlog("BAYES", log_message(
        'main_modules_module_bayes_statistics.add_model_sample_01',
        f"{normalized_model_id}",
        f"{normalized_sample_id}",
    ))
    return response


def remove_model_sample(model_id: Any, sample_id: Any) -> Dict[str, Any]:
    normalized_model_id = str(model_id or "").strip()
    normalized_sample_id = str(sample_id or "").strip()
    with _state_lock:
        state_payload = _read_payload_unlocked()
        matched_model = None
        for model in state_payload.get("models", []):
            if str(model.get("id") or "") == normalized_model_id:
                matched_model = model
                break
        if matched_model is None:
            raise HTTPException(status_code=404, detail=fi18n("ui.backend.text.bayes_model_not_found"))
        matched_model["sample_ids"] = [
            item
            for item in _normalize_sample_id_list(matched_model.get("sample_ids"))
            if item != normalized_sample_id
        ]
        matched_model["updated_at"] = _now_iso()
        state_payload["updated_at"] = matched_model["updated_at"]
        state_payload = _normalize_payload(state_payload)
        _write_payload_unlocked(state_payload)
        response = _build_response_unlocked(state_payload)
    dlog("BAYES", log_message(
        'main_modules_module_bayes_statistics.remove_model_sample_01',
        f"{normalized_model_id}",
        f"{normalized_sample_id}",
    ))
    return response
