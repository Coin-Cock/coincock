import api from '@/services/api/client'

const normalizeLayoutRows = (rows) =>
  (Array.isArray(rows) ? rows : []).map((row, index) => ({
    id: String(row?.id || `twitter-account-row-${index + 1}`),
    items: Array.isArray(row?.items) ? row.items.map((item) => String(item || '')).filter(Boolean) : [],
    align: 'left',
  }))

export const normalizeTwitterAccountResponse = (account) => {
  const twitterAccountId = String(account?.twitter_account_id || account?.twitterAccountId || '').trim()
  const label = String(account?.label || '').trim()
  const tokenMasked = String(account?.bearer_token_masked || account?.bearerTokenMasked || '').trim()
  return {
    id: twitterAccountId,
    accountId: twitterAccountId,
    nickname: label || twitterAccountId,
    platformId: 'twitter',
    platformName: 'twitter',
    source: 'managed',
    enabled: account?.enabled !== false,
    authorized: Boolean(account?.authorized),
    params: {
      bearerToken: tokenMasked,
    },
  }
}

export const fetchTwitterAccounts = async (signal) => {
  const { data } = await api.get('/twitter-monitor/accounts', { signal })
  return {
    accounts: (Array.isArray(data?.accounts) ? data.accounts : []).map(normalizeTwitterAccountResponse),
    rows: normalizeLayoutRows(data?.layout_rows),
  }
}

export const createTwitterAccount = async ({ bearerToken, label = '', enabled = true }) => {
  const { data } = await api.post('/twitter-monitor/accounts', {
    bearerToken,
    label,
    enabled,
  })
  return normalizeTwitterAccountResponse(data?.account || {})
}

export const updateTwitterAccount = async (twitterAccountId, payload) => {
  const { data } = await api.patch(`/twitter-monitor/accounts/${encodeURIComponent(twitterAccountId)}`, payload)
  return normalizeTwitterAccountResponse(data?.account || {})
}

export const deleteTwitterAccount = async (twitterAccountId) => {
  const { data } = await api.delete(`/twitter-monitor/accounts/${encodeURIComponent(twitterAccountId)}`)
  return {
    rows: normalizeLayoutRows(data?.layout_rows),
  }
}

export const saveTwitterAccountLayout = async (rows) => {
  const { data } = await api.put('/twitter-monitor/accounts/layout', {
    rows: normalizeLayoutRows(rows),
  })
  return normalizeLayoutRows(data?.layout_rows)
}

