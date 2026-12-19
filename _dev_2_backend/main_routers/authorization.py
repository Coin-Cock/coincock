"""Read and manage client authorizations without exposing stored credentials."""

import json
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response
from PIL import Image
from pydantic import BaseModel, Field

from exchanges.utils import dlog
from main_app.auth import API_KEY_NAME
from main_app.auth_ip_guard import PAIR_PATH, SESSION_PATH
from main_app.authorization_bundle import AuthorizationEndpoint
from main_app.authorization_store import AuthorizationError, get_authorization_store
from main_app.log_text import log_message
from main_app.two_step_verification import require_two_step
from main_app.user_center_profile import MAX_AVATAR_BYTES, get_user_center_profile, normalize_avatar
from main_routers.two_step_verification import router as two_step_router


router = APIRouter()
router.include_router(two_step_router)
GEOIP_DB = Path(__file__).resolve().parents[1] / "data" / "security" / "dbip-city-lite.mmdb"


def location_for_ip(ip):
    if not ip or not GEOIP_DB.is_file():
        return None
    try:
        import maxminddb
        with maxminddb.open_database(str(GEOIP_DB)) as reader:
            row = reader.get(ip) or {}
            names = [row.get(key, {}).get("names", {}) for key in ("city", "country")]
            return {lang: [name.get(lang) or name.get("en") for name in names if name] for lang in ("zh-CN", "en")}
    except (ImportError, OSError, ValueError):
        return None


class ClientPresenceRequest(BaseModel):
    client_id: UUID
    device: str = Field(min_length=1, max_length=120)


class PresenceReport(ClientPresenceRequest):
    after: int | None = Field(default=None, ge=0, le=9_007_199_254_740_991)


class PairingRequest(ClientPresenceRequest):
    code: str = Field(min_length=1, max_length=80)


class RenameRequest(BaseModel):
    alias: str = Field(min_length=1, max_length=64)
    client_id: UUID | None = None


class SharedRevokeRequest(BaseModel):
    grant_id: int = Field(gt=0)


class ProfileRenameRequest(BaseModel):
    nickname: str = Field(min_length=1, max_length=32)


def management_error(exc, owner_id, target_id=None):
    dlog("AUTH", log_message("authorization.management_rejected", owner_id, target_id or "-", exc.code))
    return HTTPException(status_code=exc.status, detail={"code": exc.code})


@router.post(PAIR_PATH)
async def pair(request: Request, response: Response):
    ip = request.client.host if request.client else "unknown"
    store = get_authorization_store()
    try:
        store.allow_pair_attempt(ip)
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 2048:
                raise AuthorizationError("PAIR_CODE_INVALID", 403)
        payload = PairingRequest.model_validate(json.loads(body))
        device = " ".join(payload.device.split())
        if not device:
            raise AuthorizationError("PAIR_DEVICE_INVALID")
        token, pending = store.redeem(
            payload.code, device, ip, str(payload.client_id), previous_token=request.headers.get(API_KEY_NAME),
        )
    except AuthorizationError as exc:
        dlog("AUTH", log_message("authorization.pair_rejected", ip, exc.code))
        raise HTTPException(status_code=exc.status, detail={"code": exc.code}) from None
    except ValueError:
        dlog("AUTH", log_message("authorization.pair_rejected", ip, "PAIR_REQUEST_INVALID"))
        raise HTTPException(status_code=400, detail={"code": "PAIR_REQUEST_INVALID"}) from None
    response.headers["Cache-Control"] = "no-store"
    return {"token": token, "pending": pending}


@router.get(SESSION_PATH)
@router.post(SESSION_PATH)
async def session(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return {"current_id": request.state.authorization_id}


@router.put("/authorization/presence")
async def report_presence(payload: PresenceReport, request: Request, response: Response):
    grant_id = request.state.authorization_id
    device = " ".join(payload.device.split())
    if not device:
        raise management_error(AuthorizationError("PAIR_DEVICE_INVALID"), grant_id)
    ip = request.client.host if request.client else "unknown"
    try:
        presence = get_authorization_store().report_presence(grant_id, str(payload.client_id), device, ip, payload.after)
    except AuthorizationError as exc:
        raise management_error(exc, grant_id) from None
    response.headers["Cache-Control"] = "no-store"
    return presence


@router.delete(SESSION_PATH, status_code=204)
async def revoke_session(request: Request):
    grant_id = request.state.authorization_id
    try:
        get_authorization_store().revoke(grant_id, grant_id, allow_last=True)
    except AuthorizationError as exc:
        raise management_error(exc, grant_id) from None


@router.get("/authorization/profile")
async def read_profile(response: Response, avatar_id: str | None = Query(default=None, max_length=64)):
    response.headers["Cache-Control"] = "no-store"
    return get_user_center_profile().read(avatar_id)


@router.patch("/authorization/profile")
async def rename_profile(payload: ProfileRenameRequest, request: Request):
    owner_id = request.state.authorization_id
    nickname = payload.nickname.strip()
    try:
        if not nickname or any(ord(char) < 32 or 127 <= ord(char) <= 159 for char in nickname):
            raise AuthorizationError("AUTH_PROFILE_NICKNAME_INVALID")
        changed = get_user_center_profile().rename(owner_id, nickname)
    except AuthorizationError as exc:
        raise management_error(exc, owner_id) from None
    if changed:
        dlog("AUTH", log_message("authorization.profile_nickname_changed", owner_id))
    return {"nickname": nickname}


@router.delete("/authorization/profile/avatar", status_code=204)
async def remove_profile_avatar(request: Request):
    owner_id = request.state.authorization_id
    try:
        changed = get_user_center_profile().remove_avatar(owner_id)
    except AuthorizationError as exc:
        raise management_error(exc, owner_id) from None
    if changed:
        dlog("AUTH", log_message("authorization.profile_avatar_removed", owner_id))
    return Response(status_code=204)


@router.put("/authorization/profile/avatar")
async def replace_profile_avatar(request: Request):
    owner_id = request.state.authorization_id
    try:
        if request.headers.get("content-type") != "image/png":
            raise AuthorizationError("AUTH_PROFILE_AVATAR_INVALID", 415)
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > MAX_AVATAR_BYTES:
                raise AuthorizationError("AUTH_PROFILE_AVATAR_TOO_LARGE", 413)
            body.extend(chunk)
        try:
            png = normalize_avatar(body)
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            raise AuthorizationError("AUTH_PROFILE_AVATAR_INVALID") from None
        avatar_id, changed = get_user_center_profile().replace_avatar(owner_id, png)
    except AuthorizationError as exc:
        raise management_error(exc, owner_id) from None
    if changed:
        dlog("AUTH", log_message("authorization.profile_avatar_changed", owner_id))
    return {"avatar_id": avatar_id}


@router.get("/authorization/grants")
async def list_grants(
    request: Request, response: Response,
    target_grant: int | None = Query(default=None, gt=0), target_client: UUID | None = None,
):
    grants = get_authorization_store().list_with_presence(target_grant, str(target_client) if target_client else None)
    locations = {client["ip"]: None for grant in grants for client in grant["clients"]}
    for ip in locations:
        locations[ip] = location_for_ip(ip)
    for grant in grants:
        for client in grant["clients"]:
            client["location"] = locations[client["ip"]]
    response.headers["Cache-Control"] = "no-store"
    return {"current_id": request.state.authorization_id, "grants": grants}


@router.post("/authorization/codes")
async def issue_code(request: Request, response: Response):
    require_two_step(request)
    try:
        response.headers["Cache-Control"] = "no-store"
        endpoint = AuthorizationEndpoint.configured()
        return endpoint.pack(get_authorization_store().issue(request.state.authorization_id))
    except AuthorizationError as exc:
        raise management_error(exc, request.state.authorization_id) from None


@router.patch("/authorization/grants/{grant_id}")
async def rename_grant(grant_id: int, payload: RenameRequest, request: Request):
    alias = " ".join(payload.alias.split())
    if not alias:
        raise management_error(AuthorizationError("AUTH_ALIAS_INVALID"), request.state.authorization_id, grant_id)
    try:
        client_id = str(payload.client_id) if payload.client_id else None
        get_authorization_store().rename(request.state.authorization_id, grant_id, alias, client_id)
    except AuthorizationError as exc:
        raise management_error(exc, request.state.authorization_id, grant_id) from None
    return {"id": grant_id}


@router.post("/authorization/grants/revoke-shared")
async def revoke_shared_grant(payload: SharedRevokeRequest, request: Request, allow_last: bool = False):
    require_two_step(request)
    owner_id = request.state.authorization_id
    try:
        get_authorization_store().revoke(owner_id, payload.grant_id, allow_last, require_shared=True)
    except AuthorizationError as exc:
        raise management_error(exc, owner_id, payload.grant_id) from None
    return {"id": payload.grant_id}


@router.delete("/authorization/grants/{grant_id}")
async def revoke_grant(grant_id: int, request: Request, allow_last: bool = False):
    require_two_step(request)
    try:
        get_authorization_store().revoke(request.state.authorization_id, grant_id, allow_last)
    except AuthorizationError as exc:
        raise management_error(exc, request.state.authorization_id, grant_id) from None
    return {"id": grant_id}
