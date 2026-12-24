"""Bounded reconciliation of one existing order. Never submit a replacement here."""

import asyncio
from contextlib import contextmanager, ExitStack

from exchanges.fill_confirmation import (
    FillEvidenceError, explicit_zero_fill, market_order_status, merge_fill_evidence,
    order_outcome_scope, unknown_order,
)
from main_app.log_text import log_message


CONFIRM_SECONDS = 30.0
STOP_SECONDS = 5.0
TERMINAL = {"FILLED", "CANCELLED", "FAILED"}


@contextmanager
def hold_submissions():
    """Block new submissions in the same task/plan, never its reads or cancellations."""
    scope = order_outcome_scope.get()
    event = asyncio.Event()
    groups = []
    while scope is not None:
        group = scope.setdefault("confirmations", set())
        group.add(event)
        groups.append(group)
        scope = scope.get("parent")
    try:
        yield
    finally:
        for group in groups:
            group.discard(event)
        event.set()


async def wait_for_confirmations(stop=None):
    waited = False
    while True:
        scope = order_outcome_scope.get()
        pending = None
        while scope is not None:
            if scope.get("error"):
                return
            if scope["cancel_event"].is_set():
                if stop is None and (waited or scope.get("confirmations")):
                    raise asyncio.CancelledError()
                return
            pending = pending or next(iter(scope.get("confirmations", ())), None)
            scope = scope.get("parent")
        if not pending or (stop and stop.is_set()):
            return
        try:
            waited = True
            await asyncio.wait_for(pending.wait(), 0.2)
        except asyncio.TimeoutError:
            pass


def complete(status, quantity, average, zero):
    return status in TERMINAL and (
        (quantity > 0 and average > 0)
        or (status != "FILLED" and zero and not quantity and not average)
    )


def report(task_id, order_id, phase, status, quantity, attempts, elapsed, error=None):
    from exchanges.utils import dlog

    reason = type(error).__name__ if error else "-"
    code = getattr(error, "code", None)
    dlog(task_id, log_message(
        "order_recovery." + phase, str(order_id), status, str(quantity), str(attempts),
        f"{elapsed:.2f}", reason, str(code if code is not None else "-"),
    ))


async def retry_read(fetch, ready, *, stop=None, seconds=None, order_id=None, task_id="SYS"):
    """Retry reads only. The caller decides whether an exhausted check needs cancellation."""
    loop = asyncio.get_running_loop()
    start = loop.time()
    deadline = start + (CONFIRM_SECONDS if seconds is None else min(seconds, CONFIRM_SECONDS))
    scope = order_outcome_scope.get() or {}
    stop = stop or scope.get("cancel_event")
    attempts = 0
    with ExitStack() as stack:
        while True:
            if stop and stop.is_set():
                deadline = min(deadline, loop.time() + STOP_SECONDS)
            remaining = deadline - loop.time()
            if remaining <= 0:
                if order_id:
                    report(task_id, order_id, "expired", "UNKNOWN", "-", attempts, loop.time() - start)
                return None
            attempts += 1
            try:
                row = await asyncio.wait_for(fetch(), min(remaining, 5))
            except FillEvidenceError:
                raise
            except Exception as exc:
                row = None
                if order_id and attempts == 1:
                    report(task_id, order_id, "waiting", "UNKNOWN", 0, attempts, loop.time() - start, exc)
            if row is not None and ready(row):
                if order_id and attempts > 1:
                    report(task_id, order_id, "resolved", market_order_status(row), "-", attempts, loop.time() - start)
                return row
            if attempts == 1:
                stack.enter_context(hold_submissions())
            delay = (0.2, 0.5, 1, 2)[min(attempts - 1, 3)]
            await asyncio.sleep(max(0, min(delay, deadline - loop.time())))


async def submit_with_lookup(submit, lookup, client_id, *, missing=None):
    """Only freshly generated client IDs can be used for recovery. Never replay a write."""
    from exchanges.order_outcome import is_confirmed_rejection

    try:
        result = await submit()
    except FillEvidenceError:
        raise
    except Exception as exc:
        if not client_id or is_confirmed_rejection(exc):
            raise
        error = exc
    else:
        if not client_id or not missing or not missing(result):
            return result
        error = None
    with hold_submissions():
        result = await retry_read(lookup, bool, order_id=client_id)
        if not result:
            raise unknown_order(client_id) from error
        return result


async def confirm_order(order_id, fetch, extract, *, task_id, cancel_event=None, initial=None,
                        cancel=None, monitor=False, finalize=False, known=(0, 0),
                        zero=explicit_zero_fill, use_cancel_receipt=False, require_id=False,
                        quantity_in_coin=False, enrich=None, propagate_cancel_before_settlement=False):
    """Return a trustworthy snapshot, or a live order only for ordinary chase monitoring."""
    loop = asyncio.get_running_loop()
    start = loop.time()
    deadline = start + CONFIRM_SECONDS
    quantity, average = known
    status = "UNKNOWN"
    attempts = 0
    error = None
    settling = False
    terminal_seen = False
    cancel_sent = False
    receipt = initial
    hold = ExitStack()
    waiting = False

    async def request(operation):
        nonlocal error
        remaining = deadline - loop.time()
        if remaining <= 0:
            return None
        try:
            return await asyncio.wait_for(operation(), min(remaining, 2 if settling else 5))
        except FillEvidenceError:
            raise
        except Exception as exc:
            error = exc
            return None

    try:
        while True:
            now = loop.time()
            if not settling and ((cancel_event and cancel_event.is_set()) or (
                not finalize and now >= deadline
            )):
                settling = True
                deadline = min(deadline, now) + STOP_SECONDS
            if now >= deadline:
                report(task_id, order_id, "expired", status, quantity, attempts, now - start, error)
                raise unknown_order(order_id, quantity, average, quantity_in_coin=quantity_in_coin) from error
            if (finalize or settling) and cancel and not cancel_sent and not terminal_seen and receipt is None:
                cancel_sent = True
                response = await request(cancel)
                if use_cancel_receipt and isinstance(response, dict) and str(
                    response.get("orderId") or response.get("id") or ""
                ) == str(order_id):
                    receipt = response
            if receipt is None:
                attempts += 1
                receipt = await request(fetch)
            row, receipt = receipt, None
            if isinstance(row, dict):
                returned_id = row.get("orderId") or row.get("id")
                if (require_id or returned_id is not None) and str(returned_id) != str(order_id):
                    row = None
            status = market_order_status(row)
            if isinstance(row, dict):
                try:
                    qty, price = extract(row)
                    if enrich and status in TERMINAL and (not qty or not price):
                        extra = await request(lambda: enrich(row, qty, price))
                        if extra:
                            qty, price = extra
                    quantity, average = merge_fill_evidence(quantity, average, qty, price)
                    terminal_seen |= status in TERMINAL
                    live = monitor and not (terminal_seen or finalize or settling) and status == "PENDING"
                    if qty >= quantity and (live or complete(status, quantity, average, zero(row))):
                        if waiting:
                            report(task_id, order_id, "resolved", status, quantity, attempts, loop.time() - start)
                        return row, quantity, average
                except (TypeError, ValueError, KeyError) as exc:
                    error = exc
            if not waiting and (monitor or status != "PENDING"):
                waiting = True
                hold.enter_context(hold_submissions())
                report(task_id, order_id, "waiting", status, quantity, attempts, loop.time() - start, error)
            delay = (0.2, 0.5, 1.0, 2.0)[min(max(attempts - 1, 0), 3)]
            await asyncio.sleep(max(0, min(deadline - loop.time(), delay)))
    except asyncio.CancelledError as exc:
        if propagate_cancel_before_settlement and monitor and not finalize and not cancel_sent:
            raise
        raise unknown_order(order_id, quantity, average, quantity_in_coin=quantity_in_coin) from exc
    finally:
        hold.close()
