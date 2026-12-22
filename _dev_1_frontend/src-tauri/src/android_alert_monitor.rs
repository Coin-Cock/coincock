use std::collections::HashMap;

use serde::{de::DeserializeOwned, Deserialize, Serialize};
use tauri::{plugin::PluginHandle, AppHandle, Manager, State, Wry};

use crate::backend::Backend;

const FAILED: &str = "ALERT_MONITOR_UNAVAILABLE";

pub fn plugin() -> tauri::plugin::TauriPlugin<Wry> {
    tauri::plugin::Builder::new("alert-monitor")
        .setup(|app, api| {
            let plugin =
                api.register_android_plugin("app.coincock.mobile", "AlertMonitorPlugin")?;
            app.manage(AndroidAlertMonitor(plugin));
            Ok(())
        })
        .build()
}

struct AndroidAlertMonitor(PluginHandle<Wry>);

#[derive(Deserialize, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct NoticeLabels {
    ongoing_title: String,
    ongoing_body: String,
    alert_title: String,
    alert_body: String,
    alert_channel: String,
    monitor_channel: String,
}

#[derive(Deserialize, Serialize)]
pub struct MonitorStatus {
    running: bool,
    ready: bool,
    origin: Option<String>,
}

async fn call<T: DeserializeOwned + Send + 'static>(
    app: AppHandle,
    method: &'static str,
    arguments: serde_json::Value,
) -> Result<T, &'static str> {
    let plugin = app.state::<AndroidAlertMonitor>().0.clone();
    tauri::async_runtime::spawn_blocking(move || {
        plugin
            .run_mobile_plugin(method, arguments)
            .map_err(|_| FAILED)
    })
    .await
    .map_err(|_| FAILED)?
}

#[tauri::command]
pub async fn android_alert_monitor_start(
    app: AppHandle,
    backend: State<'_, Backend>,
    labels: NoticeLabels,
    preferences: HashMap<String, bool>,
) -> Result<(), &'static str> {
    let (_credential_guard, origin, ca) = backend.alert_monitor_target().await.ok_or(FAILED)?;
    #[derive(Serialize)]
    struct Start {
        origin: String,
        ca: Option<String>,
        preferences: HashMap<String, bool>,
        #[serde(flatten)]
        labels: NoticeLabels,
    }
    let arguments = serde_json::to_value(Start {
        origin,
        ca,
        preferences,
        labels,
    })
    .map_err(|_| FAILED)?;
    call(app, "start", arguments).await
}

#[tauri::command]
pub async fn android_alert_monitor_stop(app: AppHandle) -> Result<(), &'static str> {
    call(app, "stop", serde_json::Value::Null).await
}

#[tauri::command]
pub async fn android_alert_monitor_status(app: AppHandle) -> Result<MonitorStatus, &'static str> {
    call(app, "status", serde_json::Value::Null).await
}

#[tauri::command]
pub async fn android_alert_monitor_preferences(
    app: AppHandle,
    preferences: HashMap<String, bool>,
) -> Result<(), &'static str> {
    call(
        app,
        "preferences",
        serde_json::json!({ "preferences": preferences }),
    )
    .await
}

#[tauri::command]
pub async fn android_alert_monitor_open_settings(
    app: AppHandle,
    page: String,
) -> Result<(), &'static str> {
    call(app, "openSettings", serde_json::json!({ "page": page })).await
}
