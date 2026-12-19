from main_app.log_text import log_message
from contextvars import ContextVar
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_UP
import json
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlparse

import requests
from exchanges.utils import dlog, get_runtime_log_tag
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules.runtime_scene import SCENE_MANUAL_REFRESH, normalize_runtime_scene
from predictionMarkets.models import (
    PredictionMarketParsedTokenListResponse,
    PredictionMarketParsedTokenRow,
    PredictionMarketMarketSnapshot,
    PredictionMarketOrderPreviewRequest,
    PredictionMarketOrderPreviewResponse,
    PredictionMarketProviderAccountSummary,
    PredictionMarketProviderSummary,
    PredictionMarketResolvedInstrument,
)
from predictionMarkets.providers.base import PredictionMarketProviderBase
from methods.method_prediction_market_target import (
    build_prediction_market_target_plan,
    normalize_prediction_market_order_mode,
    normalize_prediction_market_submit_error,
)

from .config import (
    DEFAULT_POLYMARKET_HOST,
    load_polymarket_accounts,
)
from .http_client import PolymarketPublicHttpClient


DECIMAL_ZERO = Decimal("0")
POLYMARKET_COLLATERAL_BASE_UNITS = Decimal("1000000")
POLYMARKET_MARKET_AMOUNT_STEP = Decimal("0.01")
POLYMARKET_MARKET_WS_URL = "wss://ws-subscriptions-clob.polymarket.com/ws/market"
POLYMARKET_PARSE_TIMEOUT_SECONDS = 6.0
TOKEN_ID_PATTERN = re.compile(r"^\d{20,}$")
MARKET_SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)+$")
POLYMARKET_LOCALES = frozenset({
    "en", "bn", "de", "es", "fr", "hi", "id", "it", "ja", "pl", "ru",
    "th", "tl", "uk", "vi", "zh", "zh-hant",
})
POLYMARKET_DEPOSIT_WALLET_SIGNATURE_TYPE = 3
_POLYMARKET_CLOB_LOG_TAG: ContextVar[str] = ContextVar("polymarket_clob_log_tag", default="")
PM_PARSE_LOG_TAG = "PM-PARSE"


def _short_pm_parse_text(value: object, limit: int = 180) -> str:
    text = str(value or "").strip().replace("\n", " ")
    if len(text) <= limit:
        return text
    return f"{text[:limit]}..."


def _pm_parse_log(message: str) -> None:
    dlog(PM_PARSE_LOG_TAG, message)


def _format_polymarket_min_market_buy_amount_error(text: object) -> Optional[str]:
    message = str(text or "").strip()
    lower_message = message.lower()
    if "invalid amount for a marketable buy order" not in lower_message or "min size" not in lower_message:
        return None

    current_match = re.search(
        r"marketable buy order \(\$?([0-9]+(?:\.[0-9]+)?)\)",
        lower_message,
    )
    min_match = re.search(r"min size:\s*\$?([0-9]+(?:\.[0-9]+)?)", lower_message)
    current_text = current_match.group(1) if current_match else ""
    min_text = min_match.group(1) if min_match else "1"
    if current_text:
        return fi18n('ui.backend.text.provider_format_polymarket_min_market_buy_amount_error_001', {'p0': str(current_text), 'p1': str(min_text)})
    return fi18n('ui.backend.text.provider_format_polymarket_min_market_buy_amount_error_002', {'p0': str(min_text)})


class _PolymarketClobClientLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = str(record.getMessage() or "")
            log_tag = str(_POLYMARKET_CLOB_LOG_TAG.get() or get_runtime_log_tag() or "").strip()
            if message.startswith("[py_clob_client_v2]"):
                message = f"[{log_tag or 'PM-CLOB'}] {message[len('[py_clob_client_v2]'):].strip()}"

            translated = _format_polymarket_min_market_buy_amount_error(message)
            if translated:
                source_match = re.match(r"^\[([^\]]+)\]\s*", message)
                source_tag = source_match.group(1) if source_match else (log_tag or "PM-CLOB")
                record.msg = f"[{source_tag}] {translated}"
            else:
                record.msg = message
            record.args = ()
        except Exception:
            pass
        return True


_py_clob_helpers_logger = logging.getLogger("py_clob_client_v2.http_helpers.helpers")
if not any(isinstance(item, _PolymarketClobClientLogFilter) for item in _py_clob_helpers_logger.filters):
    _py_clob_helpers_logger.addFilter(_PolymarketClobClientLogFilter())


def _decimal_from_value(value: object, field_name: str) -> Decimal:
    try:
        decimal_value = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(fi18n("ui.backend.text.pm_field_not_valid_number", {"p0": field_name})) from exc
    if not decimal_value.is_finite():
        raise ValueError(fi18n("ui.backend.text.pm_field_not_valid_number", {"p0": field_name}))
    return decimal_value


def _decimal_to_float(value: Optional[Decimal]) -> Optional[float]:
    if value is None:
        return None
    return float(value)


def _optional_decimal_from_value(value: object, field_name: str) -> Optional[Decimal]:
    if value in (None, ""):
        return None
    return _decimal_from_value(value, field_name)


def _stringify_response_excerpt(payload: object) -> str:
    if isinstance(payload, dict):
        if payload.get("errorMsg"):
            return str(payload.get("errorMsg"))
        if payload.get("status"):
            return str(payload.get("status"))
        if payload.get("success") is not None:
            return f"success={payload.get('success')}"
        if payload.get("orderID"):
            return f"orderID={payload.get('orderID')}"
    return str(payload)


def _extract_polymarket_order_id(payload: object) -> str:
    if not isinstance(payload, dict):
        return ""
    return str(
        payload.get("provider_order_id")
        or payload.get("orderID")
        or payload.get("orderId")
        or payload.get("orderHash")
        or payload.get("order_hash")
        or payload.get("id")
        or payload.get("hash")
        or ""
    ).strip()


def _extract_polymarket_batch_rows(payload: object) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        return [row if isinstance(row, dict) else {"raw_response": row} for row in payload]
    if not isinstance(payload, dict):
        return []
    for key in ("data", "results", "orders", "responses"):
        rows = payload.get(key)
        if isinstance(rows, list):
            return [row if isinstance(row, dict) else {"raw_response": row} for row in rows]
    if any(key in payload for key in ("success", "orderID", "orderId", "id", "errorMsg", "error")):
        return [payload]
    return []


def _extract_polymarket_trade_ids(payload: object) -> List[str]:
    if not isinstance(payload, dict):
        return []
    raw_ids = payload.get("tradeIDs") or []
    if isinstance(raw_ids, str):
        raw_ids = [raw_ids]
    if not isinstance(raw_ids, list):
        return []
    trade_ids: List[str] = []
    for raw_id in raw_ids:
        if isinstance(raw_id, dict):
            trade_id = str(
                raw_id.get("id")
                or raw_id.get("trade_id")
                or raw_id.get("tradeId")
                or raw_id.get("hash")
                or ""
            ).strip()
        else:
            trade_id = str(raw_id or "").strip()
        if trade_id and trade_id not in trade_ids:
            trade_ids.append(trade_id)
    return trade_ids


def _normalize_polymarket_hash(value: object) -> str:
    return str(value or "").strip().lower()


def _safe_optional_decimal_from_value(value: object) -> Optional[Decimal]:
    try:
        return _optional_decimal_from_value(value, "trade_fill")
    except ValueError:
        return None


def _raise_for_polymarket_submit_response(response: object) -> None:
    from strategies.order_submission import record_order_response
    record_order_response(response)
    if not isinstance(response, dict):
        return
    success = response.get("success")
    status = str(response.get("status") or "").strip().lower()
    error_text = response.get("errorMsg") or response.get("error")
    if success is False:
        raise ValueError(
            normalize_prediction_market_submit_error(
                error_text or response.get("message") or response
            )
        )
    if error_text or status in {"failed", "rejected", "error"}:
        raise ValueError(normalize_prediction_market_submit_error(error_text or response))


def _coerce_float(value: object) -> Optional[float]:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if numeric != numeric or numeric in (float("inf"), float("-inf")):
        return None
    return numeric


def _plain_clob_payload(value: object) -> object:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {key: _plain_clob_payload(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_plain_clob_payload(item) for item in value]
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        return _plain_clob_payload(to_dict())
    return value


def _decimal_to_plain_text(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _collateral_base_units_to_amount(value: object) -> Decimal:
    try:
        amount = Decimal(str(value or "0"))
    except (InvalidOperation, TypeError, ValueError):
        return DECIMAL_ZERO
    if not amount.is_finite():
        return DECIMAL_ZERO
    return amount / POLYMARKET_COLLATERAL_BASE_UNITS


def _normalize_user_address(account: dict) -> str:
    return str(
        account.get("funder")
        or account.get("proxy_wallet")
        or account.get("proxyWallet")
        or account.get("address")
        or account.get("wallet")
        or ""
    ).strip()


def _mask_address(value: object) -> str:
    text = str(value or "").strip()
    if len(text) <= 12:
        return text or "-"
    return f"{text[:6]}...{text[-4:]}"


def _normalize_reference_price_type(raw_price_type: object) -> str:
    normalized = str(raw_price_type or "LAST").strip().upper()
    if normalized in {"LAST", "MID", "BEST_BID", "BEST_ASK"}:
        return normalized
    raise ValueError(fi18n("ui.backend.text.pm_price_type_supported_values"))


class PolymarketPredictionMarketProvider(PredictionMarketProviderBase):
    provider_id = "polymarket"
    display_name = "Polymarket"

    def _get_accounts(self) -> Dict[str, dict]:
        return load_polymarket_accounts()

    def _build_public_client(
        self,
        account_id: Optional[str] = None,
        *,
        timeout_seconds: float = 10.0,
        log_tag: str = "",
    ) -> PolymarketPublicHttpClient:
        account = self._get_accounts().get(account_id or "")
        host = account["host"] if account else DEFAULT_POLYMARKET_HOST
        return PolymarketPublicHttpClient(host, timeout_seconds=timeout_seconds, log_tag=log_tag)

    def _build_parse_public_client(self, account_id: Optional[str] = None) -> PolymarketPublicHttpClient:
        return self._build_public_client(
            account_id,
            timeout_seconds=POLYMARKET_PARSE_TIMEOUT_SECONDS,
            log_tag=PM_PARSE_LOG_TAG,
        )

    def get_catalog_summary(self) -> PredictionMarketProviderSummary:
        auth_type_map = {
            0: "EOA",
            1: "Magic",
            2: "Proxy",
        }
        accounts = [
            PredictionMarketProviderAccountSummary(
                id=account_id,
                label=account["label"],
                can_submit=bool(account.get("can_submit")),
                auth_type_label=(
                    "Deposit Wallet"
                    if account.get("funder")
                    else auth_type_map.get(account.get("signature_type"), fi18n("ui.backend.text.not_explicitly_set"))
                ),
            )
            for account_id, account in self._get_accounts().items()
        ]
        return PredictionMarketProviderSummary(
            id=self.provider_id,
            label=self.display_name,
            description=fi18n("ui.backend.text.pm_provider_description"),
            input_hint=fi18n("ui.backend.text.pm_provider_input_hint"),
            accounts=accounts,
        )

    def get_account_summary(
        self,
        account_id: Optional[str],
    ) -> Optional[PredictionMarketProviderAccountSummary]:
        if not account_id:
            return None
        account = self._get_accounts().get(account_id)
        if not account:
            return None
        return PredictionMarketProviderAccountSummary(
            id=account_id,
            label=account["label"],
            can_submit=bool(account.get("can_submit")),
            auth_type_label=(
                "Deposit Wallet"
                if account.get("funder")
                else (
                    str(account.get("signature_type"))
                    if account.get("signature_type") is not None
                    else fi18n("ui.backend.text.not_explicitly_set")
                )
            ),
        )

    def _normalize_outcome(self, raw_outcome: object) -> str:
        normalized = str(raw_outcome or "").strip().upper()
        if normalized in {"YES", "Y"}:
            return "YES"
        if normalized in {"NO", "N"}:
            return "NO"
        return ""

    def _parse_json_string_array(self, raw_value: object) -> list[str]:
        if isinstance(raw_value, list):
            return [str(item or "").strip() for item in raw_value if str(item or "").strip()]
        if isinstance(raw_value, str):
            text = raw_value.strip()
            if not text:
                return []
            try:
                parsed = json.loads(text)
            except Exception:
                return [text]
            if isinstance(parsed, list):
                return [str(item or "").strip() for item in parsed if str(item or "").strip()]
        return []

    def _resolve_token_outcome_view(
        self,
        *,
        token_id: str,
        market_payload: Optional[dict],
        selected_outcome: object,
    ) -> Tuple[str, bool]:
        normalized_outcome = self._normalize_outcome(selected_outcome)
        token_id_text = str(token_id or "").strip()
        token_ids = self._parse_json_string_array((market_payload or {}).get("clobTokenIds"))
        outcomes = self._parse_json_string_array((market_payload or {}).get("outcomes"))

        token_index = -1
        for idx, candidate_token_id in enumerate(token_ids):
            if str(candidate_token_id or "").strip() == token_id_text:
                token_index = idx
                break

        if token_index >= 0:
            inferred_outcome = self._normalize_outcome(outcomes[token_index] if token_index < len(outcomes) else "")
            if inferred_outcome:
                normalized_outcome = inferred_outcome
            if len(token_ids) >= 2:
                return normalized_outcome, token_index == 1

        return normalized_outcome, normalized_outcome == "NO"

    def _extract_event_market_slugs_from_url(self, raw_identifier: str) -> Tuple[str, str]:
        parsed = urlparse(raw_identifier)
        host = str(parsed.netloc or "").strip().lower()
        if host != "polymarket.com" and not host.endswith(".polymarket.com"):
            raise ValueError(fi18n("ui.backend.text.pm_detail_url_must_be_polymarket"))

        path_parts = [unquote(part).strip() for part in str(parsed.path or "").split("/") if part.strip()]
        if path_parts and path_parts[0].lower() in POLYMARKET_LOCALES:
            path_parts = path_parts[1:]
        if len(path_parts) >= 2 and path_parts[0].lower() == "combos" and path_parts[1].lower() in {"sports", "esports"}:
            path_parts = path_parts[1:]
        query_market_slug = str(parse_qs(parsed.query).get("marketSlug", [""])[0]).strip()
        if len(path_parts) == 4 and [part.lower() for part in path_parts[:2]] == ["tech", "compute"]:
            gpu = path_parts[2].lower()
            period = re.fullmatch(r"([a-z]{3})-(\d{4})", path_parts[3].lower())
            months = {
                "jan": "january", "feb": "february", "mar": "march",
                "apr": "april", "may": "may", "jun": "june",
                "jul": "july", "aug": "august", "sep": "september",
                "oct": "october", "nov": "november", "dec": "december",
            }
            if re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", gpu) and period and period[1] in months:
                return f"{gpu}-average-rental-price-in-{months[period[1]]}-{period[2]}", query_market_slug
        if len(path_parts) >= 2 and path_parts[0].lower() == "event":
            event_slug = str(path_parts[1] or "").strip()
            market_slug = str(path_parts[2] or "").strip() if len(path_parts) >= 3 else query_market_slug
            if event_slug:
                return event_slug, market_slug
        if len(path_parts) >= 3 and path_parts[0].lower() in {"sports", "esports"}:
            # Sports and esports paths include sport and league categories; the last segment identifies the full event.
            return path_parts[-1], query_market_slug
        raise ValueError(fi18n("ui.backend.text.pm_detail_url_market_identifier_missing"))

    def _fetch_market_by_slug(self, market_slug: str, account_id: Optional[str] = None) -> dict:
        public_client = self._build_public_client(account_id)
        try:
            payload = public_client.get_market_by_slug(market_slug)
            return payload
        except requests.HTTPError as exc:
            response = exc.response
            if response is not None and response.status_code == 404:
                try:
                    payload = public_client.get_event_by_slug(market_slug)
                    return payload
                except Exception:
                    pass
                raise ValueError(fi18n("ui.backend.text.pm_market_slug_not_found")) from exc
            raise

    def _fetch_market_by_slug_direct(
        self,
        market_slug: str,
        account_id: Optional[str] = None,
        *,
        public_client: Optional[PolymarketPublicHttpClient] = None,
    ) -> dict:
        public_client = public_client or self._build_public_client(account_id)
        return public_client.get_market_by_slug(market_slug)

    def _fetch_event_by_slug(
        self,
        event_slug: str,
        account_id: Optional[str] = None,
        *,
        public_client: Optional[PolymarketPublicHttpClient] = None,
    ) -> dict:
        public_client = public_client or self._build_public_client(account_id)
        return public_client.get_event_by_slug(event_slug)

    def _normalize_display_text(self, raw_value: object) -> str:
        text = str(raw_value or "").strip().lower()
        if not text:
            return ""
        text = re.sub(r"[-_/]+", " ", text)
        text = re.sub(r"\s+", " ", text)
        return text.strip()

    def _build_market_parser_rows(
        self,
        markets: list[dict],
        *,
        event_slug: str = "",
        event_title: str = "",
    ) -> list[dict]:
        rows: list[dict] = []
        for market_index, market_payload in enumerate(markets):
            if not isinstance(market_payload, dict):
                continue
            outcomes = self._parse_json_string_array(market_payload.get("outcomes"))
            token_ids = self._parse_json_string_array(market_payload.get("clobTokenIds"))
            if not outcomes or not token_ids:
                continue

            market_label_raw = (
                market_payload.get("groupItemTitle")
                or market_payload.get("question")
                or market_payload.get("slug")
                or event_title
                or event_slug
            )
            market_label_display = self._normalize_display_text(market_label_raw)
            market_question = str(market_payload.get("question") or event_title or event_slug).strip()
            market_slug = str(market_payload.get("slug") or "").strip()

            for outcome_index, (outcome_raw, token_id_raw) in enumerate(zip(outcomes, token_ids)):
                token_id = str(token_id_raw or "").strip()
                if not token_id:
                    continue
                rows.append(
                    {
                        "market_index": market_index,
                        "outcome_index": outcome_index,
                        "event_slug": event_slug,
                        "event_title": event_title,
                        "market_slug": market_slug,
                        "market_question": market_question,
                        "market_group_title": str(market_payload.get("groupItemTitle") or "").strip(),
                        "market_group_threshold": market_payload.get("groupItemThreshold"),
                        "market_label_display": market_label_display,
                        "outcome_label_display": self._normalize_display_text(outcome_raw),
                        "outcome_label_raw": str(outcome_raw or "").strip(),
                        "token_id": token_id,
                    }
                )
        return rows

    def _build_token_market_parser_response(
        self,
        token_id: str,
        account_id: Optional[str],
    ) -> PredictionMarketParsedTokenListResponse:
        public_client = self._build_parse_public_client(account_id)
        market_rows = public_client.get_market_by_token_id(token_id)
        market_payload = market_rows[0] if isinstance(market_rows, list) and market_rows else {}
        if not isinstance(market_payload, dict):
            market_payload = {}

        market_slug = str(market_payload.get("slug") or "").strip()
        market_question = str(market_payload.get("question") or market_slug or token_id).strip()
        market_label_display = self._normalize_display_text(
            market_question or market_payload.get("groupItemTitle") or token_id
        )
        outcomes = self._parse_json_string_array(market_payload.get("outcomes"))
        token_ids = self._parse_json_string_array(market_payload.get("clobTokenIds"))

        rows = self._build_market_parser_rows(
            [market_payload] if market_payload else [],
            event_slug=market_slug or token_id,
            event_title=market_question,
        )

        if rows:
            for row in rows:
                row["market_label_display"] = market_label_display
            return PredictionMarketParsedTokenListResponse(
                event_slug=market_slug or token_id,
                event_title=market_question,
                count=len(rows),
                items=[PredictionMarketParsedTokenRow(**row) for row in rows],
            )

        selected_outcome = ""
        selected_outcome_display = ""
        selected_token_id = token_id
        for idx, candidate_token_id in enumerate(token_ids):
            if str(candidate_token_id or "").strip() != token_id:
                continue
            if idx < len(outcomes):
                selected_outcome = self._normalize_outcome(outcomes[idx])
                selected_outcome_display = self._normalize_display_text(outcomes[idx])
            break

        if not selected_outcome:
            resolved = self._resolve_from_token_id(token_id, account_id, None)
            selected_outcome = self._normalize_outcome(resolved.selected_outcome)
            selected_outcome_display = str(resolved.outcome_label_display or "").strip()
            market_label_display = str(resolved.market_label_display or market_label_display).strip()
            market_slug = str(resolved.market_slug or market_slug).strip()

        return PredictionMarketParsedTokenListResponse(
            event_slug=market_slug or token_id,
            event_title=market_question,
            count=1,
            items=[
                PredictionMarketParsedTokenRow(
                    market_index=0,
                    outcome_index=0,
                    event_slug=market_slug or token_id,
                    event_title=market_question,
                    market_slug=market_slug,
                    market_question=market_question,
                    market_group_title=str(market_payload.get("groupItemTitle") or "").strip(),
                    market_group_threshold=market_payload.get("groupItemThreshold"),
                    market_label_display=market_label_display,
                    outcome_label_display=selected_outcome_display or selected_outcome.lower(),
                    outcome_label_raw=selected_outcome or selected_outcome_display,
                    token_id=selected_token_id,
                )
            ],
        )

    def _resolve_from_market_slug(
        self,
        market_slug: str,
        account_id: Optional[str],
        outcome: str,
    ) -> PredictionMarketResolvedInstrument:
        market_payload = self._fetch_market_by_slug(market_slug, account_id)
        return self._resolve_from_market_payload(market_payload, market_slug, outcome)

    def _resolve_from_market_payload(
        self,
        market_payload: dict,
        market_slug: str,
        outcome: str,
    ) -> PredictionMarketResolvedInstrument:
        normalized_outcome = self._normalize_outcome(outcome)
        if not normalized_outcome:
            raise ValueError(fi18n("ui.backend.text.pm_market_slug_outcome_required"))

        outcomes = self._parse_json_string_array(market_payload.get("outcomes"))
        token_ids = self._parse_json_string_array(market_payload.get("clobTokenIds"))

        if len(outcomes) < 2 or len(token_ids) < 2:
            raise ValueError(fi18n("ui.backend.text.pm_market_token_payload_incomplete"))

        outcome_to_token = {}
        for idx, outcome_label in enumerate(outcomes):
            normalized_label = self._normalize_outcome(outcome_label)
            if not normalized_label or idx >= len(token_ids):
                continue
            outcome_to_token[normalized_label] = token_ids[idx]

        token_id = str(outcome_to_token.get(normalized_outcome) or "").strip()
        if not token_id and len(token_ids) >= 2:
            fallback_index = 0 if normalized_outcome == "YES" else 1
            if fallback_index < len(token_ids):
                token_id = str(token_ids[fallback_index]).strip()
        if not token_id:
            raise ValueError(fi18n("ui.backend.text.pm_market_outcome_token_missing", {"p0": normalized_outcome}))

        market_question = str(market_payload.get("question") or market_payload.get("slug") or market_slug).strip()
        market_label_display = self._normalize_display_text(
            market_payload.get("groupItemTitle") or market_question or market_slug
        )
        return PredictionMarketResolvedInstrument(
            provider_id=self.provider_id,
            label=f"{market_question} [{normalized_outcome}]",
            token_id=token_id,
            market_ref=str(market_payload.get("conditionId") or "").strip(),
            market_slug=str(market_payload.get("slug") or market_slug).strip(),
            condition_id=str(market_payload.get("conditionId") or "").strip(),
            selected_outcome=normalized_outcome,
            market_label_display=market_label_display,
            outcome_label_display=normalized_outcome.lower(),
            outcome_label_raw=normalized_outcome,
        )

    def _resolve_from_event_market_slug(
        self,
        event_slug: str,
        market_slug: str,
        account_id: Optional[str],
        outcome: str,
    ) -> PredictionMarketResolvedInstrument:
        market_payload = self._fetch_market_by_slug_direct(
            market_slug,
            account_id,
            public_client=self._build_parse_public_client(account_id),
        )
        return self._resolve_from_market_payload(market_payload, market_slug, outcome)

    def _resolve_from_token_id(
        self,
        token_id: str,
        account_id: Optional[str],
        outcome: Optional[str],
    ) -> PredictionMarketResolvedInstrument:
        public_client = self._build_public_client(account_id)
        rows = public_client.get_market_by_token_id(token_id)
        if not isinstance(rows, list) or not rows:
            return PredictionMarketResolvedInstrument(
                provider_id=self.provider_id,
                label=token_id,
                token_id=token_id,
                market_ref="",
                selected_outcome=self._normalize_outcome(outcome),
            )

        market_payload = rows[0] if isinstance(rows[0], dict) else {}
        market_slug = str(market_payload.get("slug") or "").strip()
        market_question = str(market_payload.get("question") or market_slug or token_id).strip()
        outcomes = self._parse_json_string_array(market_payload.get("outcomes"))
        token_ids = self._parse_json_string_array(market_payload.get("clobTokenIds"))
        selected_outcome = self._normalize_outcome(outcome)
        outcome_label_raw = ""
        outcome_label_display = ""
        if not selected_outcome:
            for idx, candidate_token_id in enumerate(token_ids):
                if str(candidate_token_id or "").strip() != token_id:
                    continue
                if idx < len(outcomes):
                    selected_outcome = self._normalize_outcome(outcomes[idx])
                    outcome_label_raw = str(outcomes[idx] or "").strip()
                    outcome_label_display = self._normalize_display_text(outcomes[idx])
                break
        elif selected_outcome:
            for idx, candidate_token_id in enumerate(token_ids):
                if str(candidate_token_id or "").strip() != token_id:
                    continue
                if idx < len(outcomes):
                    outcome_label_raw = str(outcomes[idx] or "").strip()
                    outcome_label_display = self._normalize_display_text(outcomes[idx])
                break

        market_label_display = self._normalize_display_text(
            market_question or market_payload.get("groupItemTitle") or market_slug
        )

        return PredictionMarketResolvedInstrument(
            provider_id=self.provider_id,
            label=f"{market_question} [{outcome_label_raw or selected_outcome or token_id}]",
            token_id=token_id,
            market_ref=str(market_payload.get("conditionId") or "").strip(),
            market_slug=market_slug,
            condition_id=str(market_payload.get("conditionId") or "").strip(),
            selected_outcome=selected_outcome,
            market_label_display=market_label_display,
            outcome_label_display=outcome_label_display,
            outcome_label_raw=outcome_label_raw,
        )

    def resolve_instrument_identifier(
        self,
        raw_identifier: str,
        account_id: Optional[str] = None,
        outcome: Optional[str] = None,
    ) -> PredictionMarketResolvedInstrument:
        identifier_text = str(raw_identifier or "").strip()
        if not identifier_text:
            raise ValueError(fi18n("ui.backend.text.pm_event_identifier_required"))

        if TOKEN_ID_PATTERN.fullmatch(identifier_text):
            return self._resolve_from_token_id(identifier_text, account_id, outcome)

        if identifier_text.lower().startswith("http://") or identifier_text.lower().startswith("https://"):
            event_slug, market_slug = self._extract_event_market_slugs_from_url(identifier_text)
            if market_slug:
                return self._resolve_from_event_market_slug(event_slug, market_slug, account_id, outcome or "")
            market_slug = event_slug
            return self._resolve_from_market_slug(market_slug, account_id, outcome or "")

        if MARKET_SLUG_PATTERN.fullmatch(identifier_text):
            return self._resolve_from_market_slug(identifier_text, account_id, outcome or "")

        raise ValueError(fi18n("ui.backend.text.pm_event_identifier_supported_formats"))

    def parse_event_markets(
        self,
        raw_identifier: str,
        account_id: Optional[str] = None,
    ) -> PredictionMarketParsedTokenListResponse:
        total_started_at = time.perf_counter()
        identifier_text = str(raw_identifier or "").strip()
        _pm_parse_log(
            log_message(
                'predictionmarkets_providers_polymarket_provider.parse_event_markets_14',
                f"{account_id or '-'}",
                f"{_short_pm_parse_text(identifier_text)}",
            )
        )
        if not identifier_text:
            _pm_parse_log(log_message('predictionmarkets_providers_polymarket_provider.parse_event_markets_13'))
            raise ValueError(fi18n("ui.backend.text.pm_specific_market_required"))

        if TOKEN_ID_PATTERN.fullmatch(identifier_text):
            _pm_parse_log(log_message('predictionmarkets_providers_polymarket_provider.parse_event_markets_12'))
            response = self._build_token_market_parser_response(identifier_text, account_id)
            _pm_parse_log(
                log_message(
                    'predictionmarkets_providers_polymarket_provider.parse_event_markets_11',
                    f"{response.count}",
                    f"{int((time.perf_counter() - total_started_at) * 1000)}",
                )
            )
            return response

        detail_market_slug = ""
        if identifier_text.lower().startswith("http://") or identifier_text.lower().startswith("https://"):
            event_slug, detail_market_slug = self._extract_event_market_slugs_from_url(identifier_text)
            _pm_parse_log(
                log_message(
                    'predictionmarkets_providers_polymarket_provider.parse_event_markets_10',
                    f"{event_slug or '-'}",
                    f"{detail_market_slug or '-'}",
                )
            )
        else:
            event_slug = identifier_text
            _pm_parse_log(log_message('predictionmarkets_providers_polymarket_provider.parse_event_markets_09', f"{event_slug}"))

        if detail_market_slug:
            parse_public_client = self._build_parse_public_client(account_id)
            market_started_at = time.perf_counter()
            _pm_parse_log(
                log_message(
                    'predictionmarkets_providers_polymarket_provider.parse_event_markets_08',
                    f"{event_slug}",
                    f"{detail_market_slug}",
                )
            )
            market_payload = self._fetch_market_by_slug_direct(
                detail_market_slug,
                account_id,
                public_client=parse_public_client,
            )
            _pm_parse_log(
                log_message(
                    'predictionmarkets_providers_polymarket_provider.parse_event_markets_07',
                    f"{detail_market_slug}",
                    f"{int((time.perf_counter() - market_started_at) * 1000)}",
                )
            )

            resolved_event_slug = str(event_slug or detail_market_slug).strip()
            market_question = str(
                market_payload.get("question")
                or market_payload.get("groupItemTitle")
                or detail_market_slug
            ).strip()
            rows = self._build_market_parser_rows(
                [market_payload],
                event_slug=resolved_event_slug,
                event_title=market_question,
            )
            _pm_parse_log(
                log_message(
                    'predictionmarkets_providers_polymarket_provider.parse_event_markets_06',
                    f"{resolved_event_slug}",
                    f"{detail_market_slug}",
                    f"{len(rows)}",
                    f"{int((time.perf_counter() - total_started_at) * 1000)}",
                )
            )
            return PredictionMarketParsedTokenListResponse(
                event_slug=resolved_event_slug,
                event_title=market_question,
                count=len(rows),
                items=[PredictionMarketParsedTokenRow(**row) for row in rows],
            )

        try:
            parse_public_client = self._build_parse_public_client(account_id)
            event_started_at = time.perf_counter()
            _pm_parse_log(log_message('predictionmarkets_providers_polymarket_provider.parse_event_markets_05', f"{event_slug}"))
            event_payload = self._fetch_event_by_slug(
                event_slug,
                account_id,
                public_client=parse_public_client,
            )
            _pm_parse_log(
                log_message(
                    'predictionmarkets_providers_polymarket_provider.parse_event_markets_04',
                    f"{event_slug}",
                    f"{len(event_payload.get('markets') or []) if isinstance(event_payload, dict) else '-'}",
                    f"{int((time.perf_counter() - event_started_at) * 1000)}",
                )
            )
            resolved_event_slug = str(event_payload.get("slug") or event_slug).strip()
            event_title = str(event_payload.get("title") or event_payload.get("question") or event_slug).strip()
            rows = self._build_market_parser_rows(
                event_payload.get("markets") or [],
                event_slug=resolved_event_slug,
                event_title=event_title,
            )
        except Exception:
            _pm_parse_log(
                log_message(
                    'predictionmarkets_providers_polymarket_provider.parse_event_markets_03',
                    f"{event_slug}",
                    f"{int((time.perf_counter() - event_started_at) * 1000)}",
                )
            )
            market_started_at = time.perf_counter()
            market_payload = self._fetch_market_by_slug_direct(
                event_slug,
                account_id,
                public_client=parse_public_client,
            )
            _pm_parse_log(
                log_message(
                    'predictionmarkets_providers_polymarket_provider.parse_event_markets_02',
                    f"{event_slug}",
                    f"{int((time.perf_counter() - market_started_at) * 1000)}",
                )
            )
            resolved_event_slug = str(market_payload.get("slug") or event_slug).strip()
            event_title = str(
                market_payload.get("question")
                or market_payload.get("groupItemTitle")
                or resolved_event_slug
            ).strip()
            rows = self._build_market_parser_rows(
                [market_payload],
                event_slug=resolved_event_slug,
                event_title=event_title,
            )
        _pm_parse_log(
            log_message(
                'predictionmarkets_providers_polymarket_provider.parse_event_markets_01',
                f"{resolved_event_slug}",
                f"{len(rows)}",
                f"{int((time.perf_counter() - total_started_at) * 1000)}",
            )
        )
        return PredictionMarketParsedTokenListResponse(
            event_slug=resolved_event_slug,
            event_title=event_title,
            count=len(rows),
            items=[PredictionMarketParsedTokenRow(**row) for row in rows],
        )

    def _normalize_book_levels(self, raw_levels: list, *, descending: bool) -> list:
        levels = []
        for raw_level in raw_levels or []:
            if isinstance(raw_level, dict):
                level = dict(raw_level)
            else:
                level = dict(getattr(raw_level, "__dict__", {}) or {})
            try:
                price = _decimal_from_value(level.get("price"), "price")
                size = _decimal_from_value(level.get("size"), "size")
            except Exception:
                continue
            if price <= DECIMAL_ZERO or size <= DECIMAL_ZERO:
                continue
            level["price"] = format(price, "f")
            level["size"] = format(size, "f")
            levels.append(level)
        return sorted(
            levels,
            key=lambda item: _decimal_from_value(item.get("price"), "price"),
            reverse=descending,
        )

    def _normalize_order_book(self, raw_book: dict, token_id: Optional[str] = None, account_id: Optional[str] = None) -> dict:
        bids = self._normalize_book_levels(raw_book.get("bids") or [], descending=True)
        asks = self._normalize_book_levels(raw_book.get("asks") or [], descending=False)
        tick_size = None
        if token_id:
            try:
                public_client = self._build_public_client(account_id)
                tick_size = _decimal_from_value(public_client.get_tick_size(token_id), "tick_size")
            except Exception:
                tick_size = None
        if tick_size is None:
            tick_size = _decimal_from_value(raw_book.get("tick_size") or "0.01", "tick_size")
        min_order_size = _decimal_from_value(
            raw_book.get("min_order_size") or "0",
            "min_order_size",
        )
        last_trade_price = raw_book.get("last_trade_price")

        best_bid = _decimal_from_value(bids[0]["price"], "best_bid") if bids else None
        best_ask = _decimal_from_value(asks[0]["price"], "best_ask") if asks else None
        midpoint = None
        if best_bid is not None and best_ask is not None and best_bid <= best_ask:
            midpoint = (best_bid + best_ask) / Decimal("2")

        return {
            "market_ref": str(raw_book.get("market") or "").strip(),
            "bids": bids,
            "asks": asks,
            "best_bid": best_bid,
            "best_ask": best_ask,
            "midpoint": midpoint,
            "last_trade_price": _decimal_from_value(last_trade_price, "last_trade_price")
            if last_trade_price not in (None, "")
            else None,
            "tick_size": tick_size,
            "min_order_size": min_order_size,
            "neg_risk": bool(raw_book.get("neg_risk")),
        }

    def _parse_gamma_datetime(self, raw_value: object) -> Optional[datetime]:
        if raw_value in (None, ""):
            return None
        if isinstance(raw_value, (int, float)):
            timestamp = float(raw_value)
            if timestamp > 100000000000:
                timestamp = timestamp / 1000
            return datetime.fromtimestamp(timestamp, tz=timezone.utc)

        text = str(raw_value or "").strip()
        if not text:
            return None
        if re.fullmatch(r"\d{10,13}", text):
            timestamp = float(text)
            if timestamp > 100000000000:
                timestamp = timestamp / 1000
            return datetime.fromtimestamp(timestamp, tz=timezone.utc)

        normalized = text.replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(normalized)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)

    def _extract_end_at_from_payload(self, payload: object) -> Optional[datetime]:
        if not isinstance(payload, dict):
            return None

        for key in (
            "endDate",
            "endDateIso",
            "endDateISO",
            "end_date",
            "end_date_iso",
            "endDatetime",
            "endTime",
            "expiration",
            "expiry",
            "closedTime",
        ):
            parsed = self._parse_gamma_datetime(payload.get(key))
            if parsed is not None:
                return parsed

        nested_event = payload.get("event")
        parsed = self._extract_end_at_from_payload(nested_event)
        if parsed is not None:
            return parsed

        nested_events = payload.get("events")
        if isinstance(nested_events, list):
            for item in nested_events:
                parsed = self._extract_end_at_from_payload(item)
                if parsed is not None:
                    return parsed
        return None

    def _resolve_market_end_at(self, market_payload: dict, account_id: Optional[str]) -> Optional[datetime]:
        end_at = self._extract_end_at_from_payload(market_payload)
        if end_at is not None:
            return end_at

        event_slug = str(
            market_payload.get("eventSlug")
            or market_payload.get("event_slug")
            or market_payload.get("slug")
            or ""
        ).strip()
        if not event_slug:
            return None
        try:
            event_payload = self._fetch_event_by_slug(event_slug, account_id)
        except Exception:
            return None
        return self._extract_end_at_from_payload(event_payload)

    def build_yield_snapshot(
        self,
        token_id: str,
        amount: Optional[object] = None,
        account_id: Optional[str] = None,
    ) -> dict:
        token_id_text = str(token_id or "").strip()
        if not TOKEN_ID_PATTERN.fullmatch(token_id_text):
            raise ValueError(fi18n("ui.backend.text.pm_token_id_invalid"))

        public_client = self._build_public_client(account_id)
        market_rows = public_client.get_market_by_token_id(token_id_text)
        market_payload = market_rows[0] if isinstance(market_rows, list) and market_rows else {}
        if not isinstance(market_payload, dict):
            market_payload = {}

        order_book = self._normalize_order_book(
            public_client.get_order_book(token_id_text),
            token_id_text,
            account_id,
        )
        best_ask = order_book["best_ask"]
        if best_ask is None or best_ask <= DECIMAL_ZERO:
            raise ValueError(fi18n("ui.backend.text.pm_token_best_ask_unavailable"))

        end_at = self._resolve_market_end_at(market_payload, account_id)
        if end_at is None:
            raise ValueError(fi18n("ui.backend.text.pm_token_end_time_unavailable"))

        amount_decimal = None
        if amount not in (None, ""):
            amount_decimal = _decimal_from_value(amount, fi18n("ui.backend.text.pm_expected_allocation"))
            if amount_decimal <= DECIMAL_ZERO:
                raise ValueError(fi18n("ui.backend.text.pm_expected_allocation_must_be_positive"))

        if amount_decimal is not None:
            estimated_shares, average_price, worst_price = self._estimate_market_buy(
                order_book["asks"],
                amount_decimal,
            )
            basis_cost = amount_decimal
            basis_profit = estimated_shares - amount_decimal
        else:
            estimated_shares = Decimal("1")
            average_price = None
            worst_price = best_ask
            basis_cost = best_ask
            basis_profit = Decimal("1") - best_ask

        outcomes = self._parse_json_string_array(market_payload.get("outcomes"))
        token_ids = self._parse_json_string_array(market_payload.get("clobTokenIds"))
        outcome_label_display = ""
        outcome_label_raw = ""
        for idx, candidate_token_id in enumerate(token_ids):
            if str(candidate_token_id or "").strip() != token_id_text:
                continue
            if idx < len(outcomes):
                outcome_label_raw = str(outcomes[idx] or "").strip()
                outcome_label_display = self._normalize_display_text(outcomes[idx])
            break

        ask_levels = []
        for level in order_book["asks"]:
            price = _decimal_from_value(level.get("price"), "ask_price")
            size = _decimal_from_value(level.get("size"), "ask_size")
            ask_levels.append(
                {
                    "price": _decimal_to_float(price),
                    "size": _decimal_to_float(size),
                    "notional": _decimal_to_float(price * size),
                }
            )

        market_question = str(market_payload.get("question") or market_payload.get("slug") or "").strip()
        market_label_display = self._normalize_display_text(
            market_payload.get("groupItemTitle") or market_question or token_id_text
        )

        return {
            "provider_id": self.provider_id,
            "token_id": token_id_text,
            "market_slug": str(market_payload.get("slug") or "").strip(),
            "condition_id": str(market_payload.get("conditionId") or "").strip(),
            "market_question": market_question,
            "market_label_display": market_label_display,
            "outcome_label_display": outcome_label_display,
            "outcome_label_raw": outcome_label_raw,
            "best_ask": _decimal_to_float(best_ask),
            "estimated_average_price": _decimal_to_float(average_price),
            "estimated_shares": _decimal_to_float(estimated_shares),
            "estimated_cost": _decimal_to_float(amount_decimal),
            "worst_ask_price": _decimal_to_float(worst_price),
            "basis_cost": _decimal_to_float(basis_cost),
            "basis_profit": _decimal_to_float(basis_profit),
            "settlement_price": 1,
            "end_at": end_at.isoformat(),
            "end_at_ts": int(end_at.timestamp()),
            "ask_levels": ask_levels,
        }

    def fetch_market_snapshot(
        self,
        token_id: str,
        account_id: Optional[str] = None,
    ) -> PredictionMarketMarketSnapshot:
        public_client = self._build_public_client(account_id)
        order_book = self._normalize_order_book(public_client.get_order_book(token_id), token_id, account_id)
        return PredictionMarketMarketSnapshot(
            best_bid=_decimal_to_float(order_book["best_bid"]),
            best_ask=_decimal_to_float(order_book["best_ask"]),
            midpoint=_decimal_to_float(order_book["midpoint"]),
            last_trade_price=_decimal_to_float(order_book["last_trade_price"]),
            tick_size=_decimal_to_float(order_book["tick_size"]),
            min_order_size=_decimal_to_float(order_book["min_order_size"]),
            neg_risk=order_book["neg_risk"],
        )

    def fetch_reference_price(
        self,
        token_id: str,
        account_id: Optional[str] = None,
        price_type: str = "LAST",
        market_slug: Optional[str] = None,
        selected_outcome: Optional[str] = None,
    ) -> dict:
        public_client = self._build_public_client(account_id)
        normalized_price_type = _normalize_reference_price_type(price_type)

        if normalized_price_type == "MID":
            midpoint_payload = public_client.get_midpoint(token_id)
            midpoint_raw = None
            for key in ("mid", "mid_price", "midpoint"):
                if isinstance(midpoint_payload, dict) and midpoint_payload.get(key) not in (None, ""):
                    midpoint_raw = midpoint_payload.get(key)
                    break
            if midpoint_raw in (None, ""):
                raise ValueError(fi18n("ui.backend.text.pm_reference_price_unavailable", {"p0": normalized_price_type}))
            midpoint = _decimal_from_value(midpoint_raw, "midpoint")
            if midpoint <= DECIMAL_ZERO:
                raise ValueError(fi18n("ui.backend.text.pm_reference_price_unavailable", {"p0": normalized_price_type}))
            return {
                "token_id": token_id,
                "reference_price": float(midpoint),
                "price_type": normalized_price_type,
                "selected_outcome": self._normalize_outcome(selected_outcome),
                "selected_source": "midpoint",
                "best_bid": None,
                "best_ask": None,
                "midpoint": float(midpoint),
                "last_trade_price": None,
            }

        market_payload = None
        if market_slug:
            try:
                market_payload = self._fetch_market_by_slug(market_slug, account_id)
            except Exception as exc:
                pass

        order_book = None
        if market_payload is None:
            order_book = self._normalize_order_book(public_client.get_order_book(token_id), token_id, account_id)

        last_trade_payload = public_client.get_last_trade_price(token_id)
        last_trade_raw = (
            last_trade_payload.get("price")
            if isinstance(last_trade_payload, dict)
            else last_trade_payload
        )
        last_trade_price = None
        if last_trade_raw not in (None, ""):
            last_trade_price = _decimal_from_value(last_trade_raw, "last_trade_price")

        selected_best_bid = None
        selected_best_ask = None
        selected_last_trade_price = None
        source_name = ""

        if market_payload is not None:
            normalized_outcome, should_invert_market_prices = self._resolve_token_outcome_view(
                token_id=token_id,
                market_payload=market_payload,
                selected_outcome=selected_outcome,
            )
            base_best_bid = _optional_decimal_from_value(market_payload.get("bestBid"), "bestBid")
            base_best_ask = _optional_decimal_from_value(market_payload.get("bestAsk"), "bestAsk")
            base_last_trade_price = _optional_decimal_from_value(
                market_payload.get("lastTradePrice"),
                "lastTradePrice",
            )

            if should_invert_market_prices:
                selected_best_bid = Decimal("1") - base_best_ask if base_best_ask is not None else None
                selected_best_ask = Decimal("1") - base_best_bid if base_best_bid is not None else None
                selected_last_trade_price = (
                    Decimal("1") - base_last_trade_price if base_last_trade_price is not None else None
                )
            else:
                selected_best_bid = base_best_bid
                selected_best_ask = base_best_ask
                selected_last_trade_price = base_last_trade_price

            source_name = "gamma_market"
        else:
            normalized_outcome = self._normalize_outcome(selected_outcome)
            if normalized_price_type == "LAST":
                selected_last_trade_price = last_trade_price or order_book["last_trade_price"]
                source_name = "last_trade_price"
            elif normalized_price_type == "BEST_BID":
                selected_best_bid = order_book["best_bid"]
                source_name = "best_bid"
            else:
                selected_best_ask = order_book["best_ask"]
                source_name = "best_ask"

        if market_payload is not None:
            if normalized_price_type == "LAST":
                reference_price = selected_last_trade_price
            elif normalized_price_type == "BEST_BID":
                reference_price = selected_best_bid
            else:
                reference_price = selected_best_ask
        else:
            reference_price = (
                selected_last_trade_price
                if normalized_price_type == "LAST"
                else selected_best_bid
                if normalized_price_type == "BEST_BID"
                else selected_best_ask
            )

        if reference_price is None or reference_price <= DECIMAL_ZERO:
            raise ValueError(fi18n("ui.backend.text.pm_reference_price_unavailable", {"p0": normalized_price_type}))
        return {
            "token_id": token_id,
            "reference_price": float(reference_price),
            "price_type": normalized_price_type,
            "selected_outcome": normalized_outcome,
            "selected_source": source_name,
            "best_bid": _decimal_to_float(selected_best_bid if selected_best_bid is not None else order_book["best_bid"]),
            "best_ask": _decimal_to_float(selected_best_ask if selected_best_ask is not None else order_book["best_ask"]),
            "midpoint": _decimal_to_float(order_book["midpoint"]) if order_book is not None else None,
            "last_trade_price": _decimal_to_float(
                selected_last_trade_price if selected_last_trade_price is not None else (last_trade_price or order_book["last_trade_price"])
            ),
        }

    def build_runtime_snapshot(self, account_id: Optional[str] = None, *, scene: str = "") -> dict:
        scene_text = normalize_runtime_scene(scene, default=SCENE_MANUAL_REFRESH)
        accounts = self._get_accounts()
        if account_id:
            account = accounts.get(account_id)
            if account is None:
                return {"account_id": account_id, "items": []}
            selected_accounts = {account_id: account}
        else:
            selected_accounts = accounts

        items = []
        now_iso = datetime.now(timezone.utc).isoformat()

        for selected_account_id, account in selected_accounts.items():
            user_address = _normalize_user_address(account)
            if not user_address:
                continue

            public_client = self._build_public_client(selected_account_id)
            try:
                positions_payload = public_client.get_user_positions(user_address)
            except Exception:
                positions_payload = []
            try:
                value_payload = public_client.get_user_value(user_address)
            except Exception:
                value_payload = []

            if not isinstance(positions_payload, list):
                positions_payload = []

            value_summary = []
            account_value_total = None
            if isinstance(value_payload, dict):
                value_summary = [value_payload]
                account_value_total = _coerce_float(value_payload.get("value"))

            pm_rows = []
            for row in positions_payload:
                if not isinstance(row, dict):
                    continue
                token_id = str(row.get("token_id") or "").strip()
                if not token_id:
                    continue
                market_question = str(
                    row.get("title")
                    or row.get("question")
                    or row.get("market")
                    or row.get("slug")
                    or token_id
                ).strip()
                outcome = self._normalize_outcome(
                    row.get("outcome") or row.get("side") or row.get("answer") or ""
                )
                size_numeric = _coerce_float(row.get("current_size"))
                avg_price_numeric = _coerce_float(row.get("avg_price"))
                current_price_numeric = _coerce_float(row.get("current_price"))
                try:
                    last_trade_payload = public_client.get_last_trade_price(token_id)
                except Exception:
                    last_trade_payload = {}
                last_trade_numeric = _coerce_float(
                    last_trade_payload.get("price")
                    if isinstance(last_trade_payload, dict)
                    else last_trade_payload
                )
                if last_trade_numeric is not None and last_trade_numeric > 0:
                    current_price_numeric = last_trade_numeric
                current_value_numeric = _coerce_float(row.get("current_value"))
                if current_price_numeric is None and size_numeric not in (None, 0):
                    if current_value_numeric is not None and size_numeric:
                        current_price_numeric = current_value_numeric / size_numeric
                if current_price_numeric is None and avg_price_numeric is not None:
                    current_price_numeric = avg_price_numeric
                if current_value_numeric is None and current_price_numeric is not None and size_numeric is not None:
                    current_value_numeric = current_price_numeric * size_numeric

                market_slug = str(row.get("slug") or "").strip()
                event_slug = str(row.get("event_slug") or "").strip()
                condition_id = str(row.get("condition_id") or "").strip()
                outcome_index = row.get("outcome_index")
                opposite_outcome = str(row.get("opposite_outcome") or "").strip()
                opposite_asset = str(row.get("opposite_token_id") or "").strip()
                negative_risk = bool(row.get("negative_risk"))
                display_symbol = f"{market_question} [{outcome or '--'}]"

                pm_rows.append(
                    {
                        "position_key": token_id,
                        "token_id": token_id,
                        "market_type": "PM",
                        "symbol": token_id,
                        "quote_currency": "",
                        "hyperliquid_dex_type": "",
                        "display_symbol": display_symbol,
                        "market_title": market_question,
                        "market_slug": market_slug,
                        "event_slug": event_slug,
                        "condition_id": condition_id,
                        "outcome_index": outcome_index,
                        "opposite_outcome": opposite_outcome,
                        "opposite_asset": opposite_asset,
                        "negative_risk": negative_risk,
                        "position_size": size_numeric if size_numeric is not None and size_numeric > 0 else 0.0,
                        "long": size_numeric if size_numeric is not None and size_numeric > 0 else 0.0,
                        "short": 0.0,
                        "avg_price": avg_price_numeric if avg_price_numeric is not None and avg_price_numeric > 0 else 0.0,
                        "long_entry": avg_price_numeric if avg_price_numeric is not None and avg_price_numeric > 0 else 0.0,
                        "short_entry": 0.0,
                        "current_price": current_price_numeric if current_price_numeric is not None and current_price_numeric > 0 else 0.0,
                        "last_trade_price": last_trade_numeric if last_trade_numeric is not None and last_trade_numeric > 0 else (
                            current_price_numeric if current_price_numeric is not None and current_price_numeric > 0 else 0.0
                        ),
                        "midpoint": current_price_numeric if current_price_numeric is not None and current_price_numeric > 0 else 0.0,
                        "current_value": current_value_numeric if current_value_numeric is not None and current_value_numeric > 0 else 0.0,
                        "value": current_value_numeric if current_value_numeric is not None and current_value_numeric > 0 else 0.0,
                        "updated_at": now_iso,
                        "updated_scene": scene_text,
                        "event_identifier": token_id,
                        "market_identifier": market_slug or event_slug or token_id,
                        "market_ref": condition_id,
                        "outcome": outcome or "YES",
                        "balance_allowance": {
                            "user": user_address,
                            "balance": current_value_numeric if current_value_numeric is not None else 0.0,
                            "collateral": current_value_numeric if current_value_numeric is not None else 0.0,
                            "value": current_value_numeric if current_value_numeric is not None else 0.0,
                        },
                    }
                )

            asset_balances = []
            balance_error = ""
            try:
                sdk_modules = self._load_sdk_modules()
                asset_balances = self._fetch_collateral_asset_balances(
                    account,
                    sdk_modules,
                    now_iso,
                    scene=scene_text,
                )
            except Exception as exc:
                balance_error = normalize_prediction_market_submit_error(exc) or str(exc)

            items.append(
                {
                    "account_id": f"polymarket/{selected_account_id}",
                    "exchange": "polymarket",
                    "account": selected_account_id,
                    "account_desc": account["label"],
                    "local_account_is_demo": False,
                    "markets": {
                        "PM": {
                            "bucket_key": f"PM|{selected_account_id}",
                            "exchange": "polymarket",
                            "account": selected_account_id,
                            "market_type": "PM",
                            "activation_enabled": True,
                            "client_status": "CONNECTED",
                            "client_connected": True,
                            "client_last_connected_at": now_iso,
                            "client_last_disconnected_at": None,
                            "client_last_scene": scene_text,
                            "refresh_status": "IDLE",
                            "refresh_in_flight": False,
                            "last_refresh_scene": scene_text,
                            "last_refresh_started_at": now_iso,
                            "last_refresh_finished_at": now_iso,
                            "last_refresh_cost_ms": 0,
                            "last_position_count": len(pm_rows),
                            "asset_balances": asset_balances,
                            "last_balance_count": len(asset_balances),
                            "balance_refresh_status": "ERROR" if balance_error else "IDLE",
                            "last_balance_error": balance_error,
                            "last_balance_error_at": now_iso if balance_error else None,
                            "last_balance_finished_at": now_iso,
                            "position_count": len(pm_rows),
                            "position_value_total": account_value_total if account_value_total is not None else 0.0,
                            "value_summary": value_summary,
                            "last_error": "",
                            "last_error_at": None,
                            "is_busy": False,
                            "positions": pm_rows,
                            "balance_allowance": value_summary[0] if value_summary else {},
                        }
                    },
                }
            )

        return {
            "updated_at": now_iso,
            "refresh_interval_minutes": 5,
            "items": items,
        }

    def build_positions_runtime_summary(self) -> dict:
        runtime = self.build_runtime_snapshot()
        return runtime

    def build_subscriptions_runtime_summary(self) -> dict:
        runtime = self.build_runtime_snapshot()
        items = []
        for account_item in runtime.get("items") or []:
            markets = account_item.get("markets") or {}
            pm_bucket = markets.get("PM") or {}
            for row in pm_bucket.get("positions") or []:
                items.append(
                    {
                        "feed_id": f"pm-{account_item.get('account')}-{row.get('position_key')}",
                        "exchange": "polymarket",
                        "market_type": "PM",
                        "price_type": "LAST",
                        "symbol": row.get("display_symbol") or row.get("symbol") or "--",
                        "display_symbol": row.get("display_symbol") or row.get("symbol") or "--",
                        "price_env": "LIVE",
                        "account_name": account_item.get("account_desc") or account_item.get("account"),
                        "account_id": account_item.get("account"),
                        "effective_mode": "REST",
                        "switching_target": "",
                        "direction": row.get("outcome") or "UNKNOWN",
                        "event_identifier": row.get("event_identifier") or row.get("token_id") or row.get("position_key"),
                        "market_identifier": row.get("market_identifier") or row.get("market_slug") or row.get("event_slug"),
                        "current_price": row.get("current_price"),
                        "current_value": row.get("current_value"),
                        "position_size": row.get("position_size"),
                        "position_count": 1,
                        "ref_count": 1,
                        "references": [
                            {
                                "owner_key": account_item.get("account"),
                                "type": "POSITION",
                                "title": row.get("display_symbol") or row.get("symbol") or "--",
                                "detail": f"{row.get('market_identifier') or row.get('market_slug') or row.get('event_identifier') or '--'} / {row.get('outcome') or 'UNKNOWN'}",
                                "count": 1,
                                "direction": row.get("outcome") or "UNKNOWN",
                                "task_id": "",
                                "plan_id": "",
                                "is_temporary": False,
                                "intent": "SAVER",
                            }
                        ],
                    }
                )
        return {
            "updated_at": runtime.get("updated_at") or "",
            "count": len(items),
            "items": items,
        }

    def _validate_validity_type(self, payload: PredictionMarketOrderPreviewRequest) -> None:
        if payload.execution_mode == "LIMIT" and payload.validity_type not in {"GTC", "GTD", "FOK", "FAK"}:
            raise ValueError(fi18n("ui.backend.text.pm_limit_validity_supported_values"))
        if payload.execution_mode == "MARKET" and payload.validity_type not in {"FOK", "FAK"}:
            raise ValueError(fi18n("ui.backend.text.pm_market_validity_supported_values"))
        if payload.post_only and (
            payload.execution_mode != "LIMIT" or payload.validity_type not in {"GTC", "GTD"}
        ):
            raise ValueError(fi18n("ui.backend.text.pm_post_only_validity_supported_values"))

    def _normalize_expiration(
        self,
        payload: PredictionMarketOrderPreviewRequest,
    ) -> Tuple[Optional[str], Optional[int]]:
        if payload.validity_type != "GTD":
            return None, None
        if payload.expire_at is None:
            raise ValueError(fi18n("ui.backend.text.pm_gtd_expiration_required"))

        expire_at = payload.expire_at
        if expire_at.tzinfo is None:
            expire_at = expire_at.replace(tzinfo=timezone.utc)
        else:
            expire_at = expire_at.astimezone(timezone.utc)

        if expire_at <= datetime.now(timezone.utc):
            raise ValueError(fi18n("ui.backend.text.pm_expiration_must_be_future"))

        return expire_at.isoformat(), int(expire_at.timestamp())

    def _validate_limit_price(self, limit_price: Decimal, tick_size: Decimal) -> Decimal:
        max_price = Decimal("1") - tick_size
        if limit_price < tick_size or limit_price > max_price:
            raise ValueError(fi18n("ui.backend.text.pm_price_must_be_between", {"p0": str(tick_size), "p1": str(max_price)}))

        steps = limit_price / tick_size
        if steps != steps.to_integral_value():
            raise ValueError(fi18n("ui.backend.text.pm_limit_price_tick_aligned", {"p0": str(tick_size)}))
        return limit_price

    def _round_market_amount_up(self, value: Decimal) -> Decimal:
        return value.quantize(POLYMARKET_MARKET_AMOUNT_STEP, rounding=ROUND_UP)

    def _round_market_amount_down(self, value: Decimal) -> Decimal:
        return value.quantize(POLYMARKET_MARKET_AMOUNT_STEP, rounding=ROUND_DOWN)

    def _estimate_market_buy(self, asks: list, amount: Decimal) -> Tuple[Decimal, Decimal, Decimal]:
        if not asks:
            raise ValueError(fi18n("ui.backend.text.pm_no_ask_liquidity_for_market_buy"))

        remaining_cash = amount
        acquired_shares = DECIMAL_ZERO
        worst_price = None

        for level in asks:
            level_price = _decimal_from_value(level.get("price"), "ask_price")
            level_size = _decimal_from_value(level.get("size"), "ask_size")
            if level_price <= 0 or level_size <= 0:
                continue

            level_notional = level_price * level_size
            if remaining_cash <= level_notional:
                acquired_shares += remaining_cash / level_price
                worst_price = level_price
                remaining_cash = DECIMAL_ZERO
                break

            acquired_shares += level_size
            remaining_cash -= level_notional
            worst_price = level_price

        if remaining_cash > DECIMAL_ZERO:
            raise ValueError(fi18n("ui.backend.text.pm_ask_depth_insufficient_for_market_buy"))
        if acquired_shares <= DECIMAL_ZERO or worst_price is None:
            raise ValueError(fi18n("ui.backend.text.pm_market_buy_shares_estimate_failed"))

        return acquired_shares, amount / acquired_shares, worst_price

    def _estimate_market_buy_quote_for_shares(self, asks: list, shares: Decimal) -> Tuple[Decimal, Decimal, Decimal]:
        if not asks:
            raise ValueError(fi18n("ui.backend.text.pm_no_ask_liquidity_for_market_buy"))

        remaining_shares = shares
        required_cash = DECIMAL_ZERO
        worst_price = None

        for level in asks:
            level_price = _decimal_from_value(level.get("price"), "ask_price")
            level_size = _decimal_from_value(level.get("size"), "ask_size")
            if level_price <= 0 or level_size <= 0:
                continue

            take_shares = remaining_shares if remaining_shares <= level_size else level_size
            required_cash += take_shares * level_price
            remaining_shares -= take_shares
            worst_price = level_price
            if remaining_shares <= DECIMAL_ZERO:
                break

        if remaining_shares > DECIMAL_ZERO:
            raise ValueError(fi18n("ui.backend.text.pm_ask_depth_insufficient_for_market_buy"))
        if required_cash <= DECIMAL_ZERO or worst_price is None:
            raise ValueError(fi18n("ui.backend.text.pm_market_buy_amount_estimate_failed"))

        return required_cash, required_cash / shares, worst_price

    def _estimate_market_sell(self, bids: list, amount: Decimal) -> Tuple[Decimal, Decimal, Decimal]:
        if not bids:
            raise ValueError(fi18n("ui.backend.text.pm_no_bid_liquidity_for_market_sell"))

        remaining_cash = amount
        sold_shares = DECIMAL_ZERO
        worst_price = None

        for level in bids:
            level_price = _decimal_from_value(level.get("price"), "bid_price")
            level_size = _decimal_from_value(level.get("size"), "bid_size")
            if level_price <= 0 or level_size <= 0:
                continue

            level_notional = level_price * level_size
            if remaining_cash <= level_notional:
                sold_shares += remaining_cash / level_price
                worst_price = level_price
                remaining_cash = DECIMAL_ZERO
                break

            sold_shares += level_size
            remaining_cash -= level_notional
            worst_price = level_price

        if remaining_cash > DECIMAL_ZERO:
            raise ValueError(fi18n("ui.backend.text.pm_bid_depth_insufficient_for_market_sell"))
        if sold_shares <= DECIMAL_ZERO or worst_price is None:
            raise ValueError(fi18n("ui.backend.text.pm_market_sell_shares_estimate_failed"))

        return sold_shares, amount / sold_shares, worst_price

    def _estimate_market_sell_quote_for_shares(self, bids: list, shares: Decimal) -> Tuple[Decimal, Decimal, Decimal]:
        if not bids:
            raise ValueError(fi18n("ui.backend.text.pm_no_bid_liquidity_for_market_sell"))

        remaining_shares = shares
        received_cash = DECIMAL_ZERO
        worst_price = None

        for level in bids:
            level_price = _decimal_from_value(level.get("price"), "bid_price")
            level_size = _decimal_from_value(level.get("size"), "bid_size")
            if level_price <= 0 or level_size <= 0:
                continue

            sell_shares = remaining_shares if remaining_shares <= level_size else level_size
            received_cash += sell_shares * level_price
            remaining_shares -= sell_shares
            worst_price = level_price
            if remaining_shares <= DECIMAL_ZERO:
                break

        if remaining_shares > DECIMAL_ZERO:
            raise ValueError(fi18n("ui.backend.text.pm_bid_depth_insufficient_for_market_sell"))
        if received_cash <= DECIMAL_ZERO or worst_price is None:
            raise ValueError(fi18n("ui.backend.text.pm_market_sell_amount_estimate_failed"))

        return received_cash, received_cash / shares, worst_price

    def preview_order(
        self,
        payload: PredictionMarketOrderPreviewRequest,
    ) -> PredictionMarketOrderPreviewResponse:
        self._validate_validity_type(payload)
        resolved_instrument = self.resolve_instrument_identifier(
            str(payload.instrument.raw_identifier or payload.instrument.token_id or "").strip(),
            payload.account_id,
            outcome=payload.instrument.outcome,
        )
        token_id = resolved_instrument.token_id

        amount = _decimal_from_value(payload.amount, "amount")
        if amount <= DECIMAL_ZERO:
            raise ValueError(fi18n("ui.backend.text.amount_must_be_positive"))

        public_client = self._build_public_client(payload.account_id)
        order_book = self._normalize_order_book(public_client.get_order_book(token_id), token_id, payload.account_id)
        order_mode = normalize_prediction_market_order_mode(payload.order_mode)

        warnings = []
        limit_price = None
        market_price_protection = None
        effective_price = None
        target_plan = None
        target_shares = None
        target_notional = None
        estimated_shares = None
        estimated_notional = None
        market_order_input_amount = None

        if payload.execution_mode == "LIMIT":
            if payload.limit_price is None:
                raise ValueError(fi18n("ui.backend.text.pm_limit_price_required"))
            limit_price = self._validate_limit_price(
                _decimal_from_value(payload.limit_price, "limit_price"),
                order_book["tick_size"],
            )
            effective_price = limit_price
            target_plan = build_prediction_market_target_plan(
                amount=amount,
                order_mode=order_mode,
                reference_price=limit_price,
                tick_size=order_book["tick_size"],
            )
        else:
            if payload.market_price_protection is not None:
                market_price_protection = self._validate_limit_price(
                    _decimal_from_value(payload.market_price_protection, "market_price_protection"),
                    order_book["tick_size"],
                )
            if payload.side == "BUY":
                reference_price = (
                    order_book["best_ask"]
                    or order_book["last_trade_price"]
                    or order_book["midpoint"]
                    or order_book["best_bid"]
                )
            else:
                reference_price = (
                    order_book["best_bid"]
                    or order_book["last_trade_price"]
                    or order_book["midpoint"]
                    or order_book["best_ask"]
                )
            if reference_price is None or reference_price <= DECIMAL_ZERO:
                raise ValueError(fi18n("ui.backend.text.pm_order_book_reference_price_unavailable"))
            effective_price = reference_price
            target_plan = build_prediction_market_target_plan(
                amount=amount,
                order_mode=order_mode,
                reference_price=reference_price,
                tick_size=order_book["tick_size"],
            )

            if payload.side == "BUY":
                if order_mode == "BY_QUOTE":
                    estimated_shares, effective_price, _ = self._estimate_market_buy(
                        order_book["asks"],
                        amount,
                    )
                    target_shares = estimated_shares
                    target_notional = amount
                    estimated_notional = amount
                    market_order_input_amount = amount
                else:
                    required_cash, _, _ = self._estimate_market_buy_quote_for_shares(
                        order_book["asks"],
                        target_plan["target_shares"],
                    )
                    market_order_input_amount = self._round_market_amount_down(required_cash)
                    estimated_shares, effective_price, _ = self._estimate_market_buy(
                        order_book["asks"],
                        market_order_input_amount,
                    )
                    target_shares = target_plan["target_shares"]
                    target_notional = market_order_input_amount
                    estimated_notional = market_order_input_amount
                    if market_order_input_amount < required_cash:
                        warnings.append(
                            fi18n("ui.backend.text.pm_market_buy_by_shares_rounded_down_warning")
                        )
            else:
                if order_mode == "BY_QUOTE":
                    estimated_shares, effective_price, _ = self._estimate_market_sell(
                        order_book["bids"],
                        amount,
                    )
                    market_order_input_amount = self._round_market_amount_up(estimated_shares)
                    estimated_notional, effective_price, _ = self._estimate_market_sell_quote_for_shares(
                        order_book["bids"],
                        market_order_input_amount,
                    )
                    target_shares = market_order_input_amount
                    target_notional = amount
                    if market_order_input_amount > estimated_shares:
                        warnings.append(
                            fi18n("ui.backend.text.pm_market_sell_by_amount_rounded_up_warning")
                        )
                    warnings.append(
                        fi18n("ui.backend.text.pm_market_sell_by_amount_depth_warning")
                    )
                else:
                    estimated_shares = target_plan["target_shares"]
                    estimated_notional, effective_price, _ = self._estimate_market_sell_quote_for_shares(
                        order_book["bids"],
                        estimated_shares,
                    )
                    target_shares = target_plan["target_shares"]
                    target_notional = estimated_notional
                    market_order_input_amount = estimated_shares

        if target_plan is None:
            raise ValueError(fi18n("ui.backend.text.pm_target_shares_calculation_failed"))

        if target_shares is None:
            target_shares = target_plan["target_shares"]
        if target_notional is None:
            target_notional = target_plan["target_notional"]
        if estimated_shares is None:
            estimated_shares = target_shares
        if estimated_notional is None:
            estimated_notional = target_notional

        if target_plan["raw_target_shares"] > target_shares:
            warnings.append(
                fi18n("ui.backend.text.pm_target_shares_rounded_down_tick", {"p0": str(order_book["tick_size"])})
            )

        if estimated_shares <= DECIMAL_ZERO:
            raise ValueError(fi18n("ui.backend.text.pm_estimated_shares_failed"))

        expire_at_iso, expire_at_ts = self._normalize_expiration(payload)

        if payload.execution_mode == "LIMIT" and order_book["best_ask"] is not None:
            if payload.side == "BUY" and effective_price >= order_book["best_ask"]:
                warnings.append(fi18n("ui.backend.text.pm_limit_buy_crosses_best_ask_warning"))
            if (
                payload.side == "SELL"
                and order_book["best_bid"] is not None
                and effective_price <= order_book["best_bid"]
            ):
                warnings.append(fi18n("ui.backend.text.pm_limit_sell_crosses_best_bid_warning"))

        market_snapshot = PredictionMarketMarketSnapshot(
            best_bid=_decimal_to_float(order_book["best_bid"]),
            best_ask=_decimal_to_float(order_book["best_ask"]),
            midpoint=_decimal_to_float(order_book["midpoint"]),
            last_trade_price=_decimal_to_float(order_book["last_trade_price"]),
            tick_size=_decimal_to_float(order_book["tick_size"]),
            min_order_size=_decimal_to_float(order_book["min_order_size"]),
            neg_risk=order_book["neg_risk"],
        )

        return PredictionMarketOrderPreviewResponse(
            provider_id=self.provider_id,
            provider_label=self.display_name,
            instrument=PredictionMarketResolvedInstrument(
                **{
                    **resolved_instrument.model_dump(),
                    "market_ref": resolved_instrument.market_ref or order_book["market_ref"],
                }
            ),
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
            target_shares=float(
                target_shares.quantize(Decimal("0.00000001"), rounding=ROUND_DOWN)
            ),
            target_notional=float(
                target_notional.quantize(Decimal("0.00000001"), rounding=ROUND_DOWN)
            ),
            estimated_shares=float(
                estimated_shares.quantize(Decimal("0.00000001"), rounding=ROUND_DOWN)
            ),
            estimated_notional=float(
                estimated_notional.quantize(Decimal("0.00000001"), rounding=ROUND_DOWN)
            ),
            market_order_input_amount=_decimal_to_float(market_order_input_amount),
            expire_at=expire_at_iso,
            expire_at_ts=expire_at_ts,
            warnings=warnings,
        )

    def _resolve_submit_account(self, account_id: Optional[str]) -> dict:
        accounts = self._get_accounts()
        if account_id:
            account = accounts.get(account_id)
            if account is None:
                raise ValueError(fi18n("ui.backend.text.pm_selected_account_not_found"))
            return account

        if len(accounts) == 1:
            return next(iter(accounts.values()))

        raise ValueError(fi18n("ui.backend.text.pm_account_required"))

    def _load_sdk_modules(self) -> dict:
        try:
            from py_clob_client_v2 import (
                ApiCreds,
                ClobClient,
                MarketOrderArgs,
                OrderArgs,
                OrderType,
                PartialCreateOrderOptions,
                PostOrdersV2Args,
                Side,
                TradeParams,
                BalanceAllowanceParams,
                AssetType,
            )
        except Exception as exc:
            raise ImportError(
                fi18n("ui.backend.text.pm_clob_dependency_missing")
            ) from exc

        return {
            "ClobClient": ClobClient,
            "ApiCreds": ApiCreds,
            "MarketOrderArgs": MarketOrderArgs,
            "OrderArgs": OrderArgs,
            "OrderType": OrderType,
            "PartialCreateOrderOptions": PartialCreateOrderOptions,
            "PostOrdersV2Args": PostOrdersV2Args,
            "Side": Side,
            "TradeParams": TradeParams,
            "BalanceAllowanceParams": BalanceAllowanceParams,
            "AssetType": AssetType,
        }

    def _build_trading_client(self, account: dict, sdk_modules: dict):
        key = account.get("private_key") or None
        if not key:
            raise ValueError(fi18n("ui.backend.text.pm_selected_account_private_key_missing"))

        funder = str(account.get("funder") or "").strip()
        if not funder:
            raise ValueError(fi18n("ui.backend.text.pm_selected_account_local_order_info_pending"))
        signature_type = POLYMARKET_DEPOSIT_WALLET_SIGNATURE_TYPE
        account["signature_type"] = signature_type

        client_kwargs = {
            "host": account["host"],
            "chain_id": account.get("chain_id"),
            "key": key,
            "signature_type": signature_type,
            "funder": funder or None,
        }

        creds = None
        if account.get("api_key") and account.get("api_secret") and account.get("api_passphrase"):
            creds = sdk_modules["ApiCreds"](
                api_key=account["api_key"],
                api_secret=account["api_secret"],
                api_passphrase=account["api_passphrase"],
            )
        else:
            raise ValueError(fi18n("ui.backend.text.pm_selected_account_clob_credentials_pending"))

        client = sdk_modules["ClobClient"](
            **client_kwargs,
            creds=creds,
        )

        return client

    def _fetch_collateral_asset_balances(
        self,
        account: dict,
        sdk_modules: dict,
        updated_at: str,
        *,
        scene: str = "",
    ) -> list:
        scene_text = normalize_runtime_scene(scene, default=SCENE_MANUAL_REFRESH)
        client = self._build_trading_client(account, sdk_modules)
        params_cls = sdk_modules.get("BalanceAllowanceParams")
        asset_type_cls = sdk_modules.get("AssetType")
        if params_cls is None or asset_type_cls is None:
            raise ValueError(fi18n("ui.backend.text.pm_clob_balance_dependency_missing"))

        response = client.get_balance_allowance(
            params_cls(
                asset_type=getattr(asset_type_cls, "COLLATERAL", "COLLATERAL"),
            )
        )
        payload = _plain_clob_payload(response)
        if not isinstance(payload, dict):
            return []

        amount = _collateral_base_units_to_amount(payload.get("balance"))
        if amount <= DECIMAL_ZERO:
            return []
        return [
            {
                "asset": "USDC",
                "amount": _decimal_to_float(amount),
                "amount_text": _decimal_to_plain_text(amount),
                "account_type": "clob_collateral",
                "account_type_label": "CLOB collateral balance",
                "updated_at": updated_at,
                "updated_scene": scene_text,
            }
        ]

    def _extract_signed_order_debug_fields(self, signed_order: object) -> dict:
        if isinstance(signed_order, dict):
            order_payload = signed_order.get("order") if isinstance(signed_order.get("order"), dict) else signed_order
            return {
                "maker": order_payload.get("maker"),
                "signer": order_payload.get("signer"),
                "signature_type": order_payload.get("signatureType"),
                "signature": order_payload.get("signature"),
            }

        return {
            "maker": getattr(signed_order, "maker", None),
            "signer": getattr(signed_order, "signer", None),
            "signature_type": getattr(signed_order, "signatureType", None),
            "signature": getattr(signed_order, "signature", None),
        }

    def _resolve_log_tag(self, log_tag: Optional[str] = None) -> str:
        normalized = str(log_tag or "").strip()
        return normalized if normalized.startswith("PM-") else "PM-CLOB"

    def _set_clob_log_tag(self, log_tag: Optional[str] = None):
        return _POLYMARKET_CLOB_LOG_TAG.set(self._resolve_log_tag(log_tag))

    def _reset_clob_log_tag(self, token) -> None:
        if token is None:
            return
        try:
            _POLYMARKET_CLOB_LOG_TAG.reset(token)
        except Exception:
            pass

    def _log_signed_order_debug(self, *, account: dict, signed_order: object, log_tag: Optional[str] = None) -> None:
        fields = self._extract_signed_order_debug_fields(signed_order)
        signature = str(fields.get("signature") or "")
        dlog(
            self._resolve_log_tag(log_tag),
            log_message(
                'predictionmarkets_providers_polymarket_provider.log_signed_order_debug_01',
                f"{account.get('account_id') or '-'}",
                f"{account.get('signature_type')}",
                f"{fields.get('signature_type')}",
                f"{_mask_address(fields.get('maker'))}",
                f"{_mask_address(fields.get('signer'))}",
                f"{_mask_address(account.get('funder'))}",
                f"{len(signature)}",
            ),
        )

    def _assert_deposit_wallet_signed_order(self, *, account: dict, signed_order: object) -> None:
        funder_addr = str(account.get("funder") or "").strip()
        if not funder_addr:
            return

        fields = self._extract_signed_order_debug_fields(signed_order)
        maker = str(fields.get("maker") or "").strip().lower()
        signer = str(fields.get("signer") or "").strip().lower()
        signature_type = fields.get("signature_type")
        if (
            maker == funder_addr.lower()
            and signer == funder_addr.lower()
            and int(signature_type or 0) == POLYMARKET_DEPOSIT_WALLET_SIGNATURE_TYPE
        ):
            return

        raise ValueError(
            fi18n(
                "ui.backend.text.pm_deposit_wallet_signature_invalid",
                {
                    "p0": signature_type,
                    "p1": _mask_address(fields.get("maker")),
                    "p2": _mask_address(fields.get("signer")),
                    "p3": _mask_address(funder_addr),
                },
            )
        )

    def _update_balance_allowance_for_deposit_wallet(
        self,
        *,
        client: object,
        sdk_modules: dict,
        account: dict,
        token_id: str,
        log_tag: Optional[str] = None,
    ) -> None:
        if not str(account.get("funder") or "").strip():
            return

        params_cls = sdk_modules.get("BalanceAllowanceParams")
        asset_type_cls = sdk_modules.get("AssetType")
        if params_cls is None or asset_type_cls is None:
            return

        update_balance_allowance = getattr(client, "update_balance_allowance", None)
        if not callable(update_balance_allowance):
            return

        try:
            update_balance_allowance(
                params_cls(
                    asset_type=getattr(asset_type_cls, "COLLATERAL", "COLLATERAL"),
                    signature_type=POLYMARKET_DEPOSIT_WALLET_SIGNATURE_TYPE,
                )
            )
            update_balance_allowance(
                params_cls(
                    asset_type=getattr(asset_type_cls, "CONDITIONAL", "CONDITIONAL"),
                    token_id=token_id,
                    signature_type=POLYMARKET_DEPOSIT_WALLET_SIGNATURE_TYPE,
                )
            )
        except Exception as exc:
            error_text = normalize_prediction_market_submit_error(exc)
            dlog(self._resolve_log_tag(log_tag), log_message(
                'predictionmarkets_providers_polymarket_provider.update_balance_allowance_for_deposit_wallet_01',
                f"{error_text}",
            ))

    def _extract_position_token_id(self, row: dict) -> str:
        if not isinstance(row, dict):
            return ""
        return str(row.get("token_id") or "").strip()

    def _extract_position_market_ref(self, row: dict) -> str:
        if not isinstance(row, dict):
            return ""
        return str(row.get("condition_id") or "").strip()

    def resolve_position_market_ref(self, token_id: str, account_id: Optional[str] = None) -> str:
        token_id_text = str(token_id or "").strip()
        if not token_id_text:
            return ""
        public_client = self._build_public_client(account_id)
        market_rows = public_client.get_market_by_token_id(token_id_text)
        if not isinstance(market_rows, list):
            return ""
        for row in market_rows:
            if not isinstance(row, dict):
                continue
            token_ids = self._parse_json_string_array(row.get("clobTokenIds"))
            if token_ids and token_id_text not in token_ids:
                continue
            market_ref = str(row.get("conditionId") or row.get("condition_id") or "").strip()
            if market_ref:
                return market_ref
        return ""

    def get_position_shares(
        self,
        token_id: str,
        account_id: Optional[str] = None,
        market_ref: Optional[str] = None,
    ) -> Decimal:
        account = self._resolve_submit_account(account_id)
        user_address = _normalize_user_address(account)
        if not user_address:
            return DECIMAL_ZERO

        public_client = self._build_public_client(account_id)
        positions_payload = public_client.get_user_positions(user_address, market=market_ref)
        if not isinstance(positions_payload, list):
            return DECIMAL_ZERO

        normalized_token_id = str(token_id or "").strip()
        for row in positions_payload:
            if not isinstance(row, dict):
                continue
            row_token_id = self._extract_position_token_id(row)
            if row_token_id != normalized_token_id:
                continue
            return _decimal_from_value(
                row.get("current_size") or "0",
                "position_size",
            )
        return DECIMAL_ZERO

    def submit_order(
        self,
        payload: PredictionMarketOrderPreviewRequest,
        preview: PredictionMarketOrderPreviewResponse,
        log_tag: Optional[str] = None,
        *, include_fill_snapshot: bool = True,
    ) -> dict:
        clob_log_token = self._set_clob_log_tag(log_tag)
        try:
            account = self._resolve_submit_account(payload.account_id)
            if not account.get("can_submit"):
                raise ValueError(fi18n("ui.backend.text.pm_selected_account_submit_key_missing"))

            sdk_modules = self._load_sdk_modules()
            client = self._build_trading_client(account, sdk_modules)
            sdk_order_type = getattr(sdk_modules["OrderType"], preview.validity_type)
            sdk_side = sdk_modules["Side"].BUY if payload.side == "BUY" else sdk_modules["Side"].SELL
            options = sdk_modules["PartialCreateOrderOptions"](
                tick_size=str(preview.market.tick_size or "0.01"),
                neg_risk=bool(preview.market.neg_risk),
            )

            self._update_balance_allowance_for_deposit_wallet(
                client=client,
                sdk_modules=sdk_modules,
                account=account,
                token_id=preview.instrument.token_id,
                log_tag=log_tag,
            )

            if preview.execution_mode == "LIMIT":
                order_args = sdk_modules["OrderArgs"](
                    token_id=preview.instrument.token_id,
                    price=preview.effective_price,
                    size=preview.target_shares,
                    side=sdk_side,
                    expiration=preview.expire_at_ts or 0,
                )
                signed_order = client.create_order(order_args, options=options)
                self._log_signed_order_debug(account=account, signed_order=signed_order, log_tag=log_tag)
                self._assert_deposit_wallet_signed_order(account=account, signed_order=signed_order)
                from strategies.order_submission import check_submission_cancelled
                check_submission_cancelled()
                response = client.post_order(signed_order, sdk_order_type, bool(preview.post_only))
                _raise_for_polymarket_submit_response(response)
                record_status = "LIVE"
            else:
                market_amount = preview.market_order_input_amount
                if market_amount is None:
                    raise ValueError(fi18n("ui.backend.text.pm_market_order_amount_missing"))
                order_args = sdk_modules["MarketOrderArgs"](
                    token_id=preview.instrument.token_id,
                    amount=market_amount,
                    side=sdk_side,
                    price=preview.market_price_protection or 0,
                    order_type=sdk_order_type,
                )
                signed_order = client.create_market_order(order_args, options=options)
                self._log_signed_order_debug(account=account, signed_order=signed_order, log_tag=log_tag)
                self._assert_deposit_wallet_signed_order(account=account, signed_order=signed_order)
                from strategies.order_submission import check_submission_cancelled
                check_submission_cancelled()
                response = client.post_order(signed_order, sdk_order_type)
                _raise_for_polymarket_submit_response(response)
                record_status = "EXECUTED"

            response_payload = _plain_clob_payload(response)
            provider_order_id = _extract_polymarket_order_id(response_payload) or None
            if include_fill_snapshot and provider_order_id and isinstance(response_payload, dict):
                try:
                    self._attach_polymarket_trade_fill_snapshot(
                        client,
                        sdk_modules,
                        provider_order_id,
                        response_payload,
                    )
                except Exception:
                    pass

            return {
                "record_status": record_status,
                "provider_order_id": provider_order_id,
                "response_excerpt": _stringify_response_excerpt(response_payload),
                "raw_response": response_payload,
            }
        finally:
            self._reset_clob_log_tag(clob_log_token)

    def submit_limit_order_batch(
        self,
        entries: List[Dict[str, object]],
        log_tag: Optional[str] = None,
    ) -> dict:
        clob_log_token = self._set_clob_log_tag(log_tag)
        try:
            if not entries:
                return {"results": [], "raw_response": []}

            first_payload = entries[0].get("payload") if isinstance(entries[0], dict) else None
            account_id = getattr(first_payload, "account_id", None)
            account = self._resolve_submit_account(account_id)
            if not account.get("can_submit"):
                raise ValueError(fi18n("ui.backend.text.pm_selected_account_submit_key_missing"))

            sdk_modules = self._load_sdk_modules()
            client = self._build_trading_client(account, sdk_modules)
            order_type_cls = sdk_modules["OrderType"]
            side_cls = sdk_modules["Side"]
            post_orders_args_cls = sdk_modules["PostOrdersV2Args"]

            token_ids = []
            for entry in entries:
                payload = entry.get("payload") if isinstance(entry, dict) else None
                preview = entry.get("preview") if isinstance(entry, dict) else None
                if payload is None or preview is None:
                    raise ValueError(fi18n('ui.backend.text.provider_submit_limit_order_batch_004'))
                if getattr(payload, "account_id", None) != account_id:
                    raise ValueError(fi18n('ui.backend.text.provider_submit_limit_order_batch_005'))
                if getattr(preview, "execution_mode", "") != "LIMIT":
                    raise ValueError(fi18n('ui.backend.text.provider_submit_limit_order_batch_006'))
                token_id = str(getattr(getattr(preview, "instrument", None), "token_id", "") or "").strip()
                if token_id and token_id not in token_ids:
                    token_ids.append(token_id)

            for token_id in token_ids:
                self._update_balance_allowance_for_deposit_wallet(
                    client=client,
                    sdk_modules=sdk_modules,
                    account=account,
                    token_id=token_id,
                    log_tag=log_tag,
                )

            post_args = []
            for entry in entries:
                payload = entry["payload"]
                preview = entry["preview"]
                sdk_order_type = getattr(order_type_cls, getattr(preview, "validity_type", "GTC"))
                sdk_side = side_cls.BUY if getattr(payload, "side", "") == "BUY" else side_cls.SELL
                options = sdk_modules["PartialCreateOrderOptions"](
                    tick_size=str(getattr(getattr(preview, "market", None), "tick_size", None) or "0.01"),
                    neg_risk=bool(getattr(getattr(preview, "market", None), "neg_risk", False)),
                )
                order_args = sdk_modules["OrderArgs"](
                    token_id=getattr(getattr(preview, "instrument", None), "token_id"),
                    price=getattr(preview, "effective_price"),
                    size=getattr(preview, "target_shares"),
                    side=sdk_side,
                    expiration=getattr(preview, "expire_at_ts", None) or 0,
                )
                signed_order = client.create_order(order_args, options=options)
                self._log_signed_order_debug(account=account, signed_order=signed_order, log_tag=log_tag)
                self._assert_deposit_wallet_signed_order(account=account, signed_order=signed_order)
                post_args.append(post_orders_args_cls(order=signed_order, orderType=sdk_order_type))

            dlog(self._resolve_log_tag(log_tag), log_message(
                'predictionmarkets_providers_polymarket_provider.submit_limit_order_batch_01',
                f"{len(post_args)}",
            ))
            response = client.post_orders(post_args, post_only=True)
            rows = _extract_polymarket_batch_rows(response)
            if len(rows) != len(entries):
                _raise_for_polymarket_submit_response(response)
                raise ValueError(fi18n('ui.backend.text.grid02_prediction_market_semantics_place_grid_limit_orders_001'))

            results = []
            for row in rows:
                result = dict(row)
                result["provider_order_id"] = _extract_polymarket_order_id(row)
                result["response_excerpt"] = _stringify_response_excerpt(row)
                results.append(result)

            return {
                "results": results,
                "raw_response": response,
            }
        finally:
            self._reset_clob_log_tag(clob_log_token)

    def _extract_trade_fill_for_order(self, trade: Dict[str, Any], order_id: str) -> Tuple[Decimal, Decimal, str]:
        order_id_norm = _normalize_polymarket_hash(order_id)
        if not order_id_norm or not isinstance(trade, dict):
            return DECIMAL_ZERO, DECIMAL_ZERO, ""

        trade_price = _safe_optional_decimal_from_value(trade.get("price")) or DECIMAL_ZERO
        taker_order_id = _normalize_polymarket_hash(
            trade.get("taker_order_id")
            or trade.get("takerOrderId")
            or trade.get("taker_order")
            or trade.get("takerOrder")
        )
        if taker_order_id == order_id_norm:
            trade_size = _safe_optional_decimal_from_value(
                trade.get("size")
                or trade.get("amount")
                or trade.get("matched_amount")
                or trade.get("matchedAmount")
                or trade.get("matchedSize"),
            ) or DECIMAL_ZERO
            return trade_size, trade_price, "taker"

        maker_rows = trade.get("maker_orders") or trade.get("makerOrders") or []
        if not isinstance(maker_rows, list):
            return DECIMAL_ZERO, DECIMAL_ZERO, ""
        total_qty = DECIMAL_ZERO
        total_value = DECIMAL_ZERO
        for row in maker_rows:
            if not isinstance(row, dict):
                continue
            maker_order_id = _normalize_polymarket_hash(
                row.get("order_id")
                or row.get("orderId")
                or row.get("id")
                or row.get("hash")
            )
            if maker_order_id != order_id_norm:
                continue
            qty = _safe_optional_decimal_from_value(
                row.get("matched_amount")
                or row.get("matchedAmount")
                or row.get("matchedSize")
                or row.get("size_matched")
                or row.get("sizeMatched")
                or row.get("size")
                or row.get("amount"),
            ) or DECIMAL_ZERO
            price = _safe_optional_decimal_from_value(row.get("price")) or trade_price
            if qty > DECIMAL_ZERO and price > DECIMAL_ZERO:
                total_qty += qty
                total_value += qty * price
        if total_qty > DECIMAL_ZERO and total_value > DECIMAL_ZERO:
            return total_qty, total_value / total_qty, "maker"
        return DECIMAL_ZERO, DECIMAL_ZERO, ""

    def _attach_polymarket_trade_fill_snapshot(self, client: Any, sdk_modules: dict, order_id: str, order_detail: Dict[str, Any]) -> None:
        trade_ids = _extract_polymarket_trade_ids(order_detail)
        trade_params_cls = sdk_modules["TradeParams"]
        if trade_ids:
            queries = [trade_params_cls(id=trade_id) for trade_id in trade_ids]
        else:
            matched_size = _safe_optional_decimal_from_value(order_detail.get("size_matched"))
            if matched_size is None or matched_size <= DECIMAL_ZERO:
                return
            market = str(order_detail.get("market") or "").strip()
            asset_id = str(order_detail.get("asset_id") or "").strip()
            if not market or not asset_id:
                return
            # Trade filters use whole seconds; include the preceding second to cover fills in the order's creation second.
            created_at = int(order_detail["created_at"])
            queries = [trade_params_cls(market=market, asset_id=asset_id, after=max(0, created_at - 1))]
        trade_rows: List[Dict[str, Any]] = []
        seen_trade_ids = set()
        for query in queries:
            response = client.get_trades(query)
            for row in _extract_polymarket_batch_rows(_plain_clob_payload(response)):
                if str(row.get("status") or "").upper() == "FAILED":
                    continue
                qty, _, _ = self._extract_trade_fill_for_order(row, order_id)
                if qty <= DECIMAL_ZERO:
                    continue
                row_id = str(row.get("id") or "").strip()
                if row_id and row_id in seen_trade_ids:
                    continue
                if row_id:
                    seen_trade_ids.add(row_id)
                trade_rows.append(row)
        if not trade_rows:
            return

        total_qty = DECIMAL_ZERO
        total_value = DECIMAL_ZERO
        execution_identities = set()
        for trade in trade_rows:
            qty, price, execution_identity = self._extract_trade_fill_for_order(trade, order_id)
            if qty > DECIMAL_ZERO and price > DECIMAL_ZERO:
                total_qty += qty
                total_value += qty * price
                if execution_identity:
                    execution_identities.add(execution_identity)
        order_detail["trades"] = trade_rows
        if total_qty > DECIMAL_ZERO:
            order_detail["filled_size_from_trades"] = _decimal_to_plain_text(total_qty)
        if total_qty > DECIMAL_ZERO and total_value > DECIMAL_ZERO:
            order_detail["avg_price"] = float(total_value / total_qty)
        if len(execution_identities) == 1:
            order_detail["execution_identity"] = next(iter(execution_identities))
        elif len(execution_identities) > 1:
            order_detail["execution_identity"] = "mixed"

    def get_order_details(
        self,
        order_id: str,
        account_id: Optional[str] = None,
        log_tag: Optional[str] = None,
    ) -> dict:
        clob_log_token = self._set_clob_log_tag(log_tag)
        try:
            account = self._resolve_submit_account(account_id)
            sdk_modules = self._load_sdk_modules()
            client = self._build_trading_client(account, sdk_modules)
            detail = _plain_clob_payload(client.get_order(order_id))
            if isinstance(detail, dict):
                try:
                    self._attach_polymarket_trade_fill_snapshot(client, sdk_modules, order_id, detail)
                except Exception:
                    pass
            return detail
        finally:
            self._reset_clob_log_tag(clob_log_token)

    def cancel_order(
        self,
        order_id: str,
        account_id: Optional[str] = None,
        log_tag: Optional[str] = None,
    ) -> dict:
        clob_log_token = self._set_clob_log_tag(log_tag)
        try:
            account = self._resolve_submit_account(account_id)
            sdk_modules = self._load_sdk_modules()
            client = self._build_trading_client(account, sdk_modules)
            return client.cancel_orders([order_id])
        finally:
            self._reset_clob_log_tag(clob_log_token)

    def cancel_orders(
        self,
        order_ids: List[str],
        account_id: Optional[str] = None,
        log_tag: Optional[str] = None,
    ) -> dict:
        clob_log_token = self._set_clob_log_tag(log_tag)
        try:
            normalized_order_ids = [str(order_id or "").strip() for order_id in order_ids]
            normalized_order_ids = [order_id for order_id in normalized_order_ids if order_id]
            if not normalized_order_ids:
                return {"canceled": [], "not_canceled": {}}
            account = self._resolve_submit_account(account_id)
            sdk_modules = self._load_sdk_modules()
            client = self._build_trading_client(account, sdk_modules)
            dlog(self._resolve_log_tag(log_tag), log_message(
                'predictionmarkets_providers_polymarket_provider.cancel_orders_01',
                f"{len(normalized_order_ids)}",
            ))
            return client.cancel_orders(normalized_order_ids)
        finally:
            self._reset_clob_log_tag(clob_log_token)

    def supports_market_ws(self) -> bool:
        return True

    def get_market_ws_endpoint(self, connection_key: Optional[str] = None) -> str:
        return POLYMARKET_MARKET_WS_URL

    def build_market_ws_subscribe_message(
        self,
        asset_ids: list[str],
        initial: bool = False,
        connection_key: Optional[str] = None,
    ) -> dict:
        if initial:
            return {
                "assets_ids": asset_ids,
                "type": "market",
                "custom_feature_enabled": True,
            }
        return {
            "assets_ids": asset_ids,
            "operation": "subscribe",
            "custom_feature_enabled": True,
        }

    def build_market_ws_unsubscribe_message(
        self,
        asset_ids: list[str],
        connection_key: Optional[str] = None,
    ) -> dict:
        return {
            "assets_ids": asset_ids,
            "operation": "unsubscribe",
        }

    def parse_market_ws_message(self, payload: object, connection_key: Optional[str] = None) -> list[dict]:
        if isinstance(payload, str):
            text = payload.strip().upper()
            if text in {"PING", "PONG"}:
                return []
            return []

        if not isinstance(payload, dict):
            return []

        event_type = str(payload.get("event_type") or payload.get("event") or "").strip()
        if not event_type:
            return []

        updates = []

        if event_type == "price_change":
            price_changes = payload.get("price_changes") or []
            for item in price_changes:
                asset_id = str(item.get("asset_id") or "").strip()
                if not asset_id:
                    continue
                updates.append(
                    {
                        "token_id": asset_id,
                        "best_bid": item.get("best_bid"),
                        "best_ask": item.get("best_ask"),
                    }
                )
            return updates

        if event_type == "last_trade_price":
            asset_id = str(payload.get("asset_id") or "").strip()
            if asset_id:
                updates.append(
                    {
                        "token_id": asset_id,
                        "last_trade_price": payload.get("price"),
                    }
                )
            return updates

        if event_type == "best_bid_ask":
            asset_id = str(payload.get("asset_id") or "").strip()
            if asset_id:
                updates.append(
                    {
                        "token_id": asset_id,
                        "best_bid": payload.get("best_bid"),
                        "best_ask": payload.get("best_ask"),
                    }
                )
            return updates

        if event_type == "book":
            asset_id = str(payload.get("asset_id") or "").strip()
            if not asset_id:
                return []
            bids = payload.get("bids") or []
            asks = payload.get("asks") or []
            best_bid = bids[0].get("price") if bids and isinstance(bids[0], dict) else None
            best_ask = asks[0].get("price") if asks and isinstance(asks[0], dict) else None
            updates.append(
                {
                    "token_id": asset_id,
                    "best_bid": best_bid,
                    "best_ask": best_ask,
                }
            )
            return updates

        return []
