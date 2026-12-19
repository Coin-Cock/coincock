fn main() {
    let release_path = "../version_frontend (Only For Release)";
    println!("cargo:rerun-if-changed={release_path}");
    let release_version = std::fs::read_to_string(release_path).expect("FRONTEND_VERSION_MISSING");
    let version = release_version.trim();
    assert!(version.len() == 4 && version.bytes().all(|byte| byte.is_ascii_digit()));
    println!("cargo:rustc-env=COINCOCK_FRONTEND_RELEASE={version}");
    tauri_build::build()
}
