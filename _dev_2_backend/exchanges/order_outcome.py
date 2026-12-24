"""Keep an ambiguous submission separate from a confirmed exchange rejection."""

import asyncio
from functools import wraps
import re

from exchanges.fill_confirmation import FillEvidenceError, OrderOutcomeUnknown, order_outcome_scope, unknown_order
from exchanges.contract_order_rules import ContractOrderRulesError
from exchanges.order_errors import is_order_minimum_rejection
from exchanges.core.order_margin_mode import InvalidOrderMarginMode
from main_app.frontend_i18n import frontend_i18n_error_text, frontend_i18n_keys

IN_FLIGHT_ORDER_SUBMISSIONS = set()


_EXPLICIT_REJECTIONS = {
    "-1013", "-1021", "-1100", "-1102", "-1111", "-2010", "-2019", "-2021", "-2022", "-4164", "-5021", "-5022", "-5027",
    "110004", "110006", "110007", "110012", "110017", "110032", "110094", "170131", "170140", "34040",
    "51000", "51006", "51008", "51010", "51121", "51131", "51169", "51510",
    "22002", "40762", "40768", "40808", "43011", "45110", "45115", "45121", "45122",
    "ORDER_POC_IMMEDIATE", "BALANCE_NOT_ENOUGH", "INSUFFICIENT_AVAILABLE", "FOK_ORDER_NOT_FILLED",
    "REDUCE_EXCEEDED", "POSITION_EMPTY", "AUTO_TRIGGER_AND_ORDER_PRICE_TOO_DEVIATED",
}
_REJECTION_TEXT = (
    "insufficient balance", "insufficient margin", "insufficient funds",
    "not enough balance", "not enough margin", "available balance is not enough",
    "reduceonly order is rejected", "reduce only order is rejected",
    "position is zero", "order would immediately trigger", "order would immediately match and take",
    "post-only order would take liquidity", "post only order will be rejected",
    "postonly would immediately match", "post only rejected", "post-only rejected",
    "could not be executed as maker", "could not immediately match against any resting orders",
    "fok rejected", "fok order has been rejected", "fok orders are fully filled or killed",
    "order size is too small", "order value is too small", "order must have minimum value",
    "price too far from oracle",
    "size too small", "zero size", "invalid price", "minimum order notional", "empty position",
    "reduce only order would increase position",
    "no position to close", "position not exist",
    "no need to modify", "no modification", "edit_order is not supported", "amend not supported",
)
_REJECTION_KEYS = {
    "ui.backend.text.order_failed_insufficient_balance",
    "ui.backend.text.order_failed_insufficient_margin",
    "ui.backend.text.pm_insufficient_position_or_allowance",
    "ui.backend.text.pm_insufficient_position_or_allowance_detail",
    "ui.backend.text.insufficient_funds",
    "ui.backend.text.conditional_place_conditional_order_002",
    "ui.backend.text.base_place_limit_common_002",
    "ui.backend.text.base_resolve_market_order_amount_001",
    "ui.backend.text.order_qty_below_exchange_min",
    "ui.backend.text.pm_market_order_amount_missing",
    "ui.backend.text.pm_selected_account_submit_key_missing",
    "ui.backend.text.orders_edit_order_001",
    "ui.backend.text.bybit_perpetual_hedge_mode_required",
    "ui.app.text.okx_margin_mode_mismatch",
}
_AMBIGUOUS_TEXT = (
    "timeout", "timed out", "connection reset", "connection aborted", "connection refused",
    "remote disconnected", "server disconnected", "network error", "name resolution",
    "execution status unknown", "execution status is unknown", "bad gateway", "gateway timeout",
    "service unavailable", "gateway unavailable", "internal server error", "duplicate order", "duplicate client order",
)
_CODE_FIELD = re.compile(
    r"\b(?:code|errCode|errorCode|retCode|sCode|label)[\"']?\s*[:=]\s*[\"']?\s*(-?\d+|[A-Z][A-Z_]+)",
    re.IGNORECASE,
)


def confirms_rejection_response(payload):
    if not isinstance(payload, dict):
        return False
    text = frontend_i18n_error_text(payload).lower()
    if any(marker in text for marker in _AMBIGUOUS_TEXT):
        return False
    if is_order_minimum_rejection(payload):
        return True
    for key in ("code", "sCode", "retCode", "label", "errorCode"):
        if str(payload.get(key, "")) in _EXPLICIT_REJECTIONS:
            return True
    rows = payload.get("data")
    return isinstance(rows, list) and bool(rows) and all(confirms_rejection_response(row) for row in rows)


def _has_server_error_status(error):
    response = getattr(error, "response", None)
    for source in (error, response):
        for field in ("http_status", "status_code", "status"):
            try:
                if 500 <= int(getattr(source, field, 0)) <= 599:
                    return True
            except (ValueError, TypeError):
                continue
    return False


def is_confirmed_rejection(error):
    if isinstance(error, (InvalidOrderMarginMode, ContractOrderRulesError)):
        return True
    errors = []
    while error is not None and not any(error is previous for previous in errors):
        errors.append(error)
        error = error.__cause__ or error.__context__
    texts = [frontend_i18n_error_text(item) for item in errors]
    text = " ".join(texts)
    lowered = text.lower()
    if (
        any(isinstance(item, (OSError, asyncio.CancelledError)) for item in errors)
        or any(_has_server_error_status(item) for item in errors)
        or any(marker in lowered for marker in _AMBIGUOUS_TEXT)
        or re.search(r"(?<![\w-])(?:-1006|-1007|10016|50004|50013)(?!\w)", text)
    ):
        return False
    for item in errors:
        if is_order_minimum_rejection(item):
            return True
        if frontend_i18n_keys(item) & _REJECTION_KEYS:
            return True
        if any(str(getattr(item, key, "")) in _EXPLICIT_REJECTIONS for key in ("code", "label", "error_code")):
            return True
    from strategies.order_submission import submission_handler

    if getattr(submission_handler.get(), "confirmed_rejection", False):
        return True
    reported_codes = {match.upper() for match in _CODE_FIELD.findall(text)}
    reported_codes.update(item.strip() for item in texts)
    if reported_codes & _EXPLICIT_REJECTIONS:
        return True
    return any(marker in lowered for marker in _REJECTION_TEXT)


def check_order_outcome():
    scope = order_outcome_scope.get()
    while scope is not None:
        if scope.get("error") is not None:
            raise OrderOutcomeUnknown(scope["error"].order_id)
        scope = scope.get("parent")


async def submit_order_once(operation, *args, **kwargs):
    from exchanges.order_recovery import wait_for_confirmations
    await wait_for_confirmations()
    check_order_outcome()
    finished = asyncio.get_running_loop().create_future()
    IN_FLIGHT_ORDER_SUBMISSIONS.add(finished)
    try:
        return await operation(*args, **kwargs)
    except FillEvidenceError:
        raise
    except (Exception, asyncio.CancelledError) as exc:
        if is_confirmed_rejection(exc):
            raise
        raise unknown_order() from exc
    finally:
        IN_FLIGHT_ORDER_SUBMISSIONS.discard(finished)
        finished.set_result(None)


def guard_order_submission(method):
    @wraps(method)
    async def guarded(self, *args, **kwargs):
        result = await submit_order_once(method, self, *args, **kwargs)
        if method.__name__ in {"create_order", "futures_create_order", "create_algo_order"} and (
            not isinstance(result, dict) or not any(result.get(key) for key in ("id", "orderId", "algoId"))
        ):
            raise unknown_order()
        return result
    return guarded


def guard_provider_submission(method):
    @wraps(method)
    def guarded(self, *args, **kwargs):
        check_order_outcome()
        try:
            result = method(self, *args, **kwargs)
        except FillEvidenceError:
            raise
        except Exception as exc:
            if is_confirmed_rejection(exc):
                raise
            raise unknown_order() from exc
        if method.__name__ == "submit_order" and (
            not isinstance(result, dict) or not result.get("provider_order_id")
        ):
            raise unknown_order()
        return result
    return guarded
