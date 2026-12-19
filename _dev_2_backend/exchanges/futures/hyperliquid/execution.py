
from exchanges.core.fill_progress import ChaseFillProgress
from exchanges.fill_confirmation import FillEvidenceError, explicit_zero_fill, market_order_status, merge_fill_evidence, resolve_terminal_fill, unknown_order
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.order_errors import is_post_only_rejection
import asyncio
from strategies.order_submission import submit_prepared_order
from datetime import datetime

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
    ):
        client = self.client
        self.set_last_execution_report()

        try:
            market_info = await self.get_market_info(symbol)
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
                filled = _filled_qty(order)
                avg = self._extract_avg_price(order)
                execution_identity = extract_execution_identity(order)

                snapshot = order
                for _ in range(10):
                    status = market_order_status(snapshot)
                    snapshot_qty = _filled_qty(snapshot)
                    if status == "FILLED" and snapshot_qty >= filled > 0 and avg > 0:
                        break
                    if status in {"CANCELLED", "FAILED"} and snapshot_qty >= filled and (
                        avg > 0 or explicit_zero_fill(snapshot)
                    ):
                        break
                    await asyncio.sleep(0.3)
                    try:
                        snapshot = await client.fetch_order(order_id, symbol)
                        filled, avg = merge_fill_evidence(filled, avg, _filled_qty(snapshot), self._extract_avg_price(snapshot))
                        execution_identity = extract_execution_identity(snapshot) or execution_identity
                    except Exception:
                        pass

                if _filled_qty(snapshot) < filled:
                    raise unknown_order(order_id, filled, avg)
                resolve_terminal_fill(order_id, market_order_status(snapshot), filled, avg, zero_confirmed=explicit_zero_fill(snapshot))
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
            start_time = datetime.now()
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

                latest_status = None
                latest_snapshot = None

                async def _apply_snapshot(fetched):
                    nonlocal current_order_snapshot, total_filled, remaining_qty, latest_status, latest_snapshot
                    latest_snapshot = fetched
                    if str(fetched.get("id")) != str(order_id):
                        raise RuntimeError(fi18n("ui.backend.text.order_cancel_unconfirmed", {"order": str(order_id)}))
                    latest_status = fetched.get("status")
                    filled_now = _filled_qty(fetched)
                    price_val = self._extract_avg_price(fetched)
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
                try:
                    fetched_before = await client.fetch_order(order_id, symbol)
                    await _apply_snapshot(fetched_before)
                except FillEvidenceError:
                    raise
                except Exception as exc:
                    if not finalize:
                        raise
                    dlog(task_id, log_message('exchanges_futures_hyperliquid_execution.reconcile_current_order_02', f"{exc}"))

                if finalize:
                    terminal_statuses = {"canceled", "closed", "rejected"}
                    if latest_status not in terminal_statuses:
                        confirmed_snapshot = None
                        try:
                            _, confirmed_snapshot = await self._cancel_order_with_recheck(symbol, order_id, task_id)
                        except FillEvidenceError:
                            raise
                        except Exception as exc:
                            dlog(task_id, log_message(
                                'exchanges_futures_hyperliquid_execution.reconcile_current_order_01',
                                f"{symbol}",
                                f"{order_id}",
                                f"{exc}",
                            ))
                        try:
                            fetched_after = confirmed_snapshot if confirmed_snapshot is not None else await client.fetch_order(order_id, symbol)
                            await _apply_snapshot(fetched_after)
                        except FillEvidenceError:
                            raise
                        except Exception:
                            pass
                terminal_status = market_order_status(latest_snapshot)
                if finalize or terminal_status in {"FILLED", "CANCELLED", "FAILED"}:
                    if latest_snapshot is None:
                        raise unknown_order(order_id)
                    executed_now, price_val = _filled_qty(latest_snapshot), self._extract_avg_price(latest_snapshot)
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
                            await asyncio.sleep(_get_loop_wait_seconds())
                            continue

                        raw_price = (
                            safe_float(await reference_price_provider(side), 0.0)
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
                                if current_order_id:
                                    should_place = False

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
                                    await asyncio.sleep(quick_retry_delay)
                                    continue
                                except FillEvidenceError:
                                    raise
                                except Exception as exc:
                                    msg = str(exc).lower()
                                    if "minimum value" in msg or "zero size" in msg:
                                        raise
                                    if "reduce only" in msg and "increase position" in msg:
                                        dlog(task_id, log_message('exchanges_futures_hyperliquid_execution.execute_order_04'))
                                        break
                                    if "429" in msg:
                                        await asyncio.sleep(2)
                                        continue
                                    if is_post_only_rejection(exc, context="hyperliquid_chase"):
                                        await asyncio.sleep(quick_retry_delay)
                                        continue
                                    dlog(task_id, log_message('exchanges_futures_hyperliquid_execution.execute_order_03', f"{exc}"))
                                    await asyncio.sleep(0.5)
                        if current_order_id:
                            next_reprice_ts = asyncio.get_running_loop().time() + reprice_interval
                        await asyncio.sleep(_get_loop_wait_seconds())
                    except FillEvidenceError:
                        raise
                    except Exception as exc:
                        msg = str(exc).lower()
                        if "signing" in msg or "address" in msg or "not authorized" in msg:
                            raise
                        if "minimum value" in msg or "zero size" in msg:
                            raise
                        dlog(task_id, log_message('exchanges_futures_hyperliquid_execution.execute_order_02', f"{exc}"))
                        await asyncio.sleep(1)
            finally:
                if current_order_id:
                    try:
                        await _reconcile_current_order(finalize=True)
                    except FillEvidenceError:
                        raise
                    except Exception:
                        pass

            if current_order_id:
                raise RuntimeError(fi18n("ui.backend.text.order_cancel_unconfirmed", {"order": str(current_order_id)}))

            is_manual_cancel = cancel_event and cancel_event.is_set()
            if remaining_qty > 0 and not is_manual_cancel:
                time_passed = (datetime.now() - start_time).total_seconds()
                if timeout > 0 and time_passed >= (timeout - 1.0):
                    behavior_str = fi18n('ui.backend.text.execution_execute_order_016') if timeout_behavior == "TAKER" else fi18n('ui.backend.text.execution_execute_order_017')
                    dlog(task_id, log_message(
                        'exchanges_futures_hyperliquid_execution.execute_order_01',
                        f"{time_passed:.1f}",
                        f"{timeout}",
                        f"{behavior_str}",
                    ))

            if remaining_qty > 0 and not is_manual_cancel and timeout_behavior == "TAKER":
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
                except Exception:
                    pass

            avg = fill_progress.average(total_filled)
            self.set_last_execution_report(
                execution_identity=aggregate_execution_identity(item.get("execution_identity") for item in execution_fills),
                fills=execution_fills,
            )
            return total_filled, avg

        self.set_last_execution_report()
        return 0.0, 0.0
