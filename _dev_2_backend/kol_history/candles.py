from datetime import datetime
from math import isfinite

import aiohttp

from kol_history.prices import PROVIDERS, hyperliquid_coin, request


LEVELS = {1: "1m", 5: "5m", 15: "15m", 60: "1h", 240: "4h", 1440: "1d", 10080: "1w"}


def chart_range(row, minute):
    entry = int(datetime.fromisoformat(row["called_at"]).timestamp() * 1000)
    exit_time = int(datetime.fromisoformat(row["exit_at"]).timestamp() * 1000) if row["exit_at"] else minute
    span = max(minute, exit_time) - entry
    # Prefer finer candles when a short round trip sits inside a long history.
    target = 160 if exit_time - entry < span / 8 else 96
    level = next((n for n in LEVELS if span <= target * n * 60000), 10080)
    step = level * 60000
    return level, max(0, entry - entry % step - 10 * step), minute + 59999


async def samples(session, token, start, end, level):
    bucket = next(n for n in (60, 300, 900, 3600, 21600, 86400) if n >= min(level * 15, 86400))
    data = await request(session, "https://data-api.polymarket.com/v2/prices-history", params={
        "token_id": token, "start": start // 1000, "end": end // 1000 + 1, "bucket_seconds": bucket,
    })
    candles = {}
    for point in sorted(data["data"], key=lambda p: p["timestamp"]):
        t = int(point["timestamp"]) // (level * 60) * level * 60000
        px = float(point["price"])
        bar = candles.setdefault(t, [t, px, px, px, px])
        bar[2], bar[3], bar[4] = max(bar[2], px), min(bar[3], px), px
    return list(candles.values())


async def candles(session, provider, row, level, start, end):
    base, quote = row["base"], row["quote"]
    symbol = base + quote
    futures = row["market"] == "FUTURES"
    interval = LEVELS[level]
    limit = min(300, (end - start) // (level * 60000) + 3)
    if provider == "polymarket":
        return await samples(session, row["token_id"], start, end, level)
    if provider == "hyperliquid":
        coin = ("#" + str(int(row["token_id"]) - 100_000_000) if row["market"] == "PM"
                else await hyperliquid_coin(session, base, quote, futures))
        if not coin:
            return []
        bars = await request(session, "https://api.hyperliquid.xyz/info", body={
            "type": "candleSnapshot", "req": {"coin": coin, "interval": interval, "startTime": start, "endTime": end},
        })
        return [[b[k] for k in ("t", "o", "h", "l", "c")] for b in bars]
    if provider == "binance":
        url = ("https://fapi.binance.com/fapi/v1/klines" if futures
               else "https://data-api.binance.vision/api/v3/klines")
        return await request(session, url, params={
            "symbol": symbol, "interval": interval, "startTime": start, "endTime": end, "limit": limit,
        })
    if provider == "okx":
        bar = interval if level < 60 else interval.upper() + ("utc" if level >= 1440 else "")
        data = await request(session, "https://www.okx.com/api/v5/market/history-candles", params={
            "instId": f"{base}-{quote}" + ("-SWAP" if futures else ""), "bar": bar, "after": end + 1, "limit": limit,
        })
        return data["data"]
    if provider == "bybit":
        data = await request(session, "https://api.bybit.com/v5/market/kline", params={
            "category": "linear" if futures else "spot", "symbol": symbol,
            "interval": {1440: "D", 10080: "W"}.get(level, str(level)), "start": start, "end": end, "limit": limit,
        })
        return data["result"]["list"]
    if provider == "bitget":
        data = await request(session, "https://api.bitget.com/api/v3/market/history-candles", params={
            "symbol": symbol, "category": quote + "-FUTURES" if futures else "SPOT",
            "interval": interval if level < 60 else interval.upper(), "endTime": end + 1, "limit": limit,
        })
        return data["data"]
    if provider == "gate":
        product = ("futures/usdt" if quote == "USDT" else "futures/btc") if futures else "spot"
        bars = await request(session, f"https://api.gateio.ws/api/v4/{product}/candlesticks", params={
            "contract" if futures else "currency_pair": f"{base}_{quote}", "interval": interval,
            "from": start // 1000, "to": end // 1000,
        })
        if futures:
            return [[int(b["t"]) * 1000, b["o"], b["h"], b["l"], b["c"]] for b in bars]
        return [[int(b[0]) * 1000, b[5], b[3], b[4], b[2]] for b in bars]
    return []


def covers_period(bars, entry, end, step):
    if not bars or bars[0][0] > entry or bars[-1][0] + step <= end:
        return False
    for i, bar in enumerate(bars):
        if len(bar) != 5 or not all(map(isfinite, bar)):
            return False
        t, opening, high, low, close = bar
        if not low <= min(opening, close) <= max(opening, close) <= high:
            return False
        if i and t - bars[i - 1][0] != step and t > entry:
            return False
    return any(bar[0] <= entry < bar[0] + step for bar in bars)


async def load_chart(row, minute):
    if row["awaiting_close"]:
        return {"bars": []}
    level, start, end = chart_range(row, minute)
    entry = int(datetime.fromisoformat(row["called_at"]).timestamp() * 1000)
    step = level * 60000
    providers = ([row["prediction_provider"]] if row["market"] == "PM" else
                 sorted([p.__name__ for p in PROVIDERS], key=lambda p: p != row["price_provider"]))
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=6)) as session:
        for provider in providers:
            try:
                raw = await candles(session, provider, row, level, start, end)
                bars = sorted([int(b[0]), *map(float, b[1:5])] for b in raw if start <= int(b[0]) <= end)
                if covers_period(bars, entry, end, step):
                    return dict(bars=bars, provider=provider, level=LEVELS[level], step=step)
            except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, TypeError, IndexError, OverflowError):
                continue
    return {"bars": []}
