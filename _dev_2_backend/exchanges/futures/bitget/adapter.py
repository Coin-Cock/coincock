
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.futures.base import BaseFuturesSDKAdapter
from exchanges.native_clients.bitget_client import BitgetNativeClient

from .account import BitgetAccountMixin
from .conditional import BitgetConditionalMixin
from .execution import BitgetExecutionMixin
from .market import BitgetMarketMixin
from .orders import BitgetOrdersMixin
from .trailing import BitgetTrailingMixin


class BitgetAdapter(
    BitgetMarketMixin,
    BitgetAccountMixin,
    BitgetOrdersMixin,
    BitgetConditionalMixin,
    BitgetTrailingMixin,
    BitgetExecutionMixin,
    BaseFuturesSDKAdapter,
):
    exchange_id = "bitget"
    native_client_cls = BitgetNativeClient
    require_password = True

    def _build_client_kwargs(self, with_auth=True):
        return {
            "api_key": self.api_key if with_auth else "",
            "api_secret": self.secret_key if with_auth else "",
            "passphrase": self.password if with_auth else "",
            "market_type": "swap",
            "demo": self.is_demo,
            "use_server_time": True,
        }

    def _missing_auth_message(self):
        if not self.password:
            return fi18n('ui.backend.text.adapter_missing_auth_message_003', {'p0': str(self.account_name)})
        return super()._missing_auth_message()
