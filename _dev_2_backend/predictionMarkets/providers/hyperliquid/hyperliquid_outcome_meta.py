from __future__ import annotations

import requests

from main_app.frontend_i18n import frontend_i18n as fi18n


HYPERLIQUID_INFO_URLS = {
    "mainnet": "https://api.hyperliquid.xyz/info",
    "testnet": "https://api.hyperliquid-testnet.xyz/info",
}
HYPERLIQUID_OUTCOME_META_TIMEOUT_SECONDS = 10.0


def fetch_hyperliquid_outcome_meta(environment: str = "mainnet") -> dict:
    normalized_environment = str(environment or "").strip().lower()
    if normalized_environment not in HYPERLIQUID_INFO_URLS:
        raise ValueError(fi18n("ui.backend.text.hl_outcome_meta_environment_invalid"))

    try:
        response = requests.post(
            HYPERLIQUID_INFO_URLS[normalized_environment],
            json={"type": "outcomeMeta"},
            timeout=HYPERLIQUID_OUTCOME_META_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        raise ValueError(
            fi18n("ui.backend.text.hl_outcome_meta_fetch_failed", {"p0": str(exc)})
        ) from exc

    if not isinstance(payload, dict) or not isinstance(payload.get("outcomes"), list):
        raise ValueError(fi18n("ui.backend.text.hl_outcome_meta_empty"))

    return {
        "provider_id": "hyperliquid",
        "environment": normalized_environment,
        "outcome_meta": payload,
    }
