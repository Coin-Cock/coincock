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


def validate_origin(origin):
    endpoint = urlsplit(origin)
    if (endpoint.scheme != "https" or not endpoint.hostname
            or endpoint.username is not None or endpoint.password is not None
            or endpoint.path not in ("", "/") or endpoint.query or endpoint.fragment
            or endpoint.port == 0):
        raise ValueError


def read_web_origin(site):
    if not site:
        return None
    try:
        config = Path(site).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    for line in config.splitlines():
        if line.startswith("https://") and line.endswith(" {"):
            origin = line.removesuffix(" {")
            validate_origin(origin)
            return origin
    raise ValueError


@dataclass(frozen=True)
class AuthorizationEndpoint:
    origin: str
    ca: str | None
    web_origin: str | None = None

    @classmethod
    def configured(cls):
        origin = os.environ.get("COINCOCK_AUTH_ORIGIN", "")
        ca_file = os.environ.get("COINCOCK_AUTH_CA_FILE")
        try:
            validate_origin(origin)
            web_origin = read_web_origin(os.environ.get("COINCOCK_AUTH_WEB_SITE"))
            ca = None
            if ca_file is not None:
                pem = Path(ca_file).read_text(encoding="utf-8").strip()
                ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT).load_verify_locations(cadata=pem)
                ca = encode(ssl.PEM_cert_to_DER_cert(pem))
                if len(ca) > 12_000:
                    raise ValueError
        except (OSError, ValueError) as exc:
            raise AuthorizationError("AUTH_ENDPOINT_UNAVAILABLE", 503) from exc
        return cls(origin, ca, web_origin)

    def pack(self, grant):
        fields = {"origin": self.origin, "ca": self.ca, "code": grant["code"]}
        if self.web_origin:
            fields["web_origin"] = self.web_origin
        content = json.dumps(fields, separators=(",", ":")).encode("utf-8")
        return {**grant, "code": "cc1." + encode(content)}
