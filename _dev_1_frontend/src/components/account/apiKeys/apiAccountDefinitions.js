export const API_ACCOUNT_NETWORK = Object.freeze({
  LIVE: 'LIVE',
  DEMO: 'DEMO',
})

export const API_ACCOUNT_FIELD_INFO = Object.freeze({
  MAIN_WALLET_ADDRESS: 'mainWalletAddress',
  API_WALLET_PRIVATE_KEY: 'apiWalletPrivateKey',
  POLYMARKET_MAIN_WALLET_PRIVATE_KEY: 'polymarketMainWalletPrivateKey',
})

export const API_ACCOUNT_EXCHANGE_OPTIONS = Object.freeze([
  { id: 'binance', name: 'Binance' },
  { id: 'okx', name: 'OKX' },
  { id: 'bybit', name: 'Bybit' },
  { id: 'bitget', name: 'Bitget' },
  { id: 'gate', name: 'Gate' },
  { id: 'hyperliquid', name: 'Hyperliquid' },
  { id: 'polymarket', name: 'Polymarket' },
])

const requiredField = (key, labelKey, extra = {}) => ({
  key,
  labelKey: `ui.app.text.api_accounts_field_${labelKey}`,
  required: true,
  ...extra,
})

export const API_ACCOUNT_FIELDS_BY_EXCHANGE = Object.freeze({
  binance: [
    requiredField('apiKey', 'binance_api_key'),
    requiredField('secretKey', 'binance_secret_key'),
  ],
  okx: [
    requiredField('apiKey', 'okx_api_key'),
    requiredField('secretKey', 'okx_secret_key'),
    requiredField('passphrase', 'okx_passphrase'),
  ],
  bybit: [
    requiredField('apiKey', 'bybit_api_key'),
    requiredField('apiSecret', 'bybit_api_secret'),
  ],
  bitget: [
    requiredField('apiKey', 'bitget_api_key'),
    requiredField('secretKey', 'bitget_secret_key'),
    requiredField('passphrase', 'bitget_passphrase'),
  ],
  gate: [
    requiredField('key', 'gate_key'),
    requiredField('secret', 'gate_secret'),
  ],
  hyperliquid: [
    requiredField('mainWalletAddress', 'hl_main_wallet_address', {
      info: API_ACCOUNT_FIELD_INFO.MAIN_WALLET_ADDRESS,
    }),
    requiredField('apiWalletPrivateKey', 'hl_api_wallet_private_key', {
      info: API_ACCOUNT_FIELD_INFO.API_WALLET_PRIVATE_KEY,
    }),
  ],
  polymarket: [
    requiredField('mainWalletPrivateKey', 'poly_main_wallet_private_key', {
      info: API_ACCOUNT_FIELD_INFO.POLYMARKET_MAIN_WALLET_PRIVATE_KEY,
    }),
  ],
})

export const getApiAccountExchangeOption = (exchangeId) => {
  const normalizedExchangeId = String(exchangeId || '').trim().toLowerCase()
  return (
    API_ACCOUNT_EXCHANGE_OPTIONS.find((option) => option.id === normalizedExchangeId) ||
    API_ACCOUNT_EXCHANGE_OPTIONS[0]
  )
}

export const getApiAccountFields = (exchangeId) => {
  const normalizedExchangeId = getApiAccountExchangeOption(exchangeId).id
  return API_ACCOUNT_FIELDS_BY_EXCHANGE[normalizedExchangeId] || []
}

export const normalizeApiAccountIdInput = (rawValue) =>
  String(rawValue ?? '')
    .normalize('NFKC')
    .toLowerCase()
    .replace(/\s+/g, '')
    .replace(/[^a-z0-9_]/g, '')

export const isValidApiAccountId = (value) => /^[a-z0-9_]+$/.test(String(value || ''))

export const collectAccountIdentityCandidates = (account) => {
  const values = [
    account?.accountId,
    account?.account_id,
    account?.apiAccountId,
    account?.api_account_id,
    account?.selectorId,
    account?.selector_id,
    account?.id,
  ]
  const idText = String(account?.id || '').trim()
  if (idText.includes('/')) values.push(idText.split('/').filter(Boolean).at(-1))
  return values
    .map((value) => normalizeApiAccountIdInput(value))
    .filter((value) => value && isValidApiAccountId(value))
}

const resolveApiAccountMaskVisibleCount = (length, maxVisibleCount = 4) => {
  if (length <= 4) return 0
  if (length <= 12) return Math.min(maxVisibleCount, 1)
  if (length <= 24) return Math.min(maxVisibleCount, 2)
  if (length <= 48) return Math.min(maxVisibleCount, 3)
  return Math.min(maxVisibleCount, 4)
}

export const maskApiAccountValue = (rawValue, maxVisibleCount = 4) => {
  const text = String(rawValue ?? '')
  if (!text) return '--'
  const visibleCount = resolveApiAccountMaskVisibleCount(text.length, maxVisibleCount)
  if (!visibleCount) return '*'.repeat(text.length)
  const head = text.slice(0, visibleCount)
  const tail = text.slice(-visibleCount)
  return `${head}${'*'.repeat(text.length - visibleCount * 2)}${tail}`
}

export const buildApiAccountParameterRows = (account) => {
  const fields = getApiAccountFields(account?.exchangeId || account?.exchange_id)
  const params = account?.params && typeof account.params === 'object' ? account.params : {}
  return fields
    .map((field) => ({
      key: field.key,
      labelKey: field.labelKey,
      value: maskApiAccountValue(params[field.key]),
    }))
    .filter((row) => row.value !== '--')
}
