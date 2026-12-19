"""批量调参专用的双计价单位客户端，逐个产品完整查询，任一查询失败即中止。"""

from exchanges.native_clients.bitget_client import BitgetNativeClient


class BulkBitgetClient(BitgetNativeClient):
    bulk_quote = "USDT"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # 双产品目录仅供本工具使用，不与常规交易客户端的单产品目录共享缓存。
        self.load_markets = self.load_bulk_markets

    def _product_type(self):
        return f"{self.bulk_quote}-FUTURES"

    def _margin_coin(self):
        return self.bulk_quote

    async def load_bulk_markets(self):
        if self._markets_loaded:
            return self.markets
        for quote in ("USDT", "USDC"):
            response = await self._call(
                self._ensure_market_api().contracts, {"productType": f"{quote}-FUTURES"},
            )
            for raw in response.get("data") or []:
                market = self._map_swap_market(raw)
                if market:
                    self._register_market(market)
        self._markets_loaded = True
        return self.markets

    async def fetch_positions(self, symbols=None, params=None):
        rows = []
        for quote in ("USDT", "USDC"):
            self.bulk_quote = quote
            rows.extend(await super().fetch_positions(symbols, params))
        return rows

    async def fetch_open_orders(self, symbol=None, params=None):
        rows = []
        for quote in ("USDT", "USDC"):
            self.bulk_quote = quote
            rows.extend(await super().fetch_open_orders(symbol, params))
        return rows
