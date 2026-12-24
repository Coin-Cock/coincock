
from exchanges.chase_remainder import ChaseRemainder
from exchanges.chase_timing import LocalChaseTiming
from exchanges.contract_order_rules import get_contract_order_rules
from exchanges.core.fill_progress import ChaseFillProgress
from exchanges.fill_confirmation import FillEvidenceError, OrderExecutionCancelled, market_order_status, unknown_order
from exchanges.order_recovery import confirm_order
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
import asyncio
from exchanges.order_errors import is_insufficient_funds_error, is_post_only_rejection
from strategies.order_submission import submit_prepared_order
from decimal import Decimal

from exchanges.core import aggregate_execution_identity, extract_execution_identity
from exchanges.quantity import driver_to_coin_quantity
from exchanges.utils import adjust_price, adjust_quantity, dlog
from ._fills import gate_driver_fill_snapshot


class GateIOExecutionMixin:
    async def execute_order(
        self,
        symbol,
        side,
        action,
        amount,
        mode,
        timeout,
        timeout_behavior,
        step_size,
        tick_size,
        task_id,
        cancel_event,
        chase_interval,
        reference_price_provider=None,
        fill_update=None,
        order_market_info=None,
    ):
        self.order_margin_mode()
        self.set_last_execution_report()

        def _fmt_qty(value):
            try:
                text = format(Decimal(str(value)), "f")
                if "." in text:
                    text = text.rstrip("0").rstrip(".")
                return text or "0"
            except Exception:
                return str(value)

        client = self.client
        market_info = await get_contract_order_rules(self, symbol, order_market_info)
        symbol = market_info["symbol"]
        step_size = market_info["driver_step_size"]
        coin_step_size = market_info.get("step_size") or step_size
        tick_size = market_info.get("tick_size") or tick_size

        def _driver_to_coin_log_qty(driver_qty):
            return driver_to_coin_quantity(self, driver_qty, market_info)

        def _extract_gate_fill_snapshot(order):
            return gate_driver_fill_snapshot(order, market_info)

        side = str(side or "").lower()
        final_qty = adjust_quantity(amount, step_size)
        dlog(
            task_id,
            log_message(
                'exchanges_futures_gateio_execution.execute_order_15',
                f"{_fmt_qty(_driver_to_coin_log_qty(final_qty))}",
                f"{coin_step_size}",
            ),
        )

        if final_qty <= 0:
            return 0.0, 0.0

        params = {}
        if action == "CLOSE":
            params["reduceOnly"] = True

        async def _resolve_market_order_fill(order_obj):
            order_data = order_obj if isinstance(order_obj, dict) else {}
            order_id = str(order_data.get("id") or "").strip()
            filled_now, avg_now = _extract_gate_fill_snapshot(order_data)
            if not order_id:
                raise unknown_order(quantity=filled_now, average=avg_now)
            snapshot, filled_now, avg_now = await confirm_order(
                order_id, lambda: client.fetch_order(order_id, symbol, params={"include_execution_identity": False}), _extract_gate_fill_snapshot,
                initial=order_data, cancel=lambda: client.cancel_order(order_id, symbol),
                task_id=task_id, cancel_event=cancel_event,
            )
            status_now = market_order_status(snapshot)
            execution_identity = extract_execution_identity(snapshot) or extract_execution_identity(order_data)
            return filled_now, avg_now, status_now, execution_identity

        if mode == "MARKET":
            try:
                order = await submit_prepared_order(client.create_order, symbol, "market", side, final_qty, params=params)
                filled, price, status, execution_identity = await _resolve_market_order_fill(order)
                if filled > 0:
                    self.set_last_execution_report(execution_identity=execution_identity or "taker")
                    dlog(
                        task_id,
                        log_message(
                            'exchanges_futures_gateio_execution.execute_order_14',
                            f"{_fmt_qty(_driver_to_coin_log_qty(filled))}",
                            f"{_fmt_qty(_driver_to_coin_log_qty(max(final_qty - filled, 0.0)))}",
                        ),
                    )
                return filled, price
            except Exception as exc:
                dlog(task_id, log_message('exchanges_futures_gateio_execution.execute_order_13', f"{exc}"))
                raise

        if mode == "LIMIT_CHASE":
            chase_timing = LocalChaseTiming(timeout, cancel_event)
            remainder_order = ChaseRemainder(self, market_info, action)
            remaining_qty = final_qty
            total_filled = 0.0
            current_order_id = None
            current_order_snapshot = 0.0
            last_placed_price = None
            execution_fills = []
            fill_progress = ChaseFillProgress(fill_update)
            params["postOnly"] = True
            status_poll_interval = 1.0
            reprice_interval = max(float(chase_interval), 0.0)
            next_reprice_ts = 0.0
            quick_retry_delay = 0.1

            def _get_loop_wait_seconds():
                wait_s = status_poll_interval
                if current_order_id and next_reprice_ts > 0:
                    remain = next_reprice_ts - asyncio.get_running_loop().time()
                    if remain > 0:
                        wait_s = min(wait_s, max(remain, 0.05))
                return max(wait_s, 0.05)

            async def reconcile(finalize=False):
                nonlocal current_order_id, current_order_snapshot, remaining_qty, total_filled, next_reprice_ts
                order_id = current_order_id
                priced, value = fill_progress.orders.get(order_id, (0, 0))
                price = value / priced if priced and priced == current_order_snapshot else 0
                try:
                    row, qty, avg = await confirm_order(
                        order_id, lambda: client.fetch_order(order_id, symbol, params={"include_execution_identity": False}), _extract_gate_fill_snapshot,
                        cancel=lambda: client.cancel_order(order_id, symbol), monitor=True, finalize=finalize,
                        known=(current_order_snapshot, price), task_id=task_id, cancel_event=cancel_event,
                        propagate_cancel_before_settlement=True,
                    )
                except asyncio.CancelledError as exc:
                    raise OrderExecutionCancelled() from exc
                except FillEvidenceError:
                    current_order_id = None
                    raise
                delta = qty - current_order_snapshot
                if delta > 0:
                    execution_fills.append({
                        "qty": delta, "avg_price": avg,
                        "execution_identity": extract_execution_identity(row) or "maker",
                    })
                    total_filled += delta
                    remaining_qty = adjust_quantity(max(remaining_qty - delta, 0.0), step_size)
                    current_order_snapshot = qty
                fill_progress.update(total_filled, order_id, qty, avg)
                status = market_order_status(row)
                if status in {"FILLED", "CANCELLED", "FAILED"}:
                    current_order_id = None
                    current_order_snapshot = 0.0
                    next_reprice_ts = 0.0
                return status

            try:
                while True:
                    if chase_timing.stopped:
                        break

                    try:
                        if current_order_id and await reconcile() == "FILLED":
                            break

                        if remaining_qty <= 0:
                            break

                        if current_order_id and asyncio.get_running_loop().time() < next_reprice_ts:
                            await chase_timing.wait(_get_loop_wait_seconds())
                            continue

                        raw_price = await chase_timing.read_price(
                            reference_price_provider, side, log=lambda message: dlog(task_id, message),
                        )
                        if chase_timing.stopped:
                            break
                        if raw_price <= 0:
                            await chase_timing.wait(_get_loop_wait_seconds())
                            continue
                        price_adj = adjust_price(raw_price, tick_size)
                        if last_placed_price and remainder_order.below_minimum(adjust_quantity(remaining_qty, step_size), price_adj):
                            if current_order_id:
                                await chase_timing.wait(status_poll_interval)
                                continue
                            if remainder_order.finish_if_below_minimum(adjust_quantity(remaining_qty, step_size), price_adj, total_filled):
                                break

                        should_place = True
                        if current_order_id:
                            if last_placed_price and abs(price_adj - last_placed_price) < 1e-10:
                                should_place = False
                            else:
                                await reconcile(finalize=True)
                                if remainder_order.finish_if_below_minimum(adjust_quantity(remaining_qty, step_size), price_adj, total_filled):
                                    break

                        if chase_timing.stopped:
                            break
                        if should_place:
                            qty_adj = adjust_quantity(remaining_qty, step_size)
                            if qty_adj > 0:
                                try:
                                    order = await client.create_order(symbol, "limit", side, qty_adj, price_adj, params=params)
                                    current_order_id = order["id"]
                                    last_placed_price = price_adj
                                    current_order_snapshot = 0.0
                                    dlog(task_id, log_message('exchanges_futures_gateio_execution.execute_order_09', f"{price_adj}"))
                                    next_reprice_ts = asyncio.get_running_loop().time() + reprice_interval
                                    await chase_timing.wait(quick_retry_delay)
                                    continue
                                except FillEvidenceError:
                                    raise
                                except Exception as exc:
                                    if remainder_order.finish_if_rejected(exc, total_filled):
                                        break
                                    msg = str(exc).upper()
                                    if is_post_only_rejection(exc, context="gateio_chase"):
                                        dlog(task_id, log_message('exchanges_futures_gateio_execution.execute_order_08'))
                                        await chase_timing.wait(quick_retry_delay)
                                        continue
                                    if "REDUCE_EXCEEDED" in msg or "EMPTY POSITION" in msg:
                                        dlog(task_id, log_message('exchanges_futures_gateio_execution.execute_order_07'))
                                        break
                                    if "NOTIONAL" in msg or "MIN" in msg or is_insufficient_funds_error(exc, context="gateio_chase"):
                                        raise
                                    if "INVALID" in msg:
                                        raise
                                    dlog(task_id, log_message('exchanges_futures_gateio_execution.execute_order_06', f"{exc}"))
                                    await chase_timing.wait(0.5)
                                    continue

                        if current_order_id:
                            next_reprice_ts = asyncio.get_running_loop().time() + reprice_interval
                        await chase_timing.wait(_get_loop_wait_seconds())
                    except FillEvidenceError:
                        raise
                    except Exception as exc:
                        msg = str(exc).lower()
                        if "invalid" in msg and ("key" in msg or "signature" in msg or "forbidden" in msg):
                            raise
                        if is_post_only_rejection(exc, context="gateio_chase"):
                            await chase_timing.wait(quick_retry_delay)
                            continue
                        if "notional" in msg or is_insufficient_funds_error(exc, context="gateio_chase"):
                            raise
                        dlog(task_id, log_message('exchanges_futures_gateio_execution.execute_order_05', f"{exc}"))
                        await chase_timing.wait(1)
            finally:
                timed_out = chase_timing.expired
                if current_order_id:
                    await reconcile(finalize=True)

            is_manual_cancel = cancel_event and cancel_event.is_set()
            if remaining_qty > 0 and not is_manual_cancel:
                if timed_out:
                    behavior_str = fi18n('ui.backend.text.execution_execute_order_016') if timeout_behavior == "TAKER" else fi18n('ui.backend.text.execution_execute_order_017')
                    dlog(task_id, log_message(
                        'exchanges_futures_gateio_execution.execute_order_04',
                        f"{timeout - chase_timing.remaining:.1f}",
                        f"{timeout}",
                        f"{behavior_str}",
                    ))

            if timed_out and not remainder_order.finished and remaining_qty > 0 and not is_manual_cancel and timeout_behavior == "TAKER":
                try:
                    fb_qty = adjust_quantity(remaining_qty, step_size)
                    if fb_qty > 0:
                        fb_params = {}
                        if action == "CLOSE":
                            fb_params["reduceOnly"] = True
                        order = await submit_prepared_order(client.create_order, symbol, "market", side, fb_qty, params=fb_params)
                        filled, price_val, _, execution_identity = await _resolve_market_order_fill(order)
                        if filled > 0:
                            execution_fills.append(
                                {
                                    "qty": filled,
                                    "avg_price": price_val,
                                    "execution_identity": execution_identity or "taker",
                                }
                            )
                            total_filled += filled
                            fill_progress.update(total_filled, "taker", filled, price_val)
                            dlog(task_id, log_message(
                                'exchanges_futures_gateio_execution.execute_order_03',
                                f"{_fmt_qty(_driver_to_coin_log_qty(filled))}",
                            ))
                        else:
                            dlog(task_id, log_message('exchanges_futures_gateio_execution.execute_order_02'))
                except FillEvidenceError:
                    raise
                except Exception as exc:
                    dlog(task_id, log_message('exchanges_futures_gateio_execution.execute_order_01', f"{exc}"))

            avg = fill_progress.average(total_filled)
            self.set_last_execution_report(
                execution_identity=aggregate_execution_identity(item.get("execution_identity") for item in execution_fills),
                fills=execution_fills,
            )
            return total_filled, avg

        self.set_last_execution_report()
        return 0.0, 0.0
