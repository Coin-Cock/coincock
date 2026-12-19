"""Authenticated encryption for TOTP seeds with an instance-local wrapping key."""

import os
import secrets
from pathlib import Path
from tempfile import mkstemp

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


NONCE_BYTES = 12
CONTEXT = b"coincock:totp-seed:v1"


def load_key(path, *, create=False):
    try:
        key = path.read_bytes()
    except FileNotFoundError:
        if not create:
            raise
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, temporary_name = mkstemp(dir=path.parent, prefix=".wrapping-", suffix=".key")
        temporary = Path(temporary_name)
        try:
            key = AESGCM.generate_key(bit_length=256)
            with os.fdopen(fd, "wb") as output:
                output.write(key)
                output.flush()
                os.fsync(output.fileno())
            try:
                os.link(temporary, path)
            except FileExistsError:
                key = path.read_bytes()
        finally:
            temporary.unlink()
    if len(key) != 32:
        raise ValueError("TWO_STEP_STORAGE_KEY_INVALID")
    return AESGCM(key)


def encrypt_seed(cipher, secret):
    nonce = secrets.token_bytes(NONCE_BYTES)
    return nonce + cipher.encrypt(nonce, secret, CONTEXT)


def decrypt_seed(cipher, encrypted):
    return cipher.decrypt(encrypted[:NONCE_BYTES], encrypted[NONCE_BYTES:], CONTEXT)
