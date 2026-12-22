use tauri::{plugin::PermissionState, AppHandle};
use tauri_plugin_notification::NotificationExt;

const FAILED: &str = "ALERT_NOTIFICATION_FAILED";

#[tauri::command]
pub async fn request_alert_notification_permission(app: AppHandle) -> Result<bool, &'static str> {
    tauri::async_runtime::spawn_blocking(move || {
        app.notification()
            .request_permission()
            .map(|state| matches!(state, PermissionState::Granted))
            .map_err(|_| FAILED)
    })
    .await
    .map_err(|_| FAILED)?
}

#[tauri::command]
pub async fn show_alert_notification(
    app: AppHandle,
    title: String,
    body: String,
) -> Result<bool, &'static str> {
    tauri::async_runtime::spawn_blocking(move || {
        let notification = app.notification();
        let permission = notification.permission_state().map_err(|_| FAILED)?;
        if !matches!(permission, PermissionState::Granted) {
            return Ok(false);
        }
        notification
            .builder()
            .title(title)
            .body(body)
            .show()
            .map_err(|_| FAILED)?;
        Ok(true)
    })
    .await
    .map_err(|_| FAILED)?
}
