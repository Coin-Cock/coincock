
from exchanges.core.fill_progress import ChaseFillProgress
from exchanges.fill_confirmation import FillEvidenceError, explicit_zero_fill, market_order_status, merge_fill_evidence, resolve_terminal_fill, unknown_order
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
import asyncio
from exchanges.order_errors import is_insufficient_funds_error, is_post_only_rejection
from strategies.order_submission import submit_prepared_order
from datetime import datetime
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
    ):
        def _safe_float(value, default=0.0):
            try:
                return float(value)
            except Exception:
                return default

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
        market_info = None
        coin_step_size = step_size
        try:
            market_info = await self.get_market_info(symbol)
            symbol = market_info["symbol"]
            if market_info.get("driver_step_size"):
                step_size = market_info["driver_step_size"]
            if market_info.get("step_size"):
                coin_step_size = market_info["step_size"]
            if market_info.get("tick_size"):
                tick_size = market_info["tick_size"]
        except Exception:
            market_info = None

        def _driver_to_coin_log_qty(driver_qty):
            if market_info:
                return driver_to_coin_quantity(self, driver_qty, market_info)
            return _safe_float(driver_qty, 0.0)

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
            checked_qty = filled_now
            execution_identity = extract_execution_identity(order_data)
            if not order_id:
                raise unknown_order(quantity=filled_now, average=avg_now)
            status_now = market_order_status(order_data)
            if status_now not in {"FILLED", "CANCELLED", "FAILED"} or (filled_now > 0 and avg_now <= 0) or (
                filled_now <= 0 and not explicit_zero_fill(order_data)
            ):
                try:
                    await asyncio.sleep(0.8)
                    order_data = await client.fetch_order(order_id, symbol)
                    checked_qty, checked_avg = _extract_gate_fill_snapshot(order_data)
                    filled_now, avg_now = merge_fill_evidence(filled_now, avg_now, checked_qty, checked_avg)
                    status_now = market_order_status(order_data)
                    execution_identity = extract_execution_identity(order_data) or execution_identity
                except (Exception, asyncio.CancelledError) as exc:
                    raise unknown_order(order_id, filled_now, avg_now) from exc
            if checked_qty < filled_now:
                raise unknown_order(order_id, filled_now, avg_now)
            resolve_terminal_fill(order_id, status_now, filled_now, avg_now, zero_confirmed=explicit_zero_fill(order_data))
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
            start_time = datetime.now()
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

            try:
                while True:
                    if cancel_event and cancel_event.is_set():
                        break
                    if timeout > 0 and (datetime.now() - start_time).total_seconds() >= timeout:
                        break

                    try:
                        if current_order_id:
                            try:
                                fetched = await client.fetch_order(current_order_id, symbol)
                                status = fetched["status"]
                                filled_now, price_val = _extract_gate_fill_snapshot(fetched)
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
                                    dlog(
                                        task_id,
                                        log_message(
                                            'exchanges_futures_gateio_execution.execute_order_12',
                                            f"{_fmt_qty(_driver_to_coin_log_qty(delta))}",
                                            f"{_fmt_qty(_driver_to_coin_log_qty(remaining_qty))}",
                                        ),
                                    )

                                fill_progress.update(total_filled, current_order_id, filled_now, price_val)
                                normalized_status = market_order_status(fetched)
                                if normalized_status in {"FILLED", "CANCELLED", "FAILED"}:
                                    fill_progress.confirm_terminal_order(current_order_id, normalized_status, current_order_snapshot, filled_now, price_val,
                                                          zero_confirmed=explicit_zero_fill(fetched))
                                if status == "closed":
                                    current_order_id = None
                                    break
                                if remaining_qty <= 0:
                                    break
                                if status == "canceled":
                                    current_order_id = None
                                    current_order_snapshot = 0.0
                                    next_reprice_ts = 0.0
                            except FillEvidenceError:
                                raise
                            except Exception as exc:
                                dlog(task_id, log_message('exchanges_futures_gateio_execution.execute_order_11', f"{exc}"))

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
                                    await client.cancel_order(current_order_id, symbol)
                                except Exception:
                                    pass
                                try:
                                    final_check = await client.fetch_order(current_order_id, symbol)
                                    filled_now, price_val = _extract_gate_fill_snapshot(final_check)
                                    delta = filled_now - current_order_snapshot
                                    if delta > 0:
                                        execution_fills.append(
                                            {
                                                "qty": delta,
                                                "avg_price": price_val,
                                                "execution_identity": extract_execution_identity(final_check) or "maker",
                                            }
                                        )
                                        total_filled += delta
                                        remaining_qty = adjust_quantity(max(remaining_qty - delta, 0.0), step_size)
                                        current_order_snapshot = filled_now
                                        dlog(
                                            task_id,
                                            log_message(
                                                'exchanges_futures_gateio_execution.execute_order_10',
                                                f"{_fmt_qty(_driver_to_coin_log_qty(delta))}",
                                                f"{_fmt_qty(_driver_to_coin_log_qty(remaining_qty))}",
                                            ),
                                        )
                                    fill_progress.update(total_filled, current_order_id, filled_now, price_val)
                                    fill_progress.confirm_terminal_order(current_order_id, market_order_status(final_check), current_order_snapshot, filled_now, price_val,
                                                          zero_confirmed=explicit_zero_fill(final_check))
                                except FillEvidenceError:
                                    raise
                                except (Exception, asyncio.CancelledError) as exc:
                                    raise unknown_order(current_order_id) from exc

                                current_order_id = None
                                current_order_snapshot = 0.0
                                next_reprice_ts = 0.0

                        if remaining_qty <= 0:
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
                                    await asyncio.sleep(quick_retry_delay)
                                    continue
                                except FillEvidenceError:
                                    raise
                                except Exception as exc:
                                    msg = str(exc).upper()
                                    if is_post_only_rejection(exc, context="gateio_chase"):
                                        dlog(task_id, log_message('exchanges_futures_gateio_execution.execute_order_08'))
                                        await asyncio.sleep(quick_retry_delay)
                                        continue
                                    if "REDUCE_EXCEEDED" in msg or "EMPTY POSITION" in msg:
                                        dlog(task_id, log_message('exchanges_futures_gateio_execution.execute_order_07'))
                                        break
                                    if "NOTIONAL" in msg or "MIN" in msg or is_insufficient_funds_error(exc, context="gateio_chase"):
                                        raise
                                    if "INVALID" in msg:
                                        raise
                                    dlog(task_id, log_message('exchanges_futures_gateio_execution.execute_order_06', f"{exc}"))
                                    await asyncio.sleep(0.5)
                                    continue

                        if current_order_id:
                            next_reprice_ts = asyncio.get_running_loop().time() + reprice_interval
                        await asyncio.sleep(_get_loop_wait_seconds())
                    except FillEvidenceError:
                        raise
                    except Exception as exc:
                        msg = str(exc).lower()
                        if "invalid" in msg and ("key" in msg or "signature" in msg or "forbidden" in msg):
                            raise
                        if is_post_only_rejection(exc, context="gateio_chase"):
                            await asyncio.sleep(quick_retry_delay)
                            continue
                        if "notional" in msg or is_insufficient_funds_error(exc, context="gateio_chase"):
                            raise
                        dlog(task_id, log_message('exchanges_futures_gateio_execution.execute_order_05', f"{exc}"))
                        await asyncio.sleep(1)
            finally:
                if current_order_id:
                    try:
                        await client.cancel_order(current_order_id, symbol)
                    except Exception:
                        pass
                    try:
                        final_check = await client.fetch_order(current_order_id, symbol)
                        filled_now, price_val = _extract_gate_fill_snapshot(final_check)
                        delta = filled_now - current_order_snapshot
                        if delta > 0:
                            execution_fills.append(
                                {
                                    "qty": delta,
                                    "avg_price": price_val,
                                    "execution_identity": extract_execution_identity(final_check) or "maker",
                                }
                            )
                            total_filled += delta
                            remaining_qty = adjust_quantity(max(remaining_qty - delta, 0.0), step_size)
                            current_order_snapshot = filled_now
                        fill_progress.update(total_filled, current_order_id, filled_now, price_val)
                        fill_progress.confirm_terminal_order(current_order_id, market_order_status(final_check), current_order_snapshot, filled_now, price_val,
                                              zero_confirmed=explicit_zero_fill(final_check))
                    except FillEvidenceError:
                        raise
                    except (Exception, asyncio.CancelledError) as exc:
                        raise unknown_order(current_order_id) from exc

            is_manual_cancel = cancel_event and cancel_event.is_set()
            if remaining_qty > 0 and not is_manual_cancel:
                time_passed = (datetime.now() - start_time).total_seconds()
                if timeout > 0 and time_passed >= (timeout - 1.0):
                    behavior_str = fi18n('ui.backend.text.execution_execute_order_016') if timeout_behavior == "TAKER" else fi18n('ui.backend.text.execution_execute_order_017')
                    dlog(task_id, log_message(
                        'exchanges_futures_gateio_execution.execute_order_04',
                        f"{time_passed:.1f}",
                        f"{timeout}",
                        f"{behavior_str}",
                    ))

            if remaining_qty > 0 and not is_manual_cancel and timeout_behavior == "TAKER":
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
