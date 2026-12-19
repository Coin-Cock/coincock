"""收集已经准备完毕的限价子单，批量执行并保留逐单结果。"""

from main_app.log_text import log_message
import asyncio
from exchanges.fill_confirmation import FillEvidenceError, unknown_order
from exchanges.order_outcome import check_order_outcome, is_confirmed_rejection, submit_order_once
from exchanges.order_errors import is_post_only_rejection
from exchanges.utils import dlog
from exchanges.quantity import coin_to_driver_quantity
from plans.grid01_batch_payloads import build_grid01_batch_place_request, execute_grid01_batch_place
from plans.plan_both_grid01 import _extract_batch_items, _batch_result_error_text, _is_batch_result_success


class LadderBatch:
    def __init__(self, task_id, params, rules):
        self.task_id = task_id
        self.params = params
        self.rules = rules
        self.pending = []
        self.workers = set()
        self.operations = []
        self.stopping = False
        self.received_response = False
        self.post_only_rejected = False
        self.settled = {}
        self.settlement_errors = []
        self.row_failures = {}

    def check_cancelled(self):
        if self.stopping:
            raise asyncio.CancelledError()

    async def submit(self, operation, *args, **kwargs):
        self.check_cancelled()
        future = asyncio.get_running_loop().create_future()
        entry = {"operation": operation, "args": args, "kwargs": kwargs, "future": future,
                 "child_id": asyncio.current_task().get_name()}
        self.pending.append(entry)
        if len(self.pending) == 1:
            worker = asyncio.create_task(self.flush())
            self.workers.add(worker)
            worker.add_done_callback(self.workers.discard)
        return await asyncio.shield(future)

    async def flush(self):
        await asyncio.sleep(0.05)
        entries, self.pending = self.pending, []
        if self.stopping:
            for entry in entries:
                entry["future"].cancel()
            return
        # 采用各交易所批量下单的最小公共上限，避免超出币安的五笔限制。
        for offset in range(0, len(entries), 5):
            chunk = entries[offset:offset + 5]
            if self.stopping:
                for entry in chunk:
                    entry["future"].cancel()
                continue
            try:
                check_order_outcome()
                results = await self.place(chunk)
            except Exception as exc:
                dlog(f"LADDER-{self.task_id}", log_message('strategies_ladder_batch.flush_01', f"{exc}"))
                results = [exc] * len(chunk)
            for result in results:
                if isinstance(result, FillEvidenceError):
                    self.stopping = True
                elif isinstance(result, Exception) and not self.can_submit_individually(result):
                    self.stopping = True
                    unknown_order()
            for entry, result in zip(chunk, results):
                if isinstance(result, Exception):
                    if isinstance(result, FillEvidenceError) or not self.can_submit_individually(result):
                        error = result if isinstance(result, FillEvidenceError) else unknown_order()
                        entry["future"].set_exception(error)
                        continue
                    if self.params["postOnly"] and is_post_only_rejection(result, context="limit"):
                        self.post_only_rejected = True
                        self.stopping = True
                        self.row_failures[entry["child_id"]] = {"code": "post_only_rejected", "details": []}
                        entry["future"].set_exception(result)
                        continue
                    try:
                        self.check_cancelled()
                        result = await submit_order_once(entry["operation"], *entry["args"], **entry["kwargs"])
                    except asyncio.CancelledError:
                        entry["future"].cancel()
                        continue
                    except Exception as exc:
                        if self.params["postOnly"] and is_post_only_rejection(exc, context="limit"):
                            self.post_only_rejected = True
                            self.stopping = True
                            self.row_failures[entry["child_id"]] = {"code": "post_only_rejected", "details": []}
                        entry["future"].set_exception(exc)
                        continue
                self.received_response = True
                entry["result"] = result
                self.operations.append(entry)
                entry["future"].set_result(result)

    @staticmethod
    def can_submit_individually(error):
        return (
            isinstance(error, NotImplementedError) and str(error) == "spot_batch_unavailable"
        ) or is_confirmed_rejection(error)

    async def place(self, entries):
        if self.params["marketType"] == "PM":
            provider = entries[0]["args"][0].__self__
            payloads = [{"payload": entry["args"][1], "preview": entry["args"][2]} for entry in entries]
            response = await submit_order_once(
                asyncio.to_thread, provider.submit_limit_order_batch, payloads, f"LADDER-{self.task_id}",
            )
            rows = response.get("results") if isinstance(response, dict) else None
            if not isinstance(rows, list) or len(rows) != len(entries):
                raise unknown_order()
            return [row if isinstance(row, dict) and row.get("provider_order_id") else ValueError(str(row)) for row in rows]
        if self.params["marketType"] != "FUTURES":
            from strategies.ladder_spot_batch import place_spot_batch
            exchange = "gateio" if self.params["exchange"] == "gate" else self.params["exchange"]
            if exchange == "binance":
                raise NotImplementedError("spot_batch_unavailable")
            adapter = entries[0]["operation"].__self__
            await adapter.client.load_markets()
            response = await place_spot_batch(exchange, adapter.client, entries[0]["args"][0], entries, self.params["postOnly"])
            return self.parse_results(exchange, response, len(entries))
        adapter = entries[0]["operation"].__self__
        client = adapter.client
        await client.load_markets()
        exchange = "gateio" if self.params["exchange"] == "gate" else self.params["exchange"]
        side = self.params["side"]
        action = self.params["action"]
        position_side = "LONG" if (side == "BUY") == (action == "OPEN") else "SHORT"
        chunk = []
        for index, entry in enumerate(entries):
            symbol, _, quantity, price = entry["args"]
            chunk.append({"desired": {"side": side, "action": action, "position_side": position_side},
                          "price": price, "qty_coin_aligned": quantity, "order_qty": coin_to_driver_quantity(adapter, quantity, self.rules),
                          "interval": {"index": len(self.operations) + index}})
        request = build_grid01_batch_place_request(exchange, client, symbol, chunk, self.task_id)
        if exchange == "binance" and action == "CLOSE":
            for payload in request["payload"]:
                payload.pop("reduceOnly", None)
        if not self.params["postOnly"]:
            for payload in request["payload"] if isinstance(request["payload"], list) else request["payload"]["orderList"]:
                if exchange == "binance": payload["timeInForce"] = "GTC"
                elif exchange == "okx": payload["ordType"] = "limit"
                elif exchange == "bybit": payload["timeInForce"] = "GTC"
                elif exchange == "gateio": payload.tif = "gtc"
                elif exchange == "bitget": payload["force"] = "gtc"
                elif exchange == "hyperliquid": payload["order_type"]["limit"]["tif"] = "Gtc"
        response = await execute_grid01_batch_place(exchange, client, request)
        if exchange == "bitget":
            rows = _extract_batch_items(exchange, response)
            keyed = {str(row.get("clientOid")): row for row in rows}
            data = response.get("data") or {}
            keyed.update({str(row.get("clientOid")): row for row in data.get("failureList", [])})
            response = {"data": [keyed.get(payload["clientOid"], {}) for payload in request["payload"]["orderList"]]}
        return self.parse_results(exchange, response, len(entries))

    def parse_results(self, exchange, response, count):
        rows = response if exchange == "binance" and isinstance(response, list) else _extract_batch_items(exchange, response)
        if len(rows) != count:
            raise unknown_order()
        results = []
        for row in rows:
            if not isinstance(row, dict):
                results.append(ValueError(str(row)))
                continue
            if exchange == "hyperliquid":
                order_id = str((row.get("resting") or row.get("filled") or {}).get("oid") or "")
            else:
                order_id = str(row.get("orderId") or row.get("ordId") or row.get("id") or "")
            results.append(order_id if order_id and _is_batch_result_success(exchange, row)
                           else ValueError(f"{_batch_result_error_text(exchange, row)} {row!r}"))
        return results

    async def drain(self):
        while self.workers:
            await asyncio.gather(*list(self.workers), return_exceptions=True)

    async def cancel(self, rows):
        from strategies.ladder_settlement import settle
        self.settled, self.settlement_errors = await settle(
            self.task_id, self.params, self.rules, self.operations, rows,
        )
