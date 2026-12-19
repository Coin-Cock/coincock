
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
import threading
import time
from typing import Dict, Optional

from main_modules import module_api_accounts


DEFAULT_POLYMARKET_HOST = "https://clob.polymarket.com"
DEFAULT_POLYMARKET_CHAIN_ID = 137
# Public protocol constants for the Polymarket Deposit Wallet
POLYMARKET_DEPOSIT_WALLET_FACTORY = "0x00000000000Fb5C9ADea0298D729A0CB3823Cc07"
POLYMARKET_DEPOSIT_WALLET_IMPLEMENTATION = "0x58CA52ebe0DadfdF531Cde7062e76746de4Db1eB"
POLYMARKET_ERC1967_CONST1 = "0xcc3735a920a3ca505d382bbc545af43d6000803e6038573d6000fd5b3d6000f3"
POLYMARKET_ERC1967_CONST2 = "0x5155f3363d3d373d3d363d7f360894a13ba1a3210667c828492db98dca3e2076"
POLYMARKET_ERC1967_PREFIX = 0x61003D3D8160233D3973
POLYMARKET_MATERIAL_INIT_RETRY_SECONDS = 60

_POLYMARKET_INIT_LOCK = threading.Lock()
_POLYMARKET_INIT_IN_PROGRESS = set()
_POLYMARKET_INIT_LAST_ATTEMPT_AT: Dict[str, float] = {}

POLYMARKET_SIGNATURE_TYPE_ALIASES = {
    "EOA": 0,
    "POLY_PROXY": 1,
    "PROXY": 1,
    "MAGIC": 1,
    "POLY_GNOSIS_SAFE": 2,
    "GNOSIS_SAFE": 2,
    "GNOSIS": 2,
    "SAFE": 2,
    "POLY_1271": 3,
    "1271": 3,
    "DEPOSIT_WALLET": 3,
    "DEPOSIT": 3,
}


def _clean_text(value: object) -> str:
    return str(value or "").strip()


def _clean_optional_int(value: object, default: Optional[int] = None) -> Optional[int]:
    raw = _clean_text(value)
    if not raw:
        return default
    try:
        return int(raw)
    except Exception:
        return default


def _clean_signature_type(value: object, default: Optional[int] = None) -> Optional[int]:
    raw = _clean_text(value)
    if not raw:
        return default
    alias_value = POLYMARKET_SIGNATURE_TYPE_ALIASES.get(raw.upper().replace("-", "_"))
    if alias_value is not None:
        return alias_value
    return _clean_optional_int(raw, default)


def _derive_deposit_wallet_fields_from_private_key(private_key: str) -> dict:
    if not private_key:
        return {}
    try:
        from eth_abi import encode
        from eth_utils import keccak, to_bytes, to_checksum_address
        from eth_account import Account
    except Exception:
        return {}

    try:
        owner = Account.from_key(private_key).address
        factory = to_checksum_address(POLYMARKET_DEPOSIT_WALLET_FACTORY)
        implementation = to_checksum_address(POLYMARKET_DEPOSIT_WALLET_IMPLEMENTATION)
        wallet_id = to_bytes(hexstr=to_checksum_address(owner)).rjust(32, b"\x00")
        args = encode(["address", "bytes32"], [factory, wallet_id])
        salt = keccak(args)
        bytecode_hash = _init_code_hash_erc1967(implementation, args, to_bytes, keccak)
        deposit_wallet = _create2_address(bytecode_hash, factory, salt, to_bytes, keccak, to_checksum_address)
        return {
            "owner_address": to_checksum_address(owner),
            "deposit_wallet": deposit_wallet,
            "funder": deposit_wallet,
            "signature_type": 3,
        }
    except Exception:
        return {}


def _init_code_hash_erc1967(implementation: str, args: bytes, to_bytes, keccak) -> str:
    n = len(args)
    combined = POLYMARKET_ERC1967_PREFIX + (n << 56)
    init_code = (
        combined.to_bytes(10, "big")
        + to_bytes(hexstr=implementation)
        + to_bytes(hexstr="0x6009")
        + to_bytes(hexstr=POLYMARKET_ERC1967_CONST2)
        + to_bytes(hexstr=POLYMARKET_ERC1967_CONST1)
        + args
    )
    return "0x" + keccak(init_code).hex()


def _create2_address(bytecode_hash: str, from_address: str, salt: bytes, to_bytes, keccak, to_checksum_address) -> str:
    normalized_hash = bytecode_hash[2:] if bytecode_hash.startswith("0x") else bytecode_hash
    normalized_from = from_address[2:] if from_address.startswith("0x") else from_address
    address_hash = keccak(
        b"\xff"
        + to_bytes(hexstr=normalized_from)
        + salt
        + to_bytes(hexstr=normalized_hash)
    )
    return to_checksum_address(address_hash[-20:].hex())


def _has_complete_local_order_material(account: dict) -> bool:
    return bool(
        account.get("funder")
        and account.get("api_key")
        and account.get("api_secret")
        and account.get("api_passphrase")
    )


def _normalize_account(account_id: str, raw: dict) -> Optional[dict]:
    private_key = _clean_text(raw.get("private_key") or raw.get("key"))
    api_key = _clean_text(raw.get("api_key"))
    api_secret = _clean_text(raw.get("api_secret"))
    api_passphrase = _clean_text(raw.get("api_passphrase") or raw.get("passphrase"))
    deposit_wallet = _clean_text(
        raw.get("deposit_wallet")
        or raw.get("depositWallet")
        or raw.get("deposit_wallet_address")
        or raw.get("depositWalletAddress")
    )
    funder = _clean_text(raw.get("funder") or deposit_wallet)
    host = _clean_text(raw.get("host")) or DEFAULT_POLYMARKET_HOST
    desc = _clean_text(raw.get("desc") or raw.get("label")) or f"Polymarket-{account_id}"
    signature_type = _clean_signature_type(
        raw.get("signature_type") or raw.get("signatureType"),
        3 if deposit_wallet else None,
    )
    chain_id = _clean_optional_int(raw.get("chain_id"), DEFAULT_POLYMARKET_CHAIN_ID)
    if funder:
        signature_type = 3

    if not any([private_key, api_key, api_secret, api_passphrase, funder]):
        return None

    return {
        "account_id": account_id,
        "label": desc,
        "host": host.rstrip("/"),
        "chain_id": chain_id or DEFAULT_POLYMARKET_CHAIN_ID,
        "signature_type": signature_type,
        "private_key": private_key,
        "api_key": api_key,
        "api_secret": api_secret,
        "api_passphrase": api_passphrase,
        "funder": funder,
        "deposit_wallet": deposit_wallet or funder,
        "owner_address": _clean_text(raw.get("owner_address")),
        "can_submit": bool(
            private_key
            and _has_complete_local_order_material(
                {
                    "funder": funder,
                    "api_key": api_key,
                    "api_secret": api_secret,
                    "api_passphrase": api_passphrase,
                }
            )
        ),
    }


def _ensure_wallet_identity(account: dict) -> dict:
    if not account.get("private_key"):
        return account
    if account.get("owner_address") or account.get("deposit_wallet") or account.get("funder"):
        return account
    derived_fields = _derive_deposit_wallet_fields_from_private_key(account.get("private_key") or "")
    for key in ("owner_address", "deposit_wallet", "funder", "signature_type"):
        if derived_fields.get(key) and not account.get(key):
            account[key] = derived_fields[key]
    return account


def load_polymarket_accounts() -> Dict[str, dict]:
    snapshot = module_api_accounts.get_managed_api_keys_snapshot()
    polymarket_accounts = snapshot.get("polymarket", {})
    accounts: Dict[str, dict] = {}
    if isinstance(polymarket_accounts, dict):
        for account_id, raw in polymarket_accounts.items():
            normalized = _normalize_account(account_id, raw if isinstance(raw, dict) else {})
            if normalized:
                accounts[account_id] = _ensure_wallet_identity(normalized)
    _schedule_local_material_initialization(accounts)
    return accounts


def save_polymarket_managed_account_material(account_id: str, account_update: dict) -> None:
    account_id = _clean_text(account_id)
    if not account_id:
        raise ValueError(fi18n('ui.backend.text.config_save_polymarket_managed_account_material_001'))
    module_api_accounts.update_managed_account_runtime_params("polymarket", account_id, account_update)


def _derive_clob_api_creds(account: dict) -> dict:
    from py_clob_client_v2 import ClobClient

    client = ClobClient(
        host=account["host"],
        chain_id=account.get("chain_id"),
        key=account.get("private_key"),
        signature_type=3,
        funder=account.get("funder"),
    )
    creds = client.derive_api_key()
    if creds is None or not getattr(creds, "api_key", None):
        raise ValueError(fi18n('ui.backend.text.config_derive_clob_api_creds_001'))
    return {
        "api_key": getattr(creds, "api_key", ""),
        "api_secret": getattr(creds, "api_secret", ""),
        "api_passphrase": getattr(creds, "api_passphrase", ""),
    }


def _initialize_local_order_material(account_id: str, account: dict) -> None:
    try:
        wallet_fields = _derive_deposit_wallet_fields_from_private_key(account.get("private_key") or "")
        if not wallet_fields.get("funder"):
            raise ValueError(fi18n('ui.backend.text.config_initialize_local_order_material_001'))

        material_account = {
            **account,
            **wallet_fields,
        }
        api_fields = _derive_clob_api_creds(material_account)
        save_polymarket_managed_account_material(
            account_id,
            {
                "label": material_account.get("label"),
                "host": material_account.get("host"),
                "chain_id": material_account.get("chain_id"),
                **wallet_fields,
                **api_fields,
            },
        )
    except Exception as exc:
        print('[PolymarketConfig] ' + log_message('predictionmarkets_providers_polymarket_config.initialize_local_order_material_01').format(account_id, exc))
    finally:
        with _POLYMARKET_INIT_LOCK:
            _POLYMARKET_INIT_IN_PROGRESS.discard(account_id)


def _schedule_local_material_initialization(accounts: Dict[str, dict]) -> None:
    now = time.monotonic()
    for account_id, account in accounts.items():
        if not account.get("private_key") or _has_complete_local_order_material(account):
            continue

        with _POLYMARKET_INIT_LOCK:
            if account_id in _POLYMARKET_INIT_IN_PROGRESS:
                continue
            last_attempt_at = _POLYMARKET_INIT_LAST_ATTEMPT_AT.get(account_id, 0)
            if now - last_attempt_at < POLYMARKET_MATERIAL_INIT_RETRY_SECONDS:
                continue
            _POLYMARKET_INIT_IN_PROGRESS.add(account_id)
            _POLYMARKET_INIT_LAST_ATTEMPT_AT[account_id] = now

        worker = threading.Thread(
            target=_initialize_local_order_material,
            args=(account_id, dict(account)),
            name=f"polymarket-local-init-{account_id}",
            daemon=True,
        )
        worker.start()
