"""Stable direction codes for order history records."""

from typing import Any


DIRECTION_UNKNOWN = "--"
DIRECTION_BUY = "BUY"
DIRECTION_SELL = "SELL"
DIRECTION_OPEN_LONG = "OPEN_LONG"
DIRECTION_OPEN_SHORT = "OPEN_SHORT"
DIRECTION_CLOSE_LONG = "CLOSE_LONG"
DIRECTION_CLOSE_SHORT = "CLOSE_SHORT"
DIRECTION_BUY_YES = "BUY_YES"
DIRECTION_SELL_YES = "SELL_YES"
DIRECTION_BUY_NO = "BUY_NO"
DIRECTION_SELL_NO = "SELL_NO"
DIRECTION_GRID_LONG = "GRID_LONG"
DIRECTION_GRID_SHORT = "GRID_SHORT"
DIRECTION_GRID_NEUTRAL = "GRID_NEUTRAL"

SPOT_DIRECTION_CODES = {DIRECTION_BUY, DIRECTION_SELL}
PERP_DIRECTION_CODES = {
    DIRECTION_OPEN_LONG,
    DIRECTION_OPEN_SHORT,
    DIRECTION_CLOSE_LONG,
    DIRECTION_CLOSE_SHORT,
}
PREDICTION_DIRECTION_CODES = {
    DIRECTION_BUY_YES,
    DIRECTION_SELL_YES,
    DIRECTION_BUY_NO,
    DIRECTION_SELL_NO,
}
GRID_DIRECTION_CODES = {DIRECTION_GRID_LONG, DIRECTION_GRID_SHORT, DIRECTION_GRID_NEUTRAL}
ALL_DIRECTION_CODES = SPOT_DIRECTION_CODES | PERP_DIRECTION_CODES | PREDICTION_DIRECTION_CODES | GRID_DIRECTION_CODES

CLOSE_ACTIONS = {"CLOSE", "EXIT", "REDUCE"}
OPEN_ACTIONS = {"", "OPEN", "ENTRY", "ENTER", "ADD"}


def _upper(value: Any) -> str:
    return str(value or "").strip().upper()


def normalize_direction_code(value: Any) -> str:
    text = _upper(value)
    return text if text in ALL_DIRECTION_CODES else ""


def spot_direction(side: Any) -> str:
    side_text = _upper(side)
    if side_text == "BUY":
        return DIRECTION_BUY
    if side_text == "SELL":
        return DIRECTION_SELL
    return DIRECTION_UNKNOWN


def prediction_direction(side: Any, outcome: Any) -> str:
    side_text = _upper(side)
    outcome_text = _upper(outcome)
    if outcome_text not in {"YES", "NO"}:
        return DIRECTION_UNKNOWN
    if side_text == "BUY":
        return DIRECTION_BUY_YES if outcome_text == "YES" else DIRECTION_BUY_NO
    if side_text == "SELL":
        return DIRECTION_SELL_YES if outcome_text == "YES" else DIRECTION_SELL_NO
    return DIRECTION_UNKNOWN


def _perp_from_action_position(action: str, position_side: str) -> str:
    if position_side == "LONG":
        if action in CLOSE_ACTIONS:
            return DIRECTION_CLOSE_LONG
        if action in OPEN_ACTIONS:
            return DIRECTION_OPEN_LONG
    if position_side == "SHORT":
        if action in CLOSE_ACTIONS:
            return DIRECTION_CLOSE_SHORT
        if action in OPEN_ACTIONS:
            return DIRECTION_OPEN_SHORT
    return DIRECTION_UNKNOWN


def _perp_from_action_side(action: str, side: str) -> str:
    if action in CLOSE_ACTIONS:
        if side == "BUY":
            return DIRECTION_CLOSE_SHORT
        if side == "SELL":
            return DIRECTION_CLOSE_LONG
    if action in OPEN_ACTIONS:
        if side == "BUY":
            return DIRECTION_OPEN_LONG
        if side == "SELL":
            return DIRECTION_OPEN_SHORT
    return DIRECTION_UNKNOWN


def _perp_from_side_position(side: str, position_side: str) -> str:
    if position_side == "LONG":
        if side == "BUY":
            return DIRECTION_OPEN_LONG
        if side == "SELL":
            return DIRECTION_CLOSE_LONG
    if position_side == "SHORT":
        if side == "SELL":
            return DIRECTION_OPEN_SHORT
        if side == "BUY":
            return DIRECTION_CLOSE_SHORT
    return DIRECTION_UNKNOWN


def _perp_from_close_side(close_side: str) -> str:
    if close_side == "LONG":
        return DIRECTION_CLOSE_LONG
    if close_side == "SHORT":
        return DIRECTION_CLOSE_SHORT
    return DIRECTION_UNKNOWN


def _explicit_matches_action(explicit_code: str, action: str) -> bool:
    if explicit_code not in PERP_DIRECTION_CODES:
        return False
    if action in CLOSE_ACTIONS:
        return explicit_code in {DIRECTION_CLOSE_LONG, DIRECTION_CLOSE_SHORT}
    if action in OPEN_ACTIONS - {""}:
        return explicit_code in {DIRECTION_OPEN_LONG, DIRECTION_OPEN_SHORT}
    return True


def resolve_perp_direction(
    *,
    action: Any = "",
    side: Any = "",
    explicit_direction: Any = "",
    close_side: Any = "",
    position_side: Any = "",
) -> str:
    explicit_code = normalize_direction_code(explicit_direction)
    action_text = _upper(action)
    side_text = _upper(side)
    close_side_text = _upper(close_side)
    position_side_text = _upper(position_side)
    if position_side_text not in {"LONG", "SHORT"}:
        position_side_text = ""

    if action_text in CLOSE_ACTIONS | (OPEN_ACTIONS - {""}):
        if position_side_text:
            resolved = _perp_from_action_position(action_text, position_side_text)
            if resolved != DIRECTION_UNKNOWN:
                return resolved
        if side_text:
            resolved = _perp_from_action_side(action_text, side_text)
            if resolved != DIRECTION_UNKNOWN:
                return resolved
        if action_text in CLOSE_ACTIONS:
            resolved = _perp_from_close_side(close_side_text)
            if resolved != DIRECTION_UNKNOWN:
                return resolved
        if _explicit_matches_action(explicit_code, action_text):
            return explicit_code
        return DIRECTION_UNKNOWN

    if position_side_text and side_text:
        resolved = _perp_from_side_position(side_text, position_side_text)
        if resolved != DIRECTION_UNKNOWN:
            return resolved

    if close_side_text:
        resolved = _perp_from_close_side(close_side_text)
        if resolved != DIRECTION_UNKNOWN:
            return resolved

    if explicit_code in PERP_DIRECTION_CODES:
        return explicit_code

    if side_text:
        return _perp_from_action_side("", side_text)

    if position_side_text:
        return _perp_from_action_position("", position_side_text)

    return DIRECTION_UNKNOWN
