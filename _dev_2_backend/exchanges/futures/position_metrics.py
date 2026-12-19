import math


def build_empty_position_cache_row():
    return {
        "long": 0.0,
        "short": 0.0,
        "long_entry": 0.0,
        "short_entry": 0.0,
        "long_margin": None,
        "short_margin": None,
    }


def merge_directional_position_margin(cache_row, *, side, position):
    if not isinstance(cache_row, dict):
        return
    side_text = str(side or "").strip().lower()
    if side_text not in {"long", "short"}:
        return

    prefix = "long" if side_text == "long" else "short"
    margin_amount = _extract_margin_amount(position)

    if margin_amount is not None:
        cache_row[f"{prefix}_margin"] = _merge_optional_sum(
            cache_row.get(f"{prefix}_margin"),
            margin_amount,
        )


def _merge_optional_sum(existing_value, next_value):
    current = _coerce_optional_float(existing_value)
    incoming = _coerce_optional_float(next_value)
    if incoming is None:
        return current
    if current is None:
        return incoming
    return current + incoming


def _extract_margin_amount(position):
    return _read_metric(
        position,
        candidates=(
            ("positionIM", 1.0),
            ("positionIMByMp", 1.0),
            ("positionBalance", 1.0),
            ("position_im", 1.0),
            ("position_im_by_mp", 1.0),
            ("position_balance", 1.0),
            ("collateral", 1.0),
            ("margin", 1.0),
            ("initialMargin", 1.0),
            ("initial_margin", 1.0),
            ("isolatedMargin", 1.0),
            ("marginUsed", 1.0),
            ("margin_used", 1.0),
            ("marginSize", 1.0),
            ("position_initial_margin", 1.0),
            ("posMargin", 1.0),
            ("position_margin", 1.0),
            ("positionMargin", 1.0),
            ("im", 1.0),
            ("imr", 1.0),
            ("imrBf", 1.0),
            ("imr_bf", 1.0),
        ),
        allow_zero=False,
    )


def _read_metric(position, *, candidates, allow_zero):
    sources = []
    if isinstance(position, dict):
        sources.append(position)
        info = position.get("info")
        if isinstance(info, dict):
            sources.append(info)

    for source in sources:
        for key, multiplier in candidates:
            if key not in source:
                continue
            value = _coerce_optional_float(source.get(key))
            if value is None:
                continue
            if not allow_zero and abs(value) <= 1e-12:
                continue
            return value * multiplier
    return None


def _coerce_optional_float(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        numeric = float(value)
        return numeric if math.isfinite(numeric) else None

    raw = str(value).strip()
    if not raw:
        return None
    if raw.endswith("%"):
        raw = raw[:-1].strip()
    try:
        numeric = float(raw)
    except Exception:
        return None
    return numeric if math.isfinite(numeric) else None
