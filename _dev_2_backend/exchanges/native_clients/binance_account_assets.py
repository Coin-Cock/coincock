
from main_app.frontend_i18n import frontend_i18n as fi18n
import requests
import types


class BinanceAccountAssetsMixin:
    def _wallet_base_path(self):
        _, constants_mod, _, _, _, _ = self._sdk()
        return constants_mod.WALLET_REST_API_PROD_URL

    def _simple_earn_base_path(self):
        _, constants_mod, _, _, _, _ = self._sdk()
        return constants_mod.SIMPLE_EARN_REST_API_PROD_URL

    def _build_signed_transport(self, *, attr_name, base_path):
        transport = getattr(self, attr_name, None)
        if transport is not None:
            return transport
        futures_api = self._ensure_futures_api()
        transport = types.SimpleNamespace(
            configuration=self._new_configuration(base_path=base_path),
            _session=requests.Session(),
            _signer=getattr(futures_api, "_signer", None),
        )
        self._register_closer(transport._session)
        setattr(self, attr_name, transport)
        return transport

    def _ensure_wallet_transport(self):
        return self._build_signed_transport(
            attr_name="_wallet_transport",
            base_path=self._wallet_base_path(),
        )

    def _ensure_simple_earn_transport(self):
        return self._build_signed_transport(
            attr_name="_simple_earn_transport",
            base_path=self._simple_earn_base_path(),
        )

    async def _wallet_signed_request(self, endpoint, method="GET", query_params=None, body_params=None):
        api = self._ensure_wallet_transport()
        return await self._call_sdk_request(
            api,
            endpoint,
            method=method,
            query_params=query_params,
            body_params=body_params,
            signed=True,
        )

    async def _simple_earn_signed_request(
        self,
        endpoint,
        method="GET",
        query_params=None,
        body_params=None,
    ):
        api = self._ensure_simple_earn_transport()
        return await self._call_sdk_request(
            api,
            endpoint,
            method=method,
            query_params=query_params,
            body_params=body_params,
            signed=True,
        )

    def _ensure_spot_private_supported(self, action_label):
        if self.demo or self.testnet:
            raise Exception(fi18n('ui.backend.text.binance_account_assets_ensure_spot_private_supported_001', {'p0': str(action_label)}))

    async def transfer_funds(self, transfer_type, asset, amount, from_symbol=None, to_symbol=None, recv_window=None):
        self._ensure_spot_private_supported(fi18n('ui.backend.text.binance_account_assets_transfer_funds_001'))
        _, amount_text = self._normalize_positive_number_text(amount, field_name=fi18n('ui.backend.text.binance_account_assets_transfer_funds_002'))
        payload = {
            "type": str(transfer_type or "").strip(),
            "asset": str(asset or "").strip().upper(),
            "amount": amount_text,
            "from_symbol": str(from_symbol or "").strip().upper() or None,
            "to_symbol": str(to_symbol or "").strip().upper() or None,
            "recv_window": recv_window,
        }
        if not payload["type"]:
            raise Exception(fi18n('ui.backend.text.binance_account_assets_transfer_funds_003'))
        if not payload["asset"]:
            raise Exception(fi18n('ui.backend.text.binance_account_assets_transfer_funds_004'))
        return await self._wallet_signed_request(
            "/sapi/v1/asset/transfer",
            method="POST",
            query_params=payload,
        )

    async def get_flexible_earn_positions(
        self,
        asset=None,
        product_id=None,
        current=1,
        size=100,
        recv_window=None,
    ):
        self._ensure_spot_private_supported(fi18n('ui.backend.text.binance_account_assets_get_flexible_earn_positions_001'))
        payload = {
            "asset": str(asset or "").strip().upper() or None,
            "product_id": str(product_id or "").strip() or None,
            "current": current,
            "size": size,
            "recv_window": recv_window,
        }
        return await self._simple_earn_signed_request(
            "/sapi/v1/simple-earn/flexible/position",
            method="GET",
            query_params=payload,
        )

    async def get_locked_earn_positions(
        self,
        asset=None,
        position_id=None,
        project_id=None,
        current=1,
        size=100,
        recv_window=None,
    ):
        self._ensure_spot_private_supported(fi18n('ui.backend.text.binance_account_assets_get_flexible_earn_positions_001'))
        payload = {
            "asset": str(asset or "").strip().upper() or None,
            "position_id": str(position_id or "").strip() or None,
            "project_id": str(project_id or "").strip() or None,
            "current": current,
            "size": size,
            "recv_window": recv_window,
        }
        return await self._simple_earn_signed_request(
            "/sapi/v1/simple-earn/locked/position",
            method="GET",
            query_params=payload,
        )

    async def redeem_flexible_earn(
        self,
        product_id,
        *,
        amount=None,
        redeem_all=False,
        dest_account=None,
        recv_window=None,
    ):
        self._ensure_spot_private_supported(fi18n('ui.backend.text.binance_account_assets_redeem_flexible_earn_001'))
        payload = {
            "product_id": str(product_id or "").strip(),
            "redeem_all": bool(redeem_all),
            "amount": None,
            "dest_account": str(dest_account or "").strip().upper() or None,
            "recv_window": recv_window,
        }
        if not payload["product_id"]:
            raise Exception(fi18n('ui.backend.text.binance_account_assets_redeem_flexible_earn_002'))
        if not payload["redeem_all"]:
            _, amount_text = self._normalize_positive_number_text(amount, field_name=fi18n('ui.backend.text.binance_account_assets_redeem_flexible_earn_003'))
            payload["amount"] = amount_text
        return await self._simple_earn_signed_request(
            "/sapi/v1/simple-earn/flexible/redeem",
            method="POST",
            query_params=payload,
        )

    async def redeem_locked_earn(self, position_id, recv_window=None):
        self._ensure_spot_private_supported(fi18n('ui.backend.text.binance_account_assets_redeem_flexible_earn_001'))
        position_text = str(position_id or "").strip()
        if not position_text:
            raise Exception(fi18n('ui.backend.text.binance_account_assets_redeem_locked_earn_001'))
        return await self._simple_earn_signed_request(
            "/sapi/v1/simple-earn/locked/redeem",
            method="POST",
            query_params={
                "position_id": position_text,
                "recv_window": recv_window,
            },
        )
