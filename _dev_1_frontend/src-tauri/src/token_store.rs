#[cfg(target_os = "android")]
use tauri::Manager;

#[cfg(desktop)]
const SERVICE: &str = "app.coincock.desktop";

#[derive(Clone)]
pub struct CredentialStore {
    #[cfg(target_os = "android")]
    plugin: tauri::plugin::PluginHandle<tauri::Wry>,
}

impl CredentialStore {
    pub fn new(_app: &tauri::App) -> Self {
        Self {
            #[cfg(target_os = "android")]
            plugin: _app.state::<Self>().plugin.clone(),
        }
    }
}

#[cfg(desktop)]
impl CredentialStore {
    fn entry(origin: &str) -> keyring::Result<keyring::Entry> {
        #[cfg(windows)]
        return keyring::Entry::new_with_target(&format!("{SERVICE}:{origin}"), SERVICE, origin);
        #[cfg(not(windows))]
        keyring::Entry::new(SERVICE, origin)
    }

    pub fn read(&self, origin: &str) -> Result<Option<String>, ()> {
        match Self::entry(origin).and_then(|entry| entry.get_password()) {
            Ok(token) => Ok(Some(token)),
            Err(keyring::Error::NoEntry) => Ok(None),
            Err(_) => Err(()),
        }
    }

    pub fn save(&self, origin: &str, token: &str) -> Result<(), ()> {
        Self::entry(origin)
            .and_then(|entry| entry.set_password(token))
            .map_err(|_| ())
    }

    pub fn delete(&self, origin: &str) -> Result<(), ()> {
        match Self::entry(origin).and_then(|entry| entry.delete_credential()) {
            Ok(()) | Err(keyring::Error::NoEntry) => Ok(()),
            Err(_) => Err(()),
        }
    }
}

#[cfg(target_os = "android")]
pub fn android_plugin() -> tauri::plugin::TauriPlugin<tauri::Wry> {
    tauri::plugin::Builder::new("credential-store")
        .setup(|app, api| {
            let plugin = api.register_android_plugin("app.coincock.mobile", "CredentialPlugin")?;
            app.manage(CredentialStore { plugin });
            Ok(())
        })
        .build()
}

#[cfg(target_os = "android")]
impl CredentialStore {
    pub fn read(&self, origin: &str) -> Result<Option<String>, ()> {
        #[derive(serde::Deserialize)]
        struct StoredCredential {
            token: Option<String>,
        }

        self.plugin
            .run_mobile_plugin::<StoredCredential>("read", serde_json::json!({ "origin": origin }))
            .map(|stored| stored.token)
            .map_err(|_| ())
    }

    pub fn save(&self, origin: &str, token: &str) -> Result<(), ()> {
        self.plugin
            .run_mobile_plugin(
                "save",
                serde_json::json!({ "origin": origin, "token": token }),
            )
            .map_err(|_| ())
    }

    pub fn delete(&self, origin: &str) -> Result<(), ()> {
        self.plugin
            .run_mobile_plugin("delete", serde_json::json!({ "origin": origin }))
            .map_err(|_| ())
    }
}
