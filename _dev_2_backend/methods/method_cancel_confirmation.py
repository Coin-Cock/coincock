"""Cancellation and terminal confirmation; callers retain order identity until confirmation."""

import asyncio
from exchanges.fill_confirmation import FillEvidenceError, order_outcome_scope


def settling_for_graceful_restart():
    scope = order_outcome_scope.get() or {}
    return (scope.get("task") or {}).get("_graceful_restart_settle") is True


async def confirm_order_cancel(fetch, cancel, is_terminal, *, attempts=3, retry_seconds=1):
    """Return a confirmed terminal snapshot; query and cancellation failures do not prove termination."""
    attempt = 0
    while attempt < attempts or settling_for_graceful_restart():
        attempt += 1
        try:
            row = await fetch()
            if row and is_terminal(row):
                return row
        except FillEvidenceError:
            if not settling_for_graceful_restart():
                raise
        except Exception:
            pass
        try:
            await cancel()
        except Exception:
            # The request may be accepted or race with a fill; continue reconciling.
            pass
        try:
            row = await fetch()
            if row and is_terminal(row):
                return row
        except FillEvidenceError:
            if not settling_for_graceful_restart():
                raise
        except Exception:
            pass
        if attempt < attempts or settling_for_graceful_restart():
            await asyncio.sleep(retry_seconds)
    return None
