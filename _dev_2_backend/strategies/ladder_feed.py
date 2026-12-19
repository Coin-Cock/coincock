"""分段委托在等待激活和运行期间持有统一的精细行情引用。"""

import asyncio
from market_feed import feed
from exchanges.core.symbol_input import build_exchange_symbol_input


class LadderFeed:
    def __init__(self, task_id, task, params):
        self.task_id, self.task, self.params = task_id, task, params
        self.context = None
        self.symbol = None

    async def open(self):
        params = self.params
        if params["marketType"] == "PM":
            from strategies.pm_shared import pm_prepare_context, pm_get_activation_price_type, pm_subscribe_task_price
            self.context = await asyncio.to_thread(pm_prepare_context, self.task_id, self.task, params, context_label="LADDER",
                                                   require_can_submit=False, load_account_summary=False)
            self.price_type = pm_get_activation_price_type(params)
            await pm_subscribe_task_price(self.task_id, self.task, self.context, intent="PRECISION", price_type=self.price_type)
        else:
            self.symbol = build_exchange_symbol_input(params["exchange"], params["symbol"], params["quote_currency"],
                hyperliquid_dex_type=params.get("hyperliquid_dex_type"), market_type=params["marketType"])
            await feed.subscribe(params["exchange"], self.symbol, task_id=self.task_id,
                                 account_name=params["account"], intent="PRECISION", market_type=params["marketType"])

    async def read(self):
        if self.context:
            from predictionMarkets.feed_manager import prediction_market_feed
            from strategies.pm_shared import pm_select_reference_price
            snapshot = await prediction_market_feed.get_stream_snapshot(self.context.provider.provider_id, self.context.token_id, self.price_type)
            value = pm_select_reference_price(snapshot)
            self.task["fs"] = await prediction_market_feed.resolve_task_actual_source(self.task_id)
        else:
            value = await feed.get_price(self.params["exchange"], self.symbol, task_id=self.task_id,
                                         account_name=self.params["account"], mode="PRECISION", market_type=self.params["marketType"])
            self.task["fs"] = await feed.resolve_task_actual_source(self.task_id)
        self.task["realtime_stats"]["current_price"] = float(value or 0)
        return float(value or 0)

    async def close(self):
        if self.context:
            from strategies.pm_shared import pm_unsubscribe_task_price
            await pm_unsubscribe_task_price(self.task_id, self.context, price_type=self.price_type)
        elif self.symbol:
            await feed.unsubscribe(self.params["exchange"], self.symbol, task_id=self.task_id,
                                   account_name=self.params["account"], market_type=self.params["marketType"])
