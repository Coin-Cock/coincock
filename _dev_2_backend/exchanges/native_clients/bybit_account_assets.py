
from main_app.frontend_i18n import frontend_i18n as fi18n
class BybitAccountAssetsMixin:
    async def transfer_funds(self, *, transfer_id, coin, amount, from_account_type, to_account_type):
        session = self._ensure_session(with_auth=True)
        transfer_text = str(transfer_id or "").strip()
        coin_text = str(coin or "").strip().upper()
        from_text = str(from_account_type or "").strip().upper()
        to_text = str(to_account_type or "").strip().upper()
        if not transfer_text:
            raise Exception(fi18n('ui.backend.text.bybit_account_assets_transfer_funds_001'))
        if not coin_text:
            raise Exception(fi18n('ui.backend.text.bybit_account_assets_transfer_funds_002'))
        if not from_text or not to_text:
            raise Exception(fi18n('ui.backend.text.bybit_account_assets_transfer_funds_003'))
        _, amount_text = self._normalize_positive_number_text(amount, field_name=fi18n('ui.backend.text.binance_account_assets_transfer_funds_002'))
        return await self._call(
            session.create_internal_transfer,
            transferId=transfer_text,
            coin=coin_text,
            amount=amount_text,
            fromAccountType=from_text,
            toAccountType=to_text,
        )

    async def get_earn_positions(self, *, category="FlexibleSaving", account_type=None):
        session = self._ensure_session(with_auth=True)
        payload = {"category": str(category or "").strip()}
        if not payload["category"]:
            raise Exception(fi18n('ui.backend.text.bybit_account_assets_get_earn_positions_001'))
        if str(account_type or "").strip():
            payload["accountType"] = str(account_type).strip().upper()
        return await self._call(session.get_staked_position, **payload)

    async def get_earn_product_info(self, *, category="FlexibleSaving", coin=None):
        session = self._ensure_session(with_auth=True)
        payload = {"category": str(category or "").strip()}
        if not payload["category"]:
            raise Exception(fi18n('ui.backend.text.bybit_account_assets_get_earn_positions_001'))
        if str(coin or "").strip():
            payload["coin"] = str(coin).strip().upper()
        return await self._call(session.get_earn_product_info, **payload)

    async def redeem_earn(
        self,
        *,
        category,
        product_id,
        coin,
        amount,
        account_type,
        order_type="Redeem",
        order_link_id=None,
    ):
        session = self._ensure_session(with_auth=True)
        category_text = str(category or "").strip()
        product_text = str(product_id or "").strip()
        coin_text = str(coin or "").strip().upper()
        account_text = str(account_type or "").strip().upper()
        order_text = str(order_type or "Redeem").strip()
        order_link_text = str(order_link_id or "").strip()
        if not category_text:
            raise Exception(fi18n('ui.backend.text.bybit_account_assets_get_earn_positions_001'))
        if not product_text:
            raise Exception(fi18n('ui.backend.text.bybit_account_assets_redeem_earn_001'))
        if not coin_text:
            raise Exception(fi18n('ui.backend.text.bybit_account_assets_redeem_earn_002'))
        if not account_text:
            raise Exception(fi18n('ui.backend.text.bybit_account_assets_redeem_earn_003'))
        if not order_link_text:
            import uuid

            order_link_text = str(uuid.uuid4())
        _, amount_text = self._normalize_positive_number_text(amount, field_name=fi18n('ui.backend.text.binance_account_assets_redeem_flexible_earn_003'))
        return await self._call(
            session.stake_or_redeem,
            category=category_text,
            orderType=order_text,
            accountType=account_text,
            coin=coin_text,
            productId=product_text,
            amount=amount_text,
            orderLinkId=order_link_text,
        )
