"""Market and account operations extracted from main.py."""

from main_app.log_text import log_message
import asyncio
from datetime import datetime, timezone
from typing import Any, Callable, Dict

from fastapi import BackgroundTasks, HTTPException
from exchanges.utils import position_log
from main_app.frontend_i18n import frontend_i18n as fi18n
from methods.method_rsi import calculate_kline_rsi
from main_modules import module_api_accounts, module_position, module_subscription_data
from main_modules import module_system_stats
from main_modules.runtime_scene import (
    SCENE_MANUAL_REFRESH,
    SCENE_TRADING_PANEL_MANUAL_REFRESH,
    normalize_runtime_scene,
)
from strategies.alert_volume_utils import extract_alert_volume_from_kline, select_alert_closed_kline

from exchanges.core.symbol_input import (
    build_exchange_symbol_input,
    build_position_cache_bucket_key,
    build_position_cache_key,
    get_supported_market_type_text,
    get_supported_quote_currency_text,
    normalize_market_type,
    normalize_exchange_symbol_identity,
)

def _validate_market_symbol_identity(
    exchange: str,
    market_type: str,
    symbol: str,
    quote_currency: str,
    *,
    hyperliquid_dex_type: str = None,
) -> Dict[str, str]:
    raw_market_type = str(market_type or "").strip().upper()
    raw_quote_currency = str(quote_currency or "").strip().upper()
    identity = normalize_exchange_symbol_identity(
        exchange,
        symbol,
        quote_currency,
        hyperliquid_dex_type=hyperliquid_dex_type,
    )
    if raw_quote_currency and not identity["quote_currency"]:
        raise HTTPException(
            status_code=400,
            detail=fi18n(
                "ui.backend.text.quote_currency_invalid_supported",
                {"p0": get_supported_quote_currency_text()},
            ),
        )
    normalized_market_type = normalize_market_type(raw_market_type)
    if raw_market_type and not normalized_market_type:
        raise HTTPException(
            status_code=400,
            detail=fi18n(
                "ui.backend.text.market_type_invalid_supported",
                {"p0": get_supported_market_type_text()},
            ),
        )
    if not normalized_market_type:
        raise HTTPException(
            status_code=400,
            detail=fi18n("ui.backend.text.symbol_info_missing_market_type"),
        )
    if not identity["symbol"] or not identity["quote_currency"]:
        raise HTTPException(
            status_code=400,
            detail=fi18n("ui.backend.text.symbol_info_missing_required_fields"),
        )
    if identity["exchange"] == "hyperliquid" and normalized_market_type == "SPOT":
        identity["hyperliquid_dex_type"] = ""
    elif identity["exchange"] == "hyperliquid" and not identity["hyperliquid_dex_type"]:
        raise HTTPException(
            status_code=400,
            detail=fi18n("ui.backend.text.hyperliquid_symbol_info_missing_required_fields"),
        )
    identity["market_type"] = normalized_market_type
    return identity


def _validate_market_type_input(market_type: str) -> str:
    raw_market_type = str(market_type or "").strip().upper()
    normalized_market_type = normalize_market_type(raw_market_type)
    if raw_market_type and not normalized_market_type:
        raise HTTPException(
            status_code=400,
            detail=fi18n(
                "ui.backend.text.market_type_invalid_supported",
                {"p0": get_supported_market_type_text()},
            ),
        )
    if not normalized_market_type:
        raise HTTPException(
            status_code=400,
            detail=fi18n("ui.backend.text.market_type_missing"),
        )
    return normalized_market_type


def read_root(system_shutdown_flag: bool, boot_session_id: str):
    if system_shutdown_flag:
        raise HTTPException(status_code=503, detail="System is restarting...")
    from exchanges.utils import GLOBAL_RATE_LIMIT_TS
    return {
        "message": fi18n("ui.backend.text.backend_service_name"),
        **module_system_stats.get_snapshot(),
        "last_rate_limit_ts": GLOBAL_RATE_LIMIT_TS,
        "boot_id": boot_session_id,
    }


async def get_accounts():
    accounts_list = module_api_accounts.get_managed_selector_accounts()
    return module_api_accounts.apply_account_layout(accounts_list)


async def restart_service(instant_kill_cb: Callable[[], Any]):
    print(log_message('main_modules_module_market.restart_service_01'))
    asyncio.create_task(instant_kill_cb())
    return {"status": "success", "message": fi18n("ui.backend.text.restart_instant_submitted")}


async def get_realtime_price(
    feed: Any,
    exchange: str,
    symbol: str,
    quote_currency: str,
    account: str = "",
    market_type: str = None,
    price_type: str = None,
    hyperliquid_dex_type: str = None,
    scene: str = "",
    context_label: str = "",
):
    if not symbol:
        return {"price": 0.0}
    identity = _validate_market_symbol_identity(
        exchange,
        market_type,
        symbol,
        quote_currency,
        hyperliquid_dex_type=hyperliquid_dex_type,
    )
    ws_symbol = build_exchange_symbol_input(
        identity["exchange"],
        identity["symbol"],
        identity["quote_currency"],
        hyperliquid_dex_type=identity["hyperliquid_dex_type"],
        market_type=identity["market_type"],
    )
    await feed.touch_temporary_subscription(
        identity["exchange"],
        ws_symbol,
        owner=(
            f"module_market.py::get_realtime_price::scene={str(scene or '').strip()}::"
            f"context_label={str(context_label or '').strip()}::"
            f"{identity['exchange']}:{ws_symbol}"
        ),
        ttl_seconds=module_subscription_data.get_temp_subscription_ttl_seconds(),
        market_type=identity["market_type"],
        account_name=account,
        price_type=price_type,
    )
    if str(price_type or "").strip():
        price = await feed.get_price_by_type(
            identity["exchange"],
            ws_symbol,
            price_type=price_type,
            market_type=identity["market_type"],
            account_name=account,
        )
    else:
        price = await feed.get_price(
            identity["exchange"],
            ws_symbol,
            market_type=identity["market_type"],
            account_name=account,
        )
    return {"price": price}


async def get_realtime_price_direct(
    get_exchange_adapter_fn: Callable[..., Any],
    exchange: str,
    account: str,
    symbol: str,
    quote_currency: str,
    market_type: str = None,
    hyperliquid_dex_type: str = None,
    scene: str = "",
    context_label: str = "",
):
    if not symbol:
        return {"price": 0.0}
    identity = _validate_market_symbol_identity(
        exchange,
        market_type,
        symbol,
        quote_currency,
        hyperliquid_dex_type=hyperliquid_dex_type,
    )
    ws_symbol = build_exchange_symbol_input(
        identity["exchange"],
        identity["symbol"],
        identity["quote_currency"],
        hyperliquid_dex_type=identity["hyperliquid_dex_type"],
        market_type=identity["market_type"],
    )

    adapter = None
    try:
        adapter = await get_exchange_adapter_fn(
            identity["exchange"],
            account,
            market_type=identity["market_type"],
        )
        current_price = 0.0

        get_rest_price_fn = getattr(adapter, "get_rest_price", None)
        if callable(get_rest_price_fn):
            try:
                current_price = float(await get_rest_price_fn(ws_symbol) or 0.0)
            except Exception:
                current_price = 0.0

        if current_price <= 0:
            get_mark_price_fn = getattr(adapter, "get_mark_price", None)
            if callable(get_mark_price_fn):
                current_price = float(await get_mark_price_fn(ws_symbol) or 0.0)

        return {"price": current_price}
    except Exception as e:
        try:
            position_log(
                log_message('main_modules_module_market.get_realtime_price_direct_01'),
                identity["exchange"],
                account,
                identity["market_type"],
                symbol=ws_symbol,
                scene=scene or log_message('main_modules_module_market.get_realtime_price_direct_02'),
                error=str(e),
            )
        except Exception:
            pass
        return {"price": 0.0, "error": str(e)}


async def get_funding_rate(
    feed: Any,
    exchange: str,
    symbol: str,
    quote_currency: str,
    hyperliquid_dex_type: str = None,
):
    if not symbol:
        return {"rate": None}
    identity = _validate_market_symbol_identity(
        exchange,
        "FUTURES",
        symbol,
        quote_currency,
        hyperliquid_dex_type=hyperliquid_dex_type,
    )
    ws_symbol = build_exchange_symbol_input(
        identity["exchange"],
        identity["symbol"],
        identity["quote_currency"],
        hyperliquid_dex_type=identity["hyperliquid_dex_type"],
        market_type=identity["market_type"],
    )
    try:
        rate = await feed.get_funding_rate(identity["exchange"], ws_symbol)
        return {"rate": rate}
    except Exception as e:
        return {"rate": None, "error": str(e)}


async def get_rsi(
    get_exchange_adapter_fn: Callable[..., Any],
    exchange: str,
    account: str,
    symbol: str,
    quote_currency: str,
    timeframe: str = "15m",
    market_type: str = None,
    hyperliquid_dex_type: str = None,
):
    if not symbol:
        return {"rsi": None}
    identity = _validate_market_symbol_identity(
        exchange,
        market_type,
        symbol,
        quote_currency,
        hyperliquid_dex_type=hyperliquid_dex_type,
    )
    ws_symbol = build_exchange_symbol_input(
        identity["exchange"],
        identity["symbol"],
        identity["quote_currency"],
        hyperliquid_dex_type=identity["hyperliquid_dex_type"],
        market_type=identity["market_type"],
    )

    adapter = None
    try:
        adapter = await get_exchange_adapter_fn(identity["exchange"], account, market_type=identity["market_type"])
        await adapter.init_client()

        klines = await adapter.get_klines(ws_symbol, timeframe, 200)
        rsi_val = calculate_kline_rsi(klines)
        if rsi_val is None:
            return {"rsi": None, "error": fi18n("ui.backend.text.kline_data_insufficient")}

        return {"rsi": round(rsi_val, 2)}
    except Exception as e:
        return {"rsi": None, "error": str(e)}
    finally:
        if adapter:
            try:
                await adapter.close_client()
            except Exception:
                pass


async def get_volume(
    get_exchange_adapter_fn: Callable[..., Any],
    exchange: str,
    account: str,
    symbol: str,
    quote_currency: str,
    timeframe: str = "15m",
    volume_unit: str = None,
    market_type: str = None,
    hyperliquid_dex_type: str = None,
):
    if not symbol:
        return {"volume": None}
    identity = _validate_market_symbol_identity(
        exchange,
        market_type,
        symbol,
        quote_currency,
        hyperliquid_dex_type=hyperliquid_dex_type,
    )
    ws_symbol = build_exchange_symbol_input(
        identity["exchange"],
        identity["symbol"],
        identity["quote_currency"],
        hyperliquid_dex_type=identity["hyperliquid_dex_type"],
        market_type=identity["market_type"],
    )

    adapter = None
    try:
        adapter = await get_exchange_adapter_fn(
            identity["exchange"],
            account,
            market_type=identity["market_type"],
        )
        await adapter.init_client()

        klines = await adapter.get_klines(ws_symbol, timeframe, 5)
        if not klines:
            return {"volume": None, "error": fi18n("ui.backend.text.kline_data_insufficient")}

        closed_kline = select_alert_closed_kline(klines, timeframe)
        if not isinstance(closed_kline, (list, tuple)) or len(closed_kline) < 6:
            return {"volume": None, "error": fi18n("ui.backend.text.closed_kline_data_unavailable")}

        volume_val, normalized_volume_unit = extract_alert_volume_from_kline(
            identity["exchange"],
            identity["market_type"],
            closed_kline,
            volume_unit,
        )
        if volume_val is None:
            return {"volume": None, "error": fi18n("ui.backend.text.kline_volume_data_insufficient")}
        return {"volume": round(volume_val, 8), "volumeUnit": normalized_volume_unit}
    except Exception as e:
        return {"volume": None, "error": str(e)}
    finally:
        if adapter:
            try:
                await adapter.close_client()
            except Exception:
                pass


async def get_cached_positions(position_cache: Dict[str, Dict[str, Any]], exchange: str, account: str, market_type: str):
    normalized_market_type = _validate_market_type_input(market_type)
    cache_key = build_position_cache_bucket_key(exchange, account, normalized_market_type)
    return position_cache.get(cache_key, {})


async def refresh_positions(
    position_cache: Dict[str, Dict[str, Any]],
    update_account_cache_fn: Callable[[str, str, str], Any],
    exchange: str,
    account: str,
    market_type: str,
    background_tasks: BackgroundTasks,
):
    normalized_market_type = _validate_market_type_input(market_type)
    background_tasks.add_task(
        update_account_cache_fn,
        exchange,
        account,
        normalized_market_type,
        scene=SCENE_MANUAL_REFRESH,
    )
    cache_key = build_position_cache_bucket_key(exchange, account, normalized_market_type)
    return position_cache.get(cache_key, {})


async def get_position(
    api_keys: Dict[str, Any],
    feed: Any,
    get_exchange_adapter_fn: Callable[..., Any],
    position_cache: Dict[str, Dict[str, Any]],
    is_bucket_activation_enabled_fn: Callable[[str, str, str], bool],
    exchange: str,
    account: str,
    symbol: str,
    quote_currency: str,
    market_type: str = None,
    hyperliquid_dex_type: str = None,
    position_side: str = None,
    scene: str = "",
    margin_mode: str = None,
):
    def _build_cached_position_result(
        identity: Dict[str, str],
        current_price_val: float,
        *,
        error: str = "",
    ) -> Dict[str, Any]:
        cache_key = build_position_cache_bucket_key(identity["exchange"], account, identity["market_type"])
        bucket_cache = position_cache.get(cache_key, {}) if cache_key else {}
        cache_symbol_key = build_position_cache_key(
            identity["exchange"],
            identity["market_type"],
            identity["symbol"],
            identity["quote_currency"],
            hyperliquid_dex_type=identity["hyperliquid_dex_type"],
        )
        target_pos = bucket_cache.get(cache_symbol_key, {}) if isinstance(bucket_cache, dict) and cache_symbol_key else {}
        if not isinstance(target_pos, dict):
            target_pos = {}

        long_amt = float(target_pos.get("long", 0.0) or 0.0)
        short_amt = float(target_pos.get("short", 0.0) or 0.0)
        long_entry = float(target_pos.get("long_entry", 0.0) or 0.0)
        short_entry = float(target_pos.get("short_entry", 0.0) or 0.0)
        entry_price = long_entry if long_amt > 0 else short_entry
        result = {
            "amount": long_amt + short_amt,
            "max_count": 0,
            "price": current_price_val,
            "entryPrice": entry_price,
            "entryPrice_LONG": long_entry,
            "entryPrice_SHORT": short_entry,
            "amount_LONG": long_amt,
            "amount_SHORT": short_amt,
            "stepSize": 0.0,
            "minNotional": 0.0,
            "contractSize": 1.0,
        }
        if error:
            result["error"] = error
        return result

    def _decorate_position_cache_rows(
        raw_rows: Dict[str, Dict[str, Any]],
        *,
        updated_at: str,
        scene_text: str,
    ) -> Dict[str, Dict[str, Any]]:
        decorated = {}
        if not isinstance(raw_rows, dict):
            return decorated
        for key, row in raw_rows.items():
            if not isinstance(row, dict):
                continue
            next_row = dict(row)
            next_row["_updated_at"] = updated_at
            next_row["_updated_scene"] = scene_text
            decorated[key] = next_row
        return decorated

    if "MULTI" in symbol.upper() or "ASSETS" in symbol.upper():
        return {
            "amount": 0.0,
            "max_count": 0,
            "price": 0.0,
            "entryPrice": 0.0,
            "entryPrice_LONG": 0.0,
            "entryPrice_SHORT": 0.0,
            "amount_LONG": 0.0,
            "amount_SHORT": 0.0,
            "stepSize": 0,
            "minNotional": 0,
            "contractSize": 1.0,
        }

    adapter = None
    try:
        details = api_keys.get(exchange, {}).get(account, {})
        if not details.get("api_key") or not details.get("secret_key"):
            return {
                "amount": 0.0,
                "max_count": 0,
                "price": 0.0,
                "entryPrice": 0.0,
                "error": fi18n("ui.backend.text.api_key_not_configured"),
            }

        identity = _validate_market_symbol_identity(
            exchange,
            market_type,
            symbol,
            quote_currency,
            hyperliquid_dex_type=hyperliquid_dex_type,
        )
        ws_symbol = build_exchange_symbol_input(
            identity["exchange"],
            identity["symbol"],
            identity["quote_currency"],
            hyperliquid_dex_type=identity["hyperliquid_dex_type"],
            market_type=identity["market_type"],
        )
        scene_text = normalize_runtime_scene(scene, default=SCENE_TRADING_PANEL_MANUAL_REFRESH)

        cached_price = await feed.get_price(identity["exchange"], ws_symbol, market_type=identity["market_type"])
        current_price_val = cached_price if cached_price > 0 else 0.0

        if not is_bucket_activation_enabled_fn(identity["exchange"], account, identity["market_type"]):
            position_log(
                log_message('main_modules_module_market.refresh_single_position_cache_01'),
                identity["exchange"],
                account,
                identity["market_type"],
                symbol=ws_symbol,
                side=position_side,
                scene=scene_text,
                error=log_message('main_modules_module_market.get_position_08'),
            )
            return _build_cached_position_result(
                identity,
                current_price_val,
                error=fi18n("ui.backend.text.position_client_disconnected_reconnect_first"),
            )

        adapter = await get_exchange_adapter_fn(
            identity["exchange"],
            account,
            market_type=identity["market_type"],
        )
        if margin_mode is not None:
            adapter.margin_mode = margin_mode
        set_log_context = getattr(adapter, "set_position_log_context", None)
        if callable(set_log_context):
            set_log_context(
                scene=scene_text,
                mode="silent",
                symbol=ws_symbol,
                side=position_side,
            )
        market_info = await adapter.get_market_info(ws_symbol)
        full_symbol = market_info["symbol"]
        contract_size = float(market_info["contract_size"])
        step_size = market_info["step_size"]
        min_notional = market_info["min_notional"]

        if current_price_val <= 0:
            try:
                current_price_val = await adapter.get_mark_price(full_symbol)
            except Exception:
                pass

        cache_symbol_key = build_position_cache_key(
            identity["exchange"],
            identity["market_type"],
            identity["symbol"],
            identity["quote_currency"],
            hyperliquid_dex_type=identity["hyperliquid_dex_type"],
        )
        cache_key = build_position_cache_bucket_key(identity["exchange"], account, identity["market_type"])
        if cache_key not in position_cache:
            position_cache[cache_key] = {}

        refreshed_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        snapshot_fetcher = getattr(adapter, "fetch_position_snapshot", None)
        target_pos = {}
        used_full_bucket_refresh = False
        used_single_snapshot = False
        single_snapshot_failed = False
        single_snapshot_error = ""

        if callable(snapshot_fetcher):
            snapshot = None
            try:
                snapshot = await snapshot_fetcher(full_symbol, position_side=position_side)
            except Exception as exc:
                if getattr(adapter, "strict_position_snapshot", False):
                    raise
                single_snapshot_failed = True
                single_snapshot_error = str(exc)
            if isinstance(snapshot, dict):
                merge_snapshot = getattr(adapter, "merge_position_snapshot", None)
                if callable(merge_snapshot):
                    snapshot = merge_snapshot(position_cache[cache_key].get(cache_symbol_key, {}), snapshot)
                used_single_snapshot = True
                target_pos = {
                    **snapshot,
                    "long": float(snapshot.get("long", 0.0) or 0.0),
                    "short": float(snapshot.get("short", 0.0) or 0.0),
                    "long_entry": float(snapshot.get("long_entry", 0.0) or 0.0),
                    "short_entry": float(snapshot.get("short_entry", 0.0) or 0.0),
                }
                cache_rows = snapshot.get("cache_rows")
                if isinstance(cache_rows, dict) and cache_rows:
                    position_cache[cache_key] = _decorate_position_cache_rows(
                        cache_rows,
                        updated_at=refreshed_at,
                        scene_text=scene_text,
                    )
                elif cache_symbol_key:
                    if target_pos["long"] > 0 or target_pos["short"] > 0:
                        position_cache[cache_key][cache_symbol_key] = {
                            **target_pos,
                            "_updated_at": refreshed_at,
                            "_updated_scene": scene_text,
                        }
                    else:
                        position_cache[cache_key].pop(cache_symbol_key, None)
            else:
                if not single_snapshot_failed:
                    single_snapshot_failed = True
                    single_snapshot_error = fi18n('ui.backend.text.module_market_get_position_002')
                target_pos = {}

        if not used_single_snapshot:
            if single_snapshot_failed:
                position_log(
                    log_message('main_modules_module_market.get_position_03'),
                    identity["exchange"],
                    account,
                    identity["market_type"],
                    symbol=ws_symbol,
                    side=position_side,
                    scene=scene_text,
                    final_source=log_message('main_modules_module_market.get_position_07'),
                    error=single_snapshot_error,
                )
            all_pos = await adapter.fetch_all_positions_cache()
            used_full_bucket_refresh = True
            decorated_bucket = _decorate_position_cache_rows(
                all_pos,
                updated_at=refreshed_at,
                scene_text=scene_text,
            )
            position_cache[cache_key] = decorated_bucket
            target_pos = decorated_bucket.get(cache_symbol_key) if cache_symbol_key else {}
            if not isinstance(target_pos, dict):
                target_pos = {}

        long_amt = float(target_pos.get("long", 0.0) or 0.0)
        short_amt = float(target_pos.get("short", 0.0) or 0.0)
        long_entry = float(target_pos.get("long_entry", 0.0) or 0.0)
        short_entry = float(target_pos.get("short_entry", 0.0) or 0.0)

        position_amount = long_amt + short_amt
        entry_price = long_entry if long_amt > 0 else short_entry

        max_split_count = 0
        if position_amount > 0 and current_price_val > 0:
            f_step = float(step_size)
            min_qty = 0.0
            if min_notional > 0:
                min_qty = min_notional / current_price_val
            hard = max(f_step, min_qty)
            if hard > 0:
                max_split_count = int(position_amount / hard)

        if not used_full_bucket_refresh and cache_symbol_key and (long_amt > 0 or short_amt > 0):
            position_cache[cache_key][cache_symbol_key] = {
                **target_pos,
                "long": long_amt,
                "short": short_amt,
                "long_entry": long_entry,
                "short_entry": short_entry,
                "_updated_at": refreshed_at,
                "_updated_scene": scene_text,
            }
        elif not used_full_bucket_refresh and cache_symbol_key:
            position_cache[cache_key].pop(cache_symbol_key, None)

        if cache_symbol_key:
            module_position.mark_target_position_scene(
                identity["exchange"],
                account,
                identity["market_type"],
                cache_symbol_key,
                refreshed_at,
                scene_text,
            )

        position_log(
            log_message('main_modules_module_market.get_position_02'),
            identity["exchange"],
            account,
            identity["market_type"],
            symbol=ws_symbol,
            side=position_side,
            scene=scene_text,
            final_source=(
                log_message('main_modules_module_market.get_position_06')
                if used_full_bucket_refresh and single_snapshot_failed
                else log_message('main_modules_module_market.get_position_05')
                if used_full_bucket_refresh
                else log_message('main_modules_module_market.get_position_04')
            ),
        )

        return {
            "amount": position_amount,
            "max_count": max_split_count,
            "price": current_price_val,
            "entryPrice": entry_price,
            "entryPrice_LONG": long_entry,
            "entryPrice_SHORT": short_entry,
            "amount_LONG": long_amt,
            "amount_SHORT": short_amt,
            "stepSize": float(step_size),
            "minNotional": float(min_notional),
            "contractSize": float(contract_size),
        }
    except Exception as e:
        print(log_message('main_modules_module_market.get_position_01', f"{e}"))
        return {"amount": 0.0, "max_count": 0, "price": 0.0, "entryPrice": 0.0, "error": str(e)}
    finally:
        if adapter:
            await adapter.close_client()


async def refresh_single_position_cache(
    api_keys: Dict[str, Any],
    feed: Any,
    get_exchange_adapter_fn: Callable[..., Any],
    position_cache: Dict[str, Dict[str, Any]],
    is_bucket_activation_enabled_fn: Callable[[str, str, str], bool],
    exchange: str,
    account: str,
    symbol: str,
    quote_currency: str,
    market_type: str = None,
    hyperliquid_dex_type: str = None,
    position_side: str = None,
    scene: str = "",
    margin_mode: str = None,
):
    scene_text = normalize_runtime_scene(scene, default=SCENE_TRADING_PANEL_MANUAL_REFRESH)
    result = await get_position(
        api_keys,
        feed,
        get_exchange_adapter_fn,
        position_cache,
        is_bucket_activation_enabled_fn,
        exchange,
        account,
        symbol,
        quote_currency,
        market_type=market_type,
        hyperliquid_dex_type=hyperliquid_dex_type,
        position_side=position_side,
        scene=scene_text,
        margin_mode=margin_mode,
    )
    if isinstance(result, dict) and result.get("error"):
        identity = _validate_market_symbol_identity(
            exchange,
            market_type,
            symbol,
            quote_currency,
            hyperliquid_dex_type=hyperliquid_dex_type,
        )
        ws_symbol = build_exchange_symbol_input(
            identity["exchange"],
            identity["symbol"],
            identity["quote_currency"],
            hyperliquid_dex_type=identity["hyperliquid_dex_type"],
            market_type=identity["market_type"],
        )
        position_log(
            log_message('main_modules_module_market.refresh_single_position_cache_01'),
            identity["exchange"],
            account,
            identity["market_type"],
            symbol=ws_symbol,
            side=position_side,
            scene=scene_text,
            error=result.get("error"),
        )
        return {"status": "error", "message": result.get("error")}
    return {"status": "ok"}


async def get_market_rules(
    get_exchange_adapter_fn: Callable[..., Any],
    exchange: str,
    account: str,
    symbol: str,
    quote_currency: str,
    market_type: str = None,
    hyperliquid_dex_type: str = None,
    scene: str = "",
    reference_owner: str = "",
):
    if not symbol:
        return {
            "stepSize": 0.0,
            "minNotional": 0.0,
            "minSize": 0.0,
            "contractSize": 1.0,
            "tickSize": 0.0,
            "driverStepSize": "0",
            "driverQuantityFactor": "1",
            "driverUnit": fi18n('ui.backend.text.adapter_build_market_info_002'),
        }

    adapter = None
    try:
        identity = _validate_market_symbol_identity(
            exchange,
            market_type,
            symbol,
            quote_currency,
            hyperliquid_dex_type=hyperliquid_dex_type,
        )
        ws_symbol = build_exchange_symbol_input(
            identity["exchange"],
            identity["symbol"],
            identity["quote_currency"],
            hyperliquid_dex_type=identity["hyperliquid_dex_type"],
            market_type=identity["market_type"],
        )
        position_log(
            log_message('main_modules_module_market.get_market_rules_02'),
            identity["exchange"],
            account,
            identity["market_type"],
            symbol=ws_symbol,
            scene=scene or log_message('main_modules_module_market.get_market_rules_03'),
        )

        adapter = await get_exchange_adapter_fn(
            identity["exchange"],
            account,
            market_type=identity["market_type"],
        )
        adapter._public_market_rules = True
        market_info = await adapter.get_market_info(ws_symbol)
        from market_rules.sources import rule_identity, rule_key
        from market_rules.store import store
        rule_id = rule_key(rule_identity(adapter, ws_symbol))
        if reference_owner:
            store.release(f"PAGE:{reference_owner}")
            store.touch(rule_id, f"PAGE:{reference_owner}", lease_seconds=45)
        return {
            "rule_id": rule_id,
            "revision": store.revision,
            "symbol": market_info.get("symbol") or ws_symbol,
            "stepSize": float(market_info.get("step_size") or 0.0),
            "minNotional": float(market_info.get("min_notional") or 0.0),
            "minSize": float(market_info.get("min_size") or 0.0),
            "contractSize": float(market_info.get("contract_size") or 1.0),
            "tickSize": float(market_info.get("tick_size") or 0.0),
            "driverStepSize": str(market_info.get("driver_step_size") or market_info.get("step_size") or "0"),
            "driverQuantityFactor": str(
                market_info.get("driver_quantity_factor")
                or market_info.get("contract_size")
                or "1"
            ),
            "driverUnit": str(market_info.get("driver_unit") or fi18n('ui.backend.text.adapter_build_market_info_002')),
        }
    except Exception as e:
        try:
            position_log(
                log_message('main_modules_module_market.get_market_rules_01'),
                exchange,
                account,
                market_type,
                symbol=build_exchange_symbol_input(
                    exchange,
                    symbol,
                    quote_currency,
                    hyperliquid_dex_type=hyperliquid_dex_type,
                    market_type=market_type,
                ),
                scene=scene or log_message('main_modules_module_market.get_market_rules_03'),
                error=str(e),
            )
        except Exception:
            pass
        return {
            "stepSize": 0.0,
            "minNotional": 0.0,
            "minSize": 0.0,
            "contractSize": 1.0,
            "tickSize": 0.0,
            "driverStepSize": "0",
            "driverQuantityFactor": "1",
            "driverUnit": fi18n('ui.backend.text.adapter_build_market_info_002'),
            "error": str(e),
        }
    finally:
        if adapter:
            try:
                await adapter.close_client()
            except Exception:
                pass
