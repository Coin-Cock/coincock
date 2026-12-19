
from exchanges.core.fill_progress import ChaseFillProgress
from exchanges.fill_confirmation import FillEvidenceError, explicit_zero_fill, market_order_status, merge_fill_evidence, resolve_terminal_fill, unknown_order
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.order_errors import is_post_only_rejection
import asyncio
from strategies.order_submission import submit_prepared_order
from datetime import datetime

from exchanges.core import aggregate_execution_identity, extract_execution_identity
from exchanges.native_clients.binance_client import BinanceAPIException, BinanceNativeClient
from exchanges.native_clients.base import clean_decimal_str
from exchanges.utils import adjust_price, adjust_quantity, dlog


class _BinanceCloseRejectedError(Exception):
    pass


class BinanceExecutionMixin:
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
    ):
        def _safe_float(value, default=0.0):
            try:
                return float(value)
            except Exception:
                return default

        self.set_last_execution_report()

        def _order_fill_snapshot(order):
            if not isinstance(order, dict):
                return 0.0, 0.0, 0.0
            filled_qty = _safe_float(order.get("executedQty"), 0.0)
            avg_price = _safe_float(order.get("avgPrice"), 0.0)
            quote_value = _safe_float(
                order.get("cumQuote") or order.get("cummulativeQuoteQty"),
                0.0,
            )
            if avg_price <= 0 and filled_qty > 0 and quote_value > 0:
                avg_price = quote_value / filled_qty
            if quote_value <= 0 and filled_qty > 0 and avg_price > 0:
                quote_value = filled_qty * avg_price
            return filled_qty, avg_price, quote_value

        def _precision(raw_step):
            text = clean_decimal_str(raw_step, "0")
            if "." not in text:
                return 0
            return len(text.split(".", 1)[1])

        qty_precision = _precision(step_size)
        price_precision = _precision(tick_size)

        def _fmt_num(value, precision):
            try:
                numeric = float(value)
            except Exception:
                return clean_decimal_str(value, "0")
            return clean_decimal_str(f"{numeric:.{precision}f}", "0")

        def _fmt_qty(value):
            return _fmt_num(value, qty_precision)

        def _fmt_price(value):
            return _fmt_num(value, price_precision)


        def _is_no_position_error(exc):
            msg = str(exc or "").strip().lower()
            code = getattr(exc, "code", None)
            return (
                code == -2022
                or "reduceonly order is rejected" in msg
                or "reduce only order is rejected" in msg
            )

        async def _close_target_position_size(current_symbol, current_side):
            try:
                long_amt, short_amt = await self.fetch_position(current_symbol, position_side=current_side)
            except Exception:
                return None
            return long_amt if str(current_side or "").lower() == "sell" else short_amt

        async def _close_reserved_open_qty(current_symbol, current_side):
            fetch_open_orders = getattr(client, "futures_open_orders", None)
            if not callable(fetch_open_orders):
                return None
            try:
                rows = await fetch_open_orders(symbol=current_symbol)
            except Exception:
                return None

            side_upper = str(current_side or "").upper()
            target_position_side = str(position_side or "BOTH").upper()
            reserved_qty = 0.0
            for row in rows or []:
                if not isinstance(row, dict):
                    continue
                if str(row.get("side") or "").upper() != side_upper:
                    continue
                if not bool(row.get("reduceOnly", False)):
                    continue
                row_position_side = str(row.get("positionSide") or "BOTH").upper()
                if row_position_side not in {"BOTH", target_position_side}:
                    continue
                status = str(row.get("status") or "").upper()
                if status in {"FILLED", "CANCELED", "EXPIRED", "REJECTED"}:
                    continue
                orig_qty = _safe_float(row.get("origQty"), 0.0)
                executed_qty = _safe_float(row.get("executedQty"), 0.0)
                reserved_qty += max(orig_qty - executed_qty, 0.0)
            return reserved_qty

        async def _fetch_order_execution_identity(order_id):
            try:
                trades = await client.fetch_my_trades(symbol, params={"orderId": order_id})
            except Exception:
                trades = []
            return extract_execution_identity({"fills": trades})

        async def _inspect_close_rejection(current_symbol, current_side):
            remaining_position = await _close_target_position_size(current_symbol, current_side)
            reserved_qty = await _close_reserved_open_qty(current_symbol, current_side)
            return remaining_position, reserved_qty

        client = self.client
        position_side = "BOTH"
        if action == "OPEN":
            position_side = "LONG" if side == "BUY" else "SHORT"
        elif action == "CLOSE":
            position_side = "SHORT" if side == "BUY" else "LONG"

        final_qty = adjust_quantity(amount, step_size)
        if final_qty <= 0:
            return 0.0, 0.0
        position_floor = max(_safe_float(step_size, 0.0) / 2.0, 1e-12)

        if mode == "MARKET":
            order_id = None
            filled = avg_price = 0.0
            try:
                precision = 0
                if "." in str(step_size):
                    precision = len(str(step_size).split(".")[1].rstrip("0"))
                qty_str = f"{final_qty:.{precision}f}"

                params = {
                    "symbol": symbol,
                    "side": side,
                    "type": "MARKET",
                    "quantity": qty_str,
                    "recvWindow": BinanceNativeClient.DEFAULT_RECV_WINDOW,
                }
                if action:
                    params["positionSide"] = position_side

                response = await submit_prepared_order(client.futures_create_order, **params)
                order_id = response.get("orderId")
                if not order_id:
                    raise unknown_order()
                filled, avg_price, _ = _order_fill_snapshot(response)

                final_order, new_qty = response, filled
                status = market_order_status(response)
                for _ in range(2):
                    if status in {"FILLED", "CANCELLED", "FAILED"} and new_qty >= filled and (
                        (filled > 0 and avg_price > 0)
                        or (status != "FILLED" and explicit_zero_fill(final_order))
                    ):
                        break
                    await asyncio.sleep(1.0)
                    final_order = await client.futures_get_order(symbol=symbol, orderId=order_id)
                    new_qty, new_price, _ = _order_fill_snapshot(final_order)
                    filled, avg_price = merge_fill_evidence(filled, avg_price, new_qty, new_price)
                    status = market_order_status(final_order)

                if new_qty < filled:
                    raise unknown_order(order_id, filled, avg_price)
                resolve_terminal_fill(order_id, status, filled, avg_price, zero_confirmed=explicit_zero_fill(final_order))
                execution_identity = await _fetch_order_execution_identity(order_id) if filled > 0 else ""
                self.set_last_execution_report(execution_identity=execution_identity or ("taker" if filled > 0 else ""))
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
                if action == "CLOSE" and _is_no_position_error(exc):
                    remaining_position, reserved_qty = await _inspect_close_rejection(symbol, side)
                    if remaining_position is not None and remaining_position <= position_floor:
                        dlog(task_id, log_message(
                            'exchanges_futures_binance_execution.execute_order_18',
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
                                'exchanges_futures_binance_execution.execute_order_17',
                                f"{_fmt_qty(remaining_position)}",
                                f"{_fmt_qty(reserved_qty)}",
                            ),
                        )
                        return 0.0, 0.0
                    raise Exception(
                        fi18n('ui.backend.text.execution_execute_order_003', {'p0': str(_fmt_qty(remaining_position)), 'p1': str(_fmt_qty(reserved_qty)), 'p2': str(exc)})
                    ) from exc
                dlog(task_id, log_message('exchanges_futures_binance_execution.execute_order_16', f"{exc}"))
                raise

        if mode == "LIMIT_CHASE":
            start_time = datetime.now()
            remaining_qty = final_qty
            total_filled = 0.0
            current_order_id = None
            current_order_snapshot = 0.0
            last_placed_price = None
            close_position_exhausted = False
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

                latest_status = None
                latest_snapshot = None

                async def _apply_snapshot(check):
                    nonlocal current_order_snapshot, total_filled, remaining_qty, latest_status, latest_snapshot
                    latest_snapshot = check
                    latest_status = check.get("status")
                    executed_now, price_val, value_now = _order_fill_snapshot(check)
                    delta = executed_now - current_order_snapshot
                    if delta > 0:
                        execution_fills.append(
                            {
                                "qty": delta,
                                "avg_price": price_val,
                                "execution_identity": extract_execution_identity(check) or "maker",
                            }
                        )
                        total_filled += delta
                        remaining_qty -= delta
                        if abs(remaining_qty) <= position_floor:
                            remaining_qty = 0.0
                        current_order_snapshot = executed_now
                        dlog(task_id, log_message(
                            'exchanges_futures_binance_execution.apply_snapshot_01',
                            f"{_fmt_qty(delta)}",
                            f"{_fmt_qty(remaining_qty)}",
                        ))

                    fill_progress.update(total_filled, current_order_id, executed_now, price_val, value_now)
                try:
                    check_before = await client.futures_get_order(symbol=symbol, orderId=order_id)
                    await _apply_snapshot(check_before)
                except FillEvidenceError:
                    raise
                except Exception as exc:
                    if not finalize:
                        raise
                    dlog(task_id, log_message('exchanges_futures_binance_execution.reconcile_current_order_01', f"{exc}"))

                if finalize:
                    try:
                        await client.futures_cancel_order(symbol=symbol, orderId=order_id)
                    except FillEvidenceError:
                        raise
                    except Exception:
                        pass
                    try:
                        check_after = await client.futures_get_order(symbol=symbol, orderId=order_id)
                        await _apply_snapshot(check_after)
                    except FillEvidenceError:
                        raise
                    except Exception:
                        pass
                terminal_status = market_order_status(latest_snapshot)
                if finalize or terminal_status in {"FILLED", "CANCELLED", "FAILED"}:
                    if latest_snapshot is None:
                        raise unknown_order(order_id)
                    executed_now, price_val, _ = _order_fill_snapshot(latest_snapshot)
                    fill_progress.confirm_terminal_order(order_id, terminal_status, current_order_snapshot, executed_now, price_val,
                                          zero_confirmed=explicit_zero_fill(latest_snapshot))
                if finalize:
                    current_order_id = None
                    current_order_snapshot = 0.0
                    next_reprice_ts = 0.0

                return latest_status

            try:
                while True:
                    if cancel_event and cancel_event.is_set():
                        break
                    if timeout > 0 and (datetime.now() - start_time).total_seconds() >= timeout:
                        break

                    try:
                        if current_order_id:
                            status = await _reconcile_current_order()
                            if status == "FILLED":
                                current_order_id = None
                                break
                            if remaining_qty <= 0:
                                break
                            if status in ["CANCELED", "EXPIRED", "REJECTED"]:
                                current_order_id = None
                                current_order_snapshot = 0.0
                                next_reprice_ts = 0.0

                        if remaining_qty <= 0:
                            break

                        if current_order_id and asyncio.get_running_loop().time() < next_reprice_ts:
                            await asyncio.sleep(_get_loop_wait_seconds())
                            continue

                        raw_price = (
                            _safe_float(await reference_price_provider(side), 0.0)
                            if callable(reference_price_provider)
                            else 0.0
                        )
                        if raw_price <= 0:
                            await asyncio.sleep(_get_loop_wait_seconds())
                            continue
                        price_adj = adjust_price(raw_price, tick_size)

                        should_place = True
                        if current_order_id:
                            if last_placed_price and abs(price_adj - last_placed_price) < 1e-10:
                                should_place = False
                            else:
                                try:
                                    await _reconcile_current_order(finalize=True)
                                except FillEvidenceError:
                                    raise
                                except Exception:
                                    pass

                        if should_place:
                            qty_adj = adjust_quantity(remaining_qty, step_size)
                            if qty_adj > 0:
                                params = {
                                    "symbol": symbol,
                                    "side": side,
                                    "type": "LIMIT",
                                    "timeInForce": "GTX",
                                    "quantity": qty_adj,
                                    "price": price_adj,
                                }
                                if action:
                                    params["positionSide"] = position_side
                                try:
                                    response = await client.futures_create_order(**params)
                                    current_order_id = response["orderId"]
                                    last_placed_price = price_adj
                                    dlog(task_id, log_message(
                                        'exchanges_futures_binance_execution.execute_order_15',
                                        f"{_fmt_price(price_adj)}",
                                        f"{_fmt_qty(qty_adj)}",
                                    ))
                                    next_reprice_ts = asyncio.get_running_loop().time() + reprice_interval
                                    await asyncio.sleep(quick_retry_delay)
                                    continue
                                except BinanceAPIException as exc:
                                    if action == "CLOSE" and _is_no_position_error(exc):
                                        remaining_position, reserved_qty = await _inspect_close_rejection(symbol, side)
                                        if remaining_position is not None and remaining_position <= position_floor:
                                            dlog(task_id, log_message(
                                                'exchanges_futures_binance_execution.execute_order_14',
                                                f"{_fmt_qty(remaining_position)}",
                                            ))
                                            close_position_exhausted = True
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
                                                    'exchanges_futures_binance_execution.execute_order_13',
                                                    f"{_fmt_qty(remaining_position)}",
                                                    f"{_fmt_qty(reserved_qty)}",
                                                ),
                                            )
                                            close_position_exhausted = True
                                            remaining_qty = 0.0
                                            break
                                        raise _BinanceCloseRejectedError(
                                            fi18n('ui.backend.text.execution_execute_order_003', {'p0': str(_fmt_qty(remaining_position)), 'p1': str(_fmt_qty(reserved_qty)), 'p2': str(exc)})
                                        ) from exc
                                    if is_post_only_rejection(exc, context="binance_chase"):
                                        dlog(task_id, log_message('exchanges_futures_binance_execution.execute_order_12'))
                                        await asyncio.sleep(quick_retry_delay)
                                        continue
                                    if exc.code in [-2015, -2014, -1022]:
                                        raise
                                    if exc.code == -2027:
                                        raise
                                    if exc.code == -4164:
                                        raise
                                    if exc.code == -2019:
                                        raise
                                    if exc.code == -2021:
                                        raise
                                    if exc.code != -2010:
                                        dlog(task_id, log_message('exchanges_futures_binance_execution.execute_order_11', f"{exc}"))
                                except FillEvidenceError:
                                    raise
                                except Exception as exc:
                                    dlog(task_id, log_message('exchanges_futures_binance_execution.execute_order_10', f"{exc}"))

                        if current_order_id:
                            next_reprice_ts = asyncio.get_running_loop().time() + reprice_interval
                        await asyncio.sleep(_get_loop_wait_seconds())
                    except _BinanceCloseRejectedError:
                        raise
                    except BinanceAPIException as exc:
                        if action == "CLOSE" and _is_no_position_error(exc):
                            remaining_position, reserved_qty = await _inspect_close_rejection(symbol, side)
                            if remaining_position is not None and remaining_position <= position_floor:
                                dlog(task_id, log_message(
                                    'exchanges_futures_binance_execution.execute_order_09',
                                    f"{_fmt_qty(remaining_position)}",
                                ))
                                close_position_exhausted = True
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
                                        'exchanges_futures_binance_execution.execute_order_08',
                                        f"{_fmt_qty(remaining_position)}",
                                        f"{_fmt_qty(reserved_qty)}",
                                    ),
                                )
                                close_position_exhausted = True
                                remaining_qty = 0.0
                                break
                            raise _BinanceCloseRejectedError(
                                fi18n('ui.backend.text.execution_execute_order_013', {'p0': str(_fmt_qty(remaining_position)), 'p1': str(_fmt_qty(reserved_qty)), 'p2': str(exc)})
                            ) from exc
                        if exc.code in [-4164, -2019, -2021]:
                            raise
                        dlog(task_id, log_message('exchanges_futures_binance_execution.execute_order_07', f"{exc}"))
                        await asyncio.sleep(1)
                    except FillEvidenceError:
                        raise
                    except Exception as exc:
                        dlog(task_id, log_message('exchanges_futures_binance_execution.execute_order_06', f"{exc}"))
                        await asyncio.sleep(1)
            finally:
                if current_order_id:
                    try:
                        await _reconcile_current_order(finalize=True)
                    except FillEvidenceError:
                        raise
                    except Exception:
                        pass

            is_manual_cancel = cancel_event and cancel_event.is_set()
            if remaining_qty > 0 and not is_manual_cancel and not close_position_exhausted:
                time_passed = (datetime.now() - start_time).total_seconds()
                if timeout > 0 and time_passed >= (timeout - 1.0):
                    behavior_str = fi18n('ui.backend.text.execution_execute_order_016') if timeout_behavior == "TAKER" else fi18n('ui.backend.text.execution_execute_order_017')
                    dlog(task_id, log_message(
                        'exchanges_futures_binance_execution.execute_order_05',
                        f"{time_passed:.1f}",
                        f"{timeout}",
                        f"{behavior_str}",
                    ))

            if remaining_qty > 0 and not is_manual_cancel and not close_position_exhausted and timeout_behavior == "TAKER":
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
                        dlog(task_id, log_message('exchanges_futures_binance_execution.execute_order_04', f"{_fmt_qty(filled)}"))
                except FillEvidenceError:
                    raise
                except Exception as exc:
                    dlog(task_id, log_message('exchanges_futures_binance_execution.execute_order_01', f"{exc}"))

            avg = fill_progress.average(total_filled)
            self.set_last_execution_report(
                execution_identity=aggregate_execution_identity(item.get("execution_identity") for item in execution_fills),
                fills=execution_fills,
            )
            return total_filled, avg

        self.set_last_execution_report()
        return 0.0, 0.0
