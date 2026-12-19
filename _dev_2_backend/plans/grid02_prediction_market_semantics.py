from __future__ import annotations
from main_app.frontend_i18n import frontend_i18n as fi18n


import asyncio
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR
from typing import Any, Dict, Optional

from exchanges.fill_confirmation import FillEvidenceError, merge_fill_evidence, require_confirmed_fill, unknown_order
from exchanges.order_outcome import submit_order_once
from methods.method_prediction_market_target import (
    HYPERLIQUID_PM_MIN_NOTIONAL,
    HYPERLIQUID_PM_STEP_SIZE,
    extract_prediction_market_order_matched_qty,
    normalize_prediction_market_submit_error,
)
from plans.grid_fill_evidence import grid_quantity_reported
from predictionMarkets.feed_manager import prediction_market_feed
from predictionMarkets.models import (
    PredictionMarketInstrumentInput,
    PredictionMarketOrderPreviewRequest,
)
from predictionMarkets.providers.registry import get_prediction_market_provider
from strategies.pm_shared import pm_extract_fill_snapshot


PM_DEFAULT_PROVIDER_ID = "polymarket"
PM_SUPPORTED_PROVIDER_IDS = {"polymarket", "hyperliquid"}
PM_MARKET_TYPE = "PM"
PM_SHARE_STEP_SIZE = Decimal("0.01")
PM_MAKER_MIN_ORDER_SIZE = Decimal("5")
PM_DEFAULT_TICK_SIZE = Decimal("0.01")
DECIMAL_ZERO = Decimal("0")
DECIMAL_ONE = Decimal("1")


@dataclass
class Grid02PredictionMarketContext:
    provider: Any
    provider_id: str
    account_id: Optional[str]
    axis_token_id: str
    axis_outcome: str
    opposite_token_id: str
    opposite_outcome: str
    market_slug: str = ""
    condition_id: str = ""
    display_symbol: str = ""
    market_label_display: str = ""
    market_group_label: str = ""
    market_option_label: str = ""
    outcome_label_display: str = ""
    tick_size: Decimal = PM_DEFAULT_TICK_SIZE
    min_order_size: Decimal = DECIMAL_ZERO


def is_prediction_market_grid02(exchange: Any, market_type: Any = None) -> bool:
    exchange_text = str(exchange or "").strip().lower()
    market_text = str(market_type or "").strip().upper()
    return exchange_text in PM_SUPPORTED_PROVIDER_IDS or market_text == PM_MARKET_TYPE


def normalize_grid02_pm_provider(raw: Any = None, account_id: Any = None) -> str:
    provider = str(raw or "").strip().lower()
    if provider in PM_SUPPORTED_PROVIDER_IDS:
        return provider
    account_text = str(account_id or "").strip().lower()
    if account_text.startswith("hyperliquid/"):
        return "hyperliquid"
    return PM_DEFAULT_PROVIDER_ID


def normalize_grid02_pm_account(raw: Any) -> str:
    account = str(raw or "").strip()
    lowered = account.lower()
    if lowered.startswith(("polymarket/", "hyperliquid/")):
        return account.split("/", 1)[1].strip()
    return account.replace("#pm", "").strip()


def normalize_grid02_pm_outcome(raw: Any) -> str:
    text = str(raw or "").strip().upper()
    if text in {"YES", "Y"}:
        return "YES"
    if text in {"NO", "N"}:
        return "NO"
    return ""


def opposite_grid02_pm_outcome(outcome: Any) -> str:
    normalized = normalize_grid02_pm_outcome(outcome)
    if normalized == "YES":
        return "NO"
    if normalized == "NO":
        return "YES"
    return ""


def decimal_from_grid02_pm_value(value: Any, default: str = "0") -> Decimal:
    try:
        text = str(default if value in (None, "") else value).strip()
        result = Decimal(text or default)
    except (InvalidOperation, TypeError, ValueError):
        return Decimal(default)
    return result if result.is_finite() else Decimal(default)


def normalize_grid02_pm_axis_price(value: Any) -> float:
    price = decimal_from_grid02_pm_value(value, "0")
    if price > DECIMAL_ONE:
        price = price / Decimal("100")
    return float(price)


def normalize_grid02_pm_price_range(lower: Any, upper: Any) -> tuple[float, float]:
    lower_dec = decimal_from_grid02_pm_value(lower, "0")
    upper_dec = decimal_from_grid02_pm_value(upper, "0")
    if lower_dec > DECIMAL_ONE or upper_dec > DECIMAL_ONE:
        lower_dec = lower_dec / Decimal("100")
        upper_dec = upper_dec / Decimal("100")
    return float(lower_dec), float(upper_dec)


def _format_decimal(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _price_tick(ctx: Grid02PredictionMarketContext) -> Decimal:
    tick = decimal_from_grid02_pm_value(ctx.tick_size, str(PM_DEFAULT_TICK_SIZE))
    return tick if tick > DECIMAL_ZERO else PM_DEFAULT_TICK_SIZE


def _round_actual_price(price: Decimal, tick: Decimal, *, actual_side: str) -> Decimal:
    max_price = DECIMAL_ONE - tick
    if price < tick:
        price = tick
    if price > max_price:
        price = max_price
    steps = price / tick
    rounding = ROUND_FLOOR if str(actual_side or "").upper() == "BUY" else ROUND_CEILING
    return steps.to_integral_value(rounding=rounding) * tick


def _grid_position_side_from_order(side: Any, action: Any) -> str:
    side_text = str(side or "").strip().upper()
    action_text = str(action or "").strip().upper()
    if action_text == "OPEN":
        return "SHORT" if side_text == "SELL" else "LONG"
    if action_text == "CLOSE":
        return "SHORT" if side_text == "BUY" else "LONG"
    return ""


def convert_grid02_semantic_order_to_actual(
    ctx: Grid02PredictionMarketContext,
    desired: Dict[str, Any],
) -> Dict[str, Any]:
    position_side = str(desired.get("position_side") or "").strip().upper()
    if position_side not in {"LONG", "SHORT"}:
        position_side = _grid_position_side_from_order(desired.get("side"), desired.get("action"))
    if position_side not in {"LONG", "SHORT"}:
        raise ValueError(fi18n('ui.backend.text.grid02_prediction_market_semantics_convert_grid02_semantic_order_to_actual_001'))

    action = str(desired.get("action") or "").strip().upper()
    if action not in {"OPEN", "CLOSE"}:
        raise ValueError(fi18n('ui.backend.text.grid02_prediction_market_semantics_convert_grid02_semantic_order_to_actual_002'))

    axis_price = decimal_from_grid02_pm_value(normalize_grid02_pm_axis_price(desired.get("price")), "0")
    if axis_price <= DECIMAL_ZERO or axis_price >= DECIMAL_ONE:
        raise ValueError(fi18n('ui.backend.text.grid02_prediction_market_semantics_convert_grid02_semantic_order_to_actual_003'))

    if position_side == "LONG":
        actual_token_id = ctx.axis_token_id
        actual_outcome = ctx.axis_outcome
        actual_side = "BUY" if action == "OPEN" else "SELL"
        actual_price = axis_price
    else:
        actual_token_id = ctx.opposite_token_id
        actual_outcome = ctx.opposite_outcome
        actual_side = "BUY" if action == "OPEN" else "SELL"
        actual_price = DECIMAL_ONE - axis_price

    tick = _price_tick(ctx)
    rounded_actual_price = _round_actual_price(actual_price, tick, actual_side=actual_side)
    if rounded_actual_price <= DECIMAL_ZERO or rounded_actual_price >= DECIMAL_ONE:
        raise ValueError(fi18n('ui.backend.text.grid02_prediction_market_semantics_convert_grid02_semantic_order_to_actual_004'))
    effective_axis_price = (
        rounded_actual_price
        if position_side == "LONG"
        else DECIMAL_ONE - rounded_actual_price
    )

    return {
        "axis_token_id": ctx.axis_token_id,
        "axis_outcome": ctx.axis_outcome,
        "axis_price": float(axis_price),
        "effective_axis_price": float(effective_axis_price),
        "position_side": position_side,
        "semantic_side": str(desired.get("side") or "").strip().upper(),
        "semantic_action": action,
        "actual_token_id": actual_token_id,
        "actual_outcome": actual_outcome,
        "actual_side": actual_side,
        "actual_price": float(rounded_actual_price),
        "actual_price_text": _format_decimal(rounded_actual_price),
        "tick_size": float(tick),
    }


def convert_grid02_actual_price_to_axis(
    ctx: Grid02PredictionMarketContext,
    actual_token_id: Any,
    actual_price: Any,
) -> float:
    price = decimal_from_grid02_pm_value(actual_price, "0")
    if price <= DECIMAL_ZERO:
        return 0.0
    token_id = str(actual_token_id or "").strip()
    if token_id == ctx.opposite_token_id:
        price = DECIMAL_ONE - price
    return float(price)


def _extract_order_status(order_detail: Dict[str, Any]) -> str:
    for key in ("status", "state", "orderStatus"):
        text = str(order_detail.get(key) or "").strip().upper()
        if text:
            return text
    return ""


def _extract_order_avg_price(order_detail: Dict[str, Any], filled_qty: Decimal) -> float:
    priced_qty, avg_price = pm_extract_fill_snapshot(order_detail)
    return avg_price if priced_qty == filled_qty else 0.0


def _normalize_order_status(raw: Any) -> str:
    text = str(raw or "").strip().upper()
    if text in {"", "OPEN", "NEW", "LIVE", "PENDING", "PARTIAL", "PARTIALLY_FILLED"}:
        return "PENDING"
    if text in {"FILLED", "MATCHED", "COMPLETED", "EXECUTED", "CLOSED"}:
        return "FILLED"
    if text in {"CANCELED", "CANCELLED", "EXPIRED", "CANCELED_MARKET_RESOLVED"}:
        return "CANCELLED"
    if text in {"REJECTED", "INVALID", "FAILED"}:
        return "FAILED"
    return "UNKNOWN"


def _find_text_by_keys(payload: Dict[str, Any], *keys: str) -> str:
    for key in keys:
        text = str(payload.get(key) or "").strip()
        if text:
            return text
    return ""


def _resolve_token_from_rows(items: list[Any], token_id: str) -> tuple[Any, str]:
    normalized_token_id = str(token_id or "").strip()
    for item in items:
        item_token_id = str(getattr(item, "token_id", "") or "").strip()
        if item_token_id == normalized_token_id:
            return item, normalize_grid02_pm_outcome(
                getattr(item, "outcome_label_raw", "") or getattr(item, "outcome_label_display", "")
            )
    return None, ""


def _same_market_item(axis_item: Any, candidate: Any) -> bool:
    if axis_item is None:
        return True
    axis_slug = str(getattr(axis_item, "market_slug", "") or "").strip()
    candidate_slug = str(getattr(candidate, "market_slug", "") or "").strip()
    if axis_slug and candidate_slug:
        return axis_slug == candidate_slug
    return getattr(axis_item, "market_index", None) == getattr(candidate, "market_index", None)


async def resolve_grid02_prediction_market_context(
    *,
    token_id: str,
    account_id: Optional[str],
    outcome_side: str = "",
    provider_id: Optional[str] = None,
) -> Grid02PredictionMarketContext:
    normalized_provider_id = normalize_grid02_pm_provider(provider_id, account_id)
    provider = get_prediction_market_provider(normalized_provider_id)
    if provider is None:
        raise ValueError(fi18n('ui.backend.text.grid02_prediction_market_semantics_resolve_grid02_prediction_market_context_001'))

    normalized_token_id = str(token_id or "").strip()
    if not normalized_token_id:
        raise ValueError(fi18n('ui.backend.text.grid02_prediction_market_semantics_resolve_grid02_prediction_market_context_002'))

    account = normalize_grid02_pm_account(account_id)
    resolved = provider.resolve_instrument_identifier(
        normalized_token_id,
        account or None,
        outcome=normalize_grid02_pm_outcome(outcome_side) or None,
    )
    axis_token_id = str(getattr(resolved, "token_id", "") or normalized_token_id).strip()
    axis_outcome = normalize_grid02_pm_outcome(getattr(resolved, "selected_outcome", "") or outcome_side)

    parsed = provider.parse_event_markets(axis_token_id, account or None)
    items = list(getattr(parsed, "items", []) or [])
    axis_item, inferred_axis_outcome = _resolve_token_from_rows(items, axis_token_id)
    if inferred_axis_outcome:
        axis_outcome = inferred_axis_outcome
    if not axis_outcome:
        raise ValueError(fi18n('ui.backend.text.grid02_prediction_market_semantics_resolve_grid02_prediction_market_context_003'))

    expected_opposite = opposite_grid02_pm_outcome(axis_outcome)
    opposite_item = None
    for item in items:
        candidate_token_id = str(getattr(item, "token_id", "") or "").strip()
        if not candidate_token_id or candidate_token_id == axis_token_id:
            continue
        if not _same_market_item(axis_item, item):
            continue
        candidate_outcome = normalize_grid02_pm_outcome(
            getattr(item, "outcome_label_raw", "") or getattr(item, "outcome_label_display", "")
        )
        if expected_opposite and candidate_outcome == expected_opposite:
            opposite_item = item
            break
        if opposite_item is None:
            opposite_item = item

    if opposite_item is None:
        raise ValueError(fi18n('ui.backend.text.grid02_prediction_market_semantics_resolve_grid02_prediction_market_context_004'))

    opposite_token_id = str(getattr(opposite_item, "token_id", "") or "").strip()
    opposite_outcome = normalize_grid02_pm_outcome(
        getattr(opposite_item, "outcome_label_raw", "") or getattr(opposite_item, "outcome_label_display", "")
    ) or expected_opposite
    if not opposite_token_id or not opposite_outcome:
        raise ValueError(fi18n('ui.backend.text.grid02_prediction_market_semantics_resolve_grid02_prediction_market_context_005'))

    from market_rules.sources import prediction_rules
    rules = await prediction_rules(provider, axis_token_id, account or None)
    tick_size = decimal_from_grid02_pm_value(rules["tick_size"], str(PM_DEFAULT_TICK_SIZE))
    min_order_size = decimal_from_grid02_pm_value(rules["min_size"], "0")

    market_slug = str(getattr(resolved, "market_slug", "") or getattr(axis_item, "market_slug", "") or "").strip()
    market_label = str(getattr(resolved, "market_label_display", "") or getattr(axis_item, "market_label_display", "") or "").strip()
    market_group_label = str(getattr(resolved, "market_group_label", "") or getattr(axis_item, "market_group_label", "") or "").strip()
    market_option_label = str(getattr(resolved, "market_option_label", "") or getattr(axis_item, "market_option_label", "") or "").strip()
    outcome_label = str(getattr(resolved, "outcome_label_display", "") or getattr(axis_item, "outcome_label_display", "") or "").strip()

    return Grid02PredictionMarketContext(
        provider=provider,
        provider_id=normalized_provider_id,
        account_id=account or None,
        axis_token_id=axis_token_id,
        axis_outcome=axis_outcome,
        opposite_token_id=opposite_token_id,
        opposite_outcome=opposite_outcome,
        market_slug=market_slug,
        condition_id=str(getattr(resolved, "condition_id", "") or "").strip(),
        display_symbol=str(getattr(resolved, "label", "") or axis_token_id).strip(),
        market_label_display=market_label,
        market_group_label=market_group_label,
        market_option_label=market_option_label,
        outcome_label_display=outcome_label,
        tick_size=tick_size if tick_size > DECIMAL_ZERO else PM_DEFAULT_TICK_SIZE,
        min_order_size=min_order_size,
    )


class Grid02PredictionMarketAdapter:
    def __init__(self, pm_context: Grid02PredictionMarketContext):
        self.pm_context = pm_context
        self.provider = pm_context.provider
        self.account_id = pm_context.account_id
        self.client = self

    async def init_client(self) -> None:
        return None

    async def close_client(self) -> None:
        return None

    async def get_market_info(self, symbol: str) -> Dict[str, Any]:
        return self.build_market_info()

    def build_market_info(self) -> Dict[str, Any]:
        tick = _price_tick(self.pm_context)
        if self.pm_context.provider_id == "hyperliquid":
            step_size = HYPERLIQUID_PM_STEP_SIZE
            min_notional = HYPERLIQUID_PM_MIN_NOTIONAL
            min_size = DECIMAL_ZERO
        else:
            step_size = PM_SHARE_STEP_SIZE
            min_notional = DECIMAL_ZERO
            min_size = (
                self.pm_context.min_order_size
                if self.pm_context.min_order_size > DECIMAL_ZERO
                else PM_MAKER_MIN_ORDER_SIZE
            )
            if min_size < PM_MAKER_MIN_ORDER_SIZE:
                min_size = PM_MAKER_MIN_ORDER_SIZE
        return {
            "symbol": self.pm_context.axis_token_id,
            "step_size": _format_decimal(step_size),
            "tick_size": _format_decimal(tick),
            "min_notional": float(min_notional),
            "min_size": float(min_size),
            "market_type": PM_MARKET_TYPE,
            "provider_id": self.pm_context.provider_id,
            "axis_token_id": self.pm_context.axis_token_id,
            "axis_outcome": self.pm_context.axis_outcome,
            "opposite_token_id": self.pm_context.opposite_token_id,
            "opposite_outcome": self.pm_context.opposite_outcome,
        }

    async def subscribe_price(self, task_id: str, intent: str = "SAVER", price_type: str = "MID") -> None:
        price_type_text = "LAST" if str(price_type or "").strip().upper() == "LAST" else "MID"
        await prediction_market_feed.subscribe(
            self.pm_context.provider_id,
            self.pm_context.axis_token_id,
            task_id=task_id,
            intent=str(intent or "SAVER").strip().upper() or "SAVER",
            display_symbol=self.pm_context.market_label_display or self.pm_context.display_symbol,
            price_type=price_type_text,
            account_id=self.account_id or "",
            account_name=self.account_id or "",
            event_identifier=self.pm_context.axis_token_id,
            market_identifier=self.pm_context.market_slug,
            raw_asset_id=self.pm_context.axis_token_id if self.pm_context.provider_id == "hyperliquid" else "",
            outcome=self.pm_context.axis_outcome,
            outcome_label_display=self.pm_context.outcome_label_display,
            outcome_label_raw=self.pm_context.axis_outcome,
            market_group_label=self.pm_context.market_group_label,
            market_option_label=self.pm_context.market_option_label,
        )

    async def unsubscribe_price(self, task_id: str, price_type: Optional[str] = None) -> None:
        await prediction_market_feed.unsubscribe(
            self.pm_context.provider_id,
            self.pm_context.axis_token_id,
            task_id=task_id,
            price_type=price_type,
        )

    async def get_mid_price(self, symbol: str) -> float:
        snapshot = await prediction_market_feed.get_stream_snapshot(
            self.pm_context.provider_id,
            self.pm_context.axis_token_id,
            price_type="MID",
        )
        if isinstance(snapshot, dict):
            for key in ("current_value", "reference_price", "midpoint"):
                numeric = float(decimal_from_grid02_pm_value(snapshot.get(key), "0"))
                if numeric > 0:
                    return numeric
        payload = await asyncio.to_thread(
            self.provider.fetch_reference_price,
            self.pm_context.axis_token_id,
            self.account_id,
            "MID",
        )
        if isinstance(payload, dict):
            for key in ("reference_price", "midpoint"):
                numeric = float(decimal_from_grid02_pm_value(payload.get(key), "0"))
                if numeric > 0:
                    return numeric
        return 0.0

    async def get_mark_price(self, symbol: str) -> float:
        return await self.get_mid_price(symbol)

    async def get_last_price(self, symbol: str) -> float:
        snapshot = await prediction_market_feed.get_stream_snapshot(
            self.pm_context.provider_id,
            self.pm_context.axis_token_id,
            price_type="LAST",
        )
        if isinstance(snapshot, dict):
            numeric = float(decimal_from_grid02_pm_value(snapshot.get("last_trade_price"), "0"))
            if numeric > 0:
                return numeric
        payload = await asyncio.to_thread(
            self.provider.fetch_reference_price,
            self.pm_context.axis_token_id,
            self.account_id,
            "LAST",
        )
        if isinstance(payload, dict):
            numeric = float(decimal_from_grid02_pm_value(payload.get("last_trade_price"), "0"))
            if numeric > 0:
                return numeric
        return 0.0

    def _build_limit_request(
        self,
        conversion: Dict[str, Any],
        qty_coin: float,
        *,
        post_only: bool = True,
    ) -> PredictionMarketOrderPreviewRequest:
        return PredictionMarketOrderPreviewRequest(
            provider_id=self.pm_context.provider_id,
            account_id=self.account_id,
            instrument=PredictionMarketInstrumentInput(
                raw_identifier=conversion["actual_token_id"],
                token_id=conversion["actual_token_id"],
                outcome=conversion["actual_outcome"],
            ),
            side=conversion["actual_side"],
            execution_mode="LIMIT",
            validity_type="GTC",
            post_only=bool(post_only),
            amount=float(qty_coin),
            order_mode="BY_BASE",
            limit_price=float(conversion["actual_price"]),
            feed_mode="SAVER",
        )

    def _build_market_request(self, conversion: Dict[str, Any], qty_coin: float) -> PredictionMarketOrderPreviewRequest:
        return PredictionMarketOrderPreviewRequest(
            provider_id=self.pm_context.provider_id,
            account_id=self.account_id,
            instrument=PredictionMarketInstrumentInput(
                raw_identifier=conversion["actual_token_id"],
                token_id=conversion["actual_token_id"],
                outcome=conversion["actual_outcome"],
            ),
            side=conversion["actual_side"],
            execution_mode="MARKET",
            validity_type="FAK",
            amount=float(qty_coin),
            order_mode="BY_BASE",
            feed_mode="SAVER",
        )

    async def place_grid_limit_order(
        self,
        desired: Dict[str, Any],
        qty_coin: float,
        log_tag: str = "",
        *,
        post_only: bool = True,
    ) -> Dict[str, Any]:
        conversion = convert_grid02_semantic_order_to_actual(self.pm_context, desired)
        request = self._build_limit_request(conversion, qty_coin, post_only=post_only)
        try:
            preview = await asyncio.to_thread(self.provider.preview_order, request)
            response = await submit_order_once(asyncio.to_thread, self.provider.submit_order, request, preview, log_tag)
        except FillEvidenceError:
            raise
        except Exception as exc:
            raise ValueError(normalize_prediction_market_submit_error(exc)) from exc

        order_id = ""
        if isinstance(response, dict):
            order_id = str(response.get("provider_order_id") or response.get("orderID") or response.get("id") or "").strip()
        return {
            **conversion,
            "order_id": order_id,
            "qty_coin": float(getattr(preview, "target_shares", qty_coin) or qty_coin),
            "order_qty": float(getattr(preview, "target_shares", qty_coin) or qty_coin),
            "post_only": bool(post_only),
            "time_in_force": "GTC",
            "response": response,
        }

    async def place_grid_limit_orders(
        self,
        prepared_orders: list[Dict[str, Any]],
        log_tag: str = "",
    ) -> list[Dict[str, Any]]:
        if not prepared_orders:
            return []

        entries: list[Dict[str, Any]] = []
        metas: list[Dict[str, Any]] = []
        try:
            for item in prepared_orders:
                desired = item["desired"]
                qty_coin = float(item["qty_coin_aligned"])
                conversion = convert_grid02_semantic_order_to_actual(self.pm_context, desired)
                request = self._build_limit_request(conversion, qty_coin, post_only=True)
                preview = await asyncio.to_thread(self.provider.preview_order, request)
                entries.append({"payload": request, "preview": preview})
                metas.append({"item": item, "conversion": conversion, "preview": preview})

            batch_response = await submit_order_once(
                asyncio.to_thread, self.provider.submit_limit_order_batch,
                entries,
                log_tag,
            )
        except FillEvidenceError:
            raise
        except Exception as exc:
            raise ValueError(normalize_prediction_market_submit_error(exc)) from exc

        rows = []
        if isinstance(batch_response, dict):
            rows = batch_response.get("results") or []
        if not isinstance(rows, list) or len(rows) != len(metas):
            raise unknown_order()

        results: list[Dict[str, Any]] = []
        for meta, row in zip(metas, rows):
            row_dict = row if isinstance(row, dict) else {"raw_response": row}
            preview = meta["preview"]
            order_id = str(
                row_dict.get("provider_order_id")
                or row_dict.get("orderID")
                or row_dict.get("orderId")
                or row_dict.get("id")
                or ""
            ).strip()
            results.append(
                {
                    **meta["conversion"],
                    **row_dict,
                    "order_id": order_id,
                    "qty_coin": float(getattr(preview, "target_shares", meta["item"]["qty_coin_aligned"]) or meta["item"]["qty_coin_aligned"]),
                    "order_qty": float(getattr(preview, "target_shares", meta["item"]["order_qty"]) or meta["item"]["order_qty"]),
                    "post_only": True,
                    "time_in_force": "GTC",
                    "response": row_dict,
                }
            )
        return results

    async def fetch_grid_order_snapshot(self, order_meta: Dict[str, Any], log_tag: str = "") -> Dict[str, Any]:
        order_id = str(order_meta.get("order_id") or "").strip()
        if not order_id:
            return {"status": "UNKNOWN", "filled_coin": 0.0, "avg_price": 0.0, "reason": "missing_order_id"}
        try:
            detail = await asyncio.to_thread(self.provider.get_order_details, order_id, self.account_id, log_tag)
        except Exception as exc:
            return {"status": "POLL_ERROR", "reason": normalize_prediction_market_submit_error(exc), "filled_coin": 0.0, "avg_price": 0.0}
        detail = detail if isinstance(detail, dict) else {}
        raw_status = _extract_order_status(detail)
        status = _normalize_order_status(raw_status) if raw_status else "UNKNOWN"
        order = detail.get("order")
        if isinstance(order, dict) and self.pm_context.provider_id == "hyperliquid":
            detail = {**order, **detail}
        filled_qty = extract_prediction_market_order_matched_qty(detail)
        if self.pm_context.provider_id == "polymarket":
            quantity_reported = filled_qty > 0 or grid_quantity_reported(detail.get("size_matched"))
        else:
            quantity_reported = filled_qty > 0 or (
                grid_quantity_reported(detail.get("origSz"))
                and grid_quantity_reported(detail.get("sz"))
                and decimal_from_grid02_pm_value(detail["sz"]) <= decimal_from_grid02_pm_value(detail["origSz"])
            )
        actual_avg_price = _extract_order_avg_price(detail, filled_qty)
        axis_avg_price = convert_grid02_actual_price_to_axis(
            self.pm_context,
            order_meta.get("actual_token_id"),
            actual_avg_price,
        )
        return {
            "status": status,
            "avg_price": axis_avg_price,
            "filled_coin": float(filled_qty),
            "quantity_reported": quantity_reported,
            "execution_identity": str(order_meta.get("execution_identity") or "maker"),
            "raw_status": raw_status,
            "terminal_reason": _find_text_by_keys(detail, "reason", "error", "errorMsg", "message"),
            "source": "REST",
            "order_id": order_id,
            "actual_avg_price": actual_avg_price,
            "actual_token_id": str(order_meta.get("actual_token_id") or "").strip(),
        }

    async def cancel_order(self, symbol: str, order_id: str, task_id: str = "") -> Dict[str, Any]:
        try:
            try:
                result = await asyncio.to_thread(
                    self.provider.cancel_order,
                    order_id,
                    self.account_id,
                    task_id,
                    symbol,
                )
            except TypeError:
                result = await asyncio.to_thread(self.provider.cancel_order, order_id, self.account_id, task_id)
        except Exception as exc:
            raise ValueError(normalize_prediction_market_submit_error(exc)) from exc
        return result if isinstance(result, dict) else {"raw_response": result}

    async def cancel_orders(self, order_ids: list[str], log_tag: str = "") -> Dict[str, Any]:
        try:
            result = await asyncio.to_thread(self.provider.cancel_orders, order_ids, self.account_id, log_tag)
        except Exception as exc:
            raise ValueError(normalize_prediction_market_submit_error(exc)) from exc
        return result if isinstance(result, dict) else {"raw_response": result}

    async def execute_direct_order(
        self,
        *,
        side: str,
        action: str,
        qty_coin: float,
        log_tag: str = "",
    ) -> tuple[float, float]:
        position_side = _grid_position_side_from_order(side, action)
        if not position_side:
            raise ValueError(fi18n('ui.backend.text.grid02_prediction_market_semantics_execute_direct_order_001'))
        current_price = await self.get_mark_price(self.pm_context.axis_token_id)
        desired = {
            "side": str(side or "").strip().upper(),
            "action": str(action or "").strip().upper(),
            "price": current_price,
            "position_side": position_side,
        }
        conversion = convert_grid02_semantic_order_to_actual(self.pm_context, desired)
        request = self._build_market_request(conversion, qty_coin)
        try:
            preview = await asyncio.to_thread(self.provider.preview_order, request)
            response = await submit_order_once(asyncio.to_thread, self.provider.submit_order, request, preview, log_tag)
        except FillEvidenceError:
            raise
        except Exception as exc:
            raise ValueError(normalize_prediction_market_submit_error(exc)) from exc

        order_id = ""
        if isinstance(response, dict):
            order_id = str(response.get("provider_order_id") or response.get("orderID") or response.get("id") or "").strip()
        filled_qty, actual_price = pm_extract_fill_snapshot(response)
        raw_status = _extract_order_status(response) if isinstance(response, dict) else ""
        if order_id:
            for attempt in range(2):
                if attempt:
                    await asyncio.sleep(0.5)
                try:
                    detail = await asyncio.to_thread(self.provider.get_order_details, order_id, self.account_id, log_tag)
                except Exception:
                    continue
                if not isinstance(detail, dict):
                    continue
                raw_status = _extract_order_status(detail) or raw_status
                matched_qty = extract_prediction_market_order_matched_qty(detail)
                filled_qty, actual_price = merge_fill_evidence(
                    filled_qty, actual_price, matched_qty, _extract_order_avg_price(detail, matched_qty),
                )
                if filled_qty > 0 and actual_price > 0:
                    break
        if not filled_qty and _normalize_order_status(raw_status) in {"CANCELLED", "FAILED"}:
            return 0.0, 0.0
        axis_price = convert_grid02_actual_price_to_axis(
            self.pm_context,
            conversion["actual_token_id"],
            actual_price,
        )
        require_confirmed_fill(order_id, filled_qty, axis_price)
        return float(filled_qty), axis_price
