
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.native_clients.bitget_client import BitgetNativeClient
from exchanges.spots.base import BaseSpotSDKAdapter

from .account import SpotBitgetAccountMixin
from .conditional import SpotBitgetConditionalMixin
from .execution import SpotBitgetExecutionMixin
from .market import SpotBitgetMarketMixin
from .orders import SpotBitgetOrdersMixin
from .trailing import SpotBitgetTrailingMixin


class SpotBitgetAdapter(
    SpotBitgetMarketMixin,
    SpotBitgetAccountMixin,
    SpotBitgetOrdersMixin,
    SpotBitgetConditionalMixin,
    SpotBitgetTrailingMixin,
    SpotBitgetExecutionMixin,
    BaseSpotSDKAdapter,
):
    exchange_id = "bitget"
    native_client_cls = BitgetNativeClient
    require_password = True

    def _build_client_kwargs(self, with_auth=True):
        return {
            "api_key": self.api_key if with_auth else "",
            "api_secret": self.secret_key if with_auth else "",
            "passphrase": self.password if with_auth else "",
            "market_type": "spot",
            "demo": self.is_demo,
            "use_server_time": bool(with_auth),
        }

    def _missing_auth_message(self):
        if not self.password:
            return fi18n('ui.backend.text.adapter_missing_auth_message_006', {'p0': str(self.account_name)})
        return super()._missing_auth_message()
