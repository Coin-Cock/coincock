#[cfg(target_os = "android")]
mod android_alert_monitor;
mod backend;
mod backend_trust;
mod device;
#[cfg(target_os = "android")]
mod mobile_notifications;
#[cfg(target_os = "android")]
mod mobile_update;
#[cfg(desktop)]
mod profile_window;
#[cfg(desktop)]
mod software_update;
mod token_store;
#[cfg(any(desktop, target_os = "android"))]
mod update_manifest;

use tauri::Manager;

#[cfg_attr(target_os = "android", tauri::mobile_entry_point)]
pub fn run() {
    let builder = tauri::Builder::default().plugin(tauri_plugin_dialog::init());
    #[cfg(target_os = "android")]
    let builder = builder
        .plugin(token_store::android_plugin())
        .plugin(android_alert_monitor::plugin())
        .plugin(mobile_update::android_plugin())
        .plugin(tauri_plugin_notification::init());

    let builder = builder.setup(|app| {
        let path = app.path().app_config_dir()?.join("connection.json");
        let credentials = token_store::CredentialStore::new(app);
        app.manage(backend::Backend::new(path, credentials)?);
        Ok(())
    });

    #[cfg(target_os = "android")]
    let builder = builder.invoke_handler(tauri::generate_handler![
        backend::backend_address,
        backend::backend_has_credential,
        backend::authorization_device,
        backend::pair_backend,
        backend::forget_backend_credential,
        backend::backend_request,
        backend::cancel_backend_request,
        mobile_notifications::request_alert_notification_permission,
        mobile_notifications::show_alert_notification,
        mobile_update::open_mobile_update,
        android_alert_monitor::android_alert_monitor_start,
        android_alert_monitor::android_alert_monitor_stop,
        android_alert_monitor::android_alert_monitor_status,
        android_alert_monitor::android_alert_monitor_preferences,
        android_alert_monitor::android_alert_monitor_open_settings,
    ]);
    #[cfg(desktop)]
    let builder = builder.invoke_handler(tauri::generate_handler![
        backend::backend_address,
        backend::backend_has_credential,
        backend::authorization_device,
        backend::pair_backend,
        backend::forget_backend_credential,
        backend::backend_request,
        backend::cancel_backend_request,
        profile_window::set_profile_window_icon,
        software_update::desktop_update_info,
        software_update::desktop_update_download,
        software_update::desktop_update_discard,
        software_update::desktop_update_preflight,
        software_update::desktop_update_install,
        software_update::desktop_update_clear_result,
        software_update::desktop_update_rollback,
    ]);

    builder
        .run(tauri::generate_context!())
        .expect("TAURI_START_FAILED");
}
