import {
  getAlertConditionText,
  getAlertPriceTypeText,
  getAlertCurrentVolatilitySubtext,
  getAlertPairDisplay,
} from './shared'
import { fmtPrice } from '@/components/tasks/taskDisplayFormatters'
import { tGlobal } from '@/i18n'

const single_getAlertThresholdText = (task) => {
  const params = task?.params || {}
  const thresholdPrefix = getAlertConditionText(params.triggerCondition)
  return `${thresholdPrefix} ${fmtPrice(params.triggerPrice)}`
}

const single_getAlertMonitorSubtext = (params) => {
  return `${tGlobal('strategy.strategy_alert.text.price_type')}: ${getAlertPriceTypeText(params)}`
}

const single_getAlertMonitorMainText = (params) => {
  return tGlobal('ui.task_card.text.single_symbol')
}

const single_getAlertCurrentDisplay = (task) => {
  const mode = 'SINGLE'
  const currentValue = task?.realtime_stats?.current
  return {
    label: tGlobal('ui.task_card.text.current_price'),
    value: fmtPrice(currentValue),
    subtext: getAlertCurrentVolatilitySubtext(task),
  }
}

const single_getAlertPrimaryDisplay = (task) => {
  const params = task?.params || {}
  const mode = 'SINGLE'
  return {
    label: tGlobal('ui.task_card.text.trading_pair'),
    value: getAlertPairDisplay(params),
    subtext: `${tGlobal('ui.task_card.text.trigger_threshold')} ${single_getAlertThresholdText(task)}`,
  }
}

const single_getAlertMonitorDisplay = (task) => {
  const params = task?.params || {}
  return {
    label: tGlobal('ui.task_card.text.monitoring_object'),
    value: single_getAlertMonitorMainText(params),
    subtext: single_getAlertMonitorSubtext(params),
  }
}

export const singleCard = {
  threshold: single_getAlertThresholdText,
  primary: single_getAlertPrimaryDisplay,
  current: single_getAlertCurrentDisplay,
  monitor: single_getAlertMonitorDisplay,
  monitorSubtext: single_getAlertMonitorSubtext,
}
