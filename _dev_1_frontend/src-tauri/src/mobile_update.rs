use sha2::{Digest, Sha256};
use std::{
    fs,
    io::Write,
    sync::atomic::{AtomicBool, Ordering},
};
use tauri::{plugin::PluginHandle, AppHandle, Manager, Wry};

const ASSET: &str = "coincock-frontend-android.apk";

fn asset_url(tag: &str) -> Result<String, &'static str> {
    let parts: Vec<_> = tag
        .strip_prefix('v')
        .ok_or("UPDATE_INVALID_TAG")?
        .split('.')
        .collect();
    if parts.len() != 3
        || !parts.iter().all(|part| {
            part.parse::<u64>()
                .ok()
                .is_some_and(|number| number.to_string() == *part)
        })
    {
        return Err("UPDATE_INVALID_TAG");
    }
    Ok(format!(
        "https://github.com/Coin-Cock/coincock/releases/download/{tag}/{ASSET}"
    ))
}

struct AndroidInstaller(PluginHandle<Wry>);

pub fn android_plugin() -> tauri::plugin::TauriPlugin<Wry> {
    tauri::plugin::Builder::new("android-installer")
        .setup(|app, api| {
            app.manage(AndroidInstaller(api.register_android_plugin(
                "app.coincock.mobile",
                "UpdateInstallerPlugin",
            )?));
            Ok(())
        })
        .build()
}

struct DownloadGuard;

static DOWNLOADING: AtomicBool = AtomicBool::new(false);

impl Drop for DownloadGuard {
    fn drop(&mut self) {
        DOWNLOADING.store(false, Ordering::Release);
    }
}

#[tauri::command]
pub async fn open_mobile_update(
    app: AppHandle,
    tag: String,
    sha256: String,
    size: u64,
) -> Result<(), &'static str> {
    const FAILED: &str = "UPDATE_DOWNLOAD_FAILED";
    if DOWNLOADING
        .compare_exchange(false, true, Ordering::AcqRel, Ordering::Acquire)
        .is_err()
    {
        return Err("UPDATE_BUSY");
    }
    let _guard = DownloadGuard;
    let url = asset_url(&tag)?;
    if size == 0
        || size > 512 * 1024 * 1024
        || sha256.len() != 64
        || !sha256.bytes().all(|byte| byte.is_ascii_hexdigit())
    {
        return Err(FAILED);
    }
    let installer = app.state::<AndroidInstaller>().0.clone();
    let ready = installer
        .run_mobile_plugin::<bool>("prepare", ())
        .map_err(|_| FAILED)?;
    if !ready {
        return Err("UPDATE_ANDROID_INSTALL_PERMISSION");
    }

    let client = reqwest::Client::builder()
        .user_agent("CoinCock-Update")
        .timeout(std::time::Duration::from_secs(600))
        .redirect(reqwest::redirect::Policy::custom(|attempt| {
            match attempt.url().host_str() {
                Some(
                    "github.com"
                    | "release-assets.githubusercontent.com"
                    | "objects.githubusercontent.com",
                ) if attempt.url().scheme() == "https" && attempt.previous().len() < 6 => {
                    attempt.follow()
                }
                _ => attempt.error("UPDATE_INVALID_HOST"),
            }
        }))
        .build()
        .map_err(|_| FAILED)?;
    let path = app
        .path()
        .app_cache_dir()
        .map_err(|_| FAILED)?
        .join("updates");
    fs::create_dir_all(&path).map_err(|_| FAILED)?;
    let temporary = path.join("coincock-update.part");
    let destination = path.join("coincock-update.apk");
    let result = async {
        let mut response = client
            .get(url)
            .send()
            .await
            .map_err(|_| FAILED)?
            .error_for_status()
            .map_err(|_| FAILED)?;
        let mut file = fs::File::create(&temporary).map_err(|_| FAILED)?;
        let mut digest = Sha256::new();
        let mut received = 0;
        while let Some(chunk) = response.chunk().await.map_err(|_| FAILED)? {
            received += chunk.len() as u64;
            if received > size {
                return Err(FAILED);
            }
            digest.update(&chunk);
            file.write_all(&chunk).map_err(|_| FAILED)?;
        }
        if received != size || format!("{:x}", digest.finalize()) != sha256 {
            return Err(FAILED);
        }
        file.sync_all().map_err(|_| FAILED)?;
        drop(file);
        fs::rename(&temporary, &destination).map_err(|_| FAILED)?;
        installer
            .run_mobile_plugin::<()>("install", ())
            .map_err(|_| "UPDATE_OPEN_FAILED")
    }
    .await;
    if result.is_err() {
        let _ = fs::remove_file(temporary);
    }
    result
}
