from main_app.monitor_credentials import MonitorCredentials
from twitter_monitor.twitter_monitor_paths import TWITTER_MONITOR_STORAGE_KEY_PATH


twitter_monitor_credentials = MonitorCredentials(
    TWITTER_MONITOR_STORAGE_KEY_PATH, "twitter_accounts", "encrypted_bearer_token", padded=False,
)


