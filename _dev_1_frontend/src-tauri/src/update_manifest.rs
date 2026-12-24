use minisign_verify::{PublicKey, Signature};
use serde::Deserialize;
use std::collections::BTreeMap;

pub const MAX_SIZE: u64 = 512 * 1024 * 1024;
pub const COMPONENT_VERSION: &str = env!("COINCOCK_FRONTEND_RELEASE");
const INSTALLED_TAG: &str = env!("COINCOCK_RELEASE_TAG");
const PUBLIC_KEY: &str = include_str!("../../../_dev_2_backend/main_app/release-signing.pub");

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Manifest {
    schema: u32,
    tag: String,
    commit: String,
    frontend_version: String,
    backend_version: String,
    assets: BTreeMap<String, Asset>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Asset {
    pub sha256: String,
    pub size: u64,
}

fn digits(value: &str) -> bool {
    value.bytes().all(|byte| byte.is_ascii_digit())
}

fn digest(value: &str) -> bool {
    value.len() == 64
        && value
            .bytes()
            .all(|byte| byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte))
}

pub fn validated_tag(tag: &str) -> Result<&str, &'static str> {
    let version = tag.strip_prefix('v').ok_or("UPDATE_INVALID_TAG")?;
    let mut parts = version.split('.');
    for _ in 0..3 {
        let part = parts.next().ok_or("UPDATE_INVALID_TAG")?;
        if !part
            .parse::<u64>()
            .is_ok_and(|number| number.to_string() == part)
        {
            return Err("UPDATE_INVALID_TAG");
        }
    }
    if parts.next().is_some() {
        return Err("UPDATE_INVALID_TAG");
    }
    Ok(tag)
}

fn version(tag: &str) -> Result<Vec<u64>, &'static str> {
    Ok(validated_tag(tag)?[1..]
        .split('.')
        .map(|part| part.parse::<u64>().unwrap())
        .collect())
}

pub fn github_client() -> Result<reqwest::Client, &'static str> {
    reqwest::Client::builder()
        .user_agent("CoinCock-Update")
        .timeout(std::time::Duration::from_secs(600))
        .redirect(reqwest::redirect::Policy::custom(|attempt| {
            let url = attempt.url();
            if attempt.previous().len() < 6
                && url.scheme() == "https"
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
        .map_err(|_| "UPDATE_DOWNLOAD_FAILED")
}

pub fn asset_url(tag: &str, name: &str) -> String {
    format!("https://github.com/Coin-Cock/coincock/releases/download/{tag}/{name}")
}

async fn fetch(
    client: &reqwest::Client,
    tag: &str,
    name: &str,
    limit: usize,
) -> Result<Vec<u8>, &'static str> {
    let mut response = client
        .get(asset_url(tag, name))
        .send()
        .await
        .and_then(reqwest::Response::error_for_status)
        .map_err(|_| "UPDATE_SIGNATURE_INVALID")?;
    let mut content = Vec::new();
    while let Some(chunk) = response
        .chunk()
        .await
        .map_err(|_| "UPDATE_SIGNATURE_INVALID")?
    {
        if chunk.len() > limit - content.len() {
            return Err("UPDATE_SIGNATURE_INVALID");
        }
        content.extend_from_slice(&chunk);
    }
    Ok(content)
}

pub(crate) fn verify_asset(
    manifest: &[u8],
    signature: &[u8],
    key: &str,
    tag: &str,
    name: &str,
    installed: &str,
) -> Result<Asset, &'static str> {
    const INVALID: &str = "UPDATE_SIGNATURE_INVALID";
    let public = PublicKey::decode(key).map_err(|_| INVALID)?;
    let proof = Signature::decode(std::str::from_utf8(signature).map_err(|_| INVALID)?)
        .map_err(|_| INVALID)?;
    public
        .verify(manifest, &proof, false)
        .map_err(|_| INVALID)?;
    let mut release: Manifest = serde_json::from_slice(manifest).map_err(|_| INVALID)?;
    if release.schema != 1
        || release.tag != tag
        || !digest(&release.commit)
        || release.frontend_version.len() != 4
        || !digits(&release.frontend_version)
        || release.backend_version.len() != 4
        || !digits(&release.backend_version)
    {
        return Err(INVALID);
    }
    if release.frontend_version.as_str() < installed
        || (name != "coincock-frontend-android.apk" && release.frontend_version == installed)
        || version(tag)? <= version(INSTALLED_TAG)?
    {
        return Err("UPDATE_RELEASE_DOWNGRADE");
    }
    let asset = release.assets.remove(name).ok_or("UPDATE_ASSET_MISSING")?;
    if asset.size == 0 || asset.size > MAX_SIZE || !digest(&asset.sha256) {
        return Err("UPDATE_INVALID_ASSET");
    }
    Ok(asset)
}

pub async fn trusted_asset(
    client: &reqwest::Client,
    tag: &str,
    name: &str,
) -> Result<Asset, &'static str> {
    validated_tag(tag)?;
    let (manifest, proof) = tokio::try_join!(
        fetch(client, tag, "coincock-release.json", 32 << 10),
        fetch(client, tag, "coincock-release.json.minisig", 4096),
    )?;
    verify_asset(&manifest, &proof, PUBLIC_KEY, tag, name, COMPONENT_VERSION)
}
