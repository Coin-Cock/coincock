"""Pass futures margin mode in isolation within the current asynchronous task."""

from contextvars import ContextVar
from functools import wraps
from main_app.frontend_i18n import frontend_i18n as fi18n

order_margin_mode = ContextVar("order_margin_mode", default=None)


class InvalidOrderMarginMode(ValueError):
    """The local order parameters cannot be dispatched without a valid margin mode."""


def require_margin_mode(value):
    if value not in {"cross", "isolated"}:
        raise InvalidOrderMarginMode(fi18n("ui.app.text.margin_mode_invalid"))
    return value


def with_order_margin_mode(runner):
    @wraps(runner)
    async def wrapped(task_id, strategy_name, params, parent_id=None):
        token = order_margin_mode.set(params)
        try:
            return await runner(task_id, strategy_name, params, parent_id)
        finally:
            order_margin_mode.reset(token)
    return wrapped


def inherit_order_margin_mode(params, parent_params):
    if "margin_mode" in parent_params:
        params["margin_mode"] = require_margin_mode(parent_params["margin_mode"])


def current_margin_mode():
    params = order_margin_mode.get()
    return params.get("margin_mode") if params is not None else None
