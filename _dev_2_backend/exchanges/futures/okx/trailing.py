
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.fill_confirmation import FillEvidenceError
import math
import time
import uuid
from decimal import Decimal, ROUND_HALF_UP

from exchanges.core import extract_execution_identity
from exchanges.quantity import coin_to_driver_quantity, driver_to_coin_quantity
from ._fills import okx_fill_rows_driver_snapshot, okx_to_float


def _okx_trailing_to_float(value, default=0.0):
    return okx_to_float(value, default)


def _extract_okx_trailing_fill_rows_snapshot(rows):
    return okx_fill_rows_driver_snapshot(rows)


def _extract_okx_trailing_child_order_ids(algo_order):
    child_order_ids = []

    def _push(raw_id):
        text = str(raw_id or "").strip()
        if text and text not in child_order_ids:
            child_order_ids.append(text)

    if not isinstance(algo_order, dict):
        return child_order_ids

    _push(algo_order.get("ordId"))
    raw_ord_id_list = algo_order.get("ordIdList")
    if isinstance(raw_ord_id_list, (list, tuple)):
        for one_ord_id in raw_ord_id_list:
            _push(one_ord_id)
    elif isinstance(raw_ord_id_list, str):
        cleaned = raw_ord_id_list.strip().strip("[]")
        for one_ord_id in cleaned.replace('"', "").replace("'", "").split(","):
            _push(one_ord_id)

    linked_orders = algo_order.get("linkedOrd") or algo_order.get("linkedOrds")
    for linked_order in (linked_orders if isinstance(linked_orders, list) else []):
        if isinstance(linked_order, dict):
            _push(linked_order.get("ordId"))
    return child_order_ids


def _pick_okx_trailing_price(algo_order, *keys):
    if not isinstance(algo_order, dict):
        return 0.0
    for key in keys:
        value = _okx_trailing_to_float(algo_order.get(key), 0.0)
        if value > 0:
            return value
    return 0.0


class OKXTrailingMixin:
    async def place_trailing_order(
        self,
        symbol,
        side,
        qty,
        activation_price,
        callback_rate=None,
        callback_distance=None,
        callback_mode="PCT",
        reduce_only=False,
        trigger_price_ref="LAST",
        action="OPEN",
    ):
        if not self.client:
            await self.init_client()
        market_info = await self.get_market_info(symbol)
        symbol = market_info["symbol"]
        qty = coin_to_driver_quantity(self, qty, market_info)
        if qty <= 0:
            raise Exception(fi18n('ui.backend.text.conditional_place_stop_order_002', {'p0': str(market_info['step_size'])}))

        side_up = str(side or "").strip().upper()
        if side_up not in ["BUY", "SELL"]:
            raise Exception(fi18n('ui.backend.text.direction_param_invalid'))

        action_up = str(action or "OPEN").strip().upper()
        if bool(reduce_only) or action_up == "CLOSE":
            pos_side = "long" if side_up == "SELL" else "short"
        else:
            pos_side = "long" if side_up == "BUY" else "short"

        params = {
            "tdMode": self.order_margin_mode(),
            "posSide": pos_side,
            "ordType": "move_order_stop",
            "algoClOrdId": f"trail{uuid.uuid4().hex[:24]}",
        }
        try:
            activation_val = float(activation_price)
        except Exception:
            activation_val = 0.0
        if activation_val > 0:
            params["activePx"] = str(activation_price)
        if bool(reduce_only) or action_up == "CLOSE":
            params["reduceOnly"] = True

        mode = str(callback_mode or "PCT").strip().upper()
        if mode == "DIST":
            distance = max(float(callback_distance or 0.0), 0.0)
            if distance <= 0:
                raise Exception(fi18n('ui.backend.text.trailing_place_trailing_order_003'))
            params["callbackSpread"] = str(distance)
        else:
            rate_pct = max(float(callback_rate or 0.0), 0.0)
            if rate_pct <= 0:
                raise Exception(fi18n('ui.backend.text.trailing_place_trailing_order_006'))
            rate_pct = max(0.1, min(100.0, rate_pct))
            rate_pct = float(Decimal(str(rate_pct)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
            if rate_pct < 0.1:
                rate_pct = 0.1
            callback_ratio = float(Decimal(str(rate_pct / 100.0)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))
            callback_ratio = max(0.001, min(1.0, callback_ratio))
            params["callbackRatio"] = f"{callback_ratio:.4f}".rstrip("0").rstrip(".")

        normalized_trigger_price_ref = str(trigger_price_ref or "").strip().upper()
        if normalized_trigger_price_ref in ["MARK", "LAST"]:
            params["triggerPxType"] = "mark" if normalized_trigger_price_ref == "MARK" else "last"
        order = await self.client.create_order(
            symbol,
            "market",
            side_up.lower(),
            qty,
            None,
            params=params,
        )
        return order.get("id") or order.get("algoId")

    async def get_trailing_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()

        await self.client.load_markets()
        market = self.client.market(symbol)
        inst_id = market["id"]
        try:
            market_info = await self.get_market_info(symbol)
        except Exception:
            market_info = {"contract_size": market.get("contractSize") or 1.0}
        algo_id = str(order_id or "").strip()
        if not algo_id:
            return {
                "status": "UNKNOWN",
                "avg_price": 0.0,
                "filled_qty": 0.0,
                "filled_qty_coin": 0.0,
                "filled_qty_driver": 0.0,
                "filled_source": "none",
                "child_order_id": None,
                "reconcile_order_id": None,
            }

        def _to_coin_qty(driver_qty):
            return driver_to_coin_quantity(self, driver_qty, market_info)

        async def _fetch_fill_snapshot_by_order_id(child_order_id):
            text = str(child_order_id or "").strip()
            fill_call = getattr(self.client, "privateGetTradeFills", None)
            if not text or not callable(fill_call):
                return 0.0, 0.0, ""
            try:
                result = await fill_call({"instId": inst_id, "ordId": text, "limit": "100"})
                rows = result.get("data") or []
                fill_qty, fill_avg = _extract_okx_trailing_fill_rows_snapshot(rows)
                return fill_qty, fill_avg, extract_execution_identity({"fills": rows})
            except Exception:
                return 0.0, 0.0, ""

        async def _fetch_fill_snapshot_by_algo_window(algo_order):
            fill_call = getattr(self.client, "privateGetTradeFills", None)
            if not callable(fill_call) or not isinstance(algo_order, dict):
                return 0.0, 0.0, ""

            side_hint = str(algo_order.get("side") or "").strip().lower()
            pos_side_hint = str(algo_order.get("posSide") or "").strip().lower()
            algo_cl_ord_id = str(algo_order.get("algoClOrdId") or "").strip()
            created_ms = _okx_trailing_to_float(algo_order.get("cTime"), 0.0)
            updated_ms = _okx_trailing_to_float(algo_order.get("uTime"), 0.0)
            begin_ms = int(max(created_ms - 3000, 0)) if created_ms > 0 else 0
            end_seed = updated_ms if updated_ms > 0 else time.time() * 1000
            end_ms = int(end_seed + 10000) if end_seed > 0 else 0

            def _row_matches(row):
                if not isinstance(row, dict):
                    return False
                row_inst = str(row.get("instId") or "").strip()
                if row_inst and row_inst != inst_id:
                    return False
                row_side = str(row.get("side") or "").strip().lower()
                if side_hint and row_side and row_side != side_hint:
                    return False
                row_pos_side = str(row.get("posSide") or "").strip().lower()
                if pos_side_hint and row_pos_side and row_pos_side != pos_side_hint:
                    return False
                row_algo_id = str(row.get("algoId") or row.get("algoOrdId") or "").strip()
                if row_algo_id and row_algo_id != algo_id:
                    return False
                row_algo_cl_ord_id = str(row.get("algoClOrdId") or "").strip()
                if algo_cl_ord_id and row_algo_cl_ord_id and row_algo_cl_ord_id != algo_cl_ord_id:
                    return False
                row_order_id = str(row.get("ordId") or "").strip()
                linked_ids = _extract_okx_trailing_child_order_ids(algo_order)
                if not (
                    (row_algo_id and row_algo_id == algo_id)
                    or (algo_cl_ord_id and row_algo_cl_ord_id == algo_cl_ord_id)
                    or (row_order_id and row_order_id in linked_ids)
                ):
                    return False
                fill_time = _okx_trailing_to_float(row.get("fillTime") or row.get("ts"), 0.0)
                if begin_ms > 0 and fill_time > 0 and fill_time < begin_ms:
                    return False
                if end_ms > 0 and fill_time > 0 and fill_time > end_ms:
                    return False
                return True

            queries = []
            if begin_ms > 0 and end_ms > 0:
                queries.append({"instId": inst_id, "begin": str(begin_ms), "end": str(end_ms), "limit": "100"})
            queries.append({"instId": inst_id, "limit": "100"})

            for query in queries:
                try:
                    result = await fill_call(query)
                    rows = [row for row in (result.get("data") or []) if _row_matches(row)]
                    fill_qty, fill_avg = _extract_okx_trailing_fill_rows_snapshot(rows)
                    if fill_qty > 0:
                        return fill_qty, fill_avg, extract_execution_identity({"fills": rows})
                except Exception:
                    continue
            return 0.0, 0.0, ""

        async def _normalize_algo_payload(algo_order, source_tag):
            raw_state = str(algo_order.get("state") or "").strip().lower()
            execution_identity = extract_execution_identity(algo_order)
            actual_px = _pick_okx_trailing_price(
                algo_order,
                "avgPx",
                "fillPx",
                "fillAvgPx",
            )
            actual_sz_driver = 0.0
            filled_source = "none"
            for name, raw_val in (
                ("accFillSz", algo_order.get("accFillSz")),
                ("fillSz", algo_order.get("fillSz")),
            ):
                one_val = _okx_trailing_to_float(raw_val, 0.0)
                if one_val > 0:
                    actual_sz_driver = one_val
                    filled_source = f"real_algo_{name}"
                    break
            total_sz_driver = _okx_trailing_to_float(algo_order.get("sz"), 0.0)
            child_order_ids = _extract_okx_trailing_child_order_ids(algo_order)
            child_order_id = child_order_ids[-1] if child_order_ids else None

            if raw_state == "live":
                move_trigger_price = _okx_trailing_to_float(algo_order.get("moveTriggerPx"), 0.0)
                # 激活后交易所才计算动态触发价；明确未设置激活价的委托立即开始跟踪。
                tracking = (
                    math.isfinite(move_trigger_price) and move_trigger_price > 0
                ) or algo_order.get("activePx") == ""
                mapped = "RUNNING" if tracking else "WAITING"
            elif raw_state == "canceled":
                mapped = "CANCELLED"
            elif raw_state in {"order_failed", "partially_failed"}:
                mapped = "FAILED"
            elif raw_state in {"effective", "partially_effective"}:
                mapped = "RUNNING"
            else:
                mapped = "UNKNOWN"

            child_unconfirmed = False
            for one_child_order_id in child_order_ids:
                child_status = None
                if hasattr(self, "_fetch_okx_order_child_status"):
                    child_status = await self._fetch_okx_order_child_status(symbol, one_child_order_id)
                if not child_status or str(child_status.get("status") or "").upper() in {"", "UNKNOWN"}:
                    child_unconfirmed = True
                    child_order_id = child_order_id or one_child_order_id
                if child_status:
                    child_filled_qty = _okx_trailing_to_float(
                        child_status.get("filled_qty_driver") or child_status.get("contract_filled"),
                        0.0,
                    )
                    child_avg = _okx_trailing_to_float(child_status.get("avg_price"), 0.0)
                    child_mapped = str(child_status.get("status") or "").strip().upper()
                    if child_filled_qty > 0:
                        actual_sz_driver = child_filled_qty
                        filled_source = "real_child_order_filled"
                    if child_avg > 0:
                        actual_px = child_avg
                    if child_mapped and child_mapped != "UNKNOWN":
                        mapped = "RUNNING" if child_mapped in {"PENDING", "WAITING"} else child_mapped
                    child_order_id = one_child_order_id
                    if child_status.get("execution_identity"):
                        execution_identity = child_status["execution_identity"]

                if actual_sz_driver <= 0 or actual_px <= 0 or not execution_identity:
                    fills_qty, fills_avg, fills_identity = await _fetch_fill_snapshot_by_order_id(one_child_order_id)
                    if fills_qty > 0:
                        actual_sz_driver = fills_qty
                        filled_source = "real_fills_ordId"
                        child_order_id = one_child_order_id
                    if fills_avg > 0:
                        actual_px = fills_avg
                    if fills_identity:
                        execution_identity = fills_identity

            if actual_sz_driver <= 0 or actual_px <= 0 or not execution_identity:
                fills_qty, fills_avg, fills_identity = await _fetch_fill_snapshot_by_algo_window(algo_order)
                if fills_qty > 0:
                    actual_sz_driver = fills_qty
                    filled_source = "real_fills_algo_window"
                if fills_avg > 0:
                    actual_px = fills_avg
                if fills_identity:
                    execution_identity = fills_identity


            filled_qty = _to_coin_qty(actual_sz_driver)
            total_qty = _to_coin_qty(total_sz_driver)
            trigger_price = _pick_okx_trailing_price(
                algo_order,
                "triggerPx",
                "triggerPrice",
                "moveTriggerPx",
                "actualPx",
                "fillPx",
                "avgPx",
            )
            extreme_price = _pick_okx_trailing_price(
                algo_order,
                "extremePx",
                "extremePrice",
                "highestPx",
                "lowestPx",
                "maxPx",
                "minPx",
            )

            return {
                "status": mapped,
                "status_query_issue": "CHILD" if child_unconfirmed else "",
                "avg_price": actual_px,
                "filled_qty": filled_qty,
                "filled_qty_coin": filled_qty,
                "filled_qty_driver": actual_sz_driver,
                "contract_filled": actual_sz_driver,
                "execution_identity": execution_identity,
                "total_qty": total_qty,
                "total_qty_driver": total_sz_driver,
                "filled_source": filled_source,
                "child_order_id": child_order_id,
                "reconcile_order_id": child_order_id,
                "raw_state": raw_state,
                "source": source_tag,
                "trigger_price": trigger_price,
                "extreme_price": extreme_price,
                "callback_ratio": _okx_trailing_to_float(algo_order.get("callbackRatio"), 0.0),
                "callback_spread": _okx_trailing_to_float(algo_order.get("callbackSpread"), 0.0),
                "active_price": _okx_trailing_to_float(algo_order.get("activePx"), 0.0),
            }

        lookup_failed = False
        try:
            result = await self.client.privateGetTradeOrderAlgo({"instId": inst_id, "algoId": algo_id})
            data = result.get("data") or []
            if data:
                return await _normalize_algo_payload(data[0], "detail_with_inst")
        except FillEvidenceError:
            raise
        except Exception:
            lookup_failed = True

        try:
            result = await self.client.privateGetTradeOrderAlgo({"algoId": algo_id})
            data = result.get("data") or []
            if data:
                return await _normalize_algo_payload(data[0], "detail_no_inst")
        except FillEvidenceError:
            raise
        except Exception:
            lookup_failed = True

        try:
            pending = await self.client.privateGetTradeOrdersAlgoPending(
                {"ordType": "move_order_stop", "algoId": algo_id, "instId": inst_id}
            )
            p_data = pending.get("data") or []
            if p_data:
                return await _normalize_algo_payload(p_data[0], "pending_list")
        except FillEvidenceError:
            raise
        except Exception:
            lookup_failed = True

        try:
            history = await self.client.privateGetTradeOrdersAlgoHistory(
                {"ordType": "move_order_stop", "algoId": algo_id, "instId": inst_id}
            )
            h_data = history.get("data") or []
            if h_data:
                return await _normalize_algo_payload(h_data[0], "history_list")
        except FillEvidenceError:
            raise
        except Exception:
            lookup_failed = True

        return {
            "status": "UNKNOWN",
            "status_query_issue": "PARENT" if lookup_failed else "",
            "avg_price": 0.0,
            "filled_qty": 0.0,
            "filled_qty_coin": 0.0,
            "filled_qty_driver": 0.0,
            "execution_identity": "",
            "filled_source": "none",
            "child_order_id": None,
            "reconcile_order_id": None,
            "raw_state": "",
            "source": "none",
        }
