"""Prediction-market queries and runtime endpoints."""

from main_app.log_text import log_message
import asyncio
import time
from typing import Optional

from fastapi import APIRouter, HTTPException

from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules import module_prediction_market_runtime, module_subscription_data
from main_modules.runtime_scene import SCENE_MANUAL_REFRESH, normalize_runtime_scene
from predictionMarkets.feed_manager import prediction_market_feed
from predictionMarkets.providers.hyperliquid.hyperliquid_outcome_meta import fetch_hyperliquid_outcome_meta
from predictionMarkets.providers.registry import get_prediction_market_provider


router = APIRouter()


@router.get("/pm/runtime")
async def get_pm_runtime_api():
    try:
        return module_prediction_market_runtime.build_prediction_market_runtime_summary()
    except Exception:
        return {"updated_at": "", "count": 0, "items": []}


@router.post("/pm/positions/refresh-token")
async def refresh_pm_token_position_api(
    account: str,
    token_id: str,
    provider_id: Optional[str] = None,
    scene: Optional[str] = None,
):
    result = await module_prediction_market_runtime.refresh_token_position(
        account,
        token_id,
        provider_id=provider_id or None,
        scene=normalize_runtime_scene(scene, default=SCENE_MANUAL_REFRESH),
    )
    status = str(result.get("status") or "").strip().lower()
    if status == "invalid":
        raise HTTPException(status_code=400, detail=fi18n("ui.backend.text.pm_account_and_token_required"))
    if status == "error":
        raise HTTPException(
            status_code=500,
            detail=str(result.get("error") or fi18n("ui.backend.text.pm_position_refresh_failed")),
        )
    return result


@router.get("/pm/subscriptions/runtime")
async def get_pm_subscriptions_runtime_api():
    try:
        return await prediction_market_feed.build_subscription_runtime_summary(
            resolve_reference_cb=module_subscription_data.build_reference_snapshot,
        )
    except Exception:
        return {"updated_at": "", "count": 0, "items": []}


@router.get("/pm/price")
async def get_pm_realtime_price_api(
    event_identifier: str,
    provider_id: Optional[str] = None,
    account: Optional[str] = None,
    outcome_side: Optional[str] = None,
    price_type: str = "LAST",
    scene: Optional[str] = None,
    context_label: Optional[str] = None,
):
    try:
        result = await module_prediction_market_runtime.get_prediction_market_reference_price(
            event_identifier=event_identifier,
            provider_id=provider_id or None,
            account_id=account or None,
            outcome_side=outcome_side,
            price_type=price_type,
            scene=scene or "",
            context_label=context_label or "",
        )
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/pm/parse-token-ids")
async def parse_pm_token_ids_api(
    event_identifier: str,
    account: Optional[str] = None,
):
    started_at = time.perf_counter()
    identifier_preview = str(event_identifier or "").strip().replace("\n", " ")
    if len(identifier_preview) > 180:
        identifier_preview = f"{identifier_preview[:180]}..."
    dlog("PM-PARSE", log_message('main_routers_prediction_market.parse_pm_token_ids_api_05', f"{account or '-'}", f"{identifier_preview}"))
    pm_provider = get_prediction_market_provider("polymarket")
    if pm_provider is None:
        dlog("PM-PARSE", log_message('main_routers_prediction_market.parse_pm_token_ids_api_04'))
        raise HTTPException(status_code=500, detail=fi18n("ui.backend.text.pm_provider_not_found"))
    try:
        result = await asyncio.to_thread(
            pm_provider.parse_event_markets,
            event_identifier,
            account or None,
        )
        dlog(
            "PM-PARSE",
            log_message(
                'main_routers_prediction_market.parse_pm_token_ids_api_03',
                f"{getattr(result, 'count', '-')}",
                f"{int((time.perf_counter() - started_at) * 1000)}",
            ),
        )
        return result
    except ValueError as exc:
        dlog(
            "PM-PARSE",
            log_message(
                'main_routers_prediction_market.parse_pm_token_ids_api_02',
                f"{int((time.perf_counter() - started_at) * 1000)}",
                f"{str(exc)}",
            ),
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        dlog(
            "PM-PARSE",
            log_message(
                'main_routers_prediction_market.parse_pm_token_ids_api_01',
                f"{type(exc).__name__}",
                f"{int((time.perf_counter() - started_at) * 1000)}",
                f"{str(exc)}",
            ),
        )
        raise


@router.get("/pm/hyperliquid/outcome-meta")
async def get_hyperliquid_outcome_meta_api(environment: str = "mainnet"):
    try:
        return await asyncio.to_thread(fetch_hyperliquid_outcome_meta, environment)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/pm/yield-snapshot")
async def get_pm_yield_snapshot_api(
    token_id: str,
    amount: Optional[str] = None,
    account: Optional[str] = None,
):
    pm_provider = get_prediction_market_provider("polymarket")
    if pm_provider is None:
        raise HTTPException(status_code=500, detail=fi18n("ui.backend.text.pm_provider_not_found"))
    try:
        return await asyncio.to_thread(
            pm_provider.build_yield_snapshot,
            token_id,
            amount,
            account or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
