
from main_app.frontend_i18n import frontend_i18n as fi18n
import re


def _extract_gate_label(raw_text: str) -> str:
    match = re.search(r'"label"\s*:\s*"([^"]+)"', raw_text or "", flags=re.IGNORECASE)
    if not match:
        return ""
    return str(match.group(1) or "").strip().upper()


def _extract_deviation_limit_percent(raw_text: str) -> str:
    match = re.search(
        r"deviation-rate limit\s+([0-9]+(?:\.[0-9]+)?)",
        raw_text or "",
        flags=re.IGNORECASE,
    )
    if not match:
        return ""
    try:
        value = float(match.group(1))
    except Exception:
        return ""
    percent = value * 100.0
    if abs(percent - round(percent)) < 1e-9:
        return str(int(round(percent)))
    return f"{percent:.2f}".rstrip("0").rstrip(".")


def _normalize_gate_price_too_deviated(raw_text: str, *, conditional: bool = False) -> str:
    text = str(raw_text or "")
    lower = text.lower()
    label = _extract_gate_label(text)
    if label != "PRICE_TOO_DEVIATED" and "price_too_deviated" not in lower:
        return ""

    deviation_percent = _extract_deviation_limit_percent(text)
    deviation_suffix = (
        fi18n('ui.backend.text.errors_normalize_gate_price_too_deviated_001', {'p0': str(deviation_percent)})
        if deviation_percent
        else ""
    )
    if conditional:
        return (
            fi18n('ui.backend.text.errors_normalize_gate_price_too_deviated_002', {'p0': str(deviation_suffix)})
        )
    return (
        fi18n('ui.backend.text.errors_normalize_gate_price_too_deviated_003', {'p0': str(deviation_suffix)})
    )


def normalize_gate_limit_error_message(raw_text: str) -> str:
    return _normalize_gate_price_too_deviated(raw_text, conditional=False)


def normalize_gate_conditional_error_message(raw_text: str) -> str:
    return _normalize_gate_price_too_deviated(raw_text, conditional=True)
