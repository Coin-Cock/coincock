"""市场规则管理页面与页面引用生命周期。"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from market_rules import runtime
from market_rules.store import store


router = APIRouter()


class SettingsRequest(BaseModel):
    enabled: bool | None = None
    unused_retention_days: float | None = Field(default=None, gt=0, le=36500)
    update_interval_hours: float | None = Field(default=None, gt=0, le=36500)


class RuleRequest(BaseModel):
    rule_id: str


class ReferencesRequest(BaseModel):
    owner: str
    rule_ids: list[str]


@router.get("/settings/market-rule-data")
async def get_settings():
    store.bootstrap()
    return dict(store.settings)


@router.post("/settings/market-rule-data")
async def update_settings(payload: SettingsRequest):
    return store.update_settings(payload.model_dump(exclude_none=True))


@router.get("/market-rule-data/runtime")
async def get_runtime():
    return runtime.summary()


@router.post("/market-rule-data/refresh-all")
async def refresh_all():
    return await runtime.refresh_all()


@router.post("/market-rule-data/delete-all")
async def delete_all():
    store.delete()
    return {"success": True}


@router.post("/market-rule-data/refresh")
async def refresh_one(payload: RuleRequest):
    try:
        await store.refresh(payload.rule_id)
        store.save()
    except KeyError:
        raise HTTPException(404, detail={"code": "market_rule_missing"})
    except Exception:
        raise HTTPException(502, detail={"code": "market_rule_refresh_failed"})
    return {"success": True}


@router.post("/market-rule-data/delete")
async def delete_one(payload: RuleRequest):
    store.delete(payload.rule_id)
    return {"success": True}


@router.post("/market-rule-data/references")
async def update_references(payload: ReferencesRequest):
    owner = f"PAGE:{payload.owner}"
    wanted = set(payload.rule_ids)
    for key, refs in store.references.items():
        if owner in refs and key not in wanted:
            refs.pop(owner)
            if key in store.entries:
                store.touch(key, owner="")
    for key in wanted:
        store.touch(key, owner, lease_seconds=45)
    return {"revision": store.revision, "missing": [key for key in wanted if key not in store.entries]}
