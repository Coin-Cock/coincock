from decimal import Decimal, ROUND_DOWN


class SpotBitgetOrdersMixin:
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
