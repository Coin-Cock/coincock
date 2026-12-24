
from exchanges.chase_remainder import ChaseRemainder
from exchanges.chase_timing import LocalChaseTiming
from exchanges.core.auth_failure import is_auth_failure, stop_on_auth_failure
from exchanges.core.fill_progress import ChaseFillProgress
from exchanges.order_recovery import confirm_order
from exchanges.fill_confirmation import FillEvidenceError, OrderExecutionCancelled, unknown_order
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n, frontend_i18n_keys
from exchanges.order_errors import is_post_only_rejection
import asyncio
from strategies.order_submission import submit_prepared_order
from decimal import Decimal

from exchanges.core import aggregate_execution_identity, extract_execution_identity
from exchanges.utils import adjust_price, adjust_quantity, dlog


class BitgetExecutionMixin:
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

        def _extract_bitget_fill_snapshot(order):
            if not isinstance(order, dict):
                return 0.0, 0.0
            info = order.get("info") if isinstance(order.get("info"), dict) else {}
            filled_qty = _safe_float(
                order.get("filled")
                or info.get("baseVolume")
                or info.get("filledQty")
                or info.get("cumExecQty"),
                0.0,
            )
            avg_price = _safe_float(
                order.get("average")
                or info.get("priceAvg")
                or info.get("avgPrice")
                or info.get("fillPrice"),
                0.0,
            )
            if avg_price <= 0 and filled_qty > 0:
                quote_value = _safe_float(info.get("quoteVolume") or info.get("cumExecValue"), 0.0)
                if quote_value > 0:
                    avg_price = quote_value / filled_qty
            return filled_qty, avg_price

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


        def _is_no_position_error(exc):
            msg = str(exc or "").strip().lower()
            return (
                "22002" in msg
                or "no position" in msg
                or "position not exist" in msg
                or "insufficient position" in msg
            )

        async def _close_target_position_size(current_symbol, current_side):
            try:
                long_amt, short_amt = await self.fetch_position(current_symbol, position_side=current_side)
            except Exception:
                return None
            return long_amt if str(current_side or "").lower() == "sell" else short_amt

        async def _close_reserved_open_qty(current_symbol, target_hold_side):
            fetch_open_orders = getattr(client, "fetch_open_orders", None)
            if not callable(fetch_open_orders):
                return None
            try:
                rows = await fetch_open_orders(current_symbol)
            except Exception:
                return None

            hold_side_lower = str(target_hold_side or "").strip().lower()
            reserved_qty = 0.0
            for row in rows or []:
                if not isinstance(row, dict):
                    continue
                if not bool(row.get("reduceOnly", False)):
                    continue
                status = str(row.get("status") or "").strip().lower()
                if status in {"closed", "canceled", "rejected"}:
                    continue
                row_hold_side = str(row.get("holdSide") or "").strip().lower()
                if hold_side_lower and row_hold_side and row_hold_side != hold_side_lower:
                    continue
                remaining = _safe_float(row.get("remaining"), 0.0)
                if remaining <= 0:
                    remaining = max(
                        _safe_float(row.get("amount"), 0.0) - _safe_float(row.get("filled"), 0.0),
                        0.0,
                    )
                reserved_qty += max(remaining, 0.0)
            return reserved_qty

        async def _inspect_close_rejection(current_symbol, current_side, target_hold_side):
            remaining_position = await _close_target_position_size(current_symbol, current_side)
            reserved_qty = await _close_reserved_open_qty(current_symbol, target_hold_side)
            return remaining_position, reserved_qty

        client = self.client
        side = str(side or "").lower()

        market_info = order_market_info
        try:
            market_info = order_market_info if order_market_info is not None else await self.get_market_info(symbol)
            symbol = market_info["symbol"]
            step_size = market_info["step_size"]
            tick_size = market_info["tick_size"]
        except Exception:
            pass

        final_qty = adjust_quantity(amount, step_size)
        if final_qty <= 0:
            return 0.0, 0.0

        params = {"hedged": True}
        if action == "OPEN":
            params["holdSide"] = "long" if side == "buy" else "short"
        elif action == "CLOSE":
            params["holdSide"] = "long" if side == "sell" else "short"
            params["reduceOnly"] = True
        target_hold_side = str(params.get("holdSide") or "").strip().lower()

        if mode == "MARKET":
            order_id = None
            filled = avg = 0.0
            try:
                order = await submit_prepared_order(client.create_order, symbol, "market", side, final_qty, params=params)
                order_id = order.get("id")
                if not order_id:
                    raise unknown_order()
                fetched, filled, avg = await confirm_order(
                    order_id, lambda: client.fetch_order(order_id, symbol, params={"include_execution_identity": False}),
                    _extract_bitget_fill_snapshot, initial=order, task_id=task_id, cancel_event=cancel_event,
                    cancel=lambda: client.cancel_order(order_id, symbol),
                )
                self.set_last_execution_report(
                    execution_identity=extract_execution_identity(fetched) or ("taker" if filled > 0 else ""),
                )
                return filled, avg
            except FillEvidenceError:
                raise
            except asyncio.CancelledError as exc:
                if order_id:
                    raise unknown_order(order_id, filled, avg) from exc
                raise
            except Exception as exc:
                if order_id:
                    raise unknown_order(order_id, filled, avg) from exc
                if action == "CLOSE" and _is_no_position_error(exc):
                    position_floor = max(_safe_float(step_size, 0.0) / 2.0, 1e-12)
                    remaining_position, reserved_qty = await _inspect_close_rejection(symbol, side, target_hold_side)
                    if remaining_position is not None and remaining_position <= position_floor:
                        dlog(task_id, log_message(
                            'exchanges_futures_bitget_execution.execute_order_22',
                            f"{_fmt_qty(remaining_position)}",
                        ))
                        return 0.0, 0.0
                    if (
                        remaining_position is not None
                        and reserved_qty is not None
                        and reserved_qty + position_floor >= remaining_position
                    ):
                        dlog(
                            task_id,
                            log_message(
                                'exchanges_futures_bitget_execution.execute_order_21',
                                f"{_fmt_qty(remaining_position)}",
                                f"{_fmt_qty(reserved_qty)}",
                            ),
                        )
                        return 0.0, 0.0
                dlog(task_id, log_message('exchanges_futures_bitget_execution.execute_order_20', f"{exc}"))
                raise

        if mode == "LIMIT_CHASE":
            params["timeInForce"] = "post_only"
            params["timeInForceValue"] = "post_only"
            chase_timing = LocalChaseTiming(timeout, cancel_event)
            remainder_order = ChaseRemainder(self, market_info, action)
            remaining_qty = final_qty
            total_filled = 0.0
            current_order_id = None
            current_order_snapshot = 0.0
            last_placed_price = None
            order_book_empty_count = 0
            execution_fills = []
            fill_progress = ChaseFillProgress(fill_update)
            status_poll_interval = 1.0
            reprice_interval = max(float(chase_interval), 0.0)
            next_reprice_ts = 0.0
            quick_retry_delay = 0.1

            def _is_auth_error(exc):
                return is_auth_failure(self.exchange_id, exc)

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
                        order_id, lambda: client.fetch_order(order_id, symbol, params={"include_execution_identity": False}),
                        _extract_bitget_fill_snapshot, task_id=task_id, cancel_event=cancel_event,
                        cancel=lambda: client.cancel_order(order_id, symbol),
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
                        'exchanges_futures_bitget_execution.apply_snapshot_01',
                        f"{_fmt_qty(delta)}",
                        f"{_fmt_qty(remaining_qty)}",
                    ))

                fill_progress.update(total_filled, current_order_id, filled_now, price_val)
                if finalize:
                    current_order_id = None
                    current_order_snapshot = 0.0
                    next_reprice_ts = 0.0

                return latest_status

            timed_out = False
            try:
                while True:
                    if chase_timing.stopped:
                        break

                    if current_order_id:
                        try:
                            status = await _reconcile_current_order()

                            if status in ["closed", "canceled", "rejected"]:
                                current_order_id = None
                                current_order_snapshot = 0.0
                                next_reprice_ts = 0.0
                                if remaining_qty <= 0:
                                    break
                        except FillEvidenceError:
                            raise
                        except Exception as exc:
                            dlog(task_id, log_message('exchanges_futures_bitget_execution.execute_order_19', f"{exc}"))
                            await chase_timing.wait(0.5)
                            continue

                        if remaining_qty <= 0:
                            break

                    if current_order_id and asyncio.get_running_loop().time() < next_reprice_ts:
                        await chase_timing.wait(_get_loop_wait_seconds())
                        continue

                    raw_price = await chase_timing.read_price(
                        reference_price_provider, side, log=lambda message: dlog(task_id, message),
                        is_fatal_error=_is_auth_error,
                    )
                    if chase_timing.stopped:
                        break
                    if raw_price <= 0:
                        order_book_empty_count += 1
                        dlog(task_id, log_message('exchanges_futures_bitget_execution.execute_order_18', f"{order_book_empty_count}"))
                        await chase_timing.wait(_get_loop_wait_seconds())
                        continue
                    order_book_empty_count = 0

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
                                current_order_snapshot = 0.0
                                dlog(task_id, log_message(
                                    'exchanges_futures_bitget_execution.execute_order_14',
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
                                if _is_auth_error(exc):
                                    raise
                                if action == "CLOSE" and _is_no_position_error(exc):
                                    position_floor = max(_safe_float(step_size, 0.0) / 2.0, 1e-12)
                                    remaining_position, reserved_qty = await _inspect_close_rejection(
                                        symbol,
                                        side,
                                        target_hold_side,
                                    )
                                    if remaining_position is not None and remaining_position <= position_floor:
                                        dlog(task_id, log_message(
                                            'exchanges_futures_bitget_execution.execute_order_13',
                                            f"{_fmt_qty(remaining_position)}",
                                        ))
                                        remaining_qty = 0.0
                                        break
                                    if (
                                        remaining_position is not None
                                        and reserved_qty is not None
                                        and reserved_qty + position_floor >= remaining_position
                                    ):
                                        dlog(
                                            task_id,
                                            log_message(
                                                'exchanges_futures_bitget_execution.execute_order_12',
                                                f"{_fmt_qty(remaining_position)}",
                                                f"{_fmt_qty(reserved_qty)}",
                                            ),
                                        )
                                        remaining_qty = 0.0
                                        break
                                    raise Exception(
                                        fi18n('ui.backend.text.execution_execute_order_035', {'p0': str(_fmt_qty(remaining_position)), 'p1': str(_fmt_qty(reserved_qty)), 'p2': str(exc)})
                                    ) from exc
                                msg = str(exc).lower()
                                if is_post_only_rejection(msg, context="bitget_chase"):
                                    dlog(task_id, log_message('exchanges_futures_bitget_execution.execute_order_11'))
                                    await chase_timing.wait(quick_retry_delay)
                                    continue
                                dlog(task_id, log_message('exchanges_futures_bitget_execution.execute_order_10', f"{msg}"))
                                await chase_timing.wait(0.5)

                    if current_order_id:
                        next_reprice_ts = asyncio.get_running_loop().time() + reprice_interval
                    await chase_timing.wait(_get_loop_wait_seconds())
            except FillEvidenceError:
                raise
            except Exception as exc:
                if _is_auth_error(exc):
                    stop_on_auth_failure(self.exchange_id, exc)
                    raise
                if frontend_i18n_keys(exc) & {
                    "ui.backend.text.execution_execute_order_038",
                    "ui.backend.text.execution_execute_order_039",
                }:
                    dlog(task_id, log_message('exchanges_futures_bitget_execution.execute_order_09', f"{exc}"))
                    raise
                dlog(task_id, log_message('exchanges_futures_bitget_execution.execute_order_08', f"{exc}"))
            else:
                timed_out = chase_timing.expired
            finally:
                if current_order_id:
                    await _reconcile_current_order(finalize=True)

            is_manual_cancel = cancel_event and cancel_event.is_set()
            if remaining_qty > 0 and not is_manual_cancel:
                if timed_out:
                    behavior_str = fi18n('ui.backend.text.execution_execute_order_016') if timeout_behavior == "TAKER" else fi18n('ui.backend.text.execution_execute_order_017')
                    dlog(task_id, log_message(
                        'exchanges_futures_bitget_execution.execute_order_07',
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
                        dlog(task_id, log_message('exchanges_futures_bitget_execution.execute_order_06', f"{_fmt_qty(filled)}"))
                except FillEvidenceError:
                    raise
                except Exception as exc:
                    dlog(task_id, log_message('exchanges_futures_bitget_execution.execute_order_01', f"{exc}"))

            avg = fill_progress.average(total_filled)
            self.set_last_execution_report(
                execution_identity=aggregate_execution_identity(item.get("execution_identity") for item in execution_fills),
                fills=execution_fills,
            )
            return total_filled, avg

        self.set_last_execution_report()
        return 0.0, 0.0
