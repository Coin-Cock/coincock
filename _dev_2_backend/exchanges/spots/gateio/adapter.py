from exchanges.native_clients.gateio_client import GateIONativeClient
from exchanges.spots.base import BaseSpotSDKAdapter

from .account import SpotGateIOAccountMixin
from .conditional import SpotGateIOConditionalMixin
from .execution import SpotGateIOExecutionMixin
from .market import SpotGateIOMarketMixin
from .orders import SpotGateIOOrdersMixin
from .trailing import SpotGateIOTrailingMixin


class SpotGateIOAdapter(
    SpotGateIOMarketMixin,
    SpotGateIOAccountMixin,
    SpotGateIOOrdersMixin,
    SpotGateIOConditionalMixin,
    SpotGateIOTrailingMixin,
    SpotGateIOExecutionMixin,
    BaseSpotSDKAdapter,
):
    exchange_id = "gateio"
    native_client_cls = GateIONativeClient

    def _build_client_kwargs(self, with_auth=True):
        return {
            "api_key": self.api_key if with_auth else "",
            "api_secret": self.secret_key if with_auth else "",
            "market_type": "spot",
            "demo": self.is_demo,
        }
