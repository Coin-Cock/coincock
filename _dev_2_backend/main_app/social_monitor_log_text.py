"""Text layout shared by social media monitor logs."""

from typing import Any

from main_app.log_text import log_message


def monitor_log_value(value: Any, *, limit: int = 400) -> str:
    text = " ".join(str(value if value is not None else "").split())
    return (text[:limit] + "…" if len(text) > limit else text) or "--"


def monitor_log_field(field: str, value: Any) -> str:
    return log_message(f"social_monitor.field.{field}", monitor_log_value(value, limit=1024 if field == "rule" else 400))


def monitor_log_switch(field: str, enabled: Any) -> str:
    return monitor_log_field(field, log_message("social_monitor.enabled" if enabled else "social_monitor.disabled"))


def monitor_log_entry(title: str, *sections: str, prefix: str = "") -> str:
    heading = f"{prefix} · {title}" if prefix else title
    lines = [line for section in sections if section for line in section.splitlines() if line.strip()]
    return "\n  ".join([heading, *lines])
