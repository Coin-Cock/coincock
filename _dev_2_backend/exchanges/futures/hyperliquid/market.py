
from main_app.frontend_i18n import frontend_i18n as fi18n
import json

from exchanges.core.symbol_input import build_exchange_symbol_input


class HyperliquidMarketMixin:
    rest_price_type = "MID"

    def get_ws_url(self, symbols):
        if self.is_testnet:
            return "wss://api.hyperliquid-testnet.xyz/ws"
        return "wss://api.hyperliquid.xyz/ws"

    def _to_ws_coin(self, symbol):
        raw = str(symbol or "").strip()
        if not raw:
            return ""
        if "/" in raw:
            raw = raw.split("/", 1)[0]
        if "_" in raw:
            raw = raw.split("_", 1)[0]
        if ":" in raw:
            dex, coin = raw.split(":", 1)
            return f"{dex.strip().lower()}:{coin.strip().upper()}"
        return raw.upper()

    def _runtime_symbols_from_coin(self, coin):
        normalized_coin = self._to_ws_coin(coin)
        if not normalized_coin:
            return []
        return [f"{normalized_coin}_USDC", f"{normalized_coin}_USDT", f"{normalized_coin}_USDH"]

    def get_ws_subscribe_payload(self, symbols):
        payloads = []
        seen = set()
        for symbol in symbols or []:
            coin = self._to_ws_coin(symbol)
            if not coin or coin in seen:
                continue
            seen.add(coin)
            payloads.append({"method": "subscribe", "subscription": {"type": "trades", "coin": coin}})
            payloads.append(
                {"method": "subscribe", "subscription": {"type": "activeAssetCtx", "coin": coin}}
            )
            payloads.append({"method": "subscribe", "subscription": {"type": "bbo", "coin": coin}})
        return payloads

    def parse_ws_message(self, msg):
        try:
            data = json.loads(msg)
            channel = data.get("channel")
            if channel == "trades":
                updates = []
                for item in data.get("data") or []:
                    price = float(item.get("px") or 0)
                    if price <= 0:
                        continue
                    for symbol in self._runtime_symbols_from_coin(item.get("coin")):
                        updates.append({"symbol": symbol, "prices": {"LAST": price}})
                if len(updates) == 1:
                    return updates[0]
                if updates:
                    return updates
            if channel == "activeAssetCtx":
                payload = data.get("data") or {}
                ctx = payload.get("ctx") or {}
                prices = {
                    "MARK": float(ctx.get("markPx") or 0),
                    "MID": float(ctx.get("midPx") or 0),
                    "ORACLE": float(ctx.get("oraclePx") or 0),
                }
                prices = {key: value for key, value in prices.items() if value > 0}
                if prices:
                    updates = [
                        {"symbol": symbol, "prices": prices}
                        for symbol in self._runtime_symbols_from_coin(payload.get("coin"))
                    ]
                    if len(updates) == 1:
                        return updates[0]
                    if updates:
                        return updates
            if channel == "bbo":
                payload = data.get("data") or {}
                bbo = payload.get("bbo") if isinstance(payload.get("bbo"), list) else []
                bid = float(bbo[0].get("px") or 0) if len(bbo) > 0 and isinstance(bbo[0], dict) else 0.0
                ask = float(bbo[1].get("px") or 0) if len(bbo) > 1 and isinstance(bbo[1], dict) else 0.0
                prices = {
                    "BEST_BID": bid,
                    "BEST_ASK": ask,
                }
                if bid > 0 and ask > 0:
                    prices["MID"] = (bid + ask) / 2
                prices = {key: value for key, value in prices.items() if value > 0}
                if prices:
                    updates = [
                        {"symbol": symbol, "prices": prices}
                        for symbol in self._runtime_symbols_from_coin(payload.get("coin"))
                    ]
                    if len(updates) == 1:
                        return updates[0]
                    if updates:
                        return updates
        except Exception:
            pass
        return None

    async def get_rest_price(self, symbol):
        resolved_symbol = str(symbol or "").strip()
        try:
            market_info = await self.get_market_info(symbol)
            resolved_symbol = market_info.get("symbol") or resolved_symbol
        except Exception:
            pass
        candidates = [
            resolved_symbol,
            str(symbol or "").replace("_", "/"),
            str(symbol or "").replace("_", "/").replace("USDT", "USDC"),
            str(symbol or "").split("_")[0],
            str(symbol or "").split("/")[0],
        ]
        client_to_use = self.client
        should_close = False
        if not client_to_use:
            client_to_use = self.build_public_client()
            should_close = True
        try:
            for one_symbol in candidates:
                try:
                    ticker = await client_to_use.fetch_ticker(one_symbol)
                    price = float(ticker["last"])
                    if price > 0:
                        return price
                except Exception:
                    continue
            return 0.0
        finally:
            if should_close:
                try:
                    await client_to_use.close()
                except Exception:
                    pass

    async def get_funding_rate(self, symbol):
        if not self.client:
            await self.init_client()
        try:
            try:
                response = await self.client.fetch_funding_rate(symbol)
            except Exception:
                coin = str(symbol or "").split("/")[0].split("_")[0].replace("USDT", "").replace("USDC", "")
                response = await self.client.fetch_funding_rate(coin)
            return float(response["fundingRate"])
        except Exception:
            return None

    async def get_open_interest(self, symbol):
        if not self.client:
            await self.init_client()
        try:
            response = await self.client.fetch_open_interest(symbol)
            return float(response.get("openInterestAmount", response.get("openInterestValue", 0.0)))
        except Exception:
            return 0.0

    async def get_klines(self, symbol, interval, limit):
        if not self.client:
            await self.init_client()
        clean_symbol = str(symbol or "").replace("_", "/").replace("USDT", "USDC")
        try:
            market_info = await self.get_market_info(symbol)
            clean_symbol = market_info.get("symbol") or clean_symbol
        except Exception:
            pass
        try:
            return await self.client.fetch_ohlcv(clean_symbol, timeframe=interval, limit=limit)
        except Exception:
            try:
                base = str(symbol or "").split("_")[0]
                return await self.client.fetch_ohlcv(base, timeframe=interval, limit=limit)
            except Exception:
                return []

    async def get_market_info(self, symbol_input):
        if not self.client:
            await self.init_client()
        markets = await self.client.load_markets()

        raw_symbol = str(symbol_input or "").strip()
        lookup_candidates = [
            raw_symbol,
            raw_symbol.upper(),
            raw_symbol.replace("_", "/"),
            raw_symbol.replace("_", "/").replace("USDT", "USDC"),
        ]
        target_market = None
        for candidate in lookup_candidates:
            try:
                target_market = self.client.market(candidate)
                break
            except Exception:
                continue

        if not target_market:
            target_base = (
                str(symbol_input or "")
                .split("/")[0]
                .split("_")[0]
                .split(":", 1)[-1]
                .upper()
            )
            seen = set()
            matched_markets = []
            for market in markets.values():
                ident = id(market)
                if ident in seen:
                    continue
                seen.add(ident)
                if market["base"] == target_base:
                    matched_markets.append(market)

            preferred_matches = [
                market
                for market in matched_markets
                if market.get("swap") or market.get("future") or market.get("linear")
            ]
            if len(preferred_matches) == 1:
                target_market = preferred_matches[0]
            elif len(preferred_matches) > 1:
                raise Exception(
                    fi18n('ui.backend.text.market_get_market_info_004', {'p0': str(symbol_input)})
                )
            elif len(matched_markets) == 1:
                target_market = matched_markets[0]
            elif len(matched_markets) > 1:
                raise Exception(
                    fi18n('ui.backend.text.market_get_market_info_004', {'p0': str(symbol_input)})
                )

        if not target_market:
            target_base = (
                str(symbol_input or "")
                .split("/")[0]
                .split("_")[0]
                .split(":", 1)[-1]
                .upper()
            )
            raise Exception(fi18n('ui.backend.text.market_get_market_info_005', {'p0': str(symbol_input), 'p1': str(target_base)}))

        target_info = target_market.get("info") or {}
        runtime_symbol = str(target_info.get("runtimeSymbol") or "").strip()
        if not runtime_symbol:
            runtime_symbol = build_exchange_symbol_input(
                "hyperliquid",
                target_market.get("base"),
                target_market.get("quote"),
                hyperliquid_dex_type=target_info.get("hip3Dex"),
            )
        if not runtime_symbol:
            runtime_symbol = str(target_market.get("symbol") or "").strip()

        return self.build_market_info(
            symbol=runtime_symbol,
            step_size=target_market["precision"]["amount"],
            tick_size=target_market["precision"]["price"],
            min_notional=10.0,
            contract_size=1.0,
            driver_step_size=target_market["precision"]["amount"],
            driver_unit=fi18n('ui.backend.text.adapter_build_market_info_002'),
        )

    async def get_mark_price(self, full_symbol):
        return await self.get_rest_price(full_symbol)
