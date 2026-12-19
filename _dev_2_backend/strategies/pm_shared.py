from __future__ import annotations

from main_app.log_text import log_message
import asyncio
from strategies.order_submission import submit_prepared_order
from strategies.market_rules import get_task_prediction_market_rules
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN
from typing import Any, Dict, Optional, Tuple

from exchanges.core import extract_execution_identity
from exchanges.terminal_order_reason import HYPERLIQUID_CANCEL, HYPERLIQUID_REJECT
from exchanges.fill_confirmation import FillEvidenceError, explicit_zero_fill, market_order_status, resolve_terminal_fill, unknown_order, positive_fill_value
from strategies.pm_fill_accounting import merge_pm_fill
from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n
from methods.method_fill_completion import FILL_COMPLETION_RATIO
from main_modules import module_prediction_market_runtime
from methods.method_prediction_market_target import (
    HYPERLIQUID_PM_MIN_NOTIONAL,
    HYPERLIQUID_PM_STEP_SIZE,
    apply_prediction_market_target_plan_to_preview,
    build_hyperliquid_prediction_market_target_plan,
    build_prediction_market_completion_log_message,
    build_prediction_market_completion_note,
    cap_prediction_market_sell_preview_to_position,
    extract_prediction_market_order_matched_qty,
    format_prediction_market_qty_text,
    normalize_prediction_market_order_mode,
    normalize_prediction_market_submit_error,
)
from predictionMarkets.feed_manager import prediction_market_feed
from predictionMarkets.models import (
    PredictionMarketInstrumentInput,
    PredictionMarketOrderPreviewRequest,
)
from predictionMarkets.providers.registry import get_prediction_market_provider


PM_PROVIDER_ID = "polymarket"
HL_PROVIDER_ID = "hyperliquid"
PM_MARKET_TYPE = "PM"
PM_ACTIVATION_PRICE_TYPE_LAST = "LAST"
PM_ACTIVATION_PRICE_TYPE_MID = "MID"
PM_TASK_COMPLETION_RATIO = FILL_COMPLETION_RATIO
PM_POLL_INTERVAL_SECONDS = 0.8
PM_TWAP_MIN_NOTIONAL = 1.0
PM_TWAP_STEP_SIZE = 0.01
DECIMAL_ZERO = Decimal("0")
PM_PROGRESS_LABEL_KEYS = {
    "MARKET_EXECUTION": "ui.backend.text.pm_progress_label_market_execution",
    "TIMEOUT_MARKET_FALLBACK": "ui.backend.text.pm_progress_label_timeout_market_fallback",
}


def pm_normalize_activation_price_type(value: Any, default: str = PM_ACTIVATION_PRICE_TYPE_LAST) -> str:
    fallback = PM_ACTIVATION_PRICE_TYPE_MID if str(default or "").strip().upper() == PM_ACTIVATION_PRICE_TYPE_MID else PM_ACTIVATION_PRICE_TYPE_LAST
    raw = fallback if value in (None, "") else str(value).strip().upper()
    return PM_ACTIVATION_PRICE_TYPE_MID if raw == PM_ACTIVATION_PRICE_TYPE_MID else PM_ACTIVATION_PRICE_TYPE_LAST


def pm_get_activation_price_type(params: Dict[str, Any], default: str = PM_ACTIVATION_PRICE_TYPE_LAST) -> str:
    if not isinstance(params, dict):
        return pm_normalize_activation_price_type(default, default=default)
    for key in ("pmTriggerPriceType", "pm_trigger_price_type", "triggerPriceType", "trigger_price_type"):
        if key in params:
            return pm_normalize_activation_price_type(params.get(key), default=default)
    return pm_normalize_activation_price_type(default, default=default)


def pm_get_trail_activation_price_type(params: Dict[str, Any], default: str = PM_ACTIVATION_PRICE_TYPE_MID) -> str:
    if not isinstance(params, dict):
        return pm_normalize_activation_price_type(default, default=default)
    for key in (
        "pmTriggerPriceType",
        "pm_trigger_price_type",
        "triggerPriceType",
        "trigger_price_type",
        "pmPriceType",
        "pm_price_type",
        "priceType",
        "price_type",
    ):
        if key in params:
            return pm_normalize_activation_price_type(params.get(key), default=default)
    return pm_normalize_activation_price_type(default, default=default)


def pm_apply_activation_price_type(task: Dict[str, Any], params: Dict[str, Any], price_type: Any) -> str:
    normalized = pm_normalize_activation_price_type(price_type)
    nested_params = task.get("params") if isinstance(task, dict) else None
    for target in (task, params, nested_params):
        if isinstance(target, dict):
            target["pmTriggerPriceType"] = normalized
            target["pm_trigger_price_type"] = normalized
            target["triggerPriceType"] = normalized
            target["trigger_price_type"] = normalized
    if isinstance(task, dict):
        stats = task.setdefault("realtime_stats", {})
        if isinstance(stats, dict):
            stats["activation_price_type"] = normalized
            stats["trigger_price_type"] = normalized
    return normalized


@dataclass
class PredictionMarketContext:
    provider: Any
    account_id: Optional[str]
    account_label: str
    event_identifier: str
    execution_identifier: str
    selected_token_id: str
    outcome_side: str
    resolved: Any
    token_id: str
    display_label: str
    market_label_display: str
    market_group_label: str
    market_option_label: str
    outcome_label_display: str
    outcome_label_raw: str


def pm_utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def pm_touch(task: Dict[str, Any]) -> Dict[str, Any]:
    task["updated_at"] = pm_utc_now_iso()
    return task


def pm_is_hyperliquid_rate_limit_error(error: Any) -> bool:
    raw_text = str(error or "")
    normalized_text = normalize_prediction_market_submit_error(error)
    combined = f"{raw_text}\n{normalized_text}".lower()
    return "429" in combined or "too many requests" in combined


def pm_is_hyperliquid_task(task: Dict[str, Any]) -> bool:
    if not isinstance(task, dict):
        return False
    sources = [task, task.get("params") if isinstance(task.get("params"), dict) else {}]
    for source in sources:
        provider_id = pm_normalize_provider_id(source.get("provider_id") or source.get("providerId"))
        if provider_id == HL_PROVIDER_ID:
            return True
        exchange = str(source.get("exchange") or "").strip().lower()
        if exchange == HL_PROVIDER_ID:
            return True
        account = str(source.get("account_id") or source.get("account") or "").strip().lower()
        if account.startswith("hyperliquid/"):
            return True
    return False


def pm_mark_hl_rate_limit_risk(task: Dict[str, Any], error: Any = None) -> bool:
    if error is not None and not pm_is_hyperliquid_rate_limit_error(error):
        return False
    if not pm_is_hyperliquid_task(task):
        return False
    now_text = pm_utc_now_iso()
    task["hl_rate_limited"] = True
    task["hlRateLimited"] = True
    task["hl_rate_limit_at"] = now_text
    stats = task.setdefault("realtime_stats", {})
    if isinstance(stats, dict):
        stats["hl_rate_limited"] = True
        stats["hl_rate_limit_at"] = now_text
    pm_touch(task)
    return True


def pm_log_task_error(log_tag: str, error: Any, *, prefix: Optional[str] = None) -> str:
    if prefix is None:
        prefix = log_message("strategies_pm_shared.task_error_prefix")
    error_text = normalize_prediction_market_submit_error(error)
    dlog(log_tag, f"📍 {prefix}: {error_text}")
    return error_text


def pm_to_decimal(value: Any, default: str = "0") -> Decimal:
    try:
        if isinstance(value, Decimal):
            return value
        text = str(default if value in [None, ""] else value).strip()
        return Decimal(text or str(default))
    except Exception:
        return Decimal(str(default))


def pm_to_float(value: Any, default: float = 0.0) -> float:
    try:
        numeric = float(value)
    except Exception:
        return default
    return numeric if numeric == numeric else default


def _pm_first_positive_decimal(payload: Dict[str, Any], keys: Tuple[str, ...]) -> Decimal:
    for key in keys:
        raw_value = payload.get(key)
        if raw_value in (None, ""):
            continue
        numeric = pm_to_decimal(raw_value, "0")
        if numeric.is_finite() and numeric > DECIMAL_ZERO:
            return numeric
    return DECIMAL_ZERO


def _pm_first_positive_float(payload: Dict[str, Any], keys: Tuple[str, ...]) -> float:
    for key in keys:
        raw_value = payload.get(key)
        if raw_value in (None, ""):
            continue
        numeric = positive_fill_value(raw_value)
        if numeric > 0:
            return numeric
    return 0.0


def pm_extract_fill_snapshot(payload: Any) -> Tuple[Decimal, float]:
    qty_keys = (
        "totalSz",
        "total_sz",
        "size_matched",
        "sizeMatched",
        "matchedSize",
        "filled_size",
        "filledSize",
        "filled_size_from_trades",
        "filledQty",
        "filled_qty",
        "filled",
        "matched_amount",
        "matchedAmount",
    )
    avg_price_keys = ("avgPx", "avg_px", "avgPrice", "avg_price", "average")
    fill_price_keys = avg_price_keys + ("price", "px")

    def scan(node: Any, *, is_fill_payload: bool = False) -> Tuple[Decimal, float]:
        if isinstance(node, list):
            result = (DECIMAL_ZERO, 0.0)
            for item in node:
                result = merge_pm_fill(*result, *scan(item, is_fill_payload=is_fill_payload))
            return result
        if not isinstance(node, dict):
            return DECIMAL_ZERO, 0.0

        qty = max((_pm_first_positive_decimal(node, (key,)) for key in qty_keys), default=DECIMAL_ZERO)
        if is_fill_payload and qty <= 0:
            qty = _pm_first_positive_decimal(node, ("sz", "size"))
        if node.get("origSz") not in (None, "") and node.get("sz") not in (None, ""):
            qty = max(qty, extract_prediction_market_order_matched_qty(node))
        price = _pm_first_positive_float(node, fill_price_keys if is_fill_payload else avg_price_keys)
        coverage = pm_to_decimal(node.get("filled_size_from_trades"), "0")
        if "filled_size_from_trades" in node and coverage != qty:
            price = 0.0
        result = (qty, price)

        for key in ("fills", "trades"):
            rows = node.get(key)
            if not isinstance(rows, list) or result[1] > 0 or "filled_size_from_trades" in node:
                continue
            total_qty = DECIMAL_ZERO
            total_value = DECIMAL_ZERO
            complete = True
            for item in rows:
                if not isinstance(item, dict):
                    complete = False
                    continue
                row_qty, row_price = scan(item, is_fill_payload=True)
                if row_qty <= 0 or row_price <= 0:
                    complete = False
                if row_qty <= 0:
                    continue
                total_qty += row_qty
                total_value += row_qty * pm_to_decimal(row_price, "0")
            if total_qty > 0:
                row_average = float(total_value / total_qty) if complete else 0.0
                if result[0] <= 0 or total_qty == result[0]:
                    result = merge_pm_fill(*result, total_qty, row_average)

        filled_payload = node.get("filled")
        if isinstance(filled_payload, dict):
            result = merge_pm_fill(*result, *scan(filled_payload, is_fill_payload=True))

        for key in ("raw_response", "response", "data", "statuses", "result", "results"):
            if key in node:
                result = merge_pm_fill(*result, *scan(node.get(key)))
        return result

    return scan(payload)


def pm_extract_order_detail_fill_qty(order_detail: Dict[str, Any]) -> Decimal:
    filled_qty = extract_prediction_market_order_matched_qty(order_detail)
    if filled_qty > DECIMAL_ZERO:
        return filled_qty
    if isinstance(order_detail, dict) and order_detail.get("origSz") not in (None, "") and "sz" in order_detail:
        original_qty = pm_to_decimal(order_detail.get("origSz"), "0")
        remaining_qty = pm_to_decimal(order_detail.get("sz"), "0")
        if original_qty > DECIMAL_ZERO:
            derived_qty = original_qty - remaining_qty
            if derived_qty > DECIMAL_ZERO:
                return derived_qty
    filled_qty, _avg_price = pm_extract_fill_snapshot(order_detail)
    return filled_qty


def pm_extract_order_detail_avg_price(order_detail: Dict[str, Any]) -> float:
    _filled_qty, avg_price = pm_extract_fill_snapshot(order_detail)
    if avg_price > 0:
        return avg_price
    return 0.0


def pm_extract_execution_identity(payload: Any) -> str:
    return extract_execution_identity(payload)


def pm_round_shares(value: Any, step_size: Any = PM_TWAP_STEP_SIZE) -> Decimal:
    amount = pm_to_decimal(value, "0")
    step = pm_to_decimal(step_size, "0")
    if amount <= 0:
        return DECIMAL_ZERO
    if step <= 0:
        return amount
    units = (amount / step).to_integral_value(rounding=ROUND_DOWN)
    return units * step


def pm_share_step_size_for_provider(provider_id: Any) -> Decimal:
    return HYPERLIQUID_PM_STEP_SIZE if pm_normalize_provider_id(provider_id) == HL_PROVIDER_ID else Decimal(str(PM_TWAP_STEP_SIZE))


def pm_min_notional_for_provider(provider_id: Any) -> Decimal:
    return HYPERLIQUID_PM_MIN_NOTIONAL if pm_normalize_provider_id(provider_id) == HL_PROVIDER_ID else Decimal(str(PM_TWAP_MIN_NOTIONAL))


def pm_is_hyperliquid_provider(provider_id: Any) -> bool:
    return pm_normalize_provider_id(provider_id) == HL_PROVIDER_ID


def pm_format_shares(value: Any) -> str:
    return format_prediction_market_qty_text(value)


def pm_format_cents(value: Any) -> str:
    numeric = pm_to_float(value, 0.0)
    cents = numeric * 100.0
    if abs(cents - round(cents)) < 0.000001:
        return fi18n('ui.backend.text.pm_shared_pm_format_cents_001', {'p0': format(round(cents), f'g')})
    return f"{cents:.4f}".rstrip("0").rstrip(".") + fi18n('ui.backend.text.pm_shared_pm_format_cents_002')


def pm_progress_label(progress_code: Any) -> str:
    return fi18n(PM_PROGRESS_LABEL_KEYS[str(progress_code or "").strip().upper()])


def pm_normalize_provider_id(value: Any) -> str:
    normalized = str(value or "").strip().lower()
    return HL_PROVIDER_ID if normalized == HL_PROVIDER_ID else PM_PROVIDER_ID


def pm_get_provider(provider_id: str = PM_PROVIDER_ID):
    provider = get_prediction_market_provider(pm_normalize_provider_id(provider_id))
    if provider is None:
        raise ValueError(fi18n("ui.backend.text.pm_provider_not_found"))
    return provider


def pm_resolve_provider_id(params: Dict[str, Any], task: Optional[Dict[str, Any]] = None) -> str:
    for source in (params, task or {}):
        if not isinstance(source, dict):
            continue
        explicit = source.get("provider_id") or source.get("providerId")
        if explicit:
            return pm_normalize_provider_id(explicit)
        exchange = str(source.get("exchange") or "").strip().lower()
        if exchange in {PM_PROVIDER_ID, HL_PROVIDER_ID}:
            return pm_normalize_provider_id(exchange)
        account = str(source.get("account_id") or source.get("account") or "").strip().lower()
        if account.startswith("hyperliquid/"):
            return HL_PROVIDER_ID
        if account.startswith("polymarket/"):
            return PM_PROVIDER_ID
    return PM_PROVIDER_ID


def pm_get_selected_account(
    params: Dict[str, Any],
    task: Optional[Dict[str, Any]] = None,
    *,
    strip_provider_prefix: bool = True,
) -> str:
    account = ""
    if isinstance(task, dict):
        account = str(task.get("account_id") or "").strip()
    if not account:
        account = str(params.get("account") or "").strip()
    if strip_provider_prefix and account.lower().startswith(("polymarket/", "hyperliquid/")):
        account = account.split("/", 1)[1].strip()
    return account


def pm_get_event_identifier(params: Dict[str, Any]) -> str:
    return str(
        params.get("eventIdentifier")
        or params.get("event_identifier")
        or params.get("instrumentRaw")
        or params.get("instrument_raw")
        or params.get("selectedTokenId")
        or params.get("selected_token_id")
        or params.get("rawAssetId")
        or params.get("raw_asset_id")
        or ""
    ).strip()


def pm_get_selected_token_id(params: Dict[str, Any], *, provider_id: str = PM_PROVIDER_ID) -> str:
    value = str(
        params.get("selectedTokenId")
        or params.get("selected_token_id")
        or (params.get("rawAssetId") if pm_normalize_provider_id(provider_id) == HL_PROVIDER_ID else "")
        or (params.get("raw_asset_id") if pm_normalize_provider_id(provider_id) == HL_PROVIDER_ID else "")
        or ""
    ).strip()
    if not value.isdigit():
        return ""
    if pm_normalize_provider_id(provider_id) == HL_PROVIDER_ID:
        return value
    return value if len(value) >= 20 else ""


def pm_get_outcome_side(params: Dict[str, Any]) -> str:
    value = str(params.get("outcomeSide") or params.get("outcome_side") or "").strip().upper()
    if value in {"YES", "NO"}:
        return value
    return ""


def pm_get_side(params: Dict[str, Any], fallback: str = "BUY") -> str:
    value = str(params.get("side") or fallback).strip().upper()
    return "SELL" if value == "SELL" else "BUY"


def pm_select_reference_price(snapshot: Dict[str, Any], fallback: float = 0.0) -> float:
    for key in ("current_value", "reference_price", "price", "last_trade_price", "best_bid", "best_ask", "midpoint"):
        value = snapshot.get(key) if isinstance(snapshot, dict) else None
        numeric = pm_to_float(value, 0.0)
        if numeric > 0:
            return numeric
    return fallback


async def pm_fetch_reference_price(
    *,
    event_identifier: str,
    provider_id: str = PM_PROVIDER_ID,
    account: str = "",
    outcome_side: str = "",
    price_type: str = "LAST",
    scene: str = "",
    context_label: str = "",
) -> Dict[str, Any]:
    return await module_prediction_market_runtime.get_prediction_market_reference_price(
        event_identifier=event_identifier,
        provider_id=pm_normalize_provider_id(provider_id),
        account_id=account or None,
        outcome_side=outcome_side or None,
        price_type=str(price_type or "LAST").strip().upper() or "LAST",
        scene=scene,
        context_label=context_label,
    )


def pm_get_position_shares(
    event_identifier: str,
    account: str = "",
    *,
    provider_id: str = PM_PROVIDER_ID,
) -> Decimal:
    provider = pm_get_provider(provider_id)
    return provider.get_position_shares(event_identifier, account or None)


def pm_get_runtime_position_row(
    account: str,
    token_id: str,
    *,
    provider_id: str = PM_PROVIDER_ID,
) -> Optional[Dict[str, Any]]:
    provider = pm_get_provider(provider_id)
    runtime = provider.build_runtime_snapshot(account or None)
    items = runtime.get("items") if isinstance(runtime, dict) else []
    if not isinstance(items, list):
        return None
    for item in items:
        if not isinstance(item, dict):
            continue
        positions = item.get("markets", {}).get("PM", {}).get("positions", [])
        if not isinstance(positions, list):
            continue
        for row in positions:
            row_token = str(row.get("token_id") or row.get("position_key") or "").strip()
            row_raw_asset = str(row.get("raw_asset_id") or row.get("rawAssetId") or "").strip()
            if str(token_id or "").strip() in {row_token, row_raw_asset}:
                return row
    return None


def pm_position_row_shares(row: Optional[Dict[str, Any]]) -> Decimal:
    if not isinstance(row, dict):
        return DECIMAL_ZERO
    return pm_to_decimal(
        row.get("position_size")
        or row.get("shares")
        or row.get("size")
        or row.get("long")
        or "0",
        "0",
    )


def pm_position_row_avg_price(row: Optional[Dict[str, Any]]) -> float:
    if not isinstance(row, dict):
        return 0.0
    return pm_to_float(row.get("avg_price") or row.get("long_entry") or row.get("price"), 0.0)


def pm_position_row_current_price(row: Optional[Dict[str, Any]]) -> float:
    if not isinstance(row, dict):
        return 0.0
    return pm_to_float(
        row.get("current_price")
        or row.get("last_trade_price")
        or row.get("midpoint")
        or row.get("avg_price"),
        0.0,
    )


def pm_build_preview_request(
    *,
    provider_id: str = PM_PROVIDER_ID,
    account_id: Optional[str],
    event_identifier: str,
    outcome: str,
    side: str,
    amount: Any,
    execution_mode: str = "MARKET",
    order_mode: str = "BY_BASE",
    validity_type: str = "FOK",
    market_price_protection: Optional[float] = None,
) -> PredictionMarketOrderPreviewRequest:
    raw_identifier = str(event_identifier or "").strip()
    provider_id = pm_normalize_provider_id(provider_id)
    token_id = raw_identifier if raw_identifier.isdigit() and (provider_id == HL_PROVIDER_ID or len(raw_identifier) >= 20) else None
    payload: Dict[str, Any] = {
        "provider_id": provider_id,
        "account_id": account_id,
        "instrument": PredictionMarketInstrumentInput(
            raw_identifier=raw_identifier,
            token_id=token_id,
            outcome=outcome or None,
        ),
        "side": pm_get_side({"side": side}),
        "execution_mode": "MARKET" if str(execution_mode or "").strip().upper() == "MARKET" else "LIMIT",
        "validity_type": "FOK" if str(validity_type or "").strip().upper() not in {"FAK", "FOK"} else str(validity_type).strip().upper(),
        "amount": float(amount),
        "order_mode": normalize_prediction_market_order_mode(order_mode),
        "feed_mode": "SAVER",
    }
    if market_price_protection is not None:
        payload["market_price_protection"] = market_price_protection
    return PredictionMarketOrderPreviewRequest(**payload)


def pm_prepare_context(
    task_id: str,
    task: Dict[str, Any],
    params: Dict[str, Any],
    *,
    context_label: str,
    require_can_submit: bool = True,
    load_account_summary: bool = True,
    use_account_for_resolve: bool = True,
    strip_account_provider_prefix: bool = True,
) -> PredictionMarketContext:
    provider_id = pm_resolve_provider_id(params, task)
    provider = pm_get_provider(provider_id)
    account_id = pm_get_selected_account(
        params,
        task,
        strip_provider_prefix=strip_account_provider_prefix,
    ) or None
    account_summary = provider.get_account_summary(account_id) if load_account_summary else None
    if require_can_submit and account_id and account_summary is not None and not account_summary.can_submit:
        raise ValueError(fi18n("ui.backend.text.pm_selected_account_cannot_submit"))

    event_identifier = pm_get_event_identifier(params)
    selected_token_id = pm_get_selected_token_id(params, provider_id=provider_id)
    execution_identifier = selected_token_id or event_identifier
    if not execution_identifier:
        raise ValueError(fi18n("ui.backend.text.pm_event_identifier_required"))

    outcome_side = pm_get_outcome_side(params)
    resolved = provider.resolve_instrument_identifier(
        execution_identifier,
        account_id if use_account_for_resolve else None,
        outcome=outcome_side,
    )
    token_id = str(resolved.token_id or "").strip()
    if not token_id:
        raise ValueError(fi18n("ui.backend.text.pm_specific_market_required"))

    resolved_outcome = pm_get_outcome_side({"outcomeSide": resolved.selected_outcome}) or outcome_side
    display_label = str(resolved.label or event_identifier or token_id).strip()
    market_label = str(resolved.market_label_display or "").strip()
    market_group_label = str(getattr(resolved, "market_group_label", "") or "").strip()
    market_option_label = str(getattr(resolved, "market_option_label", "") or "").strip()
    outcome_label = str(resolved.outcome_label_display or "").strip()
    outcome_raw = str(resolved.outcome_label_raw or "").strip()

    task["provider_id"] = getattr(provider, "provider_id", provider_id)
    task["provider_label"] = getattr(provider, "display_name", "Polymarket")
    task["exchange"] = getattr(provider, "provider_id", provider_id)
    task["account_id"] = account_id
    task["title"] = display_label
    task["instrument_label"] = display_label
    task["token_id"] = token_id
    task["selectedTokenId"] = token_id
    task["selected_token_id"] = token_id
    if provider_id == HL_PROVIDER_ID:
        task["rawAssetId"] = token_id
        task["raw_asset_id"] = token_id
    task["eventIdentifier"] = event_identifier or token_id
    task["event_identifier"] = task["eventIdentifier"]
    task["outcomeSide"] = resolved_outcome
    task["outcome_side"] = resolved_outcome
    task["market_label_display"] = market_label
    task["market_group_label"] = market_group_label
    task["market_option_label"] = market_option_label
    task["market_alias_label"] = market_option_label or market_label
    task["outcome_label_display"] = outcome_label
    task["outcome_label_raw"] = outcome_raw
    task["marketType"] = PM_MARKET_TYPE
    task["market_type"] = PM_MARKET_TYPE
    task["fs"] = "-"
    task["error"] = ""
    pm_touch(task)

    return PredictionMarketContext(
        provider=provider,
        account_id=account_id,
        account_label=getattr(account_summary, "label", "") if account_summary is not None else (account_id or ""),
        event_identifier=event_identifier or token_id,
        execution_identifier=token_id,
        selected_token_id=token_id,
        outcome_side=resolved_outcome,
        resolved=resolved,
        token_id=token_id,
        display_label=display_label,
        market_label_display=market_label,
        market_group_label=market_group_label,
        market_option_label=market_option_label,
        outcome_label_display=outcome_label,
        outcome_label_raw=outcome_raw,
    )


async def pm_prepare_market_rules(task_id, task, params):
    provider_id = pm_resolve_provider_id(params, task)
    provider = pm_get_provider(provider_id)
    account_id = pm_get_selected_account(params, task) or None
    identifier = pm_get_selected_token_id(params, provider_id=provider_id) or pm_get_event_identifier(params)
    if not identifier:
        raise ValueError(fi18n("ui.backend.text.pm_event_identifier_required"))
    resolved = await asyncio.to_thread(
        provider.resolve_instrument_identifier, identifier, account_id, outcome=pm_get_outcome_side(params),
    )
    token_id = str(resolved.token_id or "").strip()
    if not token_id:
        raise ValueError(fi18n("ui.backend.text.pm_specific_market_required"))
    rules = await get_task_prediction_market_rules(provider, token_id, account_id)
    rules["step_size"] = float(pm_share_step_size_for_provider(provider_id))
    rules["min_notional"] = float(pm_min_notional_for_provider(provider_id))
    task["market_rules"] = rules


async def pm_subscribe_task_price(
    task_id: str,
    task: Dict[str, Any],
    ctx: PredictionMarketContext,
    *,
    intent: str = "SAVER",
    price_type: str = "LAST",
    event_identifier: str = "",
    account_name: str = "",
):
    await prediction_market_feed.subscribe(
        ctx.provider.provider_id,
        ctx.token_id,
        task_id=task_id,
        intent=str(intent or "SAVER").strip().upper() or "SAVER",
        display_symbol=ctx.market_label_display or ctx.display_label or ctx.token_id,
        price_type=str(price_type or "LAST").strip().upper() or "LAST",
        account_id=ctx.account_id or "",
        account_name=account_name or ctx.account_label or ctx.account_id or "",
        event_identifier=event_identifier or ctx.event_identifier,
        market_identifier=str(getattr(ctx.resolved, "market_slug", "") or "").strip(),
        raw_asset_id=ctx.token_id if ctx.provider.provider_id == HL_PROVIDER_ID else "",
        market_group_label=ctx.market_group_label,
        market_option_label=ctx.market_option_label,
        outcome=ctx.outcome_side,
        outcome_label_display=ctx.outcome_label_display,
        outcome_label_raw=ctx.outcome_label_raw,
    )
    task["fs"] = await prediction_market_feed.resolve_task_actual_source(task_id)
    pm_touch(task)


async def pm_unsubscribe_task_price(
    task_id: str,
    ctx: PredictionMarketContext,
    *,
    price_type: Optional[str] = None,
):
    if not ctx.token_id:
        return
    await prediction_market_feed.unsubscribe(
        ctx.provider.provider_id,
        ctx.token_id,
        task_id=task_id,
        price_type=price_type,
    )


async def pm_subscribe_limit_chase_reference_prices(
    task_id: str,
    task: Dict[str, Any],
    ctx: PredictionMarketContext,
    *,
    intent: str = "SAVER",
):
    for price_type in ("LAST", "BEST_BID", "BEST_ASK"):
        await pm_subscribe_task_price(task_id, task, ctx, intent=intent, price_type=price_type)


async def pm_unsubscribe_limit_chase_reference_prices(task_id: str, ctx: PredictionMarketContext):
    for price_type in ("LAST", "BEST_BID", "BEST_ASK"):
        await pm_unsubscribe_task_price(task_id, ctx, price_type=price_type)


def _pm_merge_reference_snapshot(stats: Dict[str, Any], snapshot: Dict[str, Any], price_type: str) -> None:
    if not isinstance(snapshot, dict):
        return
    normalized_price_type = str(price_type or "").strip().upper()
    current_value = snapshot.get("current_value")
    if normalized_price_type == "BEST_BID" and pm_to_float(stats.get("best_bid"), 0.0) <= 0:
        stats["best_bid"] = snapshot.get("best_bid", current_value)
    if normalized_price_type == "BEST_ASK" and pm_to_float(stats.get("best_ask"), 0.0) <= 0:
        stats["best_ask"] = snapshot.get("best_ask", current_value)
    for key in ("best_bid", "best_ask", "midpoint", "last_trade_price", "tick_size", "min_order_size"):
        value = snapshot.get(key)
        if value is not None:
            stats[key] = value
    if stats.get("midpoint") is None and stats.get("best_bid") is not None and stats.get("best_ask") is not None:
        bid = pm_to_float(stats.get("best_bid"), 0.0)
        ask = pm_to_float(stats.get("best_ask"), 0.0)
        stats["midpoint"] = (bid + ask) / 2.0 if bid > 0 and ask > 0 else None


async def pm_get_limit_chase_reference_snapshot(ctx: PredictionMarketContext, *, wait_seconds: float = 0.0) -> Dict[str, Any]:
    deadline = asyncio.get_running_loop().time() + max(0.0, float(wait_seconds or 0.0))
    while True:
        stats: Dict[str, Any] = {}
        snapshots = await asyncio.gather(
            prediction_market_feed.get_stream_snapshot(ctx.provider.provider_id, ctx.token_id, "BEST_BID"),
            prediction_market_feed.get_stream_snapshot(ctx.provider.provider_id, ctx.token_id, "BEST_ASK"),
            prediction_market_feed.get_stream_snapshot(ctx.provider.provider_id, ctx.token_id, "LAST"),
            return_exceptions=True,
        )
        for price_type, snapshot in zip(("BEST_BID", "BEST_ASK", "LAST"), snapshots):
            if isinstance(snapshot, Exception):
                continue
            _pm_merge_reference_snapshot(stats, snapshot if isinstance(snapshot, dict) else {}, price_type)
        if pm_to_float(stats.get("best_bid"), 0.0) > 0 or pm_to_float(stats.get("best_ask"), 0.0) > 0:
            return stats
        if asyncio.get_running_loop().time() >= deadline:
            return stats
        await asyncio.sleep(0.2)


async def pm_get_stream_or_reference_price(
    task_id: str,
    task: Dict[str, Any],
    ctx: PredictionMarketContext,
    *,
    scene: str,
    context_label: str,
    price_type: str = "LAST",
    fallback: float = 0.0,
) -> float:
    price_type_text = str(price_type or "LAST").strip().upper() or "LAST"
    snapshot = await prediction_market_feed.get_stream_snapshot(
        ctx.provider.provider_id,
        ctx.token_id,
        price_type_text,
    )
    price = pm_select_reference_price(snapshot, fallback)
    if price <= 0:
        payload = await pm_fetch_reference_price(
            event_identifier=ctx.token_id,
            provider_id=ctx.provider.provider_id,
            account=ctx.account_id or "",
            outcome_side=ctx.outcome_side,
            price_type=price_type_text,
            scene=scene,
            context_label=context_label,
        )
        snapshot = payload
        price = pm_select_reference_price(payload, fallback)
    stats = task.setdefault("realtime_stats", {})
    stats.update(
        {
            "current": price,
            "current_price": price,
            "last_trade_price": snapshot.get("last_trade_price", stats.get("last_trade_price")) if isinstance(snapshot, dict) else stats.get("last_trade_price"),
            "best_bid": snapshot.get("best_bid", stats.get("best_bid")) if isinstance(snapshot, dict) else stats.get("best_bid"),
            "best_ask": snapshot.get("best_ask", stats.get("best_ask")) if isinstance(snapshot, dict) else stats.get("best_ask"),
            "midpoint": snapshot.get("midpoint", stats.get("midpoint")) if isinstance(snapshot, dict) else stats.get("midpoint"),
            "price_type": snapshot.get("price_type", price_type_text) if isinstance(snapshot, dict) else price_type_text,
        }
    )
    task["fs"] = await prediction_market_feed.resolve_task_actual_source(task_id)
    pm_touch(task)
    return price


def _pm_preview_target_qty(preview: Any) -> Decimal:
    target_qty = pm_to_decimal(getattr(preview, "target_shares", None), "0")
    if target_qty <= DECIMAL_ZERO:
        target_qty = pm_to_decimal(getattr(preview, "estimated_shares", None), "0")
    return target_qty


def _pm_preview_target_notional(preview: Any, target_qty: Decimal) -> Decimal:
    target_notional = pm_to_decimal(getattr(preview, "target_notional", None), "0")
    if target_notional > DECIMAL_ZERO:
        return target_notional
    effective_price = pm_to_decimal(getattr(preview, "effective_price", None), "0")
    return target_qty * effective_price if effective_price > DECIMAL_ZERO else DECIMAL_ZERO


def _pm_hl_preview_reference_price(preview: Any) -> Decimal:
    execution_mode = str(getattr(preview, "execution_mode", "") or "").strip().upper()
    attrs = (
        ("effective_price", "limit_price", "market_price_protection")
        if execution_mode == "MARKET"
        else ("limit_price", "effective_price", "market_price_protection")
    )
    for attr in attrs:
        value = pm_to_decimal(getattr(preview, attr, None), "0")
        if value > DECIMAL_ZERO:
            return value
    return DECIMAL_ZERO


async def pm_apply_preview_target_rules(
    ctx: PredictionMarketContext,
    preview: Any,
    *,
    side: str,
    amount: Any,
    order_mode: str,
    log_tag: str = "",
    actual_position_qty: Any = None,
    fetch_position_for_sell: bool = False,
) -> Tuple[Any, Decimal, Decimal, Dict[str, Any]]:
    side_norm = pm_get_side({"side": side})
    order_mode_norm = normalize_prediction_market_order_mode(order_mode)
    target_qty = _pm_preview_target_qty(preview)
    actual_position_dec: Optional[Decimal] = None

    if side_norm == "SELL" and (fetch_position_for_sell or actual_position_qty is not None):
        if actual_position_qty is None:
            try:
                actual_position_qty = await asyncio.to_thread(
                    ctx.provider.get_position_shares,
                    ctx.token_id,
                    ctx.account_id,
                )
            except Exception as exc:
                raise ValueError(
                    fi18n(
                        "ui.backend.text.pm_pre_submit_position_check_failed",
                        {"p0": normalize_prediction_market_submit_error(exc)},
                    )
                ) from exc

        actual_position_dec = pm_to_decimal(actual_position_qty, "0")
        preview, target_qty, position_cap_log = cap_prediction_market_sell_preview_to_position(
            preview,
            actual_position_dec,
        )
        if position_cap_log and log_tag:
            dlog(log_tag, position_cap_log)
        if target_qty <= DECIMAL_ZERO:
            raise ValueError(fi18n("ui.backend.text.pm_current_position_zero_cannot_sell"))

    if not pm_is_hyperliquid_provider(ctx.provider.provider_id):
        return preview, target_qty, _pm_preview_target_notional(preview, target_qty), {}

    reference_price = _pm_hl_preview_reference_price(preview)
    plan = build_hyperliquid_prediction_market_target_plan(
        amount=amount,
        order_mode=order_mode_norm,
        reference_price=reference_price,
        side=side_norm,
        actual_position_qty=actual_position_dec if side_norm == "SELL" else None,
    )
    plan_target_qty = pm_to_decimal(plan.get("target_shares"), "0")
    if plan_target_qty <= DECIMAL_ZERO:
        if side_norm == "SELL":
            raise ValueError(fi18n("ui.backend.text.pm_current_position_zero_cannot_sell"))
        raise ValueError(fi18n("ui.backend.text.pm_target_shares_zero_after_tick"))

    if plan.get("min_notional_required") and not plan.get("min_notional_ok"):
        raise ValueError(
            fi18n(
                "ui.backend.text.pm_single_notional_below_min",
                {
                    "p0": format_prediction_market_qty_text(plan.get("target_notional")),
                    "p1": format_prediction_market_qty_text(HYPERLIQUID_PM_MIN_NOTIONAL),
                },
            )
        )

    if plan_target_qty != target_qty and log_tag:
        dlog(
            log_tag,
            (
                log_message(
                    'strategies_pm_shared.pm_apply_preview_target_rules_01',
                    f"{format_prediction_market_qty_text(target_qty)}",
                    f"{format_prediction_market_qty_text(plan_target_qty)}",
                    f"{format_prediction_market_qty_text(HYPERLIQUID_PM_STEP_SIZE)}",
                    f"{'--' if not plan.get('min_notional_required') else format_prediction_market_qty_text(HYPERLIQUID_PM_MIN_NOTIONAL)}",
                )
            ),
        )

    preview = apply_prediction_market_target_plan_to_preview(preview, plan)
    return preview, plan_target_qty, pm_to_decimal(plan.get("target_notional"), "0"), plan


async def pm_preview_market_order(
    ctx: PredictionMarketContext,
    *,
    side: str,
    shares: Any,
    order_mode: str = "BY_BASE",
    validity_type: str = "FOK",
    market_price_protection: Optional[float] = None,
):
    request = pm_build_preview_request(
        provider_id=ctx.provider.provider_id,
        account_id=ctx.account_id,
        event_identifier=ctx.token_id,
        outcome=ctx.outcome_side,
        side=side,
        amount=float(shares),
        execution_mode="MARKET",
        order_mode=order_mode,
        validity_type=validity_type,
        market_price_protection=market_price_protection,
    )
    preview = await asyncio.to_thread(ctx.provider.preview_order, request)
    return request, preview


async def pm_execute_market_order(
    task_id: str,
    task: Dict[str, Any],
    ctx: PredictionMarketContext,
    *,
    side: str,
    shares: Any,
    log_tag: str,
    order_mode: str = "BY_BASE",
    validity_type: str = "FOK",
    market_price_protection: Optional[float] = None,
    progress_prefix: str = "MARKET_EXECUTION",
    min_notional: Any = None,
) -> Dict[str, Any]:
    normalized_order_mode = normalize_prediction_market_order_mode(order_mode)
    requested_amount = pm_to_decimal(shares, "0")
    if requested_amount <= DECIMAL_ZERO:
        raise ValueError(fi18n("ui.backend.text.pm_order_amount_shares_must_be_positive"))

    request, preview = await pm_preview_market_order(
        ctx,
        side=side,
        shares=requested_amount,
        order_mode=normalized_order_mode,
        validity_type=validity_type,
        market_price_protection=market_price_protection,
    )
    side_norm = pm_get_side({"side": side})
    preview, target_qty, target_notional_dec, target_rule_plan = await pm_apply_preview_target_rules(
        ctx,
        preview,
        side=side_norm,
        amount=requested_amount,
        order_mode=normalized_order_mode,
        log_tag=log_tag,
        fetch_position_for_sell=side_norm == "SELL",
    )
    effective_price_dec = pm_to_decimal(getattr(preview, "effective_price", None), "0")
    preview_mpp_dec = pm_to_decimal(getattr(preview, "market_price_protection", None), "0")
    min_notional_dec = pm_to_decimal(min_notional, "0")
    if log_tag:
        dlog(
            log_tag,
            (
                log_message(
                    'strategies_pm_shared.pm_execute_market_order_02',
                    f"{ctx.account_label or ctx.account_id or '--'}",
                    f"{ctx.token_id or '--'}",
                    f"{side}",
                    f"{normalized_order_mode}",
                    f"{pm_format_shares(target_qty)}",
                    f"{format_prediction_market_qty_text(target_notional_dec)}",
                    f"{pm_format_cents(effective_price_dec)}",
                    f"{pm_format_cents(preview_mpp_dec) if preview_mpp_dec > DECIMAL_ZERO else '--'}",
                )
            ),
        )
    if (
        not pm_is_hyperliquid_provider(ctx.provider.provider_id)
        and side_norm == "BUY"
        and min_notional_dec > DECIMAL_ZERO
        and target_notional_dec < min_notional_dec
    ):
        raise ValueError(
            fi18n(
                "ui.backend.text.pm_single_notional_below_min",
                {
                    "p0": format_prediction_market_qty_text(target_notional_dec),
                    "p1": format_prediction_market_qty_text(min_notional_dec),
                },
            )
        )

    stats = task.setdefault("realtime_stats", {})
    stats.update(
        {
            "target_qty": float(target_qty),
            "target_shares": float(target_qty),
            "target_notional": float(target_notional_dec),
            "estimated_shares": float(getattr(preview, "estimated_shares", 0) or 0),
            "effective_price": float(getattr(preview, "effective_price", 0) or 0),
            "market_price_protection": float(getattr(preview, "market_price_protection", 0) or 0),
            "min_notional_required": bool(target_rule_plan.get("min_notional_required", bool(min_notional_dec > 0))),
            "is_sell_all": bool(target_rule_plan.get("is_sell_all", False)),
            "filled_qty": float(stats.get("filled_qty") or 0),
            "fill_state": stats.get("fill_state") or "NONE",
        }
    )
    task["warnings"] = list(getattr(preview, "warnings", []) or [])
    task["orderMode"] = normalized_order_mode
    task["order_mode"] = normalized_order_mode
    task["executionMode"] = "MARKET"
    task["execution_mode"] = "MARKET"
    task["validityType"] = str(validity_type or "FOK").strip().upper()
    task["validity_type"] = task["validityType"]
    task["marketPriceProtection"] = preview.market_price_protection
    task["market_price_protection"] = preview.market_price_protection
    task["target_shares"] = float(target_qty)
    task["estimated_shares"] = float(getattr(preview, "estimated_shares", 0) or 0)
    task["target_notional"] = float(target_notional_dec)
    task["effective_price"] = float(getattr(preview, "effective_price", 0) or 0)
    task["progress"] = fi18n("ui.backend.text.pm_progress_running", {"p0": pm_progress_label(progress_prefix)})
    pm_touch(task)

    try:
        response = await submit_prepared_order(asyncio.to_thread, ctx.provider.submit_order, request, preview, log_tag)
    except FillEvidenceError:
        raise
    except Exception as exc:
        pm_mark_hl_rate_limit_risk(task, exc)
        raise ValueError(normalize_prediction_market_submit_error(exc)) from exc

    provider_order_id = response.get("provider_order_id") if isinstance(response, dict) else None
    filled_qty, response_avg_price = pm_extract_fill_snapshot(response)
    avg_price = response_avg_price
    raw_response = response.get("raw_response") if isinstance(response, dict) else None
    raw_response = raw_response if isinstance(raw_response, dict) else {}
    response_status = str(response.get("status") or raw_response.get("status") or "").upper() if isinstance(response, dict) else ""
    def normalize_market_status(raw):
        if ctx.provider.provider_id == "hyperliquid":
            if raw.lower() in HYPERLIQUID_CANCEL:
                return "CANCELLED"
            if raw.lower() in HYPERLIQUID_REJECT:
                return "FAILED"
        return {"INVALID": "FAILED", "MATCHED": "FILLED"}.get(raw, market_order_status({"status": raw}))

    execution_identity = pm_extract_execution_identity(response)
    status = normalize_market_status(response_status)
    terminal_zero = (status in {"CANCELLED", "FAILED"}
                     and (explicit_zero_fill(response) or explicit_zero_fill(raw_response)))
    if provider_order_id and hasattr(ctx.provider, "get_order_details"):
        try:
            order_detail = await asyncio.to_thread(
                ctx.provider.get_order_details,
                provider_order_id,
                ctx.account_id,
            )
        except Exception:
            order_detail = {}
        if isinstance(order_detail, dict):
            detail_status = str(order_detail.get("status") or "").upper()
            checked_status = normalize_market_status(detail_status)
            detail_terminal = checked_status in {"FILLED", "CANCELLED", "FAILED"}
            detail_filled_qty = pm_extract_order_detail_fill_qty(order_detail)
            detail_avg_price = pm_extract_order_detail_avg_price(order_detail)
            if detail_terminal and detail_filled_qty >= filled_qty:
                status = checked_status
                terminal_zero = checked_status in {"CANCELLED", "FAILED"} and (
                    explicit_zero_fill(order_detail) or explicit_zero_fill(order_detail.get("order"))
                )
            elif detail_status and status not in {"FILLED", "CANCELLED", "FAILED"}:
                status = "UNKNOWN" if detail_terminal else checked_status
            filled_qty, avg_price = merge_pm_fill(filled_qty, avg_price, detail_filled_qty, detail_avg_price)
            detail_execution_identity = pm_extract_execution_identity(order_detail)
            if detail_execution_identity:
                execution_identity = detail_execution_identity
    task["provider_order_id"] = provider_order_id
    if not provider_order_id and not (filled_qty > 0 or terminal_zero):
        raise unknown_order()
    resolve_terminal_fill(provider_order_id, status, filled_qty, avg_price, zero_confirmed=terminal_zero)
    stats.update(filled_qty=float(filled_qty), filled_price=avg_price, avg_price=avg_price)
    fill_ratio = filled_qty / target_qty if target_qty > DECIMAL_ZERO else DECIMAL_ZERO
    fill_state = (
        "FULL"
        if fill_ratio >= PM_TASK_COMPLETION_RATIO
        else "PARTIAL"
        if filled_qty > DECIMAL_ZERO
        else "NONE"
    )
    if log_tag:
        dlog(
            log_tag,
            (
                log_message(
                    'strategies_pm_shared.pm_execute_market_order_01',
                    f"{provider_order_id or '--'}",
                    f"{pm_format_shares(target_qty)}",
                    f"{pm_format_shares(filled_qty)}",
                    f"{fill_ratio * Decimal('100'):.4f}",
                )
            ),
        )
    completion_note = build_prediction_market_completion_note(
        side=side,
        execution_mode="MARKET",
        order_mode=normalized_order_mode,
        filled_qty=filled_qty,
        target_qty=target_qty,
    )
    dlog(
        log_tag,
        build_prediction_market_completion_log_message(
            filled_qty,
            target_qty,
            fill_state,
            unit=log_message('strategies_pm_shared.pm_execute_market_order_03'),
            terminal_status="COMPLETED" if fill_state == "FULL" else "PARTIAL" if filled_qty > DECIMAL_ZERO else "FAILED",
            note=completion_note,
        ),
    )

    stats.update(
        {
            "filled_qty": float(filled_qty),
            "filled_price": avg_price,
            "avg_price": avg_price,
            "last_filled_qty": float(filled_qty),
            "last_filled_price": avg_price,
            "execution_identity": execution_identity,
            "last_execution_identity": execution_identity,
            "fill_state": fill_state,
            "fill_ratio": float(fill_ratio),
        }
    )
    task["provider_order_id"] = provider_order_id
    task["response_excerpt"] = response.get("response_excerpt") if isinstance(response, dict) else None
    task["progress"] = (
        fi18n(
            "ui.backend.text.pm_progress_completed_shares",
            {"p0": pm_progress_label(progress_prefix), "p1": pm_format_shares(filled_qty)},
        )
        if filled_qty > DECIMAL_ZERO
        else fi18n("ui.backend.text.not_filled")
    )
    pm_touch(task)

    return {
        "filled_qty": filled_qty,
        "avg_price": avg_price,
        "target_qty": target_qty,
        "fill_state": fill_state,
        "execution_identity": execution_identity,
        "response": response,
    }


def pm_mark_task_failed(
    task: Dict[str, Any],
    error: Any,
    *,
    progress: str = "",
    log_tag: str = "",
) -> None:
    task["status"] = "FAILED"
    task["error"] = normalize_prediction_market_submit_error(error)
    pm_mark_hl_rate_limit_risk(task, error)
    task["progress"] = progress or fi18n("ui.backend.text.execution_failed")
    task["end_time"] = pm_utc_now_iso()
    if log_tag:
        dlog(log_tag, f"📍 {progress or log_message('strategies_pm_shared.pm_mark_task_failed_01')}: {task['error']}")
    pm_touch(task)


def pm_mark_task_completed(task: Dict[str, Any], *, progress: str = "") -> None:
    if str(task.get("status") or "").upper() not in {"FAILED", "PARTIAL", "CANCELLED"}:
        task["status"] = "COMPLETED"
    task["progress"] = progress or fi18n("ui.backend.text.completed")
    task["end_time"] = pm_utc_now_iso()
    pm_touch(task)
