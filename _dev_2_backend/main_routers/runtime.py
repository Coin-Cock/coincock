"""Position, open-order and subscription runtime endpoints."""

from fastapi import APIRouter, HTTPException

from main_app.schemas import PositionRuntimeSpotAvgPriceRequest
from main_modules import (
    module_order_runtime,
    module_position,
    module_prediction_market_runtime,
    module_subscription_data,
)
from main_modules.runtime_scene import (
    SCENE_EARN_REDEEM_REFRESH,
    SCENE_MANUAL_DISCONNECT,
    SCENE_MANUAL_RECONNECT,
    SCENE_MANUAL_REFRESH,
)
from market_feed import feed


router = APIRouter()


def _is_prediction_market_request(exchange: str, market_type: str) -> bool:
    exchange_text = str(exchange or "").strip().lower()
    market_text = str(market_type or "").strip().upper()
    return market_text == "PM" and exchange_text in {"polymarket", "hyperliquid"}


@router.get("/positions/runtime")
async def get_positions_runtime_api():
    return module_position.build_runtime_summary()


@router.get("/orders/runtime")
async def get_orders_runtime_api():
    return module_order_runtime.build_runtime_summary()


@router.get("/subscriptions/runtime")
async def get_subscriptions_runtime_api():
    return await module_subscription_data.build_runtime_summary(feed)


@router.get("/pm/positions/runtime")
async def get_pm_positions_runtime_api():
    try:
        return module_prediction_market_runtime.build_runtime_summary()
    except Exception:
        return {"updated_at": "", "refresh_interval_minutes": 5, "items": []}


@router.post("/positions/runtime/refresh")
async def refresh_positions_runtime_bucket_api(exchange: str, account: str, market_type: str):
    exchange_text = str(exchange or "").strip().lower()
    if _is_prediction_market_request(exchange_text, market_type):
        if exchange_text != "polymarket":
            result = await module_prediction_market_runtime.refresh_dynamic_provider_account_runtime(
                exchange_text,
                account,
                scene=SCENE_MANUAL_REFRESH,
            )
            return {"status": result.get("status") or "ok", "data": result.get("data") or {}}
        status = module_prediction_market_runtime.schedule_refresh_account(
            account,
            scene=SCENE_MANUAL_REFRESH,
        )
        return {
            "status": status,
            "data": module_prediction_market_runtime.build_account_runtime_snapshot(account),
        }
    status = module_position.schedule_update_account_cache(
        exchange,
        account,
        market_type,
        scene=SCENE_MANUAL_REFRESH,
        reconnect=False,
    )
    return {
        "status": status,
        "data": module_position.build_bucket_runtime_snapshot(exchange, account, market_type),
    }


@router.post("/positions/runtime/refresh-spot-earn")
async def refresh_positions_runtime_spot_earn_api(exchange: str, account: str):
    status = module_position.schedule_refresh_spot_earn_positions(
        exchange,
        account,
        scene=SCENE_EARN_REDEEM_REFRESH,
    )
    return {
        "status": status,
        "data": module_position.build_bucket_runtime_snapshot(exchange, account, "SPOT"),
    }


@router.post("/positions/runtime/reconnect")
async def reconnect_positions_runtime_bucket_api(exchange: str, account: str, market_type: str):
    exchange_text = str(exchange or "").strip().lower()
    if _is_prediction_market_request(exchange_text, market_type):
        if exchange_text != "polymarket":
            result = await module_prediction_market_runtime.refresh_dynamic_provider_account_runtime(
                exchange_text,
                account,
                scene=SCENE_MANUAL_RECONNECT,
            )
            return {"status": result.get("status") or "ok", "data": result.get("data") or {}}
        status = module_prediction_market_runtime.schedule_refresh_account(
            account,
            scene=SCENE_MANUAL_RECONNECT,
        )
        return {
            "status": status,
            "data": module_prediction_market_runtime.build_account_runtime_snapshot(account),
        }
    status = module_position.schedule_update_account_cache(
        exchange,
        account,
        market_type,
        scene=SCENE_MANUAL_RECONNECT,
        reconnect=True,
    )
    return {
        "status": status,
        "data": module_position.build_bucket_runtime_snapshot(exchange, account, market_type),
    }


@router.post("/positions/runtime/disconnect")
async def disconnect_positions_runtime_bucket_api(exchange: str, account: str, market_type: str):
    exchange_text = str(exchange or "").strip().lower()
    if _is_prediction_market_request(exchange_text, market_type):
        if exchange_text != "polymarket":
            result = await module_prediction_market_runtime.disconnect_dynamic_provider_account_runtime(
                exchange_text,
                account,
                scene=SCENE_MANUAL_DISCONNECT,
            )
            return {"status": result.get("status") or "ok", "data": result.get("data") or {}}
        result = await module_prediction_market_runtime.disconnect_account_runtime(
            account,
            scene=SCENE_MANUAL_DISCONNECT,
        )
        return {
            "status": result.get("status") or "ok",
            "data": module_prediction_market_runtime.build_account_runtime_snapshot(account),
        }
    result = await module_position.disconnect_bucket_client(
        exchange,
        account,
        market_type,
        scene=SCENE_MANUAL_DISCONNECT,
    )
    return {
        "status": result.get("status") or "ok",
        "data": module_position.build_bucket_runtime_snapshot(exchange, account, market_type),
    }


@router.post("/positions/runtime/connect")
async def connect_positions_runtime_bucket_api(exchange: str, account: str, market_type: str):
    exchange_text = str(exchange or "").strip().lower()
    if _is_prediction_market_request(exchange_text, market_type):
        if exchange_text != "polymarket":
            result = await module_prediction_market_runtime.refresh_dynamic_provider_account_runtime(
                exchange_text,
                account,
                scene=SCENE_MANUAL_RECONNECT,
            )
            return {"status": result.get("status") or "ok", "data": result.get("data") or {}}
        status = module_prediction_market_runtime.schedule_refresh_account(
            account,
            scene=SCENE_MANUAL_RECONNECT,
        )
        return {
            "status": status,
            "data": module_prediction_market_runtime.build_account_runtime_snapshot(account),
        }
    status = module_position.schedule_update_account_cache(
        exchange,
        account,
        market_type,
        scene=SCENE_MANUAL_RECONNECT,
        reconnect=False,
    )
    return {
        "status": status,
        "data": module_position.build_bucket_runtime_snapshot(exchange, account, market_type),
    }


@router.post("/orders/runtime/refresh")
async def refresh_orders_runtime_bucket_api(exchange: str, account: str, market_type: str):
    status = module_order_runtime.schedule_update_account_cache(
        exchange,
        account,
        market_type,
        scene=SCENE_MANUAL_REFRESH,
        reconnect=False,
    )
    return {
        "status": status,
        "data": module_order_runtime.build_bucket_runtime_snapshot(exchange, account, market_type),
    }


@router.post("/orders/runtime/reconnect")
async def reconnect_orders_runtime_bucket_api(exchange: str, account: str, market_type: str):
    status = module_order_runtime.schedule_update_account_cache(
        exchange,
        account,
        market_type,
        scene=SCENE_MANUAL_RECONNECT,
        reconnect=True,
    )
    return {
        "status": status,
        "data": module_order_runtime.build_bucket_runtime_snapshot(exchange, account, market_type),
    }


@router.post("/orders/runtime/disconnect")
async def disconnect_orders_runtime_bucket_api(exchange: str, account: str, market_type: str):
    result = await module_order_runtime.disconnect_bucket_client(
        exchange,
        account,
        market_type,
        scene=SCENE_MANUAL_DISCONNECT,
    )
    return {
        "status": result.get("status") or "ok",
        "data": module_order_runtime.build_bucket_runtime_snapshot(exchange, account, market_type),
    }


@router.post("/orders/runtime/connect")
async def connect_orders_runtime_bucket_api(exchange: str, account: str, market_type: str):
    status = module_order_runtime.schedule_update_account_cache(
        exchange,
        account,
        market_type,
        scene=SCENE_MANUAL_RECONNECT,
        reconnect=False,
    )
    return {
        "status": status,
        "data": module_order_runtime.build_bucket_runtime_snapshot(exchange, account, market_type),
    }


@router.post("/positions/runtime/spot-avg-price")
async def update_positions_runtime_spot_avg_price_api(payload: PositionRuntimeSpotAvgPriceRequest):
    clear_avg_price = payload.clear_avg_price
    if clear_avg_price is None:
        clear_avg_price = payload.clearAvgPrice
    try:
        saved = module_position.set_saved_spot_avg_price(
            payload.exchange,
            payload.account,
            payload.symbol,
            None if clear_avg_price else payload.avg_price,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "status": "ok",
        "saved": saved,
        "data": module_position.build_bucket_runtime_snapshot(
            payload.exchange,
            payload.account,
            "SPOT",
        ),
    }
