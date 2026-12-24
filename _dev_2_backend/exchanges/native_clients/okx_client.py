from exchanges.order_errors import is_post_only_rejection
import importlib
from uuid import uuid4
from exchanges.order_recovery import submit_with_lookup
import math
import re
import socket
from exchanges.core.order_margin_mode import require_margin_mode
from main_app.frontend_i18n import frontend_i18n as fi18n

from .okx_account_assets import OKXAccountAssetsMixin
from .base import BaseNativeClient, build_unified_symbol, clean_decimal_str, split_symbol, to_float
from strategies.alert_volume_utils import build_alert_volume_ohlcv_row


_OKX_ORIGINAL_GETADDRINFO = socket.getaddrinfo
_OKX_IPV4_RESOLUTION_PATCHED = False


def _is_okx_host(host) -> bool:
    text = str(host or "").strip().lower()
    return text == "okx.com" or text.endswith(".okx.com")


def _ensure_okx_ipv4_resolution():
    global _OKX_IPV4_RESOLUTION_PATCHED
    if _OKX_IPV4_RESOLUTION_PATCHED:
        return

    def _okx_ipv4_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        resolved_family = family
        if _is_okx_host(host) and family in {0, socket.AF_UNSPEC, socket.AF_INET6}:
            resolved_family = socket.AF_INET
        return _OKX_ORIGINAL_GETADDRINFO(host, port, resolved_family, type, proto, flags)

    socket.getaddrinfo = _okx_ipv4_getaddrinfo
    _OKX_IPV4_RESOLUTION_PATCHED = True


class OKXRequestError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class OKXNativeClient(OKXAccountAssetsMixin, BaseNativeClient):
    def __init__(self, api_key="", api_secret="", passphrase="", market_type="swap", demo=False, margin_mode=None):
        super().__init__("okx", market_type=market_type)
        _ensure_okx_ipv4_resolution()
        self.api_key = str(api_key or "").strip()
        self.api_secret = str(api_secret or "").strip()
        self.passphrase = str(passphrase or "").strip()
        self.demo = bool(demo)
        self.margin_mode = margin_mode
        self._trade = None
        self._market = None
        self._public = None
        self._account = None

    def _sdk(self):
        trade_mod = importlib.import_module("okx.Trade")
        market_mod = importlib.import_module("okx.MarketData")
        public_mod = importlib.import_module("okx.PublicData")
        account_mod = importlib.import_module("okx.Account")
        return (
            trade_mod.TradeAPI,
            market_mod.MarketAPI,
            public_mod.PublicAPI,
            account_mod.AccountAPI,
        )

    def _flag(self):
        return "1" if self.demo else "0"

    def _ensure_trade(self):
        if self._trade is None:
            trade_cls, _, _, _ = self._sdk()
            self._trade = trade_cls(
                api_key=self.api_key or "-1",
                api_secret_key=self.api_secret or "-1",
                passphrase=self.passphrase or "-1",
                flag=self._flag(),
            )
            self._trade.use_server_time = True
            self._register_closer(self._trade)
        return self._trade

    def _ensure_market(self):
        if self._market is None:
            _, market_cls, _, _ = self._sdk()
            self._market = market_cls(flag=self._flag())
            self._register_closer(self._market)
        return self._market

    def _ensure_public(self):
        if self._public is None:
            _, _, public_cls, _ = self._sdk()
            self._public = public_cls(flag=self._flag())
            self._register_closer(self._public)
        return self._public

    def _ensure_account(self):
        if self._account is None:
            _, _, _, account_cls = self._sdk()
            self._account = account_cls(
                api_key=self.api_key or "-1",
                api_secret_key=self.api_secret or "-1",
                passphrase=self.passphrase or "-1",
                flag=self._flag(),
            )
            self._account.use_server_time = True
            self._register_closer(self._account)
        return self._account

    def _inst_type(self):
        return "SPOT" if self.market_type == "spot" else "SWAP"

    def _native_inst_id(self, symbol):
        raw = str(symbol or "").strip()
        market = self.markets.get(raw) or self.markets.get(raw.upper())
        if market:
            return market["id"]
        base, quote = split_symbol(symbol)
        if self.market_type == "spot":
            if base and quote:
                return f"{base}-{quote}"
            return raw.replace("/", "-").replace("_", "-").upper()
        if base and quote:
            return f"{base}-{quote}-SWAP"
        upper = raw.replace("/", "-").replace("_", "-").replace(":", "-").upper()
        if upper.endswith("-USDT"):
            return f"{upper}-SWAP"
        return upper

    def _native_index_inst_id(self, symbol):
        base, quote = split_symbol(symbol)
        if base and quote:
            return f"{base}-{quote}"
        raw = str(symbol or "").strip().replace("/", "-").replace("_", "-")
        if raw.upper().endswith("-SWAP"):
            raw = raw[:-5]
        return raw.upper()

    def _map_market(self, raw):
        raw = raw or {}
        native = str(raw.get("instId") or "").strip().upper()
        if not native:
            return None

        if self.market_type == "spot":
            base = str(raw.get("baseCcy") or "").strip().upper()
            quote = str(raw.get("quoteCcy") or "").strip().upper()
            symbol = build_unified_symbol(base, quote, "spot")
            contract_size = 1.0
        else:
            parts = native.split("-")
            if len(parts) < 2:
                return None
            base = parts[0].upper()
            quote = parts[1].upper()
            symbol = build_unified_symbol(base, quote, "swap")
            contract_size = to_float(raw.get("ctVal"), 0.0)
            if not math.isfinite(contract_size) or contract_size <= 0:
                return None

        return {
            "id": native,
            "symbol": symbol,
            "base": base,
            "quote": quote,
            "linear": self.market_type != "spot",
            "spot": self.market_type == "spot",
            "contractSize": contract_size,
            "precision": {
                "amount": str(raw.get("lotSz") or raw.get("minSz") or "0"),
                "price": str(raw.get("tickSz") or "0"),
            },
            "limits": {
                "amount": {"min": to_float(raw.get("minSz"), 0.0)},
                "cost": {"min": 0.0},
            },
            "info": raw,
        }

    async def load_markets(self):
        if self._markets_loaded:
            return self.markets
        public_api = self._ensure_public()
        response = await self._call(public_api.get_instruments, self._inst_type())
        if self.market_type != "spot":
            code = str(response.get("code", "")).strip()
            if code != "0":
                message = str(response.get("msg") or "").strip()
                raise OKXRequestError(code, f"{code} {message}".strip())
        for row in response.get("data") or []:
            market = self._map_market(row)
            if market:
                self._register_market(market)
        self._markets_loaded = True
        return self.markets

    def _interval_to_native(self, timeframe):
        mapping = {
            "1m": "1m",
            "3m": "3m",
            "5m": "5m",
            "15m": "15m",
            "30m": "30m",
            "1h": "1H",
            "2h": "2H",
            "4h": "4H",
            "6h": "6H",
            "12h": "12H",
            "1d": "1D",
            "1w": "1W",
            "1M": "1M",
        }
        return mapping.get(str(timeframe or "").strip(), str(timeframe or "").strip())

    def _map_order_status(self, raw_status):
        status = str(raw_status or "").strip().lower()
        if status in {"live", "open", "partially_filled"}:
            return "open"
        if status in {"filled"}:
            return "closed"
        if status in {"canceled", "cancelled"}:
            return "canceled"
        if status in {"rejected", "order_failed"}:
            return "rejected"
        return status or "unknown"

    def _normalize_order_tif(self, raw_value):
        tif = str(raw_value or "").strip().lower().replace("-", "_")
        if tif == "ioc":
            return "IOC"
        if tif == "fok":
            return "FOK"
        if tif in {"post_only", "postonly", "po", "gtx"}:
            return "PO"
        if tif in {"limit", "gtc"}:
            return "GTC"
        return str(raw_value or "").strip().upper() or None

    def _map_order(self, raw, symbol=None):
        raw = raw or {}
        mapped_symbol = symbol
        market = None
        base = ""
        quote = ""
        if mapped_symbol:
            try:
                market = self.market(mapped_symbol)
            except Exception:
                market = None
            if isinstance(market, dict):
                mapped_symbol = market.get("symbol") or mapped_symbol
                base = str(market.get("base") or "").strip().upper()
                quote = str(market.get("quote") or "").strip().upper()
        if not mapped_symbol:
            raw_symbol = str(raw.get("instId") or raw.get("symbol") or "").strip().upper()
            if raw_symbol:
                try:
                    market = self.market(raw_symbol)
                except Exception:
                    market = None
                if isinstance(market, dict):
                    mapped_symbol = market.get("symbol") or raw_symbol
                    base = str(market.get("base") or "").strip().upper()
                    quote = str(market.get("quote") or "").strip().upper()
                else:
                    base, quote = split_symbol(raw_symbol)
                    if base and quote:
                        mapped_symbol = build_unified_symbol(base, quote, self.market_type)
                    else:
                        mapped_symbol = raw_symbol
        raw_amount = to_float(raw.get("sz"), 0.0)
        raw_filled = to_float(raw.get("accFillSz"), 0.0)
        contract_size = 1.0
        if self.market_type != "spot":
            market = self.market(mapped_symbol or raw.get("instId"))
            contract_size = to_float(market.get("contractSize"), 0.0)
            if not math.isfinite(contract_size) or contract_size <= 0:
                raise ValueError(fi18n('ui.backend.text.market_get_market_info_006', {'p0': mapped_symbol}))
        if self.market_type == "spot":
            amount = raw_amount
            filled = raw_filled
        else:
            amount = raw_amount * contract_size
            filled = raw_filled * contract_size
        raw_status = raw.get("state") or raw.get("status")
        mapped_status = self._map_order_status(raw_status)
        time_in_force = self._normalize_order_tif(
            raw.get("timeInForce") or raw.get("ordType") or raw.get("advanceOrdType")
        )
        cancel_reason = None
        if mapped_status == "canceled" and time_in_force in {"IOC", "FOK"}:
            cancel_reason = time_in_force
        return {
            "id": str(raw.get("ordId") or raw.get("algoId") or raw.get("id") or ""),
            "symbol": mapped_symbol,
            "base": base,
            "quote": quote,
            "status": mapped_status,
            "raw_status": cancel_reason or str(raw_status or "").strip().upper(),
            "exchange_status": str(raw_status or "").strip().upper(),
            "time_in_force": time_in_force,
            "cancel_reason": cancel_reason,
            "price": to_float(raw.get("px"), 0.0),
            "average": to_float(raw.get("avgPx"), 0.0) or None,
            "amount": amount,
            "filled": filled,
            "remaining": max(amount - filled, 0.0) if amount > 0 else 0.0,
            "contract_size": contract_size,
            "contract_quantity": raw_amount,
            "contract_remaining": max(raw_amount - raw_filled, 0.0) if raw_amount > 0 else 0.0,
            "contract_filled": raw_filled,
            "amount_driver": raw_amount,
            "remaining_qty_driver": max(raw_amount - raw_filled, 0.0) if raw_amount > 0 else 0.0,
            "filled_qty_driver": raw_filled,
            "filled_qty_coin": filled,
            "side": str(raw.get("side") or "").strip().lower(),
            "posSide": str(raw.get("posSide") or "").strip().lower(),
            "reduceOnly": str(raw.get("reduceOnly") or "").lower() == "true",
            "info": raw,
        }

    async def fetch_ticker(self, symbol):
        market_api = self._ensure_market()
        response = await self._call(market_api.get_ticker, self._native_inst_id(symbol))
        row = (response.get("data") or [{}])[0]
        return {
            "symbol": symbol,
            "last": to_float(row.get("last"), 0.0),
            "bid": to_float(row.get("bidPx"), 0.0),
            "ask": to_float(row.get("askPx"), 0.0),
            "info": row,
        }

    async def fetch_mark_price(self, symbol):
        public_api = self._ensure_public()
        response = await self._call(
            public_api.get_mark_price,
            self._inst_type(),
            "",
            self._native_inst_id(symbol),
            "",
        )
        row = (response.get("data") or [{}])[0]
        return {
            "symbol": symbol,
            "markPrice": to_float(row.get("markPx"), 0.0),
            "info": row,
        }

    async def fetch_index_ticker(self, symbol):
        market_api = self._ensure_market()
        response = await self._call(
            market_api.get_index_tickers,
            "",
            self._native_index_inst_id(symbol),
        )
        row = (response.get("data") or [{}])[0]
        return {
            "symbol": symbol,
            "indexPrice": to_float(row.get("idxPx"), 0.0),
            "info": row,
        }

    async def fetch_price_types(self, symbol):
        ticker = await self.fetch_ticker(symbol)
        prices = {
            "LAST": to_float(ticker.get("last"), 0.0),
            "BEST_BID": to_float(ticker.get("bid"), 0.0),
            "BEST_ASK": to_float(ticker.get("ask"), 0.0),
        }
        ticker_info = ticker.get("info") or {}
        index_price = to_float(ticker_info.get("idxPx"), 0.0)
        if index_price <= 0:
            try:
                index_row = await self.fetch_index_ticker(symbol)
                index_price = to_float(index_row.get("indexPrice"), 0.0)
            except Exception:
                index_price = 0.0
        if index_price > 0:
            prices["INDEX"] = index_price

        if self.market_type != "spot":
            mark_price = to_float(ticker_info.get("markPx"), 0.0)
            if mark_price <= 0:
                try:
                    mark_row = await self.fetch_mark_price(symbol)
                    mark_price = to_float(mark_row.get("markPrice"), 0.0)
                except Exception:
                    mark_price = 0.0
            if mark_price > 0:
                prices["MARK"] = mark_price

        return prices

    async def fetch_order_book(self, symbol, limit=5, params=None):
        market_api = self._ensure_market()
        response = await self._call(market_api.get_orderbook, self._native_inst_id(symbol), str(limit or 5))
        row = (response.get("data") or [{}])[0]
        return {
            "symbol": symbol,
            "bids": [[to_float(px), to_float(sz)] for px, sz, *_ in row.get("bids") or []],
            "asks": [[to_float(px), to_float(sz)] for px, sz, *_ in row.get("asks") or []],
            "timestamp": int(row.get("ts") or 0) or None,
            "info": row,
        }

    async def fetch_funding_rate(self, symbol):
        public_api = self._ensure_public()
        response = await self._call(public_api.get_funding_rate, self._native_inst_id(symbol))
        row = (response.get("data") or [{}])[0]
        return {
            "symbol": symbol,
            "fundingRate": to_float(row.get("fundingRate"), None),
            "info": row,
        }

    async def fetch_open_interest(self, symbol):
        public_api = self._ensure_public()
        response = await self._call(
            public_api.get_open_interest,
            self._inst_type(),
            "",
            self._native_inst_id(symbol),
        )
        row = (response.get("data") or [{}])[0]
        return {
            "symbol": symbol,
            "openInterestAmount": to_float(row.get("oiCcy") or row.get("oi"), 0.0),
            "openInterestValue": to_float(row.get("oiUsd") or row.get("oi"), 0.0),
            "info": row,
        }

    async def fetch_ohlcv(self, symbol, timeframe="1m", limit=100):
        market_api = self._ensure_market()
        response = await self._call(
            market_api.get_candlesticks,
            self._native_inst_id(symbol),
            "",
            "",
            self._interval_to_native(timeframe),
            str(limit or 100),
        )
        rows = response.get("data") or []
        parsed = []
        for row in rows:
            if len(row) < 8:
                continue
            parsed.append(
                build_alert_volume_ohlcv_row(
                    "okx",
                    "SPOT" if self.market_type == "spot" else "FUTURES",
                    row[0],
                    row[1],
                    row[2],
                    row[3],
                    row[4],
                    base_volume=row[5] if self.market_type == "spot" else row[6],
                    quote_volume=row[7],
                    contract_volume=None if self.market_type == "spot" else row[5],
                )
            )
        parsed.sort(key=lambda item: item[0])
        return parsed

    async def fetch_positions(self, symbols=None, params=None):
        if self.market_type == "spot":
            return []
        await self.load_markets()
        account_api = self._ensure_account()
        inst_id = self._native_inst_id(symbols[0]) if symbols else ""
        response = await self._call(account_api.get_positions, self._inst_type(), inst_id, "")
        rows = response.get("data") or []
        positions = []
        for row in rows:
            pos = to_float(row.get("pos"), 0.0)
            if pos == 0:
                continue
            side = str(row.get("posSide") or "").strip().lower()
            if side not in {"long", "short"}:
                side = "long" if pos > 0 else "short"
            market = self.market(row.get("instId"))
            positions.append(
                {
                    "symbol": market["symbol"],
                    "contracts": abs(pos),
                    "side": side,
                    "entryPrice": to_float(row.get("avgPx"), 0.0),
                    "info": row,
                }
            )
        return positions

    async def fetch_balance(self, asset=None):
        account_api = self._ensure_account()
        response = await self._call(account_api.get_account_balance, str(asset or "").strip().upper())
        response = self._ensure_okx_response_success(response, fi18n('ui.backend.text.okx_client_fetch_balance_001'))
        rows = response.get("data") or []
        balance = {"total": {}, "free": {}, "used": {}, "info": rows}
        for account in rows:
            for detail in account.get("details") or []:
                asset = str(detail.get("ccy") or "").strip().upper()
                if not asset:
                    continue
                free = to_float(detail.get("availBal") or detail.get("available"), 0.0)
                total = to_float(detail.get("cashBal") or detail.get("eq") or free, free)
                used = max(total - free, 0.0)
                balance[asset] = {"free": free, "used": used, "total": total}
                balance["total"][asset] = total
                balance["free"][asset] = free
                balance["used"][asset] = used
        return balance

    async def set_leverage(self, symbol, leverage):
        if self.market_type == "spot":
            raise Exception(fi18n('ui.backend.text.okx_client_set_leverage_001'))

        await self.load_markets()
        _, leverage_text = self._normalize_positive_number_text(leverage, field_name=fi18n('ui.backend.text.binance_client_set_leverage_002'))
        mode = require_margin_mode(self.margin_mode)
        sides = ("long", "short") if mode == "isolated" else (None,)
        for side in sides:
            params = {"lever": leverage_text, "mgnMode": mode, "instId": self._native_inst_id(symbol)}
            if side is not None:
                params["posSide"] = side
            response = await self._call(self._ensure_account().set_leverage, **params)
            try:
                self._unwrap_okx_result(response, fi18n('ui.backend.text.okx_client_set_leverage_002'))
            except Exception as exc:
                if not self._is_nonfatal_leverage_message(exc):
                    raise
        return response

    def _resolve_algo_ord_type(self, order_type, params):
        params = params or {}
        param_ord_type = str(params.get("ordType") or "").strip().lower()
        fallback_ord_type = str(order_type or "").strip().lower()
        if param_ord_type in {
            "trigger",
            "conditional",
            "move_order_stop",
            "chase",
            "iceberg",
            "twap",
            "oco",
        }:
            return param_ord_type

        if fallback_ord_type in {
            "trigger",
            "conditional",
            "move_order_stop",
            "chase",
            "iceberg",
            "twap",
            "oco",
        }:
            return fallback_ord_type

        if any(params.get(key) not in [None, ""] for key in ("tpTriggerPx", "tpOrdPx", "slTriggerPx", "slOrdPx")):
            return "conditional"

        if any(params.get(key) not in [None, ""] for key in ("callbackRatio", "callbackSpread", "activePx")):
            return "move_order_stop"

        if params.get("triggerPrice") is not None or params.get("triggerPx") is not None:
            return "trigger"

        return param_ord_type or fallback_ord_type

    def _is_algo_order(self, order_type, params):
        ord_type = self._resolve_algo_ord_type(order_type, params)
        return bool(
            params.get("triggerPrice") is not None
            or params.get("triggerPx") is not None
            or any(params.get(key) not in [None, ""] for key in ("tpTriggerPx", "tpOrdPx", "slTriggerPx", "slOrdPx"))
            or ord_type in {"trigger", "move_order_stop", "chase", "conditional", "iceberg", "twap", "oco"}
            or params.get("callbackRatio") is not None
            or params.get("callbackSpread") is not None
        )

    def _as_bool(self, value):
        if isinstance(value, bool):
            return value
        return str(value or "").strip().lower() in {"1", "true", "yes", "on"}

    def _pop_client_order_id(self, params, algo=False):
        preferred_key = "algoClOrdId" if algo else "clOrdId"
        fallback_keys = [preferred_key, "clOrdId", "clientOrderId"] if algo else [preferred_key, "clientOrderId"]
        for key in fallback_keys:
            value = params.pop(key, None)
            if value not in [None, ""]:
                return str(value)
        return ""

    async def _submit_algo_order(self, trade_api, payload):
        raw_request = getattr(trade_api, "_request_with_params", None)
        if callable(raw_request):
            return await self._call(raw_request, "POST", "/api/v5/trade/order-algo", payload)
        return await self._call(trade_api.place_algo_order, **payload)

    def translate_okx_error_msg(self, detail_code, detail_msg):
        msg = str(detail_msg or "").strip()
        if not msg:
            return msg

        buy_limit_match = re.search(
            r"the highest price limit for the buy leg is\s+([0-9][0-9,]*(?:\.[0-9]+)?)\.?$",
            msg,
            re.IGNORECASE,
        )
        if buy_limit_match:
            limit_price = buy_limit_match.group(1)
            return fi18n('ui.backend.text.okx_client_translate_okx_error_msg_001', {'p0': str(limit_price)})

        sell_limit_match = re.search(
            r"the lowest price limit for the sell leg is\s+([0-9][0-9,]*(?:\.[0-9]+)?)\.?$",
            msg,
            re.IGNORECASE,
        )
        if sell_limit_match:
            limit_price = sell_limit_match.group(1)
            return fi18n('ui.backend.text.okx_client_translate_okx_error_msg_002', {'p0': str(limit_price)})

        lower = msg.lower()
        if "order price is not within the price limit" in lower:
            buy_cap_match = re.search(r"max buy price[:\s]+([0-9][0-9,]*(?:\.[0-9]+)?)", msg, re.IGNORECASE)
            sell_floor_match = re.search(r"min sell price[:\s]+([0-9][0-9,]*(?:\.[0-9]+)?)", msg, re.IGNORECASE)
            parts = []
            if buy_cap_match:
                parts.append(fi18n('ui.backend.text.okx_client_translate_okx_error_msg_003', {'p0': str(buy_cap_match.group(1))}))
            if sell_floor_match:
                parts.append(fi18n('ui.backend.text.okx_client_translate_okx_error_msg_004', {'p0': str(sell_floor_match.group(1))}))
            if parts:
                return fi18n('ui.backend.text.okx_client_translate_okx_error_msg_006', {'p0': str(fi18n('ui.backend.text.okx_client_translate_okx_error_msg_005').join(parts))})
            return fi18n('ui.backend.text.okx_client_translate_okx_error_msg_007')

        return msg

    def _unwrap_okx_result(self, response, action_label, id_keys=None, missing_id_label="ordId"):
        if not isinstance(response, dict):
            raise Exception(fi18n('ui.backend.text.okx_account_assets_ensure_okx_response_success_001', {'p0': str(action_label), 'p1': str(response)}))

        top_code = str(response.get("code") or "").strip()
        data = response.get("data") or []
        first = data[0] if data else {}
        detail_code = str(first.get("sCode") or "").strip()

        if top_code != "0" or (detail_code and detail_code != "0"):
            err_code = detail_code if detail_code and detail_code != "0" else top_code or "UNKNOWN"
            detail_msg = self.translate_okx_error_msg(err_code, first.get("sMsg") or response.get("msg") or response)
            raise OKXRequestError(
                err_code,
                fi18n('ui.backend.text.okx_account_assets_ensure_okx_response_success_002', {
                    'p0': str(action_label), 'p1': err_code, 'p2': str(detail_msg),
                }),
            )

        if not id_keys:
            return first, ""

        resolved_id = ""
        for key in id_keys:
            value = first.get(key)
            if value not in [None, ""]:
                resolved_id = str(value)
                break
        if not resolved_id:
            raise Exception(fi18n('ui.backend.text.okx_account_assets_ensure_okx_response_success_003', {'p0': str(action_label), 'p1': str(missing_id_label), 'p2': str(response)}))
        return first, resolved_id


    async def create_order(self, symbol, type, side, amount, price=None, params=None):
        trade_api = self._ensure_trade()
        params = dict(params or {})
        inst_id = self._native_inst_id(symbol)
        side_lower = str(side or "").strip().lower()
        amount_text = clean_decimal_str(amount)
        td_mode = "cash" if self.market_type == "spot" else require_margin_mode(self.margin_mode)
        if "tdMode" in params:
            requested_mode = params.pop("tdMode")
            if requested_mode != td_mode:
                raise ValueError(fi18n("ui.app.text.okx_margin_mode_mismatch"))
        if self._is_algo_order(type, params):
            ord_type = self._resolve_algo_ord_type(type, params)
            params.pop("ordType", None)
            algo_cl_ord_id = self._pop_client_order_id(params, algo=True)
            params.pop("postOnly", None)
            order_px_default = "-1" if ord_type == "trigger" else ""
            order_px = clean_decimal_str(price, order_px_default) if price is not None else order_px_default
            payload = {
                "instId": inst_id,
                "tdMode": td_mode,
                "side": side_lower,
                "ordType": ord_type,
                "sz": amount_text,
                "ccy": params.pop("ccy", ""),
                "posSide": params.pop("posSide", ""),
                "reduceOnly": params.pop("reduceOnly", ""),
                "tgtCcy": params.pop("tgtCcy", ""),
                "tradeQuoteCcy": params.pop("tradeQuoteCcy", None),
                "tpTriggerPx": clean_decimal_str(params.pop("tpTriggerPx", None), ""),
                "tpOrdPx": clean_decimal_str(params.pop("tpOrdPx", None), ""),
                "slTriggerPx": clean_decimal_str(params.pop("slTriggerPx", None), ""),
                "slOrdPx": clean_decimal_str(params.pop("slOrdPx", None), ""),
                "triggerPx": clean_decimal_str(params.pop("triggerPrice", params.pop("triggerPx", None))),
                "orderPx": order_px,
                "advanceOrdType": params.pop("advanceOrdType", ""),
                "tpTriggerPxType": params.pop("tpTriggerPxType", ""),
                "slTriggerPxType": params.pop("slTriggerPxType", ""),
                "triggerPxType": params.pop("triggerPxType", ""),
                "callbackRatio": clean_decimal_str(params.pop("callbackRatio", None), ""),
                "callbackSpread": clean_decimal_str(params.pop("callbackSpread", None), ""),
                "activePx": clean_decimal_str(params.pop("activePx", None), ""),
                "chaseType": params.pop("chaseType", ""),
                "chaseVal": clean_decimal_str(params.pop("chaseVal", None), ""),
                "maxChaseType": params.pop("maxChaseType", ""),
                "maxChaseVal": clean_decimal_str(params.pop("maxChaseVal", None), ""),
                "algoClOrdId": algo_cl_ord_id,
            }
            for key, value in list(payload.items()):
                if value in [None, ""]:
                    payload[key] = ""
            for key, value in params.items():
                if value is not None:
                    payload[key] = value
            response = await self._submit_algo_order(trade_api, payload)
            from strategies.order_submission import record_order_response
            record_order_response(response)
            row, order_id = self._unwrap_okx_result(
                response,
                fi18n('ui.backend.text.okx_client_create_order_001'),
                id_keys=["algoId", "ordId"],
                missing_id_label="algoId",
            )
            return {"id": str(order_id), "algoId": str(order_id), "info": response}

        post_only = self._as_bool(params.pop("postOnly", False))
        tif_raw = str(params.pop("timeInForce", params.pop("time_in_force", "")) or "").strip().upper()
        cl_ord_id = self._pop_client_order_id(params, algo=False)

        ord_type = str(params.pop("ordType", "") or "").strip().lower()
        if post_only:
            ord_type = "post_only"
        elif ord_type not in {"post_only", "ioc", "fok"}:
            if tif_raw in {"PO", "POST_ONLY", "POSTONLY", "GTX"}:
                ord_type = "post_only"
            elif tif_raw == "IOC":
                ord_type = "ioc"
            elif tif_raw == "FOK":
                ord_type = "fok"
            else:
                ord_type = "market" if str(type or "").strip().lower() == "market" else "limit"
        payload = {
            "instId": inst_id,
            "tdMode": td_mode,
            "side": side_lower,
            "ordType": ord_type,
            "sz": amount_text,
            "ccy": params.pop("ccy", ""),
            "clOrdId": cl_ord_id,
            "posSide": params.pop("posSide", ""),
            "px": clean_decimal_str(price) if price is not None else "",
            "reduceOnly": params.pop("reduceOnly", ""),
            "tgtCcy": params.pop("tgtCcy", ""),
            "tradeQuoteCcy": params.pop("tradeQuoteCcy", None),
            "pxAmendType": params.pop("pxAmendType", None),
        }
        for key, value in params.items():
            if value is not None:
                payload[key] = value
        client_id = None
        if not payload.get("clOrdId"):
            client_id = payload["clOrdId"] = uuid4().hex

        async def lookup():
            result = await self._call(trade_api.get_order, inst_id, "", client_id)
            for row in result.get("data") or []:
                if row.get("clOrdId") == client_id and row.get("ordId"):
                    return {**result, "data": [row]}

        response = await submit_with_lookup(
            lambda: self._call(trade_api.place_order, **payload), lookup, client_id,
            missing=lambda result: not result or (
                str(result.get("code")) == "0"
                and (not result.get("data") or (
                    str(result["data"][0].get("sCode") or "0") == "0"
                    and not result["data"][0].get("ordId")
                ))
            ),
        )
        from strategies.order_submission import record_order_response
        record_order_response(response)
        if isinstance(response, dict):
            data = response.get("data") or []
            first = data[0] if data else {}
            detail_code = str(first.get("sCode") or "").strip()
            detail_msg = str(first.get("sMsg") or response.get("msg") or response).strip()
            if ord_type == "post_only" and is_post_only_rejection(
                detail_msg, context="okx_price_limit", code=detail_code,
            ):
                raise Exception(
                    fi18n('ui.backend.text.okx_client_create_order_002')
                )
        row, order_id = self._unwrap_okx_result(
            response,
            fi18n('ui.backend.text.okx_client_create_order_003'),
            id_keys=["ordId"],
            missing_id_label="ordId",
        )
        return {"id": str(order_id), "info": response}

    async def edit_order(self, id, symbol, type, side, amount, price, params=None):
        trade_api = self._ensure_trade()
        params = dict(params or {})
        response = await self._call(
            trade_api.amend_order,
            instId=self._native_inst_id(symbol),
            ordId=str(id),
            newSz=clean_decimal_str(amount),
            newPx=clean_decimal_str(price),
            cxlOnFail=params.pop("cxlOnFail", ""),
            reqId=params.pop("reqId", ""),
            pxAmendType=params.pop("pxAmendType", None),
        )
        row, _ = self._unwrap_okx_result(response, fi18n('ui.backend.text.okx_client_edit_order_001'))
        return {"id": str(row.get("ordId") or id), "info": response}

    async def cancel_order(self, order_id, symbol, params=None):
        trade_api = self._ensure_trade()
        response = await self._call(
            trade_api.cancel_order,
            self._native_inst_id(symbol),
            str(order_id),
            "",
        )
        self._unwrap_okx_result(response, fi18n('ui.backend.text.cancel_remaining'))
        return response

    async def fetch_order(self, order_id, symbol, params=None):
        await self.load_markets()
        trade_api = self._ensure_trade()
        response = await self._call(
            trade_api.get_order,
            self._native_inst_id(symbol),
            str(order_id),
            "",
        )
        rows = response.get("data") or []
        if rows:
            return self._map_order(rows[0], symbol=symbol)
        return {
            "id": str(order_id),
            "symbol": symbol,
            "status": "unknown",
            "filled": 0.0,
            "average": None,
            "price": 0.0,
            "info": {},
        }

    async def fetch_open_orders(self, symbol=None, params=None):
        await self.load_markets()
        trade_api = self._ensure_trade()
        inst_id = self._native_inst_id(symbol) if symbol else ""
        response = await self._call(
            trade_api.get_order_list,
            instType=self._inst_type(),
            instId=inst_id,
            ordType="",
            state="",
            after="",
            before="",
            limit="100",
            instFamily="",
        )
        rows = response.get("data") or []
        orders = []
        for row in rows or []:
            orders.append(self._map_order(row, symbol=symbol))
        return orders

    async def fetch_chase_child_orders(self, symbol, algo_id, begin, end):
        if not str(begin or "").isdigit() or not str(end or "").isdigit() or int(begin) > int(end):
            return None
        trade_api = self._ensure_trade()
        market_params = {"instType": self._inst_type(), "instId": self._native_inst_id(symbol), "limit": "100"}

        async def collect_orders(request, **params):
            matched = {}
            after = ""
            cursors = set()
            while True:
                response = await self._call(request, **market_params, after=after, **params)
                if str(response.get("code")) != "0" or not isinstance(response.get("data"), list):
                    return None
                rows = response["data"]
                for row in rows:
                    if str(row.get("algoId") or "") == str(algo_id) and row.get("ordId"):
                        matched[str(row["ordId"])] = self._map_order(row, symbol=symbol)
                if len(rows) < 100:
                    return matched
                after = str(rows[-1].get("ordId") or "")
                if not after or after in cursors:
                    return None
                cursors.add(after)

        pending = await collect_orders(trade_api.get_order_list)
        if pending is None:
            return None
        history = await collect_orders(trade_api.get_orders_history, begin=str(begin), end=str(end))
        if history is None:
            return None
        return {**history, **pending}

    async def privatePostTradeCancelAlgos(self, payload):
        trade_api = self._ensure_trade()
        return await self._call(trade_api.cancel_algo_order, payload)

    async def privateGetTradeOrderAlgo(self, params):
        trade_api = self._ensure_trade()
        return await self._call(
            trade_api.get_algo_order_details,
            str((params or {}).get("algoId") or ""),
            str((params or {}).get("algoClOrdId") or ""),
        )

    async def privateGetTradeOrdersAlgoPending(self, params):
        trade_api = self._ensure_trade()
        params = params or {}
        return await self._call(
            trade_api.order_algos_list,
            str(params.get("ordType") or ""),
            str(params.get("algoId") or ""),
            str(params.get("instType") or self._inst_type()),
            str(params.get("instId") or ""),
            str(params.get("after") or ""),
            str(params.get("before") or ""),
            str(params.get("limit") or ""),
        )

    async def privateGetTradeOrdersAlgoHistory(self, params):
        trade_api = self._ensure_trade()
        params = params or {}
        return await self._call(
            trade_api.order_algos_history,
            str(params.get("ordType") or ""),
            str(params.get("state") or ""),
            str(params.get("algoId") or ""),
            str(params.get("instType") or self._inst_type()),
            str(params.get("instId") or ""),
            str(params.get("after") or ""),
            str(params.get("before") or ""),
            str(params.get("limit") or ""),
        )

    async def privateGetTradeFills(self, params):
        trade_api = self._ensure_trade()
        params = params or {}
        return await self._call(
            trade_api.get_fills,
            str(params.get("instType") or self._inst_type()),
            str(params.get("uly") or ""),
            str(params.get("instId") or ""),
            str(params.get("ordId") or ""),
            str(params.get("after") or ""),
            str(params.get("before") or ""),
            str(params.get("limit") or ""),
            str(params.get("instFamily") or ""),
            str(params.get("begin") or ""),
            str(params.get("end") or ""),
        )

    async def privatePostTradeOrderAlgo(self, payload):
        trade_api = self._ensure_trade()
        request = dict(payload or {})
        if self.market_type != "spot" and request.get("tdMode") != require_margin_mode(self.margin_mode):
            raise ValueError(fi18n("ui.app.text.okx_margin_mode_mismatch"))
        return await self._submit_algo_order(trade_api, request)
