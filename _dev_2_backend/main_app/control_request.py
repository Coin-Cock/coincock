"""Authenticate control requests and limit bodies before FastAPI parses them."""

from contextlib import nullcontext

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.formparsers import MultiPartException

from main_app.auth import API_KEY_NAME, verify_trade_token
from main_app.auth_ip_guard import suppress_blocked_access_log

DEFAULT_BODY_LIMIT = 4 * 1024 * 1024
LEDGER_IMPORT_PREFIX = "/account/profit-loss-ledgers/import/"
ROUTE_LIMITS = {
    ("POST", "/authorization/pair"): 2048,
    ("PUT", "/authorization/profile/avatar"): 96 * 1024,
    ("POST", LEDGER_IMPORT_PREFIX.rstrip("/")): 2048,
}


def body_limit(method, path):
    if method == "POST" and path.startswith(LEDGER_IMPORT_PREFIX) and path.endswith("/commit"):
        return 2048
    if method == "PUT":
        if path.startswith(LEDGER_IMPORT_PREFIX):
            return 1024 * 1024
        if path.endswith("/avatar") and path.startswith(("/telegram-monitor/cards/", "/discord-monitor/cards/")):
            return 2304 * 1024
    return ROUTE_LIMITS.get((method, path), DEFAULT_BODY_LIMIT)


class ControlRequest:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if scope["type"] != "http" or path == "/webhooks" or path.startswith("/webhooks/"):
            return await self.app(scope, receive, send)
        request = Request(scope)
        try:
            await verify_trade_token(request, request.headers.get(API_KEY_NAME))
        except HTTPException as exc:
            headers = dict(exc.headers or {})
            if scope.get("http_version") in {"1.0", "1.1"}:
                headers["Connection"] = "close"
            blocked = isinstance(exc.detail, dict) and exc.detail.get("code") == "TRADE_IP_BLOCKED"
            with suppress_blocked_access_log() if blocked else nullcontext():
                return await JSONResponse({"detail": exc.detail}, status_code=exc.status_code,
                                          headers=headers)(scope, receive, send)
        scope["coincock.control_authenticated"] = True
        limit = body_limit(request.method, path)
        content_length = request.headers.get("content-length", "")
        too_large = HTTPException(413, detail={"code": "REQUEST_BODY_TOO_LARGE"})
        if content_length and (not content_length.isascii() or not content_length.isdecimal()):
            return await JSONResponse({"detail": {"code": "REQUEST_BODY_INVALID_LENGTH"}},
                                      status_code=400)(scope, receive, send)
        if content_length and (len(content_length) > 10 or int(content_length) > limit):
            return await JSONResponse({"detail": too_large.detail}, status_code=413)(scope, receive, send)

        received = 0
        exceeded = False
        multipart = request.headers.get("content-type", "").split(";", 1)[0].strip().lower() == "multipart/form-data"

        async def receive_limited():
            nonlocal received, exceeded
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    exceeded = True
                    if multipart:
                        raise MultiPartException("REQUEST_BODY_TOO_LARGE")
                    raise too_large
            return message

        async def send_limited(message):
            if exceeded and multipart:
                if message["type"] == "http.response.start":
                    await JSONResponse({"detail": too_large.detail}, status_code=413)(scope, receive, send)
                return
            await send(message)

        await self.app(scope, receive_limited, send_limited)
