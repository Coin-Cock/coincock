import { tGlobal } from '@/i18n'
import {
  formatAlertFullPrecisionPercent,
  getAlertPriceTypeText,
  getAlertCurrentVolatilitySubtext,
  normalizeText,
} from './shared'
import { fmtQty } from '@/components/tasks/taskDisplayFormatters'

const volatility_formula_getAlertThresholdText = (task) => {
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

const volatility_formula_getAlertMonitorSubtext = (params) => {
  return `${tGlobal('strategy.strategy_alert.text.price_type')}: ${getAlertPriceTypeText(params)}`
}

const volatility_formula_getAlertMonitorMainText = (params) => {
  return tGlobal('ui.task_card.text.multi_formula')
}

const volatility_formula_getAlertCurrentDisplay = (task) => {
  const mode = 'VOLATILITY_FORMULA'
  const currentValue = task?.realtime_stats?.current
  return {
    label: tGlobal('ui.task_card.text.current_value'),
    value: fmtQty(currentValue),
    subtext: getAlertCurrentVolatilitySubtext(task),
  }
}

const volatility_formula_getAlertPrimaryDisplay = (task) => {
  const params = task?.params || {}
  const mode = 'VOLATILITY_FORMULA'
  const compositeDisplayValue = normalizeText(
    params.compositeFormulaDisplay || params.composite_formula_display || params.symbol,
  )
  return {
    label: tGlobal('ui.task_card.text.monitoring_object'),
    value: compositeDisplayValue || '--',
    subtext: `${tGlobal('ui.task_card.text.trigger_threshold')} ${volatility_formula_getAlertThresholdText(task)}`,
  }
}

const volatility_formula_getAlertMonitorDisplay = (task) => {
  const params = task?.params || {}
  return {
    label: tGlobal('ui.task_card.text.monitoring_object'),
    value: volatility_formula_getAlertMonitorMainText(params),
    subtext: volatility_formula_getAlertMonitorSubtext(params),
  }
}

export const volatility_formulaCard = {
  threshold: volatility_formula_getAlertThresholdText,
  primary: volatility_formula_getAlertPrimaryDisplay,
  current: volatility_formula_getAlertCurrentDisplay,
  monitor: volatility_formula_getAlertMonitorDisplay,
  monitorSubtext: volatility_formula_getAlertMonitorSubtext,
}
