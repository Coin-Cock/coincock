"""Authenticated release update operations."""

import asyncio
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from main_app import software_update as update
from main_app.authorization_store import AuthorizationError, get_authorization_store
from main_app.two_step_verification import require_two_step

router = APIRouter(prefix="/system/update")


class Selection(BaseModel):
    tag: str
    frontend_version: str | None = None
    apple_web: bool = False


class MobileSelection(BaseModel):
    tag: str
    platform: Literal["android"]
    version: str


class JobRequest(BaseModel):
    id: str


class FrontendResult(JobRequest):
    version: str
    installed: bool


def require_owner(request):
    owner = request.state.authorization_id
    try:
        get_authorization_store().require_owner(owner)
    except AuthorizationError as exc:
        raise HTTPException(403, detail={"code": "OWNER_REQUIRED"}) from exc
    return owner


def rejected(exc):
    return HTTPException(409, detail={"code": str(exc)})


def check_failure(exc):
    code = {
        "INVALID_RELEASE_SIGNATURE": "UPDATE_SIGNATURE_INVALID",
        "INVALID_RELEASE_MANIFEST": "UPDATE_SIGNATURE_INVALID",
        "UPDATE_RELEASE_DOWNGRADE": "UPDATE_RELEASE_DOWNGRADE",
    }.get(str(exc), "UPDATE_CHECK_FAILED")
    return HTTPException(503, detail={"code": code})


@router.get("/check")
async def check(
    frontend_version: str | None = None,
    mobile_platform: Literal["android"] | None = None,
    mobile_version: str | None = None,
    apple_web: bool = False,
):
    try:
        _, plan = await asyncio.to_thread(update.plan, frontend_version, mobile_platform, mobile_version, apple_web=apple_web)
        return plan
    except Exception as exc:
        raise check_failure(exc) from exc


@router.get("/status")
async def status(request: Request):
    require_owner(request)
    return update.info()


@router.get("/preview")
async def preview(id: str, request: Request):
    owner = require_owner(request)
    try:
        return update.preview(owner, id)
    except ValueError as exc:
        raise rejected(exc) from exc
    except OSError as exc:
        raise HTTPException(409, detail={"code": "UPDATE_NOT_AVAILABLE"}) from exc


@router.post("/download")
async def download(payload: Selection, request: Request):
    owner = require_owner(request)
    require_two_step(request)
    try:
        release, plan = await asyncio.to_thread(update.plan, payload.frontend_version, apple_web=payload.apple_web)
    except Exception as exc:
        raise check_failure(exc) from exc
    if release["tag"] != payload.tag:
        raise HTTPException(409, detail={"code": "UPDATE_RELEASE_CHANGED"})
    try:
        return update.start_download(owner, release, plan)
    except ValueError as exc:
        raise rejected(exc) from exc


@router.post("/mobile-download")
async def mobile_download(payload: MobileSelection, request: Request):
    require_owner(request)
    require_two_step(request)
    try:
        _, plan = await asyncio.to_thread(update.plan, None, payload.platform, payload.version)
    except Exception as exc:
        raise check_failure(exc) from exc
    mobile = plan["mobile_update"]
    if mobile is None or mobile["tag"] != payload.tag:
        raise HTTPException(409, detail={"code": "UPDATE_RELEASE_CHANGED"})
    return mobile


@router.post("/discard")
async def discard(payload: JobRequest, request: Request):
    try:
        update.discard(require_owner(request), payload.id)
    except ValueError as exc:
        raise rejected(exc) from exc


@router.post("/install")
async def install(payload: JobRequest, request: Request):
    owner = require_owner(request)
    require_two_step(request)
    try:
        return update.start_install(owner, payload.id, getattr(request.app.state, "request_service_shutdown", None))
    except ValueError as exc:
        raise rejected(exc) from exc


@router.post("/frontend-result")
async def frontend_result(payload: FrontendResult, request: Request):
    try:
        update.report_frontend(
            require_owner(request), payload.id, payload.version, payload.installed,
            getattr(request.app.state, "request_service_shutdown", None),
        )
    except ValueError as exc:
        raise rejected(exc) from exc
