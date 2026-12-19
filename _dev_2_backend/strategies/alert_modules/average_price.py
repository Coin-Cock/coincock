"""Windowed price sampling exclusively for average-price alerts."""
import math
from main_app.frontend_i18n import frontend_i18n as fi18n
from strategies.alert_modules.threshold import ALERT_CROSS_CONDITIONS
from strategies.alert_modules.trigger_count import alert_terminal_status


class AlertAveragePrice:
    def __init__(self, window_seconds, evaluation_mode="EACH_SAMPLE"):
        if evaluation_mode not in {"EACH_SAMPLE", "AT_END"}:
            raise ValueError(fi18n("strategy.strategy_alert.text.average_evaluation_required"))
        self.evaluation_mode = evaluation_mode
        self.end_ts = None
        try:
            self.window = float(window_seconds)
        except (TypeError, ValueError):
            raise ValueError(fi18n("strategy.strategy_alert.text.average_window_required")) from None
        if not math.isfinite(self.window) or self.window <= 0:
            raise ValueError(fi18n("strategy.strategy_alert.text.average_window_required"))
        self.sample_count = 0
        self.total = 0.0

    def sample(self, now, price):
        price = float(price)
        if not math.isfinite(price) or price <= 0:
            raise ValueError(fi18n("strategy.strategy_alert.text.average_sample_invalid"))
        self.sample_count += 1
        self.total += price
        return self.value

    @property
    def value(self):
        return self.total / self.sample_count if self.sample_count else 0.0

    def start(self, now):
        self.end_ts = now + self.window

    def finished(self, now):
        return self.end_ts is not None and now >= self.end_ts

    def should_evaluate(self, now):
        return bool(self.sample_count) and (
            not self.finished(now) if self.evaluation_mode == "EACH_SAMPLE" else self.finished(now)
        )

    def delay(self, now, sample_delay):
        return max(0.001, min(sample_delay, self.end_ts - now))

    def stats(self, ready):
        return {"average_end_ts": self.end_ts, "average_evaluation_mode": self.evaluation_mode, "average_window_seconds": self.window,
                "average_sample_count": self.sample_count, "average_ready": ready}


def validate_average_condition(average, condition):
    if average.evaluation_mode == "AT_END" and condition in ALERT_CROSS_CONDITIONS:
        raise ValueError(fi18n("strategy.strategy_alert.text.average_end_cross_invalid"))


def settle_average_window(task, trigger_limit, trigger_count):
    task["status"] = alert_terminal_status(trigger_limit, trigger_count)
    task["progress"] = fi18n("strategy.strategy_alert.text.average_finished")
    if trigger_count == 0:
        task["error"] = task["progress"]


def validate_average_sample_delay(milliseconds):
    try:
        delay = float(milliseconds)
    except (TypeError, ValueError):
        raise ValueError(fi18n("strategy.strategy_alert.dialog.average_sample_delay_range")) from None
    if not math.isfinite(delay) or not 1000 <= delay <= 366 * 86400000:
        raise ValueError(fi18n("strategy.strategy_alert.dialog.average_sample_delay_range"))
    return delay
