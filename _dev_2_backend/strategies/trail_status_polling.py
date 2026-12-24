"""Retry observation of an accepted native trailing order without resubmitting it."""

import asyncio

from exchanges.core.auth_failure import ExchangeAuthFailure, is_auth_failure
from exchanges.fill_confirmation import FillEvidenceError
from strategies.exchange_conditional_runtime import normalize_exchange_conditional_status


QUERY_SECONDS = 10
RETRY_DELAYS = (1, 2, 5, 10, 30)


async def query_native_trail(getter, symbol, order_id, stop=None):
    async with asyncio.timeout(QUERY_SECONDS) as deadline:
        if stop is None:
            return await getter(symbol, order_id)

        async def interrupt_on_stop():
            await stop.wait()
            if not deadline.expired():
                deadline.reschedule(asyncio.get_running_loop().time())

        if stop.is_set():
            return None
        interrupt = asyncio.create_task(interrupt_on_stop())
        try:
            return await getter(symbol, order_id)
        finally:
            interrupt.cancel()


def native_trail_status_issue(row):
    if not isinstance(row, dict):
        return "UNRECOGNIZED"
    if row.get("status_query_issue"):
        return row["status_query_issue"]
    if normalize_exchange_conditional_status(row.get("status")) == "UNKNOWN":
        return "UNRECOGNIZED"
    return ""


class NativeTrailStatusPolling:
    def __init__(self, getter, symbol, order_id, exchange_id, stop, stats):
        self.getter = getter
        self.symbol = symbol
        self.order_id = order_id
        self.exchange_id = exchange_id
        self.stop = stop
        self.stats = stats
        self.failures = 0

    async def read(self):
        try:
            row = await query_native_trail(self.getter, self.symbol, self.order_id, self.stop)
        except ExchangeAuthFailure:
            self.stats["trail_status_issue"] = "AUTH"
            raise
        except FillEvidenceError:
            raise
        except Exception as error:
            if self.stop.is_set():
                return None
            response = getattr(error, "response", None)
            if is_auth_failure(self.exchange_id, error) or any(
                str(getattr(source, name, "")) in {"401", "403"}
                for source in (error, response) for name in ("status", "status_code", "http_status")
            ):
                self.stats["trail_status_issue"] = "AUTH"
                raise
            row = {"status_query_issue": "PARENT"}
        if row is None and self.stop.is_set():
            return None
        row = row if isinstance(row, dict) else {}
        child_id = row.get("child_order_id")
        if child_id and str(child_id) != str(self.order_id):
            self.stats["trail_child_order_id"] = str(child_id)
        issue = native_trail_status_issue(row)
        if issue:
            self.failures += 1
            self.stats["trail_status_issue"] = issue
        else:
            self.failures = 0
            self.stats.pop("trail_status_issue", None)
        return row

    async def wait(self):
        delay = RETRY_DELAYS[min(self.failures - 1, len(RETRY_DELAYS) - 1)] if self.failures else 0.8
        try:
            await asyncio.wait_for(self.stop.wait(), delay)
        except TimeoutError:
            pass
