"""REST quantities and targeted position-data updates for quantity alerts."""

import math
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from exchanges.core.symbol_input import build_position_cache_bucket_key, build_position_cache_key
from exchanges.utils import get_exchange_adapter
from main_app.frontend_i18n import frontend_i18n
from main_modules import module_api_accounts
from market_feed import feed
from main_modules import module_market, module_position, module_prediction_market_runtime
from main_modules.module_position_account_balances import fetch_account_asset_balances
from main_modules.module_position_earn_positions import fetch_spot_earn_positions
from strategies.alert_modules.threshold import ALERT_CROSS_CONDITIONS

MODE = "POSITION_QUANTITY"
SCENE = "ALERT_POSITION_QUANTITY"
PREFIX = "strategy.strategy_alert.position_quantity."
CRYPTO_EXCHANGES = {"binance", "okx", "bybit", "bitget", "gateio", "hyperliquid"}


def is_position_quantity_alert(strategy_name, params):
    return strategy_name == "alert" and (params or {}).get("alertMode") == MODE


def failure(key):
    return ValueError(frontend_i18n(PREFIX + key))


def finite_quantity(value):
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        raise failure("invalid_quantity") from None
    if not math.isfinite(number) or number < 0:
        raise failure("invalid_quantity")
    return number


def validate_target(params):
    market = params.get("marketType")
    exchange = params.get("exchange")
    if not params.get("account") or market not in {"SPOT", "FUTURES", "PM"}:
        raise failure("invalid_target")
    if market == "PM":
        if exchange not in {"polymarket", "hyperliquid"} or not params.get("selectedTokenId"):
            raise failure("invalid_target")
    elif exchange not in CRYPTO_EXCHANGES or not isinstance(params.get("symbol"), str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", params["symbol"]):
        raise failure("invalid_target")
    if market == "FUTURES" and (params.get("positionSide") not in {"LONG", "SHORT"} or not params.get("quoteCurrency")):
        raise failure("invalid_target")
    if market == "SPOT" and params.get("spotQuantityScope") not in {"TRADABLE", "ALL"}:
        raise failure("invalid_target")


def validate_position_quantity(params):
    validate_target(params)
    raw = str(params.get("triggerPrice", ""))
    if isinstance(params.get("triggerPrice"), bool) or (isinstance(params.get("triggerPrice"), str) and not re.fullmatch(r"(?:\d+(?:\.\d*)?|\.\d+)", raw)):
        raise failure("invalid_threshold")
    try:
        finite_quantity(raw)
    except ValueError:
        raise failure("invalid_threshold") from None
    if params.get("triggerCondition") not in {">", "<"} | ALERT_CROSS_CONDITIONS:
        raise failure("invalid_threshold")
    try:
        delay = float(params["queryDelayMs"])
        cooldown = float(params["triggerFreq"])
    except (ValueError, TypeError, KeyError):
        raise failure("invalid_delay") from None
    if (isinstance(params["queryDelayMs"], bool) or isinstance(params["triggerFreq"], bool)
            or not math.isfinite(delay) or delay < 1 or not delay.is_integer()
            or not math.isfinite(cooldown) or cooldown < 0):
        raise failure("invalid_delay")


def _asset_rows(rows, asset):
    return [row for row in rows if str(row.get("asset", "")).upper() == asset]


def _merge_asset_rows(state, key, fresh, asset):
    state[key] = [row for row in state.get(key, []) if str(row.get("asset", "")).upper() != asset] + fresh


def _write_spot_quantity(exchange, account, asset, quantity, updated_at):
    bucket_key = build_position_cache_bucket_key(exchange, account, "SPOT")
    key = build_position_cache_key(exchange, "SPOT", asset, "")
    bucket = module_position.POSITION_CACHE.setdefault(bucket_key, {})
    if quantity > 0:
        bucket[key] = {**bucket.get(key, {}), "long": quantity, "short": 0.0,
                       "_updated_at": updated_at, "_updated_scene": SCENE}
    else:
        bucket.pop(key, None)
    module_position.mark_target_position_scene(exchange, account, "SPOT", key, updated_at, SCENE)


async def _spot_quantity(params):
    if not module_position.is_bucket_activation_enabled(params["exchange"], params["account"], "SPOT"):
        raise failure("disconnected")
    async with _adapter(params["exchange"], params["account"], "SPOT") as adapter:
        return await _spot_quantity_with_adapter(params, adapter)


@asynccontextmanager
async def _adapter(exchange, account, market):
    adapter = await get_exchange_adapter(exchange, account, market_type=market)
    try:
        await adapter.init_client()
        yield adapter
    finally:
        await adapter.close_client()


async def _spot_quantity_with_adapter(params, adapter):
    exchange, account, asset = params["exchange"], params["account"], params["symbol"].upper()
    updated_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    state = module_position._ensure_bucket_state(exchange, account, "SPOT")
    if exchange in {"okx", "bybit"}:
        balances = await fetch_account_asset_balances(exchange, adapter, updated_at=updated_at, scene=SCENE)
        selected = _asset_rows(balances, asset)
        quantity = sum(finite_quantity(row["amount"]) for row in selected)
        module_position.store_account_asset_balances(
            exchange, account, selected, updated_at=updated_at, asset=asset,
        )
    elif exchange == "binance":
        if adapter.is_demo:
            balance = await adapter._call_api(adapter.client.get_account, omit_zero_balances=False)
            quantity = sum(float(row["free"]) + float(row["locked"]) for row in balance["balances"] if row["asset"] == asset)
        else:
            quantity = await adapter._fetch_user_asset_total(asset)
    else:
        balance = await adapter.client.fetch_balance() if exchange == "hyperliquid" else await adapter.client.fetch_balance(asset)
        quantity = finite_quantity((balance.get(asset) or {}).get("total", 0))
    quantity = finite_quantity(quantity)
    position_data_quantity = (
        adapter.position_data_quantity_from_balance(balance, asset)
        if exchange == "hyperliquid"
        else quantity
    )
    _write_spot_quantity(exchange, account, asset, position_data_quantity, updated_at)
    if params["spotQuantityScope"] == "TRADABLE":
        return quantity

    # Funding and earn APIs expose account/product lists; only this asset is merged.
    if exchange in {"okx", "bybit"}:
        funding = await adapter.fetch_position_data_cache()
        key = build_position_cache_key(exchange, "SPOT", asset, "")
        row = funding.get(key)
        if row:
            state["position_data_cache"][key] = {**row, "_updated_at": updated_at, "_updated_scene": SCENE}
            quantity += finite_quantity(row.get("long", 0))
        else:
            state["position_data_cache"].pop(key, None)
    else:
        if not module_position.is_bucket_activation_enabled(exchange, account, "FUTURES"):
            raise failure("disconnected")
        async with _adapter(exchange, account, "FUTURES") as futures:
            balances = await fetch_account_asset_balances(exchange, futures, updated_at=updated_at, scene=SCENE)
        selected = _asset_rows(balances, asset)
        quantity += sum(finite_quantity(row["amount"]) for row in selected)
        module_position.store_account_asset_balances(
            exchange, account, selected, updated_at=updated_at, asset=asset,
        )
    earn = await fetch_spot_earn_positions(exchange, account, adapter, updated_at=updated_at, scene=SCENE)
    selected = _asset_rows(earn, asset)
    _merge_asset_rows(state, "earn_positions", selected, asset)
    return quantity + sum(finite_quantity(row["amount"]) for row in selected if str(row.get("category", "")).upper() != "ONCHAIN")


async def fetch_position_quantity(params):
    validate_target(params)
    if params["marketType"] == "SPOT":
        return finite_quantity(await _spot_quantity(params))
    if params["marketType"] == "PM":
        result = await module_prediction_market_runtime.refresh_token_position(
            params["account"], params["selectedTokenId"], scene=SCENE, provider_id=params["exchange"],
        )
        if result.get("status") != "ok":
            raise ValueError(result.get("error") or frontend_i18n(PREFIX + "disconnected"))
        return finite_quantity(result["shares"])
    result = await module_market.get_position(
        api_keys=module_api_accounts.get_managed_api_keys_snapshot(), feed=feed,
        get_exchange_adapter_fn=get_exchange_adapter, position_cache=module_position.POSITION_CACHE,
        is_bucket_activation_enabled_fn=module_position.is_bucket_activation_enabled,
        exchange=params["exchange"], account=params["account"], symbol=params["symbol"],
        quote_currency=params["quoteCurrency"], market_type="FUTURES",
        hyperliquid_dex_type=params.get("hyperliquid_dex_type"), position_side=params["positionSide"], scene=SCENE,
    )
    if result.get("error"):
        raise ValueError(result["error"])
    return finite_quantity(result[f"amount_{params['positionSide']}"])
