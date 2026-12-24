from exchanges.core import extract_execution_identity
from exchanges.fill_confirmation import explicit_zero_fill, market_order_status
from exchanges.spots.base import _extract_order_fill_snapshot


class SpotOKXOrdersMixin:
    async def _fetch_okx_spot_order_execution_identity(self, symbol, order_id):
        order_id_text = str(order_id or "").strip()
        if not order_id_text:
            return ""
        if not self.client:
            await self.init_client()
        fill_call = getattr(self.client, "privateGetTradeFills", None)
        if not callable(fill_call):
            return ""
        try:
            await self.client.load_markets()
            market = self.client.market(symbol)
            result = await fill_call({"instId": market["id"], "ordId": order_id_text, "limit": "100"})
            return extract_execution_identity({"fills": result.get("data") or []})
        except Exception:
            return ""

    async def get_order_status(self, symbol, order_id):
        if not self.client:
            await self.init_client()
        order = await self.fetch_order(order_id, symbol)
        filled_qty, avg_price = _extract_order_fill_snapshot(order)
        execution_identity = extract_execution_identity(order)
        if filled_qty > 0 and not execution_identity:
            execution_identity = await self._fetch_okx_spot_order_execution_identity(symbol, order_id)
        return {
            "status": market_order_status(order),
            "avg_price": avg_price,
            "filled_qty": filled_qty,
            "fill_quantity_confirmed": filled_qty > 0 or explicit_zero_fill(order),
            "execution_identity": execution_identity,
        }

    async def _cancel_limit_chase_order(self, symbol, order_id):
        client = await self._ensure_client()
        return await client.cancel_order(str(order_id), symbol)

    async def cancel_order(self, symbol, order_id):
        if not self.client:
            await self.init_client()

        try:
            return await self.client.cancel_order(str(order_id), symbol)
        except Exception as normal_err:
            try:
                await self.client.load_markets()
                market = self.client.market(symbol)
                return await self.client.privatePostTradeCancelAlgos(
                    [{"instId": market["id"], "algoId": str(order_id)}]
                )
            except Exception:
                raise normal_err
