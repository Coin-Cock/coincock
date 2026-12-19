"""Account asset balances for the position-data page."""

from __future__ import annotations
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_modules.position_stats_fiat_value import POSITION_STATS_ALL_VALUE_UNIT_SYMBOLS


import math
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Iterable, List, Optional


DECIMAL_ZERO = Decimal("0")

POSITION_BALANCE_ACCOUNT_CONFIG: Dict[str, Dict[str, str]] = {
    "binance": {
        "account_type": "usdt_futures",
        "account_type_label": fi18n('ui.backend.text.module_position_account_balances_text_001'),
    },
    "bn": {
        "account_type": "usdt_futures",
        "account_type_label": fi18n('ui.backend.text.module_position_account_balances_text_001'),
    },
    "okx": {
        "account_type": "trading",
        "account_type_label": fi18n('ui.backend.text.account_type_trading'),
    },
    "bybit": {
        "account_type": "unified",
        "account_type_label": fi18n('ui.backend.text.account_type_unified_trading'),
    },
    "bitget": {
        "account_type": "usdt_futures",
        "account_type_label": fi18n('ui.backend.text.module_position_account_balances_text_001'),
    },
    "gateio": {
        "account_type": "usdt_perp",
        "account_type_label": fi18n('ui.backend.text.module_position_account_balances_text_002'),
    },
    "gate": {
        "account_type": "usdt_perp",
        "account_type_label": fi18n('ui.backend.text.module_position_account_balances_text_002'),
    },
}


def _client_from_adapter(adapter_or_client: Any) -> Any:
    return getattr(adapter_or_client, "client", None) or adapter_or_client


def _to_plain(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {key: _to_plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_to_plain(item) for item in value]

    for method_name in ("to_dict", "model_dump"):
        method = getattr(value, method_name, None)
        if callable(method):
            try:
                return _to_plain(method())
            except TypeError:
                continue

    public_attrs = {}
    for key in dir(value):
        if key.startswith("_"):
            continue
        try:
            item = getattr(value, key)
        except Exception:
            continue
        if callable(item):
            continue
        public_attrs[key] = _to_plain(item)
    return public_attrs


def _rows_from_payload(payload: Any) -> List[Any]:
    plain = _to_plain(payload)
    if isinstance(plain, list):
        return plain
    if isinstance(plain, dict):
        data = plain.get("data")
        if isinstance(data, list):
            return data
        result = plain.get("result")
        if isinstance(result, dict) and isinstance(result.get("list"), list):
            return result["list"]
        if isinstance(plain.get("list"), list):
            return plain["list"]
        return [plain]
    return []


def _decimal_from_value(value: Any) -> Optional[Decimal]:
    if value in (None, ""):
        return None
    if isinstance(value, dict):
        for key in ("total", "balance", "available", "availableBalance", "equity", "accountEquity"):
            nested = _decimal_from_value(value.get(key))
            if nested is not None:
                return nested
        return None
    try:
        decimal_value = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not decimal_value.is_finite():
        return None
    return decimal_value


def _first_decimal(row: Dict[str, Any], keys: Iterable[str]) -> Optional[Decimal]:
    for key in keys:
        value = _decimal_from_value(row.get(key))
        if value is not None:
            return value
    return None


def _decimal_to_text(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _decimal_to_float(value: Decimal) -> float:
    try:
        numeric = float(value)
    except Exception:
        return 0.0
    if not math.isfinite(numeric):
        return 0.0
    return numeric


def _build_balance_row(
    *,
    asset: str,
    amount: Optional[Decimal],
    available_amount: Optional[Decimal],
    account_config: Dict[str, str],
    updated_at: str,
    scene: str,
) -> Optional[Dict[str, Any]]:
    normalized_asset = str(asset or "").strip().upper()
    if not normalized_asset or (amount in (None, DECIMAL_ZERO) and available_amount in (None, DECIMAL_ZERO)):
        return None
    account_type_label = account_config["account_type_label"]
    return {
        "asset": normalized_asset,
        "total_amount": _decimal_to_float(amount) if amount is not None else None,
        "total_amount_text": _decimal_to_text(amount) if amount is not None else "",
        "available_amount": _decimal_to_float(available_amount) if available_amount is not None else None,
        "available_amount_text": _decimal_to_text(available_amount) if available_amount is not None else "",
        "account_type": account_config["account_type"],
        "account_type_label": account_type_label,
        "updated_at": updated_at,
        "updated_scene": str(scene or "").strip(),
    }


def _current_value_unit_symbols() -> set[str]:
    from main_modules.module_position_stats import current_account_balance_value_unit_symbols

    return current_account_balance_value_unit_symbols()


def select_account_balance_amounts(rows, value_unit_symbols):
    result = []
    for row in rows:
        prefix = "available" if row["asset"] in value_unit_symbols else "total"
        amount = row[f"{prefix}_amount"]
        result.append({
            **row,
            "amount": amount,
            "amount_text": row[f"{prefix}_amount_text"],
        })
    return result


async def _fetch_binance_balances(client: Any, config: Dict[str, str], *, updated_at: str, scene: str) -> List[Dict[str, Any]]:
    fetcher = getattr(client, "futures_account_balance_v3", None)
    if not callable(fetcher):
        raise AttributeError(fi18n('ui.backend.text.module_position_account_balances_fetch_binance_balances_001'))
    rows = _rows_from_payload(await fetcher())
    result = []
    for row in rows:
        plain = _to_plain(row)
        if not isinstance(plain, dict):
            continue
        asset = str(plain.get("asset") or "").strip().upper()
        result.append(
            _build_balance_row(
                asset=asset,
                amount=_first_decimal(plain, ("balance", "crossWalletBalance")),
                available_amount=_first_decimal(plain, ("availableBalance",)),
                account_config=config,
                updated_at=updated_at,
                scene=scene,
            )
        )
    return [row for row in result if row]


async def _fetch_okx_balances(client: Any, config: Dict[str, str], *, updated_at: str, scene: str) -> List[Dict[str, Any]]:
    balance = _to_plain(await client.fetch_balance())
    totals = balance.get("total") if isinstance(balance, dict) else {}
    if not isinstance(totals, dict):
        totals = {}
    result = []
    for asset, amount in totals.items():
        result.append(
            _build_balance_row(
                asset=asset,
                amount=_decimal_from_value(amount),
                available_amount=_decimal_from_value((balance.get("free") or {}).get(asset)),
                account_config=config,
                updated_at=updated_at,
                scene=scene,
            )
        )
    return [row for row in result if row]


async def _fetch_bybit_balances(client: Any, config: Dict[str, str], *, updated_at: str, scene: str) -> List[Dict[str, Any]]:
    session = client._ensure_session(with_auth=True)
    response = await client._call(session.get_wallet_balance, accountType="UNIFIED")
    rows = _rows_from_payload(response)
    coins = []
    for item in rows:
        if isinstance(item, dict):
            coins.extend(item.get("coin") or [])
    coin_rows = [plain for coin in coins if isinstance(plain := _to_plain(coin), dict)]
    available_assets = sorted({
        str(coin.get("coin") or "").strip().upper()
        for coin in coin_rows
        if str(coin.get("coin") or "").strip().upper() in POSITION_STATS_ALL_VALUE_UNIT_SYMBOLS
    })
    available_amounts = {}
    for offset in range(0, len(available_assets), 20):
        batch = available_assets[offset:offset + 20]
        available_response = _to_plain(await client._call(
            session.get_transferable_amount,
            coinName=",".join(batch),
        ))
        available_amounts.update(available_response["result"]["availableWithdrawalMap"])
    result = []
    for plain in coin_rows:
        asset = str(plain.get("coin") or "").strip().upper()
        result.append(
            _build_balance_row(
                asset=asset,
                amount=_first_decimal(plain, ("walletBalance", "equity", "usdValue")),
                available_amount=(
                    _decimal_from_value(available_amounts[asset])
                    if asset in POSITION_STATS_ALL_VALUE_UNIT_SYMBOLS else None
                ),
                account_config=config,
                updated_at=updated_at,
                scene=scene,
            )
        )
    return [row for row in result if row]


async def _fetch_bitget_balances(client: Any, config: Dict[str, str], *, updated_at: str, scene: str) -> List[Dict[str, Any]]:
    response = await client._call(client._ensure_account_api().accounts, {"productType": "USDT-FUTURES"})
    rows = _rows_from_payload(response)
    result = []
    for row in rows:
        plain = _to_plain(row)
        if not isinstance(plain, dict):
            continue
        asset = str(plain.get("marginCoin") or plain.get("coin") or plain.get("asset") or "").strip().upper()
        result.append(
            _build_balance_row(
                asset=asset,
                amount=_first_decimal(plain, ("accountEquity", "equity", "total")),
                available_amount=_first_decimal(plain, ("available",)),
                account_config=config,
                updated_at=updated_at,
                scene=scene,
            )
        )
    return [row for row in result if row]


async def _fetch_gateio_balances(client: Any, config: Dict[str, str], *, updated_at: str, scene: str) -> List[Dict[str, Any]]:
    response = await client._call_read_with_retry(client._ensure_futures_api().list_futures_accounts, "usdt")
    plain = _to_plain(response)
    if not isinstance(plain, dict):
        return []
    asset = str(plain.get("currency") or "USDT").strip().upper()
    return [
        row
        for row in [
            _build_balance_row(
                asset=asset,
                amount=_first_decimal(plain, ("total", "balance", "accountValue")),
                available_amount=_first_decimal(plain, ("available",)),
                account_config=config,
                updated_at=updated_at,
                scene=scene,
            )
        ]
        if row
    ]


async def fetch_account_asset_balances(
    exchange: str,
    adapter_or_client: Any,
    *,
    updated_at: str,
    scene: str,
) -> List[Dict[str, Any]]:
    normalized_exchange = str(exchange or "").strip().lower()
    config = POSITION_BALANCE_ACCOUNT_CONFIG.get(normalized_exchange)
    if not config:
        return []

    client = _client_from_adapter(adapter_or_client)
    if normalized_exchange in {"binance", "bn"}:
        rows = await _fetch_binance_balances(client, config, updated_at=updated_at, scene=scene)
    elif normalized_exchange == "okx":
        rows = await _fetch_okx_balances(client, config, updated_at=updated_at, scene=scene)
    elif normalized_exchange == "bybit":
        rows = await _fetch_bybit_balances(client, config, updated_at=updated_at, scene=scene)
    elif normalized_exchange == "bitget":
        rows = await _fetch_bitget_balances(client, config, updated_at=updated_at, scene=scene)
    elif normalized_exchange in {"gateio", "gate"}:
        rows = await _fetch_gateio_balances(client, config, updated_at=updated_at, scene=scene)
    else:
        rows = []

    return sorted(
        select_account_balance_amounts(rows, _current_value_unit_symbols()),
        key=lambda row: str(row.get("asset") or ""),
    )


async def fetch_bucket_account_asset_balances(
    exchange, account, market_type, adapter, *, get_adapter, updated_at, scene,
):
    """查询分区所需的共享账户余额，不开启另一个展示分区。"""
    if market_type not in {"SPOT", "FUTURES"} or exchange not in POSITION_BALANCE_ACCOUNT_CONFIG:
        return []
    if market_type == "SPOT" and exchange in {"binance", "bn", "bitget"}:
        balance_adapter = await get_adapter(exchange, account, market_type="FUTURES")
        try:
            await balance_adapter.init_client()
            return await fetch_account_asset_balances(
                exchange, balance_adapter, updated_at=updated_at, scene=scene,
            )
        finally:
            await balance_adapter.close_client()
    return await fetch_account_asset_balances(
        exchange, adapter, updated_at=updated_at, scene=scene,
    )
