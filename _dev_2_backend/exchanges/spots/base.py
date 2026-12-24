
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.chase_remainder import ChaseRemainder
from exchanges.chase_timing import LocalChaseTiming
from exchanges.core import (
    BaseNativeSDKAdapter,
    aggregate_execution_identity,
    extract_execution_identity,
)
from exchanges.core.fill_progress import ChaseFillProgress
from exchanges.order_recovery import confirm_order
from exchanges.fill_confirmation import (
    FillEvidenceError, OrderExecutionCancelled, explicit_zero_fill, market_order_status,
    merge_fill_evidence,
)
from exchanges.core.symbol_input import build_position_cache_key
from exchanges.order_errors import is_post_only_rejection
from exchanges.quantity import adjust_coin_quantity
from exchanges.native_clients.base import split_symbol, to_float
from exchanges.utils import adjust_price, adjust_quantity, dlog
import asyncio
from decimal import Decimal
from math import isfinite


_QUOTE_ONLY_SPOT_MARKET_BUY_EXCHANGES = {"gateio", "bitget"}


def _extract_order_fill_snapshot(order):
    if not isinstance(order, dict):
        return 0.0, 0.0
    info = order.get("info") if isinstance(order.get("info"), dict) else {}
    filled_qty = to_float(order.get("filled"), 0.0)
    if filled_qty <= 0:
        for key in (
            "executedQty",
            "cumExecQty",
            "cumFilledQty",
            "filledQty",
            "filledAmount",
            "filled_amount",
            "baseVolume",
            "accFillSz",
            "fillSz",
        ):
            filled_qty = to_float(info.get(key), 0.0)
            if filled_qty > 0:
                break

    avg_price = to_float(order.get("average"), 0.0)
    if avg_price <= 0:
        for key in ("avgPrice", "avgPx", "priceAvg", "fillPrice", "fill_price", "avg_deal_price"):
            avg_price = to_float(info.get(key), 0.0)
            if avg_price > 0:
                break

    if avg_price <= 0 and filled_qty > 0:
        cost_val = to_float(
            order.get("cost")
            or info.get("cummulativeQuoteQty")
            or info.get("cumExecValue")
            or info.get("quoteVolume")
            or info.get("filledTotal")
            or info.get("filled_total"),
            0.0,
        )
        if cost_val > 0:
            avg_price = cost_val / filled_qty

    return filled_qty, avg_price


class BaseSpotSDKAdapter(BaseNativeSDKAdapter):
    market_type = "spot"

    def _resolve_market_order_amount(self, side, qty_num, quote_amount, reference_price):
        exchange = str(self.exchange_id or "").strip().lower()
        side_upper = str(side or "").strip().upper()
        quote_amount_num = to_float(quote_amount, 0.0)
        reference_price_num = to_float(reference_price, 0.0)
        params = {}
        amount_num = qty_num

        if exchange == "okx":
            if side_upper == "BUY" and quote_amount_num > 0:
                amount_num = quote_amount_num
                params["tgtCcy"] = "quote_ccy"
            else:
                params["tgtCcy"] = "base_ccy"
            return amount_num, params

        if exchange == "bybit":
            if side_upper == "BUY" and quote_amount_num > 0:
                amount_num = quote_amount_num
                params["marketUnit"] = "quoteCoin"
            else:
                params["marketUnit"] = "baseCoin"
            return amount_num, params

        if exchange in _QUOTE_ONLY_SPOT_MARKET_BUY_EXCHANGES:
            if side_upper == "BUY":
                if quote_amount_num > 0:
                    amount_num = quote_amount_num
                elif qty_num > 0 and reference_price_num > 0:
                    amount_num = qty_num * reference_price_num
                else:
                    raise Exception(fi18n('ui.backend.text.base_resolve_market_order_amount_001'))
            return amount_num, params

        return amount_num, params

    async def _ensure_client(self):
        if not self.client:
            await self.init_client()
        return self.client

    async def _ensure_markets(self, client=None):
        client = client or await self._ensure_client()
        await client.load_markets()
        return client

    async def _resolve_market(self, symbol_input, client=None):
        client = await self._ensure_markets(client=client)
        return client.market(symbol_input)

    def get_ws_url(self, symbols):
        return None

    def get_ws_subscribe_payload(self, symbols):
        return None

    def parse_ws_message(self, msg):
        return None

    async def get_rest_price(self, symbol, market_type=None):
        temp_client = None
        client = self.client
        try:
            if client is None:
                temp_client = self.build_public_client()
                client = temp_client
            await client.load_markets()
            ticker = await client.fetch_ticker(symbol)
            return to_float(ticker.get("last") or ticker.get("close"), 0.0)
        except Exception:
            return 0.0
        finally:
            if temp_client:
                try:
                    await temp_client.close()
                except Exception:
                    pass

    async def get_price_types(self, symbol):
        temp_client = None
        client = self.client
        try:
            if client is None:
                temp_client = self.build_public_client()
                client = temp_client
            await client.load_markets()
            if hasattr(client, "fetch_price_types"):
                result = await client.fetch_price_types(symbol)
                if isinstance(result, dict) and result:
                    return result
            ticker = await client.fetch_ticker(symbol)
            last_price = to_float(ticker.get("last") or ticker.get("close"), 0.0)
            prices = {
                self.rest_price_type: last_price,
                "BEST_BID": to_float(ticker.get("bid"), 0.0),
                "BEST_ASK": to_float(ticker.get("ask"), 0.0),
            }
            return {key: value for key, value in prices.items() if value > 0}
        except Exception:
            return {}
        finally:
            if temp_client:
                try:
                    await temp_client.close()
                except Exception:
                    pass

    async def get_mark_price(self, symbol):
        return await self.get_rest_price(symbol)

    async def fetch_position(self, symbol, position_side=None):
        client = await self._ensure_client()
        market = await self._resolve_market(symbol, client=client)
        self.log_position_fetch("single", symbol=market.get("symbol") or symbol, side=position_side)
        base = str(market.get("base") or "").strip().upper()
        try:
            balance = await client.fetch_balance(base)
        except TypeError:
            balance = await client.fetch_balance()
        row = balance.get(base, {}) if isinstance(balance, dict) else {}
        total = to_float(row.get("total"), 0.0)
        if total <= 0:
            total = to_float(row.get("free"), 0.0) + to_float(row.get("used"), 0.0)
        return total, 0.0

    async def fetch_position_snapshot(self, symbol, position_side=None):
        client = await self._ensure_client()
        market = await self._resolve_market(symbol, client=client)
        base = str(market.get("base") or "").strip().upper()
        self.log_position_fetch("single", symbol=market.get("symbol") or symbol, side=position_side)
        balance = await client.fetch_balance(base)
        row = balance.get(base, {}) if isinstance(balance, dict) else {}
        total = to_float(row.get("total"), 0.0)
        if total <= 0:
            total = to_float(row.get("free"), 0.0) + to_float(row.get("used"), 0.0)

        return {
            "long": total,
            "short": 0.0,
            "long_entry": 0.0,
            "short_entry": 0.0,
        }

    async def fetch_all_positions_cache(self):
        client = await self._ensure_client()
        self.log_position_fetch("full")
        balance = await client.fetch_balance()
        cache = {}
        totals = balance.get("total", {}) if isinstance(balance, dict) else {}
        for asset, total_raw in (totals or {}).items():
            total = to_float(total_raw, 0.0)
            if total <= 0:
                continue
            asset_name = str(asset or "").strip().upper()
            if not asset_name:
                continue
            key = build_position_cache_key(self.exchange_id, "SPOT", asset_name, "")
            if not key:
                continue
            cache[key] = {
                "long": total,
                "short": 0.0,
                "long_entry": 0.0,
                "short_entry": 0.0,
            }
        return cache

    async def get_market_info(self, symbol_input):
        market = await self._resolve_market(symbol_input)
        precision = market.get("precision", {}) or {}
        limits = market.get("limits", {}) or {}
        amount_limits = limits.get("amount", {}) if isinstance(limits, dict) else {}
        cost_limits = limits.get("cost", {}) if isinstance(limits, dict) else {}
        return {
            "symbol": market["symbol"],
            "step_size": str(precision.get("amount") or "0"),
            "tick_size": str(precision.get("price") or "0"),
            "min_notional": to_float((cost_limits or {}).get("min"), 0.0),
            "min_size": to_float((amount_limits or {}).get("min"), 0.0),
            "contract_size": 1.0,
        }

    async def cancel_order(self, symbol, order_id):
        client = await self._ensure_client()
        return await client.cancel_order(str(order_id), symbol)

    async def _cancel_limit_chase_order(self, symbol, order_id):
        return await self.cancel_order(symbol, order_id)

    async def fetch_order(self, order_id, symbol):
        client = await self._ensure_client()
        return await client.fetch_order(str(order_id), symbol)

    async def get_order_status(self, symbol, order_id):
        order = await self.fetch_order(order_id, symbol)
        filled_qty, avg_price = _extract_order_fill_snapshot(order)
        return {
            "status": market_order_status(order),
            "avg_price": avg_price,
            "filled_qty": filled_qty,
            "fill_quantity_confirmed": filled_qty > 0 or explicit_zero_fill(order),
            "execution_identity": extract_execution_identity(order),
        }

    async def get_trailing_order_status(self, symbol, order_id):
        return await self.get_order_status(symbol, order_id)

    async def place_limit_common(self, symbol, side, qty, price, action="OPEN", **kwargs):
        client = await self._ensure_client()
        market_info = await self.get_market_info(symbol)
        qty_num = to_float(adjust_quantity(qty, market_info["step_size"]), 0.0)
        price_num = to_float(adjust_price(price, market_info["tick_size"]), 0.0)
        if qty_num <= 0:
            raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_002'))
        if price_num <= 0:
            raise Exception(fi18n('ui.backend.text.base_place_limit_common_002'))

        params = dict(kwargs or {})
        order = await client.create_order(symbol, "limit", str(side or "").lower(), qty_num, price_num, params=params)
        order_id = order.get("id") or (order.get("info") or {}).get("id")
        if not order_id:
            raise Exception(fi18n('ui.backend.text.base_place_limit_common_001'))
        return str(order_id)

    async def place_market_common(self, symbol, side, qty, action="OPEN", **kwargs):
        client = await self._ensure_client()
        market_info = await self.get_market_info(symbol)
        qty_num = to_float(adjust_quantity(qty, market_info["step_size"]), 0.0)

        params = dict(kwargs or {})
        quote_amount = params.pop("quoteAmount", params.pop("quote_amount", 0.0))
        reference_price = params.pop("referencePrice", params.pop("reference_price", 0.0))
        params.pop("timeInForce", None)
        params.pop("time_in_force", None)
        params.pop("postOnly", None)
        params.pop("orderMode", None)

        amount_num, extra_params = self._resolve_market_order_amount(
            side,
            qty_num,
            quote_amount,
            reference_price,
        )
        amount_num = to_float(amount_num, 0.0)
        if amount_num <= 0:
            raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_002'))
        params.update(extra_params)

        order = await client.create_order(
            symbol,
            "market",
            str(side or "").lower(),
            amount_num,
            None,
            params=params,
        )
        order_id = order.get("id") or (order.get("info") or {}).get("id")
        if not order_id:
            raise Exception(fi18n('ui.backend.text.base_place_limit_common_001'))
        return str(order_id)

    async def get_klines(self, symbol, interval, limit):
        client = await self._ensure_client()
        await client.load_markets()
        return await client.fetch_ohlcv(symbol, timeframe=interval, limit=limit)

    async def fetch_order_book(self, symbol, limit=5):
        client = await self._ensure_client()
        await client.load_markets()
        return await client.fetch_order_book(symbol, limit=limit)

    async def fetch_balance(self):
        client = await self._ensure_client()
        return await client.fetch_balance()

    async def edit_order(self, symbol, order_id, side, quantity, price, params=None):
        client = await self._ensure_client()
        response = await client.edit_order(
            str(order_id),
            symbol,
            "limit",
            str(side or "").lower(),
            float(quantity),
            float(price),
            params or {},
        )
        new_id = response.get("id") or order_id
        return str(new_id), response

    async def _execute_limit_chase_order(
        self,
        *,
        symbol,
        side,
        action,
        amount,
        timeout,
        timeout_behavior,
        step_size,
        tick_size,
        task_id,
        cancel_event,
        chase_interval,
        reference_price_provider,
        cancel_limit_order,
        order_market_info=None,
        fill_update=None,
    ):
        if not callable(reference_price_provider):
            raise Exception(fi18n('ui.backend.text.base_execute_limit_chase_order_001'))

        remaining_qty = Decimal(str(to_float(amount, 0.0)))
        filled_quantity = Decimal(0)
        total_filled = 0.0
        total_value = 0.0
        current_order_id = None
        finalization_started = False
        current_order_snapshot = 0.0
        current_order_value_snapshot = 0.0
        current_order_priced_qty = 0.0
        last_placed_price = 0.0
        execution_fills = []
        fill_progress = ChaseFillProgress(fill_update)

        loop = asyncio.get_running_loop()
        timeout_seconds = max(to_float(timeout, 0.0), 0.0)
        chase_timing = LocalChaseTiming(timeout_seconds, cancel_event)
        remainder_order = ChaseRemainder(self, order_market_info, action, market_type="SPOT")
        normalized_timeout_behavior = (
            "TAKER" if str(timeout_behavior or "").strip().upper() == "TAKER" else "CANCEL"
        )
        status_poll_interval = 1.0
        reprice_interval = max(to_float(chase_interval, 1.0), 0.3)
        next_reprice_ts = 0.0
        quick_retry_delay = 0.1

        dlog(task_id, log_message(
            'exchanges_spots_base.execute_limit_chase_order_05',
            f"{self.exchange_id}",
            f"{symbol}",
            f"{side}",
            f"{amount}",
        ))

        def _loop_wait_seconds():
            wait_s = status_poll_interval
            if current_order_id and next_reprice_ts > 0:
                remain = next_reprice_ts - loop.time()
                if remain > 0:
                    wait_s = min(wait_s, max(remain, 0.05))
            return max(wait_s, 0.05)

        async def _fetch_order_snapshot(order_id):
            snapshot = {"status": "UNKNOWN", "filled": 0.0, "average": 0.0, "execution_identity": "", "zero_confirmed": False}
            order_data = None
            try:
                fetch = getattr(self, "fetch_order_for_confirmation", None) or self.fetch_order
                order_data = await fetch(order_id, symbol)
            except Exception:
                order_data = None

            if isinstance(order_data, dict) and order_data.get("id") and str(order_data["id"]) != str(order_id):
                return snapshot
            if isinstance(order_data, dict):
                snapshot["status"] = order_data.get("status", snapshot["status"])
                filled_qty, avg_price = _extract_order_fill_snapshot(order_data)
                snapshot["filled"] = filled_qty
                snapshot["average"] = avg_price
                snapshot["zero_confirmed"] = explicit_zero_fill(order_data)
                snapshot["execution_identity"] = extract_execution_identity(order_data)

            normalized_status = market_order_status(snapshot)
            need_status_fallback = not isinstance(order_data, dict) or normalized_status == "UNKNOWN"
            if (snapshot["average"] <= 0 or snapshot["filled"] <= 0) and (
                normalized_status in {"FILLED", "CANCELLED", "FAILED"}
                or snapshot["filled"] > 0
                or snapshot["average"] > 0
            ):
                need_status_fallback = True

            if need_status_fallback:
                try:
                    fetch_status = getattr(self, "get_order_status_for_confirmation", None) or self.get_order_status
                    status_data = await fetch_status(symbol, order_id)
                    if isinstance(status_data, dict):
                        fallback_status = market_order_status(status_data)
                        if normalized_status == "UNKNOWN" or fallback_status in {"FILLED", "CANCELLED", "FAILED"}:
                            snapshot["status"] = fallback_status
                        if fallback_status in {"CANCELLED", "FAILED"}:
                            snapshot["zero_confirmed"] |= explicit_zero_fill(status_data)
                        status_filled = to_float(
                            status_data.get("filled_qty", status_data.get("filled")),
                            0.0,
                        )
                        status_avg = to_float(
                            status_data.get("avg_price", status_data.get("average")),
                            0.0,
                        )
                        if fallback_status in {"FILLED", "CANCELLED", "FAILED"} and status_filled < snapshot["filled"]:
                            if normalized_status not in {"FILLED", "CANCELLED", "FAILED"}:
                                snapshot["status"] = "UNKNOWN"
                        else:
                            snapshot["filled"], snapshot["average"] = merge_fill_evidence(
                                snapshot["filled"], snapshot["average"], status_filled, status_avg,
                            )
                        status_identity = extract_execution_identity(status_data)
                        if status_identity:
                            snapshot["execution_identity"] = status_identity
                except Exception:
                    pass
            return snapshot

        async def _apply_snapshot(snapshot):
            nonlocal remaining_qty, total_filled, total_value, current_order_snapshot, current_order_value_snapshot
            nonlocal current_order_priced_qty, filled_quantity
            status_norm = market_order_status(snapshot)
            filled_now = to_float(snapshot.get("filled"), 0.0)
            avg_now = to_float(snapshot.get("average"), 0.0)
            delta_qty = Decimal(str(filled_now)) - Decimal(str(current_order_snapshot))
            delta = float(delta_qty)
            if delta >= 0 and filled_now > 0 and avg_now > 0:
                value_now = filled_now * avg_now
                total_value += value_now - current_order_value_snapshot
                current_order_value_snapshot = value_now
                current_order_priced_qty = filled_now
            if delta > 0:
                execution_identity = extract_execution_identity(snapshot) or "maker"
                execution_fills.append(
                    {
                        "qty": delta,
                        "avg_price": avg_now,
                        "execution_identity": execution_identity,
                    }
                )
                filled_quantity += delta_qty
                total_filled = float(filled_quantity)
                remaining_qty = max(remaining_qty - delta_qty, Decimal(0))
                current_order_snapshot = filled_now
                dlog(task_id, log_message('exchanges_spots_base.apply_snapshot_01', f"{delta:.6f}", f"{remaining_qty:.6f}"))
            fill_progress.update(total_filled, current_order_id, filled_now, avg_now)
            return status_norm

        async def _reconcile_current_order(*, finalize=False):
            nonlocal current_order_id, current_order_snapshot, current_order_value_snapshot, next_reprice_ts
            nonlocal current_order_priced_qty, finalization_started
            if not current_order_id:
                return None
            if finalize:
                finalization_started = True
            last_avg = (
                current_order_value_snapshot / current_order_snapshot
                if current_order_snapshot > 0 and current_order_priced_qty == current_order_snapshot else 0
            )
            async def cancel_snapshot():
                nonlocal finalization_started
                finalization_started = True
                row = await cancel_limit_order(symbol, current_order_id)
                if isinstance(row, dict) and str(row.get("id")) == str(current_order_id):
                    filled, average = _extract_order_fill_snapshot(row)
                    return dict(row, filled=filled, average=average, zero_confirmed=explicit_zero_fill(row))

            snapshot, qty, avg = await confirm_order(
                current_order_id, lambda: _fetch_order_snapshot(current_order_id),
                lambda row: (row["filled"], row["average"]),
                task_id=task_id, cancel_event=cancel_event, monitor=True, finalize=finalize,
                cancel=cancel_snapshot, use_cancel_receipt=True,
                known=(current_order_snapshot, last_avg), zero=lambda row: row["zero_confirmed"],
                propagate_cancel_before_settlement=True,
            )
            latest_status = await _apply_snapshot(dict(snapshot, filled=qty, average=avg))
            if finalize:
                current_order_id = None
                current_order_snapshot = 0.0
                current_order_value_snapshot = 0.0
                current_order_priced_qty = 0.0
                next_reprice_ts = 0.0
            return latest_status

        submitting = False
        try:
            while True:
                if chase_timing.stopped:
                    break

                if current_order_id:
                    try:
                        status_norm = await _reconcile_current_order()
                    except FillEvidenceError:
                        raise
                    except Exception as exc:
                        dlog(task_id, log_message('exchanges_spots_base.execute_limit_chase_order_04', f"{exc}"))
                        status_norm = None
                    if status_norm == "FILLED":
                        current_order_id = None
                        break
                    if status_norm in {"CANCELLED", "FAILED"}:
                        current_order_id = None
                        current_order_snapshot = 0.0
                        current_order_value_snapshot = 0.0
                        current_order_priced_qty = 0.0
                        next_reprice_ts = 0.0

                if remaining_qty <= 0:
                    break
                if current_order_id and loop.time() < next_reprice_ts:
                    await chase_timing.wait(_loop_wait_seconds())
                    continue

                raw_price = await chase_timing.read_price(
                    reference_price_provider, side, log=lambda message: dlog(task_id, message),
                )
                if chase_timing.stopped:
                    break
                if raw_price <= 0:
                    await chase_timing.wait(_loop_wait_seconds())
                    continue
                price_adj = to_float(adjust_price(raw_price, tick_size), 0.0)
                if price_adj <= 0:
                    await chase_timing.wait(_loop_wait_seconds())
                    continue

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
                    qty_adj = to_float(adjust_quantity(remaining_qty, step_size), 0.0)
                    if qty_adj <= 0:
                        break
                    submitting = True
                    try:
                        current_order_id = str(
                            await self.place_limit_common(
                                symbol,
                                side,
                                qty_adj,
                                price_adj,
                                action=action,
                                postOnly=True,
                            )
                        )
                    except Exception as exc:
                        if remainder_order.finish_if_rejected(exc, total_filled):
                            submitting = False
                            break
                        if is_post_only_rejection(exc, context="spot_chase"):
                            submitting = False
                            dlog(task_id, log_message('exchanges_spots_base.execute_limit_chase_order_03'))
                            await chase_timing.wait(quick_retry_delay)
                            continue
                        raise
                    submitting = False
                    finalization_started = False
                    current_order_snapshot = 0.0
                    current_order_value_snapshot = 0.0
                    current_order_priced_qty = 0.0
                    last_placed_price = price_adj
                    dlog(task_id, log_message('exchanges_spots_base.execute_limit_chase_order_02', f"{price_adj}", f"{qty_adj}"))
                    next_reprice_ts = loop.time() + reprice_interval
                    await chase_timing.wait(quick_retry_delay)
                    continue

                if current_order_id:
                    next_reprice_ts = loop.time() + reprice_interval
                await chase_timing.wait(_loop_wait_seconds())
        except OrderExecutionCancelled:
            raise
        except asyncio.CancelledError as exc:
            if submitting:
                raise
            raise OrderExecutionCancelled() from exc
        finally:
            timed_out = chase_timing.expired
            # A failed final confirmation already carries the order ID and known fills.
            if current_order_id and not finalization_started:
                await _reconcile_current_order(finalize=True)

        taker_qty = 0.0
        if (
            timed_out
            and not remainder_order.finished
            and not (cancel_event and cancel_event.is_set())
            and normalized_timeout_behavior == "TAKER"
            and remaining_qty > 0
        ):
            taker_market_info = {"step_size": step_size, **(order_market_info or {})}
            taker_qty = adjust_coin_quantity(self, remaining_qty, taker_market_info)
        taker_reference_price = 0.0
        if (
            taker_qty > 0
            and self.exchange_id in _QUOTE_ONLY_SPOT_MARKET_BUY_EXCHANGES
            and str(side).upper() == "BUY"
        ):
            async def read_best_ask(_side):
                book = await self.fetch_order_book(symbol, limit=5)
                asks = book.get("asks") or []
                return asks[0][0] if asks else 0.0

            taker_reference_price = await LocalChaseTiming(5.0, cancel_event).read_price(
                read_best_ask, side, log=lambda message: dlog(task_id, message),
            )
            if not isfinite(taker_reference_price) or taker_reference_price <= 0:
                taker_qty = 0.0
                if not (cancel_event and cancel_event.is_set()):
                    dlog(task_id, log_message('exchanges_spots_base.chase_taker_best_ask_unavailable'))

        if taker_qty > 0 and not (cancel_event and cancel_event.is_set()):
            dlog(task_id, log_message('exchanges_spots_base.execute_limit_chase_order_01', f"{taker_qty:.6f}"))
            try:
                taker_filled, taker_avg = await self.execute_order(
                    symbol=symbol,
                    side=side,
                    action=action,
                    amount=taker_qty,
                    mode="MARKET",
                    timeout=timeout,
                    timeout_behavior=timeout_behavior,
                    step_size=step_size,
                    tick_size=tick_size,
                    task_id=task_id,
                    cancel_event=cancel_event,
                    chase_interval=chase_interval,
                    reference_price=taker_reference_price,
                )
            except Exception as exc:
                if not remainder_order.finish_if_rejected(exc, total_filled):
                    raise
                taker_filled, taker_avg = 0.0, 0.0
            taker_filled = to_float(taker_filled, 0.0)
            taker_avg = to_float(taker_avg, 0.0)
            if taker_filled > 0:
                taker_report = self.consume_last_execution_report()
                taker_identity = str(taker_report.get("execution_identity") or "").strip() or "taker"
                execution_fills.append(
                    {
                        "qty": taker_filled,
                        "avg_price": taker_avg,
                        "execution_identity": taker_identity,
                    }
                )
                total_filled = float(filled_quantity + Decimal(str(taker_filled)))
                fill_progress.update(total_filled, "taker", taker_filled, taker_avg)
                if taker_avg > 0:
                    total_value += taker_filled * taker_avg

        avg_price = (total_value / total_filled) if total_filled > 0 and total_value > 0 else 0.0
        self.set_last_execution_report(
            execution_identity=aggregate_execution_identity(item.get("execution_identity") for item in execution_fills),
            fills=execution_fills,
        )
        return total_filled, avg_price

    async def execute_order(
        self,
        symbol,
        side,
        action,
        amount,
        mode="MARKET",
        timeout=600,
        timeout_behavior="CANCEL",
        step_size="0",
        tick_size="0",
        task_id="unknown",
        cancel_event=None,
        chase_interval=1.0,
        quote_amount=0.0,
        reference_price=0.0,
        reference_price_provider=None,
        fill_update=None,
        order_market_info=None,
    ):
        mode_up = str(mode or "MARKET").strip().upper()
        if mode_up == "LIMIT_CHASE":
            return await self._execute_limit_chase_order(
                symbol=symbol,
                side=side,
                action=action,
                amount=amount,
                timeout=timeout,
                timeout_behavior=timeout_behavior,
                step_size=step_size,
                tick_size=tick_size,
                task_id=task_id,
                cancel_event=cancel_event,
                chase_interval=chase_interval,
                reference_price_provider=reference_price_provider,
                cancel_limit_order=self._cancel_limit_chase_order,
                order_market_info=order_market_info,
                fill_update=fill_update,
            )
        if mode_up != "MARKET":
            raise Exception(fi18n('ui.backend.text.base_execute_order_001', {'p0': str(str(self.exchange_id or '').upper()), 'p1': str(mode_up)}))

        from order_market_execution import execute_market_order

        result = await execute_market_order(
            adapter=self, symbol=symbol, side=side, action=action, amount=amount,
            market_info=None, quote_amount=quote_amount, reference_price=reference_price,
            limit_price=0, time_in_force="", cancel_event=cancel_event, task_id=task_id,
            extract_fill_snapshot=_extract_order_fill_snapshot, order_update=None,
        )
        self.set_last_execution_report(execution_identity=result.execution_identity)
        return result


class BaseSpotUnsupportedConditionalMixin:
    def _spot_conditional_not_supported(self):
        raise Exception(fi18n('ui.backend.text.base_spot_conditional_not_supported_001', {'p0': str(str(self.exchange_id or '').upper())}))

    async def place_stop_order(self, symbol, side, qty, stop_price, reduce_only=False, trigger_price_ref=None):
        self._spot_conditional_not_supported()

    async def place_conditional_order(
        self,
        symbol,
        side,
        qty,
        trigger_price,
        trigger_condition=">=",
        order_type="LIMIT",
        order_price=0.0,
        reduce_only=False,
        time_in_force="GTC",
        trigger_price_ref="LAST",
    ):
        self._spot_conditional_not_supported()

    async def get_conditional_order_status(self, symbol, order_id):
        self._spot_conditional_not_supported()

    async def cancel_conditional_order(self, symbol, order_id):
        self._spot_conditional_not_supported()


class BaseSpotUnsupportedTrailingMixin:
    def _spot_trailing_not_supported(self):
        raise Exception(fi18n('ui.backend.text.base_spot_trailing_not_supported_001', {'p0': str(str(self.exchange_id or '').upper())}))

    async def place_trailing_order(
        self,
        symbol,
        side,
        qty,
        activation_price=None,
        callback_rate=None,
        callback_distance=None,
        callback_mode=None,
        reduce_only=False,
        trigger_price_ref="LAST",
        action="OPEN",
    ):
        self._spot_trailing_not_supported()

    async def cancel_trailing_order(self, symbol, order_id, side=None, action="OPEN"):
        self._spot_trailing_not_supported()
