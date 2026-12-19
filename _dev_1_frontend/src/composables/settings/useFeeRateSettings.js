import { ref } from 'vue'
import api from '@/services/api/client'

const feeRateSnapshot = ref({ rows: [] })
const feeRateSettingsLoaded = ref(false)
let feeRateSettingsLoadingPromise = null

const normalizeExchangeId = (selectedAccount) =>
  String(selectedAccount || '')
    .trim()
    .split('/', 1)[0]
    .trim()
    .toLowerCase()

const normalizeQuoteLabel = (quoteCurrency) => String(quoteCurrency || '').trim().toUpperCase()

const normalizeMarketKey = (marketType) =>
  String(marketType || '').trim().toUpperCase() === 'SPOT'
    ? 'spot'
    : ['PM', 'PREDICTION_MARKET'].includes(String(marketType || '').trim().toUpperCase())
      ? 'prediction'
      : 'futures'

export const applyFeeRateSettingsSnapshot = (payload) => {
  feeRateSnapshot.value = {
    rows: Array.isArray(payload?.rows) ? payload.rows : [],
  }
  feeRateSettingsLoaded.value = true
  return feeRateSnapshot.value
}

export const loadFeeRateSettings = async ({ force = false } = {}) => {
  if (feeRateSettingsLoadingPromise && !force) return feeRateSettingsLoadingPromise

  feeRateSettingsLoadingPromise = api
    .get('/settings/fee-rate-settings')
    .then(({ data }) => applyFeeRateSettingsSnapshot(data || {}))
    .finally(() => {
      feeRateSettingsLoadingPromise = null
    })

  return feeRateSettingsLoadingPromise
}

export const ensureFeeRateSettingsLoaded = () => {
  if (feeRateSettingsLoaded.value) return
  void loadFeeRateSettings()
}

const rowSupportsMarket = (row, marketKey) => row?.[marketKey] && typeof row[marketKey] === 'object'

export const resolveFeeRateRow = ({
  selectedAccount = '',
  quoteCurrency = '',
  marketType = 'FUTURES',
} = {}) => {
  const exchangeId = normalizeExchangeId(selectedAccount)
  const quoteLabel = normalizeQuoteLabel(quoteCurrency)
  const marketKey = normalizeMarketKey(marketType)
  const rows = Array.isArray(feeRateSnapshot.value?.rows) ? feeRateSnapshot.value.rows : []
  if (!exchangeId) return null

  if (marketKey === 'prediction') {
    const exactRow = rows.find(
      (row) =>
        rowSupportsMarket(row, marketKey) &&
        String(row?.exchange_id || '').trim().toLowerCase() === exchangeId &&
        String(row?.settle_label || '').trim().toUpperCase() === 'USDC',
    )
    if (exactRow) return exactRow
    return (
      rows.find(
        (row) =>
          rowSupportsMarket(row, marketKey) &&
          String(row?.exchange_id || '').trim().toLowerCase() === exchangeId,
      ) || null
    )
  }

  if (exchangeId === 'hyperliquid') {
    return rows.find(
      (row) =>
        rowSupportsMarket(row, marketKey) &&
        String(row?.exchange_id || '').trim().toLowerCase() === exchangeId &&
        String(row?.settle_label || '').trim().toUpperCase() === 'ALL',
    )
  }

  const exactRow = rows.find(
    (row) =>
      rowSupportsMarket(row, marketKey) &&
      String(row?.exchange_id || '').trim().toLowerCase() === exchangeId &&
      String(row?.settle_label || '').trim().toUpperCase() === quoteLabel,
  )
  if (exactRow) return exactRow

  return (
    rows.find(
      (row) =>
        rowSupportsMarket(row, marketKey) &&
        String(row?.exchange_id || '').trim().toLowerCase() === exchangeId,
    ) || null
  )
}

export const resolveFeeRatePercent = ({
  selectedAccount = '',
  quoteCurrency = '',
  marketType = 'FUTURES',
  sideKey = 'taker',
  fallback = 0.05,
} = {}) => {
  const marketKey = normalizeMarketKey(marketType)
  const row = resolveFeeRateRow({ selectedAccount, quoteCurrency, marketType })
  const value = Number(row?.[marketKey]?.[sideKey])
  return Number.isFinite(value) ? value : Number(fallback)
}

export function useFeeRateSettingsState() {
  ensureFeeRateSettingsLoaded()
  return {
    feeRateSnapshot,
    loadFeeRateSettings,
    resolveFeeRateRow,
    resolveFeeRatePercent,
  }
}
