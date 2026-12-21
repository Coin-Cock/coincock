
from main_app.frontend_i18n import frontend_i18n as fi18n
import asyncio
import importlib
from uuid import uuid4
from exchanges.order_recovery import submit_with_lookup
import json
import sys
import types
from decimal import Decimal
from pathlib import Path

import requests

from exchanges.core import extract_execution_identity
from .bitget_account_assets import BitgetAccountAssetsMixin
from .base import BaseNativeClient, build_unified_symbol, clean_decimal_str, precision_to_step, split_symbol, to_float
from strategies.alert_volume_utils import build_alert_volume_ohlcv_row


BITGET_VENDOR_SDK_ROOT = Path(__file__).resolve().parents[2] / "vendor" / "bitget_official_python_sdk"


def _ensure_bitget_vendor_sdk_path():
    sdk_root = str(BITGET_VENDOR_SDK_ROOT)
    if BITGET_VENDOR_SDK_ROOT.exists() and sdk_root not in sys.path:
        sys.path.insert(0, sdk_root)


class BitgetNativeClient(BitgetAccountAssetsMixin, BaseNativeClient):
    def __init__(
        self,
        api_key="",
        api_secret="",
        passphrase="",
        market_type="swap",
        demo=False,
        use_server_time=False,
    ):
        super().__init__("bitget", market_type=market_type)
        self.api_key = str(api_key or "").strip()
        self.api_secret = str(api_secret or "").strip()
        self.passphrase = str(passphrase or "").strip()
        self.demo = bool(demo)
        self.use_server_time = bool(use_server_time)
        self._market_api = None
        self._order_api = None
        self._account_api = None
        self._raw_client = None

    def _unwrap_bitget_response(self, payload, request_label=""):
        if not isinstance(payload, dict):
            return payload

        raw_code = payload.get("code")
        if raw_code in [None, ""]:
            return payload

        code = str(raw_code).strip()
        if code in {"0", "00000"}:
            return payload

        msg = self._humanize_bitget_error(code, payload.get("msg") or payload.get("message") or payload)
        label = str(request_label or "Bitget API").strip()
        raise Exception(fi18n('ui.backend.text.bitget_client_unwrap_bitget_response_001', {'p0': str(label), 'p1': str(code), 'p2': str(msg)}))

    def _humanize_bitget_error(self, code, raw_message):
        code_text = str(code or "").strip()
        message = str(raw_message or "").strip()
        if code_text == "400172":
            return fi18n('ui.backend.text.bitget_client_humanize_bitget_error_001')
        return message

    def _sdk_support(self):
        _ensure_bitget_vendor_sdk_path()
        client_mod = importlib.import_module("bitget.client")
        consts_mod = importlib.import_module("bitget.consts")
        utils_mod = importlib.import_module("bitget.utils")
        exceptions_mod = importlib.import_module("bitget.exceptions")
        return client_mod, consts_mod, utils_mod, exceptions_mod

    def _sdk_modules(self):
        _ensure_bitget_vendor_sdk_path()
        prefix = "spot" if self.market_type == "spot" else "mix"
        market_mod = importlib.import_module(f"bitget.v2.{prefix}.market_api")
        order_mod = importlib.import_module(f"bitget.v2.{prefix}.order_api")
        account_mod = importlib.import_module(f"bitget.v2.{prefix}.account_api")
        return market_mod, order_mod, account_mod

    def _patch_client(self, client):
        _, consts_mod, utils_mod, exceptions_mod = self._sdk_support()
        demo = self.demo

        def _get_timestamp(this):
            response = requests.get(
                consts_mod.API_URL + "/api/v2/public/time",
                timeout=10,
            )
            response.raise_for_status()
            payload = response.json() or {}
            data = payload.get("data") or {}
            return (
                data.get("serverTime")
                or payload.get("timestamp")
                or payload.get("requestTime")
                or utils_mod.get_timestamp()
            )

        def _request(this, method, request_path, params, cursor=False):
            params = params or {}
            if method == consts_mod.GET:
                request_path = request_path + utils_mod.parse_params_to_str(params)

            url = consts_mod.API_URL + request_path
            timestamp = utils_mod.get_timestamp()
            if getattr(this, "use_server_time", False):
                timestamp = this._get_timestamp()

            body = json.dumps(params) if method == consts_mod.POST else ""
            sign = utils_mod.sign(utils_mod.pre_hash(timestamp, method, request_path, str(body)), this.API_SECRET_KEY)
            if consts_mod.SIGN_TYPE == consts_mod.RSA:
                sign = utils_mod.signByRSA(
                    utils_mod.pre_hash(timestamp, method, request_path, str(body)),
                    this.API_SECRET_KEY,
                )
            header = utils_mod.get_header(this.API_KEY, sign, timestamp, this.PASSPHRASE)
            if demo:
                header["paptrading"] = "1"

            if method == consts_mod.GET:
                response = requests.get(url, headers=header, timeout=20)
            elif method == consts_mod.POST:
                response = requests.post(url, data=body, headers=header, timeout=20)
            elif method == consts_mod.DELETE:
                response = requests.delete(url, headers=header, timeout=20)
            else:
                raise Exception(f"Bitget Unsupported HTTP Method: {method}")

            if not str(response.status_code).startswith("2"):
                raise exceptions_mod.BitgetAPIException(response)

            try:
                if cursor:
                    res_header = response.headers
                    page = {}
                    for key_a, key_b in (("before", "OK-BEFORE"), ("after", "OK-AFTER")):
                        if key_b in res_header:
                            page[key_a] = res_header[key_b]
                    payload = response.json()
                    return self._unwrap_bitget_response(payload, f"Bitget API {request_path}"), page
                payload = response.json()
                if method == consts_mod.POST and request_path in {
                    '/api/v2/mix/order/place-order', '/api/v2/mix/order/place-plan-order',
                    '/api/v2/spot/trade/place-order', '/api/v2/spot/trade/place-plan-order',
                }:
                    from strategies.order_submission import record_order_response
                    record_order_response(payload)
                return self._unwrap_bitget_response(payload, f"Bitget API {request_path}")
            except ValueError as exc:
                raise exceptions_mod.BitgetRequestException(f"Invalid Response: {response.text}") from exc

        client._request = types.MethodType(_request, client)
        client._get_timestamp = types.MethodType(_get_timestamp, client)
        return client

    def _new_client(self, cls):
        obj = cls(
            self.api_key or "",
            self.api_secret or "",
            self.passphrase or "",
            use_server_time=self.use_server_time,
            first=False,
        )
        return self._patch_client(obj)

    def _ensure_market_api(self):
        if self._market_api is None:
            market_mod, _, _ = self._sdk_modules()
            self._market_api = self._new_client(market_mod.MarketApi)
        return self._market_api

    def _ensure_order_api(self):
        if self._order_api is None:
            _, order_mod, _ = self._sdk_modules()
            self._order_api = self._new_client(order_mod.OrderApi)
        return self._order_api

    def _ensure_account_api(self):
        if self._account_api is None:
            _, _, account_mod = self._sdk_modules()
            self._account_api = self._new_client(account_mod.AccountApi)
        return self._account_api

    def _ensure_raw_client(self):
        if self._raw_client is None:
            client_mod, _, _, _ = self._sdk_support()
            self._raw_client = self._new_client(client_mod.Client)
        return self._raw_client

    def _public_get(self, path, params=None):
        headers = {"paptrading": "1"} if self.demo else {}
        response = requests.get("https://api.bitget.com" + path, params=params or {}, headers=headers, timeout=20)
        response.raise_for_status()
        payload = response.json()
        return self._unwrap_bitget_response(payload, f"Bitget API {path}")

    def _product_type(self):
        return "USDT-FUTURES"

    def _margin_coin(self):
        return "USDT"

    def _clean_symbol_key(self, value):
        return str(value or "").strip().upper().replace("/", "").replace("_", "").replace(":", "")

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
        for value in (symbol,):
            if str(value or "").strip():
                raw_candidates.append(str(value).strip())

        if base and quote:
            base_text = str(base).strip().upper()
            quote_text = str(quote).strip().upper()
            raw_candidates.extend(
                [
                    f"{base_text}{quote_text}",
                    build_unified_symbol(base_text, quote_text, "swap"),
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
            for candidate in cleaned_candidates:
                if candidate in {market_id_key, market_symbol_key}:
                    return market
                if self.demo and (
                    market_id_key == f"S{candidate}"
                    or market_symbol_key == f"S{candidate}"
                    or candidate == f"S{market_id_key}"
                    or candidate == f"S{market_symbol_key}"
                ):
                    return market
        return None

    def _native_symbol(self, symbol):
        raw = str(symbol or "").strip()
        base, quote = split_symbol(symbol)
        market = self._find_market_for_symbol(symbol=raw, base=base, quote=quote)
        if market:
            return market["id"]
        if base and quote:
            return f"{base}{quote}"
        return raw.replace("/", "").replace("_", "").replace(":", "").upper()

    def _public_symbol_candidates(self, symbol):
        native = str(self._native_symbol(symbol) or "").strip().upper()
        base, quote = split_symbol(symbol)
        candidates = []
        if base and quote:
            candidates.append(f"{str(base).strip().upper()}{str(quote).strip().upper()}")
        candidates.append(native)

        unique = []
        seen = set()
        for candidate in candidates:
            clean = str(candidate or "").strip().upper()
            if not clean or clean in seen:
                continue
            seen.add(clean)
            unique.append(clean)
        return unique or [native]

    def _price_tick_from_places(self, raw):
        try:
            price_place = int(raw.get("pricePlace") or 0)
            price_end_step = Decimal(str(raw.get("priceEndStep") or "1"))
            tick = price_end_step * (Decimal("1").scaleb(-price_place))
            return clean_decimal_str(tick)
        except Exception:
            return precision_to_step(raw.get("pricePrecision") or raw.get("priceScale"))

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

    def _map_swap_market(self, raw):
        raw = raw or {}
        base = str(raw.get("baseCoin") or "").strip().upper()
        quote = str(raw.get("quoteCoin") or "").strip().upper()
        native = str(raw.get("symbol") or "").strip().upper()
        if not base or not quote or not native:
            return None
        return {
            "id": native,
            "symbol": build_unified_symbol(base, quote, "swap"),
            "base": base,
            "quote": quote,
            "linear": True,
            "spot": False,
            "contractSize": 1.0,
            "precision": {
                "amount": clean_decimal_str(raw.get("sizeMultiplier") or raw.get("minTradeNum") or "0"),
                "price": self._price_tick_from_places(raw),
            },
            "limits": {
                "amount": {"min": to_float(raw.get("minTradeNum"), 0.0)},
                "cost": {"min": to_float(raw.get("minTradeUSDT"), 0.0)},
            },
            "info": raw,
        }

    def _map_spot_market(self, raw):
        raw = raw or {}
        base = str(raw.get("baseCoin") or "").strip().upper()
        quote = str(raw.get("quoteCoin") or "").strip().upper()
        native = str(raw.get("symbol") or "").strip().upper()
        if not base or not quote or not native:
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
                "amount": self._spot_precision_to_step(raw.get("quantityPrecision")),
                "price": self._spot_precision_to_step(raw.get("pricePrecision")),
            },
            "limits": {
                "amount": {"min": to_float(raw.get("minTradeAmount"), 0.0)},
                "cost": {"min": to_float(raw.get("minTradeUSDT"), 0.0)},
            },
            "info": raw,
        }

    async def load_markets(self):
        if self._markets_loaded:
            return self.markets
        if self.market_type == "spot":
            rows = []
            try:
                response = await self._call(self._ensure_market_api().symbols, {})
                rows = response.get("data") or []
            except Exception:
                rows = []
            if not rows:
                response = await self._call(self._public_get, "/api/v2/spot/public/symbols", {})
                rows = response.get("data") or []
            for row in rows:
                market = self._map_spot_market(row)
                if market:
                    self._register_market(market)
            self._markets_loaded = True
            return self.markets

        response = await self._call(self._ensure_market_api().contracts, {"productType": self._product_type()})
        for row in response.get("data") or []:
            market = self._map_swap_market(row)
            if market:
                self._register_market(market)
        self._markets_loaded = True
        return self.markets

    def _extract_row(self, response):
        data = response.get("data")
        if isinstance(data, list):
            return data[0] if data else {}
        if isinstance(data, dict):
            return data
        return {}

    def _extract_rows(self, response):
        data = (response or {}).get("data")
        if isinstance(data, list):
            return [row for row in data if isinstance(row, dict)]
        if isinstance(data, dict):
            rows = (
                data.get("fillList")
                or data.get("fills")
                or data.get("entrustedList")
                or data.get("orderList")
                or data.get("list")
                or data.get("items")
            )
            if isinstance(rows, list):
                return [row for row in rows if isinstance(row, dict)]
            if data.get("orderId") or data.get("tradeId") or data.get("fillId"):
                return [data]
        return []

    def _map_trade_row(self, raw, symbol=None):
        raw = raw or {}
        return {
            "id": str(raw.get("tradeId") or raw.get("fillId") or raw.get("id") or ""),
            "order": str(raw.get("orderId") or raw.get("order_id") or ""),
            "timestamp": to_float(raw.get("cTime") or raw.get("uTime") or raw.get("ts"), 0.0),
            "symbol": symbol,
            "price": to_float(raw.get("price") or raw.get("fillPrice"), 0.0),
            "amount": to_float(raw.get("baseVolume") or raw.get("size") or raw.get("qty"), 0.0),
            "cost": to_float(raw.get("quoteVolume") or raw.get("tradeValue"), 0.0),
            "side": str(raw.get("side") or "").strip().lower(),
            "execution_identity": extract_execution_identity(raw),
            "info": raw,
        }

    def _select_ticker_row(self, response, symbol_candidates=None):
        candidates = {
            self._clean_symbol_key(candidate)
            for candidate in (symbol_candidates or [])
            if self._clean_symbol_key(candidate)
        }
        data = (response or {}).get("data")
        if isinstance(data, dict):
            rows = [data]
        elif isinstance(data, list):
            rows = data
        else:
            rows = []

        if not candidates:
            return rows[0] if rows else {}

        for row in rows:
            row_symbol = self._clean_symbol_key(row.get("symbol"))
            if row_symbol in candidates:
                return row
        return {}

    def _map_order_status(self, raw_status):
        status = str(raw_status or "").strip().lower().replace("-", "_").replace(" ", "_")
        if status in {"new", "live", "open", "partially_filled", "partial", "partial_fill"}:
            return "open"
        if status in {"filled", "full_fill", "fullfilled"}:
            return "closed"
        if status in {"canceled", "cancelled"}:
            return "canceled"
        if status in {"rejected", "failed"}:
            return "rejected"
        if status in {"not_trigger", "triggered", "executed"}:
            return status
        return status or "unknown"

    def _normalize_order_tif(self, raw_value):
        tif = str(raw_value or "").strip().lower().replace("-", "_")
        if tif == "ioc":
            return "IOC"
        if tif == "fok":
            return "FOK"
        if tif in {"post_only", "postonly", "po", "gtx"}:
            return "PO"
        if tif in {"gtc", "normal"}:
            return "GTC"
        return str(raw_value or "").strip().upper() or None

    def _map_swap_order(self, raw, symbol=None):
        raw = raw or {}
        amount = to_float(raw.get("size") or raw.get("baseSize") or raw.get("qty"), 0.0)
        filled = to_float(raw.get("baseVolume") or raw.get("filledQty") or raw.get("cumExecQty"), 0.0)
        average = to_float(raw.get("priceAvg") or raw.get("avgPrice") or raw.get("fillPrice"), 0.0)
        if average <= 0 and filled > 0:
            quote_filled = to_float(raw.get("quoteVolume") or raw.get("cumExecValue"), 0.0)
            if quote_filled > 0:
                average = quote_filled / filled
        price = to_float(raw.get("price"), 0.0)
        raw_status = raw.get("state") or raw.get("status")
        mapped_status = self._map_order_status(raw_status)
        time_in_force = self._normalize_order_tif(
            raw.get("force") or raw.get("timeInForceValue") or raw.get("timeInForce") or raw.get("time_in_force")
        )
        raw_cancel_reason = raw.get("cancelReason") or raw.get("cancel_reason") or raw.get("reason")
        cancel_reason = None
        if mapped_status == "canceled" and time_in_force in {"IOC", "FOK"}:
            cancel_reason = time_in_force
        return {
            "id": str(raw.get("orderId") or raw.get("clientOid") or raw.get("id") or ""),
            "symbol": symbol,
            "status": mapped_status,
            "raw_status": cancel_reason or str(raw_status or "").strip().upper(),
            "exchange_status": str(raw_status or "").strip().upper(),
            "time_in_force": time_in_force,
            "cancel_reason": cancel_reason or raw_cancel_reason,
            "price": price,
            "average": average if average > 0 else None,
            "amount": amount,
            "filled": filled,
            "remaining": max(amount - filled, 0.0) if amount > 0 else 0.0,
            "side": str(raw.get("side") or "").strip().lower(),
            "holdSide": str(raw.get("holdSide") or "").strip().lower(),
            "reduceOnly": str(raw.get("reduceOnly") or "").strip().lower() in {"yes", "true"},
            "triggerPrice": to_float(raw.get("triggerPrice"), 0.0),
            "info": raw,
        }

    def _map_spot_order(self, raw, symbol=None):
        raw = raw or {}
        amount = to_float(raw.get("size") or raw.get("quantity") or raw.get("qty"), 0.0)
        filled = to_float(raw.get("baseVolume") or raw.get("filledAmount") or raw.get("cumExecQty"), 0.0)
        price = to_float(
            raw.get("price")
            or raw.get("orderPrice")
            or raw.get("limitPrice")
            or raw.get("priceAvg"),
            0.0,
        )
        average = to_float(raw.get("avgPrice") or raw.get("fillPrice"), 0.0)
        if average <= 0 and filled > 0:
            average = to_float(raw.get("priceAvg"), 0.0)
        if average <= 0 and filled > 0:
            quote_filled = to_float(raw.get("quoteVolume") or raw.get("cumExecValue") or raw.get("filledTotal"), 0.0)
            if quote_filled > 0:
                average = quote_filled / filled
        raw_status = raw.get("status") or raw.get("state")
        mapped_status = self._map_order_status(raw_status)
        time_in_force = self._normalize_order_tif(
            raw.get("force") or raw.get("timeInForceValue") or raw.get("timeInForce") or raw.get("time_in_force")
        )
        raw_cancel_reason = raw.get("cancelReason") or raw.get("cancel_reason") or raw.get("reason")
        cancel_reason = None
        if mapped_status == "canceled" and time_in_force in {"IOC", "FOK"}:
            cancel_reason = time_in_force
        return {
            "id": str(raw.get("orderId") or raw.get("id") or ""),
            "symbol": symbol,
            "status": mapped_status,
            "raw_status": cancel_reason or str(raw_status or "").strip().upper(),
            "exchange_status": str(raw_status or "").strip().upper(),
            "time_in_force": time_in_force,
            "cancel_reason": cancel_reason or raw_cancel_reason,
            "price": price,
            "average": average if average > 0 else None,
            "amount": amount,
            "filled": filled,
            "remaining": max(amount - filled, 0.0) if amount > 0 else 0.0,
            "side": str(raw.get("side") or "").strip().lower(),
            "reduceOnly": False,
            "info": raw,
        }

    async def fetch_ticker(self, symbol):
        symbol_candidates = self._public_symbol_candidates(symbol)
        last_exc = None
        request_payloads = []
        if self.market_type == "spot":
            for native in symbol_candidates:
                request_payloads.append({"symbol": native})
        else:
            if not self.demo:
                for native in symbol_candidates:
                    request_payloads.append({"symbol": native, "productType": self._product_type()})
            request_payloads.append({"productType": self._product_type()})

        for payload in request_payloads:
            try:
                response = await self._call(self._ensure_market_api().tickers, payload)
                row = self._select_ticker_row(response, symbol_candidates=symbol_candidates)
                if not row:
                    last_exc = Exception(fi18n('ui.backend.text.bitget_client_fetch_ticker_001', {'p0': str(symbol_candidates)}))
                    continue
                return {
                    "symbol": symbol,
                    "last": to_float(row.get("lastPr") or row.get("close") or row.get("last") or row.get("closePr"), 0.0),
                    "bid": to_float(row.get("bidPr") or row.get("bestBid") or row.get("bid"), 0.0),
                    "ask": to_float(row.get("askPr") or row.get("bestAsk") or row.get("ask"), 0.0),
                    "info": row,
                }
            except Exception as exc:
                last_exc = exc
        if last_exc:
            raise last_exc
        raise Exception(fi18n('ui.backend.text.bitget_client_fetch_ticker_002'))

    async def fetch_price_types(self, symbol):
        ticker = await self.fetch_ticker(symbol)
        info = ticker.get("info") or {}
        prices = {
            "LAST": to_float(ticker.get("last"), 0.0),
            "BEST_BID": to_float(ticker.get("bid"), 0.0),
            "BEST_ASK": to_float(ticker.get("ask"), 0.0),
        }
        if self.market_type != "spot":
            prices["MARK"] = to_float(
                info.get("markPrice") or info.get("mark_price") or info.get("markPr"),
                0.0,
            )
            prices["INDEX"] = to_float(
                info.get("indexPrice") or info.get("index_price") or info.get("indexPr"),
                0.0,
            )
        return {key: value for key, value in prices.items() if value > 0}

    async def fetch_order_book(self, symbol, limit=5, params=None):
        if self.market_type == "swap":
            return await self._fetch_swap_merge_depth(symbol, limit=limit)

        last_exc = None
        for native in self._public_symbol_candidates(symbol):
            payload = {"symbol": native, "limit": str(limit or 5)}
            if self.market_type == "swap":
                payload["productType"] = self._product_type()
            try:
                response = await self._call(self._ensure_market_api().orderbook, payload)
            except Exception as exc:
                last_exc = exc
                continue

            row = response.get("data") or {}
            asks = row.get("asks") or []
            bids = row.get("bids") or []
            return {
                "symbol": symbol,
                "bids": [[to_float(px), to_float(sz)] for px, sz, *_ in bids],
                "asks": [[to_float(px), to_float(sz)] for px, sz, *_ in asks],
                "timestamp": int(row.get("ts") or row.get("timestamp") or 0) or None,
                "info": row,
            }
        if last_exc:
            raise last_exc
        raise Exception(fi18n('ui.backend.text.bitget_client_fetch_order_book_001'))

    async def _fetch_swap_merge_depth(self, symbol, limit=5):
        last_exc = None
        for native in self._public_symbol_candidates(symbol):
            payload = {
                "symbol": native,
                "productType": self._product_type(),
                "limit": str(limit or 5),
                "precision": "scale0",
            }
            try:
                response = await self._call(self._public_get, "/api/v2/mix/market/merge-depth", payload)
            except Exception as exc:
                last_exc = exc
                continue

            row = response.get("data") or {}
            asks = row.get("asks") or []
            bids = row.get("bids") or []
            return {
                "symbol": symbol,
                "bids": [[to_float(px), to_float(sz)] for px, sz, *_ in bids],
                "asks": [[to_float(px), to_float(sz)] for px, sz, *_ in asks],
                "timestamp": int(row.get("ts") or row.get("timestamp") or 0) or None,
                "info": row,
            }
        if last_exc:
            raise last_exc
        raise Exception(fi18n('ui.backend.text.bitget_client_fetch_swap_merge_depth_001'))

    async def fetch_funding_rate(self, symbol):
        ticker = await self.fetch_ticker(symbol)
        info = ticker.get("info") or {}
        return {"symbol": symbol, "fundingRate": to_float(info.get("fundingRate"), None), "info": info}

    async def fetch_open_interest(self, symbol):
        ticker = await self.fetch_ticker(symbol)
        info = ticker.get("info") or {}
        oi = to_float(info.get("holdingAmount") or info.get("openInterest"), 0.0)
        return {"symbol": symbol, "openInterestAmount": oi, "openInterestValue": oi, "info": info}

    def _interval_to_native(self, timeframe):
        if self.market_type == "spot":
            mapping = {
                "1m": "1min",
                "3m": "3min",
                "5m": "5min",
                "15m": "15min",
                "30m": "30min",
                "1h": "1h",
                "4h": "4h",
                "6h": "6h",
                "12h": "12h",
                "1d": "1day",
                "1w": "1week",
            }
        else:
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
            }
        return mapping.get(str(timeframe or "").strip(), str(timeframe or "").strip())

    async def fetch_ohlcv(self, symbol, timeframe="1m", limit=100):
        last_exc = None
        for native in self._public_symbol_candidates(symbol):
            payload = {
                "symbol": native,
                "granularity": self._interval_to_native(timeframe),
                "limit": str(limit or 100),
            }
            if self.market_type == "swap":
                payload["productType"] = self._product_type()
            try:
                response = await self._call(self._ensure_market_api().candles, payload)
            except Exception as exc:
                last_exc = exc
                continue

            rows = response.get("data") or []
            parsed = []
            for row in rows:
                if len(row) < 6:
                    continue
                parsed.append(
                    build_alert_volume_ohlcv_row(
                        "bitget",
                        "SPOT" if self.market_type == "spot" else "FUTURES",
                        row[0],
                        row[1],
                        row[2],
                        row[3],
                        row[4],
                        base_volume=row[5],
                        quote_volume=row[7]
                        if self.market_type == "spot" and len(row) > 7
                        else row[6]
                        if len(row) > 6
                        else None,
                    )
                )
            parsed.sort(key=lambda item: item[0])
            return parsed
        if last_exc:
            raise last_exc
        raise Exception(fi18n('ui.backend.text.bitget_client_fetch_ohlcv_001'))

    async def fetch_positions(self, symbols=None, params=None):
        if self.market_type == "spot":
            return []
        await self.load_markets()
        account_api = self._ensure_account_api()
        if symbols:
            response = await self._call(
                account_api.singlePosition,
                {
                    "symbol": self._native_symbol(symbols[0]),
                    "productType": self._product_type(),
                    "marginCoin": self._margin_coin(),
                },
            )
        else:
            response = await self._call(
                account_api.allPosition,
                {"productType": self._product_type(), "marginCoin": self._margin_coin()},
            )
        rows = response.get("data") or []
        positions = []
        for row in rows:
            total = to_float(row.get("total") or row.get("openDelegateSize"), 0.0)
            if total == 0:
                continue
            hold_side = str(row.get("holdSide") or "").strip().lower()
            side = "long" if hold_side == "long" else "short"
            base = str(row.get("baseCoin") or "").strip().upper()
            quote = str(row.get("quoteCoin") or row.get("marginCoin") or self._margin_coin()).strip().upper()
            market = self._find_market_for_symbol(row.get("symbol"), base=base, quote=quote)
            if not market:
                native = str(row.get("symbol") or "").strip().upper()
                if not base or not quote:
                    base, quote = split_symbol(native)
                fallback_symbol = build_unified_symbol(base, quote or self._margin_coin(), "swap") if base else native
                positions.append(
                    {
                        "symbol": fallback_symbol,
                        "contracts": abs(total),
                        "side": side,
                        "entryPrice": to_float(row.get("averageOpenPrice") or row.get("openPriceAvg"), 0.0),
                        "info": row,
                    }
                )
                continue
            positions.append(
                {
                    "symbol": market["symbol"],
                    "contracts": abs(total),
                    "side": side,
                    "entryPrice": to_float(row.get("averageOpenPrice") or row.get("openPriceAvg"), 0.0),
                    "info": row,
                }
            )
        return positions

    async def fetch_balance(self, asset=None):
        asset_text = str(asset or "").strip().upper()
        if self.market_type == "spot":
            response = await self._call(
                self._ensure_account_api().assets,
                {"coin": asset_text} if asset_text else {},
            )
            rows = response.get("data") or []
            balance = {"total": {}, "free": {}, "used": {}, "info": rows}
            for row in rows:
                asset = str(row.get("coin") or row.get("asset") or "").strip().upper()
                if not asset:
                    continue
                free = to_float(row.get("available") or row.get("free"), 0.0)
                used = to_float(row.get("frozen") or row.get("locked") or row.get("used"), 0.0)
                total = to_float(row.get("total") or free + used, free + used)
                balance[asset] = {"free": free, "used": used, "total": total}
                balance["total"][asset] = total
                balance["free"][asset] = free
                balance["used"][asset] = used
            return balance

        response = await self._call(self._ensure_account_api().accounts, {"productType": self._product_type()})
        rows = response.get("data") or []
        balance = {"total": {}, "free": {}, "used": {}, "info": rows}
        for row in rows:
            asset = str(row.get("marginCoin") or row.get("coin") or "").strip().upper()
            if not asset:
                continue
            free = to_float(row.get("available") or row.get("availableBalance"), 0.0)
            total = to_float(row.get("accountEquity") or row.get("equity"), free)
            used = max(total - free, 0.0)
            balance[asset] = {"free": free, "used": used, "total": total}
            balance["total"][asset] = total
            balance["free"][asset] = free
            balance["used"][asset] = used
        return balance

    async def set_leverage(self, symbol, leverage):
        if self.market_type == "spot":
            raise Exception(fi18n('ui.backend.text.bitget_client_set_leverage_001'))

        await self.load_markets()
        _, leverage_text = self._normalize_positive_number_text(leverage, field_name=fi18n('ui.backend.text.binance_client_set_leverage_002'))
        payload = {
            "symbol": self._native_symbol(symbol),
            "productType": self._product_type(),
            "marginCoin": self._margin_coin(),
            "leverage": leverage_text,
        }
        try:
            return await self._call(self._ensure_account_api().setLeverage, payload)
        except Exception as exc:
            if self._is_nonfatal_leverage_message(exc):
                return {"code": "00000", "msg": "no change", "data": {"leverage": leverage_text}, "noop": True}
            raise

    def _force_value(self, params):
        raw_post_only = params.get("postOnly")
        if isinstance(raw_post_only, bool):
            if raw_post_only:
                return "post_only"
        elif str(raw_post_only or "").strip().lower() in {"1", "true", "yes", "on"}:
            return "post_only"

        raw = str(
            params.get("force")
            or params.get("timeInForceValue")
            or params.get("timeInForce")
            or params.get("time_in_force")
            or ""
        ).strip().lower()
        if raw in {"post_only", "postonly", "po"}:
            return "post_only"
        if raw == "ioc":
            return "ioc"
        if raw == "fok":
            return "fok"
        if raw in {"normal", "gtc", ""}:
            return "gtc"
        return "gtc"

    def _swap_trade_side(self, side, hold_side, reduce_only):
        side_lower = str(side or "").strip().lower()
        hold = str(hold_side or "").strip().lower()
        if hold not in {"long", "short"}:
            return "close" if reduce_only else "open"
        is_open = (hold == "long" and side_lower == "buy") or (hold == "short" and side_lower == "sell")
        if reduce_only:
            is_open = False
        return "open" if is_open else "close"

    def _swap_native_side(self, side, hold_side, reduce_only):
        side_lower = str(side or "").strip().lower()
        hold = str(hold_side or "").strip().lower()
        if self.market_type != "swap":
            return side_lower
        if hold == "long":
            return "buy"
        if hold == "short":
            return "sell"
        if reduce_only:
            return "buy" if side_lower == "sell" else "sell"
        return side_lower

    def _price_type_from_param(self, raw_value):
        mapping = {
            "0": "fill_price",
            "1": "mark_price",
            "2": "index_price",
            "fill_price": "fill_price",
            "mark_price": "mark_price",
            "index_price": "index_price",
        }
        return mapping.get(str(raw_value or "").strip().lower(), str(raw_value or "").strip() or "fill_price")

    async def _submit_standard_order(self, api, payload):
        client_id = None
        if not payload.get("clientOid"):
            client_id = payload["clientOid"] = uuid4().hex

        async def lookup():
            if self.market_type == "spot":
                result = await self._call(
                    self._ensure_raw_client()._request_with_params, "GET",
                    "/api/v2/spot/trade/orderInfo", {"clientOid": client_id},
                )
            else:
                result = await self._call(api.detail, {
                    "symbol": payload["symbol"], "productType": self._product_type(), "clientOid": client_id,
                })
            row = self._extract_row(result)
            if row and row.get("clientOid") == client_id and row.get("orderId"):
                return {**result, "data": row}

        return await submit_with_lookup(
            lambda: self._call(api.placeOrder, payload), lookup, client_id,
            missing=lambda row: not row or (row.get("code") == "00000" and not row.get("data")),
        )

    async def create_order(self, symbol, type, side, amount, price=None, params=None):
        params = dict(params or {})
        order_api = self._ensure_order_api()
        native = self._native_symbol(symbol)
        side_lower = str(side or "").strip().lower()
        type_lower = str(type or "").strip().lower()

        if self.market_type == "spot":
            spot_force = self._force_value(params)
            params.pop("force", None)
            params.pop("timeInForceValue", None)
            params.pop("timeInForce", None)
            params.pop("time_in_force", None)
            params.pop("postOnly", None)
            payload = {
                "symbol": native,
                "side": side_lower,
                "orderType": "market" if type_lower == "market" else "limit",
                "size": clean_decimal_str(amount),
            }
            if type_lower != "market":
                payload["force"] = spot_force
            if price is not None:
                payload["price"] = clean_decimal_str(price)
            for key, value in params.items():
                if value is not None:
                    payload[key] = value
            response = await self._submit_standard_order(order_api, payload)
            row = response.get("data") or {}
            return {"id": str(row.get("orderId") or row.get("id") or ""), "info": response}

        if any(key in params for key in ("triggerPrice", "trailingTriggerPrice", "trailingPercent", "callbackRatio", "callbackSpread", "planType")):
            plan_type = str(params.get("planType") or "").strip().lower()
            hold_side = str(params.get("holdSide") or "").strip().lower()
            reduce_only = bool(params.get("reduceOnly"))
            native_side = self._swap_native_side(side_lower, hold_side, reduce_only)

            if any(key in params for key in ("trailingPercent", "callbackRatio", "callbackSpread")):
                payload = {
                    "symbol": native,
                    "productType": self._product_type(),
                    "marginMode": str(params.get("marginMode") or "crossed"),
                    "marginCoin": str(params.get("marginCoin") or self._margin_coin()),
                    "size": clean_decimal_str(amount),
                    "side": native_side,
                    "tradeSide": self._swap_trade_side(side_lower, hold_side, reduce_only),
                    "reduceOnly": "YES" if reduce_only else "NO",
                    "triggerPrice": clean_decimal_str(params.get("trailingTriggerPrice") or params.get("triggerPrice") or price or "0"),
                    "planType": "track_plan",
                }
                if type_lower == "limit" and price is not None:
                    payload["orderType"] = "limit"
                    payload["price"] = clean_decimal_str(price)
                    payload["force"] = self._force_value(params)
                else:
                    payload["orderType"] = "market"
                    payload["price"] = "0"
                callback_ratio = params.get("callbackRatio")
                if callback_ratio is None and params.get("trailingPercent") is not None:
                    callback_ratio = params.get("trailingPercent")
                if callback_ratio is not None:
                    payload["callbackRatio"] = clean_decimal_str(callback_ratio)
                if params.get("callbackSpread") is not None:
                    payload["callbackSpread"] = clean_decimal_str(params.get("callbackSpread"))
                if params.get("triggerType") is not None:
                    payload["triggerType"] = self._price_type_from_param(params.get("triggerType"))
                response = await self._call(order_api.placePlanOrder, payload)
                row = response.get("data") or {}
                return {"id": str(row.get("orderId") or row.get("id") or ""), "info": response}

            payload = {
                "symbol": native,
                "productType": self._product_type(),
                "marginMode": str(params.get("marginMode") or "crossed"),
                "marginCoin": str(params.get("marginCoin") or self._margin_coin()),
                "size": clean_decimal_str(amount),
                "side": native_side,
                "tradeSide": self._swap_trade_side(side_lower, hold_side, reduce_only),
                "reduceOnly": "YES" if reduce_only else "NO",
                "triggerPrice": clean_decimal_str(params.get("triggerPrice")),
                "triggerType": self._price_type_from_param(params.get("triggerType")),
                "planType": plan_type or "normal_plan",
            }
            if type_lower == "limit" and price is not None:
                payload["orderType"] = "limit"
                payload["price"] = clean_decimal_str(price)
                payload["force"] = self._force_value(params)
            else:
                payload["orderType"] = "market"
                payload["price"] = "0"
            response = await self._call(order_api.placePlanOrder, payload)
            row = response.get("data") or {}
            return {"id": str(row.get("orderId") or row.get("id") or ""), "info": response}

        hold_side = params.get("holdSide")
        reduce_only = bool(params.get("reduceOnly"))
        native_side = self._swap_native_side(side_lower, hold_side, reduce_only)
        payload = {
            "symbol": native,
            "productType": self._product_type(),
            "marginMode": str(params.get("marginMode") or "crossed"),
            "marginCoin": str(params.get("marginCoin") or self._margin_coin()),
            "size": clean_decimal_str(amount),
            "side": native_side,
            "orderType": "market" if type_lower == "market" else "limit",
            "tradeSide": self._swap_trade_side(side_lower, hold_side, reduce_only),
            "reduceOnly": "YES" if reduce_only else "NO",
        }
        if type_lower != "market":
            payload["force"] = self._force_value(params)
        if price is not None:
            payload["price"] = clean_decimal_str(price)
        for key, value in params.items():
            if key in {"holdSide", "hedged", "timeInForce", "timeInForceValue", "marginMode", "marginCoin", "reduceOnly"}:
                continue
            if value is not None:
                payload[key] = value
        response = await self._submit_standard_order(order_api, payload)
        row = response.get("data") or {}
        return {"id": str(row.get("orderId") or row.get("id") or ""), "info": response}

    async def edit_order(self, id, symbol, type, side, amount, price, params=None):
        raise Exception(fi18n('ui.backend.text.bitget_client_edit_order_001'))

    async def cancel_order(self, order_id, symbol, params=None):
        params = dict(params or {})
        order_api = self._ensure_order_api()
        native = self._native_symbol(symbol)
        if self.market_type == "spot":
            return await self._call(order_api.cancelOrder, {"symbol": native, "orderId": str(order_id)})
        if params.get("stop") or params.get("planType"):
            return await self._call(
                order_api.cancelPlanOrder,
                {
                    "symbol": native,
                    "productType": self._product_type(),
                    "marginCoin": str(params.get("marginCoin") or self._margin_coin()),
                    "orderIdList": [{"orderId": str(order_id)}],
                    "planType": str(params.get("planType") or "normal_plan"),
                },
            )
        return await self._call(
            order_api.cancelOrder,
            {
                "symbol": native,
                "productType": self._product_type(),
                "marginCoin": str(params.get("marginCoin") or self._margin_coin()),
                "orderId": str(order_id),
            },
        )

    async def fetch_my_trades(self, symbol=None, params=None):
        params = dict(params or {})
        native = self._native_symbol(symbol) if symbol else str(params.get("symbol") or "").strip()
        order_id = str(params.get("orderId") or params.get("order_id") or "").strip()
        payload = {"limit": "100"}
        if native:
            payload["symbol"] = native
        if order_id:
            payload["orderId"] = order_id

        if self.market_type == "spot":
            call_payload = payload
        else:
            payload["productType"] = self._product_type()
            call_payload = payload

        rows = []
        max_attempts = 4 if order_id else 1
        for attempt in range(max_attempts):
            response = await self._call(self._ensure_order_api().fills, dict(call_payload))
            rows = self._extract_rows(response)
            if rows or attempt >= max_attempts - 1:
                break
            await asyncio.sleep(0.8)
        return [self._map_trade_row(row, symbol=symbol) for row in rows]

    async def _attach_order_execution_identity(self, order, symbol, order_id):
        if not isinstance(order, dict):
            return order
        filled_qty = to_float(order.get("filled"), 0.0)
        if filled_qty <= 0 or extract_execution_identity(order):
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

    async def fetch_order(self, order_id, symbol, params=None):
        include_execution_identity = (params or {}).get("include_execution_identity", True)
        native = self._native_symbol(symbol)
        if self.market_type == "spot":
            raw_client = self._ensure_raw_client()
            try:
                response = await self._call(
                    raw_client._request_with_params,
                    "GET",
                    "/api/v2/spot/trade/orderInfo",
                    {"orderId": str(order_id)},
                )
                row = self._extract_row(response)
                if row:
                    order = self._map_spot_order(row, symbol=symbol)
                    if include_execution_identity:
                        return await self._attach_order_execution_identity(order, symbol, order_id)
                    return order
            except Exception:
                pass

            try:
                history_response = await self._call(
                    raw_client._request_with_params,
                    "GET",
                    "/api/v2/spot/trade/history-orders",
                    {"symbol": native, "orderId": str(order_id)},
                )
                data = history_response.get("data")
                if isinstance(data, list):
                    rows = data
                elif isinstance(data, dict):
                    rows = data.get("entrustedList") or data.get("orderList") or data.get("list") or data.get("items") or []
                else:
                    rows = []
                for row in rows:
                    if str((row or {}).get("orderId") or (row or {}).get("id") or "") == str(order_id):
                        order = self._map_spot_order(row, symbol=symbol)
                        if include_execution_identity:
                            return await self._attach_order_execution_identity(order, symbol, order_id)
                        return order
            except Exception:
                pass

            raise Exception(fi18n('ui.backend.text.bitget_client_fetch_order_001', {'p0': str(order_id)}))
        response = await self._call(
            self._ensure_order_api().detail,
            {"symbol": native, "productType": self._product_type(), "orderId": str(order_id)},
        )
        order = self._map_swap_order(response.get("data") or {}, symbol=symbol)
        if include_execution_identity:
            return await self._attach_order_execution_identity(order, symbol, order_id)
        return order

    async def fetch_open_orders(self, symbol=None, params=None):
        await self.load_markets()

        if self.market_type == "spot":
            raw_client = self._ensure_raw_client()
            payload = {}
            if symbol:
                payload["symbol"] = self._native_symbol(symbol)
            for key, value in dict(params or {}).items():
                if value is not None:
                    payload[key] = value

            response = await self._call(
                raw_client._request_with_params,
                "GET",
                "/api/v2/spot/trade/unfilled-orders",
                payload,
            )
            data = response.get("data")
            if isinstance(data, list):
                rows = data
            elif isinstance(data, dict):
                rows = data.get("entrustedList") or data.get("orderList") or data.get("list") or data.get("items") or []
            else:
                rows = []
            orders = []
            for row in rows or []:
                row_symbol = str((row or {}).get("symbol") or (row or {}).get("instId") or payload.get("symbol") or "").strip().upper()
                mapped_symbol = symbol
                if not mapped_symbol and row_symbol:
                    market = self._find_market_for_symbol(row_symbol, base=row.get("baseCoin"), quote=row.get("quoteCoin"))
                    if market:
                        mapped_symbol = market["symbol"]
                    else:
                        base, quote = split_symbol(row_symbol)
                        if base and quote:
                            mapped_symbol = build_unified_symbol(base, quote, "spot")
                orders.append(self._map_spot_order(row, symbol=mapped_symbol))
            return orders

        payload = {"productType": self._product_type()}
        if symbol:
            payload["symbol"] = self._native_symbol(symbol)
        for key, value in dict(params or {}).items():
            if value is not None:
                payload[key] = value

        response = await self._call(self._ensure_order_api().ordersPending, payload)
        data = response.get("data")
        if isinstance(data, list):
            rows = data
        elif isinstance(data, dict):
            rows = (
                data.get("entrustedList")
                or data.get("orderList")
                or data.get("list")
                or data.get("items")
                or ([] if not data.get("orderId") else [data])
            )
        else:
            rows = []
        orders = []
        for row in rows or []:
            row_symbol = str((row or {}).get("symbol") or payload.get("symbol") or "").strip().upper()
            mapped_symbol = symbol
            if not mapped_symbol and row_symbol:
                market = self._find_market_for_symbol(row_symbol, base=row.get("baseCoin"), quote=row.get("quoteCoin"))
                if market:
                    mapped_symbol = market["symbol"]
                else:
                    base, quote = split_symbol(row_symbol)
                    if base and quote:
                        mapped_symbol = build_unified_symbol(base, quote, "swap")
            orders.append(self._map_swap_order(row, symbol=mapped_symbol))
        return orders

    async def privateMixGetV2MixOrderOrdersPlanPending(self, payload):
        return await self._call(self._ensure_order_api().ordersPlanPending, dict(payload or {}))

    async def privateMixGetV2MixOrderOrdersPlanHistory(self, payload):
        return await self._call(self._ensure_order_api().ordersPlanHistory, dict(payload or {}))
