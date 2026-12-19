"""BTD-specific dynamic Post-Only orders; prefer native amendments and confirm cancellation before replacement."""
from main_app.log_text import log_message
from exchanges.order_errors import is_post_only_rejection

import asyncio
from decimal import Decimal

from exchanges.fill_units import payload_filled_coin, payload_fill_avg_price
from exchanges.fill_confirmation import FillEvidenceError, explicit_zero_fill, fill_is_missing, merge_fill_evidence, unknown_order
from exchanges.order_outcome import submit_order_once
from exchanges.utils import adjust_price, dlog
from main_app.frontend_i18n import frontend_i18n as fi18n, frontend_i18n_keys, frontend_i18n_error_text
from methods.method_fill_target import build_fill_target, classify_fill_completion


ZERO = Decimal(0)
TERMINAL = {"closed", "canceled", "cancelled", "expired", "rejected"}




def is_unsupported_edit(exc):
    return isinstance(exc, (AttributeError, NotImplementedError)) or (
        "ui.backend.text.orders_edit_order_001" in frontend_i18n_keys(exc)
    ) or any(
        marker in frontend_i18n_error_text(exc).lower() for marker in (
            "edit_order is not supported", "editorder is not supported",
            "edit_order not supported", "amend not supported",
        )
    )


class BTDDynamicOrder:
    def __init__(self, task_id, task, params, adapter, info, cancel_event):
        self.task = task
        self.stats = task["realtime_stats"]
        self.params = params
        self.adapter = adapter
        self.info = info
        self.symbol = info["symbol"]
        self.cancel_event = cancel_event
        self.log_tag = f"BTD-{task_id[-6:]}"
        self.oid = None
        self.orders = {}
        self.price = ZERO
        self.quantity = ZERO
        self.done = False
        self.fill_error = None
        self.native_edit = not (
            params["exchange"] == "binance" and params["marketType"] == "SPOT"
        ) and callable(getattr(adapter, "edit_order", None))
        self.stats.update(active_order_id="", limit_price=0.0, dynamic_state="READY")

    @property
    def filled(self):
        return sum((row["filled"] for row in self.orders.values()), ZERO)

    @property
    def value(self):
        return sum((row["value"] for row in self.orders.values()), ZERO)

    def sync(self):
        filled = self.filled
        prices_ready = all(not row['filled'] or row['value'] > 0 for row in self.orders.values())
        avg = self.value / filled if filled and prices_ready else ZERO
        self.stats.update(
            active_order_id=str(self.oid or ""), limit_price=float(self.price),
            filled_qty=float(filled), filled_price=float(avg), avg_price=float(avg),
            filled_at=float(avg), fill_reconcile_source="dynamic_order_snapshot",
        )
        if filled:
            self.stats["execution_identity"] = "maker"
            self.stats["fills"] = [
                {"order_id": oid, "filled_qty": float(row["filled"]),
                 "avg_price": float(row["value"] / row["filled"]), "execution_identity": "maker"}
                for oid, row in self.orders.items() if row["filled"]
            ]

    def rounded_price(self, trigger):
        return Decimal(str(adjust_price(trigger, self.info["tick_size"])))

    def fail_task(self, error):
        error.fail_task(self.task)
        self.stats.update(
            fill_evidence_error=str(error),
            filled_qty=float(self.filled) if error.quantity > 0 else None,
            filled_price=0.0, avg_price=0.0, filled_at=0.0,
        )

    def remaining_quantity(self, price):
        amount = Decimal(str(self.params["amount"]))
        requested = ((amount - self.value) / price if self.params["orderMode"] == "BY_QUOTE"
                     else amount - self.filled)
        target = build_fill_target(
            self.adapter, max(ZERO, requested), exchange_id=self.params["exchange"],
            market_type=self.params["marketType"], action=self.params.get("action", ""),
            market_info=self.info, reference_price=float(price),
        )
        return Decimal(str(target["target_coin_qty"]))

    def fill_state(self):
        return classify_fill_completion(
            self.adapter, self.filled, self.stats.get("target_qty", 0), market_info=self.info,
        )

    async def snapshot(self):
        row = await self.adapter.fetch_order(self.oid, self.symbol)
        status = str(row.get('status', '')).lower()
        reported_quantity = payload_filled_coin(row, market_info=self.info)
        quantity = reported_quantity
        average = payload_fill_avg_price(row)
        ledger = self.orders[str(self.oid)]
        quantity, average = merge_fill_evidence(
            ledger['filled'], ledger['value'] / ledger['filled'] if ledger['filled'] else 0,
            quantity, average,
        )
        if status in TERMINAL and (
            reported_quantity < quantity
            or (fill_is_missing(quantity, average) and (status == "closed" or quantity > 0 or not explicit_zero_fill(row)))
        ):
            try:
                checked = await self.adapter.fetch_order(self.oid, self.symbol)
            except Exception:
                checked = {}
            checked = checked if isinstance(checked, dict) else {}
            if str(checked.get("status") or "").lower() in TERMINAL:
                reported_quantity = max(reported_quantity, payload_filled_coin(checked, market_info=self.info))
            quantity, average = merge_fill_evidence(quantity, average,
                payload_filled_coin(checked, market_info=self.info), payload_fill_avg_price(checked))
            if reported_quantity < quantity or (fill_is_missing(quantity, average) and (
                status == "closed" or quantity > 0 or not (
                    str(checked.get("status") or "").lower() in TERMINAL - {"closed"} and explicit_zero_fill(checked)
                )
            )):
                self.orders[str(self.oid)].update(filled=Decimal(str(quantity)), value=Decimal(str(quantity * average)))
                self.sync()
                self.fill_error = unknown_order(self.oid, quantity, average, quantity_in_coin=True)
                self.oid = None
                raise self.fill_error
        return {**row, 'filled_coin': quantity, 'average': average}

    def record(self, row, *, order_id=None):
        status = str(row.get("status", "unknown")).lower()
        if status not in TERMINAL | {"open", "new", "partially_filled"}:
            raise ValueError(fi18n("strategy.strategy_btd.text.dynamic_order_unconfirmed"))
        ledger = self.orders[str(order_id or self.oid)]
        filled = Decimal(str(payload_filled_coin(row, market_info=self.info)))
        average = Decimal(str(payload_fill_avg_price(row)))
        if filled >= ledger["filled"]:
            ledger["filled"] = filled
            if filled and average > 0:
                ledger["value"] = filled * average
            elif filled:
                ledger["value"] = ZERO
        self.sync()
        return status

    async def poll(self):
        if not self.oid:
            return self.done
        status = self.record(await self.snapshot())
        if status in TERMINAL:
            self.oid = None
            self.sync()
            if self.filled:
                self.done = True
        elif self.fill_state() == "FULL":
            await self.cancel_confirmed()
            self.done = True
        return self.done

    async def cancel_request(self):
        await self.adapter.cancel_order(self.symbol, self.oid)

    async def cancel_confirmed(self):
        if self.fill_error:
            raise self.fill_error
        if not self.oid:
            return
        # Cancellation can race with fills; release the original order identity only after confirmed terminal reconciliation.
        last_error = None
        for attempt in range(3):
            status = "unknown"
            try:
                status = self.record(await self.snapshot())
            except FillEvidenceError:
                raise
            except Exception as exc:
                last_error = exc
            try:
                if status not in TERMINAL:
                    try:
                        await self.cancel_request()
                    except Exception as exc:
                        last_error = exc
                    status = self.record(await self.snapshot())
                if status in TERMINAL:
                    self.oid = None
                    self.sync()
                    return
            except FillEvidenceError:
                raise
            except Exception as exc:
                last_error = exc
            if attempt < 2:
                await asyncio.sleep(1)
        ledger = self.orders[str(self.oid)]
        filled = ledger["filled"]
        raise unknown_order(self.oid, filled, ledger["value"] / filled if filled else 0, quantity_in_coin=True) from last_error

    async def passive_price(self, price):
        book = await self.adapter.fetch_order_book(self.symbol, limit=5)
        side = "asks" if self.params["side"] == "BUY" else "bids"
        rows = book.get(side) or []
        if not rows or Decimal(str(rows[0][0])) <= 0:
            return False
        opposite = Decimal(str(rows[0][0]))
        return price < opposite if self.params["side"] == "BUY" else price > opposite

    async def place(self, price, quantity):
        return await self.adapter.place_limit_common(
            self.symbol, self.params["side"], float(quantity), float(price),
            action=self.params.get("action", ""), timeInForce="GTC", postOnly=True,
        )

    async def edit(self, price, quantity):
        return await self.adapter.edit_order(
            self.symbol, self.oid, self.params["side"], float(quantity), float(price),
        )

    async def maintain(self, trigger):
        if self.done or self.cancel_event.is_set():
            return
        price = self.rounded_price(trigger)
        if not price.is_finite() or price <= 0:
            self.stats["dynamic_state"] = "WAITING_PRICE"
            return
        if self.oid and price == self.price:
            return
        if not await self.passive_price(price):
            self.stats["dynamic_state"] = "WAITING_PASSIVE"
            return
        if self.cancel_event.is_set():
            return
        remaining = self.remaining_quantity(price)
        if remaining <= 0:
            if self.filled:
                await self.cancel_confirmed()
                self.done = True
                return
            raise ValueError(fi18n("ui.backend.text.order_amount_below_exchange_min"))
        if self.oid and self.native_edit:
            target_quantity = self.filled + remaining
            quantity = (remaining if self.params["exchange"] == "hyperliquid"
                        else remaining + self.orders[str(self.oid)]["filled"])
            previous = str(self.oid)
            previous_filled = self.orders[previous]["filled"]
            try:
                new_id, _response = await self.edit(price, quantity)
            except FillEvidenceError:
                raise
            except Exception as exc:
                if any(marker in str(exc).lower() for marker in (
                    "no need to modify", "not modified", "no modification", "code=-5027", "34040",
                )):
                    self.price, self.quantity = price, quantity
                    self.sync()
                    return
                if is_unsupported_edit(exc):
                    self.native_edit = False
                    dlog(self.log_tag, log_message('strategies_btd_dynamic.maintain_04', f"{exc}"))
                else:
                    # Keep and reconcile the original order after amendment failure; failure does not prove the order is absent.
                    await self.poll()
                    self.stats["dynamic_state"] = "EDIT_RETRY"
                    dlog(self.log_tag, log_message('strategies_btd_dynamic.maintain_03', f"{exc}"))
                    return
            else:
                if not new_id:
                    raise unknown_order(self.oid)
                self.oid = str(new_id)
                if self.oid != previous:
                    self.orders[self.oid] = {"filled": ZERO, "value": ZERO}
                    self.record(await self.adapter.fetch_order(previous, self.symbol), order_id=previous)
                self.price, self.quantity = price, quantity
                self.stats["target_qty"] = float(target_quantity)
                if self.oid != previous and self.orders[previous]["filled"] > previous_filled:
                    await self.cancel_confirmed()
                    self.done = self.fill_state() == "FULL"
                    return
                self.stats["dynamic_state"] = "OPEN"
                self.sync()
                dlog(self.log_tag, log_message('strategies_btd_dynamic.maintain_02', f"{self.oid}", f"{quantity}", f"{price}"))
                return
        if self.oid:
            await self.cancel_confirmed()
            remaining = self.remaining_quantity(price)
            if self.cancel_event.is_set():
                return
            if remaining <= 0 or self.fill_state() == "FULL":
                self.done = True
                return
        self.stats["target_qty"] = float(self.filled + remaining)
        try:
            new_id = await submit_order_once(self.place, price, remaining)
        except FillEvidenceError:
            raise
        except Exception as exc:
            if not is_post_only_rejection(exc, context="btd_dynamic"):
                raise
            self.stats["post_only_reject_count"] = self.stats.get("post_only_reject_count", 0) + 1
            self.stats["dynamic_state"] = "WAITING_PASSIVE"
            return
        if not new_id:
            if self.cancel_event.is_set():
                return
            raise ValueError(fi18n("strategy.strategy_btd.text.dynamic_order_unconfirmed"))
        self.oid = str(new_id)
        self.orders[self.oid] = {"filled": ZERO, "value": ZERO}
        self.price, self.quantity = price, remaining
        self.stats["dynamic_state"] = "OPEN"
        self.sync()
        dlog(self.log_tag, log_message('strategies_btd_dynamic.maintain_01', f"{self.oid}", f"{remaining}", f"{price}"))

    async def close(self):
        try:
            await self.cancel_confirmed()
        except Exception:
            self.stats["dynamic_state"] = "CANCEL_UNCONFIRMED"
            raise
        self.sync()
        state = self.fill_state()
        if state == "FULL":
            self.task["status"] = "COMPLETED"
            self.stats["progress_phase"] = "LOCAL_FULL"
            self.task.pop("error", None)
            self.task["progress"] = fi18n("strategy.strategy_btd.text.execution_completed")
        elif self.filled:
            self.task["status"] = "PARTIAL"
            self.stats["progress_phase"] = "LOCAL_PARTIAL"
            self.task["error"] = fi18n("ui.backend.text.manual_stop_partial_filled" if self.cancel_event.is_set()
                                       else "ui.backend.text.execution_exception_partial")
        elif self.task.get("status") != "FAILED":
            self.task["status"] = "CANCELLED" if self.cancel_event.is_set() else "FAILED"
            self.task["error"] = fi18n("ui.backend.text.manual_stop" if self.cancel_event.is_set()
                                       else "ui.backend.text.not_filled")
