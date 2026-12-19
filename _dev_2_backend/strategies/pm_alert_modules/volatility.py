def update_pm_alert_volatility(price_history, now_ts, current_value, volatility_window, volatility_direction):
    if current_value > 0:
        price_history.append(now_ts, current_value, volatility_window)

    current_volatility = 0.0
    is_drop = False
    if len(price_history) <= 1:
        return current_volatility, is_drop

    max_val, max_ts, min_val, min_ts = price_history.extrema()

    is_drop = max_ts < min_ts
    base_price = max_val if is_drop else min_val
    amplitude = ((max_val - min_val) / base_price * 100.0) if base_price > 0 else 0.0

    if volatility_direction == "DOWN":
        current_volatility = amplitude if is_drop else 0.0
    elif volatility_direction == "UP":
        current_volatility = amplitude if not is_drop else 0.0
    else:
        current_volatility = amplitude

    return current_volatility, is_drop
