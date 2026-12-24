from abc import ABC, abstractmethod
from typing import Optional
from exchanges.core.auth_failure import guard_prediction_market_call
from exchanges.order_outcome import guard_provider_submission

from predictionMarkets.models import (
    PredictionMarketMarketSnapshot,
    PredictionMarketOrderPreviewRequest,
    PredictionMarketOrderPreviewResponse,
    PredictionMarketProviderAccountSummary,
    PredictionMarketProviderSummary,
    PredictionMarketResolvedInstrument,
)


class PredictionMarketProviderBase(ABC):
    provider_id = ""
    display_name = ""

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        for name in (
            "submit_order", "submit_limit_order_batch", "get_order_details",
            "cancel_order", "cancel_orders", "fetch_open_orders",
        ):
            method = cls.__dict__.get(name)
            if method is not None:
                method = guard_prediction_market_call(method)
                if name in {"submit_order", "submit_limit_order_batch"}:
                    method = guard_provider_submission(method)
                setattr(cls, name, method)

    @abstractmethod
    def get_catalog_summary(self) -> PredictionMarketProviderSummary:
        raise NotImplementedError

    @abstractmethod
    def get_account_summary(
        self,
        account_id: Optional[str],
    ) -> Optional[PredictionMarketProviderAccountSummary]:
        raise NotImplementedError

    @abstractmethod
    def preview_order(
        self,
        payload: PredictionMarketOrderPreviewRequest,
    ) -> PredictionMarketOrderPreviewResponse:
        raise NotImplementedError

    @abstractmethod
    def submit_order(
        self,
        payload: PredictionMarketOrderPreviewRequest,
        preview: PredictionMarketOrderPreviewResponse,
        log_tag: Optional[str] = None,
    ) -> dict:
        raise NotImplementedError

    def resolve_instrument_identifier(
        self,
        raw_identifier: str,
        account_id: Optional[str] = None,
        outcome: Optional[str] = None,
    ) -> PredictionMarketResolvedInstrument:
        raise NotImplementedError

    def fetch_market_snapshot(
        self,
        token_id: str,
        account_id: Optional[str] = None,
    ) -> PredictionMarketMarketSnapshot:
        raise NotImplementedError

    def fetch_reference_price(
        self,
        token_id: str,
        account_id: Optional[str] = None,
        price_type: str = "LAST",
        market_slug: Optional[str] = None,
        selected_outcome: Optional[str] = None,
    ) -> dict:
        raise NotImplementedError

    def build_runtime_snapshot(self, account_id: Optional[str] = None, *, scene: str = "") -> dict:
        raise NotImplementedError

    def build_positions_runtime_summary(self) -> dict:
        raise NotImplementedError

    def build_subscriptions_runtime_summary(self) -> dict:
        raise NotImplementedError

    def cancel_order(
        self,
        order_id: str,
        account_id: Optional[str] = None,
        log_tag: Optional[str] = None,
    ) -> dict:
        raise NotImplementedError

    def supports_market_ws(self) -> bool:
        return False

    def get_market_ws_endpoint(self, connection_key: Optional[str] = None) -> str:
        return ""

    def build_market_ws_heartbeat(self):
        return None

    def is_market_ws_heartbeat_reply(self, payload: object) -> bool:
        return False

    def build_market_ws_connection_key(self, context: Optional[dict] = None) -> str:
        return self.provider_id

    def build_market_ws_asset_id(self, context: Optional[dict] = None) -> str:
        return str((context or {}).get("token_id") or "").strip()

    def build_market_ws_subscribe_message(
        self,
        asset_ids: list[str],
        initial: bool = False,
        connection_key: Optional[str] = None,
    ):
        return {}

    def build_market_ws_unsubscribe_message(
        self,
        asset_ids: list[str],
        connection_key: Optional[str] = None,
    ):
        return {}

    def parse_market_ws_message(self, payload: object, connection_key: Optional[str] = None) -> list[dict]:
        return []
