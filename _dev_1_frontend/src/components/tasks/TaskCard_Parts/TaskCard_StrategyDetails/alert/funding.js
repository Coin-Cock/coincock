import { getAlertConditionText, getAlertModeLabel, getAlertPairDisplay } from './shared'
import { formatAlertFundingRatePercent } from '@/components/strategies/shared/alertFundingRateFormat'
import { tGlobal } from '@/i18n'

const funding_getAlertThresholdText = (task) => {
  const params = task?.params || {}
  const thresholdPrefix = getAlertConditionText(params.triggerCondition)
  return `${thresholdPrefix} ${formatAlertFundingRatePercent(params.triggerPrice, 100)}`
}

const funding_getAlertMonitorSubtext = (params) => {
  const mode = 'FUNDING'
  return `${tGlobal('ui.task_card.text.monitor_type')} ${getAlertModeLabel(mode)}`
}

const funding_getAlertMonitorMainText = (params) => {
  return tGlobal('ui.task_card.text.single_symbol')
}

const funding_getAlertCurrentDisplay = (task) => {
  const currentValue = task?.realtime_stats?.current
  return {
    label: tGlobal('ui.task_card.text.current_funding_rate'),
    value: formatAlertFundingRatePercent(currentValue, 100),
    subtext: '',
  }
}

const funding_getAlertPrimaryDisplay = (task) => {
  const params = task?.params || {}
  const mode = 'FUNDING'
  return {
    label: tGlobal('ui.task_card.text.trading_pair'),
    value: getAlertPairDisplay(params),
    subtext: `${tGlobal('ui.task_card.text.trigger_threshold')} ${funding_getAlertThresholdText(task)}`,
  }
}

const funding_getAlertMonitorDisplay = (task) => {
  const params = task?.params || {}
  return {
    label: tGlobal('ui.task_card.text.monitoring_object'),
    value: funding_getAlertMonitorMainText(params),
    subtext: funding_getAlertMonitorSubtext(params),
  }
}

export const fundingCard = {
  threshold: funding_getAlertThresholdText,
  primary: funding_getAlertPrimaryDisplay,
  current: funding_getAlertCurrentDisplay,
  monitor: funding_getAlertMonitorDisplay,
  monitorSubtext: funding_getAlertMonitorSubtext,
}
