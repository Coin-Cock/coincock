"""Prediction-market dynamic BTD orders using market prechecks and remaining-quantity rules."""

import asyncio
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR

from methods.method_prediction_market_target import extract_prediction_market_order_matched_qty
from predictionMarkets.models import PredictionMarketInstrumentInput, PredictionMarketOrderPreviewRequest
from strategies.btd_dynamic import BTDDynamicOrder, ZERO
from strategies.pm_fill_accounting import require_pm_fill, merge_pm_fill
from exchanges.fill_confirmation import FillEvidenceError, explicit_zero_fill, unknown_order
from exchanges.order_outcome import submit_order_once
from strategies.pm_shared import (
    PM_TASK_COMPLETION_RATIO, pm_apply_preview_target_rules, pm_extract_order_detail_avg_price,
    pm_mark_hl_rate_limit_risk,
)


class PMBTDDynamicOrder(BTDDynamicOrder):
    def __init__(self, task_id, task, params, ctx, snapshot, cancel_event):
        self.ctx = ctx
        tick = snapshot.get("tick_size") if isinstance(snapshot, dict) else getattr(snapshot, "tick_size", None)
        super().__init__(task_id, task, params, None, {
            "symbol": ctx.token_id, "tick_size": tick or .01,
        }, cancel_event)
        self.native_edit = False

    def rounded_price(self, trigger):
        tick = Decimal(str(self.info["tick_size"]))
        rounding = ROUND_FLOOR if self.params["side"] == "BUY" else ROUND_CEILING
        price = (Decimal(str(trigger)) / tick).to_integral_value(rounding=rounding) * tick
        return price if tick <= price <= Decimal(1) - tick else ZERO

    def remaining_quantity(self, price):
        amount = Decimal(str(self.params["amount"]))
        return max(ZERO, (amount - self.value) / price if self.params["orderMode"] == "BY_QUOTE"
                   else amount - self.filled)

    def fill_state(self):
        if self.filled <= 0:
            return "NONE"
        target = Decimal(str(self.stats.get("target_qty", 0)))
        return "FULL" if target > 0 and self.filled / target >= PM_TASK_COMPLETION_RATIO else "PARTIAL"

    async def snapshot(self):
        row = await asyncio.to_thread(
            self.ctx.provider.get_order_details, self.oid, self.ctx.account_id, self.log_tag,
        )
        status = str(row.get("status") or row.get("state") or row.get("orderStatus") or "").upper()
        mapped = {
            "FILLED": "closed", "MATCHED": "closed", "COMPLETED": "closed", "EXECUTED": "closed",
            "CANCELLED": "canceled", "CANCELED": "canceled", "EXPIRED": "expired",
            "REJECTED": "rejected", "INVALID": "rejected", "FAILED": "rejected",
            "OPEN": "open", "LIVE": "open", "NEW": "open", "PARTIALLY_FILLED": "open",
            "PENDING": "open", "PLACED": "open",
        }.get(status, "unknown")
        quantity, average = extract_prediction_market_order_matched_qty(row), pm_extract_order_detail_avg_price(row)
        ledger = self.orders[str(self.oid)]
        quantity, average = merge_pm_fill(
            ledger["filled"], ledger["value"] / ledger["filled"] if ledger["filled"] else 0,
            quantity, average,
        )
        if mapped in {"closed", "canceled", "expired", "rejected"}:
            try:
                if mapped != "closed" and quantity <= 0 and not (
                    explicit_zero_fill(row) or explicit_zero_fill(row.get("order"))
                ):
                    raise unknown_order(self.oid)
                quantity, average = await require_pm_fill(
                    self.oid, quantity, average,
                    lambda: asyncio.to_thread(self.ctx.provider.get_order_details, self.oid, self.ctx.account_id, self.log_tag),
                    lambda detail: (extract_prediction_market_order_matched_qty(detail), pm_extract_order_detail_avg_price(detail)),
                    expects_fill=mapped == "closed" or quantity > 0,
                )
            except FillEvidenceError as exc:
                ledger.update(filled=Decimal(str(exc.quantity)), value=Decimal(str(exc.quantity * exc.average)))
                self.sync()
                self.fill_error = exc
                self.oid = None
                raise
        return {"status": mapped, "filled_coin": quantity, "average": average}

    async def cancel_request(self):
        extra = {"token_id": self.ctx.token_id} if self.ctx.provider.provider_id == "hyperliquid" else {}
        await asyncio.to_thread(
            self.ctx.provider.cancel_order, self.oid, self.ctx.account_id, self.log_tag, **extra,
        )

    async def passive_price(self, price):
        snapshot = await asyncio.to_thread(
            self.ctx.provider.fetch_market_snapshot, self.ctx.token_id, self.ctx.account_id,
        )
        key = "best_ask" if self.params["side"] == "BUY" else "best_bid"
        opposite = snapshot.get(key) if isinstance(snapshot, dict) else getattr(snapshot, key, None)
        if opposite is None or Decimal(str(opposite)) <= 0:
            return False
        return price < Decimal(str(opposite)) if self.params["side"] == "BUY" else price > Decimal(str(opposite))

    async def place(self, price, quantity):
        request = PredictionMarketOrderPreviewRequest(
            provider_id=self.ctx.provider.provider_id, account_id=self.ctx.account_id,
            instrument=PredictionMarketInstrumentInput(
                raw_identifier=self.ctx.token_id, token_id=self.ctx.token_id,
                outcome=self.ctx.outcome_side or None,
            ),
            side=self.params["side"], execution_mode="LIMIT", validity_type="GTC", post_only=True,
            amount=float(quantity), order_mode="BY_BASE", limit_price=float(price), feed_mode="SAVER",
        )
        preview = await asyncio.to_thread(self.ctx.provider.preview_order, request)
        preview, target, _notional, _rules = await pm_apply_preview_target_rules(
            self.ctx, preview, side=self.params["side"], amount=float(quantity), order_mode="BY_BASE",
            log_tag=self.log_tag, fetch_position_for_sell=self.params["side"] == "SELL",
        )
        self.stats["target_qty"] = float(self.filled + Decimal(str(target)))
        self.stats["target_shares"] = self.stats["target_qty"]
        self.task["warnings"] = list(getattr(preview, "warnings", []) or [])
        if self.cancel_event.is_set():
            return None
        try:
            response = await submit_order_once(asyncio.to_thread, self.ctx.provider.submit_order, request, preview, self.log_tag)
        except Exception as exc:
            pm_mark_hl_rate_limit_risk(self.task, exc)
            raise
        oid = response.get("provider_order_id") or response.get("order_id") or response.get("id")
        if not oid:
            raise unknown_order()
        self.task["provider_order_id"] = str(oid)
        return str(oid)
