
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
import asyncio

from exchanges.core import extract_execution_identity
from exchanges.fill_confirmation import FillEvidenceError
from exchanges.utils import dlog


class HyperliquidOrdersMixin:
    def _resolve_log_tag(self, task_id=None):
        task_text = str(task_id or "").strip()
        if task_text:
            return task_text if task_text.startswith("GRID01-") else f"GRID01-{task_text}"
        return "SYS"

    def _iter_hl_filled_payloads(self, order_data):
        if not isinstance(order_data, dict):
            return []
        payloads = []

        def collect(node):
            if not isinstance(node, dict):
                return
            filled = node.get("filled")
            if isinstance(filled, dict):
                payloads.append(filled)

        def collect_response(response):
            data = response.get("data") if isinstance(response, dict) else None
            statuses = data.get("statuses") if isinstance(data, dict) else None
            if isinstance(statuses, list):
                for status in statuses:
                    collect(status)

        collect(order_data)
        info = order_data.get("info")
        collect(info)
        if isinstance(info, dict):
            collect(info.get("response"))
            collect_response(info.get("response"))

        response = order_data.get("response")
        collect_response(response)
        return payloads

    def _extract_avg_price(self, order_data):
        def _safe_float(value, default=0.0):
            try:
                return float(value)
            except Exception:
                return default

        info = order_data.get("info", {}) if isinstance(order_data, dict) else {}
        if info and "avgPx" in info and info["avgPx"]:
            return _safe_float(info["avgPx"], 0.0)

        for filled_payload in self._iter_hl_filled_payloads(order_data):
            for key in ("avgPx", "avg_px", "avgPrice", "average"):
                avg_val = _safe_float(filled_payload.get(key), 0.0)
                if avg_val > 0:
                    return avg_val

        average = order_data.get("average") if isinstance(order_data, dict) else None
        avg_val = _safe_float(average, 0.0)
        if avg_val > 0:
            return avg_val

        fills = order_data.get("fills", []) if isinstance(order_data, dict) else []
        if fills:
            total_val = 0.0
            total_qty = 0.0
            for fill in fills:
                amount = _safe_float(fill.get("amount") or fill.get("sz"), 0.0)
                price = _safe_float(fill.get("price") or fill.get("px"), 0.0)
                total_val += amount * price
                total_qty += amount
            if total_qty > 0:
                return total_val / total_qty
        return 0.0

    def _extract_filled_qty(self, order_data):
        def _safe_float(value, default=0.0):
            try:
                return float(value)
            except Exception:
                return default

        if not isinstance(order_data, dict):
            return 0.0
        info = order_data.get("info") if isinstance(order_data.get("info"), dict) else {}
        for filled_payload in self._iter_hl_filled_payloads(order_data):
            for key in ("totalSz", "total_sz", "filledSz", "filled_size", "sz"):
                filled_qty = _safe_float(filled_payload.get(key), 0.0)
                if filled_qty > 0:
                    return filled_qty
        for value in (
            order_data.get("filled"),
            info.get("totalSz"),
            info.get("filledSz"),
            info.get("filled_size"),
        ):
            filled_qty = _safe_float(value, 0.0)
            if filled_qty > 0:
                return filled_qty
        original_qty = _safe_float(info.get("origSz"), 0.0)
        remaining_qty = _safe_float(info.get("sz"), 0.0)
        if original_qty > 0:
            return max(original_qty - remaining_qty, 0.0)
        fills = order_data.get("fills") if isinstance(order_data.get("fills"), list) else []
        total_qty = 0.0
        for fill in fills:
            if not isinstance(fill, dict):
                continue
            total_qty += _safe_float(fill.get("amount") or fill.get("sz"), 0.0)
        return total_qty

    async def _cancel_order_with_recheck(self, symbol, order_id, task_id=None):
        """返回撤单响应及超时后已确认的终态快照；未确认时保留超时异常。"""
        try:
            response = await asyncio.wait_for(self.client.cancel_order(order_id, symbol), timeout=3.0)
            return response, None
        except asyncio.TimeoutError:
            log_tag = str(task_id or "").strip() or "SYS"
            dlog(log_tag, log_message('exchanges_futures_hyperliquid_orders.cancel_order_with_recheck_04', f"{symbol}", f"{order_id}"))
            try:
                snapshot = await asyncio.wait_for(self.client.fetch_order(order_id, symbol), timeout=3.0)
            except Exception as exc:
                dlog(log_tag, log_message(
                    'exchanges_futures_hyperliquid_orders.cancel_order_with_recheck_03',
                    f"{symbol}",
                    f"{order_id}",
                    f"{exc}",
                ))
                raise asyncio.TimeoutError from exc
            if (isinstance(snapshot, dict) and str(snapshot.get("id")) == str(order_id)
                    and snapshot.get("status") in {"canceled", "closed", "rejected"}):
                dlog(log_tag, log_message(
                    'exchanges_futures_hyperliquid_orders.cancel_order_with_recheck_02',
                    f"{symbol}",
                    f"{order_id}",
                    f"{snapshot['status']}",
                ))
                return snapshot, snapshot
            dlog(log_tag, log_message('exchanges_futures_hyperliquid_orders.cancel_order_with_recheck_01', f"{symbol}", f"{order_id}"))
            raise

    async def cancel_order(self, symbol, order_id, task_id=None):
        if not self.client:
            await self.init_client()
        try:
            response, _ = await self._cancel_order_with_recheck(symbol, order_id, self._resolve_log_tag(task_id))
            return response
        except asyncio.TimeoutError:
            raise
        except Exception as exc:
            dlog(self._resolve_log_tag(task_id), log_message(
                'exchanges_futures_hyperliquid_orders.cancel_order_01',
                f"{symbol}",
                f"{order_id}",
                f"{exc}",
            ))
            raise

    async def get_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()
        try:
            order = await self.client.fetch_order(order_id, symbol)
            status_map = {
                "open": "PENDING",
                "closed": "FILLED",
                "canceled": "CANCELLED",
                "rejected": "FAILED",
            }
            avg_val = self._extract_avg_price(order)
            info = order.get("info") if isinstance(order.get("info"), dict) else {}
            tif = str(order.get("time_in_force") or order.get("timeInForce") or info.get("tif") or "").strip().upper()
            if tif == "ALO":
                tif = "PO"
            raw_status = str(order.get("raw_status") or info.get("status") or order.get("status") or "").strip().upper()
            mapped = status_map.get(order["status"], "UNKNOWN")
            cancel_reason = order.get("cancel_reason")
            if mapped == "CANCELLED" and tif in {"IOC", "FOK"}:
                cancel_reason = tif
                raw_status = tif
            return {
                "status": mapped,
                "raw_status": raw_status,
                "time_in_force": tif or None,
                "cancel_reason": cancel_reason,
                "avg_price": avg_val,
                "filled_qty": self._extract_filled_qty(order),
                "execution_identity": extract_execution_identity(order),
                "info": info,
            }
        except FillEvidenceError:
            raise
        except Exception:
            return {"status": "UNKNOWN", "status_query_issue": "PARENT", "avg_price": 0.0, "filled_qty": 0.0}

    async def place_limit_common(self, symbol, side, qty, price, action="OPEN", **kwargs):
        if not self.client:
            await self.init_client()

        def _as_bool(value):
            if isinstance(value, bool):
                return value
            return str(value).strip().lower() in {"1", "true", "yes", "on"}

        action_upper = str(action or "").strip().upper()
        params = {}
        if action_upper == "CLOSE":
            params["reduceOnly"] = True

        await self._guard_one_way_open(
            symbol=symbol,
            side=side,
            action=action_upper,
            reduce_only=bool(params.get("reduceOnly", False)),
        )

        post_only = _as_bool(kwargs.pop("postOnly", False))
        tif_raw = str(kwargs.pop("timeInForce", kwargs.pop("time_in_force", "GTC")) or "GTC").strip().upper()
        if post_only or tif_raw in {"PO", "POST_ONLY", "POSTONLY", "GTX"}:
            params["postOnly"] = True
            params["timeInForce"] = "Alo"
        elif tif_raw == "IOC":
            params["timeInForce"] = "Ioc"
        elif tif_raw == "FOK":
            raise Exception(fi18n('ui.backend.text.orders_place_limit_common_001'))
        else:
            params["timeInForce"] = "Gtc"

        if kwargs:
            params.update(kwargs)

        response = await self.client.create_order(symbol, "limit", str(side or "").lower(), qty, price, params=params)
        return response["id"]

    async def edit_order(self, symbol, order_id, side, quantity, price, params=None):
        if not self.client:
            await self.init_client()

        market_info = await self.get_market_info(symbol)
        real_symbol = market_info["symbol"]

        original_reduce_only = False
        original_time_in_force = ""
        try:
            original_order = await self.client.fetch_order(str(order_id), real_symbol)
            if original_order:
                info = original_order.get("info", {})
                if isinstance(info, dict):
                    original_reduce_only = info.get("reduceOnly", False)
                    original_time_in_force = info.get("tif") or ""
                if not original_reduce_only:
                    original_reduce_only = original_order.get("reduceOnly", False)
                original_time_in_force = (
                    original_order.get("timeInForce")
                    or original_order.get("time_in_force")
                    or original_time_in_force
                    or ""
                )
        except Exception as exc:
            dlog("SYS", log_message('exchanges_futures_hyperliquid_orders.edit_order_01', f"{exc}"))

        def _normalize_edit_tif(value):
            text = str(value or "").strip().upper().replace("-", "_")
            if text in {"ALO", "PO", "POST_ONLY", "POSTONLY", "GTX"}:
                return "Alo"
            if text == "IOC":
                return "Ioc"
            if text == "FOK":
                return "Fok"
            if text == "GTC":
                return "Gtc"
            return ""

        incoming_params = dict(params or {})
        req_params = {}
        has_explicit_tif = any(key in incoming_params for key in ("timeInForce", "time_in_force", "postOnly"))
        original_tif = _normalize_edit_tif(original_time_in_force)
        if original_tif and not has_explicit_tif:
            req_params["timeInForce"] = original_tif
            if original_tif == "Alo":
                req_params["postOnly"] = True
        if original_reduce_only:
            req_params["reduceOnly"] = True
        req_params.update(incoming_params)

        response = await self.client.edit_order(
            str(order_id),
            real_symbol,
            "limit",
            str(side or "").lower(),
            float(quantity),
            float(price),
            req_params,
        )
        new_id = response.get("id", order_id)
        return new_id, response
