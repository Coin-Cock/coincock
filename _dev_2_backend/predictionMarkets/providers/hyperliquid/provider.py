from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_DOWN
from typing import Any, Dict, List, Optional, Tuple

import requests

from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules import module_api_accounts
from main_modules.runtime_scene import SCENE_MANUAL_REFRESH, normalize_runtime_scene
from methods.method_prediction_market_target import (
    HYPERLIQUID_PM_MIN_NOTIONAL,
    build_hyperliquid_prediction_market_target_plan,
    build_prediction_market_target_plan,
    format_prediction_market_qty_text,
    normalize_prediction_market_order_mode,
    normalize_prediction_market_submit_error,
)
from predictionMarkets.models import (
    PredictionMarketMarketSnapshot,
    PredictionMarketOrderPreviewRequest,
    PredictionMarketOrderPreviewResponse,
    PredictionMarketParsedTokenListResponse,
    PredictionMarketParsedTokenRow,
    PredictionMarketProviderAccountSummary,
    PredictionMarketProviderSummary,
    PredictionMarketResolvedInstrument,
)
from predictionMarkets.providers.base import PredictionMarketProviderBase
from predictionMarkets.providers.hyperliquid.hyperliquid_outcome_meta import (
    HYPERLIQUID_INFO_URLS,
    fetch_hyperliquid_outcome_meta,
)
from predictionMarkets.providers.hyperliquid.outcome_utils import (
    RAW_OUTCOME_ASSET_OFFSET,
    build_outcome_rows,
    normalize_outcome_side,
    normalize_text,
    parse_identifier_input,
    slug_tokens,
)


DECIMAL_ZERO = Decimal("0")
HL_PM_PRICE_TICK = Decimal("0.00001")
HL_PM_MIN_ORDER_SIZE = Decimal("1")
HL_PM_TIMEOUT_SECONDS = 10.0
HYPERLIQUID_WS_URLS = {
    "mainnet": "wss://api.hyperliquid.xyz/ws",
    "testnet": "wss://api.hyperliquid-testnet.xyz/ws",
}


def _decimal_from_value(value: object, field_name: str) -> Decimal:
    try:
        decimal_value = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(fi18n("ui.backend.text.pm_field_not_valid_number", {"p0": field_name})) from exc
    if not decimal_value.is_finite():
        raise ValueError(fi18n("ui.backend.text.pm_field_not_valid_number", {"p0": field_name}))
    return decimal_value


def _decimal_to_float(value: Optional[Decimal]) -> Optional[float]:
    return float(value) if value is not None else None


def _decimal_to_plain_text(value: Decimal) -> str:
    text = format(value.normalize(), "f")
    return "0" if text in {"", "-0"} else text


def _coerce_float(value: object) -> Optional[float]:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if numeric != numeric or numeric in (float("inf"), float("-inf")):
        return None
    return numeric


def _decimal_to_wire_float(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.00000001"), rounding=ROUND_DOWN))


def _extract_action_error(payload: object) -> str:
    if isinstance(payload, dict):
        if payload.get("error"):
            return str(payload.get("error"))
        response = payload.get("response")
        if isinstance(response, dict):
            data = response.get("data")
            if isinstance(data, dict):
                statuses = data.get("statuses")
                if isinstance(statuses, list):
                    for status in statuses:
                        if isinstance(status, dict) and status.get("error"):
                            return str(status.get("error"))
    return ""


class HyperliquidPredictionMarketProvider(PredictionMarketProviderBase):
    provider_id = "hyperliquid"
    display_name = "Hyperliquid"

    def _normalize_account_id(self, account_id: Optional[str]) -> str:
        normalized = str(account_id or "").strip()
        if normalized.lower().startswith("hyperliquid/"):
            normalized = normalized.split("/", 1)[1].strip()
        return normalized.replace("#pm", "").strip()

    def _get_accounts(self) -> Dict[str, dict]:
        accounts = module_api_accounts.get_managed_api_keys_snapshot().get("hyperliquid", {})
        return accounts if isinstance(accounts, dict) else {}

    def _resolve_environment(self, account_id: Optional[str] = None, raw_environment: str = "") -> str:
        explicit = str(raw_environment or "").strip().lower()
        if explicit in {"mainnet", "testnet"}:
            return explicit
        account = self._get_accounts().get(self._normalize_account_id(account_id)) or {}
        return "testnet" if bool(account.get("local_account_is_demo")) else "mainnet"

    def _info_url(self, environment: str) -> str:
        normalized = self._resolve_environment(raw_environment=environment)
        return HYPERLIQUID_INFO_URLS[normalized]

    def _post_info(self, environment: str, payload: dict) -> object:
        response = requests.post(
            self._info_url(environment),
            json=payload,
            timeout=HL_PM_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        return response.json()

    def _normalize_ws_environment_from_key(self, connection_key: Optional[str] = None) -> str:
        text = str(connection_key or "").strip().lower()
        if ":" in text:
            text = text.split(":", 1)[1]
        return text if text in HYPERLIQUID_WS_URLS else "mainnet"

    def _raw_asset_id_from_trade_coin(self, coin: object) -> str:
        text = str(coin or "").strip()
        if not text.startswith("#"):
            return ""
        try:
            encoding = int(text[1:])
        except Exception:
            return ""
        if encoding < 0:
            return ""
        return str(RAW_OUTCOME_ASSET_OFFSET + encoding)

    def _trade_coin_from_raw_asset_id(self, raw_asset_id: object) -> str:
        text = str(raw_asset_id or "").strip()
        if text.startswith("#"):
            return text
        try:
            numeric = int(text)
        except Exception:
            return ""
        encoding = numeric - RAW_OUTCOME_ASSET_OFFSET
        if encoding < 0:
            return ""
        return f"#{encoding}"

    def _exchange_asset_id_from_cancel_token(self, token_id: object) -> Optional[int]:
        text = str(token_id or "").strip()
        if not text:
            return None
        if text.startswith(("#", "+")):
            try:
                encoding = int(text[1:].strip())
            except Exception:
                return None
            return RAW_OUTCOME_ASSET_OFFSET + encoding if encoding >= 0 else None
        try:
            asset_id = int(text)
        except Exception:
            return None
        return asset_id if asset_id >= RAW_OUTCOME_ASSET_OFFSET else None

    def _normalize_ws_price_source(self, price_type: object) -> str:
        return "TRADES" if str(price_type or "").strip().upper() == "LAST" else "BBO"

    def _parse_ws_asset_id(self, asset_id: object) -> dict:
        parts = str(asset_id or "").strip().split("|")
        if len(parts) != 4:
            return {"environment": "mainnet", "raw_asset_id": "", "source": "", "trade_coin": ""}
        environment = parts[0] if parts[0] in HYPERLIQUID_WS_URLS else "mainnet"
        return {
            "environment": environment,
            "raw_asset_id": parts[1],
            "source": parts[2],
            "trade_coin": parts[3],
        }

    def _rows(self, account_id: Optional[str] = None, environment: str = "") -> List[Dict[str, Any]]:
        resolved_environment = self._resolve_environment(account_id, environment)
        payload = fetch_hyperliquid_outcome_meta(resolved_environment)
        return build_outcome_rows(payload, resolved_environment)

    def _row_by_raw_asset_id(self, raw_asset_id: str, account_id: Optional[str] = None, environment: str = "") -> Optional[dict]:
        normalized = str(raw_asset_id or "").strip()
        if not normalized:
            return None
        for row in self._rows(account_id, environment):
            if str(row.get("raw_asset_id") or row.get("token_id") or "").strip() == normalized:
                return row
        return None

    def _row_by_hl_order_identifier(self, identifier: str, account_id: Optional[str] = None, environment: str = "") -> Optional[dict]:
        normalized = str(identifier or "").strip()
        if not normalized:
            return None
        for row in self._rows(account_id, environment):
            for key in (
                row.get("raw_asset_id"),
                row.get("token_id"),
                row.get("asset_id"),
                row.get("trade_coin"),
                row.get("balance_coin"),
                row.get("encoding"),
                f"#{row.get('encoding')}",
                f"+{row.get('encoding')}",
            ):
                if str(key or "").strip() == normalized:
                    return row
        return None

    def resolve_raw_asset_order_params(
        self,
        raw_asset_id: str,
        account_id: Optional[str] = None,
        environment: str = "",
    ) -> Dict[str, Any]:
        row = self._row_by_hl_order_identifier(raw_asset_id, account_id, environment)
        if row is None:
            raise ValueError(fi18n("ui.backend.text.pm_token_id_invalid"))
        asset_id_text = str(row.get("asset_id") or row.get("raw_asset_id") or row.get("token_id") or "").strip()
        try:
            exchange_asset_id = int(asset_id_text)
        except Exception as exc:
            raise ValueError(fi18n("ui.backend.text.pm_token_id_invalid")) from exc
        return {
            "row": row,
            "raw_asset_id": str(row.get("raw_asset_id") or row.get("token_id") or asset_id_text).strip(),
            "exchange_asset_id": exchange_asset_id,
            "trade_coin": str(row.get("trade_coin") or "").strip(),
            "balance_coin": str(row.get("balance_coin") or "").strip(),
            "environment": str(row.get("environment") or self._resolve_environment(account_id, environment)),
            "outcome": "NO" if normalize_outcome_side(row) == "no" else "YES",
        }

    def _rows_for_unit(self, row: dict, account_id: Optional[str] = None) -> List[dict]:
        unit_key = str(row.get("_hl_unit_key") or "").strip()
        if not unit_key:
            return [row]
        return [item for item in self._rows(account_id, row.get("environment")) if item.get("_hl_unit_key") == unit_key]

    def _resolve_submit_account(self, account_id: Optional[str]) -> Tuple[str, dict]:
        accounts = self._get_accounts()
        normalized = self._normalize_account_id(account_id)
        if normalized:
            account = accounts.get(normalized)
            if not isinstance(account, dict):
                raise ValueError(fi18n("ui.backend.text.pm_selected_account_not_found"))
            return normalized, account
        if len(accounts) == 1:
            item = next(iter(accounts.items()))
            return item[0], item[1]
        raise ValueError(fi18n("ui.backend.text.pm_account_required"))

    def _user_address(self, account: dict) -> str:
        return str(account.get("api_key") or account.get("wallet_address") or account.get("address") or "").strip()

    def get_catalog_summary(self) -> PredictionMarketProviderSummary:
        accounts = []
        for account_id, account in self._get_accounts().items():
            if not isinstance(account, dict):
                continue
            accounts.append(
                PredictionMarketProviderAccountSummary(
                    id=account_id,
                    label=str(account.get("desc") or account_id).strip() or account_id,
                    can_submit=bool(account.get("secret_key")),
                    auth_type_label="testnet" if bool(account.get("local_account_is_demo")) else "mainnet",
                )
            )
        return PredictionMarketProviderSummary(
            id=self.provider_id,
            label=self.display_name,
            description="Hyperliquid outcome prediction markets",
            input_hint="Hyperliquid outcome RawAssetID",
            accounts=accounts,
        )

    def get_account_summary(self, account_id: Optional[str]) -> Optional[PredictionMarketProviderAccountSummary]:
        normalized = self._normalize_account_id(account_id)
        account = self._get_accounts().get(normalized)
        if not isinstance(account, dict):
            return None
        return PredictionMarketProviderAccountSummary(
            id=normalized,
            label=str(account.get("desc") or normalized).strip() or normalized,
            can_submit=bool(account.get("secret_key")),
            auth_type_label="testnet" if bool(account.get("local_account_is_demo")) else "mainnet",
        )

    def resolve_instrument_identifier(
        self,
        raw_identifier: str,
        account_id: Optional[str] = None,
        outcome: Optional[str] = None,
    ) -> PredictionMarketResolvedInstrument:
        identifier_text = str(raw_identifier or "").strip()
        parsed = parse_identifier_input(identifier_text)
        environment = parsed.get("environment") or self._resolve_environment(account_id)
        row = None
        if parsed.get("raw_asset_id"):
            row = self._row_by_raw_asset_id(parsed["raw_asset_id"], account_id, environment)
        elif parsed.get("slug"):
            tokens = set(slug_tokens(parsed["slug"]))
            candidates = self._rows(account_id, environment)
            scored = []
            for candidate in candidates:
                candidate_tokens = set(candidate.get("search_tokens") or [])
                if not candidate_tokens:
                    continue
                score = len(tokens & candidate_tokens) / max(len(tokens | candidate_tokens), 1)
                scored.append((score, candidate))
            scored.sort(key=lambda item: item[0], reverse=True)
            if scored and scored[0][0] >= 0.42:
                row = scored[0][1]
        if row is None:
            raise ValueError(fi18n("ui.backend.text.pm_event_identifier_supported_formats"))

        side = normalize_outcome_side(row).upper()
        selected_outcome = "NO" if side == "NO" else "YES"
        return PredictionMarketResolvedInstrument(
            provider_id=self.provider_id,
            label=f"{row.get('market_label_display') or row.get('raw_asset_id')} [{row.get('outcome_label_raw') or selected_outcome}]",
            token_id=str(row.get("raw_asset_id") or row.get("token_id") or ""),
            raw_asset_id=str(row.get("raw_asset_id") or row.get("token_id") or ""),
            market_ref=str(row.get("trade_coin") or ""),
            market_slug=str(row.get("market_slug") or ""),
            condition_id=str(row.get("trade_coin") or ""),
            selected_outcome=selected_outcome,
            market_label_display=str(row.get("market_label_display") or ""),
            market_group_label=str(row.get("market_group_label") or ""),
            market_option_label=str(row.get("market_option_label") or ""),
            outcome_label_display=str(row.get("outcome_label_display") or ""),
            outcome_label_raw=str(row.get("outcome_label_raw") or selected_outcome),
        )

    def parse_event_markets(
        self,
        raw_identifier: str,
        account_id: Optional[str] = None,
    ) -> PredictionMarketParsedTokenListResponse:
        resolved = self.resolve_instrument_identifier(raw_identifier, account_id)
        row = self._row_by_raw_asset_id(resolved.token_id, account_id)
        if row is None:
            raise ValueError(fi18n("ui.backend.text.pm_token_id_invalid"))
        rows = self._rows_for_unit(row, account_id)
        items = []
        for item in rows:
            items.append(
                PredictionMarketParsedTokenRow(
                    market_index=0,
                    outcome_index=int(item.get("outcome_index") or 0),
                    event_slug=str(item.get("event_slug") or ""),
                    event_title=str(item.get("event_title") or item.get("market_label_display") or ""),
                    market_slug=str(item.get("market_slug") or ""),
                    market_question=str(item.get("market_question") or item.get("market_label_display") or ""),
                    market_group_title=str(item.get("market_group_label") or ""),
                    market_label_display=str(item.get("market_label_display") or ""),
                    outcome_label_display=str(item.get("outcome_label_display") or ""),
                    outcome_label_raw=str(item.get("outcome_label_raw") or ""),
                    token_id=str(item.get("raw_asset_id") or item.get("token_id") or ""),
                    raw_asset_id=str(item.get("raw_asset_id") or item.get("token_id") or ""),
                )
            )
        return PredictionMarketParsedTokenListResponse(
            event_slug=str(row.get("event_slug") or ""),
            event_title=str(row.get("event_title") or row.get("market_label_display") or ""),
            count=len(items),
            items=items,
        )

    def _normalize_book_levels(self, raw_levels: list, *, descending: bool) -> list:
        levels = []
        for raw_level in raw_levels or []:
            if not isinstance(raw_level, dict):
                continue
            price = _coerce_float(raw_level.get("px") or raw_level.get("price"))
            size = _coerce_float(raw_level.get("sz") or raw_level.get("size"))
            if price is None or size is None or price <= 0 or size <= 0:
                continue
            levels.append({"price": str(price), "size": str(size), "n": raw_level.get("n")})
        return sorted(levels, key=lambda item: _decimal_from_value(item["price"], "price"), reverse=descending)

    def _latest_trade_price_for_row(self, row: dict) -> Optional[Decimal]:
        environment = str(row.get("environment") or "mainnet")
        trade_coin = str(row.get("trade_coin") or "").strip()
        raw_trades = self._post_info(environment, {"type": "recentTrades", "coin": trade_coin})
        if not isinstance(raw_trades, list):
            return None
        latest_trade = None
        for item in raw_trades:
            if not isinstance(item, dict):
                continue
            price = item.get("px") or item.get("price")
            if price in (None, ""):
                continue
            timestamp = _coerce_float(item.get("time")) or 0.0
            trade_id = _coerce_float(item.get("tid")) or 0.0
            marker = (timestamp, trade_id)
            if latest_trade is None or marker > latest_trade[0]:
                latest_trade = (marker, price)
        if latest_trade is None:
            return None
        return _decimal_from_value(latest_trade[1], "last_trade_price")

    def _book_for_row(self, row: dict) -> dict:
        environment = str(row.get("environment") or "mainnet")
        trade_coin = str(row.get("trade_coin") or "").strip()
        raw_book = self._post_info(environment, {"type": "l2Book", "coin": trade_coin})
        if not isinstance(raw_book, dict):
            raw_book = {}
        raw_levels = raw_book.get("levels") if isinstance(raw_book.get("levels"), list) else []
        bids = self._normalize_book_levels(raw_levels[0] if len(raw_levels) > 0 else [], descending=True)
        asks = self._normalize_book_levels(raw_levels[1] if len(raw_levels) > 1 else [], descending=False)
        best_bid = _decimal_from_value(bids[0]["price"], "best_bid") if bids else None
        best_ask = _decimal_from_value(asks[0]["price"], "best_ask") if asks else None
        midpoint = (best_bid + best_ask) / Decimal("2") if best_bid is not None and best_ask is not None else None
        last_trade_price = None
        try:
            last_trade_price = self._latest_trade_price_for_row(row)
        except Exception:
            last_trade_price = None
        return {
            "market_ref": trade_coin,
            "bids": bids,
            "asks": asks,
            "best_bid": best_bid,
            "best_ask": best_ask,
            "midpoint": midpoint,
            "last_trade_price": last_trade_price,
            "tick_size": HL_PM_PRICE_TICK,
            "min_order_size": HL_PM_MIN_ORDER_SIZE,
            "neg_risk": False,
        }

    def fetch_market_snapshot(self, token_id: str, account_id: Optional[str] = None) -> PredictionMarketMarketSnapshot:
        row = self.resolve_raw_asset_order_params(token_id, account_id)["row"]
        book = self._book_for_row(row)
        return PredictionMarketMarketSnapshot(
            best_bid=_decimal_to_float(book["best_bid"]),
            best_ask=_decimal_to_float(book["best_ask"]),
            midpoint=_decimal_to_float(book["midpoint"]),
            last_trade_price=_decimal_to_float(book["last_trade_price"]),
            tick_size=_decimal_to_float(book["tick_size"]),
            min_order_size=_decimal_to_float(book["min_order_size"]),
            neg_risk=False,
        )

    def fetch_reference_price(
        self,
        token_id: str,
        account_id: Optional[str] = None,
        price_type: str = "LAST",
        market_slug: Optional[str] = None,
        selected_outcome: Optional[str] = None,
    ) -> dict:
        resolved_params = self.resolve_raw_asset_order_params(token_id, account_id)
        row = resolved_params["row"]
        book = self._book_for_row(row)
        normalized_price_type = str(price_type or "").strip().upper() or "LAST"
        if normalized_price_type not in {"LAST", "MID", "BEST_BID", "BEST_ASK"}:
            raise ValueError(fi18n("ui.backend.text.pm_price_type_supported_values"))
        if normalized_price_type == "BEST_BID":
            reference_price = book["best_bid"]
            source = "best_bid"
        elif normalized_price_type == "BEST_ASK":
            reference_price = book["best_ask"]
            source = "best_ask"
        elif normalized_price_type == "MID":
            reference_price = book["midpoint"]
            source = "midpoint"
        else:
            reference_price = book["last_trade_price"]
            source = "recent_trades"
        if reference_price is None or reference_price <= DECIMAL_ZERO:
            raise ValueError(fi18n("ui.backend.text.pm_reference_price_unavailable", {"p0": normalized_price_type}))
        return {
            "token_id": resolved_params["raw_asset_id"],
            "raw_asset_id": resolved_params["raw_asset_id"],
            "reference_price": float(reference_price),
            "price_type": normalized_price_type,
            "selected_outcome": "NO" if normalize_outcome_side(row) == "no" else "YES",
            "selected_source": source,
            "best_bid": _decimal_to_float(book["best_bid"]),
            "best_ask": _decimal_to_float(book["best_ask"]),
            "midpoint": _decimal_to_float(book["midpoint"]),
            "last_trade_price": _decimal_to_float(book["last_trade_price"]),
        }

    def _validate_limit_price(self, limit_price: Decimal) -> Decimal:
        if limit_price < HL_PM_PRICE_TICK or limit_price > Decimal("1") - HL_PM_PRICE_TICK:
            raise ValueError(
                fi18n(
                    "ui.backend.text.pm_price_must_be_between",
                    {"p0": str(HL_PM_PRICE_TICK), "p1": str(Decimal("1") - HL_PM_PRICE_TICK)},
                )
            )
        return limit_price.quantize(HL_PM_PRICE_TICK, rounding=ROUND_DOWN)

    def _wire_order_price(self, value: object) -> Decimal:
        return self._validate_limit_price(_decimal_from_value(value, "order_price"))

    def _round_shares(self, value: Decimal) -> Decimal:
        if value <= DECIMAL_ZERO:
            return DECIMAL_ZERO
        return value.to_integral_value(rounding=ROUND_DOWN)

    def _raise_min_notional_if_needed(
        self,
        *,
        target_shares: Decimal,
        reference_price: Decimal,
        side: str,
        token_id: str,
        account_id: Optional[str],
    ) -> Tuple[Decimal, Decimal]:
        actual_position_qty = None
        if str(side or "").strip().upper() == "SELL":
            actual_position_qty = self.get_position_shares(token_id, account_id)

        plan = build_hyperliquid_prediction_market_target_plan(
            amount=target_shares,
            order_mode="BY_BASE",
            reference_price=reference_price,
            side=side,
            actual_position_qty=actual_position_qty,
        )
        adjusted_target = self._round_shares(Decimal(str(plan.get("target_shares") or "0")))
        target_notional = adjusted_target * reference_price if reference_price > DECIMAL_ZERO else DECIMAL_ZERO
        if plan.get("min_notional_required") and not plan.get("min_notional_ok"):
            raise ValueError(
                fi18n(
                    "ui.backend.text.pm_single_notional_below_min",
                    {
                        "p0": format_prediction_market_qty_text(target_notional),
                        "p1": format_prediction_market_qty_text(HYPERLIQUID_PM_MIN_NOTIONAL),
                    },
                )
            )
        return adjusted_target, target_notional

    def _estimate_book_notional_for_shares(
        self,
        levels: list,
        shares: Decimal,
        *,
        price_field: str,
        size_field: str,
    ) -> Tuple[Decimal, Decimal]:
        if shares <= DECIMAL_ZERO:
            return DECIMAL_ZERO, DECIMAL_ZERO
        filled = DECIMAL_ZERO
        notional = DECIMAL_ZERO
        worst = DECIMAL_ZERO
        remaining = shares
        for level in levels:
            price = _decimal_from_value(level.get("price"), price_field)
            size = _decimal_from_value(level.get("size"), size_field)
            if price <= 0 or size <= 0:
                continue
            take = min(size, remaining)
            if take <= 0:
                continue
            filled += take
            notional += take * price
            worst = price
            remaining -= take
            if remaining <= DECIMAL_ZERO:
                break
        if filled <= DECIMAL_ZERO or notional <= DECIMAL_ZERO:
            return DECIMAL_ZERO, DECIMAL_ZERO
        return notional, worst

    def _estimate_market_buy(self, asks: list, amount: Decimal, *, by_quote: bool) -> Tuple[Decimal, Decimal, Decimal]:
        if not asks:
            raise ValueError(fi18n("ui.backend.text.pm_no_ask_liquidity_for_market_buy"))
        acquired = DECIMAL_ZERO
        spent = DECIMAL_ZERO
        worst = DECIMAL_ZERO
        remaining = amount
        for level in asks:
            price = _decimal_from_value(level.get("price"), "ask_price")
            size = _decimal_from_value(level.get("size"), "ask_size")
            if price <= 0 or size <= 0:
                continue
            take = min(size, remaining / price) if by_quote else min(size, remaining)
            if take <= 0:
                continue
            acquired += take
            spent += take * price
            worst = price
            remaining -= take * price if by_quote else take
            if remaining <= DECIMAL_ZERO:
                break
        acquired = self._round_shares(acquired)
        spent, worst = self._estimate_book_notional_for_shares(
            asks,
            acquired,
            price_field="ask_price",
            size_field="ask_size",
        )
        if acquired <= DECIMAL_ZERO or spent <= DECIMAL_ZERO:
            raise ValueError(fi18n("ui.backend.text.pm_ask_depth_insufficient_for_market_buy"))
        return acquired, spent / acquired, worst

    def _estimate_market_sell(self, bids: list, amount: Decimal, *, by_quote: bool) -> Tuple[Decimal, Decimal, Decimal]:
        if not bids:
            raise ValueError(fi18n("ui.backend.text.pm_no_bid_liquidity_for_market_sell"))
        sold = DECIMAL_ZERO
        received = DECIMAL_ZERO
        worst = DECIMAL_ZERO
        remaining = amount
        for level in bids:
            price = _decimal_from_value(level.get("price"), "bid_price")
            size = _decimal_from_value(level.get("size"), "bid_size")
            if price <= 0 or size <= 0:
                continue
            take = min(size, remaining / price) if by_quote else min(size, remaining)
            if take <= 0:
                continue
            sold += take
            received += take * price
            worst = price
            remaining -= take * price if by_quote else take
            if remaining <= DECIMAL_ZERO:
                break
        sold = self._round_shares(sold)
        received, worst = self._estimate_book_notional_for_shares(
            bids,
            sold,
            price_field="bid_price",
            size_field="bid_size",
        )
        if sold <= DECIMAL_ZERO or received <= DECIMAL_ZERO:
            raise ValueError(fi18n("ui.backend.text.pm_bid_depth_insufficient_for_market_sell"))
        return sold, received / sold, worst

    def preview_order(self, payload: PredictionMarketOrderPreviewRequest) -> PredictionMarketOrderPreviewResponse:
        if payload.validity_type == "GTD":
            raise ValueError(fi18n("ui.backend.text.pm_hyperliquid_gtd_not_supported"))
        resolved = self.resolve_instrument_identifier(
            str(payload.instrument.raw_identifier or payload.instrument.token_id or "").strip(),
            payload.account_id,
            outcome=payload.instrument.outcome,
        )
        row = self.resolve_raw_asset_order_params(resolved.token_id, payload.account_id)["row"]

        amount = _decimal_from_value(payload.amount, "amount")
        if amount <= DECIMAL_ZERO:
            raise ValueError(fi18n("ui.backend.text.amount_must_be_positive"))
        book = self._book_for_row(row)
        order_mode = normalize_prediction_market_order_mode(payload.order_mode)
        warnings: List[str] = []
        limit_price = None
        market_price_protection = None

        if payload.execution_mode == "LIMIT":
            if payload.limit_price is None:
                raise ValueError(fi18n("ui.backend.text.pm_limit_price_required"))
            limit_price = self._validate_limit_price(_decimal_from_value(payload.limit_price, "limit_price"))
            target_plan = build_prediction_market_target_plan(
                amount=amount,
                order_mode=order_mode,
                reference_price=limit_price,
                tick_size=HL_PM_MIN_ORDER_SIZE,
            )
            target_shares = self._round_shares(target_plan["target_shares"])
            target_shares, target_notional = self._raise_min_notional_if_needed(
                target_shares=target_shares,
                reference_price=limit_price,
                side=payload.side,
                token_id=resolved.token_id,
                account_id=payload.account_id,
            )
            effective_price = limit_price
            estimated_shares = target_shares
            estimated_notional = target_notional
        else:
            by_quote = order_mode == "BY_QUOTE"
            if payload.side == "BUY":
                target_shares, effective_price, worst_price = self._estimate_market_buy(book["asks"], amount, by_quote=by_quote)
            else:
                target_shares, effective_price, worst_price = self._estimate_market_sell(book["bids"], amount, by_quote=by_quote)
            target_shares, checked_notional = self._raise_min_notional_if_needed(
                target_shares=target_shares,
                reference_price=effective_price,
                side=payload.side,
                token_id=resolved.token_id,
                account_id=payload.account_id,
            )
            estimated_shares = target_shares
            estimated_notional = checked_notional
            target_notional = amount if by_quote and payload.side == "BUY" else estimated_notional
            if payload.market_price_protection is not None:
                market_price_protection = self._validate_limit_price(
                    _decimal_from_value(payload.market_price_protection, "market_price_protection")
                )
            else:
                if payload.side == "BUY":
                    market_price_protection = min(Decimal("0.99999"), worst_price * Decimal("1.05"))
                else:
                    market_price_protection = max(HL_PM_PRICE_TICK, worst_price * Decimal("0.95"))

        if target_shares < HL_PM_MIN_ORDER_SIZE:
            raise ValueError(fi18n("ui.backend.text.pm_estimated_shares_failed"))

        market_snapshot = PredictionMarketMarketSnapshot(
            best_bid=_decimal_to_float(book["best_bid"]),
            best_ask=_decimal_to_float(book["best_ask"]),
            midpoint=_decimal_to_float(book["midpoint"]),
            last_trade_price=_decimal_to_float(book["last_trade_price"]),
            tick_size=_decimal_to_float(book["tick_size"]),
            min_order_size=_decimal_to_float(book["min_order_size"]),
            neg_risk=False,
        )
        return PredictionMarketOrderPreviewResponse(
            provider_id=self.provider_id,
            provider_label=self.display_name,
            instrument=resolved,
            market=market_snapshot,
            side=payload.side,
            execution_mode=payload.execution_mode,
            validity_type=payload.validity_type,
            post_only=bool(payload.post_only),
            amount=float(amount),
            order_mode=order_mode,
            limit_price=_decimal_to_float(limit_price),
            market_price_protection=_decimal_to_float(market_price_protection),
            effective_price=float(effective_price),
            target_shares=float(target_shares),
            target_notional=float(target_notional),
            estimated_shares=float(estimated_shares),
            estimated_notional=float(estimated_notional),
            market_order_input_amount=float(target_shares) if payload.execution_mode == "MARKET" else None,
            expire_at=None,
            expire_at_ts=None,
            warnings=warnings,
        )

    def _load_sdk(self) -> dict:
        try:
            import eth_account
            from hyperliquid.exchange import Exchange
            from hyperliquid.utils import constants
            from hyperliquid.utils.signing import (
                float_to_wire,
                get_timestamp_ms,
                sign_l1_action,
            )
        except Exception as exc:
            raise ImportError(fi18n("ui.backend.text.pm_hyperliquid_sdk_unavailable")) from exc
        return {
            "eth_account": eth_account,
            "Exchange": Exchange,
            "constants": constants,
            "float_to_wire": float_to_wire,
            "get_timestamp_ms": get_timestamp_ms,
            "sign_l1_action": sign_l1_action,
        }

    def _build_exchange_context(self, account_id: Optional[str]) -> tuple[str, dict, dict, Any, Any, str]:
        resolved_account_id, account = self._resolve_submit_account(account_id)
        if not account.get("secret_key"):
            raise ValueError(fi18n("ui.backend.text.pm_selected_account_submit_key_missing"))
        sdk = self._load_sdk()
        wallet = sdk["eth_account"].Account.from_key(str(account.get("secret_key") or "").strip())
        environment = self._resolve_environment(resolved_account_id)
        base_url = (
            sdk["constants"].TESTNET_API_URL
            if environment == "testnet"
            else sdk["constants"].MAINNET_API_URL
        )
        exchange_bootstrap = {
            "meta": {"universe": []},
            "spot_meta": {"universe": [], "tokens": []},
            "perp_dexs": [],
        }
        exchange = sdk["Exchange"](
            wallet,
            base_url,
            **exchange_bootstrap,
            account_address=self._user_address(account) or None,
        )
        return resolved_account_id, account, sdk, wallet, exchange, environment

    def _build_order_wire(
        self,
        payload: PredictionMarketOrderPreviewRequest,
        preview: PredictionMarketOrderPreviewResponse,
        sdk: dict,
    ) -> dict:
        order_params = self.resolve_raw_asset_order_params(preview.instrument.token_id, payload.account_id)
        tif = "Alo" if preview.post_only else "Gtc"
        if preview.execution_mode == "MARKET" or preview.validity_type in {"IOC", "FOK", "FAK"}:
            tif = "Ioc"
        return {
            "a": order_params["exchange_asset_id"],
            "b": payload.side == "BUY",
            "p": sdk["float_to_wire"](
                _decimal_to_wire_float(
                    self._wire_order_price(preview.market_price_protection or preview.effective_price)
                )
            ),
            "s": sdk["float_to_wire"](_decimal_to_wire_float(Decimal(str(preview.target_shares)))),
            "r": False,
            "t": {"limit": {"tif": tif}},
        }

    def _post_signed_action(
        self,
        *,
        action: dict,
        sdk: dict,
        wallet: Any,
        exchange: Any,
        environment: str,
    ) -> dict:
        timestamp = sdk["get_timestamp_ms"]()
        signature = sdk["sign_l1_action"](
            wallet,
            action,
            None,
            timestamp,
            None,
            environment == "mainnet",
        )
        from strategies.order_submission import check_submission_cancelled
        check_submission_cancelled()
        response = exchange._post_action(action, signature, timestamp)
        if action.get('type') == 'order':
            from strategies.order_submission import record_order_response
            record_order_response(response)
        error_text = _extract_action_error(response)
        if error_text:
            raise ValueError(normalize_prediction_market_submit_error(error_text))
        return response

    def submit_order(
        self,
        payload: PredictionMarketOrderPreviewRequest,
        preview: PredictionMarketOrderPreviewResponse,
        log_tag: Optional[str] = None,
    ) -> dict:
        account_id, account, sdk, wallet, exchange, environment = self._build_exchange_context(payload.account_id)
        if not account.get("secret_key"):
            raise ValueError(fi18n("ui.backend.text.pm_selected_account_submit_key_missing"))
        order_wire = self._build_order_wire(payload, preview, sdk)
        action = {"type": "order", "orders": [order_wire], "grouping": "na"}
        response = self._post_signed_action(
            action=action,
            sdk=sdk,
            wallet=wallet,
            exchange=exchange,
            environment=environment,
        )
        statuses = self._extract_action_statuses(response)
        order_status = statuses[0] if len(statuses) == 1 else {}
        return {
            "record_status": "LIVE" if preview.execution_mode == "LIMIT" else "EXECUTED",
            "provider_order_id": self._extract_order_id(response),
            "status": "FILLED" if isinstance(order_status.get("filled"), dict) else "PENDING",
            "response_excerpt": str(response)[:240],
            "raw_response": response,
        }

    def _extract_order_id(self, payload: object) -> Optional[str]:
        if not isinstance(payload, dict):
            return None
        response = payload.get("response")
        if isinstance(response, dict):
            data = response.get("data")
            if isinstance(data, dict):
                statuses = data.get("statuses")
                if isinstance(statuses, list):
                    for status in statuses:
                        if isinstance(status, dict):
                            resting = status.get("resting")
                            if isinstance(resting, dict) and resting.get("oid") is not None:
                                return str(resting.get("oid"))
                            filled = status.get("filled")
                            if isinstance(filled, dict) and filled.get("oid") is not None:
                                return str(filled.get("oid"))
        return None

    def _extract_action_statuses(self, payload: object) -> List[dict]:
        if not isinstance(payload, dict):
            return []
        response = payload.get("response")
        if isinstance(response, dict):
            data = response.get("data")
            statuses = data.get("statuses") if isinstance(data, dict) else None
            if isinstance(statuses, list):
                return [status if isinstance(status, dict) else {"raw_response": status} for status in statuses]
        return []

    def submit_limit_order_batch(
        self,
        entries: List[Dict[str, object]],
        log_tag: Optional[str] = None,
    ) -> dict:
        if not entries:
            return {"results": [], "raw_response": []}
        first_payload = entries[0].get("payload") if isinstance(entries[0], dict) else None
        account_id, account, sdk, wallet, exchange, environment = self._build_exchange_context(getattr(first_payload, "account_id", None))
        if not account.get("secret_key"):
            raise ValueError(fi18n("ui.backend.text.pm_selected_account_submit_key_missing"))
        order_wires = []
        for entry in entries:
            payload = entry.get("payload") if isinstance(entry, dict) else None
            preview = entry.get("preview") if isinstance(entry, dict) else None
            if payload is None or preview is None:
                raise ValueError(fi18n('ui.backend.text.provider_submit_limit_order_batch_001'))
            if getattr(payload, "account_id", None) != getattr(first_payload, "account_id", None):
                raise ValueError(fi18n('ui.backend.text.provider_submit_limit_order_batch_002'))
            if getattr(preview, "execution_mode", "") != "LIMIT":
                raise ValueError(fi18n('ui.backend.text.provider_submit_limit_order_batch_003'))
            order_wires.append(self._build_order_wire(payload, preview, sdk))
        action = {"type": "order", "orders": order_wires, "grouping": "na"}
        response = self._post_signed_action(
            action=action,
            sdk=sdk,
            wallet=wallet,
            exchange=exchange,
            environment=environment,
        )
        statuses = self._extract_action_statuses(response)
        results = []
        for index, status in enumerate(statuses or []):
            result = dict(status)
            result["provider_order_id"] = self._extract_order_id({"response": {"data": {"statuses": [status]}}})
            result["response_excerpt"] = str(status)[:240]
            result["batch_index"] = index
            results.append(result)
        return {"results": results, "raw_response": response}

    def _attach_user_fill_snapshot(
        self,
        result: Dict[str, Any],
        *,
        environment: str,
        user: str,
        order_id: str,
    ) -> None:
        try:
            rows = self._post_info(environment, {"type": "userFills", "user": user})
        except Exception:
            return
        if not isinstance(rows, list):
            return

        order_id_text = str(order_id or "").strip()
        total_qty = DECIMAL_ZERO
        total_value = DECIMAL_ZERO
        priced_qty = DECIMAL_ZERO
        matched_rows: List[dict] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            if str(row.get("oid") or "").strip() != order_id_text:
                continue
            try:
                qty = _decimal_from_value(row.get("sz"), "fill_size")
                price = _decimal_from_value(row.get("px"), "fill_price")
            except ValueError:
                continue
            if qty <= DECIMAL_ZERO:
                continue
            matched_rows.append(row)
            total_qty += qty
            if price > DECIMAL_ZERO:
                total_value += qty * price
                priced_qty += qty
        if total_qty <= DECIMAL_ZERO:
            return
        existing_filled = DECIMAL_ZERO
        try:
            original_qty = _decimal_from_value(result.get("origSz"), "orig_size")
            remaining_qty = _decimal_from_value(result.get("sz") or "0", "remaining_size")
            existing_filled = original_qty - remaining_qty
        except ValueError:
            existing_filled = DECIMAL_ZERO
        if existing_filled > DECIMAL_ZERO and total_qty < existing_filled:
            return
        reported_qty = existing_filled if existing_filled > DECIMAL_ZERO else total_qty
        result["fills"] = matched_rows
        result["filled_size_from_trades"] = _decimal_to_plain_text(reported_qty)
        result["totalSz"] = _decimal_to_plain_text(reported_qty)
        if total_value > DECIMAL_ZERO and priced_qty == total_qty == reported_qty:
            result["avg_price"] = float(total_value / total_qty)
            result["avgPx"] = _decimal_to_plain_text(total_value / total_qty)

    def get_order_details(
        self,
        order_id: str,
        account_id: Optional[str] = None,
        log_tag: Optional[str] = None,
    ) -> dict:
        account_name, account = self._resolve_submit_account(account_id)
        user = self._user_address(account)
        if not user:
            return {}
        try:
            oid_value: Any = int(str(order_id or "").strip())
        except Exception:
            oid_value = str(order_id or "").strip()
        environment = self._resolve_environment(account_name)
        raw = self._post_info(environment, {"type": "orderStatus", "user": user, "oid": oid_value})
        if not isinstance(raw, dict):
            return {"raw_response": raw}
        result = dict(raw)
        order = raw.get("order") if isinstance(raw.get("order"), dict) else {}
        result.update(order)
        result["raw_response"] = raw
        self._attach_user_fill_snapshot(
            result,
            environment=environment,
            user=user,
            order_id=str(oid_value),
        )
        return result

    def cancel_order(
        self,
        order_id: str,
        account_id: Optional[str] = None,
        log_tag: Optional[str] = None,
        token_id: Optional[str] = None,
    ) -> dict:
        account_id, account, sdk, wallet, exchange, environment = self._build_exchange_context(account_id)
        if not account.get("secret_key"):
            raise ValueError(fi18n("ui.backend.text.pm_selected_account_submit_key_missing"))
        token_text = str(token_id or "").strip()
        exchange_asset_id = self._exchange_asset_id_from_cancel_token(token_text)
        if not token_text:
            detail = self.get_order_details(order_id, account_id, log_tag)
            token_text = str(
                detail.get("coin")
                or detail.get("asset")
                or detail.get("raw_asset_id")
                or detail.get("token_id")
                or ""
            ).strip()
            exchange_asset_id = self._exchange_asset_id_from_cancel_token(token_text)
        if exchange_asset_id is None and token_text:
            order_params = self.resolve_raw_asset_order_params(token_text, account_id, environment)
            exchange_asset_id = order_params["exchange_asset_id"]
        if exchange_asset_id is None:
            raise ValueError(fi18n('ui.backend.text.provider_cancel_order_001'))
        action = {
            "type": "cancel",
            "cancels": [
                {
                    "a": exchange_asset_id,
                    "o": int(str(order_id or "").strip()),
                }
            ],
        }
        response = self._post_signed_action(
            action=action,
            sdk=sdk,
            wallet=wallet,
            exchange=exchange,
            environment=environment,
        )
        return {"raw_response": response, "response_excerpt": str(response)[:240]}

    def _iter_user_position_like_rows(self, payload: object):
        if isinstance(payload, dict):
            if any(key in payload for key in ("coin", "szi", "position", "total")):
                yield payload
            for value in payload.values():
                yield from self._iter_user_position_like_rows(value)
        elif isinstance(payload, list):
            for item in payload:
                yield from self._iter_user_position_like_rows(item)

    def _position_target_coins(self, row: dict) -> set[str]:
        targets = [
            row.get("trade_coin"),
            row.get("balance_coin"),
            row.get("raw_asset_id"),
            row.get("asset_id"),
        ]
        encoding_text = str(row.get("encoding") if row.get("encoding") is not None else "").strip()
        if encoding_text:
            targets.extend((encoding_text, f"#{encoding_text}", f"+{encoding_text}"))
        return {str(item or "").strip() for item in targets if str(item or "").strip()}

    def _optional_positive_decimal(self, value: object, field_name: str) -> Decimal:
        if value is None or str(value).strip() == "":
            return DECIMAL_ZERO
        try:
            parsed = _decimal_from_value(value, field_name)
        except Exception:
            return DECIMAL_ZERO
        return parsed if parsed > DECIMAL_ZERO else DECIMAL_ZERO

    def _extract_position_size(self, payload: object, row: dict) -> Decimal:
        target_coins = self._position_target_coins(row)
        for item in self._iter_user_position_like_rows(payload):
            if not isinstance(item, dict):
                continue
            position = item.get("position") if isinstance(item.get("position"), dict) else item
            coin = str(position.get("coin") or item.get("coin") or position.get("asset") or item.get("asset") or "").strip()
            if coin not in target_coins:
                continue
            size = position.get("szi") or position.get("total") or position.get("sz") or position.get("size") or "0"
            try:
                parsed = _decimal_from_value(size, "position_size")
            except Exception:
                return DECIMAL_ZERO
            return parsed.copy_abs()
        return DECIMAL_ZERO

    def _extract_position_entry_price(self, payload: object, row: dict) -> Decimal:
        target_coins = self._position_target_coins(row)
        entry_fields = ("entryPx", "entry_px", "entryPrice", "entry_price", "avgPx", "avg_px", "average", "avg_price")
        entry_notional_fields = ("entryNtl", "entry_ntl", "entryNotional", "entry_notional")
        for item in self._iter_user_position_like_rows(payload):
            if not isinstance(item, dict):
                continue
            position = item.get("position") if isinstance(item.get("position"), dict) else item
            coin = str(position.get("coin") or item.get("coin") or position.get("asset") or item.get("asset") or "").strip()
            if coin not in target_coins:
                continue
            for source in (position, item):
                if not isinstance(source, dict):
                    continue
                for field_name in entry_fields:
                    entry_price = self._optional_positive_decimal(source.get(field_name), field_name)
                    if entry_price > DECIMAL_ZERO:
                        return entry_price
                size = self._optional_positive_decimal(
                    source.get("szi") or source.get("total") or source.get("sz") or source.get("size"),
                    "position_size",
                )
                if size <= DECIMAL_ZERO:
                    continue
                for field_name in entry_notional_fields:
                    entry_notional = self._optional_positive_decimal(source.get(field_name), field_name)
                    if entry_notional > DECIMAL_ZERO:
                        return entry_notional / size
        return DECIMAL_ZERO

    def get_position_shares(self, token_id: str, account_id: Optional[str] = None) -> Decimal:
        account_name, account = self._resolve_submit_account(account_id)
        user = self._user_address(account)
        if not user:
            return DECIMAL_ZERO
        row = self._row_by_raw_asset_id(token_id, account_name)
        if row is None:
            return DECIMAL_ZERO
        environment = self._resolve_environment(account_name)
        for request_type in ("clearinghouseState", "spotClearinghouseState"):
            try:
                payload = self._post_info(environment, {"type": request_type, "user": user})
            except Exception:
                continue
            shares = self._extract_position_size(payload, row)
            if shares > DECIMAL_ZERO:
                return shares
        return DECIMAL_ZERO

    def _build_position_rows(
        self,
        account_id: str,
        account: dict,
        updated_at: str,
        *,
        scene: str = "",
    ) -> List[Dict[str, Any]]:
        scene_text = normalize_runtime_scene(scene, default=SCENE_MANUAL_REFRESH)
        user = self._user_address(account)
        if not user:
            return []
        environment = self._resolve_environment(account_id)
        payloads = []
        for request_type in ("clearinghouseState", "spotClearinghouseState"):
            try:
                payloads.append(self._post_info(environment, {"type": request_type, "user": user}))
            except Exception:
                continue
        rows = []
        for row in self._rows(account_id, environment):
            shares = DECIMAL_ZERO
            avg_price_decimal = DECIMAL_ZERO
            for payload in payloads:
                payload_shares = self._extract_position_size(payload, row)
                if payload_shares <= DECIMAL_ZERO:
                    continue
                payload_avg_price = self._extract_position_entry_price(payload, row)
                if payload_shares > shares:
                    shares = payload_shares
                    avg_price_decimal = payload_avg_price if payload_avg_price > DECIMAL_ZERO else DECIMAL_ZERO
                elif payload_shares == shares and avg_price_decimal <= DECIMAL_ZERO and payload_avg_price > DECIMAL_ZERO:
                    avg_price_decimal = payload_avg_price
            if shares <= DECIMAL_ZERO:
                continue
            try:
                price_payload = self.fetch_reference_price(row["raw_asset_id"], account_id)
                current_price = float(price_payload.get("reference_price") or 0.0)
            except Exception:
                current_price = 0.0
            current_value = float(shares) * current_price if current_price > 0 else 0.0
            outcome = "NO" if normalize_outcome_side(row) == "no" else "YES"
            avg_price = float(avg_price_decimal) if avg_price_decimal > DECIMAL_ZERO else 0.0
            rows.append(
                {
                    "position_key": row["raw_asset_id"],
                    "provider_id": self.provider_id,
                    "exchange": self.provider_id,
                    "token_id": row["raw_asset_id"],
                    "raw_asset_id": row["raw_asset_id"],
                    "market_type": "PM",
                    "symbol": row["raw_asset_id"],
                    "quote_currency": "",
                    "hyperliquid_dex_type": "",
                    "display_symbol": f"{row.get('market_label_display') or row['raw_asset_id']} [{row.get('outcome_label_raw') or outcome}]",
                    "market_title": row.get("market_label_display") or row["raw_asset_id"],
                    "market_slug": row.get("market_slug") or "",
                    "event_slug": row.get("event_slug") or "",
                    "condition_id": row.get("trade_coin") or "",
                    "outcome_index": row.get("outcome_index"),
                    "position_size": float(shares),
                    "long": float(shares),
                    "short": 0.0,
                    "avg_price": avg_price,
                    "long_entry": avg_price,
                    "short_entry": 0.0,
                    "current_price": current_price,
                    "last_trade_price": current_price,
                    "midpoint": current_price,
                    "current_value": current_value,
                    "value": current_value,
                    "updated_at": updated_at,
                    "updated_scene": scene_text,
                    "event_identifier": row["raw_asset_id"],
                    "market_identifier": row.get("market_slug") or row["raw_asset_id"],
                    "market_group_label": row.get("market_group_label") or "",
                    "market_option_label": row.get("market_option_label") or "",
                    "market_ref": row.get("trade_coin") or "",
                    "outcome": outcome,
                    "outcome_label_display": row.get("outcome_label_display") or outcome,
                    "outcome_label_raw": row.get("outcome_label_raw") or outcome,
                    "balance_allowance": {"user": user, "balance": current_value, "collateral": current_value, "value": current_value},
                }
            )
        return rows

    def build_runtime_snapshot(self, account_id: Optional[str] = None, *, scene: str = "") -> dict:
        scene_text = normalize_runtime_scene(scene, default=SCENE_MANUAL_REFRESH)
        accounts = self._get_accounts()
        if account_id:
            normalized = self._normalize_account_id(account_id)
            selected_accounts = {normalized: accounts.get(normalized)} if normalized in accounts else {}
        else:
            selected_accounts = accounts
        updated_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        items = []
        for selected_account_id, account in selected_accounts.items():
            if not isinstance(account, dict):
                continue
            pm_rows = self._build_position_rows(
                selected_account_id,
                account,
                updated_at,
                scene=scene_text,
            )
            value_total = sum(float(row.get("current_value") or 0.0) for row in pm_rows)
            items.append(
                {
                    "account_id": f"hyperliquid/{selected_account_id}",
                    "exchange": "hyperliquid",
                    "account": selected_account_id,
                    "account_desc": str(account.get("desc") or selected_account_id).strip() or selected_account_id,
                    "local_account_is_demo": bool(account.get("local_account_is_demo")),
                    "markets": {
                        "PM": {
                            "bucket_key": f"PM|hyperliquid|{selected_account_id}",
                            "exchange": "hyperliquid",
                            "account": selected_account_id,
                            "market_type": "PM",
                            "activation_enabled": True,
                            "client_status": "CONNECTED",
                            "client_connected": True,
                            "client_last_connected_at": updated_at,
                            "client_last_disconnected_at": None,
                            "client_last_scene": scene_text,
                            "refresh_status": "IDLE",
                            "refresh_in_flight": False,
                            "last_refresh_scene": scene_text,
                            "last_refresh_started_at": updated_at,
                            "last_refresh_finished_at": updated_at,
                            "last_refresh_cost_ms": 0,
                            "last_position_count": len(pm_rows),
                            "asset_balances": [],
                            "last_balance_count": 0,
                            "balance_refresh_status": "IDLE",
                            "last_balance_error": "",
                            "last_balance_error_at": None,
                            "last_balance_finished_at": updated_at,
                            "position_count": len(pm_rows),
                            "position_value_total": value_total,
                            "value_summary": [],
                            "last_error": "",
                            "last_error_at": None,
                            "is_busy": False,
                            "positions": pm_rows,
                            "balance_allowance": {},
                        }
                    },
                }
            )
        return {"updated_at": updated_at, "refresh_interval_minutes": 5, "items": items}

    def build_positions_runtime_summary(self) -> dict:
        return self.build_runtime_snapshot()

    def build_subscriptions_runtime_summary(self) -> dict:
        runtime = self.build_runtime_snapshot()
        items = []
        for account_item in runtime.get("items") or []:
            pm_bucket = (account_item.get("markets") or {}).get("PM") or {}
            for row in pm_bucket.get("positions") or []:
                items.append(
                    {
                        "feed_id": f"pm-hl-{account_item.get('account')}-{row.get('position_key')}",
                        "exchange": "hyperliquid",
                        "provider_id": self.provider_id,
                        "market_type": "PM",
                        "price_type": "LAST",
                        "symbol": row.get("display_symbol") or row.get("symbol") or "--",
                        "display_symbol": row.get("display_symbol") or row.get("symbol") or "--",
                        "price_env": "LIVE",
                        "account_name": account_item.get("account_desc") or account_item.get("account"),
                        "account_id": account_item.get("account"),
                        "effective_mode": "REST",
                        "direction": row.get("outcome") or "UNKNOWN",
                        "event_identifier": row.get("event_identifier") or row.get("token_id"),
                        "token_id": row.get("token_id"),
                        "raw_asset_id": row.get("raw_asset_id") or row.get("token_id"),
                        "market_identifier": row.get("market_identifier") or row.get("market_slug"),
                        "market_group_label": row.get("market_group_label") or "",
                        "market_option_label": row.get("market_option_label") or "",
                        "current_price": row.get("current_price"),
                        "current_value": row.get("current_value"),
                        "position_size": row.get("position_size"),
                        "position_count": 1,
                        "ref_count": 1,
                        "references": [],
                    }
                )
        return {"updated_at": runtime.get("updated_at") or "", "count": len(items), "items": items}

    def supports_market_ws(self) -> bool:
        return True

    def get_market_ws_endpoint(self, connection_key: Optional[str] = None) -> str:
        environment = self._normalize_ws_environment_from_key(connection_key)
        return HYPERLIQUID_WS_URLS[environment]

    def build_market_ws_connection_key(self, context: Optional[dict] = None) -> str:
        context = context or {}
        market_identifier = str(context.get("market_identifier") or "").strip().lower()
        raw_environment = market_identifier.split("-", 1)[0] if "-" in market_identifier else ""
        environment = self._resolve_environment(context.get("account_id"), raw_environment=raw_environment)
        return f"{self.provider_id}:{environment}"

    def build_market_ws_asset_id(self, context: Optional[dict] = None) -> str:
        context = context or {}
        raw_asset_id = str(context.get("raw_asset_id") or context.get("token_id") or "").strip()
        trade_coin = self._trade_coin_from_raw_asset_id(raw_asset_id)
        if not raw_asset_id or not trade_coin:
            return ""
        environment = self.build_market_ws_connection_key(context).split(":", 1)[1]
        source = self._normalize_ws_price_source(context.get("price_type"))
        return f"{environment}|{raw_asset_id}|{source}|{trade_coin}"

    def build_market_ws_subscribe_message(
        self,
        asset_ids: list[str],
        initial: bool = False,
        connection_key: Optional[str] = None,
    ) -> list[dict]:
        payloads = []
        for asset_id in sorted(set(str(item or "").strip() for item in asset_ids or [])):
            parsed = self._parse_ws_asset_id(asset_id)
            trade_coin = parsed.get("trade_coin") or ""
            if not trade_coin:
                continue
            source = str(parsed.get("source") or "").upper()
            subscription_type = "trades" if source == "TRADES" else "bbo"
            payloads.append({"method": "subscribe", "subscription": {"type": subscription_type, "coin": trade_coin}})
        return payloads

    def build_market_ws_unsubscribe_message(
        self,
        asset_ids: list[str],
        connection_key: Optional[str] = None,
    ) -> list[dict]:
        payloads = []
        for asset_id in sorted(set(str(item or "").strip() for item in asset_ids or [])):
            parsed = self._parse_ws_asset_id(asset_id)
            trade_coin = parsed.get("trade_coin") or ""
            if not trade_coin:
                continue
            source = str(parsed.get("source") or "").upper()
            subscription_type = "trades" if source == "TRADES" else "bbo"
            payloads.append({"method": "unsubscribe", "subscription": {"type": subscription_type, "coin": trade_coin}})
        return payloads

    def _build_ws_bbo_updates(self, coin: object, best_bid: object, best_ask: object) -> list[dict]:
        raw_asset_id = self._raw_asset_id_from_trade_coin(coin)
        if not raw_asset_id:
            return []
        best_bid_value = _coerce_float(best_bid)
        best_ask_value = _coerce_float(best_ask)
        midpoint_value = (
            (best_bid_value + best_ask_value) / 2
            if best_bid_value is not None and best_ask_value is not None
            else None
        )
        updates = []
        base_payload = {
            "provider_id": self.provider_id,
            "token_id": raw_asset_id,
            "raw_asset_id": raw_asset_id,
            "best_bid": best_bid_value,
            "best_ask": best_ask_value,
            "midpoint": midpoint_value,
            "selected_source": "ws_bbo",
        }
        if midpoint_value is not None and midpoint_value > 0:
            updates.append({**base_payload, "price_type": "MID", "reference_price": midpoint_value})
        if best_bid_value is not None and best_bid_value > 0:
            updates.append({**base_payload, "price_type": "BEST_BID", "reference_price": best_bid_value})
        if best_ask_value is not None and best_ask_value > 0:
            updates.append({**base_payload, "price_type": "BEST_ASK", "reference_price": best_ask_value})
        return updates

    def build_market_ws_heartbeat(self):
        return {"method": "ping"}

    def is_market_ws_heartbeat_reply(self, payload: object) -> bool:
        return isinstance(payload, dict) and payload.get("channel") == "pong"

    def parse_market_ws_message(self, payload: object, connection_key: Optional[str] = None) -> list[dict]:
        if isinstance(payload, str):
            text = payload.strip().upper()
            if text in {"PING", "PONG"}:
                return []
            return []
        if not isinstance(payload, dict):
            return []

        channel = str(payload.get("channel") or "").strip()
        data = payload.get("data")
        if channel == "trades" and isinstance(data, list):
            latest_by_token: Dict[str, tuple] = {}
            for item in data:
                if not isinstance(item, dict):
                    continue
                raw_asset_id = self._raw_asset_id_from_trade_coin(item.get("coin"))
                price = _coerce_float(item.get("px") or item.get("price"))
                if not raw_asset_id or price is None or price <= 0:
                    continue
                marker = (_coerce_float(item.get("time")) or 0.0, _coerce_float(item.get("tid")) or 0.0)
                if raw_asset_id not in latest_by_token or marker > latest_by_token[raw_asset_id][0]:
                    latest_by_token[raw_asset_id] = (marker, price)
            return [
                {
                    "provider_id": self.provider_id,
                    "token_id": raw_asset_id,
                    "raw_asset_id": raw_asset_id,
                    "price_type": "LAST",
                    "reference_price": price,
                    "last_trade_price": price,
                    "selected_source": "ws_trades",
                }
                for raw_asset_id, (_, price) in latest_by_token.items()
            ]

        if channel == "bbo" and isinstance(data, dict):
            bbo = data.get("bbo") if isinstance(data.get("bbo"), list) else []
            bid = bbo[0].get("px") if len(bbo) > 0 and isinstance(bbo[0], dict) else None
            ask = bbo[1].get("px") if len(bbo) > 1 and isinstance(bbo[1], dict) else None
            return self._build_ws_bbo_updates(data.get("coin"), bid, ask)

        if channel == "l2Book" and isinstance(data, dict):
            raw_levels = data.get("levels") if isinstance(data.get("levels"), list) else []
            bids = self._normalize_book_levels(raw_levels[0] if len(raw_levels) > 0 else [], descending=True)
            asks = self._normalize_book_levels(raw_levels[1] if len(raw_levels) > 1 else [], descending=False)
            bid = bids[0]["price"] if bids else None
            ask = asks[0]["price"] if asks else None
            return self._build_ws_bbo_updates(data.get("coin"), bid, ask)

        if channel == "allMids" and isinstance(data, dict):
            mids = data.get("mids") if isinstance(data.get("mids"), dict) else data
            updates = []
            for coin, price in (mids or {}).items():
                raw_asset_id = self._raw_asset_id_from_trade_coin(coin)
                midpoint = _coerce_float(price)
                if not raw_asset_id or midpoint is None or midpoint <= 0:
                    continue
                updates.append(
                    {
                        "provider_id": self.provider_id,
                        "token_id": raw_asset_id,
                        "raw_asset_id": raw_asset_id,
                        "price_type": "MID",
                        "reference_price": midpoint,
                        "midpoint": midpoint,
                        "selected_source": "ws_all_mids",
                    }
                )
            return updates

        return []

    def fetch_open_orders(self, account_id: str) -> List[Dict[str, Any]]:
        account_name, account = self._resolve_submit_account(account_id)
        user = self._user_address(account)
        if not user:
            return []
        environment = self._resolve_environment(account_name)
        payload = self._post_info(environment, {"type": "frontendOpenOrders", "user": user})
        rows = payload if isinstance(payload, list) else []
        meta_by_coin: Dict[str, dict] = {}
        for row in self._rows(account_name, environment):
            for key in (
                row.get("trade_coin"),
                row.get("balance_coin"),
                row.get("raw_asset_id"),
                row.get("asset_id"),
                row.get("encoding"),
                f"#{row.get('encoding')}",
                f"+{row.get('encoding')}",
            ):
                text = str(key or "").strip()
                if text:
                    meta_by_coin[text] = row
        orders = []
        for raw in rows:
            if not isinstance(raw, dict):
                continue
            coin = str(raw.get("coin") or "").strip()
            row = meta_by_coin.get(coin)
            if not row:
                continue
            price = _coerce_float(raw.get("limitPx") or raw.get("price")) or 0.0
            quantity = _coerce_float(raw.get("sz") or raw.get("origSz") or raw.get("size")) or 0.0
            side_raw = str(raw.get("side") or "").strip().upper()
            side = "BUY" if side_raw in {"B", "BUY"} else "SELL" if side_raw in {"A", "SELL"} else ""
            outcome = "NO" if normalize_outcome_side(row) == "no" else "YES"
            tif = str(raw.get("tif") or raw.get("timeInForce") or raw.get("time_in_force") or "").strip()
            orders.append(
                {
                    "id": str(raw.get("oid") or raw.get("id") or ""),
                    "symbol": row["raw_asset_id"],
                    "token_id": row["raw_asset_id"],
                    "raw_asset_id": row["raw_asset_id"],
                    "market_type": "PM",
                    "exchange": "hyperliquid",
                    "side": side,
                    "direction": side or "UNKNOWN",
                    "price": price,
                    "quantity": quantity,
                    "amount": _coerce_float(raw.get("origSz") or raw.get("sz")) or quantity,
                    "filled": 0.0,
                    "average": None,
                    "value": price * quantity if price > 0 and quantity > 0 else 0.0,
                    "reduceOnly": False,
                    "status": "open",
                    "timestamp": raw.get("timestamp"),
                    "tif": tif,
                    "timeInForce": tif,
                    "effective_time": tif,
                    "display_symbol": f"{row.get('market_label_display') or row['raw_asset_id']} [{row.get('outcome_label_raw') or outcome}]",
                    "market_title": row.get("market_label_display") or row["raw_asset_id"],
                    "market_group_label": row.get("market_group_label") or "",
                    "market_option_label": row.get("market_option_label") or "",
                    "market_identifier": row.get("market_slug") or row["raw_asset_id"],
                    "event_identifier": row["raw_asset_id"],
                    "market_slug": row.get("market_slug") or "",
                    "event_slug": row.get("event_slug") or "",
                    "condition_id": row.get("trade_coin") or "",
                    "outcome_index": row.get("outcome_index"),
                    "outcome": outcome,
                    "outcome_label_display": row.get("outcome_label_display") or outcome,
                    "outcome_label_raw": row.get("outcome_label_raw") or outcome,
                    "info": raw,
                }
            )
        return orders
