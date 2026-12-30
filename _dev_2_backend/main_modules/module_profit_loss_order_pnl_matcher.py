"""Fill-level matching for the order profit/loss system ledger."""

from collections import defaultdict, deque
from decimal import Decimal, InvalidOperation, localcontext
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from exchanges.core.symbol_input import SUPPORTED_QUOTE_CURRENCY_SET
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


CATEGORY_CRYPTO_SPOT = "CryptoSpot"
CATEGORY_CRYPTO_PERP = "CryptoPerp"
CATEGORY_PRED_MKT = "PredMkt"

ENTRY = "entry"
EXIT = "exit"
PNL_SPOT_LIKE = "spot_like"
PNL_SHORT = "short"


def _to_decimal(value: Any) -> Decimal:
    try:
        decimal_value = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, AttributeError):
        return Decimal("0")
    if not decimal_value.is_finite():
        return Decimal("0")
    return decimal_value


def _sequence_sort_value(value: Any, fallback: int) -> Tuple[int, int]:
    try:
        number = int(Decimal(str(value).strip()))
    except (InvalidOperation, ValueError, AttributeError):
        number = fallback
    return number, fallback


def _source_key(history_record_id: str, fill_sequence: str) -> str:
    return f"{history_record_id}#{fill_sequence}"


def _split_stable_quote_instrument(instrument: Any) -> Tuple[str, str]:
    text = str(instrument or "").strip()
    if not text:
        return "", ""

    if ":" in text:
        left, right = text.split(":", 1)
        left = left.strip()
        right = right.strip().upper()
        if right in SUPPORTED_QUOTE_CURRENCY_SET or any(separator in left for separator in ("/", "_", "-")):
            text = left

    for separator in ("/", "_", "-"):
        if separator not in text:
            continue
        base, quote_tail = text.split(separator, 1)
        quote = quote_tail.split(separator, 1)[0].split(":", 1)[0].strip().upper()
        if base.strip() and quote in SUPPORTED_QUOTE_CURRENCY_SET:
            return base.strip().upper(), quote
        return "", ""

    upper_text = text.upper()
    for quote in sorted(SUPPORTED_QUOTE_CURRENCY_SET, key=len, reverse=True):
        if upper_text.endswith(quote) and len(upper_text) > len(quote):
            return upper_text[: -len(quote)].strip(), quote
    return "", ""


def _resolve_match_instrument(category: str, instrument: str) -> Tuple[str, str]:
    if category not in {CATEGORY_CRYPTO_SPOT, CATEGORY_CRYPTO_PERP}:
        return instrument, instrument

    is_spot = category == CATEGORY_CRYPTO_SPOT
    separator = "/" if is_spot else "-"
    base, quote = _split_stable_quote_instrument(instrument)
    if base and quote:
        return base if is_spot else instrument, f"{base}{separator}{quote}"
    return instrument, instrument.replace("/", separator).replace("-", separator).replace("_", separator)


def _direction_role(category: str, direction: str) -> Optional[Tuple[str, str, str]]:
    if category == CATEGORY_CRYPTO_SPOT:
        if direction == DIRECTION_BUY:
            return ENTRY, "spot", PNL_SPOT_LIKE
        if direction == DIRECTION_SELL:
            return EXIT, "spot", PNL_SPOT_LIKE
        return None

    if category == CATEGORY_CRYPTO_PERP:
        if direction == DIRECTION_OPEN_LONG:
            return ENTRY, "perp_long", PNL_SPOT_LIKE
        if direction == DIRECTION_CLOSE_LONG:
            return EXIT, "perp_long", PNL_SPOT_LIKE
        if direction == DIRECTION_OPEN_SHORT:
            return ENTRY, "perp_short", PNL_SHORT
        if direction == DIRECTION_CLOSE_SHORT:
            return EXIT, "perp_short", PNL_SHORT
        return None

    if category == CATEGORY_PRED_MKT:
        if direction == DIRECTION_BUY_YES:
            return ENTRY, "pred_yes", PNL_SPOT_LIKE
        if direction == DIRECTION_SELL_YES:
            return EXIT, "pred_yes", PNL_SPOT_LIKE
        if direction == DIRECTION_BUY_NO:
            return ENTRY, "pred_no", PNL_SPOT_LIKE
        if direction == DIRECTION_SELL_NO:
            return EXIT, "pred_no", PNL_SPOT_LIKE
        return None

    return None


def _iter_fill_events(history_records: Iterable[Dict[str, Any]]) -> Iterable[Dict[str, Any]]:
    for record in history_records:
        if not isinstance(record, dict):
            continue

        source_record_id = str(record.get("id") or "").strip()
        if not source_record_id:
            continue

        category = str(record.get("category") or "").strip()
        instrument = str(record.get("instrument") or "").strip()
        fills = record.get("fills")
        if not instrument or not isinstance(fills, list) or not fills:
            continue

        sortable_fills = [
            (fill_index, fill)
            for fill_index, fill in enumerate(fills)
            if isinstance(fill, dict)
        ]
        sortable_fills.sort(
            key=lambda item: _sequence_sort_value(item[1].get("sequence"), item[0])
        )
        source_task_id = str(record.get("source_task_id") or source_record_id).strip()

        for fill_index, fill in sortable_fills:
            fill_instrument = str(fill.get("instrument") or instrument).strip()
            match_instrument, display_instrument = _resolve_match_instrument(category, fill_instrument)
            sequence = str(fill.get("sequence") or fill_index + 1).strip()
            reference = _source_key(source_task_id, sequence) if len(sortable_fills) > 1 else source_task_id
            direction = str(fill.get("direction") or record.get("direction") or "").strip()
            qty = _to_decimal(fill.get("qty"))
            avg_price = _to_decimal(fill.get("avg_price"))
            if qty <= 0 or avg_price <= 0:
                continue

            role = _direction_role(category, direction)
            if role is None:
                continue

            yield {
                "source_history_record_id": source_record_id,
                "source_reference": reference,
                "fill_sequence": sequence,
                "source_key": _source_key(source_record_id, sequence),
                "category": category,
                "direction": direction,
                "match_instrument": match_instrument,
                "display_instrument": display_instrument,
                "record_time": record.get("record_time"),
                "qty": qty,
                "avg_price": avg_price,
                "side": role[0],
                "position_key": role[1],
                "pnl_mode": role[2],
            }


def _match_key(event: Dict[str, Any]) -> tuple[str, str, str]:
    return event["category"], event["match_instrument"], event["position_key"]


def history_match_keys(record: Dict[str, Any]) -> set[str]:
    return {"\x1f".join(("pnl", *_match_key(event))) for event in _iter_fill_events([record])}


def iter_fifo_matches(events, match_key):
    pools = defaultdict(lambda: (deque(), deque()))
    for archive_order, event in enumerate(events):
        entries, pending_exits = pools[match_key(event)]
        if event["side"] == ENTRY:
            entries.append((event, event["qty"], archive_order))
        else:
            pending_exits.append((event, event["qty"], archive_order, []))

        while entries and pending_exits:
            entry, available, entry_order = entries[0]
            exit_event, remaining, exit_order, sources = pending_exits[0]
            quantity = min(available, remaining)
            entry_remaining = available - quantity
            sources.append((entry, quantity, entry_remaining, entry_order < exit_order))
            if entry_remaining:
                entries[0] = (entry, entry_remaining, entry_order)
            else:
                entries.popleft()
            if quantity < remaining:
                pending_exits[0] = (exit_event, remaining - quantity, exit_order, sources)
                continue

            pending_exits.popleft()
            yield exit_event, sources, event


def build_order_pnl_records(
    all_history_records: Any,
    new_history_records: Any,
    existing_source_keys: Optional[Set[str]] = None,
) -> List[Dict[str, Any]]:
    source_records = [
        item
        for item in (all_history_records if isinstance(all_history_records, list) else [])
        if isinstance(item, dict)
    ]
    new_events = list(_iter_fill_events(new_history_records if isinstance(new_history_records, list) else []))
    new_record_ids = {event["source_history_record_id"] for event in new_events}
    if not source_records or not new_record_ids:
        return []

    used_source_keys = {
        str(item or "").strip()
        for item in (existing_source_keys or set())
        if str(item or "").strip()
    }
    groups = {_match_key(event) for event in new_events}
    events = (event for event in _iter_fill_events(source_records) if _match_key(event) in groups)
    results: List[Dict[str, Any]] = []

    with localcontext() as context:
        context.prec = 50
        for exit_event, matches, completing_event in iter_fifo_matches(events, _match_key):
            source_key = exit_event["source_key"]
            if completing_event["source_history_record_id"] not in new_record_ids or source_key in used_source_keys:
                continue
            used_source_keys.add(source_key)
            entry_cost = sum((quantity * entry["avg_price"] for entry, quantity, _, _ in matches), Decimal("0"))
            sources = [
                {
                    "reference": entry_event["source_reference"],
                    "direction": entry_event["direction"],
                    "instrument": entry_event["display_instrument"],
                    "earlier": earlier,
                    "quantity": quantity,
                    "total_quantity": entry_event["qty"],
                    "remaining_quantity": entry_remaining,
                }
                for entry_event, quantity, entry_remaining, earlier in matches
            ]
            qty = exit_event["qty"]
            realized_pnl = qty * exit_event["avg_price"] - entry_cost
            if exit_event["pnl_mode"] == PNL_SHORT:
                realized_pnl = -realized_pnl
            results.append({
                "source_history_record_id": exit_event["source_history_record_id"],
                "source_reference": exit_event["source_reference"],
                "sources": sources,
                "fill_sequence": exit_event["fill_sequence"],
                "source_history_order_pnl_key": source_key,
                "category": exit_event["category"],
                "direction": exit_event["direction"],
                "instrument": exit_event["display_instrument"],
                "record_time": exit_event["record_time"],
                "realized_pnl": realized_pnl,
                "matched_qty": qty,
                "entry_avg_price": entry_cost / qty,
                "exit_avg_price": exit_event["avg_price"],
            })

    return results
