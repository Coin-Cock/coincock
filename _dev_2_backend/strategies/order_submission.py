"""Coroutine-local order submission context without mutating shared adapters."""

from contextvars import ContextVar

from exchanges.fill_confirmation import unknown_order
from exchanges.order_outcome import check_order_outcome, confirms_rejection_response, submit_order_once

submission_handler = ContextVar("order_submission_handler", default=None)
_submission_stop_event = ContextVar("order_submission_stop_event", default=None)


class OrderSubmissionStopped(BaseException):
    """An order was stopped before dispatch, without creating an unknown outcome."""


def check_submission_cancelled():
    stop_event = _submission_stop_event.get()
    if stop_event is not None and stop_event.is_set():
        raise OrderSubmissionStopped()
    handler = submission_handler.get()
    if handler is not None:
        handler.check_cancelled()


def record_order_response(response):
    """Record delivery evidence at submission responses, never during queries or preparation."""
    handler = submission_handler.get()
    if handler is not None and isinstance(response, dict):
        handler.received_response = True
        if hasattr(handler, "confirmed_rejection"):
            handler.confirmed_rejection = confirms_rejection_response(response)


async def submit_prepared_order(operation, *args, **kwargs):
    check_order_outcome()
    handler = submission_handler.get()
    if handler is not None:
        return await handler.submit(operation, *args, **kwargs)
    response = await submit_order_once(operation, *args, **kwargs)
    if not response:
        raise unknown_order()
    return response


async def submit_order_unless_stopped(stop_event, operation, /, *args, **kwargs):
    if submission_handler.get() is not None:
        # Instant and batched submissions already own their cancellation boundary.
        return await submit_prepared_order(operation, *args, **kwargs)

    token = _submission_stop_event.set(stop_event)
    try:
        check_submission_cancelled()
        return await submit_prepared_order(operation, *args, **kwargs)
    finally:
        _submission_stop_event.reset(token)


async def dispatch_prepared_market(**prepared):
    handler = submission_handler.get()
    if handler is not None:
        await handler.market(**prepared)
