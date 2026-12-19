
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.core.symbol_input import build_position_cache_key
from exchanges.futures.position_metrics import build_empty_position_cache_row, merge_directional_position_margin


class HyperliquidAccountMixin:
    async def fetch_position_snapshot(self, full_symbol, position_side=None):
        raise NotImplementedError(fi18n('ui.backend.text.account_fetch_position_snapshot_001'))

    async def fetch_position(self, full_symbol, position_side=None):
        if not self.client:
            await self.init_client()
        try:
            await self.client.load_markets()
            market = self.client.market(full_symbol)
        except Exception:
            return 0.0, 0.0

        raw_coin = str((market.get("info") or {}).get("qualifiedCoin") or market.get("id") or "").strip()
        dex_type = ""
        if ":" in raw_coin:
            dex_type = str(raw_coin).split(":", 1)[0].strip().lower()

        self.set_position_log_context(
            mode="single",
            symbol=market.get("symbol") or full_symbol,
            side=position_side,
        )
        all_pos = await self.fetch_all_positions_cache()
        cache_key = build_position_cache_key(
            self.exchange_id,
            "FUTURES",
            market.get("base"),
            market.get("quote"),
            hyperliquid_dex_type=dex_type,
        )
        row = all_pos.get(cache_key) if cache_key else None
        if isinstance(row, dict):
            return float(row.get("long", 0.0) or 0.0), float(row.get("short", 0.0) or 0.0)
        return 0.0, 0.0

    async def fetch_all_positions_cache(self):
        must_close = False
        if not self.client:
            await self.init_client()
            must_close = True
        self.log_position_fetch("full")
        new_data = {}
        try:
            positions = await self.client.fetch_positions()
            for position in positions:
                size = float(position["contracts"])
                if size == 0:
                    continue

                symbol_raw = position["symbol"]
                base = ""
                quote = "USDC"
                position_info = position.get("info") or {}
                qualified_coin = str(position_info.get("coin") or "").strip()
                if "/" in symbol_raw:
                    parts = str(symbol_raw).split("/")
                    base = parts[0]
                    remainder = parts[1]
                    quote = remainder.split(":")[0] if ":" in remainder else remainder
                else:
                    base = str(symbol_raw)

                dex_name = ""
                if ":" in qualified_coin:
                    dex_name, base_coin = qualified_coin.split(":", 1)
                    base = base_coin
                cache_key = build_position_cache_key(
                    self.exchange_id,
                    "FUTURES",
                    str(base).strip().upper(),
                    str(quote).strip().upper(),
                    hyperliquid_dex_type=dex_name,
                )
                if not cache_key:
                    continue
                entry = float(position.get("entryPrice", 0))

                if cache_key not in new_data:
                    new_data[cache_key] = build_empty_position_cache_row()

                if position["side"] == "long":
                    new_data[cache_key]["long"] = size
                    new_data[cache_key]["long_entry"] = entry
                    merge_directional_position_margin(new_data[cache_key], side="long", position=position)
                elif position["side"] == "short":
                    new_data[cache_key]["short"] = size
                    new_data[cache_key]["short_entry"] = entry
                    merge_directional_position_margin(new_data[cache_key], side="short", position=position)
        finally:
            if must_close:
                await self.close_client()
        return new_data

    async def _guard_one_way_open(self, symbol, side, action="OPEN", reduce_only=False):
        action_upper = str(action or "").strip().upper()
        if reduce_only or action_upper != "OPEN":
            return

        long_pos, short_pos = await self.fetch_position(symbol)
        side_lower = str(side or "").strip().lower()

        if side_lower == "buy" and short_pos > 0:
            raise Exception(fi18n('ui.backend.text.account_guard_one_way_open_001', {'p0': str(short_pos)}))
        if side_lower == "sell" and long_pos > 0:
            raise Exception(fi18n('ui.backend.text.account_guard_one_way_open_002', {'p0': str(long_pos)}))
