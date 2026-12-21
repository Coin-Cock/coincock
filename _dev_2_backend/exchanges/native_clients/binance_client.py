
from main_app.frontend_i18n import frontend_i18n as fi18n
import importlib
from uuid import uuid4
from exchanges.order_recovery import submit_with_lookup
from enum import Enum

from .binance_account_assets import BinanceAccountAssetsMixin
from .base import (
    BaseNativeClient,
    build_unified_symbol,
    clean_decimal_str,
    precision_to_step,
    split_symbol,
    to_float,
)
from strategies.alert_volume_utils import build_alert_volume_ohlcv_row


class BinanceAPIException(Exception):
    def __init__(self, code=None, message="", http_status=None, original=None):
        normalized_code = code
        try:
            if code not in [None, ""]:
                normalized_code = int(code)
        except Exception:
            normalized_code = code

        self.code = normalized_code
        self.http_status = http_status
        self.message = str(message or "").strip() or fi18n('ui.backend.text.binance_client_init_001')
        self.original = original
        super().__init__(self.__str__())

    def __str__(self):
        if self.code not in [None, ""]:
            return f"API Request Error(code={self.code}): {self.message}"
        if self.http_status not in [None, ""]:
            return f"API Request Error(status={self.http_status}): {self.message}"
        return self.message


class BinanceNativeClient(BinanceAccountAssetsMixin, BaseNativeClient):
    DEFAULT_RECV_WINDOW = 60000

    def __init__(self, api_key="", api_secret="", market_type="swap", demo=False, testnet=False):
        super().__init__("binance", market_type=market_type)
        self.api_key = str(api_key or "").strip()
        self.api_secret = str(api_secret or "").strip()
        self.demo = bool(demo)
        self.testnet = bool(testnet or demo)
        self._futures_api = None
        self._algo_api = None

    def _sdk(self):
        configuration_mod = importlib.import_module("binance_common.configuration")
        constants_mod = importlib.import_module("binance_common.constants")
        errors_mod = importlib.import_module("binance_common.errors")
        utils_mod = importlib.import_module("binance_common.utils")
        futures_rest_mod = importlib.import_module(
            "binance_sdk_derivatives_trading_usds_futures.rest_api"
        )
        algo_rest_mod = importlib.import_module("binance_sdk_algo.rest_api")
        return (
            configuration_mod.ConfigurationRestAPI,
            constants_mod,
            errors_mod,
            utils_mod,
            futures_rest_mod.DerivativesTradingUsdsFuturesRestAPI,
            algo_rest_mod.AlgoRestAPI,
        )

    def _futures_base_path(self):
        _, constants_mod, _, _, _, _ = self._sdk()
        if self.testnet:
            return constants_mod.DERIVATIVES_TRADING_USDS_FUTURES_REST_API_TESTNET_URL
        return constants_mod.DERIVATIVES_TRADING_USDS_FUTURES_REST_API_PROD_URL

    def _algo_base_path(self):
        _, constants_mod, _, _, _, _ = self._sdk()
        return constants_mod.ALGO_REST_API_PROD_URL

    def _new_configuration(self, *, base_path):
        configuration_cls, _, _, _, _, _ = self._sdk()
        return configuration_cls(
            api_key=self.api_key or "",
            api_secret=self.api_secret or "",
            base_path=base_path,
            timeout=5000,
            retries=0,
            backoff=0,
            keep_alive=True,
            compression=True,
        )

    def _ensure_futures_api(self):
        if self._futures_api is None:
            _, _, _, _, rest_api_cls, _ = self._sdk()
            config = self._new_configuration(base_path=self._futures_base_path())
            self._futures_api = rest_api_cls(config)
            self._register_closer(getattr(self._futures_api, "_session", None))
        return self._futures_api

    def _ensure_algo_api(self):
        if self._algo_api is None:
            _, _, _, _, _, algo_api_cls = self._sdk()
            config = self._new_configuration(base_path=self._algo_base_path())
            self._algo_api = algo_api_cls(config)
            self._register_closer(getattr(self._algo_api, "_session", None))
        return self._algo_api

    def _normalize_exception(self, exc):
        _, _, errors_mod, _, _, _ = self._sdk()
        error_types = (
            errors_mod.BadRequestError,
            errors_mod.UnauthorizedError,
            errors_mod.ForbiddenError,
            errors_mod.NotFoundError,
            errors_mod.TooManyRequestsError,
            errors_mod.RateLimitBanError,
            errors_mod.ServerError,
            errors_mod.NetworkError,
            errors_mod.ClientError,
        )
        if isinstance(exc, BinanceAPIException):
            return exc
        if isinstance(exc, error_types):
            return BinanceAPIException(
                code=getattr(exc, "status_code", None),
                message=getattr(exc, "error_message", None) or str(exc),
                http_status=getattr(exc, "status_code", None),
                original=exc,
            )
        return exc

    def _unwrap_response(self, payload):
        if hasattr(payload, "data") and callable(payload.data):
            payload = payload.data()
        return self._to_plain(payload)

    def _to_plain(self, value):
        if value is None:
            return None
        if callable(value) and not isinstance(value, type):
            try:
                return self._to_plain(value())
            except TypeError:
                return value
        if isinstance(value, Enum):
            return value.value
        if isinstance(value, dict):
            return {key: self._to_plain(one) for key, one in value.items()}
        if isinstance(value, list):
            return [self._to_plain(one) for one in value]
        if isinstance(value, tuple):
            return [self._to_plain(one) for one in value]
        if hasattr(value, "to_dict") and callable(value.to_dict):
            return self._to_plain(value.to_dict())
        if hasattr(value, "model_dump") and callable(value.model_dump):
            return self._to_plain(value.model_dump(by_alias=True, exclude_none=True))
        return value

    async def _call_api(self, func, *args, **kwargs):
        try:
            payload = await self._call(func, *args, **kwargs)
            return self._unwrap_response(payload)
        except Exception as exc:
            normalized = self._normalize_exception(exc)
            if normalized is exc:
                raise
            raise normalized from exc

    async def _call_sdk_request(self, api, endpoint, method="GET", query_params=None, body_params=None, signed=False):
        _, _, _, utils_mod, _, _ = self._sdk()
        return await self._call_api(
            utils_mod.send_request,
            getattr(api, "_session"),
            getattr(api, "configuration"),
            method,
            endpoint,
            query_params or {},
            body_params,
            getattr(getattr(api, "configuration"), "time_unit", None),
            None,
            bool(signed),
            getattr(api, "_signer", None),
        )

    async def _signed_request(self, endpoint, method="GET", query_params=None, body_params=None):
        if method.upper() == "GET":
            query_params = dict(query_params or {})
            query_params.setdefault("recvWindow", self.DEFAULT_RECV_WINDOW)
        else:
            body_params = dict(body_params or {})
            body_params.setdefault("recvWindow", self.DEFAULT_RECV_WINDOW)
        api = self._ensure_futures_api()
        return await self._call_sdk_request(
            api,
            endpoint,
            method=method,
            query_params=query_params,
            body_params=body_params,
            signed=True,
        )

    async def _public_request(self, endpoint, method="GET", query_params=None, body_params=None):
        api = self._ensure_futures_api()
        return await self._call_sdk_request(
            api,
            endpoint,
            method=method,
            query_params=query_params,
            body_params=body_params,
            signed=False,
        )

    async def _algo_signed_request(self, endpoint, method="GET", query_params=None, body_params=None):
        if method.upper() == "GET":
            query_params = dict(query_params or {})
            query_params.setdefault("recvWindow", self.DEFAULT_RECV_WINDOW)
        else:
            body_params = dict(body_params or {})
            body_params.setdefault("recvWindow", self.DEFAULT_RECV_WINDOW)
        api = self._ensure_algo_api()
        return await self._call_sdk_request(
            api,
            endpoint,
            method=method,
            query_params=query_params,
            body_params=body_params,
            signed=True,
        )

    def _native_symbol(self, symbol):
        raw = str(symbol or "").strip()
        if not raw:
            return ""
        try:
            market = self.market(raw)
            return str(market.get("id") or "").strip() or raw
        except Exception:
            pass
        base, quote = split_symbol(raw)
        if base and quote:
            return f"{base}{quote}"
        return raw.replace("/", "").replace(":", "").replace("_", "").upper()

    def _find_filter(self, filters, filter_type):
        for one in filters or []:
            if str((one or {}).get("filterType") or "").strip().upper() == str(filter_type or "").strip().upper():
                return one or {}
        return {}

    def _payload_value(self, payload, *names):
        source = payload or {}
        for name in names:
            if name in source and source[name] not in [None, ""]:
                return source[name]
        return None

    def _payload_decimal_text(self, payload, *names):
        value = self._payload_value(payload, *names)
        if value in [None, ""]:
            return None
        return clean_decimal_str(value, "0")

    def _payload_int(self, payload, *names):
        value = self._payload_value(payload, *names)
        if value in [None, ""]:
            return None
        try:
            return int(value)
        except Exception:
            return None

    def _payload_recv_window(self, payload=None):
        value = self._payload_int(payload or {}, "recvWindow", "recv_window")
        return value if value is not None else self.DEFAULT_RECV_WINDOW

    def _payload_flag(self, payload, *names):
        value = self._payload_value(payload, *names)
        if value in [None, ""]:
            return None
        if isinstance(value, bool):
            return "true" if value else "false"
        text = str(value).strip()
        if not text:
            return None
        lowered = text.lower()
        if lowered in {"1", "true", "yes", "on"}:
            return "true"
        if lowered in {"0", "false", "no", "off"}:
            return "false"
        return text

    def _is_supported_swap_market(self, raw):
        raw = raw or {}
        if self.market_type == "spot":
            return False
        contract_type = str(raw.get("contractType") or "").strip().upper()
        # As of 2026-04-01, Binance USD-M exchangeInfo exposes these contractType values:
        # PERPETUAL / TRADIFI_PERPETUAL / CURRENT_QUARTER / NEXT_QUARTER
        # The system supports only quote-margined perpetual futures and spot markets.
        # Unified symbols have no delivery-expiry dimension, so accept perpetual contracts only.
        if contract_type not in {"PERPETUAL", "TRADIFI_PERPETUAL"}:
            return False
        symbol = str(raw.get("symbol") or "").strip().upper()
        base = str(raw.get("baseAsset") or "").strip().upper()
        quote = str(raw.get("quoteAsset") or "").strip().upper()
        return bool(symbol and base and quote)

    def _map_market(self, raw):
        raw = raw or {}
        if not self._is_supported_swap_market(raw):
            return None

        native_symbol = str(raw.get("symbol") or "").strip().upper()
        base = str(raw.get("baseAsset") or "").strip().upper()
        quote = str(raw.get("quoteAsset") or "").strip().upper()
        filters = raw.get("filters") or []
        lot_size = self._find_filter(filters, "LOT_SIZE")
        price_filter = self._find_filter(filters, "PRICE_FILTER")
        min_notional_filter = self._find_filter(filters, "MIN_NOTIONAL") or self._find_filter(filters, "NOTIONAL")

        step_size = clean_decimal_str(lot_size.get("stepSize"), "0")
        tick_size = clean_decimal_str(price_filter.get("tickSize"), "0")
        min_qty = to_float(lot_size.get("minQty"), 0.0)
        min_notional = to_float(
            min_notional_filter.get("notional") or min_notional_filter.get("minNotional"),
            0.0,
        )

        if step_size == "0":
            step_size = precision_to_step(raw.get("quantityPrecision"))
        if tick_size == "0":
            tick_size = precision_to_step(raw.get("pricePrecision"))

        return {
            "id": native_symbol,
            "symbol": build_unified_symbol(base, quote, "swap"),
            "base": base,
            "quote": quote,
            "linear": True,
            "spot": False,
            "contractSize": 1.0,
            "precision": {
                "amount": step_size,
                "price": tick_size,
            },
            "limits": {
                "amount": {"min": min_qty},
                "cost": {"min": min_notional},
            },
            "info": raw,
        }

    def _map_order_status(self, raw_status):
        status = str(raw_status or "").strip().upper()
        if status in {"NEW", "PARTIALLY_FILLED"}:
            return "open"
        if status in {"FILLED"}:
            return "closed"
        if status in {"CANCELED", "EXPIRED"}:
            return "canceled"
        if status in {"REJECTED"}:
            return "rejected"
        return status.lower() or "unknown"

    def _map_order(self, raw, symbol=None):
        raw = raw or {}
        mapped_symbol = symbol
        base = ""
        quote = ""
        if not mapped_symbol:
            raw_symbol = str(raw.get("symbol") or "").strip().upper()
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
        amount = to_float(raw.get("origQty"), 0.0)
        filled = to_float(raw.get("executedQty"), 0.0)
        average = to_float(raw.get("avgPrice"), 0.0)
        if average <= 0 and filled > 0:
            quote_filled = to_float(raw.get("cumQuote") or raw.get("cummulativeQuoteQty"), 0.0)
            if quote_filled > 0:
                average = quote_filled / filled
        return {
            "id": str(raw.get("orderId") or raw.get("algoId") or raw.get("id") or ""),
            "symbol": mapped_symbol,
            "base": base,
            "quote": quote,
            "status": self._map_order_status(raw.get("status")),
            "price": to_float(raw.get("price"), 0.0),
            "average": average if average > 0 else None,
            "amount": amount,
            "filled": filled,
            "remaining": max(amount - filled, 0.0) if amount > 0 else 0.0,
            "side": str(raw.get("side") or "").strip().upper(),
            "positionSide": str(raw.get("positionSide") or "").strip().upper(),
            "reduceOnly": bool(raw.get("reduceOnly", False)),
            "info": raw,
        }

    async def load_markets(self):
        if self._markets_loaded:
            return self.markets
        api = self._ensure_futures_api()
        response = await self._call_api(api.exchange_information)
        if callable(response):
            response = self._to_plain(response)
        if not isinstance(response, dict):
            raise Exception(fi18n('ui.backend.text.binance_client_load_markets_001', {'p0': str(type(response).__name__)}))

        rows = response.get("symbols") or []
        if callable(rows):
            rows = self._to_plain(rows)
        if not isinstance(rows, list):
            raise Exception(fi18n('ui.backend.text.binance_client_load_markets_002', {'p0': str(type(rows).__name__)}))

        for idx, row in enumerate(rows):
            row = self._to_plain(row)
            if not isinstance(row, dict):
                raise Exception(fi18n('ui.backend.text.binance_client_load_markets_003', {'p0': str(idx), 'p1': str(type(row).__name__)}))
            market = self._map_market(row)
            if market:
                self._register_market(market)
                self.markets[str(market.get("id") or "").upper()] = market
        self._markets_loaded = True
        return self.markets

    async def fetch_ticker(self, symbol):
        native_symbol = self._native_symbol(symbol)
        api = self._ensure_futures_api()
        ticker = await self._call_api(api.symbol_price_ticker, native_symbol)
        book = await self._call_api(api.symbol_order_book_ticker, native_symbol)
        return {
            "symbol": symbol,
            "last": to_float(ticker.get("price"), 0.0),
            "bid": to_float(book.get("bidPrice"), 0.0),
            "ask": to_float(book.get("askPrice"), 0.0),
            "info": ticker,
        }

    async def fetch_price_types(self, symbol):
        ticker = await self.fetch_ticker(symbol)
        prices = {
            "LAST": to_float(ticker.get("last"), 0.0),
            "BEST_BID": to_float(ticker.get("bid"), 0.0),
            "BEST_ASK": to_float(ticker.get("ask"), 0.0),
        }
        if self.market_type != "spot":
            mark_row = await self.futures_mark_price(symbol)
            prices["MARK"] = to_float(mark_row.get("markPrice"), 0.0)
            prices["INDEX"] = to_float(mark_row.get("indexPrice"), 0.0)
        return {key: value for key, value in prices.items() if value > 0}

    async def fetch_order_book(self, symbol, limit=5, params=None):
        native_symbol = self._native_symbol(symbol)
        api = self._ensure_futures_api()
        row = await self._call_api(api.order_book, native_symbol, int(limit or 5))
        return {
            "symbol": symbol,
            "bids": [[to_float(px), to_float(qty)] for px, qty in row.get("bids") or []],
            "asks": [[to_float(px), to_float(qty)] for px, qty in row.get("asks") or []],
            "timestamp": int(row.get("E") or row.get("T") or row.get("lastUpdateId") or 0) or None,
            "info": row,
        }

    async def fetch_funding_rate(self, symbol):
        row = await self.futures_mark_price(symbol=symbol)
        return {
            "symbol": symbol,
            "fundingRate": to_float(row.get("lastFundingRate"), None),
            "info": row,
        }

    async def fetch_open_interest(self, symbol):
        row = await self.futures_open_interest(symbol=symbol)
        return {
            "symbol": symbol,
            "openInterestAmount": to_float(row.get("openInterest"), 0.0),
            "info": row,
        }

    async def fetch_ohlcv(self, symbol, timeframe="1m", limit=100):
        api = self._ensure_futures_api()
        rows = await self._call_api(
            api.kline_candlestick_data,
            self._native_symbol(symbol),
            str(timeframe or "1m"),
            None,
            None,
            int(limit or 100),
        )
        parsed = []
        for row in rows or []:
            if not isinstance(row, (list, tuple)) or len(row) < 8:
                continue
            parsed.append(
                build_alert_volume_ohlcv_row(
                    "binance",
                    "FUTURES",
                    row[0],
                    row[1],
                    row[2],
                    row[3],
                    row[4],
                    base_volume=row[5],
                    quote_volume=row[7],
                )
            )
        return parsed

    async def fetch_positions(self, symbols=None, params=None):
        await self.load_markets()
        api = self._ensure_futures_api()
        symbol = None
        if symbols:
            symbol = self._native_symbol(symbols[0])
        rows = await self._call_api(api.position_information_v3, symbol, self._payload_recv_window(params))
        if callable(rows):
            rows = self._to_plain(rows)
        if not isinstance(rows, list):
            rows = [rows] if rows else []

        positions = []
        for idx, row in enumerate(rows):
            row = self._to_plain(row)
            if not isinstance(row, dict):
                raise Exception(fi18n('ui.backend.text.binance_client_fetch_positions_001', {'p0': str(idx), 'p1': str(type(row).__name__)}))
            raw_symbol = str((row or {}).get("symbol") or "").strip().upper()
            if not raw_symbol:
                continue
            try:
                market = self.market(raw_symbol)
            except Exception:
                continue
            if not isinstance(market, dict):
                raise Exception(fi18n('ui.backend.text.binance_client_fetch_positions_002', {'p0': str(type(market).__name__)}))

            amount = to_float(row.get("positionAmt"), 0.0)
            if amount == 0:
                continue

            position_side = str(row.get("positionSide") or "").strip().upper()
            if position_side == "LONG":
                side = "long"
            elif position_side == "SHORT":
                side = "short"
            else:
                side = "long" if amount > 0 else "short"

            positions.append(
                {
                    "symbol": market["symbol"],
                    "side": side,
                    "contracts": abs(amount),
                    "entryPrice": to_float(row.get("entryPrice"), 0.0),
                    "info": row,
                }
            )
        return positions

    async def fetch_balance(self, asset=None):
        api = self._ensure_futures_api()
        rows = await self._call_api(api.futures_account_balance_v3)
        if callable(rows):
            rows = self._to_plain(rows)
        if not isinstance(rows, list):
            rows = [rows] if rows else []
        asset_filter = str(asset or "").strip().upper()
        if asset_filter:
            filtered_rows = []
            for row in rows:
                plain_row = self._to_plain(row) if row is not None else {}
                if not isinstance(plain_row, dict):
                    continue
                if str(plain_row.get("asset") or "").strip().upper() == asset_filter:
                    filtered_rows.append(plain_row)
            rows = filtered_rows
        balances = {}
        for idx, row in enumerate(rows):
            row = self._to_plain(row)
            if not isinstance(row, dict):
                raise Exception(fi18n('ui.backend.text.binance_client_fetch_balance_001', {'p0': str(idx), 'p1': str(type(row).__name__)}))
            asset = str((row or {}).get("asset") or "").strip().upper()
            if not asset:
                continue
            balances[asset] = {
                "free": to_float(row.get("availableBalance"), 0.0),
                "used": max(
                    to_float(row.get("balance"), 0.0) - to_float(row.get("availableBalance"), 0.0),
                    0.0,
                ),
                "total": to_float(row.get("balance"), 0.0),
                "info": row,
            }
        return {"info": rows, "total": balances}

    async def set_leverage(self, symbol, leverage):
        if self.market_type == "spot":
            raise Exception(fi18n('ui.backend.text.binance_client_set_leverage_001'))

        await self.load_markets()
        leverage_value, _ = self._normalize_positive_integer_text(leverage, field_name=fi18n('ui.backend.text.binance_client_set_leverage_002'))
        api = self._ensure_futures_api()
        try:
            if hasattr(api, "change_initial_leverage"):
                return await self._call_api(
                    api.change_initial_leverage,
                    self._native_symbol(symbol),
                    leverage_value,
                    5000,
                )
            return await self._signed_request(
                "/fapi/v1/leverage",
                method="POST",
                body_params={
                    "symbol": self._native_symbol(symbol),
                    "leverage": leverage_value,
                    "recvWindow": self.DEFAULT_RECV_WINDOW,
                },
            )
        except Exception as exc:
            if self._is_nonfatal_leverage_message(exc):
                return {"symbol": self._native_symbol(symbol), "leverage": leverage_value, "noop": True}
            raise

    async def create_order(self, symbol, type, side, amount, price=None, params=None):
        payload = dict(params or {})
        payload["symbol"] = self._native_symbol(symbol)
        payload["side"] = str(side or "").strip().upper()
        payload["type"] = str(type or "").strip().upper()
        if amount not in [None, ""]:
            payload["quantity"] = clean_decimal_str(amount, "0")
        if price not in [None, ""]:
            payload["price"] = clean_decimal_str(price, "0")

        if "algoType" in payload:
            raw = await self.create_algo_order(**payload)
        else:
            raw = await self.futures_create_order(**payload)
        return self._map_order(raw, symbol=symbol)

    async def edit_order(self, id, symbol, type, side, amount, price, params=None):
        payload = dict(params or {})
        payload.update(
            {
                "symbol": self._native_symbol(symbol),
                "orderId": int(id),
                "side": str(side or "").strip().upper(),
                "quantity": clean_decimal_str(amount, "0"),
                "price": clean_decimal_str(price, "0"),
            }
        )
        raw = await self.futures_modify_order(**payload)
        return self._map_order(raw, symbol=symbol)

    async def cancel_order(self, order_id, symbol, params=None):
        payload = dict(params or {})
        payload.update({"symbol": self._native_symbol(symbol), "orderId": int(order_id)})
        raw = await self.futures_cancel_order(**payload)
        return self._map_order(raw, symbol=symbol)

    async def fetch_order(self, order_id, symbol, params=None):
        payload = dict(params or {})
        payload.update({"symbol": self._native_symbol(symbol), "orderId": int(order_id)})
        raw = await self.futures_get_order(**payload)
        return self._map_order(raw, symbol=symbol)

    async def fetch_my_trades(self, symbol=None, params=None):
        payload = dict(params or {})
        api = self._ensure_futures_api()
        rows = await self._call_api(
            api.account_trade_list,
            self._native_symbol(symbol) if symbol else self._payload_value(payload, "symbol"),
            self._payload_int(payload, "orderId", "order_id"),
            self._payload_int(payload, "startTime", "start_time"),
            self._payload_int(payload, "endTime", "end_time"),
            self._payload_int(payload, "fromId", "from_id"),
            self._payload_int(payload, "limit"),
            self._payload_recv_window(payload),
        )
        if callable(rows):
            rows = self._to_plain(rows)
        if not isinstance(rows, list):
            rows = [rows] if rows else []
        trades = []
        for row in rows:
            qty = abs(to_float(row.get("qty"), 0.0))
            price = to_float(row.get("price"), 0.0)
            if qty <= 0:
                continue
            trades.append(
                {
                    "id": str(row.get("id") or ""),
                    "order": str(row.get("orderId") or ""),
                    "symbol": symbol,
                    "amount": qty,
                    "price": price,
                    "info": row,
                }
            )
        return trades

    async def futures_exchange_info(self, **params):
        api = self._ensure_futures_api()
        return await self._call_api(api.exchange_information)

    async def futures_symbol_ticker(self, symbol):
        api = self._ensure_futures_api()
        return await self._call_api(api.symbol_price_ticker, self._native_symbol(symbol))

    async def futures_mark_price(self, symbol):
        api = self._ensure_futures_api()
        return await self._call_api(api.mark_price, self._native_symbol(symbol))

    async def futures_open_interest(self, symbol):
        api = self._ensure_futures_api()
        return await self._call_api(api.open_interest, self._native_symbol(symbol))

    async def futures_klines(self, symbol, interval, limit=100):
        api = self._ensure_futures_api()
        return await self._call_api(
            api.kline_candlestick_data,
            self._native_symbol(symbol),
            interval,
            None,
            None,
            int(limit or 100),
        )

    async def futures_order_book(self, symbol, limit=5):
        api = self._ensure_futures_api()
        return await self._call_api(api.order_book, self._native_symbol(symbol), int(limit or 5))

    async def futures_open_orders(self, symbol=None):
        payload = {}
        if symbol:
            payload["symbol"] = self._native_symbol(symbol)
        rows = await self._signed_request("/fapi/v1/openOrders", query_params=payload)
        if callable(rows):
            rows = self._to_plain(rows)
        if isinstance(rows, list):
            return [self._to_plain(one) for one in rows]
        rows = self._to_plain(rows)
        return [rows] if rows else []

    async def fetch_open_orders(self, symbol=None, params=None):
        await self.load_markets()
        rows = await self.futures_open_orders(symbol=symbol)
        orders = []
        for row in rows or []:
            raw_symbol = str((row or {}).get("symbol") or "").strip().upper()
            mapped_symbol = symbol
            if not mapped_symbol and raw_symbol:
                try:
                    mapped_symbol = self.market(raw_symbol).get("symbol")
                except Exception:
                    base, quote = split_symbol(raw_symbol)
                    if base and quote:
                        mapped_symbol = build_unified_symbol(base, quote, self.market_type)
            orders.append(self._map_order(row, symbol=mapped_symbol))
        return orders

    async def futures_position_information(self, symbol=None):
        api = self._ensure_futures_api()
        rows = await self._call_api(
            api.position_information_v3,
            self._native_symbol(symbol) if symbol else None,
            None,
        )
        if callable(rows):
            rows = self._to_plain(rows)
        if isinstance(rows, list):
            return [self._to_plain(one) for one in rows]
        rows = self._to_plain(rows)
        return [rows] if rows else []

    async def futures_account_balance_v3(self):
        api = self._ensure_futures_api()
        rows = await self._call_api(api.futures_account_balance_v3)
        if isinstance(rows, list):
            return rows
        return [rows] if rows else []

    async def futures_create_order(self, **params):
        payload = dict(params or {})
        api = self._ensure_futures_api()
        client_id = None
        if not self._payload_value(payload, "newClientOrderId", "new_client_order_id"):
            client_id = payload["newClientOrderId"] = uuid4().hex

        async def lookup():
            row = await self.futures_get_order(symbol=payload["symbol"], origClientOrderId=client_id)
            if row.get("clientOrderId") == client_id and row.get("orderId"):
                return row

        async def submit():
            return await self._call_api(
                api.new_order,
                symbol=self._native_symbol(self._payload_value(payload, "symbol")),
                side=self._payload_value(payload, "side"),
                type=self._payload_value(payload, "type"),
                position_side=self._payload_value(payload, "positionSide", "position_side"),
                time_in_force=self._payload_value(payload, "timeInForce", "time_in_force"),
                quantity=self._payload_decimal_text(payload, "quantity"),
                reduce_only=self._payload_flag(payload, "reduceOnly", "reduce_only"),
                price=self._payload_decimal_text(payload, "price"),
                new_client_order_id=self._payload_value(payload, "newClientOrderId", "new_client_order_id"),
                new_order_resp_type=self._payload_value(payload, "newOrderRespType", "new_order_resp_type"),
                price_match=self._payload_value(payload, "priceMatch", "price_match"),
                self_trade_prevention_mode=self._payload_value(payload, "selfTradePreventionMode", "self_trade_prevention_mode"),
                good_till_date=self._payload_int(payload, "goodTillDate", "good_till_date"),
                recv_window=self._payload_recv_window(payload),
            )

        return await submit_with_lookup(
            submit, lookup, client_id, missing=lambda row: not row or not row.get("orderId"),
        )

    async def futures_get_order(self, **params):
        payload = dict(params or {})
        api = self._ensure_futures_api()
        return await self._call_api(
            api.query_order,
            self._native_symbol(self._payload_value(payload, "symbol")),
            self._payload_int(payload, "orderId", "order_id"),
            self._payload_value(payload, "origClientOrderId", "orig_client_order_id"),
            self._payload_recv_window(payload),
        )

    async def futures_cancel_order(self, **params):
        payload = dict(params or {})
        api = self._ensure_futures_api()
        return await self._call_api(
            api.cancel_order,
            self._native_symbol(self._payload_value(payload, "symbol")),
            self._payload_int(payload, "orderId", "order_id"),
            self._payload_value(payload, "origClientOrderId", "orig_client_order_id"),
            self._payload_recv_window(payload),
        )

    async def futures_modify_order(self, **params):
        payload = dict(params or {})
        api = self._ensure_futures_api()
        return await self._call_api(
            api.modify_order,
            symbol=self._native_symbol(self._payload_value(payload, "symbol")),
            side=self._payload_value(payload, "side"),
            quantity=self._payload_decimal_text(payload, "quantity"),
            price=self._payload_decimal_text(payload, "price"),
            order_id=self._payload_int(payload, "orderId", "order_id"),
            orig_client_order_id=self._payload_value(payload, "origClientOrderId", "orig_client_order_id"),
            price_match=self._payload_value(payload, "priceMatch", "price_match"),
            recv_window=self._payload_recv_window(payload),
        )

    async def create_algo_order(self, **params):
        payload = dict(params or {})
        api = self._ensure_futures_api()
        return await self._call_api(
            api.new_algo_order,
            self._payload_value(payload, "algoType", "algo_type"),
            self._native_symbol(self._payload_value(payload, "symbol")),
            self._payload_value(payload, "side"),
            self._payload_value(payload, "type"),
            self._payload_value(payload, "positionSide", "position_side"),
            self._payload_value(payload, "timeInForce", "time_in_force"),
            self._payload_decimal_text(payload, "quantity"),
            self._payload_decimal_text(payload, "price"),
            self._payload_decimal_text(payload, "triggerPrice", "trigger_price"),
            self._payload_value(payload, "workingType", "working_type"),
            self._payload_value(payload, "priceMatch", "price_match"),
            self._payload_flag(payload, "closePosition", "close_position"),
            self._payload_flag(payload, "priceProtect", "price_protect"),
            self._payload_flag(payload, "reduceOnly", "reduce_only"),
            self._payload_decimal_text(payload, "activatePrice", "activate_price"),
            self._payload_decimal_text(payload, "callbackRate", "callback_rate"),
            self._payload_value(payload, "clientAlgoId", "client_algo_id"),
            self._payload_value(payload, "newOrderRespType", "new_order_resp_type"),
            self._payload_value(payload, "selfTradePreventionMode", "self_trade_prevention_mode"),
            self._payload_int(payload, "goodTillDate", "good_till_date"),
            self._payload_recv_window(payload),
        )

    async def query_algo_order(self, algo_id=None, client_algo_id=None, **params):
        payload = dict(params or {})
        api = self._ensure_futures_api()
        return await self._call_api(
            api.query_algo_order,
            algo_id if algo_id not in [None, ""] else self._payload_int(payload, "algoId", "algo_id"),
            client_algo_id if client_algo_id not in [None, ""] else self._payload_value(payload, "clientAlgoId", "client_algo_id"),
            self._payload_recv_window(payload),
        )

    async def query_all_algo_open_orders(self, **params):
        payload = dict(params or {})
        api = self._ensure_futures_api()
        return await self._call_api(
            api.current_all_algo_open_orders,
            self._payload_value(payload, "algoType", "algo_type"),
            self._native_symbol(self._payload_value(payload, "symbol")) if self._payload_value(payload, "symbol") not in [None, ""] else None,
            self._payload_int(payload, "algoId", "algo_id"),
            self._payload_recv_window(payload),
        )

    async def cancel_algo_order(self, algo_id=None, client_algo_id=None, **params):
        payload = dict(params or {})
        api = self._ensure_futures_api()
        return await self._call_api(
            api.cancel_algo_order,
            algo_id if algo_id not in [None, ""] else self._payload_int(payload, "algoId", "algo_id"),
            client_algo_id if client_algo_id not in [None, ""] else self._payload_value(payload, "clientAlgoId", "client_algo_id"),
            self._payload_recv_window(payload),
        )

    async def query_current_algo_open_orders_future_algo(self, recv_window=None):
        api = self._ensure_algo_api()
        return await self._call_api(
            api.query_current_algo_open_orders_future_algo,
            self._payload_recv_window({"recvWindow": recv_window}),
        )
