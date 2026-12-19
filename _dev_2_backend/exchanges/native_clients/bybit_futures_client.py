from main_app.frontend_i18n import frontend_i18n as fi18n

from .bybit_common import BybitClientBase
from .bybit_contracts import BybitContractsMixin, BybitPositionModeError


class BybitFuturesNativeClient(BybitContractsMixin, BybitClientBase):
    async def _prepare_market_access(self):
        await self.load_markets()

    async def _prepare_order_payload(self, payload, symbol, side):
        if self.market_type != "spot":
            payload["positionIdx"] = await self.resolve_position_idx(
                symbol, side, payload.get("reduceOnly", False), payload.get("positionIdx"),
            )

    def _validate_trading_stop(self, payload):
        if self.market_type != "spot" and self.market(payload["symbol"])["quote"] in {"USDT", "USDC"} and payload.get("positionIdx") not in {1, 2}:
            raise BybitPositionModeError(fi18n("ui.backend.text.bybit_perpetual_hedge_mode_required"))

    def _resolve_order_symbol(self, raw, symbol):
        return self.market(raw.get("symbol") or symbol)["symbol"]

    def _resolve_execution_symbol(self, raw, symbol):
        return self.market(raw["symbol"])["symbol"]
