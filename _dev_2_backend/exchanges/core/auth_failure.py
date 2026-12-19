"""Authentication termination signal that escapes ordinary retries within a trading runtime."""

from contextvars import ContextVar
from functools import wraps
import re


AUTH_FAILURE_CODE = "EXCHANGE_AUTH_FAILED"
auth_failure_handler = ContextVar("exchange_auth_failure_handler", default=None)


class ExchangeAuthFailure(BaseException):
    """Use only in managed trading runtimes; ordinary retries must not swallow this signal."""


_AUTH_CODES = {
    "binance": {"-2014", "-2015", "-1022"},
    "bybit": {"10003", "10004", "10005", "10007", "10010", "33004"},
    "okx": {"50103", "50104", "50105", "50106", "50110", "50111", "50113", "50119", "50120"},
    "bitget": {"40001", "40006", "40009", "40012", "40014", "40018", "40036", "40037"},
    "gateio": {"INVALID_KEY", "INVALID_SIGNATURE", "INVALID_CREDENTIALS", "IP_FORBIDDEN", "READ_ONLY", "FORBIDDEN"},
}
_AUTH_MESSAGES = (
    "invalid api-key", "invalid api key", "api key is invalid", "api-key expired",
    "api key expired", "apikey expired", "api key not found", "invalid signature",
    "signature verification failed", "invalid access key", "invalid passphrase",
    "api key does not exist", "api-key does not exist", "api key has expired",
    "api-key has expired", "ip not in whitelist", "ip not in the whitelist",
    "invalid api key or unauthorized", "unauthorized/invalid api key",
    "api-key, ip, or permissions", "api wallet does not exist",
)


def is_auth_failure(exchange_id, value):
    codes = _AUTH_CODES.get(str(exchange_id).lower(), set())
    if isinstance(value, dict):
        for field in ("code", "retCode", "sCode", "label"):
            if str(value.get(field, "")) in codes:
                return True
        # Inspect error fields only, excluding ordinary order and account data.
        text = " ".join(str(value.get(field) or "") for field in ("msg", "retMsg", "sMsg", "message", "error"))
        rows = value.get("data")
        if isinstance(rows, list) and any(is_auth_failure(exchange_id, row) for row in rows if isinstance(row, dict)):
            return True
        response = value.get("response")
        if isinstance(response, dict) and is_auth_failure(exchange_id, response):
            return True
        if value.get("status") == "err" and isinstance(response, str):
            text += " " + response
    else:
        for field in ("code", "status_code", "label"):
            if str(getattr(value, field, "")) in codes:
                return True
        text = str(value)
        if str(exchange_id).lower() == "polymarket" and str(getattr(value, "status_code", "")) == "401":
            return True
        # SDK exceptions may embed exchange error codes in their message bodies.
        if any(re.search(r"(?<![\w-])" + re.escape(code) + r"(?!\w)", text) for code in codes):
            return True
    lowered = text.lower()
    if str(exchange_id).lower() == "polymarket" and lowered.strip() == "unauthorized":
        return True
    if str(exchange_id).lower() == "hyperliquid" and "wallet" in lowered and "does not exist" in lowered:
        return True
    return any(marker in lowered for marker in _AUTH_MESSAGES)


def stop_on_auth_failure(exchange_id, value):
    handler = auth_failure_handler.get()
    if handler is not None and is_auth_failure(exchange_id, value):
        handler(exchange_id)
        raise ExchangeAuthFailure(AUTH_FAILURE_CODE)


def guard_native_call(method):
    @wraps(method)
    async def guarded(self, *args, **kwargs):
        try:
            result = await method(self, *args, **kwargs)
        except Exception as exc:
            stop_on_auth_failure(self.exchange_id, exc)
            raise
        if isinstance(result, dict):
            stop_on_auth_failure(self.exchange_id, result)
        return result
    return guarded


def guard_prediction_market_call(method):
    @wraps(method)
    def guarded(self, *args, **kwargs):
        try:
            result = method(self, *args, **kwargs)
        except Exception as exc:
            stop_on_auth_failure(self.provider_id, exc)
            raise
        if isinstance(result, dict):
            stop_on_auth_failure(self.provider_id, result)
        return result
    return guarded
