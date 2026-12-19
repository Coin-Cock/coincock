use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::{
    fs,
    io::Write,
    path::PathBuf,
    sync::atomic::{AtomicBool, Ordering},
};
use tauri::{AppHandle, Manager};

const VERSION: &str = env!("COINCOCK_FRONTEND_RELEASE");
const MAX_SIZE: u64 = 512 * 1024 * 1024;
static BUSY: AtomicBool = AtomicBool::new(false);

#[cfg(unix)]
#[path = "software_update_unix.rs"]
mod unix;

fn platform_asset() -> Result<&'static str, String> {
    match (std::env::consts::OS, std::env::consts::ARCH) {
        ("windows", "x86_64") => Ok("coincock-frontend-windows-x64.exe"),
        ("macos", "aarch64") => Ok("coincock-frontend-macos-arm64.dmg"),
        ("linux", "x86_64") => Ok("coincock-frontend-linux-x64.AppImage"),
        _ => Err("UPDATE_PLATFORM".into()),
    }
}

struct Operation;

impl Operation {
    fn start() -> Result<Self, String> {
        BUSY.compare_exchange(false, true, Ordering::AcqRel, Ordering::Acquire)
            .map(|_| Self)
            .map_err(|_| "UPDATE_BUSY".into())
    }
}

impl Drop for Operation {
    fn drop(&mut self) {
        BUSY.store(false, Ordering::Release);
    }
}

#[derive(Deserialize)]
struct Release {
    tag_name: String,
    draft: bool,
    prerelease: bool,
    assets: Vec<Asset>,
}

#[derive(Deserialize)]
struct Asset {
    name: String,
    browser_download_url: String,
    size: u64,
    digest: Option<String>,
}

#[derive(Serialize, Deserialize)]
struct PendingInstall {
    id: String,
    server: String,
    tag: String,
}

fn io_error(_: impl std::fmt::Display) -> String {
    "UPDATE_LOCAL_IO_FAILED".into()
}

fn directory(app: &AppHandle) -> Result<PathBuf, String> {
    Ok(app
        .path()
        .app_local_data_dir()
        .map_err(io_error)?
        .join("updates"))
}

fn create_download_directory(path: &std::path::Path) -> std::io::Result<()> {
    let mut directory = fs::DirBuilder::new();
    directory.recursive(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::DirBuilderExt;
        directory.mode(0o700);
    }
    directory.create(path)
}

fn validated_tag(tag: &str) -> Result<&str, String> {
    let version = tag.strip_prefix('v').ok_or("UPDATE_INVALID_TAG")?;
    let parts: Vec<_> = version.split('.').collect();
    if parts.len() != 3
        || parts
            .iter()
            .any(|p| p.is_empty() || !p.bytes().all(|b| b.is_ascii_digit()))
    {
        return Err("UPDATE_INVALID_TAG".into());
    }
    Ok(tag)
}

async fn trusted_asset(tag: &str) -> Result<Asset, String> {
    let name = platform_asset()?;
    let url = format!(
        "https://api.github.com/repos/Coin-Cock/coincock/releases/tags/{}",
        validated_tag(tag)?
    );
    let release = github_client()?
        .get(url)
        .send()
        .await
        .map_err(io_error)?
        .error_for_status()
        .map_err(io_error)?
        .json::<Release>()
        .await
        .map_err(io_error)?;
    if release.tag_name != tag || release.draft || release.prerelease {
        return Err("UPDATE_INVALID_RELEASE".into());
    }
    let asset = release
        .assets
        .into_iter()
        .find(|item| item.name == name)
        .ok_or("UPDATE_ASSET_MISSING")?;
    if asset.browser_download_url
        != format!("https://github.com/Coin-Cock/coincock/releases/download/{tag}/{name}")
        || asset.size == 0
        || asset.size > MAX_SIZE
    {
        return Err("UPDATE_INVALID_ASSET".into());
    }
    Ok(asset)
}

fn github_client() -> Result<reqwest::Client, String> {
    reqwest::Client::builder()
        .user_agent("CoinCock-Update")
        .timeout(std::time::Duration::from_secs(600))
        .redirect(reqwest::redirect::Policy::custom(|attempt| {
            if attempt.previous().len() >= 6 {
                return attempt.error("UPDATE_REDIRECT_LIMIT");
            }
            let url = attempt.url();
            if url.scheme() == "https"
                && matches!(
                    url.host_str(),
                    Some(
                        "github.com"
                            | "api.github.com"
                            | "release-assets.githubusercontent.com"
                            | "objects.githubusercontent.com"
                    )
                )
            {
                attempt.follow()
            } else {
                attempt.error("UPDATE_INVALID_HOST")
            }
        }))
        .build()
        .map_err(io_error)
}

fn checked_digest(asset: &Asset) -> Result<&str, String> {
    let digest = asset
        .digest
        .as_deref()
        .and_then(|value| value.strip_prefix("sha256:"));
    digest
        .filter(|d| d.len() == 64 && d.bytes().all(|b| b.is_ascii_hexdigit()))
        .ok_or_else(|| "UPDATE_DIGEST_MISSING".into())
}

#[tauri::command]
pub fn desktop_update_info(
    app: AppHandle,
    tag: Option<String>,
) -> Result<serde_json::Value, String> {
    let root = directory(&app)?;
    let pending = fs::read(root.join("pending.json"))
        .ok()
        .and_then(|bytes| serde_json::from_slice::<PendingInstall>(&bytes).ok());
    let path = tag
        .as_deref()
        .map(validated_tag)
        .transpose()?
        .map(|tag| root.join(tag));
    let asset = platform_asset().ok();
    Ok(serde_json::json!({
        "version": VERSION,
        "supported": asset.is_some(),
        "platform": std::env::consts::OS,
        "arch": std::env::consts::ARCH,
        "directory": path,
        "downloaded": path.zip(asset).is_some_and(|(path, asset)| path.join(asset).is_file()),
        "pending": pending,
        "outcome": fs::read_to_string(root.join("outcome")).ok(),
    }))
}

#[tauri::command]
pub async fn desktop_update_download(app: AppHandle, tag: String) -> Result<(), String> {
    let name = platform_asset()?;
    let _operation = Operation::start()?;
    let asset = trusted_asset(&tag).await?;
    let expected = checked_digest(&asset)?;
    let path = directory(&app)?.join(validated_tag(&tag)?);
    create_download_directory(&path).map_err(io_error)?;
    let temporary = path.join("download.part");
    let result = async {
        let mut response = github_client()?
            .get(&asset.browser_download_url)
            .send()
            .await
            .map_err(io_error)?
            .error_for_status()
            .map_err(io_error)?;
        let mut output = fs::File::create(&temporary).map_err(io_error)?;
        let mut digest = Sha256::new();
        let mut size = 0;
        while let Some(chunk) = response.chunk().await.map_err(io_error)? {
            size += chunk.len() as u64;
            if size > asset.size {
                return Err("UPDATE_SIZE_MISMATCH".into());
            }
            digest.update(&chunk);
            output.write_all(&chunk).map_err(io_error)?;
        }
        if size != asset.size || format!("{:x}", digest.finalize()) != expected {
            return Err("UPDATE_DIGEST_MISMATCH".into());
        }
        output.sync_all().map_err(io_error)?;
        drop(output);
        fs::rename(&temporary, path.join(name)).map_err(io_error)
    }
    .await;
    if result.is_err() {
        let _ = fs::remove_file(&temporary);
    }
    result
}

#[tauri::command]
pub fn desktop_update_discard(app: AppHandle, tag: String) -> Result<(), String> {
    let _operation = Operation::start()?;
    let path = directory(&app)?.join(validated_tag(&tag)?);
    if path.exists() {
        fs::remove_dir_all(path).map_err(io_error)?;
    }
    Ok(())
}

#[tauri::command]
pub fn desktop_update_clear_result(app: AppHandle, id: String) -> Result<(), String> {
    let root = directory(&app)?;
    let pending = serde_json::from_slice::<PendingInstall>(
        &fs::read(root.join("pending.json")).map_err(io_error)?,
    )
    .map_err(io_error)?;
    if pending.id != id {
        return Err("UPDATE_JOB_NOT_FOUND".into());
    }
    desktop_update_discard(app, pending.tag)?;
    #[cfg(windows)]
    match fs::remove_file(root.join("outcome.exe")) {
        Ok(()) => {}
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => {}
        Err(error) => return Err(io_error(error)),
    }
    #[cfg(unix)]
    unix::clear_backup(&root)?;
    fs::remove_file(root.join("outcome")).map_err(io_error)?;
    fs::remove_file(root.join("pending.json")).map_err(io_error)
}

#[cfg(windows)]
fn launch_update_script(script: &str) -> Result<(), String> {
    use base64::Engine;
    use std::os::windows::process::CommandExt;
    let utf16 = script
        .encode_utf16()
        .flat_map(u16::to_le_bytes)
        .collect::<Vec<_>>();
    let encoded = base64::engine::general_purpose::STANDARD.encode(utf16);
    let powershell = PathBuf::from(std::env::var_os("SystemRoot").ok_or("UPDATE_PLATFORM")?)
        .join("System32/WindowsPowerShell/v1.0/powershell.exe");
    std::process::Command::new(powershell)
        .args(["-NoProfile", "-NonInteractive", "-EncodedCommand", &encoded])
        .creation_flags(0x08000000)
        .spawn()
        .map_err(io_error)?;
    Ok(())
}

#[cfg(windows)]
fn powershell_path(path: &std::path::Path) -> String {
    format!("'{}'", path.to_string_lossy().replace('\'', "''"))
}

#[tauri::command]
pub fn desktop_update_preflight() -> Result<(), String> {
    platform_asset()?;
    #[cfg(unix)]
    unix::preflight()?;
    Ok(())
}

#[tauri::command]
pub fn desktop_update_rollback(app: AppHandle, id: String) -> Result<(), String> {
    platform_asset()?;
    let _operation = Operation::start()?;
    let root = directory(&app)?;
    let pending = serde_json::from_slice::<PendingInstall>(
        &fs::read(root.join("pending.json")).map_err(io_error)?,
    )
    .map_err(io_error)?;
    if pending.id != id {
        return Err("UPDATE_ROLLBACK_UNAVAILABLE".into());
    }
    #[cfg(windows)]
    {
        if !root.join("outcome.exe").is_file() {
            return Err("UPDATE_ROLLBACK_UNAVAILABLE".into());
        }
        let script = format!(
            "$ErrorActionPreference='Stop'; $exe={exe}; $result={result}; \
             Wait-Process -Id {pid} -ErrorAction SilentlyContinue; \
             $outcome='rollback_failed'; \
             try {{ Copy-Item -LiteralPath ($result+'.exe') -Destination $exe -Force; $outcome='rolled_back' }} \
             finally {{ [IO.File]::WriteAllText($result,$outcome); Start-Process -FilePath $exe }}",
            exe=powershell_path(&std::env::current_exe().map_err(io_error)?),
            result=powershell_path(&root.join("outcome")),
            pid=std::process::id(),
        );
        launch_update_script(&script)?;
    }
    #[cfg(unix)]
    unix::launch_rollback(&root)?;
    app.exit(0);
    Ok(())
}

#[tauri::command]
pub async fn desktop_update_install(
    app: AppHandle,
    tag: String,
    id: String,
    server: String,
) -> Result<(), String> {
    desktop_update_preflight()?;
    let _operation = Operation::start()?;
    let root = directory(&app)?;
    if root.join("pending.json").exists() {
        return Err("UPDATE_ALREADY_PENDING".into());
    }
    let installer = root.join(validated_tag(&tag)?).join(platform_asset()?);
    let asset = trusted_asset(&tag).await?;
    let expected = checked_digest(&asset)?;
    let mut input = fs::File::open(&installer).map_err(io_error)?;
    let mut digest = Sha256::new();
    let size = std::io::copy(&mut input, &mut digest).map_err(io_error)?;
    if size != asset.size || format!("{:x}", digest.finalize()) != expected {
        return Err("UPDATE_DIGEST_MISMATCH".into());
    }
    drop(input);
    let pending = PendingInstall { id, server, tag };
    fs::write(
        root.join("pending.json"),
        serde_json::to_vec(&pending).map_err(io_error)?,
    )
    .map_err(io_error)?;
    #[cfg(windows)]
    let launched = launch_windows_install(&root, &installer);
    #[cfg(unix)]
    let launched = unix::launch_install(&root, &installer);
    if let Err(error) = launched {
        let _ = fs::remove_file(root.join("pending.json"));
        return Err(error);
    }
    app.exit(0);
    Ok(())
}

#[cfg(windows)]
fn launch_windows_install(
    root: &std::path::Path,
    installer: &std::path::Path,
) -> Result<(), String> {
    let current = std::env::current_exe().map_err(io_error)?;
    let script = format!(
            "$ErrorActionPreference='Stop'; $exe={exe}; $installer={installer}; $result={result}; \
             $backup=$result+'.exe'; Wait-Process -Id {pid} -ErrorAction SilentlyContinue; \
             $outcome='failed'; try {{ Copy-Item -LiteralPath $exe -Destination $backup -Force; \
             $p=Start-Process -FilePath $installer -ArgumentList '/S','/UPDATE' -Wait -PassThru; \
             if ($p.ExitCode -eq 0) {{ $outcome='installed' }} }} finally {{ \
             if ($outcome -eq 'failed' -and (Test-Path -LiteralPath $backup)) {{ Copy-Item -LiteralPath $backup -Destination $exe -Force }}; \
             [IO.File]::WriteAllText($result,$outcome); \
             Start-Process -FilePath $exe }}",
            exe=powershell_path(&current), installer=powershell_path(installer),
            result=powershell_path(&root.join("outcome")), pid=std::process::id(),
        );
    launch_update_script(&script).map_err(|_| "UPDATE_INSTALL_FAILED".into())
}
