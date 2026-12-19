from exchanges.core.symbol_input import build_position_cache_key
from exchanges.native_clients.base import to_float


class SpotBybitAccountMixin:
    position_data_uses_separate_cache = True

    async def fetch_position_data_cache(self):
        """Funding balances serve holdings display and statistics; trading balances use the unified trading account."""
        client = await self._ensure_client()
        session = client._ensure_session(with_auth=True)
        response = await client._call(session.get_coins_balance, accountType="FUND")
        if str(response.get("retCode")) != "0":
            raise ValueError(f"Bybit funding balance request failed: {response.get('retCode')}")
        cache = {}
        for row in (response.get("result") or {}).get("balance") or []:
            asset = str(row.get("coin") or "").strip().upper()
            total = to_float(row.get("walletBalance"), 0.0)
            if not asset or total <= 0:
                continue
            key = build_position_cache_key(self.exchange_id, "SPOT", asset, "")
            cache[key] = {"long": total, "short": 0.0}
        return cache
