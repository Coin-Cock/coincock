from exchanges.native_clients.bybit_client import BybitNativeClient
from exchanges.spots.base import BaseSpotSDKAdapter

from .account import SpotBybitAccountMixin
from .conditional import SpotBybitConditionalMixin
from .execution import SpotBybitExecutionMixin
from .market import SpotBybitMarketMixin
from .orders import SpotBybitOrdersMixin
from .trailing import SpotBybitTrailingMixin


class SpotBybitAdapter(
    SpotBybitMarketMixin,
    SpotBybitAccountMixin,
    SpotBybitOrdersMixin,
    SpotBybitConditionalMixin,
    SpotBybitTrailingMixin,
    SpotBybitExecutionMixin,
    BaseSpotSDKAdapter,
):
    exchange_id = "bybit"
    native_client_cls = BybitNativeClient

    def _build_client_kwargs(self, with_auth=True):
        return {
            "api_key": self.api_key if with_auth else "",
            "api_secret": self.secret_key if with_auth else "",
            "market_type": "spot",
            "demo": self.is_demo,
            "testnet": False,
        }
