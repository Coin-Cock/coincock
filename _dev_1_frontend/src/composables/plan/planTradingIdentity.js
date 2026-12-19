const EXEMPT_PLAN_TYPES = new Set(['plan_both_CPM', 'plan_both_gc'])
const MARKET_TYPE_OPTIONAL_PLAN_TYPES = new Set(['plan_both_Scaled'])
const SPECIAL_PLAN_SYMBOLS = new Set(['MULTI/ASSETS', 'TIMER', 'SCHEDULED_TIME'])

const normalizePlanType = (raw) => String(raw || '').trim()
const normalizePlanSymbol = (raw) => String(raw || '').trim().toUpperCase()
const normalizeQuoteCurrency = (raw) => String(raw || '').trim().toUpperCase()
const normalizeExchangeId = (raw) => String(raw || '').trim().toLowerCase()
const normalizeDexType = (raw) => String(raw || '').trim().toLowerCase()
const normalizeMarketType = (raw) => {
  const value = String(raw || '').trim().toUpperCase()
  if (value === 'PM' || value === 'PREDICTION_MARKET') return 'PM'
  if (value === 'SPOT' || value === 'CASH') return 'SPOT'
  if (['FUTURES', 'FUTURE', 'SWAP', 'PERP', 'PERPETUAL', 'CONTRACT'].includes(value)) {
    return 'FUTURES'
  }
  return ''
}

export const stripPlanTradingIdentityFields = (params) => {
  if (!params || typeof params !== 'object') return params
  delete params.marketType
  delete params.market_type
  delete params.quote_currency
  delete params.quoteCurrency
  delete params.hyperliquidDexType
  delete params.hyperliquid_dex_type
  return params
}

export const isPlanTradingIdentityExempt = (planType, planParams = {}) => {
  const normalizedType = normalizePlanType(planType || planParams?.type)
  if (EXEMPT_PLAN_TYPES.has(normalizedType)) return true
  if (normalizedType !== 'plan_both_handoff') return false
  return String(planParams?.handoffType || '')
    .trim()
    .toUpperCase() === 'CUSTOM'
}

const isPlanMarketTypeOptional = (planType, planParams = {}) => {
  const normalizedType = normalizePlanType(planType || planParams?.type)
  if (MARKET_TYPE_OPTIONAL_PLAN_TYPES.has(normalizedType)) return true
  return false
}

const resolvePlanRequiredMarketType = (planType, planParams = {}) => {
  if (isPlanTradingIdentityExempt(planType, planParams)) return ''
  if (normalizePlanType(planType || planParams?.type) === 'plan_both_handoff') {
    const normalized = normalizeMarketType(planParams?.marketType || planParams?.market_type)
    return normalized || 'FUTURES'
  }
  if (isPlanMarketTypeOptional(planType, planParams)) {
    return normalizeMarketType(planParams?.marketType || planParams?.market_type)
  }
  return 'FUTURES'
}

export const resolvePlanTradingIdentity = (planType, planParams = {}, options = {}) => {
  const normalizedType = normalizePlanType(planType || planParams?.type)
  const exchangeId = normalizeExchangeId(options.exchangeId || planParams?.exchange)
  const symbolRaw = normalizePlanSymbol(planParams?.symbol)
  const requestedMarketType = normalizeMarketType(planParams?.marketType || planParams?.market_type)

  if (requestedMarketType === 'PM') {
    return {
      exempt: false,
      planType: normalizedType,
      exchangeId,
      symbol: symbolRaw,
      baseSymbol: '',
      quoteCurrency: '',
      marketType: 'PM',
      hyperliquidDexType: '',
      shouldAppend: false,
    }
  }

  const exempt =
    isPlanTradingIdentityExempt(normalizedType, planParams) ||
    !symbolRaw ||
    SPECIAL_PLAN_SYMBOLS.has(symbolRaw)

  if (exempt) {
    return {
      exempt: true,
      planType: normalizedType,
      exchangeId,
      symbol: symbolRaw,
      baseSymbol: '',
      quoteCurrency: '',
      marketType: '',
      hyperliquidDexType: '',
      shouldAppend: false,
    }
  }

  const symbolParts = symbolRaw.split('/')
  const baseSymbol = String(symbolParts[0] || '')
    .trim()
    .toUpperCase()
  const quoteCurrency = normalizeQuoteCurrency(
    planParams?.quote_currency || planParams?.quoteCurrency || symbolParts[1],
  )
  const marketType = resolvePlanRequiredMarketType(normalizedType, planParams)
  const hyperliquidDexType =
    exchangeId === 'hyperliquid'
      ? normalizeDexType(
          planParams?.hyperliquidDexType ||
            planParams?.hyperliquid_dex_type ||
            options.hyperliquidDexType,
        )
      : ''
  const requiresHyperliquidDex = exchangeId === 'hyperliquid' && marketType !== 'SPOT'
  const fullSymbol =
    baseSymbol && quoteCurrency ? `${baseSymbol}/${quoteCurrency}` : symbolRaw

  return {
    exempt: false,
    planType: normalizedType,
    exchangeId,
    symbol: fullSymbol,
    baseSymbol,
    quoteCurrency,
    marketType,
    hyperliquidDexType,
    shouldAppend: Boolean(
      baseSymbol &&
        quoteCurrency &&
        (!requiresHyperliquidDex || hyperliquidDexType),
    ),
  }
}

export const applyPlanTradingIdentityToParams = (planType, params, options = {}) => {
  if (!params || typeof params !== 'object') return params

  const identity = resolvePlanTradingIdentity(planType, params, options)
  if (identity.exempt) {
    stripPlanTradingIdentityFields(params)
    return params
  }

  params.symbol = identity.symbol
  params.quote_currency = identity.quoteCurrency
  params.quoteCurrency = identity.quoteCurrency

  if (identity.marketType) {
    params.marketType = identity.marketType
    params.market_type = identity.marketType
  } else {
    delete params.marketType
    delete params.market_type
  }

  if (identity.exchangeId === 'hyperliquid' && identity.hyperliquidDexType) {
    params.hyperliquidDexType = identity.hyperliquidDexType
    params.hyperliquid_dex_type = identity.hyperliquidDexType
  } else {
    delete params.hyperliquidDexType
    delete params.hyperliquid_dex_type
  }

  return params
}

export const appendPlanTradingIdentityToPayload = (payload, planType, params, options = {}) => {
  if (!payload) return false

  const identity = resolvePlanTradingIdentity(planType, params, options)
  if (identity.exempt || !identity.shouldAppend) return false

  const applyValue =
    typeof payload.set === 'function'
      ? (key, value) => payload.set(key, value)
      : typeof payload.append === 'function'
        ? (key, value) => payload.append(key, value)
        : null
  if (!applyValue) return false

  applyValue('quote_currency', identity.quoteCurrency)
  if (params.margin_mode) applyValue('margin_mode', params.margin_mode)
  applyValue('quoteCurrency', identity.quoteCurrency)

  if (identity.marketType) {
    applyValue('marketType', identity.marketType)
    applyValue('market_type', identity.marketType)
  }

  if (identity.exchangeId === 'hyperliquid' && identity.hyperliquidDexType) {
    applyValue('hyperliquidDexType', identity.hyperliquidDexType)
    applyValue('hyperliquid_dex_type', identity.hyperliquidDexType)
  }

  return true
}
