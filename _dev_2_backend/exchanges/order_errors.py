"""Central order-error recognition with shared markers and context-specific rules."""
import re

from main_app.frontend_i18n import frontend_i18n as fi18n, frontend_i18n_keys, frontend_i18n_error_text



_FUNDS_COMMON = (
    fi18n('ui.backend.text.order_errors_text_001'), fi18n('ui.backend.text.order_errors_text_002'), fi18n('ui.backend.text.insufficient_funds'), "insufficient margin",
    "insufficient balance", "insufficient funds", "margin is insufficient",
    "not enough balance", "not enough balance / allowance", "balance is not enough",
)
_FUNDS_CONTEXT = {
    "scheduled": (fi18n('ui.backend.text.pm_insufficient_position_or_allowance'), "allowance"),
    "pm": (fi18n('ui.backend.text.pm_insufficient_position_or_allowance'), "allowance"),
    "signal": ("account has insufficient balance", "available balance is not enough"),
}
_PM_SUBMIT_FUNDS = (
    "not enough balance", "not enough balance / allowance",
    "balance is not enough", "allowance",
)

# Keep additional error markers scoped to their execution contexts.
_POST_COMMON = ("post only", "post-only")
_PM_POST = (
    "postonly", "post_only", "could not be executed as maker",
    "post only order will be rejected", "would immediately match and take",
    "would be taker", "take liquidity", "maker, the post only",
)
_PRICE_LIMIT = (
    "51006", "max buy price", "min sell price",
    "order price is not within the price limit",
)
_POST_CONTEXT = {
    "pm": _PM_POST,
    "cond": (
        "postonly", "could not be executed as maker", "post only order will be rejected",
        "maker, the post only", "would take liquidity", "code=-5022", "[5022]",
    ),
    "btd_dynamic": (
        "postonly", "would immediately match", "would be taker",
        "could not be executed as maker", "code=-5022", "code=-5043",
    ),
    "chase": _PM_POST + _PRICE_LIMIT + ("maker", "gtx", "poc", "pendingorcancelled"),
    "limit": _PRICE_LIMIT + ("post", "maker", "liquidity", "postonly", "gtx"),
    "spot_chase": (
        "postonly", "post_only", "maker", "gtx", "poc", "would immediately match",
        "would be taker", "take liquidity", "51006", "order price is not within the price limit",
    ),
    "binance_chase": ("maker", "gtx", "would immediately match and take"),
    "bitget_chase": ("post_only", "maker", "would be taker", "take liquidity", "immediate"),
}


def _contains(text, markers):
    keys = frontend_i18n_keys(text)
    search_text = frontend_i18n_error_text(text).lower()
    return any(
        bool(keys & frontend_i18n_keys(marker))
        if frontend_i18n_keys(marker) else marker in search_text
        for marker in markers
    )


def immediate_order_rejection_message(error, time_in_force):
    text = frontend_i18n_error_text(error).lower()
    if time_in_force == "FOK" and (
        "code=-5021" in text or "fok order has been rejected" in text
    ):
        return fi18n("ui.backend.text.fok_rejected_cancelled")
    if "could not immediately match against any resting orders" in text:
        if time_in_force == "IOC":
            return fi18n("ui.backend.text.ioc_not_filled_auto_cancelled")
        return fi18n("ui.backend.text.tif_order_not_immediate_cancelled")
    return ""


_ORDER_MINIMUM_CODES = {
    "-4004", "-4164", "110094", "170136", "51020", "51120",
    "ORDER_SIZE_TOO_SMALL", "AMOUNT_TOO_LITTLE", "ORDER_AMOUNT_TOO_SMALL",
}
_ORDER_MINIMUM_KEYS = {
    "ui.backend.text.order_qty_below_exchange_min",
    "ui.backend.text.quantity_below_min_precision",
    "ui.backend.text.pm_single_notional_below_min",
    "ui.backend.text.min_order_base_below_min_notional",
    "ui.backend.text.min_order_quote_below_min_notional",
    "ui.backend.text.min_order_base_below_min_size",
    "ui.backend.text.min_order_quote_below_min_size",
}
_ORDER_MINIMUM_TEXT = re.compile(
    r"\b(?:order|trade) (?:size|quantity|value|amount|notional)(?: value)?"
    r" (?:is |must be |should be )?(?:too small|below (?:the )?(?:lower limit|minimum)|lower than (?:the )?minimum)"
    r"|\b(?:order must have minimum value|filter failure: min_notional)\b"
    r"|\bsize(?: \([0-9.]+\))? lower than the minimum\b"
    r"|\bnotional (?:must be no smaller than|cannot be less than) (?:the )?(?:minimum|\d)"
    r"|\border (?:amount|quantity) (?:is |can't be |cannot be )?less than (?:the )?(?:minimum|\d)",
)


def is_order_minimum_rejection(error):
    field_value = error.get if isinstance(error, dict) else lambda field: getattr(error, field, None)
    if any(str(field_value(field)) in _ORDER_MINIMUM_CODES for field in ("code", "label", "error_code", "retCode", "sCode")):
        return True
    if frontend_i18n_keys(error) & _ORDER_MINIMUM_KEYS:
        return True
    text = frontend_i18n_error_text(error)
    codes = re.findall(r"\b(?:code|retCode|sCode|label)[\"']?\s*[:=]\s*[\"']?(-?\d+|[A-Z][A-Z_]+)", text)
    return bool(_ORDER_MINIMUM_CODES.intersection(codes) or _ORDER_MINIMUM_TEXT.search(text.lower()))


def is_insufficient_funds_error(error, normalized_text="", *, context, normalize=None) -> bool:
    """Shared insufficient-funds recognition with context-specific allowance, signal and exchange rules."""
    if normalize is not None:
        try:
            normalized_text = normalize(error)
        except Exception:
            normalized_text = ""
    text = f"{error or ''}\n{normalized_text or ''}".lower()
    keys = frontend_i18n_keys(text)
    common_keys = {
        "ui.backend.text.insufficient_funds",
        "ui.backend.text.order_failed_insufficient_balance",
        "ui.backend.text.order_failed_insufficient_margin",
        "ui.backend.text.order_errors_text_001",
        "ui.backend.text.order_errors_text_002",
    }
    pm_keys = {
        "ui.backend.text.pm_insufficient_position_or_allowance",
        "ui.backend.text.pm_insufficient_position_or_allowance_detail",
    }
    if context in {"scheduled", "signal", "pm", "gateio_chase"} and keys & common_keys:
        return True
    if context in {"scheduled", "pm", "pm_signal", "pm_submission"} and keys & pm_keys:
        return True
    if context in {"limit", "pm_signal"} and keys & {
        "ui.backend.text.insufficient_funds",
        "ui.backend.text.order_failed_insufficient_balance",
        "ui.backend.text.order_errors_text_001",
    }:
        return True
    if context == "pm_signal":
        return _contains(text, _PM_SUBMIT_FUNDS + (
            fi18n('ui.backend.text.pm_insufficient_position_or_allowance'), "insufficient balance", "insufficient funds",
        ))
    if context == "pm_submission":
        return _contains(text, _PM_SUBMIT_FUNDS)
    if context == "limit":
        return _contains(text, ("insufficient balance", "insufficient funds"))
    if context == "gateio_chase":
        return _contains(text, ("insufficient", "balance"))
    return _contains(text, _FUNDS_COMMON + _FUNDS_CONTEXT[context])


def is_post_only_rejection(error, *, context, code=None) -> bool:
    """Recognize context-specific errors without deciding whether tasks retry or stop."""
    text = frontend_i18n_error_text(error).strip().lower()
    if context == "wick":
        return _contains(text, ("post", "maker", "participant"))
    if context == "bybit_chase":
        return _contains(text, ("postonly", "post only"))
    if context == "hyperliquid_chase":
        return _contains(text, ("postonly", "post"))
    if context == "gateio_chase":
        return _contains(text, ("poc", "immediate"))
    if context == "gateio_order":
        return (
            "order_poc_immediate" in text
            or ("counter price" in text and "order price" in text)
            or ("poc" in text and "immediate" in text)
        )
    if context == "okx_price_limit":
        return str(code or "").strip() == "51006" or _contains(text, _PRICE_LIMIT[1:] + (
            "highest price limit for the buy leg", "lowest price limit for the sell leg",
        ))
    if context == "limit_unconditional":
        return _contains(text, (
            "code=-5022", "could not be executed as maker", "post only order will be rejected",
        ))
    if context == "binance_chase" and getattr(error, "code", None) == -2010:
        return True
    return _contains(text, _POST_COMMON + _POST_CONTEXT[context])
