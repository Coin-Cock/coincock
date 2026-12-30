from typing import Literal

from pydantic import BaseModel


class SocialMonitorNotification(BaseModel):
    enableAudio: bool = False
    enableNotify: bool = True
    audioFile: Literal[
        "tv_alert_single_tone.mp3", "tv_alert_3_audio_mix.mp3", "tv_alert_alarm.mp3",
        "tv_alert_beep.mp3", "tv_alert_call.mp3", "tv_alert_light.mp3",
        "tv_alert_fault.mp3", "tv_alert_handbell.mp3",
    ] = "tv_alert_single_tone.mp3"


def notification_changes(before, after):
    from main_app.social_monitor_log_text import monitor_log_switch

    return [
        monitor_log_switch(key, after[key])
        for key in ("enableAudio", "enableNotify")
        if key in after and before.get(key) != after[key]
    ]


def notify_social_monitor_trigger(platform, task, event_id):
    settings = SocialMonitorNotification.model_validate(task.get("notification", {}))
    from strategies.alert_modules.web_push import record_social_monitor_notification

    record_social_monitor_notification(
        platform,
        task[f"{platform}_monitor_task_id"],
        event_id,
        settings.model_dump(),
    )
