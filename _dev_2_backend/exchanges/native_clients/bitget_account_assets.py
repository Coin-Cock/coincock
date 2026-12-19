
from main_app.frontend_i18n import frontend_i18n as fi18n
class BitgetAccountAssetsMixin:
    def _bitget_transfer_path(self, from_type, to_type):
        from_text = str(from_type or "").strip().lower()
        to_text = str(to_type or "").strip().lower()
        if "uta" in {from_text, to_text}:
            return "/api/v3/account/transfer"
        return "/api/v2/spot/wallet/transfer"

    def _clean_private_params(self, params):
        cleaned = {}
        for key, value in dict(params or {}).items():
            if value is None:
                continue
            if isinstance(value, str) and not value.strip():
                continue
            cleaned[key] = value
        return cleaned

    async def _request_private(self, method, path, params=None):
        raw_client = self._ensure_raw_client()
        _, consts_mod, _, _ = self._sdk_support()
        method_name = str(method or "").strip().upper()
        if method_name not in {"GET", "POST", "DELETE"}:
            raise Exception(fi18n('ui.backend.text.bitget_account_assets_request_private_001', {'p0': str(method)}))
        return await self._call(
            raw_client._request,
            getattr(consts_mod, method_name),
            path,
            self._clean_private_params(params),
        )

    async def transfer_funds(
        self,
        *,
        coin,
        amount,
        from_type,
        to_type,
        symbol=None,
        client_oid=None,
    ):
        coin_text = str(coin or "").strip().upper()
        if not coin_text:
            raise Exception(fi18n('ui.backend.text.bitget_account_assets_transfer_funds_001'))
        _, amount_text = self._normalize_positive_number_text(amount, field_name=fi18n('ui.backend.text.binance_account_assets_transfer_funds_002'))
        from_text = str(from_type or "").strip().lower()
        to_text = str(to_type or "").strip().lower()
        if not from_text or not to_text:
            raise Exception(fi18n('ui.backend.text.bitget_account_assets_transfer_funds_002'))
        payload = {
            "coin": coin_text,
            "amount": amount_text,
            "fromType": from_text,
            "toType": to_text,
        }
        if str(symbol or "").strip():
            payload["symbol"] = str(symbol).strip().upper()
        if str(client_oid or "").strip():
            payload["clientOid"] = str(client_oid).strip()
        if "isolated_margin" in {from_text, to_text} and not payload.get("symbol"):
            raise Exception(fi18n('ui.backend.text.bitget_account_assets_transfer_funds_003'))
        return await self._request_private("POST", self._bitget_transfer_path(from_text, to_text), payload)

    async def get_spot_account_assets(self, *, coin=None, asset_type=None):
        payload = {
            "coin": str(coin or "").strip().upper() or None,
            "assetType": str(asset_type or "").strip() or None,
        }
        return await self._request_private("GET", "/api/v2/spot/account/assets", payload)

    async def get_cross_margin_assets(self, *, coin=None):
        payload = {
            "coin": str(coin or "").strip().upper() or None,
        }
        return await self._request_private("GET", "/api/v2/margin/crossed/account/assets", payload)

    async def get_isolated_margin_assets(self, *, symbol=None):
        payload = {
            "symbol": str(symbol or "").strip().upper() or None,
        }
        return await self._request_private("GET", "/api/v2/margin/isolated/account/assets", payload)

    async def get_uta_account_assets(self, *, coin=None):
        payload = {
            "coin": str(coin or "").strip().upper() or None,
        }
        return await self._request_private("GET", "/api/v3/account/assets", payload)

    async def get_savings_assets(self, *, period_type=None, asset=None, limit=100, id_less_than=None):
        payload = {
            "periodType": str(period_type or "").strip() or None,
            "limit": limit,
            "idLessThan": str(id_less_than or "").strip() or None,
        }
        return await self._request_private("GET", "/api/v2/earn/savings/assets", payload)

    async def redeem_savings(
        self,
        *,
        product_id,
        amount,
        period_type,
        order_id=None,
    ):
        product_text = str(product_id or "").strip()
        period_text = str(period_type or "").strip()
        if not product_text:
            raise Exception(fi18n('ui.backend.text.bitget_account_assets_redeem_savings_001'))
        if not period_text:
            raise Exception(fi18n('ui.backend.text.bitget_account_assets_redeem_savings_002'))
        _, amount_text = self._normalize_positive_number_text(amount, field_name=fi18n('ui.backend.text.binance_account_assets_redeem_flexible_earn_003'))
        payload = {
            "productId": product_text,
            "amount": amount_text,
            "periodType": period_text,
        }
        if str(order_id or "").strip():
            payload["orderId"] = str(order_id).strip()
        return await self._request_private("POST", "/api/v2/earn/savings/redeem", payload)
