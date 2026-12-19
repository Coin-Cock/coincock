"""鸡爪计划层的盈亏价格订阅，不向子任务传递价格类型。"""

import asyncio
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from market_feed import feed


router = APIRouter()
monitors = {}
TERMINAL_STATUSES = {"COMPLETED", "CANCELLED", "FAILED", "PARTIAL"}


class PnlPriceRequest(BaseModel):
    price_type: Literal["LAST", "MARK"]


class CfSwingPnlPrice:
    def __init__(self, task_id, task, exchange, symbol, owner, account_name):
        self.task_id = task_id
        self.task = task
        self.price_type = task["params"].get("pnlPriceType", "MARK")
        task["params"]["pnlPriceType"] = self.price_type
        self.subscription = {
            "exchange": exchange,
            "symbol": symbol,
            "owner": owner,
            "task_id": task_id,
            "market_type": "FUTURES",
            "account_name": account_name,
        }
        self.lock = asyncio.Lock()
        self.closed = False
        self.subscribed_types = set()

    async def start(self):
        async with self.lock:
            monitors[self.task_id] = self
            await self._subscribe(self.price_type)

    async def _subscribe(self, price_type):
        self.subscribed_types.add(price_type)
        await feed.subscribe(**self.subscription, price_type=price_type)

    async def _unsubscribe(self, price_type):
        await feed.unsubscribe(**self.subscription, price_type=price_type)
        self.subscribed_types.discard(price_type)

    async def read_price(self):
        price_type = self.price_type
        price = await self._get_price(price_type)
        return price, price_type

    async def _get_price(self, price_type):
        return await feed.get_price(**{
            key: value for key, value in self.subscription.items() if key != "owner"
        }, price_type=price_type)

    async def _wait_price_ready(self, price_type):
        while self.task.get("status") not in TERMINAL_STATUSES | {"SETTLING"}:
            if await self._get_price(price_type) > 0:
                return True
            await asyncio.sleep(0.2)
        return False

    async def switch(self, price_type):
        async with self.lock:
            if self.closed or self.task.get("status") in TERMINAL_STATUSES | {"SETTLING"}:
                return False, "plan_not_running"
            if price_type == self.price_type:
                return True, None
            old_type = self.price_type
            try:
                await self._subscribe(price_type)
                try:
                    ready = await asyncio.wait_for(self._wait_price_ready(price_type), timeout=8)
                except asyncio.TimeoutError:
                    return False, "pnl_price_unavailable"
                if not ready or self.task.get("status") in TERMINAL_STATUSES | {"SETTLING"}:
                    return False, "plan_not_running"
                await self._unsubscribe(old_type)
                self.price_type = price_type
                self.task["params"]["pnlPriceType"] = price_type
                return True, None
            finally:
                if self.price_type != price_type and price_type in self.subscribed_types:
                    await self._unsubscribe(price_type)

    async def close(self):
        async with self.lock:
            self.closed = True
            monitors.pop(self.task_id, None)
            for price_type in tuple(self.subscribed_types):
                await self._unsubscribe(price_type)


@router.patch("/plans/cfswing/{plan_id}/pnl-price")
async def switch_pnl_price(plan_id: str, payload: PnlPriceRequest):
    from main_modules.module_plan import ACTIVE_TASKS

    task = ACTIVE_TASKS.get(plan_id)
    if not task or task.get("strategy_name") not in {
        "plan_both_CFswing01", "plan_both_CFswing02",
    }:
        raise HTTPException(404, detail={"code": "plan_not_found"})
    if task.get("status") in TERMINAL_STATUSES | {"SETTLING"}:
        raise HTTPException(409, detail={"code": "plan_not_running"})
    monitor = monitors.get(plan_id)
    if monitor:
        ok, code = await monitor.switch(payload.price_type)
        if not ok:
            raise HTTPException(409, detail={"code": code})
    elif task.get("status") == "DRAFT":
        task["params"]["pnlPriceType"] = payload.price_type
    else:
        raise HTTPException(409, detail={"code": "plan_not_running"})
    return {"status": "success", "price_type": payload.price_type}
