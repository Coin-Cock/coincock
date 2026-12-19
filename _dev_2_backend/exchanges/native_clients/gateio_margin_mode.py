"""Gate 分仓委托的模式校验；禁止缺省模式或跨模式提交。"""

from exchanges.core.order_margin_mode import current_margin_mode, require_margin_mode
from main_app.frontend_i18n import frontend_i18n as fi18n


class GateIOMarginModeMixin:
    def order_margin_mode(self, params=None):
        selected = require_margin_mode(self.margin_mode)
        context_mode = current_margin_mode()
        if context_mode is not None and require_margin_mode(context_mode) != selected:
            raise ValueError(fi18n("ui.app.text.gate_margin_mode_mismatch"))
        for key in ("pos_margin_mode", "margin_mode", "marginMode"):
            if key in (params or {}) and params[key] != selected:
                raise ValueError(fi18n("ui.app.text.gate_margin_mode_mismatch"))
        return selected

    async def require_order_margin_mode(self, order_id, symbol):
        selected = self.order_margin_mode()
        order = await self.fetch_order(order_id, symbol)
        if order["info"].get("pos_margin_mode") != selected:
            raise ValueError(fi18n("ui.app.text.gate_margin_mode_mismatch"))
