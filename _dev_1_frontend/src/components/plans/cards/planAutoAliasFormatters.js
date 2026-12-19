import { tGlobal } from '@/i18n'
import { formatPmCentsConfirmText } from '@/components/strategies/predictionMarket/pmShared'
import {
  buildPlanPmAutoAliasPrefixText,
  isPlanPmAutoAliasParams,
  normalizePlanPmAutoAliasMarketType,
} from './planPmAutoAlias'

const normalizePlanAutoAliasSymbol = (rawSymbol, { keepSlash = false } = {}) => {
  const text = String(rawSymbol || '').trim().toUpperCase()
  return keepSlash ? text : text.replace(/\//g, '-')
}

export const formatCFswing01PlanAutoAlias = (plan) => {
  const params = plan?.params || {}
  const symbol = normalizePlanAutoAliasSymbol(params.symbol)
  if (!symbol) return ''

  let directionText = ''
  if (params.direction === 'OPEN_LONG') {
    directionText = tGlobal('plan.plan_card_cfswing01.text.open_long')
  } else if (params.direction === 'OPEN_SHORT') {
    directionText = tGlobal('plan.plan_card_cfswing01.text.open_short')
  }

  return directionText ? `${symbol} ${directionText}` : ''
}

export const formatCFswing02PlanAutoAlias = (plan) => {
  const params = plan?.params || {}
  const symbol = normalizePlanAutoAliasSymbol(params.symbol)
  if (!symbol) return ''

  let directionText = ''
  if (params.direction === 'OPEN_LONG') {
    directionText = tGlobal('plan.plan_card_cfswing02.text.open_long')
  } else if (params.direction === 'OPEN_SHORT') {
    directionText = tGlobal('plan.plan_card_cfswing02.text.open_short')
  }

  return directionText ? `${symbol} ${directionText}` : ''
}

const resolveGridAutoAliasRangeText = (params, formatAxisPrice) => {
  const lower = String(params?.priceLower ?? params?.price_lower ?? '').trim()
  const upper = String(params?.priceUpper ?? params?.price_upper ?? '').trim()

  if (lower && upper) {
    const lowerText = typeof formatAxisPrice === 'function' ? formatAxisPrice(lower) || lower : lower
    const upperText = typeof formatAxisPrice === 'function' ? formatAxisPrice(upper) || upper : upper
    return `${lowerText}~${upperText}`
  }

  return String(params?.priceRangeText || params?.price_range_text || '')
    .trim()
    .replace(/\s*~\s*/g, '~')
}

export const formatGrid01PlanAutoAlias = (plan) => {
  const params = plan?.params || {}
  const symbol = normalizePlanAutoAliasSymbol(params.symbol)
  if (!symbol) return ''

  const gridType = String(params.gridType || params.grid_type || '').toUpperCase()
  let gridTypeText = ''
  if (gridType === 'LONG') {
    gridTypeText = tGlobal('plan.plan_grid01.text.long_grid')
  } else if (gridType === 'SHORT') {
    gridTypeText = tGlobal('plan.plan_grid01.text.short_grid')
  } else if (gridType === 'NEUTRAL') {
    gridTypeText = tGlobal('plan.plan_grid01.text.neutral_grid')
  }

  const rangeText = resolveGridAutoAliasRangeText(params)
  if (gridTypeText && rangeText) return `${symbol} ${gridTypeText} ${rangeText}`
  if (gridTypeText) return `${symbol} ${gridTypeText}`
  return rangeText ? `${symbol} ${rangeText}` : ''
}

const normalizeGrid02AxisPriceForAlias = (value) => {
  const numeric = Number.parseFloat(String(value ?? '').trim())
  if (!Number.isFinite(numeric) || numeric <= 0) return 0
  return numeric > 1 ? numeric / 100 : numeric
}

const formatGrid02AxisPriceForAlias = (value) => {
  return formatPmCentsConfirmText(normalizeGrid02AxisPriceForAlias(value), {
    fallback: '',
    allowZero: false,
  })
}

const splitGrid02AutoAliasSymbol = (rawSymbol) => {
  const symbol = normalizePlanAutoAliasSymbol(rawSymbol)
  const lastDashIndex = symbol.lastIndexOf('-')
  if (lastDashIndex <= 0 || lastDashIndex >= symbol.length - 1) {
    return { base: symbol, quote: '' }
  }
  return {
    base: symbol.slice(0, lastDashIndex),
    quote: symbol.slice(lastDashIndex + 1),
  }
}

const resolveGrid02AutoAliasSymbol = (params) => {
  const { quote: quoteFromSymbol } = splitGrid02AutoAliasSymbol(params?.symbol)
  const quote = normalizePlanAutoAliasSymbol(
    params?.quoteCurrency || params?.quote_currency || quoteFromSymbol,
  )
  const symbolText = tGlobal('ui.app.text.settings_preferences_prediction_market_title')
  return quote ? `${symbolText}-${quote}` : symbolText
}

export const formatGrid02PlanAutoAlias = (plan) => {
  const params = plan?.params || {}
  const isPmAutoAlias = isPlanPmAutoAliasParams(params)
  const fallbackSymbol = resolveGrid02AutoAliasSymbol(params)
  const symbol = isPmAutoAlias
    ? buildPlanPmAutoAliasPrefixText(params, {
        fallback: tGlobal('ui.app.text.settings_preferences_prediction_market_title'),
      })
    : fallbackSymbol
  if (!symbol) return ''

  const gridType = String(params.gridType || params.grid_type || '').toUpperCase()
  let gridTypeText = ''
  if (gridType === 'LONG') {
    gridTypeText = tGlobal('plan.plan_grid02.text.long_grid')
  } else if (gridType === 'SHORT') {
    gridTypeText = tGlobal('plan.plan_grid02.text.short_grid')
  } else if (gridType === 'NEUTRAL') {
    gridTypeText = tGlobal('plan.plan_grid02.text.neutral_grid')
  }

  const rangeText = resolveGridAutoAliasRangeText(params, formatGrid02AxisPriceForAlias)
  const symbolGap = symbol.endsWith(' ') ? '' : ' '
  if (gridTypeText && rangeText) return `${symbol}${symbolGap}${gridTypeText} ${rangeText}`
  if (gridTypeText) return `${symbol}${symbolGap}${gridTypeText}`
  return rangeText ? `${symbol}${symbolGap}${rangeText}` : ''
}

export const formatHandoffPlanAutoAlias = (plan) => {
  const params = plan?.params || {}
  if (String(params.handoffType || '').toUpperCase() !== 'BRACKET') return ''
  const marketType = String(params.marketType || params.market_type || '').trim().toUpperCase()
  const isSpot = marketType === 'SPOT'
  const isPm = marketType === 'PM'

  const symbol = isPm
    ? buildPlanPmAutoAliasPrefixText(params, {
        fallback: params.selectedTokenId || params.selected_token_id || '',
      })
    : normalizePlanAutoAliasSymbol(params.symbol, { keepSlash: isSpot })
  if (!symbol) return ''

  const action = String(params.action || '').toUpperCase()
  const direction = String(params.direction || '').toUpperCase()
  let actionText = ''
  if (isSpot || isPm) {
    actionText = tGlobal('plan.plan_handoff.text.buy')
  } else if (action === 'OPEN' && direction === 'LONG') {
    actionText = tGlobal('plan.plan_card_handoff.text.open_long')
  } else if (action === 'OPEN' && direction === 'SHORT') {
    actionText = tGlobal('plan.plan_card_handoff.text.open_short')
  } else if (action === 'CLOSE' && direction === 'LONG') {
    actionText = tGlobal('plan.plan_card_handoff.text.close_long')
  } else if (action === 'CLOSE' && direction === 'SHORT') {
    actionText = tGlobal('plan.plan_card_handoff.text.close_short')
  }

  const symbolGap = symbol.endsWith(' ') ? '' : ' '
  return actionText ? `${symbol}${symbolGap}${actionText}` : ''
}

export const formatScaledPlanAutoAlias = (plan) => {
  const params = plan?.params || {}
  const symbol =
    isPlanPmAutoAliasParams(params)
      ? buildPlanPmAutoAliasPrefixText(params)
      : normalizePlanAutoAliasSymbol(params.symbol)
  if (!symbol) return ''
  const symbolGap = symbol.endsWith(' ') ? '' : ' '
  return `${symbol}${symbolGap}${tGlobal('plan.plan_card_scaled.text.scaled')}`
}

export const normalizeScaledPlanAutoAliasMarketType = normalizePlanPmAutoAliasMarketType
