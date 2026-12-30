import api from '@/services/api/client'

const normalizeLayoutRows = (rows) =>
  (Array.isArray(rows) ? rows : []).map((row, index) => ({
    id: String(row?.id || `telegram-account-row-${index + 1}`),
    items: Array.isArray(row?.items) ? row.items.map((item) => String(item || '')).filter(Boolean) : [],
    align: 'left',
  }))

export const normalizeTelegramAccountResponse = (account) => {
  const telegramAccountId = String(account?.telegram_account_id || account?.telegramAccountId || '').trim()
  const username = String(account?.authorized_username || account?.authorizedUsername || '').trim()
  const displayName = String(account?.authorized_display_name || account?.authorizedDisplayName || '').trim()
  const phone = String(account?.phone || '').trim()
  const label = String(account?.label || '').trim()
  const nickname = label || displayName || username || phone || telegramAccountId
  return {
    id: telegramAccountId,
    accountId: telegramAccountId,
    nickname,
    platformId: 'telegram',
    platformName: 'Telegram',
    source: 'managed',
    phone,
    enabled: account?.enabled !== false,
    authorized: Boolean(account?.authorized),
    authorizedUserId: account?.authorized_user_id ?? account?.authorizedUserId ?? null,
    authorizedUsername: username,
    authorizedDisplayName: displayName,
    params: {
      apiId: String(account?.api_id ?? account?.apiId ?? ''),
      apiHash: String(account?.api_hash_masked ?? account?.apiHashMasked ?? ''),
    },
  }
}

export const fetchTelegramAccounts = async (signal) => {
  const { data } = await api.get('/telegram-monitor/accounts', { signal })
  return {
    accounts: (Array.isArray(data?.accounts) ? data.accounts : []).map(normalizeTelegramAccountResponse),
    rows: normalizeLayoutRows(data?.layout_rows),
  }
}

export const createTelegramAccount = async ({ apiId, apiHash, label = '', enabled = true }) => {
  const { data } = await api.post('/telegram-monitor/accounts', {
    apiId: Number.parseInt(apiId, 10),
    apiHash,
    label,
    enabled,
  })
  return normalizeTelegramAccountResponse(data?.account || {})
}

export const updateTelegramAccount = async (telegramAccountId, payload) => {
  const { data } = await api.patch(`/telegram-monitor/accounts/${encodeURIComponent(telegramAccountId)}`, payload)
  return normalizeTelegramAccountResponse(data?.account || {})
}

export const deleteTelegramAccount = async (telegramAccountId) => {
  const { data } = await api.delete(`/telegram-monitor/accounts/${encodeURIComponent(telegramAccountId)}`)
  return {
    rows: normalizeLayoutRows(data?.layout_rows),
  }
}

export const saveTelegramAccountLayout = async (rows) => {
  const { data } = await api.put('/telegram-monitor/accounts/layout', {
    rows: normalizeLayoutRows(rows),
  })
  return normalizeLayoutRows(data?.layout_rows)
}

export const startTelegramAuth = async (telegramAccountId, payload = {}) => {
  const { data } = await api.post(
    `/telegram-monitor/accounts/${encodeURIComponent(telegramAccountId)}/auth/start`,
    payload,
  )
  return data || {}
}

export const submitTelegramAuthCode = async (telegramAccountId, code) => {
  const { data } = await api.post(
    `/telegram-monitor/accounts/${encodeURIComponent(telegramAccountId)}/auth/code`,
    { code },
  )
  return data || {}
}

export const submitTelegramAuthPassword = async (telegramAccountId, password) => {
  const { data } = await api.post(
    `/telegram-monitor/accounts/${encodeURIComponent(telegramAccountId)}/auth/password`,
    { password },
  )
  return data || {}
}

export const logoutTelegramAccount = async (telegramAccountId) => {
  const { data } = await api.post(`/telegram-monitor/accounts/${encodeURIComponent(telegramAccountId)}/logout`)
  return normalizeTelegramAccountResponse(data?.account || {})
}
