"""Read the selected X developer account's API credit balance."""

from decimal import Decimal
import math
from typing import Any

import aiohttp

from twitter_monitor.twitter_monitor_store import twitter_monitor_store


def _read_amount(value: Any) -> Decimal | None:
    if type(value) not in (int, float) or not math.isfinite(value):
        return None
    return Decimal(str(value))


async def fetch_twitter_account_balance(twitter_account_id: str) -> float:
    account = twitter_monitor_store.get_twitter_account(twitter_account_id)
    if account is None:
        raise KeyError("twitter_account_not_found")
    bearer_token = twitter_monitor_store.get_twitter_account_bearer_token(account)
    if not bearer_token:
        raise ValueError("twitter_account_bearer_token_required")

    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as session:
            async with session.get(
                "https://api.x.com/2/usage/credits",
                headers={"Authorization": f"Bearer {bearer_token}"},
                allow_redirects=False,
            ) as response:
                if response.status != 200:
                    raise RuntimeError("twitter_monitor_account_balance_unavailable")
                payload = await response.json()
    except (aiohttp.ClientError, TimeoutError, ValueError) as exc:
        raise RuntimeError("twitter_monitor_account_balance_unavailable") from exc

    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        raise RuntimeError("twitter_monitor_account_balance_unavailable")
    total = _read_amount(data.get("total_balance"))
    if total is None:
        raise RuntimeError("twitter_monitor_account_balance_unavailable")
    if total == 0:
        # X clamps the spendable total to zero even when the account is overdrawn.
        prepaid = _read_amount(data.get("prepaid_balance"))
        free = _read_amount(data.get("free_balance"))
        if prepaid is not None and free is not None:
            total = min(total, prepaid + free)
    return float(total)
