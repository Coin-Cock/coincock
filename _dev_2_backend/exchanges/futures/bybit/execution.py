
from exchanges.chase_remainder import ChaseRemainder
from exchanges.chase_timing import LocalChaseTiming
from exchanges.core.fill_progress import ChaseFillProgress
from exchanges.order_recovery import confirm_order
from exchanges.fill_confirmation import FillEvidenceError, OrderExecutionCancelled, market_order_status, unknown_order
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.order_errors import is_post_only_rejection
from exchanges.native_clients.bybit_contracts import BybitPositionModeError
import asyncio
from strategies.order_submission import submit_prepared_order
from decimal import Decimal
from math import isclose

from exchanges.core import aggregate_execution_identity, extract_execution_identity
from exchanges.utils import adjust_price, adjust_quantity, dlog


class BybitExecutionMixin:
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
        def _safe_float(value, default=0.0):
            try:
                return float(value)
            except Exception:
                return default

        self.set_last_execution_report()

        def _precision(raw_step):
            try:
                text = format(Decimal(str(raw_step)), "f")
            except Exception:
                text = str(raw_step or "").strip()
            if "." not in text:
                return 0
            text = text.rstrip("0").rstrip(".")
            if "." not in text:
                return 0
            return len(text.split(".", 1)[1])

        qty_precision = _precision(step_size)
        price_precision = _precision(tick_size)

        def _fmt_num(value, precision):
            try:
                numeric = float(value)
            except Exception:
                return str(value)
            text = f"{numeric:.{precision}f}"
            if "." in text:
                text = text.rstrip("0").rstrip(".")
            return text or "0"

        def _fmt_qty(value):
            return _fmt_num(value, qty_precision)

        def _fmt_price(value):
            return _fmt_num(value, price_precision)

        def _extract_bybit_fill_snapshot(order):
            if not isinstance(order, dict):
                return 0.0, 0.0
            info = order.get("info") if isinstance(order.get("info"), dict) else {}
            filled_qty = _safe_float(
                order.get("filled") or info.get("cumExecQty") or info.get("cumFilledQty"),
                0.0,
            )
            avg_price = _safe_float(order.get("average") or info.get("avgPrice"), 0.0)
            if avg_price <= 0 and filled_qty > 0:
                executed_value = _safe_float(info.get("cumExecValue"), 0.0)
                if executed_value > 0:
                    avg_price = executed_value / filled_qty
            return filled_qty, avg_price

        client = self.client
        side = side.lower()

        async def _fetch_order_execution_identity(order_id):
            try:
                trades = await client.fetch_my_trades(
                    symbol,
                    params={"orderId": order_id, "category": "linear"},
                )
            except Exception:
                trades = []
            return extract_execution_identity({"fills": trades})

        market_info = order_market_info
        try:
            market_info = order_market_info if order_market_info is not None else await self.get_market_info(symbol)
            symbol = market_info["symbol"]
            step_size = market_info["step_size"]
        except Exception:
            pass

        final_qty = adjust_quantity(amount, step_size)
        if final_qty <= 0:
            return 0.0, 0.0

        params = {"category": "linear"}
        if action == "OPEN":
            params["positionIdx"] = 1 if side == "buy" else 2
        elif action == "CLOSE":
            params["positionIdx"] = 1 if side == "sell" else 2
            params["reduceOnly"] = True

        if mode == "MARKET":
            order_id = None
            filled = avg_price = 0.0
            try:
                order = await submit_prepared_order(client.create_order, symbol, "market", side, final_qty, params=params)
                order_id = order.get("id")
                if not order_id:
                    raise unknown_order()

                async def supplement_trades(row, qty, price):
                    target = qty or (final_qty if market_order_status(row) == "FILLED" else 0)
                    if not target:
                        return None
                    trades = await client.fetch_my_trades(symbol, params={"orderId": order_id, "category": "linear"})
                    amount = sum(float(trade["amount"]) for trade in trades)
                    if amount > 0 and isclose(amount, target, rel_tol=1e-9):
                        return target, sum(float(t["amount"]) * float(t["price"]) for t in trades) / amount

                _, filled, avg_price = await confirm_order(
                    order_id, lambda: client.fetch_order(order_id, symbol, params={"category": "linear"}),
                    _extract_bybit_fill_snapshot, initial=order, task_id=task_id, cancel_event=cancel_event,
                    cancel=lambda: client.cancel_order(order_id, symbol, params={"category": "linear"}), enrich=supplement_trades,
                )
                if filled > 0:
                    self.set_last_execution_report(
                        execution_identity=await _fetch_order_execution_identity(order_id) or "taker",
                    )
                    dlog(task_id, log_message('exchanges_futures_bybit_execution.execute_order_14', f"{_fmt_qty(filled)}"))
                return filled, avg_price
            except FillEvidenceError:
                raise
            except asyncio.CancelledError as exc:
                if order_id:
                    raise unknown_order(order_id, filled, avg_price) from exc
                raise
            except Exception as exc:
                if order_id:
                    raise unknown_order(order_id, filled, avg_price) from exc
                msg = str(exc).lower()
                if "110017" in msg or "position is zero" in msg:
                    dlog(task_id, log_message('exchanges_futures_bybit_execution.execute_order_13'))
                    return 0.0, 0.0

                dlog(task_id, log_message('exchanges_futures_bybit_execution.execute_order_12', f"{exc}"))
                raise

        if mode == "LIMIT_CHASE":
            params["timeInForce"] = "PostOnly"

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

            async def _reconcile_current_order(finalize=False):
                nonlocal current_order_id, current_order_snapshot, total_filled, remaining_qty, next_reprice_ts
                order_id = current_order_id
                if not order_id:
                    return None

                priced_qty, value = fill_progress.orders.get(order_id, (0, 0))
                known_price = value / priced_qty if priced_qty and priced_qty == current_order_snapshot else 0
                try:
                    fetched, filled_now, price_val = await confirm_order(
                        order_id, lambda: client.fetch_order(order_id, symbol, params={"category": "linear"}),
                        _extract_bybit_fill_snapshot, task_id=task_id, cancel_event=cancel_event,
                        cancel=lambda: client.cancel_order(order_id, symbol, params={"category": "linear"}),
                        monitor=True, finalize=finalize, known=(current_order_snapshot, known_price),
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
                    dlog(task_id, log_message(
                        'exchanges_futures_bybit_execution.apply_snapshot_01',
                        f"{_fmt_qty(delta)}",
                        f"{_fmt_qty(remaining_qty)}",
                    ))

                fill_progress.update(total_filled, current_order_id, filled_now, price_val)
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

                        if chase_timing.stopped:
                            break
                        if should_place:
                            qty_adj = adjust_quantity(remaining_qty, step_size)
                            if qty_adj > 0:
                                try:
                                    order = await client.create_order(symbol, "limit", side, qty_adj, price_adj, params=params)
                                    current_order_id = order["id"]
                                    last_placed_price = price_adj
                                    dlog(task_id, log_message(
                                        'exchanges_futures_bybit_execution.execute_order_11',
                                        f"{_fmt_price(price_adj)}",
                                        f"{_fmt_qty(qty_adj)}",
                                    ))
                                    next_reprice_ts = asyncio.get_running_loop().time() + reprice_interval
                                    await chase_timing.wait(quick_retry_delay)
                                    continue
                                except FillEvidenceError:
                                    raise
                                except Exception as exc:
                                    if remainder_order.finish_if_rejected(exc, total_filled):
                                        break
                                    msg = str(exc).lower()
                                    if "110017" in msg or "position is zero" in msg:
                                        dlog(task_id, log_message('exchanges_futures_bybit_execution.execute_order_10'))
                                        break
                                    if is_post_only_rejection(exc, context="bybit_chase"):
                                        await chase_timing.wait(quick_retry_delay)
                                        continue
                                    raise

                        if current_order_id:
                            next_reprice_ts = asyncio.get_running_loop().time() + reprice_interval
                        await chase_timing.wait(_get_loop_wait_seconds())
                    except FillEvidenceError:
                        raise
                    except Exception as exc:
                        if isinstance(exc, BybitPositionModeError):
                            raise
                        msg = str(exc).lower()
                        if "api" in msg and ("key" in msg or "permission" in msg or "sign" in msg):
                            raise
                        if "110017" in msg or "position is zero" in msg:
                            dlog(task_id, log_message('exchanges_futures_bybit_execution.execute_order_09'))
                            break
                        dlog(task_id, log_message('exchanges_futures_bybit_execution.execute_order_08', f"{exc}"))
                        await chase_timing.wait(1)
            finally:
                timed_out = chase_timing.expired
                if current_order_id:
                    await _reconcile_current_order(finalize=True)

            is_manual_cancel = cancel_event and cancel_event.is_set()
            if remaining_qty > 0 and not is_manual_cancel:
                if timed_out:
                    behavior_str = fi18n('ui.backend.text.execution_execute_order_016') if timeout_behavior == "TAKER" else fi18n('ui.backend.text.execution_execute_order_017')
                    dlog(task_id, log_message(
                        'exchanges_futures_bybit_execution.execute_order_07',
                        f"{timeout - chase_timing.remaining:.1f}",
                        f"{timeout}",
                        f"{behavior_str}",
                    ))

            if timed_out and not remainder_order.finished and remaining_qty > 0 and not is_manual_cancel and timeout_behavior == "TAKER":
                try:
                    filled, price_val = await self.execute_order(
                        symbol, side, action, remaining_qty, "MARKET", timeout, "CANCEL",
                        step_size, tick_size, task_id, cancel_event, chase_interval,
                    )
                    if filled > 0:
                        report = self.consume_last_execution_report()
                        execution_fills.append({
                            "qty": filled, "avg_price": price_val,
                            "execution_identity": report.get("execution_identity") or "taker",
                        })
                        total_filled += filled
                        fill_progress.update(total_filled, "taker", filled, price_val)
                        dlog(task_id, log_message('exchanges_futures_bybit_execution.execute_order_03', f"{_fmt_qty(filled)}"))
                except FillEvidenceError:
                    raise
                except Exception as exc:
                    dlog(task_id, log_message('exchanges_futures_bybit_execution.execute_order_01', f"{exc}"))

            avg = fill_progress.average(total_filled)
            self.set_last_execution_report(
                execution_identity=aggregate_execution_identity(item.get("execution_identity") for item in execution_fills),
                fills=execution_fills,
            )
            return total_filled, avg

        self.set_last_execution_report()
        return 0.0, 0.0
