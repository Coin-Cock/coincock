from exchanges.core.symbol_input import build_position_cache_key
from exchanges.futures.position_metrics import build_empty_position_cache_row, merge_directional_position_margin


class BybitAccountMixin:
    async def fetch_position(self, full_symbol, position_side=None):
        if not self.client:
            await self.init_client()
        try:
            await self.client.load_markets()
            market = self.client.market(full_symbol)
        except Exception:
            return 0.0, 0.0

        self.set_position_log_context(
            mode="single",
            symbol=market.get("symbol") or full_symbol,
            side=position_side,
        )
        snapshot = await self.fetch_position_snapshot(market.get("symbol") or full_symbol, position_side=position_side)
        return float(snapshot.get("long", 0.0) or 0.0), float(snapshot.get("short", 0.0) or 0.0)

    async def fetch_all_positions_cache(self):
        must_close = False
        if not self.client:
            await self.init_client()
            must_close = True

        self.log_position_fetch("full")
        new_data = {}
        try:
            positions = await self.client.fetch_positions(None, params={"category": "linear"})
            for position in positions:
                size = float(position["contracts"])
                if size == 0:
                    continue

                market = self.client.market(position["symbol"])
                base = market["base"]
                quote = market["quote"]

                cache_key = build_position_cache_key(self.exchange_id, "FUTURES", base, quote)
                if not cache_key:
                    continue
                entry = float(position.get("entryPrice", 0))
                if cache_key not in new_data:
                    new_data[cache_key] = build_empty_position_cache_row()

                side = str(position["side"]).lower()
                if side in {"long", "buy"}:
                    new_data[cache_key]["long"] = size
                    new_data[cache_key]["long_entry"] = entry
                    merge_directional_position_margin(new_data[cache_key], side="long", position=position)
                elif side in {"short", "sell"}:
                    new_data[cache_key]["short"] = size
                    new_data[cache_key]["short_entry"] = entry
                    merge_directional_position_margin(new_data[cache_key], side="short", position=position)
        finally:
            if must_close:
                await self.close_client()
        return new_data
