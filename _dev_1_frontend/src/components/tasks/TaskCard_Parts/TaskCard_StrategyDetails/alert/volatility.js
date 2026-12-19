import { tGlobal } from '@/i18n'
import {
  formatAlertFullPrecisionPercent,
  getAlertPriceTypeText,
  getAlertCurrentVolatilitySubtext,
  getAlertPairDisplay,
} from './shared'
import { fmtPrice, fmtQty } from '@/components/tasks/taskDisplayFormatters'

const volatility_single_getAlertThresholdText = (task) => {
  const params = task?.params || {}
  const windowSeconds = Number.parseFloat(params.volatilityTimeWindow || 60)
  const direction = String(params.volatilityDirection || 'ANY')
    .trim()
    .toUpperCase()
  const directionSymbol = direction === 'UP' ? '+' : direction === 'DOWN' ? '-' : '±'
  const threshold = params.priceVolatilityUnit === 'USD'
    ? `${fmtQty(params.triggerPrice)} USD`
    : formatAlertFullPrecisionPercent(params.triggerPrice, 100)
  return tGlobal('ui.task_card.text.alert_volatility_window', {
    p0: windowSeconds,
    p1: `${directionSymbol}${threshold}`,
  })
}

const volatility_single_getAlertMonitorSubtext = (params) => {
  return `${tGlobal('strategy.strategy_alert.text.price_type')}: ${getAlertPriceTypeText(params)}`
}

const volatility_single_getAlertMonitorMainText = (params) => {
  return tGlobal('ui.task_card.text.single_symbol')
}

const volatility_single_getAlertCurrentDisplay = (task) => {
  const mode = 'VOLATILITY_SINGLE'
  const currentValue = task?.realtime_stats?.current
  return {
    label: tGlobal('ui.task_card.text.current_price'),
    value: fmtPrice(currentValue),
    subtext: getAlertCurrentVolatilitySubtext(task),
  }
}

const volatility_single_getAlertPrimaryDisplay = (task) => {
  const params = task?.params || {}
  const mode = 'VOLATILITY_SINGLE'
  return {
    label: tGlobal('ui.task_card.text.trading_pair'),
    value: getAlertPairDisplay(params),
    subtext: `${tGlobal('ui.task_card.text.trigger_threshold')} ${volatility_single_getAlertThresholdText(task)}`,
  }
}

const volatility_single_getAlertMonitorDisplay = (task) => {
  const params = task?.params || {}
  return {
    label: tGlobal('ui.task_card.text.monitoring_object'),
    value: volatility_single_getAlertMonitorMainText(params),
    subtext: volatility_single_getAlertMonitorSubtext(params),
  }
}

export const volatility_singleCard = {
  threshold: volatility_single_getAlertThresholdText,
  primary: volatility_single_getAlertPrimaryDisplay,
  current: volatility_single_getAlertCurrentDisplay,
  monitor: volatility_single_getAlertMonitorDisplay,
  monitorSubtext: volatility_single_getAlertMonitorSubtext,
}
