from decimal import Decimal, InvalidOperation


FILL_COMPLETION_RATIO = Decimal("0.998")
FILL_COMPARE_EPSILON = Decimal("1e-12")


def has_reached_fill_target(actual, target):
    """Check the task target only, without implying order termination; callers must use consistent units."""
    try:
        actual_dec = Decimal(str(actual))
        target_dec = Decimal(str(target))
        if not actual_dec.is_finite() or not target_dec.is_finite():
            return False
        if actual_dec <= 0 or target_dec <= 0:
            return False
        return actual_dec / target_dec + FILL_COMPARE_EPSILON >= FILL_COMPLETION_RATIO
    except (InvalidOperation, ValueError, TypeError, ZeroDivisionError):
        return False
