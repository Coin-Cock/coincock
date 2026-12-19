ALERT_CROSS_CONDITIONS = frozenset({"CROSS", "CROSS_UP", "CROSS_DOWN"})


def alert_threshold_matches(condition, previous, current, threshold):
    if threshold is None:
        return False
    if condition == ">=":
        return current >= threshold
    if condition == "<=":
        return current <= threshold
    if previous is None:
        return False
    if condition == "CROSS_UP":
        return previous < threshold <= current
    if condition == "CROSS_DOWN":
        return previous > threshold >= current
    if condition == "CROSS":
        return previous < threshold <= current or previous > threshold >= current
    return False
