import { tGlobal } from '@/i18n'
import { getPmCentSymbol } from '@/components/strategies/predictionMarket/pmShared'
import { fmtQty } from '@/components/tasks/taskDisplayFormatters'
import {
  formatPolymarketLinkDisplayText,
  formatPolymarketSpecificMarketText,
  getPolymarketIdentifierMode,
  normalizePolymarketLink,
} from '@/components/predictionMarkets/polymarketLinkUtils'
import {
  normalizeHyperliquidLink,
  normalizeHyperliquidRawAssetId,
} from '@/components/predictionMarkets/hyperliquidOutcomeUtils'
import { sanitizeFloatingPointArtifactText } from '@/utils/plainNumberText'
import {
  buildProgressAccentValueHtml,
  buildProgressMissingValueHtml,
  formatProgressQty,
} from './TaskCard_Detail_ProgressCommon.helpers'

const normalizeText = (value, fallback = '') => {
  const text = String(value ?? '').trim()
  return text || fallback
}

const normalizeUpperText = (value) => normalizeText(value).toUpperCase()

const stripPmOutcomeSuffix = (value) =>
  normalizeText(value)
    .replace(/\s+\[[^[\]]+\]\s*$/, '')
    .trim()

const normalizePmProviderId = (value) =>
  ['hyperliquid', 'hl'].includes(String(value || '').trim().toLowerCase()) ? 'hyperliquid' : 'polymarket'

export const getPmTaskProviderId = (task = {}) => {
  const params = task.params || {}
  const explicit = normalizePmProviderId(
    params.provider_id ||
      params.providerId ||
      task.provider_id ||
      task.providerId ||
      params.exchange ||
      task.exchange,
  )
  if (explicit === 'hyperliquid') return explicit

  const accountText = normalizeText(
    params.account_id ||
      params.account ||
      task.account_id ||
      task.account,
  ).toLowerCase()
  return accountText.startsWith('hyperliquid/') ? 'hyperliquid' : explicit
}

export const isPredictionMarketTask = (taskOrParams = {}) => {
  const params = taskOrParams?.params || taskOrParams || {}
  const marketType = normalizeUpperText(
    params.marketType || params.market_type || taskOrParams?.marketType || taskOrParams?.market_type,
  )
  return marketType === 'PM' || marketType === 'PREDICTION_MARKET'
}

export const getPmCancelledProgressText = (task = {}) =>
  isPredictionMarketTask(task) && normalizeUpperText(task?.status) === 'CANCELLED'
    ? tGlobal('ui.task_card.text.progress_cancelled')
    : ''

export const getPmMarketTypeTagText = () => tGlobal('ui.app.text.sidebar_prediction_markets')

export const getPmTaskRawIdentifier = (task = {}) => {
  const params = task.params || {}
  const providerId = getPmTaskProviderId(task)
  if (providerId === 'hyperliquid') {
    const rawAssetId = normalizeHyperliquidRawAssetId(
      params.rawAssetId ||
        params.raw_asset_id ||
        task.rawAssetId ||
        task.raw_asset_id ||
        params.selectedTokenId ||
        params.selected_token_id ||
        params.tokenId ||
        params.token_id ||
        task.token_id ||
        task.selectedTokenId ||
        task.selected_token_id,
    )
    if (rawAssetId) return rawAssetId
  }
  return normalizeText(
    params.eventIdentifier ||
      params.event_identifier ||
      params.rawAssetId ||
      params.raw_asset_id ||
      params.selectedTokenId ||
      params.selected_token_id ||
      params.tokenId ||
      params.token_id ||
      task.eventIdentifier ||
      task.event_identifier ||
      task.rawAssetId ||
      task.raw_asset_id ||
      task.selectedTokenId ||
      task.selected_token_id,
  )
}

export const getPmTaskOriginalIdentifier = (task = {}) => {
  const params = task.params || {}
  return normalizeText(
    params.originalEventIdentifier ||
      params.original_event_identifier ||
      task.originalEventIdentifier ||
      task.original_event_identifier,
  )
}

export const getPmTaskEventLink = (task = {}) => {
  const rawIdentifier =
    getPmTaskOriginalIdentifier(task) ||
    task?.params?.eventIdentifier ||
    task?.params?.event_identifier
  return getPmTaskProviderId(task) === 'hyperliquid'
    ? normalizeHyperliquidLink(rawIdentifier)
    : normalizePolymarketLink(rawIdentifier)
}

const formatHyperliquidLinkDisplayText = (value) => {
  const normalizedLink = normalizeHyperliquidLink(value)
  if (!normalizedLink) return ''
  try {
    const url = new URL(normalizedLink)
    const segment = decodeURIComponent(url.pathname.split('/').filter(Boolean).at(-1) || '')
    return segment.replace(/-/g, ' ').replace(/\s+/g, ' ').trim().toLowerCase()
  } catch {
    return ''
  }
}

export const getPmTaskEventLinkDisplay = (task = {}) =>
  getPmTaskProviderId(task) === 'hyperliquid'
    ? formatHyperliquidLinkDisplayText(getPmTaskEventLink(task))
    : formatPolymarketLinkDisplayText(getPmTaskEventLink(task))

export const getPmTaskIdentifierCopyValue = (task = {}) => {
  const rawIdentifier = getPmTaskOriginalIdentifier(task) || getPmTaskRawIdentifier(task)
  if (!rawIdentifier) return { value: '', kind: 'URL' }
  if (getPmTaskProviderId(task) === 'hyperliquid') {
    const rawAssetId = normalizeHyperliquidRawAssetId(rawIdentifier)
    if (rawAssetId) return { value: rawAssetId, kind: 'RAW_ASSET_ID' }
    const link = normalizeHyperliquidLink(rawIdentifier)
    if (link) return { value: link, kind: 'URL' }
    const fallbackRawAssetId = normalizeHyperliquidRawAssetId(getPmTaskRawIdentifier(task))
    return { value: fallbackRawAssetId, kind: fallbackRawAssetId ? 'RAW_ASSET_ID' : 'URL' }
  }
  const identifierMode = getPolymarketIdentifierMode(rawIdentifier)
  if (identifierMode === 'TOKEN_ID') {
    return {
      value: normalizeText(
        task?.token_id ||
          task?.params?.token_id ||
          task?.params?.selectedTokenId ||
          task?.params?.selected_token_id ||
          rawIdentifier,
      ),
      kind: 'TOKEN_ID',
    }
  }
  return {
    value: normalizePolymarketLink(rawIdentifier),
    kind: 'URL',
  }
}

const getHyperliquidMarketDisplay = (task = {}, rawIdentifier = '') => {
  const params = task.params || {}
  const groupLabel = normalizeText(
    task.market_group_label ||
      params.market_group_label ||
      params.marketGroupLabel,
  )
  const optionLabel = normalizeText(
    task.market_option_label ||
      params.market_option_label ||
      params.marketOptionLabel,
  )
  if (groupLabel && optionLabel && groupLabel !== optionLabel) return `${groupLabel} ${optionLabel}`
  return (
    stripPmOutcomeSuffix(task.title) ||
    stripPmOutcomeSuffix(task.instrument_label) ||
    normalizeText(task.market_label_display) ||
    normalizeText(params.market_label_display || params.marketLabelDisplay) ||
    normalizeText(task.market_question || params.market_question || params.marketQuestion) ||
    groupLabel ||
    optionLabel ||
    rawIdentifier ||
    '--'
  )
}

export const getPmTaskMarketDisplay = (task = {}) => {
  const rawIdentifier = getPmTaskRawIdentifier(task)
  if (getPmTaskProviderId(task) === 'hyperliquid') {
    return getHyperliquidMarketDisplay(task, rawIdentifier)
  }
  const marketLabel =
    stripPmOutcomeSuffix(task.title) ||
    stripPmOutcomeSuffix(task.instrument_label) ||
    normalizeText(task.market_label_display)
  return formatPolymarketSpecificMarketText(
    rawIdentifier,
    marketLabel,
    marketLabel || rawIdentifier || '--',
  )
}

export const getPmTaskMarketParts = (task = {}) => ({
  base: getPmTaskMarketDisplay(task),
  quote: '',
})

export const getPmTaskAccountText = (task = {}) =>
  normalizeText(
    task?.params?.account_desc ||
      task?.params?.account ||
      task?.account_label ||
      task?.account_id,
    '--',
  )

export const getPmTaskOutcomeText = (task = {}) => {
  const params = task.params || {}
  return normalizeText(
    task.outcome_label_display ||
      task.outcome_label_raw ||
      params.outcomeSide ||
      params.outcome_side,
    '--',
  )
}

export const getPmTaskSideText = (taskOrParams = {}) => {
  const params = taskOrParams?.params || taskOrParams || {}
  const side = normalizeUpperText(params.side)
  if (side === 'BUY') return tGlobal('ui.app.text.prediction_markets_side_buy')
  if (side === 'SELL') return tGlobal('ui.app.text.prediction_markets_side_sell')
  return side || '--'
}

export const getPmTaskIntentText = (task = {}) =>
  `${getPmTaskSideText(task)}-${getPmTaskOutcomeText(task)}`

export const getPmMarketExecutionText = () => tGlobal('ui.app.text.prediction_markets_mode_market')

export const formatPmShares = (value, fallback = '--') => {
  const text = fmtQty(value)
  if (!text || text === '--') return fallback
  return `${text} ${tGlobal('ui.app.text.settings_position_data_pm_quantity_label')}`
}

export const getPmTaskOrderMode = (task = {}) => {
  const params = task.params || {}
  return normalizeUpperText(
    params.orderMode ||
      params.order_mode ||
      task.orderMode ||
      task.order_mode ||
      'BY_BASE',
  )
}

export const isPmTaskQuoteOrder = (task = {}) => getPmTaskOrderMode(task) === 'BY_QUOTE'

export const formatPmAmountByOrderMode = (task = {}) => {
  const amount = task?.params?.amount ?? task?.amount
  if (isPmTaskQuoteOrder(task)) {
    const text = fmtQty(amount)
    return !text || text === '--' ? '--' : `${text} U`
  }
  return formatPmShares(amount)
}

export const formatPmAmountShares = (task = {}) =>
  formatPmAmountByOrderMode(task)

export const formatPmCentsText = (value, { fallback = '--', allowZero = true } = {}) => {
  const numeric = Number.parseFloat(String(value ?? '').trim())
  if (!Number.isFinite(numeric)) return fallback
  if (!allowZero && numeric <= 0) return fallback
  if (numeric < 0) return fallback
  const cents = Number((numeric * 100).toPrecision(6))
  if (!Number.isFinite(cents)) return fallback
  const amount = sanitizeFloatingPointArtifactText(String(cents))
    .replace(/\.0+$/, '')
    .replace(/(\.\d*?)0+$/, '$1')
    .replace(/\.$/, '')
  return amount ? `${amount} ${getPmCentSymbol()}` : fallback
}

export const buildPmWaitTriggerHtml = (condition, triggerPrice, currentPrice) => {
  let cond = condition || ''
  if (cond === '>=') cond = '≥'
  if (cond === '<=') cond = '≤'

  return tGlobal('ui.formatters.text.param0_param1_triggers_current_param2', {
    p0: cond,
    p1: formatPmCentsText(triggerPrice, { allowZero: false }),
    p2: formatPmCentsText(currentPrice, { allowZero: false }),
  })
}

export const getPmTaskCurrentPrice = (task = {}) => {
  const stats = task.realtime_stats || {}
  const raw =
    stats.current ??
    stats.current_price ??
    stats.currentPrice ??
    stats.last_trade_price ??
    stats.best_bid ??
    stats.best_ask ??
    stats.midpoint ??
    0
  const numeric = Number.parseFloat(raw)
  return Number.isFinite(numeric) ? numeric : 0
}

export const formatPmPriceRangeText = (task = {}) => {
  const params = task.params || {}
  const lower = params.priceRangeLower ?? params.price_range_lower
  const upper = params.priceRangeUpper ?? params.price_range_upper
  return tGlobal('ui.task_card.text.range_param0_tilde_param1', {
    p0: formatPmCentsText(lower, { allowZero: false }),
    p1: formatPmCentsText(upper, { allowZero: false }),
  })
}

const keepProgressValue = (value) => value

const formatPmPrimaryProgressValue = (value, formatValue = keepProgressValue) => {
  const formattedValue = formatValue(value)
  return value === '--' && formattedValue === value
    ? buildProgressAccentValueHtml(value)
    : formattedValue
}

const formatPmProgressCentsText = (value) =>
  formatPmCentsText(value, { allowZero: false })

const buildPmActualTargetPriceLineWithValue = (
  actualPrice,
  targetPrice,
  labelKey,
  formatActualValue = keepProgressValue,
) =>
  tGlobal(labelKey, {
    p0: formatPmPrimaryProgressValue(formatPmProgressCentsText(actualPrice), formatActualValue),
    p1: buildProgressMissingValueHtml(formatPmProgressCentsText(targetPrice)),
  })

export const buildPmActualTargetPriceLine = (actualPrice, targetPrice, labelKey) =>
  buildPmActualTargetPriceLineWithValue(actualPrice, targetPrice, labelKey)

export const buildPmHighlightedActualTargetPriceLine = (actualPrice, targetPrice, labelKey) =>
  buildPmActualTargetPriceLineWithValue(
    actualPrice,
    targetPrice,
    labelKey,
    buildProgressAccentValueHtml,
  )

const buildPmActualAvgPriceLineWithValue = (
  actualPrice,
  formatActualValue = keepProgressValue,
) =>
  tGlobal('ui.task_card.text.progress_line_actual_avg_price_param0', {
    p0: formatPmPrimaryProgressValue(formatPmProgressCentsText(actualPrice), formatActualValue),
  })

export const buildPmActualAvgPriceLine = (actualPrice) =>
  buildPmActualAvgPriceLineWithValue(actualPrice)

export const buildPmHighlightedActualAvgPriceLine = (actualPrice) =>
  buildPmActualAvgPriceLineWithValue(actualPrice, buildProgressAccentValueHtml)

export const buildPmActualOrderPriceLine = (actualPrice, orderPrice) =>
  buildPmActualTargetPriceLine(
    actualPrice,
    orderPrice,
    'ui.task_card.text.progress_line_actual_avg_price_param0_order_price_param1',
  )

export const buildPmHighlightedActualOrderPriceLine = (actualPrice, orderPrice) =>
  buildPmHighlightedActualTargetPriceLine(
    actualPrice,
    orderPrice,
    'ui.task_card.text.progress_line_actual_avg_price_param0_order_price_param1',
  )

const buildPmTrackingActualTargetPriceLineWithValue = ({
  actualPrice,
  extremePrice,
  targetPrice,
  closeSide,
  trend,
  formatActualValue = keepProgressValue,
}) => {
  const actual = formatPmPrimaryProgressValue(formatPmProgressCentsText(actualPrice), formatActualValue)
  const extreme = buildProgressMissingValueHtml(formatPmProgressCentsText(extremePrice))
  const target = buildProgressMissingValueHtml(formatPmProgressCentsText(targetPrice))
  if (trend === 'RISE_TO_TARGET') {
    return tGlobal(
      closeSide === 'LONG'
        ? 'ui.task_card.text.progress_line_actual_avg_price_param0_lowest_param1_target_rise_to_param2_close_long'
        : 'ui.task_card.text.progress_line_actual_avg_price_param0_lowest_param1_target_rise_to_param2_close_short',
      {
        p0: actual,
        p1: extreme,
        p2: target,
      },
    )
  }
  return tGlobal(
    closeSide === 'LONG'
      ? 'ui.task_card.text.progress_line_actual_avg_price_param0_highest_param1_target_fall_to_param2_close_long'
      : 'ui.task_card.text.progress_line_actual_avg_price_param0_highest_param1_target_fall_to_param2_close_short',
    {
      p0: actual,
      p1: extreme,
      p2: target,
    },
  )
}

export const buildPmTrackingActualTargetPriceLine = (args) =>
  buildPmTrackingActualTargetPriceLineWithValue(args)

export const buildPmHighlightedTrackingActualTargetPriceLine = (args) =>
  buildPmTrackingActualTargetPriceLineWithValue({
    ...args,
    formatActualValue: buildProgressAccentValueHtml,
  })

const buildPmActualTargetQtyLineWithValue = (
  actualQty,
  targetQty,
  formatActualValue = keepProgressValue,
) =>
  tGlobal('ui.task_card.text.progress_line_filled_qty_param0_target_qty_param1_param2', {
    p0: formatPmPrimaryProgressValue(formatProgressQty(actualQty), formatActualValue),
    p1: buildProgressMissingValueHtml(formatProgressQty(targetQty)),
    p2: tGlobal('ui.app.text.settings_position_data_pm_quantity_label'),
  })

export const buildPmActualTargetQtyLine = (actualQty, targetQty) =>
  buildPmActualTargetQtyLineWithValue(actualQty, targetQty)

export const buildPmHighlightedActualTargetQtyLine = (actualQty, targetQty) =>
  buildPmActualTargetQtyLineWithValue(actualQty, targetQty, buildProgressAccentValueHtml)
