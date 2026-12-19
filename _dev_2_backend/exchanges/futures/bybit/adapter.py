from exchanges.futures.base import BaseFuturesSDKAdapter
from exchanges.native_clients.bybit_futures_client import BybitFuturesNativeClient

from .account import BybitAccountMixin
from .conditional import BybitConditionalMixin
from .execution import BybitExecutionMixin
from .market import BybitMarketMixin
from .orders import BybitOrdersMixin
from .trailing import BybitTrailingMixin


class BybitAdapter(
    BybitMarketMixin,
    BybitAccountMixin,
    BybitOrdersMixin,
    BybitConditionalMixin,
    BybitTrailingMixin,
    BybitExecutionMixin,
    BaseFuturesSDKAdapter,
):
    exchange_id = "bybit"
    native_client_cls = BybitFuturesNativeClient

    def _build_client_kwargs(self, with_auth=True):
        return {
            "api_key": self.api_key if with_auth else "",
            "api_secret": self.secret_key if with_auth else "",
            "market_type": "swap",
            "demo": self.is_demo,
            "testnet": False,
        }
