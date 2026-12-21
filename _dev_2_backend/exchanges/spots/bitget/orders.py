from decimal import Decimal, ROUND_DOWN
from exchanges.spots.base import _extract_order_fill_snapshot
from exchanges.fill_confirmation import explicit_zero_fill, market_order_status
from exchanges.core import extract_execution_identity


class SpotBitgetOrdersMixin:
    async def fetch_order_for_confirmation(self, order_id, symbol):
        client = await self._ensure_client()
        return await client.fetch_order(str(order_id), symbol, params={"include_execution_identity": False})

    async def get_order_status_for_confirmation(self, symbol, order_id):
        order = await self.fetch_order_for_confirmation(order_id, symbol)
        filled_qty, avg_price = _extract_order_fill_snapshot(order)
        return {
            "status": market_order_status(order),
            "avg_price": avg_price,
            "filled_qty": filled_qty,
            "fill_quantity_confirmed": filled_qty > 0 or explicit_zero_fill(order),
            "execution_identity": extract_execution_identity(order),
        }

    def _resolve_market_order_amount(self, side, qty_num, quote_amount, reference_price):
        amount_num, params = super()._resolve_market_order_amount(
            side,
            qty_num,
            quote_amount,
            reference_price,
        )
        if str(side or "").strip().upper() != "BUY":
            return amount_num, params

        try:
            amount_num = float(Decimal(str(amount_num)).quantize(Decimal("0.00000001"), rounding=ROUND_DOWN))
        except Exception:
            pass
        return amount_num, params
