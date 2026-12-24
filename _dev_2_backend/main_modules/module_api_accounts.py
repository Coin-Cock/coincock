"""API account management with encrypted credential storage."""

from __future__ import annotations

from main_app.log_text import log_message
import base64
from copy import deepcopy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import threading
from typing import Any, Dict, List, Optional

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field

from exchanges.utils import dlog
from main_app.atomic_json import DirectorySyncError, write_json_atomically
from main_app.frontend_i18n import frontend_i18n as fi18n
from main_app.two_step_verification import require_two_step


API_ACCOUNTS_VERSION = 1
API_ACCOUNTS_PATH = Path(__file__).resolve().parents[1] / "data" / "api_accounts.json"
API_CREDENTIALS_KEY_PATH = Path.home() / ".trading_bot" / "api_accounts_storage.key"
API_ACCOUNT_ID_RE = re.compile(r"^[a-z0-9_]+$")
API_ACCOUNT_SELECTOR_ID_RE = re.compile(r"^[a-z0-9_:-]+/[a-z0-9_:-]+$")
API_ACCOUNT_FIELD_MASK_MAX_VISIBLE = 4
API_ACCOUNT_TRANSPORT_KEY_BYTES = 32

EXCHANGE_SELECTOR_ID_MAP = {
    "gate": "gateio",
}
SELECTOR_EXCHANGE_ID_MAP = {
    "gateio": "gate",
}

ACCOUNT_TYPE_BY_EXCHANGE = {
    "polymarket": "PREDICTION_MARKET",
}

API_ACCOUNT_FIELDS_BY_EXCHANGE = {
    "binance": {
        "required": ("apiKey", "secretKey"),
        "config_map": {"apiKey": "api_key", "secretKey": "secret_key"},
    },
    "okx": {
        "required": ("passphrase", "apiKey", "secretKey"),
        "config_map": {"passphrase": "password", "apiKey": "api_key", "secretKey": "secret_key"},
    },
    "bybit": {
        "required": ("apiKey", "apiSecret"),
        "config_map": {"apiKey": "api_key", "apiSecret": "secret_key"},
    },
    "bitget": {
        "required": ("passphrase", "apiKey", "secretKey"),
        "config_map": {"passphrase": "password", "apiKey": "api_key", "secretKey": "secret_key"},
    },
    "gate": {
        "required": ("key", "secret"),
        "config_map": {"key": "api_key", "secret": "secret_key"},
    },
    "hyperliquid": {
        "required": ("mainWalletAddress", "apiWalletPrivateKey"),
        "config_map": {
            "mainWalletAddress": "api_key",
            "apiWalletPrivateKey": "secret_key",
        },
    },
    "polymarket": {
        "required": ("mainWalletPrivateKey",),
        "config_map": {
            "mainWalletPrivateKey": "private_key",
            "host": "host",
            "chainId": "chain_id",
            "ownerAddress": "owner_address",
            "depositWallet": "deposit_wallet",
            "funder": "funder",
            "signatureType": "signature_type",
            "clobApiKey": "api_key",
            "clobApiSecret": "api_secret",
            "clobApiPassphrase": "api_passphrase",
        },
    },
}

_STATE_LOCK = threading.RLock()
_STORAGE_KEY_LOCK = threading.RLock()
_STORAGE_KEY_CACHE: Optional[bytes] = None
MANAGED_API_KEYS: Dict[str, Dict[str, Dict[str, Any]]] = {}
_TRANSPORT_PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class ApiAccountEncryptedValue(BaseModel):
    nonce: str = ""
    ciphertext: str = ""


class ApiAccountCreateRequest(BaseModel):
    account_id: str = Field(default="", alias="accountId")
    exchange_id: str = Field(default="", alias="exchangeId")
    nickname: str = ""
    is_demo: Optional[bool] = Field(default=None, alias="isDemo")
    encrypted_params: Optional[ApiAccountEncryptedValue] = Field(default=None, alias="encryptedParams")

    class Config:
        populate_by_name = True


class ApiAccountUpdateRequest(BaseModel):
    nickname: Optional[str] = None
    is_demo: Optional[bool] = Field(default=None, alias="isDemo")
    trading_panel_visible: Optional[bool] = Field(default=None, alias="tradingPanelVisible")

    class Config:
        populate_by_name = True


class ApiAccountLayoutRowRequest(BaseModel):
    id: str = ""
    items: List[str] = Field(default_factory=list)
    align: str = "left"


class ApiAccountLayoutRequest(BaseModel):
    rows: List[ApiAccountLayoutRowRequest] = Field(default_factory=list)


router = APIRouter()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64url_decode(value: str) -> bytes:
    normalized = str(value or "").strip()
    if not normalized:
        return b""
    padded = normalized + ("=" * (-len(normalized) % 4))
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def _normalize_exchange_id(value: Any) -> str:
    raw = str(value or "").strip().lower()
    return SELECTOR_EXCHANGE_ID_MAP.get(raw, raw)


def _selector_exchange_id(exchange_id: str) -> str:
    normalized = _normalize_exchange_id(exchange_id)
    return EXCHANGE_SELECTOR_ID_MAP.get(normalized, normalized)


def _normalize_account_id(value: Any) -> str:
    return str(value or "").strip().lower()


def _validate_account_id(value: Any) -> str:
    account_id = _normalize_account_id(value)
    if not account_id or not API_ACCOUNT_ID_RE.fullmatch(account_id):
        raise ValueError(fi18n("ui.backend.text.api_account_id_invalid"))
    return account_id


def _validate_exchange_id(value: Any) -> str:
    exchange_id = _normalize_exchange_id(value)
    if exchange_id not in API_ACCOUNT_FIELDS_BY_EXCHANGE:
        raise ValueError(fi18n("ui.backend.text.api_account_exchange_invalid"))
    return exchange_id


def _normalize_nickname(value: Any, fallback: str) -> str:
    text = str(value or "").strip()
    return text[:48] if text else fallback


def _normalize_selector_id(value: Any) -> str:
    raw = str(value or "").strip().lower()
    if raw.count("/") != 1:
        return ""
    if not API_ACCOUNT_SELECTOR_ID_RE.fullmatch(raw):
        return ""
    exchange_id, account_id = raw.split("/", 1)
    normalized_exchange = _selector_exchange_id(exchange_id)
    normalized_account = _normalize_account_id(account_id)
    if not normalized_exchange or not normalized_account:
        return ""
    return f"{normalized_exchange}/{normalized_account}"


def _selector_id(exchange_id: str, account_id: str) -> str:
    return f"{_selector_exchange_id(exchange_id)}/{_normalize_account_id(account_id)}"


def _ensure_data_dir() -> None:
    API_ACCOUNTS_PATH.parent.mkdir(parents=True, exist_ok=True)


def _empty_state() -> Dict[str, Any]:
    return {"version": API_ACCOUNTS_VERSION, "accounts": [], "layout_rows": []}


class ApiAccountStorageError(HTTPException):
    def __init__(self, code: str, *, errno: Optional[int] = None) -> None:
        super().__init__(status_code=503, detail={"code": code})
        dlog("API", log_message(
            "main_modules_module_api_accounts.storage_error", code, errno if errno is not None else "-",
        ))


def _read_state_unlocked() -> Dict[str, Any]:
    try:
        payload = json.loads(API_ACCOUNTS_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return _empty_state()
    except (json.JSONDecodeError, UnicodeError, RecursionError) as exc:
        raise ApiAccountStorageError("api_accounts_storage_corrupt") from exc
    except OSError as exc:
        raise ApiAccountStorageError("api_accounts_storage_unreadable", errno=exc.errno) from exc

    if (
        not isinstance(payload, dict)
        or type(payload.get("version")) is not int
        or payload["version"] != API_ACCOUNTS_VERSION
        or not isinstance(payload.get("accounts"), list)
        or not isinstance(payload.get("layout_rows"), list)
    ):
        raise ApiAccountStorageError("api_accounts_storage_corrupt")
    for account in payload["accounts"]:
        if (
            not isinstance(account, dict)
            or not isinstance(account.get("account_id"), str)
            or not account["account_id"].strip()
            or not isinstance(account.get("exchange_id"), str)
            or not account["exchange_id"].strip()
            or not isinstance(account.get("encrypted_params"), dict)
        ):
            raise ApiAccountStorageError("api_accounts_storage_corrupt")
    for row in payload["layout_rows"]:
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("items"), list)
            or any(not isinstance(item, str) for item in row["items"])
        ):
            raise ApiAccountStorageError("api_accounts_storage_corrupt")
    return payload


def _write_state_unlocked(state: Dict[str, Any]) -> None:
    try:
        _ensure_data_dir()
        write_json_atomically(API_ACCOUNTS_PATH, state)
    except DirectorySyncError as exc:
        _sync_managed_api_keys_cache_unlocked(state)
        raise ApiAccountStorageError("api_accounts_storage_sync_uncertain", errno=exc.errno) from exc
    except OSError as exc:
        raise ApiAccountStorageError("api_accounts_storage_write_failed", errno=exc.errno) from exc
    except (ValueError, TypeError, RecursionError) as exc:
        raise ApiAccountStorageError("api_accounts_storage_write_failed") from exc


def _ensure_storage_key_dir() -> None:
    API_CREDENTIALS_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(API_CREDENTIALS_KEY_PATH.parent, 0o700)
    except OSError:
        pass


def _read_storage_key_file() -> bytes:
    try:
        raw_value = API_CREDENTIALS_KEY_PATH.read_text(encoding="utf-8").strip()
        decoded = _b64url_decode(raw_value)
    except Exception as exc:
        raise ValueError(fi18n("ui.backend.text.api_account_encryption_key_invalid")) from exc
    if len(decoded) != 32:
        raise ValueError(fi18n("ui.backend.text.api_account_encryption_key_invalid"))
    return decoded


def _create_storage_key_file() -> bytes:
    raw_key = os.urandom(32)
    encoded_key = _b64url_encode(raw_key) + "\n"
    _ensure_storage_key_dir()
    try:
        fd = os.open(str(API_CREDENTIALS_KEY_PATH), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return _read_storage_key_file()
    except OSError as exc:
        raise ValueError(fi18n("ui.backend.text.api_account_encryption_key_invalid")) from exc

    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(encoded_key)
    except Exception as exc:
        try:
            API_CREDENTIALS_KEY_PATH.unlink()
        except OSError:
            pass
        raise ValueError(fi18n("ui.backend.text.api_account_encryption_key_invalid")) from exc

    try:
        os.chmod(API_CREDENTIALS_KEY_PATH, 0o600)
    except OSError:
        pass
    return raw_key


def _storage_key() -> bytes:
    global _STORAGE_KEY_CACHE
    with _STORAGE_KEY_LOCK:
        if _STORAGE_KEY_CACHE is not None:
            return _STORAGE_KEY_CACHE
        key = _read_storage_key_file() if API_CREDENTIALS_KEY_PATH.exists() else _create_storage_key_file()
        _STORAGE_KEY_CACHE = key
        return key


def _encrypt_storage_text(value: str) -> Dict[str, str]:
    key = _storage_key()
    nonce = os.urandom(12)
    ciphertext = AESGCM(key).encrypt(nonce, str(value or "").encode("utf-8"), None)
    return {"nonce": _b64url_encode(nonce), "ciphertext": _b64url_encode(ciphertext)}


def _decrypt_storage_text(payload: Any) -> str:
    if not isinstance(payload, dict):
        return ""
    nonce = _b64url_decode(str(payload.get("nonce") or ""))
    ciphertext = _b64url_decode(str(payload.get("ciphertext") or ""))
    if not nonce or not ciphertext:
        return ""
    key = _storage_key()
    return AESGCM(key).decrypt(nonce, ciphertext, None).decode("utf-8")


def _decrypt_transport_key(header_value: Optional[str]) -> bytes:
    encrypted_key = _b64url_decode(str(header_value or ""))
    if not encrypted_key:
        raise ValueError(fi18n("ui.backend.text.api_account_transport_key_missing"))
    try:
        session_key = _TRANSPORT_PRIVATE_KEY.decrypt(
            encrypted_key,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None,
            ),
        )
    except Exception as exc:
        raise ValueError(fi18n("ui.backend.text.api_account_transport_key_invalid")) from exc
    if len(session_key) != API_ACCOUNT_TRANSPORT_KEY_BYTES:
        raise ValueError(fi18n("ui.backend.text.api_account_transport_key_invalid"))
    return session_key


def _decrypt_transport_json(payload: Optional[ApiAccountEncryptedValue], session_key: bytes) -> Dict[str, Any]:
    if payload is None:
        raise ValueError(fi18n("ui.backend.text.api_account_encrypted_params_missing"))
    nonce = _b64url_decode(payload.nonce)
    ciphertext = _b64url_decode(payload.ciphertext)
    if not nonce or not ciphertext:
        raise ValueError(fi18n("ui.backend.text.api_account_encrypted_params_missing"))
    try:
        raw = AESGCM(session_key).decrypt(nonce, ciphertext, None).decode("utf-8")
        decoded = json.loads(raw)
    except Exception as exc:
        raise ValueError(fi18n("ui.backend.text.api_account_encrypted_params_invalid")) from exc
    if not isinstance(decoded, dict):
        raise ValueError(fi18n("ui.backend.text.api_account_encrypted_params_invalid"))
    return decoded


def _encrypt_transport_json(payload: Dict[str, Any], session_key: bytes) -> Dict[str, str]:
    nonce = os.urandom(12)
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ciphertext = AESGCM(session_key).encrypt(nonce, raw, None)
    return {"nonce": _b64url_encode(nonce), "ciphertext": _b64url_encode(ciphertext)}


def _mask_text(value: str) -> str:
    text = str(value or "")
    if not text:
        return ""
    length = len(text)
    if length <= 4:
        return "*" * len(text)
    if length <= 12:
        visible = 1
    elif length <= 24:
        visible = 2
    elif length <= 48:
        visible = 3
    else:
        visible = API_ACCOUNT_FIELD_MASK_MAX_VISIBLE
    return f"{text[:visible]}{'*' * (length - visible * 2)}{text[-visible:]}"


def _network_label(is_demo: Any) -> str:
    return fi18n('ui.backend.text.module_api_accounts_network_label_001') if bool(is_demo) else fi18n('ui.backend.text.module_api_accounts_network_label_002')


def _trading_panel_visibility_label(is_visible: Any) -> str:
    return fi18n('ui.backend.text.module_api_accounts_trading_panel_visibility_label_001') if bool(is_visible) else fi18n('ui.backend.text.module_api_accounts_trading_panel_visibility_label_002')


def _account_log_label(account: Dict[str, Any], fallback_account_id: str = "") -> str:
    account_id = str(fallback_account_id or account.get("account_id") or "").strip()
    return str(account.get("nickname") or account_id or "-").strip()


def _masked_params_log_text(exchange_id: str, params: Dict[str, str]) -> str:
    field_keys = API_ACCOUNT_FIELDS_BY_EXCHANGE.get(exchange_id, {}).get("config_map", {}).keys()
    parts = []
    for field in field_keys:
        if field not in params:
            continue
        parts.append(f"{field}={_mask_text(params.get(field, ''))}")
    return "; ".join(parts) if parts else "-"


def _layout_account_count(rows: List[Dict[str, Any]]) -> int:
    return sum(len(row.get("items") if isinstance(row.get("items"), list) else []) for row in rows)


def _layout_rows_log_text(rows: List[Dict[str, Any]]) -> str:
    parts = []
    for index, row in enumerate(rows, start=1):
        items = row.get("items") if isinstance(row.get("items"), list) else []
        item_text = " > ".join(str(item) for item in items if str(item or "").strip()) or log_message('main_modules_module_api_accounts.layout_rows_log_text_03')
        parts.append(log_message('main_modules_module_api_accounts.layout_rows_log_text_02', f"{index}", f"{item_text}"))
    return " || ".join(parts) if parts else log_message('main_modules_module_api_accounts.layout_rows_log_text_01')


def _assert_account_deleted_unlocked(account_id: str) -> None:
    try:
        payload = json.loads(API_ACCOUNTS_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError(fi18n("ui.backend.text.api_account_delete_verify_failed")) from exc

    accounts = payload.get("accounts") if isinstance(payload, dict) else []
    if any(str(account.get("account_id") or "") == account_id for account in accounts if isinstance(account, dict)):
        raise ValueError(fi18n("ui.backend.text.api_account_delete_verify_failed"))
    if any(
        account_id in exchange_accounts
        for exchange_accounts in MANAGED_API_KEYS.values()
        if isinstance(exchange_accounts, dict)
    ):
        raise ValueError(fi18n("ui.backend.text.api_account_delete_verify_failed"))


def _normalize_plain_params(exchange_id: str, raw_params: Dict[str, Any]) -> Dict[str, str]:
    spec = API_ACCOUNT_FIELDS_BY_EXCHANGE[exchange_id]
    source = raw_params.get("params") if isinstance(raw_params.get("params"), dict) else raw_params
    if not isinstance(source, dict):
        source = {}

    normalized: Dict[str, str] = {}
    for field in spec["config_map"].keys():
        value = str(source.get(field) or "").strip()
        if value:
            normalized[field] = value

    missing = [field for field in spec["required"] if not normalized.get(field)]
    if missing:
        raise ValueError(fi18n("ui.backend.text.api_account_required_fields_missing"))
    return normalized


def _encrypt_params_for_storage(params: Dict[str, str]) -> Dict[str, Dict[str, str]]:
    return {field: _encrypt_storage_text(value) for field, value in params.items()}


def _decrypt_params_from_storage(account: Dict[str, Any]) -> Dict[str, str]:
    encrypted_params = account.get("encrypted_params")
    if not isinstance(encrypted_params, dict):
        return {}
    exchange_id = _normalize_exchange_id(account.get("exchange_id"))
    fields = API_ACCOUNT_FIELDS_BY_EXCHANGE.get(exchange_id, {}).get("config_map", {})
    decrypted: Dict[str, str] = {}
    for field, payload in encrypted_params.items():
        if field not in fields:
            continue
        value = _decrypt_storage_text(payload)
        if value:
            decrypted[str(field)] = value
    return decrypted


def _build_masked_params(account: Dict[str, Any]) -> Dict[str, str]:
    return {field: _mask_text(value) for field, value in _decrypt_params_from_storage(account).items()}


def _build_account_summary(account: Dict[str, Any], session_key: bytes) -> Dict[str, Any]:
    account_id = str(account.get("account_id") or "").strip()
    exchange_id = _normalize_exchange_id(account.get("exchange_id"))
    selector_id = _selector_id(exchange_id, account_id)
    return {
        "id": account_id,
        "account_id": account_id,
        "selector_id": selector_id,
        "exchange_id": exchange_id,
        "nickname": str(account.get("nickname") or account_id),
        "is_demo": bool(account.get("is_demo")),
        "trading_panel_visible": account.get("trading_panel_visible") is not False,
        "source": "managed",
        "created_at": str(account.get("created_at") or ""),
        "updated_at": str(account.get("updated_at") or ""),
        "encrypted_masked_params": _encrypt_transport_json(_build_masked_params(account), session_key),
    }


def _find_account_index(accounts: List[Dict[str, Any]], account_id: str) -> int:
    for index, account in enumerate(accounts):
        if str(account.get("account_id") or "") == account_id:
            return index
    return -1


def _normalize_layout_rows(rows: Any) -> List[Dict[str, Any]]:
    normalized_rows: List[Dict[str, Any]] = []
    if not isinstance(rows, list):
        return normalized_rows
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        items = []
        seen = set()
        for raw_item in row.get("items") if isinstance(row.get("items"), list) else []:
            item = _normalize_selector_id(raw_item)
            if not item or item in seen:
                continue
            items.append(item)
            seen.add(item)
        align = "right" if str(row.get("align") or "").strip().lower() == "right" else "left"
        row_id = str(row.get("id") or "").strip() or f"api-account-row-{index + 1}"
        normalized_rows.append({"id": row_id[:80], "items": items, "align": align})
    return normalized_rows


def _selector_account_from_managed(account: Dict[str, Any]) -> Dict[str, Any]:
    account_id = str(account.get("account_id") or "").strip()
    exchange_id = _normalize_exchange_id(account.get("exchange_id"))
    return {
        "id": _selector_id(exchange_id, account_id),
        "name": str(account.get("nickname") or account_id),
        "local_account_is_demo": bool(account.get("is_demo")),
        "trading_panel_visible": account.get("trading_panel_visible") is not False,
        "account_type": ACCOUNT_TYPE_BY_EXCHANGE.get(exchange_id, "CRYPTO"),
        "source": "managed",
        "api_account_id": account_id,
    }


def _runtime_exchange_id(exchange_id: str) -> str:
    return _selector_exchange_id(exchange_id)


def _build_runtime_account_details(account: Dict[str, Any]) -> Dict[str, Any]:
    account_id = str(account.get("account_id") or "").strip()
    exchange_id = _normalize_exchange_id(account.get("exchange_id"))
    params = _decrypt_params_from_storage(account)
    config_map = API_ACCOUNT_FIELDS_BY_EXCHANGE.get(exchange_id, {}).get("config_map", {})
    details = {
        config_key: params[field]
        for field, config_key in config_map.items()
        if params.get(field)
    }
    details["desc"] = str(account.get("nickname") or account_id)
    details["local_account_is_demo"] = bool(account.get("is_demo"))
    if exchange_id == "polymarket":
        details["label"] = details["desc"]
    if exchange_id == "bybit" and bool(account.get("is_demo")):
        details["is_demo"] = True
    if exchange_id == "bitget" and bool(account.get("is_demo")):
        details["is_testnet"] = True
    return details


def _build_managed_api_keys_snapshot_unlocked(state: Optional[Dict[str, Any]] = None) -> Dict[str, Dict[str, Dict[str, Any]]]:
    source_state = state if isinstance(state, dict) else _read_state_unlocked()
    snapshot: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for account in source_state.get("accounts", []):
        if not isinstance(account, dict):
            continue
        account_id = str(account.get("account_id") or "").strip()
        exchange_id = _normalize_exchange_id(account.get("exchange_id"))
        if not account_id or exchange_id not in API_ACCOUNT_FIELDS_BY_EXCHANGE:
            continue
        runtime_exchange_id = _runtime_exchange_id(exchange_id)
        snapshot.setdefault(runtime_exchange_id, {})[account_id] = _build_runtime_account_details(account)
    return snapshot


def _sync_managed_api_keys_cache_unlocked(state: Optional[Dict[str, Any]] = None) -> Dict[str, Dict[str, Dict[str, Any]]]:
    snapshot = _build_managed_api_keys_snapshot_unlocked(state)
    MANAGED_API_KEYS.clear()
    MANAGED_API_KEYS.update(snapshot)
    return MANAGED_API_KEYS


def sync_managed_api_keys_cache() -> Dict[str, Dict[str, Dict[str, Any]]]:
    with _STATE_LOCK:
        return deepcopy(_sync_managed_api_keys_cache_unlocked())


def managed_api_keys_reference() -> Dict[str, Dict[str, Dict[str, Any]]]:
    with _STATE_LOCK:
        if not MANAGED_API_KEYS:
            try:
                _sync_managed_api_keys_cache_unlocked()
            except ApiAccountStorageError:
                pass  # The read error was logged. Keep startup available for recovery.
        return MANAGED_API_KEYS


def get_managed_api_keys_snapshot() -> Dict[str, Dict[str, Dict[str, Any]]]:
    with _STATE_LOCK:
        return deepcopy(_build_managed_api_keys_snapshot_unlocked())


def update_managed_account_runtime_params(
    exchange_id: str,
    account_id: str,
    runtime_params: Dict[str, Any],
) -> Dict[str, Any]:
    normalized_exchange_id = _validate_exchange_id(exchange_id)
    normalized_account_id = _validate_account_id(account_id)
    if not isinstance(runtime_params, dict):
        raise ValueError(fi18n("ui.backend.text.update_fields_missing"))
    config_map = API_ACCOUNT_FIELDS_BY_EXCHANGE[normalized_exchange_id]["config_map"]
    field_by_config_key = {config_key: field for field, config_key in config_map.items()}
    params_patch = {
        field_by_config_key[key]: str(value).strip()
        for key, value in runtime_params.items()
        if key in field_by_config_key and str(value or "").strip()
    }
    if not params_patch:
        raise ValueError(fi18n("ui.backend.text.update_fields_missing"))

    with _STATE_LOCK:
        state = _read_state_unlocked()
        accounts = state.get("accounts", [])
        index = _find_account_index(accounts, normalized_account_id)
        if index < 0:
            raise ValueError(fi18n("ui.backend.text.api_account_not_found"))
        account = dict(accounts[index])
        if _normalize_exchange_id(account.get("exchange_id")) != normalized_exchange_id:
            raise ValueError(fi18n("ui.backend.text.api_account_not_found"))
        current_params = _decrypt_params_from_storage(account)
        current_params.update(params_patch)
        account["encrypted_params"] = _encrypt_params_for_storage(current_params)
        account["updated_at"] = _utc_now_iso()
        accounts[index] = account
        state["accounts"] = accounts
        _write_state_unlocked(state)
        _sync_managed_api_keys_cache_unlocked(state)
        dlog("API", log_message(
            'main_modules_module_api_accounts.update_managed_account_runtime_params_01',
            f"{normalized_account_id}",
            f"{normalized_exchange_id}",
        ))
        return _build_runtime_account_details(account)


def get_public_key_payload() -> Dict[str, str]:
    public_key = _TRANSPORT_PRIVATE_KEY.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return {"public_key": public_key.decode("ascii")}


def list_managed_accounts(
    session_key_header: Optional[str],
) -> Dict[str, Any]:
    try:
        session_key = _decrypt_transport_key(session_key_header)
        with _STATE_LOCK:
            state = _read_state_unlocked()
            accounts = [
                _build_account_summary(account, session_key)
                for account in state.get("accounts", [])
                if isinstance(account, dict)
            ]
            _sync_managed_api_keys_cache_unlocked(state)
            return {
                "accounts": accounts,
                "layout_rows": _normalize_layout_rows(state.get("layout_rows")),
            }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


async def _validate_new_account_withdrawal_permission(
    exchange_id: str, account_id: str, params: Dict[str, str], is_demo: bool,
) -> None:
    if exchange_id not in {"binance", "okx", "bybit", "bitget"}:
        return

    from exchanges.native_clients.api_withdrawal_permissions import check_api_withdrawal_permission

    fields = {
        name: field for field, name in API_ACCOUNT_FIELDS_BY_EXCHANGE[exchange_id]["config_map"].items()
    }
    credentials = {
        "api_key": params[fields["api_key"]],
        "api_secret": params[fields["secret_key"]],
    }
    if "password" in fields:
        credentials["passphrase"] = params[fields["password"]]
    try:
        enabled = await check_api_withdrawal_permission(exchange_id, credentials, demo=is_demo)
    except Exception:
        enabled = None

    log_key, error_code, status = {
        True: ("withdrawal_check_enabled", "API_ACCOUNT_WITHDRAWAL_ENABLED", 422),
        False: ("withdrawal_check_disabled", None, None),
        None: ("withdrawal_check_unverified", "API_ACCOUNT_WITHDRAWAL_UNVERIFIED", 503),
    }[enabled]
    dlog(
        "API",
        log_message(
            f"main_modules_module_api_accounts.{log_key}",
            account_id,
            exchange_id,
            _network_label(is_demo),
        ),
    )
    if error_code:
        raise HTTPException(status_code=status, detail={"code": error_code})


async def create_managed_account(
    payload: ApiAccountCreateRequest,
    session_key_header: Optional[str],
) -> Dict[str, Any]:
    try:
        session_key = _decrypt_transport_key(session_key_header)
        account_id = _validate_account_id(payload.account_id)
        exchange_id = _validate_exchange_id(payload.exchange_id)
        params = _normalize_plain_params(
            exchange_id,
            _decrypt_transport_json(payload.encrypted_params, session_key),
        )
        with _STATE_LOCK:
            _read_state_unlocked()
        await _validate_new_account_withdrawal_permission(
            exchange_id, account_id, params, bool(payload.is_demo),
        )
        now_iso = _utc_now_iso()

        with _STATE_LOCK:
            state = _read_state_unlocked()
            accounts = state.get("accounts", [])
            existing_ids = {
                str(account.get("account_id") or "")
                for account in accounts
                if isinstance(account, dict)
            }
            final_account_id = account_id
            suffix = 1
            while final_account_id in existing_ids:
                final_account_id = f"{account_id}_{suffix}"
                suffix += 1

            account = {
                "account_id": final_account_id,
                "exchange_id": exchange_id,
                "nickname": _normalize_nickname(payload.nickname, final_account_id),
                "is_demo": bool(payload.is_demo),
                "trading_panel_visible": True,
                "encrypted_params": _encrypt_params_for_storage(params),
                "created_at": now_iso,
                "updated_at": now_iso,
            }
            accounts.append(account)
            state["accounts"] = accounts
            selector_id = _selector_id(exchange_id, final_account_id)
            layout_rows = _normalize_layout_rows(state.get("layout_rows"))
            if layout_rows:
                layout_rows[-1]["items"].append(selector_id)
            else:
                layout_rows = [{"id": "api-account-row-1", "items": [selector_id], "align": "left"}]
            state["layout_rows"] = layout_rows
            _write_state_unlocked(state)
            _sync_managed_api_keys_cache_unlocked(state)

            account_id_log = (
                f"ID={final_account_id}"
                if final_account_id == account_id
                else f"ID={account_id} -> {final_account_id}"
            )
            dlog(
                "API",
                log_message(
                    'main_modules_module_api_accounts.create_managed_account_01',
                    f"{account_id_log}",
                    f"{account['nickname']}",
                    f"{exchange_id}",
                    f"{_network_label(account.get('is_demo'))}",
                    f"{_masked_params_log_text(exchange_id, params)}",
                    f"{_layout_rows_log_text(layout_rows)}",
                ),
            )
            return {
                "account": _build_account_summary(account, session_key),
                "layout_rows": layout_rows,
            }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def update_managed_account(
    account_id: str,
    payload: ApiAccountUpdateRequest,
    session_key_header: Optional[str],
    request: Request,
) -> Dict[str, Any]:
    try:
        session_key = _decrypt_transport_key(session_key_header)
        normalized_account_id = _validate_account_id(account_id)
        with _STATE_LOCK:
            state = _read_state_unlocked()
            accounts = state.get("accounts", [])
            index = _find_account_index(accounts, normalized_account_id)
            if index < 0:
                raise ValueError(fi18n("ui.backend.text.api_account_not_found"))

            account = dict(accounts[index])
            if payload.is_demo is True and not account.get("is_demo"):
                require_two_step(request)
            changed_fields = []
            log_parts = []
            if payload.nickname is not None:
                old_nickname = _account_log_label(account, normalized_account_id)
                next_nickname = _normalize_nickname(payload.nickname, normalized_account_id)
                account["nickname"] = next_nickname
                changed_fields.append("nickname")
                log_parts.append(fi18n('ui.backend.text.module_api_accounts_update_managed_account_001', {'p0': str(old_nickname), 'p1': str(next_nickname)}))
            if payload.is_demo is not None:
                old_is_demo = bool(account.get("is_demo"))
                next_is_demo = bool(payload.is_demo)
                account["is_demo"] = next_is_demo
                changed_fields.append("is_demo")
                log_parts.append(fi18n('ui.backend.text.module_api_accounts_update_managed_account_002', {'p0': str(_network_label(old_is_demo)), 'p1': str(_network_label(next_is_demo))}))
            if payload.trading_panel_visible is not None:
                old_visible = account.get("trading_panel_visible") is not False
                next_visible = bool(payload.trading_panel_visible)
                account["trading_panel_visible"] = next_visible
                changed_fields.append("trading_panel_visible")
                log_parts.append(
                    fi18n('ui.backend.text.module_api_accounts_update_managed_account_003', {'p0': str(_trading_panel_visibility_label(old_visible)), 'p1': str(_trading_panel_visibility_label(next_visible))})
                )
            if not changed_fields:
                raise ValueError(fi18n("ui.backend.text.update_fields_missing"))
            account["updated_at"] = _utc_now_iso()
            accounts[index] = account
            state["accounts"] = accounts
            _write_state_unlocked(state)
            _sync_managed_api_keys_cache_unlocked(state)

            dlog(
                "API",
                log_message(
                    'main_modules_module_api_accounts.update_managed_account_01',
                    f"{normalized_account_id}",
                    f"{_normalize_exchange_id(account.get('exchange_id'))}",
                    f"{' | '.join(log_parts)}",
                ),
            )
            return {"account": _build_account_summary(account, session_key)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def delete_managed_account(account_id: str, request: Request) -> Dict[str, Any]:
    try:
        normalized_account_id = _validate_account_id(account_id)
        with _STATE_LOCK:
            state = _read_state_unlocked()
            accounts = state.get("accounts", [])
            index = _find_account_index(accounts, normalized_account_id)
            if index < 0:
                raise ValueError(fi18n("ui.backend.text.api_account_not_found"))
            if not accounts[index].get("is_demo"):
                require_two_step(request)
            account = accounts.pop(index)
            selector_id = _selector_id(account.get("exchange_id"), normalized_account_id)
            layout_rows = []
            for row in _normalize_layout_rows(state.get("layout_rows")):
                row["items"] = [item for item in row["items"] if item != selector_id]
                layout_rows.append(row)
            state["accounts"] = accounts
            state["layout_rows"] = layout_rows
            _write_state_unlocked(state)
            _sync_managed_api_keys_cache_unlocked(state)
            _assert_account_deleted_unlocked(normalized_account_id)

            dlog(
                "API",
                log_message(
                    'main_modules_module_api_accounts.delete_managed_account_01',
                    f"{normalized_account_id}",
                    f"{_account_log_label(account, normalized_account_id)}",
                    f"{_normalize_exchange_id(account.get('exchange_id'))}",
                    f"{_layout_rows_log_text(layout_rows)}",
                ),
            )
            return {"status": "success", "account_id": normalized_account_id, "layout_rows": layout_rows}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def save_account_layout(payload: ApiAccountLayoutRequest) -> Dict[str, Any]:
    with _STATE_LOCK:
        state = _read_state_unlocked()
        previous_rows = _normalize_layout_rows(state.get("layout_rows"))
        rows = _normalize_layout_rows([row.model_dump() for row in payload.rows])
        state["layout_rows"] = rows
        _write_state_unlocked(state)
        dlog(
            "API",
            log_message(
                'main_modules_module_api_accounts.save_account_layout_01',
                f"{len(previous_rows)}",
                f"{len(rows)}",
                f"{_layout_account_count(previous_rows)}",
                f"{_layout_account_count(rows)}",
                f"{_layout_rows_log_text(previous_rows)}",
                f"{_layout_rows_log_text(rows)}",
            ),
        )
        return {"status": "success", "layout_rows": rows}


def get_managed_selector_accounts() -> List[Dict[str, Any]]:
    with _STATE_LOCK:
        state = _read_state_unlocked()
        return [
            _selector_account_from_managed(account)
            for account in state.get("accounts", [])
            if isinstance(account, dict)
        ]


def apply_account_layout(accounts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    account_map = {str(account.get("id") or "").strip().lower(): account for account in accounts if isinstance(account, dict)}
    with _STATE_LOCK:
        layout_rows = _normalize_layout_rows(_read_state_unlocked().get("layout_rows"))

    if not layout_rows:
        return accounts

    final_items: List[Dict[str, Any]] = []
    used = set()
    for row_index, row in enumerate(layout_rows):
        row_items: List[Dict[str, Any]] = []
        for selector_id in row["items"]:
            account = account_map.get(selector_id)
            if not account or selector_id in used:
                continue
            row_items.append(account)
            used.add(selector_id)
        if row_items:
            if final_items and not final_items[-1].get("isBreak"):
                final_items.append({"isBreak": True, "id": f"api-account-layout-break-{row_index}"})
            if row.get("align") == "right":
                final_items.append(
                    {
                        "isLayoutSpacer": True,
                        "id": f"api-account-layout-spacer-{row_index}",
                    }
                )
            final_items.extend(row_items)
            continue
        final_items.append(
            {
                "isBreak": True,
                "isEmptyRow": True,
                "id": f"api-account-layout-empty-row-{row_index}",
            }
        )

    missing_accounts = [account for account in accounts if str(account.get("id") or "").strip().lower() not in used]
    if missing_accounts and final_items and not final_items[-1].get("isBreak"):
        final_items.append({"isBreak": True, "id": "api-account-layout-break-unmanaged"})
    final_items.extend(missing_accounts)
    return final_items


def load_managed_account_details(exchange_id: str, account_id: str) -> Dict[str, str]:
    normalized_exchange_id = _normalize_exchange_id(exchange_id)
    normalized_account_id = _normalize_account_id(account_id)
    if not normalized_exchange_id or not normalized_account_id:
        return {}
    runtime_exchange_id = _runtime_exchange_id(normalized_exchange_id)
    with _STATE_LOCK:
        details = MANAGED_API_KEYS.get(runtime_exchange_id, {}).get(normalized_account_id)
        if not isinstance(details, dict):
            details = _build_managed_api_keys_snapshot_unlocked().get(runtime_exchange_id, {}).get(normalized_account_id)
    return deepcopy(details) if isinstance(details, dict) else {}


@router.get("/account/api-accounts/crypto/public-key")
async def get_api_account_crypto_public_key():
    return get_public_key_payload()


@router.get("/account/api-accounts")
async def list_api_accounts(
    x_api_account_session_key: Optional[str] = Header(default=None),
):
    return list_managed_accounts(x_api_account_session_key)


@router.post("/account/api-accounts")
async def create_api_account(
    payload: ApiAccountCreateRequest,
    x_api_account_session_key: Optional[str] = Header(default=None),
):
    return await create_managed_account(payload, x_api_account_session_key)


@router.patch("/account/api-accounts/{account_id}")
async def update_api_account(
    account_id: str,
    payload: ApiAccountUpdateRequest,
    request: Request,
    x_api_account_session_key: Optional[str] = Header(default=None),
):
    return update_managed_account(account_id, payload, x_api_account_session_key, request)


@router.delete("/account/api-accounts/{account_id}")
async def delete_api_account(account_id: str, request: Request):
    return delete_managed_account(account_id, request)


@router.put("/account/api-accounts/layout")
async def update_api_account_layout(payload: ApiAccountLayoutRequest):
    return save_account_layout(payload)
