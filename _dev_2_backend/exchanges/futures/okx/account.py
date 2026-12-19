from exchanges.core.symbol_input import build_position_cache_key
from exchanges.futures.position_metrics import build_empty_position_cache_row
from .position_modes import add_position, summarize_modes, merge_snapshot


class OKXAccountMixin:
    async def fetch_position(self, full_symbol, position_side=None):
        if not self.client:
            await self.init_client()

        await self.client.load_markets()
        market = self.client.market(full_symbol)
        self.log_position_fetch("single", symbol=market.get("symbol") or full_symbol, side=position_side)
        contract_size = float(market.get("contractSize") or 1.0)

        long_amt_coin = 0.0
        short_amt_coin = 0.0
        try:
            positions = await self.client.fetch_positions([full_symbol])
            for position in positions:
                if self.margin_mode is not None and position["info"].get("mgnMode") != self.order_margin_mode():
                    continue
                size_contracts = float(position["contracts"])
                if size_contracts == 0:
                    continue
                qty_coin = size_contracts * contract_size
                side = position["side"]
                if side == "long":
                    long_amt_coin += qty_coin
                elif side == "short":
                    short_amt_coin += qty_coin
        except Exception:
            pass
        return long_amt_coin, short_amt_coin

    async def fetch_position_snapshot(self, full_symbol, position_side=None):
        if not self.client:
            await self.init_client()
        mode = self.order_margin_mode() if self.margin_mode is not None else None
        await self.client.load_markets()
        market = self.client.market(full_symbol)
        self.log_position_fetch("single", symbol=full_symbol, side=position_side)
        row = {"margin_modes": {mode: build_empty_position_cache_row()} if mode else {}}
        for position in await self.client.fetch_positions([full_symbol]):
            if mode is None or position["info"].get("mgnMode") == mode:
                add_position(row, position, float(market.get("contractSize") or 1.0))
        return {**summarize_modes(row["margin_modes"]), "margin_mode": mode, "position_side": str(position_side or "").lower()}

    def merge_position_snapshot(self, previous, snapshot):
        return merge_snapshot(previous, snapshot)

    async def fetch_all_positions_cache(self):
        must_close = False
        if not self.client:
            await self.init_client()
            must_close = True

        self.log_position_fetch("full")
        new_data = {}
        try:
            await self.client.load_markets()
            positions = await self.client.fetch_positions()
            for position in positions:
                contracts = float(position["contracts"])
                if contracts == 0:
                    continue

                symbol = position["symbol"]
                market = self.client.market(symbol)
                base = market["base"]
                quote = market["quote"]
                contract_size = float(market.get("contractSize") or 1.0)
                cache_key = build_position_cache_key(self.exchange_id, "FUTURES", base, quote)
                if not cache_key:
                    continue

                if cache_key not in new_data:
                    new_data[cache_key] = build_empty_position_cache_row()

                add_position(new_data[cache_key], position, contract_size)

        finally:
            if must_close:
                await self.close_client()
        return {key: summarize_modes(row["margin_modes"]) for key, row in new_data.items()}
