from main_app.monitor_credentials import MonitorCredentials
from discord_monitor.discord_monitor_paths import DISCORD_MONITOR_STORAGE_KEY_PATH


discord_monitor_credentials = MonitorCredentials(
    DISCORD_MONITOR_STORAGE_KEY_PATH, "discord_accounts", "encrypted_bot_token", padded=True,
)
