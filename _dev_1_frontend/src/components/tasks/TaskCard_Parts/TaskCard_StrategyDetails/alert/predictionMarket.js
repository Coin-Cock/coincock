import {
  getAlertConditionText,
  getAlertPriceTypeText,
  getAlertCurrentVolatilitySubtext,
  normalizePmDisplayText,
  normalizeText,
  getAlertModeLabel,
  formatAlertFullPrecisionPercent,
} from './shared'
import {
  formatPolymarketCentsText,
  splitPolymarketCentsText,
} from '@/components/predictionMarkets/polymarketLinkUtils'
import { tGlobal } from '@/i18n'
import {
  getPmTaskRawIdentifier as resolvePmTaskRawIdentifier,
  getPmTaskMarketDisplay as resolvePmTaskMarketDisplay,
  getPmTaskIdentifierCopyValue as resolvePmTaskIdentifierCopyValue,
} from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_PM.helpers'
import { buildAverageAlertTaskDetailRows } from './average'

const pm_price_getAlertThresholdText = (task) => {
  const params = task?.params || {}
  const thresholdPrefix = getAlertConditionText(params.triggerCondition)
  return `${thresholdPrefix} ${formatPolymarketCentsText(params.triggerPrice)}`
}

const pm_price_getAlertMonitorSubtext = (params) => {
  return `${tGlobal('strategy.strategy_alert.text.price_type')}: ${getAlertPriceTypeText(params)}`
}

const pm_price_getAlertMonitorMainText = (params) => {
  return tGlobal('ui.task_card.text.single_symbol')
}

const pm_price_getAlertCurrentDisplay = (task) => {
  const currentValue = task?.realtime_stats?.current
  return {
    label: tGlobal('ui.task_card.text.current_price'),
    value: splitPolymarketCentsText(currentValue),
    subtext: getAlertCurrentVolatilitySubtext(task),
  }
}

const pm_price_getAlertPrimaryDisplay = (task) => {
  const params = task?.params || {}
  const mode = 'PM_PRICE'
  const rawIdentifier = resolvePmTaskRawIdentifier(task)
  const specificMarketText = resolvePmTaskMarketDisplay(task) || rawIdentifier
  const copyPayload = resolvePmTaskIdentifierCopyValue(task)
  return {
    label: `${tGlobal('ui.task_card.text.specific_market')}`,
    value: normalizePmDisplayText(specificMarketText),
    copyLink: copyPayload.value,
    copyKind: copyPayload.kind,
    subtext: `${tGlobal('ui.task_card.text.trigger_threshold')} ${pm_price_getAlertThresholdText(task)}`,
  }
}

const pm_price_getAlertMonitorDisplay = (task) => {
  const params = task?.params || {}
  return {
    label: `${tGlobal('ui.app.text.prediction_markets_outcome_label')}:`,
    value:
      normalizePmDisplayText(task?.outcome_label_display) ||
      normalizePmDisplayText(task?.outcome_label_raw) ||
      normalizeText(params.outcomeSide || params.outcome_side || '').toUpperCase() ||
      '--',
    subtext: `${tGlobal('strategy.strategy_alert.text.price_type')}: ${getAlertPriceTypeText(params)}`,
  }
}

const pm_average_getAlertThresholdText = (task) => {
  const params = task?.params || {}
  const thresholdPrefix = getAlertConditionText(params.triggerCondition)
  return `${thresholdPrefix} ${formatPolymarketCentsText(params.triggerPrice)}`
}

const pm_average_getAlertMonitorSubtext = (params) => {
  return `${tGlobal('strategy.strategy_alert.text.price_type')}: ${getAlertPriceTypeText(params)}`
}

const pm_average_getAlertMonitorMainText = (params) => {
  const mode = 'PM_AVERAGE'
  return getAlertModeLabel(mode)
}

const pm_average_getAlertCurrentDisplay = (task) => {
  const currentValue = task?.realtime_stats?.current
  return {
    label: tGlobal('ui.task_card.text.current_price'),
    value: splitPolymarketCentsText(currentValue),
    subtext: getAlertCurrentVolatilitySubtext(task),
  }
}

const pm_average_getAlertPrimaryDisplay = (task) => {
  const params = task?.params || {}
  const mode = 'PM_AVERAGE'
  const rawIdentifier = resolvePmTaskRawIdentifier(task)
  const specificMarketText = resolvePmTaskMarketDisplay(task) || rawIdentifier
  const copyPayload = resolvePmTaskIdentifierCopyValue(task)
  return {
    label: `${tGlobal('ui.task_card.text.specific_market')}`,
    value: normalizePmDisplayText(specificMarketText),
    copyLink: copyPayload.value,
    copyKind: copyPayload.kind,
    subtext: `${tGlobal('ui.task_card.text.trigger_threshold')} ${pm_average_getAlertThresholdText(task)}`,
  }
}

const pm_average_getAlertMonitorDisplay = (task) => {
  const params = task?.params || {}
  return {
    label: `${tGlobal('ui.app.text.prediction_markets_outcome_label')}:`,
    value:
      normalizePmDisplayText(task?.outcome_label_display) ||
      normalizePmDisplayText(task?.outcome_label_raw) ||
      normalizeText(params.outcomeSide || params.outcome_side || '').toUpperCase() ||
      '--',
    subtext: `${tGlobal('strategy.strategy_alert.text.price_type')}: ${getAlertPriceTypeText(params)}`,
  }
}

const pm_volatility_getAlertThresholdText = (task) => {
  const params = task?.params || {}
  const windowSeconds = Number.parseFloat(params.volatilityTimeWindow || 60)
  const direction = String(params.volatilityDirection || 'ANY')
    .trim()
    .toUpperCase()
  const directionSymbol = direction === 'UP' ? '+' : direction === 'DOWN' ? '-' : '±'
  return tGlobal('ui.task_card.text.alert_volatility_window', {
    p0: windowSeconds,
    p1: `${directionSymbol}${formatAlertFullPrecisionPercent(params.triggerPrice, 100)}`,
  })
}

const pm_volatility_getAlertMonitorSubtext = (params) => {
  return ''
}

const pm_volatility_getAlertMonitorMainText = (params) => {
  return tGlobal('ui.task_card.text.single_symbol')
}

const pm_volatility_getAlertCurrentDisplay = (task) => {
  const currentValue = task?.realtime_stats?.current
  return {
    label: tGlobal('ui.task_card.text.current_price'),
    value: splitPolymarketCentsText(currentValue),
    subtext: getAlertCurrentVolatilitySubtext(task),
  }
}

const pm_volatility_getAlertPrimaryDisplay = (task) => {
  const params = task?.params || {}
  const mode = 'PM_VOLATILITY'
  const rawIdentifier = resolvePmTaskRawIdentifier(task)
  const specificMarketText = resolvePmTaskMarketDisplay(task) || rawIdentifier
  const copyPayload = resolvePmTaskIdentifierCopyValue(task)
  return {
    label: `${tGlobal('ui.task_card.text.specific_market')}`,
    value: normalizePmDisplayText(specificMarketText),
    copyLink: copyPayload.value,
    copyKind: copyPayload.kind,
    subtext: `${tGlobal('ui.task_card.text.trigger_threshold')} ${pm_volatility_getAlertThresholdText(task)}`,
  }
}

const pm_volatility_getAlertMonitorDisplay = (task) => {
  const params = task?.params || {}
  return {
    label: `${tGlobal('ui.app.text.prediction_markets_outcome_label')}:`,
    value:
      normalizePmDisplayText(task?.outcome_label_display) ||
      normalizePmDisplayText(task?.outcome_label_raw) ||
      normalizeText(params.outcomeSide || params.outcome_side || '').toUpperCase() ||
      '--',
    subtext: `${tGlobal('strategy.strategy_alert.text.price_type')}: ${getAlertPriceTypeText(params)}`,
  }
}

export const pm_priceCard = {
  threshold: pm_price_getAlertThresholdText,
  primary: pm_price_getAlertPrimaryDisplay,
  current: pm_price_getAlertCurrentDisplay,
  monitor: pm_price_getAlertMonitorDisplay,
  monitorSubtext: pm_price_getAlertMonitorSubtext,
}

export const pm_averageCard = {
  rows: buildAverageAlertTaskDetailRows,
  threshold: pm_average_getAlertThresholdText,
  primary: pm_average_getAlertPrimaryDisplay,
  current: pm_average_getAlertCurrentDisplay,
  monitor: pm_average_getAlertMonitorDisplay,
  monitorSubtext: pm_average_getAlertMonitorSubtext,
}

export const pm_volatilityCard = {
  threshold: pm_volatility_getAlertThresholdText,
  primary: pm_volatility_getAlertPrimaryDisplay,
  current: pm_volatility_getAlertCurrentDisplay,
  monitor: pm_volatility_getAlertMonitorDisplay,
  monitorSubtext: pm_volatility_getAlertMonitorSubtext,
}
