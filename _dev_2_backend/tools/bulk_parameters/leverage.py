"""仅处理交易所明确拒绝的杠杆超限；其他错误保持失败，不修改用户选择的参数。"""

import re
from decimal import Decimal

from main_app.frontend_i18n import frontend_i18n_error_text
from tools.bulk_parameters import venues


def is_limit_rejection(exchange, error):
    text = frontend_i18n_error_text(str(error)).lower()
    details = " ".join(str(getattr(error, field, "") or "") for field in (
        "code", "status_code", "label", "body",
    )).lower()
    text = f"{text} {details}"
    codes = {
        "binance": ("-4028",),
        "bybit": ("110013", "110086"),
        "okx": ("59102",),
        "bitget": ("40796", "40797"),
        "gateio": ("leverage_exceeded",),
        "hyperliquid": (),
    }
    if any(re.search(rf"(?<!\d){re.escape(code)}(?!\d)", text) for code in codes[exchange]):
        return True
    if not re.search(r"\blever(?:age)?\b|buy_leverage|sell_leverage|杠杆", text):
        return False
    if exchange == "okx" and "51000" in text and "lever" in text:
        return True
    return bool(re.search(
        r"exceed|maximum|max leverage|too high|out of range|not within|"
        r"invalid leverage|leverage invalid|leverage.*invalid|invalid.*leverage|"
        r"must be.*(?:less|between)|cannot.*(?:greater|higher)|超过|超出|最大|上限",
        text,
    ))


def supported_request(value, rule):
    """允许超过品种上限，但输入本身仍必须满足该品种的最小值及数值步长。"""
    number = Decimal(str(value))
    return (
        number >= Decimal(str(rule["min"]))
        and (number - Decimal(str(rule["min"]))) % Decimal(str(rule["step"])) == 0
    )


async def apply_leverage(client, exchange, market, requested, rule, scope):
    try:
        await venues.set_leverage(client, exchange, market, requested, scope)
        return {"capped": False, "effective": requested}
    except Exception as error:
        # 网络、权限、余额或其他错误不得触发降低杠杆。
        if requested <= rule["max"] or not is_limit_rejection(exchange, error):
            raise
    maximum = rule["max"]
    if not venues.accepts_leverage(maximum, rule):
        raise ValueError("invalid_maximum_leverage")
    await venues.set_leverage(client, exchange, market, maximum, scope)
    return {"capped": True, "effective": maximum}
