"""订阅取价刷新：共享两轮等待，保留迟到结果并隔离已删除订阅。"""

import asyncio
import time


REST_REFRESH_WINDOW_SECONDS = 15.0


class SubscriptionRefreshMixin:
    def _rest_prices_not_superseded(self, stream, prices, requested_at):
        timestamps = stream["price_type_timestamps"]
        return {
            price_type: price for price_type, price in prices.items()
            if timestamps.get(price_type, 0.0) <= requested_at
        }

    def _refresh_has_new_price(self, stream, started_at):
        price, timestamp = self._refresh_cached_price(stream, stream["refresh_require_exact"])
        return price if (
            price > 0 and timestamp > started_at
            and time.time() - timestamp < self.STALE_THRESHOLD
        ) else 0.0

    def _refresh_cached_price(self, stream, require_exact):
        if require_exact:
            price_type = stream["target_price_type"]
            return (
                float(stream["price_types"].get(price_type, 0.0)),
                float(stream["price_type_timestamps"].get(price_type, 0.0)),
            )
        return float(stream["cache_price"]), float(stream["cache_ts"])

    def _select_refresh_price(self, stream, prices):
        selection = stream
        if stream["refresh_require_exact"]:
            selection = {**stream, "allow_price_fallback": False}
        return self._select_stream_price_from_map(selection, prices, source="FALLBACK_REST")[0]

    async def _refresh_subscription_price(self, stream, require_exact=False):
        async with self.lock:
            if self.streams.get(stream["key"]) is not stream:
                return 0.0
            price, timestamp = self._refresh_cached_price(stream, require_exact)
            if price > 0 and time.time() - timestamp < self.STALE_THRESHOLD:
                return price
            task = stream.get("refresh_task")
            if task is None or task.done():
                stream["refresh_require_exact"] = require_exact
                task = asyncio.create_task(self._run_subscription_refresh(stream, time.time()))
                stream["refresh_task"] = task
            elif require_exact:
                # 共享等待中只要有来源明确要求价格类型，整轮就不能用其他类型代替。
                stream["refresh_require_exact"] = True
        # 单个调用方退出不取消其他引用共同等待的刷新。
        return await asyncio.shield(task)

    async def _run_subscription_refresh(self, stream, started_at):
        event = stream["price_updated"]
        event.clear()
        requests = set()
        wake_task = None

        async def fetch():
            requested_at = time.time()
            try:
                prices = await self._fetch_rest_price_types(
                    stream["exchange"], stream["symbol"], stream["market_type"],
                    stream["account_name"], stream["price_env"],
                )
                return requested_at, prices
            except Exception:
                return requested_at, {}

        try:
            for round_index in range(2):
                async with self.lock:
                    if self.streams.get(stream["key"]) is not stream:
                        return 0.0
                    price = self._refresh_has_new_price(stream, started_at)
                    if price > 0:
                        return price
                requests.add(asyncio.create_task(fetch()))
                deadline = asyncio.get_running_loop().time() + REST_REFRESH_WINDOW_SECONDS
                while True:
                    async with self.lock:
                        if self.streams.get(stream["key"]) is not stream:
                            return 0.0
                        price = self._refresh_has_new_price(stream, started_at)
                        if price > 0:
                            return price
                        event.clear()
                    remaining = deadline - asyncio.get_running_loop().time()
                    if remaining <= 0:
                        break
                    wake_task = asyncio.create_task(event.wait())
                    done, _pending = await asyncio.wait(
                        requests | {wake_task}, timeout=remaining,
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    wake_task.cancel()
                    await asyncio.gather(wake_task, return_exceptions=True)
                    wake_task = None
                    for request in done & requests:
                        requests.remove(request)
                        requested_at, prices = request.result()
                        async with self.lock:
                            if self.streams.get(stream["key"]) is not stream:
                                return 0.0
                            price = self._refresh_has_new_price(stream, started_at)
                            if price > 0:
                                return price
                            prices = self._rest_prices_not_superseded(stream, prices, requested_at)
                            price = self._select_refresh_price(stream, prices)
                            if price > 0:
                                self._update_stream_prices_no_lock(
                                    stream, prices, source="FALLBACK_REST",
                                )
                                return price
                    # 第一轮明确失败就立即发起第二轮；第二轮失败仍等满窗口。
                    if not requests and round_index == 0:
                        break
            async with self.lock:
                if self.streams.get(stream["key"]) is stream:
                    price = self._refresh_has_new_price(stream, started_at)
                    if price > 0:
                        return price
                    for request in requests:
                        if not request.done() or request.cancelled():
                            continue
                        requested_at, prices = request.result()
                        prices = self._rest_prices_not_superseded(stream, prices, requested_at)
                        price = self._select_refresh_price(stream, prices)
                        if price > 0:
                            self._update_stream_prices_no_lock(
                                stream, prices, source="FALLBACK_REST",
                            )
                            return price
                    price = self._refresh_has_new_price(stream, started_at)
                    if price > 0:
                        return price
                    self._delete_stream_no_lock(stream)
                    self._log_subscription_death(stream)
            return 0.0
        finally:
            if wake_task:
                wake_task.cancel()
                requests.add(wake_task)
            for request in requests:
                request.cancel()
            for request in requests:
                request.add_done_callback(
                    lambda done: None if done.cancelled() else done.exception()
                )

    def _delete_stream_no_lock(self, stream):
        key = stream["key"]
        if self.streams.get(key) is not stream:
            return
        self._remember_retired_binance_bindings_no_lock(stream)
        for owner in tuple(stream["persistent_refs"]):
            keys = self.owner_to_streams.get(owner)
            if keys is not None:
                keys.discard(key)
                if not keys:
                    self.owner_to_streams.pop(owner, None)
        stream["persistent_refs"].clear()
        stream["temp_refs"].clear()
        self._sync_ws_membership_no_lock(stream)
        self.streams.pop(key)
        current = asyncio.current_task()
        for task in (self.stream_switch_tasks.pop(key, None), stream.get("refresh_task")):
            if task and task is not current:
                task.cancel()
        stream["price_updated"].set()

    async def task_requires_ws_last(self, task_id):
        owner = f"TASK:{task_id}"
        async with self.lock:
            return any(
                stream["exchange"] == "hyperliquid"
                and stream["target_price_type"] == "LAST"
                and bool(stream["persistent_refs"].get(owner, {}).get("price_type_explicit"))
                for key in self.owner_to_streams.get(owner, ())
                if (stream := self.streams.get(key)) is not None
            )
