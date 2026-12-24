from exchanges.futures.base import BaseFuturesSDKAdapter
from exchanges.native_clients.gateio_client import GateIONativeClient
from exchanges.core.order_margin_mode import current_margin_mode, require_margin_mode

from .account import GateIOAccountMixin
from .conditional import GateIOConditionalMixin
from .execution import GateIOExecutionMixin
from .market import GateIOMarketMixin
from .native_chase import GateIONativeChaseMixin
from .orders import GateIOOrdersMixin
from .trailing import GateIOTrailingMixin


class GateIOAdapter(
    GateIONativeChaseMixin,
    GateIOMarketMixin,
    GateIOAccountMixin,
    GateIOOrdersMixin,
    GateIOConditionalMixin,
    GateIOTrailingMixin,
    GateIOExecutionMixin,
    BaseFuturesSDKAdapter,
):
    exchange_id = "gateio"
    uses_contract_order_quantity = True
    native_client_cls = GateIONativeClient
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
            "market_type": "swap",
            "demo": self.is_demo,
            "margin_mode": self.margin_mode,
        }
