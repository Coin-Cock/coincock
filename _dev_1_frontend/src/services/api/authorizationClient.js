import { invoke, isTauri } from '@tauri-apps/api/core'
import { browserDevice } from './browserCredential'

const CLIENT_ID_KEY = 'coincock.authorization.client_id'
let deviceName

function readClientId() {
  let id = localStorage.getItem(CLIENT_ID_KEY)
  if (!id) {
    id = Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) =>
      byte.toString(16).padStart(2, '0'),
    ).join('')
    localStorage.setItem(CLIENT_ID_KEY, id)
  }
  return id
}

export async function authorizationClientId() {
  return isTauri() ? readClientId() : navigator.locks.request(CLIENT_ID_KEY, readClientId)
}

export async function describeAuthorizationClient() {
  const client_id = await authorizationClientId()
  deviceName ??= isTauri() ? await invoke('authorization_device') : browserDevice()
  return { client_id, device: deviceName }
}
