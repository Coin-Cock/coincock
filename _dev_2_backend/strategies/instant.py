"""Submit once using strategy preparation and a dedicated submission-boundary result."""

from main_app.log_text import log_message
import asyncio
import importlib
from datetime import datetime, timezone

from strategies.order_submission import submission_handler
from strategies.chase_native import supports_native_chase
from main_app.frontend_i18n import frontend_i18n as fi18n
from exchanges.utils import build_task_runtime_log_tag, dlog
from exchanges.contract_order_rules import ContractOrderRulesError
from exchanges.fill_confirmation import FillEvidenceError, unknown_order
from exchanges.order_outcome import submit_order_once


class SubmissionFinished(BaseException):
    """Exit ordinary strategy fill management while still releasing its resources."""


class SubmissionCancelled(BaseException):
    """Cancel after preparation and before sending the network request."""


def has_exchange_response(error):
    """Accept only preserved SDK business-response evidence; timeouts, connection errors and gateway failures do not prove delivery."""
    visited = set()
    while error is not None and id(error) not in visited:
        visited.add(id(error))
        response = getattr(error, "response", None)
        status = (getattr(error, "http_status", None) or getattr(error, "status_code", None)
                  or getattr(error, "status", None) or getattr(response, "status_code", None))
        error_type = type(error)
        if error_type.__module__ == "exchanges.native_clients.binance_client" and error_type.__name__ == "BinanceAPIException":
            code = getattr(error, "code", None)
            if isinstance(code, int) and code < 0:
                return True
        if error_type.__module__ == "pybit.exceptions" and error_type.__name__ == "InvalidRequestError":
            return True
        try:
            if 400 <= int(status) < 500:
                return True
        except (TypeError, ValueError):
            pass
        error = getattr(error, "__cause__", None) or getattr(error, "__context__", None) or getattr(error, "original", None)
    return False


def is_instant_allowed(strategy, params):
    market = str(params.get("marketType") or params.get("market_type") or "FUTURES").upper()
    exchange = str(params.get("exchange") or "").lower()
    has_activation = bool(str(params.get("triggerPrice") or "").strip()) and float(params["triggerPrice"]) > 0
    if strategy in {"limit_in_exchange", "pm_limit"}:
        return not has_activation
    if strategy in {"chase", "pm_chase"}:
        if has_activation:
            return False
        return params.get("executionMode") == "MARKET" or (
            market == "FUTURES" and supports_native_chase(exchange) and params.get("executionVenue") == "EXCHANGE"
        )
    if strategy == "cond":
        return market == "FUTURES" or (market == "SPOT" and exchange not in {"hl", "hyperliquid"})
    if strategy == "trail":
        return params.get("executionVenue") == "EXCHANGE" and (
            market == "FUTURES" or (market == "SPOT" and exchange in {"binance", "bn", "okx"})
        ) and str(params.get("rsiMode") or "NONE").upper() == "NONE"
    if strategy in {"break_even", "pm_break_even"}:
        execution = params.get("executionType")
        trigger = params.get("triggerType")
        if market == "PM":
            return execution == "LIMIT_EXCHANGE_PO" and trigger == "RECOVERY_CLOSE"
        return execution in {"MARKET_EXCHANGE", "MARKET_EXCHANGE_MARK", "LIMIT_EXCHANGE_PO"} and trigger in {"IMMEDIATE", "RECOVERY_CLOSE"}
    return False


def finish(task, state, *, reason=None):
    if task.get("instant_state") != state:
        dlog(build_task_runtime_log_tag(task.get('strategy_name'), task.get('task_id')),
             log_message(
                 'strategies_instant.finish_02',
                 f"{state}",
             ) + (log_message(
                 'strategies_instant.finish_01',
                 f"{reason}",
             ) if reason else ""))
    task["instant_state"] = state
    task["status"] = {"SUBMITTED": "COMPLETED", "FAILED": "FAILED", "CANCELLED": "CANCELLED"}[state]
    task["progress"] = fi18n({"SUBMITTED": "strategy.instant.submitted", "FAILED": "strategy.instant.failed", "CANCELLED": "strategy.instant.cancelled"}[state])
    reason_key = {"INSTANT_SCENE_UNSUPPORTED": "strategy.instant.unsupported", "SUBMISSION_NOT_ACKNOWLEDGED": "strategy.instant.unacknowledged", "SUBMISSION_RESULT_UNKNOWN": "strategy.instant.unknown"}.get(str(reason))
    display_reason = fi18n(reason_key) if reason_key else str(reason) if reason else fi18n('strategy.instant.unacknowledged')
    task["error"] = fi18n("strategy.instant.failure_reason", {"reason": display_reason}) if state == "FAILED" else None
    task["instant_error"] = str(reason) if reason else None


class InstantSubmission:
    def __init__(self, task, cancel_event):
        self.task = task
        self.cancel_event = cancel_event
        self.submitted = False
        self.received_response = False
        self.confirmed_rejection = False

    def check_cancelled(self):
        if self.cancel_event.is_set() and not self.submitted:
            raise SubmissionCancelled()

    async def submit(self, operation, *args, **kwargs):
        self.check_cancelled()
        self.task["instant_state"] = "SUBMITTING"
        self.task["status"] = "RUNNING"
        if operation is asyncio.to_thread and args:
            provider = getattr(args[0], '__self__', None)
            if getattr(provider, 'provider_id', None) == 'polymarket':
                kwargs['include_fill_snapshot'] = False
        # Cancellation blocks unsent requests only; obtain receipts for requests already sent.
        pending = asyncio.ensure_future(submit_order_once(operation, *args, **kwargs))
        try:
            receipt = await asyncio.shield(pending)
        except asyncio.CancelledError:
            try:
                receipt = await pending
            except asyncio.CancelledError as exc:
                raise unknown_order() from exc
            except (ContractOrderRulesError, FillEvidenceError):
                raise
            except Exception as exc:
                if not self.received_response and not has_exchange_response(exc):
                    raise
                receipt = {"error": str(exc)}
        except (ContractOrderRulesError, FillEvidenceError):
            raise
        except Exception as exc:
            if not self.received_response and not has_exchange_response(exc):
                raise
            receipt = {"error": str(exc)}
        if isinstance(receipt, dict):
            order_id = receipt.get("provider_order_id") or receipt.get("order_id") or receipt.get("orderId") or receipt.get("id")
            accepted = bool(order_id) or bool(receipt.get("error")) or receipt.get("success") is False
            if not accepted:
                raise unknown_order()
            self.task["provider_order_id"] = order_id
        else:
            order_id = receipt
            if not order_id:
                raise unknown_order()
        self.submitted = True
        self.task.setdefault("realtime_stats", {})["order_id"] = str(order_id or "")
        finish(self.task, "SUBMITTED")
        raise SubmissionFinished()

    async def market(self, *, adapter, symbol, side, action, amount, quote_amount,
                     reference_price, limit_price, time_in_force, order_market_info=None):
        order_options = {"order_market_info": order_market_info} if order_market_info is not None else {}
        if limit_price > 0 and time_in_force in {"IOC", "FOK"}:
            await self.submit(adapter.place_limit_common, symbol, side, amount, limit_price,
                              action=action, timeInForce=time_in_force, **order_options)
        else:
            # Other futures adapters enter the submission boundary after preparing position direction and contract quantities.
            if not callable(getattr(adapter, 'place_market_common', None)):
                return
            await self.submit(adapter.place_market_common, symbol, side, amount, action=action,
                              orderMode="BY_QUOTE" if quote_amount > 0 else "BY_BASE",
                               quoteAmount=quote_amount, referencePrice=reference_price, **order_options)


async def run(task_id, tasks_db, cancel_event, **kwargs):
    task = tasks_db[task_id]
    dlog(build_task_runtime_log_tag(task.get('strategy_name'), task_id), log_message('strategies_instant.run_01'))
    task["instant_state"] = "SUBMITTING"
    task["status"] = "RUNNING"
    task["progress"] = fi18n("strategy.instant.submitting")
    if not task.get('start_time'):
        task['start_time'] = datetime.now(timezone.utc).isoformat()
    source = kwargs.pop("_instant_source")
    if not is_instant_allowed(source, kwargs):
        finish(task, "FAILED", reason="INSTANT_SCENE_UNSUPPORTED")
        return
    if cancel_event.is_set():
        finish(task, "CANCELLED")
        return
    controller = InstantSubmission(task, cancel_event)
    token = submission_handler.set(controller)
    try:
        await importlib.import_module(f"strategies.{source}").run(
            task_id=task_id, tasks_db=tasks_db, cancel_event=cancel_event, **kwargs,
        )
        if controller.submitted:
            finish(task, "SUBMITTED")
        elif task.get("status") == "FAILED":
            finish(task, "FAILED", reason=task.get("error"))
        elif cancel_event.is_set():
            finish(task, "CANCELLED")
        else:
            finish(task, "FAILED", reason="SUBMISSION_NOT_ACKNOWLEDGED")
    except SubmissionFinished:
        finish(task, "SUBMITTED")
    except SubmissionCancelled:
        finish(task, "CANCELLED")
    except asyncio.CancelledError:
        finish(task, "SUBMITTED" if controller.submitted else "CANCELLED")
    except Exception as exc:
        finish(task, "SUBMITTED" if controller.submitted else "FAILED", reason=None if controller.submitted else exc)
    finally:
        submission_handler.reset(token)


def finalize(task):
    """Validate submission completion independently of ordinary filled and partial-fill rules."""
    state = task.get("instant_state")
    if state not in {"SUBMITTED", "FAILED", "CANCELLED"}:
        state = "CANCELLED" if task.get("status") == "CANCELLED" else "FAILED"
    finish(task, state, reason=task.get("instant_error") or task.get("error"))
