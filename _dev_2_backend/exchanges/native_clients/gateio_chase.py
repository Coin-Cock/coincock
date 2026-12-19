"""Gate 原生追逐单：使用官方 SDK 方法并保留业务响应外层校验。"""

import json

from main_app.frontend_i18n import frontend_i18n as fi18n
from strategies.order_submission import record_order_response


class GateIOChaseClientMixin:
    async def _chase_response(self, operation, *args, is_submission=False):
        # 追逐接口的真实响应包含 code/message/data，SDK 返回模型未包含此结构。
        response = await self._call(operation, *args, _preload_content=False)
        try:
            payload = json.loads(response.data.decode("utf-8"))
        finally:
            response.release_conn()
        if is_submission:
            record_order_response(payload)
        if payload["code"] != 0:
            raise ValueError(fi18n("ui.backend.text.gate_native_chase_error", {
                "p0": payload["code"], "p1": payload.get("message", ""),
            }))
        return payload["data"]

    async def create_native_chase(self, payload):
        margin_mode = self.order_margin_mode(payload)
        payload = {**payload, "pos_margin_mode": margin_mode}
        models = self._ensure_models()
        request = models.CreateChaseOrderReq(**payload)
        data = await self._chase_response(
            self._ensure_futures_api().create_chase_order, self._settle(), request, is_submission=True,
        )
        return str(data["id"])

    async def fetch_native_chase(self, order_id):
        data = await self._chase_response(
            self._ensure_futures_api().get_chase_order_detail, self._settle(), str(order_id),
        )
        return data["order"]

    async def stop_native_chase(self, order_id):
        request = self._ensure_models().StopChaseOrderReq(id=str(order_id))
        data = await self._chase_response(
            self._ensure_futures_api().stop_chase_order, self._settle(), request,
        )
        return data["order"]
