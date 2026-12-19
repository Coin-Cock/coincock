"""Preview the exact REST quantity used by quantity alerts."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from main_app.frontend_i18n import frontend_i18n
from strategies.alert_modules.position_quantity_data import fetch_position_quantity, PREFIX

router = APIRouter()


class PositionQuantityPreview(BaseModel):
    exchange: str
    account: str
    marketType: str
    symbol: str = ""
    quoteCurrency: str = ""
    positionSide: str = "LONG"
    spotQuantityScope: str = "TRADABLE"
    selectedTokenId: str = ""
    hyperliquid_dex_type: str = ""


@router.post("/alerts/position-quantity/preview")
async def position_quantity_preview(payload: PositionQuantityPreview):
    try:
        return {"quantity": await fetch_position_quantity(payload.model_dump())}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=frontend_i18n(PREFIX + "query_failed_detail", {"reason": str(exc)})) from exc
