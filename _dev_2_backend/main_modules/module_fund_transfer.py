"""Fund transfers and Earn redemptions."""

from main_app.log_text import log_message
import asyncio
import hashlib
import importlib
import json
import sqlite3
import threading
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, Field, UUID4

from exchanges.core.account import load_account_details
from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules.fund_operation_requests import FundOperationRequests

router = APIRouter()
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
FUND_TRANSFER_EARN_NAME_MAPPINGS_PATH = DATA_DIR / "fund_transfer_earn_name_mappings.json"
FUND_OPERATION_REQUESTS = FundOperationRequests(DATA_DIR / "fund_operation_requests.sqlite3")
FUND_TRANSFER_REQUEST_TIMEOUT_SECONDS = 60
FUND_POST_ACTION_REFRESH_TIMEOUT_SECONDS = 15
FUND_TRANSFER_MAX_CONCURRENCY = 4
FUND_TRANSFER_MAX_CONCURRENCY_PER_EXCHANGE = 2
FUND_TRANSFER_SEMAPHORE_ACQUIRE_TIMEOUT_SECONDS = 2
FUND_TRANSFER_CIRCUIT_BREAKER_FAILURE_THRESHOLD = 3
FUND_TRANSFER_CIRCUIT_BREAKER_OPEN_SECONDS = 10

FUND_TRANSFER_GLOBAL_SEMAPHORE = asyncio.Semaphore(FUND_TRANSFER_MAX_CONCURRENCY)
FUND_TRANSFER_EXCHANGE_SEMAPHORES: Dict[str, asyncio.Semaphore] = {}
FUND_TRANSFER_EXCHANGE_SEMAPHORE_LOCK = threading.Lock()
FUND_TRANSFER_CIRCUIT_STATES: Dict[str, Dict[str, Any]] = {}
FUND_TRANSFER_CIRCUIT_LOCK = threading.Lock()

FUND_ACTION_MESSAGE_KEYS = {
    fi18n('ui.backend.text.module_fund_transfer_text_001'): {
        "rate_limited": "ui.backend.text.fund_action_earn_positions_rate_limited",
        "circuit_open": "ui.backend.text.fund_action_earn_positions_circuit_open",
        "timeout": "ui.backend.text.fund_action_earn_positions_timeout",
    },
    fi18n('ui.backend.text.module_fund_transfer_text_002'): {
        "rate_limited": "ui.backend.text.fund_action_snapshot_rate_limited",
        "circuit_open": "ui.backend.text.fund_action_snapshot_circuit_open",
        "timeout": "ui.backend.text.fund_action_snapshot_timeout",
    },
    fi18n('ui.backend.text.binance_account_assets_transfer_funds_001'): {
        "rate_limited": "ui.backend.text.fund_action_transfer_rate_limited",
        "circuit_open": "ui.backend.text.fund_action_transfer_circuit_open",
        "timeout": "ui.backend.text.fund_action_transfer_timeout",
    },
    fi18n('ui.backend.text.module_fund_transfer_text_003'): {
        "rate_limited": "ui.backend.text.fund_action_earn_redeem_rate_limited",
        "circuit_open": "ui.backend.text.fund_action_earn_redeem_circuit_open",
        "timeout": "ui.backend.text.fund_action_earn_redeem_timeout",
    },
}

EXCHANGE_ALIASES = {
    "binance": "binance",
    "bn": "binance",
    "okx": "okx",
    "bybit": "bybit",
    "bitget": "bitget",
    "gate": "gateio",
    "gateio": "gateio",
    "gate.io": "gateio",
    "hyperliquid": "hyperliquid",
    "hl": "hyperliquid",
}

FUND_TRANSFER_EARN_NAME_MAPPINGS_DEFAULT = {
    "items": [],
}


def _fund_action_message(action_label: str, kind: str, params: Optional[Dict[str, Any]] = None) -> str:
    key = FUND_ACTION_MESSAGE_KEYS.get(str(action_label or "").strip(), {}).get(kind)
    if not key:
        key = "ui.backend.text.fund_action_request_failed"
    return fi18n(key, params)


def _ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _normalize_earn_mapping_exchange_id(value: Any) -> str:
    return _normalize_exchange_id(value)


def _normalize_earn_mapping_activity_id(value: Any) -> str:
    return str(value or "").strip()


def _normalize_earn_mapping_display_name(value: Any) -> str:
    return str(value or "").strip()


def _normalize_earn_name_mappings_state(payload: Any) -> Dict[str, Any]:
    plain = payload if isinstance(payload, dict) else {}
    items = []
    for raw_item in list(plain.get("items") or []):
        if not isinstance(raw_item, dict):
            continue
        exchange_id = str(raw_item.get("exchange") or "").strip().lower()
        activity_id = _normalize_earn_mapping_activity_id(raw_item.get("activityId"))
        display_name = _normalize_earn_mapping_display_name(raw_item.get("displayName"))
        if not exchange_id or not activity_id or not display_name:
            continue
        items.append(
            {
                "exchange": exchange_id,
                "activityId": activity_id,
                "displayName": display_name,
            }
        )
    return {"items": items}


def _load_earn_name_mappings_state() -> Dict[str, Any]:
    if not FUND_TRANSFER_EARN_NAME_MAPPINGS_PATH.exists():
        return dict(FUND_TRANSFER_EARN_NAME_MAPPINGS_DEFAULT)
    try:
        return _normalize_earn_name_mappings_state(
            json.loads(FUND_TRANSFER_EARN_NAME_MAPPINGS_PATH.read_text(encoding="utf-8"))
        )
    except Exception:
        return dict(FUND_TRANSFER_EARN_NAME_MAPPINGS_DEFAULT)


def _save_earn_name_mappings_state(state: Dict[str, Any]) -> Dict[str, Any]:
    normalized = _normalize_earn_name_mappings_state(state)
    _ensure_data_dir()
    FUND_TRANSFER_EARN_NAME_MAPPINGS_PATH.write_text(
        json.dumps(normalized, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return normalized


def _build_earn_name_mapping_lookup(state: Dict[str, Any]) -> Dict[Tuple[str, str], str]:
    lookup: Dict[Tuple[str, str], str] = {}
    for item in list((state or {}).get("items") or []):
        exchange_id = str(item.get("exchange") or "").strip().lower()
        activity_id = _normalize_earn_mapping_activity_id(item.get("activityId"))
        display_name = _normalize_earn_mapping_display_name(item.get("displayName"))
        if not exchange_id or not activity_id or not display_name:
            continue
        lookup[(exchange_id, activity_id)] = display_name
    return lookup


def _resolve_earn_display_name(exchange_id: str, activity_id: Any, fallback_name: Any) -> str:
    normalized_exchange_id = str(exchange_id or "").strip().lower()
    normalized_activity_id = _normalize_earn_mapping_activity_id(activity_id)
    fallback_text = _normalize_earn_mapping_display_name(fallback_name)
    mapping_lookup = _build_earn_name_mapping_lookup(_load_earn_name_mappings_state())
    return mapping_lookup.get((normalized_exchange_id, normalized_activity_id)) or fallback_text


def _apply_earn_display_name_mappings(exchange_id: str, response: Dict[str, Any]) -> Dict[str, Any]:
    normalized_exchange_id = str(exchange_id or "").strip().lower()
    payload = dict(response or {})
    items = []
    for item in list(payload.get("items") or []):
        if not isinstance(item, dict):
            continue
        next_item = dict(item)
        if not _is_earn_category_enabled(normalized_exchange_id, next_item.get("category")):
            continue
        activity_id = _normalize_earn_mapping_activity_id(
            next_item.get("activityId")
            or next_item.get("productId")
            or next_item.get("positionId")
            or next_item.get("tokenIndex")
            or next_item.get("asset")
        )
        next_item["activityId"] = activity_id
        next_item["displayName"] = _resolve_earn_display_name(
            normalized_exchange_id,
            activity_id,
            next_item.get("displayName") or next_item.get("asset") or activity_id,
        )
        items.append(next_item)
    payload["items"] = items
    return payload


def _route(
    from_code: str,
    to_code: str,
    *,
    transfer_type: Optional[str] = None,
    required_fields: Optional[List[str]] = None,
    endpoint: Optional[str] = None,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "from": str(from_code),
        "to": str(to_code),
    }
    if transfer_type:
        payload["transferType"] = str(transfer_type)
    if required_fields:
        payload["requiredFields"] = list(required_fields)
    if endpoint:
        payload["endpoint"] = str(endpoint)
    if notes:
        payload["notes"] = str(notes)
    return payload


def _build_all_distinct_routes(codes: List[str], *, meta_resolver=None) -> List[Dict[str, Any]]:
    routes: List[Dict[str, Any]] = []
    for from_code in codes:
        for to_code in codes:
            if from_code == to_code:
                continue
            meta = dict(meta_resolver(from_code, to_code) or {}) if callable(meta_resolver) else {}
            routes.append(_route(from_code, to_code, **meta))
    return routes


BINANCE_ACCOUNT_TYPES = [
    {"code": "MAIN", "label": fi18n("ui.backend.text.account_type_spot")},
    {"code": "UMFUTURE", "label": fi18n("ui.backend.text.account_type_usd_m_futures")},
    {"code": "CMFUTURE", "label": fi18n("ui.backend.text.account_type_coin_m_futures")},
    {"code": "MARGIN", "label": fi18n("ui.backend.text.account_type_cross_margin")},
    {
        "code": "ISOLATEDMARGIN",
        "label": fi18n("ui.backend.text.account_type_isolated_margin"),
        "notes": fi18n("ui.backend.text.transfer_note_isolated_symbol_required"),
    },
    {"code": "FUNDING", "label": fi18n("ui.backend.text.account_type_funding")},
    {"code": "OPTION", "label": fi18n("ui.backend.text.account_type_option")},
    {"code": "PORTFOLIO_MARGIN", "label": fi18n("ui.backend.text.account_type_portfolio_margin")},
]

BINANCE_TRANSFER_ROUTES = [
    _route("MAIN", "UMFUTURE", transfer_type="MAIN_UMFUTURE"),
    _route("MAIN", "CMFUTURE", transfer_type="MAIN_CMFUTURE"),
    _route("MAIN", "MARGIN", transfer_type="MAIN_MARGIN"),
    _route("UMFUTURE", "MAIN", transfer_type="UMFUTURE_MAIN"),
    _route("UMFUTURE", "MARGIN", transfer_type="UMFUTURE_MARGIN"),
    _route("CMFUTURE", "MAIN", transfer_type="CMFUTURE_MAIN"),
    _route("CMFUTURE", "MARGIN", transfer_type="CMFUTURE_MARGIN"),
    _route("MARGIN", "MAIN", transfer_type="MARGIN_MAIN"),
    _route("MARGIN", "UMFUTURE", transfer_type="MARGIN_UMFUTURE"),
    _route("MARGIN", "CMFUTURE", transfer_type="MARGIN_CMFUTURE"),
    _route("ISOLATEDMARGIN", "MARGIN", transfer_type="ISOLATEDMARGIN_MARGIN", required_fields=["fromSymbol"]),
    _route("MARGIN", "ISOLATEDMARGIN", transfer_type="MARGIN_ISOLATEDMARGIN", required_fields=["toSymbol"]),
    _route(
        "ISOLATEDMARGIN",
        "ISOLATEDMARGIN",
        transfer_type="ISOLATEDMARGIN_ISOLATEDMARGIN",
        required_fields=["fromSymbol", "toSymbol"],
    ),
    _route("MAIN", "FUNDING", transfer_type="MAIN_FUNDING"),
    _route("FUNDING", "MAIN", transfer_type="FUNDING_MAIN"),
    _route("FUNDING", "UMFUTURE", transfer_type="FUNDING_UMFUTURE"),
    _route("UMFUTURE", "FUNDING", transfer_type="UMFUTURE_FUNDING"),
    _route("MARGIN", "FUNDING", transfer_type="MARGIN_FUNDING"),
    _route("FUNDING", "MARGIN", transfer_type="FUNDING_MARGIN"),
    _route("FUNDING", "CMFUTURE", transfer_type="FUNDING_CMFUTURE"),
    _route("CMFUTURE", "FUNDING", transfer_type="CMFUTURE_FUNDING"),
    _route("MAIN", "OPTION", transfer_type="MAIN_OPTION"),
    _route("OPTION", "MAIN", transfer_type="OPTION_MAIN"),
    _route("UMFUTURE", "OPTION", transfer_type="UMFUTURE_OPTION"),
    _route("OPTION", "UMFUTURE", transfer_type="OPTION_UMFUTURE"),
    _route("MARGIN", "OPTION", transfer_type="MARGIN_OPTION"),
    _route("OPTION", "MARGIN", transfer_type="OPTION_MARGIN"),
    _route("FUNDING", "OPTION", transfer_type="FUNDING_OPTION"),
    _route("OPTION", "FUNDING", transfer_type="OPTION_FUNDING"),
    _route("MAIN", "PORTFOLIO_MARGIN", transfer_type="MAIN_PORTFOLIO_MARGIN"),
    _route("PORTFOLIO_MARGIN", "MAIN", transfer_type="PORTFOLIO_MARGIN_MAIN"),
]

OKX_ACCOUNT_TYPES = [
    {"code": "6", "label": fi18n("ui.backend.text.account_type_funding")},
    {"code": "18", "label": fi18n("ui.backend.text.account_type_trading")},
]

OKX_TRANSFER_ROUTES = [
    _route("6", "18", notes=fi18n("ui.backend.text.transfer_note_okx_funding_to_trading")),
    _route("18", "6", notes=fi18n("ui.backend.text.transfer_note_okx_trading_to_funding")),
]

BYBIT_ACCOUNT_TYPES = [
    {"code": "UNIFIED", "label": fi18n("ui.backend.text.account_type_unified_trading")},
    {"code": "FUND", "label": fi18n("ui.backend.text.account_type_funding")},
]

BYBIT_TRANSFER_ROUTES = _build_all_distinct_routes([item["code"] for item in BYBIT_ACCOUNT_TYPES])

BITGET_ACCOUNT_TYPES = [
    {"code": "spot", "label": fi18n("ui.backend.text.account_type_spot_funding")},
    {"code": "p2p", "label": fi18n("ui.backend.text.account_type_funding_p2p")},
    {"code": "crossed_margin", "label": fi18n("ui.backend.text.account_type_cross_margin")},
    {
        "code": "isolated_margin",
        "label": fi18n("ui.backend.text.account_type_isolated_margin"),
        "notes": fi18n("ui.backend.text.transfer_note_isolated_symbol_required"),
    },
    {"code": "usdt_futures", "label": fi18n("ui.backend.text.account_type_usd_m_futures")},
    {"code": "coin_futures", "label": fi18n("ui.backend.text.account_type_coin_m_futures")},
    {"code": "usdc_futures", "label": fi18n("ui.backend.text.account_type_usdc_futures")},
    {"code": "uta", "label": fi18n("ui.backend.text.account_type_unified_trading_uta")},
]


def _bitget_route_meta(from_code: str, to_code: str) -> Dict[str, Any]:
    required_fields: List[str] = []
    if "isolated_margin" in {from_code, to_code}:
        required_fields.append("symbol")
    endpoint = "/api/v3/account/transfer" if "uta" in {from_code, to_code} else "/api/v2/spot/wallet/transfer"
    return {
        "endpoint": endpoint,
        "required_fields": required_fields or None,
    }


BITGET_TRANSFER_ROUTES = _build_all_distinct_routes(
    [item["code"] for item in BITGET_ACCOUNT_TYPES],
    meta_resolver=_bitget_route_meta,
)

GATE_ACCOUNT_TYPES = [
    {"code": "spot", "label": fi18n("ui.backend.text.account_type_spot")},
    {
        "code": "margin",
        "label": fi18n("ui.backend.text.account_type_isolated_margin"),
        "notes": fi18n("ui.backend.text.transfer_note_isolated_currency_pair_required"),
    },
    {
        "code": "futures",
        "label": fi18n("ui.backend.text.account_type_perpetual_futures"),
        "notes": fi18n("ui.backend.text.transfer_note_contract_settle_required"),
    },
    {
        "code": "delivery",
        "label": fi18n("ui.backend.text.account_type_delivery_futures"),
        "notes": fi18n("ui.backend.text.transfer_note_contract_settle_required"),
    },
    {"code": "options", "label": fi18n("ui.backend.text.account_type_option")},
]

GATE_TRANSFER_ROUTES = [
    _route("spot", "margin", required_fields=["currencyPair"]),
    _route("margin", "spot", required_fields=["currencyPair"]),
    _route("spot", "futures", required_fields=["settle"]),
    _route("futures", "spot", required_fields=["settle"]),
    _route("spot", "delivery", required_fields=["settle"]),
    _route("delivery", "spot", required_fields=["settle"]),
    _route("spot", "options"),
    _route("options", "spot"),
]

HYPERLIQUID_ACCOUNT_TYPES = [
    {"code": "UNIFIED", "label": fi18n("ui.app.text.fund_transfer_option_hyperliquid_unified")},
]

TRANSFER_CATALOG: Dict[str, Dict[str, Any]] = {
    "binance": {"accountTypes": BINANCE_ACCOUNT_TYPES, "routes": BINANCE_TRANSFER_ROUTES},
    "okx": {"accountTypes": OKX_ACCOUNT_TYPES, "routes": OKX_TRANSFER_ROUTES},
    "bybit": {"accountTypes": BYBIT_ACCOUNT_TYPES, "routes": BYBIT_TRANSFER_ROUTES},
    "bitget": {"accountTypes": BITGET_ACCOUNT_TYPES, "routes": BITGET_TRANSFER_ROUTES},
    "gateio": {"accountTypes": GATE_ACCOUNT_TYPES, "routes": GATE_TRANSFER_ROUTES},
    "hyperliquid": {"accountTypes": HYPERLIQUID_ACCOUNT_TYPES, "routes": []},
}

EARN_NATURE_FLEXIBLE = "FLEXIBLE"
EARN_NATURE_LOCKED = "LOCKED"

EARN_CATALOG: Dict[str, List[Dict[str, Any]]] = {
    "binance": [
        {
            "code": "FLEXIBLE",
            "label": fi18n("ui.backend.text.earn_label_flexible_simple_earn"),
            "redeemFields": ["productId", "amount|redeemAll"],
        },
        {
            "code": "LOCKED",
            "label": fi18n("ui.backend.text.earn_label_locked_simple_earn"),
            "redeemFields": ["positionId"],
        },
    ],
    "okx": [
        {"code": "SAVINGS", "label": "Simple Earn", "redeemFields": ["asset", "amount", "rate"]},
    ],
    "bybit": [
        {"code": "FlexibleSaving", "label": "Flexible Saving", "redeemFields": ["productId", "amount", "accountType"]},
        {"code": "OnChain", "label": "On-Chain Earn", "redeemFields": ["productId", "amount", "accountType"], "disabled": True, "disabledReason": "onchain"},
    ],
    "bitget": [
        {
            "code": "flexible",
            "label": fi18n("ui.backend.text.earn_label_flexible_savings"),
            "redeemFields": ["productId", "amount", "periodType"],
        },
        {
            "code": "fixed",
            "label": fi18n("ui.backend.text.earn_label_fixed_savings"),
            "redeemFields": ["productId", "amount", "periodType"],
        },
    ],
    "gateio": [
        {"code": "UNI", "label": "Uni Earn", "redeemFields": ["asset", "amount"]},
        {"code": "FIXED_TERM", "label": fi18n("ui.backend.text.earn_label_fixed_term_earn"), "redeemFields": ["orderId"]},
    ],
    "hyperliquid": [
        {"code": "SUPPLY", "label": "Earn Supply", "redeemFields": ["tokenIndex", "amount"]},
    ],
}


def _catalog_code_matches(left: Any, right: Any) -> bool:
    return str(left or "").strip().lower() == str(right or "").strip().lower()


def _enabled_earn_category_codes(exchange_id: str) -> List[str]:
    return [
        str(item.get("code") or "").strip()
        for item in EARN_CATALOG.get(str(exchange_id or "").strip().lower(), [])
        if str(item.get("code") or "").strip() and not bool(item.get("disabled"))
    ]


def _is_earn_category_enabled(exchange_id: str, category: Any) -> bool:
    category_text = str(category or "").strip()
    if not category_text:
        return True
    for item in EARN_CATALOG.get(str(exchange_id or "").strip().lower(), []):
        if _catalog_code_matches(item.get("code"), category_text):
            return not bool(item.get("disabled"))
    return True


def _filter_enabled_earn_categories(exchange_id: str, categories: List[str]) -> List[str]:
    return [category for category in categories if _is_earn_category_enabled(exchange_id, category)]


def _has_fixed_earn_marker(raw_item: Optional[Dict[str, Any]], product_item: Optional[Dict[str, Any]] = None) -> bool:
    sources = [raw_item or {}, product_item or {}]
    for source in sources:
        settlement_time = str(_first_value(source, "settlementTime", "settleTime", "settlement_time") or "").strip()
        if settlement_time:
            return True
        duration = str(_first_value(source, "duration", "term", "period") or "").strip()
        if duration and duration.lower() not in {"0", "flexible", "flex", "current", "open"}:
            return True
    return False


def _resolve_earn_nature(
    exchange_id: str,
    category: Any,
    raw_item: Optional[Dict[str, Any]] = None,
    product_item: Optional[Dict[str, Any]] = None,
) -> str:
    exchange_text = str(exchange_id or "").strip().lower()
    category_text = str(category or "").strip()
    category_upper = category_text.upper()
    category_lower = category_text.lower()
    if exchange_text == "hyperliquid":
        return EARN_NATURE_FLEXIBLE
    if category_upper in {"LOCKED", "FIXED_TERM"} or category_lower == "fixed":
        return EARN_NATURE_LOCKED
    if category_upper in {"FLEXIBLE", "FLEXIBLESAVING", "SAVINGS", "UNI", "SUPPLY"} or category_lower == "flexible":
        if exchange_text == "bybit" and _has_fixed_earn_marker(raw_item, product_item):
            return EARN_NATURE_LOCKED
        return EARN_NATURE_FLEXIBLE
    if _has_fixed_earn_marker(raw_item, product_item):
        return EARN_NATURE_LOCKED
    return EARN_NATURE_FLEXIBLE


def _attach_earn_nature(
    item: Dict[str, Any],
    exchange_id: str,
    *,
    raw_item: Optional[Dict[str, Any]] = None,
    product_item: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    nature = _resolve_earn_nature(exchange_id, item.get("category"), raw_item=raw_item, product_item=product_item)
    item["earnNature"] = nature
    item["earn_nature"] = nature
    return item

FUND_TRANSFER_UI_LAYOUTS: Dict[str, Dict[str, Any]] = {
    "binance": {
        "rows": [
            {"id": "spot", "accountType": "MAIN"},
            {"id": "funding", "accountType": "FUNDING"},
            {"id": "crossed_margin", "accountType": "MARGIN"},
            {"id": "isolated_margin", "accountType": "ISOLATEDMARGIN", "requiresPair": True},
            {"id": "usdt_futures", "accountType": "UMFUTURE"},
            {"id": "coin_futures", "accountType": "CMFUTURE"},
            {"id": "portfolio_margin", "accountType": "PORTFOLIO_MARGIN"},
            {"id": "option", "accountType": "OPTION"},
        ],
        "earnRowId": "earn",
    },
    "okx": {
        "rows": [
            {"id": "funding", "accountType": "6"},
            {"id": "trading", "accountType": "18"},
        ],
        "earnRowId": "earn",
    },
    "bybit": {
        "rows": [
            {"id": "funding", "accountType": "FUND"},
            {"id": "unified", "accountType": "UNIFIED"},
        ],
        "earnRowId": "earn",
    },
    "bitget": {
        "rows": [
            {"id": "spot", "accountType": "spot"},
            {"id": "otc", "accountType": "p2p"},
            {"id": "crossed_margin", "accountType": "crossed_margin"},
            {"id": "isolated_margin", "accountType": "isolated_margin", "requiresPair": True},
            {"id": "usdt_futures", "accountType": "usdt_futures"},
            {"id": "coin_futures", "accountType": "coin_futures"},
            {"id": "usdc_futures", "accountType": "usdc_futures"},
            {"id": "uta", "accountType": "uta"},
        ],
        "earnRowId": "earn",
    },
    "gateio": {
        "rows": [
            {"id": "spot", "accountType": "spot"},
            {"id": "margin", "accountType": "margin", "requiresPair": True},
            {"id": "delivery", "accountType": "delivery"},
            {"id": "btc_perp", "accountType": "futures", "settle": "btc"},
            {"id": "usdt_perp", "accountType": "futures", "settle": "usdt"},
        ],
        "earnRowId": "earn",
    },
    "hyperliquid": {
        "rows": [
            {"id": "unified", "accountType": "UNIFIED"},
        ],
        "earnRowId": "earn",
    },
}

BINANCE_TRANSFER_PATHS = [
    ("MAIN", "UMFUTURE"),
    ("MAIN", "CMFUTURE"),
    ("MAIN", "MARGIN"),
    ("MAIN", "FUNDING"),
    ("MAIN", "OPTION"),
    ("MAIN", "PORTFOLIO_MARGIN"),
    ("UMFUTURE", "MAIN"),
    ("UMFUTURE", "MARGIN"),
    ("UMFUTURE", "FUNDING"),
    ("UMFUTURE", "OPTION"),
    ("CMFUTURE", "MAIN"),
    ("CMFUTURE", "MARGIN"),
    ("CMFUTURE", "FUNDING"),
    ("MARGIN", "MAIN"),
    ("MARGIN", "UMFUTURE"),
    ("MARGIN", "CMFUTURE"),
    ("MARGIN", "FUNDING"),
    ("MARGIN", "OPTION"),
    ("MARGIN", "ISOLATEDMARGIN"),
    ("FUNDING", "MAIN"),
    ("FUNDING", "UMFUTURE"),
    ("FUNDING", "CMFUTURE"),
    ("FUNDING", "MARGIN"),
    ("FUNDING", "OPTION"),
    ("OPTION", "MAIN"),
    ("OPTION", "UMFUTURE"),
    ("OPTION", "MARGIN"),
    ("OPTION", "FUNDING"),
    ("PORTFOLIO_MARGIN", "MAIN"),
    ("ISOLATEDMARGIN", "MARGIN"),
]

GATE_UI_TRANSFER_PATHS = [
    ("spot", "margin"),
    ("margin", "spot"),
    ("spot", "btc_perp"),
    ("btc_perp", "spot"),
    ("spot", "usdt_perp"),
    ("usdt_perp", "spot"),
    ("spot", "delivery"),
    ("delivery", "spot"),
]


class _RequestBase(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class _FundOperationRequest(_RequestBase):
    request_id: UUID4 = Field(alias="requestId")


class FundTransferRequest(_FundOperationRequest):
    exchange: str
    account: str
    asset: str
    amount: str
    from_account_type: str = Field(alias="fromAccountType")
    to_account_type: str = Field(alias="toAccountType")
    from_symbol: Optional[str] = Field(default=None, alias="fromSymbol")
    to_symbol: Optional[str] = Field(default=None, alias="toSymbol")
    symbol: Optional[str] = None
    currency_pair: Optional[str] = Field(default=None, alias="currencyPair")
    settle: Optional[str] = None
    transfer_type: Optional[str] = Field(default=None, alias="transferType")
    client_oid: Optional[str] = Field(default=None, alias="clientOid")


class FundTransferIntentRequest(_FundOperationRequest):
    exchange: str
    account: str
    asset: str
    amount: str
    from_row_id: str = Field(alias="fromRowId")
    to_row_id: str = Field(alias="toRowId")
    pair_slug: Optional[str] = Field(default=None, alias="pairSlug")
    symbol: Optional[str] = None
    currency_pair: Optional[str] = Field(default=None, alias="currencyPair")
    settle: Optional[str] = None


class EarnRedeemRequest(_FundOperationRequest):
    exchange: str
    account: str
    category: Optional[str] = None
    asset: Optional[str] = None
    amount: Optional[str] = None
    product_id: Optional[str] = Field(default=None, alias="productId")
    position_id: Optional[str] = Field(default=None, alias="positionId")
    order_id: Optional[str] = Field(default=None, alias="orderId")
    redeem_all: Optional[bool] = Field(default=None, alias="redeemAll")
    dest_account: Optional[str] = Field(default=None, alias="destAccount")
    account_type: Optional[str] = Field(default=None, alias="accountType")
    validator: Optional[str] = None
    token_index: Optional[str] = Field(default=None, alias="tokenIndex")
    rate: Optional[str] = None
    period_type: Optional[str] = Field(default=None, alias="periodType")
    target_row_id: Optional[str] = Field(default=None, alias="targetRowId")
    pair_slug: Optional[str] = Field(default=None, alias="pairSlug")
    symbol: Optional[str] = None
    currency_pair: Optional[str] = Field(default=None, alias="currencyPair")
    settle: Optional[str] = None


class EarnDisplayNameMappingRequest(_RequestBase):
    exchange: str
    activity_id: str = Field(alias="activityId")
    display_name: str = Field(alias="displayName")


def _normalize_exchange_id(raw_exchange: Any) -> str:
    key = str(raw_exchange or "").strip().lower()
    normalized = EXCHANGE_ALIASES.get(key)
    if not normalized:
        raise ValueError(fi18n("ui.backend.text.exchange_unsupported", {"p0": raw_exchange}))
    return normalized


def _normalize_account_name(raw_account: Any) -> str:
    account = str(raw_account or "").strip()
    if not account:
        raise ValueError(fi18n("ui.backend.text.account_required"))
    return account


def _build_client(exchange_id: str, account_name: str):
    details = dict(load_account_details(exchange_id, account_name) or {})
    if not details:
        raise ValueError(
            fi18n("ui.backend.text.account_config_not_found", {"p0": exchange_id, "p1": account_name})
        )

    api_key = str(details.get("api_key", "") or "").strip()
    secret_key = str(details.get("secret_key", "") or "").strip()
    password = str(details.get("password", "") or "").strip()
    local_demo = bool(details.get("local_account_is_demo", False))

    if exchange_id == "binance":
        client_cls = importlib.import_module("exchanges.native_clients.binance_client").BinanceNativeClient
        return client_cls(api_key=api_key, api_secret=secret_key, market_type="swap", demo=local_demo, testnet=local_demo)
    if exchange_id == "okx":
        client_cls = importlib.import_module("exchanges.native_clients.okx_client").OKXNativeClient
        return client_cls(api_key=api_key, api_secret=secret_key, passphrase=password, market_type="swap", demo=local_demo)
    if exchange_id == "bybit":
        is_demo = bool(details.get("is_demo", False))
        client_cls = importlib.import_module("exchanges.native_clients.bybit_client").BybitNativeClient
        return client_cls(api_key=api_key, api_secret=secret_key, market_type="swap", demo=is_demo, testnet=local_demo and not is_demo)
    if exchange_id == "bitget":
        client_cls = importlib.import_module("exchanges.native_clients.bitget_client").BitgetNativeClient
        return client_cls(
            api_key=api_key,
            api_secret=secret_key,
            passphrase=password,
            market_type="swap",
            demo=bool(details.get("is_testnet", False) or local_demo),
            use_server_time=True,
        )
    if exchange_id == "gateio":
        client_cls = importlib.import_module("exchanges.native_clients.gateio_client").GateIONativeClient
        return client_cls(api_key=api_key, api_secret=secret_key, market_type="swap", demo=local_demo)
    if exchange_id == "hyperliquid":
        client_cls = importlib.import_module("exchanges.native_clients.hyperliquid_client").HyperliquidNativeClient
        return client_cls(
            wallet_address=api_key,
            private_key=secret_key,
            market_type="swap",
            demo=local_demo,
        )
    raise ValueError(fi18n("ui.backend.text.exchange_unsupported", {"p0": exchange_id}))


async def _close_client_safely(client) -> None:
    if client is None:
        return
    close_method = getattr(client, "close", None)
    if callable(close_method):
        try:
            await close_method()
        except Exception:
            pass


async def _with_client(exchange_id: str, account_name: str, handler):
    client = await asyncio.to_thread(_build_client, exchange_id, account_name)
    try:
        return await handler(client)
    finally:
        await _close_client_safely(client)


FUND_TRANSFER_ACCOUNT_ASSETS_MIXIN_MAP: Dict[str, Tuple[str, str]] = {
    "bybit": ("exchanges.native_clients.bybit_account_assets", "BybitAccountAssetsMixin"),
    "bitget": ("exchanges.native_clients.bitget_account_assets", "BitgetAccountAssetsMixin"),
    "gateio": ("exchanges.native_clients.gateio_account_assets", "GateIOAccountAssetsMixin"),
    "hyperliquid": ("exchanges.native_clients.hyperliquid_account_assets", "HyperliquidAccountAssetsMixin"),
}


def _get_account_assets_mixin(exchange_id: str):
    exchange_text = str(exchange_id or "").strip().lower()
    target = FUND_TRANSFER_ACCOUNT_ASSETS_MIXIN_MAP.get(exchange_text)
    if not target:
        raise ValueError(fi18n("ui.backend.text.fund_exchange_unsupported", {"p0": exchange_id}))
    module_name, class_name = target
    module = importlib.import_module(module_name)
    mixin_cls = getattr(module, class_name, None)
    if mixin_cls is None:
        raise ValueError(fi18n("ui.backend.text.fund_assets_mixin_missing", {"p0": exchange_text}))
    return mixin_cls


async def _invoke_account_assets_method(client, exchange_id: str, method_name: str, *args, **kwargs):
    mixin_cls = _get_account_assets_mixin(exchange_id)
    method = getattr(mixin_cls, str(method_name or "").strip(), None)
    if not callable(method):
        raise ValueError(
            fi18n("ui.backend.text.fund_method_missing", {"p0": exchange_id, "p1": method_name})
        )
    result = method(client, *args, **kwargs)
    if asyncio.iscoroutine(result):
        return await result
    return result


def _fund_action_scope_key(exchange_id: str, action_label: str) -> str:
    return f"{str(exchange_id or '').strip().lower()}::{str(action_label or '').strip()}"


def _exchange_semaphore(exchange_id: str) -> asyncio.Semaphore:
    key = str(exchange_id or "").strip().lower()
    with FUND_TRANSFER_EXCHANGE_SEMAPHORE_LOCK:
        semaphore = FUND_TRANSFER_EXCHANGE_SEMAPHORES.get(key)
        if semaphore is None:
            semaphore = asyncio.Semaphore(FUND_TRANSFER_MAX_CONCURRENCY_PER_EXCHANGE)
            FUND_TRANSFER_EXCHANGE_SEMAPHORES[key] = semaphore
        return semaphore


def _is_circuit_countable_exception(exc: Exception) -> bool:
    if isinstance(exc, ValueError):
        return False
    if isinstance(exc, HTTPException):
        return int(exc.status_code or 0) >= 500
    return True


def _current_open_circuit_state(exchange_id: str, action_label: str) -> Optional[Dict[str, Any]]:
    scope_key = _fund_action_scope_key(exchange_id, action_label)
    now_ts = time.time()
    with FUND_TRANSFER_CIRCUIT_LOCK:
        state = FUND_TRANSFER_CIRCUIT_STATES.get(scope_key)
        if not isinstance(state, dict):
            return None
        opened_until_ts = float(state.get("opened_until_ts") or 0.0)
        if opened_until_ts <= now_ts:
            if opened_until_ts > 0:
                FUND_TRANSFER_CIRCUIT_STATES[scope_key] = {
                    "failure_count": 0,
                    "opened_until_ts": 0.0,
                    "last_error": "",
                    "last_failure_at": None,
                }
            return None
        return dict(state)


def _mark_circuit_success(exchange_id: str, action_label: str) -> None:
    scope_key = _fund_action_scope_key(exchange_id, action_label)
    with FUND_TRANSFER_CIRCUIT_LOCK:
        previous = dict(FUND_TRANSFER_CIRCUIT_STATES.get(scope_key) or {})
        if previous.get("failure_count") or previous.get("opened_until_ts"):
            dlog(
                "SYS",
                log_message('main_modules_module_fund_transfer.mark_circuit_success_01', f"{action_label}", f"{exchange_id}"),
            )
        FUND_TRANSFER_CIRCUIT_STATES[scope_key] = {
            "failure_count": 0,
            "opened_until_ts": 0.0,
            "last_error": "",
            "last_failure_at": None,
        }


def _mark_circuit_failure(exchange_id: str, action_label: str, exc: Exception) -> None:
    scope_key = _fund_action_scope_key(exchange_id, action_label)
    now_ts = time.time()
    with FUND_TRANSFER_CIRCUIT_LOCK:
        state = dict(FUND_TRANSFER_CIRCUIT_STATES.get(scope_key) or {})
        next_failure_count = int(state.get("failure_count") or 0) + 1
        next_state = {
            "failure_count": next_failure_count,
            "opened_until_ts": 0.0,
            "last_error": str(exc or "").strip(),
            "last_failure_at": now_ts,
        }
        if next_failure_count >= FUND_TRANSFER_CIRCUIT_BREAKER_FAILURE_THRESHOLD:
            next_state["opened_until_ts"] = now_ts + FUND_TRANSFER_CIRCUIT_BREAKER_OPEN_SECONDS
            dlog(
                "SYS",
                (
                    log_message(
                        'main_modules_module_fund_transfer.mark_circuit_failure_02',
                        f"{action_label}",
                        f"{exchange_id}",
                        f"{next_failure_count}",
                        f"{FUND_TRANSFER_CIRCUIT_BREAKER_OPEN_SECONDS}",
                        f"{next_state['last_error']}",
                    )
                ),
            )
        else:
            dlog(
                "SYS",
                (
                    log_message(
                        'main_modules_module_fund_transfer.mark_circuit_failure_01',
                        f"{action_label}",
                        f"{exchange_id}",
                        f"{next_failure_count}",
                        f"{FUND_TRANSFER_CIRCUIT_BREAKER_FAILURE_THRESHOLD}",
                        f"{next_state['last_error']}",
                    )
                ),
            )
        FUND_TRANSFER_CIRCUIT_STATES[scope_key] = next_state


@asynccontextmanager
async def _fund_request_slots(exchange_id: str, action_label: str, account_name: str):
    global_acquired = False
    exchange_acquired = False
    exchange_semaphore = _exchange_semaphore(exchange_id)
    try:
        await asyncio.wait_for(
            FUND_TRANSFER_GLOBAL_SEMAPHORE.acquire(),
            timeout=FUND_TRANSFER_SEMAPHORE_ACQUIRE_TIMEOUT_SECONDS,
        )
        global_acquired = True
        await asyncio.wait_for(
            exchange_semaphore.acquire(),
            timeout=FUND_TRANSFER_SEMAPHORE_ACQUIRE_TIMEOUT_SECONDS,
        )
        exchange_acquired = True
        yield
    except asyncio.TimeoutError as exc:
        if exchange_acquired:
            raise
        dlog(
            "SYS",
            (
                log_message(
                    'main_modules_module_fund_transfer.fund_request_slots_01',
                    f"{action_label}",
                    f"{exchange_id}",
                    f"{account_name}",
                    f"{FUND_TRANSFER_SEMAPHORE_ACQUIRE_TIMEOUT_SECONDS}",
                )
            ),
        )
        raise HTTPException(status_code=429, detail=_fund_action_message(action_label, "rate_limited")) from exc
    finally:
        if exchange_acquired:
            exchange_semaphore.release()
        if global_acquired:
            FUND_TRANSFER_GLOBAL_SEMAPHORE.release()


async def _run_guarded(operation, *, action_label: str, exchange_id: str, account_name: str, timeout=None):
    circuit_state = _current_open_circuit_state(exchange_id, action_label)
    if circuit_state:
        retry_after_seconds = max(
            1,
            int(float(circuit_state.get("opened_until_ts") or 0.0) - time.time()),
        )
        dlog(
            "SYS",
            (
                log_message(
                    'main_modules_module_fund_transfer.run_guarded_02',
                    f"{action_label}",
                    f"{exchange_id}",
                    f"{account_name}",
                    f"{retry_after_seconds}",
                )
            ),
        )
        raise HTTPException(
            status_code=503,
            detail=_fund_action_message(
                action_label,
                "circuit_open",
                {"p0": retry_after_seconds},
            ),
        )
    if timeout is None:
        timeout = FUND_TRANSFER_REQUEST_TIMEOUT_SECONDS
    try:
        async with _fund_request_slots(exchange_id, action_label, account_name):
            result = await asyncio.wait_for(operation(), timeout=timeout)
        _mark_circuit_success(exchange_id, action_label)
        return result
    except asyncio.TimeoutError as exc:
        dlog(
            "SYS",
            (
                log_message(
                    'main_modules_module_fund_transfer.run_guarded_01',
                    f"{action_label}",
                    f"{exchange_id}",
                    f"{account_name}",
                    f"{timeout}",
                )
            ),
        )
        timeout_exc = HTTPException(
            status_code=504,
            detail=_fund_action_message(action_label, "timeout"),
        )
        _mark_circuit_failure(exchange_id, action_label, timeout_exc)
        raise timeout_exc from exc
    except Exception as exc:
        if _is_circuit_countable_exception(exc):
            _mark_circuit_failure(exchange_id, action_label, exc)
        raise


@dataclass
class _FundOperation:
    completed_steps: int = 0
    step_in_flight: bool = False

    async def run_step(self, operation, *args, **kwargs):
        self.step_in_flight = True
        response = await operation(*args, **kwargs)
        if isinstance(response, dict) and response.get("success") is False:
            self.step_in_flight = False
            raise HTTPException(400, detail={"code": "fund_submission_failed"})
        self.completed_steps += 1
        self.step_in_flight = False
        return response


async def _run_fund_operation(payload, exchange_id, account_name, action_label, handler):
    request_id = str(payload.request_id)
    fingerprint = hashlib.sha256(
        payload.model_dump_json(exclude={"request_id"}).encode("utf-8")
        + type(payload).__name__.encode("utf-8")
    ).hexdigest()
    try:
        previous = await asyncio.to_thread(FUND_OPERATION_REQUESTS.claim, request_id, fingerprint)
    except (OSError, sqlite3.Error) as exc:
        _fund_log(log_message("main_modules_module_fund_transfer.claim_request_01", request_id, str(exc)))
        raise HTTPException(503, detail={"code": "fund_submission_failed", "requestId": request_id}) from exc
    if previous is not None:
        existing, outcome = previous
        if existing != fingerprint:
            raise HTTPException(409, detail={"code": "fund_request_id_conflict", "requestId": request_id})
        if outcome is None:
            raise HTTPException(409, detail={"code": "fund_outcome_unknown", "requestId": request_id})
        status, body = outcome
        if status != 200:
            raise HTTPException(status, detail=body)
        return body

    progress = _FundOperation()
    confirmed = None

    async def execute(client):
        nonlocal confirmed
        result = await handler(client, progress)
        confirmed = {
            "success": not result.get("partialSuccess", False),
            "exchange": exchange_id,
            "account": account_name,
            "requestId": request_id,
            "completedSteps": progress.completed_steps,
            **result,
        }
        return confirmed

    status = 200
    try:
        await _run_guarded(
            lambda: _with_client(exchange_id, account_name, execute),
            action_label=action_label,
            exchange_id=exchange_id,
            account_name=account_name,
        )
    except Exception as exc:
        if confirmed is None:
            _fund_log(log_message(
                "main_modules_module_fund_transfer.operation_failed_01",
                request_id, exchange_id, account_name, progress.completed_steps, str(exc),
            ))
            if progress.step_in_flight or progress.completed_steps:
                status = 409
                confirmed = {
                    "code": "fund_outcome_unknown" if progress.step_in_flight else "fund_partial_success",
                    "requestId": request_id,
                    "completedSteps": progress.completed_steps,
                }
            elif isinstance(exc, HTTPException):
                status = exc.status_code
                confirmed = {
                    "code": "fund_submission_failed",
                    "requestId": request_id,
                    "message": exc.detail if isinstance(exc.detail, str) else None,
                }
            elif isinstance(exc, ValueError):
                status, confirmed = 400, str(exc)
            else:
                status, confirmed = 500, {"code": "fund_submission_failed", "requestId": request_id}

    try:
        body = jsonable_encoder(_to_plain(confirmed))
        await asyncio.to_thread(FUND_OPERATION_REQUESTS.finish, request_id, status, body)
    except (sqlite3.Error, TypeError, ValueError) as exc:
        _fund_log(log_message("main_modules_module_fund_transfer.finish_request_01", request_id, str(exc)))
        body = confirmed
        if status == 200:
            body = {key: value for key, value in confirmed.items() if key != "raw"}
    if status != 200:
        raise HTTPException(status, detail=body)
    return body


def _to_plain(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, dict):
        return {str(key): _to_plain(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_to_plain(item) for item in value]
    if isinstance(value, tuple):
        return [_to_plain(item) for item in value]
    if hasattr(value, "to_dict") and callable(value.to_dict):
        return _to_plain(value.to_dict())
    if hasattr(value, "model_dump") and callable(value.model_dump):
        return _to_plain(value.model_dump(by_alias=True, exclude_none=True))
    if hasattr(value, "__dict__") and not isinstance(value, type):
        data = {
            key: item
            for key, item in value.__dict__.items()
            if not key.startswith("_")
        }
        if data:
            return _to_plain(data)
    return value


def _extract_rows(payload: Any) -> List[Dict[str, Any]]:
    plain = _to_plain(payload)
    if isinstance(plain, list):
        return [item for item in plain if isinstance(item, dict)]
    if not isinstance(plain, dict):
        return []
    for key in ("rows", "list", "items", "data", "result", "resultList"):
        candidate = plain.get(key)
        if isinstance(candidate, list):
            return [item for item in candidate if isinstance(item, dict)]
        if isinstance(candidate, dict):
            nested = _extract_rows(candidate)
            if nested:
                return nested
    return []


def _first_value(item: Dict[str, Any], *names: str) -> Any:
    for name in names:
        if name in item and item[name] not in [None, ""]:
            return item[name]
    return None


def _normalize_item(
    raw_item: Dict[str, Any],
    *,
    category: str,
    asset_keys: Tuple[str, ...],
    amount_keys: Tuple[str, ...],
    product_keys: Tuple[str, ...] = (),
    position_keys: Tuple[str, ...] = (),
    redeemable_keys: Tuple[str, ...] = (),
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    item = dict(extra or {})
    item["category"] = category
    item["asset"] = _first_value(raw_item, *asset_keys)
    item["amount"] = _first_value(raw_item, *amount_keys)
    item["productId"] = _first_value(raw_item, *product_keys) if product_keys else None
    item["positionId"] = _first_value(raw_item, *position_keys) if position_keys else None
    item["redeemableAmount"] = _first_value(raw_item, *redeemable_keys) if redeemable_keys else None
    item["raw"] = raw_item
    return item


def _get_binance_route(from_account_type: str, to_account_type: str) -> Dict[str, Any]:
    from_text = str(from_account_type or "").strip().upper()
    to_text = str(to_account_type or "").strip().upper()
    for route in BINANCE_TRANSFER_ROUTES:
        if route["from"] == from_text and route["to"] == to_text:
            return route
    raise ValueError(fi18n("ui.backend.text.binance_transfer_route_unsupported"))


def _get_okx_account_code(raw_value: str) -> str:
    text = str(raw_value or "").strip()
    name_map = {
        "funding": "6",
        "6": "6",
        "trading": "18",
        "trade": "18",
        "18": "18",
    }
    code = name_map.get(text.lower(), None)
    if code:
        return code
    if text in {"6", "18"}:
        return text
    raise ValueError(fi18n("ui.backend.text.okx_account_type_invalid"))


def _fund_log(message: str) -> None:
    dlog("FUND", str(message or "").strip())


def _to_decimal(value: Any) -> Optional[Decimal]:
    if value in [None, ""]:
        return None
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError):
        return None


def _decimal_to_text(value: Any) -> str:
    dec = _to_decimal(value)
    if dec is None:
        return ""
    text = format(dec, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _sum_decimal_text(values: List[Any]) -> str:
    total = Decimal("0")
    matched = False
    for value in values:
        dec = _to_decimal(value)
        if dec is None:
            continue
        matched = True
        total += dec
    return _decimal_to_text(total) if matched else ""


def _hyperliquid_extract_token_state_entries(token_to_state: Any) -> List[Tuple[str, Dict[str, Any]]]:
    plain = _to_plain(token_to_state)
    entries: List[Tuple[str, Dict[str, Any]]] = []
    if not isinstance(plain, list):
        return entries
    for item in plain:
        token_index = None
        state: Dict[str, Any] = {}
        if isinstance(item, list) and len(item) >= 2:
            token_index = item[0]
            if isinstance(item[1], dict):
                state = dict(item[1])
        elif isinstance(item, tuple) and len(item) >= 2:
            token_index = item[0]
            if isinstance(item[1], dict):
                state = dict(item[1])
        elif isinstance(item, dict):
            token_index = _first_value(item, "token", "tokenIndex", "index", "asset")
            nested_state = item.get("state")
            if isinstance(nested_state, dict):
                state = dict(nested_state)
            else:
                state = dict(item)
        if token_index in [None, ""]:
            continue
        entries.append((str(token_index).strip(), state))
    return entries


def _hyperliquid_build_token_name_map(spot_meta: Any) -> Dict[str, str]:
    plain = _to_plain(spot_meta)
    token_name_map: Dict[str, str] = {}
    if not isinstance(plain, dict):
        return token_name_map
    for token in list(plain.get("tokens") or []):
        if not isinstance(token, dict):
            continue
        token_index = _first_value(token, "index", "token", "tokenIndex", "asset")
        if token_index in [None, ""]:
            continue
        spec = token.get("spec") if isinstance(token.get("spec"), dict) else {}
        token_name = str(_first_value(token, "name", "fullName", "symbol") or "").strip()
        if not token_name:
            token_name = str(_first_value(spec, "name", "fullName", "symbol") or "").strip()
        if token_name:
            token_name_map[str(token_index).strip()] = token_name.upper()
    return token_name_map


def _hyperliquid_borrow_lend_supply_total(token_to_state: Any) -> str:
    values = []
    for _, state in _hyperliquid_extract_token_state_entries(token_to_state):
        supply = dict(state.get("supply") or {})
        values.append(_first_value(supply, "value"))
    return _sum_decimal_text(values)


def _hyperliquid_borrow_lend_reserve_map(reserve_states: Any) -> Dict[str, Dict[str, Any]]:
    reserve_map: Dict[str, Dict[str, Any]] = {}
    for token_index, state in _hyperliquid_extract_token_state_entries(reserve_states):
        reserve_map[token_index] = dict(state or {})
    return reserve_map


def _extract_total_decimal(
    row: Dict[str, Any],
    *,
    total_keys: Tuple[str, ...] = ("total", "balance", "walletBalance", "cashBal", "eq", "netAsset"),
    free_keys: Tuple[str, ...] = ("free", "available", "availableBalance", "availBal", "walletBalance", "holdAmount"),
    locked_keys: Tuple[str, ...] = ("locked", "freeze", "frozen", "hold", "used"),
) -> Optional[Decimal]:
    total_raw = _first_value(row, *total_keys)
    total_dec = _to_decimal(total_raw)
    if total_dec is not None:
        return total_dec

    free_dec = _to_decimal(_first_value(row, *free_keys))
    locked_dec = _to_decimal(_first_value(row, *locked_keys))
    if free_dec is None and locked_dec is None:
        return None
    return (free_dec or Decimal("0")) + (locked_dec or Decimal("0"))


def _sum_asset_rows(
    rows: List[Dict[str, Any]],
    *,
    asset: str,
    asset_keys: Tuple[str, ...] = ("asset", "coin", "currency", "ccy", "marginCoin"),
    total_keys: Tuple[str, ...] = ("total", "balance", "walletBalance", "cashBal", "eq", "netAsset"),
    free_keys: Tuple[str, ...] = ("free", "available", "availableBalance", "availBal", "walletBalance", "holdAmount"),
    locked_keys: Tuple[str, ...] = ("locked", "freeze", "frozen", "hold", "used"),
) -> str:
    asset_text = str(asset or "").strip().upper()
    if not asset_text:
        return ""

    total = Decimal("0")
    matched = False
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        row_asset = ""
        for key in asset_keys:
            row_asset = str(row.get(key) or "").strip().upper()
            if row_asset:
                break
        if row_asset != asset_text:
            continue
        amount = _extract_total_decimal(
            row,
            total_keys=total_keys,
            free_keys=free_keys,
            locked_keys=locked_keys,
        )
        if amount is None:
            continue
        matched = True
        total += amount

    return _decimal_to_text(total) if matched else ""


def _get_ui_rows(exchange_id: str) -> List[Dict[str, Any]]:
    return list((FUND_TRANSFER_UI_LAYOUTS.get(str(exchange_id or "").strip().lower()) or {}).get("rows") or [])


def _get_ui_row(exchange_id: str, row_id: str) -> Optional[Dict[str, Any]]:
    target = str(row_id or "").strip()
    if not target:
        return None
    for row in _get_ui_rows(exchange_id):
        if str(row.get("id") or "").strip() == target:
            return row
    return None


def _resolve_redeem_landing_row_id(exchange_id: str, *, category: str, target_row_id: str) -> Optional[str]:
    exchange_text = str(exchange_id or "").strip().lower()
    category_text = str(category or "").strip().upper()
    target_text = str(target_row_id or "").strip()

    if exchange_text == "binance":
        if category_text == "LOCKED":
            return "spot"
        return "funding" if target_text == "funding" else "spot"
    if exchange_text == "okx":
        return "funding"
    if exchange_text == "bybit":
        return "funding"
    if exchange_text == "bitget":
        return "spot"
    if exchange_text == "gateio":
        return "spot"
    if exchange_text == "hyperliquid":
        if target_text and target_text != "unified":
            raise ValueError(fi18n("ui.backend.text.selected_account_route_unsupported"))
        return "unified"
    return None


def _build_binance_transfer_steps(from_account_type: str, to_account_type: str, *, pair_slug: Optional[str]) -> List[Dict[str, Any]]:
    from_text = str(from_account_type or "").strip().upper()
    to_text = str(to_account_type or "").strip().upper()
    if not from_text or not to_text:
        raise ValueError(fi18n("ui.backend.text.binance_combo_transfer_account_type_missing"))

    edges: Dict[str, str] = {}
    adjacency: Dict[str, List[str]] = {}
    direct_routes = {
        (str(route.get("from") or "").strip().upper(), str(route.get("to") or "").strip().upper()): str(route.get("transferType") or "").strip()
        for route in BINANCE_TRANSFER_ROUTES
    }
    for route_from, route_to in BINANCE_TRANSFER_PATHS:
        transfer_meta = direct_routes.get((route_from, route_to))
        if not transfer_meta:
            continue
        edges[f"{route_from}->{route_to}"] = transfer_meta
        adjacency.setdefault(route_from, []).append(route_to)

    queue: List[List[str]] = [[from_text]]
    seen = {from_text}
    path: Optional[List[str]] = None
    while queue:
        current = queue.pop(0)
        current_last = current[-1]
        if current_last == to_text:
            path = current
            break
        for next_node in adjacency.get(current_last, []):
            if next_node in seen:
                continue
            seen.add(next_node)
            queue.append([*current, next_node])

    if not path:
        raise ValueError(fi18n("ui.backend.text.binance_transfer_route_unsupported"))

    steps: List[Dict[str, Any]] = []
    for index in range(len(path) - 1):
        current_from = path[index]
        current_to = path[index + 1]
        transfer_type = edges.get(f"{current_from}->{current_to}")
        if not transfer_type:
            raise ValueError(fi18n("ui.backend.text.binance_transfer_route_unsupported"))
        step = {
            "fromAccountType": current_from,
            "toAccountType": current_to,
            "transferType": transfer_type,
        }
        if current_from == "ISOLATEDMARGIN" or current_to == "ISOLATEDMARGIN":
            pair_text = str(pair_slug or "").strip().upper()
            if not pair_text:
                raise ValueError(fi18n("ui.backend.text.binance_isolated_transfer_pair_required"))
            if current_from == "ISOLATEDMARGIN":
                step["fromSymbol"] = pair_text
            if current_to == "ISOLATEDMARGIN":
                step["toSymbol"] = pair_text
        steps.append(step)

    return steps


def _build_gate_transfer_step_payload(
    *,
    asset: str,
    from_row: Dict[str, Any],
    to_row: Dict[str, Any],
    currency_pair: Optional[str],
    settle: Optional[str] = None,
) -> Dict[str, Any]:
    from_account_type = str(from_row.get("accountType") or "").strip()
    to_account_type = str(to_row.get("accountType") or "").strip()
    payload: Dict[str, Any] = {
        "fromAccountType": from_account_type,
        "toAccountType": to_account_type,
    }

    if str(from_row.get("id") or "") == "margin" or str(to_row.get("id") or "") == "margin":
        pair_text = str(currency_pair or "").strip().upper()
        if not pair_text:
            raise ValueError(fi18n("ui.backend.text.gate_margin_transfer_pair_required"))
        payload["currencyPair"] = pair_text

    if str(from_row.get("id") or "") == "delivery" or str(to_row.get("id") or "") == "delivery":
        settle_text = str(asset or "").strip().lower()
        if not settle_text:
            raise ValueError(fi18n("ui.backend.text.gate_delivery_transfer_settle_required"))
        payload["settle"] = settle_text
        return payload

    settle_text = str(settle or "").strip().lower()
    if str(to_row.get("settle") or "").strip():
        payload["settle"] = str(to_row.get("settle")).strip().lower()
    elif str(from_row.get("settle") or "").strip():
        payload["settle"] = str(from_row.get("settle")).strip().lower()
    elif settle_text:
        payload["settle"] = settle_text

    return payload


def _build_gate_transfer_steps_from_rows(
    *,
    asset: str,
    from_row_id: str,
    to_row_id: str,
    currency_pair: Optional[str],
    settle: Optional[str] = None,
) -> List[Dict[str, Any]]:
    from_text = str(from_row_id or "").strip()
    to_text = str(to_row_id or "").strip()
    if not from_text or not to_text:
        raise ValueError(fi18n("ui.backend.text.selected_account_route_unsupported"))
    if from_text == to_text:
        return []

    queue: List[List[str]] = [[from_text]]
    seen = {from_text}
    path: Optional[List[str]] = None

    while queue:
        current = queue.pop(0)
        current_last = current[-1]
        if current_last == to_text:
            path = current
            break
        for route_from, route_to in GATE_UI_TRANSFER_PATHS:
            if route_from != current_last or route_to in seen:
                continue
            seen.add(route_to)
            queue.append([*current, route_to])

    if not path:
        raise ValueError(fi18n("ui.backend.text.selected_account_route_unsupported"))

    steps: List[Dict[str, Any]] = []
    for index in range(len(path) - 1):
        from_row = _get_ui_row("gateio", path[index])
        to_row = _get_ui_row("gateio", path[index + 1])
        if not from_row or not to_row:
            raise ValueError(fi18n("ui.backend.text.selected_account_route_unsupported"))
        steps.append(
            _build_gate_transfer_step_payload(
                asset=asset,
                from_row=from_row,
                to_row=to_row,
                currency_pair=currency_pair,
                settle=settle,
            )
        )
    return steps


def _build_follow_up_transfer_steps(
    exchange_id: str,
    *,
    asset: str,
    from_row_id: str,
    to_row_id: str,
    pair_slug: Optional[str] = None,
    symbol: Optional[str] = None,
    currency_pair: Optional[str] = None,
    settle: Optional[str] = None,
) -> List[Dict[str, Any]]:
    exchange_text = str(exchange_id or "").strip().lower()
    from_row = _get_ui_row(exchange_text, from_row_id)
    to_row = _get_ui_row(exchange_text, to_row_id)
    if not from_row or not to_row:
        raise ValueError(fi18n("ui.backend.text.selected_account_route_unsupported"))
    if str(from_row.get("id")) == str(to_row.get("id")):
        return []

    from_account_type = str(from_row.get("accountType") or "").strip()
    to_account_type = str(to_row.get("accountType") or "").strip()
    if exchange_text == "binance":
        return _build_binance_transfer_steps(
            from_account_type,
            to_account_type,
            pair_slug=pair_slug,
        )

    if exchange_text == "okx":
        return [{"fromAccountType": from_account_type, "toAccountType": to_account_type}]

    if exchange_text == "bybit":
        return [{"fromAccountType": from_account_type, "toAccountType": to_account_type}]

    if exchange_text == "bitget":
        payload: Dict[str, Any] = {"fromAccountType": from_account_type, "toAccountType": to_account_type}
        if from_row.get("requiresPair") or to_row.get("requiresPair"):
            pair_text = str(symbol or pair_slug or "").strip().upper()
            if not pair_text:
                raise ValueError(fi18n("ui.backend.text.bitget_isolated_transfer_pair_required"))
            payload["symbol"] = pair_text
        return [payload]

    if exchange_text == "gateio":
        return _build_gate_transfer_steps_from_rows(
            asset=asset,
            from_row_id=from_row_id,
            to_row_id=to_row_id,
            currency_pair=currency_pair,
            settle=settle,
        )

    raise ValueError(fi18n("ui.backend.text.exchange_unsupported", {"p0": exchange_id}))


def _extract_balance_from_balance_like(balance_payload: Dict[str, Any], asset: str) -> str:
    if not isinstance(balance_payload, dict):
        return ""
    asset_text = str(asset or "").strip().upper()
    if not asset_text:
        return ""

    direct = balance_payload.get(asset_text)
    if isinstance(direct, dict):
        amount = _extract_total_decimal(
            direct,
            total_keys=("total", "balance", "walletBalance", "cashBal", "eq"),
            free_keys=("free", "available", "availableBalance", "availBal", "walletBalance"),
            locked_keys=("locked", "used", "frozen", "hold"),
        )
        if amount is not None:
            return _decimal_to_text(amount)

    totals = balance_payload.get("total")
    if isinstance(totals, dict) and asset_text in totals:
        return _decimal_to_text(totals.get(asset_text))
    return ""


def _build_snapshot_payload(*, asset: str, balances: Dict[str, str], earn_positions: List[Dict[str, Any]]) -> Dict[str, Any]:
    balance_items = []
    for row_id, amount in balances.items():
        amount_text = _decimal_to_text(amount)
        if not amount_text:
            continue
        balance_items.append({"rowId": str(row_id or "").strip(), "amount": amount_text})
    return {
        "asset": str(asset or "").strip().upper(),
        "balances": balance_items,
        "earnPositions": earn_positions,
    }


def _extract_binance_isolated_amount(payload: Any, *, asset: str) -> str:
    asset_text = str(asset or "").strip().upper()
    if not asset_text:
        return ""
    plain = _to_plain(payload)
    rows = list((plain or {}).get("assets") or [])
    matched_values: List[Any] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        for key in ("baseAsset", "quoteAsset"):
            nested = row.get(key)
            if not isinstance(nested, dict):
                continue
            if str(nested.get("asset") or "").strip().upper() != asset_text:
                continue
            matched_values.append(
                _first_value(nested, "netAsset", "totalAsset", "free", "borrowEnabled", "netQty")
            )
    return _sum_decimal_text(matched_values)


def _extract_gateio_isolated_amount(payload: Any, *, asset: str) -> str:
    asset_text = str(asset or "").strip().upper()
    if not asset_text:
        return ""
    matched_values: List[Any] = []
    for row in _extract_rows(payload):
        for key in ("base", "quote"):
            nested = row.get(key)
            if not isinstance(nested, dict):
                continue
            if str(nested.get("currency") or "").strip().upper() != asset_text:
                continue
            amount = _extract_total_decimal(
                nested,
                total_keys=(),
                free_keys=("available",),
                locked_keys=("locked",),
            )
            if amount is not None:
                matched_values.append(amount)
    return _sum_decimal_text(matched_values)


async def _binance_signed_request_with_dynamic_base(
    client,
    *,
    endpoint: str,
    constant_names: Tuple[str, ...],
    attr_name: str,
    method: str = "GET",
    query_params: Optional[Dict[str, Any]] = None,
) -> Any:
    try:
        _, constants_mod, _, _, _, _ = client._sdk()
    except Exception:
        return None
    base_path = ""
    for constant_name in constant_names:
        base_path = str(getattr(constants_mod, constant_name, "") or "").strip()
        if base_path:
            break
    if not base_path:
        return None
    transport = client._build_signed_transport(attr_name=attr_name, base_path=base_path)
    return await client._call_sdk_request(
        transport,
        endpoint,
        method=method,
        query_params=query_params,
        signed=True,
    )


async def _fetch_binance_snapshot_balances(client, *, asset: str, pair_slug: Optional[str]) -> Dict[str, str]:
    balances: Dict[str, str] = {}

    spot_response = await client._wallet_signed_request("/api/v3/account", method="GET")
    balances["spot"] = _sum_asset_rows(
        list((spot_response or {}).get("balances") or []),
        asset=asset,
        total_keys=(),
        free_keys=("free",),
        locked_keys=("locked",),
    )

    funding_response = await client._wallet_signed_request(
        "/sapi/v1/asset/get-funding-asset",
        method="POST",
        query_params={"asset": str(asset or "").strip().upper()},
    )
    balances["funding"] = _sum_asset_rows(
        _extract_rows(funding_response),
        asset=asset,
        total_keys=(),
        free_keys=("free", "available"),
        locked_keys=("locked", "freeze", "frozen"),
    )

    cross_margin_response = await client._wallet_signed_request("/sapi/v1/margin/account", method="GET")
    balances["crossed_margin"] = _sum_asset_rows(
        list((cross_margin_response or {}).get("userAssets") or []),
        asset=asset,
        total_keys=("netAsset", "totalAsset"),
        free_keys=("free",),
        locked_keys=("locked", "interest", "borrowed"),
    )

    isolated_query = {"symbols": str(pair_slug or "").strip().upper()} if str(pair_slug or "").strip() else None
    isolated_margin_response = await client._wallet_signed_request(
        "/sapi/v1/margin/isolated/account",
        method="GET",
        query_params=isolated_query,
    )
    balances["isolated_margin"] = _extract_binance_isolated_amount(isolated_margin_response, asset=asset)

    usdt_futures_rows = await client.futures_account_balance_v3()
    balances["usdt_futures"] = _sum_asset_rows(
        usdt_futures_rows,
        asset=asset,
        total_keys=("balance",),
        free_keys=("availableBalance",),
        locked_keys=(),
    )

    coin_futures_response = await _binance_signed_request_with_dynamic_base(
        client,
        endpoint="/dapi/v1/balance",
        constant_names=(
            "DERIVATIVES_TRADING_COIN_FUTURES_REST_API_PROD_URL",
            "DERIVATIVES_TRADING_COIN_FUTURES_REST_API_PROD_URL",
        ),
        attr_name="_coin_futures_transport",
    )
    balances["coin_futures"] = _sum_asset_rows(
        _extract_rows(coin_futures_response),
        asset=asset,
        total_keys=("balance",),
        free_keys=("availableBalance",),
        locked_keys=(),
    )

    portfolio_margin_response = await _binance_signed_request_with_dynamic_base(
        client,
        endpoint="/papi/v1/balance",
        constant_names=("PORTFOLIO_MARGIN_REST_API_PROD_URL", "PORTFOLIO_MARGIN_REST_API_URL"),
        attr_name="_portfolio_margin_transport",
    )
    balances["portfolio_margin"] = _sum_asset_rows(
        _extract_rows(portfolio_margin_response),
        asset=asset,
        total_keys=("balance", "totalWalletBalance"),
        free_keys=("availableBalance",),
        locked_keys=(),
    )

    option_response = await _binance_signed_request_with_dynamic_base(
        client,
        endpoint="/eapi/v1/marginAccount",
        constant_names=(
            "DERIVATIVES_TRADING_OPTIONS_REST_API_PROD_URL",
            "OPTIONS_REST_API_PROD_URL",
            "OPTIONS_REST_API_URL",
        ),
        attr_name="_options_transport",
    )
    option_plain = _to_plain(option_response)
    option_rows = _extract_rows(
        (option_plain or {}).get("asset")
        or (option_plain or {}).get("assetInfo")
        or (option_plain or {}).get("assetInfos")
        or option_plain
    )
    balances["option"] = _sum_asset_rows(
        option_rows,
        asset=asset,
        asset_keys=("asset",),
        total_keys=("marginBalance", "equity", "adjustedEquity"),
        free_keys=("available", "availableBalance"),
        locked_keys=("initialMargin", "maintMargin", "unrealizedPNL"),
    )
    return balances


async def _fetch_okx_snapshot_balances(client, *, asset: str) -> Dict[str, str]:
    balances: Dict[str, str] = {}

    funding_response = await client.get_funding_balances(str(asset or "").strip().upper())
    balances["funding"] = _sum_asset_rows(
        _extract_rows(funding_response),
        asset=asset,
        asset_keys=("ccy", "asset", "currency"),
        total_keys=("bal", "cashBal", "eq"),
        free_keys=("availBal", "available"),
        locked_keys=(),
    )

    trading_balance = await client.fetch_balance()
    balances["trading"] = _extract_balance_from_balance_like(trading_balance, asset)
    return balances


async def _fetch_bybit_snapshot_balances(
    client,
    *,
    asset: str,
) -> Dict[str, str]:
    balances: Dict[str, str] = {}
    session = client._ensure_session(with_auth=True)
    for row in _get_ui_rows("bybit"):
        row_id = str(row.get("id") or "").strip()
        account_type = str(row.get("accountType") or "").strip().upper()
        if account_type not in {"FUND", "UNIFIED"}:
            continue
        try:
            if account_type == "FUND":
                # Query Bybit funding balances through asset/all-balance, not wallet-balance.
                response = await client._call(
                    session.get_coins_balance,
                    accountType=account_type,
                    coin=asset,
                )
                result = (response or {}).get("result") or {}
                coin_rows = _extract_rows(result.get("balance") or result)
                balances[row_id] = _sum_asset_rows(
                    coin_rows,
                    asset=asset,
                    asset_keys=("coin", "asset"),
                    total_keys=("walletBalance", "transferBalance"),
                    free_keys=("transferBalance", "walletBalance"),
                    locked_keys=("bonus",),
                )
                continue

            response = await client._call(
                session.get_wallet_balance,
                accountType=account_type,
                coin=asset,
            )
            result_rows = list((((response or {}).get("result") or {}).get("list") or []))
            coin_rows = list((result_rows[0] or {}).get("coin") or []) if result_rows else []
            balances[row_id] = _sum_asset_rows(
                coin_rows,
                asset=asset,
                asset_keys=("coin", "asset"),
                total_keys=("walletBalance", "equity"),
                free_keys=("walletBalance", "free"),
                locked_keys=("locked", "used"),
            )
        except Exception:
            continue
    return balances


async def _fetch_bitget_snapshot_balances(client, *, asset: str, pair_slug: Optional[str] = None) -> Dict[str, str]:
    balances: Dict[str, str] = {}
    asset_text = str(asset or "").strip().upper()
    pair_text = str(pair_slug or "").strip().upper()

    try:
        response = await _invoke_account_assets_method(
            client,
            "bitget",
            "get_spot_account_assets",
            coin=asset_text,
        )
        rows = _extract_rows(response)
        balances["spot"] = _sum_asset_rows(
            rows,
            asset=asset_text,
            asset_keys=("coin", "asset"),
            total_keys=("total", "net"),
            free_keys=("available", "free"),
            locked_keys=("frozen", "locked", "used"),
        )
    except Exception:
        pass

    try:
        response = await _invoke_account_assets_method(
            client,
            "bitget",
            "get_cross_margin_assets",
            coin=asset_text,
        )
        rows = _extract_rows(response)
        balances["crossed_margin"] = _sum_asset_rows(
            rows,
            asset=asset_text,
            asset_keys=("coin", "asset"),
            total_keys=("net", "totalAmount"),
            free_keys=("available",),
            locked_keys=("frozen", "borrow", "interest"),
        )
    except Exception:
        pass

    if pair_text:
        try:
            response = await _invoke_account_assets_method(
                client,
                "bitget",
                "get_isolated_margin_assets",
                symbol=pair_text,
            )
            rows = _extract_rows(response)
            balances["isolated_margin"] = _sum_asset_rows(
                rows,
                asset=asset_text,
                asset_keys=("coin", "asset"),
                total_keys=("net", "totalAmount"),
                free_keys=("available",),
                locked_keys=("frozen", "borrow", "interest"),
            )
        except Exception:
            pass

    for row_id, product_type in (
        ("usdt_futures", "USDT-FUTURES"),
        ("coin_futures", "COIN-FUTURES"),
        ("usdc_futures", "USDC-FUTURES"),
    ):
        try:
            response = await client._call(client._ensure_account_api().accounts, {"productType": product_type})
            balances[row_id] = _sum_asset_rows(
                _extract_rows(response),
                asset=asset,
                asset_keys=("marginCoin", "coin", "asset"),
                total_keys=("accountEquity", "equity", "total"),
                free_keys=("available", "availableBalance"),
                locked_keys=(),
            )
        except Exception:
            continue

    try:
        response = await _invoke_account_assets_method(
            client,
            "bitget",
            "get_uta_account_assets",
            coin=asset_text,
        )
        plain = _to_plain(response) or {}
        uta_rows = _extract_rows((plain.get("data") or {}).get("assets") or plain.get("assets") or [])
        balances["uta"] = _sum_asset_rows(
            uta_rows,
            asset=asset_text,
            asset_keys=("coin", "asset", "marginCoin"),
            total_keys=("equity", "balance", "total"),
            free_keys=("available", "free"),
            locked_keys=("locked", "used"),
        )
    except Exception:
        pass

    return balances


async def _fetch_gateio_snapshot_balances(client, *, asset: str, currency_pair: Optional[str] = None) -> Dict[str, str]:
    balances: Dict[str, str] = {}
    currency_pair_text = str(currency_pair or "").strip().upper()

    try:
        spot_rows = await client._call_read_with_retry(client._ensure_spot_api().list_spot_accounts)
        balances["spot"] = _sum_asset_rows(
            [_to_plain(item) for item in (spot_rows or [])],
            asset=asset,
            asset_keys=("currency", "asset"),
            total_keys=("total",),
            free_keys=("available",),
            locked_keys=("locked",),
        )
    except Exception:
        pass

    gate_api = client._sdk()
    margin_api = gate_api.MarginApi(client._ensure_api_client())
    if currency_pair_text:
        try:
            margin_response = await client._call(margin_api.list_margin_user_account, currency_pair=currency_pair_text)
            balances["margin"] = _extract_gateio_isolated_amount(margin_response, asset=asset)
        except Exception:
            pass

    for row_id, settle_text in (("btc_perp", "btc"), ("usdt_perp", "usdt")):
        try:
            futures_response = await client._call_read_with_retry(client._ensure_futures_api().list_futures_accounts, settle_text)
            if str(asset or "").strip().upper() == settle_text.upper():
                balances[row_id] = _decimal_to_text(
                    _first_value(_to_plain(futures_response), "total", "available", "balance")
                )
        except Exception:
            continue

    delivery_settle = str(asset or "").strip().lower()
    if delivery_settle:
        try:
            delivery_response = await client._call_read_with_retry(
                client._ensure_delivery_api().list_delivery_accounts,
                delivery_settle,
            )
            balances["delivery"] = _decimal_to_text(
                _first_value(_to_plain(delivery_response), "total", "available", "balance")
            )
        except Exception:
            pass

    return balances


async def _fetch_hyperliquid_snapshot_balances(client, *, asset: str) -> Dict[str, str]:
    balances: Dict[str, str] = {}
    info = client._ensure_info()
    user = client._derive_user_address()

    spot_response = await client._call(info.spot_user_state, user)
    balances["unified"] = _sum_asset_rows(
        list((spot_response or {}).get("balances") or []),
        asset=asset,
        asset_keys=("coin", "asset"),
        total_keys=("total",),
        free_keys=("total",),
        locked_keys=("hold",),
    )

    earn_response = await _invoke_account_assets_method(
        client,
        "hyperliquid",
        "get_earn_positions",
    )
    user_state = dict((earn_response or {}).get("userState") or {})
    earn_total = _hyperliquid_borrow_lend_supply_total(user_state.get("tokenToState"))
    if earn_total:
        balances["earn"] = earn_total

    return balances


async def _build_fund_snapshot_with_client(
    client,
    exchange_id: str,
    account_name: str,
    *,
    asset: Optional[str],
    pair_slug: Optional[str] = None,
    currency_pair: Optional[str] = None,
    include_earn_positions: bool = True,
    reason: str = "manual",
) -> Dict[str, Any]:
    exchange_text = str(exchange_id or "").strip().lower()
    account_text = str(account_name or "").strip()
    asset_text = str(asset or "").strip().upper()
    reason_text = str(reason or "").strip() or "manual"

    _fund_log(
        log_message(
            'main_modules_module_fund_transfer.build_fund_snapshot_with_client_05',
            f"{reason_text}",
            f"{exchange_text}",
            f"{account_text}",
            f"{asset_text or '-'}",
        )
    )

    if not asset_text:
        _fund_log(
            log_message(
                'main_modules_module_fund_transfer.build_fund_snapshot_with_client_04',
                f"{reason_text}",
                f"{exchange_text}",
                f"{account_text}",
            )
        )
        return _build_snapshot_payload(asset="", balances={}, earn_positions=[])

    balances: Dict[str, str] = {}
    fetchers = {
        "binance": lambda: _fetch_binance_snapshot_balances(client, asset=asset_text, pair_slug=pair_slug),
        "okx": lambda: _fetch_okx_snapshot_balances(client, asset=asset_text),
        "bybit": lambda: _fetch_bybit_snapshot_balances(client, asset=asset_text),
        "bitget": lambda: _fetch_bitget_snapshot_balances(client, asset=asset_text, pair_slug=pair_slug),
        "gateio": lambda: _fetch_gateio_snapshot_balances(client, asset=asset_text, currency_pair=currency_pair),
        "hyperliquid": lambda: _fetch_hyperliquid_snapshot_balances(client, asset=asset_text),
    }
    fetcher = fetchers.get(exchange_text)
    if fetcher:
        try:
            balances = dict(await fetcher() or {})
        except Exception as exc:
            _fund_log(
                log_message(
                    'main_modules_module_fund_transfer.build_fund_snapshot_with_client_03',
                    f"{reason_text}",
                    f"{exchange_text}",
                    f"{account_text}",
                    f"{exc}",
                )
            )
            if reason_text == "post_action":
                raise

    if reason_text == "post_action" and not balances:
        raise HTTPException(502, detail={"code": "fund_balance_refresh_failed"})

    earn_positions: List[Dict[str, Any]] = []
    if include_earn_positions:
        try:
            earn_response = await _list_earn_positions_with_client(client, exchange_text, asset=asset_text)
            earn_positions = list(_apply_earn_display_name_mappings(exchange_text, earn_response).get("items") or [])
        except Exception as exc:
            _fund_log(
                log_message(
                    'main_modules_module_fund_transfer.build_fund_snapshot_with_client_02',
                    f"{reason_text}",
                    f"{exchange_text}",
                    f"{account_text}",
                    f"{exc}",
                )
            )
            if reason_text == "post_action":
                raise

        earn_total = _sum_decimal_text([item.get("amount") for item in earn_positions])
        if earn_total:
            balances["earn"] = earn_total

    snapshot_payload = _build_snapshot_payload(asset=asset_text, balances=balances, earn_positions=earn_positions)
    _fund_log(
        (
            log_message(
                'main_modules_module_fund_transfer.build_fund_snapshot_with_client_01',
                f"{reason_text}",
                f"{exchange_text}",
                f"{account_text}",
                f"{len(snapshot_payload['balances'])}",
                f"{len(earn_positions)}",
            )
        )
    )
    return snapshot_payload


def _payload_value(payload: Dict[str, Any], *names: str) -> Any:
    for name in names:
        if name in payload and payload[name] not in [None, ""]:
            return payload[name]
    return None


async def _execute_transfer_with_client(client, exchange_id: str, payload: Dict[str, Any], progress: _FundOperation) -> Any:
    asset_text = str(_payload_value(payload, "asset") or "").strip().upper()
    amount_text = str(_payload_value(payload, "amount") or "").strip()
    from_account_type = str(_payload_value(payload, "fromAccountType", "from_account_type") or "").strip()
    to_account_type = str(_payload_value(payload, "toAccountType", "to_account_type") or "").strip()
    amount_decimal = _to_decimal(amount_text)
    if amount_decimal is None or not amount_decimal.is_finite() or amount_decimal <= 0:
        raise HTTPException(400, detail={"code": "fund_submission_failed"})

    if exchange_id == "binance":
        route = _get_binance_route(from_account_type, to_account_type)
        if "fromSymbol" in (route.get("requiredFields") or []) and not str(_payload_value(payload, "fromSymbol", "from_symbol") or "").strip():
            raise ValueError(fi18n("ui.backend.text.binance_transfer_from_symbol_required"))
        if "toSymbol" in (route.get("requiredFields") or []) and not str(_payload_value(payload, "toSymbol", "to_symbol") or "").strip():
            raise ValueError(fi18n("ui.backend.text.binance_transfer_to_symbol_required"))
        if client.demo or client.testnet:
            client._ensure_spot_private_supported(fi18n('ui.backend.text.binance_account_assets_transfer_funds_001'))
        return await progress.run_step(
            client.transfer_funds,
            route["transferType"],
            asset_text,
            amount_text,
            from_symbol=_payload_value(payload, "fromSymbol", "from_symbol"),
            to_symbol=_payload_value(payload, "toSymbol", "to_symbol"),
        )

    if exchange_id == "okx":
        return await progress.run_step(
            client.transfer_funds,
            asset_text,
            amount_text,
            _get_okx_account_code(from_account_type),
            _get_okx_account_code(to_account_type),
            transfer_type=str(_payload_value(payload, "transferType", "transfer_type") or "0"),
        )

    if exchange_id == "bybit":
        async def transfer_bybit():
            response = await _invoke_account_assets_method(
                client,
                exchange_id,
                "transfer_funds",
                transfer_id=str(uuid.uuid4()),
                coin=asset_text,
                amount=amount_text,
                from_account_type=from_account_type,
                to_account_type=to_account_type,
            )
            result = response.get("result") if isinstance(response, dict) else None
            status = str(result.get("status") or "").upper() if isinstance(result, dict) else ""
            if status == "FAILED":
                return {"success": False}
            if status != "SUCCESS":
                raise RuntimeError(status)
            return response

        return await progress.run_step(transfer_bybit)

    if exchange_id == "bitget":
        return await progress.run_step(
            _invoke_account_assets_method,
            client,
            exchange_id,
            "transfer_funds",
            coin=asset_text,
            amount=amount_text,
            from_type=from_account_type,
            to_type=to_account_type,
            symbol=_payload_value(payload, "symbol"),
            client_oid=_payload_value(payload, "clientOid", "client_oid"),
        )

    if exchange_id == "gateio":
        return await progress.run_step(
            _invoke_account_assets_method,
            client,
            exchange_id,
            "transfer_funds",
            asset_text,
            amount_text,
            from_account_type,
            to_account_type,
            currency_pair=_payload_value(payload, "currencyPair", "currency_pair"),
            settle=_payload_value(payload, "settle"),
        )

    if exchange_id == "hyperliquid":
        raise ValueError(fi18n("ui.backend.text.selected_account_route_unsupported"))

    raise ValueError(fi18n("ui.backend.text.exchange_unsupported", {"p0": exchange_id}))


async def _execute_earn_redeem_with_client(client, exchange_id: str, payload: Dict[str, Any], progress: _FundOperation) -> Any:
    if exchange_id == "binance":
        category = str(_payload_value(payload, "category") or "").strip().upper()
        if category == "FLEXIBLE":
            return await progress.run_step(
                client.redeem_flexible_earn,
                _payload_value(payload, "productId", "product_id"),
                amount=_payload_value(payload, "amount"),
                redeem_all=bool(_payload_value(payload, "redeemAll", "redeem_all")),
                dest_account=_payload_value(payload, "destAccount", "dest_account"),
            )
        if category == "LOCKED":
            return await progress.run_step(client.redeem_locked_earn, _payload_value(payload, "positionId", "position_id"))
        raise ValueError(fi18n("ui.backend.text.binance_earn_redeem_category_required"))

    if exchange_id == "okx":
        return await progress.run_step(
            client.redeem_savings,
            _payload_value(payload, "asset"),
            _payload_value(payload, "amount"),
            _payload_value(payload, "rate"),
        )

    if exchange_id == "bybit":
        current_category = str(_payload_value(payload, "category") or "FlexibleSaving").strip()
        if not _is_earn_category_enabled(exchange_id, current_category):
            raise ValueError(fi18n("ui.backend.text.chain_earn_not_supported_currently"))
        return await progress.run_step(
            _invoke_account_assets_method,
            client,
            exchange_id,
            "redeem_earn",
            category=current_category,
            product_id=_payload_value(payload, "productId", "product_id"),
            coin=_payload_value(payload, "coin", "asset"),
            amount=_payload_value(payload, "amount"),
            account_type=_payload_value(payload, "accountType", "account_type"),
        )

    if exchange_id == "bitget":
        return await progress.run_step(
            _invoke_account_assets_method,
            client,
            exchange_id,
            "redeem_savings",
            product_id=_payload_value(payload, "productId", "product_id"),
            amount=_payload_value(payload, "amount"),
            period_type=_payload_value(payload, "periodType", "period_type", "category"),
            order_id=_payload_value(payload, "orderId", "order_id"),
        )

    if exchange_id == "gateio":
        current_category = str(_payload_value(payload, "category") or "").strip().upper()
        if current_category == "UNI":
            return await progress.run_step(
                _invoke_account_assets_method,
                client,
                exchange_id,
                "redeem_uni_earn",
                _payload_value(payload, "asset"),
                _payload_value(payload, "amount"),
            )
        if current_category == "FIXED_TERM":
            return await progress.run_step(
                _invoke_account_assets_method,
                client,
                exchange_id,
                "redeem_fixed_term",
                _payload_value(payload, "orderId", "order_id"),
            )
        raise ValueError(fi18n("ui.backend.text.gate_earn_redeem_category_required"))

    if exchange_id == "hyperliquid":
        return await progress.run_step(
            _invoke_account_assets_method,
            client,
            exchange_id,
            "redeem_earn",
            _payload_value(payload, "tokenIndex", "token_index", "token"),
            _payload_value(payload, "amount"),
        )

    raise ValueError(fi18n("ui.backend.text.exchange_unsupported", {"p0": exchange_id}))


async def _execute_follow_up_transfer_chain(
    client,
    exchange_id: str,
    account_name: str,
    progress: _FundOperation,
    *,
    asset: str,
    amount: str,
    from_row_id: Optional[str],
    to_row_id: Optional[str],
    pair_slug: Optional[str] = None,
    symbol: Optional[str] = None,
    currency_pair: Optional[str] = None,
    settle: Optional[str] = None,
) -> List[Dict[str, Any]]:
    if not str(from_row_id or "").strip() or not str(to_row_id or "").strip():
        return []

    steps = _build_follow_up_transfer_steps(
        exchange_id,
        asset=asset,
        from_row_id=str(from_row_id).strip(),
        to_row_id=str(to_row_id).strip(),
        pair_slug=pair_slug,
        symbol=symbol,
        currency_pair=currency_pair,
        settle=settle,
    )
    if not steps:
        return []

    if str(exchange_id or "").strip().lower() == "bybit":
        _fund_log(
            log_message('main_modules_module_fund_transfer.execute_follow_up_transfer_chain_03', f"{exchange_id}", f"{account_name}")
        )
        await asyncio.sleep(1)

    total_steps = len(steps)
    for index, step in enumerate(steps, start=1):
        from_account_type = str(_payload_value(step, "fromAccountType", "from_account_type") or "").strip()
        to_account_type = str(_payload_value(step, "toAccountType", "to_account_type") or "").strip()
        _fund_log(
            (
                log_message(
                    'main_modules_module_fund_transfer.execute_follow_up_transfer_chain_02',
                    f"{exchange_id}",
                    f"{account_name}",
                    f"{index}",
                    f"{total_steps}",
                    f"{from_account_type}",
                    f"{to_account_type}",
                    f"{asset}",
                    f"{amount}",
                )
            )
        )
        await _execute_transfer_with_client(
            client,
            exchange_id,
            {"asset": asset, "amount": amount, **step},
            progress,
        )
        _fund_log(
            (
                log_message(
                    'main_modules_module_fund_transfer.execute_follow_up_transfer_chain_01',
                    f"{exchange_id}",
                    f"{account_name}",
                    f"{index}",
                    f"{total_steps}",
                    f"{from_account_type}",
                    f"{to_account_type}",
                )
            )
        )

    return steps


async def _execute_transfer_intent_with_client(
    client,
    exchange_id: str,
    account_name: str,
    progress: _FundOperation,
    *,
    asset: str,
    amount: str,
    from_row_id: str,
    to_row_id: str,
    pair_slug: Optional[str] = None,
    symbol: Optional[str] = None,
    currency_pair: Optional[str] = None,
    settle: Optional[str] = None,
) -> Dict[str, Any]:
    from_text = str(from_row_id or "").strip()
    to_text = str(to_row_id or "").strip()
    if not from_text or not to_text or from_text == to_text:
        raise ValueError(fi18n("ui.backend.text.selected_account_route_unsupported"))

    asset_text = str(asset or "").strip().upper()
    amount_text = str(amount or "").strip()
    steps = _build_follow_up_transfer_steps(
        exchange_id,
        asset=asset_text,
        from_row_id=from_text,
        to_row_id=to_text,
        pair_slug=pair_slug,
        symbol=symbol,
        currency_pair=currency_pair,
        settle=settle,
    )
    if not steps:
        raise ValueError(fi18n("ui.backend.text.selected_account_route_unsupported"))

    _fund_log(
        (
            log_message(
                'main_modules_module_fund_transfer.execute_transfer_intent_with_client_06',
                f"{exchange_id}",
                f"{account_name}",
                f"{from_text}",
                f"{to_text}",
                f"{asset_text}",
                f"{amount_text}",
                f"{len(steps)}",
            )
        )
    )

    raw_responses: List[Any] = []
    total_steps = len(steps)
    for index, step in enumerate(steps, start=1):
        from_account_type = str(_payload_value(step, "fromAccountType", "from_account_type") or "").strip()
        to_account_type = str(_payload_value(step, "toAccountType", "to_account_type") or "").strip()
        _fund_log(
            (
                log_message(
                    'main_modules_module_fund_transfer.execute_transfer_intent_with_client_05',
                    f"{exchange_id}",
                    f"{account_name}",
                    f"{index}",
                    f"{total_steps}",
                    f"{from_account_type}",
                    f"{to_account_type}",
                    f"{asset_text}",
                    f"{amount_text}",
                )
            )
        )
        try:
            raw_response = await _execute_transfer_with_client(
                client,
                exchange_id,
                {"asset": asset_text, "amount": amount_text, **step},
                progress,
            )
        except Exception as exc:
            _fund_log(
                (
                    log_message(
                        'main_modules_module_fund_transfer.execute_transfer_intent_with_client_04',
                        f"{exchange_id}",
                        f"{account_name}",
                        f"{index}",
                        f"{total_steps}",
                        f"{from_account_type}",
                        f"{to_account_type}",
                        f"{asset_text}",
                        f"{amount_text}",
                        f"{exc}",
                    )
                )
            )
            raise
        raw_responses.append(raw_response)
        _fund_log(
            (
                log_message(
                    'main_modules_module_fund_transfer.execute_transfer_intent_with_client_03',
                    f"{exchange_id}",
                    f"{account_name}",
                    f"{index}",
                    f"{total_steps}",
                    f"{from_account_type}",
                    f"{to_account_type}",
                )
            )
        )

    _fund_log(
        (
            log_message(
                'main_modules_module_fund_transfer.execute_transfer_intent_with_client_01',
                f"{exchange_id}",
                f"{account_name}",
                f"{from_text}",
                f"{to_text}",
                f"{total_steps}",
            )
        )
    )
    return {
        "raw": raw_responses,
        "steps": steps,
    }


async def _list_binance_earn_positions(client, *, asset=None, category=None) -> Dict[str, Any]:
    categories = [str(category).strip().upper()] if str(category or "").strip() else _enabled_earn_category_codes("binance")
    categories = _filter_enabled_earn_categories("binance", categories)
    items: List[Dict[str, Any]] = []
    raw: Dict[str, Any] = {}
    if "FLEXIBLE" in categories:
        flexible_raw = await client.get_flexible_earn_positions(asset=asset)
        raw["FLEXIBLE"] = _to_plain(flexible_raw)
        for row in _extract_rows(flexible_raw):
            item = _attach_earn_nature(
                _normalize_item(
                    row,
                    category="FLEXIBLE",
                    asset_keys=("asset",),
                    amount_keys=("totalAmount", "amount", "holdingAmount"),
                    product_keys=("productId",),
                    redeemable_keys=("redeemableAmount", "amount"),
                ),
                "binance",
                raw_item=row,
            )
            item["activityId"] = str(item.get("productId") or item.get("raw", {}).get("productId") or "").strip()
            item["displayName"] = str(
                _first_value(row, "productName", "projectName", "name", "title", "displayName")
                or item["activityId"]
                or ""
            ).strip()
            items.append(item)
    if "LOCKED" in categories:
        locked_raw = await client.get_locked_earn_positions(asset=asset)
        raw["LOCKED"] = _to_plain(locked_raw)
        for row in _extract_rows(locked_raw):
            item = _attach_earn_nature(
                _normalize_item(
                    row,
                    category="LOCKED",
                    asset_keys=("asset",),
                    amount_keys=("amount", "holdingAmount", "totalAmount"),
                    product_keys=("projectId", "productId"),
                    position_keys=("positionId",),
                    redeemable_keys=("redeemableAmount", "amount"),
                ),
                "binance",
                raw_item=row,
            )
            item["activityId"] = str(item.get("positionId") or item.get("productId") or item.get("raw", {}).get("positionId") or item.get("raw", {}).get("projectId") or "").strip()
            item["displayName"] = str(
                _first_value(row, "productName", "projectName", "name", "title", "displayName")
                or item["activityId"]
                or ""
            ).strip()
            items.append(item)
    for item in items:
        if not str(item.get("activityId") or "").strip():
            item["activityId"] = str(item.get("productId") or item.get("positionId") or "").strip()
        if not str(item.get("displayName") or "").strip():
            item["displayName"] = str(item.get("activityId") or item.get("asset") or "").strip()
    return {"items": items, "raw": raw}


async def _list_okx_earn_positions(client, *, asset=None) -> Dict[str, Any]:
    response = await client.get_savings_positions(asset=asset)
    items = []
    for row in _extract_rows(response):
        item = _attach_earn_nature(
            _normalize_item(
                row,
                category="SAVINGS",
                asset_keys=("ccy",),
                amount_keys=("amt",),
                redeemable_keys=("amt",),
            ),
            "okx",
            raw_item=row,
        )
        item["activityId"] = str(_first_value(row, "productId", "prdId", "id", "ccy") or "").strip()
        item["displayName"] = str(
            _first_value(row, "productName", "prdName", "name", "title", "ccy")
            or item["activityId"]
            or ""
        ).strip()
        items.append(item)
    return {"items": items, "raw": _to_plain(response)}


async def _list_bybit_earn_positions(client, *, category=None, account_type=None) -> Dict[str, Any]:
    categories = [str(category).strip()] if str(category or "").strip() else _enabled_earn_category_codes("bybit")
    categories = _filter_enabled_earn_categories("bybit", categories)
    items: List[Dict[str, Any]] = []
    raw: Dict[str, Any] = {}
    for current_category in categories:
        response = await _invoke_account_assets_method(
            client,
            "bybit",
            "get_earn_positions",
            category=current_category,
            account_type=account_type,
        )
        raw[current_category] = _to_plain(response)
        product_raw = {}
        product_lookup: Dict[str, Dict[str, Any]] = {}
        if callable(getattr(client, "get_earn_product_info", None)):
            try:
                product_raw = await _invoke_account_assets_method(
                    client,
                    "bybit",
                    "get_earn_product_info",
                    category=current_category,
                )
                raw[f"{current_category}:products"] = _to_plain(product_raw)
                for product_row in _extract_rows(product_raw):
                    product_id = str(_first_value(product_row, "productId", "product_id") or "").strip()
                    if product_id:
                        product_lookup[product_id] = product_row
            except Exception:
                product_raw = {}
        for row in _extract_rows(response):
            product_id = str(_first_value(row, "productId", "product_id") or "").strip()
            product_item = product_lookup.get(product_id)
            item = _attach_earn_nature(
                _normalize_item(
                    row,
                    category=current_category,
                    asset_keys=("coin", "asset"),
                    amount_keys=("amount", "stakeAmount", "holdingAmount"),
                    product_keys=("productId",),
                    position_keys=("orderId", "positionId"),
                    redeemable_keys=("redeemableAmount", "availableAmount", "amount"),
                    extra={"accountType": _first_value(row, "accountType")},
                ),
                "bybit",
                raw_item=row,
                product_item=product_item,
            )
            item["activityId"] = str(item.get("productId") or item.get("positionId") or "").strip()
            item["displayName"] = str(
                _first_value(row, "productName", "name", "title", "displayName")
                or item["activityId"]
                or ""
            ).strip()
            items.append(item)
    return {"items": items, "raw": raw}


async def _list_bitget_earn_positions(client, *, asset=None, period_type=None) -> Dict[str, Any]:
    categories = [str(period_type).strip()] if str(period_type or "").strip() else _enabled_earn_category_codes("bitget")
    categories = _filter_enabled_earn_categories("bitget", categories)
    items: List[Dict[str, Any]] = []
    raw: Dict[str, Any] = {}
    asset_text = str(asset or "").strip().upper()
    for current_period in categories:
        response = await _invoke_account_assets_method(
            client,
            "bitget",
            "get_savings_assets",
            period_type=current_period,
            asset=asset,
        )
        raw[current_period] = _to_plain(response)
        for row in _extract_rows(response):
            item = _attach_earn_nature(
                _normalize_item(
                    row,
                    category=current_period,
                    asset_keys=("productCoin", "asset", "coin"),
                    amount_keys=("holdAmount", "amount", "holdingAmount", "principal"),
                    product_keys=("productId",),
                    position_keys=("orderId",),
                    redeemable_keys=("redeemableAmount", "availableAmount", "holdAmount", "amount"),
                    extra={
                        "periodType": _first_value(row, "periodType"),
                        "status": _first_value(row, "status"),
                        "allowRedemption": _first_value(row, "allowRedemption"),
                        "advanceRedeem": _first_value(row, "advanceRedeem"),
                    },
                ),
                "bitget",
                raw_item=row,
            )
            item["activityId"] = str(item.get("productId") or item.get("positionId") or "").strip()
            item["displayName"] = str(
                _first_value(row, "productName", "name", "title", "displayName")
                or item["activityId"]
                or ""
            ).strip()
            if asset_text and str(item.get("asset") or "").strip().upper() != asset_text:
                continue
            items.append(item)
    return {"items": items, "raw": raw}


async def _list_gate_earn_positions(client, *, asset=None) -> Dict[str, Any]:
    uni_raw = {}
    fixed_raw = {}
    try:
        uni_raw = await _invoke_account_assets_method(client, "gateio", "get_uni_earn_positions")
    except Exception:
        pass
    try:
        fixed_raw = await _invoke_account_assets_method(
            client,
            "gateio",
            "get_fixed_term_positions",
            asset=asset,
        )
    except Exception:
        pass
    items: List[Dict[str, Any]] = []

    for row in _extract_rows(uni_raw):
        normalized = _attach_earn_nature(
            _normalize_item(
                row,
                category="UNI",
                asset_keys=("currency",),
                amount_keys=("amount",),
                product_keys=("currency",),
                redeemable_keys=("amount",),
            ),
            "gateio",
            raw_item=row,
        )
        if asset and str(normalized.get("asset") or "").strip().upper() != str(asset).strip().upper():
            continue
        normalized["activityId"] = str(normalized.get("productId") or normalized.get("asset") or "").strip()
        normalized["displayName"] = str(
            _first_value(row, "productName", "name", "title", "displayName")
            or normalized["activityId"]
            or ""
        ).strip()
        items.append(normalized)

    for row in _extract_rows(fixed_raw):
        normalized = _attach_earn_nature(
            _normalize_item(
                row,
                category="FIXED_TERM",
                asset_keys=("asset", "currency"),
                amount_keys=("amount", "principal"),
                product_keys=("product_id", "productId"),
                position_keys=("order_id", "orderId"),
                redeemable_keys=("redeemable_amount", "availableAmount", "amount"),
            ),
            "gateio",
            raw_item=row,
        )
        if asset and str(normalized.get("asset") or "").strip().upper() != str(asset).strip().upper():
            continue
        normalized["activityId"] = str(normalized.get("productId") or normalized.get("positionId") or "").strip()
        normalized["displayName"] = str(
            _first_value(row, "productName", "name", "title", "displayName")
            or normalized["activityId"]
            or ""
        ).strip()
        items.append(normalized)

    return {
        "items": items,
        "raw": {
            "UNI": _to_plain(uni_raw),
            "FIXED_TERM": _to_plain(fixed_raw),
        },
    }


async def _list_hyperliquid_earn_positions(client) -> Dict[str, Any]:
    response = await _invoke_account_assets_method(client, "hyperliquid", "get_earn_positions")
    plain = _to_plain(response)
    user_state = dict(plain.get("userState") or {})
    spot_meta = dict(plain.get("spotMeta") or {})
    token_name_map = _hyperliquid_build_token_name_map(spot_meta)
    reserve_map = _hyperliquid_borrow_lend_reserve_map(plain.get("reserveStates"))
    items: List[Dict[str, Any]] = []
    for token_index, state in _hyperliquid_extract_token_state_entries(user_state.get("tokenToState")):
        supply = dict(state.get("supply") or {})
        supply_value = _decimal_to_text(_first_value(supply, "value"))
        if not supply_value:
            continue
        token_name = token_name_map.get(token_index) or token_index
        reserve_state = dict(reserve_map.get(token_index) or {})
        items.append(
            {
                "category": "SUPPLY",
                "earnNature": EARN_NATURE_FLEXIBLE,
                "earn_nature": EARN_NATURE_FLEXIBLE,
                "asset": token_name,
                "amount": supply_value,
                "redeemableAmount": supply_value,
                "tokenIndex": token_index,
                "activityId": token_index,
                "displayName": token_name,
                "reserveRaw": reserve_state,
                "raw": {
                    "tokenIndex": token_index,
                    "supply": supply,
                    "borrow": dict(state.get("borrow") or {}),
                },
            }
        )
    return {
        "items": items,
        "userState": user_state,
        "reserveStates": plain.get("reserveStates"),
        "spotMeta": spot_meta,
        "raw": plain,
    }


async def _list_earn_positions_with_client(
    client,
    exchange_id: str,
    *,
    asset=None,
    category=None,
    account_type=None,
    period_type=None,
):
    if exchange_id == "binance":
        return await _list_binance_earn_positions(client, asset=asset, category=category)
    if exchange_id == "okx":
        return await _list_okx_earn_positions(client, asset=asset)
    if exchange_id == "bybit":
        return await _list_bybit_earn_positions(client, category=category, account_type=account_type)
    if exchange_id == "bitget":
        return await _list_bitget_earn_positions(client, asset=asset, period_type=period_type or category)
    if exchange_id == "gateio":
        return await _list_gate_earn_positions(client, asset=asset)
    if exchange_id == "hyperliquid":
        return await _list_hyperliquid_earn_positions(client)
    raise ValueError(fi18n("ui.backend.text.exchange_unsupported", {"p0": exchange_id}))


async def _list_earn_positions(
    exchange_id: str,
    account_name: str,
    *,
    asset=None,
    category=None,
    account_type=None,
    period_type=None,
):
    async def _handler(client):
        response = await _list_earn_positions_with_client(
            client,
            exchange_id,
            asset=asset,
            category=category,
            account_type=account_type,
            period_type=period_type,
        )
        return _apply_earn_display_name_mappings(exchange_id, response)

    return await _with_client(exchange_id, account_name, _handler)


def _build_catalog(exchange_id: Optional[str] = None) -> Dict[str, Any]:
    exchanges = [exchange_id] if exchange_id else list(TRANSFER_CATALOG.keys())
    return {
        "exchanges": [
            {
                "exchange": item,
                "transfer": TRANSFER_CATALOG[item],
                "earn": {"categories": EARN_CATALOG.get(item, [])},
            }
            for item in exchanges
        ]
    }


@router.get("/account/fund-transfer/catalog")
async def get_fund_transfer_catalog_api(exchange: Optional[str] = Query(default=None)):
    try:
        normalized_exchange = _normalize_exchange_id(exchange) if exchange else None
        return _build_catalog(normalized_exchange)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/account/fund-transfer/earn-positions")
async def list_earn_positions_api(
    exchange: str,
    account: str,
    asset: Optional[str] = None,
    category: Optional[str] = None,
    account_type: Optional[str] = Query(default=None, alias="accountType"),
    period_type: Optional[str] = Query(default=None, alias="periodType"),
):
    try:
        exchange_id = _normalize_exchange_id(exchange)
        account_name = _normalize_account_name(account)
        response = await _run_guarded(
            lambda: _list_earn_positions(
                exchange_id,
                account_name,
                asset=asset,
                category=category,
                account_type=account_type,
                period_type=period_type,
            ),
            action_label=fi18n('ui.backend.text.module_fund_transfer_text_001'),
            exchange_id=exchange_id,
            account_name=account_name,
        )
        return {"exchange": exchange_id, "account": account_name, **response}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/account/fund-transfer/earn-display-name")
async def save_earn_display_name_api(payload: EarnDisplayNameMappingRequest):
    try:
        exchange_id = _normalize_earn_mapping_exchange_id(payload.exchange)
        activity_id = _normalize_earn_mapping_activity_id(payload.activity_id)
        display_name = _normalize_earn_mapping_display_name(payload.display_name)
        if not activity_id:
            raise ValueError(fi18n("ui.backend.text.earn_activity_id_required"))
        if not display_name:
            raise ValueError(fi18n("ui.backend.text.earn_activity_name_required"))

        state = _load_earn_name_mappings_state()
        items = list(state.get("items") or [])
        previous_name = ""
        next_items = []
        replaced = False
        for item in items:
            if (
                str(item.get("exchange") or "").strip().lower() == exchange_id
                and _normalize_earn_mapping_activity_id(item.get("activityId")) == activity_id
            ):
                previous_name = _normalize_earn_mapping_display_name(item.get("displayName"))
                next_items.append(
                    {
                        "exchange": exchange_id,
                        "activityId": activity_id,
                        "displayName": display_name,
                    }
                )
                replaced = True
                continue
            next_items.append(item)

        if not replaced:
            next_items.append(
                {
                    "exchange": exchange_id,
                    "activityId": activity_id,
                    "displayName": display_name,
                }
            )

        saved_state = _save_earn_name_mappings_state({"items": next_items})
        exchange_log_name = {
            "binance": "Binance",
            "okx": "OKX",
            "bybit": "Bybit",
            "bitget": "Bitget",
            "gateio": "Gate",
            "hyperliquid": "Hyperliquid",
        }.get(exchange_id, exchange_id)
        _fund_log(
            log_message(
                'main_modules_module_fund_transfer.save_earn_display_name_api_01',
                f"{exchange_log_name}",
                f"{activity_id}",
                f"{previous_name or log_message('main_modules_module_fund_transfer.save_earn_display_name_api_02')}",
                f"{display_name}",
            )
        )
        return {
            "exchange": exchange_id,
            "activityId": activity_id,
            "displayName": display_name,
            "previousDisplayName": previous_name,
            "items": list(saved_state.get('items') or []),
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/account/fund-transfer/snapshot")
async def get_fund_transfer_snapshot_api(
    exchange: str,
    account: str,
    asset: Optional[str] = None,
    pair_slug: Optional[str] = Query(default=None, alias="pairSlug"),
    currency_pair: Optional[str] = Query(default=None, alias="currencyPair"),
    include_earn_positions: bool = Query(default=True, alias="includeEarnPositions"),
    reason: Optional[str] = None,
):
    try:
        exchange_id = _normalize_exchange_id(exchange)
        account_name = _normalize_account_name(account)

        async def _handler(client):
            return await _build_fund_snapshot_with_client(
                client,
                exchange_id,
                account_name,
                asset=asset,
                pair_slug=pair_slug,
                currency_pair=currency_pair,
                include_earn_positions=include_earn_positions,
                reason=reason or "manual",
            )

        snapshot = await _run_guarded(
            lambda: _with_client(exchange_id, account_name, _handler),
            action_label=fi18n('ui.backend.text.module_fund_transfer_text_002'),
            exchange_id=exchange_id,
            account_name=account_name,
            timeout=FUND_POST_ACTION_REFRESH_TIMEOUT_SECONDS if reason == "post_action" else None,
        )
        return {"exchange": exchange_id, "account": account_name, "snapshot": snapshot}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/account/fund-transfer/transfer")
async def create_fund_transfer_api(payload: FundTransferRequest):
    try:
        exchange_id = _normalize_exchange_id(payload.exchange)
        account_name = _normalize_account_name(payload.account)
        payload_data = payload.model_dump(by_alias=True, exclude={"request_id"}, exclude_none=True)

        async def _handler(client, progress):
            _fund_log(
                (
                    log_message(
                        'main_modules_module_fund_transfer.handler_11',
                        f"{exchange_id}",
                        f"{account_name}",
                        f"{payload.from_account_type}",
                        f"{payload.to_account_type}",
                        f"{payload.asset}",
                        f"{payload.amount}",
                    )
                )
            )
            try:
                raw_response = await _execute_transfer_with_client(client, exchange_id, payload_data, progress)
            except Exception as exc:
                _fund_log(
                    (
                        log_message(
                            'main_modules_module_fund_transfer.handler_10',
                            f"{exchange_id}",
                            f"{account_name}",
                            f"{payload.from_account_type}",
                            f"{payload.to_account_type}",
                            f"{payload.asset}",
                            f"{payload.amount}",
                            f"{exc}",
                        )
                    )
                )
                raise
            _fund_log(
                (
                    log_message(
                        'main_modules_module_fund_transfer.handler_09',
                        f"{exchange_id}",
                        f"{account_name}",
                        f"{payload.from_account_type}",
                        f"{payload.to_account_type}",
                        f"{payload.asset}",
                        f"{payload.amount}",
                    )
                )
            )

            return {"raw": raw_response}

        return await _run_fund_operation(
            payload, exchange_id, account_name,
            fi18n('ui.backend.text.binance_account_assets_transfer_funds_001'), _handler,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/account/fund-transfer/transfer-chain")
async def create_fund_transfer_chain_api(payload: FundTransferIntentRequest):
    try:
        exchange_id = _normalize_exchange_id(payload.exchange)
        account_name = _normalize_account_name(payload.account)

        async def _handler(client, progress):
            return await _execute_transfer_intent_with_client(
                client,
                exchange_id,
                account_name,
                progress,
                asset=payload.asset,
                amount=payload.amount,
                from_row_id=payload.from_row_id,
                to_row_id=payload.to_row_id,
                pair_slug=payload.pair_slug,
                symbol=payload.symbol,
                currency_pair=payload.currency_pair,
                settle=payload.settle,
            )

        return await _run_fund_operation(
            payload, exchange_id, account_name,
            fi18n('ui.backend.text.binance_account_assets_transfer_funds_001'), _handler,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/account/fund-transfer/earn-redeem")
async def create_earn_redeem_api(payload: EarnRedeemRequest):
    try:
        exchange_id = _normalize_exchange_id(payload.exchange)
        account_name = _normalize_account_name(payload.account)
        payload_data = payload.model_dump(by_alias=True, exclude={"request_id"}, exclude_none=True)

        async def _handler(client, progress):
            category_text = str(payload.category or payload.period_type or "").strip().upper()
            target_row_id = str(payload.target_row_id or "").strip()
            landing_row_id = _resolve_redeem_landing_row_id(
                exchange_id,
                category=category_text,
                target_row_id=target_row_id,
            )

            if exchange_id == "binance":
                if category_text == "FLEXIBLE":
                    payload_data["destAccount"] = "FUND" if landing_row_id == "funding" else "SPOT"
                elif category_text == "LOCKED":
                    payload_data.pop("destAccount", None)

            _fund_log(
                (
                    log_message(
                        'main_modules_module_fund_transfer.handler_07',
                        f"{exchange_id}",
                        f"{account_name}",
                        f"{payload.category or payload.period_type or ''}",
                        f"{payload.asset or ''}",
                        f"{payload.amount or ''}",
                        f"{target_row_id or '-'}",
                    )
                )
            )

            redeem_response = await _execute_earn_redeem_with_client(client, exchange_id, payload_data, progress)
            _fund_log(
                (
                    log_message(
                        'main_modules_module_fund_transfer.handler_06',
                        f"{exchange_id}",
                        f"{account_name}",
                        f"{payload.category or payload.period_type or ''}",
                        f"{payload.asset or ''}",
                        f"{payload.amount or ''}",
                    )
                )
            )

            follow_up_steps = await _execute_follow_up_transfer_chain(
                client,
                exchange_id,
                account_name,
                progress,
                asset=str(payload.asset or "").strip().upper(),
                amount=str(payload.amount or "").strip(),
                from_row_id=landing_row_id,
                to_row_id=target_row_id,
                pair_slug=payload.pair_slug,
                symbol=payload.symbol,
                currency_pair=payload.currency_pair,
                settle=payload.settle,
            )

            partial_success = bool(
                landing_row_id and target_row_id and landing_row_id != target_row_id and not follow_up_steps
            )
            if partial_success:
                route_text = f"{landing_row_id} -> {target_row_id}"
                _fund_log(
                    (
                        log_message('main_modules_module_fund_transfer.handler_03', f"{exchange_id}", f"{account_name}", f"{route_text}")
                    )
                )
            _fund_log(
                (
                    log_message(
                        'main_modules_module_fund_transfer.handler_01',
                        f"{exchange_id}",
                        f"{account_name}",
                        f"{len(follow_up_steps)}",
                    )
                )
            )
            return {
                "raw": redeem_response,
                "landingRowId": landing_row_id,
                "followUpSteps": follow_up_steps,
                "partialSuccess": partial_success,
            }

        return await _run_fund_operation(
            payload, exchange_id, account_name,
            fi18n('ui.backend.text.module_fund_transfer_text_003'), _handler,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
