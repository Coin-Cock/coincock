use std::{
    collections::HashMap,
    fs,
    path::PathBuf,
    sync::{Arc, Mutex, RwLock},
    time::Duration,
};

use base64::{engine::general_purpose::STANDARD, Engine};
use reqwest::{header::HeaderValue, Client, Method, Url};
use serde::{Deserialize, Serialize};
use tauri::{ipc::Channel, State, WebviewWindow};
use tokio::sync::oneshot;

use crate::backend_trust::{self, TrustDialog, TrustedCertificate};
use crate::token_store::CredentialStore;

#[derive(Deserialize, Serialize)]
struct Connection {
    address: String,
    #[serde(default, skip_serializing_if = "HashMap::is_empty")]
    trusted_ca: HashMap<String, TrustedCertificate>,
}

struct ActiveConnection {
    address: Url,
    client: Client,
    trusted_ca: HashMap<String, TrustedCertificate>,
}

pub struct Backend {
    active: RwLock<Option<Arc<ActiveConnection>>>,
    connection_path: PathBuf,
    credentials: CredentialStore,
    system_client: Client,
    requests: Mutex<HashMap<String, oneshot::Sender<()>>>,
    credential_lock: tokio::sync::Mutex<()>,
}

fn parse_address(address: &str) -> Option<Url> {
    let url = Url::parse(address).ok()?;
    let loopback = matches!(url.host_str(), Some("localhost" | "127.0.0.1" | "[::1]"));
    if !(url.scheme() == "https" || (url.scheme() == "http" && loopback))
        || url.host().is_none()
        || !url.username().is_empty()
        || url.password().is_some()
        || url.query().is_some()
        || url.fragment().is_some()
        || url.path() != "/"
    {
        return None;
    }
    Some(url)
}

impl Backend {
    pub fn new(path: PathBuf, credentials: CredentialStore) -> Result<Self, reqwest::Error> {
        let system_client = backend_trust::client_builder().build()?;
        let active = fs::read_to_string(&path)
            .ok()
            .and_then(|text| serde_json::from_str::<Connection>(&text).ok())
            .and_then(|connection| {
                let address = parse_address(&connection.address)?;
                let client = match connection
                    .trusted_ca
                    .get(&address.origin().ascii_serialization())
                {
                    Some(trust) => backend_trust::private_client(&trust.ca).ok()?,
                    None => system_client.clone(),
                };
                Some(Arc::new(ActiveConnection {
                    address,
                    client,
                    trusted_ca: connection.trusted_ca,
                }))
            });
        Ok(Self {
            active: RwLock::new(active),
            connection_path: path,
            credentials,
            system_client,
            requests: Mutex::default(),
            credential_lock: tokio::sync::Mutex::default(),
        })
    }

    fn address(&self) -> Option<Url> {
        self.active
            .read()
            .ok()?
            .as_ref()
            .map(|active| active.address.clone())
    }

    #[cfg(target_os = "android")]
    pub async fn alert_monitor_target(
        &self,
    ) -> Option<(tokio::sync::MutexGuard<'_, ()>, String, Option<String>)> {
        let guard = self.credential_lock.lock().await;
        let active = self.active.read().ok()?;
        let active = active.as_ref()?;
        if active.address.scheme() != "https" {
            return None;
        }
        let origin = active.address.origin().ascii_serialization();
        let ca = active.trusted_ca.get(&origin).map(|trust| trust.ca.clone());
        Some((guard, origin, ca))
    }

    async fn send(
        &self,
        input: Request,
        stream: Channel<DownloadChunk>,
    ) -> Result<Reply, &'static str> {
        let guard = self.credential_lock.lock().await;
        let active = self
            .active
            .read()
            .ok()
            .and_then(|active| active.clone())
            .ok_or("BACKEND_ADDRESS_MISSING")?;
        let base = &active.address;
        if !input.uri.starts_with('/') || input.uri.starts_with("//") || input.uri.contains('\\') {
            return Err("INVALID_BACKEND_PATH");
        }
        let url = Url::parse(&format!(
            "{}{}",
            base.as_str().trim_end_matches('/'),
            input.uri
        ))
        .map_err(|_| "INVALID_BACKEND_PATH")?;
        if url.origin() != base.origin() {
            return Err("INVALID_BACKEND_PATH");
        }

        let credential = read_credential(&self.credentials, base)
            .await?
            .ok_or("BACKEND_CREDENTIAL_UNAVAILABLE")?;
        drop(guard);
        let mut token =
            HeaderValue::from_str(&credential).map_err(|_| "BACKEND_CREDENTIAL_INVALID")?;
        token.set_sensitive(true);

        let method =
            Method::from_bytes(input.method.as_bytes()).map_err(|_| "INVALID_BACKEND_METHOD")?;
        if !matches!(
            method,
            Method::GET
                | Method::HEAD
                | Method::POST
                | Method::PUT
                | Method::PATCH
                | Method::DELETE
        ) {
            return Err("INVALID_BACKEND_METHOD");
        }
        let mut request = active
            .client
            .request(method, url)
            .header("x-trade-token", token);
        for (name, value) in input.headers {
            if name.eq_ignore_ascii_case("x-two-step-window") {
                let mut value =
                    HeaderValue::from_str(&value).map_err(|_| "BACKEND_REQUEST_FAILED")?;
                value.set_sensitive(true);
                request = request.header("x-two-step-window", value);
                continue;
            }
            if matches!(
                name.to_ascii_lowercase().as_str(),
                "accept" | "content-type" | "x-api-account-session-key"
            ) {
                request = request.header(name, value);
            }
        }
        if let Some(body) = input.body {
            request = request.body(STANDARD.decode(body).map_err(|_| "INVALID_BACKEND_BODY")?);
        }
        if input.timeout > 0 {
            request = request.timeout(Duration::from_millis(input.timeout));
        }
        let mut response = request.send().await.map_err(|_| "BACKEND_REQUEST_FAILED")?;
        let status = response.status().as_u16();
        let headers = response
            .headers()
            .iter()
            .filter_map(|(name, value)| Some((name.to_string(), value.to_str().ok()?.to_owned())))
            .collect();
        let total = response.content_length();
        let mut loaded = 0;
        while let Some(chunk) = response
            .chunk()
            .await
            .map_err(|_| "BACKEND_REQUEST_FAILED")?
        {
            for part in chunk.chunks(192 * 1024) {
                loaded += part.len() as u64;
                stream
                    .send(DownloadChunk {
                        chunk: Some(STANDARD.encode(part)),
                        loaded,
                        total,
                    })
                    .map_err(|_| "BACKEND_RESPONSE_CHANNEL_CLOSED")?;
            }
        }
        stream
            .send(DownloadChunk {
                chunk: None,
                loaded,
                total,
            })
            .map_err(|_| "BACKEND_RESPONSE_CHANNEL_CLOSED")?;
        Ok(Reply { status, headers })
    }
}

#[derive(Deserialize)]
pub struct Request {
    method: String,
    uri: String,
    headers: HashMap<String, String>,
    body: Option<String>,
    timeout: u64,
}

#[derive(Serialize)]
pub struct DownloadChunk {
    chunk: Option<String>,
    loaded: u64,
    total: Option<u64>,
}

#[derive(Serialize)]
pub struct Reply {
    status: u16,
    headers: HashMap<String, String>,
}

#[tauri::command]
pub fn backend_address(state: State<'_, Backend>) -> Option<String> {
    state
        .address()
        .map(|url| url.origin().ascii_serialization())
}

#[tauri::command]
pub async fn backend_has_credential(state: State<'_, Backend>) -> Result<bool, &'static str> {
    match state.address() {
        Some(url) => Ok(read_credential(&state.credentials, &url).await?.is_some()),
        None => Ok(false),
    }
}

async fn read_credential(
    credentials: &CredentialStore,
    url: &Url,
) -> Result<Option<String>, &'static str> {
    let credentials = credentials.clone();
    let origin = url.origin().ascii_serialization();
    tauri::async_runtime::spawn_blocking(move || credentials.read(&origin))
        .await
        .map_err(|_| "BACKEND_CREDENTIAL_UNAVAILABLE")?
        .map_err(|_| "BACKEND_CREDENTIAL_UNAVAILABLE")
}

#[tauri::command]
pub async fn forget_backend_credential(state: State<'_, Backend>) -> Result<(), &'static str> {
    let _guard = state.credential_lock.lock().await;
    if let Some(url) = state.address() {
        let origin = url.origin().ascii_serialization();
        let credentials = state.credentials.clone();
        tauri::async_runtime::spawn_blocking(move || credentials.delete(&origin))
            .await
            .map_err(|_| "BACKEND_CREDENTIAL_UNAVAILABLE")?
            .map_err(|_| "BACKEND_CREDENTIAL_UNAVAILABLE")?;
    }
    Ok(())
}

async fn retire_credential(client: &Client, url: &Url, token: &str) -> Result<(), &'static str> {
    const ERROR: &str = "BACKEND_PREVIOUS_CREDENTIAL_REVOKE_FAILED";
    let mut token = HeaderValue::from_str(token).map_err(|_| ERROR)?;
    token.set_sensitive(true);
    let response = client
        .delete(url.join("authorization/session").map_err(|_| ERROR)?)
        .header("x-trade-token", token)
        .timeout(Duration::from_secs(6))
        .send()
        .await
        .map_err(|_| ERROR)?;
    match response.status().as_u16() {
        204 => Ok(()),
        403 => {
            let body: serde_json::Value = response.json().await.map_err(|_| ERROR)?;
            match body["detail"]["code"].as_str() {
                Some("TRADE_AUTH_REVOKED" | "TRADE_AUTH_INVALID") => Ok(()),
                _ => Err(ERROR),
            }
        }
        _ => Err(ERROR),
    }
}

#[derive(Deserialize)]
struct PairingReply {
    token: String,
    pending: bool,
}

#[tauri::command]
pub async fn authorization_device() -> Result<String, &'static str> {
    tauri::async_runtime::spawn_blocking(crate::device::model)
        .await
        .map_err(|_| "PAIR_DEVICE_INVALID")
}

#[tauri::command]
pub async fn pair_backend(
    state: State<'_, Backend>,
    window: WebviewWindow,
    address: String,
    code: String,
    replace: bool,
    client_id: String,
    trust_dialog: TrustDialog,
) -> Result<String, &'static str> {
    let _guard = state.credential_lock.lock().await;
    let url = parse_address(&address).ok_or("INVALID_SERVER_ADDRESS")?;
    let origin = url.origin().ascii_serialization();
    let bundle = backend_trust::unpack(&code)?;
    let previous = state.active.read().ok().and_then(|active| active.clone());
    let mut trusted_ca = previous
        .as_ref()
        .map(|active| active.trusted_ca.clone())
        .unwrap_or_default();
    let previous_token = match &previous {
        Some(previous) => read_credential(&state.credentials, &previous.address).await?,
        None => None,
    };
    if previous_token.is_some() && !replace {
        return Err("BACKEND_CONNECTION_SAVE_FAILED");
    }
    let same_server = previous
        .as_ref()
        .is_some_and(|previous| previous.address.origin() == url.origin());
    if url.scheme() != "https"
        || !parse_address(&bundle.origin).is_some_and(|bound| bound.origin() == url.origin())
    {
        return Err("BACKEND_AUTH_ORIGIN_MISMATCH");
    }
    let ca_changed = trusted_ca.get(&origin).map(|trust| &trust.ca) != bundle.ca.as_ref();
    let client = match &bundle.ca {
        Some(ca) => backend_trust::private_client(ca)?,
        None => state.system_client.clone(),
    };
    if ca_changed {
        backend_trust::confirm(window, trust_dialog, &url).await?;
    }
    backend_trust::verify(&client, &url).await?;
    match bundle.ca {
        Some(ca) => {
            trusted_ca.insert(origin.clone(), TrustedCertificate { ca });
        }
        None => {
            trusted_ca.remove(&origin);
        }
    }
    let code = bundle.code;
    let endpoint = url
        .join("authorization/pair")
        .map_err(|_| "INVALID_SERVER_ADDRESS")?;
    let device = authorization_device().await?;
    let mut request = client
        .post(endpoint)
        .timeout(Duration::from_secs(15))
        .json(&serde_json::json!({"code": code, "device": device, "client_id": client_id}));
    if let Some(token) = previous_token
        .as_deref()
        .filter(|_| same_server && !ca_changed)
    {
        let mut token = HeaderValue::from_str(token).map_err(|_| "BACKEND_CREDENTIAL_INVALID")?;
        token.set_sensitive(true);
        request = request.header("x-trade-token", token);
    }
    let response = request.send().await.map_err(|_| "BACKEND_REQUEST_FAILED")?;
    match response.status().as_u16() {
        200 => (),
        400 | 403 => return Err("PAIR_CODE_INVALID"),
        429 => return Err("PAIR_RATE_LIMITED"),
        _ => return Err("BACKEND_REQUEST_FAILED"),
    }
    let reply: PairingReply = response
        .json()
        .await
        .map_err(|_| "BACKEND_REQUEST_FAILED")?;
    let mut previous_origin = None;
    if let Some((previous, token)) = previous
        .as_ref()
        .zip(previous_token.as_deref())
        .filter(|_| !same_server)
    {
        if let Err(error) = retire_credential(&previous.client, &previous.address, token).await {
            let _ = retire_credential(&client, &url, &reply.token).await;
            return Err(error);
        }
        previous_origin = Some(previous.address.origin().ascii_serialization());
    }
    let saved_origin = origin.clone();
    let saved_trust = trusted_ca.clone();
    let path = state.connection_path.clone();
    let new_token = reply.token.clone();
    let pending = reply.pending;
    let credentials = state.credentials.clone();
    let saved = tauri::async_runtime::spawn_blocking(move || {
        if same_server && !ca_changed {
            return credentials
                .save(&saved_origin, &reply.token)
                .map_err(|_| "BACKEND_CONNECTION_SAVE_FAILED");
        }
        let folder = path.parent().ok_or("BACKEND_CONNECTION_SAVE_FAILED")?;
        fs::create_dir_all(folder).map_err(|_| "BACKEND_CONNECTION_SAVE_FAILED")?;
        let staging = path.with_extension("pending");
        let contents = serde_json::to_vec(&Connection {
            address: saved_origin.clone(),
            trusted_ca: saved_trust,
        })
        .map_err(|_| "BACKEND_CONNECTION_SAVE_FAILED")?;
        fs::write(&staging, contents).map_err(|_| "BACKEND_CONNECTION_SAVE_FAILED")?;
        if credentials.save(&saved_origin, &reply.token).is_err() {
            let _ = fs::remove_file(&staging);
            return Err("BACKEND_CONNECTION_SAVE_FAILED");
        }
        if let Some(previous) = previous_origin {
            if credentials.delete(&previous).is_err() {
                let _ = credentials.delete(&saved_origin);
                let _ = fs::remove_file(&staging);
                return Err("BACKEND_CONNECTION_SAVE_FAILED");
            }
        }
        if fs::rename(&staging, path).is_err() {
            let _ = credentials.delete(&saved_origin);
            let _ = fs::remove_file(&staging);
            return Err("BACKEND_CONNECTION_SAVE_FAILED");
        }
        Ok(())
    })
    .await;
    if !matches!(saved, Ok(Ok(()))) {
        if !pending {
            let _ = retire_credential(&client, &url, &new_token).await;
        }
        return Err("BACKEND_CONNECTION_SAVE_FAILED");
    }
    *state
        .active
        .write()
        .map_err(|_| "BACKEND_CONNECTION_SAVE_FAILED")? = Some(Arc::new(ActiveConnection {
        address: url,
        client,
        trusted_ca,
    }));
    Ok(origin)
}

#[tauri::command]
pub async fn backend_request(
    state: State<'_, Backend>,
    request_id: String,
    request: Request,
    stream: Channel<DownloadChunk>,
) -> Result<Reply, &'static str> {
    let (cancel, cancelled) = oneshot::channel();
    {
        let mut requests = state
            .requests
            .lock()
            .map_err(|_| "BACKEND_REQUEST_FAILED")?;
        if requests.contains_key(&request_id) {
            return Err("DUPLICATE_BACKEND_REQUEST");
        }
        requests.insert(request_id.clone(), cancel);
    }
    let result = tokio::select! {
        result = state.send(request, stream) => result,
        _ = cancelled => Err("BACKEND_REQUEST_CANCELLED"),
    };
    state
        .requests
        .lock()
        .map_err(|_| "BACKEND_REQUEST_FAILED")?
        .remove(&request_id);
    result
}

#[tauri::command]
pub fn cancel_backend_request(state: State<'_, Backend>, request_id: String) {
    if let Ok(mut requests) = state.requests.lock() {
        if let Some(cancel) = requests.remove(&request_id) {
            let _ = cancel.send(());
        }
    }
}
