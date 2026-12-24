
from exchanges.chase_remainder import ChaseRemainder
from exchanges.chase_timing import LocalChaseTiming
from exchanges.core.fill_progress import ChaseFillProgress
from exchanges.order_recovery import confirm_order
from exchanges.fill_confirmation import FillEvidenceError, OrderExecutionCancelled, unknown_order
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.order_errors import is_post_only_rejection
from exchanges.order_outcome import is_confirmed_rejection
import asyncio
from strategies.order_submission import submit_prepared_order

from exchanges.core import aggregate_execution_identity, extract_execution_identity
from exchanges.utils import adjust_price, adjust_quantity, dlog


class HyperliquidExecutionMixin:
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
        client = self.client
        self.set_last_execution_report()

        market_info = order_market_info
        try:
            market_info = order_market_info if order_market_info is not None else await self.get_market_info(symbol)
            symbol = market_info["symbol"]
            if market_info["step_size"]:
                step_size = market_info["step_size"]
            if market_info["tick_size"]:
                tick_size = market_info["tick_size"]
        except Exception as exc:
            if "Hyperliquid" in str(exc):
                raise
            symbol = str(symbol).replace("_", "/")
            dlog(task_id, log_message('exchanges_futures_hyperliquid_execution.execute_order_09', f"{exc}"))

        is_strict_open = action == "OPEN"
        is_flip_open = action == "FLIP_OPEN"
        if is_strict_open:
            await self._guard_one_way_open(symbol=symbol, side=side, action="OPEN", reduce_only=False)
        elif is_flip_open:
            dlog(task_id, log_message('exchanges_futures_hyperliquid_execution.execute_order_08'))

        side = str(side or "").lower()
        final_qty = adjust_quantity(amount, step_size)
        if final_qty <= 0:
            return 0.0, 0.0

        params = {}
        if action == "CLOSE":
            params["reduceOnly"] = True

        def safe_float(value, default=0.0):
            if value is None:
                return default
            try:
                return float(value)
            except Exception:
                return default

        def _filled_qty(order_data):
            extractor = getattr(self, "_extract_filled_qty", None)
            if callable(extractor):
                return extractor(order_data)
            return safe_float(order_data.get("filled") if isinstance(order_data, dict) else None, 0.0)

        async def confirm_market_fill(order):
            order_id = None
            filled = avg = 0.0
            try:
                order_id = order.get("id")
                if not order_id:
                    raise unknown_order()
                snapshot, filled, avg = await confirm_order(
                    order_id, lambda: client.fetch_order(order_id, symbol),
                    lambda row: (_filled_qty(row), self._extract_avg_price(row)), initial=order, task_id=task_id, cancel_event=cancel_event,
                    cancel=lambda: self.cancel_order(symbol, order_id, task_id), use_cancel_receipt=True,
                )
                execution_identity = extract_execution_identity(snapshot) or extract_execution_identity(order)
                return filled, avg, execution_identity
            except FillEvidenceError:
                raise
            except (Exception, asyncio.CancelledError) as exc:
                raise unknown_order(order_id, filled, avg) from exc

        if mode == "MARKET":
            curr_p = await self.get_mark_price(symbol)
            order = await submit_prepared_order(client.create_order, symbol, "market", side, final_qty, price=curr_p, params=params)
            filled, avg, execution_identity = await confirm_market_fill(order)
            self.set_last_execution_report(execution_identity=execution_identity or ("taker" if filled > 0 else ""))
            return filled, avg

        if mode == "LIMIT_CHASE":
            params["postOnly"] = True
            chase_timing = LocalChaseTiming(timeout, cancel_event)
            remainder_order = ChaseRemainder(self, market_info, action)
            remaining_qty = final_qty
            total_filled = 0.0
            current_order_id = None
            current_order_snapshot = 0.0
            last_placed_price = None
            execution_fills = []
            fill_progress = ChaseFillProgress(fill_update)
            status_poll_interval = 1.0
            reprice_interval = max(float(chase_interval), 2.0)
            next_reprice_ts = 0.0
            quick_retry_delay = 0.1

            def _get_loop_wait_seconds():
                wait_s = status_poll_interval
                if current_order_id and next_reprice_ts > 0:
                    remain = next_reprice_ts - asyncio.get_running_loop().time()
                    if remain > 0:
                        wait_s = min(wait_s, max(remain, 0.05))
                return max(wait_s, 0.05)

            async def _reconcile_current_order(finalize=False):
                nonlocal current_order_id, current_order_snapshot, total_filled, remaining_qty, next_reprice_ts
                order_id = current_order_id
                if not order_id:
                    return None

                priced_qty, value = fill_progress.orders.get(order_id, (0, 0))
                known_price = value / priced_qty if priced_qty and priced_qty == current_order_snapshot else 0
                try:
                    fetched, filled_now, price_val = await confirm_order(
                        order_id, lambda: client.fetch_order(order_id, symbol),
                        lambda row: (_filled_qty(row), self._extract_avg_price(row)), task_id=task_id, cancel_event=cancel_event,
                        cancel=lambda: self.cancel_order(symbol, order_id, task_id),
                        monitor=True, finalize=finalize, known=(current_order_snapshot, known_price), use_cancel_receipt=True, require_id=True,
                        propagate_cancel_before_settlement=True,
                    )
                except asyncio.CancelledError as exc:
                    raise OrderExecutionCancelled() from exc
                except FillEvidenceError:
                    current_order_id = None
                    raise
                latest_status = fetched.get("status")
                delta = filled_now - current_order_snapshot
                if delta > 0:
                    execution_fills.append(
                        {
                            "qty": delta,
                            "avg_price": price_val,
                            "execution_identity": extract_execution_identity(fetched) or "maker",
                        }
                    )
                    total_filled += delta
                    remaining_qty = adjust_quantity(max(remaining_qty - delta, 0.0), step_size)
                    current_order_snapshot = filled_now

                fill_progress.update(total_filled, order_id, filled_now, price_val)
                if finalize:
                    current_order_id = None
                    current_order_snapshot = 0.0
                    next_reprice_ts = 0.0

                return latest_status

            try:
                while True:
                    if chase_timing.stopped:
                        break

                    try:
                        if current_order_id:
                            status = await _reconcile_current_order()

                            if status == "closed":
                                current_order_id = None
                                break
                            if remaining_qty <= 0:
                                break
                            if status in ["canceled", "rejected"]:
                                current_order_id = None
                                current_order_snapshot = 0.0
                                next_reprice_ts = 0.0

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
                                await _reconcile_current_order(finalize=True)
                                if remainder_order.finish_if_below_minimum(adjust_quantity(remaining_qty, step_size), price_adj, total_filled):
                                    break
                                if current_order_id:
                                    should_place = False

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
                                    dlog(task_id, log_message('exchanges_futures_hyperliquid_execution.execute_order_05', f"{price_adj}"))
                                    next_reprice_ts = asyncio.get_running_loop().time() + reprice_interval
                                    await chase_timing.wait(quick_retry_delay)
                                    continue
                                except FillEvidenceError:
                                    raise
                                except Exception as exc:
                                    if remainder_order.finish_if_rejected(exc, total_filled):
                                        break
                                    msg = str(exc).lower()
                                    if "minimum value" in msg or "zero size" in msg:
                                        raise
                                    if "reduce only" in msg and "increase position" in msg:
                                        dlog(task_id, log_message('exchanges_futures_hyperliquid_execution.execute_order_04'))
                                        break
                                    if "429" in msg:
                                        await chase_timing.wait(2)
                                        continue
                                    if is_post_only_rejection(exc, context="hyperliquid_chase"):
                                        await chase_timing.wait(quick_retry_delay)
                                        continue
                                    dlog(task_id, log_message('exchanges_futures_hyperliquid_execution.execute_order_03', f"{exc}"))
                                    await chase_timing.wait(0.5)
                        if current_order_id:
                            next_reprice_ts = asyncio.get_running_loop().time() + reprice_interval
                        await chase_timing.wait(_get_loop_wait_seconds())
                    except FillEvidenceError:
                        raise
                    except Exception as exc:
                        msg = str(exc).lower()
                        if "signing" in msg or "address" in msg or "not authorized" in msg:
                            raise
                        if "minimum value" in msg or "zero size" in msg:
                            raise
                        dlog(task_id, log_message('exchanges_futures_hyperliquid_execution.execute_order_02', f"{exc}"))
                        await chase_timing.wait(1)
            finally:
                timed_out = chase_timing.expired
                if current_order_id:
                    await _reconcile_current_order(finalize=True)

            if current_order_id:
                raise RuntimeError(fi18n("ui.backend.text.order_cancel_unconfirmed", {"order": str(current_order_id)}))

            is_manual_cancel = cancel_event and cancel_event.is_set()
            if remaining_qty > 0 and not is_manual_cancel:
                if timed_out:
                    behavior_str = fi18n('ui.backend.text.execution_execute_order_016') if timeout_behavior == "TAKER" else fi18n('ui.backend.text.execution_execute_order_017')
                    dlog(task_id, log_message(
                        'exchanges_futures_hyperliquid_execution.execute_order_01',
                        f"{timeout - chase_timing.remaining:.1f}",
                        f"{timeout}",
                        f"{behavior_str}",
                    ))

            if timed_out and not remainder_order.finished and remaining_qty > 0 and not is_manual_cancel and timeout_behavior == "TAKER":
                try:
                    fb_qty = adjust_quantity(remaining_qty, step_size)
                    taker_params = params.copy()
                    taker_params.pop("postOnly", None)
                    curr_p = await self.get_mark_price(symbol)
                    order = await submit_prepared_order(client.create_order, symbol, "market", side, fb_qty, price=curr_p, params=taker_params)
                    filled, price_val, execution_identity = await confirm_market_fill(order)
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
                except FillEvidenceError:
                    raise
                except Exception as exc:
                    if not is_confirmed_rejection(exc):
                        raise
                    dlog(task_id, log_message('exchanges_futures_hyperliquid_execution.execute_order_06', f"{exc}"))

            avg = fill_progress.average(total_filled)
            self.set_last_execution_report(
                execution_identity=aggregate_execution_identity(item.get("execution_identity") for item in execution_fills),
                fills=execution_fills,
            )
            return total_filled, avg

        self.set_last_execution_report()
        return 0.0, 0.0
