import { invoke } from '@tauri-apps/api/core'
import { shallowRef } from 'vue'
import { browserCredential, browserDevice } from './browserCredential'
import { authorizationClientId } from './authorizationClient'
import { isWebsiteDemo } from '@/websiteDemo/mode'
import { isAppleWebBuild, isNative } from './clientPlatform'
import { clearTwoStepWindow } from './twoStepWindow'

export const serverAddress = shallowRef('')
export const authorizationState = shallowRef(isWebsiteDemo ? 'unauthenticated' : 'checking')
export let credentialVersion = 0
let browserToken = ''
let credentialRemoval = Promise.resolve()

export function normalizeAddress(value) {
  const url = new URL(value.trim())
  const loopback = ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname)
  if (
    (url.protocol !== 'https:' && !(url.protocol === 'http:' && loopback)) ||
    url.username || url.password || url.search || url.hash || url.pathname !== '/'
  ) {
    throw new Error('INVALID_SERVER_ADDRESS')
  }
  return url.origin
}

async function readBrowserConnection() {
  const stored = await browserCredential('get')
  if (!stored) return null
  const address = normalizeAddress(stored.address)
  if (isAppleWebBuild && address !== window.location.origin) return null
  return { ...stored, address }
}

export async function loadSavedConnection() {
  if (isWebsiteDemo) return false
  try {
    if (isNative) {
      const stored = await invoke('backend_address')
      if (!stored) return false
      serverAddress.value = normalizeAddress(stored)
      return await invoke('backend_has_credential')
    }
    const stored = await readBrowserConnection()
    if (!stored) return false
    serverAddress.value = stored.address
    browserToken = stored.token
    return Boolean(browserToken)
  } catch {
    return false
  }
}

export function getBrowserToken() {
  return browserToken
}

export function clearConnectionCredential(state = 'unauthenticated') {
  if (isWebsiteDemo) return Promise.resolve()
  credentialVersion++
  clearTwoStepWindow()
  const token = browserToken
  browserToken = ''
  credentialRemoval = isNative
    ? invoke('forget_backend_credential')
    : navigator.locks.request('coincock.authorization', async () => {
        const stored = await browserCredential('get')
        if (stored?.token === token) await browserCredential('delete')
      })
  authorizationState.value = state
  return credentialRemoval
}

export function addressFromFields(hostValue, portValue) {
  const input = hostValue.trim().replace(/^https:\/\//i, '').replace(/\/$/, '')
  const host = !input.startsWith('[') && input.split(':').length > 2 ? `[${input}]` : input
  if (!/^(?:\[[a-f\d:.]+\]|[^:/\\?#@\s]+)$/i.test(host) ||
      !/^\d{1,5}$/.test(portValue) || Number(portValue) < 1 || Number(portValue) > 65535) {
    throw new Error('INVALID_SERVER_ADDRESS')
  }
  return normalizeAddress(`https://${host}:${portValue}`)
}

async function retireBrowserToken(address, token) {
  const response = await fetch(`${address}/authorization/session`, {
    method: 'DELETE',
    headers: { 'x-trade-token': token },
    redirect: 'error',
    signal: AbortSignal.timeout(6000),
  })
  if (response.status === 204) return
  if (response.status === 403) {
    const { detail } = await response.json()
    if (['TRADE_AUTH_REVOKED', 'TRADE_AUTH_INVALID'].includes(detail?.code)) return
  }
  throw new Error('BACKEND_PREVIOUS_CREDENTIAL_REVOKE_FAILED')
}

export async function pairConnection(address, code, confirmReplacement, trustDialog) {
  if (isWebsiteDemo) return false
  if (isAppleWebBuild && address !== window.location.origin) throw new Error('BACKEND_AUTH_ORIGIN_MISMATCH')
  const revoked = authorizationState.value === 'revoked'
  await credentialRemoval.catch(() => {})
  if (isNative) {
    const replace = await invoke('backend_has_credential')
    if (replace && !revoked && !confirmReplacement()) return false
    const clientId = await authorizationClientId()
    const origin = await invoke('pair_backend', { address, code, replace, clientId, trustDialog })
      .catch((error) => {
        if (error === 'BACKEND_TRUST_CANCELLED') return null
        throw error
      })
    if (!origin) return false
    credentialVersion++
    clearTwoStepWindow()
    serverAddress.value = origin
    return true
  }
  return navigator.locks.request('coincock.authorization', async () => {
    const previous = await readBrowserConnection()
    if (previous?.token && !confirmReplacement()) return false
    await pairBrowserConnection(address, code, previous)
    clearTwoStepWindow()
    return true
  })
}

async function pairBrowserConnection(address, code, previous) {
  let bundle
  try {
    if (!code.startsWith('cc1.') || code.length > 16384) throw new Error('PAIR_CODE_INVALID')
    const bytes = Uint8Array.from(atob(code.slice(4).replace(/-/g, '+').replace(/_/g, '/')),
      (character) => character.charCodeAt(0))
    bundle = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes))
    if ((bundle.ca !== null && typeof bundle.ca !== 'string') || typeof bundle.code !== 'string' ||
        !/^[0-9ABCDEFGHJKMNPQRSTVWXYZ]{5}(?:-[0-9ABCDEFGHJKMNPQRSTVWXYZ]{5}){3}$/i.test(bundle.code)) {
      throw new Error('PAIR_CODE_INVALID')
    }
    bundle.origin = normalizeAddress(bundle.origin)
    if (bundle.web_origin !== undefined) bundle.web_origin = normalizeAddress(bundle.web_origin)
  } catch {
    throw new Error('PAIR_CODE_INVALID')
  }
  const issuedAddress = isAppleWebBuild ? bundle.web_origin : bundle.origin
  if (issuedAddress !== address) throw new Error('BACKEND_AUTH_ORIGIN_MISMATCH')
  const clientId = await authorizationClientId()
  const previousToken = previous?.token
  const sameServer = previous?.address === address
  const response = await fetch(`${address}/authorization/pair`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(sameServer && previousToken ? { 'x-trade-token': previousToken } : {}),
    },
    redirect: 'error',
    signal: AbortSignal.timeout(15000),
    body: JSON.stringify({ code: bundle.code, device: browserDevice(), client_id: clientId }),
  })
  if (!response.ok) throw new Error(response.status === 429 ? 'PAIR_RATE_LIMITED' : 'PAIR_CODE_INVALID')
  const { token, pending } = await response.json()
  if (!token) throw new Error('BACKEND_CONNECTION_SAVE_FAILED')
  if (previousToken && !sameServer) {
    try {
      await retireBrowserToken(previous.address, previousToken)
    } catch {
      await retireBrowserToken(address, token).catch(() => {})
      throw new Error('BACKEND_PREVIOUS_CREDENTIAL_REVOKE_FAILED')
    }
  }
  try {
    await browserCredential('put', { address, token })
  } catch {
    if (!pending) await retireBrowserToken(address, token).catch(() => {})
    throw new Error('BACKEND_CONNECTION_SAVE_FAILED')
  }
  credentialVersion++
  browserToken = token
  serverAddress.value = address
}
