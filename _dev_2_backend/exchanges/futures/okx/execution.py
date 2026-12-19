from exchanges.fill_confirmation import FillEvidenceError, explicit_zero_fill, market_order_status, merge_fill_evidence, resolve_terminal_fill, unknown_order

from exchanges.core.fill_progress import ChaseFillProgress
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
import asyncio
from strategies.order_submission import submit_prepared_order
import time
import uuid
from datetime import datetime
from decimal import Decimal

from exchanges.core import aggregate_execution_identity, extract_execution_identity
from exchanges.quantity import coin_to_driver_quantity, driver_to_coin_quantity
from exchanges.utils import adjust_price, adjust_quantity, dlog
from ._fills import okx_driver_fill_snapshot, okx_fill_rows_driver_snapshot, okx_to_float
from order_market_execution import execute_market_order


def _okx_execution_to_float(value, default=0.0):
    return okx_to_float(value, default)


def _extract_order_fill_snapshot(order, market_info=None):
    return okx_driver_fill_snapshot(order, market_info)


def _extract_okx_fill_rows_snapshot(rows):
    return okx_fill_rows_driver_snapshot(rows)


class OKXExecutionMixin:
    async def place_native_chase_limit_order(
        self,
        symbol,
        side,
        qty,
        action="OPEN",
        chase_type="distance",
        chase_value=0.0,
        max_chase_type=None,
        max_chase_value=None,
        reduce_only=False,
    ):
        if not self.client:
            await self.init_client()

        def _fmt_num(raw):
            try:
                dec = Decimal(str(raw))
                text = format(dec, "f")
                if "." in text:
                    text = text.rstrip("0").rstrip(".")
                return text if text else "0"
            except Exception:
                return str(raw)

        side_up = str(side or "").strip().upper()
        if side_up not in ["BUY", "SELL"]:
            raise Exception(fi18n('ui.backend.text.direction_param_invalid'))

        action_up = str(action or "OPEN").strip().upper()
        if bool(reduce_only) or action_up == "CLOSE":
            pos_side = "long" if side_up == "SELL" else "short"
        else:
            pos_side = "long" if side_up == "BUY" else "short"

        chase_type_raw = str(chase_type or "distance").strip().lower()
        if chase_type_raw not in ["distance", "ratio"]:
            chase_type_raw = "distance"

        chase_val = float(chase_value or 0.0)
        if chase_val < 0:
            chase_val = 0.0

        max_type = str(max_chase_type or "").strip().lower()
        if max_type not in ["distance", "ratio"]:
            max_type = ""

        try:
            max_val = float(max_chase_value or 0.0)
        except Exception:
            max_val = 0.0
        if max_val < 0:
            max_val = 0.0

        await self.client.load_markets()
        market = self.client.market(symbol)
        params = {
            "instId": market["id"],
            "tdMode": self.order_margin_mode(),
            "side": side_up.lower(),
            "ordType": "chase",
            "sz": _fmt_num(qty),
            "posSide": pos_side,
            "chaseType": chase_type_raw,
            "chaseVal": _fmt_num(chase_val),
            "algoClOrdId": f"chase{uuid.uuid4().hex[:24]}",
        }
        if bool(reduce_only) or action_up == "CLOSE":
            params["reduceOnly"] = "true"
        if max_type and max_val > 0:
            params["maxChaseType"] = max_type
            params["maxChaseVal"] = _fmt_num(max_val)

        call = getattr(self.client, "privatePostTradeOrderAlgo", None)
        if not call:
            raise Exception(fi18n('ui.backend.text.execution_place_native_chase_limit_order_001'))
        result = await call(params)
        if not isinstance(result, dict):
            raise Exception(fi18n('ui.backend.text.execution_place_native_chase_limit_order_002', {'p0': str(result)}))
        if str(result.get("code")) != "0":
            data = result.get("data") or []
            first = data[0] if data else {}
            detail_code = str(first.get("sCode") or "").strip()
            detail_msg = str(first.get("sMsg") or result.get("msg") or result).strip()
            translator = getattr(self.client, "translate_okx_error_msg", None)
            if callable(translator):
                detail_msg = translator(detail_code or result.get("code"), detail_msg)
            if detail_code:
                raise Exception(fi18n('ui.backend.text.execution_place_native_chase_limit_order_003', {'p0': str(detail_code), 'p1': str(detail_msg)}))
            raise Exception(fi18n('ui.backend.text.execution_place_native_chase_limit_order_004', {'p0': str(detail_msg)}))

        data = result.get("data") or []
        first = data[0] if data else {}
        algo_id = first.get("algoId") or first.get("ordId")
        if not algo_id:
            raise Exception(fi18n('ui.backend.text.execution_place_native_chase_limit_order_005', {'p0': str(result)}))
        return str(algo_id)

    async def get_native_chase_order_status(self, symbol, algo_id):
        if not self.client:
            await self.init_client()
        try:
            await self.client.load_markets()
            market = self.client.market(symbol)
            inst_id = market["id"]
            try:
                market_info = await self.get_market_info(symbol)
                symbol = market_info["symbol"]
            except Exception:
                market_info = {"contract_size": market.get("contractSize") or 1.0}

            def _safe_float(value, default=0.0):
                try:
                    return float(value)
                except Exception:
                    return default

            def _to_coin_qty(driver_qty):
                return driver_to_coin_quantity(self, driver_qty, market_info)

            async def _fetch_fill_snapshot_by_order_id(order_id):
                if not order_id:
                    return 0.0, 0.0, ""
                fill_call = getattr(self.client, "privateGetTradeFills", None)
                if not callable(fill_call):
                    return 0.0, 0.0, ""
                try:
                    result = await fill_call({"instId": inst_id, "ordId": str(order_id), "limit": "100"})
                    rows = result.get("data") or []
                    fill_qty, fill_avg = _extract_okx_fill_rows_snapshot(rows)
                    return fill_qty, fill_avg, extract_execution_identity({"fills": rows})
                except Exception:
                    return 0.0, 0.0, ""

            async def _normalize_algo_payload(algo_order, source_tag):
                raw_state = str(algo_order.get("state") or "").lower()
                child_order_ids = []

                def _push_child_order_id(raw_id):
                    text = str(raw_id or "").strip()
                    if text and text not in child_order_ids:
                        child_order_ids.append(text)

                _push_child_order_id(algo_order.get("ordId"))
                raw_ord_id_list = algo_order.get("ordIdList")
                if isinstance(raw_ord_id_list, (list, tuple)):
                    for one_ord_id in raw_ord_id_list:
                        _push_child_order_id(one_ord_id)
                elif isinstance(raw_ord_id_list, str):
                    cleaned = raw_ord_id_list.strip().strip("[]")
                    for one_ord_id in cleaned.replace('"', "").replace("'", "").split(","):
                        _push_child_order_id(one_ord_id)

                ord_id = child_order_ids[-1] if child_order_ids else None
                # actualSz / actualPx 是实际委托数量和委托价格，不能作为成交数据。
                actual_px = _safe_float(algo_order.get("avgPx"), 0.0)
                price_source = "real_algo_avgPx" if actual_px > 0 else "none"
                actual_sz = _safe_float(algo_order.get("accFillSz"), 0.0)
                parent_fill_qty = actual_sz
                filled_source = "real_algo_accFillSz" if actual_sz > 0 else "none"
                execution_identity = extract_execution_identity(algo_order)
                total_sz = _safe_float(algo_order.get("sz") or 0.0)

                if raw_state == "live":
                    mapped = "PENDING"
                elif raw_state == "canceled":
                    mapped = "CANCELLED"
                elif raw_state in ["order_failed", "partially_failed"]:
                    mapped = "FAILED"
                elif raw_state == "effective":
                    mapped = "FILLED" if actual_sz > 0 else "CANCELLED"
                elif raw_state == "partially_effective":
                    mapped = "RUNNING"
                else:
                    mapped = "UNKNOWN"

                # 追价换单的子单可能只出现在普通订单历史里。
                linked_orders = {}
                history_required = (
                    raw_state in {"canceled", "order_failed", "partially_failed", "effective"}
                    and algo_order.get("accFillSz") in (None, "")
                )
                history_complete = not history_required
                if history_required:
                    try:
                        found = await self.client.fetch_chase_child_orders(
                            symbol, algo_id, algo_order.get("cTime"), algo_order.get("uTime"),
                        )
                    except Exception:
                        found = None
                    if found:
                        linked_orders = found
                        history_complete = True
                        for child_id in linked_orders:
                            _push_child_order_id(child_id)
                        ord_id = max(child_order_ids, key=lambda value: (len(value), value))

                child_filled = 0.0
                child_value = 0.0
                priced_child_filled = 0.0
                children_terminal = history_complete
                children_zero = True
                for child_id in child_order_ids:
                    fetched_filled, fetched_avg = 0.0, 0.0
                    child_zero = False
                    try:
                        fetched = linked_orders.get(child_id) or await self.client.fetch_order(child_id, symbol)
                        child_status = market_order_status(fetched)
                        child_zero = child_status in {"CANCELLED", "FAILED"} and explicit_zero_fill(fetched)
                        fetched_filled, fetched_avg = _extract_order_fill_snapshot(fetched, market_info)
                        children_terminal &= child_status in {"FILLED", "CANCELLED", "FAILED"} and (
                            child_zero or fetched_filled > 0
                        )
                        children_zero &= child_zero
                        raw = str(fetched.get("status") or "").lower()
                        status_map = {
                            "open": "RUNNING",
                            "partially_filled": "RUNNING",
                            "closed": "FILLED",
                            "filled": "FILLED",
                            "canceled": "CANCELLED",
                            "cancelled": "CANCELLED",
                            "rejected": "FAILED",
                        }
                        child_mapped = status_map.get(raw)
                        if child_mapped and mapped == "UNKNOWN":
                            mapped = child_mapped
                        execution_identity = extract_execution_identity(fetched) or execution_identity
                    except Exception:
                        children_terminal = False
                        children_zero = False
                    if not child_zero and (fetched_filled <= 0 or fetched_avg <= 0):
                        fills_qty, fills_avg, fills_identity = await _fetch_fill_snapshot_by_order_id(child_id)
                        if fills_qty >= fetched_filled and fills_qty > 0:
                            fetched_filled, fetched_avg = fills_qty, fills_avg
                            execution_identity = fills_identity or execution_identity
                    child_filled += fetched_filled
                    if fetched_avg > 0:
                        child_value += fetched_filled * fetched_avg
                        priced_child_filled += fetched_filled

                if child_filled > 0 and child_filled >= actual_sz:
                    child_has_more = child_filled > actual_sz
                    actual_sz = child_filled
                    filled_source = "real_child_order_filled"
                    if priced_child_filled == child_filled:
                        actual_px = child_value / child_filled
                        price_source = "real_child_order_avg"
                    elif child_has_more:
                        actual_px = 0.0
                        price_source = "none"

                if raw_state == "effective":
                    mapped = "FILLED" if actual_sz > 0 else "CANCELLED"
                if raw_state in {"live", "partially_effective"}:
                    mapped = "RUNNING"
                elif not children_terminal and not (total_sz > 0 and parent_fill_qty >= total_sz and actual_px > 0):
                    mapped = "UNKNOWN"
                filled_coin = _to_coin_qty(actual_sz)
                total_coin = _to_coin_qty(total_sz)
                priced_coin = _to_coin_qty(priced_child_filled)
                return {
                    "status": mapped,
                    "avg_price": actual_px,
                    "filled_qty": filled_coin,
                    "filled_qty_coin": filled_coin,
                    "filled_qty_driver": actual_sz,
                    "fill_quantity_confirmed": (
                        raw_state in {"canceled", "order_failed", "partially_failed", "effective"}
                        and children_terminal
                        and (
                            (bool(child_order_ids) and children_zero)
                            or explicit_zero_fill({"accFillSz": algo_order.get("accFillSz")})
                        )
                    ),
                    "contract_filled": actual_sz,
                    "total_qty": total_coin,
                    "total_qty_driver": total_sz,
                    "filled_source": filled_source,
                    "price_source": price_source,
                    "priced_fill_qty": priced_coin,
                    "priced_fill_value": child_value * priced_coin / priced_child_filled if priced_child_filled else 0.0,
                    "child_order_id": str(ord_id) if ord_id else None,
                    "execution_identity": execution_identity or ("maker" if actual_sz > 0 else ""),
                    "raw_state": raw_state,
                    "source": source_tag,
                }

            try:
                result = await self.client.privateGetTradeOrderAlgo({"instId": inst_id, "algoId": str(algo_id)})
                data = result.get("data") or []
                if data:
                    return await _normalize_algo_payload(data[0], "detail_with_inst")
            except Exception:
                pass

            try:
                result = await self.client.privateGetTradeOrderAlgo({"algoId": str(algo_id)})
                data = result.get("data") or []
                if data:
                    return await _normalize_algo_payload(data[0], "detail_no_inst")
            except Exception:
                pass

            try:
                pending = await self.client.privateGetTradeOrdersAlgoPending(
                    {"ordType": "chase", "algoId": str(algo_id), "instId": inst_id}
                )
                p_data = pending.get("data") or []
                if p_data:
                    return await _normalize_algo_payload(p_data[0], "pending_list")
            except Exception:
                pass

            try:
                history = await self.client.privateGetTradeOrdersAlgoHistory(
                    {"ordType": "chase", "algoId": str(algo_id), "instId": inst_id}
                )
                h_data = history.get("data") or []
                if h_data:
                    return await _normalize_algo_payload(h_data[0], "history_list")
            except Exception:
                pass

            return {
                "status": "UNKNOWN",
                "avg_price": 0.0,
                "filled_qty": 0.0,
                "filled_qty_coin": 0.0,
                "filled_qty_driver": 0.0,
                "filled_source": "none",
                "price_source": "none",
                "child_order_id": None,
                "raw_state": "",
                "source": "none",
            }
        except Exception:
            return {
                "status": "UNKNOWN",
                "avg_price": 0.0,
                "filled_qty": 0.0,
                "filled_qty_coin": 0.0,
                "filled_qty_driver": 0.0,
                "filled_source": "none",
                "price_source": "none",
                "child_order_id": None,
                "raw_state": "",
                "source": "exception",
            }

    async def cancel_native_chase_order(self, symbol, algo_id, child_order_id=None, task_id="SYS"):
        if not self.client:
            await self.init_client()

        algo_id_str = str(algo_id or "").strip()
        if not algo_id_str:
            raise Exception(fi18n('ui.backend.text.execution_cancel_native_chase_order_001'))

        terminal_statuses = {"FILLED", "COMPLETED", "CLOSED", "FAILED", "REJECTED", "ORDER_FAILED", "CANCELLED", "CANCELED", "EXPIRED"}
        latest_child_order_id = str(child_order_id).strip() if child_order_id not in [None, ""] else None
        last_status_data = {
            "status": "UNKNOWN",
            "avg_price": 0.0,
            "filled_qty": 0.0,
            "filled_qty_coin": 0.0,
            "filled_qty_driver": 0.0,
            "filled_source": "none",
            "price_source": "none",
            "child_order_id": latest_child_order_id,
            "execution_identity": "",
            "raw_state": "",
            "source": "cancel_init",
        }

        try:
            status_before = await self.get_native_chase_order_status(symbol, algo_id_str)
            if isinstance(status_before, dict):
                last_status_data = status_before
                latest_child_order_id = status_before.get("child_order_id") or latest_child_order_id
        except Exception:
            pass

        status_before_norm = str(last_status_data.get("status") or "").strip().upper()
        if status_before_norm in terminal_statuses:
            return last_status_data

        algo_cancel_accepted = False
        algo_already_terminal = False
        algo_cancel_error = None
        try:
            cancel_result = await self.cancel_algo_order(symbol, algo_id_str)
            algo_cancel_accepted = bool(cancel_result.get("accepted"))
            algo_already_terminal = bool(cancel_result.get("already_terminal"))
            if algo_cancel_accepted:
                dlog(task_id, log_message('exchanges_futures_okx_execution.cancel_native_chase_order_08', f"{algo_id_str}"))
            elif algo_already_terminal:
                dlog(task_id, log_message('exchanges_futures_okx_execution.cancel_native_chase_order_07', f"{algo_id_str}"))
        except Exception as exc:
            algo_cancel_error = exc
            dlog(task_id, log_message('exchanges_futures_okx_execution.cancel_native_chase_order_06', f"{algo_id_str}", f"{exc}"))

        child_terminal = latest_child_order_id in [None, ""]
        if latest_child_order_id and str(latest_child_order_id) != algo_id_str:
            try:
                await self.client.cancel_order(str(latest_child_order_id), symbol)
                dlog(task_id, log_message('exchanges_futures_okx_execution.cancel_native_chase_order_05', f"{latest_child_order_id}"))
            except Exception as exc:
                is_missing = False
                missing_checker = getattr(self, "_is_okx_cancel_missing", None)
                if callable(missing_checker):
                    is_missing = bool(missing_checker("", str(exc)))
                if is_missing:
                    child_terminal = True
                    dlog(task_id, log_message('exchanges_futures_okx_execution.cancel_native_chase_order_04', f"{latest_child_order_id}"))
                else:
                    dlog(task_id, log_message(
                        'exchanges_futures_okx_execution.cancel_native_chase_order_03',
                        f"{latest_child_order_id}",
                        f"{exc}",
                    ))

            if not child_terminal:
                for _ in range(4):
                    try:
                        child_order = await self.client.fetch_order(str(latest_child_order_id), symbol)
                        child_status = str(child_order.get("status") or "").strip().lower()
                        if child_status in {"canceled", "cancelled", "closed", "filled", "rejected", "expired"}:
                            child_terminal = True
                            break
                    except Exception as exc:
                        is_missing = False
                        missing_checker = getattr(self, "_is_okx_cancel_missing", None)
                        if callable(missing_checker):
                            is_missing = bool(missing_checker("", str(exc)))
                        if is_missing:
                            child_terminal = True
                            break
                    await asyncio.sleep(0.3)

        for _ in range(6):
            try:
                status_after = await self.get_native_chase_order_status(symbol, algo_id_str)
                if isinstance(status_after, dict):
                    last_status_data = status_after
                    latest_child_order_id = status_after.get("child_order_id") or latest_child_order_id
            except Exception:
                status_after = None

            status_after_norm = str(last_status_data.get("status") or "").strip().upper()
            if status_after_norm in terminal_statuses:
                return last_status_data

            await asyncio.sleep(0.35)

        if algo_cancel_error:
            raise Exception(fi18n('ui.backend.text.execution_cancel_native_chase_order_009', {'p0': str(algo_cancel_error)}))

        raise Exception(fi18n('ui.backend.text.execution_cancel_native_chase_order_011', {'p0': str(algo_id_str)}))

    async def execute_native_chase_order(
        self,
        symbol,
        side,
        qty,
        action="OPEN",
        native_chase_type="distance",
        native_chase_value=0.0,
        chase_stop_type="NONE",
        chase_stop_value=0.0,
        timeout=0.0,
        reference_price=0.0,
        cancel_event=None,
        task_id="SYS",
        status_cb=None,
    ):
        def _safe_float(value, default=0.0):
            try:
                return float(value)
            except Exception:
                return default

        def _extract_order_fill_snapshot(order):
            return okx_driver_fill_snapshot(order, market_info)

        def _fmt_qty(value):
            try:
                text = format(Decimal(str(value)), "f")
                if "." in text:
                    text = text.rstrip("0").rstrip(".")
                return text or "0"
            except Exception:
                return str(value)

        market_info = await self.get_market_info(symbol)
        symbol = market_info.get("symbol") or symbol
        submit_coin_qty = _safe_float(qty, 0.0)
        submit_driver_qty = coin_to_driver_quantity(self, submit_coin_qty, market_info)
        if submit_driver_qty <= 0:
            raise Exception(fi18n('ui.backend.text.execution_execute_native_chase_order_001', {'p0': str(market_info.get('step_size'))}))

        stop_type = str(chase_stop_type or "NONE").strip().upper()
        stop_val = _safe_float(chase_stop_value, 0.0)
        max_chase_type = None
        max_chase_val = None
        if stop_type == "DISTANCE" and stop_val > 0:
            max_chase_type = "distance"
            max_chase_val = stop_val
        elif stop_type == "RATIO" and stop_val > 0:
            max_chase_type = "ratio"
            max_chase_val = stop_val / 100.0

        submit_chase_type = str(native_chase_type or "distance").strip().lower()
        if submit_chase_type not in ["distance", "ratio"]:
            submit_chase_type = "distance"
        submit_chase_val = _safe_float(native_chase_value, 0.0)
        if submit_chase_val < 0:
            submit_chase_val = 0.0
        dlog(
            task_id,
            log_message(
                'exchanges_futures_okx_execution.execute_native_chase_order_13',
                f"{_fmt_qty(submit_coin_qty)}",
                f"{submit_chase_type}",
                f"{submit_chase_val}",
            )
            + (
                f", maxChaseType={max_chase_type}, maxChaseVal={max_chase_val}"
                if max_chase_type and max_chase_val and max_chase_val > 0
                else ""
            ),
        )

        algo_id = await submit_prepared_order(self.place_native_chase_limit_order, 
            symbol=symbol,
            side=side,
            qty=submit_driver_qty,
            action=action,
            chase_type=submit_chase_type,
            chase_value=submit_chase_val,
            max_chase_type=max_chase_type,
            max_chase_value=max_chase_val,
            reduce_only=(str(action or "OPEN").strip().upper() == "CLOSE"),
        )
        if not algo_id:
            raise unknown_order()
        dlog(task_id, log_message('exchanges_futures_okx_execution.execute_native_chase_order_12', f"{algo_id}"))

        filled_raw = 0.0
        avg_price = 0.0
        filled_source = "none"
        price_source = "none"
        status_norm = "PENDING"
        child_order_id = None
        execution_identity = ""
        last_status_norm = None
        last_status_source = None
        last_filled_source = None
        status_data = {}

        async def stop_chase():
            try:
                return await self.cancel_native_chase_order(
                    symbol=symbol, algo_id=algo_id, child_order_id=child_order_id, task_id=task_id,
                )
            except Exception as exc:
                raise unknown_order(algo_id, filled_raw, avg_price) from exc

        started_ts = time.time()
        while not (cancel_event and cancel_event.is_set()):
            if timeout and timeout > 0 and (time.time() - started_ts) >= timeout:
                dlog(task_id, log_message('exchanges_futures_okx_execution.execute_native_chase_order_11', f"{timeout}"))
                cancel_status_data = status_data = await stop_chase()
                status_norm = str(cancel_status_data.get("status") or status_norm).strip().upper() or status_norm
                child_order_id = cancel_status_data.get("child_order_id") or child_order_id
                filled_raw, avg_price = merge_fill_evidence(
                    filled_raw, avg_price,
                    cancel_status_data.get("filled_qty_coin") or cancel_status_data.get("filled_qty"),
                    cancel_status_data.get("avg_price"),
                )
                fs_after_cancel = str(cancel_status_data.get("filled_source") or "").strip()
                if fs_after_cancel:
                    filled_source = fs_after_cancel
                ps_after_cancel = str(cancel_status_data.get("price_source") or "").strip()
                if ps_after_cancel:
                    price_source = ps_after_cancel
                execution_identity = str(cancel_status_data.get("execution_identity") or execution_identity).strip()
                break

            for attempt in range(2):
                try:
                    status_data = await self.get_native_chase_order_status(symbol, algo_id)
                except Exception:
                    status_data = {}
                if market_order_status(status_data) != "UNKNOWN":
                    break
                if attempt == 0:
                    await asyncio.sleep(0.3)
            status_norm = str(status_data.get("status") or "").strip().upper() or "UNKNOWN"
            status_source = str(status_data.get("source") or "").strip()
            raw_state = str(status_data.get("raw_state") or "").strip()
            child_order_id = status_data.get("child_order_id") or child_order_id
            filled_raw, avg_price = merge_fill_evidence(
                filled_raw, avg_price,
                status_data.get("filled_qty_coin") or status_data.get("filled_qty"),
                status_data.get("avg_price"),
            )
            execution_identity = str(status_data.get("execution_identity") or execution_identity).strip()
            filled_source = str(status_data.get("filled_source") or "none").strip() or "none"
            price_source = str(status_data.get("price_source") or "none").strip() or "none"

            if status_norm != last_status_norm or status_source != last_status_source or filled_source != last_filled_source:
                dlog(
                    task_id,
                    log_message(
                        'exchanges_futures_okx_execution.execute_native_chase_order_10',
                        f"{last_status_norm or '-'}",
                        f"{status_norm}",
                        f"{status_source or '-'}",
                        f"{raw_state or '-'}",
                        f"{_fmt_qty(filled_raw)}",
                        f"{avg_price}",
                        f"{filled_source}",
                    ),
                )
                last_status_norm = status_norm
                last_status_source = status_source
                last_filled_source = filled_source

            if status_norm == "UNKNOWN":
                status_data = await stop_chase()
                status_norm = market_order_status(status_data)
                child_order_id = status_data.get("child_order_id") or child_order_id
                filled_raw, avg_price = merge_fill_evidence(
                    filled_raw, avg_price,
                    status_data.get("filled_qty_coin") or status_data.get("filled_qty"),
                    status_data.get("avg_price"),
                )
                execution_identity = str(status_data.get("execution_identity") or execution_identity).strip()
                filled_source = str(status_data.get("filled_source") or filled_source)
                price_source = str(status_data.get("price_source") or price_source)
                break

            if callable(status_cb):
                try:
                    status_cb(status_norm, status_data)
                except Exception:
                    pass

            if status_norm in ["FILLED", "COMPLETED", "CLOSED"]:
                if submit_coin_qty > 0 and filled_raw <= 0:
                    dlog(task_id, log_message('exchanges_futures_okx_execution.execute_native_chase_order_08'))
                if str(filled_source).startswith("real_"):
                    dlog(task_id, log_message('exchanges_futures_okx_execution.execute_native_chase_order_07', f"{filled_source}"))
                else:
                    dlog(task_id, log_message('exchanges_futures_okx_execution.execute_native_chase_order_06', f"{filled_source}"))
                if avg_price > 0 and str(price_source).startswith("real_"):
                    dlog(task_id, log_message('exchanges_futures_okx_execution.execute_native_chase_order_05', f"{price_source}"))
                elif filled_raw > 0:
                    dlog(task_id, log_message('exchanges_futures_okx_execution.execute_native_chase_order_04', f"{price_source}"))
                dlog(task_id, log_message('exchanges_futures_okx_execution.execute_native_chase_order_03'))
                break
            if status_norm in ["FAILED", "REJECTED", "ORDER_FAILED"]:
                dlog(task_id, log_message('exchanges_futures_okx_execution.execute_native_chase_order_02', f"{status_norm}"))
                break
            if status_norm in ["CANCELLED", "CANCELED", "EXPIRED"]:
                dlog(task_id, log_message('exchanges_futures_okx_execution.execute_native_chase_order_01', f"{status_norm}"))
                break

            await asyncio.sleep(0.8)

        if cancel_event and cancel_event.is_set() and market_order_status({"status": status_norm}) not in {
            "FILLED", "CANCELLED", "FAILED",
        }:
            cancel_status_data = status_data = await stop_chase()
            status_norm = str(cancel_status_data.get("status") or status_norm).strip().upper() or status_norm
            child_order_id = cancel_status_data.get("child_order_id") or child_order_id
            filled_raw, avg_price = merge_fill_evidence(
                filled_raw, avg_price,
                cancel_status_data.get("filled_qty_coin") or cancel_status_data.get("filled_qty"),
                cancel_status_data.get("avg_price"),
            )
            fs_after_cancel = str(cancel_status_data.get("filled_source") or "").strip()
            if fs_after_cancel:
                filled_source = fs_after_cancel
            ps_after_cancel = str(cancel_status_data.get("price_source") or "").strip()
            if ps_after_cancel:
                price_source = ps_after_cancel
            execution_identity = str(cancel_status_data.get("execution_identity") or execution_identity).strip()

        terminal_qty = _safe_float(status_data.get("filled_qty_coin") or status_data.get("filled_qty"), 0.0)
        if terminal_qty < filled_raw:
            raise unknown_order(algo_id, filled_raw, avg_price, quantity_in_coin=True)
        resolve_terminal_fill(
            algo_id, market_order_status({"status": status_norm}), filled_raw, avg_price,
            zero_confirmed=status_data.get("fill_quantity_confirmed") is True,
            quantity_in_coin=True,
        )
        return {
            "order_id": str(algo_id),
            "child_order_id": str(child_order_id) if child_order_id else None,
            "status": status_norm,
            "filled_qty": filled_raw,
            "avg_price": avg_price,
            "execution_identity": execution_identity,
            "filled_source": filled_source,
            "price_source": price_source,
        }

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

        def _fmt_qty(value):
            try:
                text = format(Decimal(str(value)), "f")
                if "." in text:
                    text = text.rstrip("0").rstrip(".")
                return text or "0"
            except Exception:
                return str(value)

        client = self.client
        self.set_last_execution_report()
        market_info = None
        coin_step_size = "0"

        try:
            market_info = await self.get_market_info(symbol)
            symbol = market_info["symbol"]
            if market_info.get("step_size"):
                coin_step_size = market_info["step_size"]
            driver_step_size = (
                self.get_driver_step_size(market_info)
                if hasattr(self, "get_driver_step_size")
                else market_info.get("driver_step_size") or market_info.get("step_size")
            )
            if driver_step_size:
                step_size = driver_step_size
            if market_info["tick_size"]:
                tick_size = market_info["tick_size"]
        except Exception:
            if "_" in symbol:
                symbol = symbol.replace("_", "/") + ":USDT"

        side = side.lower()
        target_qty = adjust_quantity(amount, step_size)
        if target_qty <= 0:
            return 0.0, 0.0

        def _driver_to_coin_log_qty(driver_qty):
            if market_info:
                return driver_to_coin_quantity(self, driver_qty, market_info)
            return _safe_float(driver_qty, 0.0)

        async def is_close_position_exhausted():
            if action != "CLOSE":
                return False
            try:
                long_amt_coin, short_amt_coin = await self.fetch_position(symbol, position_side=side)
                remaining_coin = long_amt_coin if side == "sell" else short_amt_coin
                threshold_coin = 1e-12
                try:
                    step_dec = Decimal(str(coin_step_size or "0"))
                    if step_dec > 0:
                        threshold_coin = max(threshold_coin, float(step_dec / Decimal("2")))
                except Exception:
                    pass

                if remaining_coin <= threshold_coin:
                    dlog(
                        task_id,
                        log_message(
                            'exchanges_futures_okx_execution.is_close_position_exhausted_02',
                            f"{_fmt_qty(remaining_coin)}",
                            f"{_fmt_qty(threshold_coin)}",
                        ),
                    )
                    return True
            except Exception as exc:
                dlog(task_id, log_message('exchanges_futures_okx_execution.is_close_position_exhausted_01', f"{exc}"))
            return False

        async def try_create_limit_order(qty_to_fill, price):
            if cancel_event and cancel_event.is_set():
                raise Exception("Cancelled")
            params = {"tdMode": self.order_margin_mode(), "clientOrderId": f"tm{uuid.uuid4().hex[:12]}"}
            params["posSide"] = ("long" if side == "buy" else "short") if action == "OPEN" else ("short" if side == "buy" else "long")
            params["postOnly"] = True
            return await client.create_order(symbol, "limit", side, qty_to_fill, price, params=params)

        async def execute_one_market(qty):
            result = await execute_market_order(
                adapter=self, symbol=symbol, side=side, action=action,
                amount=driver_to_coin_quantity(self, qty, market_info), market_info=market_info,
                quote_amount=0.0, reference_price=0.0, limit_price=0.0, time_in_force="",
                cancel_event=cancel_event, task_id=task_id,
                extract_fill_snapshot=_extract_order_fill_snapshot, order_update=None,
            )
            return coin_to_driver_quantity(self, result.filled, market_info), result.avg_price, result.execution_identity

        if mode == "MARKET":
            filled, average, identity = await execute_one_market(target_qty)
            self.set_last_execution_report(execution_identity=identity, fills=[{"qty": filled, "avg_price": average, "execution_identity": identity}])
            return filled, average

        if mode == "LIMIT_CHASE":
            start_time = datetime.now()
            remaining_qty = target_qty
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

                latest_status = None
                latest_snapshot = None

                async def _apply_snapshot(fetched):
                    nonlocal current_order_snapshot, total_filled, remaining_qty, latest_status, latest_snapshot
                    latest_snapshot = fetched
                    latest_status = fetched.get("status")
                    filled_now, avg_now = _extract_order_fill_snapshot(fetched)
                    delta = filled_now - current_order_snapshot
                    if delta > 0:
                        execution_fills.append(
                            {
                                "qty": delta,
                                "avg_price": avg_now,
                                "execution_identity": extract_execution_identity(fetched) or "maker",
                            }
                        )
                        total_filled += delta
                        remaining_qty = adjust_quantity(remaining_qty - delta, step_size)
                        current_order_snapshot = filled_now
                        dlog(
                            task_id,
                            log_message(
                                'exchanges_futures_okx_execution.apply_snapshot_01',
                                f"{_fmt_qty(_driver_to_coin_log_qty(delta))}",
                                f"{_fmt_qty(_driver_to_coin_log_qty(remaining_qty))}",
                            ),
                        )

                    fill_progress.update(total_filled, current_order_id, filled_now, avg_now)
                try:
                    fetched_before = await client.fetch_order(order_id, symbol)
                    await _apply_snapshot(fetched_before)
                except FillEvidenceError:
                    raise
                except Exception as exc:
                    if not finalize:
                        raise
                    dlog(task_id, log_message('exchanges_futures_okx_execution.reconcile_current_order_01', f"{exc}"))

                if finalize:
                    try:
                        await self.cancel_order(symbol, order_id)
                    except FillEvidenceError:
                        raise
                    except Exception:
                        pass
                    try:
                        fetched_after = await client.fetch_order(order_id, symbol)
                        await _apply_snapshot(fetched_after)
                    except FillEvidenceError:
                        raise
                    except Exception:
                        pass
                terminal_status = market_order_status(latest_snapshot)
                if finalize or terminal_status in {"FILLED", "CANCELLED", "FAILED"}:
                    if latest_snapshot is None:
                        raise unknown_order(order_id)
                    executed_now, price_val = _extract_order_fill_snapshot(latest_snapshot)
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
                            try:
                                status = await _reconcile_current_order()
                                if remaining_qty > 0 and await is_close_position_exhausted():
                                    await _reconcile_current_order(finalize=True)
                                    remaining_qty = 0.0
                                    break

                                if remaining_qty <= 0:
                                    current_order_id = None
                                    break
                                if status == "closed":
                                    current_order_id = None
                                    current_order_snapshot = 0.0
                                    next_reprice_ts = 0.0
                                if status in ["canceled", "rejected"]:
                                    current_order_id = None
                                    current_order_snapshot = 0.0
                                    next_reprice_ts = 0.0
                            except FillEvidenceError:
                                raise
                            except Exception as exc:
                                dlog(task_id, log_message('exchanges_futures_okx_execution.execute_order_06', f"{exc}"))

                        if remaining_qty <= 0:
                            break
                        if await is_close_position_exhausted():
                            await _reconcile_current_order(finalize=True)
                            remaining_qty = 0.0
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

                        if remaining_qty <= 0:
                            break

                        if should_place:
                            try:
                                order = await try_create_limit_order(remaining_qty, price_adj)
                                if not order:
                                    break
                                current_order_id = order["id"]
                                last_placed_price = price_adj
                                current_order_snapshot = 0.0
                                dlog(task_id, log_message(
                                    'exchanges_futures_okx_execution.execute_order_05',
                                    f"{price_adj}",
                                    f"{self.order_margin_mode()}",
                                ))
                                next_reprice_ts = asyncio.get_running_loop().time() + reprice_interval
                                await asyncio.sleep(quick_retry_delay)
                                continue
                            except FillEvidenceError:
                                raise
                            except Exception as exc:
                                msg = str(exc).lower()
                                if "take" in msg or "maker" in msg:
                                    await asyncio.sleep(quick_retry_delay)
                                    continue
                                raise

                        if current_order_id:
                            next_reprice_ts = asyncio.get_running_loop().time() + reprice_interval
                        await asyncio.sleep(_get_loop_wait_seconds())
                    except FillEvidenceError:
                        raise
                    except Exception as exc:
                        msg = str(exc).lower()
                        if isinstance(exc, ValueError) or "51169" in msg or "position" in msg or "mode" in msg:
                            raise
                        if "api" in msg and ("key" in msg or "permission" in msg or "sign" in msg or "ip" in msg):
                            raise
                        dlog(task_id, log_message('exchanges_futures_okx_execution.execute_order_04', f"{exc}"))
                        await asyncio.sleep(1)
            finally:
                if current_order_id:
                    try:
                        await _reconcile_current_order(finalize=True)
                    except FillEvidenceError:
                        raise
                    except Exception:
                        pass

            if remaining_qty > 0 and await is_close_position_exhausted():
                remaining_qty = 0.0

            is_manual_cancel = cancel_event and cancel_event.is_set()
            if remaining_qty > 0 and not is_manual_cancel:
                time_passed = (datetime.now() - start_time).total_seconds()
                if timeout > 0 and time_passed >= (timeout - 1.0):
                    behavior_str = fi18n('ui.backend.text.execution_execute_order_016') if timeout_behavior == "TAKER" else fi18n('ui.backend.text.execution_execute_order_017')
                    dlog(task_id, log_message(
                        'exchanges_futures_okx_execution.execute_order_03',
                        f"{time_passed:.1f}",
                        f"{timeout}",
                        f"{behavior_str}",
                    ))

            if remaining_qty > 0 and not is_manual_cancel and timeout_behavior == "TAKER":
                dlog(task_id, log_message('exchanges_futures_okx_execution.execute_order_02'))
                try:
                    filled_now, avg_now, identity = await execute_one_market(remaining_qty)
                    if filled_now > 0:
                        execution_fills.append({"qty": filled_now, "avg_price": avg_now, "execution_identity": identity})
                        total_filled += filled_now
                        fill_progress.update(total_filled, "taker", filled_now, avg_now)
                        remaining_qty = adjust_quantity(remaining_qty - filled_now, step_size)
                except FillEvidenceError:
                    raise
                except Exception as exc:
                    dlog(task_id, log_message('exchanges_futures_okx_execution.execute_order_01', f"{exc}"))

            avg_price = fill_progress.average(total_filled)
            self.set_last_execution_report(
                execution_identity=aggregate_execution_identity(item.get("execution_identity") for item in execution_fills),
                fills=execution_fills,
            )
            return total_filled, avg_price

        self.set_last_execution_report()
        return 0.0, 0.0
