"""Global FastAPI authentication."""


from fastapi import HTTPException, Request, Security
from fastapi.security.api_key import APIKeyHeader
from exchanges.utils import dlog
from main_app.auth_ip_guard import API_KEY_NAME, get_ban_store, PAIR_PATH, SESSION_PATH
from main_app.authorization_store import get_authorization_store
from main_app.log_text import log_message


api_key_header = APIKeyHeader(name=API_KEY_NAME, auto_error=False)


def auth_route(request):
    route = request.scope.get("route")
    if route is not None:
        return route.path
    return request.url.path[:200].encode("unicode_escape").decode("ascii")


def log_authorized(request):
    grant_id = getattr(request.state, "authorization_id", None)
    if grant_id is not None and (request.scope["path"] == SESSION_PATH or request.method in {"POST", "PATCH"}):
        client_ip = request.client.host if request.client else "unknown"
        dlog("AUTH", log_message("main_app_auth.verify_trade_token_02", grant_id, client_ip, request.method, auth_route(request)))


async def verify_trade_token(request: Request, api_key_header: str = Security(api_key_header)):
    """Global authentication dependency."""
    if request.scope.get("coincock.control_authenticated"):
        log_authorized(request)
        return
    try:
        route_key = (request.method, request.scope["path"])
        if request.method == "OPTIONS" or route_key in {("POST", PAIR_PATH), ("GET", "/ready")}:
            return

        client_ip = request.client.host if request.client else "unknown"
        bans = get_ban_store()
        blocked = request.scope.get("coincock.ip_blocked")
        if blocked is None:
            blocked = bans.is_blocked(client_ip)
        store = get_authorization_store()
        grant_id = store.authenticate(api_key_header, client_ip)
        pending = grant_id is None and store.is_replacement_pending(api_key_header)
        if pending and route_key == ("POST", SESSION_PATH):
            grant_id = store.confirm_replacement(api_key_header, client_ip)
        if blocked:
            if grant_id is None:
                raise HTTPException(status_code=403, detail={"code": "TRADE_IP_BLOCKED"})
            bans.unblock(client_ip)
            dlog("AUTH", log_message("authorization.ip_unblocked_by_token", client_ip, grant_id))
        if grant_id is None:
            if pending:
                raise HTTPException(status_code=409, detail={"code": "AUTH_REPLACEMENT_PENDING"})
            revoked = store.is_revoked(api_key_header)
            if not revoked:
                duration = bans.record_failure(client_ip)
                if duration:
                    dlog("AUTH", log_message("main_app_auth.verify_trade_token_04", client_ip, duration))

            route = auth_route(request)
            dlog("AUTH", log_message("main_app_auth.verify_trade_token_03", client_ip, route))

            code = "TRADE_AUTH_REVOKED" if revoked else "TRADE_AUTH_INVALID"
            raise HTTPException(status_code=403, detail={"code": code})

        request.state.authorization_id = grant_id
        if "route" in request.scope:
            log_authorized(request)

    except HTTPException:
        raise
    except Exception as e:
        dlog("AUTH", log_message("main_app_auth.verify_trade_token_01", type(e).__name__))
        raise HTTPException(status_code=500, detail={"code": "TRADE_AUTH_ERROR"}) from e
