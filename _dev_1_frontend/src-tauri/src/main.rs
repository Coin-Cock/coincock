#![cfg_attr(target_os = "windows", windows_subsystem = "windows")]

mod backend;
mod backend_trust;
mod device;
mod profile_window;
mod software_update;

use tauri::Manager;

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .setup(|app| {
            let path = app.path().app_config_dir()?.join("connection.json");
            app.manage(backend::Backend::new(path)?);
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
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
        ])
        .run(tauri::generate_context!())
        .expect("TAURI_START_FAILED");
}
