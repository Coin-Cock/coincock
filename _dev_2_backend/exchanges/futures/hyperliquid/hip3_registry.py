
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
import asyncio
import copy
import importlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from exchanges.native_clients.base import build_unified_symbol, clean_decimal_str, to_float
from exchanges.utils import dlog


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_network(raw: Any) -> str:
    text = str(raw or "").strip().lower()
    return "testnet" if text == "testnet" else "mainnet"


def _normalize_dex_name(raw: Any) -> str:
    return str(raw or "").strip().lower()


def _normalize_coin_base(raw: Any) -> str:
    text = str(raw or "").strip()
    if ":" in text:
        text = text.split(":", 1)[1]
    if "/" in text:
        text = text.split("/", 1)[0]
    if "_" in text:
        text = text.split("_", 1)[0]
    return text.strip().upper()


def _normalize_quote_symbol(raw: Any) -> str:
    return str(raw or "").strip().upper()


def _normalize_qualified_coin(raw: Any) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    if ":" not in text:
        return text.upper()
    dex, coin = text.split(":", 1)
    return f"{dex.strip().lower()}:{coin.strip().upper()}"


class HyperliquidHip3Registry:
    SNAPSHOT_VERSION = 3
    DEFAULT_REFRESH_INTERVAL_SECONDS = 24 * 60 * 60
    REFRESH_INTERVAL_MIN_DAYS = 1
    REFRESH_INTERVAL_MAX_DAYS = 30
    TESTNET_ALLOWED_DEXES = ("rrrrr", "tngs")
    NETWORK_SPECS = {
        "mainnet": {"label": fi18n('ui.backend.text.hip3_registry_text_001'), "demo": False},
        "testnet": {"label": fi18n('ui.backend.text.hip3_registry_text_002'), "demo": True},
    }

    def __init__(self):
        self._lock = asyncio.Lock()
        self._refresh_task: Optional[asyncio.Task] = None
        self._refresh_inflight: Optional[asyncio.Task] = None
        self._loaded_from_disk = False
        self._refresh_interval_seconds = self.DEFAULT_REFRESH_INTERVAL_SECONDS
        self._snapshot: Dict[str, Any] = self._empty_snapshot()
        self._indexes: Dict[str, Dict[str, Any]] = {}

    @property
    def snapshot_dir(self) -> Path:
        return Path(__file__).resolve().parents[3] / "data" / "hyperliquid_hip3_markets"

    @property
    def settings_path(self) -> Path:
        return self.snapshot_dir / "settings.json"

    def network_snapshot_path(self, network: str) -> Path:
        network_key = _normalize_network(network)
        return self.snapshot_dir / f"{network_key}.json"

    def _empty_snapshot(self) -> Dict[str, Any]:
        return {
            "version": self.SNAPSHOT_VERSION,
            "updated_at": None,
            "refreshing": False,
            "last_refresh_started_at": None,
            "last_refresh_finished_at": None,
            "last_refresh_reason": "",
            "last_refresh_error": None,
            "refresh_interval_days": self.get_refresh_interval_days(),
            "networks": {},
        }

    def _empty_network_snapshot(self, network: str) -> Dict[str, Any]:
        network_key = _normalize_network(network)
        network_spec = self.NETWORK_SPECS.get(network_key) or {}
        return {
            "network": network_key,
            "label": str(network_spec.get("label") or network_key),
            "updated_at": None,
            "count": 0,
            "dexes": [],
            "sections": [],
            "stale": True,
        }

    def _build_snapshot_from_networks(
        self,
        networks: Optional[Dict[str, Any]] = None,
        *,
        refreshing: bool = False,
        last_refresh_started_at: Optional[str] = None,
        last_refresh_finished_at: Optional[str] = None,
        last_refresh_reason: str = "",
        last_refresh_error: Optional[str] = None,
    ) -> Dict[str, Any]:
        payload = self._empty_snapshot()
        merged_networks = {}
        for network_key, network_payload in (networks or {}).items():
            normalized_key = _normalize_network(network_key)
            base_payload = self._empty_network_snapshot(normalized_key)
            if isinstance(network_payload, dict):
                base_payload.update(network_payload)
            base_payload["network"] = normalized_key
            base_payload["label"] = str(
                base_payload.get("label")
                or (self.NETWORK_SPECS.get(normalized_key) or {}).get("label")
                or normalized_key
            )
            sections = base_payload.get("sections")
            base_payload["sections"] = sections if isinstance(sections, list) else []
            dexes = base_payload.get("dexes")
            base_payload["dexes"] = dexes if isinstance(dexes, list) else []
            merged_networks[normalized_key] = base_payload

        updated_at_candidates = [
            item.get("updated_at")
            for item in merged_networks.values()
            if isinstance(item, dict) and item.get("updated_at")
        ]
        payload.update(
            {
                "updated_at": max(updated_at_candidates) if updated_at_candidates else None,
                "refreshing": bool(refreshing),
                "last_refresh_started_at": last_refresh_started_at,
                "last_refresh_finished_at": last_refresh_finished_at,
                "last_refresh_reason": str(last_refresh_reason or ""),
                "last_refresh_error": last_refresh_error,
                "refresh_interval_days": self.get_refresh_interval_days(),
                "networks": merged_networks,
            }
        )
        return payload

    def _sdk(self):
        info_mod = importlib.import_module("hyperliquid.info")
        constants_mod = importlib.import_module("hyperliquid.utils.constants")
        return info_mod.Info, constants_mod

    def _base_url(self, network: str) -> str:
        _, constants_mod = self._sdk()
        return (
            constants_mod.TESTNET_API_URL
            if _normalize_network(network) == "testnet"
            else constants_mod.MAINNET_API_URL
        )

    def _make_empty_info(self, network: str):
        info_cls, _ = self._sdk()
        return info_cls(
            self._base_url(network),
            True,
            meta={"universe": []},
            spot_meta={"universe": [], "tokens": []},
            perp_dexs=[],
        )

    def _normalize_refresh_interval_days(self, raw: Any, fallback: Optional[int] = None) -> int:
        if fallback is None:
            fallback = max(1, int(self.DEFAULT_REFRESH_INTERVAL_SECONDS // 86400))
        try:
            normalized = int(raw)
        except (TypeError, ValueError):
            return int(fallback)
        if normalized < self.REFRESH_INTERVAL_MIN_DAYS:
            return self.REFRESH_INTERVAL_MIN_DAYS
        if normalized > self.REFRESH_INTERVAL_MAX_DAYS:
            return self.REFRESH_INTERVAL_MAX_DAYS
        return normalized

    def get_refresh_interval_days(self) -> int:
        fallback = max(1, int(self.DEFAULT_REFRESH_INTERVAL_SECONDS // 86400))
        seconds = int(self._refresh_interval_seconds or self.DEFAULT_REFRESH_INTERVAL_SECONDS)
        days = max(1, seconds // 86400)
        return self._normalize_refresh_interval_days(days, fallback=fallback)

    def _write_settings_to_disk(self) -> None:
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        self.settings_path.write_text(
            json.dumps(
                {
                    "refresh_interval_days": self.get_refresh_interval_days(),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    def _load_settings_from_disk(self) -> None:
        path = self.settings_path
        if not path.exists():
            self._refresh_interval_seconds = self.DEFAULT_REFRESH_INTERVAL_SECONDS
            return
        try:
            parsed = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            dlog("SETTINGS", log_message('exchanges_futures_hyperliquid_hip3_registry.load_settings_from_disk_01', f"{exc}"))
            self._refresh_interval_seconds = self.DEFAULT_REFRESH_INTERVAL_SECONDS
            return
        next_days = self._normalize_refresh_interval_days(
            parsed.get("refresh_interval_days"),
            fallback=max(1, int(self.DEFAULT_REFRESH_INTERVAL_SECONDS // 86400)),
        )
        self._refresh_interval_seconds = next_days * 86400

    async def update_refresh_interval_days(self, days: int) -> Dict[str, Any]:
        self._load_snapshot_from_disk()
        try:
            value = int(days)
        except (TypeError, ValueError) as exc:
            raise ValueError(fi18n('ui.backend.text.hip3_registry_update_refresh_interval_days_001')) from exc
        if value < self.REFRESH_INTERVAL_MIN_DAYS:
            raise ValueError(fi18n('ui.backend.text.hip3_registry_update_refresh_interval_days_002', {'p0': str(self.REFRESH_INTERVAL_MIN_DAYS)}))
        if value > self.REFRESH_INTERVAL_MAX_DAYS:
            raise ValueError(fi18n('ui.backend.text.hip3_registry_update_refresh_interval_days_003', {'p0': str(self.REFRESH_INTERVAL_MAX_DAYS)}))

        self._refresh_interval_seconds = value * 86400
        self._write_settings_to_disk()
        dlog("SETTINGS", log_message('exchanges_futures_hyperliquid_hip3_registry.update_refresh_interval_days_01', f"{value}"))
        await self.restart_background_refresh_loop()
        async with self._lock:
            self._snapshot["refresh_interval_days"] = self.get_refresh_interval_days()
        return self.get_public_snapshot()

    def _write_network_snapshots_to_disk(self, networks: Dict[str, Any]) -> None:
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        for network_key, network_snapshot in (networks or {}).items():
            path = self.network_snapshot_path(network_key)
            tmp_path = path.with_suffix(".tmp")
            tmp_path.write_text(
                json.dumps(network_snapshot, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            tmp_path.replace(path)

    def _load_snapshot_from_disk(self) -> None:
        if self._loaded_from_disk:
            return
        self._loaded_from_disk = True
        self._load_settings_from_disk()
        loaded_networks: Dict[str, Any] = {}
        for network_key in self.NETWORK_SPECS:
            path = self.network_snapshot_path(network_key)
            if not path.exists():
                continue
            try:
                parsed = json.loads(path.read_text(encoding="utf-8"))
            except Exception as exc:
                dlog("SETTINGS", log_message(
                    'exchanges_futures_hyperliquid_hip3_registry.load_snapshot_from_disk_01',
                    f"{network_key}",
                    f"{exc}",
                ))
                continue
            if not isinstance(parsed, dict):
                continue
            loaded_networks[network_key] = parsed

        self._snapshot = self._build_snapshot_from_networks(loaded_networks)
        self._rebuild_indexes()

    def _is_network_stale(self, updated_at: Optional[str]) -> bool:
        if not updated_at:
            return True
        try:
            updated_dt = datetime.fromisoformat(str(updated_at))
        except Exception:
            return True
        now_dt = datetime.now(timezone.utc)
        stale_after_seconds = int(max(self._refresh_interval_seconds, 3600) * 1.5)
        return (now_dt - updated_dt).total_seconds() > stale_after_seconds

    def _sorted_sections(self, sections: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return sorted(
            sections,
            key=lambda item: (
                str(item.get("dex") or "").lower(),
                str(item.get("label") or "").lower(),
            ),
        )

    def _rebuild_indexes(self) -> None:
        snapshot = self._snapshot or {}
        indexes: Dict[str, Dict[str, Any]] = {}

        networks = snapshot.get("networks") or {}
        for network_key, network_payload in networks.items():
            qualified_map: Dict[str, Dict[str, Any]] = {}
            base_map: Dict[str, List[Dict[str, Any]]] = {}
            pair_map: Dict[str, List[Dict[str, Any]]] = {}
            dex_pair_map: Dict[str, Dict[str, Any]] = {}
            dexes: List[str] = []
            sections = network_payload.get("sections") or []
            for section in sections:
                dex_name = _normalize_dex_name(section.get("dex"))
                if dex_name:
                    dexes.append(dex_name)
                for item in section.get("items") or []:
                    qualified_coin = _normalize_qualified_coin(
                        item.get("qualified_coin") or item.get("coin")
                    )
                    base_symbol = _normalize_coin_base(
                        item.get("base_symbol") or item.get("coin") or qualified_coin
                    )
                    quote_symbol = _normalize_quote_symbol(item.get("quote_symbol"))
                    if not qualified_coin or not base_symbol or not quote_symbol:
                        continue
                    qualified_map[qualified_coin] = item
                    base_map.setdefault(base_symbol, []).append(item)
                    pair_key = f"{base_symbol}|{quote_symbol}"
                    pair_map.setdefault(pair_key, []).append(item)
                    if dex_name:
                        dex_pair_map[f"{dex_name}|{pair_key}"] = item

            indexes[_normalize_network(network_key)] = {
                "qualified": qualified_map,
                "base": base_map,
                "pair": pair_map,
                "dex_pair": dex_pair_map,
                "dexes": sorted({dex for dex in dexes if dex}),
                "base_counts": Counter(base_map.keys()),
            }

        self._indexes = indexes

    async def bootstrap(self) -> Dict[str, Any]:
        self._load_snapshot_from_disk()
        try:
            return await self.refresh(reason="startup")
        except Exception as exc:
            dlog("SETTINGS", log_message('exchanges_futures_hyperliquid_hip3_registry.bootstrap_01', f"{exc}"))
            return self.get_public_snapshot()

    def start_background_refresh_loop(self) -> None:
        if self._refresh_task and not self._refresh_task.done():
            return
        self._refresh_task = asyncio.create_task(self._run_refresh_loop())

    async def restart_background_refresh_loop(self) -> None:
        task = self._refresh_task
        self._refresh_task = None
        if task and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            except Exception:
                pass
        self.start_background_refresh_loop()

    async def shutdown(self) -> None:
        task = self._refresh_task
        self._refresh_task = None
        if not task:
            return
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        except Exception:
            pass

    async def _run_refresh_loop(self) -> None:
        while True:
            try:
                await asyncio.sleep(max(self._refresh_interval_seconds, 3600))
                await self.refresh(reason="scheduled")
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                dlog("SETTINGS", log_message('exchanges_futures_hyperliquid_hip3_registry.run_refresh_loop_01', f"{exc}"))

    def get_public_snapshot(self) -> Dict[str, Any]:
        self._load_snapshot_from_disk()
        snapshot = copy.deepcopy(self._snapshot)
        networks = snapshot.get("networks") or {}
        for network_key, network_payload in networks.items():
            updated_at = network_payload.get("updated_at")
            network_payload["stale"] = self._is_network_stale(updated_at)
            sections = network_payload.get("sections") or []
            network_payload["sections"] = self._sorted_sections(sections)
        return snapshot

    def get_network_snapshot(self, network: str) -> Dict[str, Any]:
        self._load_snapshot_from_disk()
        network_key = _normalize_network(network)
        return copy.deepcopy((self._snapshot.get("networks") or {}).get(network_key) or {})

    def list_network_markets(self, network: str) -> List[Dict[str, Any]]:
        network_snapshot = self.get_network_snapshot(network)
        result: List[Dict[str, Any]] = []
        for section in network_snapshot.get("sections") or []:
            for item in section.get("items") or []:
                result.append(copy.deepcopy(item))
        return result

    def get_network_dexes(self, network: str) -> List[str]:
        self._load_snapshot_from_disk()
        index = self._indexes.get(_normalize_network(network)) or {}
        return list(index.get("dexes") or [])

    def resolve_symbol_entry(
        self,
        symbol_input: Any,
        network: str,
        *,
        quote_symbol: Any = None,
        dex_name: Any = None,
    ) -> Optional[Dict[str, Any]]:
        self._load_snapshot_from_disk()
        network_key = _normalize_network(network)
        index = self._indexes.get(network_key) or {}

        raw_symbol = str(symbol_input or "").strip()
        if not raw_symbol:
            return None

        explicit_dex = _normalize_dex_name(dex_name)
        if ":" in raw_symbol:
            inline_dex, inline_symbol = raw_symbol.split(":", 1)
            if not explicit_dex:
                explicit_dex = _normalize_dex_name(inline_dex)
            raw_symbol = inline_symbol

        parsed_quote = _normalize_quote_symbol(quote_symbol)
        parsed_symbol = str(raw_symbol or "").strip()
        if "/" in parsed_symbol:
            parsed_symbol, inline_quote = parsed_symbol.split("/", 1)
            if not parsed_quote:
                parsed_quote = _normalize_quote_symbol(inline_quote.split(":", 1)[0])
        elif "_" in parsed_symbol:
            parsed_symbol, inline_quote = parsed_symbol.split("_", 1)
            if not parsed_quote:
                parsed_quote = _normalize_quote_symbol(inline_quote.split(":", 1)[0])

        qualified_key = _normalize_qualified_coin(
            f"{explicit_dex}:{parsed_symbol}" if explicit_dex else parsed_symbol
        )
        if explicit_dex:
            target = (index.get("qualified") or {}).get(qualified_key)
            if isinstance(target, dict):
                if parsed_quote and _normalize_quote_symbol(target.get("quote_symbol")) != parsed_quote:
                    return None
                return copy.deepcopy(target)
            if parsed_quote:
                dex_pair_key = f"{explicit_dex}|{_normalize_coin_base(parsed_symbol)}|{parsed_quote}"
                pair_target = (index.get("dex_pair") or {}).get(dex_pair_key)
                return copy.deepcopy(pair_target) if isinstance(pair_target, dict) else None
            return None

        base_key = _normalize_coin_base(parsed_symbol)
        if parsed_quote:
            pair_key = f"{base_key}|{parsed_quote}"
            matches = list((index.get("pair") or {}).get(pair_key) or [])
            if len(matches) == 1:
                return copy.deepcopy(matches[0])
            return None

        matches = list((index.get("base") or {}).get(base_key) or [])
        if len(matches) != 1:
            return None
        return copy.deepcopy(matches[0])

    async def refresh(self, reason: str = "manual") -> Dict[str, Any]:
        self._load_snapshot_from_disk()
        async with self._lock:
            if self._refresh_inflight and not self._refresh_inflight.done():
                inflight = self._refresh_inflight
            else:
                inflight = asyncio.create_task(self._refresh_impl(reason))
                self._refresh_inflight = inflight
        try:
            return await inflight
        finally:
            async with self._lock:
                if self._refresh_inflight is inflight and inflight.done():
                    self._refresh_inflight = None

    async def _refresh_impl(self, reason: str) -> Dict[str, Any]:
        started_at = _utc_now_iso()
        async with self._lock:
            self._snapshot["refreshing"] = True
            self._snapshot["last_refresh_started_at"] = started_at
            self._snapshot["last_refresh_reason"] = str(reason or "")
            self._snapshot["last_refresh_error"] = None

        existing_snapshot = self.get_public_snapshot()
        merged_networks = copy.deepcopy(existing_snapshot.get("networks") or {})
        refresh_errors: List[str] = []
        success_count = 0

        for network_key, network_spec in self.NETWORK_SPECS.items():
            try:
                network_snapshot = await self._fetch_network_snapshot(network_key, network_spec)
                merged_networks[network_key] = network_snapshot
                success_count += 1
            except Exception as exc:
                refresh_errors.append(f"{network_key}: {exc}")
                dlog("SETTINGS", log_message('exchanges_futures_hyperliquid_hip3_registry.refresh_impl_02', f"{network_key}", f"{exc}"))

        finished_at = _utc_now_iso()
        if success_count <= 0 and not merged_networks:
            async with self._lock:
                self._snapshot["refreshing"] = False
                self._snapshot["last_refresh_finished_at"] = finished_at
                self._snapshot["last_refresh_error"] = "; ".join(refresh_errors) or fi18n('ui.backend.text.hip3_registry_refresh_impl_002')
                self._refresh_inflight = None
            return self.get_public_snapshot()

        next_snapshot = self._build_snapshot_from_networks(
            merged_networks,
            refreshing=False,
            last_refresh_started_at=started_at,
            last_refresh_finished_at=finished_at,
            last_refresh_reason=str(reason or ""),
            last_refresh_error="; ".join(refresh_errors) if refresh_errors else None,
        )

        if success_count > 0:
            self._write_network_snapshots_to_disk(next_snapshot.get("networks") or {})

        async with self._lock:
            self._snapshot = next_snapshot
            self._rebuild_indexes()

        dlog(
            "SETTINGS",
            log_message('exchanges_futures_hyperliquid_hip3_registry.refresh_impl_01', f"{success_count}", f"{len(merged_networks)}"),
        )
        return self.get_public_snapshot()

    async def _fetch_network_snapshot(
        self,
        network_key: str,
        network_spec: Dict[str, Any],
    ) -> Dict[str, Any]:
        info = self._make_empty_info(network_key)
        updated_at = _utc_now_iso()
        spot_meta = await asyncio.to_thread(info.spot_meta)
        spot_tokens = (spot_meta or {}).get("tokens") or []

        raw_dex_rows = await asyncio.to_thread(info.perp_dexs)
        dex_names: List[str] = []
        for row in raw_dex_rows or []:
            if isinstance(row, dict):
                dex_name = row.get("name")
            else:
                dex_name = row
            normalized = _normalize_dex_name(dex_name)
            if normalized:
                dex_names.append(normalized)

        dex_names = sorted({name for name in dex_names if name})
        if _normalize_network(network_key) == "testnet":
            available = set(dex_names)
            dex_names = [
                dex_name for dex_name in self.TESTNET_ALLOWED_DEXES if dex_name in available
            ]
            dlog(
                "SETTINGS",
                log_message('exchanges_futures_hyperliquid_hip3_registry.fetch_network_snapshot_02')
                + (", ".join(dex_names) if dex_names else log_message('exchanges_futures_hyperliquid_hip3_registry.fetch_network_snapshot_01')),
            )
        sections: List[Dict[str, Any]] = []
        markets_count = 0

        for dex_name in dex_names:
            meta = await asyncio.to_thread(info.meta, dex=dex_name)
            mids = await asyncio.to_thread(info.all_mids, dex=dex_name)
            collateral_token_idx = meta.get("collateralToken")
            quote_symbol = "USDC"
            try:
                token_index = int(collateral_token_idx)
                if 0 <= token_index < len(spot_tokens):
                    token_info = spot_tokens[token_index]
                    quote_symbol = _normalize_quote_symbol(
                        (token_info or {}).get("name")
                        or ((token_info or {}).get("spec") or {}).get("name")
                        or quote_symbol
                    )
            except Exception:
                quote_symbol = "USDC"
            items: List[Dict[str, Any]] = []

            for asset_info in (meta or {}).get("universe") or []:
                if not isinstance(asset_info, dict):
                    continue
                qualified_coin = _normalize_qualified_coin(asset_info.get("name"))
                base_symbol = _normalize_coin_base(qualified_coin)
                if not qualified_coin or not base_symbol:
                    continue

                mid_price = to_float(
                    (mids or {}).get(qualified_coin) or (mids or {}).get(base_symbol),
                    0.0,
                )
                step_size = clean_decimal_str(
                    f"0.{'0' * max(int(asset_info.get('szDecimals', 0)) - 1, 0)}1"
                    if int(asset_info.get("szDecimals") or 0) > 0
                    else "1",
                    "1",
                )
                items.append(
                    {
                        "dex": dex_name,
                        "dex_label": dex_name.upper(),
                        "coin": base_symbol,
                        "base_symbol": base_symbol,
                        "qualified_coin": qualified_coin,
                        "display_symbol": build_unified_symbol(base_symbol, quote_symbol, "swap"),
                        "quote_symbol": quote_symbol,
                        "collateral_token_index": collateral_token_idx,
                        "sz_decimals": int(asset_info.get("szDecimals") or 0),
                        "step_size": step_size,
                        "mid_price": mid_price,
                        "updated_at": updated_at,
                    }
                )

            items.sort(key=lambda item: str(item.get("coin") or ""))
            sections.append(
                {
                    "dex": dex_name,
                    "label": dex_name.upper(),
                    "updated_at": updated_at,
                    "count": len(items),
                    "items": items,
                }
            )
            markets_count += len(items)

        sections = self._sorted_sections(sections)
        return {
            "network": _normalize_network(network_key),
            "label": str(network_spec.get("label") or network_key),
            "updated_at": updated_at,
            "count": markets_count,
            "dexes": dex_names,
            "sections": sections,
            "stale": False,
        }


hyperliquid_hip3_registry = HyperliquidHip3Registry()
