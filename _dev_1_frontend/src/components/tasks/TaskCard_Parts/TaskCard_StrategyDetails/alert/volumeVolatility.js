import { tGlobal } from '@/i18n'
import {
  formatAlertFullPrecisionPercent,
  getAlertKlineTimeframe,
  getAlertCurrentVolatilityText,
  getAlertPairDisplay,
} from './shared'
import { formatAlertVolumeTimeframeText, formatAlertVolumeValueText } from './volume'

const volume_volatility_single_getAlertThresholdText = (task) => {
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

const volume_volatility_single_getAlertMonitorSubtext = (params) => {
  const mode = 'VOLUME_VOLATILITY_SINGLE'
  return `${tGlobal('ui.task_card.text.level')} ${formatAlertVolumeTimeframeText(getAlertKlineTimeframe(params, mode))}`
}

const volume_volatility_single_getAlertMonitorMainText = (params) => {
  return tGlobal('ui.task_card.text.single_symbol')
}

const volume_volatility_single_getAlertCurrentDisplay = (task) => {
  const params = task?.params || {}
  const currentValue = task?.realtime_stats?.current
  return {
    label: tGlobal('ui.task_card.text.current_volatility'),
    value: getAlertCurrentVolatilityText(task),
    subtext: `${tGlobal('ui.task_card.text.previous_closed_kline')} ${formatAlertVolumeValueText(params, currentValue)}`,
  }
}

const volume_volatility_single_getAlertPrimaryDisplay = (task) => {
  const params = task?.params || {}
  const mode = 'VOLUME_VOLATILITY_SINGLE'
  return {
    label: tGlobal('ui.task_card.text.trading_pair'),
    value: getAlertPairDisplay(params),
    subtext: `${tGlobal('ui.task_card.text.trigger_threshold')} ${volume_volatility_single_getAlertThresholdText(task)}`,
  }
}

const volume_volatility_single_getAlertMonitorDisplay = (task) => {
  const params = task?.params || {}
  return {
    label: tGlobal('ui.task_card.text.monitoring_object'),
    value: volume_volatility_single_getAlertMonitorMainText(params),
    subtext: volume_volatility_single_getAlertMonitorSubtext(params),
  }
}

export const volume_volatility_singleCard = {
  threshold: volume_volatility_single_getAlertThresholdText,
  primary: volume_volatility_single_getAlertPrimaryDisplay,
  current: volume_volatility_single_getAlertCurrentDisplay,
  monitor: volume_volatility_single_getAlertMonitorDisplay,
  monitorSubtext: volume_volatility_single_getAlertMonitorSubtext,
}
