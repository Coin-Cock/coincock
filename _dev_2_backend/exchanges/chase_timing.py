import asyncio

from exchanges.fill_confirmation import OrderExecutionCancelled
from main_app.log_text import log_message
from market_feed_refresh import REST_REFRESH_WINDOW_SECONDS


class LocalChaseTiming:
    def __init__(self, timeout, cancel_event):
        self.loop = asyncio.get_running_loop()
        self.deadline = self.loop.time() + timeout if timeout > 0 else float("inf")
        self.cancel_event = cancel_event

    @property
    def remaining(self):
        return self.deadline - self.loop.time()

    @property
    def expired(self):
        return self.remaining <= 0

    @property
    def stopped(self):
        return self.expired or (self.cancel_event is not None and self.cancel_event.is_set())

    async def wait(self, seconds):
        delay = max(0.0, min(seconds, self.remaining))
        try:
            if self.cancel_event is None:
                await asyncio.sleep(delay)
            else:
                await asyncio.wait_for(self.cancel_event.wait(), timeout=delay)
        except TimeoutError:
            pass
        except asyncio.CancelledError as exc:
            raise OrderExecutionCancelled() from exc

    async def read_price(self, provider, side, *, log, is_fatal_error=None):
        remaining = self.remaining
        if not callable(provider) or self.stopped:
            return 0.0

        async def fetch_price():
            try:
                return float(await provider(side) or 0.0)
            except Exception as exc:
                if is_fatal_error and is_fatal_error(exc):
                    raise
                log(log_message("exchanges.chase_price_read_failed", str(exc)))
                return 0.0

        price_task = asyncio.create_task(fetch_price())
        waiters = {price_task}
        if self.cancel_event is not None:
            waiters.add(asyncio.create_task(self.cancel_event.wait()))
        try:
            done, _ = await asyncio.wait(
                waiters,
                timeout=min(remaining, 2 * REST_REFRESH_WINDOW_SECONDS + 1.0),
                return_when=asyncio.FIRST_COMPLETED,
            )
            if price_task in done and not price_task.cancelled():
                return price_task.result()
            return 0.0
        except asyncio.CancelledError as exc:
            raise OrderExecutionCancelled() from exc
        finally:
            for task in waiters:
                if not task.done():
                    task.cancel()
                task.add_done_callback(lambda done: None if done.cancelled() else done.exception())
