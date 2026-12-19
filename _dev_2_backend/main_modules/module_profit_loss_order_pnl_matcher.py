"""Fill-level matching for the order profit/loss system ledger."""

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


def _split_stable_quote_spot_instrument(instrument: Any) -> Tuple[str, str]:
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
    if category != CATEGORY_CRYPTO_SPOT:
        return instrument, instrument

    base, quote = _split_stable_quote_spot_instrument(instrument)
    if base and quote:
        return base, base
    return instrument, instrument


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
    for record_index, record in enumerate(history_records):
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

        for fill_index, fill in sortable_fills:
            fill_instrument = str(fill.get("instrument") or instrument).strip()
            match_instrument, display_instrument = _resolve_match_instrument(category, fill_instrument)
            sequence = str(fill.get("sequence") or fill_index + 1).strip()
            direction = str(fill.get("direction") or record.get("direction") or "").strip()
            qty = _to_decimal(fill.get("qty"))
            avg_price = _to_decimal(fill.get("avg_price"))
            if qty <= 0 or avg_price <= 0:
                continue

            role = _direction_role(category, direction)
            if role is None:
                continue

            yield {
                "record_index": record_index,
                "source_history_record_id": source_record_id,
                "fill_sequence": sequence,
                "source_key": _source_key(source_record_id, sequence),
                "account": record.get("account"),
                "category": category,
                "instrument": fill_instrument,
                "match_instrument": match_instrument,
                "display_instrument": display_instrument,
                "record_time": record.get("record_time"),
                "qty": qty,
                "avg_price": avg_price,
                "side": role[0],
                "position_key": role[1],
                "pnl_mode": role[2],
            }


def history_match_keys(record: Dict[str, Any]) -> set[str]:
    return {
        "\x1f".join(("pnl", event["category"], event["match_instrument"], event["position_key"]))
        for event in _iter_fill_events([record])
    }


def _apply_entry(pool: Dict[str, Decimal], qty: Decimal, avg_price: Decimal) -> None:
    current_qty = pool["qty"]
    current_cost = pool["cost"]
    pool["qty"] = current_qty + qty
    pool["cost"] = current_cost + qty * avg_price


def _consume_exit(
    pool: Dict[str, Decimal],
    qty: Decimal,
    avg_price: Decimal,
    pnl_mode: str,
) -> Tuple[Decimal, Decimal, Decimal]:
    current_qty = pool["qty"]
    if current_qty <= 0:
        return Decimal("0"), Decimal("0"), Decimal("0")

    matched_qty = qty if qty <= current_qty else current_qty
    if matched_qty <= 0:
        return Decimal("0"), Decimal("0"), Decimal("0")

    if matched_qty == current_qty:
        matched_cost = pool["cost"]
    else:
        with localcontext() as context:
            context.prec = 50
            matched_cost = (pool["cost"] * matched_qty) / current_qty

    with localcontext() as context:
        context.prec = 50
        entry_avg_price = matched_cost / matched_qty

    exit_value = avg_price * matched_qty
    if pnl_mode == PNL_SHORT:
        realized_pnl = matched_cost - exit_value
    else:
        realized_pnl = exit_value - matched_cost

    pool["qty"] = current_qty - matched_qty
    if pool["qty"] <= 0:
        pool["qty"] = Decimal("0")
        pool["cost"] = Decimal("0")
    else:
        pool["cost"] = pool["cost"] - matched_cost

    return matched_qty, realized_pnl, entry_avg_price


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
    new_record_ids = {
        str(item.get("id") or "").strip()
        for item in (new_history_records if isinstance(new_history_records, list) else [])
        if isinstance(item, dict) and str(item.get("id") or "").strip()
    }
    if not source_records or not new_record_ids:
        return []

    used_source_keys = {
        str(item or "").strip()
        for item in (existing_source_keys or set())
        if str(item or "").strip()
    }
    pools: Dict[Tuple[str, str, str], Dict[str, Decimal]] = {}
    results: List[Dict[str, Any]] = []

    for event in _iter_fill_events(source_records):
        pool_key = (
            str(event.get("category") or ""),
            str(event.get("match_instrument") or ""),
            str(event.get("position_key") or ""),
        )
        pool = pools.setdefault(pool_key, {"qty": Decimal("0"), "cost": Decimal("0")})

        qty = event["qty"]
        avg_price = event["avg_price"]
        if event.get("side") == ENTRY:
            _apply_entry(pool, qty, avg_price)
            continue

        matched_qty, realized_pnl, entry_avg_price = _consume_exit(
            pool,
            qty,
            avg_price,
            str(event.get("pnl_mode") or ""),
        )
        if matched_qty <= 0:
            continue

        source_key = str(event.get("source_key") or "")
        if (
            str(event.get("source_history_record_id") or "") not in new_record_ids
            or not source_key
            or source_key in used_source_keys
        ):
            continue

        used_source_keys.add(source_key)
        results.append(
            {
                "source_history_record_id": str(event.get("source_history_record_id") or ""),
                "fill_sequence": str(event.get("fill_sequence") or ""),
                "source_history_order_pnl_key": source_key,
                "account": event.get("account"),
                "category": str(event.get("category") or ""),
                "instrument": str(event.get("display_instrument") or ""),
                "record_time": event.get("record_time"),
                "realized_pnl": realized_pnl,
                "matched_qty": matched_qty,
                "entry_avg_price": entry_avg_price,
                "exit_avg_price": avg_price,
            }
        )

    return results
