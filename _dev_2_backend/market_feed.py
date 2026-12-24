
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
# market_feed.py | V8.0 - Intent-driven subscription aggregation
import asyncio
import inspect
import json
import math
import os
import re
import time
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import websockets

import exchanges.utils as exchange_utils
from exchanges.core.account import load_account_details
from exchanges.core.constants import LOCAL_DEMO_FLAG
from exchanges.utils import dlog, get_exchange_adapter
from main_modules import module_subscription_data
from main_modules.module_market_data_id import market_data_ids
from market_feed_refresh import SubscriptionRefreshMixin

# Configuration
STALE_THRESHOLD = 2.0
REST_FAST_COOLDOWN_DEFAULT = 1.0
REST_SLOW_COOLDOWN_DEFAULT = 60.0
TEMP_SUB_DEFAULT_TTL = 15.0
MODE_SWITCH_RETRY_SEC = 5.0
OWNER_STREAM_SETTLE_TIMEOUT_SEC = 6.0
FEED_WS_RECONNECT_DELAYS_SECONDS = (3.0, 6.0, 12.0, 24.0, 45.0, 60.0)

SUPPORTED_FEED_MODES = {"THRIFTY", "SAVER", "PRECISION"}
SUPPORTED_CHANNEL_MODES = {"WS", "REST_FAST", "REST_SLOW"}
DEFAULT_WS_ROUTE = "DEFAULT"
BINANCE_FUTURES_MARKET_WS_ROUTE = "MARKET"
BINANCE_FUTURES_PUBLIC_WS_ROUTE = "PUBLIC"
BINANCE_FUTURES_WS_ROUTES = {BINANCE_FUTURES_MARKET_WS_ROUTE, BINANCE_FUTURES_PUBLIC_WS_ROUTE}
BINANCE_FUTURES_MARKET_PRICE_TYPES = {"LAST", "MARK", "INDEX"}
BINANCE_FUTURES_PUBLIC_PRICE_TYPES = {"MID", "BEST_BID", "BEST_ASK"}
DEFAULT_MARKET_TYPE = "FUTURES"
SUPPORTED_PRICE_ENVS = {"LIVE", "DEMO"}
SUPPORTED_PRICE_TYPES = {"LAST", "MARK", "INDEX", "MID", "ORACLE", "BEST_BID", "BEST_ASK"}
DEFAULT_PRICE_TYPE = "LAST"
HYPERLIQUID_WS_ONLY_PRICE_TYPES = {"LAST"}


def _parse_feed_mode(value):
    mode = str(value or "").strip().upper()
    if mode in SUPPORTED_FEED_MODES:
        return mode
    return None


def _normalize_feed_mode(value, fallback="SAVER"):
    mode = _parse_feed_mode(value)
    if mode:
        return mode
    fallback_mode = _parse_feed_mode(fallback)
    return fallback_mode or "SAVER"


def _mode_to_channel(mode: str) -> str:
    normalized = _normalize_feed_mode(mode)
    if normalized == "PRECISION":
        return "WS"
    if normalized == "THRIFTY":
        return "REST_SLOW"
    return "REST_FAST"


def _channel_label(mode: str) -> str:
    normalized = str(mode or "").upper()
    if normalized == "WS":
        return "WebSocket"
    if normalized == "REST_SLOW":
        return "REST API SLOW"
    if normalized == "REST_FAST":
        return "REST API FAST"
    return "REST"


def _channel_rest_cooldown(mode: str) -> float:
    normalized = str(mode or "").upper()
    if normalized == "REST_SLOW":
        return float(module_subscription_data.get_rest_slow_interval_seconds())
    return float(module_subscription_data.get_rest_fast_interval_seconds())


def _safe_channel_mode(value: Any, fallback: str = "REST_FAST") -> str:
    normalized = str(value or "").strip().upper()
    if normalized in SUPPORTED_CHANNEL_MODES:
        return normalized
    fallback_norm = str(fallback or "").strip().upper()
    return fallback_norm if fallback_norm in SUPPORTED_CHANNEL_MODES else "REST_FAST"


def _rest_fallback_mode_for_desired(desired_mode: str) -> str:
    return "REST_SLOW" if _safe_channel_mode(desired_mode) == "REST_SLOW" else "REST_FAST"


def _extract_temp_ref_expire_ts(raw_value: Any) -> float:
    if isinstance(raw_value, dict):
        raw_value = raw_value.get("expire_ts")
    try:
        return float(raw_value or 0.0)
    except Exception:
        return 0.0


def _extract_temp_ref_intent(raw_value: Any, fallback: str = "SAVER") -> str:
    if isinstance(raw_value, dict):
        return _normalize_feed_mode(raw_value.get("intent"), fallback)
    return _normalize_feed_mode(None, fallback)


def _normalize_market_type(value: Any, fallback: str = DEFAULT_MARKET_TYPE) -> str:
    raw = str(value or "").strip().upper()
    if raw in {"SPOT", "CASH"}:
        return "SPOT"
    if raw in {"FUTURES", "FUTURE", "SWAP", "PERP", "PERPETUAL", "CONTRACT"}:
        return "FUTURES"
    fb = str(fallback or "").strip().upper()
    if fb in {"SPOT", "FUTURES"}:
        return fb
    return DEFAULT_MARKET_TYPE


def _market_type_label(value: str) -> str:
    return "Spot" if str(value or "").upper() == "SPOT" else "Futures"


def _normalize_exchange(value: Any) -> str:
    return str(value or "").strip().lower()


def _normalize_symbol(value: Any) -> str:
    return str(value or "").strip().upper()


def _parse_price_env(value: Any) -> Optional[str]:
    env = str(value or "").strip().upper()
    if env in SUPPORTED_PRICE_ENVS:
        return env
    return None


def _normalize_price_env(value: Any, fallback: str = "LIVE") -> str:
    env = _parse_price_env(value)
    if env:
        return env
    fb = _parse_price_env(fallback)
    return fb or "LIVE"


def _parse_price_type(value: Any) -> Optional[str]:
    price_type = str(value or "").strip().upper()
    if price_type in SUPPORTED_PRICE_TYPES:
        return price_type
    return None


def _normalize_price_type(value: Any, fallback: str = DEFAULT_PRICE_TYPE) -> str:
    price_type = _parse_price_type(value)
    if price_type:
        return price_type
    fallback_price_type = _parse_price_type(fallback)
    return fallback_price_type or DEFAULT_PRICE_TYPE


def _normalize_ws_route(value: Any) -> str:
    route = str(value or "").strip().upper()
    if route in BINANCE_FUTURES_WS_ROUTES:
        return route
    return DEFAULT_WS_ROUTE


def _ws_route_label(value: Any) -> str:
    route = _normalize_ws_route(value)
    if route == BINANCE_FUTURES_MARKET_WS_ROUTE:
        return " Market"
    if route == BINANCE_FUTURES_PUBLIC_WS_ROUTE:
        return " Public"
    return ""


def _normalize_price_map(raw_prices: Any) -> Dict[str, float]:
    normalized: Dict[str, float] = {}
    if not isinstance(raw_prices, dict):
        return normalized
    for raw_key, raw_value in raw_prices.items():
        price_type = _parse_price_type(raw_key)
        if not price_type:
            continue
        try:
            price = float(raw_value)
        except Exception:
            continue
        if math.isfinite(price) and price > 0:
            normalized[price_type] = price
    return normalized


def _resolve_default_subscription_price_type(exchange: Any, intent: Any = None) -> str:
    if _normalize_exchange(exchange) == "hyperliquid" and _mode_to_channel(intent) in {"REST_FAST", "REST_SLOW"}:
        return "MID"
    return DEFAULT_PRICE_TYPE


def _resolve_subscription_intent(exchange, price_type, intent):
    if exchange == "hyperliquid" and price_type in HYPERLIQUID_WS_ONLY_PRICE_TYPES:
        return "PRECISION"
    return intent


def _resolve_profile_subscription_price_type(
    exchange: Any,
    *,
    explicit_price_type: Any = None,
    profile_price_type: Any = None,
    profile_price_type_explicit: Any = False,
    intent: Any = None,
) -> tuple[str, bool]:
    explicit_normalized = _parse_price_type(explicit_price_type)
    if explicit_normalized:
        return explicit_normalized, True

    profile_normalized = _parse_price_type(profile_price_type)
    if profile_normalized and profile_price_type_explicit:
        return profile_normalized, bool(profile_price_type_explicit)

    return _resolve_default_subscription_price_type(exchange, intent), False


def _short_feed_id(stream_key: str) -> str:
    return market_data_ids.allocate("feed", stream_key)


def _display_symbol(symbol: str) -> str:
    sym = _normalize_symbol(symbol)
    if not sym:
        return "--"
    if "/" in sym:
        return sym
    if "_" in sym:
        base, quote = sym.split("_", 1)
        if base and quote:
            return f"{base}/{quote}"
        return sym
    quote_candidates = [
        "USDT",
        "USDC",
        "USDH",
        "USDE",
        "USDP",
        "BUSD",
        "FDUSD",
        "EUR",
        "USD",
        "BRL",
        "TRY",
        "AED",
        "PLN",
        "ARS",
        "AUD",
        "COP",
        "GBP",
        "IDR",
        "KZT",
        "MXN",
        "SGD",
        "UAH",
        "ZAR",
        "JPY",
        "BTC",
        "ETH",
    ]
    for quote in quote_candidates:
        if sym.endswith(quote) and len(sym) > len(quote):
            return f"{sym[:-len(quote)]}/{quote}"
    return sym


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class MarketFeed(SubscriptionRefreshMixin):
    STALE_THRESHOLD = STALE_THRESHOLD

    def __init__(self):
        # key = f"{exchange}|{market_type}|{price_type}|{symbol}"
        self.streams: Dict[str, Dict[str, Any]] = {}
        self.owner_to_streams = defaultdict(set)  # owner_token -> set(stream_key)
        self.binance_retired_bindings: Dict[str, Dict[str, set[str]]] = {}
        self.ws_stream_memberships = {}
        self.ws_symbol_counts = {}
        self.ws_symbol_snapshots = {}

        self.ws_connections = {}  # {exchange|market_type|price_env: ws_object}
        self.ws_connection_tasks: Dict[str, asyncio.Task] = {}
        self.ws_connection_states: Dict[str, Dict[str, Any]] = {}
        self.stream_switch_tasks: Dict[str, asyncio.Task] = {}
        self.rest_poll_task: Optional[asyncio.Task] = None
        self.temp_subscription_gc_task: Optional[asyncio.Task] = None

        self.lock = asyncio.Lock()
        self.running = True
        self.current_mode = (
            exchange_utils.FEED_MODE if exchange_utils.FEED_MODE in SUPPORTED_FEED_MODES else "SAVER"
        )
        self.task_feed_profile_resolver = None

        # Funding-rate cache
        self.funding_cache = {}

    async def start(self):
        if self.ws_connection_tasks or self.rest_poll_task or self.temp_subscription_gc_task:
            self.running = True
            return

        self.running = True
        dlog("FEED", log_message('market_feed.start_01'))
        target_exchanges = ["binance", "gateio", "bybit", "okx", "bitget", "hyperliquid"]
        target_market_types = (DEFAULT_MARKET_TYPE, "SPOT")
        for ex in target_exchanges:
            for market_type in target_market_types:
                for ws_route in self._ws_routes_for_connection(ex, market_type):
                    live_key = self._build_ws_connection_key(ex, market_type, "LIVE", ws_route)
                    self.ws_connections[live_key] = None
                    self.ws_connection_tasks[live_key] = asyncio.create_task(
                        self._maintain_connection(ex, market_type, "LIVE", ws_route),
                        name=f"feed_ws_{live_key.replace('|', '_').lower()}",
                    )
        for market_type in target_market_types:
            for ws_route in self._ws_routes_for_connection("binance", market_type):
                binance_demo_key = self._build_ws_connection_key("binance", market_type, "DEMO", ws_route)
                self.ws_connections[binance_demo_key] = None
                self.ws_connection_tasks[binance_demo_key] = asyncio.create_task(
                    self._maintain_connection("binance", market_type, "DEMO", ws_route),
                    name=f"feed_ws_{binance_demo_key.replace('|', '_').lower()}",
                )
        self.rest_poll_task = asyncio.create_task(self._run_rest_poll_loop(), name="feed_rest_poll_loop")
        self.temp_subscription_gc_task = asyncio.create_task(
            self._run_temp_subscription_gc_loop(),
            name="feed_temp_subscription_gc_loop",
        )

    async def stop(self):
        self.running = False
        refresh_tasks = []
        async with self.lock:
            for stream in self.streams.values():
                task = stream.get("refresh_task")
                if task and not task.done():
                    task.cancel()
                    refresh_tasks.append(task)
            for task in self.stream_switch_tasks.values():
                try:
                    task.cancel()
                except Exception:
                    pass
            self.stream_switch_tasks.clear()
            self.streams.clear()
            self.owner_to_streams.clear()
            self.binance_retired_bindings.clear()
            self.ws_stream_memberships.clear()
            self.ws_symbol_counts.clear()
            self.ws_symbol_snapshots.clear()

        background_tasks = [task for task in self.ws_connection_tasks.values() if task]
        background_tasks.extend(refresh_tasks)
        background_tasks.extend(task for task in [self.rest_poll_task, self.temp_subscription_gc_task] if task)
        self.ws_connection_tasks.clear()
        self.ws_connection_states.clear()
        self.rest_poll_task = None
        self.temp_subscription_gc_task = None

        for task in background_tasks:
            try:
                task.cancel()
            except Exception:
                pass

        if background_tasks:
            await asyncio.gather(*background_tasks, return_exceptions=True)

        await self._close_all_ws()

    def set_task_feed_profile_resolver(self, resolver):
        self.task_feed_profile_resolver = resolver

    async def _resolve_task_profile(self, task_id: Optional[str]) -> Dict[str, str]:
        fallback = {
            "intent": _normalize_feed_mode(self.current_mode),
            "market_type": DEFAULT_MARKET_TYPE,
            "account_name": "",
            "scope_tag": "TASK",
            "price_type": DEFAULT_PRICE_TYPE,
            "price_type_explicit": False,
        }
        if not task_id or not callable(self.task_feed_profile_resolver):
            return fallback

        try:
            resolved = self.task_feed_profile_resolver(task_id)
            if inspect.isawaitable(resolved):
                resolved = await resolved
            if not isinstance(resolved, dict):
                return fallback
            return {
                "intent": _normalize_feed_mode(
                    resolved.get("intent")
                    or resolved.get("feedMode")
                    or resolved.get("feed_mode"),
                    fallback["intent"],
                ),
                "market_type": _normalize_market_type(
                    resolved.get("market_type")
                    or resolved.get("marketType")
                    or resolved.get("market_type_code"),
                    fallback["market_type"],
                ),
                "account_name": str(
                    resolved.get("account_name")
                    or resolved.get("account")
                    or resolved.get("accountName")
                    or ""
                ).strip(),
                "scope_tag": str(resolved.get("scope_tag") or resolved.get("scope") or "TASK"),
                "price_type": _normalize_price_type(
                    resolved.get("price_type")
                    or resolved.get("priceType")
                    or fallback["price_type"],
                    fallback["price_type"],
                ),
                "price_type_explicit": bool(resolved.get("price_type_explicit")),
            }
        except Exception:
            return fallback

    def _resolve_price_env(self, exchange: str, account_name: Optional[str], preset: Any = None) -> str:
        preset_env = _parse_price_env(preset)
        if preset_env:
            return preset_env

        exchange_norm = _normalize_exchange(exchange)
        if exchange_norm != "binance":
            return "LIVE"

        account_norm = str(account_name or "").strip()
        if not account_norm:
            return "LIVE"

        try:
            details = load_account_details(exchange_norm, account_norm)
        except Exception as exc:
            raise ValueError(fi18n("ui.backend.text.market_feed_binance_account_environment_unavailable",
                                   {"p0": account_norm})) from exc
        if not details:
            raise ValueError(fi18n("ui.backend.text.market_feed_binance_account_environment_unavailable",
                                   {"p0": account_norm}))
        return "DEMO" if details.get(LOCAL_DEMO_FLAG) else "LIVE"

    def _price_env_candidates(self, exchange, preset):
        explicit = _parse_price_env(preset)
        if explicit:
            return (explicit,)
        return ("LIVE", "DEMO") if exchange == "binance" else ("LIVE",)

    def _find_subscriptions_no_lock(self, exchange, market_type, symbol, price_type, owner_token, account, preset):
        matches = []
        for candidate in self._price_env_candidates(exchange, preset):
            key = self._build_stream_key(exchange, market_type, symbol, candidate, price_type)
            stream = self.streams.get(key)
            owner_data = stream["persistent_refs"].get(owner_token) if stream else None
            accounts = set(self.binance_retired_bindings.get(owner_token, {}).get(key, ()))
            if owner_data:
                accounts.update(owner_data["account_counts"])
            if account in accounts:
                matches.append((key, account, candidate))
            elif not account and len(accounts) == 1:
                matches.append((key, next(iter(accounts)), candidate))
        return matches

    def _subscription_environment_no_lock(self, exchange, market_type, symbol, price_type, owner_token, account, preset):
        matches = self._find_subscriptions_no_lock(exchange, market_type, symbol, price_type, owner_token, account, preset)
        if len(matches) > 1:
            raise ValueError(fi18n("ui.backend.text.market_feed_binance_account_environment_ambiguous"))
        if matches:
            _, resolved_account, environment = matches[0]
            return environment, resolved_account
        if exchange == "binance" and owner_token and not _parse_price_env(preset):
            environments = set()
            for key in self.owner_to_streams.get(owner_token, ()):
                stream = self.streams[key]
                if stream["exchange"] == "binance" and account in stream["persistent_refs"][owner_token]["account_counts"]:
                    environments.add(stream["price_env"])
            for key, accounts in self.binance_retired_bindings.get(owner_token, {}).items():
                if account in accounts:
                    environments.add(key.split("|", 3)[2])
            if len(environments) > 1:
                raise ValueError(fi18n("ui.backend.text.market_feed_binance_account_environment_ambiguous"))
            if environments:
                return environments.pop(), account
        return self._resolve_price_env(exchange, account, preset), account

    def _remember_retired_binance_bindings_no_lock(self, stream):
        if stream["exchange"] != "binance" or not stream["persistent_refs"]:
            return
        for owner_token, owner_data in stream["persistent_refs"].items():
            bindings = self.binance_retired_bindings.setdefault(owner_token, {})
            bindings.setdefault(stream["key"], set()).update(owner_data["account_counts"])

    def _forget_retired_binance_binding_no_lock(self, key, owner_token, account):
        bindings = self.binance_retired_bindings.get(owner_token)
        if not bindings or key not in bindings:
            return
        accounts = bindings[key]
        accounts.discard(account)
        if not accounts:
            bindings.pop(key)
        if not bindings:
            self.binance_retired_bindings.pop(owner_token)

    def _resolve_subscriber(self):
        try:
            stack = inspect.stack(context=0)
            for frame in stack[2:]:
                filename = os.path.basename(frame.filename)
                if filename == "market_feed.py":
                    continue
                caller = f"{filename}:{frame.lineno}::{frame.function}"
                locals_map = frame.frame.f_locals if frame.frame else {}
                task_id = locals_map.get("task_id")
                parent_task_id = locals_map.get("parent_task_id")
                if task_id:
                    return f"{caller} | task_id={task_id}"
                if parent_task_id:
                    return f"{caller} | parent_task_id={parent_task_id}"
                return caller
        except Exception:
            pass
        return fi18n('ui.backend.text.market_feed_resolve_subscriber_001')

    def _extract_task_id_from_text(self, text: str) -> Optional[str]:
        raw = str(text or "")
        if not raw:
            return None
        patterns = [
            r"task_id=([0-9A-Za-z_-]{4,})",
            r"taskId=([0-9A-Za-z_-]{4,})",
            r"TASK:([0-9A-Za-z_-]{4,})",
        ]
        for pattern in patterns:
            match = re.search(pattern, raw)
            if match:
                return str(match.group(1))
        return None

    def _build_stream_key(
        self,
        exchange: str,
        market_type: str,
        symbol: str,
        price_env: str = "LIVE",
        price_type: str = DEFAULT_PRICE_TYPE,
    ) -> str:
        return (
            f"{exchange}|{market_type}|{_normalize_price_env(price_env)}|"
            f"{_normalize_price_type(price_type)}|{symbol}"
        )

    def _ws_routes_for_connection(self, exchange: str, market_type: str) -> tuple[str, ...]:
        if (
            _normalize_exchange(exchange) == "binance"
            and _normalize_market_type(market_type, DEFAULT_MARKET_TYPE) == "FUTURES"
        ):
            return (BINANCE_FUTURES_MARKET_WS_ROUTE, BINANCE_FUTURES_PUBLIC_WS_ROUTE)
        return (DEFAULT_WS_ROUTE,)

    def _build_ws_connection_key(
        self,
        exchange: str,
        market_type: str,
        price_env: str = "LIVE",
        ws_route: str = DEFAULT_WS_ROUTE,
    ) -> str:
        return (
            f"{exchange}|{_normalize_market_type(market_type, DEFAULT_MARKET_TYPE)}|"
            f"{_normalize_price_env(price_env)}|{_normalize_ws_route(ws_route)}"
        )

    def _stream_matches_ws_route_no_lock(self, stream: Dict[str, Any], ws_route: str = DEFAULT_WS_ROUTE) -> bool:
        exchange_norm = _normalize_exchange(stream.get("exchange"))
        market_type_norm = _normalize_market_type(stream.get("market_type"), DEFAULT_MARKET_TYPE)
        if exchange_norm != "binance" or market_type_norm != "FUTURES":
            return True

        route_norm = _normalize_ws_route(ws_route)
        target_price_type = _normalize_price_type(stream.get("target_price_type"), DEFAULT_PRICE_TYPE)
        if route_norm == BINANCE_FUTURES_MARKET_WS_ROUTE:
            return target_price_type in BINANCE_FUTURES_MARKET_PRICE_TYPES
        if route_norm == BINANCE_FUTURES_PUBLIC_WS_ROUTE:
            return target_price_type in BINANCE_FUTURES_PUBLIC_PRICE_TYPES
        return True

    def _stream_tag(self, stream: Dict[str, Any]) -> str:
        return f"FEED-{stream['feed_id']}"

    def _sync_ws_membership_no_lock(self, stream: Dict[str, Any]):
        """仅在订阅成员变化时更新连接名单；同币种多价格类型共享一个订阅。"""
        key = stream["key"]
        previous = self.ws_stream_memberships.get(key, ())
        current = ()
        if self._total_ref_count_no_lock(stream) > 0 and self._stream_requires_ws_no_lock(stream):
            routes = dict.fromkeys((DEFAULT_WS_ROUTE, *self._ws_routes_for_connection(
                stream["exchange"], stream["market_type"]
            )))
            current = tuple(
                self._build_ws_connection_key(
                    stream["exchange"], stream["market_type"], stream["price_env"], route
                )
                for route in routes if self._stream_matches_ws_route_no_lock(stream, route)
            )
        if previous == current:
            return
        symbol = stream["symbol"]
        for connection_key in set(previous) - set(current):
            counts = self.ws_symbol_counts[connection_key]
            counts[symbol] -= 1
            if counts[symbol] == 0:
                del counts[symbol]
                self.ws_symbol_snapshots.pop(connection_key, None)
            if not counts:
                del self.ws_symbol_counts[connection_key]
        for connection_key in set(current) - set(previous):
            counts = self.ws_symbol_counts.setdefault(connection_key, {})
            if symbol not in counts:
                self.ws_symbol_snapshots.pop(connection_key, None)
            counts[symbol] = counts.get(symbol, 0) + 1
        if current:
            self.ws_stream_memberships[key] = current
        else:
            self.ws_stream_memberships.pop(key, None)

    def _total_ref_count_no_lock(self, stream: Dict[str, Any]) -> int:
        total_perm = 0
        for owner_data in stream["persistent_refs"].values():
            total_perm += int(owner_data.get("count", 0))
        return total_perm + len(stream["temp_refs"])

    async def build_subscription_runtime_summary(self, resolve_reference_cb=None) -> Dict[str, Any]:
        now_ts = time.time()
        raw_items = []

        async with self.lock:
            for stream in self.streams.values():
                actual_mode = self._enforce_fast_rest_fallback_no_lock(stream)
                desired_mode = self._desired_channel_no_lock(stream)
                references = []
                for owner_token, owner_data in stream["persistent_refs"].items():
                    if not isinstance(owner_data, dict):
                        continue
                    references.append(
                        {
                            "ref_type": "PERSISTENT",
                            "owner_key": str(owner_token or "").strip(),
                            "owner_text": str(owner_token or "").strip(),
                            "count": max(1, int(owner_data.get("count", 0) or 0)),
                            "intent": _normalize_feed_mode(owner_data.get("intent")),
                            "task_id": str(owner_data.get("task_id") or "").strip(),
                        }
                    )
                for owner_text, temp_ref in stream["temp_refs"].items():
                    try:
                        ttl_remaining = max(0.0, _extract_temp_ref_expire_ts(temp_ref) - now_ts)
                    except Exception:
                        ttl_remaining = 0.0
                    references.append(
                        {
                            "ref_type": "TEMP",
                            "owner_key": str(owner_text or "").strip(),
                            "owner_text": str(owner_text or "").strip(),
                            "count": 1,
                            "intent": _extract_temp_ref_intent(temp_ref, "SAVER"),
                            "task_id": "",
                            "ttl_remaining_seconds": ttl_remaining,
                        }
                    )

                raw_items.append(
                    {
                        "feed_id": str(stream.get("feed_id") or "").strip(),
                        "exchange": str(stream.get("exchange") or "").strip(),
                        "market_type": _normalize_market_type(stream.get("market_type"), DEFAULT_MARKET_TYPE),
                        "price_type": _normalize_price_type(
                            stream.get("target_price_type"),
                            DEFAULT_PRICE_TYPE,
                        ),
                        "symbol": str(stream.get("symbol") or "").strip(),
                        "display_symbol": str(stream.get("symbol_display") or "").strip() or _display_symbol(stream.get("symbol")),
                        "price_env": _normalize_price_env(stream.get("price_env"), "LIVE"),
                        "account_name": str(stream.get("account_name") or "").strip(),
                        "effective_mode": actual_mode,
                        "actual_mode": actual_mode,
                        "desired_mode": desired_mode,
                        "switching_target": str(stream.get("switching_target") or "").strip().upper(),
                        "channel_status": str(stream.get("last_channel_status") or "").strip().upper(),
                        "channel_status_message": str(stream.get("last_channel_status_message") or "").strip(),
                        "channel_error": str(stream.get("last_channel_error") or "").strip(),
                        "ref_count": self._total_ref_count_no_lock(stream),
                        "references": references,
                    }
                )

        items = []
        for raw_item in raw_items:
            references = []
            direction_set = set()
            for reference in raw_item["references"]:
                resolved_reference = dict(reference)
                if callable(resolve_reference_cb):
                    try:
                        extra = resolve_reference_cb(dict(reference), dict(raw_item))
                        if inspect.isawaitable(extra):
                            extra = await extra
                        if isinstance(extra, dict):
                            resolved_reference.update(extra)
                    except Exception:
                        pass

                direction = str(resolved_reference.get("direction") or "").strip().upper()
                if direction in {"LONG", "SHORT"}:
                    direction_set.add(direction)

                references.append(
                    {
                        "owner_key": str(resolved_reference.get("owner_key") or reference.get("owner_key") or "").strip(),
                        "type": str(resolved_reference.get("type") or reference.get("ref_type") or "").strip().upper(),
                        "title": str(resolved_reference.get("title") or resolved_reference.get("owner_text") or "--").strip() or "--",
                        "detail": str(resolved_reference.get("detail") or "").strip(),
                        "count": max(1, int(resolved_reference.get("count", 1) or 1)),
                        "direction": direction if direction in {"LONG", "SHORT"} else "UNKNOWN",
                        "task_id": str(resolved_reference.get("task_id") or "").strip(),
                        "plan_id": str(resolved_reference.get("plan_id") or "").strip(),
                        "is_temporary": bool(resolved_reference.get("is_temporary", reference.get("ref_type") == "TEMP")),
                        "intent": str(resolved_reference.get("intent") or reference.get("intent") or "").strip().upper(),
                    }
                )

            references.sort(
                key=lambda item: (
                    0 if item["type"] == "TASK" else 1,
                    0 if not item["is_temporary"] else 1,
                    -int(item["count"] or 0),
                    item["title"],
                )
            )

            direction = "UNKNOWN"
            if len(direction_set) == 1:
                direction = next(iter(direction_set))
            elif len(direction_set) > 1:
                direction = "MIXED"

            items.append(
                {
                    "feed_id": raw_item["feed_id"],
                    "exchange": raw_item["exchange"],
                    "market_type": raw_item["market_type"],
                    "price_type": raw_item["price_type"],
                    "symbol": raw_item["symbol"],
                    "display_symbol": raw_item["display_symbol"],
                    "price_env": raw_item["price_env"],
                    "account_name": raw_item["account_name"],
                    "effective_mode": raw_item["effective_mode"],
                    "actual_mode": raw_item["actual_mode"],
                    "desired_mode": raw_item["desired_mode"],
                    "switching_target": raw_item["switching_target"],
                    "channel_status": raw_item["channel_status"],
                    "channel_status_message": raw_item["channel_status_message"],
                    "channel_error": raw_item["channel_error"],
                    "direction": direction,
                    "ref_count": max(0, int(raw_item["ref_count"] or 0)),
                    "references": references,
                }
            )

        items.sort(
            key=lambda item: (
                -int(item["ref_count"] or 0),
                item["exchange"],
                item["market_type"],
                item["price_type"],
                item["display_symbol"],
                item["feed_id"],
            )
        )
        return {
            "updated_at": _now_iso(),
            "count": len(items),
            "items": items,
        }

    def _intent_ref_counts_no_lock(self, stream: Dict[str, Any]) -> Dict[str, int]:
        counts = {"THRIFTY": 0, "SAVER": 0, "PRECISION": 0}
        for owner_data in stream["persistent_refs"].values():
            mode = _normalize_feed_mode(owner_data.get("intent"))
            counts[mode] = counts.get(mode, 0) + int(owner_data.get("count", 0) or 0)
        for temp_ref in stream["temp_refs"].values():
            mode = _normalize_feed_mode(
                temp_ref.get("intent") if isinstance(temp_ref, dict) else None,
                "SAVER",
            )
            counts[mode] = counts.get(mode, 0) + 1
        return counts

    def _desired_channel_no_lock(self, stream: Dict[str, Any]) -> str:
        if bool(stream.get("force_ws")):
            return "WS"
        counts = self._intent_ref_counts_no_lock(stream)
        if counts.get("PRECISION", 0) > 0:
            return "WS"
        if counts.get("SAVER", 0) > 0:
            return "REST_FAST"
        return "REST_SLOW"

    def _enforce_fast_rest_fallback_no_lock(self, stream: Dict[str, Any]) -> str:
        desired = self._desired_channel_no_lock(stream)
        current = _safe_channel_mode(stream.get("effective_mode"))
        if desired in {"WS", "REST_FAST"} and current == "REST_SLOW":
            stream["effective_mode"] = "REST_FAST"
            stream["last_channel_status"] = "FALLBACK"
            stream["last_channel_status_message"] = fi18n('ui.backend.text.market_feed_enforce_fast_rest_fallback_no_lock_001')
            current = "REST_FAST"
        return current

    def _stream_requires_ws_no_lock(self, stream: Dict[str, Any]) -> bool:
        current = stream.get("effective_mode")
        target = stream.get("switching_target")
        return current == "WS" or target == "WS"

    def _stream_requires_rest_no_lock(self, stream: Dict[str, Any]) -> bool:
        current = stream.get("effective_mode")
        target = stream.get("switching_target")
        return current in {"REST_FAST", "REST_SLOW"} or target in {"REST_FAST", "REST_SLOW"}

    def _ensure_stream_no_lock(
        self,
        exchange: str,
        market_type: str,
        symbol: str,
        initial_mode: str,
        price_env: str = "LIVE",
        account_name: str = "",
        price_type: str = DEFAULT_PRICE_TYPE,
        allow_price_fallback: bool = False,
    ) -> Dict[str, Any]:
        price_env_norm = _normalize_price_env(price_env)
        target_price_type = _normalize_price_type(price_type)
        key = self._build_stream_key(
            exchange,
            market_type,
            symbol,
            price_env_norm,
            target_price_type,
        )
        stream = self.streams.get(key)
        if stream:
            if account_name and not stream.get("account_name"):
                stream["account_name"] = account_name
            if allow_price_fallback:
                stream["allow_price_fallback"] = True
            return stream
        created = {
            "key": key,
            "feed_id": _short_feed_id(key),
            "exchange": exchange,
            "market_type": market_type,
            "symbol": symbol,
            "symbol_display": _display_symbol(symbol),
            "target_price_type": target_price_type,
            "cache_price_type": "",
            "allow_price_fallback": bool(allow_price_fallback),
            "price_updated": asyncio.Event(),
            "price_env": price_env_norm,
            "account_name": str(account_name or "").strip(),
            "cache_price": 0.0,
            "cache_ts": 0.0,
            "price_types": {},
            "price_type_timestamps": {},
            "ws_last_update": 0.0,
            "fast_rest_last_update": 0.0,
            "slow_rest_last_update": 0.0,
            "fallback_rest_last_update": 0.0,
            "fast_rest_last_call": 0.0,
            "slow_rest_last_call": 0.0,
            "fallback_rest_last_call": 0.0,
            "effective_mode": initial_mode if initial_mode in SUPPORTED_CHANNEL_MODES else "REST_FAST",
            "switching_target": None,
            "switching_started_at": 0.0,
            "last_channel_status": "UNKNOWN",
            "last_channel_status_message": "",
            "last_channel_error": "",
            "force_ws": (
                exchange == "hyperliquid"
                and target_price_type in HYPERLIQUID_WS_ONLY_PRICE_TYPES
            ),
            "persistent_refs": {},  # owner_token -> {count, intent, task_id}
            "temp_refs": {},  # owner_token -> {expire_ts, intent}
        }
        self.streams[key] = created
        return created

    def _reassign_owner_to_profile_stream_no_lock(
        self,
        owner_token: str,
        *,
        target_task_id: str,
        target_profile: Dict[str, Any],
        source_stream: Dict[str, Any],
        owner_data: Dict[str, Any],
    ) -> list[str]:
        move_count = max(0, int(owner_data.get("count", 0) or 0))
        if move_count <= 0:
            source_stream["persistent_refs"].pop(owner_token, None)
            self._sync_ws_membership_no_lock(source_stream)
            return []

        target_intent = _normalize_feed_mode(
            target_profile.get("intent"),
            self.current_mode,
        )
        if owner_data.get("price_type_explicit"):
            target_price_type, explicit_price_type = source_stream["target_price_type"], True
        else:
            target_price_type, explicit_price_type = _resolve_profile_subscription_price_type(
                source_stream["exchange"],
                profile_price_type=target_profile.get("price_type"),
                profile_price_type_explicit=target_profile.get("price_type_explicit"),
                intent=target_intent,
            )
        target_intent = _resolve_subscription_intent(
            source_stream["exchange"], target_price_type, target_intent,
        )
        target_stream = self._ensure_stream_no_lock(
            exchange=str(source_stream.get("exchange") or "").strip(),
            market_type=_normalize_market_type(source_stream.get("market_type"), DEFAULT_MARKET_TYPE),
            symbol=str(source_stream.get("symbol") or "").strip(),
            initial_mode=_mode_to_channel(target_intent),
            price_env=_normalize_price_env(source_stream.get("price_env"), "LIVE"),
            account_name=str(
                target_profile.get("account_name")
                or source_stream.get("account_name")
                or ""
            ).strip(),
            price_type=target_price_type,
            allow_price_fallback=not explicit_price_type,
        )
        target_key = str(target_stream.get("key") or "").strip()
        source_key = str(source_stream.get("key") or "").strip()
        moved_accounts = owner_data["account_counts"]

        if target_key == source_key:
            target_owner_data = target_stream["persistent_refs"].get(owner_token)
            if isinstance(target_owner_data, dict):
                if target_owner_data is owner_data:
                    target_owner_data["intent"] = target_intent
                    target_owner_data["task_id"] = target_task_id
                else:
                    target_owner_data["count"] = int(target_owner_data.get("count", 0) or 0) + move_count
                    for account, count in moved_accounts.items():
                        accounts = target_owner_data["account_counts"]
                        accounts[account] = accounts.get(account, 0) + count
                    target_owner_data["intent"] = target_intent
                    target_owner_data["task_id"] = target_task_id
            else:
                target_owner_data = {
                    "count": move_count,
                    "intent": target_intent,
                    "task_id": target_task_id,
                    "account_counts": dict(moved_accounts),
                }
                target_stream["persistent_refs"][owner_token] = target_owner_data
            self.owner_to_streams[owner_token].add(source_key)
            target_owner_data["price_type_explicit"] = explicit_price_type
            self._sync_ws_membership_no_lock(source_stream)
            return [source_key]

        target_owner_data = target_stream["persistent_refs"].get(owner_token)
        if not isinstance(target_owner_data, dict):
            target_owner_data = {
                "count": 0,
                "intent": target_intent,
                "task_id": target_task_id,
                "account_counts": {},
            }
            target_stream["persistent_refs"][owner_token] = target_owner_data

        target_owner_data["count"] = int(target_owner_data.get("count", 0) or 0) + move_count
        for account, count in moved_accounts.items():
            accounts = target_owner_data["account_counts"]
            accounts[account] = accounts.get(account, 0) + count
        target_owner_data["intent"] = target_intent
        target_owner_data["task_id"] = target_task_id
        target_owner_data["price_type_explicit"] = explicit_price_type

        source_stream["persistent_refs"].pop(owner_token, None)
        owner_stream_keys = self.owner_to_streams.get(owner_token)
        if owner_stream_keys is not None:
            owner_stream_keys.discard(source_key)
            if not owner_stream_keys:
                self.owner_to_streams.pop(owner_token, None)

        self.owner_to_streams[owner_token].add(target_key)
        self._sync_ws_membership_no_lock(source_stream)
        self._sync_ws_membership_no_lock(target_stream)
        return [source_key, target_key]

    async def _remove_stream_if_empty(self, stream_key: str):
        async with self.lock:
            stream = self.streams.get(stream_key)
            if not stream:
                return
            if self._total_ref_count_no_lock(stream) > 0:
                return

            self._delete_stream_no_lock(stream)

    def _log_ref_change(self, stream: Dict[str, Any], before_count: int, after_count: int):
        if before_count == after_count:
            return
        mode_label = _channel_label(stream.get("effective_mode"))
        env_label = "Demo" if _normalize_price_env(stream.get("price_env"), "LIVE") == "DEMO" else "Live"
        msg = (
            log_message(
                'market_feed.log_ref_change_01',
                f"{stream['symbol_display']}",
                f"{stream['exchange'].capitalize()}",
                f"{_market_type_label(stream['market_type'])}",
                f"{_normalize_price_type(stream.get('target_price_type'), DEFAULT_PRICE_TYPE)}",
                f"{env_label}",
                f"{mode_label}",
                f"{before_count}",
                f"{after_count}",
            )
        )
        dlog(self._stream_tag(stream), msg)

    def _log_subscription_death(self, stream):
        dlog(self._stream_tag(stream), log_message('market_feed.log_subscription_death_01'))

    async def _ensure_switch_worker(self, stream_key: str):
        async with self.lock:
            existing = self.stream_switch_tasks.get(stream_key)
            if existing and not existing.done():
                return
            task = asyncio.create_task(self._run_switch_worker(stream_key))
            self.stream_switch_tasks[stream_key] = task

    async def _reconcile_stream(self, stream_key: str):
        await self._remove_stream_if_empty(stream_key)
        async with self.lock:
            stream = self.streams.get(stream_key)
            if not stream:
                return
            desired = self._desired_channel_no_lock(stream)
            current = self._enforce_fast_rest_fallback_no_lock(stream)
            if desired == current and not stream.get("switching_target"):
                self._sync_ws_membership_no_lock(stream)
                return
            stream["switching_target"] = desired
            stream["switching_started_at"] = time.time()
            self._sync_ws_membership_no_lock(stream)
        await self._ensure_switch_worker(stream_key)

    async def _run_switch_worker(self, stream_key: str):
        retry_count = 0
        worker_stream = None
        try:
            while self.running:
                async with self.lock:
                    stream = self.streams.get(stream_key)
                    if not stream:
                        return
                    if worker_stream is None:
                        worker_stream = stream
                    elif stream is not worker_stream:
                        return
                    if self._total_ref_count_no_lock(stream) <= 0:
                        return
                    desired = self._desired_channel_no_lock(stream)
                    current = self._enforce_fast_rest_fallback_no_lock(stream)
                    if desired == current:
                        stream["switching_target"] = None
                        self._sync_ws_membership_no_lock(stream)
                        stream["last_channel_status"] = "OK"
                        stream["last_channel_status_message"] = ""
                        return
                    stream["switching_target"] = desired
                    started_at = time.time()
                    stream["switching_started_at"] = started_at
                    self._sync_ws_membership_no_lock(stream)
                    stream_tag = self._stream_tag(stream)
                    from_label = _channel_label(current)
                    to_label = _channel_label(desired)

                dlog(stream_tag, log_message('market_feed.run_switch_worker_06', f"{from_label}", f"{to_label}"))
                dlog(stream_tag, log_message('market_feed.run_switch_worker_05', f"{to_label}"))
                ready = await self._wait_channel_ready(stream_key, desired, started_at, timeout_sec=MODE_SWITCH_RETRY_SEC)
                if ready:
                    async with self.lock:
                        stream = self.streams.get(stream_key)
                        if not stream:
                            return
                        latest_desired = self._desired_channel_no_lock(stream)
                        if latest_desired != desired:
                            continue
                        stream["effective_mode"] = desired
                        stream["switching_target"] = None
                        self._sync_ws_membership_no_lock(stream)
                        stream["last_channel_status"] = "OK"
                        stream["last_channel_status_message"] = ""
                        stream["last_channel_error"] = ""
                    dlog(stream_tag, log_message('market_feed.run_switch_worker_04', f"{to_label}"))
                    dlog(stream_tag, log_message('market_feed.run_switch_worker_03', f"{from_label}", f"{to_label}"))
                    retry_count = 0
                    continue

                retry_count += 1
                async with self.lock:
                    stream = self.streams.get(stream_key)
                    if stream:
                        latest_desired = self._desired_channel_no_lock(stream)
                        latest_current = _safe_channel_mode(stream.get("effective_mode"))
                        if latest_desired == "WS" and latest_current == "REST_FAST":
                            stream["last_channel_status"] = "FALLBACK"
                            stream["last_channel_status_message"] = fi18n('ui.backend.text.market_feed_run_switch_worker_005')
                        elif latest_desired != latest_current:
                            stream["last_channel_status"] = "ERROR"
                            stream["last_channel_status_message"] = fi18n('ui.backend.text.market_feed_run_switch_worker_006')
                dlog(stream_tag, log_message('market_feed.run_switch_worker_02', f"{retry_count}"))
                await asyncio.sleep(MODE_SWITCH_RETRY_SEC)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            async with self.lock:
                stream = self.streams.get(stream_key)
                stream_tag = self._stream_tag(stream) if stream else "FEED"
            dlog(stream_tag, log_message('market_feed.run_switch_worker_01', f"{exc}"))
        finally:
            async with self.lock:
                stream = self.streams.get(stream_key)
                if stream is worker_stream and stream and self._total_ref_count_no_lock(stream) > 0:
                    stream["switching_target"] = None
                    self._sync_ws_membership_no_lock(stream)

    async def _wait_channel_ready(self, stream_key: str, target_mode: str, started_at: float, timeout_sec: float = 5.0):
        deadline = time.time() + timeout_sec
        while self.running and time.time() < deadline:
            async with self.lock:
                stream = self.streams.get(stream_key)
                if not stream:
                    return False
                if self._total_ref_count_no_lock(stream) <= 0:
                    return False
                if target_mode == "WS":
                    if float(stream.get("ws_last_update", 0.0)) > started_at:
                        return True
                else:
                    rest_update_key = "slow_rest_last_update" if target_mode == "REST_SLOW" else "fast_rest_last_update"
                    if float(stream.get(rest_update_key, 0.0)) > started_at:
                        return True
            await asyncio.sleep(0.2)
        return False

    async def subscribe(
        self,
        exchange,
        symbol,
        owner=None,
        market_type=None,
        intent=None,
        task_id=None,
        price_type=None,
        account_name=None,
        price_env=None,
    ):
        exchange_norm = _normalize_exchange(exchange)
        symbol_norm = _normalize_symbol(symbol)
        owner_text = str(owner or self._resolve_subscriber())
        parsed_task_id = task_id or self._extract_task_id_from_text(owner_text) or self._extract_task_id_from_text(
            self._resolve_subscriber()
        )
        owner_token = f"TASK:{parsed_task_id}" if parsed_task_id else f"CALLER:{owner_text}"

        profile = await self._resolve_task_profile(parsed_task_id)
        intent_norm = _normalize_feed_mode(intent, profile["intent"])
        market_type_norm = _normalize_market_type(market_type, profile["market_type"])
        target_price_type, explicit_price_type = _resolve_profile_subscription_price_type(
            exchange_norm,
            explicit_price_type=price_type,
            profile_price_type=profile.get("price_type"),
            profile_price_type_explicit=profile.get("price_type_explicit"),
            intent=intent_norm,
        )
        intent_norm = _resolve_subscription_intent(exchange_norm, target_price_type, intent_norm)
        resolved_account_name = str(account_name or profile.get("account_name") or "").strip()
        account_binding = resolved_account_name.lower() if exchange_norm == "binance" else ""
        initial_mode = _mode_to_channel(intent_norm)

        before = 0
        after = 0
        stream_snapshot = None
        async with self.lock:
            price_env, account_binding = self._subscription_environment_no_lock(
                exchange_norm, market_type_norm, symbol_norm, target_price_type, owner_token, account_binding, price_env,
            )
            stream = self._ensure_stream_no_lock(
                exchange=exchange_norm,
                market_type=market_type_norm,
                symbol=symbol_norm,
                initial_mode=initial_mode,
                price_env=price_env,
                account_name=resolved_account_name,
                price_type=target_price_type,
                allow_price_fallback=not explicit_price_type,
            )
            before = self._total_ref_count_no_lock(stream)

            owner_data = stream["persistent_refs"].get(owner_token)
            if not owner_data:
                owner_data = {"count": 0, "intent": intent_norm, "task_id": parsed_task_id, "account_counts": {}}
                stream["persistent_refs"][owner_token] = owner_data
            owner_data["count"] = int(owner_data.get("count", 0)) + 1
            accounts = owner_data["account_counts"]
            accounts[account_binding] = accounts.get(account_binding, 0) + 1
            owner_data["intent"] = intent_norm
            owner_data["task_id"] = parsed_task_id
            owner_data["price_type_explicit"] = bool(owner_data.get("price_type_explicit")) or explicit_price_type

            stream_key = stream["key"]
            self.owner_to_streams[owner_token].add(stream_key)
            self._forget_retired_binance_binding_no_lock(stream_key, owner_token, account_binding)
            self._enforce_fast_rest_fallback_no_lock(stream)
            after = self._total_ref_count_no_lock(stream)
            self._sync_ws_membership_no_lock(stream)
            stream_snapshot = {
                "feed_id": stream["feed_id"],
                "symbol_display": stream["symbol_display"],
                "exchange": stream["exchange"],
                "market_type": stream["market_type"],
                "target_price_type": stream["target_price_type"],
                "price_env": stream.get("price_env"),
                "effective_mode": stream["effective_mode"],
            }

        if stream_snapshot:
            self._log_ref_change(stream_snapshot, before, after)
        await self._reconcile_stream(stream_key)

    async def unsubscribe(
        self,
        exchange,
        symbol,
        owner=None,
        market_type=None,
        task_id=None,
        price_type=None,
        account_name=None,
        price_env=None,
    ):
        exchange_norm = _normalize_exchange(exchange)
        symbol_norm = _normalize_symbol(symbol)
        owner_text = str(owner or self._resolve_subscriber())
        parsed_task_id = task_id or self._extract_task_id_from_text(owner_text) or self._extract_task_id_from_text(
            self._resolve_subscriber()
        )
        owner_token = f"TASK:{parsed_task_id}" if parsed_task_id else f"CALLER:{owner_text}"

        profile = await self._resolve_task_profile(parsed_task_id)
        market_type_norm = _normalize_market_type(market_type, profile["market_type"])
        target_price_type, _ = _resolve_profile_subscription_price_type(
            exchange_norm,
            explicit_price_type=price_type,
            profile_price_type=profile.get("price_type"),
            profile_price_type_explicit=profile.get("price_type_explicit"),
            intent=profile["intent"],
        )
        resolved_account_name = str(account_name or profile.get("account_name") or "").strip()
        account_binding = resolved_account_name.lower() if exchange_norm == "binance" else ""
        changes = []
        async with self.lock:
            matches = self._find_subscriptions_no_lock(
                exchange_norm, market_type_norm, symbol_norm, target_price_type, owner_token, account_binding, price_env,
            )
            for stream_key, bound_account, _ in matches:
                self._forget_retired_binance_binding_no_lock(stream_key, owner_token, bound_account)
                stream = self.streams.get(stream_key)
                owner_data = stream["persistent_refs"].get(owner_token) if stream else None
                if not owner_data or bound_account not in owner_data["account_counts"]:
                    continue
                before = self._total_ref_count_no_lock(stream)
                accounts = owner_data["account_counts"]
                accounts[bound_account] -= 1
                if accounts[bound_account] == 0:
                    accounts.pop(bound_account)
                owner_data["count"] -= 1
                if owner_data["count"] == 0:
                    stream["persistent_refs"].pop(owner_token, None)
                    keys = self.owner_to_streams[owner_token]
                    keys.discard(stream_key)
                    if not keys:
                        self.owner_to_streams.pop(owner_token)
                self._sync_ws_membership_no_lock(stream)
                changes.append((stream_key, dict(stream), before, self._total_ref_count_no_lock(stream)))

        for stream_key, stream_snapshot, before, after in changes:
            self._log_ref_change(stream_snapshot, before, after)
            await self._reconcile_stream(stream_key)

    async def touch_temporary_subscription(
        self,
        exchange,
        symbol,
        owner=None,
        ttl_seconds=TEMP_SUB_DEFAULT_TTL,
        intent=None,
        market_type=None,
        account_name=None,
        price_env=None,
        price_type=None,
    ):
        owner_text = str(owner or self._resolve_subscriber())
        exchange_norm = _normalize_exchange(exchange)
        symbol_norm = _normalize_symbol(symbol)
        parsed_task_id = self._extract_task_id_from_text(owner_text) or self._extract_task_id_from_text(self._resolve_subscriber())
        profile = await self._resolve_task_profile(parsed_task_id)
        intent_norm = _normalize_feed_mode(intent, profile["intent"])
        market_type_norm = _normalize_market_type(market_type, profile["market_type"])
        resolved_account_name = str(account_name or profile.get("account_name") or "").strip()
        target_price_type, explicit_price_type = _resolve_profile_subscription_price_type(
            exchange_norm,
            explicit_price_type=price_type,
            profile_price_type=profile.get("price_type"),
            profile_price_type_explicit=profile.get("price_type_explicit"),
            intent=intent_norm,
        )
        intent_norm = _resolve_subscription_intent(exchange_norm, target_price_type, intent_norm)
        price_env = self._resolve_price_env(exchange_norm, resolved_account_name, preset=price_env)

        try:
            ttl = TEMP_SUB_DEFAULT_TTL if ttl_seconds is None else max(1.0, float(ttl_seconds))
        except Exception:
            ttl = TEMP_SUB_DEFAULT_TTL

        stream_key = self._build_stream_key(
            exchange_norm,
            market_type_norm,
            symbol_norm,
            price_env,
            target_price_type,
        )
        before = 0
        after = 0
        is_new_ref = False
        stream_snapshot = None
        async with self.lock:
            stream = self._ensure_stream_no_lock(
                exchange=exchange_norm,
                market_type=market_type_norm,
                symbol=symbol_norm,
                initial_mode="REST_FAST",
                price_env=price_env,
                account_name=resolved_account_name,
                price_type=target_price_type,
                allow_price_fallback=not explicit_price_type,
            )
            before = self._total_ref_count_no_lock(stream)
            existed = owner_text in stream["temp_refs"]
            stream["temp_refs"][owner_text] = {
                "expire_ts": time.time() + ttl,
                "intent": intent_norm,
            }
            self._enforce_fast_rest_fallback_no_lock(stream)
            after = self._total_ref_count_no_lock(stream)
            is_new_ref = not existed
            self._sync_ws_membership_no_lock(stream)
            stream_snapshot = {
                "feed_id": stream["feed_id"],
                "symbol_display": stream["symbol_display"],
                "exchange": stream["exchange"],
                "market_type": stream["market_type"],
                "target_price_type": stream["target_price_type"],
                "price_env": stream.get("price_env"),
                "effective_mode": stream["effective_mode"],
            }

        # Do not log TTL renewals.
        if is_new_ref and stream_snapshot:
            self._log_ref_change(stream_snapshot, before, after)
        await self._reconcile_stream(stream_key)

    async def release_temporary_subscription(
        self,
        exchange,
        symbol,
        owner=None,
        market_type=None,
        account_name=None,
        price_env=None,
        price_type=None,
    ):
        owner_text = str(owner or self._resolve_subscriber())
        exchange_norm = _normalize_exchange(exchange)
        symbol_norm = _normalize_symbol(symbol)
        parsed_task_id = self._extract_task_id_from_text(owner_text) or self._extract_task_id_from_text(self._resolve_subscriber())
        profile = await self._resolve_task_profile(parsed_task_id)
        market_type_norm = _normalize_market_type(market_type, profile["market_type"])
        target_price_type, _ = _resolve_profile_subscription_price_type(
            exchange_norm,
            explicit_price_type=price_type,
            profile_price_type=profile.get("price_type"),
            profile_price_type_explicit=profile.get("price_type_explicit"),
            intent=profile["intent"],
        )
        changes = []
        async with self.lock:
            for candidate in self._price_env_candidates(exchange_norm, price_env):
                key = self._build_stream_key(exchange_norm, market_type_norm, symbol_norm, candidate, target_price_type)
                stream = self.streams.get(key)
                if stream is None or owner_text not in stream["temp_refs"]:
                    continue
                before = self._total_ref_count_no_lock(stream)
                stream["temp_refs"].pop(owner_text)
                self._sync_ws_membership_no_lock(stream)
                changes.append((key, dict(stream), before, self._total_ref_count_no_lock(stream)))

        for stream_key, stream_snapshot, before, after in changes:
            self._log_ref_change(stream_snapshot, before, after)
            await self._reconcile_stream(stream_key)

    async def _fetch_rest_price_types(
        self,
        exchange,
        symbol,
        market_type,
        account_name: str = "",
        price_env: str = "LIVE",
    ) -> Dict[str, float]:
        adapter = None
        try:
            adapter = await get_exchange_adapter(
                exchange,
                None if exchange == "binance" else account_name or None,
                market_type=market_type,
            )
            rest_price_type = _normalize_price_type(adapter.rest_price_type)
            if exchange == "binance":
                adapter.is_demo = _normalize_price_env(price_env) == "DEMO"
                adapter.is_testnet = adapter.is_demo and _normalize_market_type(market_type) == "FUTURES"
            try:
                if hasattr(adapter, "get_price_types"):
                    price_map = await adapter.get_price_types(symbol)
                    normalized_price_map = _normalize_price_map(price_map)
                    if normalized_price_map:
                        if rest_price_type not in normalized_price_map:
                            try:
                                last_price = await adapter.get_rest_price(symbol, market_type=market_type)
                            except TypeError:
                                last_price = await adapter.get_rest_price(symbol)
                            try:
                                last_price = float(last_price or 0.0)
                            except Exception:
                                last_price = 0.0
                            if last_price > 0:
                                normalized_price_map[rest_price_type] = last_price
                        return normalized_price_map
            except TypeError:
                pass
            except Exception:
                pass

            try:
                price = await adapter.get_rest_price(symbol, market_type=market_type)
            except TypeError:
                price = await adapter.get_rest_price(symbol)
            price = float(price or 0.0)
            if price > 0:
                return {rest_price_type: price}
            return {}
        except Exception:
            return {}
        finally:
            if adapter:
                try:
                    await adapter.close_client()
                except Exception:
                    pass

    async def _fetch_rest_price(
        self,
        exchange,
        symbol,
        market_type,
        account_name: str = "",
        price_env: str = "LIVE",
    ):
        price_map = await self._fetch_rest_price_types(
            exchange,
            symbol,
            market_type,
            account_name=account_name,
            price_env=price_env,
        )
        return float(price_map.get(DEFAULT_PRICE_TYPE, 0.0) or 0.0)

    def _select_stream_price_from_map(
        self,
        stream: Dict[str, Any],
        prices: Dict[str, float],
        *,
        source: str = "",
    ) -> tuple[float, str]:
        normalized_prices = _normalize_price_map(prices)
        if not normalized_prices:
            return 0.0, ""

        target_price_type = _normalize_price_type(
            stream.get("target_price_type"),
            DEFAULT_PRICE_TYPE,
        )
        if target_price_type in normalized_prices:
            return float(normalized_prices[target_price_type]), target_price_type

        if (
            stream.get("allow_price_fallback")
            and str(source).upper() in {"FAST_REST", "SLOW_REST", "FALLBACK_REST", "DIRECT_REST"}
            and stream.get("exchange") == "hyperliquid"
            and target_price_type == "MID"
        ):
            price = normalized_prices.get("MARK", 0.0)
            if price > 0:
                return float(price), "MARK"
        return 0.0, ""

    async def _try_rest_fetch_by_key(self, stream_key: str, channel: str):
        channel_upper = str(channel or "").upper()
        if channel_upper not in {"FAST", "SLOW", "FALLBACK"}:
            channel_upper = "FAST"
        now = time.time()

        exchange = ""
        symbol = ""
        market_type = DEFAULT_MARKET_TYPE
        account_name = ""
        price_env = "LIVE"
        async with self.lock:
            stream = self.streams.get(stream_key)
            if not stream:
                return 0.0
            if channel_upper == "FAST":
                last_call_key = "fast_rest_last_call"
                cooldown = _channel_rest_cooldown("REST_FAST")
            elif channel_upper == "SLOW":
                last_call_key = "slow_rest_last_call"
                cooldown = _channel_rest_cooldown("REST_SLOW")
            else:
                last_call_key = "fallback_rest_last_call"
                cooldown = _channel_rest_cooldown("REST_FAST")
            last_call = float(stream.get(last_call_key, 0.0))
            if now - last_call <= cooldown:
                return 0.0
            stream[last_call_key] = now
            desired_channel = self._desired_channel_no_lock(stream)
            current_channel = self._enforce_fast_rest_fallback_no_lock(stream)
            if channel_upper == "SLOW" and desired_channel != "REST_SLOW" and current_channel != "REST_SLOW":
                return 0.0
            if channel_upper == "FAST" and desired_channel not in {"REST_FAST", "REST_SLOW"} and current_channel != "REST_FAST":
                return 0.0
            exchange = stream["exchange"]
            symbol = stream["symbol"]
            market_type = stream["market_type"]
            account_name = str(stream.get("account_name") or "").strip()
            price_env = _normalize_price_env(stream.get("price_env"), "LIVE")

        fetched_prices = await self._fetch_rest_price_types(
            exchange,
            symbol,
            market_type,
            account_name,
            price_env,
        )
        if not fetched_prices:
            return 0.0

        if channel_upper == "SLOW":
            source = "SLOW_REST"
        elif channel_upper == "FAST":
            source = "FAST_REST"
        else:
            source = "FALLBACK_REST"
        async with self.lock:
            if self.streams.get(stream_key) is not stream:
                return 0.0
            received, _ = self._select_stream_price_from_map(stream, fetched_prices, source=source)
            prices = self._rest_prices_not_superseded(stream, fetched_prices, now)
            selected, _ = self._select_stream_price_from_map(stream, prices, source=source)
            self._update_stream_prices_no_lock(stream, prices, source=source)
            if received > 0:
                # 通道已就绪与缓存是否允许覆盖是两件事，避免较新的WS阻止切回REST。
                update_key = {
                    "FAST_REST": "fast_rest_last_update",
                    "SLOW_REST": "slow_rest_last_update",
                    "FALLBACK_REST": "fallback_rest_last_update",
                }[source]
                stream[update_key] = time.time()
            return selected

    async def get_price(
        self,
        exchange,
        symbol,
        task_id=None,
        mode=None,
        market_type=None,
        account_name=None,
        price_env=None,
        price_type=None,
    ):
        exchange_norm = _normalize_exchange(exchange)
        symbol_norm = _normalize_symbol(symbol)
        task_id = task_id or self._extract_task_id_from_text(self._resolve_subscriber())
        profile = await self._resolve_task_profile(task_id)
        intent_norm = _normalize_feed_mode(mode, profile["intent"])
        market_type_norm = _normalize_market_type(market_type, profile["market_type"])
        resolved_account_name = str(account_name or profile.get("account_name") or "").strip()
        target_price_type, explicit_price_type = _resolve_profile_subscription_price_type(
            exchange_norm,
            explicit_price_type=price_type,
            profile_price_type=profile.get("price_type"),
            profile_price_type_explicit=profile.get("price_type_explicit"),
            intent=intent_norm,
        )
        intent_norm = _resolve_subscription_intent(exchange_norm, target_price_type, intent_norm)
        account_binding = resolved_account_name.lower() if exchange_norm == "binance" else ""
        owner_token = f"TASK:{task_id}" if task_id else ""

        created = False
        reference_added = False
        async with self.lock:
            if not self.running:
                return 0.0
            price_env, account_binding = self._subscription_environment_no_lock(
                exchange_norm, market_type_norm, symbol_norm, target_price_type, owner_token, account_binding, price_env,
            )
            stream_key = self._build_stream_key(exchange_norm, market_type_norm, symbol_norm, price_env, target_price_type)
            stream = self.streams.get(stream_key)
            if stream is None:
                stream = self._ensure_stream_no_lock(
                    exchange_norm, market_type_norm, symbol_norm,
                    _mode_to_channel(intent_norm), price_env, resolved_account_name,
                    target_price_type, allow_price_fallback=not explicit_price_type,
                )
                created = True
            if task_id:
                owner_data = stream["persistent_refs"].setdefault(owner_token, {
                    "count": 0, "intent": intent_norm, "task_id": task_id,
                    "price_type_explicit": explicit_price_type, "account_counts": {},
                })
                accounts = owner_data["account_counts"]
                if account_binding not in accounts:
                    accounts[account_binding] = 1
                    owner_data["count"] += 1
                    self.owner_to_streams[owner_token].add(stream_key)
                    self._sync_ws_membership_no_lock(stream)
                    reference_added = True
                self._forget_retired_binance_binding_no_lock(stream_key, owner_token, account_binding)
            elif created or "PRICE_READ" in stream["temp_refs"]:
                stream["temp_refs"]["PRICE_READ"] = {
                    "expire_ts": time.time() + TEMP_SUB_DEFAULT_TTL, "intent": intent_norm,
                }
                self._sync_ws_membership_no_lock(stream)
            price, timestamp = self._refresh_cached_price(stream, explicit_price_type)
            fresh = price > 0 and time.time() - timestamp < STALE_THRESHOLD
        if created or reference_added:
            await self._reconcile_stream(stream_key)
        if fresh:
            return price
        return await self._refresh_subscription_price(stream, require_exact=explicit_price_type)

    async def _set_stream_force_ws(self, stream_key: str, enabled: bool = True) -> None:
        changed = False
        async with self.lock:
            stream = self.streams.get(stream_key)
            if not stream:
                return
            next_value = bool(enabled)
            if bool(stream.get("force_ws")) != next_value:
                stream["force_ws"] = next_value
                changed = True
        if changed:
            await self._reconcile_stream(stream_key)

    async def get_price_by_type(
        self,
        exchange,
        symbol,
        price_type=DEFAULT_PRICE_TYPE,
        task_id=None,
        mode=None,
        market_type=None,
        account_name=None,
        price_env=None,
    ):
        return await self.get_price(
            exchange, symbol, task_id=task_id, mode=mode, market_type=market_type,
            account_name=account_name, price_env=price_env, price_type=price_type,
        )

    # Fetch funding rates
    async def get_funding_rate(self, exchange, symbol, refresh_interval_seconds: float = 60.0):
        cache_key = f"{exchange}_{symbol}"
        now = time.time()
        try:
            refresh_interval = float(refresh_interval_seconds or 0.0)
        except Exception:
            refresh_interval = 60.0
        if refresh_interval <= 0:
            refresh_interval = 60.0

        cached = self.funding_cache.get(cache_key)
        if cached and (now - cached["ts"] < refresh_interval):
            return cached["rate"]

        adapter = None
        try:
            adapter = await get_exchange_adapter(exchange, market_type="FUTURES")
            rate = await adapter.get_funding_rate(symbol)
            if rate is None or not float("-inf") < rate < float("inf"):
                return None
            self.funding_cache[cache_key] = {"rate": rate, "ts": time.time()}
            return rate
        except Exception:
            return None
        finally:
            if adapter:
                try:
                    await adapter.close_client()
                except Exception:
                    pass

    async def notify_task_intent_changed(self, task_id: str, source_mode: str, target_mode: str, scope_tag: str = "TASK"):
        src = _normalize_feed_mode(source_mode, self.current_mode)
        dst = _normalize_feed_mode(target_mode, self.current_mode)
        if src == dst:
            return True, "Mode unchanged"

        tag = str(scope_tag or "").strip()
        if tag:
            dlog(tag, log_message('market_feed.notify_task_intent_changed_02', f"{src}", f"{dst}"))

        owner_token = f"TASK:{str(task_id or '').strip()}"
        stream_keys = []
        target_profile = await self._resolve_task_profile(task_id)
        target_profile["intent"] = dst
        async with self.lock:
            source_stream_keys = list(self.owner_to_streams.get(owner_token, set()))
            affected_stream_keys = []
            for key in source_stream_keys:
                stream = self.streams.get(key)
                if not stream:
                    continue
                owner_data = stream["persistent_refs"].get(owner_token)
                if not owner_data:
                    continue
                affected_stream_keys.extend(
                    self._reassign_owner_to_profile_stream_no_lock(
                        owner_token,
                        target_task_id=str(task_id or "").strip(),
                        target_profile=target_profile,
                        source_stream=stream,
                        owner_data=owner_data,
                    )
                )
            stream_keys = list(dict.fromkeys(affected_stream_keys))

        for key in stream_keys:
            await self._reconcile_stream(key)
        settled = await self._wait_owner_streams_settled(
            owner_token,
            stream_keys,
            timeout_sec=OWNER_STREAM_SETTLE_TIMEOUT_SEC,
        )
        if settled:
            return True, "ok"
        if tag:
            dlog(tag, log_message('market_feed.notify_task_intent_changed_01'))
        return True, fi18n('ui.backend.text.market_feed_notify_task_intent_changed_003')

    async def transfer_task_persistent_refs(
        self,
        source_task_id: str,
        target_task_id: str,
        target_mode: Optional[str] = None,
        scope_tag: str = "TASK",
    ):
        src_task = str(source_task_id or "").strip()
        dst_task = str(target_task_id or "").strip()
        if not src_task or not dst_task:
            return {"status": "success", "moved_streams": 0, "message": "No task id"}
        if src_task == dst_task:
            return {"status": "success", "moved_streams": 0, "message": "Same task id"}

        target_profile = await self._resolve_task_profile(dst_task)
        target_intent = _normalize_feed_mode(target_mode, target_profile.get("intent"))
        src_owner_token = f"TASK:{src_task}"
        dst_owner_token = f"TASK:{dst_task}"
        moved_stream_keys = []

        tag = str(scope_tag or "").strip()
        if tag:
            dlog(tag, log_message('market_feed.transfer_task_persistent_refs_02', f"{src_task[-6:]}", f"{dst_task[-6:]}"))

        async with self.lock:
            source_stream_keys = list(self.owner_to_streams.get(src_owner_token, set()))
            for key in source_stream_keys:
                stream = self.streams.get(key)
                if not stream:
                    continue
                source_owner_data = stream["persistent_refs"].get(src_owner_token)
                if not isinstance(source_owner_data, dict):
                    continue

                move_count = max(0, int(source_owner_data.get("count", 0) or 0))
                if move_count <= 0:
                    stream["persistent_refs"].pop(src_owner_token, None)
                    continue
                moved_stream_keys.extend(
                    self._reassign_owner_to_profile_stream_no_lock(
                        dst_owner_token,
                        target_task_id=dst_task,
                        target_profile={
                            **target_profile,
                            "intent": target_intent,
                        },
                        source_stream=stream,
                        owner_data={
                            "count": move_count,
                            "intent": target_intent,
                            "task_id": dst_task,
                            "price_type_explicit": bool(source_owner_data.get("price_type_explicit")),
                            "account_counts": source_owner_data["account_counts"],
                        },
                    )
                )
                stream["persistent_refs"].pop(src_owner_token, None)

            if src_owner_token in self.owner_to_streams:
                self.owner_to_streams.pop(src_owner_token, None)

        unique_stream_keys = list(dict.fromkeys(moved_stream_keys))
        for key in unique_stream_keys:
            await self._reconcile_stream(key)
        settled = await self._wait_owner_streams_settled(
            dst_owner_token,
            unique_stream_keys,
            timeout_sec=OWNER_STREAM_SETTLE_TIMEOUT_SEC,
        )
        if not settled and tag:
            dlog(tag, log_message('market_feed.transfer_task_persistent_refs_01'))
        return {
            "status": "success",
            "moved_streams": len(unique_stream_keys),
            "message": "ok" if settled else fi18n('ui.backend.text.market_feed_transfer_task_persistent_refs_003'),
        }

    async def resolve_task_actual_source(self, task_id: str) -> str:
        owner_token = f"TASK:{str(task_id or '').strip()}"
        async with self.lock:
            keys = list(self.owner_to_streams.get(owner_token, set()))
            if not keys:
                return "-"
            has_ws = False
            has_rest = False
            for key in keys:
                stream = self.streams.get(key)
                if not stream:
                    continue
                mode = str(stream.get("effective_mode") or "").upper()
                if mode == "WS":
                    has_ws = True
                elif mode in {"REST_FAST", "REST_SLOW"}:
                    has_rest = True
            if has_ws:
                return "W"
            if has_rest:
                has_fast = False
                for key in keys:
                    stream = self.streams.get(key)
                    if not stream:
                        continue
                    if str(stream.get("effective_mode") or "").upper() == "REST_FAST":
                        has_fast = True
                        break
                return "RF" if has_fast else "RS"
            return "-"

    async def _close_all_ws(self):
        for connection_key in list(self.ws_connections.keys()):
            await self._close_ws_connection(connection_key)

    async def _close_ws_connection(self, connection_key: str, *, only_if=None):
        ws = self.ws_connections.get(connection_key)
        if ws is None:
            return
        if only_if is not None and ws is not only_if:
            return
        self.ws_connections[connection_key] = None
        try:
            await ws.close()
        except Exception:
            pass

    def _get_ws_connection_state(self, connection_key: str) -> Dict[str, Any]:
        state = self.ws_connection_states.get(connection_key)
        if not isinstance(state, dict):
            state = {
                "failure_count": 0,
                "delay_index": 0,
            }
            self.ws_connection_states[connection_key] = state
        return state

    def _ws_label(self, exchange: str, price_env: str, ws_route: str = DEFAULT_WS_ROUTE) -> str:
        env_desc = " Demo" if _normalize_price_env(price_env, "LIVE") == "DEMO" else ""
        return f"{str(exchange or '').capitalize()}{env_desc}{_ws_route_label(ws_route)}"

    def _register_ws_connection_failure(self, connection_key: str) -> tuple[float, int]:
        state = self._get_ws_connection_state(connection_key)
        failure_count = int(state.get("failure_count", 0) or 0) + 1
        delay_index = int(state.get("delay_index", 0) or 0) % len(FEED_WS_RECONNECT_DELAYS_SECONDS)
        delay = float(FEED_WS_RECONNECT_DELAYS_SECONDS[delay_index])
        state["failure_count"] = failure_count
        state["delay_index"] = (delay_index + 1) % len(FEED_WS_RECONNECT_DELAYS_SECONDS)
        return delay, failure_count

    def _reset_ws_connection_failure(self, connection_key: str):
        state = self._get_ws_connection_state(connection_key)
        state["failure_count"] = 0
        state["delay_index"] = 0

    def _log_ws_connection_error(
        self,
        exchange: str,
        price_env: str,
        ws_route: str,
        exc: Exception,
        *,
        reconnect_delay: float,
    ) -> str:
        message = str(exc or "").strip() or exc.__class__.__name__
        dlog(
            "FEED",
            log_message(
                'market_feed.log_ws_connection_error_01',
                f"{self._ws_label(exchange, price_env, ws_route)}",
                f"{message}",
                f"{reconnect_delay:.0f}",
            ),
        )
        return message

    def _log_ws_connected(self, connection_key: str, exchange: str, price_env: str, ws_route: str, symbol_count: int):
        dlog("FEED", f"✅ {self._ws_label(exchange, price_env, ws_route)} WS Connected ({symbol_count})")
        self._reset_ws_connection_failure(connection_key)

    async def _run_rest_poll_loop(self):
        while self.running:
            try:
                fast_stream_keys = []
                slow_stream_keys = []
                async with self.lock:
                    for key, stream in self.streams.items():
                        if self._total_ref_count_no_lock(stream) <= 0:
                            continue
                        if self._stream_requires_rest_no_lock(stream):
                            desired_channel = self._desired_channel_no_lock(stream)
                            current_channel = str(stream.get("effective_mode") or "").upper()
                            poll_channel = desired_channel
                            if desired_channel == "WS" and current_channel in {"REST_FAST", "REST_SLOW"}:
                                poll_channel = "REST_FAST"
                            if poll_channel == "REST_SLOW":
                                slow_stream_keys.append(key)
                            else:
                                fast_stream_keys.append(key)

                if not fast_stream_keys and not slow_stream_keys:
                    await asyncio.sleep(0.25)
                    continue

                for key in fast_stream_keys:
                    await self._try_rest_fetch_by_key(key, channel="FAST")
                for key in slow_stream_keys:
                    await self._try_rest_fetch_by_key(key, channel="SLOW")
                await asyncio.sleep(0.05)
            except Exception as e:
                dlog("FEED", log_message('market_feed.run_rest_poll_loop_01', f"{e}"))
                await asyncio.sleep(1)

    async def _run_temp_subscription_gc_loop(self):
        while self.running:
            removed_events = []
            now = time.time()
            try:
                async with self.lock:
                    for key, stream in list(self.streams.items()):
                        refresh_task = stream.get("refresh_task")
                        if refresh_task and not refresh_task.done():
                            continue
                        expired = [
                            owner
                            for owner, temp_ref in stream["temp_refs"].items()
                            if _extract_temp_ref_expire_ts(temp_ref) <= now
                        ]
                        if not expired:
                            continue
                        for owner in expired:
                            before = self._total_ref_count_no_lock(stream)
                            stream["temp_refs"].pop(owner, None)
                            self._sync_ws_membership_no_lock(stream)
                            after = self._total_ref_count_no_lock(stream)
                            removed_events.append(
                                (
                                    key,
                                    {
                                        "feed_id": stream["feed_id"],
                                        "symbol_display": stream["symbol_display"],
                                        "exchange": stream["exchange"],
                                        "market_type": stream["market_type"],
                                        "price_env": stream.get("price_env"),
                                        "effective_mode": stream["effective_mode"],
                                    },
                                    before,
                                    after,
                                )
                            )
                for key, stream_snapshot, before, after in removed_events:
                    self._log_ref_change(stream_snapshot, before, after)
                    await self._reconcile_stream(key)
            except Exception as e:
                dlog("SYS", log_message('market_feed.run_temp_subscription_gc_loop_01', f"{e}"))
            await asyncio.sleep(1.0)

    async def _get_ws_symbols_snapshot(
        self,
        exchange: str,
        market_type: str,
        price_env: str = "LIVE",
        ws_route: str = DEFAULT_WS_ROUTE,
    ):
        market_type_norm = _normalize_market_type(market_type, DEFAULT_MARKET_TYPE)
        price_env_norm = _normalize_price_env(price_env, "LIVE")
        async with self.lock:
            connection_key = self._build_ws_connection_key(exchange, market_type_norm, price_env_norm, ws_route)
            if connection_key not in self.ws_symbol_snapshots:
                self.ws_symbol_snapshots[connection_key] = tuple(sorted(self.ws_symbol_counts.get(connection_key, {})))
            return self.ws_symbol_snapshots[connection_key]

    async def _record_ws_connection_error(
        self,
        exchange: str,
        market_type: str,
        price_env: str,
        ws_route: str,
        message: str,
    ):
        market_type_norm = _normalize_market_type(market_type, DEFAULT_MARKET_TYPE)
        price_env_norm = _normalize_price_env(price_env, "LIVE")
        error_text = str(message or "").strip()
        affected_stream_keys = []
        async with self.lock:
            for stream in self.streams.values():
                if stream["exchange"] != exchange:
                    continue
                if stream["market_type"] != market_type_norm:
                    continue
                if _normalize_price_env(stream.get("price_env"), "LIVE") != price_env_norm:
                    continue
                if self._desired_channel_no_lock(stream) != "WS":
                    continue
                if not self._stream_matches_ws_route_no_lock(stream, ws_route):
                    continue
                stream["last_channel_error"] = error_text
                stream["last_channel_status"] = "FALLBACK"
                stream["last_channel_status_message"] = fi18n('ui.backend.text.market_feed_run_switch_worker_005')
                stream["effective_mode"] = "REST_FAST"
                stream["switching_target"] = "WS"
                stream["switching_started_at"] = time.time()
                affected_stream_keys.append(stream["key"])
                self._sync_ws_membership_no_lock(stream)
        for stream_key in affected_stream_keys:
            await self._ensure_switch_worker(stream_key)

    async def _maintain_connection(
        self,
        exchange,
        market_type,
        price_env: str = "LIVE",
        ws_route: str = DEFAULT_WS_ROUTE,
    ):
        market_type_norm = _normalize_market_type(market_type, DEFAULT_MARKET_TYPE)
        connection_key = self._build_ws_connection_key(exchange, market_type_norm, price_env, ws_route)
        try:
            while self.running:
                try:
                    active_symbols = await self._get_ws_symbols_snapshot(
                        exchange,
                        market_type_norm,
                        price_env,
                        ws_route,
                    )
                    if not active_symbols:
                        await self._close_ws_connection(connection_key)
                        self._reset_ws_connection_failure(connection_key)
                        await asyncio.sleep(0.4)
                        continue

                    try:
                        adapter = await get_exchange_adapter(exchange, market_type=market_type_norm)
                    except ValueError:
                        await asyncio.sleep(30)
                        continue

                    await self._run_generic_ws(exchange, adapter, active_symbols, price_env, ws_route)
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    reconnect_delay, _ = self._register_ws_connection_failure(connection_key)
                    error_message = self._log_ws_connection_error(
                        exchange,
                        price_env,
                        ws_route,
                        e,
                        reconnect_delay=reconnect_delay,
                    )
                    await self._record_ws_connection_error(
                        exchange,
                        market_type_norm,
                        price_env,
                        ws_route,
                        error_message,
                    )
                    self.ws_connections[connection_key] = None
                    await asyncio.sleep(reconnect_delay)
        finally:
            await self._close_ws_connection(connection_key)

    async def _run_generic_ws(
        self,
        exchange,
        adapter,
        symbols,
        price_env: str = "LIVE",
        ws_route: str = DEFAULT_WS_ROUTE,
    ):
        try:
            url = adapter.get_ws_url(symbols, price_env=price_env, ws_route=ws_route)
        except TypeError:
            try:
                url = adapter.get_ws_url(symbols, price_env=price_env)
            except TypeError:
                url = adapter.get_ws_url(symbols)
        if not url:
            await asyncio.sleep(10)
            return

        connection_key = self._build_ws_connection_key(
            exchange,
            getattr(adapter, "market_type", DEFAULT_MARKET_TYPE),
            price_env,
            ws_route,
        )
        ws = None
        try:
            async with websockets.connect(
                url,
                ping_interval=20,
                ping_timeout=20,
                compression="deflate",
                max_size=None,
            ) as ws:
                self.ws_connections[connection_key] = ws
                self._log_ws_connected(connection_key, exchange, price_env, ws_route, len(symbols))

                if hasattr(adapter, "get_ws_subscribe_payload"):
                    payload = adapter.get_ws_subscribe_payload(symbols)
                    if inspect.isawaitable(payload):
                        payload = await payload
                    if payload:
                        payloads = payload if isinstance(payload, list) else [payload]
                        for one_payload in payloads:
                            if one_payload:
                                await ws.send(json.dumps(one_payload))

                while self.running:
                    current_needed = await self._get_ws_symbols_snapshot(
                        exchange,
                        getattr(adapter, "market_type", DEFAULT_MARKET_TYPE),
                        price_env,
                        ws_route,
                    )
                    if current_needed is not symbols and current_needed != symbols:
                        break

                    try:
                        msg = await asyncio.wait_for(ws.recv(), timeout=10)
                    except asyncio.TimeoutError:
                        raise Exception("WS Timeout")

                    parsed = adapter.parse_ws_message(msg)
                    if not parsed:
                        continue

                    updates = parsed if isinstance(parsed, list) else [parsed]
                    for update in updates:
                        await self._apply_ws_price_update(
                            exchange,
                            update,
                            price_env,
                            market_type=getattr(adapter, "market_type", DEFAULT_MARKET_TYPE),
                            ws_route=ws_route,
                        )
        finally:
            if ws is not None:
                await self._close_ws_connection(connection_key, only_if=ws)

    async def _apply_ws_price_update(
        self,
        exchange: str,
        update: Any,
        price_env: str = "LIVE",
        market_type: str = DEFAULT_MARKET_TYPE,
        ws_route: str = DEFAULT_WS_ROUTE,
    ):
        symbol = None
        prices: Dict[str, float] = {}
        if isinstance(update, dict):
            symbol = update.get("symbol")
            prices = _normalize_price_map(update.get("prices") or {})
            if not prices and update.get("price") is not None:
                try:
                    price_val = float(update.get("price"))
                except Exception:
                    price_val = 0.0
                if price_val > 0:
                    prices = {
                        _normalize_price_type(update.get("price_type"), DEFAULT_PRICE_TYPE): price_val
                    }
        elif isinstance(update, (tuple, list)) and len(update) >= 2:
            symbol = update[0]
            try:
                price_val = float(update[1])
            except Exception:
                price_val = 0.0
            if price_val > 0:
                prices = {DEFAULT_PRICE_TYPE: price_val}

        symbol_norm = _normalize_symbol(symbol)
        if not symbol_norm or not prices:
            return
        price_env_norm = _normalize_price_env(price_env, "LIVE")
        market_type_norm = _normalize_market_type(market_type, DEFAULT_MARKET_TYPE)
        async with self.lock:
            now = time.time()
            for price_type in SUPPORTED_PRICE_TYPES:
                stream = self.streams.get(self._build_stream_key(
                    exchange, market_type_norm, symbol_norm, price_env_norm, price_type
                ))
                if stream is None:
                    continue
                if self._total_ref_count_no_lock(stream) <= 0:
                    continue
                if not self._stream_requires_ws_no_lock(stream):
                    continue
                if not self._stream_matches_ws_route_no_lock(stream, ws_route):
                    continue
                self._update_stream_prices_no_lock(stream, prices, source="WS", now_ts=now)

    def _update_stream_price_no_lock(self, stream: Dict[str, Any], price: float, source: str = "WS", now_ts: Optional[float] = None):
        self._update_stream_prices_no_lock(
            stream,
            {DEFAULT_PRICE_TYPE: price},
            source=source,
            now_ts=now_ts,
        )

    def _update_stream_prices_no_lock(
        self,
        stream: Dict[str, Any],
        prices: Dict[str, float],
        source: str = "WS",
        now_ts: Optional[float] = None,
    ):
        normalized_prices = _normalize_price_map(prices)
        if not normalized_prices:
            return
        ts = now_ts if now_ts is not None else time.time()
        price_types = stream.setdefault("price_types", {})
        price_type_timestamps = stream.setdefault("price_type_timestamps", {})
        for price_type, price in normalized_prices.items():
            price_types[price_type] = float(price)
            price_type_timestamps[price_type] = ts
        selected_price, selected_price_type = self._select_stream_price_from_map(
            stream,
            normalized_prices,
            source=source,
        )
        if selected_price > 0:
            stream["cache_price"] = float(selected_price)
            stream["cache_ts"] = ts
            stream["cache_price_type"] = selected_price_type
            stream["price_updated"].set()

        source_upper = str(source or "").upper()
        if source_upper == "WS":
            stream["ws_last_update"] = ts
        elif source_upper == "FAST_REST":
            stream["fast_rest_last_update"] = ts
        elif source_upper == "SLOW_REST":
            stream["slow_rest_last_update"] = ts
        elif source_upper == "FALLBACK_REST":
            stream["fallback_rest_last_update"] = ts

    def _is_owner_stream_settled_no_lock(self, owner_token: str, stream_key: str) -> bool:
        stream = self.streams.get(stream_key)
        if not stream:
            return True
        owner_data = stream["persistent_refs"].get(owner_token)
        if not owner_data:
            return True
        desired = self._desired_channel_no_lock(stream)
        current = str(stream.get("effective_mode") or "REST_FAST").upper()
        switching_target = str(stream.get("switching_target") or "").upper()
        if switching_target:
            return False
        return current == desired

    async def _wait_owner_streams_settled(self, owner_token: str, stream_keys, timeout_sec: float = 0.0):
        if not stream_keys:
            return True
        deadline = time.time() + float(timeout_sec or 0.0) if timeout_sec and timeout_sec > 0 else 0.0
        while self.running:
            async with self.lock:
                all_settled = True
                for key in stream_keys:
                    if not self._is_owner_stream_settled_no_lock(owner_token, key):
                        all_settled = False
                        break
            if all_settled:
                return True
            if deadline and time.time() >= deadline:
                return False
            await asyncio.sleep(0.2)
        return False


# Global singleton
feed = MarketFeed()
