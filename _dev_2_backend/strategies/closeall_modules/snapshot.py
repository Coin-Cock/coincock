"""按可交易账户范围生成清仓快照，行情与汇率在一次检索内复用。"""

from main_app.log_text import log_message
import math
from contextlib import AsyncExitStack

from exchanges.core.symbol_input import build_exchange_symbol_input
from exchanges.utils import get_exchange_adapter
from main_modules.module_position import get_saved_spot_avg_price
from strategies.closeall_modules.config import failure, passes, quotes


def positive_price(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise failure("price_unavailable")
    return number


def missing_market(exc):
    text = str(exc)
    return isinstance(exc, KeyError) or "Symbol Error:" in text or "-1121" in text


class Snapshot:
    def __init__(self, params, config, log, cancel_event):
        self.params, self.config, self.log = params, config, log
        self.cancel_event = cancel_event
        self.adapters, self.prices = {}, {}
        self.stack = AsyncExitStack()

    async def adapter(self, market):
        if market not in self.adapters:
            adapter = await get_exchange_adapter(self.params["exchange"], self.params["account"], market_type=market)
            self.stack.push_async_callback(adapter.close_client)
            await adapter.init_client()
            self.adapters[market] = adapter
        return self.adapters[market]

    def symbol(self, base, quote, market, dex=None):
        return build_exchange_symbol_input(self.params["exchange"], base, quote, market_type=market, hyperliquid_dex_type=dex)

    async def price(self, base, quote, market, price_type="LAST", dex=None):
        key = (base, quote, market, price_type, dex)
        if key not in self.prices:
            if base == quote:
                self.prices[key] = 1.0
            else:
                adapter = await self.adapter(market)
                symbol = self.symbol(base, quote, market, dex)
                price = (await adapter.get_price_types(symbol)).get("MARK", 0) if price_type == "MARK" else await adapter.get_rest_price(symbol)
                self.prices[key] = positive_price(price)
        return self.prices[key]

    async def convert(self, value, source, target):
        if source == target:
            return value
        rate = await self.price("USDC", "USDT", "SPOT")
        converted = value * rate if source == "USDC" else value / rate
        self.log(log_message(
            'strategies_closeall_modules_snapshot.convert_01',
            f"{value:g}",
            f"{source}",
            f"{converted:g}",
            f"{target}",
            f"{rate:g}",
        ))
        return converted

    async def spot_value(self, base, quantity, unit):
        if base == unit:
            return quantity
        adapter = await self.adapter("SPOT")
        try:
            await adapter.get_market_info(self.symbol(base, unit, "SPOT"))
        except Exception as exc:
            if unit != "USDC" or not missing_market(exc):
                raise
            price = await self.price(base, "USDT", "SPOT")
            return await self.convert(quantity * price, "USDT", unit)
        return quantity * await self.price(base, unit, "SPOT")

    async def run(self):
        async with self.stack:
            return await self.collect()

    async def collect(self):
        exchange, market = self.params["exchange"], self.params["marketType"]
        config, bases = self.config, self.config["bases"]
        adapter = await self.adapter(market)
        positions = await adapter.fetch_all_positions_cache()
        direction = "long" if config["direction"] in {"LONG", "SELL"} else "short"
        result = []
        self.log(log_message(
            'strategies_closeall_modules_snapshot.collect_09',
            f"{market}",
            f"{config['direction']}",
            f"{len(positions)}",
            f"{','.join(bases)}",
        ))
        for key, position in sorted(positions.items()):
            if self.cancel_event.is_set():
                raise InterruptedError()
            quantity = float(position[direction])
            if not math.isfinite(quantity) or quantity <= 0:
                continue
            core = key.split("|", 1)[1]
            dex = None
            if exchange == "hyperliquid" and ":" in core:
                dex, core = core.split(":", 1)
            if market == "FUTURES":
                base, quote = core.rsplit("_", 1)
                # 清仓仅覆盖该功能支持的稳定币本位永续市场。
                if quote not in quotes(exchange, market):
                    continue
            else:
                base, quote = core, "USDC" if exchange == "hyperliquid" else "USDT"
                if base == quote:
                    continue
            pair = f"{base}/{quote}"
            if "quote" in bases and quote != config["quote"]:
                self.log(log_message('strategies_closeall_modules_snapshot.collect_08', f"{pair}"))
                continue
            if "exclude" in bases and base in config["excluded"]:
                self.log(log_message('strategies_closeall_modules_snapshot.collect_07', f"{pair}"))
                continue
            symbol = self.symbol(base, quote, market, dex)
            try:
                info = await adapter.get_market_info(symbol)
            except Exception as exc:
                if not missing_market(exc):
                    raise
                self.log(log_message('strategies_closeall_modules_snapshot.collect_06', f"{pair}"))
                continue
            row = {"base": base, "quote": quote, "symbol": symbol, "pair": pair,
                   "direction": config["direction"], "quantity": quantity,
                   "dex": dex, "marketInfo": info, "filled": 0.0,
                   "marginModes": position.get("margin_modes")}
            if "value" in bases:
                rule = config["value"]
                value = (await self.spot_value(base, quantity, rule["unit"]) if market == "SPOT"
                         else await self.convert(quantity * await self.price(base, quote, market, dex=dex), quote, rule["unit"]))
                row["value"], row["valueUnit"] = value, rule["unit"]
                if not passes(value, rule):
                    self.log(log_message('strategies_closeall_modules_snapshot.collect_05', f"{pair}", f"{value:g}", f"{rule['unit']}"))
                    continue
            pnl_rules = [name for name in ("profit", "loss") if name in bases]
            if pnl_rules:
                entry = get_saved_spot_avg_price(exchange, self.params["account"], base) if market == "SPOT" else position[f"{direction}_entry"]
                if entry is None or not math.isfinite(float(entry)) or float(entry) <= 0:
                    self.log(log_message('strategies_closeall_modules_snapshot.collect_04', f"{pair}"))
                    continue
                matched = False
                for name in pnl_rules:
                    rule = config[name]
                    price = await self.price(base, quote, market, rule["priceType"], dex)
                    pnl = quantity * (price - float(entry)) * (-1 if direction == "short" else 1)
                    pnl = await self.convert(pnl, quote, rule["unit"])
                    row[name] = max(pnl if name == "profit" else -pnl, 0.0)
                    row[name + "Unit"] = rule["unit"]
                    if ((name == "profit" and pnl > 0) or (name == "loss" and pnl < 0)) and passes(abs(pnl), rule):
                        matched = True
                    self.log(log_message(
                        'strategies_closeall_modules_snapshot.collect_03',
                        f"{pair}",
                        f"{name}",
                        f"{pnl:g}",
                        f"{rule['unit']}",
                        f"{rule['priceType']}",
                        f"{price:g}",
                        f"{float(entry):g}",
                    ))
                if not matched:
                    continue
            result.append(row)
            self.log(log_message('strategies_closeall_modules_snapshot.collect_02', f"{pair}", f"{config['direction']}", f"{quantity:g}"))
        self.log(log_message('strategies_closeall_modules_snapshot.collect_01', f"{len(result)}"))
        return result
