import { getCurrentInstance, onActivated, onBeforeUnmount, onDeactivated, ref } from 'vue'
import api from '@/services/api/client'
import { tGlobal } from '@/i18n'

const marketRulesCache = ref({})

const normalizeMarketType = (marketType) => String(marketType || '').trim().toUpperCase()
const normalizeSymbol = (symbol) => String(symbol || '').trim().toUpperCase()
const normalizeQuoteCurrency = (quoteCurrency) => String(quoteCurrency || '').trim().toUpperCase()
const normalizeDexType = (dexType) => String(dexType || '').trim().toLowerCase()

const buildMarketRulesCacheKey = (
  selectedAccount,
  marketType,
  symbol,
  quoteCurrency,
  hyperliquidDexType = '',
) => {
  const accountId = String(selectedAccount || '').trim()
  const normalizedMarketType = normalizeMarketType(marketType)
  const normalizedSymbol = normalizeSymbol(symbol)
  const normalizedQuote = normalizeQuoteCurrency(quoteCurrency)
  const normalizedDex = normalizeDexType(hyperliquidDexType)
  if (!accountId || !normalizedMarketType || !normalizedSymbol || !normalizedQuote) return ''
  return `${accountId}::${normalizedMarketType}::${normalizedSymbol}::${normalizedQuote}::${normalizedDex}`
}

const splitSelectedAccount = (selectedAccount) => {
  const raw = String(selectedAccount || '').trim()
  if (!raw.includes('/')) return { exchange: '', account: '' }
  const [exchange, account] = raw.split('/', 2)
  return {
    exchange: String(exchange || '').trim().toLowerCase(),
    account: String(account || '').trim(),
  }
}

const normalizeMarketRulesPayload = (payload) => ({
  stepSize: Number(payload?.stepSize || 0),
  minNotional: Number(payload?.minNotional || 0),
  minSize: Number(payload?.minSize || 0),
  contractSize: Number(payload?.contractSize || 1),
  tickSize: Number(payload?.tickSize || 0),
  driverStepSize: String(payload?.driverStepSize || '0'),
  driverQuantityFactor: String(payload?.driverQuantityFactor || '1'),
  driverUnit: String(payload?.driverUnit || tGlobal('ui.app.text.market_rule_data_coin_unit')),
  rule_id: String(payload?.rule_id || ''),
  revision: Number(payload?.revision || 0),
  error: String(payload?.error || '').trim(),
})

export function useMarketRules() {
  const owner = crypto.randomUUID()
  let activeRuleId = ''
  let active = true
  let heartbeatTimer = null
  let lastFetchArgs = null
  let latestRevision = null
  let fetchSequence = 0
  const keepReference = async () => {
    if (!active || !activeRuleId) return
    try {
      const { data } = await api.post('/market-rule-data/references', { owner, rule_ids: [activeRuleId] })
      if ((data.missing.length || (latestRevision !== null && data.revision !== latestRevision)) && lastFetchArgs) {
        await fetchMarketRules(...lastFetchArgs)
      }
      latestRevision = data.revision
    } finally {
      clearTimeout(heartbeatTimer)
      if (active && activeRuleId) heartbeatTimer = setTimeout(() => void keepReference().catch(() => {}), 15000)
    }
  }
  const releaseReference = () => {
    active = false
    clearTimeout(heartbeatTimer)
    heartbeatTimer = null
    if (activeRuleId) void api.post('/market-rule-data/references', { owner, rule_ids: [] }).catch(() => {})
  }
  if (getCurrentInstance()) {
    onBeforeUnmount(releaseReference)
    onDeactivated(releaseReference)
    onActivated(() => {
      active = true
      if (lastFetchArgs) void fetchMarketRules(...lastFetchArgs)
    })
  }
  const currentStepSize = ref(0)
  const currentMinNotional = ref(0)
  const currentMinSize = ref(0)
  const currentContractSize = ref(1)
  const currentTickSize = ref(0)
  const currentDriverStepSize = ref('0')
  const currentDriverQuantityFactor = ref('1')
  const currentDriverUnit = ref(tGlobal('ui.app.text.market_rule_data_coin_unit'))

  const resetMarketRules = () => {
    fetchSequence += 1
    const hadReference = Boolean(activeRuleId)
    lastFetchArgs = null
    activeRuleId = ''
    clearTimeout(heartbeatTimer)
    if (hadReference) void api.post('/market-rule-data/references', { owner, rule_ids: [] }).catch(() => {})
    currentStepSize.value = 0
    currentMinNotional.value = 0
    currentMinSize.value = 0
    currentContractSize.value = 1
    currentTickSize.value = 0
    currentDriverStepSize.value = '0'
    currentDriverQuantityFactor.value = '1'
    currentDriverUnit.value = tGlobal('ui.app.text.market_rule_data_coin_unit')
  }

  const applyMarketRules = (payload) => {
    const normalized = normalizeMarketRulesPayload(payload)
    currentStepSize.value = normalized.stepSize
    currentMinNotional.value = normalized.minNotional
    currentMinSize.value = normalized.minSize
    currentContractSize.value = normalized.contractSize
    currentTickSize.value = normalized.tickSize
    currentDriverStepSize.value = normalized.driverStepSize
    currentDriverQuantityFactor.value = normalized.driverQuantityFactor
    currentDriverUnit.value = normalized.driverUnit
    return normalized
  }

  const applyMarketRulesFromCache = (
    selectedAccount,
    marketType,
    symbol,
    quoteCurrency,
    hyperliquidDexType = '',
  ) => {
    const cacheKey = buildMarketRulesCacheKey(
      selectedAccount,
      marketType,
      symbol,
      quoteCurrency,
      hyperliquidDexType,
    )
    if (!cacheKey || !marketRulesCache.value[cacheKey]) {
      resetMarketRules()
      return null
    }
    if (String(marketRulesCache.value[cacheKey]?.error || '').trim()) {
      resetMarketRules()
      return null
    }
    return applyMarketRules(marketRulesCache.value[cacheKey])
  }

  const fetchMarketRules = async (
    symbol,
    selectedAccount,
    quoteCurrency,
    marketType = 'FUTURES',
    hyperliquidDexType = '',
    { scene = '' } = {},
  ) => {
    const sequence = ++fetchSequence
    lastFetchArgs = [symbol, selectedAccount, quoteCurrency, marketType, hyperliquidDexType, { scene }]
    const cacheKey = buildMarketRulesCacheKey(
      selectedAccount,
      marketType,
      symbol,
      quoteCurrency,
      hyperliquidDexType,
    )
    if (!cacheKey) {
      resetMarketRules()
      return null
    }

    const { exchange, account } = splitSelectedAccount(selectedAccount)
    if (!exchange || !account) {
      resetMarketRules()
      return null
    }

    const res = await api.get('/market/rules', {
      params: {
        exchange,
        account,
        symbol,
        quote_currency: quoteCurrency,
        market_type: normalizeMarketType(marketType),
        hyperliquid_dex_type: hyperliquidDexType || undefined,
        scene: scene || undefined,
        reference_owner: owner,
      },
    })
    if (sequence !== fetchSequence || !active) return null
    const normalized = applyMarketRules(res.data || {})
    activeRuleId = normalized.rule_id
    latestRevision = normalized.revision
    clearTimeout(heartbeatTimer)
    if (activeRuleId) heartbeatTimer = setTimeout(() => void keepReference().catch(() => {}), 15000)
    if (!normalized.error) {
      marketRulesCache.value = {
        ...marketRulesCache.value,
        [cacheKey]: normalized,
      }
    }
    return normalized
  }

  return {
    marketRulesCache,
    currentStepSize,
    currentMinNotional,
    currentMinSize,
    currentContractSize,
    currentTickSize,
    currentDriverStepSize,
    currentDriverQuantityFactor,
    currentDriverUnit,
    resetMarketRules,
    applyMarketRulesFromCache,
    fetchMarketRules,
  }
}
