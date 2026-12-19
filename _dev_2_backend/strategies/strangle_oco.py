"""Exchange OCO settlement and reduce-only recovery for Strangle."""

import asyncio
from dataclasses import dataclass
from decimal import Decimal

from exchanges.core.fill_progress import complete_fill_average, execution_priced_fill
from exchanges.fill_confirmation import (
    FillEvidenceError, explicit_zero_fill, merge_fill_evidence, order_outcome_scope,
    positive_fill_value,
)
from exchanges.fill_units import payload_filled_coin
from exchanges.order_outcome import is_confirmed_rejection
from main_app.log_text import log_message
from methods.method_child_rollup import upsert_child_step
from strategies.exchange_conditional_runtime import query_exchange_conditional_status


TERMINAL = {"FILLED", "CANCELLED", "FAILED"}
POLL_SECONDS = 1.0


@dataclass
class Leg:
    order_id: str
    target: float
    quantity: float = 0.0
    average: float = 0.0
    status: str = "WAITING"
    child_id: str = ""
    identity: str = ""
    fill_time: float = 0.0
    settled: bool = False

    def remember(self, quantity, average):
        self.quantity, self.average = merge_fill_evidence(
            self.quantity, self.average, quantity, average,
        )


async def read_leg(adapter, symbol, info, leg, *, conditional=True):
    try:
        snapshot = await query_exchange_conditional_status(
            adapter, symbol, leg.order_id, market_info=info, conditional=conditional,
            known_quantity=leg.quantity, known_average=leg.average,
        )
    except FillEvidenceError as exc:
        leg.remember(exc.quantity, exc.average)
        raise

    leg.remember(snapshot["filled_qty"], snapshot["avg_price"])
    leg.status = snapshot["normalized_status"]
    leg.child_id = snapshot["child_order_id"] or leg.child_id
    leg.identity = snapshot["execution_identity"] or leg.identity
    payload = snapshot["info"]
    raw = payload.get("info")
    for source in (payload, raw):
        if not isinstance(source, dict):
            continue
        for key in ("first_fill_time", "firstFillTime", "triggerTime", "triggeredTime", "triggeredAt", "triggerTs"):
            stamp = positive_fill_value(source.get(key))
            if stamp:
                timestamp = stamp * 1000 if stamp < 10**11 else stamp
                leg.fill_time = min(leg.fill_time or timestamp, timestamp)
                break
    leg.settled = leg.status in TERMINAL and payload.get("fill_quantity_confirmed") is not False and (
        (leg.quantity > 0 and leg.average > 0 and payload_filled_coin(payload, market_info=info) >= leg.quantity)
        or (leg.status != "FILLED" and (
            explicit_zero_fill(payload)
            or (conditional and payload.get("triggered") is False and not leg.child_id)
        ))
    )


async def cancel_leg(adapter, symbol, leg, side, log):
    cancel_parent = getattr(adapter, "cancel_conditional_order", None) or adapter.cancel_order
    targets = {leg.order_id: cancel_parent}
    if leg.child_id and leg.child_id != leg.order_id:
        targets[leg.child_id] = adapter.cancel_order
    for order_id, cancel in targets.items():
        try:
            await cancel(symbol, order_id)
        except Exception as exc:
            log(log_message("strategies_strangle.oco_cancel_retry", side, order_id, str(exc)))


def record_open(stats, side, leg, label, unit, accidental):
    prefix = side.lower()
    stats.update({
        f"{prefix}_filled_qty": leg.quantity,
        f"{prefix}_filled_price": leg.average,
        f"{prefix}_status": (
            "FILLED" if leg.status == "FILLED" and leg.settled else
            "PARTIAL" if leg.quantity > 0 and leg.settled else
            leg.status if leg.settled else "PENDING" if leg.status == "WAITING" else "RUNNING"
        ),
    })
    upsert_child_step(
        stats["child_step_records"], side, label=label,
        actual_qty=leg.quantity, target_qty=leg.target, unit=unit,
        state="FULL" if leg.status == "FILLED" and leg.settled else "PARTIAL" if leg.quantity else "NONE",
    )
    record = stats["child_step_records"][side]
    record.update(avg_price=leg.average, execution_identity=leg.identity)
    if accidental:
        record["fill_role"] = "ACCIDENTAL_OPEN"


async def settle_exchange_oco(
    *, adapter, symbol, info, task, cancel_event, order_ids, targets, unit,
    execute_close, side_label, log, poll_price, force_cancel=False,
    recover_opposite=True,
):
    legs = {side: Leg(str(order_id), targets[side]) for side, order_id in order_ids.items() if order_id}
    stats = task["realtime_stats"]
    winner = stats.get("first_filled_side") if not recover_opposite else None
    loser = None
    settled_close_qty = settled_close_value = Decimal(0)
    pending_close = None
    cancel_all = force_cancel
    awaiting_fill_order = False
    while legs:
        try:
            stats["current_price"] = await poll_price()
        except Exception:
            pass
        for side, leg in legs.items():
            if leg.settled and not awaiting_fill_order:
                continue
            try:
                await read_leg(adapter, symbol, info, leg)
            except Exception as exc:
                log(log_message("strategies_strangle.oco_query_retry", side, leg.order_id, str(exc)))

        if winner is None:
            filled = [side for side, leg in legs.items() if leg.quantity > 0]
            if filled:
                if recover_opposite and len(filled) == 2:
                    times = {legs[side].fill_time for side in filled}
                    if 0 in times or len(times) != 2:
                        if not awaiting_fill_order:
                            log(log_message("strategies_strangle.oco_fill_order_unknown"))
                        awaiting_fill_order = True
                    else:
                        awaiting_fill_order = False
                        filled.sort(key=lambda side: legs[side].fill_time)
                if not awaiting_fill_order:
                    winner = filled[0]
                    if recover_opposite:
                        loser = next((side for side in legs if side != winner), None)
                    stats.update(first_filled_side=winner, actual_filled_side=winner,
                                 actual_filled_direction=f"OPEN_{winner}", filled_direction=f"OPEN_{winner}")
                    if loser:
                        log(log_message("strategies_strangle.oco_winner", winner, loser))

        cancel_all = cancel_all or cancel_event.is_set() or awaiting_fill_order or (
            winner is None and any(leg.settled for leg in legs.values())
        )
        if winner:
            stats.update(filled_qty=legs[winner].quantity, filled_price=legs[winner].average)
        for side, leg in legs.items():
            record_open(stats, side, leg, side_label(side), unit, side == loser and leg.quantity > 0)
            if not leg.settled and (cancel_all or side == loser):
                await cancel_leg(adapter, symbol, leg, side, log)

        if loser and legs[loser].quantity > 0:
            leg = legs[loser]
            if not stats.get("oco_recovery"):
                stats["oco_recovery"] = {
                    "side": loser, "status": "SETTLING", "open_qty": leg.quantity,
                    "open_avg": leg.average, "close_qty": 0, "close_avg": 0,
                }
                log(log_message("strategies_strangle.oco_emergency_start", loser, leg.quantity))
            task["status"] = "SETTLING"
            target = Decimal(str(leg.quantity))

            if pending_close and pending_close.order_id != "--":
                try:
                    await read_leg(adapter, symbol, info, pending_close, conditional=False)
                except Exception as exc:
                    log(log_message("strategies_strangle.oco_query_retry", loser, pending_close.order_id, str(exc)))
                if pending_close.settled:
                    settled_close_qty += Decimal(str(pending_close.quantity))
                    settled_close_value += Decimal(str(pending_close.quantity)) * Decimal(str(pending_close.average))
                    pending_close = None

            remaining = target - settled_close_qty
            if remaining > 0 and pending_close is None:
                log(log_message("strategies_strangle.oco_emergency_submit", loser, str(remaining)))
                # The recovery order owns its evidence separately from the opening legs.
                token = order_outcome_scope.set({
                    "loop": asyncio.get_running_loop(), "cancel_event": asyncio.Event(), "error": None,
                })
                try:
                    result = await execute_close(loser, float(remaining))
                    quantity, _ = result
                    if quantity is None:
                        pending_close = Leg("--", float(remaining))
                        log(log_message("strategies_strangle.oco_emergency_unknown", loser, "--"))
                    else:
                        filled = Decimal(str(quantity))
                        average = complete_fill_average(quantity, *execution_priced_fill(result))
                        if filled > 0 and not positive_fill_value(average):
                            raise FillEvidenceError(None, quantity, average)
                        settled_close_qty += filled
                        settled_close_value += filled * Decimal(str(average or 0))
                except FillEvidenceError as exc:
                    pending_close = Leg(exc.order_id, float(remaining))
                    if getattr(exc, "quantity_in_coin", False):
                        pending_close.remember(exc.quantity, exc.average)
                    log(log_message("strategies_strangle.oco_emergency_unknown", loser, exc.order_id))
                except Exception as exc:
                    if not is_confirmed_rejection(exc):
                        pending_close = Leg("--", float(remaining))
                    log(log_message("strategies_strangle.oco_emergency_error", loser, str(exc)))
                finally:
                    order_outcome_scope.reset(token)

            closed = settled_close_qty >= target and pending_close is None and leg.settled
            quantity = settled_close_qty
            close_value = settled_close_value
            if pending_close and pending_close.average:
                quantity += Decimal(str(pending_close.quantity))
                close_value += Decimal(str(pending_close.quantity)) * Decimal(str(pending_close.average))
            average = float(close_value / quantity) if quantity > 0 else 0.0
            stats["oco_recovery"] = {
                "side": loser, "status": "COMPLETED" if closed else "SETTLING",
                "open_qty": leg.quantity, "open_avg": leg.average,
                "close_qty": float(quantity), "close_avg": average,
            }
            upsert_child_step(
                stats["child_step_records"], f"EMERGENCY_CLOSE_{loser}", label=side_label(loser),
                actual_qty=float(quantity), target_qty=leg.quantity, unit=unit,
                state="FULL" if closed else "PARTIAL" if quantity else "NONE", required=False,
            )
            stats["child_step_records"][f"EMERGENCY_CLOSE_{loser}"].update(
                avg_price=average, execution_identity="taker", fill_role="EMERGENCY_CLOSE",
            )
            if not closed:
                await asyncio.sleep(POLL_SECONDS)
                continue

        if not awaiting_fill_order and all(leg.settled for leg in legs.values()):
            if stats.get("oco_recovery"):
                log(log_message("strategies_strangle.oco_emergency_done", loser, str(settled_close_qty)))
            return
        await asyncio.sleep(POLL_SECONDS)
