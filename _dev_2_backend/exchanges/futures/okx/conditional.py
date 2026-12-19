
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.core import extract_execution_identity
from exchanges.utils import dlog
from exchanges.quantity import coin_to_driver_quantity
from ._fills import okx_driver_fill_snapshot, okx_driver_to_coin_qty, okx_to_float


def _okx_conditional_to_float(value, default=0.0):
    return okx_to_float(value, default)


def _okx_conditional_fill_snapshot(order, market_info=None):
    return okx_driver_fill_snapshot(order, market_info)


def _okx_conditional_algo_fill_snapshot(algo_order, market_info=None):
    return okx_driver_fill_snapshot(algo_order, market_info)


def _okx_conditional_pick_tif(order):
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


def _okx_conditional_payload(
    status,
    avg_price,
    filled_driver,
    *,
    market_info=None,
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
    filled_coin = okx_driver_to_coin_qty(filled_driver, market_info)
    payload = {
        "status": status,
        "raw_status": raw_text,
        "time_in_force": tif,
        "cancel_reason": cancel_reason,
        "avg_price": avg_price,
        "filled_qty": filled_coin,
        "filled_qty_coin": filled_coin,
        "filled_qty_driver": filled_driver,
        "contract_filled": filled_driver,
        "child_order_id": child_order_id,
        "execution_identity": execution_identity or extract_execution_identity(info),
        "info": info if isinstance(info, dict) else {},
    }
    if triggered is not None:
        payload["triggered"] = triggered
    return payload


class OKXConditionalMixin:
    def _log_okx_conditional_query_issue(self, symbol, order_id, error):
        signature = (str(order_id), str(error))
        if getattr(self, "_okx_conditional_last_query_issue", None) == signature:
            return
        self._okx_conditional_last_query_issue = signature
        dlog("SYS", log_message(
            'exchanges_futures_okx_conditional.log_okx_conditional_query_issue_01',
            f"{symbol}",
            f"{order_id}",
            f"{error}",
        ))

    async def _fetch_okx_conditional_execution_identity(self, symbol, order_id):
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

        market_info = None
        try:
            market_info = await self.get_market_info(symbol)
            symbol = market_info["symbol"]
        except Exception:
            market_info = None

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
        filled_qty, avg_price = _okx_conditional_fill_snapshot(fetched, market_info)
        mapped = status_map.get(raw, "UNKNOWN")
        info = fetched.get("info") if isinstance(fetched.get("info"), dict) else {}
        execution_identity = extract_execution_identity(fetched)
        if filled_qty > 0 and not execution_identity:
            execution_identity = await self._fetch_okx_conditional_execution_identity(symbol, child_order_id)
        return _okx_conditional_payload(
            mapped,
            avg_price,
            filled_qty,
            market_info=market_info,
            raw_status=fetched.get("raw_status") or info.get("state") or info.get("status") or raw,
            tif=_okx_conditional_pick_tif(fetched),
            child_order_id=child_order_id,
            info=info,
            triggered=True,
            execution_identity=execution_identity,
        )

    async def place_stop_order(self, symbol, side, qty, stop_price, reduce_only=False, trigger_price_ref=None):
        if not self.client:
            await self.init_client()
        market_info = await self.get_market_info(symbol)
        symbol = market_info["symbol"]
        qty = coin_to_driver_quantity(self, qty, market_info)
        if qty <= 0:
            raise Exception(fi18n('ui.backend.text.conditional_place_stop_order_002', {'p0': str(market_info['step_size'])}))
        pos_side = "long" if side.upper() == "BUY" else "short"
        if reduce_only:
            pos_side = "long" if side.upper() == "SELL" else "short"

        params = {"triggerPrice": str(stop_price), "posSide": pos_side, "tdMode": self.order_margin_mode(), "ordType": "trigger"}
        normalized_trigger_price_ref = str(trigger_price_ref or "").strip().upper()
        if normalized_trigger_price_ref in ["MARK", "LAST"]:
            params["triggerPxType"] = "mark" if normalized_trigger_price_ref == "MARK" else "last"
        order = await self.client.create_order(symbol, "market", side.lower(), qty, params=params)
        return order["id"]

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
    ):
        if not self.client:
            await self.init_client()
        market_info = await self.get_market_info(symbol)
        symbol = market_info["symbol"]
        qty = coin_to_driver_quantity(self, qty, market_info)
        if qty <= 0:
            raise Exception(fi18n('ui.backend.text.conditional_place_stop_order_002', {'p0': str(market_info['step_size'])}))

        side_up = str(side or "").strip().upper()
        if side_up not in {"BUY", "SELL"}:
            raise Exception(fi18n('ui.backend.text.direction_param_invalid'))

        order_type_up = "MARKET" if str(order_type or "").strip().upper() == "MARKET" else "LIMIT"
        tif = str(time_in_force or "GTC").strip().upper()
        if tif not in {"GTC", "IOC", "FOK"}:
            tif = "GTC"

        action_up = str(action or "OPEN").strip().upper()
        if bool(reduce_only) or action_up == "CLOSE":
            pos_side = "long" if side_up == "SELL" else "short"
        else:
            pos_side = "long" if side_up == "BUY" else "short"

        params = {"tdMode": self.order_margin_mode(), "posSide": pos_side, "triggerPrice": str(trigger_price), "ordType": "trigger"}
        if bool(reduce_only) or action_up == "CLOSE":
            params["reduceOnly"] = True

        trigger_ref = str(trigger_price_ref or "LAST").strip().upper()
        trigger_ref_map = {"MARK": "mark", "LAST": "last", "INDEX": "index"}
        if trigger_ref not in trigger_ref_map:
            raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_013'))
        params["triggerPxType"] = trigger_ref_map[trigger_ref]

        if order_type_up == "LIMIT":
            if float(order_price or 0) <= 0:
                raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_003'))
            if tif == "IOC":
                params["advanceOrdType"] = "ioc"
            elif tif == "FOK":
                params["advanceOrdType"] = "fok"
            order = await self.client.create_order(
                symbol,
                "limit",
                side_up.lower(),
                qty,
                float(order_price),
                params=params,
            )
        else:
            order = await self.client.create_order(
                symbol,
                "market",
                side_up.lower(),
                qty,
                None,
                params=params,
            )
        return order.get("id") or order.get("algoId")

    async def get_conditional_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()

        market_info = None
        try:
            market_info = await self.get_market_info(symbol)
            symbol = market_info["symbol"]
        except Exception:
            market_info = None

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
                actual_sz, actual_px = _okx_conditional_algo_fill_snapshot(algo_order, market_info)
                child_order_id = str(ord_id) if ord_id not in [None, ""] else None
                child_status = await self._fetch_okx_conditional_child_order_status(symbol, child_order_id)
                execution_identity = extract_execution_identity(algo_order)
                if actual_sz > 0 and not execution_identity:
                    execution_identity = await self._fetch_okx_conditional_execution_identity(symbol, child_order_id)

                if raw_state == "live":
                    return _okx_conditional_payload(
                        "RUNNING" if child_order_id or actual_sz > 0 else "WAITING",
                        actual_px,
                        actual_sz,
                        market_info=market_info,
                        raw_status=raw_state,
                        tif=_okx_conditional_pick_tif({"info": algo_order}),
                        child_order_id=child_order_id,
                        info=algo_order,
                        triggered=bool(child_order_id or actual_sz > 0),
                        execution_identity=execution_identity,
                    )
                if raw_state == "canceled":
                    return _okx_conditional_payload(
                        "CANCELLED",
                        actual_px,
                        actual_sz,
                        market_info=market_info,
                        raw_status=raw_state,
                        tif=_okx_conditional_pick_tif({"info": algo_order}),
                        child_order_id=child_order_id,
                        info=algo_order,
                        triggered=bool(child_order_id or actual_sz > 0),
                        execution_identity=execution_identity,
                    )
                if raw_state in {"order_failed", "partially_failed"}:
                    if child_status:
                        return child_status
                    return _okx_conditional_payload(
                        "FAILED",
                        actual_px,
                        actual_sz,
                        market_info=market_info,
                        raw_status=raw_state,
                        tif=_okx_conditional_pick_tif({"info": algo_order}),
                        child_order_id=child_order_id,
                        info=algo_order,
                        triggered=True,
                        execution_identity=execution_identity,
                    )
                if raw_state in {"effective", "partially_effective"}:
                    if child_status:
                        return child_status
                    return _okx_conditional_payload(
                        "RUNNING",
                        actual_px,
                        actual_sz,
                        market_info=market_info,
                        raw_status=raw_state,
                        tif=_okx_conditional_pick_tif({"info": algo_order}),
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
            mapped = status_map.get(raw, "UNKNOWN")
            filled_qty, avg_price = _okx_conditional_fill_snapshot(fetched, market_info)
            info = fetched.get("info") if isinstance(fetched.get("info"), dict) else {}
            execution_identity = extract_execution_identity(fetched)
            if filled_qty > 0 and not execution_identity:
                execution_identity = await self._fetch_okx_conditional_execution_identity(symbol, order_id)
            return _okx_conditional_payload(
                mapped,
                avg_price,
                filled_qty,
                market_info=market_info,
                raw_status=fetched.get("raw_status") or info.get("state") or info.get("status") or raw,
                tif=_okx_conditional_pick_tif(fetched),
                child_order_id=None,
                info=info,
                triggered=mapped != "UNKNOWN",
                execution_identity=execution_identity,
            )
        except Exception:
            return {
                "status": "UNKNOWN",
                "avg_price": 0.0,
                "filled_qty": 0.0,
                "filled_qty_coin": 0.0,
                "filled_qty_driver": 0.0,
                "child_order_id": None,
            }
