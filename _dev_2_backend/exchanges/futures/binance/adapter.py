from exchanges.futures.base import BaseFuturesSDKAdapter
from exchanges.native_clients.binance_client import BinanceNativeClient

from .account import BinanceAccountMixin
from .conditional import BinanceConditionalMixin
from .execution import BinanceExecutionMixin
from .market import BinanceMarketMixin
from .orders import BinanceOrdersMixin
from .trailing import BinanceTrailingMixin


class BinanceAdapter(
    BinanceMarketMixin,
    BinanceAccountMixin,
    BinanceOrdersMixin,
    BinanceConditionalMixin,
    BinanceTrailingMixin,
    BinanceExecutionMixin,
    BaseFuturesSDKAdapter,
):
    exchange_id = "binance"
    native_client_cls = BinanceNativeClient

    def _build_client_kwargs(self, with_auth=True):
        return {
            "api_key": self.api_key if with_auth else "",
            "api_secret": self.secret_key if with_auth else "",
            "market_type": "swap",
            "demo": self.is_demo,
            "testnet": self.is_testnet,
        }
