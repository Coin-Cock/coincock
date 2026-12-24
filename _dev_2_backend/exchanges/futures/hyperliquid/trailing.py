from main_app.log_text import log_message
import math
import re
from exchanges.utils import dlog
from exchanges.fill_confirmation import FillEvidenceError


class HyperliquidTrailingMixin:
    async def place_trailing_order(
        self,
        symbol,
        side,
        qty,
        activation_price,
        callback_rate=None,
        callback_distance=None,
        callback_mode="PCT",
        reduce_only=False,
        trigger_price_ref="LAST",
        action="OPEN",
    ):
        if not self.client:
            await self.init_client()
        reduce_flag = bool(reduce_only) or str(action or '').upper() == 'CLOSE'
        await self._guard_one_way_open(
            symbol=symbol, side=side, action=action, reduce_only=reduce_flag,
        )
        market_info = await self.get_market_info(symbol)
        return await self.client.place_native_trailing_order(
            market_info['symbol'], side, qty, activation_price,
            callback_rate=callback_rate,
            callback_distance=callback_distance,
            callback_mode=callback_mode,
            reduce_only=reduce_flag,
        )

    async def get_trailing_order_status(self, symbol, order_id):
        snapshot = await self.get_order_status(symbol, order_id)
        raw_status = str(snapshot.get('raw_status') or '').lower()
        status = snapshot.get('status', 'UNKNOWN')
        info = snapshot.get('info') if isinstance(snapshot.get('info'), dict) else {}
        # 单笔详情内嵌 order；当前实时挂单快照直接保留订单内容。
        order = info.get('order') if isinstance(info.get('order'), dict) else info
        source = 'orderStatus'
        status_query_issue = snapshot.get('status_query_issue', '')
        if status == 'PENDING':
            # orderStatus 的未结束跟踪单详情可能保留提交时状态；动态触发价以实时挂单为准。
            source = 'frontendOpenOrders'
            try:
                live_symbol = self.client.market(symbol)['symbol']
                live_orders = await self.client.fetch_open_orders(live_symbol)
                live = next((row for row in live_orders if str(row.get('id')) == str(order_id)), None)
                live_info = live.get('info') if isinstance(live, dict) else None
                order = live_info if isinstance(live_info, dict) else {}
            except FillEvidenceError:
                raise
            except Exception as exc:
                dlog('SYS', log_message('exchanges_futures_hyperliquid_trailing.get_trailing_order_status_01', f"{order_id}", f"{exc}"))
                order = {}
                status_query_issue = 'OPEN_ORDERS'
            status = 'UNKNOWN'
        extreme_price = None
        trigger_price = None
        if order.get('orderType') == 'Trailing Stop Market':
            try:
                value = float(order['triggerPx'])
                if math.isfinite(value) and value >= 0:
                    trigger_price = value if value > 0 else None
                    if snapshot.get('status') == 'PENDING':
                        status = 'RUNNING' if value > 0 else 'WAITING'
            except (KeyError, TypeError, ValueError):
                pass
            best = re.search(r'\bbest\s+([0-9]+(?:\.[0-9]+)?)\b', str(order.get('triggerCondition') or ''))
            if best:
                value = float(best.group(1))
                if math.isfinite(value) and value > 0:
                    extreme_price = value
        if raw_status == 'triggered':
            status = 'RUNNING'
        elif raw_status.endswith(('canceled', 'cancelled')):
            status = 'CANCELLED'
        elif raw_status.endswith('rejected'):
            status = 'FAILED'
        return {
            **snapshot,
            'status': status,
            'raw_state': raw_status,
            'extreme_price': extreme_price,
            'trigger_price': trigger_price,
            'source': source,
            'status_query_issue': status_query_issue,
        }
