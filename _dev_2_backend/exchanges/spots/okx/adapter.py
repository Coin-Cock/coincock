
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.native_clients.okx_client import OKXNativeClient
from exchanges.spots.base import BaseSpotSDKAdapter

from .account import SpotOKXAccountMixin
from .conditional import SpotOKXConditionalMixin
from .execution import SpotOKXExecutionMixin
from .market import SpotOKXMarketMixin
from .orders import SpotOKXOrdersMixin
from .trailing import SpotOKXTrailingMixin


class SpotOKXAdapter(
    SpotOKXMarketMixin,
    SpotOKXAccountMixin,
    SpotOKXOrdersMixin,
    SpotOKXConditionalMixin,
    SpotOKXTrailingMixin,
    SpotOKXExecutionMixin,
    BaseSpotSDKAdapter,
):
    exchange_id = "okx"
    native_client_cls = OKXNativeClient
    require_password = True

    def _build_client_kwargs(self, with_auth=True):
        return {
            "api_key": self.api_key if with_auth else "",
            "api_secret": self.secret_key if with_auth else "",
            "passphrase": self.password if with_auth else "",
            "market_type": "spot",
            "demo": self.is_testnet,
        }

    def _missing_auth_message(self):
        if not self.password:
            return fi18n('ui.backend.text.adapter_missing_auth_message_005', {'p0': str(self.account_name)})
        return super()._missing_auth_message()
