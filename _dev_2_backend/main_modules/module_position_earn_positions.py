"""Earn holdings for the position-data page."""

from __future__ import annotations
from main_app.frontend_i18n import frontend_i18n as fi18n


from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional

from main_modules import module_fund_transfer


DECIMAL_ZERO = Decimal("0")
EARN_ACCOUNT_TYPE = "earn"
EARN_ACCOUNT_TYPE_LABEL = fi18n('ui.backend.text.module_position_earn_positions_text_001')
EARN_NATURE_FLEXIBLE = "FLEXIBLE"
EARN_NATURE_LOCKED = "LOCKED"


def _to_decimal(value: Any) -> Optional[Decimal]:
    if value in (None, ""):
        return None
    try:
        decimal_value = Decimal(str(value).strip())
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not decimal_value.is_finite():
        return None
    return decimal_value


def _decimal_to_text(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _decimal_to_float(value: Decimal) -> float:
    try:
        return float(value)
    except Exception:
        return 0.0


def _first_text(item: Dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = item.get(key)
        text = str(value or "").strip()
        if text:
            return text
    return ""


def _normalize_earn_nature(value: Any) -> str:
    text = str(value or "").strip().upper()
    if text in {"LOCKED", "FIXED", "FIXED_TERM"}:
        return EARN_NATURE_LOCKED
    return EARN_NATURE_FLEXIBLE


def _build_earn_position_row(
    item: Dict[str, Any],
    *,
    index: int,
    updated_at: str,
    scene: str,
) -> Optional[Dict[str, Any]]:
    asset = str(item.get("asset") or "").strip().upper()
    amount = _to_decimal(item.get("amount") or item.get("redeemableAmount"))
    if not asset or amount is None or amount == DECIMAL_ZERO:
        return None

    category = _first_text(item, "category")
    product_id = _first_text(item, "productId")
    position_id = _first_text(item, "positionId", "orderId")
    activity_id = _first_text(item, "activityId", "tokenIndex", "asset")
    display_name = _first_text(item, "displayName")
    earn_nature = _normalize_earn_nature(item.get("earnNature") or item.get("earn_nature"))
    key_parts = [asset, category, activity_id, product_id, position_id, str(index)]
    position_key = "::".join(part for part in key_parts if part)
    raw_payload = item.get("raw") if isinstance(item.get("raw"), dict) else {}
    account_type = _first_text(item, "accountType", "account_type") or EARN_ACCOUNT_TYPE
    redeemable_amount = str(item.get("redeemableAmount") or "").strip()

    return {
        "position_key": position_key,
        "asset": asset,
        "amount": _decimal_to_float(amount),
        "amount_text": _decimal_to_text(amount),
        "redeemable_amount": redeemable_amount,
        "redeemableAmount": redeemable_amount,
        "category": category,
        "product_id": product_id,
        "productId": product_id,
        "position_id": position_id,
        "positionId": position_id,
        "activity_id": activity_id,
        "activityId": activity_id,
        "display_name": display_name,
        "displayName": display_name,
        "earn_nature": earn_nature,
        "earnNature": earn_nature,
        "account_type": account_type,
        "accountType": account_type,
        "account_type_label": EARN_ACCOUNT_TYPE_LABEL,
        "tokenIndex": _first_text(item, "tokenIndex"),
        "periodType": _first_text(item, "periodType", "period_type"),
        "raw": raw_payload,
        "updated_at": updated_at,
        "updated_scene": str(scene or "").strip(),
    }


async def fetch_spot_earn_positions(
    exchange: str,
    account: str,
    adapter_or_client: Any,
    *,
    updated_at: str,
    scene: str,
) -> List[Dict[str, Any]]:
    normalized_exchange = str(exchange or "").strip().lower()
    if normalized_exchange not in module_fund_transfer.EARN_CATALOG:
        return []

    client = getattr(adapter_or_client, "client", None) or adapter_or_client
    missing_methods = {
        "binance": ("get_flexible_earn_positions", "get_locked_earn_positions"),
        "okx": ("get_savings_positions",),
        "bybit": ("get_earn_positions",),
        "bitget": ("get_savings_assets",),
        "gateio": ("get_uni_earn_positions", "get_fixed_term_positions"),
        "hyperliquid": ("get_earn_positions",),
    }.get(normalized_exchange, ())
    if not all(callable(getattr(client, method_name, None)) for method_name in missing_methods):
        response = await module_fund_transfer._list_earn_positions(
            normalized_exchange,
            str(account or "").strip(),
        )
    else:
        response = await module_fund_transfer._list_earn_positions_with_client(
            client,
            normalized_exchange,
        )
    response = module_fund_transfer._apply_earn_display_name_mappings(
        normalized_exchange,
        response,
    )

    rows = []
    for index, item in enumerate(list(response.get("items") or [])):
        if not isinstance(item, dict):
            continue
        row = _build_earn_position_row(
            item,
            index=index,
            updated_at=updated_at,
            scene=scene,
        )
        if row:
            rows.append(row)
    return sorted(
        rows,
        key=lambda row: (
            str(row.get("asset") or ""),
            str(row.get("category") or ""),
            str(row.get("display_name") or ""),
            str(row.get("position_key") or ""),
        ),
    )
