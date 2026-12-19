
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.core.symbol_input import build_position_cache_key
from exchanges.native_clients.base import to_float


class SpotHyperliquidAccountMixin:
    @staticmethod
    def position_data_quantity_from_balance(balance, asset):
        asset_name = str(asset or "").strip().upper()
        row = balance.get(asset_name) or {}
        return max(to_float(row.get("free" if asset_name == "USDC" else "total"), 0.0), 0.0)

    async def fetch_all_positions_cache(self):
        client = await self._ensure_client()
        self.log_position_fetch("full")
        balance = await client.fetch_balance()
        cache = {}
        for asset in balance["total"]:
            asset_name = str(asset or "").strip().upper()
            quantity = self.position_data_quantity_from_balance(balance, asset_name)
            if not asset_name or quantity <= 0:
                continue
            key = build_position_cache_key(self.exchange_id, "SPOT", asset_name, "")
            cache[key] = {
                "long": quantity,
                "short": 0.0,
                "long_entry": 0.0,
                "short_entry": 0.0,
            }
        return cache

    async def fetch_position_snapshot(self, symbol, position_side=None):
        raise NotImplementedError(fi18n('ui.backend.text.account_fetch_position_snapshot_002'))
