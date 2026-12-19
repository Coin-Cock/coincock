import { tGlobal } from '@/i18n'
import { formatAlertTriggerLimit } from '../../shared/alertTriggerCount'
import { formatPlainNumberText } from '@/utils/plainNumberText'
import { formatAlertCooldown } from '../../shared/alertDurationUnits'
import { getAlertCrossingText } from '../../shared/alertConditions'

export const POSITION_QUANTITY_MODE = 'POSITION_QUANTITY'
export const quantityText = (key, params) => tGlobal(`strategy.strategy_alert.position_quantity.${key}`, params)
export const isPositionQuantityAlert = (strategy, params) => strategy === 'alert' && params?.alertMode === POSITION_QUANTITY_MODE
export const quantityScopeText = (params) => quantityText(params.spotQuantityScope === 'ALL' ? 'all' : 'tradable')
export const quantityNumber = (value) => value == null ? '--' : formatPlainNumberText(value)
export const quantityDirectionClass = (params) => params.marketType === 'FUTURES'
  ? params.positionSide === 'SHORT' ? 'text-red' : 'text-green'
  : params.marketType === 'PM' ? params.outcomeSide === 'NO' ? 'text-red' : 'text-green' : params.marketType === 'SPOT' ? 'text-green' : ''
export const quantityTargetText = (params) => params.marketType === 'PM'
  ? [params.marketLabelDisplay || params.market_label_display || params.eventIdentifier,
    params.outcomeLabelDisplay || params.outcome_label_display || params.outcomeSide].filter(Boolean).join(' / ')
  : params.marketType === 'SPOT' ? params.symbol : `${params.symbol}-${params.quoteCurrency}`
export const quantityConditionText = (value) =>
  getAlertCrossingText(value) || quantityText(value === '>' ? 'greater' : 'less')

export const quantityAccountText = (exchange, market, scope) => {
  if (!exchange) return ''
  if (market === 'PM') return quantityText(exchange === 'hyperliquid' ? 'account_hl_pm' : 'account_pm')
  if (market === 'FUTURES') return quantityText(`account_${exchange}_futures`)
  if (scope === 'ALL') return quantityText(`account_${exchange}_all`)
  return tGlobal(`ui.app.text.spot_sell_account_${exchange === 'okx' ? 'trading' : exchange === 'bybit' ? 'unified_trading' : 'spot'}`)
}

export function buildPositionQuantityConfirmation(params) {
  const common = (key) => tGlobal(`strategy.strategy_alert.text.${key}`)
  const row = (label, value) => `${label}: ${value}`
  const expiryKey = { FOREVER: 'indefinitely', '1D': 'text_1_day', '1W': 'text_1_week', '1M': 'january' }[params.expiry]
  return [quantityText('name'), '',
    row(common('market_data_2'), quantityText(`market_${params.marketType.toLowerCase()}`)),
    row(quantityText(params.marketType === 'SPOT' ? 'asset' : 'target'), quantityTargetText(params)),
    ...(params.marketType === 'FUTURES' ? [row(quantityText('direction'), quantityText(params.positionSide.toLowerCase()))] : []),
    ...(params.marketType === 'SPOT' ? [row(quantityText('scope'), quantityScopeText(params))] : []),
    row(quantityText('accounts'), quantityAccountText(params.exchange, params.marketType, params.spotQuantityScope)),
    row(common('trigger_threshold'), `${quantityConditionText(params.triggerCondition)} ${params.triggerPrice}`),
    row(quantityText('query_delay'), `${params.queryDelayMs / 1000} ${common('second')}`),
    row(common('number_of_triggers'), formatAlertTriggerLimit(params)),
    row(common('trigger_cooldown_2'), formatAlertCooldown(params)),
    row(common('expiry_label'), params.expiry === 'CUSTOM' ? params.expiryTimeISO : tGlobal(`strategy.strategy_alert.label.${expiryKey}`)),
  ].join('\n')
}
