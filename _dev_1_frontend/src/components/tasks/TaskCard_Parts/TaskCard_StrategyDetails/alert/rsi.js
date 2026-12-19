import {
  getAlertConditionText,
  formatAlertRsi,
  getAlertKlineModeText,
  getAlertPairDisplay,
} from './shared'
import { tGlobal } from '@/i18n'

const rsi_getAlertThresholdText = (task) => {
  const params = task?.params || {}
  const thresholdPrefix = getAlertConditionText(params.triggerCondition)
  return `${thresholdPrefix} ${formatAlertRsi(params.triggerPrice)}`
}

const rsi_getAlertMonitorSubtext = (params) => {
  const mode = 'RSI'
  return `${tGlobal('ui.task_card.text.monitor_type')} ${getAlertKlineModeText(params, mode)}`
}

const rsi_getAlertMonitorMainText = (params) => {
  return tGlobal('ui.task_card.text.single_symbol')
}

const rsi_getAlertCurrentDisplay = (task) => {
  const currentValue = task?.realtime_stats?.current
  return {
    label: tGlobal('ui.task_card.text.current_rsi'),
    value: formatAlertRsi(currentValue),
    subtext: '',
  }
}

const rsi_getAlertPrimaryDisplay = (task) => {
  const params = task?.params || {}
  const mode = 'RSI'
  return {
    label: tGlobal('ui.task_card.text.trading_pair'),
    value: getAlertPairDisplay(params),
    subtext: `${tGlobal('ui.task_card.text.trigger_threshold')} ${rsi_getAlertThresholdText(task)}`,
  }
}

const rsi_getAlertMonitorDisplay = (task) => {
  const params = task?.params || {}
  return {
    label: tGlobal('ui.task_card.text.monitoring_object'),
    value: rsi_getAlertMonitorMainText(params),
    subtext: rsi_getAlertMonitorSubtext(params),
  }
}

export const rsiCard = {
  threshold: rsi_getAlertThresholdText,
  primary: rsi_getAlertPrimaryDisplay,
  current: rsi_getAlertCurrentDisplay,
  monitor: rsi_getAlertMonitorDisplay,
  monitorSubtext: rsi_getAlertMonitorSubtext,
}
