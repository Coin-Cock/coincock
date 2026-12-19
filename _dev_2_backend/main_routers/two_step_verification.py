"""Authenticated enrollment and verification endpoints."""

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from main_app.two_step_verification import get_two_step_verification
from main_app.user_center_profile import get_user_center_profile


router = APIRouter(prefix="/authorization/two-step")


class VerificationRequest(BaseModel):
    code: str = Field(max_length=6)


class ConfirmSetupRequest(VerificationRequest):
    setup_id: str = Field(max_length=64)


@router.get("")
async def status(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return get_two_step_verification().status(request.state.authorization_id)


@router.post("/setup")
async def start_setup(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    nickname = get_user_center_profile().read(None)["nickname"]
    return get_two_step_verification().start_setup(request.state.authorization_id, nickname)


@router.post("/confirm")
async def confirm_setup(payload: ConfirmSetupRequest, request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    get_two_step_verification().confirm_setup(request.state.authorization_id, payload.setup_id, payload.code)
    return {"enabled": True}


@router.post("/verify")
async def verify(payload: VerificationRequest, request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    get_two_step_verification().verify(request.state.authorization_id, payload.code)
    return {"verified": True}


@router.post("/disable")
async def disable(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    get_two_step_verification().disable(request.state.authorization_id)
    return {"enabled": False}
