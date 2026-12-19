
from main_app.log_text import log_message
from exchanges.core.symbol_input import build_position_cache_key
from exchanges.utils import position_log

LOCAL_DEMO_FLAG = "local_account_is_demo"


class SpotBinanceAccountMixin:
    position_data_uses_separate_cache = False

    def set_position_log_context(self, **kwargs):
        cleaned = {}
        for key, value in kwargs.items():
            if value in [None, ""]:
                continue
            cleaned[str(key)] = value
        self._position_log_context = cleaned
        return self

    def _consume_position_log_context(self):
        context = dict(self._position_log_context or {})
        self._position_log_context = {}
        return context

    def _format_position_symbol_for_log(self, symbol):
        raw = str(symbol or "").strip()
        if not raw:
            return ""
        return raw.replace("_", "/")

    def log_position_fetch(self, default_mode="full", *, symbol=None, side=None):
        context = self._consume_position_log_context()
        mode = str(context.get("mode") or default_mode or "full").strip().lower()
        if mode == "silent":
            return
        action = log_message('exchanges_spots_binance_account.log_position_fetch_02') if mode == "single" else log_message('exchanges_spots_binance_account.log_position_fetch_01')
        position_log(
            action,
            self.exchange_id,
            self.account_name,
            "SPOT",
            symbol=self._format_position_symbol_for_log(context.get("symbol") or symbol),
            side=context.get("side") or side,
            scene=context.get("scene"),
        )

    def _extract_user_asset_rows(self, payload):
        if isinstance(payload, list):
            return payload
        if isinstance(payload, dict):
            for key in ("data", "rows", "assets", "balances"):
                rows = payload.get(key)
                if isinstance(rows, list):
                    return rows
            if payload.get("asset") or payload.get("coin"):
                return [payload]
        return []

    async def _fetch_user_asset_total(self, asset):
        if not self.client:
            await self.init_client()
        asset_text = str(asset or "").strip().upper()
        if not asset_text:
            return 0.0
        payload = {
            "asset": asset_text,
            "recv_window": self.DEFAULT_RECV_WINDOW,
        }
        response = await self._call_sdk_request(
            self.client,
            "/sapi/v3/asset/getUserAsset",
            method="POST",
            query_params=payload,
            body_params={},
            signed=True,
        )
        for row in self._extract_user_asset_rows(response):
            if not isinstance(row, dict):
                continue
            if str(row.get("asset") or row.get("coin") or "").strip().upper() != asset_text:
                continue
            free_amt = float(row.get("free", 0.0) or 0.0)
            locked_amt = float(row.get("locked", 0.0) or 0.0)
            return free_amt + locked_amt
        return 0.0

    async def fetch_position(self, symbol, position_side=None):
        if not self.client:
            await self.init_client()
        self.log_position_fetch("single", symbol=symbol, side=position_side)

        rules = await self.get_market_info(symbol)
        base = rules["base_asset"]
        if not base:
            return 0.0, 0.0

        try:
            return await self._fetch_user_asset_total(base), 0.0
        except Exception:
            pass

        account_info = await self._call_api(self.client.get_account, omit_zero_balances=False)
        balances = account_info.get("balances", [])
        for one in balances:
            if str(one.get("asset", "")).upper() != base:
                continue
            free_amt = float(one.get("free", 0.0))
            locked_amt = float(one.get("locked", 0.0))
            return free_amt + locked_amt, 0.0
        return 0.0, 0.0

    async def fetch_position_snapshot(self, symbol, position_side=None):
        if not self.client:
            await self.init_client()
        self.log_position_fetch("single", symbol=symbol, side=position_side)

        rules = await self.get_market_info(symbol)
        base = rules["base_asset"]
        if not base:
            raise Exception(f"Binance Spot Symbol Base Error: {symbol}")
        total = await self._fetch_user_asset_total(base)
        return {
            "long": total,
            "short": 0.0,
            "long_entry": 0.0,
            "short_entry": 0.0,
        }

    async def fetch_all_positions_cache(self):
        if not self.client:
            await self.init_client()
        self.log_position_fetch("full")

        account_info = await self._call_api(self.client.get_account, omit_zero_balances=False)
        balances = account_info.get("balances", [])
        data = {}
        for one in balances:
            asset = str(one.get("asset", "")).upper()
            if not asset:
                continue
            free_amt = float(one.get("free", 0.0))
            locked_amt = float(one.get("locked", 0.0))
            total_amt = free_amt + locked_amt
            if total_amt <= 0:
                continue

            key = build_position_cache_key(self.exchange_id, "SPOT", asset, "")
            if not key:
                continue
            data[key] = {
                "long": total_amt,
                "short": 0.0,
                "long_entry": 0.0,
                "short_entry": 0.0,
            }
        return data
