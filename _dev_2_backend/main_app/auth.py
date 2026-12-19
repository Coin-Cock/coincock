"""Global FastAPI authentication."""


from fastapi import HTTPException, Request, Security
from fastapi.security.api_key import APIKeyHeader
from exchanges.utils import dlog
from main_app.auth_ip_guard import get_ban_store, PAIR_PATH, SESSION_PATH
from main_app.authorization_store import get_authorization_store
from main_app.log_text import log_message


API_KEY_NAME = "x-trade-token"
api_key_header = APIKeyHeader(name=API_KEY_NAME, auto_error=False)


async def verify_trade_token(request: Request, api_key_header: str = Security(api_key_header)):
    """Global authentication dependency."""
    try:
        route_key = (request.method, request.scope["path"])
        if request.method == "OPTIONS" or route_key in {("POST", PAIR_PATH), ("GET", "/ready")}:
            return

        client_ip = request.client.host if request.client else "unknown"
        if get_ban_store().is_blocked(client_ip):
            dlog("AUTH", log_message("authorization.blocked", client_ip))
            raise HTTPException(status_code=403, detail={"code": "TRADE_IP_BLOCKED"})
        store = get_authorization_store()
        grant_id = store.authenticate(api_key_header, client_ip)
        if grant_id is None and route_key == ("POST", SESSION_PATH):
            grant_id = store.confirm_replacement(api_key_header, client_ip)
        if grant_id is None:
            if store.is_replacement_pending(api_key_header):
                raise HTTPException(status_code=409, detail={"code": "AUTH_REPLACEMENT_PENDING"})
            revoked = store.is_revoked(api_key_header)
            if not revoked:
                duration = get_ban_store().record_failure(client_ip)
                if duration:
                    dlog("AUTH", log_message("main_app_auth.verify_trade_token_04", client_ip, duration))

            route = request.scope["route"].path
            dlog("AUTH", log_message("main_app_auth.verify_trade_token_03", client_ip, route))

            code = "TRADE_AUTH_REVOKED" if revoked else "TRADE_AUTH_INVALID"
            raise HTTPException(status_code=403, detail={"code": code})

        request.state.authorization_id = grant_id
        if request.scope["path"] == SESSION_PATH or request.method in {"POST", "PATCH"}:
            route = request.scope["route"].path
            dlog("AUTH", log_message("main_app_auth.verify_trade_token_02", grant_id, client_ip, request.method, route))

    except HTTPException:
        raise
    except Exception as e:
        dlog("AUTH", log_message("main_app_auth.verify_trade_token_01", type(e).__name__))
        raise HTTPException(status_code=500, detail={"code": "TRADE_AUTH_ERROR"}) from e
