fn main() {
    let release_path = "../version_frontend (Only For Release)";
    println!("cargo:rerun-if-changed={release_path}");
    let release_version = std::fs::read_to_string(release_path).expect("FRONTEND_VERSION_MISSING");
    let version = release_version.trim();
    assert!(version.len() == 4 && version.bytes().all(|byte| byte.is_ascii_digit()));
    println!("cargo:rustc-env=COINCOCK_FRONTEND_RELEASE={version}");
    let metadata = "../../_dev_2_backend/version_release";
    println!("cargo:rerun-if-changed={metadata}");
    let release = std::fs::read_to_string(metadata).expect("RELEASE_METADATA_MISSING");
    let tag = release
        .lines()
        .filter_map(|line| line.trim().strip_prefix('[')?.strip_suffix(']'))
        .find(|line| *line != "0.0.0")
        .expect("RELEASE_TAG_MISSING");
    println!("cargo:rustc-env=COINCOCK_RELEASE_TAG=v{tag}");
    tauri_build::build()
}
