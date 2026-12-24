from main_app.log_text import log_message
from exchanges.utils import dlog
from exchanges.contract_order_rules import get_contract_order_quantity, get_contract_order_rules
from exchanges.quantity import coin_to_driver_quantity
from exchanges.core import extract_execution_identity
from ._fills import okx_coin_filled_qty, okx_driver_fill_snapshot, okx_driver_to_coin_qty, okx_to_float
from main_app.frontend_i18n import frontend_i18n as fi18n


def _okx_orders_to_float(value, default=0.0):
    return okx_to_float(value, default)


def _okx_orders_fill_snapshot(order, market_info=None):
    return okx_driver_fill_snapshot(order, market_info)


def _okx_algo_fill_snapshot(algo_order, market_info=None):
    return okx_driver_fill_snapshot(algo_order, market_info)


def _okx_orders_pick_time_in_force(order):
    if not isinstance(order, dict):
        return None
    info = order.get("info") if isinstance(order.get("info"), dict) else {}
    for value in (
        order.get("time_in_force"),
        order.get("timeInForce"),
        info.get("timeInForce"),
        info.get("ordType"),
        info.get("advanceOrdType"),
    ):
        raw = str(value or "").strip().lower().replace("-", "_")
        if raw == "ioc":
            return "IOC"
        if raw == "fok":
            return "FOK"
        if raw in {"post_only", "postonly", "po", "gtx"}:
            return "PO"
        if raw in {"limit", "gtc"}:
            return "GTC"
    return None


def _okx_orders_status_payload(order, mapped_status, avg_price, filled_driver, market_info=None):
    info = order.get("info") if isinstance(order, dict) and isinstance(order.get("info"), dict) else {}
    raw_status = str(
        (order or {}).get("raw_status")
        or info.get("state")
        or info.get("status")
        or (order or {}).get("status")
        or ""
    ).strip().upper()
    tif = _okx_orders_pick_time_in_force(order)
    cancel_reason = (order or {}).get("cancel_reason")
    if mapped_status == "CANCELLED" and tif in {"IOC", "FOK"}:
        cancel_reason = tif
        raw_status = tif
    filled_coin = okx_coin_filled_qty(order, market_info)
    return {
        "status": mapped_status,
        "raw_status": raw_status,
        "time_in_force": tif,
        "cancel_reason": cancel_reason,
        "avg_price": avg_price,
        "filled_qty": filled_coin,
        "filled_qty_coin": filled_coin,
        "filled_qty_driver": filled_driver,
        "contract_filled": filled_driver,
        "execution_identity": extract_execution_identity(order),
        "info": info,
    }


class OKXOrdersMixin:
    async def _fetch_okx_order_execution_identity(self, symbol, order_id):
        order_id_text = str(order_id or "").strip()
        if not order_id_text:
            return ""
        fill_call = getattr(self.client, "privateGetTradeFills", None)
        if not callable(fill_call):
            return ""
        try:
            await self.client.load_markets()
            market = self.client.market(symbol)
            result = await fill_call({"instId": market["id"], "ordId": order_id_text, "limit": "100"})
            return extract_execution_identity({"fills": result.get("data") or []})
        except Exception:
            return ""

    def _resolve_log_tag(self, task_id=None):
        task_text = str(task_id or "").strip()
        if task_text:
            return task_text if task_text.startswith("GRID01-") else f"GRID01-{task_text}"
        return "SYS"

    async def _fetch_okx_order_child_status(self, symbol, order_id):
        child_order_id = str(order_id or "").strip()
        if not child_order_id:
            return None

        market_info = None
        try:
            market_info = await self.get_market_info(symbol)
            symbol = market_info["symbol"]
        except Exception:
            market_info = None

        try:
            order = await self.client.fetch_order(child_order_id, symbol)
        except Exception:
            return None

        status_map = {
            "open": "PENDING",
            "live": "PENDING",
            "partially_filled": "PENDING",
            "closed": "FILLED",
            "filled": "FILLED",
            "canceled": "CANCELLED",
            "cancelled": "CANCELLED",
            "expired": "CANCELLED",
            "rejected": "FAILED",
        }
        filled_qty, avg_price = _okx_orders_fill_snapshot(order, market_info)
        mapped = status_map.get(order.get("status"), "UNKNOWN")
        payload = _okx_orders_status_payload(order, mapped, avg_price, filled_qty, market_info)
        if filled_qty > 0 and not payload.get("execution_identity"):
            payload["execution_identity"] = await self._fetch_okx_order_execution_identity(symbol, child_order_id)
        return payload

    def _is_okx_cancel_missing(self, detail_code, detail_msg):
        code = str(detail_code or "").strip()
        msg = str(detail_msg or "").strip().lower()
        if code in {"51400", "51401", "51603"}:
            return True
        return any(
            token in msg
            for token in [
                "does not exist",
                "not exist",
                "not found",
                "already canceled",
                "already cancelled",
                "already filled",
                "already closed",
            ]
        )

    async def cancel_algo_order(self, symbol, order_id, task_id=None):
        if not self.client:
            await self.init_client()

        order_id_str = str(order_id or "").strip()
        if not order_id_str:
            raise Exception(fi18n('ui.backend.text.orders_cancel_algo_order_001'))

        await self.client.load_markets()
        market = self.client.market(symbol)
        request_data = [{"instId": market["id"], "algoId": order_id_str}]
        result = await self.client.privatePostTradeCancelAlgos(request_data)
        if not isinstance(result, dict):
            raise Exception(fi18n('ui.backend.text.orders_cancel_algo_order_002', {'p0': str(result)}))

        top_code = str(result.get("code") or "").strip()
        data = result.get("data") or []
        first = data[0] if data else {}
        detail_code = str(first.get("sCode") or "").strip()
        detail_msg = str(first.get("sMsg") or result.get("msg") or result).strip()
        translator = getattr(self.client, "translate_okx_error_msg", None)
        if callable(translator):
            detail_msg = translator(detail_code or top_code, detail_msg)

        if top_code == "0" and detail_code in {"", "0"}:
            return {
                "accepted": True,
                "already_terminal": False,
                "detail_code": detail_code,
                "detail_msg": detail_msg,
                "result": result,
            }

        if self._is_okx_cancel_missing(detail_code or top_code, detail_msg):
            return {
                "accepted": False,
                "already_terminal": True,
                "detail_code": detail_code or top_code,
                "detail_msg": detail_msg,
                "result": result,
            }

        err_code = detail_code or top_code or "UNKNOWN"
        raise Exception(fi18n('ui.backend.text.orders_cancel_algo_order_003', {'p0': str(err_code), 'p1': str(detail_msg)}))

    async def cancel_order(self, symbol, order_id, task_id=None):
        if not self.client:
            await self.init_client()
        last_error = None
        try:
            await self.client.cancel_order(order_id, symbol)
            return
        except Exception as exc:
            last_error = exc
        try:
            algo_res = await self.cancel_algo_order(symbol, order_id, task_id=task_id)
            if algo_res.get("accepted") or algo_res.get("already_terminal"):
                return
        except Exception as exc:
            last_error = exc
        if last_error is not None:
            msg = str(last_error).lower()
            if not self._is_okx_cancel_missing("", msg):
                dlog(self._resolve_log_tag(task_id), log_message('exchanges_futures_okx_orders.cancel_order_01', f"{order_id}", f"{msg}"))

    async def get_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()

        market_info = None
        try:
            market_info = await self.get_market_info(symbol)
            symbol = market_info["symbol"]
        except Exception:
            market_info = None

        status_map = {
            "open": "PENDING",
            "live": "PENDING",
            "partially_filled": "PENDING",
            "closed": "FILLED",
            "filled": "FILLED",
            "canceled": "CANCELLED",
            "cancelled": "CANCELLED",
            "expired": "CANCELLED",
            "rejected": "FAILED",
            "order_failed": "FAILED",
            "effective": "FILLED",
        }
        try:
            order = await self.client.fetch_order(order_id, symbol)
            filled_qty, avg_price = _okx_orders_fill_snapshot(order, market_info)
            mapped = status_map.get(order["status"], "UNKNOWN")
            payload = _okx_orders_status_payload(order, mapped, avg_price, filled_qty, market_info)
            if filled_qty > 0 and not payload.get("execution_identity"):
                payload["execution_identity"] = await self._fetch_okx_order_execution_identity(symbol, order_id)
            return payload
        except Exception:
            pass

        try:
            await self.client.load_markets()
            market = self.client.market(symbol)
            result = await self.client.privateGetTradeOrderAlgo({"instId": market["id"], "algoId": str(order_id)})
            if result and result.get("data"):
                algo_order = result["data"][0]
                raw_state = str(algo_order.get("state") or "").lower()
                actual_sz, actual_px = _okx_algo_fill_snapshot(algo_order, market_info)
                child_status = await self._fetch_okx_order_child_status(symbol, algo_order.get("ordId"))
                if raw_state == "live":
                    mapped = "PENDING"
                elif raw_state == "canceled":
                    mapped = "CANCELLED"
                elif raw_state in {"order_failed", "partially_failed"}:
                    mapped = "FAILED"
                elif raw_state in {"effective", "partially_effective"}:
                    mapped = "FILLED" if actual_sz > 0 else "PENDING"
                else:
                    mapped = "UNKNOWN"
                if child_status:
                    return child_status
                tif = _okx_orders_pick_time_in_force({"info": algo_order})
                return {
                    "status": mapped,
                    "raw_status": str(raw_state or "").upper(),
                    "time_in_force": tif,
                    "cancel_reason": None,
                    "avg_price": actual_px,
                    "filled_qty": okx_driver_to_coin_qty(actual_sz, market_info),
                    "filled_qty_coin": okx_driver_to_coin_qty(actual_sz, market_info),
                    "filled_qty_driver": actual_sz,
                    "contract_filled": actual_sz,
                    "execution_identity": extract_execution_identity(algo_order),
                    "info": algo_order,
                }
        except Exception:
            pass
        return {"status": "UNKNOWN", "avg_price": 0.0, "filled_qty": 0.0, "filled_qty_coin": 0.0, "filled_qty_driver": 0.0}

    async def place_market_common(self, symbol, side, qty, action="OPEN", *, order_market_info=None, **kwargs):
        if not self.client:
            await self.init_client()
        market_info = await get_contract_order_rules(self, symbol, order_market_info)
        quantity = get_contract_order_quantity(self, qty, market_info)
        if quantity <= 0:
            raise ValueError(fi18n("ui.backend.text.quantity_below_min_precision", {"p0": market_info["step_size"]}))
        order_side = str(side).lower()
        position_side = ("long" if order_side == "buy" else "short") if action == "OPEN" else ("short" if order_side == "buy" else "long")
        params = {"tdMode": self.order_margin_mode(), "posSide": position_side}
        if action == "CLOSE":
            params["reduceOnly"] = True
        result = await self.client.create_order(market_info["symbol"], "market", order_side, quantity, params=params)
        return str(result["id"])

    async def place_limit_common(self, symbol, side, qty, price, action="OPEN", *, order_market_info=None, **kwargs):
        if not self.client:
            await self.init_client()
        market_info = await get_contract_order_rules(self, symbol, order_market_info)
        symbol = market_info["symbol"]
        qty = get_contract_order_quantity(self, qty, market_info)
        if qty <= 0:
            raise Exception(fi18n('ui.backend.text.conditional_place_stop_order_002', {'p0': str(market_info['step_size'])}))

        def _as_bool(value):
            if isinstance(value, bool):
                return value
            return str(value).strip().lower() in {"1", "true", "yes", "on"}

        if action == "OPEN":
            pos_side = "long" if side.upper() == "BUY" else "short"
        else:
            pos_side = "long" if side.upper() == "SELL" else "short"

        params = {"posSide": pos_side, "tdMode": self.order_margin_mode()}
        if action == "CLOSE":
            params["reduceOnly"] = True

        post_only = _as_bool(kwargs.pop("postOnly", False))
        tif_raw = str(kwargs.pop("timeInForce", kwargs.pop("time_in_force", "GTC")) or "GTC").strip().upper()
        if post_only or tif_raw in {"PO", "POST_ONLY", "POSTONLY", "GTX"}:
            params["ordType"] = "post_only"
        elif tif_raw == "IOC":
            params["ordType"] = "ioc"
        elif tif_raw == "FOK":
            params["ordType"] = "fok"

        if kwargs:
            params.update(kwargs)

        res = await self.client.create_order(symbol, "limit", side.lower(), qty, price, params=params)
        order_id = str(res.get("id") or "").strip()
        if not order_id:
            raise Exception(fi18n('ui.backend.text.orders_place_limit_common_002'))
        return order_id

    async def edit_order(self, symbol, order_id, side, quantity, price, params=None):
        if not self.client:
            await self.init_client()
        market_info = await self.get_market_info(symbol)
        symbol = market_info["symbol"]
        quantity = coin_to_driver_quantity(self, quantity, market_info)
        if quantity <= 0:
            raise Exception(fi18n('ui.backend.text.conditional_place_stop_order_002', {'p0': str(market_info['step_size'])}))
        res = await self.client.edit_order(
            id=str(order_id),
            symbol=symbol,
            type="limit",
            side=side.lower(),
            amount=float(quantity),
            price=float(price),
            params=params or {},
        )
        return res.get("id", order_id), res
