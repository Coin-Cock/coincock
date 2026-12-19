
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
from abc import ABC, abstractmethod
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR

from .execution_identity import (
    EXECUTION_IDENTITY_MIXED,
    aggregate_execution_identity,
    normalize_execution_fills,
    normalize_execution_identity,
)
from .account import load_account_details
from .constants import LOCAL_DEMO_FLAG
from exchanges.utils import position_log


class BaseNativeSDKAdapter(ABC):
    exchange_id = ""
    rest_price_type = "LAST"
    position_data_uses_separate_cache = False
    native_client_cls = None
    market_type = "swap"
    require_password = False

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        from market_rules.sources import wrap_adapter_rules
        method = getattr(cls, "get_market_info", None)
        if method is not None and not getattr(method, "__isabstractmethod__", False):
            cls.get_market_info = wrap_adapter_rules(method)

    def __init__(self, account_name=None):
        self.account_name = account_name
        self.client = None
        self._position_log_context = {}
        self._last_execution_report = {"execution_identity": "", "fills": []}

        self.api_key = ""
        self.secret_key = ""
        self.password = ""
        self.is_demo = False
        self.is_testnet = False

        details = load_account_details(self.exchange_id, account_name)
        self.api_key = str(details.get("api_key", "") or "").strip()
        self.secret_key = str(details.get("secret_key", "") or "").strip()
        self.password = str(details.get("password", "") or "").strip()
        self.is_demo = bool(details.get(LOCAL_DEMO_FLAG, False))
        self.is_testnet = self.is_demo

        self._after_load_credentials(details)

    def _after_load_credentials(self, details):
        return None

    def _position_market_type_label(self):
        return "SPOT" if str(self.market_type or "").strip().lower() == "spot" else "FUTURES"

    def set_position_log_context(self, **kwargs):
        cleaned = {}
        for key, value in kwargs.items():
            if value in [None, ""]:
                continue
            cleaned[str(key)] = value
        self._position_log_context = cleaned
        return self

    def clear_position_log_context(self):
        self._position_log_context = {}

    def _consume_position_log_context(self):
        context = dict(self._position_log_context or {})
        self._position_log_context = {}
        return context

    def set_last_execution_report(self, *, execution_identity="", fills=None):
        normalized_fills = normalize_execution_fills(fills)
        identity = normalize_execution_identity(execution_identity)
        if not identity and normalized_fills:
            identity = aggregate_execution_identity(item.get("execution_identity") for item in normalized_fills)
        self._last_execution_report = {
            "execution_identity": identity,
            "fills": normalized_fills,
        }
        return self._last_execution_report

    def consume_last_execution_report(self):
        report = dict(self._last_execution_report or {})
        self._last_execution_report = {"execution_identity": "", "fills": []}
        fills = report.get("fills")
        raw_identity = str(report.get("execution_identity") or "").strip().lower()
        return {
            "execution_identity": (
                EXECUTION_IDENTITY_MIXED
                if raw_identity == EXECUTION_IDENTITY_MIXED
                else normalize_execution_identity(raw_identity)
            ),
            "fills": normalize_execution_fills(fills),
        }

    def _format_position_symbol_for_log(self, symbol):
        raw = str(symbol or "").strip()
        if not raw:
            return ""
        return raw.replace("_", "/")

    def log_position_fetch(self, default_mode="full", *, symbol=None, side=None):
        context = self._consume_position_log_context()
        mode = str(context.get("mode") or default_mode or "full").strip().lower()
        if mode == "silent":
            return
        action = log_message('exchanges_core_adapter.log_position_fetch_02') if mode == "single" else log_message('exchanges_core_adapter.log_position_fetch_01')
        position_log(
            action,
            self.exchange_id,
            self.account_name,
            self._position_market_type_label(),
            symbol=self._format_position_symbol_for_log(context.get("symbol") or symbol),
            side=context.get("side") or side,
            scene=context.get("scene"),
        )

    def _to_decimal(self, value, default="0"):
        try:
            if isinstance(value, Decimal):
                return value
            text = str(default if value in [None, ""] else value).strip()
            if not text:
                text = str(default)
            return Decimal(text)
        except Exception:
            return Decimal(str(default))

    def _decimal_text(self, value, default="0"):
        dec = self._to_decimal(value, default)
        text = format(dec, "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return text or "0"

    def _market_driver_step_dec(self, market_info=None):
        info = market_info or {}
        raw = info.get("driver_step_size")
        if raw in [None, ""]:
            raw = info.get("step_size")
        return self._to_decimal(raw, "0")

    def _market_coin_step_dec(self, market_info=None):
        info = market_info or {}
        raw = info.get("step_size")
        if raw in [None, ""]:
            raw = info.get("driver_step_size")
        return self._to_decimal(raw, "0")

    def _market_driver_factor_dec(self, market_info=None):
        info = market_info or {}
        raw = info.get("driver_quantity_factor")
        if raw in [None, ""]:
            raw = info.get("contract_size")
        factor = self._to_decimal(raw, "1")
        if factor <= 0:
            factor = Decimal("1")
        return factor

    def _round_to_step(self, quantity_dec, step_dec, round_mode="floor"):
        quantity_dec = self._to_decimal(quantity_dec, "0")
        step_dec = self._to_decimal(step_dec, "0")
        if quantity_dec <= 0:
            return Decimal("0")
        if step_dec <= 0:
            return quantity_dec
        units = quantity_dec / step_dec
        rounding = ROUND_CEILING if str(round_mode or "").lower() == "ceil" else ROUND_FLOOR
        units = units.to_integral_value(rounding=rounding)
        if units <= 0:
            return Decimal("0")
        return units * step_dec

    def build_market_info(
        self,
        *,
        symbol,
        step_size=None,
        tick_size="0",
        min_notional=0.0,
        min_size=0.0,
        contract_size=1.0,
        driver_step_size=None,
        driver_quantity_factor=None,
        driver_unit=None,
    ):
        factor_dec = self._to_decimal(
            driver_quantity_factor if driver_quantity_factor not in [None, ""] else contract_size,
            "1",
        )
        if factor_dec <= 0:
            factor_dec = Decimal("1")

        coin_step_dec = self._to_decimal(step_size, "0")
        driver_step_dec = self._to_decimal(
            driver_step_size if driver_step_size not in [None, ""] else step_size,
            "0",
        )

        if coin_step_dec <= 0 and driver_step_dec > 0:
            coin_step_dec = driver_step_dec * factor_dec
        elif driver_step_dec <= 0 and coin_step_dec > 0:
            driver_step_dec = coin_step_dec / factor_dec

        if not driver_unit:
            driver_unit = fi18n('ui.backend.text.adapter_build_market_info_001') if factor_dec != Decimal("1") else fi18n('ui.backend.text.adapter_build_market_info_002')

        return {
            "symbol": str(symbol),
            "step_size": self._decimal_text(coin_step_dec),
            "tick_size": self._decimal_text(tick_size),
            "min_notional": float(min_notional or 0.0),
            "min_size": float(min_size or 0.0),
            "contract_size": float(factor_dec),
            "driver_step_size": self._decimal_text(driver_step_dec),
            "driver_quantity_factor": self._decimal_text(factor_dec, "1"),
            "driver_unit": str(driver_unit),
        }

    def get_driver_step_size(self, market_info=None):
        return self._decimal_text(self._market_driver_step_dec(market_info))

    def get_display_step_size(self, market_info=None):
        return self._decimal_text(self._market_coin_step_dec(market_info))

    def get_driver_quantity_factor(self, market_info=None):
        return float(self._market_driver_factor_dec(market_info))

    def coin_to_driver_quantity(self, coin_quantity, market_info=None, round_mode="floor"):
        qty_dec = self._to_decimal(coin_quantity, "0")
        if qty_dec <= 0:
            return 0.0
        factor_dec = self._market_driver_factor_dec(market_info)
        driver_qty_dec = qty_dec / factor_dec
        driver_qty_dec = self._round_to_step(
            driver_qty_dec,
            self._market_driver_step_dec(market_info),
            round_mode=round_mode,
        )
        return float(driver_qty_dec)

    def driver_to_coin_quantity(self, driver_quantity, market_info=None):
        qty_dec = self._to_decimal(driver_quantity, "0")
        if qty_dec <= 0:
            return 0.0
        factor_dec = self._market_driver_factor_dec(market_info)
        return float(qty_dec * factor_dec)

    def adjust_coin_quantity(self, coin_quantity, market_info=None, round_mode="floor"):
        driver_qty = self.coin_to_driver_quantity(
            coin_quantity,
            market_info=market_info,
            round_mode=round_mode,
        )
        return self.driver_to_coin_quantity(driver_qty, market_info=market_info)

    def _auth_ready(self):
        if self.require_password:
            return bool(self.api_key and self.secret_key and self.password)
        return bool(self.api_key and self.secret_key)

    def _validate_private_ready(self):
        if not self.account_name:
            return
        if self._auth_ready():
            return
        raise Exception(self._missing_auth_message())

    def _missing_auth_message(self):
        if self.require_password:
            return fi18n('ui.backend.text.adapter_missing_auth_message_001', {'p0': str(self.exchange_id.upper()), 'p1': str(self.account_name)})
        return fi18n('ui.backend.text.adapter_missing_auth_message_002', {'p0': str(self.exchange_id.upper()), 'p1': str(self.account_name)})

    @abstractmethod
    def _build_client_kwargs(self, with_auth=True):
        raise NotImplementedError

    def _create_native_client(self, with_auth=True):
        if self.native_client_cls is None:
            raise Exception(fi18n('ui.backend.text.adapter_create_native_client_001', {'p0': str(self.exchange_id.upper())}))
        return self.native_client_cls(**dict(self._build_client_kwargs(with_auth)))

    async def init_client(self):
        self._validate_private_ready()
        self.client = self._create_native_client(with_auth=self._auth_ready())
        return self.client

    def build_public_client(self):
        return self._create_native_client(with_auth=False)

    async def close_client(self):
        if self.client:
            try:
                await self.client.close()
            except Exception:
                pass
            self.client = None
