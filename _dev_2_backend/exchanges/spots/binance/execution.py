
from main_app.frontend_i18n import frontend_i18n as fi18n

from exchanges.spots.base import BaseSpotSDKAdapter


class SpotBinanceExecutionMixin:
    async def execute_order(
        self,
        symbol,
        side,
        action,
        amount,
        mode="MARKET",
        timeout=600,
        timeout_behavior="CANCEL",
        step_size="0",
        tick_size="0",
        task_id="unknown",
        cancel_event=None,
        chase_interval=1.0,
        quote_amount=0.0,
        reference_price=0.0,
        reference_price_provider=None,
        fill_update=None,
        order_market_info=None,
    ):
        self.set_last_execution_report()
        mode_up = str(mode or "MARKET").strip().upper()
        if mode_up == "LIMIT_CHASE":
            return await BaseSpotSDKAdapter._execute_limit_chase_order(
                self,
                symbol=symbol,
                side=side,
                action=action,
                amount=amount,
                timeout=timeout,
                timeout_behavior=timeout_behavior,
                step_size=step_size,
                tick_size=tick_size,
                task_id=task_id,
                cancel_event=cancel_event,
                chase_interval=chase_interval,
                reference_price_provider=reference_price_provider,
                cancel_limit_order=self.cancel_order,
                order_market_info=order_market_info,
                fill_update=fill_update,
            )
        if mode_up != "MARKET":
            raise Exception(fi18n('ui.backend.text.execution_execute_order_091'))

        return await BaseSpotSDKAdapter.execute_order(
            self, symbol, side, action, amount, mode=mode_up, timeout=timeout,
            task_id=task_id, cancel_event=cancel_event, quote_amount=quote_amount,
            reference_price=reference_price,
        )
