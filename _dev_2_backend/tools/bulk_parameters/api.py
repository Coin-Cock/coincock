"""批量调参只返回结构化数据，由前端翻译文本。"""

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool, confloat

from tools.bulk_parameters import service

router = APIRouter(prefix="/tools/futures-parameters")


class BulkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    exchange: str
    account: str = Field(min_length=1)
    leverage_settings: dict[
        Literal["unified", "cross", "isolated_long", "isolated_short"],
        confloat(strict=True, gt=0, allow_inf_nan=False),
    ]
    adjust_margin: StrictBool
    margin_mode: Literal["cross", "isolated"] | None = None
    quotes: list[Literal["USDT", "USDC"]]
    excluded: list[str] = Field(default_factory=list, max_length=1000)


@router.get("/job")
async def job():
    return service.job_snapshot()


@router.post("/job")
async def execute(payload: BulkRequest):
    reason = service.validate_request(payload)
    if reason:
        raise HTTPException(400, detail={"code": reason})
    job = service.start_job(payload)
    if job is None:
        raise HTTPException(409, detail={"code": "already_running"})
    return job
