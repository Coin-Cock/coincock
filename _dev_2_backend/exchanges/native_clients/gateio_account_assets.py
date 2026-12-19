
from main_app.frontend_i18n import frontend_i18n as fi18n
class GateIOAccountAssetsMixin:
    async def _call_gate_private_api(self, resource_path, method, *, query_params=None, body=None):
        headers = {"Accept": "application/json"}
        if str(method or "").strip().upper() in {"POST", "PUT", "PATCH"}:
            headers["Content-Type"] = "application/json"

        def _request():
            return self._ensure_api_client().call_api(
                resource_path,
                method,
                query_params=query_params or [],
                header_params=headers,
                body=body,
                response_type=object,
                auth_settings=["apiv4"],
                _return_http_data_only=True,
            )

        return await self._call_with_retry(
            _request,
            retries=1 if method == "POST" else None,
            wrap_terminal_error=True,
            reset_clients_on_retry=True,
        )

    def _ensure_wallet_api(self):
        wallet_api = getattr(self, "_wallet_api", None)
        if wallet_api is None:
            gate_api = self._sdk()
            wallet_api = gate_api.WalletApi(self._ensure_api_client())
            setattr(self, "_wallet_api", wallet_api)
        return wallet_api

    def _ensure_earn_uni_api(self):
        earn_uni_api = getattr(self, "_earn_uni_api", None)
        if earn_uni_api is None:
            gate_api = self._sdk()
            earn_uni_api = gate_api.EarnUniApi(self._ensure_api_client())
            setattr(self, "_earn_uni_api", earn_uni_api)
        return earn_uni_api

    def _ensure_earn_api(self):
        earn_api = getattr(self, "_earn_api", None)
        if earn_api is None:
            gate_api = self._sdk()
            earn_api = gate_api.EarnApi(self._ensure_api_client())
            setattr(self, "_earn_api", earn_api)
        return earn_api

    async def transfer_funds(self, asset, amount, from_account, to_account, *, currency_pair=None, settle=None):
        gate_api = self._sdk()
        wallet_api = self._ensure_wallet_api()
        asset_text = str(asset or "").strip().upper()
        if not asset_text:
            raise Exception(fi18n('ui.backend.text.gateio_account_assets_transfer_funds_001'))
        from_text = str(from_account or "").strip().lower()
        to_text = str(to_account or "").strip().lower()
        if not from_text or not to_text:
            raise Exception(fi18n('ui.backend.text.gateio_account_assets_transfer_funds_002'))
        _, amount_text = self._normalize_positive_number_text(amount, field_name=fi18n('ui.backend.text.binance_account_assets_transfer_funds_002'))
        payload = gate_api.Transfer(
            currency=asset_text,
            _from=from_text,
            to=to_text,
            amount=amount_text,
            currency_pair=str(currency_pair or "").strip().upper() or None,
            settle=str(settle or "").strip().lower() or None,
        )
        return await self._call(wallet_api.transfer, payload)

    async def get_uni_earn_positions(self):
        earn_uni_api = self._ensure_earn_uni_api()
        return await self._call(earn_uni_api.list_user_uni_lends)

    async def redeem_uni_earn(self, asset, amount):
        gate_api = self._sdk()
        earn_uni_api = self._ensure_earn_uni_api()
        asset_text = str(asset or "").strip().upper()
        if not asset_text:
            raise Exception(fi18n('ui.backend.text.gateio_account_assets_redeem_uni_earn_001'))
        _, amount_text = self._normalize_positive_number_text(amount, field_name=fi18n('ui.backend.text.binance_account_assets_redeem_flexible_earn_003'))
        payload = gate_api.CreateUniLend(
            currency=asset_text,
            amount=amount_text,
            type="redeem",
        )
        return await self._call(earn_uni_api.create_uni_lend, payload)

    async def get_fixed_term_positions(self, *, asset=None, page=1, limit=100):
        query_params = [
            ("order_type", "1"),
            ("page", int(page or 1)),
            ("limit", int(limit or 100)),
        ]
        if str(asset or "").strip():
            query_params.append(("asset", str(asset).strip().upper()))
        return await self._call_gate_private_api(
            "/earn/fixed-term/user/lend",
            "GET",
            query_params=query_params,
        )

    async def redeem_fixed_term(self, order_id):
        order_text = str(order_id or "").strip()
        if not order_text:
            raise Exception(fi18n('ui.backend.text.gateio_account_assets_redeem_fixed_term_001'))
        payload = {"order_id": int(order_text) if order_text.isdigit() else order_text}
        return await self._call_gate_private_api(
            "/earn/fixed-term/user/pre-redeem",
            "POST",
            body=payload,
        )
