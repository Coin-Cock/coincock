
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n, frontend_i18n_keys, frontend_i18n_error_text
import asyncio
from copy import deepcopy
from exchanges.core import build_order_execution_result
from exchanges.contract_order_rules import get_contract_order_quantity
from exchanges.utils import get_exchange_adapter, dlog
from exchanges.quantity import coin_to_driver_quantity, driver_to_coin_quantity, get_driver_step_size
from exchanges.fill_units import payload_filled_coin, payload_filled_driver
from exchanges.fill_confirmation import FillEvidenceError, OrderExecutionCancelled, OrderOutcomeUnknown, unknown_order
from exchanges.order_outcome import check_order_outcome, is_confirmed_rejection
from order_market_execution import execute_market_order
from strategies.order_submission import dispatch_prepared_market
from strategies.market_rules import get_task_market_info


def _normalize_chase_feed_intent(value, fallback="SAVER"):
    text = str(value or "").strip().upper()
    if text in {"THRIFTY", "SAVER", "PRECISION"}:
        return text
    fallback_text = str(fallback or "").strip().upper()
    return fallback_text if fallback_text in {"THRIFTY", "SAVER", "PRECISION"} else "SAVER"


def _chase_reference_price_type_for_side(side):
    side_upper = str(side or "").strip().upper()
    return "BEST_BID" if side_upper == "BUY" else "BEST_ASK"


async def _prepare_limit_chase_reference_provider(
    *,
    exchange,
    symbol,
    side,
    market_type,
    task_id,
    feed_task_id=None,
    feed_intent=None,
    account_name=None,
    price_env=None,
):
    from market_feed import feed

    owner_task_id = str(feed_task_id or task_id or "").strip()
    intent_norm = _normalize_chase_feed_intent(feed_intent) if feed_intent is not None else None
    market_type_norm = str(market_type or "FUTURES").strip().upper() or "FUTURES"
    subscribed_price_types = set()

    async def _ensure_subscription(price_type):
        price_type_norm = str(price_type or "").strip().upper()
        if price_type_norm not in {"BEST_BID", "BEST_ASK"} or price_type_norm in subscribed_price_types:
            return
        await feed.subscribe(
            exchange,
            symbol,
            task_id=owner_task_id,
            market_type=market_type_norm,
            intent=intent_norm,
            price_type=price_type_norm,
            account_name=account_name,
            price_env=price_env,
        )
        subscribed_price_types.add(price_type_norm)

    async def _reference_price_provider(provider_side=None):
        price_type = _chase_reference_price_type_for_side(provider_side or side)
        await _ensure_subscription(price_type)
        price = await feed.get_price_by_type(
            exchange,
            symbol,
            price_type=price_type,
            task_id=owner_task_id,
            mode=intent_norm,
            market_type=market_type_norm,
            account_name=account_name,
            price_env=price_env,
        )
        try:
            return float(price or 0.0)
        except Exception:
            return 0.0

    async def _cleanup():
        for price_type in list(subscribed_price_types):
            try:
                await feed.unsubscribe(
                    exchange,
                    symbol,
                    task_id=owner_task_id,
                    market_type=market_type_norm,
                    price_type=price_type,
                    account_name=account_name,
                    price_env=price_env,
                )
            except Exception:
                pass
        subscribed_price_types.clear()

    await _ensure_subscription(_chase_reference_price_type_for_side(side))
    return _reference_price_provider, _cleanup

async def execute_order(
    exchange: str, client, symbol: str, side: str, action: str, amount: float,
    mode: str = 'MARKET', market_type: str = 'FUTURES',
    timeout: int = 600, timeout_behavior: str = 'CANCEL',
    step_size: str = "0", tick_size: str = "0",
    task_id: str = "unknown", cancel_event: asyncio.Event = None,
    chase_interval: float = 1.0,
    limit_price: float = 0.0,
    time_in_force: str = '',
    quote_amount: float = 0.0,
    reference_price: float = 0.0,
    reference_price_provider=None,
    feed_task_id=None,
    feed_intent=None,
    account_name=None,
    reference_symbol=None,
    price_env=None,
    order_update=None,
    fill_update=None,
) -> (float, float):
    check_order_outcome()
    try:
        adapter = None
        original_symbol = symbol
        try:
            adapter = await get_exchange_adapter(exchange, market_type=market_type)
        except ValueError as e:
            dlog(task_id, log_message('order_driver.execute_order_04', f"{e}"))
            raise

        if client:
            adapter.client = client
        else:
            await adapter.init_client()

        market_info = None
        driver_amount = amount
        driver_step_size = step_size
        contract_quantity = getattr(adapter, "uses_contract_order_quantity", False) is True
        try:
            market_info = await get_task_market_info(adapter, symbol, account_name=account_name)
            symbol = market_info.get("symbol") or symbol
            if market_info.get("tick_size"):
                tick_size = market_info["tick_size"]
            if market_info.get("step_size"):
                step_size = market_info["step_size"]
            if contract_quantity:
                driver_step_size = market_info["driver_step_size"]
                driver_amount = get_contract_order_quantity(adapter, amount, market_info)
            else:
                driver_step_size = get_driver_step_size(adapter, market_info)
                driver_amount = coin_to_driver_quantity(adapter, amount, market_info)
        except Exception:
            if contract_quantity:
                raise
            market_info = None
            driver_amount = amount
            driver_step_size = step_size

        if contract_quantity and cancel_event and cancel_event.is_set():
            return build_order_execution_result(0.0, 0.0)

        if market_info:
            dlog(task_id, log_message('order_driver.execute_order_03', f"{exchange}", f"{symbol}", f"{side}", f"{amount}", f"{mode}"))
        else:
            dlog(task_id, log_message('order_driver.execute_order_02', f"{exchange}", f"{symbol}", f"{side}", f"{amount}", f"{mode}"))

        def _to_float(v, default=0.0):
            try:
                return float(v)
            except (TypeError, ValueError):
                return default

        def _consume_adapter_execution_report():
            consumer = getattr(adapter, "consume_last_execution_report", None)
            if not callable(consumer):
                return {"execution_identity": "", "fills": []}
            try:
                report = consumer()
            except Exception:
                return {"execution_identity": "", "fills": []}
            return report if isinstance(report, dict) else {"execution_identity": "", "fills": []}

        def _convert_report_fills_to_coin(fills):
            result = []
            if not isinstance(fills, list):
                return result
            for fill in fills:
                if not isinstance(fill, dict):
                    continue
                item = deepcopy(fill)
                for qty_key in ("qty", "filled_qty", "filled", "amount", "actual_qty"):
                    if qty_key not in item:
                        continue
                    qty_value = _to_float(item.get(qty_key), 0.0)
                    if qty_value <= 0:
                        continue
                    item[qty_key] = (
                        driver_to_coin_quantity(adapter, qty_value, market_info)
                        if market_info
                        else qty_value
                    )
                    break
                result.append(item)
            return result

        def _extract_fill_snapshot(order):
            if not isinstance(order, dict):
                return 0.0, 0.0

            info = order.get('info')
            info = info if isinstance(info, dict) else {}

            filled_qty = payload_filled_driver(order)
            if filled_qty <= 0:
                filled_coin = payload_filled_coin(order, market_info=market_info)
                if filled_coin > 0:
                    filled_qty = (
                        coin_to_driver_quantity(adapter, filled_coin, market_info)
                        if market_info
                        else filled_coin
                    )

            avg_price = _to_float(order.get('average') or order.get('avg_price'), 0.0)
            if avg_price <= 0:
                for key in ('avgPx', 'avgPrice', 'average', 'priceAvg', 'fillPrice', 'fill_price', 'avg_deal_price'):
                    avg_price = _to_float(info.get(key), 0.0)
                    if avg_price > 0:
                        break

            if avg_price <= 0 and filled_qty > 0:
                cost_val = _to_float(
                    order.get('cost')
                    or info.get('cummulativeQuoteQty')
                    or info.get('cumExecValue')
                    or info.get('cumQuote')
                    or info.get('quoteVolume')
                    or info.get('filledTotal')
                    or info.get('filled_total'),
                    0.0,
                )
                if cost_val > 0:
                    avg_qty = (
                        driver_to_coin_quantity(adapter, filled_qty, market_info)
                        if market_info
                        else filled_qty
                    )
                    if avg_qty > 0:
                        avg_price = cost_val / avg_qty

            fills = order.get('fills')
            if isinstance(fills, list) and fills:
                total_qty = 0.0
                total_value = 0.0
                for fill in fills:
                    if not isinstance(fill, dict):
                        continue
                    fill_qty = _to_float(fill.get('amount') or fill.get('qty') or fill.get('size'), 0.0)
                    fill_price = _to_float(fill.get('price') or fill.get('avgPx') or fill.get('avgPrice'), 0.0)
                    if fill_qty <= 0 or fill_price <= 0:
                        continue
                    total_qty += fill_qty
                    total_value += fill_qty * fill_price
                if total_qty > 0:
                    if filled_qty <= 0:
                        filled_qty = total_qty
                    if avg_price <= 0 and total_value > 0 and abs(total_qty - filled_qty) <= max(1e-12, filled_qty * 1e-9):
                        avg_price = total_value / total_qty

            return filled_qty, avg_price

        tif = str(time_in_force or '').strip().upper()
        if tif in {'POST_ONLY', 'POSTONLY', 'GTX'}:
            tif = 'PO'
        px = _to_float(limit_price, 0.0)

        if mode == 'MARKET':
            await dispatch_prepared_market(
                adapter=adapter, symbol=symbol, side=side, action=action,
                amount=amount, quote_amount=quote_amount, reference_price=reference_price,
                limit_price=px, time_in_force=tif,
                **({"order_market_info": market_info} if contract_quantity else {}),
            )

        if mode == 'MARKET' and (
            str(market_type).upper() == 'SPOT' or getattr(adapter, 'single_market_execution', False) or (px > 0 and tif in {'IOC', 'FOK'})
        ):
            return await execute_market_order(
                adapter=adapter, symbol=symbol, side=side, action=action,
                amount=amount, market_info=market_info, quote_amount=quote_amount,
                reference_price=reference_price, limit_price=px, time_in_force=tif,
                cancel_event=cancel_event, task_id=task_id,
                extract_fill_snapshot=_extract_fill_snapshot, order_update=order_update,
            )

        execute_kwargs = {
            "symbol": symbol,
            "side": side,
            "action": action,
            "amount": driver_amount,
            "mode": mode,
            "timeout": timeout,
            "timeout_behavior": timeout_behavior,
            "step_size": driver_step_size,
            "tick_size": tick_size,
            "task_id": task_id,
            "cancel_event": cancel_event,
            "chase_interval": chase_interval,
        }
        if contract_quantity or str(mode or "").strip().upper() == "LIMIT_CHASE":
            execute_kwargs["order_market_info"] = market_info
        priced_fill = (0.0, 0.0) if str(mode or "").strip().upper() == "LIMIT_CHASE" else None
        if priced_fill is not None:
            def report_filled_quantity(filled_driver, priced_driver, priced_value):
                nonlocal priced_fill
                if market_info:
                    filled_coin = driver_to_coin_quantity(adapter, filled_driver, market_info)
                    priced_coin = driver_to_coin_quantity(adapter, priced_driver, market_info)
                else:
                    filled_coin, priced_coin = filled_driver, priced_driver
                coin_value = priced_value * priced_coin / priced_driver if priced_driver else 0.0
                priced_fill = (priced_coin, coin_value)
                if callable(fill_update):
                    fill_update(filled_coin, priced_coin, coin_value)

            execute_kwargs["fill_update"] = report_filled_quantity
        if str(market_type or "").strip().upper() == "SPOT":
            execute_kwargs["quote_amount"] = quote_amount
            execute_kwargs["reference_price"] = reference_price
        cleanup_reference_provider = None
        effective_reference_price_provider = reference_price_provider
        if str(mode or "").strip().upper() == "LIMIT_CHASE" and not callable(effective_reference_price_provider):
            feed_symbol = reference_symbol or original_symbol or symbol
            effective_reference_price_provider, cleanup_reference_provider = await _prepare_limit_chase_reference_provider(
                exchange=exchange,
                symbol=feed_symbol,
                side=side,
                market_type=market_type,
                task_id=task_id,
                feed_task_id=feed_task_id,
                feed_intent=feed_intent,
                account_name=account_name or getattr(adapter, "account_name", None),
                price_env=price_env,
            )
        if callable(effective_reference_price_provider):
            execute_kwargs["reference_price_provider"] = effective_reference_price_provider

        try:
            try:
                raw_result = await adapter.execute_order(**execute_kwargs)
                filled_driver, avg_price = raw_result
            except OrderOutcomeUnknown as exc:
                if market_info and exc.quantity > 0 and not exc.quantity_in_coin:
                    exc.quantity = driver_to_coin_quantity(adapter, exc.quantity, market_info)
                    exc.quantity_in_coin = True
                raise
            except (FillEvidenceError, OrderExecutionCancelled):
                raise
            except (Exception, asyncio.CancelledError) as exc:
                if not is_confirmed_rejection(exc):
                    raise unknown_order() from exc
                raise
            adapter_report = _consume_adapter_execution_report()
            execution_identity = (
                getattr(raw_result, "execution_identity", "")
                or adapter_report.get("execution_identity")
            )
            execution_fills = getattr(raw_result, "fills", None) or adapter_report.get("fills") or []
            if market_info:
                return build_order_execution_result(
                    driver_to_coin_quantity(adapter, filled_driver, market_info),
                    avg_price,
                    execution_identity=execution_identity,
                    fills=_convert_report_fills_to_coin(execution_fills),
                    priced_fill=priced_fill,
                )
            return build_order_execution_result(
                filled_driver,
                avg_price,
                execution_identity=execution_identity,
                fills=execution_fills,
                priced_fill=priced_fill,
            )
        finally:
            if cleanup_reference_provider:
                await cleanup_reference_provider()
            
    except FillEvidenceError:
        raise
    except Exception as e:
        # Recognize known business errors and map them to frontend messages.
        # Propagate these errors without a traceback or a zero result.
        if frontend_i18n_keys(e):
            raise
        err_str = frontend_i18n_error_text(e).lower()
        
        # 1. Match specific message rules first.
        if "notional" in err_str and "smaller than" in err_str:
            raise Exception(fi18n('ui.backend.text.order_driver_execute_order_004', {}))
            
        map_simple = {
            "insufficient": fi18n('ui.backend.text.order_failed_insufficient_balance'),
            "margin": fi18n('ui.backend.text.order_failed_insufficient_margin'),
            "reduce only": fi18n('ui.backend.text.order_driver_execute_order_005'),
            "immediately trigger": fi18n('ui.backend.text.order_driver_execute_order_006'),
            "size too small": fi18n('ui.backend.text.order_driver_execute_order_007'),
            "zero size": fi18n('ui.backend.text.order_driver_execute_order_008')
        }
        
        for k, v in map_simple.items():
            if k in err_str:
                raise Exception(v)

        # 2. Propagate other allowlisted errors unchanged.
        known_errors = [
            "notional",           # Fallback
            "minimum value",      
            "invalid price",      
            "deviates too much",  
            "risk is high",       
            "45121",              
            "bitget",             
            "refused",            
            "reject",
            "leverage",           
            "exceeded"            
        ]
        
        if any(x in err_str for x in known_errors):
            # Let the strategy display the specific error.
            raise e 
            
        dlog(task_id, log_message('order_driver.execute_order_01', f"{e}"))
        raise



