"""Read the submitted credential's withdrawal permissions before account creation."""

import asyncio

from .binance_client import BinanceNativeClient
from .bitget_client import BitgetNativeClient
from .bybit_client import BybitNativeClient
from .okx_client import OKXNativeClient


def _contains_permission(permissions, withdrawal):
    if not isinstance(permissions, list) or any(
        not isinstance(permission, str) or not permission.strip() for permission in permissions
    ):
        return None
    return withdrawal in permissions


async def _binance(client):
    if client.demo:
        # Authenticate against the isolated demo environment, which holds only virtual funds.
        result = await client._signed_request("/fapi/v3/account")
        return False if isinstance(result.get("assets"), list) else None

    result = await client._wallet_signed_request("/sapi/v1/account/apiRestrictions")
    enabled = result.get("enableWithdrawals")
    return enabled if isinstance(enabled, bool) else None


async def _okx(client):
    response = await client._call(client._ensure_account().get_account_config)
    if response.get("code") != "0" or len(response.get("data") or []) != 1:
        return None
    permissions = response["data"][0].get("perm")
    if isinstance(permissions, str):
        return _contains_permission([item.strip() for item in permissions.split(",")], "withdraw")
    return None


async def _bybit(client):
    response = await client._call(client._ensure_session().get_api_key_information)
    if response.get("retCode") != 0:
        return None
    result = response["result"]
    if result.get("apiKey") != client.api_key:
        return None
    return _contains_permission(result["permissions"].get("Wallet"), "Withdraw")


async def _bitget(client):
    # Classic and Unified are separate account products with distinct permission names.
    requests = (
        ("/api/v2/spot/account/info", "authorities", "wwow"),
        ("/api/v3/account/info", "permissions", "withdraw"),
    )
    responses = await asyncio.gather(
        *(client._request_private("GET", path) for path, _, _ in requests),
        return_exceptions=True,
    )
    results = []
    for (_, field, withdrawal), response in zip(requests, responses):
        if isinstance(response, dict) and response.get("code") == "00000":
            account = response.get("data")
            if isinstance(account, dict):
                results.append(_contains_permission(account.get(field), withdrawal))
    if True in results:
        return True
    if results and all(result is False for result in results):
        return False
    return None


_CHECKS = {
    "binance": (BinanceNativeClient, _binance),
    "okx": (OKXNativeClient, _okx),
    "bybit": (BybitNativeClient, _bybit),
    "bitget": (BitgetNativeClient, _bitget),
}


async def check_api_withdrawal_permission(exchange_id, credentials, *, demo):
    client_class, check = _CHECKS[exchange_id]
    client = client_class(demo=demo, **credentials)
    try:
        return await asyncio.wait_for(check(client), timeout=8)
    finally:
        await client.close()
