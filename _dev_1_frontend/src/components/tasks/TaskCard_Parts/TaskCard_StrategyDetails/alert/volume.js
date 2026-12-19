import { getAlertPairDisplay, getAlertConditionText, getAlertKlineTimeframe } from './shared'
import { tGlobal } from '@/i18n'
import { fmtQty } from '@/components/tasks/taskDisplayFormatters'
import { formatAlertCompactVolumeAuto } from '@/components/strategies/shared/alertVolumeCompact'
import { formatAlertVolumeTimeframeText } from './timeframe'

const getAlertExplicitVolumeUnitText = (params) => {
  const volumeUnit = String(params?.volumeUnit || params?.volume_unit || 'BASE')
    .trim()
    .toUpperCase()
  const pairDisplay = getAlertPairDisplay(params)
  const [baseText, quoteText] = String(pairDisplay || '')
    .split(/[-/]/)
    .map((item) =>
      String(item || '')
        .trim()
        .toUpperCase(),
    )
  if (volumeUnit === 'BASE')
    return baseText || tGlobal('strategy.strategy_alert.label.volume_unit_coin')
  if (volumeUnit === 'QUOTE')
    return quoteText || tGlobal('strategy.strategy_alert.label.volume_unit_u')
  return 'cont.'
}

const formatAlertVolume = (value) => {
  const numericValue = Number.parseFloat(value)
  if (!Number.isFinite(numericValue)) return '--'
  return fmtQty(numericValue)
}

const isAlertQuoteVolumeUnit = (params) =>
  String(params?.volumeUnit || params?.volume_unit || 'BASE')
    .trim()
    .toUpperCase() === 'QUOTE'

const formatAlertVolumeValueText = (
  params,
  value,
  { includeUnit = true, fallback = '--' } = {},
) => {
  const numericValue = Number.parseFloat(value)
  if (!Number.isFinite(numericValue)) return fallback

  const unitText = getAlertExplicitVolumeUnitText(params)
  const numberText = isAlertQuoteVolumeUnit(params)
    ? formatAlertCompactVolumeAuto(numericValue, {
        fractionDigits: 3,
        fallback,
      })
    : formatAlertVolume(numericValue)

  return includeUnit ? `${numberText} ${unitText}` : numberText
}

const volume_getAlertThresholdText = (task) => {
  const params = task?.params || {}
  const thresholdPrefix = getAlertConditionText(params.triggerCondition)
  return `${thresholdPrefix} ${formatAlertVolumeValueText(params, params.triggerPrice)}`
}

const volume_getAlertMonitorSubtext = (params) => {
  const mode = 'VOLUME'
  return `${tGlobal('ui.task_card.text.level')} ${formatAlertVolumeTimeframeText(getAlertKlineTimeframe(params, mode))}`
}

const volume_getAlertMonitorMainText = (params) => {
  return tGlobal('ui.task_card.text.single_symbol')
}

const volume_getAlertCurrentDisplay = (task) => {
  const params = task?.params || {}
  const currentValue = task?.realtime_stats?.current
  return {
    label: tGlobal('ui.task_card.text.previous_closed_kline_volume'),
    value: formatAlertVolumeValueText(params, currentValue),
    subtext: '',
  }
}

const volume_getAlertPrimaryDisplay = (task) => {
  const params = task?.params || {}
  const mode = 'VOLUME'
  return {
    label: tGlobal('ui.task_card.text.trading_pair'),
    value: getAlertPairDisplay(params),
    subtext: `${tGlobal('ui.task_card.text.trigger_threshold')} ${volume_getAlertThresholdText(task)}`,
  }
}

const volume_getAlertMonitorDisplay = (task) => {
  const params = task?.params || {}
  return {
    label: tGlobal('ui.task_card.text.monitoring_object'),
    value: volume_getAlertMonitorMainText(params),
    subtext: volume_getAlertMonitorSubtext(params),
  }
}

export const volumeCard = {
  threshold: volume_getAlertThresholdText,
  primary: volume_getAlertPrimaryDisplay,
  current: volume_getAlertCurrentDisplay,
  monitor: volume_getAlertMonitorDisplay,
  monitorSubtext: volume_getAlertMonitorSubtext,
}

export {
  formatAlertVolumeTimeframeText,
  getAlertExplicitVolumeUnitText,
  formatAlertVolume,
  isAlertQuoteVolumeUnit,
  formatAlertVolumeValueText,
}
