from decimal import Decimal

from main_app.frontend_i18n import frontend_i18n as fi18n


def _to_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return default


def _fmt_qty(value):
    try:
        text = format(Decimal(str(_to_float(value, 0.0))), "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return text or "0"
    except Exception:
        return str(value)


def upsert_child_step(step_records, key, *, label, actual_qty, target_qty, unit="", state="NONE", required=True):
    if not isinstance(step_records, dict):
        return
    step_records[str(key)] = {
        "label": str(label or key),
        "actual_qty": _to_float(actual_qty, 0.0),
        "target_qty": _to_float(target_qty, 0.0),
        "unit": str(unit or "").strip(),
        "state": str(state or "NONE").strip().upper(),
        "required": bool(required),
    }


def summarize_child_steps(step_records):
    if not isinstance(step_records, dict) or not step_records:
        return "NONE", ""

    steps = [step for step in step_records.values() if step.get("required", True)]
    if not steps:
        return "NONE", ""

    if all(str(step.get("state") or "").upper() == "FULL" for step in steps):
        return "FULL", ""

    lines = []
    for step in steps:
        state = str(step.get("state") or "").upper()
        if state == "FULL":
            continue
        unit = f" {step.get('unit')}" if str(step.get("unit") or "").strip() else ""
        lines.append(
            fi18n(
                "ui.backend.text.child_step_actual_target_line",
                {
                    "p0": step.get("label"),
                    "p1": f"{_fmt_qty(step.get('actual_qty'))}{unit}",
                    "p2": f"{_fmt_qty(step.get('target_qty'))}{unit}",
                },
            )
        )

    return "PARTIAL", fi18n("ui.backend.text.partial_completed_steps", {"p0": lines})
