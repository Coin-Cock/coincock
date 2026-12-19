"""Market data, positions and market-rule endpoints."""

from typing import Optional

from fastapi import APIRouter, BackgroundTasks

from exchanges.utils import get_exchange_adapter
from main_app import state
from main_app.runtime_binding import resolve_bucket_activation_checker
from main_app.runtime_services import update_account_cache
from main_modules import module_api_accounts, module_market
from market_feed import feed


router = APIRouter()


@router.get("/price")
async def get_realtime_price(
    exchange: str,
    symbol: str,
    quote_currency: str,
    account: Optional[str] = None,
    market_type: Optional[str] = None,
    price_type: Optional[str] = None,
    hyperliquid_dex_type: Optional[str] = None,
    scene: Optional[str] = None,
    context_label: Optional[str] = None,
):
    return await module_market.get_realtime_price(
        feed,
        exchange,
        symbol,
        quote_currency,
        account=account or "",
        market_type=market_type,
        price_type=price_type,
        hyperliquid_dex_type=hyperliquid_dex_type,
        scene=scene or "",
        context_label=context_label or "",
    )


@router.get("/price/direct")
async def get_realtime_price_direct_api(
    exchange: str,
    symbol: str,
    quote_currency: str,
    account: Optional[str] = None,
    market_type: Optional[str] = None,
    hyperliquid_dex_type: Optional[str] = None,
    scene: Optional[str] = None,
    context_label: Optional[str] = None,
):
    return await module_market.get_realtime_price_direct(
        get_exchange_adapter,
        exchange,
        account or "",
        symbol,
        quote_currency,
        market_type=market_type,
        hyperliquid_dex_type=hyperliquid_dex_type,
        scene=scene or "",
        context_label=context_label or "",
    )


@router.get("/funding")
async def get_funding_rate_api(
    exchange: str,
    symbol: str,
    quote_currency: str,
    hyperliquid_dex_type: Optional[str] = None,
):
    return await module_market.get_funding_rate(
        feed,
        exchange,
        symbol,
        quote_currency,
        hyperliquid_dex_type=hyperliquid_dex_type,
    )


@router.get("/rsi")
async def get_rsi_api(
    exchange: str,
    account: str,
    symbol: str,
    quote_currency: str,
    timeframe: str = "15m",
    market_type: Optional[str] = None,
    hyperliquid_dex_type: Optional[str] = None,
):
    return await module_market.get_rsi(
        get_exchange_adapter,
        exchange,
        account,
        symbol,
        quote_currency,
        timeframe,
        market_type=market_type,
        hyperliquid_dex_type=hyperliquid_dex_type,
    )


@router.get("/volume")
async def get_volume_api(
    exchange: str,
    account: str,
    symbol: str,
    quote_currency: str,
    timeframe: str = "15m",
    volume_unit: Optional[str] = None,
    market_type: Optional[str] = None,
    hyperliquid_dex_type: Optional[str] = None,
):
    return await module_market.get_volume(
        get_exchange_adapter,
        exchange,
        account,
        symbol,
        quote_currency,
        timeframe,
        volume_unit,
        market_type=market_type,
        hyperliquid_dex_type=hyperliquid_dex_type,
    )


@router.get("/positions/cache")
async def get_cached_positions_api(exchange: str, account: str, market_type: str):
    return await module_market.get_cached_positions(state.POSITION_CACHE, exchange, account, market_type)


@router.post("/positions/refresh")
async def refresh_positions_api(exchange: str, account: str, market_type: str, background_tasks: BackgroundTasks):
    return await module_market.refresh_positions(
        state.POSITION_CACHE,
        update_account_cache,
        exchange,
        account,
        market_type,
        background_tasks,
    )


@router.get("/position")
async def get_position_api(
    exchange: str,
    account: str,
    symbol: str,
    quote_currency: str,
    market_type: Optional[str] = None,
    hyperliquid_dex_type: Optional[str] = None,
    position_side: Optional[str] = None,
):
    return await module_market.get_position(
        module_api_accounts.get_managed_api_keys_snapshot(),
        feed,
        get_exchange_adapter,
        state.POSITION_CACHE,
        resolve_bucket_activation_checker(),
        exchange,
        account,
        symbol,
        quote_currency,
        market_type=market_type,
        hyperliquid_dex_type=hyperliquid_dex_type,
        position_side=position_side,
    )


@router.post("/position/refresh-single")
async def refresh_single_position_api(
    exchange: str,
    account: str,
    symbol: str,
    quote_currency: str,
    market_type: Optional[str] = None,
    hyperliquid_dex_type: Optional[str] = None,
    position_side: Optional[str] = None,
    scene: Optional[str] = None,
    margin_mode: Optional[str] = None,
):
    return await module_market.refresh_single_position_cache(
        module_api_accounts.get_managed_api_keys_snapshot(),
        feed,
        get_exchange_adapter,
        state.POSITION_CACHE,
        resolve_bucket_activation_checker(),
        exchange,
        account,
        symbol,
        quote_currency,
        market_type=market_type,
        hyperliquid_dex_type=hyperliquid_dex_type,
        position_side=position_side,
        scene=scene or "",
        margin_mode=margin_mode,
    )


@router.get("/market/rules")
async def get_market_rules_api(
    exchange: str,
    account: str,
    symbol: str,
    quote_currency: str,
    market_type: Optional[str] = None,
    hyperliquid_dex_type: Optional[str] = None,
    scene: Optional[str] = None,
    reference_owner: Optional[str] = None,
):
    return await module_market.get_market_rules(
        get_exchange_adapter,
        exchange,
        account,
        symbol,
        quote_currency,
        market_type=market_type,
        hyperliquid_dex_type=hyperliquid_dex_type,
        scene=scene or "",
        reference_owner=reference_owner or "",
    )
