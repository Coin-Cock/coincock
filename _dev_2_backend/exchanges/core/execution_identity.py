"""Execution identity normalization utilities."""

from __future__ import annotations

from typing import Any, Dict, Iterable, Iterator, List, Optional


EXECUTION_IDENTITY_MAKER = "maker"
EXECUTION_IDENTITY_TAKER = "taker"
EXECUTION_IDENTITY_MIXED = "mixed"


def normalize_execution_identity(raw_value: Any) -> str:
    if isinstance(raw_value, bool):
        return EXECUTION_IDENTITY_MAKER if raw_value else EXECUTION_IDENTITY_TAKER
    text = str(raw_value or "").strip().lower().replace("-", "_").replace(" ", "_")
    if not text:
        return ""
    if text in {"mixed", "maker_taker", "taker_maker"}:
        return EXECUTION_IDENTITY_MIXED
    if text in {"maker", "m", "add", "added", "add_liquidity", "post_only"}:
        return EXECUTION_IDENTITY_MAKER
    if text in {"taker", "t", "take", "remove", "removed", "remove_liquidity"}:
        return EXECUTION_IDENTITY_TAKER
    if "maker" in text or "add_liquidity" in text:
        return EXECUTION_IDENTITY_MAKER
    if "taker" in text or "take" in text or "remove_liquidity" in text:
        return EXECUTION_IDENTITY_TAKER
    return ""


def _iter_payload_dicts(payload: Any) -> Iterator[Dict[str, Any]]:
    if isinstance(payload, dict):
        yield payload
        info = payload.get("info")
        if isinstance(info, dict) and info is not payload:
            yield info
        for list_key in ("fills", "trades", "matched_trades", "matchedTrades"):
            rows = payload.get(list_key)
            if isinstance(rows, list):
                for row in rows:
                    if isinstance(row, dict):
                        yield from _iter_payload_dicts(row)


def extract_execution_identity(*payloads: Any) -> str:
    candidate_keys = (
        "execution_identity",
        "executionIdentity",
        "maker_taker",
        "makerTaker",
        "takerOrMaker",
        "taker_or_maker",
        "liquidity",
        "liquidityRole",
        "liquidity_role",
        "tradeRole",
        "trade_role",
        "tradeScope",
        "trade_scope",
        "fillRole",
        "fill_role",
        "fillType",
        "fill_type",
        "role",
        "execType",
        "exec_type",
        "isMaker",
        "is_maker",
        "m",
    )
    bool_candidate_keys = (
        "maker",
        "isMaker",
        "is_maker",
    )
    for payload in payloads:
        for row in _iter_payload_dicts(payload):
            for key in candidate_keys:
                if key not in row:
                    continue
                execution_identity = normalize_execution_identity(row.get(key))
                if execution_identity:
                    return execution_identity
            for key in bool_candidate_keys:
                if key not in row:
                    continue
                raw_bool = row.get(key)
                if isinstance(raw_bool, bool):
                    return EXECUTION_IDENTITY_MAKER if raw_bool else EXECUTION_IDENTITY_TAKER
                text_bool = str(raw_bool or "").strip().lower()
                if text_bool in {"true", "1", "yes"}:
                    return EXECUTION_IDENTITY_MAKER
                if text_bool in {"false", "0", "no"}:
                    return EXECUTION_IDENTITY_TAKER
            if "crossed" in row:
                crossed = row.get("crossed")
                if isinstance(crossed, bool):
                    return EXECUTION_IDENTITY_TAKER if crossed else EXECUTION_IDENTITY_MAKER
                crossed_text = str(crossed or "").strip().lower()
                if crossed_text in {"true", "1", "yes"}:
                    return EXECUTION_IDENTITY_TAKER
                if crossed_text in {"false", "0", "no"}:
                    return EXECUTION_IDENTITY_MAKER
    return ""


def aggregate_execution_identity(values: Iterable[Any]) -> str:
    identities = {
        normalize_execution_identity(value)
        for value in values
        if normalize_execution_identity(value)
    }
    identities.discard("")
    if len(identities) == 1:
        return next(iter(identities))
    if len(identities) > 1:
        return EXECUTION_IDENTITY_MIXED
    return ""


def normalize_execution_fill(fill: Any) -> Dict[str, Any]:
    row = dict(fill or {}) if isinstance(fill, dict) else {}
    row["execution_identity"] = extract_execution_identity(row)
    return row


def normalize_execution_fills(fills: Any) -> List[Dict[str, Any]]:
    if not isinstance(fills, list):
        return []
    return [normalize_execution_fill(fill) for fill in fills if isinstance(fill, dict)]


class OrderExecutionResult:
    """Carry execution identity while preserving two-item unpacking."""

    __slots__ = ("filled", "avg_price", "execution_identity", "fills", "priced_fill")

    def __init__(
        self,
        filled: Any = 0.0,
        avg_price: Any = 0.0,
        *,
        execution_identity: Any = "",
        fills: Optional[List[Dict[str, Any]]] = None,
        priced_fill=None,
    ):
        self.filled = filled
        self.avg_price = avg_price
        self.priced_fill = priced_fill
        self.execution_identity = normalize_execution_identity(execution_identity)
        self.fills = normalize_execution_fills(fills)
        if not self.execution_identity and self.fills:
            self.execution_identity = aggregate_execution_identity(
                item.get("execution_identity") for item in self.fills
            )

    def __iter__(self) -> Iterator[Any]:
        yield self.filled
        yield self.avg_price

    def __len__(self) -> int:
        return 2

    def __getitem__(self, index: int) -> Any:
        if index == 0:
            return self.filled
        if index == 1:
            return self.avg_price
        raise IndexError(index)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "filled": self.filled,
            "avg_price": self.avg_price,
            "execution_identity": self.execution_identity,
            "fills": list(self.fills),
        }


def build_order_execution_result(
    filled: Any = 0.0,
    avg_price: Any = 0.0,
    *,
    execution_identity: Any = "",
    fills: Optional[List[Dict[str, Any]]] = None,
    priced_fill=None,
) -> OrderExecutionResult:
    return OrderExecutionResult(
        filled,
        avg_price,
        execution_identity=execution_identity,
        fills=fills,
        priced_fill=priced_fill,
    )
