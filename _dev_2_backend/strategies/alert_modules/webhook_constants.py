"""Public Webhook address and path rules shared with the HTTPS gateway."""

import ipaddress
from urllib.parse import urlsplit

WEBHOOK_TASK_ID_PATTERN = r"[0-9a-z]{4}t"
WEBHOOK_TOKEN_PATTERN = r"[A-Za-z0-9_-]{22}"


def parse_webhook_origin(value):
    if any(character.isspace() for character in value):
        raise ValueError
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https" or parsed.port not in (None, 443)
        or parsed.username is not None or parsed.password is not None
        or parsed.path or "?" in value or "#" in value
    ):
        raise ValueError
    address = ipaddress.ip_address(parsed.hostname or "")
    if not address.is_global or address.is_multicast or getattr(address, "scope_id", None):
        raise ValueError
    supplied_host = f"[{parsed.hostname}]" if address.version == 6 else str(address)
    if parsed.netloc.lower() not in (supplied_host, f"{supplied_host}:443"):
        raise ValueError
    host = f"[{address}]" if address.version == 6 else str(address)
    return str(address), f"https://{host}"
