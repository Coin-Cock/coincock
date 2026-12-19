import api from '@/services/api/client'
import { runWithTwoStep } from '@/services/api/twoStepVerification'

let cachedPublicKey = null

const encoder = new TextEncoder()
const decoder = new TextDecoder()

const bytesToBase64Url = (bytes) => {
  let binary = ''
  const source = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes)
  source.forEach((byte) => {
    binary += String.fromCharCode(byte)
  })
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/g, '')
}

const base64UrlToBytes = (value) => {
  const normalized = String(value || '').replace(/-/g, '+').replace(/_/g, '/')
  const padded = normalized.padEnd(Math.ceil(normalized.length / 4) * 4, '=')
  const binary = atob(padded)
  const bytes = new Uint8Array(binary.length)
  for (let index = 0; index < binary.length; index += 1) {
    bytes[index] = binary.charCodeAt(index)
  }
  return bytes
}

const pemToDerBytes = (pem) => {
  const body = String(pem || '')
    .replace('-----BEGIN PUBLIC KEY-----', '')
    .replace('-----END PUBLIC KEY-----', '')
    .replace(/\s+/g, '')
  return base64UrlToBytes(body.replace(/\+/g, '-').replace(/\//g, '_'))
}

const getApiAccountPublicKey = async () => {
  if (cachedPublicKey) return cachedPublicKey
  const { data } = await api.get('/account/api-accounts/crypto/public-key')
  cachedPublicKey = await crypto.subtle.importKey(
    'spki',
    pemToDerBytes(data?.public_key),
    { name: 'RSA-OAEP', hash: 'SHA-256' },
    false,
    ['encrypt'],
  )
  return cachedPublicKey
}

const createApiAccountSession = async () => {
  const publicKey = await getApiAccountPublicKey()
  const aesKey = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, true, [
    'encrypt',
    'decrypt',
  ])
  const rawKey = await crypto.subtle.exportKey('raw', aesKey)
  const wrappedKey = await crypto.subtle.encrypt({ name: 'RSA-OAEP' }, publicKey, rawKey)
  return {
    aesKey,
    headerValue: bytesToBase64Url(wrappedKey),
  }
}

const encryptJson = async (session, payload) => {
  const nonce = crypto.getRandomValues(new Uint8Array(12))
  const ciphertext = await crypto.subtle.encrypt(
    { name: 'AES-GCM', iv: nonce },
    session.aesKey,
    encoder.encode(JSON.stringify(payload || {})),
  )
  return {
    nonce: bytesToBase64Url(nonce),
    ciphertext: bytesToBase64Url(ciphertext),
  }
}

const decryptJson = async (session, payload) => {
  if (!payload?.nonce || !payload?.ciphertext) return {}
  const plaintext = await crypto.subtle.decrypt(
    { name: 'AES-GCM', iv: base64UrlToBytes(payload.nonce) },
    session.aesKey,
    base64UrlToBytes(payload.ciphertext),
  )
  return JSON.parse(decoder.decode(plaintext))
}

const normalizeApiAccountResponse = async (session, account) => {
  const maskedParams = await decryptJson(session, account?.encrypted_masked_params)
  const selectorId = String(account?.selector_id || '')
  const accountId = String(account?.account_id || account?.id || '')
  return {
    id: selectorId,
    selectorId,
    accountId,
    nickname: String(account?.nickname || accountId),
    exchangeId: String(account?.exchange_id || ''),
    network: account?.is_demo ? 'DEMO' : 'LIVE',
    tradingPanelVisible: account?.trading_panel_visible !== false,
    source: 'managed',
    params: maskedParams,
  }
}

const normalizeLayoutRows = (rows) =>
  (Array.isArray(rows) ? rows : []).map((row, index) => ({
    id: String(row?.id || `api-account-row-${index + 1}`),
    items: Array.isArray(row?.items) ? row.items.map((item) => String(item || '')).filter(Boolean) : [],
    align: 'left',
  }))

export const fetchApiAccounts = async () => {
  const session = await createApiAccountSession()
  const { data } = await api.get('/account/api-accounts', {
    headers: {
      'x-api-account-session-key': session.headerValue,
    },
  })
  const accounts = []
  for (const account of Array.isArray(data?.accounts) ? data.accounts : []) {
    accounts.push(await normalizeApiAccountResponse(session, account))
  }
  return {
    accounts,
    rows: normalizeLayoutRows(data?.layout_rows),
  }
}

export const createApiAccount = async (account) => {
  const session = await createApiAccountSession()
  const encryptedParams = await encryptJson(session, { params: account?.params || {} })
  const { data } = await api.post(
    '/account/api-accounts',
    {
      accountId: account.accountId,
      exchangeId: account.exchangeId,
      nickname: account.nickname,
      isDemo: account.network === 'DEMO',
      encryptedParams,
    },
    {
      headers: {
        'x-api-account-session-key': session.headerValue,
      },
    },
  )
  return {
    account: await normalizeApiAccountResponse(session, data?.account || {}),
    rows: normalizeLayoutRows(data?.layout_rows),
  }
}

export const updateApiAccount = async (accountId, payload) => {
  const session = await createApiAccountSession()
  const send = () => api.patch(`/account/api-accounts/${encodeURIComponent(accountId)}`, payload, {
    headers: {
      'x-api-account-session-key': session.headerValue,
    },
  })
  const response = payload.isDemo === true ? await runWithTwoStep('switch_account_to_demo', send) : await send()
  if (response) return normalizeApiAccountResponse(session, response.data?.account || {})
}

export const deleteApiAccount = async (accountId, isDemo) => {
  const response = await runWithTwoStep(
    'delete_live_account',
    () => api.delete(`/account/api-accounts/${encodeURIComponent(accountId)}`),
    { checkFirst: !isDemo },
  )
  if (response) return { rows: normalizeLayoutRows(response.data?.layout_rows) }
}

export const saveApiAccountLayout = async (rows) => {
  const { data } = await api.put('/account/api-accounts/layout', {
    rows: normalizeLayoutRows(rows),
  })
  return normalizeLayoutRows(data?.layout_rows)
}
