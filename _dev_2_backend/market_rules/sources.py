"""在适配器与原生客户端边界统一接入共享规则，保留各交易所的规则换算。"""

from main_app.log_text import log_message
import asyncio
import copy
import functools
import time

from market_rules.store import SharedLock, loading_context, refresh_context, source_timestamp_context, store, log


def market_type_of(value):
    return "SPOT" if str(value).lower() in {"spot", "cash"} else "FUTURES"


def pair_of(symbol):
    from exchanges.native_clients.base import split_symbol
    text = str(symbol).strip()
    if "/" in text:
        base, quote = text.rsplit("/", 1)
        return f"{base.upper()}/{quote.split(':', 1)[0].upper()}"
    if text.count(":") == 1:
        dex, token = text.split(":", 1)
        base, quote = split_symbol(token)
        return f"{dex.upper()}:{base}/{quote}" if quote else f"{dex.upper()}:{base}"
    base, quote = split_symbol(text)
    return f"{base}/{quote}" if quote else base


def rule_identity(adapter, symbol):
    return {"exchange": adapter.exchange_id, "market_type": market_type_of(adapter.market_type),
            "symbol": pair_of(symbol), "source_symbol": str(symbol),
            "demo": bool(adapter.is_demo or adapter.is_testnet)}


def rule_key(identity):
    return "::".join((identity["exchange"], identity["market_type"], identity["symbol"]))


def wrap_adapter_rules(method):
    if getattr(method, "_shared_market_rules", False):
        return method

    @functools.wraps(method)
    async def wrapped(adapter, symbol, *args, **kwargs):
        if loading_context.get():
            return await method(adapter, symbol, *args, **kwargs)
        identity = rule_identity(adapter, symbol)
        key = rule_key(identity)

        async def load():
            token = loading_context.set(True)
            public_client_created = False
            try:
                if getattr(adapter, "_public_market_rules", False) and adapter.client is None:
                    adapter.client = adapter.build_public_client()
                    public_client_created = True
                return await method(adapter, symbol, *args, **kwargs)
            finally:
                loading_context.reset(token)
                if public_client_created:
                    await adapter.close_client()

        data = await store.get(key, identity, load)
        store.loaders[key] = restore_loader(store.entries.get(key, identity))
        return data

    wrapped._shared_market_rules = True
    return wrapped


def restore_loader(identity):
    if identity["market_type"] == "PM":
        async def load_pm():
            from predictionMarkets.providers.registry import get_prediction_market_provider
            provider = get_prediction_market_provider(identity["exchange"])
            return await load_prediction_rules(provider, identity["source_symbol"], identity["account_id"] or None)
        return load_pm

    async def load():
        from exchanges.utils import get_exchange_adapter
        adapter = await get_exchange_adapter(identity["exchange"], None, market_type=identity["market_type"])
        adapter.is_demo = adapter.is_testnet = identity["demo"]
        adapter.client = adapter.build_public_client()
        token = loading_context.set(True)
        try:
            return await adapter.get_market_info(identity["source_symbol"])
        finally:
            loading_context.reset(token)
            await adapter.close_client()
    return load


def catalog_key(client):
    # 原生目录按网络隔离，避免模拟环境与正式环境的合约标识交叉使用。
    network = bool(getattr(client, "demo", False) or getattr(client, "testnet", False))
    return f"{client.exchange_id}::{client.market_type}::{int(network)}"


def apply_catalog(client, catalog):
    if getattr(client, "_shared_catalog_timestamp", None) != catalog["updated_at"]:
        client.markets = dict(catalog["markets"])
        client._shared_catalog_timestamp = catalog["updated_at"]
    client._markets_loaded = True
    source_timestamp_context.set(catalog["updated_at"])
    return client.markets


def wrap_native_markets(method):
    @functools.wraps(method)
    async def wrapped(client):
        store.bootstrap()
        key = catalog_key(client)
        since = refresh_context.get()
        catalog = store.catalogs.get(key)
        if catalog is not None and (not since or catalog["updated_at"] >= since):
            return apply_catalog(client, catalog)
        async with store.locks.setdefault(f"catalog:{key}", SharedLock()):
            catalog = store.catalogs.get(key)
            if catalog is None or (since and catalog["updated_at"] < since):
                generation = store.delete_generation
                staging = copy.copy(client) if client._markets_loaded else client
                staging.markets = {}
                staging._markets_loaded = False
                await method(staging)
                log(log_message('market_rules_sources.wrapped_01', f"{key}"))
                catalog = {"markets": copy.deepcopy(staging.markets), "updated_at": time.time()}
                if generation == store.delete_generation:
                    store.catalogs[key] = catalog
                    store.dirty = True
            # 目录只读使用，更新以整体快照替换；普通读取不等待后台刷新。
            return apply_catalog(client, catalog)
    return wrapped


async def load_prediction_rules(provider, token_id, account_id):
    snapshot = await asyncio.to_thread(provider.fetch_market_snapshot, token_id, account_id)
    return {"tick_size": snapshot.tick_size, "min_size": snapshot.min_order_size, "neg_risk": snapshot.neg_risk}


async def prediction_rules(provider, token_id, account_id):
    identity = {"exchange": provider.provider_id, "market_type": "PM", "symbol": str(token_id),
                "source_symbol": str(token_id), "demo": False, "account_id": str(account_id or "")}
    key = rule_key(identity)
    data = await store.get(key, identity, lambda: load_prediction_rules(provider, token_id, account_id))
    store.loaders[key] = restore_loader(store.entries.get(key, identity))
    return data
