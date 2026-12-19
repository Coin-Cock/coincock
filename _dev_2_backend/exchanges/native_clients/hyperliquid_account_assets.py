
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
import importlib
import json

from exchanges.utils import dlog


def _extract_hyperliquid_action_error(response) -> str:
    if not isinstance(response, dict):
        return fi18n('ui.backend.text.hyperliquid_account_assets_extract_hyperliquid_action_error_001')

    status_text = str(response.get("status") or "").strip().lower()
    if status_text == "ok":
        response_payload = response.get("response")
        if isinstance(response_payload, dict):
            data_payload = response_payload.get("data")
            if isinstance(data_payload, dict):
                statuses = data_payload.get("statuses")
                if isinstance(statuses, list):
                    for status_item in statuses:
                        if not isinstance(status_item, dict):
                            continue
                        error_text = str(status_item.get("error") or "").strip()
                        if error_text:
                            return error_text
        return ""

    for key in ("error", "msg", "message", "detail"):
        error_text = str(response.get(key) or "").strip()
        if error_text:
            return error_text
    response_payload = response.get("response")
    if isinstance(response_payload, str):
        response_text = response_payload.strip()
        if response_text:
            return response_text
    if isinstance(response_payload, dict):
        for key in ("error", "msg", "message", "detail"):
            error_text = str(response_payload.get(key) or "").strip()
            if error_text:
                return error_text
        response_type = str(response_payload.get("type") or "").strip().lower()
        if response_type and response_type != "default":
            return response_type
    try:
        return json.dumps(response, ensure_ascii=False, separators=(",", ":"))
    except Exception:
        return fi18n('ui.backend.text.hyperliquid_account_assets_extract_hyperliquid_action_error_002')


def _assert_hyperliquid_action_ok(response, *, action_label: str):
    error_text = _extract_hyperliquid_action_error(response)
    if error_text:
        raise Exception(fi18n('ui.backend.text.hyperliquid_account_assets_assert_hyperliquid_action_ok_001', {'p0': str(action_label), 'p1': str(error_text)}))
    if not isinstance(response, dict) or str(response.get("status") or "").strip().lower() != "ok":
        raise Exception(fi18n('ui.backend.text.hyperliquid_account_assets_assert_hyperliquid_action_ok_002', {'p0': str(action_label)}))
    return response


class HyperliquidAccountAssetsMixin:
    def _signing_sdk(self):
        return importlib.import_module("hyperliquid.utils.signing")

    async def _execute_hyperliquid_action(self, func, *args, action_label: str, **kwargs):
        response = await self._call_with_rate_limit_retry(func, *args, **kwargs)
        return _assert_hyperliquid_action_ok(response, action_label=action_label)

    async def get_earn_positions(self):
        info = await self._call(self._ensure_info)
        user = str(self._derive_user_address() or "").strip()
        if not user:
            raise Exception(fi18n('ui.backend.text.hyperliquid_account_assets_get_user_abstraction_mode_001'))

        user_state = await self._call_with_rate_limit_retry(
            info.post,
            "/info",
            {"type": "borrowLendUserState", "user": user},
            label="borrowLendUserState",
        )

        reserve_states = {}
        try:
            reserve_states = await self._call_with_rate_limit_retry(
                info.post,
                "/info",
                {"type": "allBorrowLendReserveStates"},
                label="allBorrowLendReserveStates",
            )
        except Exception as exc:
            dlog("FUND", log_message('exchanges_native_clients_hyperliquid_account_assets.get_earn_positions_01', f"{user}", f"{exc}"))

        spot_meta = {}
        try:
            spot_meta = await self._call_with_rate_limit_retry(info.spot_meta, label="spotMeta")
        except Exception:
            spot_meta = {}
        return {
            "userState": user_state,
            "reserveStates": reserve_states,
            "spotMeta": spot_meta,
        }

    async def redeem_earn(self, token, amount):
        token_text = str(token or "").strip()
        if not token_text:
            raise Exception(fi18n('ui.backend.text.hyperliquid_account_assets_redeem_earn_001'))
        _, amount_text = self._normalize_positive_number_text(amount, field_name=fi18n('ui.backend.text.binance_account_assets_redeem_flexible_earn_003'))
        exchange = await self._call(self._ensure_exchange)
        timestamp = self._signing_sdk().get_timestamp_ms()
        expires_after = timestamp + getattr(self, "SIGNED_ACTION_EXPIRES_AFTER_MS", 60_000)
        action = {
            "type": "borrowLend",
            "operation": "withdraw",
            "token": int(token_text),
            "amount": amount_text,
        }
        signature = self._signing_sdk().sign_l1_action(
            exchange.wallet,
            action,
            getattr(exchange, "vault_address", None),
            timestamp,
            expires_after,
            str(getattr(exchange, "base_url", "") or "") == self._sdk()[3].MAINNET_API_URL,
        )
        payload = {
            "action": action,
            "nonce": timestamp,
            "signature": signature,
            "vaultAddress": getattr(exchange, "vault_address", None),
            "expiresAfter": expires_after,
        }
        return await self._execute_hyperliquid_action(
            exchange.post,
            "/exchange",
            payload,
            action_label=fi18n('ui.backend.text.hyperliquid_account_assets_redeem_earn_002'),
            label="borrowLend",
        )
