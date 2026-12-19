
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.core import extract_execution_identity
from exchanges.utils import dlog


def _spot_okx_conditional_to_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _spot_okx_conditional_fill_snapshot(order):
    if not isinstance(order, dict):
        return 0.0, 0.0
    info = order.get("info") if isinstance(order.get("info"), dict) else {}
    filled_qty = _spot_okx_conditional_to_float(
        order.get("filled") or info.get("accFillSz") or info.get("fillSz"),
        0.0,
    )
    avg_price = _spot_okx_conditional_to_float(
        order.get("average") or info.get("avgPx") or info.get("fillPx"),
        0.0,
    )
    return filled_qty, avg_price


def _spot_okx_conditional_algo_fill_snapshot(algo_order):
    if not isinstance(algo_order, dict):
        return 0.0, 0.0
    avg_price = _spot_okx_conditional_to_float(algo_order.get("avgPx") or algo_order.get("fillPx"), 0.0)
    filled_qty = 0.0
    for raw_val in (algo_order.get("accFillSz"), algo_order.get("fillSz")):
        value = _spot_okx_conditional_to_float(raw_val, 0.0)
        if value > 0:
            filled_qty = value
            break
    return filled_qty, avg_price


def _spot_okx_conditional_pick_tif(order):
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


def _spot_okx_conditional_payload(
    status,
    avg_price,
    filled_qty,
    *,
    raw_status="",
    tif=None,
    child_order_id=None,
    info=None,
    triggered=None,
    execution_identity="",
):
    raw_text = str(raw_status or "").strip().upper()
    cancel_reason = None
    if status == "CANCELLED" and tif in {"IOC", "FOK"} and triggered is not False:
        cancel_reason = tif
        raw_text = tif
    payload = {
        "status": status,
        "raw_status": raw_text,
        "time_in_force": tif,
        "cancel_reason": cancel_reason,
        "avg_price": avg_price,
        "filled_qty": filled_qty,
        "child_order_id": child_order_id,
        "execution_identity": execution_identity or extract_execution_identity(info),
        "info": info if isinstance(info, dict) else {},
    }
    if triggered is not None:
        payload["triggered"] = triggered
    return payload


class SpotOKXConditionalMixin:
    def _log_okx_conditional_query_issue(self, symbol, order_id, error):
        signature = (str(order_id), str(error))
        if getattr(self, "_okx_conditional_last_query_issue", None) == signature:
            return
        self._okx_conditional_last_query_issue = signature
        dlog("SYS", log_message(
            'exchanges_spots_okx_conditional.log_okx_conditional_query_issue_01',
            f"{symbol}",
            f"{order_id}",
            f"{error}",
        ))

    async def _fetch_okx_spot_conditional_execution_identity(self, symbol, order_id):
        child_order_id = str(order_id or "").strip()
        if not child_order_id:
            return ""
        fill_call = getattr(self.client, "privateGetTradeFills", None)
        if not callable(fill_call):
            return ""
        try:
            await self.client.load_markets()
            market = self.client.market(symbol)
            result = await fill_call({"instId": market["id"], "ordId": child_order_id, "limit": "100"})
            return extract_execution_identity({"fills": result.get("data") or []})
        except Exception:
            return ""

    async def _fetch_okx_conditional_child_order_status(self, symbol, order_id):
        child_order_id = str(order_id or "").strip()
        if not child_order_id:
            return None
        try:
            fetched = await self.client.fetch_order(child_order_id, symbol)
        except Exception:
            return None
        raw = str(fetched.get("status") or "").lower()
        status_map = {
            "open": "RUNNING",
            "live": "RUNNING",
            "partially_filled": "RUNNING",
            "closed": "FILLED",
            "filled": "FILLED",
            "canceled": "CANCELLED",
            "cancelled": "CANCELLED",
            "rejected": "FAILED",
        }
        filled_qty, avg_price = _spot_okx_conditional_fill_snapshot(fetched)
        mapped = status_map.get(raw, "UNKNOWN")
        info = fetched.get("info") if isinstance(fetched.get("info"), dict) else {}
        execution_identity = extract_execution_identity(fetched)
        if filled_qty > 0 and not execution_identity:
            execution_identity = await self._fetch_okx_spot_conditional_execution_identity(symbol, child_order_id)
        return _spot_okx_conditional_payload(
            mapped,
            avg_price,
            filled_qty,
            raw_status=fetched.get("raw_status") or info.get("state") or info.get("status") or raw,
            tif=_spot_okx_conditional_pick_tif(fetched),
            child_order_id=child_order_id,
            info=info,
            triggered=True,
            execution_identity=execution_identity,
        )

    async def place_stop_order(self, symbol, side, qty, stop_price, reduce_only=False, trigger_price_ref=None):
        if not self.client:
            await self.init_client()
        market_info = await self.get_market_info(symbol)
        real_symbol = market_info["symbol"]
        params = {"triggerPrice": str(stop_price), "ordType": "trigger"}
        trigger_ref = str(trigger_price_ref or "LAST").strip().upper()
        if trigger_ref in {"MARK", "LAST", "INDEX"}:
            params["triggerPxType"] = {"MARK": "mark", "LAST": "last", "INDEX": "index"}[trigger_ref]
        order = await self.client.create_order(real_symbol, "market", str(side or "").lower(), qty, None, params=params)
        return order.get("id") or order.get("algoId")

    async def place_conditional_order(
        self,
        symbol,
        side,
        qty,
        trigger_price,
        trigger_condition=">=",
        order_type="LIMIT",
        order_price=None,
        time_in_force="GTC",
        reduce_only=False,
        trigger_price_ref="LAST",
        action="OPEN",
        quote_amount=0.0,
    ):
        if not self.client:
            await self.init_client()
        market_info = await self.get_market_info(symbol)
        real_symbol = market_info["symbol"]
        params = {"triggerPrice": str(trigger_price), "ordType": "trigger"}
        trigger_ref = str(trigger_price_ref or "LAST").strip().upper()
        if trigger_ref in {"MARK", "LAST", "INDEX"}:
            params["triggerPxType"] = {"MARK": "mark", "LAST": "last", "INDEX": "index"}[trigger_ref]

        order_type_up = "MARKET" if str(order_type or "").strip().upper() == "MARKET" else "LIMIT"
        if order_type_up == "LIMIT":
            if float(order_price or 0) <= 0:
                raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_003'))
            tif = str(time_in_force or "GTC").strip().upper()
            if tif == "IOC":
                params["advanceOrdType"] = "ioc"
            elif tif == "FOK":
                params["advanceOrdType"] = "fok"
            order = await self.client.create_order(real_symbol, "limit", str(side or "").lower(), qty, float(order_price), params=params)
        else:
            market_qty = qty
            if str(side or "").strip().lower() == "buy":
                try:
                    quote_amount_num = float(quote_amount or 0.0)
                except Exception:
                    quote_amount_num = 0.0
                if quote_amount_num > 0:
                    market_qty = quote_amount_num
                    params["tgtCcy"] = "quote_ccy"
            order = await self.client.create_order(real_symbol, "market", str(side or "").lower(), market_qty, None, params=params)
        return order.get("id") or order.get("algoId")

    async def get_conditional_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()
        try:
            await self.client.load_markets()
            market = self.client.market(symbol)
            result = await self.client.privateGetTradeOrderAlgo({"instId": market["id"], "algoId": str(order_id)})
            data = result.get("data") or []
            if data:
                algo_order = data[0]
                self._okx_conditional_last_query_issue = None
                raw_state = str(algo_order.get("state") or "").lower()
                ord_id = algo_order.get("ordId")
                actual_sz, actual_px = _spot_okx_conditional_algo_fill_snapshot(algo_order)
                child_order_id = str(ord_id) if ord_id not in [None, ""] else None
                child_status = await self._fetch_okx_conditional_child_order_status(symbol, child_order_id)
                execution_identity = extract_execution_identity(algo_order)
                if actual_sz > 0 and not execution_identity:
                    execution_identity = await self._fetch_okx_spot_conditional_execution_identity(symbol, child_order_id)
                if raw_state == "live":
                    waiting_or_running = "RUNNING" if child_order_id or actual_sz > 0 else "WAITING"
                    return _spot_okx_conditional_payload(
                        waiting_or_running,
                        actual_px,
                        actual_sz,
                        raw_status=raw_state,
                        tif=_spot_okx_conditional_pick_tif({"info": algo_order}),
                        child_order_id=child_order_id,
                        info=algo_order,
                        triggered=bool(child_order_id or actual_sz > 0),
                        execution_identity=execution_identity,
                    )
                if raw_state == "canceled":
                    return _spot_okx_conditional_payload(
                        "CANCELLED",
                        actual_px,
                        actual_sz,
                        raw_status=raw_state,
                        tif=_spot_okx_conditional_pick_tif({"info": algo_order}),
                        child_order_id=child_order_id,
                        info=algo_order,
                        triggered=bool(child_order_id or actual_sz > 0),
                        execution_identity=execution_identity,
                    )
                if raw_state in {"order_failed", "partially_failed"}:
                    if child_status:
                        return child_status
                    return _spot_okx_conditional_payload(
                        "FAILED",
                        actual_px,
                        actual_sz,
                        raw_status=raw_state,
                        tif=_spot_okx_conditional_pick_tif({"info": algo_order}),
                        child_order_id=child_order_id,
                        info=algo_order,
                        triggered=True,
                        execution_identity=execution_identity,
                    )
                if raw_state in {"effective", "partially_effective"}:
                    if child_status:
                        return child_status
                    return _spot_okx_conditional_payload(
                        "RUNNING",
                        actual_px,
                        actual_sz,
                        raw_status=raw_state,
                        tif=_spot_okx_conditional_pick_tif({"info": algo_order}),
                        child_order_id=child_order_id,
                        info=algo_order,
                        triggered=bool(child_order_id),
                        execution_identity=execution_identity,
                    )
            self._log_okx_conditional_query_issue(
                symbol, order_id,
                f"code={result.get('code')} msg={result.get('msg')} state={(data[0] if data else {}).get('state')}",
            )
        except Exception as exc:
            self._log_okx_conditional_query_issue(symbol, order_id, exc)

        try:
            fetched = await self.client.fetch_order(str(order_id), symbol)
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
            filled_qty, avg_price = _spot_okx_conditional_fill_snapshot(fetched)
            mapped = status_map.get(raw, "UNKNOWN")
            info = fetched.get("info") if isinstance(fetched.get("info"), dict) else {}
            execution_identity = extract_execution_identity(fetched)
            if filled_qty > 0 and not execution_identity:
                execution_identity = await self._fetch_okx_spot_conditional_execution_identity(symbol, order_id)
            return _spot_okx_conditional_payload(
                mapped,
                avg_price,
                filled_qty,
                raw_status=fetched.get("raw_status") or info.get("state") or info.get("status") or raw,
                tif=_spot_okx_conditional_pick_tif(fetched),
                child_order_id=str(order_id) if mapped != "UNKNOWN" else None,
                info=info,
                triggered=mapped != "UNKNOWN",
                execution_identity=execution_identity,
            )
        except Exception:
            return {"status": "UNKNOWN", "avg_price": 0.0, "filled_qty": 0.0, "child_order_id": None}

    async def cancel_conditional_order(self, symbol, order_id):
        if not self.client:
            await self.init_client()

        # 每次撤单重新确认父子单关系，覆盖取消期间恰好触发的情况。
        state = await self.get_conditional_order_status(symbol, order_id)
        if state.get("status") in {"FILLED", "CANCELLED", "FAILED"}:
            return state
        child_id = state.get("child_order_id")
        if child_id:
            return await self.client.cancel_order(str(child_id), symbol)

        await self.client.load_markets()
        market = self.client.market(symbol)
        return await self.client.privatePostTradeCancelAlgos([{"instId": market["id"], "algoId": str(order_id)}])
