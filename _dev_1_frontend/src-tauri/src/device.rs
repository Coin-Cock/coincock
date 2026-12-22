#[cfg(any(windows, target_os = "macos"))]
use std::process::Command;

#[cfg(windows)]
pub fn model() -> String {
    use std::os::windows::process::CommandExt;
    let output = Command::new("powershell.exe")
        .creation_flags(0x08000000)
        .args([
            "-NoProfile", "-NonInteractive", "-Command",
            "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); $pc=Get-CimInstance Win32_ComputerSystem; ('{0} {1}' -f $pc.Manufacturer,$pc.Model).Trim()",
        ])
        .output();
    describe(output, "Windows")
}

#[cfg(target_os = "macos")]
pub fn model() -> String {
    describe(
        Command::new("/usr/sbin/sysctl")
            .args(["-n", "hw.model"])
            .output(),
        "macOS",
    )
}

#[cfg(target_os = "linux")]
pub fn model() -> String {
    let model =
        std::fs::read_to_string("/sys/devices/virtual/dmi/id/product_name").unwrap_or_default();
    format_model(model.trim(), "Linux")
}

#[cfg(target_os = "android")]
pub fn model() -> String {
    "Android".to_owned()
}

#[cfg(any(windows, target_os = "macos"))]
fn describe(output: std::io::Result<std::process::Output>, system: &str) -> String {
    let model = output
        .ok()
        .filter(|out| out.status.success())
        .map(|out| String::from_utf8_lossy(&out.stdout).trim().to_string())
        .unwrap_or_default();
    format_model(&model, system)
}

#[cfg(desktop)]
fn format_model(model: &str, system: &str) -> String {
    if model.is_empty() {
        return system.to_owned();
    }
    format!("{model} · {system}").chars().take(120).collect()
}
