
from main_app.frontend_i18n import frontend_i18n as fi18n
import asyncio
import importlib
from uuid import uuid4
from exchanges.order_recovery import submit_with_lookup
import inspect
from strategies.order_submission import check_submission_cancelled
from exchanges.fill_confirmation import unknown_order
from exchanges.order_outcome import submit_order_once
from enum import Enum

from exchanges.core import normalize_execution_fills, normalize_execution_identity
from exchanges.core.account import load_account_details
from exchanges.native_clients.binance_client import BinanceAPIException
from exchanges.native_clients.base import split_symbol

from .account import SpotBinanceAccountMixin, LOCAL_DEMO_FLAG
from .market import SpotBinanceMarketMixin
from .orders import SpotBinanceOrdersMixin
from .conditional import SpotBinanceConditionalMixin
from .execution import SpotBinanceExecutionMixin
from .trailing import SpotBinanceTrailingMixin


class SpotBinanceAdapter(
    SpotBinanceMarketMixin,
    SpotBinanceAccountMixin,
    SpotBinanceOrdersMixin,
    SpotBinanceConditionalMixin,
    SpotBinanceTrailingMixin,
    SpotBinanceExecutionMixin,
):
    exchange_id = "binance"
    market_type = "spot"
    DEFAULT_RECV_WINDOW = 60000

    def __init__(self, account_name=None):
        self.account_name = account_name
        self.client = None
        self._position_log_context = {}
        self._last_execution_report = {"execution_identity": "", "fills": []}
        self.api_key = ""
        self.secret_key = ""
        self.is_testnet = False
        self.is_demo = False

        if account_name:
            details = load_account_details("binance", account_name)
            self.api_key = details.get("api_key", "").strip()
            self.secret_key = details.get("secret_key", "").strip()
            is_simulated = bool(details.get(LOCAL_DEMO_FLAG, False))
            self.is_testnet = False
            self.is_demo = is_simulated

    def set_last_execution_report(self, *, execution_identity="", fills=None):
        report = {
            "execution_identity": normalize_execution_identity(execution_identity),
            "fills": normalize_execution_fills(fills),
        }
        self._last_execution_report = report
        return report

    def consume_last_execution_report(self):
        report = dict(self._last_execution_report or {})
        self._last_execution_report = {"execution_identity": "", "fills": []}
        return {
            "execution_identity": normalize_execution_identity(report.get("execution_identity")),
            "fills": normalize_execution_fills(report.get("fills")),
        }

    def _sdk(self):
        configuration_mod = importlib.import_module("binance_common.configuration")
        constants_mod = importlib.import_module("binance_common.constants")
        errors_mod = importlib.import_module("binance_common.errors")
        spot_rest_mod = importlib.import_module("binance_sdk_spot.rest_api")
        return (
            configuration_mod.ConfigurationRestAPI,
            constants_mod,
            errors_mod,
            spot_rest_mod.SpotRestAPI,
        )

    def _rest_base_path(self):
        _, constants_mod, _, _ = self._sdk()
        if self.is_demo:
            return constants_mod.SPOT_REST_API_DEMO_URL
        if self.is_testnet:
            return constants_mod.SPOT_REST_API_TESTNET_URL
        return constants_mod.SPOT_REST_API_PROD_URL

    def _stream_base_url(self):
        _, constants_mod, _, _ = self._sdk()
        if self.is_demo:
            return constants_mod.SPOT_WS_STREAMS_DEMO_URL
        if self.is_testnet:
            return constants_mod.SPOT_WS_STREAMS_TESTNET_URL
        return constants_mod.SPOT_WS_STREAMS_PROD_URL

    def _native_symbol(self, symbol):
        raw = str(symbol or "").strip()
        if not raw:
            return ""
        base, quote = split_symbol(raw)
        if base and quote:
            return f"{base}{quote}"
        return raw.replace("/", "").replace(":", "").replace("_", "").upper()

    def _new_configuration(self):
        configuration_cls, _, _, _ = self._sdk()
        return configuration_cls(
            api_key=self.api_key or "",
            api_secret=self.secret_key or "",
            base_path=self._rest_base_path(),
            timeout=5000,
            retries=0,
            backoff=0,
            keep_alive=True,
            compression=True,
        )

    async def _call_sdk_request(self, api, endpoint, method="GET", query_params=None, body_params=None, signed=False):
        utils_mod = importlib.import_module("binance_common.utils")
        return await self._call_api(
            utils_mod.send_request,
            getattr(api, "_session"),
            getattr(api, "configuration"),
            method,
            endpoint,
            query_params or {},
            body_params or {},
            getattr(getattr(api, "configuration"), "time_unit", None),
            None,
            bool(signed),
            getattr(api, "_signer", None),
        )

    def _new_client(self):
        _, _, _, rest_api_cls = self._sdk()
        return rest_api_cls(self._new_configuration())

    def build_public_client(self):
        return self._new_client()

    def _unwrap_response(self, payload):
        if hasattr(payload, "data") and callable(payload.data):
            payload = payload.data()
        return self._to_plain(payload)

    def _to_plain(self, value):
        if value is None:
            return None
        if callable(value) and not isinstance(value, type):
            try:
                return self._to_plain(value())
            except TypeError:
                return value
        if isinstance(value, Enum):
            return value.value
        if isinstance(value, dict):
            return {key: self._to_plain(one) for key, one in value.items()}
        if isinstance(value, list):
            return [self._to_plain(one) for one in value]
        if isinstance(value, tuple):
            return [self._to_plain(one) for one in value]
        if hasattr(value, "to_dict") and callable(value.to_dict):
            return self._to_plain(value.to_dict())
        if hasattr(value, "model_dump") and callable(value.model_dump):
            return self._to_plain(value.model_dump(by_alias=True, exclude_none=True))
        return value

    def _normalize_exception(self, exc):
        _, _, errors_mod, _ = self._sdk()
        error_types = (
            errors_mod.BadRequestError,
            errors_mod.UnauthorizedError,
            errors_mod.ForbiddenError,
            errors_mod.NotFoundError,
            errors_mod.TooManyRequestsError,
            errors_mod.RateLimitBanError,
            errors_mod.ServerError,
            errors_mod.NetworkError,
            errors_mod.ClientError,
        )
        if isinstance(exc, BinanceAPIException):
            return exc
        if isinstance(exc, error_types):
            return BinanceAPIException(
                code=getattr(exc, "status_code", None),
                message=getattr(exc, "error_message", None) or str(exc),
                http_status=getattr(exc, "status_code", None),
                original=exc,
            )
        return exc

    async def _call_api(self, func, *args, **kwargs):
        check_submission_cancelled()
        try:
            try:
                if "recv_window" in inspect.signature(func).parameters:
                    kwargs.setdefault("recv_window", self.DEFAULT_RECV_WINDOW)
            except Exception:
                pass
            payload = await asyncio.to_thread(func, *args, **kwargs)
            return self._unwrap_response(payload)
        except Exception as exc:
            normalized = self._normalize_exception(exc)
            if normalized is exc:
                raise
            raise normalized from exc

    async def _submit_new_order(self, **params):
        client_id = None
        if not params.get("new_client_order_id"):
            client_id = params["new_client_order_id"] = uuid4().hex

        async def lookup():
            row = await self._call_api(self.client.get_order, symbol=params["symbol"], orig_client_order_id=client_id)
            if row.get("clientOrderId") == client_id and row.get("orderId"):
                return row

        response = await submit_order_once(
            submit_with_lookup, lambda: self._call_api(self.client.new_order, **params),
            lookup, client_id, missing=lambda row: not row or not row.get("orderId"),
        )
        if not isinstance(response, dict) or not response.get("orderId"):
            raise unknown_order()
        return response

    async def init_client(self):
        if not self.api_key or not self.secret_key:
            if not self.account_name:
                self.client = self._new_client()
                return self.client
            raise Exception(fi18n('ui.backend.text.adapter_init_client_001', {'p0': str(self.account_name)}))

        self.client = self._new_client()
        return self.client

    async def close_client(self):
        if self.client:
            try:
                session = getattr(self.client, "_session", None)
                if session and hasattr(session, "close"):
                    await asyncio.to_thread(session.close)
            except Exception:
                pass
            self.client = None
