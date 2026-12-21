
from main_app.frontend_i18n import frontend_i18n as fi18n
import importlib
from uuid import uuid4
from exchanges.order_recovery import submit_with_lookup

from .bybit_account_assets import BybitAccountAssetsMixin
from .base import BaseNativeClient, build_unified_symbol, clean_decimal_str, split_symbol, to_float
from strategies.alert_volume_utils import build_alert_volume_ohlcv_row


class BybitClientBase(BybitAccountAssetsMixin, BaseNativeClient):
    DEFAULT_RECV_WINDOW = 60000
    MAX_PAGINATION_PAGES = 200

    async def _prepare_market_access(self):
        pass

    async def _prepare_order_payload(self, payload, symbol, side):
        pass

    def _validate_trading_stop(self, payload):
        pass

    def _resolve_order_symbol(self, raw, symbol):
        raise NotImplementedError

    def _resolve_execution_symbol(self, raw, symbol):
        return symbol

    def __init__(self, api_key="", api_secret="", market_type="swap", demo=False, testnet=False):
        super().__init__("bybit", market_type=market_type)
        self.api_key = str(api_key or "").strip()
        self.api_secret = str(api_secret or "").strip()
        self.demo = bool(demo)
        self.testnet = bool(testnet)
        self._session = None
        self._public_session = None

    def _http_cls(self):
        module = importlib.import_module("pybit.unified_trading")
        return module.HTTP

    def _ensure_session(self, with_auth=True):
        if with_auth:
            if self._session is None:
                http_cls = self._http_cls()
                self._session = http_cls(
                    testnet=self.testnet,
                    demo=self.demo,
                    api_key=self.api_key or None,
                    api_secret=self.api_secret or None,
                    recv_window=self.DEFAULT_RECV_WINDOW,
                    force_retry=False,
                )
                self._register_closer(getattr(self._session, "client", None))
            return self._session

        if self._public_session is None:
            http_cls = self._http_cls()
            self._public_session = http_cls(testnet=self.testnet, demo=self.demo)
            self._register_closer(getattr(self._public_session, "client", None))
        return self._public_session

    def _category(self):
        return "spot" if self.market_type == "spot" else "linear"

    def _contract_type(self, raw):
        return str((raw or {}).get("contractType") or (raw or {}).get("contract_type") or "").strip()

    def _is_supported_swap_market(self, raw):
        if self.market_type == "spot":
            return True

        contract_type = self._contract_type(raw)
        if contract_type:
            return contract_type == "LinearPerpetual"

        native = str((raw or {}).get("symbol") or "").strip().upper()
        if "-" in native:
            return False

        delivery_time = to_float((raw or {}).get("deliveryTime") or (raw or {}).get("delivery_time"), 0.0)
        if delivery_time > 0:
            return False

        return True

    def _map_market(self, raw):
        if not self._is_supported_swap_market(raw):
            return None

        base = str(raw.get("baseCoin") or "").strip().upper()
        quote = str(raw.get("quoteCoin") or raw.get("settleCoin") or "").strip().upper()
        native = str(raw.get("symbol") or "").strip().upper()
        if not native or not base or not quote:
            return None

        lot = raw.get("lotSizeFilter") or {}
        price_filter = raw.get("priceFilter") or {}
        if self.market_type == "spot":
            amount_step = (
                lot.get("basePrecision")
                or lot.get("minOrderQty")
                or "0"
            )
            min_notional = to_float(lot.get("minOrderAmt"), 0.0)
        else:
            amount_step = lot.get("qtyStep") or lot.get("minOrderQty") or "0"
            min_notional = to_float(lot.get("minNotionalValue"), 0.0)

        market = {
            "id": native,
            "symbol": build_unified_symbol(base, quote, self.market_type),
            "base": base,
            "quote": quote,
            "linear": self.market_type != "spot",
            "spot": self.market_type == "spot",
            "contractSize": 1.0,
            "precision": {
                "amount": str(amount_step),
                "price": str(price_filter.get("tickSize") or "0"),
            },
            "limits": {
                "cost": {"min": min_notional},
                "amount": {"min": to_float(lot.get("minOrderQty"), 0.0)},
            },
            "contractType": self._contract_type(raw),
            "info": raw,
        }
        return market

    def _map_position_side(self, raw):
        side_raw = str((raw or {}).get("side") or "").strip().lower()
        if side_raw == "buy":
            return "long"
        if side_raw == "sell":
            return "short"

        pos_idx = int(to_float((raw or {}).get("positionIdx"), -1))
        if pos_idx == 1:
            return "long"
        if pos_idx == 2:
            return "short"
        return ""

    def _position_entry_price(self, raw):
        return to_float(
            (raw or {}).get("avgPrice") or (raw or {}).get("sessionAvgPrice"),
            0.0,
        )

    async def load_markets(self):
        if self._markets_loaded:
            return self.markets

        session = self._ensure_session(with_auth=False)
        cursor = None
        seen_cursors = set()
        page_count = 0
        while True:
            query = {"category": self._category(), "limit": 1000}
            if cursor:
                query["cursor"] = cursor
            response = await self._call(session.get_instruments_info, **query)
            result = response.get("result") or {}
            rows = result.get("list") or []
            for row in rows:
                market = self._map_market(row)
                if market:
                    self._register_market(market)
            cursor = str(result.get("nextPageCursor") or "").strip()
            page_count += 1
            if not cursor or cursor in seen_cursors or page_count >= self.MAX_PAGINATION_PAGES:
                break
            seen_cursors.add(cursor)

        self._markets_loaded = True
        return self.markets

    def _interval_to_native(self, timeframe):
        mapping = {
            "1m": "1",
            "3m": "3",
            "5m": "5",
            "15m": "15",
            "30m": "30",
            "1h": "60",
            "2h": "120",
            "4h": "240",
            "6h": "360",
            "12h": "720",
            "1d": "D",
            "1w": "W",
            "1M": "M",
        }
        return mapping.get(str(timeframe or "").strip(), str(timeframe or "").strip())

    def _map_order_status(self, raw_status):
        status = str(raw_status or "").strip().lower()
        if status in {"new", "created", "partiallyfilled", "partially_filled"}:
            return "open"
        if status in {"filled"}:
            return "closed"
        if status in {"cancelled", "canceled", "deactivated", "partiallyfilledcanceled"}:
            return "canceled"
        if status in {"rejected"}:
            return "rejected"
        if status in {"untriggered", "triggered"}:
            return status
        return status or "unknown"

    def _normalize_return_tif(self, raw_value):
        tif = str(raw_value or "").strip().upper().replace("-", "_")
        if tif in {"IOC", "FOK", "GTC"}:
            return tif
        if tif in {"POSTONLY", "POST_ONLY", "PO", "GTX"}:
            return "PO"
        return str(raw_value or "").strip().upper() or None

    def _map_order(self, raw, symbol=None):
        raw = raw or {}
        order_id = raw.get("orderId") or raw.get("stopOrderId") or raw.get("id")
        qty = to_float(raw.get("qty") or raw.get("orderQty"), 0.0)
        filled = to_float(raw.get("cumExecQty") or raw.get("cumFilledQty"), 0.0)
        average = to_float(raw.get("avgPrice"), 0.0)
        if average <= 0:
            exec_value = to_float(raw.get("cumExecValue"), 0.0)
            if exec_value > 0 and filled > 0:
                average = exec_value / filled
        price = to_float(raw.get("price"), 0.0)
        mapped_symbol = self._resolve_order_symbol(raw, symbol)

        raw_status = raw.get("orderStatus") or raw.get("stopOrderStatus") or raw.get("status")
        mapped_status = self._map_order_status(raw_status)
        time_in_force = self._normalize_return_tif(raw.get("timeInForce") or raw.get("time_in_force"))
        raw_cancel_reason = raw.get("cancelType") or raw.get("rejectReason") or raw.get("cancelReason")
        cancel_reason = None
        cancel_type_norm = str(raw.get("cancelType") or "").strip().lower()
        if (
            mapped_status == "canceled"
            and time_in_force in {"IOC", "FOK"}
            and cancel_type_norm not in {"cancelbyuser", "cancel_by_user", "user"}
        ):
            cancel_reason = time_in_force

        return {
            "id": str(order_id) if order_id not in [None, ""] else None,
            "symbol": mapped_symbol,
            "status": mapped_status,
            "raw_status": cancel_reason or str(raw_status or "").strip().upper(),
            "exchange_status": str(raw_status or "").strip().upper(),
            "time_in_force": time_in_force,
            "cancel_reason": cancel_reason or raw_cancel_reason,
            "price": price,
            "average": average if average > 0 else None,
            "amount": qty,
            "filled": filled,
            "remaining": max(qty - filled, 0.0) if qty > 0 else 0.0,
            "side": str(raw.get("side") or "").strip().lower(),
            "positionIdx": raw.get("positionIdx"),
            "reduceOnly": bool(raw.get("reduceOnly", False)),
            "triggerPrice": to_float(raw.get("triggerPrice"), 0.0),
            "info": raw,
        }

    async def fetch_ticker(self, symbol):
        await self._prepare_market_access()
        session = self._ensure_session(with_auth=False)
        response = await self._call(
            session.get_tickers,
            category=self._category(),
            symbol=self._native_symbol(symbol),
        )
        row = ((response.get("result") or {}).get("list") or [{}])[0]
        return {
            "symbol": symbol,
            "last": to_float(row.get("lastPrice"), 0.0),
            "bid": to_float(row.get("bid1Price"), 0.0),
            "ask": to_float(row.get("ask1Price"), 0.0),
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
            prices["MARK"] = to_float(info.get("markPrice"), 0.0)
            prices["INDEX"] = to_float(info.get("indexPrice"), 0.0)
        return {key: value for key, value in prices.items() if value > 0}

    async def fetch_order_book(self, symbol, limit=5, params=None):
        await self._prepare_market_access()
        session = self._ensure_session(with_auth=False)
        response = await self._call(
            session.get_orderbook,
            category=self._category(),
            symbol=self._native_symbol(symbol),
            limit=int(limit or 5),
        )
        result = response.get("result") or {}
        asks = result.get("a") or result.get("asks") or []
        bids = result.get("b") or result.get("bids") or []
        return {
            "symbol": symbol,
            "bids": [[to_float(px), to_float(sz)] for px, sz, *_ in bids],
            "asks": [[to_float(px), to_float(sz)] for px, sz, *_ in asks],
            "timestamp": int(result.get("ts") or 0) or None,
            "info": result,
        }

    async def fetch_funding_rate(self, symbol):
        ticker = await self.fetch_ticker(symbol)
        info = ticker.get("info") or {}
        return {
            "symbol": symbol,
            "fundingRate": to_float(info.get("fundingRate"), None),
            "info": info,
        }

    async def fetch_open_interest(self, symbol):
        ticker = await self.fetch_ticker(symbol)
        info = ticker.get("info") or {}
        return {
            "symbol": symbol,
            "openInterestAmount": to_float(info.get("openInterest"), 0.0),
            "openInterestValue": to_float(info.get("openInterestValue"), 0.0),
            "info": info,
        }

    async def fetch_ohlcv(self, symbol, timeframe="1m", limit=100):
        await self._prepare_market_access()
        session = self._ensure_session(with_auth=False)
        response = await self._call(
            session.get_kline,
            category=self._category(),
            symbol=self._native_symbol(symbol),
            interval=self._interval_to_native(timeframe),
            limit=int(limit or 100),
        )
        rows = ((response.get("result") or {}).get("list") or [])
        parsed = []
        for row in rows:
            if len(row) < 7:
                continue
            parsed.append(
                build_alert_volume_ohlcv_row(
                    "bybit",
                    "SPOT" if self.market_type == "spot" else "FUTURES",
                    row[0],
                    row[1],
                    row[2],
                    row[3],
                    row[4],
                    base_volume=row[5],
                    quote_volume=row[6],
                )
            )
        parsed.sort(key=lambda item: item[0])
        return parsed

    async def fetch_positions(self, symbols=None, params=None):
        if self.market_type == "spot":
            return []
        rows = await self.fetch_position_rows(symbol=(symbols or [None])[0], params=params)
        positions = []
        for row in rows:
            size = to_float(row.get("size"), 0.0)
            if size == 0:
                continue
            side = self._map_position_side(row)
            if not side:
                continue
            native = str(row.get("symbol") or "").strip().upper()
            market = None
            try:
                market = self.market(native)
            except Exception:
                market = None
            if not market and self.market_type != "spot":
                continue
            unified = market["symbol"] if market else build_unified_symbol(*split_symbol(native), self.market_type)
            positions.append(
                {
                    "symbol": unified,
                    "contracts": abs(size),
                    "side": side,
                    "entryPrice": self._position_entry_price(row),
                    "info": row,
                }
            )
        return positions

    async def fetch_position_rows(self, symbol=None, params=None):
        if self.market_type == "spot":
            return []
        await self.load_markets()
        session = self._ensure_session(with_auth=True)
        params = dict(params or {})
        category = str(params.pop("category", "linear")).strip() or "linear"

        async def _fetch_rows(query):
            merged_query = {"category": category}
            for key, value in params.items():
                if value is not None:
                    merged_query[key] = value
            for key, value in query.items():
                if value is not None:
                    merged_query[key] = value

            rows = []
            cursor = ""
            seen_cursors = set()
            page_count = 0
            while True:
                if cursor:
                    merged_query["cursor"] = cursor
                else:
                    merged_query.pop("cursor", None)
                response = await self._call(session.get_positions, **merged_query)
                result = response.get("result") or {}
                rows.extend(result.get("list") or [])
                if merged_query.get("symbol"):
                    break
                cursor = str(result.get("nextPageCursor") or "").strip()
                page_count += 1
                if not cursor or cursor in seen_cursors or page_count >= self.MAX_PAGINATION_PAGES:
                    break
                seen_cursors.add(cursor)
            return rows

        rows = []
        if symbol:
            rows = await _fetch_rows({"symbol": self._native_symbol(symbol)})
        else:
            settle_candidates = []
            if params.get("settleCoin"):
                settle_candidates = [str(params.get("settleCoin")).strip().upper()]
            elif category == "linear":
                settle_candidates = ["USDT", "USDC"]
            else:
                settle_candidates = [None]

            seen_keys = set()
            for settle_coin in settle_candidates:
                part_rows = await _fetch_rows({"settleCoin": settle_coin} if settle_coin else {})
                for row in part_rows:
                    unique_key = (
                        str(row.get("symbol") or "").upper(),
                        str(row.get("side") or "").upper(),
                        str(row.get("positionIdx") or ""),
                    )
                    if unique_key in seen_keys:
                        continue
                    seen_keys.add(unique_key)
                    rows.append(row)

        return rows

    async def fetch_balance(self, asset=None):
        session = self._ensure_session(with_auth=True)
        coin = str(asset or "").strip().upper()
        query = {"accountType": "UNIFIED"}
        if coin:
            query["coin"] = coin
        response = await self._call(session.get_wallet_balance, **query)
        result = (response or {}).get("result") or {}
        rows = result.get("list") or []
        balance = {"total": {}, "free": {}, "used": {}, "info": rows}
        if not rows:
            return balance
        coins = rows[0].get("coin") or []
        for coin in coins:
            asset = str(coin.get("coin") or "").strip().upper()
            if not asset:
                continue
            free = to_float(coin.get("walletBalance") or coin.get("free"), 0.0)
            locked = to_float(coin.get("locked") or coin.get("used"), 0.0)
            total = to_float(coin.get("walletBalance") or free + locked, free + locked)
            balance[asset] = {"free": free, "used": locked, "total": total}
            balance["total"][asset] = total
            balance["free"][asset] = free
            balance["used"][asset] = locked
        return balance

    async def set_leverage(self, symbol, leverage):
        if self.market_type == "spot":
            raise Exception(fi18n('ui.backend.text.bybit_client_set_leverage_001'))

        await self.load_markets()
        _, leverage_text = self._normalize_positive_number_text(leverage, field_name=fi18n('ui.backend.text.binance_client_set_leverage_002'))
        session = self._ensure_session(with_auth=True)
        try:
            response = await self._call(
                session.set_leverage,
                category=self._category(),
                symbol=self._native_symbol(symbol),
                buyLeverage=leverage_text,
                sellLeverage=leverage_text,
            )
        except Exception as exc:
            if str(getattr(exc, "status_code", "")) == "110043" and self._is_nonfatal_leverage_message(str(exc)):
                return {"retCode": 110043}
            raise
        ret_code = str(response.get("retCode") or response.get("ret_code") or "").strip()
        ret_msg = str(response.get("retMsg") or response.get("ret_msg") or response.get("retExtInfo") or "").strip()
        if ret_code not in {"", "0"} and ret_code != "110043":
            raise Exception(fi18n('ui.backend.text.bybit_client_set_leverage_002', {'p0': str(ret_code), 'p1': str(ret_msg or response)}))
        if ret_code == "110043" and not self._is_nonfatal_leverage_message(ret_msg):
            raise Exception(fi18n('ui.backend.text.bybit_client_set_leverage_002', {'p0': str(ret_code), 'p1': str(ret_msg or response)}))
        return response

    async def fetch_open_orders(self, symbol=None, params=None):
        await self.load_markets()
        session = self._ensure_session(with_auth=True)
        category = self._category()
        query = {"category": category}
        if params:
            for key, value in params.items():
                if value is not None:
                    query[key] = value

        async def _fetch_rows(extra_query=None):
            merged_query = dict(query)
            if extra_query:
                for key, value in extra_query.items():
                    if value is not None:
                        merged_query[key] = value
            rows = []
            seen_cursors = set()
            for _ in range(self.MAX_PAGINATION_PAGES):
                response = await self._call(session.get_open_orders, **merged_query)
                result = response.get("result") or {}
                rows.extend(result.get("list") or [])
                cursor = str(result.get("nextPageCursor") or "").strip()
                if not cursor or cursor in seen_cursors:
                    break
                seen_cursors.add(cursor)
                merged_query["cursor"] = cursor
            return rows

        rows = []
        if symbol:
            rows = await _fetch_rows({"symbol": self._native_symbol(symbol)})
        else:
            settle_candidates = []
            if query.get("settleCoin"):
                settle_candidates = [str(query.get("settleCoin")).strip().upper()]
            elif category == "linear":
                settle_candidates = ["USDT", "USDC"]
            else:
                settle_candidates = [None]

            seen_keys = set()
            for settle_coin in settle_candidates:
                part_rows = await _fetch_rows({"settleCoin": settle_coin} if settle_coin else {})
                for row in part_rows:
                    unique_key = (
                        str(row.get("orderId") or row.get("order_id") or row.get("id") or "").strip(),
                        str(row.get("symbol") or "").strip().upper(),
                        str(row.get("orderLinkId") or row.get("order_link_id") or "").strip(),
                    )
                    if unique_key in seen_keys:
                        continue
                    seen_keys.add(unique_key)
                    rows.append(row)
        return [self._map_order(row, symbol=symbol) for row in rows]

    async def fetch_order(self, order_id, symbol, params=None):
        await self._prepare_market_access()
        session = self._ensure_session(with_auth=True)
        query = {
            "category": self._category(),
            "symbol": self._native_symbol(symbol),
            "orderId": str(order_id),
        }
        if params:
            for key, value in params.items():
                if value is not None:
                    query[key] = value

        response = await self._call(session.get_open_orders, **query)
        rows = ((response.get("result") or {}).get("list") or [])
        if rows:
            return self._map_order(rows[0], symbol=symbol)

        response = await self._call(session.get_order_history, **query)
        rows = ((response.get("result") or {}).get("list") or [])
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

    async def fetch_my_trades(self, symbol=None, params=None):
        await self._prepare_market_access()
        session = self._ensure_session(with_auth=True)
        query = {"category": self._category()}
        if symbol:
            query["symbol"] = self._native_symbol(symbol)
        if params:
            for key, value in params.items():
                if value is not None:
                    query[key] = value
        rows = []
        cursor = str(query.pop("cursor", "") or "").strip()
        seen_cursors = set()
        page_count = 0
        while True:
            request = dict(query)
            if cursor:
                request["cursor"] = cursor
            response = await self._call(session.get_executions, **request)
            result = response.get("result") or {}
            rows.extend(result.get("list") or [])
            cursor = str(result.get("nextPageCursor") or "").strip()
            page_count += 1
            if not cursor or cursor in seen_cursors or page_count >= self.MAX_PAGINATION_PAGES:
                break
            seen_cursors.add(cursor)
        trades = []
        for row in rows:
            trades.append(
                {
                    "id": row.get("execId"),
                    "order": row.get("orderId"),
                    "timestamp": to_float(row.get("execTime"), 0.0),
                    "symbol": self._resolve_execution_symbol(row, symbol),
                    "price": to_float(row.get("execPrice"), 0.0),
                    "amount": to_float(row.get("execQty"), 0.0),
                    "cost": to_float(row.get("execValue"), 0.0),
                    "side": str(row.get("side") or "").lower(),
                    "info": row,
                }
            )
        return trades

    def _map_time_in_force(self, raw_value):
        tif = str(raw_value or "").strip().upper()
        if tif in {"PO", "POST_ONLY", "POSTONLY", "GTX"}:
            return "PostOnly"
        if tif == "IOC":
            return "IOC"
        if tif == "FOK":
            return "FOK"
        return "GTC"

    async def create_order(self, symbol, type, side, amount, price=None, params=None):
        await self._prepare_market_access()
        session = self._ensure_session(with_auth=True)
        params = dict(params or {})
        payload = {
            "category": self._category(),
            "symbol": self._native_symbol(symbol),
            "side": str(side or "").strip().title(),
            "orderType": "Market" if str(type or "").strip().lower() == "market" else "Limit",
            "qty": clean_decimal_str(amount),
        }
        if payload["orderType"] == "Limit" and price is not None:
            payload["price"] = clean_decimal_str(price)

        if "timeInForce" in params or params.get("postOnly"):
            payload["timeInForce"] = self._map_time_in_force(params.pop("timeInForce", None))
        if params.get("postOnly"):
            payload["timeInForce"] = "PostOnly"
            params.pop("postOnly", None)

        for key in (
            "reduceOnly",
            "positionIdx",
            "triggerPrice",
            "triggerDirection",
            "triggerBy",
            "orderFilter",
            "stopOrderType",
            "orderLinkId",
        ):
            if key in params and params[key] is not None:
                value = params.pop(key)
                if key in {"triggerPrice"}:
                    value = clean_decimal_str(value)
                payload[key] = value

        for key, value in params.items():
            if value is not None:
                payload[key] = value

        await self._prepare_order_payload(payload, symbol, side)
        client_id = None
        if not payload.get("orderLinkId"):
            client_id = payload["orderLinkId"] = uuid4().hex

        async def lookup():
            for query in (session.get_open_orders, session.get_order_history):
                data = await self._call(query, category=payload["category"], symbol=payload["symbol"], orderLinkId=client_id)
                for row in (data.get("result") or {}).get("list") or []:
                    if row.get("orderLinkId") == client_id and row.get("orderId"):
                        return {"result": row}

        response = await submit_with_lookup(
            lambda: self._call(session.place_order, **payload), lookup, client_id,
            missing=lambda row: not row or (not row.get("retCode") and not row.get("result")),
        )
        result = response.get("result") or {}
        order_id = result.get("orderId") or result.get("stopOrderId")
        return {
            "id": str(order_id) if order_id not in [None, ""] else None,
            "info": response,
        }

    async def edit_order(self, id, symbol, type, side, amount, price, params=None):
        await self._prepare_market_access()
        session = self._ensure_session(with_auth=True)
        params = dict(params or {})
        payload = {
            "category": self._category(),
            "symbol": self._native_symbol(symbol),
            "orderId": str(id),
            "qty": clean_decimal_str(amount),
        }
        if price is not None:
            payload["price"] = clean_decimal_str(price)
        if "triggerPrice" in params:
            payload["triggerPrice"] = clean_decimal_str(params.pop("triggerPrice"))
        for key, value in params.items():
            if value is not None:
                payload[key] = value
        response = await self._call(session.amend_order, **payload)
        result = response.get("result") or {}
        order_id = result.get("orderId") or id
        return {"id": str(order_id), "info": response}

    async def cancel_order(self, order_id, symbol, params=None):
        await self._prepare_market_access()
        session = self._ensure_session(with_auth=True)
        payload = {
            "category": self._category(),
            "symbol": self._native_symbol(symbol),
            "orderId": str(order_id),
        }
        for key, value in dict(params or {}).items():
            if value is not None:
                payload[key] = value
        return await self._call(session.cancel_order, **payload)

    async def privatePostV5PositionTradingStop(self, payload):
        await self._prepare_market_access()
        self._validate_trading_stop(payload)
        session = self._ensure_session(with_auth=True)
        return await self._call(session.set_trading_stop, **dict(payload or {}))

    async def privatePostPositionTradingStop(self, payload):
        return await self.privatePostV5PositionTradingStop(payload)
