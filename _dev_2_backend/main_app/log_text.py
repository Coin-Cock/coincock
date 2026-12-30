"""Backend log catalogs and rendering of shared UI error tokens."""

import json
from functools import lru_cache
from pathlib import Path
import re

from main_app.frontend_i18n import FRONTEND_I18N_TOKEN_RE, parse_frontend_i18n
from main_app.log_language import get_log_language


_PARAMETER_RE = re.compile(r"\{([A-Za-z_][A-Za-z_0-9]*)\}")
_CATALOGS = Path(__file__).with_name("log_i18n")


@lru_cache(maxsize=None)
def _log_catalog(locale, name):
    path = _CATALOGS / locale / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def log_message(key, *values, **params):
    return log_message_for(get_log_language(), key, *values, **params)


def log_message_for(locale, key, *values, **params):
    return _log_catalog(locale, "messages")[key].format(*values, **params)


def render_log_text(value, *, language=None):
    """Render a log copy without altering the original frontend payload."""
    templates = None

    def expand(match):
        nonlocal templates
        if templates is None:
            locale = language or get_log_language()
            templates = _log_catalog(locale, "shared_messages")
        payload = parse_frontend_i18n(match.group())
        template = templates[payload["key"]]
        params = payload.get("params", {})
        return _PARAMETER_RE.sub(
            lambda field: FRONTEND_I18N_TOKEN_RE.sub(expand, str(params[field.group(1)])), template
        )

    return FRONTEND_I18N_TOKEN_RE.sub(expand, str(value))
