from exchanges.core.symbol_input import build_position_cache_key
from exchanges.native_clients.base import to_float


class SpotOKXAccountMixin:
    position_data_uses_separate_cache = True

    async def fetch_position_data_cache(self):
        """Funding balances serve holdings display and statistics; trading balances use the trading account."""
        client = await self._ensure_client()
        response = await client.get_funding_balances()
        cache = {}
        for row in response.get("data") or []:
            asset = str(row.get("ccy") or "").strip().upper()
            total = to_float(row.get("bal"), 0.0)
            if not asset or total <= 0:
                continue
            key = build_position_cache_key(self.exchange_id, "SPOT", asset, "")
            cache[key] = {"long": total, "short": 0.0}
        return cache
