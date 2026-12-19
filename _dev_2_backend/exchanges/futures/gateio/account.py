from exchanges.core.symbol_input import build_position_cache_key
from .position_modes import add_position, build_position_row
from exchanges.futures.position_metrics import build_empty_position_cache_row


def _gate_position_to_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


class GateIOAccountMixin:
    async def fetch_position(self, full_symbol, position_side=None):
        mode = self.order_margin_mode()
        if not self.client:
            await self.init_client()
        snapshot = await self.fetch_position_snapshot(full_symbol, position_side=position_side)
        detail = snapshot["margin_modes"].get(mode, build_empty_position_cache_row())
        return float(detail["long"]), float(detail["short"])

    async def fetch_position_snapshot(self, full_symbol, position_side=None):
        if not self.client:
            await self.init_client()

        await self.client.load_markets()
        market = await self._resolve_market(full_symbol, client=self.client)
        market_symbol = str(market.get("symbol") or full_symbol or "").strip()
        market_id = str(market.get("id") or "").strip()
        contract_size = _gate_position_to_float(market.get("contractSize"), 1.0) or 1.0
        if self.margin_mode is not None:
            self.order_margin_mode()
        self.log_position_fetch("single", symbol=market_symbol, side=position_side)

        # 完整列表包含同一合约的全部方向和保证金模式。
        positions = await self.client.fetch_positions()
        row = build_position_row()

        for one in positions or []:
            position_symbol = str(one.get("symbol") or "").strip()
            info = one.get("info") if isinstance(one.get("info"), dict) else {}
            native_symbol = str(info.get("contract") or "").strip()
            if position_symbol != market_symbol and native_symbol != market_id:
                continue

            add_position(row, one, contract_size)

        return row

    async def fetch_all_positions_cache(self):
        must_close = False
        if not self.client:
            await self.init_client()
            must_close = True

        self.log_position_fetch("full")
        new_data = {}
        try:
            try:
                markets = await self.client.load_markets()
                id_to_market = {market["id"]: market for market in markets.values()}
                positions = await self.client.fetch_positions()
            except Exception as exc:
                is_transient = callable(getattr(self.client, "_is_transient_error", None)) and self.client._is_transient_error(exc)
                if getattr(self.client, "demo", False) and is_transient:
                    return {}
                raise
            for position in positions:
                size = float(position["contracts"])
                if size == 0:
                    continue

                base = position["symbol"].split("/")[0]
                contract_size = 1.0
                native_symbol = ""
                if "info" in position and "contract" in position["info"]:
                    native_symbol = position["info"]["contract"]

                if native_symbol and native_symbol in id_to_market:
                    matched_market = id_to_market[native_symbol]
                    contract_size = float(matched_market.get("contractSize") or 1.0)
                else:
                    matched_market = None
                    for market in markets.values():
                        if market["symbol"] == position["symbol"]:
                            matched_market = market
                            contract_size = float(market.get("contractSize") or 1.0)
                            break

                quote = ""
                if matched_market:
                    base = str(matched_market.get("base") or base).strip().upper()
                    quote = str(matched_market.get("quote") or "").strip().upper()
                if not quote and "/" in str(position["symbol"]):
                    quote = str(position["symbol"]).split("/", 1)[1].split(":", 1)[0].strip().upper()
                cache_key = build_position_cache_key(self.exchange_id, "FUTURES", base, quote)
                if not cache_key:
                    continue

                if cache_key not in new_data:
                    new_data[cache_key] = build_position_row()

                add_position(new_data[cache_key], position, contract_size)
        finally:
            if must_close:
                await self.close_client()
        return new_data
