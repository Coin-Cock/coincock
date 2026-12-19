from typing import Dict, List, Optional

from .base import PredictionMarketProviderBase
from .hyperliquid.provider import HyperliquidPredictionMarketProvider
from .polymarket.provider import PolymarketPredictionMarketProvider


_PREDICTION_MARKET_PROVIDERS: Dict[str, PredictionMarketProviderBase] = {
    "hyperliquid": HyperliquidPredictionMarketProvider(),
    "polymarket": PolymarketPredictionMarketProvider(),
}


def list_prediction_market_providers() -> List[PredictionMarketProviderBase]:
    return list(_PREDICTION_MARKET_PROVIDERS.values())


def get_prediction_market_provider(provider_id: str) -> Optional[PredictionMarketProviderBase]:
    return _PREDICTION_MARKET_PROVIDERS.get(str(provider_id or "").strip().lower())
