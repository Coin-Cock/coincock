from strategies.alert_modules.threshold import alert_threshold_matches as is_pm_alert_price_triggered


def is_pm_alert_trigger_allowed(triggered, trigger_freq, now_ts, last_trigger_ts):
    return triggered and (trigger_freq <= 0 or now_ts - last_trigger_ts >= trigger_freq)
