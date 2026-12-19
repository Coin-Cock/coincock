
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.futures.base import BaseFuturesSDKAdapter
from exchanges.native_clients.hyperliquid_client import HyperliquidNativeClient

from .account import HyperliquidAccountMixin
from .conditional import HyperliquidConditionalMixin
from .execution import HyperliquidExecutionMixin
from .market import HyperliquidMarketMixin
from .orders import HyperliquidOrdersMixin
from .trailing import HyperliquidTrailingMixin


class HyperliquidAdapter(
    HyperliquidMarketMixin,
    HyperliquidAccountMixin,
    HyperliquidOrdersMixin,
    HyperliquidConditionalMixin,
    HyperliquidTrailingMixin,
    HyperliquidExecutionMixin,
    BaseFuturesSDKAdapter,
):
    exchange_id = "hyperliquid"
    native_client_cls = HyperliquidNativeClient

    def _build_client_kwargs(self, with_auth=True):
        return {
            "wallet_address": self.api_key if with_auth else "",
            "private_key": self.secret_key if with_auth else "",
            "market_type": "swap",
            "demo": self.is_demo,
            "default_slippage": 0.001,
        }

    def _missing_auth_message(self):
        return fi18n('ui.backend.text.adapter_missing_auth_message_004', {'p0': str(self.account_name)})
