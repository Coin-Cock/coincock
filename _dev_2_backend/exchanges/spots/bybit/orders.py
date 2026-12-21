from exchanges.core import extract_execution_identity
from exchanges.fill_confirmation import explicit_zero_fill, market_order_status
from exchanges.spots.base import _extract_order_fill_snapshot


class SpotBybitOrdersMixin:
    async def _fetch_bybit_spot_order_execution_identity(self, symbol, order_id):
        try:
            trades = await self.client.fetch_my_trades(symbol, params={"orderId": str(order_id)})
        except Exception:
            trades = []
        return extract_execution_identity({"fills": trades})

    async def get_order_status(self, symbol, order_id, *, include_execution_identity=True):
        if not self.client:
            await self.init_client()
        order = await self.fetch_order(order_id, symbol)
        filled_qty, avg_price = _extract_order_fill_snapshot(order)
        execution_identity = extract_execution_identity(order)
        if include_execution_identity and filled_qty > 0 and not execution_identity:
            execution_identity = await self._fetch_bybit_spot_order_execution_identity(symbol, order_id)
        return {
            "status": market_order_status(order),
            "avg_price": avg_price,
            "filled_qty": filled_qty,
            "fill_quantity_confirmed": filled_qty > 0 or explicit_zero_fill(order),
            "execution_identity": execution_identity,
        }

    async def get_order_status_for_confirmation(self, symbol, order_id):
        return await self.get_order_status(symbol, order_id, include_execution_identity=False)
