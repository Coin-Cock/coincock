"""Validate market rules before converting an order between coins and contracts."""

import asyncio
import json
import re
from decimal import Decimal, InvalidOperation
from math import isfinite

from exchanges.quantity import coin_to_driver_quantity
from main_app.frontend_i18n import frontend_i18n as fi18n, frontend_i18n_key


class ContractOrderRulesError(ValueError):
    """A local validation failure before submitting an order."""


def _valid_positive_number(value):
    try:
        number = Decimal(str(value))
        return number.is_finite() and number > 0
    except InvalidOperation:
        return False


def require_contract_face_value(value):
    if not _valid_positive_number(value):
        raise ContractOrderRulesError(fi18n("ui.backend.text.contract_order_face_value_invalid"))
    return value


def _rule_error_detail(exc):
    # Prefer the exchange body over SDK exception strings that can contain headers.
    body = getattr(exc, "body", None) or getattr(exc.__cause__, "body", None)
    if isinstance(body, (str, bytes)):
        try:
            body = json.loads(body)
        except (ValueError, UnicodeError):
            body = None
    market_message = ""
    if isinstance(body, dict):
        code = str(body.get("label") or body.get("code") or "").strip()
        message = str(body.get("message") or body.get("msg") or "").strip()
        market_message = " ".join(filter(None, (code, message)))
    if not market_message and getattr(exc, "body", None) is not None:
        market_message = " ".join(str(value) for value in (getattr(exc, "status", None), getattr(exc, "reason", None)) if value)
    detail = market_message or str(exc).strip()
    if frontend_i18n_key(detail):
        return detail
    detail = re.sub(r"(https?://[^\s?'\"<>]+)\?[^\s'\"<>]+", r"\1", detail)
    detail = re.sub(r"(?i)\b(?:api[-_ ]?key|signature|authorization|passphrase)\s*[:=]\s*\S+", "[…]", detail)
    detail = detail.splitlines()[0][:512] if detail else type(exc).__name__
    return detail


async def get_contract_order_rules(adapter, symbol, market_info=None):
    if market_info is None:
        try:
            try:
                market_info = await adapter.get_market_info(symbol)
            except OSError:
                await asyncio.sleep(0.15)
                market_info = await adapter.get_market_info(symbol)
        except ContractOrderRulesError:
            raise
        except Exception as exc:
            raise ContractOrderRulesError(fi18n(
                "ui.backend.text.contract_order_rules_unavailable", {"reason": _rule_error_detail(exc)},
            )) from exc

    if not isinstance(market_info, dict) or not market_info.get("symbol"):
        raise ContractOrderRulesError(fi18n("ui.backend.text.contract_order_conversion_failed"))
    from market_rules.sources import pair_of

    requested = str(symbol).upper()
    if requested.endswith("-SWAP"):
        requested = requested.removesuffix("-SWAP").replace("-", "/")
    requested_pair = pair_of(requested)
    if "/" in requested_pair and requested_pair != pair_of(market_info["symbol"]):
        raise ContractOrderRulesError(fi18n("ui.backend.text.contract_order_conversion_failed"))
    require_contract_face_value(market_info.get("driver_quantity_factor", market_info.get("contract_size")))
    if not _valid_positive_number(market_info.get("driver_step_size")):
        raise ContractOrderRulesError(fi18n("ui.backend.text.contract_order_conversion_failed"))
    return market_info


def get_contract_order_quantity(adapter, coin_quantity, market_info):
    try:
        coin_amount = Decimal(str(coin_quantity))
        if not coin_amount.is_finite() or coin_amount < 0:
            raise ValueError()
        quantity = coin_to_driver_quantity(adapter, coin_quantity, market_info)
        if not isfinite(quantity) or quantity < 0:
            raise ValueError()
    except Exception as exc:
        raise ContractOrderRulesError(fi18n("ui.backend.text.contract_order_conversion_failed")) from exc
    return quantity
