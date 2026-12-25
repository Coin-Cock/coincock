import base64
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException

from main_app.atomic_json import DirectorySyncError, write_json_atomically


class MonitorCredentialError(HTTPException):
    def __init__(self, code: str):
        super().__init__(status_code=503, detail={"code": code})


def _save_monitor_state(path: Path, state: dict, changes: dict, accounts_field: str) -> None:
    try:
        try:
            saved_state = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            if state[accounts_field]:
                raise MonitorCredentialError("monitor_credentials_storage_changed") from None
        else:
            if saved_state != state:
                raise MonitorCredentialError("monitor_credentials_storage_changed")
        write_json_atomically(path, {**state, **changes})
    except DirectorySyncError:
        state.update(changes)
        raise MonitorCredentialError("monitor_credentials_save_uncertain") from None
    except (OSError, ValueError, TypeError, RecursionError):
        raise MonitorCredentialError("monitor_credentials_storage_unavailable") from None
    state.update(changes)


class MonitorCredentials:
    def __init__(self, key_path: Path, accounts_field: str, credential_field: str, *, padded: bool):
        self.key_path = key_path
        self.accounts_field = accounts_field
        self.credential_field = credential_field
        self.padded = padded

    def _encode(self, value: bytes) -> str:
        encoded = base64.urlsafe_b64encode(value).decode("ascii")
        return encoded if self.padded else encoded.rstrip("=")

    def _decode(self, value: str) -> bytes:
        if not isinstance(value, str):
            raise ValueError
        decoded = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
        if value != self._encode(decoded):
            raise ValueError
        return decoded

    def _read_key(self) -> bytes:
        try:
            key = self._decode(self.key_path.read_text(encoding="utf-8").strip())
        except FileNotFoundError:
            raise
        except ValueError:
            raise MonitorCredentialError("monitor_credentials_key_corrupt") from None
        except OSError:
            raise MonitorCredentialError("monitor_credentials_storage_unavailable") from None
        if len(key) != 32:
            raise MonitorCredentialError("monitor_credentials_key_corrupt")
        return key

    def _publish_key(self) -> bytes:
        temporary = None
        try:
            key = AESGCM.generate_key(bit_length=256)
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.key_path.parent,
                prefix=".monitor-storage-key-", suffix=".key", delete=False,
            ) as stream:
                temporary = Path(stream.name)
                stream.write(self._encode(key))
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(temporary, self.key_path)
            except FileExistsError:
                return self._read_key()
            return key
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass  # A private temporary file must not mask the publication result.

    def _key_for_write(self, state, load_saved_state) -> bytes:
        try:
            return self._read_key()
        except FileNotFoundError:
            pass

        current_accounts = state[self.accounts_field]
        try:
            saved_accounts = current_accounts or load_saved_state()[self.accounts_field]
        except (OSError, ValueError, KeyError, TypeError, RuntimeError):
            raise MonitorCredentialError("monitor_credentials_storage_unavailable") from None
        if not isinstance(saved_accounts, dict):
            raise MonitorCredentialError("monitor_credentials_storage_unavailable")
        if saved_accounts:
            try:
                key = self._read_key()
            except FileNotFoundError:
                raise MonitorCredentialError("monitor_credentials_key_missing") from None
            if not current_accounts:
                raise MonitorCredentialError("monitor_credentials_storage_changed")
            return key
        try:
            return self._publish_key()
        except OSError:
            raise MonitorCredentialError("monitor_credentials_storage_unavailable") from None

    def encrypt(self, value, state, load_saved_state) -> dict[str, str]:
        key = self._key_for_write(state, load_saved_state)
        cipher = AESGCM(key)
        for account in state[self.accounts_field].values():
            self._decrypt(cipher, account.get(self.credential_field))
        if sys.platform.startswith("linux"):
            try:
                descriptor = os.open(self.key_path.parent, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
            except OSError:
                raise MonitorCredentialError("monitor_credentials_storage_unavailable") from None
        nonce = os.urandom(12)
        encrypted = cipher.encrypt(nonce, str(value or "").encode("utf-8"), None)
        return {"nonce": self._encode(nonce), "ciphertext": self._encode(encrypted)}

    def _decrypt(self, cipher: AESGCM, payload) -> str:
        try:
            nonce = self._decode(payload["nonce"])
            ciphertext = self._decode(payload["ciphertext"])
            if len(nonce) != 12 or len(ciphertext) < 16:
                raise ValueError
            return cipher.decrypt(nonce, ciphertext, None).decode("utf-8")
        except (KeyError, TypeError, ValueError, InvalidTag):
            raise MonitorCredentialError("monitor_credentials_decryption_failed") from None

    def decrypt(self, payload) -> str:
        try:
            key = self._read_key()
        except FileNotFoundError:
            raise MonitorCredentialError("monitor_credentials_key_missing") from None
        return self._decrypt(AESGCM(key), payload)

    def read_accounts(self, state: dict) -> list[tuple[dict, str]]:
        accounts = state[self.accounts_field].values()
        if not accounts:
            return []
        try:
            cipher = AESGCM(self._read_key())
        except FileNotFoundError:
            raise MonitorCredentialError("monitor_credentials_key_missing") from None
        return [(account, self._decrypt(cipher, account.get(self.credential_field))) for account in accounts]

    def save_account(self, path: Path, state: dict, account_id: str, account: dict) -> None:
        next_accounts = {**state[self.accounts_field], account_id: account}
        self.save_state(path, state, {self.accounts_field: next_accounts})

    def save_state(self, path: Path, state: dict, changes: dict) -> None:
        _save_monitor_state(path, state, changes, self.accounts_field)
