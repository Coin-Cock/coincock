
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
import asyncio
import importlib
from uuid import uuid4
from exchanges.order_recovery import submit_with_lookup
import threading
import time
from decimal import Decimal, ROUND_HALF_UP

from exchanges.core.symbol_input import (
    HYPERLIQUID_MAINNET_DEX,
    build_exchange_symbol_input,
    normalize_hyperliquid_dex_type,
)
from exchanges.futures.hyperliquid.hip3_registry import hyperliquid_hip3_registry
from exchanges.terminal_order_reason import HYPERLIQUID_CANCEL, HYPERLIQUID_REJECT
from exchanges.utils import dlog
from .hyperliquid_account_assets import HyperliquidAccountAssetsMixin
from .hyperliquid_trailing import HyperliquidNativeTrailingMixin
from .base import BaseNativeClient, build_unified_symbol, clean_decimal_str, split_symbol, to_float
from strategies.alert_volume_utils import build_alert_volume_ohlcv_row


class HyperliquidNativeClient(HyperliquidNativeTrailingMixin, HyperliquidAccountAssetsMixin, BaseNativeClient):
    DEFAULT_SLIPPAGE = 0.05
    REST_TIMEOUT_SECONDS = 10.0
    SIGNED_ACTION_EXPIRES_AFTER_MS = 60_000
    _SHARED_INFO_BY_NETWORK = {}
    _SHARED_INFO_LOCK = threading.Lock()
    _SHARED_ORDER_SNAPSHOTS = {}
    _SHARED_ORDER_SNAPSHOTS_LOCK = threading.Lock()
    _SHARED_ORDER_SNAPSHOT_TTL_SECONDS = 0.25

    def __init__(
        self,
        wallet_address="",
        private_key="",
        market_type="swap",
        demo=False,
        default_slippage=0.05,
    ):
        super().__init__("hyperliquid", market_type=market_type)
        self.wallet_address = str(wallet_address or "").strip()
        self.private_key = str(private_key or "").strip()
        if self.private_key.lower().startswith("0x"):
            self.private_key = self.private_key[2:]
        self.demo = bool(demo)
        self.default_slippage = float(default_slippage or self.DEFAULT_SLIPPAGE)
        self._eth_account = None
        self._info = None
        self._exchange = None
        self._user_address_cache = None
        self._ensure_exchange_async_lock = asyncio.Lock()

    def _sdk(self):
        eth_account_mod = importlib.import_module("eth_account")
        exchange_mod = importlib.import_module("hyperliquid.exchange")
        info_mod = importlib.import_module("hyperliquid.info")
        constants_mod = importlib.import_module("hyperliquid.utils.constants")
        return eth_account_mod, exchange_mod.Exchange, info_mod.Info, constants_mod

    def _base_url(self):
        _, _, _, constants_mod = self._sdk()
        return constants_mod.TESTNET_API_URL if self.demo else constants_mod.MAINNET_API_URL

    def _hip3_network(self):
        return "testnet" if self.demo else "mainnet"

    def _shared_order_snapshot_key(self, user, order_id):
        return (
            f"{self._hip3_network()}|"
            f"{str(user or '').strip().lower()}|"
            f"{str(order_id or '').strip()}"
        )

    def _load_shared_order_snapshot(self, user, order_id):
        cache_key = self._shared_order_snapshot_key(user, order_id)
        now_ts = time.time()
        with self._SHARED_ORDER_SNAPSHOTS_LOCK:
            snapshot = self._SHARED_ORDER_SNAPSHOTS.get(cache_key)
            if not isinstance(snapshot, dict):
                return None
            if float(snapshot.get("expires_at") or 0.0) < now_ts:
                self._SHARED_ORDER_SNAPSHOTS.pop(cache_key, None)
                return None
            payload = snapshot.get("payload")
        if not isinstance(payload, dict):
            return None
        return dict(payload)

    def _store_shared_order_snapshot(self, user, order_id, payload):
        if not isinstance(payload, dict):
            return payload
        snapshot = dict(payload)
        cache_key = self._shared_order_snapshot_key(user, order_id)
        with self._SHARED_ORDER_SNAPSHOTS_LOCK:
            self._SHARED_ORDER_SNAPSHOTS[cache_key] = {
                "expires_at": time.time() + self._SHARED_ORDER_SNAPSHOT_TTL_SECONDS,
                "payload": snapshot,
            }
        return dict(snapshot)

    def _extract_base_coin(self, raw_coin):
        text = str(raw_coin or "").strip()
        if not text:
            return ""
        if ":" in text:
            text = text.split(":", 1)[1]
        if "/" in text:
            text = text.split("/", 1)[0]
        if "_" in text:
            text = text.split("_", 1)[0]
        return text.strip().upper()

    def _normalize_qualified_coin(self, raw_coin):
        text = str(raw_coin or "").strip()
        if not text:
            return ""
        if ":" not in text:
            return text.upper()
        dex, coin = text.split(":", 1)
        return f"{dex.strip().lower()}:{coin.strip().upper()}"

    def _hip3_network_markets(self):
        return hyperliquid_hip3_registry.list_network_markets(self._hip3_network())

    def _hip3_dexes(self):
        return hyperliquid_hip3_registry.get_network_dexes(self._hip3_network())

    def _normalize_quote_symbol(self, raw_quote):
        return str(raw_quote or "").strip().upper()

    def _spot_alias_bases(self, base_symbol):
        base = str(base_symbol or "").strip().upper()
        if not base:
            return set()

        aliases = set()
        if len(base) > 1 and base.startswith(("U", "F")):
            aliases.add(base[1:])
        if len(base) > 1 and base.endswith("0") and base[:-1].isalpha():
            aliases.add(base[:-1])
        aliases.discard(base)
        aliases.discard("")
        return aliases

    def _resolve_hip3_entry(self, symbol_input, quote_symbol=None, dex_type=None):
        return hyperliquid_hip3_registry.resolve_symbol_entry(
            symbol_input,
            self._hip3_network(),
            quote_symbol=quote_symbol,
            dex_name=dex_type,
        )

    def _register_hyperliquid_market(self, market, allow_base_alias=False):
        self._register_market(market)
        if not isinstance(market, dict):
            return
        info = market.get("info") or {}
        base = str(market.get("base") or "").strip().upper()
        quote = self._normalize_quote_symbol(market.get("quote"))
        dex = str(info.get("hip3Dex") or "").strip().lower()
        qualified_coin = self._normalize_qualified_coin(
            info.get("qualifiedCoin") or market.get("id") or ""
        )
        aliases = {
            market.get("symbol"),
            market.get("id"),
            qualified_coin,
            qualified_coin.upper() if qualified_coin else "",
            build_unified_symbol(base, quote, "swap") if base and quote else "",
            f"{base}/{quote}" if base and quote else "",
            f"{base}_{quote}" if base and quote else "",
        }
        if dex and base and quote:
            aliases.update(
                {
                    f"{dex}:{base}",
                    f"{dex}:{base}/{quote}",
                    f"{dex}:{base}_{quote}",
                    f"{dex}:{build_unified_symbol(base, quote, 'swap')}",
                    f"{dex.upper()}:{base}",
                    f"{dex.upper()}:{base}/{quote}",
                    f"{dex.upper()}:{base}_{quote}",
                    f"{dex.upper()}:{build_unified_symbol(base, quote, 'swap')}",
                }
            )
        if allow_base_alias and base:
            aliases.update(
                {
                    base,
                    build_unified_symbol(base, quote, "swap") if quote else "",
                    f"{base}/{quote}" if quote else "",
                    f"{base}_{quote}" if quote else "",
                }
            )
        for alias in aliases:
            key = str(alias or "").strip()
            if key:
                self.markets[key] = market

        if market.get("spot") and base and quote:
            for alias_base in self._spot_alias_bases(base):
                alias_keys = {
                    f"{alias_base}/{quote}",
                    f"{alias_base}_{quote}",
                    build_unified_symbol(alias_base, quote, "spot"),
                }
                for alias in alias_keys:
                    key = str(alias or "").strip()
                    if key and key not in self.markets:
                        self.markets[key] = market

    def _market_dex(self, market):
        info = (market or {}).get("info") or {}
        return str(info.get("hip3Dex") or "").strip().lower()

    def _market_coin(self, market):
        info = (market or {}).get("info") or {}
        qualified_coin = self._normalize_qualified_coin(
            info.get("qualifiedCoin") or market.get("id") or market.get("base")
        )
        return qualified_coin or str(market.get("id") or market.get("base") or "").strip()

    def _ensure_eth_account(self):
        if self._eth_account is None:
            eth_account_mod, _, _, _ = self._sdk()
            self._eth_account = eth_account_mod
        return self._eth_account

    def _derive_user_address(self):
        if self._user_address_cache:
            return self._user_address_cache
        if self.wallet_address:
            self._user_address_cache = self.wallet_address
            return self._user_address_cache
        if not self.private_key:
            return ""
        account = self._ensure_eth_account().Account.from_key(self.private_key)
        self._user_address_cache = account.address
        return self._user_address_cache

    def _runtime_symbol_for_swap(self, base, quote, dex_type=None):
        return build_exchange_symbol_input(
            "hyperliquid",
            base,
            quote,
            hyperliquid_dex_type=normalize_hyperliquid_dex_type(
                dex_type,
                default=HYPERLIQUID_MAINNET_DEX,
            ),
        )

    def _is_rate_limit_error(self, exc):
        text = str(exc or "").strip().lower()
        return "429" in text or "too many requests" in text

    def _rate_limit_reason_hint(self, label):
        label_text = str(label or "").strip()
        hint_map = {
            "queryOrderByOid": fi18n('ui.backend.text.hyperliquid_client_rate_limit_reason_hint_003'),
            "historicalOrders": fi18n('ui.backend.text.hyperliquid_client_rate_limit_reason_hint_004'),
            "frontendOpenOrders[mainnet]": fi18n('ui.backend.text.hyperliquid_client_rate_limit_reason_hint_005'),
            "frontendOpenOrders[testnet]": fi18n('ui.backend.text.hyperliquid_client_rate_limit_reason_hint_005'),
            "metaAndAssetCtxs": fi18n('ui.backend.text.hyperliquid_client_rate_limit_reason_hint_006'),
            "spotMetaAndAssetCtxs": fi18n('ui.backend.text.hyperliquid_client_rate_limit_reason_hint_007'),
            fi18n('ui.backend.text.hyperliquid_client_rate_limit_reason_hint_001'): fi18n('ui.backend.text.hyperliquid_client_rate_limit_reason_hint_008'),
            fi18n('ui.backend.text.hyperliquid_client_rate_limit_reason_hint_002'): fi18n('ui.backend.text.hyperliquid_client_rate_limit_reason_hint_009'),
        }
        return hint_map.get(label_text, fi18n('ui.backend.text.hyperliquid_client_rate_limit_reason_hint_010'))

    def _retry_sync_on_rate_limit(self, builder, label, attempts=5):
        last_error = None
        for attempt in range(attempts):
            try:
                return builder()
            except Exception as exc:
                last_error = exc
                if not self._is_rate_limit_error(exc) or attempt >= attempts - 1:
                    raise
                delay = 0.35 * (2 ** attempt)
                reason_hint = self._rate_limit_reason_hint(label)
                dlog(
                    "SYS",
                    (
                        log_message(
                            'exchanges_native_clients_hyperliquid_client.call_with_rate_limit_retry_01',
                            f"{self._hip3_network()}",
                            f"{label}",
                            f"{reason_hint}",
                            f"{delay:.2f}",
                        )
                    ),
                )
                time.sleep(delay)
        raise last_error

    async def _call_with_rate_limit_retry(self, func, *args, label="", attempts=5, **kwargs):
        last_error = None
        for attempt in range(attempts):
            try:
                return await self._call(func, *args, **kwargs)
            except Exception as exc:
                last_error = exc
                if not self._is_rate_limit_error(exc) or attempt >= attempts - 1:
                    raise
                delay = 0.35 * (2 ** attempt)
                current_label = label or getattr(func, "__name__", "call")
                reason_hint = self._rate_limit_reason_hint(current_label)
                dlog(
                    "SYS",
                    (
                        log_message(
                            'exchanges_native_clients_hyperliquid_client.call_with_rate_limit_retry_01',
                            f"{self._hip3_network()}",
                            f"{current_label}",
                            f"{reason_hint}",
                            f"{delay:.2f}",
                        )
                    ),
                )
                await asyncio.sleep(delay)
        raise last_error

    def _ensure_info(self):
        if self._info is not None:
            return self._info

        network_key = self._hip3_network()
        shared_info = self._SHARED_INFO_BY_NETWORK.get(network_key)
        if shared_info is not None:
            self._info = shared_info
            return self._info

        with self._SHARED_INFO_LOCK:
            shared_info = self._SHARED_INFO_BY_NETWORK.get(network_key)
            if shared_info is None:
                _, _, info_cls, _ = self._sdk()

                def _builder():
                    # The official SDK sends several /info requests during initialization.
                    # Share network resources and retry rate limits to prevent intermittent testnet 429 failures.
                    return info_cls(
                        self._base_url(),
                        True,
                        meta={"universe": []},
                        spot_meta={"universe": [], "tokens": []},
                        perp_dexs=self._hip3_dexes(),
                        timeout=self.REST_TIMEOUT_SECONDS,
                    )

                shared_info = self._retry_sync_on_rate_limit(_builder, fi18n('ui.backend.text.hyperliquid_client_rate_limit_reason_hint_002'))
                self._SHARED_INFO_BY_NETWORK[network_key] = shared_info
            self._info = shared_info
        return self._info

    async def _ensure_info_async(self):
        return await self._call(self._ensure_info)

    def _empty_exchange_bootstrap_payloads(self):
        return {
            "meta": {"universe": []},
            "spot_meta": {"universe": [], "tokens": []},
            "perp_dexs": self._hip3_dexes(),
        }

    def _sync_swap_info_mappings(self, meta):
        info = self._info
        if info is None or not isinstance(meta, dict):
            return
        universe = meta.get("universe") or []
        for asset, item in enumerate(universe):
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            if not name:
                continue
            info.coin_to_asset[name] = asset
            info.name_to_coin[name] = name
            info.asset_to_sz_decimals[asset] = int(item.get("szDecimals") or 0)

    def _sync_spot_info_mappings(self, meta):
        info = self._info
        if info is None or not isinstance(meta, dict):
            return

        universe = meta.get("universe") or []
        tokens = meta.get("tokens") or []
        for item in universe:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            if not name:
                continue

            asset = int(item.get("index") or 0) + 10_000
            info.coin_to_asset[name] = asset
            info.name_to_coin[name] = name

            token_ids = item.get("tokens") or []
            if len(token_ids) < 2:
                continue
            try:
                base_index = int(token_ids[0])
                quote_index = int(token_ids[1])
            except Exception:
                continue
            if base_index < 0 or quote_index < 0:
                continue
            if base_index >= len(tokens) or quote_index >= len(tokens):
                continue

            base_info = tokens[base_index]
            quote_info = tokens[quote_index]
            if not isinstance(base_info, dict) or not isinstance(quote_info, dict):
                continue

            base_spec = base_info.get("spec") or base_info
            quote_spec = quote_info.get("spec") or quote_info
            if not isinstance(base_spec, dict) or not isinstance(quote_spec, dict):
                continue

            base = str(base_spec.get("name") or "").strip()
            quote = str(quote_spec.get("name") or "").strip()
            if base and quote:
                info.name_to_coin[f"{base}/{quote}"] = name
            info.asset_to_sz_decimals[asset] = int(base_spec.get("szDecimals") or 0)

    def _ensure_exchange(self):
        if self._exchange is None:
            if not self.private_key:
                raise Exception(fi18n('ui.backend.text.hyperliquid_client_ensure_exchange_001'))
            eth_account_mod, exchange_cls, _, _ = self._sdk()
            account = eth_account_mod.Account.from_key(self.private_key)
            bootstrap = self._empty_exchange_bootstrap_payloads()

            def _builder():
                return exchange_cls(
                    account,
                    self._base_url(),
                    meta=bootstrap["meta"],
                    spot_meta=bootstrap["spot_meta"],
                    perp_dexs=bootstrap["perp_dexs"],
                    account_address=self._derive_user_address() or None,
                    timeout=self.REST_TIMEOUT_SECONDS,
                )

            self._exchange = self._retry_sync_on_rate_limit(_builder, fi18n('ui.backend.text.hyperliquid_client_rate_limit_reason_hint_001'))
        # Reuse the sanitized Info instance so Exchange does not parse malformed spotMeta again.
        safe_info = self._ensure_info()
        if getattr(self._exchange, "info", None) is not safe_info:
            self._exchange.info = safe_info
        return self._exchange

    async def _ensure_exchange_async(self):
        async with self._ensure_exchange_async_lock:
            return await self._call(self._ensure_exchange)

    async def close(self):
        self._exchange = None
        self._info = None
        self._eth_account = None

    def _step_from_decimals(self, decimals):
        digits = int(decimals or 0)
        if digits <= 0:
            return "1"
        return "0." + ("0" * (digits - 1)) + "1"

    def _step_decimals(self, step):
        raw = clean_decimal_str(step, "0")
        if "." not in raw:
            return 0
        return len(raw.split(".", 1)[1])

    def _normalize_hyperliquid_tif(self, raw_tif, *, post_only=False, default_tif="Gtc"):
        if post_only:
            return "Alo"
        text = str(raw_tif or "").strip().upper()
        if text in {"ALO", "PO", "POST_ONLY", "POSTONLY", "GTX", "POST-ONLY"}:
            return "Alo"
        if text == "IOC":
            return "Ioc"
        if text == "GTC":
            return "Gtc"
        if text == "FOK":
            return "Fok"
        return str(default_tif or "Gtc")

    def _calculate_price_precision(self, price, amount_precision, max_decimals):
        try:
            price_val = float(price or 0)
        except Exception:
            return 0
        if price_val == 0:
            return max(0, min(int(max_decimals) - int(amount_precision), 5))
        price_text = format(Decimal(str(price_val)).normalize(), "f")
        if price_val > 0 and price_val < 1:
            decimal_part = price_text.split(".", 1)[1] if "." in price_text else ""
            leading_zeros = 0
            while leading_zeros < len(decimal_part) and decimal_part[leading_zeros] == "0":
                leading_zeros += 1
            return max(0, min(int(max_decimals) - int(amount_precision), leading_zeros + 5))
        integer_part = price_text.split(".", 1)[0]
        significant_digits = max(5, len(integer_part))
        return max(0, min(int(max_decimals) - int(amount_precision), significant_digits - len(integer_part)))

    def _round_amount(self, symbol, amount):
        market = self.market(symbol)
        digits = self._step_decimals(market.get("precision", {}).get("amount"))
        return round(float(amount), digits)

    def _round_price(self, symbol, price):
        market = self.market(symbol)
        digits = self._step_decimals(market.get("precision", {}).get("amount"))
        max_decimals = 8 if market.get("spot") else 6
        price_val = float(price)
        if price_val > 100000:
            return float(round(price_val))
        rounded = float(f"{price_val:.5g}")
        return round(rounded, max(0, max_decimals - digits))

    def _native_symbol(self, symbol):
        raw = str(symbol or "").strip()
        market = self.markets.get(raw) or self.markets.get(raw.upper())
        if market:
            return market["id"]
        base, quote = split_symbol(symbol)
        dex_type = ""
        if ":" in raw:
            dex_type = raw.split(":", 1)[0]
        hip3_entry = self._resolve_hip3_entry(raw, quote_symbol=quote, dex_type=dex_type)
        if hip3_entry:
            return str(hip3_entry.get("qualified_coin") or hip3_entry.get("coin") or raw)
        if self.market_type == "spot":
            if base and quote:
                return f"{base}/{quote}"
            return raw
        if base:
            return base
        if ":" in raw:
            return self._normalize_qualified_coin(raw)
        return raw.split("/", 1)[0].split("_", 1)[0].upper()

    def _find_market_by_coin(self, coin):
        coin_text = self._normalize_qualified_coin(coin)
        if not coin_text:
            return None
        base_text = self._extract_base_coin(coin_text)
        hip3_entry = self._resolve_hip3_entry(coin_text)
        hip3_quote = self._normalize_quote_symbol((hip3_entry or {}).get("quote_symbol"))
        direct_candidates = [
            coin_text,
            coin_text.upper(),
            build_unified_symbol(base_text, hip3_quote, "swap") if hip3_quote else "",
            f"{base_text}/{hip3_quote}" if hip3_quote else "",
            f"{base_text}_{hip3_quote}" if hip3_quote else "",
            base_text,
        ]
        for candidate in direct_candidates:
            key = str(candidate or "").strip()
            if not key:
                continue
            market = self.markets.get(key)
            if market:
                return market

        matches = []
        seen = set()
        expect_exact_coin = ":" in coin_text
        for market in self.markets.values():
            ident = id(market)
            if ident in seen:
                continue
            seen.add(ident)
            market_id = str(market.get("id") or "").strip()
            market_base = str(market.get("base") or "").strip().upper()
            market_coin = self._market_coin(market)
            if expect_exact_coin:
                if market_id == coin_text or market_coin == coin_text:
                    matches.append(market)
            elif market_base == base_text:
                matches.append(market)

        if len(matches) == 1:
            return matches[0]
        return None

    def _open_order_market_for_coin(self, coin):
        coin_text = self._normalize_qualified_coin(coin)
        if not coin_text:
            return None
        market = self._find_market_by_coin(coin_text)
        if not market:
            return None

        is_spot_client = str(self.market_type or "").strip().lower() == "spot"
        is_spot_market = bool(market.get("spot"))
        if is_spot_client:
            market_id = self._normalize_qualified_coin(market.get("id"))
            market_coin = self._normalize_qualified_coin(self._market_coin(market))
            if not is_spot_market or coin_text not in {market_id, market_coin}:
                return None
        elif is_spot_market or coin_text.startswith("@"):
            return None
        return market

    def _spot_market_payload(self, meta, ctxs):
        first = meta or {}
        universe = first.get("universe") or []
        tokens = first.get("tokens") or []
        second = ctxs or []
        for item in universe:
            index = int(item.get("index") or 0)
            extra = second[index] if index < len(second) else {}
            token_ids = item.get("tokens") or []
            if len(token_ids) < 2:
                continue
            try:
                base_index = int(token_ids[0])
                quote_index = int(token_ids[1])
            except Exception:
                continue
            if base_index < 0 or quote_index < 0:
                continue
            if base_index >= len(tokens) or quote_index >= len(tokens):
                continue
            base_info = tokens[base_index]
            quote_info = tokens[quote_index]
            base = str((base_info.get("spec") or base_info).get("name") or "").strip().upper()
            quote = str((quote_info.get("spec") or quote_info).get("name") or "").strip().upper()
            if not base or not quote:
                continue
            amount_decimals = int((base_info.get("spec") or base_info).get("szDecimals") or 0)
            price_precision = self._calculate_price_precision(extra.get("midPx") or extra.get("markPx") or 0, amount_decimals, 8)
            yield {
                "id": str(item.get("name") or f"{base}/{quote}"),
                "symbol": build_unified_symbol(base, quote, "spot"),
                "base": base,
                "quote": quote,
                "linear": False,
                "spot": True,
                "contractSize": 1.0,
                "precision": {
                    "amount": self._step_from_decimals(amount_decimals),
                    "price": self._step_from_decimals(price_precision),
                },
                "limits": {"amount": {"min": None}, "cost": {"min": 10.0}},
                "info": dict(extra or {}, **(item or {})),
            }

    def _swap_market_payload(self, meta, ctxs):
        universe = (meta or {}).get("universe") or []
        for index, item in enumerate(universe):
            extra = ctxs[index] if index < len(ctxs) else {}
            base = str(item.get("name") or "").strip().upper()
            if not base:
                continue
            amount_decimals = int(item.get("szDecimals") or 0)
            price_precision = self._calculate_price_precision(extra.get("markPx") or extra.get("midPx") or 0, amount_decimals, 6)
            merged = dict(item or {})
            merged.update(extra or {})
            merged["runtimeSymbol"] = self._runtime_symbol_for_swap(base, "USDC")
            yield {
                "id": base,
                "symbol": build_unified_symbol(base, "USDC", "swap"),
                "base": base,
                "quote": "USDC",
                "linear": True,
                "spot": False,
                "contractSize": 1.0,
                "precision": {
                    "amount": self._step_from_decimals(amount_decimals),
                    "price": self._step_from_decimals(price_precision),
                },
                "limits": {"amount": {"min": None}, "cost": {"min": 10.0}},
                "info": merged,
            }

    def _hip3_market_payload(self, entry):
        entry = entry or {}
        qualified_coin = self._normalize_qualified_coin(
            entry.get("qualified_coin") or entry.get("coin")
        )
        base = self._extract_base_coin(entry.get("base_symbol") or qualified_coin)
        quote = self._normalize_quote_symbol(entry.get("quote_symbol"))
        if not qualified_coin or not base or not quote:
            return None
        amount_decimals = int(entry.get("sz_decimals") or 0)
        mid_price = to_float(entry.get("mid_price"), 0.0)
        price_precision = self._calculate_price_precision(mid_price, amount_decimals, 6)
        info = {
            "hip3Dex": str(entry.get("dex") or "").strip().lower(),
            "hip3Network": self._hip3_network(),
            "qualifiedCoin": qualified_coin,
            "midPx": mid_price,
            "name": qualified_coin,
            "szDecimals": amount_decimals,
            "quoteSymbol": quote,
            "runtimeSymbol": self._runtime_symbol_for_swap(
                base,
                quote,
                dex_type=str(entry.get("dex") or "").strip().lower(),
            ),
        }
        return {
            "id": qualified_coin,
            "symbol": build_unified_symbol(base, quote, "swap"),
            "base": base,
            "quote": quote,
            "linear": True,
            "spot": False,
            "contractSize": 1.0,
            "precision": {
                "amount": self._step_from_decimals(amount_decimals),
                "price": self._step_from_decimals(price_precision),
            },
            "limits": {"amount": {"min": None}, "cost": {"min": 10.0}},
            "info": info,
        }

    async def load_markets(self):
        if self._markets_loaded:
            return self.markets
        info = await self._ensure_info_async()
        self.markets = {}
        if self.market_type == "spot":
            response = await self._call_with_rate_limit_retry(info.spot_meta_and_asset_ctxs, label="spotMetaAndAssetCtxs")
            meta = response[0] if isinstance(response, list) and response else {}
            ctxs = response[1] if isinstance(response, list) and len(response) > 1 else []
            self._sync_spot_info_mappings(meta)
            for market in self._spot_market_payload(meta, ctxs):
                self._register_hyperliquid_market(market)
        else:
            response = await self._call_with_rate_limit_retry(info.meta_and_asset_ctxs, label="metaAndAssetCtxs")
            meta = response[0] if isinstance(response, list) and response else {}
            ctxs = response[1] if isinstance(response, list) and len(response) > 1 else []
            self._sync_swap_info_mappings(meta)
            existing_bases = set()
            for market in self._swap_market_payload(meta, ctxs):
                self._register_hyperliquid_market(market)
                base_name = str(market.get("base") or "").strip().upper()
                if base_name:
                    existing_bases.add(base_name)
            hip3_entries = self._hip3_network_markets()
            hip3_base_counts = {}
            for item in hip3_entries:
                base_name = self._extract_base_coin(item.get("base_symbol") or item.get("coin") or item.get("qualified_coin"))
                if base_name:
                    hip3_base_counts[base_name] = hip3_base_counts.get(base_name, 0) + 1
            for entry in hip3_entries:
                market = self._hip3_market_payload(entry)
                if market:
                    base_name = str(market.get("base") or "").strip().upper()
                    self._register_hyperliquid_market(market, allow_base_alias=bool(base_name) and hip3_base_counts.get(base_name, 0) == 1 and base_name not in existing_bases)
        self._markets_loaded = True
        return self.markets

    def _parse_create_or_edit_response(self, response, symbol, amount=None, price=None, reduce_only=False, time_in_force=None):
        from strategies.order_submission import record_order_response
        record_order_response(response)
        if not isinstance(response, dict):
            raise Exception(fi18n('ui.backend.text.hyperliquid_client_parse_create_or_edit_response_001', {'p0': str(response)}))
        if str(response.get("status")) != "ok":
            raise Exception(str(response.get("response") or response))
        statuses = (((response.get("response") or {}).get("data") or {}).get("statuses") or [])
        if not statuses:
            raise Exception(fi18n('ui.backend.text.hyperliquid_client_parse_create_or_edit_response_002', {'p0': str(response)}))
        first = statuses[0] or {}
        if "error" in first:
            raise Exception(str(first.get("error")))
        if "resting" in first:
            resting = first.get("resting") or {}
            normalized_tif = self._normalize_order_tif(time_in_force)
            return {
                "id": str(resting.get("oid") or ""),
                "symbol": symbol,
                "status": "open",
                "timeInForce": normalized_tif,
                "time_in_force": normalized_tif,
                "postOnly": normalized_tif == "PO",
                "price": to_float(price, 0.0),
                "average": None,
                "amount": to_float(amount, 0.0),
                "filled": 0.0,
                "remaining": to_float(amount, 0.0),
                "reduceOnly": bool(reduce_only),
                "info": response,
            }
        if "filled" in first:
            filled = first.get("filled") or {}
            total_sz = to_float(filled.get("totalSz"), 0.0)
            avg_px = to_float(filled.get("avgPx"), 0.0)
            order_amount = to_float(amount, 0.0)
            normalized_tif = self._normalize_order_tif(time_in_force)
            return {
                "id": str(filled.get("oid") or ""),
                "symbol": symbol,
                "status": "closed",
                "timeInForce": normalized_tif,
                "time_in_force": normalized_tif,
                "postOnly": normalized_tif == "PO",
                "price": to_float(price, 0.0),
                "average": avg_px if avg_px > 0 else None,
                "amount": order_amount,
                "filled": total_sz,
                "remaining": max(order_amount - total_sz, 0.0) if order_amount > 0 else 0.0,
                "reduceOnly": bool(reduce_only),
                "info": response,
            }
        raise Exception(fi18n('ui.backend.text.hyperliquid_client_parse_create_or_edit_response_003', {'p0': str(response)}))

    def _parse_cancel_response(self, response):
        if not isinstance(response, dict):
            raise Exception(fi18n('ui.backend.text.hyperliquid_client_parse_cancel_response_001', {'p0': str(response)}))
        if str(response.get("status")) != "ok":
            raise Exception(str(response.get("response") or response))

        response_obj = response.get("response") or {}
        response_type = str(response_obj.get("type") or "").strip().lower()
        if response_type and response_type != "cancel":
            raise Exception(fi18n('ui.backend.text.hyperliquid_client_parse_cancel_response_002', {'p0': str(response)}))

        statuses = (((response_obj.get("data") or {}).get("statuses")) or [])
        if not statuses:
            raise Exception(fi18n('ui.backend.text.hyperliquid_client_parse_cancel_response_003', {'p0': str(response)}))

        first = statuses[0]
        if isinstance(first, dict) and "error" in first:
            raise Exception(str(first.get("error")))
        if str(first).strip().lower() == "success":
            return response

        raise Exception(fi18n('ui.backend.text.hyperliquid_client_parse_cancel_response_004', {'p0': str(response)}))

    def _parse_update_leverage_response(self, response):
        if not isinstance(response, dict):
            raise Exception(fi18n('ui.backend.text.hyperliquid_client_parse_update_leverage_response_001', {'p0': str(response)}))
        if str(response.get("status")) != "ok":
            raise Exception(str(response.get("response") or response))
        response_obj = response.get("response") or {}
        if isinstance(response_obj, dict) and "error" in response_obj:
            raise Exception(str(response_obj.get("error")))
        return response

    def _parse_order_status(self, status):
        value = str(status or "").strip().lower()
        if value in HYPERLIQUID_CANCEL:
            return "canceled"
        if value in HYPERLIQUID_REJECT:
            return "rejected"
        mapping = {
            "triggered": "open",
            "filled": "closed",
            "open": "open",
            "rejected": "rejected",
        }
        return mapping.get(value, value or "unknown")

    def _normalize_order_tif(self, raw_value):
        tif = str(raw_value or "").strip().upper()
        if tif in {"IOC", "FOK", "GTC"}:
            return tif
        if tif in {"ALO", "POST_ONLY", "POSTONLY", "PO", "GTX"}:
            return "PO"
        return tif or None

    def _extract_order_wire_tif(self, order):
        if not isinstance(order, dict):
            return None
        if bool(order.get("postOnly")):
            return "Alo"
        info = order.get("info") if isinstance(order.get("info"), dict) else {}
        candidates = [
            order.get("timeInForce"),
            order.get("time_in_force"),
            info.get("tif"),
            info.get("timeInForce"),
        ]
        for value in candidates:
            normalized = self._normalize_order_tif(value)
            if normalized == "PO":
                return "Alo"
            if normalized == "IOC":
                return "Ioc"
            if normalized == "FOK":
                return "Fok"
            if normalized == "GTC":
                return "Gtc"
        return None

    def _parse_order_type(self, raw_type):
        mapping = {
            "stop limit": "limit",
            "stop market": "market",
        }
        return mapping.get(str(raw_type or "").strip().lower(), str(raw_type or "").strip().lower() or None)

    def _parse_order(self, payload, symbol=None):
        payload = payload or {}
        entry = payload.get("order") or payload.get("resting") or payload.get("filled") or payload
        coin = self._normalize_qualified_coin(entry.get("coin"))
        market = None
        if symbol:
            try:
                market = self.market(symbol)
            except Exception:
                market = None
        if market is None:
            market = self._find_market_by_coin(coin)
        if market is None and symbol:
            market = {"symbol": symbol, "id": self._native_symbol(symbol)}
        if market is None:
            entry_hint = self._resolve_hip3_entry(coin)
            base_coin = self._extract_base_coin(coin)
            quote_hint = self._normalize_quote_symbol((entry_hint or {}).get("quote_symbol")) or "USDC"
            symbol_text = build_unified_symbol(base_coin, quote_hint, "swap")
            market = {"symbol": symbol_text, "id": coin or base_coin, "base": base_coin}

        status = payload.get("status") or payload.get("ccxtStatus")
        if status is None and "resting" in payload:
            status = "open"
        elif status is None and "filled" in payload:
            status = "filled"

        parsed_status = self._parse_order_status(status)
        time_in_force = self._normalize_order_tif(entry.get("tif") or payload.get("timeInForce"))
        cancel_reason = None
        if str(status or "").strip().lower() == "ioccancelrejected":
            cancel_reason = "IOC"
        elif parsed_status == "canceled" and time_in_force in {"IOC", "FOK"}:
            cancel_reason = time_in_force

        side = entry.get("side")
        if side is not None:
            side = "sell" if side == "A" else "buy"

        total_amount = to_float(entry.get("origSz") or entry.get("totalSz") or entry.get("sz"), 0.0)
        remaining = to_float(entry.get("sz"), None)
        original = to_float(entry.get("origSz"), None)
        filled = max(original - remaining, 0.0) if original is not None and remaining is not None else to_float(entry.get("totalSz"), 0.0)
        average = to_float(entry.get("avgPx"), 0.0)
        price = to_float(entry.get("limitPx"), 0.0)
        timestamp = int(to_float(entry.get("timestamp"), 0.0)) or None

        return {
            "id": str(entry.get("oid") or ""),
            "clientOrderId": entry.get("cloid"),
            "timestamp": timestamp,
            "symbol": market.get("symbol"),
            "type": self._parse_order_type(entry.get("orderType")),
            "timeInForce": time_in_force,
            "time_in_force": time_in_force,
            "postOnly": None,
            "reduceOnly": bool(entry.get("reduceOnly")),
            "side": side,
            "price": price,
            "average": average if average > 0 else None,
            "amount": total_amount,
            "filled": filled,
            "fill_quantity_confirmed": original is not None and remaining is not None and 0 <= remaining <= original,
            "remaining": remaining if original is not None else max(total_amount - filled, 0.0),
            "status": parsed_status,
            "raw_status": cancel_reason or str(status or "").strip().upper(),
            "exchange_status": str(status or "").strip().upper(),
            "cancel_reason": cancel_reason,
            "triggerPrice": to_float(entry.get("triggerPx"), 0.0) if entry.get("isTrigger") else None,
            "info": payload,
        }

    async def fetch_ticker(self, symbol):
        await self.load_markets()
        market = self.market(symbol)
        info = await self._ensure_info_async()
        if self.market_type == "spot":
            response = await self._call(info.spot_meta_and_asset_ctxs)
            meta = response[0] if isinstance(response, list) and len(response) > 0 else {}
            ctxs = response[1] if isinstance(response, list) and len(response) > 1 else []
            universe = (meta or {}).get("universe") or []
            target = {}
            for item in universe:
                if str(item.get("name") or "") == str(market.get("id") or ""):
                    index = int(item.get("index") or 0)
                    target = ctxs[index] if index < len(ctxs) else {}
                    break
            last = to_float(target.get("midPx"), 0.0)
            return {"symbol": market["symbol"], "last": last, "bid": last, "ask": last, "info": target}

        dex = self._market_dex(market)
        mids = await self._call(info.all_mids, dex)
        price = to_float(
            (mids or {}).get(self._market_coin(market)) or (mids or {}).get(market["base"]),
            0.0,
        )
        return {"symbol": market["symbol"], "last": price, "bid": price, "ask": price, "info": {"midPx": price}}

    async def fetch_price_types(self, symbol):
        await self.load_markets()
        market = self.market(symbol)
        info = await self._ensure_info_async()

        async def _add_bbo_prices(prices):
            try:
                order_book = await self.fetch_order_book(symbol, limit=1)
                bids = order_book.get("bids") or []
                asks = order_book.get("asks") or []
                prices["BEST_BID"] = to_float(bids[0][0], 0.0) if bids else 0.0
                prices["BEST_ASK"] = to_float(asks[0][0], 0.0) if asks else 0.0
            except Exception:
                pass
            return prices

        if self.market_type == "spot":
            response = await self._call(info.spot_meta_and_asset_ctxs)
            meta = response[0] if isinstance(response, list) and len(response) > 0 else {}
            ctxs = response[1] if isinstance(response, list) and len(response) > 1 else []
            universe = (meta or {}).get("universe") or []
            target = {}
            for item in universe:
                if str(item.get("name") or "") == str(market.get("id") or ""):
                    index = int(item.get("index") or 0)
                    target = ctxs[index] if index < len(ctxs) else {}
                    break
            prices = {
                "MARK": to_float(target.get("markPx"), 0.0),
                "MID": to_float(target.get("midPx"), 0.0),
            }
            prices = await _add_bbo_prices(prices)
            return {key: value for key, value in prices.items() if value > 0}

        if self._market_dex(market):
            response = await self._call(info.post, '/info', {
                'type': 'metaAndAssetCtxs', 'dex': self._market_dex(market),
            })
            meta, contexts = response
            target = next((
                contexts[index] for index, item in enumerate(meta.get('universe') or [])
                if self._normalize_qualified_coin(item.get('name')) == self._market_coin(market)
            ), {})
            prices = {
                'MARK': to_float(target.get('markPx'), 0.0),
                'MID': to_float(target.get('midPx'), 0.0),
                'ORACLE': to_float(target.get('oraclePx'), 0.0),
            }
            prices = await _add_bbo_prices(prices)
            return {key: value for key, value in prices.items() if value > 0}

        response = await self._call(info.meta_and_asset_ctxs)
        meta = response[0] if isinstance(response, list) and len(response) > 0 else {}
        ctxs = response[1] if isinstance(response, list) and len(response) > 1 else []
        universe = (meta or {}).get("universe") or []
        target = {}
        for index, item in enumerate(universe):
            if str(item.get("name") or "").upper() == str(market["base"]).upper():
                target = ctxs[index] if index < len(ctxs) else {}
                break
        prices = {
            "MARK": to_float(target.get("markPx"), 0.0),
            "MID": to_float(target.get("midPx"), 0.0),
            "ORACLE": to_float(target.get("oraclePx"), 0.0),
        }
        prices = await _add_bbo_prices(prices)
        return {key: value for key, value in prices.items() if value > 0}

    async def fetch_order_book(self, symbol, limit=5, params=None):
        await self.load_markets()
        market = self.market(symbol)
        info = await self._ensure_info_async()
        name = self._market_coin(market) if market.get("linear") else market["id"]
        response = await self._call(info.l2_snapshot, name)
        levels = response.get("levels") or []
        bids_raw = levels[0] if len(levels) > 0 else []
        asks_raw = levels[1] if len(levels) > 1 else []
        if limit:
            bids_raw = bids_raw[:limit]
            asks_raw = asks_raw[:limit]
        return {
            "symbol": market["symbol"],
            "bids": [[to_float(item.get("px")), to_float(item.get("sz"))] for item in bids_raw],
            "asks": [[to_float(item.get("px")), to_float(item.get("sz"))] for item in asks_raw],
            "timestamp": int(to_float(response.get("time"), 0.0)) or None,
            "info": response,
        }

    async def fetch_funding_rate(self, symbol):
        await self.load_markets()
        market = self.market(symbol)
        if self.market_type == "spot" or self._market_dex(market):
            return {"symbol": market["symbol"], "fundingRate": None, "info": {}}
        info = await self._ensure_info_async()
        response = await self._call(info.meta_and_asset_ctxs)
        meta = response[0] if isinstance(response, list) and len(response) > 0 else {}
        ctxs = response[1] if isinstance(response, list) and len(response) > 1 else []
        universe = (meta or {}).get("universe") or []
        target = {}
        for index, item in enumerate(universe):
            if str(item.get("name") or "").upper() == str(market["base"]).upper():
                target = ctxs[index] if index < len(ctxs) else {}
                break
        return {"symbol": market["symbol"], "fundingRate": to_float(target.get("funding"), None), "info": target}

    async def fetch_open_interest(self, symbol):
        await self.load_markets()
        market = self.market(symbol)
        if self.market_type == "spot":
            return {"symbol": market["symbol"], "openInterestAmount": 0.0, "openInterestValue": 0.0, "info": {}}
        if self._market_dex(market):
            return {"symbol": market["symbol"], "openInterestAmount": 0.0, "openInterestValue": 0.0, "info": {}}
        info = await self._ensure_info_async()
        response = await self._call(info.meta_and_asset_ctxs)
        meta = response[0] if isinstance(response, list) and len(response) > 0 else {}
        ctxs = response[1] if isinstance(response, list) and len(response) > 1 else []
        universe = (meta or {}).get("universe") or []
        target = {}
        for index, item in enumerate(universe):
            if str(item.get("name") or "").upper() == str(market["base"]).upper():
                target = ctxs[index] if index < len(ctxs) else {}
                break
        open_interest = to_float(target.get("openInterest"), 0.0)
        return {
            "symbol": market["symbol"],
            "openInterestAmount": open_interest,
            "openInterestValue": open_interest,
            "info": target,
        }

    def _interval_ms(self, timeframe):
        mapping = {
            "1m": 60_000,
            "3m": 180_000,
            "5m": 300_000,
            "15m": 900_000,
            "30m": 1_800_000,
            "1h": 3_600_000,
            "2h": 7_200_000,
            "4h": 14_400_000,
            "6h": 21_600_000,
            "12h": 43_200_000,
            "1d": 86_400_000,
            "1w": 604_800_000,
        }
        return mapping.get(str(timeframe or "").strip(), 60_000)

    async def fetch_ohlcv(self, symbol, timeframe="1m", limit=100):
        await self.load_markets()
        market = self.market(symbol)
        info = await self._ensure_info_async()
        end_time = int(time.time() * 1000)
        start_time = end_time - max(int(limit or 100), 1) * self._interval_ms(timeframe)
        name = self._market_coin(market) if market.get("linear") else market["id"]
        rows = await self._call(info.candles_snapshot, name, timeframe, start_time, end_time)
        parsed = []
        for row in rows or []:
            parsed.append(
                build_alert_volume_ohlcv_row(
                    "hyperliquid",
                    "SPOT" if self.market_type == "spot" else "FUTURES",
                    row.get("t"),
                    row.get("o"),
                    row.get("h"),
                    row.get("l"),
                    row.get("c"),
                    base_volume=row.get("v"),
                )
            )
        parsed.sort(key=lambda item: item[0])
        if limit:
            return parsed[-int(limit):]
        return parsed

    async def fetch_positions(self, symbols=None, params=None):
        if self.market_type == "spot":
            return []
        await self.load_markets()
        info = await self._ensure_info_async()
        requested_dexes = set()
        for symbol in symbols or []:
            try:
                market = self.market(symbol)
            except Exception:
                continue
            requested_dexes.add(self._market_dex(market))
        if not requested_dexes:
            requested_dexes = {""}
            requested_dexes.update(self._hip3_dexes())

        result = []
        symbol_set = set(symbols or [])
        requested_bases = {self._extract_base_coin(item) for item in symbol_set if item}
        for dex in sorted(requested_dexes):
            response = await self._call(info.user_state, self._derive_user_address(), dex)
            if not isinstance(response, dict):
                continue
            rows = response.get("assetPositions") or []
            if not isinstance(rows, list):
                continue
            for item in rows:
                if not isinstance(item, dict):
                    continue
                position = item.get("position") or {}
                if not isinstance(position, dict):
                    continue
                coin = self._normalize_qualified_coin(position.get("coin"))
                if not coin:
                    continue
                market = self._find_market_by_coin(coin)
                if not market:
                    continue
                market_base = self._extract_base_coin(market.get("base"))
                if (
                    symbol_set
                    and market["symbol"] not in symbol_set
                    and coin not in symbol_set
                    and market_base not in requested_bases
                ):
                    continue
                size = to_float(position.get("szi"), 0.0)
                if size == 0:
                    continue
                result.append(
                    {
                        "symbol": market["symbol"],
                        "contracts": abs(size),
                        "side": "short" if size < 0 else "long",
                        "entryPrice": to_float(position.get("entryPx"), 0.0),
                        "info": position,
                    }
                )
        return result

    async def fetch_balance(self):
        info = await self._ensure_info_async()
        user = self._derive_user_address()
        if self.market_type == "spot":
            response = await self._call(info.spot_user_state, user)
            rows = response.get("balances") or []
            balance = {"total": {}, "free": {}, "used": {}, "info": response}
            for row in rows:
                asset = str(row.get("coin") or "").strip().upper()
                if not asset:
                    continue
                total = to_float(row.get("total"), 0.0)
                used = to_float(row.get("hold"), 0.0)
                free = max(total - used, 0.0)
                balance[asset] = {"free": free, "used": used, "total": total}
                balance["total"][asset] = total
                balance["free"][asset] = free
                balance["used"][asset] = used
            return balance

        response = await self._call(info.user_state, user)
        summary = response.get("marginSummary") or {}
        total = to_float(summary.get("accountValue"), 0.0)
        free = to_float(response.get("withdrawable"), 0.0)
        used = max(total - free, 0.0)
        return {
            "total": {"USDC": total},
            "free": {"USDC": free},
            "used": {"USDC": used},
            "USDC": {"free": free, "used": used, "total": total},
            "info": response,
        }

    async def set_leverage(self, symbol, leverage):
        if self.market_type == "spot":
            raise Exception(fi18n('ui.backend.text.hyperliquid_client_set_leverage_001'))

        await self.load_markets()
        leverage_value, _ = self._normalize_positive_integer_text(leverage, field_name=fi18n('ui.backend.text.binance_client_set_leverage_002'))
        exchange = await self._ensure_exchange_async()
        response = await self._call_with_rate_limit_retry(
            exchange.update_leverage,
            leverage_value,
            self._native_symbol(symbol),
            True,
            label="updateLeverage",
        )
        return self._parse_update_leverage_response(response)

    async def create_order(self, symbol, type, side, amount, price=None, params=None):
        params = dict(params or {})
        await self.load_markets()
        market = self.market(symbol)
        exchange = await self._ensure_exchange_async()
        side_lower = str(side or "").strip().lower()
        is_buy = side_lower == "buy"
        type_lower = str(type or "").strip().lower()
        reduce_only = bool(params.get("reduceOnly"))

        if any(key in params for key in ("trailingPercent", "trailingAmount", "callbackRate", "callbackDistance")):
            raise ValueError("USE_NATIVE_TRAILING_ORDER_ACTION")

        post_only = bool(params.get("postOnly"))
        default_tif = "Ioc" if type_lower == "market" else "Gtc"
        time_in_force = self._normalize_hyperliquid_tif(
            params.get("timeInForce") or params.get("time_in_force"),
            post_only=post_only,
            default_tif=default_tif,
        )

        trigger_price = params.get("triggerPrice") or params.get("stopPrice")
        stop_loss_price = params.get("stopLossPrice", trigger_price)
        take_profit_price = params.get("takeProfitPrice")
        is_trigger = stop_loss_price is not None or take_profit_price is not None

        if type_lower == "market":
            ref_price = price
            if ref_price is None:
                ticker = await self.fetch_ticker(symbol)
                ref_price = ticker.get("last") or ticker.get("bid") or ticker.get("ask") or 0.0
            ref_price = to_float(ref_price, 0.0)
            if ref_price <= 0:
                raise Exception(fi18n('ui.backend.text.hyperliquid_client_create_order_001'))
            slippage = to_float(params.get("slippage"), self.default_slippage)
            limit_px = await self._call(exchange._slippage_price, self._native_symbol(symbol), is_buy, slippage, ref_price)
        else:
            if price is None:
                raise Exception(fi18n('ui.backend.text.hyperliquid_client_create_order_002'))
            limit_px = self._round_price(symbol, price)

        size = self._round_amount(symbol, amount)
        if size <= 0:
            raise Exception(fi18n('ui.backend.text.hyperliquid_client_create_order_003'))

        if is_trigger:
            is_tp = take_profit_price is not None
            trigger_px = take_profit_price if is_tp else stop_loss_price
            order_type = {
                "trigger": {
                    "isMarket": type_lower == "market",
                    "triggerPx": self._round_price(symbol, trigger_px),
                    "tpsl": "tp" if is_tp else "sl",
                }
            }
        else:
            order_type = {"limit": {"tif": time_in_force}}

        client_id = "0x" + uuid4().hex
        cloid = importlib.import_module("hyperliquid.utils.types").Cloid.from_str(client_id)

        async def lookup():
            info = await self._ensure_info_async()
            user = self._derive_user_address()
            result = await self._call(info.query_order_by_cloid, user, cloid)
            if isinstance(result.get("order"), dict):
                order = self._parse_order(result["order"], symbol=market["symbol"])
                if order.get("clientOrderId") == client_id and order.get("id"):
                    return order

        response = await submit_with_lookup(
            lambda: self._call(exchange.order, self._native_symbol(symbol), is_buy, size, limit_px,
                               order_type, reduce_only, cloid),
            lookup, client_id, missing=lambda row: not row,
        )
        if response.get("clientOrderId") == client_id:
            return response
        return self._parse_create_or_edit_response(
            response,
            market["symbol"],
            amount=size,
            price=limit_px,
            reduce_only=reduce_only,
            time_in_force=time_in_force,
        )

    async def edit_order(self, id, symbol, type, side, amount, price, params=None):
        params = dict(params or {})
        await self.load_markets()
        market = self.market(symbol)
        exchange = await self._ensure_exchange_async()
        side_lower = str(side or "").strip().lower()
        is_buy = side_lower == "buy"
        type_lower = str(type or "").strip().lower()
        reduce_only = bool(params.get("reduceOnly"))

        has_explicit_tif = any(key in params for key in ("timeInForce", "time_in_force", "postOnly"))
        if not has_explicit_tif:
            try:
                original_order = await self.fetch_order(id, symbol)
                original_tif = self._extract_order_wire_tif(original_order)
                if original_tif:
                    params["timeInForce"] = original_tif
                    if original_tif == "Alo":
                        params["postOnly"] = True
            except Exception:
                pass

        post_only = bool(params.get("postOnly"))
        default_tif = "Ioc" if type_lower == "market" else "Gtc"
        time_in_force = self._normalize_hyperliquid_tif(
            params.get("timeInForce") or params.get("time_in_force"),
            post_only=post_only,
            default_tif=default_tif,
        )

        trigger_price = params.get("triggerPrice") or params.get("stopPrice")
        stop_loss_price = params.get("stopLossPrice", trigger_price)
        take_profit_price = params.get("takeProfitPrice")
        is_trigger = stop_loss_price is not None or take_profit_price is not None

        if type_lower == "market":
            ref_price = to_float(price, 0.0)
            if ref_price <= 0:
                ticker = await self.fetch_ticker(symbol)
                ref_price = ticker.get("last") or 0.0
            if ref_price <= 0:
                raise Exception(fi18n('ui.backend.text.hyperliquid_client_edit_order_001'))
            slippage = to_float(params.get("slippage"), self.default_slippage)
            limit_px = await self._call(exchange._slippage_price, self._native_symbol(symbol), is_buy, slippage, ref_price)
        else:
            limit_px = self._round_price(symbol, price)

        size = self._round_amount(symbol, amount)
        if size <= 0:
            raise Exception(fi18n('ui.backend.text.hyperliquid_client_edit_order_002'))

        if is_trigger:
            is_tp = take_profit_price is not None
            trigger_px = take_profit_price if is_tp else stop_loss_price
            order_type = {
                "trigger": {
                    "isMarket": type_lower == "market",
                    "triggerPx": self._round_price(symbol, trigger_px),
                    "tpsl": "tp" if is_tp else "sl",
                }
            }
        else:
            order_type = {"limit": {"tif": time_in_force}}

        oid = int(id) if str(id).isdigit() else id
        response = await self._call(
            exchange.modify_order,
            oid,
            self._native_symbol(symbol),
            is_buy,
            size,
            limit_px,
            order_type,
            reduce_only,
        )
        return self._parse_create_or_edit_response(
            response,
            market["symbol"],
            amount=size,
            price=limit_px,
            reduce_only=reduce_only,
            time_in_force=time_in_force,
        )

    async def cancel_order(self, order_id, symbol, params=None):
        params = dict(params or {})
        await self.load_markets()
        exchange = await self._ensure_exchange_async()
        oid = int(order_id) if str(order_id).isdigit() else order_id
        response = await self._call_with_rate_limit_retry(
            exchange.cancel,
            self._native_symbol(symbol),
            oid,
            label="cancelOrder",
        )
        return self._parse_cancel_response(response)

    async def fetch_open_orders(self, symbol=None, params=None):
        params = dict(params or {})
        await self.load_markets()
        info = await self._ensure_info_async()
        user = str(params.get("user") or self._derive_user_address() or "").strip()
        if not user:
            return []
        is_spot_client = str(self.market_type or "").strip().lower() == "spot"
        dexes = {""}
        if symbol and not is_spot_client:
            try:
                dexes = {self._market_dex(self.market(symbol))}
            except Exception:
                entry = self._resolve_hip3_entry(symbol)
                if entry:
                    dexes = {str(entry.get("dex") or "").strip().lower()}
        elif not symbol and not is_spot_client:
            dexes.update(self._hip3_dexes())
        result = []
        for dex in sorted(dexes):
            rows = await self._call_with_rate_limit_retry(
                info.frontend_open_orders,
                user,
                dex,
                label=f"frontendOpenOrders[{dex or 'mainnet'}]",
            )
            for row in rows or []:
                raw_coin = (row or {}).get("coin")
                row_market = self._open_order_market_for_coin(raw_coin)
                if row_market is None:
                    continue
                parsed_symbol = row_market.get("symbol") or symbol
                parsed = self._parse_order(dict(row or {}, ccxtStatus="open"), symbol=parsed_symbol)
                if symbol:
                    parsed_symbol_text = str(parsed.get("symbol") or "").strip()
                    parsed_base = self._extract_base_coin(parsed_symbol_text)
                    target_base = self._extract_base_coin(symbol)
                    if parsed_symbol_text != symbol and parsed_base != target_base:
                        continue
                result.append(parsed)
        return result

    async def fetch_my_trades(self, symbol=None, since=None, limit=100, params=None):
        params = dict(params or {})
        await self.load_markets()
        info = await self._ensure_info_async()
        user = str(params.get("user") or self._derive_user_address() or "").strip()
        if not user:
            return []
        if since is not None:
            rows = await self._call(info.user_fills_by_time, user, int(since), params.get("until"))
        else:
            rows = await self._call(info.user_fills, user)
        result = []
        for trade in rows or []:
            coin = str(trade.get("coin") or "").strip()
            market = self._find_market_by_coin(coin)
            if not market:
                continue
            if symbol and market.get("symbol") != symbol:
                continue
            side = trade.get("side")
            if side is not None:
                side = "sell" if side == "A" else "buy"
            result.append(
                {
                    "info": trade,
                    "timestamp": int(to_float(trade.get("time"), 0.0)) or None,
                    "symbol": market["symbol"],
                    "id": str(trade.get("tid") or ""),
                    "order": str(trade.get("oid") or ""),
                    "side": side,
                    "price": to_float(trade.get("px"), 0.0),
                    "amount": to_float(trade.get("sz"), 0.0),
                    "fee": {
                        "cost": to_float(trade.get("fee"), 0.0),
                        "currency": str(trade.get("feeToken") or "").strip().upper() or None,
                        "rate": None,
                    },
                }
            )
        result.sort(key=lambda item: item.get("timestamp") or 0)
        if limit:
            result = result[-int(limit):]
        return result

    async def _enrich_order_with_user_fills(self, order, user, order_id):
        if not isinstance(order, dict):
            return order
        filled = to_float(order.get("filled"), 0.0)
        average = to_float(order.get("average"), 0.0)
        if filled > 0 and average > 0:
            return order

        symbol = order.get("symbol")
        if not symbol:
            return order
        try:
            trades = await self.fetch_my_trades(symbol, params={"user": user})
        except Exception:
            return order

        order_id_text = str(order_id or order.get("id") or "").strip()
        total_qty = 0.0
        total_value = 0.0
        priced_qty = 0.0
        matched_trades = []
        for trade in trades or []:
            if str(trade.get("order") or "").strip() != order_id_text:
                continue
            qty = to_float(trade.get("amount"), 0.0)
            price = to_float(trade.get("price"), 0.0)
            if qty <= 0:
                continue
            matched_trades.append(trade)
            total_qty += qty
            if price > 0:
                priced_qty += qty
                total_value += qty * price
        if total_qty <= 0:
            return order
        if filled > 0 and total_qty + max(filled * 1e-9, 1e-12) < filled:
            return order

        enriched = dict(order)
        enriched["filled"] = filled if filled > 0 else total_qty
        if total_value > 0 and priced_qty == total_qty and abs(total_qty - enriched["filled"]) <= max(total_qty * 1e-9, 1e-12):
            enriched["average"] = total_value / total_qty
            enriched["cost"] = total_value
        enriched["fills"] = matched_trades
        return enriched

    async def fetch_order(self, order_id, symbol, params=None):
        params = dict(params or {})
        await self.load_markets()
        info = await self._ensure_info_async()
        user = str(params.get("user") or self._derive_user_address() or "").strip()
        if not user:
            raise Exception(fi18n('ui.backend.text.hyperliquid_client_fetch_order_001'))

        cached_order = self._load_shared_order_snapshot(user, order_id)
        if cached_order is not None:
            return await self._enrich_order_with_user_fills(cached_order, user, order_id)

        oid = int(order_id) if str(order_id).isdigit() else order_id
        response = await self._call_with_rate_limit_retry(
            info.query_order_by_oid,
            user,
            oid,
            label="queryOrderByOid",
        )
        if isinstance(response, dict) and isinstance(response.get("order"), dict):
            parsed_order = await self._enrich_order_with_user_fills(
                self._parse_order(response.get("order"), symbol=symbol),
                user,
                order_id,
            )
            return self._store_shared_order_snapshot(
                user,
                order_id,
                parsed_order,
            )

        open_orders = await self.fetch_open_orders(symbol, params=params)
        for order in open_orders:
            if str(order.get("id")) == str(order_id):
                return self._store_shared_order_snapshot(user, order_id, order)

        rows = await self._call_with_rate_limit_retry(
            info.historical_orders,
            user,
            label="historicalOrders",
        )
        for row in rows or []:
            if str(row.get("oid")) == str(order_id):
                parsed_order = await self._enrich_order_with_user_fills(
                    self._parse_order(row, symbol=symbol),
                    user,
                    order_id,
                )
                return self._store_shared_order_snapshot(
                    user,
                    order_id,
                    parsed_order,
                )

        raise Exception(fi18n('ui.backend.text.hyperliquid_client_fetch_order_002', {'p0': str(order_id)}))
