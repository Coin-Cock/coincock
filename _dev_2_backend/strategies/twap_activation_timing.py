"""TWAP/TWBP 提前激活时保留延迟计划的结束时间。"""

from main_app.log_text import log_message
from datetime import datetime, timedelta, timezone


class TwapActivationTiming:
    def __init__(self, task: dict, duration_hours: float, delay_hours: float):
        self.task = task
        self.duration_seconds = duration_hours * 3600.0
        self.planned_activation = (
            datetime.fromisoformat(task['creation_time']) + timedelta(hours=delay_hours)
            if delay_hours > 0 else None
        )
        self.started_at = None
        self.end_time = None

    def skip_activation(self, log):
        self.started_at = datetime.now(timezone.utc)
        extension_seconds = (
            max(0.0, (self.planned_activation - self.started_at).total_seconds())
            if self.planned_activation is not None else 0.0
        )
        original_seconds = self.duration_seconds
        self.duration_seconds += extension_seconds
        self.end_time = self.started_at + timedelta(seconds=self.duration_seconds)
        self.task['start_time'] = self.started_at.isoformat()
        self.task['params']['duration'] = self.duration_seconds / 3600.0
        log(
            log_message(
                'strategies_twap_activation_timing.skip_activation_03',
                f"{original_seconds:.3f}",
                f"{extension_seconds:.3f}",
                f"{self.duration_seconds:.3f}",
                f"{self.started_at.isoformat()}",
                f"{self.end_time.isoformat()}",
            )
            + (log_message('strategies_twap_activation_timing.skip_activation_02') if extension_seconds > 0 else log_message('strategies_twap_activation_timing.skip_activation_01'))
        )
