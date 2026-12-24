
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.futures.base import BaseFuturesSDKAdapter
from exchanges.native_clients.okx_client import OKXNativeClient

from .account import OKXAccountMixin
from .conditional import OKXConditionalMixin
from .execution import OKXExecutionMixin
from .market import OKXMarketMixin
from .orders import OKXOrdersMixin
from .trailing import OKXTrailingMixin
from exchanges.core.order_margin_mode import current_margin_mode, require_margin_mode


class OKXAdapter(
    OKXMarketMixin,
    OKXAccountMixin,
    OKXOrdersMixin,
    OKXConditionalMixin,
    OKXTrailingMixin,
    OKXExecutionMixin,
    BaseFuturesSDKAdapter,
):
    exchange_id = "okx"
    uses_contract_order_quantity = True
    native_client_cls = OKXNativeClient
    require_password = True
    single_market_execution = True
    strict_position_snapshot = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.margin_mode = current_margin_mode()

    def order_margin_mode(self):
        return require_margin_mode(self.margin_mode)

    def _build_client_kwargs(self, with_auth=True):
        return {
            "api_key": self.api_key if with_auth else "",
            "api_secret": self.secret_key if with_auth else "",
            "passphrase": self.password if with_auth else "",
            "market_type": "swap",
            "demo": self.is_testnet,
            "margin_mode": self.margin_mode,
        }

    def _missing_auth_message(self):
        if not self.password:
            return fi18n('ui.backend.text.adapter_missing_auth_message_005', {'p0': str(self.account_name)})
        return super()._missing_auth_message()
