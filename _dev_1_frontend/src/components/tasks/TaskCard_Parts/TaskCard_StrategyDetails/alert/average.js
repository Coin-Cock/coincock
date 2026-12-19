import {
  getAlertConditionText,
  getAlertPriceTypeText,
  getAlertCurrentVolatilitySubtext,
  getAlertPairDisplay,
  getAlertMode,
  normalizeText,
  getAlertTriggerLimitText,
  getAlertTriggerCount,
} from './shared'
import { fmtPrice } from '@/components/tasks/taskDisplayFormatters'
import { tGlobal } from '@/i18n'
import { AVERAGE_SAMPLE_UNITS } from '@/components/strategies/alert/useAlertAverageSampling'
import { formatAlertCooldown } from '@/components/strategies/alert/shared/alertDurationUnits'
import { splitPolymarketCentsText } from '@/components/predictionMarkets/polymarketLinkUtils'

const average_getAlertThresholdText = (task) => {
  const params = task?.params || {}
  const thresholdPrefix = getAlertConditionText(params.triggerCondition)
  return `${thresholdPrefix} ${fmtPrice(params.triggerPrice)}`
}

const average_getAlertMonitorSubtext = (params) => {
  return `${tGlobal('strategy.strategy_alert.text.price_type')}: ${getAlertPriceTypeText(params)}`
}

const average_getAlertMonitorMainText = (params) => {
  return tGlobal('ui.task_card.text.single_symbol')
}

const average_getAlertCurrentDisplay = (task) => {
  const mode = 'AVERAGE'
  const currentValue = task?.realtime_stats?.current
  return {
    label: tGlobal('ui.task_card.text.current_price'),
    value: fmtPrice(currentValue),
    subtext: getAlertCurrentVolatilitySubtext(task),
  }
}

const average_getAlertPrimaryDisplay = (task) => {
  const params = task?.params || {}
  const mode = 'AVERAGE'
  return {
    label: tGlobal('ui.task_card.text.trading_pair'),
    value: getAlertPairDisplay(params),
    subtext: `${tGlobal('ui.task_card.text.trigger_threshold')} ${average_getAlertThresholdText(task)}`,
  }
}

const average_getAlertMonitorDisplay = (task) => {
  const params = task?.params || {}
  return {
    label: tGlobal('ui.task_card.text.monitoring_object'),
    value: average_getAlertMonitorMainText(params),
    subtext: average_getAlertMonitorSubtext(params),
  }
}

const buildAverageAlertTaskDetailRows = (task, allTasks, nowTs, profile) => {
  const params = task?.params || {}
  const mode = getAlertMode(params)
  const stats = task?.realtime_stats || {}
  const sampleUnit = AVERAGE_SAMPLE_UNITS[params.averageSampleUnit]
  const sampleDelay = String(
    Number((Number(params.queryDelayMs) / sampleUnit.factor).toPrecision(12)),
  )
  const price =
    mode === 'PM_AVERAGE' ? splitPolymarketCentsText(stats.current) : fmtPrice(stats.current)
  const totalMinutes = Math.floor(Number(params.averageWindowSeconds) / 60)
  const days = Math.floor(totalMinutes / 1440)
  const hours = Math.floor((totalMinutes % 1440) / 60)
  const minutes = totalMinutes % 60
  const windowText = [
    days > 0
      ? `${String(days).padStart(2, '0')}${tGlobal('strategy.strategy_alert.text.day')}`
      : '',
    hours > 0 || days > 0
      ? `${String(hours).padStart(2, '0')}${tGlobal('strategy.strategy_alert.text.hour_2')}`
      : '',
    `${String(minutes).padStart(2, '0')}${tGlobal('strategy.strategy_alert.text.point')}`,
  ].join('')
  const averageValue = [
    {
      text: typeof price === 'object' ? price.amount : price,
      class: 'task-detail-alert__average-value',
    },
  ]
  if (typeof price === 'object' && price.suffix) {
    averageValue.push({ text: price.suffix, class: 'task-detail-alert__pm-cents-suffix' })
  }
  return [
    {
      key: 'average-target',
      left: { ...profile.primary(task), subtext: '' },
      right: {
        label: tGlobal('ui.task_card.text.account'),
        value: normalizeText(params.account_desc || params.account) || '--',
      },
    },
    {
      key: 'average-monitor',
      left: {
        label: tGlobal('ui.task_card.text.monitoring_object'),
        value: tGlobal('strategy.strategy_alert.label.average_price_window'),
        subtext: profile.monitorSubtext(params),
      },
      right: {
        label: `${tGlobal('strategy.strategy_alert.text.average_window')}:`,
        value: windowText,
        subtext: `${tGlobal('strategy.strategy_alert.text.number_of_triggers')}: ${getAlertTriggerLimitText(params)}`,
      },
    },
    {
      key: 'average-counts',
      left: {
        label: `${tGlobal('strategy.strategy_alert.text.average_sample_count')}:`,
        value: String(stats.average_sample_count || 0),
        subtext: `${tGlobal('strategy.strategy_alert.text.average_sample_delay')}: ${sampleDelay}${tGlobal(`strategy.strategy_alert.text.${sampleUnit.key}`)}`,
      },
      right: {
        label: `${tGlobal('strategy.strategy_alert.text.average_trigger_count')}:`,
        value: String(getAlertTriggerCount(task)),
        subtext: `${tGlobal('strategy.strategy_alert.text.trigger_cooldown_2')}: ${formatAlertCooldown(params)}`,
      },
    },
    {
      key: 'average-mode',
      left: {
        label: `${tGlobal('strategy.strategy_alert.text.average_card_evaluation_mode')}:`,
        value: tGlobal(
          params.averageEvaluationMode === 'AT_END'
            ? 'strategy.strategy_alert.text.average_at_end'
            : 'strategy.strategy_alert.text.average_each_sample',
        ),
      },
      right: {
        label: `${tGlobal('strategy.strategy_alert.text.average_current')}:`,
        value: averageValue,
        subtext: `${tGlobal('ui.task_card.text.trigger_threshold')} ${profile.threshold(task)}`,
      },
    },
  ]
}

export const averageCard = {
  rows: buildAverageAlertTaskDetailRows,
  threshold: average_getAlertThresholdText,
  primary: average_getAlertPrimaryDisplay,
  current: average_getAlertCurrentDisplay,
  monitor: average_getAlertMonitorDisplay,
  monitorSubtext: average_getAlertMonitorSubtext,
}

export { buildAverageAlertTaskDetailRows }
