use crate::update_manifest::{asset_url, github_client, trusted_asset};
use sha2::{Digest, Sha256};
use std::{
    fs,
    io::Write,
    sync::atomic::{AtomicBool, Ordering},
};
use tauri::{plugin::PluginHandle, AppHandle, Manager, Wry};

const ASSET: &str = "coincock-frontend-android.apk";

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
pub async fn open_mobile_update(app: AppHandle, tag: String) -> Result<(), &'static str> {
    const FAILED: &str = "UPDATE_DOWNLOAD_FAILED";
    if DOWNLOADING
        .compare_exchange(false, true, Ordering::AcqRel, Ordering::Acquire)
        .is_err()
    {
        return Err("UPDATE_BUSY");
    }
    let _guard = DownloadGuard;
    let client = github_client()?;
    let asset = trusted_asset(&client, &tag, ASSET).await?;
    let installer = app.state::<AndroidInstaller>().0.clone();
    let ready = installer
        .run_mobile_plugin::<bool>("prepare", ())
        .map_err(|_| FAILED)?;
    if !ready {
        return Err("UPDATE_ANDROID_INSTALL_PERMISSION");
    }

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
            .get(asset_url(&tag, ASSET))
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
            if received > asset.size {
                return Err(FAILED);
            }
            digest.update(&chunk);
            file.write_all(&chunk).map_err(|_| FAILED)?;
        }
        if received != asset.size || format!("{:x}", digest.finalize()) != asset.sha256 {
            return Err(FAILED);
        }
        file.sync_all().map_err(|_| FAILED)?;
        drop(file);
        fs::rename(&temporary, &destination).map_err(|_| FAILED)?;
        let mut file = fs::File::open(&destination).map_err(|_| FAILED)?;
        let mut digest = Sha256::new();
        let size = std::io::copy(
            &mut std::io::Read::take(&mut file, asset.size + 1),
            &mut digest,
        )
        .map_err(|_| FAILED)?;
        if size != asset.size || format!("{:x}", digest.finalize()) != asset.sha256 {
            let _ = fs::remove_file(&destination);
            return Err(FAILED);
        }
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
