
from main_app.frontend_i18n import frontend_i18n as fi18n
import asyncio
import importlib
from uuid import uuid4
from exchanges.order_recovery import submit_with_lookup
import json
import re
import warnings
from decimal import Decimal

from exchanges.core import extract_execution_identity
from .gateio_account_assets import GateIOAccountAssetsMixin
from .gateio_chase import GateIOChaseClientMixin
from .gateio_margin_mode import GateIOMarginModeMixin
from .base import BaseNativeClient, build_unified_symbol, clean_decimal_str, precision_to_step, split_symbol, to_float
from strategies.alert_volume_utils import build_alert_volume_ohlcv_row


# 只过滤两个 Gate SDK 源文件中的已知编译警告。模块名由源码路径生成。
warnings.filterwarnings(
    "ignore",
    message=r"\Ainvalid escape sequence '\\d'\Z",
    category=SyntaxWarning,
    module=r"\A(?:.*[/\\])?gate_api[/\\]api[/\\](?:launch|rebate)_api(?:\.py)?\Z",
)


def _obj_to_dict(value):
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        return to_dict()
    return {
        key: getattr(value, key)
        for key in dir(value)
        if not key.startswith("_") and not callable(getattr(value, key))
    }


class GateIONativeClient(GateIOMarginModeMixin, GateIOChaseClientMixin, GateIOAccountAssetsMixin, BaseNativeClient):
    GATE_TRIGGER_EXPIRATION_DAY_SECONDS = 86400
    GATE_TRIGGER_EXPIRATION_DEFAULT_DAYS = 30

    def __init__(self, api_key="", api_secret="", market_type="swap", demo=False, margin_mode=None):
        super().__init__("gateio", market_type=market_type)
        self.api_key = str(api_key or "").strip()
        self.api_secret = str(api_secret or "").strip()
        self.demo = bool(demo)
        self.margin_mode = margin_mode
        self._api_client = None
        self._futures_api = None
        self._spot_api = None
        self._delivery_api = None
        self._models = None
        self._wallet_api = None
        self._earn_uni_api = None
        self._earn_api = None

    def _sdk(self):
        return importlib.import_module("gate_api")

    async def _call(self, func, *args, **kwargs):
        try:
            return await super()._call(func, *args, **kwargs)
        except Exception as exc:
            body = getattr(exc, "body", None)
            label = getattr(exc, "label", None)
            if body and not label:
                try:
                    payload = json.loads(body)
                except (TypeError, ValueError):
                    payload = None
                if isinstance(payload, dict):
                    label = payload.get("label")
            if label == "BALANCE_NOT_ENOUGH":
                raise Exception(fi18n("ui.backend.text.order_failed_insufficient_balance")) from exc
            if label == "FOK_NOT_FILL":
                raise Exception(fi18n("ui.backend.text.fok_rejected_cancelled")) from exc
            raise

    def _host(self):
        if self.demo:
            return "https://api-testnet.gateapi.io/api/v4"
        return "https://api.gateio.ws/api/v4"

    def _ensure_api_client(self):
        if self._api_client is None:
            gate_api = self._sdk()
            config = gate_api.Configuration(host=self._host())
            if self.api_key:
                config.key = self.api_key
            if self.api_secret:
                config.secret = self.api_secret
            self._api_client = gate_api.ApiClient(config)
            self._register_closer(self._api_client)
        return self._api_client

    def _ensure_models(self):
        if self._models is None:
            self._models = self._sdk()
        return self._models

    def _ensure_futures_api(self):
        if self._futures_api is None:
            gate_api = self._sdk()
            self._futures_api = gate_api.FuturesApi(self._ensure_api_client())
        return self._futures_api

    def _ensure_spot_api(self):
        if self._spot_api is None:
            gate_api = self._sdk()
            self._spot_api = gate_api.SpotApi(self._ensure_api_client())
        return self._spot_api

    def _ensure_delivery_api(self):
        if self._delivery_api is None:
            gate_api = self._sdk()
            self._delivery_api = gate_api.DeliveryApi(self._ensure_api_client())
        return self._delivery_api

    def _settle(self):
        return "usdt"

    def _is_transient_error(self, exc):
        text = str(exc or "").lower()
        return any(
            token in text
            for token in (
                "502",
                "503",
                "504",
                "bad gateway",
                "gateway timeout",
                "temporarily unavailable",
            )
        )

    async def _reset_transport_clients(self):
        try:
            await self.close()
        except Exception:
            pass
        self._api_client = None
        self._futures_api = None
        self._spot_api = None
        self._delivery_api = None
        self._wallet_api = None
        self._earn_uni_api = None
        self._earn_api = None

    def _format_transient_error(self, exc):
        text = str(exc or "").strip()
        lower = text.lower()
        prefix = fi18n('ui.backend.text.gateio_client_format_transient_error_001') if self.demo else fi18n('ui.backend.text.gateio_client_format_transient_error_002')
        if "502" in lower or "bad gateway" in lower:
            return fi18n('ui.backend.text.gateio_client_format_transient_error_003', {'p0': str(prefix)})
        if "503" in lower or "temporarily unavailable" in lower:
            return fi18n('ui.backend.text.gateio_client_format_transient_error_004', {'p0': str(prefix)})
        if "504" in lower or "gateway timeout" in lower:
            return fi18n('ui.backend.text.gateio_client_format_transient_error_005', {'p0': str(prefix)})
        return fi18n('ui.backend.text.gateio_client_format_transient_error_006', {'p0': str(prefix)})

    def _raise_if_transient(self, exc):
        if self._is_transient_error(exc):
            raise Exception(self._format_transient_error(exc)) from exc

    def _refresh_retry_callable(self, func):
        owner = getattr(func, "__self__", None)
        method_name = getattr(func, "__name__", None)
        if owner is None or not method_name:
            return func
        owner_name = owner.__class__.__name__
        if owner_name == "FuturesApi":
            return getattr(self._ensure_futures_api(), method_name)
        if owner_name == "SpotApi":
            return getattr(self._ensure_spot_api(), method_name)
        if owner_name == "DeliveryApi":
            return getattr(self._ensure_delivery_api(), method_name)
        return func

    async def _call_with_retry(
        self,
        func,
        *args,
        retries=None,
        retry_delay=0.6,
        wrap_terminal_error=False,
        reset_clients_on_retry=False,
        **kwargs,
    ):
        last_error = None
        total_retries = retries if retries is not None else (5 if self.demo else 4)
        for attempt in range(total_retries):
            try:
                current_func = self._refresh_retry_callable(func)
                return await self._call(current_func, *args, **kwargs)
            except Exception as exc:
                last_error = exc
                transient = self._is_transient_error(exc)
                if attempt >= total_retries - 1 or not transient:
                    if transient and wrap_terminal_error:
                        raise Exception(self._format_transient_error(exc)) from exc
                    raise
                if reset_clients_on_retry:
                    await self._reset_transport_clients()
                await asyncio.sleep(retry_delay * (attempt + 1))
        raise last_error

    async def _call_read_with_retry(self, func, *args, retries=None, retry_delay=0.6, **kwargs):
        return await self._call_with_retry(
            func,
            *args,
            retries=retries,
            retry_delay=retry_delay,
            wrap_terminal_error=True,
            reset_clients_on_retry=True,
            **kwargs,
        )

    def _native_symbol(self, symbol):
        raw = str(symbol or "").strip()
        market = self.markets.get(raw) or self.markets.get(raw.upper())
        if market:
            return market["id"]
        base, quote = split_symbol(symbol)
        if base and quote:
            return f"{base}_{quote}"
        return raw.replace("/", "_").replace("-", "_").upper()

    def _clean_symbol_key(self, value):
        return str(value or "").strip().upper().replace("/", "").replace("_", "").replace(":", "").replace("-", "")

    def _iter_unique_markets(self):
        seen = set()
        for market in self.markets.values():
            ident = id(market)
            if ident in seen:
                continue
            seen.add(ident)
            yield market

    def _find_market_for_symbol(self, symbol=None, base=None, quote=None):
        raw_candidates = []
        if str(symbol or "").strip():
            raw_candidates.append(str(symbol).strip())

        if base and quote:
            base_text = str(base).strip().upper()
            quote_text = str(quote).strip().upper()
            native = f"{base_text}_{quote_text}"
            unified_type = "spot" if self.market_type == "spot" else "swap"
            raw_candidates.extend(
                [
                    native,
                    f"{base_text}{quote_text}",
                    build_unified_symbol(base_text, quote_text, unified_type),
                ]
            )

        for candidate in raw_candidates:
            try:
                return self.market(candidate)
            except Exception:
                pass

        cleaned_candidates = {self._clean_symbol_key(item) for item in raw_candidates if self._clean_symbol_key(item)}
        if not cleaned_candidates:
            return None

        for market in self._iter_unique_markets():
            market_id_key = self._clean_symbol_key(market.get("id"))
            market_symbol_key = self._clean_symbol_key(market.get("symbol"))
            if cleaned_candidates.intersection({market_id_key, market_symbol_key}):
                return market
        return None

    def _map_swap_market(self, raw):
        info = _obj_to_dict(raw)
        native = str(info.get("name") or info.get("contract") or "").strip().upper()
        if not native:
            return None
        base, quote = split_symbol(native)
        if not base or not quote:
            return None
        contract_size = to_float(info.get("quanto_multiplier") or info.get("quantoMultiplier"), 1.0)
        return {
            "id": native,
            "symbol": build_unified_symbol(base, quote, "swap"),
            "base": base,
            "quote": quote,
            "linear": True,
            "spot": False,
            "contractSize": contract_size if contract_size > 0 else 1.0,
            "precision": {
                "amount": str(info.get("order_size_min") or info.get("orderSizeMin") or "1"),
                "price": precision_to_step(info.get("order_price_round") or info.get("mark_price_round")),
            },
            "limits": {
                "amount": {"min": to_float(info.get("order_size_min"), 0.0)},
                "cost": {"min": 0.0},
            },
            "info": info,
        }

    def _spot_precision_to_step(self, raw_precision):
        raw_text = "" if raw_precision is None else str(raw_precision).strip()
        if not raw_text:
            return "0"
        try:
            dec = Decimal(raw_text)
        except Exception:
            return "0"
        if dec < 0:
            return "0"
        if dec == 0:
            return "1"
        if dec == dec.to_integral_value():
            return clean_decimal_str(Decimal("1").scaleb(-int(dec)))
        return clean_decimal_str(dec)

    def _map_spot_market(self, raw):
        info = _obj_to_dict(raw)
        native = str(info.get("id") or info.get("currency_pair") or "").strip().upper()
        if not native:
            return None
        base, quote = split_symbol(native)
        if not base or not quote:
            return None
        return {
            "id": native,
            "symbol": build_unified_symbol(base, quote, "spot"),
            "base": base,
            "quote": quote,
            "linear": False,
            "spot": True,
            "contractSize": 1.0,
            "precision": {
                "amount": self._spot_precision_to_step(
                    info.get("amount_precision") or info.get("precision")
                ),
                "price": self._spot_precision_to_step(
                    info.get("precision") or info.get("price_precision")
                ),
            },
            "limits": {
                "amount": {"min": to_float(info.get("min_base_amount"), 0.0)},
                "cost": {"min": to_float(info.get("min_quote_amount"), 0.0)},
            },
            "info": info,
        }

    async def load_markets(self):
        if self._markets_loaded:
            return self.markets
        if self.market_type == "spot":
            rows = await self._call_read_with_retry(self._ensure_spot_api().list_currency_pairs, retry_delay=0.8)
            for row in rows or []:
                market = self._map_spot_market(row)
                if market:
                    self._register_market(market)
            self._markets_loaded = True
            return self.markets

        rows = await self._call_read_with_retry(
            self._ensure_futures_api().list_futures_contracts,
            self._settle(),
            retry_delay=1.0,
        )
        for row in rows or []:
            market = self._map_swap_market(row)
            if market:
                self._register_market(market)
        self._markets_loaded = True
        return self.markets

    def _map_order_status(self, raw_status):
        status = str(raw_status or "").strip().lower()
        if status in {"open", "new"}:
            return "open"
        if status in {"finished"}:
            return "closed"
        if status in {"cancelled", "canceled"}:
            return "canceled"
        if status in {"failed", "rejected"}:
            return "rejected"
        return status or "unknown"

    def _map_futures_order_status(self, info):
        payload = _obj_to_dict(info)
        raw_status = str(payload.get("status") or "").strip().lower()
        mapped = self._map_order_status(raw_status)
        if mapped != "closed":
            return mapped

        finish_as = str(payload.get("finish_as") or payload.get("finishAs") or "").strip().lower()
        if finish_as in {"cancelled", "canceled", "expired", "ioc", "fok", "stp"}:
            return "canceled"
        if finish_as in {"failed", "rejected"}:
            return "rejected"
        return "closed"

    def _map_futures_order(self, raw, symbol=None):
        info = _obj_to_dict(raw)
        mapped_symbol = symbol
        base = ""
        quote = ""
        market = None
        if mapped_symbol:
            try:
                market = self.market(mapped_symbol)
                base = str(market.get("base") or "").strip().upper()
                quote = str(market.get("quote") or "").strip().upper()
            except Exception:
                market = None
        if not mapped_symbol:
            raw_symbol = str(info.get("contract") or info.get("symbol") or "").strip().upper()
            if raw_symbol:
                market = self._find_market_for_symbol(raw_symbol)
                if market:
                    mapped_symbol = market["symbol"]
                    base = str(market.get("base") or "").strip().upper()
                    quote = str(market.get("quote") or "").strip().upper()
                else:
                    base, quote = split_symbol(raw_symbol)
                    if base and quote:
                        mapped_symbol = build_unified_symbol(base, quote, "swap")
                    else:
                        mapped_symbol = raw_symbol
        raw_size = to_float(info.get("size"), None)
        raw_left = to_float(info.get("left"), None)
        size = raw_size if raw_size is not None else 0.0
        left = raw_left if raw_left is not None else 0.0
        contract_size = to_float((market or {}).get("contractSize"), 1.0)
        if contract_size <= 0:
            contract_size = 1.0
        amount = abs(size) * contract_size
        remaining = abs(left) * contract_size
        filled = amount - remaining if raw_size is not None and raw_left is not None else 0.0
        contract_quantity = abs(size)
        contract_remaining = abs(left)
        contract_filled = max(contract_quantity - contract_remaining, 0.0) if raw_size is not None and raw_left is not None else 0.0
        average = to_float(info.get("fill_price"), 0.0)
        finish_as = str(info.get("finish_as") or info.get("finishAs") or "").strip().lower()
        return {
            "id": str(info.get("id") or ""),
            "symbol": mapped_symbol,
            "base": base,
            "quote": quote,
            "status": self._map_futures_order_status(info),
            "raw_status": (finish_as or info.get("status") or "").upper(),
            "time_in_force": str(info.get("tif") or "").strip().upper() or None,
            "cancel_reason": finish_as.upper() if finish_as else None,
            "price": to_float(info.get("price"), 0.0),
            "average": average if average > 0 else None,
            "amount": amount,
            "filled": max(filled, 0.0),
            "remaining": remaining,
            "contract_size": contract_size,
            "contract_quantity": contract_quantity,
            "contract_remaining": contract_remaining,
            "contract_filled": contract_filled,
            "amount_driver": contract_quantity,
            "remaining_qty_driver": contract_remaining,
            "filled_qty_driver": contract_filled,
            "filled_qty_coin": max(filled, 0.0),
            "side": "buy" if size > 0 else "sell",
            "reduceOnly": bool(info.get("reduce_only") or info.get("is_reduce_only")),
            "triggerPrice": to_float(info.get("trigger_price"), 0.0),
            "info": info,
        }

    def _map_spot_order(self, raw, symbol=None):
        info = _obj_to_dict(raw)
        mapped_symbol = symbol
        base = ""
        quote = ""
        if not mapped_symbol:
            raw_symbol = str(info.get("currency_pair") or info.get("symbol") or "").strip().upper()
            if raw_symbol:
                market = self._find_market_for_symbol(raw_symbol)
                if market:
                    mapped_symbol = market["symbol"]
                    base = str(market.get("base") or "").strip().upper()
                    quote = str(market.get("quote") or "").strip().upper()
                else:
                    base, quote = split_symbol(raw_symbol)
                    if base and quote:
                        mapped_symbol = build_unified_symbol(base, quote, "spot")
                    else:
                        mapped_symbol = raw_symbol
        avg = to_float(info.get("avg_deal_price"), 0.0)
        side = str(info.get("side") or "").strip().lower()
        order_type = str(info.get("type") or "").strip().lower()
        raw_amount = to_float(info.get("amount"), None)
        raw_left = to_float(info.get("left"), None)
        amount = raw_amount or 0.0
        left = raw_left or 0.0
        filled_quote = to_float(info.get("filled_total") or info.get("fill_price"), 0.0)

        # Gate spot market-buy amount/left values are quote amounts, not base quantities.
        # Prefer filled_amount for base fills; otherwise derive them from filled_total / avg_deal_price.
        if order_type == "market" and side == "buy":
            raw_filled = to_float(info.get("filled_amount"), None)
            filled = raw_filled or 0.0
            if filled <= 0 and avg > 0:
                if filled_quote > 0:
                    filled = filled_quote / avg
            fill_quantity_confirmed = filled > 0 or (raw_filled == 0 and filled_quote == 0)
            remaining = 0.0 if str(info.get("status") or "").strip().lower() in {"closed", "finished"} else max(left, 0.0)
            normalized_amount = filled + remaining
        else:
            fill_quantity_confirmed = raw_amount is not None and raw_left is not None and 0 <= raw_left <= raw_amount
            filled = amount - left if fill_quantity_confirmed else to_float(info.get("filled_amount"), 0.0)
            fill_quantity_confirmed = (fill_quantity_confirmed or filled > 0) and (filled > 0 or filled_quote == 0)
            remaining = max(left, 0.0)
            normalized_amount = amount
            if avg <= 0 and filled > 0 and filled_quote > 0:
                avg = filled_quote / filled

        status = self._map_order_status(info.get("status"))
        finish_as = str(info.get("finish_as") or info.get("finishAs") or "").strip().lower()
        if status == "closed":
            if finish_as in {
                "cancelled",
                "canceled",
                "expired",
                "ioc",
                "poc",
                "fok",
                "stp",
                "small",
                "depth_not_enough",
                "trader_not_enough",
                "price_protect_cancelled",
            }:
                status = "canceled"
            elif finish_as in {"failed", "rejected"}:
                status = "rejected"
        return {
            "id": str(info.get("id") or ""),
            "symbol": mapped_symbol,
            "base": base,
            "quote": quote,
            "status": status,
            "raw_status": (finish_as or info.get("status") or "").upper(),
            "time_in_force": str(info.get("time_in_force") or info.get("timeInForce") or "").strip().upper() or None,
            "cancel_reason": finish_as.upper() if finish_as else None,
            "price": to_float(info.get("price"), 0.0),
            "average": avg if avg > 0 else None,
            "amount": normalized_amount,
            "filled": max(filled, 0.0),
            "fill_quantity_confirmed": fill_quantity_confirmed,
            "remaining": remaining,
            "reduceOnly": False,
            "info": info,
        }

    def _map_trade_row(self, raw, symbol=None):
        info = _obj_to_dict(raw)
        size = to_float(info.get("amount") or info.get("size"), 0.0)
        price = to_float(info.get("price"), 0.0)
        return {
            "id": str(info.get("id") or info.get("trade_id") or ""),
            "order": str(info.get("order_id") or ""),
            "timestamp": to_float(info.get("create_time_ms") or info.get("create_time"), 0.0),
            "symbol": symbol,
            "price": price,
            "amount": abs(size),
            "cost": to_float(info.get("deal") or info.get("trade_value"), abs(size) * price),
            "side": str(info.get("side") or "").strip().lower(),
            "execution_identity": extract_execution_identity(info),
            "info": info,
        }

    async def fetch_my_trades(self, symbol=None, params=None):
        params = dict(params or {})
        native = self._native_symbol(symbol) if symbol else str(params.get("symbol") or "").strip()
        order_id = str(params.get("orderId") or params.get("order_id") or params.get("order") or "").strip()
        max_attempts = 4 if order_id else 1
        rows = []
        for attempt in range(max_attempts):
            if self.market_type == "spot":
                rows = await self._call_read_with_retry(
                    self._ensure_spot_api().list_my_trades,
                    currency_pair=native or None,
                    order_id=order_id or None,
                    account="spot",
                    limit=100,
                )
            else:
                order_filter = None
                if order_id:
                    try:
                        order_filter = int(order_id)
                    except Exception:
                        order_filter = order_id
                rows = await self._call_read_with_retry(
                    self._ensure_futures_api().get_my_trades,
                    self._settle(),
                    contract=native or None,
                    order=order_filter,
                    limit=100,
                )
            if rows or attempt >= max_attempts - 1:
                break
            await asyncio.sleep(0.8)
        return [self._map_trade_row(row, symbol=symbol) for row in rows or []]

    async def _attach_order_execution_identity(self, order, symbol, order_id):
        if not isinstance(order, dict):
            return order
        if to_float(order.get("filled"), 0.0) <= 0 or extract_execution_identity(order):
            return order
        try:
            trades = await self.fetch_my_trades(symbol, params={"orderId": str(order_id)})
        except Exception:
            trades = []
        execution_identity = extract_execution_identity({"fills": trades})
        if not execution_identity:
            return order
        order["execution_identity"] = execution_identity
        order["fills"] = trades
        return order

    async def fetch_open_orders(self, symbol=None, params=None):
        await self.load_markets()
        if self.market_type == "spot":
            limit = 100
            if symbol:
                native = self._native_symbol(symbol)
                orders = []
                seen_ids = set()
                page = 1
                max_pages = 100
                while page <= max_pages:
                    response = await self._call_read_with_retry(
                        self._ensure_spot_api().list_orders,
                        native,
                        "open",
                        page=page,
                        limit=limit,
                        account="spot",
                    )
                    rows = response or []
                    if not rows:
                        break
                    new_rows = 0
                    for row in rows:
                        mapped = self._map_spot_order(row, symbol=self.market(symbol)["symbol"])
                        order_id = str(mapped.get("id") or _obj_to_dict(row).get("id") or "").strip()
                        unique_key = (order_id, str(mapped.get("symbol") or "").strip().upper())
                        if unique_key in seen_ids:
                            continue
                        seen_ids.add(unique_key)
                        orders.append(mapped)
                        new_rows += 1
                    if new_rows <= 0 or len(rows) < limit:
                        break
                    page += 1
                return orders

            orders = []
            seen_ids = set()
            page = 1
            max_pages = 100
            while page <= max_pages:
                response = await self._call_read_with_retry(
                    self._ensure_spot_api().list_all_open_orders,
                    page=page,
                    limit=limit,
                    account="spot",
                )
                groups = response or []
                if not groups:
                    break
                has_full_page = False
                new_rows = 0
                for group in groups:
                    group_info = _obj_to_dict(group)
                    group_orders = group_info.get("orders") or []
                    if len(group_orders) >= limit:
                        has_full_page = True
                    group_symbol = str(group_info.get("currency_pair") or "").strip().upper()
                    mapped_symbol = ""
                    if group_symbol:
                        market = self._find_market_for_symbol(group_symbol)
                        if market:
                            mapped_symbol = market["symbol"]
                        else:
                            base, quote = split_symbol(group_symbol)
                            if base and quote:
                                mapped_symbol = build_unified_symbol(base, quote, "spot")
                    for row in group_orders:
                        mapped = self._map_spot_order(row, symbol=mapped_symbol or group_symbol)
                        order_id = str(mapped.get("id") or _obj_to_dict(row).get("id") or "").strip()
                        unique_key = (order_id, str(mapped.get("symbol") or "").strip().upper())
                        if unique_key in seen_ids:
                            continue
                        seen_ids.add(unique_key)
                        orders.append(mapped)
                        new_rows += 1
                if new_rows <= 0 or not has_full_page:
                    break
                page += 1
            return orders

        limit = 100
        orders = []
        seen_ids = set()
        offset = 0
        max_pages = 100
        page_count = 0
        while page_count < max_pages:
            payload = {
                "status": "open",
                "limit": limit,
                "offset": offset,
            }
            if symbol:
                payload["contract"] = self._native_symbol(symbol)
            rows = await self._call_read_with_retry(
                self._ensure_futures_api().list_futures_orders,
                self._settle(),
                payload.pop("status"),
                **payload,
            )
            page_rows = rows or []
            if not page_rows:
                break
            new_rows = 0
            for row in page_rows:
                mapped = self._map_futures_order(row, symbol=symbol)
                order_id = str(mapped.get("id") or _obj_to_dict(row).get("id") or "").strip()
                unique_key = (order_id, str(mapped.get("symbol") or "").strip().upper())
                if unique_key in seen_ids:
                    continue
                seen_ids.add(unique_key)
                orders.append(mapped)
                new_rows += 1
            page_count += 1
            if new_rows <= 0 or len(page_rows) < limit:
                break
            offset += len(page_rows)
        return orders

    async def fetch_ticker(self, symbol):
        native = self._native_symbol(symbol)
        if self.market_type == "spot":
            rows = await self._call_read_with_retry(self._ensure_spot_api().list_tickers, currency_pair=native)
            row = _obj_to_dict(rows[0] if rows else {})
            return {
                "symbol": symbol,
                "last": to_float(row.get("last"), 0.0),
                "bid": to_float(row.get("highest_bid") or row.get("bid"), 0.0),
                "ask": to_float(row.get("lowest_ask") or row.get("ask"), 0.0),
                "info": row,
            }

        rows = await self._call_read_with_retry(
            self._ensure_futures_api().list_futures_tickers,
            self._settle(),
            contract=native,
        )
        row = _obj_to_dict(rows[0] if rows else {})
        return {
            "symbol": symbol,
            "last": to_float(row.get("last"), 0.0),
            "bid": to_float(row.get("highest_bid") or row.get("bid"), 0.0),
            "ask": to_float(row.get("lowest_ask") or row.get("ask"), 0.0),
            "info": row,
        }

    async def fetch_price_types(self, symbol):
        ticker = await self.fetch_ticker(symbol)
        info = ticker.get("info") or {}
        prices = {
            "LAST": to_float(ticker.get("last"), 0.0),
            "BEST_BID": to_float(ticker.get("bid"), 0.0),
            "BEST_ASK": to_float(ticker.get("ask"), 0.0),
        }
        if self.market_type != "spot":
            prices["MARK"] = to_float(info.get("mark_price") or info.get("markPrice"), 0.0)
            prices["INDEX"] = to_float(info.get("index_price") or info.get("indexPrice"), 0.0)
        return {key: value for key, value in prices.items() if value > 0}

    async def fetch_order_book(self, symbol, limit=5, params=None):
        native = self._native_symbol(symbol)
        if self.market_type == "spot":
            row = await self._call_read_with_retry(self._ensure_spot_api().list_order_book, native, limit=limit)
        else:
            row = await self._call_read_with_retry(
                self._ensure_futures_api().list_futures_order_book,
                self._settle(),
                native,
                limit=limit,
            )
        info = _obj_to_dict(row)
        bids = info.get("bids") or []
        asks = info.get("asks") or []
        return {
            "symbol": symbol,
            "bids": self._normalize_order_book_side(bids),
            "asks": self._normalize_order_book_side(asks),
            "timestamp": int(info.get("current") or info.get("update")) or None,
            "info": info,
        }

    async def fetch_funding_rate(self, symbol):
        native = self._native_symbol(symbol)
        row = await self._call_read_with_retry(self._ensure_futures_api().get_futures_contract, self._settle(), native)
        info = _obj_to_dict(row)
        return {"symbol": symbol, "fundingRate": to_float(info.get("funding_rate"), None), "info": info}

    async def fetch_open_interest(self, symbol):
        native = self._native_symbol(symbol)
        row = await self._call_read_with_retry(self._ensure_futures_api().get_futures_contract, self._settle(), native)
        info = _obj_to_dict(row)
        oi = to_float(info.get("position_size") or info.get("trade_size"), 0.0)
        return {"symbol": symbol, "openInterestAmount": oi, "openInterestValue": oi, "info": info}

    def _interval_to_native(self, timeframe):
        mapping = {
            "1m": "1m",
            "3m": "3m",
            "5m": "5m",
            "15m": "15m",
            "30m": "30m",
            "1h": "1h",
            "2h": "2h",
            "4h": "4h",
            "6h": "6h",
            "12h": "12h",
            "1d": "1d",
            "1w": "7d",
        }
        return mapping.get(str(timeframe or "").strip(), str(timeframe or "").strip())

    async def fetch_ohlcv(self, symbol, timeframe="1m", limit=100):
        native = self._native_symbol(symbol)
        if self.market_type == "spot":
            rows = await self._call_read_with_retry(
                self._ensure_spot_api().list_candlesticks,
                native,
                interval=self._interval_to_native(timeframe),
                limit=limit,
            )
        else:
            rows = await self._call_read_with_retry(
                self._ensure_futures_api().list_futures_candlesticks,
                self._settle(),
                native,
                interval=self._interval_to_native(timeframe),
                limit=limit,
            )
        parsed = []
        for row in rows or []:
            if self.market_type == "spot":
                if not isinstance(row, (list, tuple)) or len(row) < 6:
                    continue
                ts = (
                    int(float(row[0]) * 1000)
                    if to_float(row[0], 0.0) < 10_000_000_000
                    else int(float(row[0]))
                )
                parsed.append(
                    build_alert_volume_ohlcv_row(
                        "gateio",
                        "SPOT",
                        ts,
                        row[5],
                        row[3],
                        row[4],
                        row[2],
                        base_volume=row[6] if len(row) > 6 else None,
                        quote_volume=row[1],
                    )
                )
            else:
                row_info = _obj_to_dict(row)
                if not isinstance(row_info, dict):
                    continue
                ts_raw = row_info.get("t")
                open_price = row_info.get("o")
                high_price = row_info.get("h")
                low_price = row_info.get("l")
                close_price = row_info.get("c")
                contract_volume = row_info.get("v")
                quote_volume = row_info.get("sum")
                if None in (
                    ts_raw,
                    open_price,
                    high_price,
                    low_price,
                    close_price,
                    contract_volume,
                ):
                    continue
                ts = (
                    int(float(ts_raw) * 1000)
                    if to_float(ts_raw, 0.0) < 10_000_000_000
                    else int(float(ts_raw))
                )
                parsed.append(
                    build_alert_volume_ohlcv_row(
                        "gateio",
                        "FUTURES",
                        ts,
                        open_price,
                        high_price,
                        low_price,
                        close_price,
                        quote_volume=quote_volume,
                        contract_volume=contract_volume,
                    )
                )
        parsed.sort(key=lambda item: item[0])
        return parsed

    async def fetch_positions(self, symbols=None, params=None):
        if self.market_type == "spot":
            return []
        await self.load_markets()
        futures_api = self._ensure_futures_api()
        if symbols:
            contract = self._native_symbol(symbols[0])
            row = await self._call_with_retry(
                futures_api.get_position,
                self._settle(),
                contract,
                wrap_terminal_error=True,
                reset_clients_on_retry=True,
            )
            rows = [row] if row else []
        else:
            rows = await self._call_with_retry(
                futures_api.list_positions,
                self._settle(),
                holding="true",
                wrap_terminal_error=True,
                reset_clients_on_retry=True,
            )
        positions = []
        for row in rows or []:
            info = _obj_to_dict(row)
            size = to_float(info.get("size"), 0.0)
            if size == 0:
                continue
            market = self.market(info.get("contract"))
            positions.append(
                {
                    "symbol": market["symbol"],
                    "contracts": abs(size),
                    "side": "short" if size < 0 else "long",
                    "entryPrice": to_float(info.get("entry_price"), 0.0),
                    "info": info,
                }
            )
        return positions

    async def fetch_balance(self, asset=None):
        if self.market_type != "spot":
            return {"total": {}, "free": {}, "used": {}, "info": []}
        asset_text = str(asset or "").strip().upper()
        if asset_text:
            rows = await self._call_read_with_retry(
                self._ensure_spot_api().list_spot_accounts,
                currency=asset_text,
            )
        else:
            rows = await self._call_read_with_retry(self._ensure_spot_api().list_spot_accounts)
        balance = {"total": {}, "free": {}, "used": {}, "info": []}
        for row in rows or []:
            info = _obj_to_dict(row)
            asset = str(info.get("currency") or "").strip().upper()
            if not asset:
                continue
            free = to_float(info.get("available"), 0.0)
            used = to_float(info.get("locked"), 0.0)
            total = to_float(info.get("total") or free + used, free + used)
            balance["info"].append(info)
            balance[asset] = {"free": free, "used": used, "total": total}
            balance["total"][asset] = total
            balance["free"][asset] = free
            balance["used"][asset] = used
        return balance

    async def set_leverage(self, symbol, leverage):
        if self.market_type == "spot":
            raise Exception(fi18n('ui.backend.text.gateio_client_set_leverage_001'))

        await self.load_markets()
        _, leverage_text = self._normalize_positive_number_text(leverage, field_name=fi18n('ui.backend.text.binance_client_set_leverage_002'))
        futures_api = self._ensure_futures_api()
        try:
            return await self._call_with_retry(
                futures_api.update_contract_position_leverage,
                self._settle(),
                self._native_symbol(symbol),
                leverage_text,
                "cross",
                wrap_terminal_error=True,
                reset_clients_on_retry=True,
            )
        except Exception as exc:
            if self._is_nonfatal_leverage_message(exc):
                return {"symbol": self._native_symbol(symbol), "leverage": leverage_text, "noop": True}
            self._raise_if_transient(exc)
            raise

    def _signed_contract_size(self, side, amount):
        qty = int(round(to_float(amount, 0.0)))
        return qty if str(side or "").strip().lower() == "buy" else -qty

    def _normalize_order_book_side(self, rows):
        normalized_rows = []
        for row in rows or []:
            price = 0.0
            size = 0.0
            if isinstance(row, dict):
                price = to_float(row.get("p") or row.get("price"), 0.0)
                size = to_float(row.get("s") or row.get("size") or row.get("amount"), 0.0)
            elif isinstance(row, (list, tuple)) and len(row) >= 2:
                price = to_float(row[0], 0.0)
                size = to_float(row[1], 0.0)
            if price > 0:
                normalized_rows.append([price, size])
        return normalized_rows

    def _normalize_client_text(self, raw_value, default="t-apiv4"):
        text = str(raw_value or "").strip()
        if not text:
            return default
        normalized = re.sub(r"[^A-Za-z0-9_-]+", "-", text).strip("-_")
        if not normalized:
            return default
        if normalized.startswith("t-"):
            return normalized
        if normalized == "t":
            return default
        if normalized.startswith("t_"):
            normalized = normalized[2:]
        elif normalized.startswith("t") and len(normalized) > 1 and normalized[1] in {"-", "_"}:
            normalized = normalized[2:]
        return f"t-{normalized.lstrip('-_')}" if normalized else default

    def _resolve_futures_tif(self, type_lower, params):
        raw_post_only = params.get("postOnly")
        if isinstance(raw_post_only, bool):
            post_only_flag = raw_post_only
        else:
            post_only_flag = str(raw_post_only or "").strip().lower() in {"1", "true", "yes", "on"}
        tif_raw = str(
            params.get("timeInForce")
            or params.get("time_in_force")
            or params.get("timeInForceValue")
            or ""
        ).strip().lower()
        post_only = post_only_flag or tif_raw in {"po", "post_only", "postonly", "gtx", "poc"}
        if type_lower == "market":
            return "ioc"
        if post_only:
            return "poc"
        if tif_raw in {"ioc", "fok"}:
            return tif_raw
        return "gtc"

    def _resolve_spot_tif(self, type_lower, params):
        raw_post_only = params.get("postOnly")
        if isinstance(raw_post_only, bool):
            post_only_flag = raw_post_only
        else:
            post_only_flag = str(raw_post_only or "").strip().lower() in {"1", "true", "yes", "on"}
        tif_raw = str(
            params.get("timeInForce")
            or params.get("time_in_force")
            or params.get("timeInForceValue")
            or ""
        ).strip().lower()
        post_only = post_only_flag or tif_raw in {"po", "post_only", "postonly", "gtx", "poc"}
        if type_lower == "market":
            return "ioc"
        if post_only:
            return "poc"
        if tif_raw in {"ioc", "fok"}:
            return tif_raw
        return "gtc"

    def _default_trigger_expiration_seconds(self):
        return self.GATE_TRIGGER_EXPIRATION_DAY_SECONDS * self.GATE_TRIGGER_EXPIRATION_DEFAULT_DAYS

    async def create_order(self, symbol, type, side, amount, price=None, params=None):
        params = dict(params or {})
        native = self._native_symbol(symbol)
        side_lower = str(side or "").strip().lower()
        type_lower = str(type or "").strip().lower()
        gate_api = self._ensure_models()
        client_id = None if params.get("text") else "t-" + uuid4().hex[:24]
        client_text = client_id or self._normalize_client_text(params.get("text"))

        async def lookup():
            if self.market_type == "spot":
                raw = await self._call(self._ensure_spot_api().get_order, client_id, native)
            else:
                raw = await self._call(self._ensure_futures_api().get_futures_order, self._settle(), client_id)
            row = _obj_to_dict(raw)
            if row.get("text") == client_id and row.get("id"):
                return raw

        if self.market_type == "spot":
            order = gate_api.Order(
                currency_pair=native,
                type="market" if type_lower == "market" else "limit",
                account="spot",
                side=side_lower,
                amount=clean_decimal_str(amount),
                price=clean_decimal_str(price) if price is not None else None,
                time_in_force=self._resolve_spot_tif(type_lower, params),
                text=client_text,
            )
            response = await submit_with_lookup(
                lambda: self._call(self._ensure_spot_api().create_order, order),
                lookup, client_id, missing=lambda row: not row or not _obj_to_dict(row).get("id"),
            )
            info = _obj_to_dict(response)
            return self._map_spot_order(info, symbol=symbol)

        margin_mode = self.order_margin_mode(params)

        if any(key in params for key in ("trailingPercent", "trailingAmount")):
            price_type_map = {"0": 1, "1": 3, "2": 2}
            raw_price_type = str(params.get("price_type") or params.get("priceType") or "0")
            trail_order = {
                "contract": native,
                "amount": clean_decimal_str(self._signed_contract_size(side_lower, amount)),
                "activation_price": clean_decimal_str(params.get("triggerPrice") or price or "0"),
                "is_gte": side_lower == "sell",
                "price_type": price_type_map.get(raw_price_type, 1),
                "price_offset": (
                    f"{clean_decimal_str(params.get('trailingPercent'))}%"
                    if params.get("trailingPercent") is not None
                    else clean_decimal_str(params.get("trailingAmount"))
                ),
                "reduce_only": bool(params.get("reduceOnly")),
                "position_related": bool(params.get("reduceOnly")),
                "pos_margin_mode": margin_mode,
                "position_mode": "dual_plus",
                "text": client_text,
            }
            response = await self._call(self._ensure_futures_api().create_trail_order, self._settle(), trail_order)
            info = _obj_to_dict(response)
            if info.get("code") not in [None, 0, "0"]:
                raise Exception(f"Gate trailing order failed: {info.get('message') or info}")
            data = info.get("data") if isinstance(info.get("data"), dict) else {}
            return {"id": str(data.get("id") or info.get("id") or ""), "info": info}

        if any(key in params for key in ("stopPrice", "stopLossPrice", "takeProfitPrice", "rule", "price_type")):
            trigger_price = params.get("stopPrice") or params.get("stopLossPrice") or params.get("takeProfitPrice")
            raw_rule = params.get("rule")
            try:
                rule = int(raw_rule)
            except Exception:
                rule = 0
            if rule not in {1, 2}:
                raise Exception(fi18n('ui.backend.text.gateio_client_create_order_001'))
            price_type = int(params.get("price_type") or 0)
            initial = gate_api.FuturesInitialOrder(
                contract=native,
                size=self._signed_contract_size(side_lower, amount),
                price="0" if type_lower == "market" else clean_decimal_str(price),
                tif="ioc" if type_lower == "market" else str(params.get("timeInForce") or "gtc").lower(),
                reduce_only=bool(params.get("reduceOnly")),
                text=client_text,
            )
            trigger = gate_api.FuturesPriceTrigger(
                strategy_type=0,
                price_type=price_type,
                price=clean_decimal_str(trigger_price),
                rule=rule,
                expiration=self._default_trigger_expiration_seconds(),
            )
            req = gate_api.FuturesPriceTriggeredOrder(initial=initial, trigger=trigger, pos_margin_mode=margin_mode)
            response = await self._call(self._ensure_futures_api().create_price_triggered_order, self._settle(), req)
            info = _obj_to_dict(response)
            return {"id": str(info.get("id") or ""), "info": info}

        tif = self._resolve_futures_tif(type_lower, params)
        if type_lower == "market":
            price = 0
        order = gate_api.FuturesOrder(
            contract=native,
            size=clean_decimal_str(self._signed_contract_size(side_lower, amount)),
            price=clean_decimal_str(price or 0),
            tif=tif,
            reduce_only=bool(params.get("reduceOnly")),
            pos_margin_mode=margin_mode,
            text=client_text,
        )
        response = await submit_with_lookup(
            lambda: self._call(self._ensure_futures_api().create_futures_order, self._settle(), order),
            lookup, client_id, missing=lambda row: not row or not _obj_to_dict(row).get("id"),
        )
        info = _obj_to_dict(response)
        return self._map_futures_order(info, symbol=symbol)

    async def edit_order(self, id, symbol, type, side, amount, price, params=None):
        params = dict(params or {})
        self.order_margin_mode(params)
        await self.require_order_margin_mode(id, symbol)
        gate_api = self._ensure_models()
        client_text = self._normalize_client_text(params.get("text"))
        amend_text = self._normalize_client_text(params.get("amend_text"))
        amendment = gate_api.FuturesOrderAmendment(
            size=clean_decimal_str(self._signed_contract_size(side, amount)),
            price=clean_decimal_str(price),
            amend_text=amend_text,
            text=client_text,
        )
        response = await self._call(self._ensure_futures_api().amend_futures_order, self._settle(), str(id), amendment)
        info = _obj_to_dict(response)
        return {"id": str(info.get("id") or id), "info": info}

    async def cancel_order(self, order_id, symbol, params=None):
        params = dict(params or {})
        if self.market_type == "spot":
            return await self._call(self._ensure_spot_api().cancel_order, str(order_id), self._native_symbol(symbol))
        if params.get("trailing"):
            return await self._call(self._ensure_futures_api().stop_trail_order, self._settle(), {"id": int(order_id)})
        if params.get("trigger"):
            return await self._call(
                self._trigger_order_json, "cancel_price_triggered_order",
                self._settle(), str(order_id),
            )
        return await self._call(self._ensure_futures_api().cancel_futures_order, self._settle(), str(order_id))

    def _trigger_order_json(self, method_name, *args):
        # Gate 在非分仓模式返回空 pos_margin_mode；SDK 模型枚举拒绝该有效回报。
        # 保留 SDK 的签名、HTTP 错误处理，直接解析当前条件单响应，不修改任何状态字段。
        method = getattr(self._ensure_futures_api(), method_name)
        response = method(*args, _preload_content=False)
        try:
            return json.loads(response.read().decode("utf-8"))
        finally:
            response.close()
            response.release_conn()

    async def _fetch_trigger_order(self, order_id, symbol):
        response = await self._call_read_with_retry(
            self._trigger_order_json, "get_price_triggered_order",
            self._settle(), int(order_id),
        )
        info = _obj_to_dict(response)
        if str(info.get("id")) != str(order_id):
            raise ValueError(fi18n('ui.backend.text.gateio_client_fetch_trigger_or_trail_order_001', {'p0': str(order_id)}))
        raw_status = str(info.get("status") or "").strip().lower()
        finish_as = str(info.get("finish_as") or "").strip().lower()
        state = finish_as if raw_status == "finished" else raw_status
        child_id = str(info.get("trade_id") or "0")
        child_id = child_id if int(child_id) > 0 else None
        mapped = {
            "open": "open", "inactive": "open", "succeeded": "open",
            "cancelled": "canceled", "canceled": "canceled", "expired": "canceled",
            "failed": "rejected", "invalid": "rejected",
        }.get(state, "unknown")
        return {
            "id": str(order_id), "symbol": symbol, "status": mapped,
            "raw_status": (finish_as or raw_status).upper(),
            "filled": 0.0, "average": None, "child_order_id": child_id,
            "triggered": bool(child_id) or state == "succeeded", "info": info,
        }

    async def _fetch_trailing_order(self, order_id, symbol):
        response = await self._call_read_with_retry(
            self._ensure_futures_api().get_trail_order_detail, self._settle(), int(order_id),
        )
        detail = _obj_to_dict(response)
        data = detail.get("data") if isinstance(detail.get("data"), dict) else {}
        info = data.get("order") if isinstance(data.get("order"), dict) else {}
        if detail.get("code") != 0 or str(info.get("id")) != str(order_id):
            raise ValueError(fi18n('ui.backend.text.gateio_client_fetch_trigger_or_trail_order_001', {'p0': str(order_id)}))
        raw_status = str(info.get("status") or "").strip().lower()
        status_code = str(info.get("status_code") or "").strip().lower()
        child_id = str(info.get("suborder_id") or "0")
        child_id = child_id if int(child_id) > 0 else None
        if status_code in {"cancelled", "canceled", "expired"}:
            mapped = "canceled"
        elif status_code in {"failed", "rejected"}:
            mapped = "rejected"
        elif raw_status == "open" or child_id:
            mapped = "open"
        else:
            mapped = "unknown"
        return {
            "id": str(order_id), "symbol": symbol, "status": mapped,
            "raw_status": (status_code or raw_status).upper(),
            "filled": 0.0, "average": None, "child_order_id": child_id,
            "triggered": bool(child_id), "info": info,
        }

    async def fetch_order(self, order_id, symbol, params=None):
        params = dict(params or {})
        if self.market_type == "spot":
            row = await self._call_read_with_retry(
                self._ensure_spot_api().get_order,
                str(order_id),
                self._native_symbol(symbol),
            )
            order = self._map_spot_order(row, symbol=symbol)
            return await self._attach_order_execution_identity(order, symbol, order_id) if params.get("include_execution_identity", True) else order
        if params.get("trailing"):
            return await self._fetch_trailing_order(order_id, symbol)
        if params.get("trigger"):
            return await self._fetch_trigger_order(order_id, symbol)
        row = await self._call_read_with_retry(self._ensure_futures_api().get_futures_order, self._settle(), str(order_id))
        order = self._map_futures_order(row, symbol=symbol)
        return await self._attach_order_execution_identity(order, symbol, order_id) if params.get("include_execution_identity", True) else order
