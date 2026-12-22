use std::time::Duration;

use base64::{engine::general_purpose::URL_SAFE_NO_PAD, Engine};
use reqwest::{redirect::Policy, Certificate, Client, ClientBuilder, Url};
use serde::{Deserialize, Serialize};
use tauri::WebviewWindow;
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons, MessageDialogKind};

const BUNDLE_PREFIX: &str = "cc1.";
const MAX_AUTH_CODE_LENGTH: usize = 16_384;
const TLS_ERROR: &str = "BACKEND_TLS_VERIFICATION_FAILED";

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Bundle {
    pub origin: String,
    pub ca: Option<String>,
    pub code: String,
    #[serde(rename = "web_origin")]
    _web_origin: Option<String>,
}

#[derive(Clone, Deserialize, Serialize)]
pub struct TrustedCertificate {
    pub ca: String,
}

fn valid_code(code: &str) -> bool {
    let mut count = 0;
    for byte in code.bytes().filter(|byte| *byte != b'-') {
        if !b"0123456789ABCDEFGHJKMNPQRSTVWXYZ".contains(&byte.to_ascii_uppercase()) {
            return false;
        }
        count += 1;
    }
    count == 20
}

pub fn unpack(input: &str) -> Result<Bundle, &'static str> {
    let input: String = input
        .chars()
        .filter(|character| !character.is_whitespace() && *character != '\u{200b}')
        .collect();
    if input.len() > MAX_AUTH_CODE_LENGTH {
        return Err("PAIR_CODE_INVALID");
    }
    let payload = input
        .strip_prefix(BUNDLE_PREFIX)
        .ok_or("PAIR_CODE_INVALID")?;
    let bytes = URL_SAFE_NO_PAD
        .decode(payload)
        .map_err(|_| "PAIR_CODE_INVALID")?;
    let bundle: Bundle = serde_json::from_slice(&bytes).map_err(|_| "PAIR_CODE_INVALID")?;
    if !valid_code(&bundle.code) {
        return Err("PAIR_CODE_INVALID");
    }
    Ok(bundle)
}

pub fn client_builder() -> ClientBuilder {
    Client::builder()
        .redirect(Policy::none())
        .connect_timeout(Duration::from_secs(10))
}

pub fn private_client(ca: &str) -> Result<Client, &'static str> {
    const ERROR: &str = "PAIR_CODE_INVALID";
    let der = URL_SAFE_NO_PAD.decode(ca).map_err(|_| ERROR)?;
    let certificate = Certificate::from_der(&der).map_err(|_| ERROR)?;
    client_builder()
        .use_rustls_tls()
        .tls_built_in_root_certs(false)
        .add_root_certificate(certificate)
        .no_proxy()
        .https_only(true)
        .build()
        .map_err(|_| ERROR)
}

#[derive(Deserialize)]
pub struct TrustDialog {
    title: String,
    message: String,
    confirm: String,
    cancel: String,
}

pub async fn confirm(
    window: WebviewWindow,
    text: TrustDialog,
    url: &Url,
) -> Result<(), &'static str> {
    let address = format!(
        "{}://{}:{}",
        url.scheme(),
        url.host_str().ok_or("INVALID_SERVER_ADDRESS")?,
        url.port_or_known_default()
            .ok_or("INVALID_SERVER_ADDRESS")?
    );
    let (reply, result) = tokio::sync::oneshot::channel();
    let parent = window.clone();
    window
        .run_on_main_thread(move || {
            let dialog = parent
                .dialog()
                .message(format!("{}\n\n{}", text.message, address))
                .title(text.title)
                .kind(MessageDialogKind::Warning)
                .buttons(MessageDialogButtons::OkCancelCustom(
                    text.confirm,
                    text.cancel,
                ));
            #[cfg(desktop)]
            let dialog = dialog.parent(&parent);
            dialog.show(move |confirmed| {
                let _ = reply.send(confirmed);
            });
        })
        .map_err(|_| "BACKEND_TRUST_CANCELLED")?;
    match result.await {
        Ok(true) => Ok(()),
        _ => Err("BACKEND_TRUST_CANCELLED"),
    }
}

pub async fn verify(client: &Client, url: &Url) -> Result<(), &'static str> {
    let response = client
        .get(url.join("ready").map_err(|_| TLS_ERROR)?)
        .timeout(Duration::from_secs(10))
        .send()
        .await
        .map_err(|_| TLS_ERROR)?;
    if response.status() != reqwest::StatusCode::OK {
        return Err(TLS_ERROR);
    }
    Ok(())
}
