
from main_app.frontend_i18n import frontend_i18n as fi18n
import importlib

from .base import clean_decimal_str


class OKXAccountAssetsMixin:
    def _ensure_okx_response_success(self, response, action_label, *, require_id_keys=None, missing_id_label="ordId"):
        if not isinstance(response, dict):
            raise Exception(fi18n('ui.backend.text.okx_account_assets_ensure_okx_response_success_001', {'p0': str(action_label), 'p1': str(response)}))

        top_code = str(response.get("code") or "").strip()
        data = response.get("data")
        first = data[0] if isinstance(data, list) and data else {}
        detail_code = str(first.get("sCode") or "").strip() if isinstance(first, dict) else ""
        detail_msg = ""
        if isinstance(first, dict):
            detail_msg = str(first.get("sMsg") or "").strip()
        if not detail_msg:
            detail_msg = str(response.get("msg") or response).strip()
        translate = getattr(self, "translate_okx_error_msg", None)
        if callable(translate):
            detail_msg = translate(detail_code or top_code, detail_msg)

        if top_code and top_code != "0":
            raise Exception(fi18n('ui.backend.text.okx_account_assets_ensure_okx_response_success_002', {'p0': str(action_label), 'p1': str(top_code), 'p2': str(detail_msg)}))
        if detail_code and detail_code != "0":
            raise Exception(fi18n('ui.backend.text.okx_account_assets_ensure_okx_response_success_002', {'p0': str(action_label), 'p1': str(detail_code), 'p2': str(detail_msg)}))

        if require_id_keys:
            row = first if isinstance(first, dict) else {}
            if not any(str(row.get(key) or "").strip() for key in require_id_keys):
                raise Exception(fi18n('ui.backend.text.okx_account_assets_ensure_okx_response_success_003', {'p0': str(action_label), 'p1': str(missing_id_label), 'p2': str(response)}))

        return response

    def _ensure_funding(self):
        funding = getattr(self, "_funding", None)
        if funding is None:
            funding_cls = importlib.import_module("okx.Funding").FundingAPI
            funding = funding_cls(
                api_key=self.api_key or "-1",
                api_secret_key=self.api_secret or "-1",
                passphrase=self.passphrase or "-1",
                flag=self._flag(),
            )
            self._register_closer(funding)
            setattr(self, "_funding", funding)
        return funding

    def _ensure_savings(self):
        savings = getattr(self, "_savings", None)
        if savings is None:
            savings_cls = importlib.import_module("okx.Finance.Savings").SavingsAPI
            savings = savings_cls(
                api_key=self.api_key or "-1",
                api_secret_key=self.api_secret or "-1",
                passphrase=self.passphrase or "-1",
                flag=self._flag(),
            )
            self._register_closer(savings)
            setattr(self, "_savings", savings)
        return savings

    async def get_funding_balances(self, ccy=""):
        funding_api = self._ensure_funding()
        response = await self._call(
            funding_api.get_balances,
            str(ccy or "").strip().upper(),
        )
        return self._ensure_okx_response_success(response, fi18n('ui.backend.text.okx_account_assets_get_funding_balances_001'))

    async def transfer_funds(self, asset, amount, from_account, to_account, *, transfer_type="0"):
        funding_api = self._ensure_funding()
        _, amount_text = self._normalize_positive_number_text(amount, field_name=fi18n('ui.backend.text.binance_account_assets_transfer_funds_002'))
        asset_text = str(asset or "").strip().upper()
        if not asset_text:
            raise Exception(fi18n('ui.backend.text.okx_account_assets_transfer_funds_001'))
        from_text = str(from_account or "").strip()
        to_text = str(to_account or "").strip()
        if not from_text or not to_text:
            raise Exception(fi18n('ui.backend.text.okx_account_assets_transfer_funds_002'))
        response = await self._call(
            funding_api.funds_transfer,
            asset_text,
            amount_text,
            from_text,
            to_text,
            str(transfer_type or "0"),
        )
        return self._ensure_okx_response_success(
            response,
            fi18n('ui.backend.text.okx_account_assets_transfer_funds_003'),
            require_id_keys=("transId",),
            missing_id_label="transId",
        )

    async def get_savings_positions(self, asset=None):
        savings_api = self._ensure_savings()
        response = await self._call(
            savings_api.get_saving_balance,
            str(asset or "").strip().upper(),
        )
        return self._ensure_okx_response_success(response, fi18n('ui.backend.text.okx_account_assets_get_savings_positions_001'))

    async def redeem_savings(self, asset, amount, rate):
        savings_api = self._ensure_savings()
        asset_text = str(asset or "").strip().upper()
        if not asset_text:
            raise Exception(fi18n('ui.backend.text.okx_account_assets_redeem_savings_001'))
        _, amount_text = self._normalize_positive_number_text(amount, field_name=fi18n('ui.backend.text.binance_account_assets_redeem_flexible_earn_003'))
        rate_text = clean_decimal_str(rate, "")
        if not rate_text:
            raise Exception(fi18n('ui.backend.text.okx_account_assets_redeem_savings_002'))
        response = await self._call(
            savings_api.savings_purchase_redemption,
            asset_text,
            amount_text,
            "redempt",
            rate_text,
        )
        return self._ensure_okx_response_success(response, fi18n('ui.backend.text.hyperliquid_account_assets_redeem_earn_002'))
