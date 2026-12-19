import api from '@/services/api/client'

const normalizeLayoutRows = (rows) =>
  (Array.isArray(rows) ? rows : []).map((row, index) => ({
    id: String(row?.id || `discord-account-row-${index + 1}`),
    items: Array.isArray(row?.items)
      ? row.items.map((item) => String(item || '')).filter(Boolean)
      : [],
    align: 'left',
  }))

export const normalizeDiscordAccountResponse = (account) => {
  const discordAccountId = String(account?.discord_account_id || '').trim()
  const label = String(account?.label || '').trim()
  const botUsername = String(account?.bot_username || '').trim()
  const botDisplayName = String(account?.bot_display_name || '').trim()
  const botUserId = String(account?.bot_user_id || '').trim()
  const botTokenMasked = String(account?.bot_token_masked || '').trim()

  return {
    id: discordAccountId,
    accountId: discordAccountId,
    nickname: label || botDisplayName || botUsername || discordAccountId,
    platformId: 'discord',
    source: 'managed',
    enabled: account?.enabled !== false,
    enableMembersIntent: Boolean(account?.enable_members_intent),
    tokenConfigured: Boolean(botTokenMasked),
    connected: Boolean(account?.connected),
    authorized: Boolean(botTokenMasked),
    botUsername,
    botDisplayName,
    botUserId,
    status: String(account?.status || '').trim(),
    error: String(account?.error || '').trim(),
    params: {
      botToken: botTokenMasked,
    },
  }
}

export const fetchDiscordAccounts = async () => {
  const { data } = await api.get('/discord-monitor/accounts')
  return {
    accounts: (Array.isArray(data?.accounts) ? data.accounts : []).map(
      normalizeDiscordAccountResponse,
    ),
    rows: normalizeLayoutRows(data?.rows),
  }
}

export const createDiscordAccount = async ({
  botToken,
  label = '',
  enabled = true,
  enableMembersIntent = false,
}) => {
  const { data } = await api.post('/discord-monitor/accounts', {
    botToken,
    label,
    enabled,
    enableMembersIntent,
  })
  return normalizeDiscordAccountResponse(data?.account || {})
}

export const updateDiscordAccount = async (discordAccountId, payload) => {
  const { data } = await api.patch(
    `/discord-monitor/accounts/${encodeURIComponent(discordAccountId)}`,
    payload,
  )
  return normalizeDiscordAccountResponse(data?.account || {})
}

export const deleteDiscordAccount = async (discordAccountId) => {
  const { data } = await api.delete(
    `/discord-monitor/accounts/${encodeURIComponent(discordAccountId)}`,
  )
  return { rows: normalizeLayoutRows(data?.rows) }
}

export const saveDiscordAccountLayout = async (rows) => {
  const { data } = await api.put('/discord-monitor/accounts/layout', {
    rows: normalizeLayoutRows(rows),
  })
  return normalizeLayoutRows(data?.rows)
}
