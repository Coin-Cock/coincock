import asyncio
from datetime import datetime, timezone
from decimal import Decimal, DecimalException

import aiohttp

from kol_history.log import kol_label, kol_log


async def request(session, url, *, params=None, body=None):
    async with session.request("POST" if body else "GET", url, params=params, json=body) as response:
        response.raise_for_status()
        return await response.json()


def close_at(rows, minute, time_index=0, close_index=4, *, confirmed_index=None):
    return next((row[close_index] for row in rows
                 if int(row[time_index]) == minute and
                 (confirmed_index is None or str(row[confirmed_index]) == "1")), None)


async def binance(session, base, quote, futures, minute):
    endpoint = ("https://fapi.binance.com/fapi/v1/klines" if futures
                else "https://data-api.binance.vision/api/v3/klines")
    rows = await request(session, endpoint, params={
        "symbol": base + quote, "interval": "1m", "startTime": minute, "endTime": minute + 59_999, "limit": 1,
    })
    return close_at(rows, minute)


async def hyperliquid_candle(session, coin, minute):
    rows = await request(session, "https://api.hyperliquid.xyz/info", body={
        "type": "candleSnapshot",
        "req": {"coin": coin, "interval": "1m", "startTime": minute, "endTime": minute + 59_999},
    })
    return close_at(rows, minute, "t", "c")


async def hyperliquid_coin(session, base, quote, futures):
    if futures:
        return base if quote == "USDC" else None
    meta = await request(session, "https://api.hyperliquid.xyz/info", body={"type": "spotMeta"})
    tokens = {item["index"]: item["name"] for item in meta["tokens"]}
    pair = next((item for item in meta["universe"] if [tokens[index] for index in item["tokens"]]
                 == [base, quote]), None)
    if not pair:
        return None
    return "PURR/USDC" if pair["index"] == 0 else f"@{pair['index']}"


async def hyperliquid(session, base, quote, futures, minute):
    coin = await hyperliquid_coin(session, base, quote, futures)
    return await hyperliquid_candle(session, coin, minute) if coin else None


async def okx(session, base, quote, futures, minute):
    instrument = f"{base}-{quote}" + ("-SWAP" if futures else "")
    data = await request(session, "https://www.okx.com/api/v5/market/history-candles", params={
        "instId": instrument, "bar": "1m", "after": minute + 60_000, "limit": 1,
    })
    return close_at(data["data"], minute, confirmed_index=8)


async def bybit(session, base, quote, futures, minute):
    data = await request(session, "https://api.bybit.com/v5/market/kline", params={
        "category": "linear" if futures else "spot", "symbol": base + quote,
        "interval": "1", "start": minute, "end": minute + 59_999, "limit": 1,
    })
    return close_at(data["result"]["list"], minute)


async def bitget(session, base, quote, futures, minute):
    params = {"symbol": base + quote, "interval": "1m", "endTime": minute + 60_000, "limit": 2}
    if futures:
        if quote not in {"USDT", "USDC"}:
            return None
        params["category"] = quote + "-FUTURES"
    else:
        params["category"] = "SPOT"
    data = await request(session, "https://api.bitget.com/api/v3/market/history-candles", params=params)
    return close_at(data["data"], minute)


async def gate(session, base, quote, futures, minute):
    params = {"interval": "1m", "from": minute // 1000, "to": minute // 1000 + 59}
    instrument = f"{base}_{quote}"
    if futures:
        if quote not in {"USDT", "USD"}:
            return None
        params["contract"] = instrument
        product = "futures/usdt" if quote == "USDT" else "futures/btc"
    else:
        params["currency_pair"] = instrument
        product = "spot"
    rows = await request(session, f"https://api.gateio.ws/api/v4/{product}/candlesticks", params=params)
    if futures:
        return close_at(rows, minute // 1000, "t", "c")
    return close_at(rows, minute // 1000, close_index=2)


async def polymarket(session, token_id, minute):
    start = minute // 1000
    data = await request(session, "https://data-api.polymarket.com/v2/prices-history", params={
        "token_id": token_id, "start": start, "end": start + 60, "bucket_seconds": 60,
    })
    sample = max((item for item in data["data"] if start <= item["timestamp"] < start + 60
                  and item["resolution_seconds"] == 60), key=lambda item: item["timestamp"], default=None)
    return sample["price"] if sample else None


PROVIDERS = (binance, hyperliquid, okx, bybit, bitget, gate)


async def query_price(fetch, session, identity, call_id, provider, *args):
    try:
        value = await fetch(session, *args)
        if value is not None:
            price = Decimal(str(value))
            if price.is_finite() and (0 <= price <= 1 if fetch in (polymarket, hyperliquid_candle) else price > 0):
                return format(price, "f")
    except aiohttp.ClientResponseError as exc:
        if exc.status not in {400, 404, 422}:
            kol_log("provider_error", identity, call_id, provider, type(exc).__name__, exc.status)
    except (aiohttp.ClientError, TimeoutError, ValueError, TypeError, KeyError, IndexError, DecimalException) as exc:
        kol_log("provider_error", identity, call_id, provider, type(exc).__name__, getattr(exc, "status", "-"))
    return None


async def fetch_price(session, call, minute, identity="-", call_id="-", preferred_provider=None):
    if call["market"] == "PM":
        provider = call["prediction_provider"]
        if provider == "hyperliquid":
            coin = "#" + str(int(call["token_id"]) - 100_000_000)
            price = await query_price(hyperliquid_candle, session, identity, call_id, provider, coin, minute)
        else:
            price = await query_price(polymarket, session, identity, call_id, provider, call["token_id"], minute)
        return (price, provider) if price is not None else (None, None)
    providers = sorted(PROVIDERS, key=lambda provider: provider.__name__ != preferred_provider)
    for provider in providers:
        price = await query_price(provider, session, identity, call_id, provider.__name__,
                                  call["base"], call["quote"], call["market"] == "FUTURES", minute)
        if price is not None:
            return price, provider.__name__
    return None, None


def last_closed_minute():
    return (int(datetime.now(timezone.utc).timestamp()) // 60 - 1) * 60_000


async def fetch_latest_closes(calls, identity, minute):
    limit = asyncio.Semaphore(8)
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=4)) as session:
        async def lookup(call_id, call, preferred):
            async with limit:
                price, _ = await fetch_price(session, call, minute, identity, call_id, preferred)
                return price

        requests = {}
        by_id = {}
        for call_id, call, preferred in calls:
            if call["market"] == "PM":
                key = ("PM", call["prediction_provider"], call["token_id"])
            else:
                key = (call["market"], call["base"], call["quote"], preferred)
            if key not in requests:
                requests[key] = asyncio.create_task(lookup(call_id, call, preferred))
            by_id[call_id] = requests[key]
        await asyncio.gather(*requests.values())
        return {call_id: task.result() for call_id, task in by_id.items()}


async def resolve_price(session, store, call_id, kol_id, call):
    minute = int(datetime.fromisoformat(call["called_at"]).timestamp()) // 60 * 60
    identity = kol_label(kol_id, store.alias(kol_id))
    price, provider = await fetch_price(session, call, minute * 1000, identity, call_id)
    if not store.settle_price(call_id, price, provider):
        return
    if price is None:
        kol_log("price_unavailable", identity, call_id)
    else:
        display = f"{Decimal(price) * 100:.8f}".rstrip("0").rstrip(".") + "¢" if call["market"] == "PM" else price
        kol_log("provider_found", identity, call_id, provider, display)


async def resolve_pending_prices(get_store, wake, running):
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=6)) as session:
        while True:
            wake.clear()
            store = get_store()
            now = datetime.now(timezone.utc).timestamp() - 3
            cutoff = datetime.fromtimestamp(int(now) // 60 * 60, timezone.utc).isoformat(timespec="seconds")
            batch = store.pending(cutoff)
            if batch:
                for call_id, kol_id, call in batch:
                    running[call_id] = asyncio.create_task(resolve_price(session, store, call_id, kol_id, call))
                try:
                    results = await asyncio.gather(*running.values(), return_exceptions=True)
                    failures = [(call_id, kol_id, result) for (call_id, kol_id, _), result in zip(batch, results)
                                if isinstance(result, Exception)]
                    for call_id, kol_id, error in failures:
                        kol_log("price_job_error", kol_label(kol_id, store.alias(kol_id)), call_id, type(error).__name__)
                    if failures:
                        await asyncio.sleep(5)
                finally:
                    running.clear()
                continue
            try:
                await asyncio.wait_for(wake.wait(), timeout=60 - now % 60)
            except TimeoutError:
                pass
