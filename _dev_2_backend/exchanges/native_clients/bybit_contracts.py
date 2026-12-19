from main_app.frontend_i18n import frontend_i18n as fi18n
import asyncio

from .base import build_unified_symbol, split_symbol


class BybitPositionModeError(ValueError):
    pass


class BybitContractsMixin:
    def market(self, symbol):
        raw = str(symbol or "").strip().upper()
        if raw in self.markets:
            return self.markets[raw]
        base, quote = split_symbol(raw)
        unified = build_unified_symbol(base, quote, self.market_type)
        return super().market(unified)

    def _native_symbol(self, symbol):
        return self.market(symbol)["id"]

    async def get_position_indexes(self, symbol):
        rows = await self.fetch_position_rows(symbol=symbol)
        indexes = {int(row["positionIdx"]) for row in rows if row.get("positionIdx") is not None}
        if not indexes:
            raise ValueError(fi18n("ui.backend.text.bybit_position_mode_unavailable"))
        if not indexes <= {1, 2}:
            raise BybitPositionModeError(fi18n("ui.backend.text.bybit_perpetual_hedge_mode_required"))
        return indexes

    @staticmethod
    def select_position_idx(indexes, side, reduce_only=False, position_idx=None):
        if not indexes or not indexes <= {1, 2}:
            raise BybitPositionModeError(fi18n("ui.backend.text.bybit_perpetual_hedge_mode_required"))
        if position_idx in {1, 2}:
            return position_idx
        is_buy = str(side).strip().lower() == "buy"
        return (2 if is_buy else 1) if reduce_only else (1 if is_buy else 2)

    async def resolve_position_idx(self, symbol, side, reduce_only=False, position_idx=None):
        indexes = await self.get_position_indexes(symbol)
        return self.select_position_idx(indexes, side, reduce_only, position_idx)

    async def place_batch_orders(self, orders):
        await self.load_markets()
        indexes_by_symbol = {}
        payload = []
        for order in orders:
            item = dict(order)
            native = self._native_symbol(item["symbol"])
            if native not in indexes_by_symbol:
                indexes_by_symbol[native] = await self.get_position_indexes(native)
            item["symbol"] = native
            item["positionIdx"] = self.select_position_idx(
                indexes_by_symbol[native], item["side"], item.get("reduceOnly", False),
                item.get("positionIdx"),
            )
            payload.append(item)
        session = self._ensure_session(with_auth=True)
        return await self._call(session.place_batch_order, category="linear", request=payload)

    async def find_trailing_order(self, symbol, position_idx, side, created_ms):
        await self.load_markets()
        session = self._ensure_session(with_auth=True)
        query = {"category": "linear", "symbol": self._native_symbol(symbol), "orderFilter": "StopOrder"}
        active, history = await asyncio.gather(
            self._call(session.get_open_orders, **query),
            self._call(session.get_order_history, **query, startTime=int(created_ms), limit=50),
        )
        orders = {}
        for response in (active, history):
            for row in (response.get("result") or {}).get("list", []):
                if (row.get("stopOrderType") == "TrailingStop"
                        and int(row["positionIdx"]) == int(position_idx)
                        and str(row["side"]).lower() == str(side).lower()):
                    orders[row["orderId"]] = row
        if len(orders) != 1:
            return None
        return self._map_order(next(iter(orders.values())), symbol=symbol)
