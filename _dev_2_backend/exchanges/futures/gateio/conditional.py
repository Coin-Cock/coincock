
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from contextvars import ContextVar
import json

from exchanges.core import extract_execution_identity
from exchanges.utils import dlog, fmt_price
from exchanges.quantity import coin_to_driver_quantity
from ._fills import gate_driver_fill_snapshot, gate_driver_to_coin_qty, gate_to_float


def _log_gate_conditional_error(err):
    dlog("GATE-COND-FUT", f"⚠️ {err}")


_conditional_query_issue = ContextVar("gate_conditional_query_issue", default=None)
_conditional_execution_orders = ContextVar("gate_conditional_execution_orders", default=frozenset())


def _log_gate_conditional_query_issue(order_id, stage, exc):
    detail = str(getattr(exc, "reason", None) or exc)
    body = getattr(exc, "body", None)
    if body:
        try:
            payload = json.loads(body)
            if isinstance(payload, dict):
                detail = " | ".join(str(payload[key]) for key in ("label", "message") if payload.get(key)) or detail
        except (TypeError, ValueError):
            pass
    issue = (str(order_id), stage, type(exc).__name__, str(getattr(exc, "status", "")), detail[:500])
    if _conditional_query_issue.get() != issue:
        _conditional_query_issue.set(issue)
        dlog("SYS", log_message(
            'exchanges_futures_gateio_conditional.log_gate_conditional_query_issue_01',
            f"{issue[0]}",
            f"{stage}",
            f"{issue[2]}",
            f"{issue[3]}",
            f"{issue[4]}",
        ))


def _gate_conditional_align_price(raw_price, raw_tick_size, *, round_mode="floor"):
    try:
        tick_dec = Decimal(str(raw_tick_size or "0"))
        price_dec = Decimal(str(raw_price))
        if tick_dec <= 0:
            return float(price_dec)
        rounding = ROUND_CEILING if str(round_mode).lower() == "ceil" else ROUND_FLOOR
        step_count = (price_dec / tick_dec).to_integral_value(rounding=rounding)
        return float(step_count * tick_dec)
    except Exception:
        return float(raw_price)


class GateIOConditionalMixin:
    async def place_stop_order(self, symbol, side, qty, stop_price, reduce_only=False, trigger_price_ref=None):
        if not self.client:
            await self.init_client()
        market_info = await self.get_market_info(symbol)
        symbol = market_info["symbol"]
        qty = coin_to_driver_quantity(self, qty, market_info)
        if qty <= 0:
            raise Exception(fi18n('ui.backend.text.conditional_place_stop_order_002', {'p0': str(market_info['step_size'])}))

        rule = 2 if str(side or "").upper() == "SELL" else 1
        stop_round_mode = "floor" if rule == 2 else "ceil"
        stop_price = _gate_conditional_align_price(
            stop_price,
            market_info.get("tick_size", "0"),
            round_mode=stop_round_mode,
        )
        params = {
            "stopPrice": fmt_price(stop_price),
            "rule": rule,
            "reduceOnly": reduce_only,
        }
        normalized_trigger_price_ref = str(trigger_price_ref or "").strip().upper()
        if normalized_trigger_price_ref in ["MARK", "LAST"]:
            params["price_type"] = 1 if normalized_trigger_price_ref == "MARK" else 0

        try:
            order = await self.client.create_order(symbol, "market", str(side or "").lower(), qty, None, params)
        except Exception as exc:
            _log_gate_conditional_error(exc)
            raise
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

        side_lower = str(side or "").strip().lower()
        if side_lower not in {"buy", "sell"}:
            raise Exception(fi18n('ui.backend.text.direction_param_invalid'))

        cond = "<=" if str(trigger_condition or "").strip() == "<=" else ">="
        trigger_ref = str(trigger_price_ref or "LAST").strip().upper()
        trigger_ref_map = {"MARK": 1, "LAST": 0, "INDEX": 2}
        if trigger_ref not in trigger_ref_map:
            raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_008'))

        trigger_rule = 1 if cond == ">=" else 2
        trigger_price = _gate_conditional_align_price(
            trigger_price,
            market_info.get("tick_size", "0"),
            round_mode="ceil" if trigger_rule == 1 else "floor",
        )
        trigger_price_text = fmt_price(trigger_price)
        params = {
            "reduceOnly": bool(reduce_only) or str(action or "OPEN").strip().upper() == "CLOSE",
            "price_type": trigger_ref_map[trigger_ref],
            "stopPrice": trigger_price_text,
            "rule": trigger_rule,
        }

        order_type_up = "MARKET" if str(order_type or "").strip().upper() == "MARKET" else "LIMIT"
        if order_type_up == "LIMIT":
            if float(order_price or 0) <= 0:
                raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_003'))
            tif = str(time_in_force or "GTC").strip().upper()
            if tif == "IOC":
                params["timeInForce"] = "ioc"
            elif tif == "FOK":
                raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_009'))
            elif tif == "ALO":
                raise Exception(fi18n('ui.backend.text.conditional_place_conditional_order_010'))
            else:
                params["timeInForce"] = "gtc"
            try:
                final_order_price = _gate_conditional_align_price(
                    order_price,
                    market_info.get("tick_size", "0"),
                    round_mode="floor",
                )
                order = await self.client.create_order(symbol, "limit", side_lower, qty, final_order_price, params)
            except Exception as exc:
                _log_gate_conditional_error(exc)
                raise
        else:
            try:
                order = await self.client.create_order(symbol, "market", side_lower, qty, None, params)
            except Exception as exc:
                _log_gate_conditional_error(exc)
                raise
        return order["id"]

    async def get_conditional_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()

        parent_order_id = str(order_id or "").strip()
        market_info = None
        try:
            market_info = await self.get_market_info(symbol)
            symbol = market_info["symbol"]
        except Exception:
            market_info = None

        def _to_float(value):
            return gate_to_float(value or 0.0, 0.0)

        def _fill_snapshot(order):
            return gate_driver_fill_snapshot(order, market_info)

        def _filled_coin(driver_qty):
            return gate_driver_to_coin_qty(driver_qty, market_info)

        def _status_payload(status, avg_price, filled_driver, *, execution_identity="", child_order_id=None,
                            raw_status="", triggered=None):
            if status != "UNKNOWN":
                _conditional_query_issue.set(None)
            filled_coin = _filled_coin(filled_driver)
            return {
                "status": status,
                "avg_price": avg_price,
                "filled_qty": filled_coin,
                "filled_qty_driver": filled_driver,
                "filled_qty_coin": filled_coin,
                "execution_identity": execution_identity,
                "child_order_id": child_order_id,
                "raw_status": raw_status,
                "triggered": triggered,
            }

        def _normalize_order_id(value, parent_id=None):
            if value in [None, ""]:
                return None
            value_str = str(value).strip()
            if not value_str or value_str in {"0", "0.0", "0.00"}:
                return None
            try:
                if Decimal(value_str) == Decimal("0"):
                    return None
            except Exception:
                pass
            if parent_id and value_str == parent_id:
                return None
            return value_str

        async def _fetch_child_status(child_id):
            normalized_child_id = _normalize_order_id(child_id)
            if not normalized_child_id:
                return None
            try:
                child = await self.client.fetch_order(str(normalized_child_id), symbol)
            except Exception as exc:
                _log_gate_conditional_query_issue(normalized_child_id, "execution_child", exc)
                return None

            raw = str(child.get("status") or "").lower()
            info = child.get("info") if isinstance(child.get("info"), dict) else {}
            filled, avg_price = _fill_snapshot(child)
            finish_as = str(info.get("finish_as") or info.get("finishAs") or "").strip().lower()
            left_qty = abs(_to_float(info.get("left")))
            if raw == "closed" and any(state in finish_as for state in ("cancelled", "expired", "ioc", "fok", "stp")):
                mapped = "FILLED" if filled > 0 and left_qty <= 0 else "CANCELLED"
            elif raw == "closed" and "failed" in finish_as:
                mapped = "FAILED"
            else:
                mapped = None
            status_map = {
                "open": "RUNNING",
                "new": "RUNNING",
                "partially_filled": "RUNNING",
                "partial": "RUNNING",
                "closed": "FILLED" if filled > 0 else "CANCELLED",
                "filled": "FILLED",
                "canceled": "CANCELLED",
                "cancelled": "CANCELLED",
                "rejected": "FAILED",
            }
            return _status_payload(
                mapped or status_map.get(raw, "UNKNOWN"),
                avg_price,
                filled,
                execution_identity=extract_execution_identity(child),
                child_order_id=str(normalized_child_id),
                raw_status=finish_as,
                triggered=True,
            )

        try:
            execution_key = (id(self), symbol, parent_order_id)
            if execution_key in _conditional_execution_orders.get():
                child_state = await _fetch_child_status(parent_order_id)
                return child_state or _status_payload(
                    "UNKNOWN", 0.0, 0.0, child_order_id=parent_order_id, triggered=True,
                )
            order = await self.client.fetch_order(order_id, symbol, params={"trigger": True})
            raw_status = str(order.get("status") or "").lower()
            info = order.get("info") or {}
            finish_as = str(info.get("finish_as") or "").lower()
            filled_qty, avg_price = _fill_snapshot(order)
            child_order_id = _normalize_order_id(order.get("child_order_id"), parent_id=parent_order_id)
            if child_order_id:
                _conditional_execution_orders.set(_conditional_execution_orders.get() | {
                    (id(self), symbol, child_order_id),
                })
            child_state = await _fetch_child_status(child_order_id) if child_order_id else None
            if child_state:
                return child_state
            if child_order_id:
                return _status_payload(
                    "UNKNOWN", avg_price, filled_qty, child_order_id=child_order_id,
                    raw_status=order.get("raw_status") or finish_as, triggered=True,
                )

            if raw_status == "open":
                if filled_qty > 0 or order.get("triggered") is True or child_order_id:
                    mapped = "RUNNING"
                else:
                    mapped = "WAITING"
            elif raw_status in {"closed"}:
                if finish_as in {"cancelled", "expired", "ioc", "stp"}:
                    mapped = "CANCELLED"
                elif finish_as in {"failed"}:
                    mapped = "FAILED"
                else:
                    mapped = "RUNNING" if filled_qty <= 0 else "FILLED"
            elif raw_status in {"canceled", "cancelled"}:
                mapped = "CANCELLED"
            elif raw_status in {"rejected"}:
                mapped = "FAILED"
            else:
                mapped = "UNKNOWN"

            if mapped == "UNKNOWN":
                _log_gate_conditional_query_issue(
                    order_id, "conditional_state",
                    ValueError(f"status={raw_status}; finish_as={finish_as}; raw_status={order.get('raw_status', '')}"),
                )
            return _status_payload(
                mapped,
                avg_price,
                filled_qty,
                execution_identity=extract_execution_identity(order),
                child_order_id=child_order_id,
                raw_status=order.get("raw_status") or finish_as,
                triggered=order.get("triggered") is True,
            )
        except Exception as exc:
            _log_gate_conditional_query_issue(order_id, "conditional_detail", exc)
            return {
                "status": "UNKNOWN",
                "avg_price": 0.0,
                "filled_qty": 0.0,
                "filled_qty_coin": 0.0,
                "filled_qty_driver": 0.0,
                "child_order_id": None,
            }
