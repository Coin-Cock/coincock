from main_app.monitor_credentials import MonitorCredentials
from telegram_monitor.telegram_monitor_paths import TELEGRAM_MONITOR_STORAGE_KEY_PATH


telegram_monitor_credentials = MonitorCredentials(
    TELEGRAM_MONITOR_STORAGE_KEY_PATH, "telegram_accounts", "encrypted_api_hash", padded=False,
)

