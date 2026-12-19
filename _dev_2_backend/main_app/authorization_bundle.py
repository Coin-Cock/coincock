"""Build the device authorization code for the configured HTTPS entry point."""

from base64 import urlsafe_b64encode
from dataclasses import dataclass
import json
import os
from pathlib import Path
import ssl
from urllib.parse import urlsplit

from main_app.authorization_store import AuthorizationError


def encode(data):
    return urlsafe_b64encode(data).decode("ascii").rstrip("=")


@dataclass(frozen=True)
class AuthorizationEndpoint:
    origin: str
    ca: str | None

    @classmethod
    def configured(cls):
        origin = os.environ.get("COINCOCK_AUTH_ORIGIN", "")
        ca_file = os.environ.get("COINCOCK_AUTH_CA_FILE")
        try:
            endpoint = urlsplit(origin)
            if (endpoint.scheme != "https" or not endpoint.hostname
                    or endpoint.username is not None or endpoint.password is not None
                    or endpoint.path not in ("", "/") or endpoint.query or endpoint.fragment
                    or endpoint.port == 0):
                raise ValueError
            ca = None
            if ca_file is not None:
                pem = Path(ca_file).read_text(encoding="utf-8").strip()
                ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT).load_verify_locations(cadata=pem)
                ca = encode(ssl.PEM_cert_to_DER_cert(pem))
                if len(ca) > 12_000:
                    raise ValueError
        except (OSError, ValueError) as exc:
            raise AuthorizationError("AUTH_ENDPOINT_UNAVAILABLE", 503) from exc
        return cls(origin, ca)

    def pack(self, grant):
        content = json.dumps(
            {"origin": self.origin, "ca": self.ca, "code": grant["code"]},
            separators=(",", ":"),
        ).encode("utf-8")
        return {**grant, "code": "cc1." + encode(content)}
