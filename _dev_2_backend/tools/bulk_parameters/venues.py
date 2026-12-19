"""批量工具的交易所边界及原生设置操作；不改变交易任务的下单行为。"""

from contextlib import asynccontextmanager
from decimal import Decimal

from exchanges.utils import get_exchange_adapter
from tools.bulk_parameters.bitget import BulkBitgetClient
from tools.bulk_parameters.leverage_scopes import set_scoped_leverage

QUOTES = {
    "binance": ("USDT", "USDC"), "bybit": ("USDT", "USDC"),
    "okx": ("USDT",), "bitget": ("USDT", "USDC"),
    "gateio": ("USDT",), "hyperliquid": ("USDC",),
}


@asynccontextmanager
async def open_adapter(exchange, account):
    adapter = await get_exchange_adapter(exchange, account, market_type="FUTURES")
    if exchange == "bitget":
        adapter.native_client_cls = BulkBitgetClient
    try:
        await adapter.init_client()
        await adapter.client.load_markets()
        yield adapter
    finally:
        await adapter.close_client()


def eligible_markets(client, exchange):
    unique = {}
    for market in client.markets.values():
        if market.get("spot") or not market.get("linear"):
            continue
        if market.get("quote") not in QUOTES[exchange]:
            continue
        info = market.get("info") or {}
        if exchange == "binance" and info.get("status") != "TRADING":
            continue
        if exchange == "bybit" and (
            info.get("status") != "Trading"
            or info.get("contractType") != "LinearPerpetual"
        ):
            continue
        if exchange == "okx" and (info.get("state") != "live" or info.get("instType") != "SWAP"):
            continue
        if exchange == "bitget" and info.get("symbolStatus") != "normal":
            continue
        if exchange == "gateio" and info.get("in_delisting"):
            continue
        if exchange == "hyperliquid" and info.get("isDelisted"):
            continue
        unique[market["id"]] = market
    return sorted(unique.values(), key=lambda row: row["symbol"])


async def leverage_rules(client, exchange, markets):
    rules = {}
    brackets = {}
    hip3 = {}
    if exchange == "hyperliquid":
        info_client = await client._ensure_info_async()
        for dex in sorted({m["id"].split(":")[0] for m in markets if ":" in m["id"]}):
            meta = await client._call(info_client.meta, dex=dex)
            for spec in meta["universe"]:
                hip3[spec["name"]] = spec
    if exchange == "binance":
        rows = await client._signed_request("/fapi/v1/leverageBracket")
        for row in rows:
            brackets[row["symbol"]] = max(
                int(tier["initialLeverage"]) for tier in row["brackets"]
            )
    for market in markets:
        info = market["info"]
        minimum, step = "1", "1"
        if exchange == "binance":
            maximum = brackets.get(market["id"])
        elif exchange == "bybit":
            limits = info["leverageFilter"]
            minimum, maximum, step = limits["minLeverage"], limits["maxLeverage"], limits["leverageStep"]
        elif exchange == "okx":
            maximum, step = info["lever"], "0.01"
        elif exchange == "bitget":
            minimum, maximum = info["minLever"], info["maxLever"]
        elif exchange == "gateio":
            minimum, maximum, step = info["leverage_min"], info["leverage_max"], "0.01"
        else:
            if ":" in market["id"]:
                # 使用交易所当前子网规则，不把默认市场的杠杆上限套用到子网。
                info = {**info, **hip3[market["id"]]}
                market["info"] = info
            maximum = info["maxLeverage"]
        if maximum is None:
            raise ValueError("leverage_rules_unavailable")
        rules[market["id"]] = {
            "min": float(minimum), "max": float(maximum), "step": float(step),
        }
    return rules


def accepts_leverage(value, rule):
    number = Decimal(str(value))
    return (
        Decimal(str(rule["min"])) <= number <= Decimal(str(rule["max"]))
        and (number - Decimal(str(rule["min"]))) % Decimal(str(rule["step"])) == 0
    )


async def margin_capability(client, exchange):
    if exchange == "okx":
        return "okx_order_margin"
    if exchange == "bybit":
        response = await client._call(client._ensure_session(with_auth=True).get_account_info)
        if response.get("retCode") != 0:
            raise ValueError("account_mode_unavailable")
        if int(response["result"]["unifiedMarginStatus"]) >= 3:
            return "bybit_account_margin"
    return ""


def margin_skip_reason(exchange, market, mode):
    if exchange == "hyperliquid" and mode == "cross" and market["info"].get("onlyIsolated"):
        return "isolated_only"
    if exchange == "bybit" and market["quote"] == "USDC" and mode == "isolated":
        return "cross_only"
    return ""


async def set_margin(client, exchange, market, mode):
    symbol, native = market["symbol"], market["id"]
    if exchange == "binance":
        try:
            return await client._call_api(
                client._ensure_futures_api().change_margin_type,
                native, "CROSSED" if mode == "cross" else "ISOLATED", 5000,
            )
        except Exception as exc:
            if "-4046" not in str(exc):
                raise
            return {"noop": True}
    if exchange == "bitget":
        return await client._call(client._ensure_account_api().setMarginMode, {
            "symbol": native, "productType": f'{market["quote"]}-FUTURES',
            "marginCoin": market["quote"], "marginMode": "crossed" if mode == "cross" else "isolated",
        })
    if exchange == "gateio":
        model = client._sdk().FuturesPositionCrossMode(mode=mode.upper(), contract=native)
        return await client._call(
            client._ensure_futures_api().update_position_cross_mode, client._settle(), model,
        )
    if exchange == "hyperliquid":
        data = await active_hyperliquid_settings(client, market)
        return await update_hyperliquid(client, market, int(data["value"]), mode == "cross")
    if exchange == "bybit":
        if market["quote"] != "USDT":
            if mode == "cross":
                return {"noop": True}
            raise ValueError("bybit_usdc_cross_only")
        rows = await client._call(
            client._ensure_session(with_auth=True).get_positions,
            category="linear", symbol=native,
        )
        if rows.get("retCode") != 0 or not rows["result"]["list"]:
            raise ValueError("current_leverage_unavailable")
        positions = rows["result"]["list"]
        leverage = positions[0]["leverage"]
        by_side = {row["positionIdx"]: row["leverage"] for row in positions}
        buy, sell = leverage, leverage
        if mode == "isolated" and {1, 2}.issubset(by_side):
            buy, sell = by_side[1], by_side[2]
        response = await client._call(
            client._ensure_session(with_auth=True).switch_margin_mode,
            category="linear", symbol=native, tradeMode=0 if mode == "cross" else 1,
            buyLeverage=buy, sellLeverage=sell,
        )
        if response.get("retCode") not in (0, 110026):
            raise ValueError(f'bybit_margin_rejected:{response.get("retCode")}')
        return response
    raise ValueError("unsupported_margin_mode")


async def active_hyperliquid_settings(client, market):
    info = await client._ensure_info_async()
    data = await client._call(
        info.post, "/info", {
            "type": "activeAssetData", "user": client._derive_user_address(), "coin": market["id"],
        },
    )
    return data["leverage"]


async def update_hyperliquid(client, market, leverage, cross):
    sdk = await client._ensure_exchange_async()
    response = await client._call_with_rate_limit_retry(
        sdk.update_leverage, leverage, market["id"], cross, label="updateLeverage",
    )
    return client._parse_update_leverage_response(response)


async def set_leverage(client, exchange, market, leverage, scope):
    if exchange in ("okx", "gateio", "bybit", "bitget"):
        return await set_scoped_leverage(client, exchange, market, leverage, scope)
    if exchange == "hyperliquid":
        settings = await active_hyperliquid_settings(client, market)
        return await update_hyperliquid(
            client, market, int(leverage), settings["type"] == "cross",
        )
    return await client.set_leverage(market["symbol"], leverage)
