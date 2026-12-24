use super::io_error;
use std::{
    env, fs, io,
    path::{Path, PathBuf},
    process::{Command, Stdio},
};

fn installed_app() -> Result<PathBuf, String> {
    let target = if cfg!(target_os = "linux") {
        PathBuf::from(env::var_os("APPIMAGE").ok_or("UPDATE_INSTALL_LOCATION")?)
    } else {
        let executable = env::current_exe().map_err(io_error)?;
        executable
            .parent()
            .and_then(Path::parent)
            .filter(|contents| contents.file_name().is_some_and(|name| name == "Contents"))
            .and_then(Path::parent)
            .filter(|bundle| {
                bundle
                    .extension()
                    .is_some_and(|extension| extension == "app")
            })
            .ok_or("UPDATE_INSTALL_LOCATION")?
            .to_owned()
    };
    fs::canonicalize(target).map_err(|_| "UPDATE_INSTALL_LOCATION".into())
}

fn helper(action: &str, target: &Path) -> Command {
    let mut command = Command::new("/bin/sh");
    command
        .args([
            "-c",
            include_str!("software_update_unix.sh"),
            "coincock-update",
            action,
        ])
        .arg(env::consts::OS)
        .arg(target)
        .current_dir("/")
        .env_remove("APPIMAGE")
        .env_remove("APPDIR")
        .env_remove("ARGV0")
        .env_remove("OWD")
        .env_remove("LD_LIBRARY_PATH")
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    command
}

pub(super) fn preflight() -> Result<(), String> {
    let target = installed_app()?;
    match helper("check", &target).status() {
        Ok(status) if status.success() => Ok(()),
        _ => Err("UPDATE_INSTALL_LOCATION".into()),
    }
}

pub(super) fn launch_install(root: &Path, installer: &Path, sha256: &str) -> Result<(), String> {
    launch("install", root, installer, sha256)
}

pub(super) fn launch_rollback(root: &Path) -> Result<(), String> {
    if !root.join("previous-app").exists() {
        return Err("UPDATE_ROLLBACK_UNAVAILABLE".into());
    }
    launch("rollback", root, Path::new(""), "")
}

fn launch(action: &str, root: &Path, installer: &Path, sha256: &str) -> Result<(), String> {
    helper(action, &installed_app()?)
        .arg(root)
        .arg(installer)
        .arg(std::process::id().to_string())
        .arg(sha256)
        .spawn()
        .map(|_| ())
        .map_err(|_| "UPDATE_INSTALL_FAILED".into())
}

pub(super) fn clear_backup(root: &Path) -> Result<(), String> {
    let previous = root.join("previous-app");
    let result = if cfg!(target_os = "macos") {
        fs::remove_dir_all(previous)
    } else {
        fs::remove_file(previous)
    };
    match result {
        Ok(()) => Ok(()),
        Err(error) if error.kind() == io::ErrorKind::NotFound => Ok(()),
        Err(error) => Err(io_error(error)),
    }
}
