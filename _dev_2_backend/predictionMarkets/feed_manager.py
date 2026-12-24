
from main_app.log_text import log_message
import asyncio
import inspect
import json
import time
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import websockets

from exchanges.utils import dlog
from main_modules import module_subscription_data
from .providers.registry import get_prediction_market_provider
from .task_store import normalize_prediction_market_feed_mode


def _build_owner_token(task_id: Optional[str], owner: Optional[str] = None) -> str:
    if task_id:
        return f"TASK:{str(task_id).strip()}"
    return f"CALLER:{str(owner or 'ANON').strip()}"


def _build_stream_key(provider_id: str, token_id: str, price_type: Optional[str] = None) -> str:
    return (
        f"{str(provider_id or '').strip().lower()}|"
        f"{str(token_id or '').strip()}|"
        f"{_normalize_pm_price_type(price_type)}"
    )


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clean_text(value: Any) -> str:
    return str(value or "").strip()


PM_WS_REST_FALLBACK_DELAY_SECONDS = 2.0
PM_WS_RECONNECT_RETRY_DELAY_SECONDS = 0.2
PM_WS_HEARTBEAT_SECONDS = 10.0
PM_WS_SILENCE_TIMEOUT_SECONDS = 25.0
PM_WS_QUOTE_REFRESH_SECONDS = 2.0
PM_PRICE_FIELDS = {"LAST": "last_trade_price", "MID": "midpoint", "BEST_BID": "best_bid", "BEST_ASK": "best_ask"}


def _prediction_market_rest_interval_seconds(mode: str) -> float:
    normalized = _clean_text(mode).upper()
    if normalized == "REST_SLOW":
        return float(module_subscription_data.get_rest_slow_interval_seconds())
    return float(module_subscription_data.get_rest_fast_interval_seconds())


def _normalize_pm_price_type(raw: Any) -> str:
    normalized = _clean_text(raw).upper()
    return normalized if normalized in PM_PRICE_FIELDS else "LAST"


def _prediction_market_raw_asset_id(provider_id: Any, token_id: Any, raw_asset_id: Any = "") -> str:
    raw_text = _clean_text(raw_asset_id)
    if raw_text:
        return raw_text
    return _clean_text(token_id) if _clean_text(provider_id).lower() == "hyperliquid" else ""


def _optional_float(raw: Any) -> Optional[float]:
    if raw in (None, ""):
        return None
    try:
        value = float(raw)
    except Exception:
        return None
    if value != value or value in (float("inf"), float("-inf")):
        return None
    return value


def _price_value(raw: Any) -> Optional[float]:
    value = _optional_float(raw)
    return value if value is not None and 0 < value <= 1 else None


class PredictionMarketFeedManager:
    def __init__(self):
        self.streams: Dict[str, Dict[str, Any]] = {}
        self.owner_to_streams = defaultdict(set)
        self.lock = asyncio.Lock()
        self.running = False
        self.rest_task: Optional[asyncio.Task] = None
        self.ws_task: Optional[asyncio.Task] = None
        self.stream_switch_tasks: Dict[str, asyncio.Task] = {}
        self.ws_connection_tasks: Dict[str, asyncio.Task] = {}
        self.ws_connections: Dict[str, Dict[str, Any]] = {}

    async def start(self):
        if self.running:
            return
        self.running = True
        self.rest_task = asyncio.create_task(self._run_rest_loop())
        self.ws_task = asyncio.create_task(self._run_ws_supervisor_loop())

    async def stop(self):
        self.running = False
        for task in [self.rest_task, self.ws_task]:
            if task:
                task.cancel()
        for task in self.stream_switch_tasks.values():
            if task:
                task.cancel()
        for task in self.ws_connection_tasks.values():
            if task:
                task.cancel()
        self.rest_task = None
        self.ws_task = None
        self.stream_switch_tasks.clear()
        self.ws_connection_tasks.clear()
        for connection_key in list(self.ws_connections):
            await self._close_ws(connection_key)
        async with self.lock:
            requests = [stream["rest_request"] for stream in self.streams.values() if stream.get("rest_request")]
            for request in requests:
                request.cancel()
            self.streams.clear()
            self.owner_to_streams.clear()
        await asyncio.gather(*requests, return_exceptions=True)

    def _build_stream_ws_context_no_lock(self, stream: Dict[str, Any]) -> Dict[str, Any]:
        provider_id = _clean_text(stream.get("provider_id"))
        token_id = _clean_text(stream.get("token_id"))
        return {
            "provider_id": provider_id,
            "token_id": token_id,
            "raw_asset_id": _prediction_market_raw_asset_id(
                provider_id,
                token_id,
                stream.get("raw_asset_id"),
            ),
            "price_type": _normalize_pm_price_type(stream.get("price_type")),
            "account_id": _clean_text(stream.get("account_id")) or None,
            "market_identifier": _clean_text(stream.get("market_identifier")) or None,
            "outcome": _clean_text(stream.get("outcome")) or None,
        }

    def _stream_ws_connection_key_no_lock(self, stream: Dict[str, Any]) -> str:
        provider_id = _clean_text(stream.get("provider_id")).lower()
        provider = get_prediction_market_provider(provider_id)
        if provider is None or not provider.supports_market_ws():
            return ""
        context = self._build_stream_ws_context_no_lock(stream)
        return _clean_text(provider.build_market_ws_connection_key(context)) or provider_id

    def _stream_ws_asset_id_no_lock(self, stream: Dict[str, Any]) -> str:
        provider_id = _clean_text(stream.get("provider_id")).lower()
        provider = get_prediction_market_provider(provider_id)
        if provider is None or not provider.supports_market_ws():
            return ""
        context = self._build_stream_ws_context_no_lock(stream)
        return _clean_text(provider.build_market_ws_asset_id(context))

    def _ws_unhealthy_since_for_stream_no_lock(self, stream: Dict[str, Any]) -> float:
        connection_key = self._stream_ws_connection_key_no_lock(stream)
        if not connection_key:
            return 0.0
        connection = self.ws_connections.get(connection_key) or {}
        return float(connection.get("unhealthy_since") or 0.0)

    async def subscribe(
        self,
        provider_id: str,
        token_id: str,
        *,
        task_id: Optional[str] = None,
        owner: Optional[str] = None,
        intent: Optional[str] = None,
        display_symbol: Optional[str] = None,
        price_type: Optional[str] = None,
        account_id: Optional[str] = None,
        account_name: Optional[str] = None,
        event_identifier: Optional[str] = None,
        market_identifier: Optional[str] = None,
        raw_asset_id: Optional[str] = None,
        market_group_label: Optional[str] = None,
        market_option_label: Optional[str] = None,
        outcome: Optional[str] = None,
        outcome_label_display: Optional[str] = None,
        outcome_label_raw: Optional[str] = None,
    ):
        provider_id_norm = str(provider_id or "").strip().lower()
        token_id_norm = str(token_id or "").strip()
        if not provider_id_norm or not token_id_norm:
            return
        owner_token = _build_owner_token(task_id, owner)
        feed_intent = normalize_prediction_market_feed_mode(intent, "SAVER")
        price_type_norm = _normalize_pm_price_type(price_type)
        metadata = self._build_subscription_metadata(
            display_symbol=display_symbol,
            price_type=price_type_norm,
            account_id=account_id,
            account_name=account_name,
            event_identifier=event_identifier,
            market_identifier=market_identifier,
            raw_asset_id=_prediction_market_raw_asset_id(provider_id_norm, token_id_norm, raw_asset_id),
            market_group_label=market_group_label,
            market_option_label=market_option_label,
            outcome=outcome,
            outcome_label_display=outcome_label_display,
            outcome_label_raw=outcome_label_raw,
        )

        async with self.lock:
            key = _build_stream_key(provider_id_norm, token_id_norm, price_type_norm)
            stream = self.streams.get(key)
            if stream is None:
                stream = {
                    "provider_id": provider_id_norm,
                    "token_id": token_id_norm,
                    "price_type": price_type_norm,
                    "persistent_refs": {},
                    "temporary_refs": {},
                    "desired_mode": "REST_FAST",
                    "effective_mode": "REST_FAST",
                    "switching_target": "",
                    "switching_started_at": 0.0,
                    "midpoint": None,
                    "last_trade_price": None,
                    "best_bid": None,
                    "best_ask": None,
                    "tick_size": None,
                    "min_order_size": None,
                    "rest_fallback_active": False,
                    "rest_last_polled_at": 0.0,
                    "price_received_at": {},
                    "updated_at": 0.0,
                }
                self.streams[key] = stream

            owner_data = stream["persistent_refs"].get(owner_token) or {
                "count": 0,
                "intent": feed_intent,
                "task_id": task_id,
                "metadata": {},
            }
            owner_data["count"] = int(owner_data.get("count", 0)) + 1
            owner_data["intent"] = feed_intent
            owner_data["task_id"] = task_id
            owner_data["metadata"] = self._merge_metadata(owner_data.get("metadata"), metadata)
            stream["persistent_refs"][owner_token] = owner_data
            self.owner_to_streams[owner_token].add(key)
            self._apply_subscription_metadata_no_lock(stream, owner_data["metadata"])
            previous_desired_mode = str(stream.get("desired_mode") or "REST_FAST").upper()
            desired_mode = self._resolve_desired_mode_no_lock(stream)
            stream["desired_mode"] = desired_mode
            if desired_mode != "WS" or previous_desired_mode != "WS":
                stream["rest_fallback_active"] = False
        await self._reconcile_stream(key)

    async def touch_temporary_subscription(
        self,
        provider_id: str,
        token_id: str,
        *,
        owner: Optional[str] = None,
        ttl_seconds: int = 15,
        intent: Optional[str] = None,
        display_symbol: Optional[str] = None,
        price_type: Optional[str] = None,
        account_id: Optional[str] = None,
        account_name: Optional[str] = None,
        event_identifier: Optional[str] = None,
        market_identifier: Optional[str] = None,
        raw_asset_id: Optional[str] = None,
        market_group_label: Optional[str] = None,
        market_option_label: Optional[str] = None,
        outcome: Optional[str] = None,
        outcome_label_display: Optional[str] = None,
        outcome_label_raw: Optional[str] = None,
    ):
        provider_id_norm = str(provider_id or "").strip().lower()
        token_id_norm = str(token_id or "").strip()
        if not provider_id_norm or not token_id_norm:
            return
        owner_token = _build_owner_token(None, owner)
        feed_intent = normalize_prediction_market_feed_mode(intent, "SAVER")
        price_type_norm = _normalize_pm_price_type(price_type)
        expires_at = time.time() + max(1, int(ttl_seconds or 0))
        metadata = self._build_subscription_metadata(
            display_symbol=display_symbol,
            price_type=price_type_norm,
            account_id=account_id,
            account_name=account_name,
            event_identifier=event_identifier,
            market_identifier=market_identifier,
            raw_asset_id=_prediction_market_raw_asset_id(provider_id_norm, token_id_norm, raw_asset_id),
            market_group_label=market_group_label,
            market_option_label=market_option_label,
            outcome=outcome,
            outcome_label_display=outcome_label_display,
            outcome_label_raw=outcome_label_raw,
        )

        async with self.lock:
            self._prune_expired_temporary_refs_no_lock(time.time())
            key = _build_stream_key(provider_id_norm, token_id_norm, price_type_norm)
            stream = self.streams.get(key)
            if stream is None:
                stream = {
                    "provider_id": provider_id_norm,
                    "token_id": token_id_norm,
                    "price_type": price_type_norm,
                    "persistent_refs": {},
                    "temporary_refs": {},
                    "desired_mode": "REST_FAST",
                    "effective_mode": "REST_FAST",
                    "switching_target": "",
                    "switching_started_at": 0.0,
                    "midpoint": None,
                    "last_trade_price": None,
                    "best_bid": None,
                    "best_ask": None,
                    "tick_size": None,
                    "min_order_size": None,
                    "rest_fallback_active": False,
                    "rest_last_polled_at": 0.0,
                    "price_received_at": {},
                    "updated_at": 0.0,
                }
                self.streams[key] = stream

            stream["temporary_refs"][owner_token] = {
                "intent": feed_intent,
                "expires_at": expires_at,
                "metadata": metadata,
            }
            self._apply_subscription_metadata_no_lock(stream, metadata)
            previous_desired_mode = str(stream.get("desired_mode") or "REST_FAST").upper()
            desired_mode = self._resolve_desired_mode_no_lock(stream)
            stream["desired_mode"] = desired_mode
            if desired_mode != "WS" or previous_desired_mode != "WS":
                stream["rest_fallback_active"] = False
        await self._reconcile_stream(key)

    async def unsubscribe(
        self,
        provider_id: str,
        token_id: str,
        *,
        task_id: Optional[str] = None,
        owner: Optional[str] = None,
        price_type: Optional[str] = None,
    ):
        provider_id_norm = str(provider_id or "").strip().lower()
        token_id_norm = str(token_id or "").strip()
        owner_token = _build_owner_token(task_id, owner)
        target_keys = []

        async with self.lock:
            self._prune_expired_temporary_refs_no_lock(time.time())
            if price_type is not None:
                target_keys = [_build_stream_key(provider_id_norm, token_id_norm, price_type)]
            else:
                target_keys = [
                    key
                    for key in list(self.owner_to_streams.get(owner_token, set()))
                    if self._is_stream_key_for_token_no_lock(key, provider_id_norm, token_id_norm)
                ]

            for key in target_keys:
                stream = self.streams.get(key)
                if not stream:
                    continue
                owner_data = stream["persistent_refs"].get(owner_token)
                if owner_data:
                    owner_data["count"] = max(0, int(owner_data.get("count", 0)) - 1)
                    if owner_data["count"] <= 0:
                        stream["persistent_refs"].pop(owner_token, None)
                owner_streams = self.owner_to_streams.get(owner_token)
                if owner_streams is not None:
                    owner_streams.discard(key)
                    if not owner_streams:
                        self.owner_to_streams.pop(owner_token, None)

                if not stream["persistent_refs"] and not stream["temporary_refs"]:
                    self.streams.pop(key, None)
                    switch_task = self.stream_switch_tasks.pop(key, None)
                    if switch_task:
                        switch_task.cancel()
                else:
                    desired_mode = self._resolve_desired_mode_no_lock(stream)
                    stream["desired_mode"] = desired_mode
                    if desired_mode != "WS":
                        stream["rest_fallback_active"] = False
        if provider_id_norm and token_id_norm:
            for key in target_keys:
                await self._reconcile_stream(key)

    async def notify_task_intent_changed(
        self,
        task_id: str,
        source_mode: str,
        target_mode: str,
        scope_tag: str = "TASK",
    ):
        src = normalize_prediction_market_feed_mode(source_mode, "SAVER")
        dst = normalize_prediction_market_feed_mode(target_mode, "SAVER")
        if src == dst:
            return True, "Mode unchanged"

        tag = str(scope_tag or "").strip()
        if tag:
            dlog(tag, log_message('predictionmarkets_feed_manager.notify_task_intent_changed_01', f"{src}", f"{dst}"))

        owner_token = _build_owner_token(task_id)
        async with self.lock:
            stream_keys = list(self.owner_to_streams.get(owner_token, set()))
            for key in stream_keys:
                stream = self.streams.get(key)
                if not stream:
                    continue
                owner_data = stream["persistent_refs"].get(owner_token)
                if not owner_data:
                    continue
                owner_data["intent"] = dst
                stream["desired_mode"] = self._resolve_desired_mode_no_lock(stream)
                if stream["desired_mode"] != "WS":
                    stream["rest_fallback_active"] = False
        for key in stream_keys:
            await self._reconcile_stream(key)
        return True, "ok"

    async def resolve_task_actual_source(self, task_id: str) -> str:
        owner_token = _build_owner_token(task_id)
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
                elif mode == "REST_FAST":
                    has_rest = True
                elif mode == "REST_SLOW":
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

    async def get_value(
        self,
        provider_id: str,
        token_id: str,
        price_type: Optional[str] = None,
        *,
        refresh: bool = False,
    ) -> Optional[float]:
        snapshot = await self.get_stream_snapshot(provider_id, token_id, price_type)
        if refresh and snapshot and snapshot.get("current_value") is None:
            await self._poll_reference_price(_build_stream_key(provider_id, token_id, price_type))
            snapshot = await self.get_stream_snapshot(provider_id, token_id, price_type)
        return snapshot.get("current_value")

    async def get_stream_snapshot(
        self,
        provider_id: str,
        token_id: str,
        price_type: Optional[str] = None,
    ) -> dict:
        async with self.lock:
            self._prune_expired_temporary_refs_no_lock(time.time())
            stream = self.streams.get(_build_stream_key(provider_id, token_id, price_type))
            if stream is None:
                return {}
            provider_id = _clean_text(stream.get("provider_id"))
            token_id = _clean_text(stream.get("token_id"))
            price_type = _normalize_pm_price_type(stream.get("price_type"))
            prices = self._fresh_prices_no_lock(stream)
            return {
                "current_value": prices[PM_PRICE_FIELDS[price_type]],
                "token_id": token_id,
                "raw_asset_id": _prediction_market_raw_asset_id(
                    provider_id,
                    token_id,
                    stream.get("raw_asset_id"),
                ),
                "price_type": price_type,
                **prices,
                "tick_size": stream.get("tick_size"),
                "min_order_size": stream.get("min_order_size"),
                "updated_at": stream.get("updated_at"),
            }

    def _fresh_prices_no_lock(self, stream: Dict[str, Any]) -> Dict[str, Optional[float]]:
        mode = self._resolve_desired_mode_no_lock(stream)
        interval = PM_WS_QUOTE_REFRESH_SECONDS if mode == "WS" else _prediction_market_rest_interval_seconds(mode)
        max_age = max(2 * interval, PM_WS_QUOTE_REFRESH_SECONDS) + 2.0
        cutoff = time.monotonic() - max_age
        return {
            field: stream.get(field) if stream["price_received_at"].get(field, float("-inf")) >= cutoff else None
            for field in PM_PRICE_FIELDS.values()
        }

    async def _ensure_switch_worker(self, stream_key: str):
        async with self.lock:
            existing = self.stream_switch_tasks.get(stream_key)
            if existing and not existing.done():
                return
            self.stream_switch_tasks[stream_key] = asyncio.create_task(self._run_switch_worker(stream_key))

    async def _reconcile_stream(self, stream_key: str):
        async with self.lock:
            stream = self.streams.get(stream_key)
            if not stream:
                return
            desired_mode = self._resolve_desired_mode_no_lock(stream)
            current_mode = _clean_text(stream.get("effective_mode")).upper() or "REST_FAST"
            if desired_mode == current_mode and not _clean_text(stream.get("switching_target")):
                return
            stream["desired_mode"] = desired_mode
            if _clean_text(stream.get("switching_target")).upper() != desired_mode:
                stream["switching_target"] = desired_mode
                stream["switching_started_at"] = time.time()
            else:
                stream["switching_target"] = desired_mode
        await self._ensure_switch_worker(stream_key)

    async def _run_switch_worker(self, stream_key: str):
        try:
            while self.running:
                async with self.lock:
                    stream = self.streams.get(stream_key)
                    if not stream:
                        return
                    desired_mode = self._resolve_desired_mode_no_lock(stream)
                    current_mode = _clean_text(stream.get("effective_mode")).upper() or "REST_FAST"
                    if desired_mode == current_mode:
                        stream["switching_target"] = ""
                        return
                    stream["desired_mode"] = desired_mode
                    if _clean_text(stream.get("switching_target")).upper() != desired_mode:
                        stream["switching_target"] = desired_mode
                        stream["switching_started_at"] = time.time()

                if desired_mode == "WS":
                    await asyncio.sleep(0.2)
                    continue

                async with self.lock:
                    stream = self.streams.get(stream_key)
                    if not stream:
                        return
                    latest_desired = self._resolve_desired_mode_no_lock(stream)
                    if latest_desired != desired_mode:
                        continue
                    stream["effective_mode"] = desired_mode
                    stream["switching_target"] = ""
                    stream["rest_fallback_active"] = False
                return
        except asyncio.CancelledError:
            raise
        finally:
            async with self.lock:
                stream = self.streams.get(stream_key)
                if stream is not None:
                    if _clean_text(stream.get("switching_target")) and self._resolve_desired_mode_no_lock(stream) == _clean_text(stream.get("effective_mode")).upper():
                        stream["switching_target"] = ""
                current_task = self.stream_switch_tasks.get(stream_key)
                if current_task is asyncio.current_task():
                    self.stream_switch_tasks.pop(stream_key, None)

    async def build_subscription_runtime_summary(self, resolve_reference_cb=None) -> Dict[str, Any]:
        now_ts = time.time()
        raw_items = []

        async with self.lock:
            self._prune_expired_temporary_refs_no_lock(now_ts)
            for key, stream in self.streams.items():
                references = []
                for owner_token, owner_data in stream.get("persistent_refs", {}).items():
                    if not isinstance(owner_data, dict):
                        continue
                    references.append(
                        {
                            "ref_type": "PERSISTENT",
                            "owner_key": _clean_text(owner_token),
                            "owner_text": _clean_text(owner_token),
                            "count": max(1, int(owner_data.get("count", 0) or 0)),
                            "intent": normalize_prediction_market_feed_mode(owner_data.get("intent"), "SAVER"),
                            "task_id": _clean_text(owner_data.get("task_id")),
                            "metadata": dict(owner_data.get("metadata") or {}),
                        }
                    )
                for owner_token, owner_data in stream.get("temporary_refs", {}).items():
                    if not isinstance(owner_data, dict):
                        continue
                    try:
                        ttl_remaining = max(0.0, float(owner_data.get("expires_at") or 0.0) - now_ts)
                    except Exception:
                        ttl_remaining = 0.0
                    references.append(
                        {
                            "ref_type": "TEMP",
                            "owner_key": _clean_text(owner_token),
                            "owner_text": _clean_text(owner_token),
                            "count": 1,
                            "intent": normalize_prediction_market_feed_mode(owner_data.get("intent"), "SAVER"),
                            "task_id": "",
                            "ttl_remaining_seconds": ttl_remaining,
                            "metadata": dict(owner_data.get("metadata") or {}),
                        }
                    )

                display_symbol = _clean_text(stream.get("display_symbol")) or _clean_text(stream.get("token_id"))
                desired_mode = _clean_text(stream.get("desired_mode")).upper() or self._resolve_desired_mode_no_lock(stream)
                effective_mode = _clean_text(stream.get("effective_mode")).upper() or "-"
                provider_id = _clean_text(stream.get("provider_id")) or "polymarket"
                token_id = _clean_text(stream.get("token_id"))
                raw_asset_id = _prediction_market_raw_asset_id(
                    provider_id,
                    token_id,
                    stream.get("raw_asset_id"),
                )
                prices = self._fresh_prices_no_lock(stream)
                raw_items.append(
                    {
                        "feed_id": f"pm-{key}",
                        "exchange": provider_id,
                        "market_type": "PM",
                        "price_type": _clean_text(stream.get("price_type")).upper() or "LAST",
                        "symbol": token_id,
                        "token_id": token_id,
                        "raw_asset_id": raw_asset_id,
                        "display_symbol": display_symbol,
                        "price_env": "LIVE",
                        "account_name": _clean_text(stream.get("account_name")),
                        "account_id": _clean_text(stream.get("account_id")),
                        "desired_mode": desired_mode,
                        "effective_mode": effective_mode,
                        "switching_target": _clean_text(stream.get("switching_target")).upper(),
                        "intent": self._resolve_summary_intent_no_lock(stream),
                        "event_identifier": _clean_text(stream.get("event_identifier")) or raw_asset_id or token_id,
                        "market_identifier": _clean_text(stream.get("market_identifier")),
                        "market_group_label": _clean_text(stream.get("market_group_label")),
                        "market_option_label": _clean_text(stream.get("market_option_label")),
                        "outcome": _clean_text(stream.get("outcome")).upper(),
                        "outcome_label_display": _clean_text(stream.get("outcome_label_display")),
                        "outcome_label_raw": _clean_text(stream.get("outcome_label_raw")),
                        "current_price": prices[PM_PRICE_FIELDS[stream["price_type"]]],
                        "current_value": None,
                        "position_size": None,
                        **prices,
                        "updated_at": stream.get("updated_at"),
                        "ref_count": self._total_ref_count_no_lock(stream),
                        "references": references,
                    }
                )

        items = []
        for raw_item in raw_items:
            references = []
            display_symbol_override = ""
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

                if not display_symbol_override:
                    display_symbol_override = _clean_text(resolved_reference.get("stream_display_symbol"))

                references.append(
                    {
                        "owner_key": _clean_text(resolved_reference.get("owner_key") or reference.get("owner_key")),
                        "type": _clean_text(resolved_reference.get("type") or reference.get("ref_type")).upper(),
                        "title": _clean_text(resolved_reference.get("title") or resolved_reference.get("owner_text")) or "--",
                        "detail": _clean_text(resolved_reference.get("detail")),
                        "count": max(1, int(resolved_reference.get("count", 1) or 1)),
                        "direction": _clean_text(resolved_reference.get("direction")).upper() or "UNKNOWN",
                        "task_id": _clean_text(resolved_reference.get("task_id")),
                        "plan_id": _clean_text(resolved_reference.get("plan_id")),
                        "is_temporary": bool(
                            resolved_reference.get("is_temporary", reference.get("ref_type") == "TEMP")
                        ),
                        "intent": _clean_text(
                            resolved_reference.get("intent") or reference.get("intent") or raw_item.get("intent")
                        ).upper(),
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

            item = dict(raw_item)
            if display_symbol_override:
                item["display_symbol"] = display_symbol_override
            item["references"] = references
            item.pop("updated_at", None)
            items.append(item)

        items.sort(
            key=lambda item: (
                -int(item["ref_count"] or 0),
                item["exchange"],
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

    def _is_stream_key_for_token_no_lock(self, key: str, provider_id: str, token_id: str) -> bool:
        stream = self.streams.get(key)
        if not stream:
            return False
        return (
            _clean_text(stream.get("provider_id")).lower() == _clean_text(provider_id).lower()
            and _clean_text(stream.get("token_id")) == _clean_text(token_id)
        )

    async def record_reference_price(self, provider_id: str, token_id: str, payload: dict, source: str, *, requested_at=None):
        price_type = payload.get("price_type") if isinstance(payload, dict) else None
        if price_type:
            await self._apply_reference_price(_build_stream_key(provider_id, token_id, price_type), payload, source, requested_at=requested_at)
            return

        async with self.lock:
            target_keys = [
                key
                for key in self.streams
                if self._is_stream_key_for_token_no_lock(key, provider_id, token_id)
            ]
        for key in target_keys:
            await self._apply_reference_price(key, payload, source, requested_at=requested_at)

    def _total_ref_count_no_lock(self, stream: Dict[str, Any]) -> int:
        total = 0
        for owner_data in stream.get("persistent_refs", {}).values():
            if isinstance(owner_data, dict):
                total += int(owner_data.get("count", 0) or 0)
        total += len(stream.get("temporary_refs", {}) or {})
        return total

    def _build_subscription_metadata(self, **kwargs) -> Dict[str, str]:
        metadata = {}
        for key, value in kwargs.items():
            text = _clean_text(value)
            if text:
                metadata[key] = text
        return metadata

    def _merge_metadata(self, current: Any, incoming: Dict[str, str]) -> Dict[str, str]:
        merged = dict(current or {}) if isinstance(current, dict) else {}
        for key, value in (incoming or {}).items():
            text = _clean_text(value)
            if text:
                merged[key] = text
        return merged

    def _apply_subscription_metadata_no_lock(self, stream: Dict[str, Any], metadata: Dict[str, str]) -> None:
        if not isinstance(metadata, dict):
            return
        for key in (
            "display_symbol",
            "price_type",
            "account_id",
            "account_name",
            "event_identifier",
            "market_identifier",
            "raw_asset_id",
            "market_group_label",
            "market_option_label",
            "outcome",
            "outcome_label_display",
            "outcome_label_raw",
        ):
            text = _clean_text(metadata.get(key))
            if text:
                stream[key] = _normalize_pm_price_type(text) if key == "price_type" else text

    def _resolve_desired_mode_no_lock(self, stream: Dict[str, Any]) -> str:
        for owner_data in stream.get("persistent_refs", {}).values():
            if normalize_prediction_market_feed_mode(owner_data.get("intent"), "SAVER") == "PRECISION":
                return "WS"
        has_saver = False
        for owner_data in stream.get("temporary_refs", {}).values():
            if float(owner_data.get("expires_at") or 0) <= time.time():
                continue
            normalized_intent = normalize_prediction_market_feed_mode(owner_data.get("intent"), "SAVER")
            if normalized_intent == "PRECISION":
                return "WS"
            if normalized_intent == "SAVER":
                has_saver = True
        for owner_data in stream.get("persistent_refs", {}).values():
            normalized_intent = normalize_prediction_market_feed_mode(owner_data.get("intent"), "SAVER")
            if normalized_intent == "SAVER":
                has_saver = True
        return "REST_FAST" if has_saver else "REST_SLOW"

    def _resolve_summary_intent_no_lock(self, stream: Dict[str, Any]) -> str:
        desired_mode = self._resolve_desired_mode_no_lock(stream)
        if desired_mode == "WS":
            return "PRECISION"
        if desired_mode == "REST_SLOW":
            return "THRIFTY"
        return "SAVER"

    def _should_use_rest_fallback_no_lock(self, stream: Dict[str, Any], now_ts: float) -> bool:
        if self._resolve_desired_mode_no_lock(stream) != "WS":
            return False
        ws_unhealthy_since = self._ws_unhealthy_since_for_stream_no_lock(stream)
        if ws_unhealthy_since <= 0:
            return False
        return (now_ts - ws_unhealthy_since) >= PM_WS_REST_FALLBACK_DELAY_SECONDS

    def _rest_poll_mode_no_lock(self, stream: Dict[str, Any], now_ts: float) -> Optional[str]:
        desired = self._resolve_desired_mode_no_lock(stream)
        if desired != "WS":
            return desired
        current = stream["effective_mode"]
        if current != "WS":
            return current
        field = PM_PRICE_FIELDS[stream["price_type"]]
        received_at = stream["price_received_at"].get(field)
        if (received_at is None or time.monotonic() - received_at >= PM_WS_QUOTE_REFRESH_SECONDS
                or self._should_use_rest_fallback_no_lock(stream, now_ts)):
            return "REST_FAST"
        return None

    def _mark_ws_unhealthy_no_lock(self, connection_key: str, now_ts: float) -> None:
        connection = self.ws_connections.setdefault(
            connection_key,
            {"ws": None, "subscribed_assets": set(), "last_ping_ts": 0.0, "unhealthy_since": 0.0},
        )
        if float(connection.get("unhealthy_since") or 0.0) <= 0:
            connection["unhealthy_since"] = now_ts

    def _prune_expired_temporary_refs_no_lock(self, now_ts: float):
        expired_keys = []
        for key, stream in list(self.streams.items()):
            temp_refs = stream.get("temporary_refs") or {}
            if not temp_refs:
                continue
            for owner_key, owner_data in list(temp_refs.items()):
                if float(owner_data.get("expires_at") or 0) > now_ts:
                    continue
                temp_refs.pop(owner_key, None)
            if not stream.get("persistent_refs") and not temp_refs:
                expired_keys.append(key)
        for key in expired_keys:
            self.streams.pop(key, None)
            switch_task = self.stream_switch_tasks.pop(key, None)
            if switch_task:
                switch_task.cancel()

    async def _run_rest_loop(self):
        while self.running:
            try:
                async with self.lock:
                    self._prune_expired_temporary_refs_no_lock(time.time())
                    keys = list(self.streams)
                for key in keys:
                    await self._poll_reference_price(key)
                await asyncio.sleep(0.2)
            except asyncio.CancelledError:
                return
            except Exception:
                await asyncio.sleep(1.0)

    async def _poll_reference_price(self, key: str):
        async with self.lock:
            stream = self.streams.get(key)
            if stream is None:
                return
            pending = stream.get("rest_request")
            if pending is None or pending.done():
                now_ts = time.time()
                mode = self._rest_poll_mode_no_lock(stream, now_ts)
                if mode is None or now_ts - stream["rest_last_polled_at"] < _prediction_market_rest_interval_seconds(mode):
                    return
                provider = get_prediction_market_provider(stream["provider_id"])
                if provider is None:
                    return
                token_id = stream["token_id"]
                asset_id = _prediction_market_raw_asset_id(stream["provider_id"], token_id, stream.get("raw_asset_id"))
                arguments = (
                    asset_id or token_id, _clean_text(stream.get("account_id")) or None, stream["price_type"],
                    _clean_text(stream.get("market_identifier")) or None, _clean_text(stream.get("outcome")) or None,
                )
                stream["rest_last_polled_at"] = now_ts
                pending = asyncio.create_task(self._fetch_rest_reference_price(key, stream, provider, arguments, time.monotonic()))
                stream["rest_request"] = pending
        await asyncio.shield(pending)

    async def _fetch_rest_reference_price(self, key, stream, provider, arguments, requested_at):
        try:
            payload = await asyncio.to_thread(provider.fetch_reference_price, *arguments)
        except Exception:
            return
        await self._apply_reference_price(key, payload, "REST", requested_at=requested_at, expected_stream=stream)

    async def _run_ws_supervisor_loop(self):
        while self.running:
            try:
                desired_connections = await self._get_desired_ws_connection_keys()
                for connection_key in desired_connections:
                    task = self.ws_connection_tasks.get(connection_key)
                    if task is None or task.done():
                        self.ws_connection_tasks[connection_key] = asyncio.create_task(
                            self._run_ws_connection_loop(connection_key)
                        )

                for connection_key, task in list(self.ws_connection_tasks.items()):
                    if connection_key in desired_connections:
                        continue
                    task.cancel()
                    await self._close_ws(connection_key)
                    self.ws_connection_tasks.pop(connection_key, None)

                await asyncio.sleep(0.4)
            except asyncio.CancelledError:
                for connection_key in list(self.ws_connection_tasks):
                    await self._close_ws(connection_key)
                return
            except Exception:
                await asyncio.sleep(1.0)

    async def _run_ws_connection_loop(self, connection_key: str):
        provider_id = connection_key.split(":", 1)[0].strip().lower()
        while self.running:
            try:
                provider = get_prediction_market_provider(provider_id)
                if provider is None or not provider.supports_market_ws():
                    await asyncio.sleep(1.0)
                    continue

                desired_assets = await self._get_desired_ws_assets(connection_key)
                if not desired_assets:
                    await self._close_ws(connection_key)
                    await asyncio.sleep(0.4)
                    continue

                connection = self.ws_connections.setdefault(
                    connection_key,
                    {"ws": None, "subscribed_assets": set(), "last_ping_ts": 0.0, "unhealthy_since": 0.0},
                )
                if connection.get("ws") is None:
                    connection["ws"] = await websockets.connect(
                        provider.get_market_ws_endpoint(connection_key),
                        ping_interval=20,
                        ping_timeout=20,
                        open_timeout=10,
                        close_timeout=2,
                    )
                    connection["subscribed_assets"] = set()
                    await self._sync_ws_subscriptions(connection_key, provider, desired_assets, initial=True)
                    connection["last_ping_ts"] = connection["last_received_ts"] = time.monotonic()

                await self._sync_ws_subscriptions(connection_key, provider, desired_assets, initial=False)

                ws = connection.get("ws")
                if ws is None:
                    continue
                now = time.monotonic()
                heartbeat = provider.build_market_ws_heartbeat()
                if heartbeat is not None:
                    if now - connection["last_received_ts"] >= PM_WS_SILENCE_TIMEOUT_SECONDS:
                        raise TimeoutError()
                    if now - connection["last_ping_ts"] >= PM_WS_HEARTBEAT_SECONDS:
                        await asyncio.wait_for(self._send_ws_payloads(ws, heartbeat), timeout=PM_WS_HEARTBEAT_SECONDS)
                        connection["last_ping_ts"] = now

                try:
                    raw_message = await asyncio.wait_for(ws.recv(), timeout=1.0)
                except asyncio.TimeoutError:
                    continue
                if isinstance(raw_message, bytes):
                    raw_message = raw_message.decode("utf-8", errors="ignore")

                payload = raw_message
                if isinstance(raw_message, str):
                    stripped = raw_message.strip()
                    if stripped and stripped[0] in "{[":
                        try:
                            payload = json.loads(stripped)
                        except Exception:
                            payload = stripped

                updates = provider.parse_market_ws_message(payload, connection_key)
                if updates or provider.is_market_ws_heartbeat_reply(payload):
                    connection["last_received_ts"] = time.monotonic()
                    async with self.lock:
                        connection["unhealthy_since"] = 0.0
                for update in updates:
                    token_id = str(update.get("token_id") or "").strip()
                    if not token_id:
                        continue
                    update_provider_id = str(update.get("provider_id") or provider_id).strip().lower()
                    await self.record_reference_price(update_provider_id, token_id, update, "WS")
            except asyncio.CancelledError:
                await self._close_ws(connection_key)
                return
            except Exception:
                dlog("PM-WS", log_message('predictionmarkets_feed_manager.run_ws_connection_loop_01', f"{connection_key}"))
                async with self.lock:
                    self._mark_ws_unhealthy_no_lock(connection_key, time.time())
                await self._close_ws(connection_key)
                await asyncio.sleep(PM_WS_RECONNECT_RETRY_DELAY_SECONDS)

    async def _close_ws(self, connection_key: str):
        connection = self.ws_connections.get(connection_key)
        if not isinstance(connection, dict):
            return
        ws = connection.get("ws")
        if ws is not None:
            try:
                await ws.close()
            except Exception:
                pass
        connection["ws"] = None
        connection["subscribed_assets"] = set()

    async def _get_desired_ws_connection_keys(self) -> set[str]:
        async with self.lock:
            self._prune_expired_temporary_refs_no_lock(time.time())
            return {
                connection_key
                for stream in self.streams.values()
                for connection_key in [self._stream_ws_connection_key_no_lock(stream)]
                if connection_key and self._resolve_desired_mode_no_lock(stream) == "WS"
            }

    async def _get_desired_ws_assets(self, connection_key: str) -> set[str]:
        async with self.lock:
            self._prune_expired_temporary_refs_no_lock(time.time())
            return {
                asset_id
                for stream in self.streams.values()
                for asset_id in [self._stream_ws_asset_id_no_lock(stream)]
                if asset_id
                and self._stream_ws_connection_key_no_lock(stream) == connection_key
                and self._resolve_desired_mode_no_lock(stream) == "WS"
            }

    async def _send_ws_payloads(self, ws, payloads) -> None:
        if not payloads:
            return
        if isinstance(payloads, str):
            await ws.send(payloads)
            return
        if isinstance(payloads, dict):
            payload_iter = [payloads]
        elif isinstance(payloads, list):
            payload_iter = payloads
        else:
            return
        for payload in payload_iter:
            if payload:
                await ws.send(json.dumps(payload))

    async def _sync_ws_subscriptions(self, connection_key: str, provider, desired_assets: set[str], initial: bool):
        connection = self.ws_connections.get(connection_key)
        if not isinstance(connection, dict) or connection.get("ws") is None:
            return
        ws = connection["ws"]
        subscribed_assets = connection.setdefault("subscribed_assets", set())
        to_subscribe = sorted(desired_assets - subscribed_assets)
        to_unsubscribe = sorted(subscribed_assets - desired_assets)

        if initial and desired_assets:
            payload = provider.build_market_ws_subscribe_message(
                sorted(desired_assets),
                initial=True,
                connection_key=connection_key,
            )
            await self._send_ws_payloads(ws, payload)
            connection["subscribed_assets"] = set(desired_assets)
            return

        if to_unsubscribe:
            payload = provider.build_market_ws_unsubscribe_message(to_unsubscribe, connection_key=connection_key)
            await self._send_ws_payloads(ws, payload)
            subscribed_assets -= set(to_unsubscribe)

        if to_subscribe:
            payload = provider.build_market_ws_subscribe_message(
                to_subscribe,
                initial=False,
                connection_key=connection_key,
            )
            await self._send_ws_payloads(ws, payload)
            subscribed_assets |= set(to_subscribe)

    async def _apply_reference_price(self, key: str, payload: dict, source: str, *, requested_at=None, expected_stream=None):
        if not isinstance(payload, dict):
            return
        async with self.lock:
            self._prune_expired_temporary_refs_no_lock(time.time())
            stream = self.streams.get(key)
            if stream is None or (expected_stream is not None and stream is not expected_stream):
                return

            now_ts = time.time()
            received_at = time.monotonic()
            desired_mode = self._resolve_desired_mode_no_lock(stream)
            if source == "WS" and desired_mode != "WS":
                return
            if source == "REST" and self._rest_poll_mode_no_lock(stream, now_ts) is None:
                return

            selected_field = PM_PRICE_FIELDS[stream["price_type"]]
            prices = {field: _price_value(payload.get(field)) for field in PM_PRICE_FIELDS.values()}
            bid, ask = prices["best_bid"], prices["best_ask"]
            if prices["midpoint"] is None and bid is not None and ask is not None and bid <= ask:
                prices["midpoint"] = (bid + ask) / 2
            if _clean_text(payload.get("price_type")).upper() == stream["price_type"]:
                reference_price = _price_value(payload.get("reference_price"))
                if reference_price is not None:
                    prices[selected_field] = reference_price

            stamps = stream["price_received_at"]
            selected_updated = False
            for field, value in prices.items():
                if value is None or (requested_at is not None and stamps.get(field, -1.0) >= requested_at):
                    continue
                stream[field] = value
                stamps[field] = received_at
                if field == selected_field:
                    selected_updated = True

            for field in ("tick_size", "min_order_size"):
                value = _optional_float(payload.get(field))
                if value is not None:
                    stream[field] = value

            if not selected_updated:
                return
            stream["updated_at"] = now_ts
            if source == "WS":
                if stream.get("rest_fallback_active"):
                    dlog(
                        "PM-FEED",
                        log_message('predictionmarkets_feed_manager.apply_reference_price_02', f"{stream.get('token_id')}"),
                    )
                stream["effective_mode"] = "WS"
                stream["switching_target"] = ""
                stream["rest_fallback_active"] = False
            elif source == "REST":
                if desired_mode == "WS" and not stream.get("rest_fallback_active"):
                    dlog(
                        "PM-FEED",
                        log_message('predictionmarkets_feed_manager.apply_reference_price_01', f"{stream.get('token_id')}"),
                    )
                stream["effective_mode"] = (
                    "REST_FAST" if desired_mode in {"WS", "REST_FAST"} else "REST_SLOW"
                )
                if desired_mode == "WS":
                    stream["rest_fallback_active"] = True
                else:
                    stream["switching_target"] = ""
                    stream["rest_fallback_active"] = False


prediction_market_feed = PredictionMarketFeedManager()
