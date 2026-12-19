import {
  normalizeText,
  getAlertTriggerCount,
  getAlertMode,
  getAlertPairDisplay,
  getAlertConditionText,
  getAlertModeLabel,
  getAlertCurrentVolatilitySubtext,
  getAlertLifetimeValue,
  getAlertTriggerLimitText,
} from './shared'
import { fmtQty } from '@/components/tasks/taskDisplayFormatters'
import { getPmTaskMarketDisplay as resolvePmTaskMarketDisplay } from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_PM.helpers'
import { getAlertScheduledTimeText } from './scheduledTime'
import { tGlobal } from '@/i18n'
import { getAlertSocialMediaPlatformShortPrefix, getAlertSocialMediaTaskText } from './socialMedia'
import { processStateText, processTargetText } from '@/components/strategies/alert/objects/processState/processStateDisplay'
import { quantityTargetText } from '@/components/strategies/alert/objects/positionQuantity/positionQuantityDisplay'

const EXCHANGE_SHORT_CODE_MAP = {
  binance: 'BN',
  okx: 'OK',
  bybit: 'BY',
  bitget: 'BG',
  gate: 'GT',
  hyperliquid: 'HL',
}

const normalizeTaskId = (value) => String(value ?? '').trim()

const normalizeTaskExchangeId = (value) => {
  const normalized = String(value || '')
    .trim()
    .toLowerCase()
  if (!normalized) return ''
  if (normalized === 'gateio') return 'gate'
  return normalized
}

const parseCompositeFormulaTokens = (params) => {
  const rawTokens = params?.compositeFormulaTokens || params?.composite_formula_tokens || []
  if (Array.isArray(rawTokens)) return rawTokens
  try {
    const parsed = JSON.parse(String(rawTokens || '[]'))
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

const parseCompositeAlertRefs = (params) => {
  const rawRefs =
    params?.compositeAlertRefs ||
    params?.composite_alert_refs ||
    params?.compositeAlertRefList ||
    []
  if (Array.isArray(rawRefs)) return rawRefs
  try {
    const parsed = JSON.parse(String(rawRefs || '[]'))
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

const buildCompositeRefMetaMap = (params) => {
  const refMetaMap = new Map()
  parseCompositeAlertRefs(params).forEach((entry) => {
    const taskId = normalizeTaskId(entry?.taskId || entry?.task_id || entry?.id)
    if (!taskId) return
    refMetaMap.set(taskId, {
      taskId,
      shortId: normalizeText(entry?.shortId || entry?.short_id || entry?.label).replace(
        /^ID:\s*/i,
        '',
      ),
    })
  })
  return refMetaMap
}

const getCompositeShortId = (taskId, refMetaMap) => {
  const normalizedTaskId = normalizeTaskId(taskId)
  if (!normalizedTaskId) return '--'
  const meta = refMetaMap.get(normalizedTaskId)
  const shortId = normalizeText(meta?.shortId)
  if (shortId) return shortId
  return normalizedTaskId || '--'
}

const getCompositeLogicChildValue = (task) => {
  const triggerSignal = task?.trigger_signal === true
  const triggerCount = getAlertTriggerCount(task)
  return triggerSignal || triggerCount > 0 ? 1 : 0
}

const getCompositeResultText = (task) => {
  const currentValue = task?.realtime_stats?.current
  return fmtQty(currentValue)
}

const buildCompositeTextSegment = (text, extraClass = '') => ({
  text: String(text ?? ''),
  class: extraClass,
})

const getCompositeChildExchangeCode = (task) => {
  const params = task?.params || {}
  const exchangeId = normalizeTaskExchangeId(
    params?.exchange ||
      params?.exchangeId ||
      params?.exchange_id ||
      task?.exchange ||
      task?.account,
  )
  return EXCHANGE_SHORT_CODE_MAP[exchangeId] || 'AL'
}

const getCompositeChildExpandedRefLabel = (childTask, shortId) => {
  if (!childTask || typeof childTask !== 'object') {
    return `[AL:${shortId || '--'}]`
  }

  const params = childTask.params || {}
  const mode = getAlertMode(params)
  const pmEventIdentifier = params?.eventIdentifier || params?.event_identifier

  if (
    mode === 'PM_PRICE' ||
    mode === 'PM_AVERAGE' ||
    mode === 'PM_VOLATILITY' ||
    Boolean(pmEventIdentifier)
  ) {
    return `[PM:${resolvePmTaskMarketDisplay(childTask) || normalizeText(pmEventIdentifier) || '--'}]`
  }

  if (mode === 'TIMER') {
    const seconds = Number.parseInt(params.timerInterval || 0, 10)
    return `[TIMER:${Number.isFinite(seconds) && seconds > 0 ? `${seconds}s` : '--'}]`
  }

  if (mode === 'SCHEDULED_TIME') {
    return `[TIME:${getAlertScheduledTimeText(params) || shortId || '--'}]`
  }

  if (mode === 'COMPOSITE_ARITHMETIC') {
    return `[${tGlobal('ui.task_card.text.composite_arithmetic_short_prefix')}:${shortId || '--'}]`
  }

  if (mode === 'COMPOSITE_LOGIC') {
    return `[CL:${shortId || '--'}]`
  }

  if (mode === 'SOCIAL_MEDIA') {
    return `[${getAlertSocialMediaPlatformShortPrefix(params)}:${getAlertSocialMediaTaskText(params)}]`
  }
  if (mode === 'PROCESS_STATE') {
    return `[${processStateText('name')}:${processTargetText(params)}]`
  }
  if (mode === 'POSITION_QUANTITY') {
    return `[${getAlertModeLabel(mode)}:${quantityTargetText(params)}]`
  }

  if (mode === 'VOLATILITY_FORMULA') {
    return `[VF:${shortId || '--'}]`
  }

  const pairDisplay = getAlertPairDisplay(params)
  const exchangeCode = getCompositeChildExchangeCode(childTask)
  let suffix = '.P'
  if (mode === 'FUNDING') suffix = '.FR'
  else if (mode === 'RSI') suffix = '.RSI'
  else if (mode === 'VOLUME') suffix = '.VOLUME'
  else if (mode === 'VOLUME_VOLATILITY_SINGLE') suffix = '.Vσ'
  else if (mode === 'VOLATILITY_SINGLE') suffix = '.VOL'
  return `[${exchangeCode}:${pairDisplay}${suffix}]`
}

const buildCompositeFormulaSegments = (task, allTasks = {}, { expanded = false } = {}) => {
  const params = task?.params || {}
  const mode = getAlertMode(params)
  const tokens = parseCompositeFormulaTokens(params)
  const refMetaMap = buildCompositeRefMetaMap(params)
  const segments = []

  tokens.forEach((token) => {
    const tokenType = String(token?.type || '')
      .trim()
      .toUpperCase()
    if (tokenType === 'REF') {
      const taskId = normalizeTaskId(token?.taskId || token?.task_id)
      const shortId = getCompositeShortId(taskId, refMetaMap)
      const childTask = allTasks?.[taskId]
      const text = expanded ? getCompositeChildExpandedRefLabel(childTask, shortId) : `[${shortId}]`
      const isActiveLogicRef =
        mode === 'COMPOSITE_LOGIC' && getCompositeLogicChildValue(childTask) === 1
      segments.push(
        buildCompositeTextSegment(
          text,
          isActiveLogicRef ? 'task-detail-alert__formula-segment--active-ref' : '',
        ),
      )
      return
    }

    if (tokenType === 'TEXT' || tokenType === 'OP') {
      segments.push(buildCompositeTextSegment(token?.value || ''))
    }
  })

  if (segments.length <= 0) {
    return [buildCompositeTextSegment('--')]
  }

  if (!expanded) return segments

  const resultText = getCompositeResultText(task)
  segments.push(buildCompositeTextSegment(' = '))
  segments.push(
    buildCompositeTextSegment(
      resultText,
      mode === 'COMPOSITE_ARITHMETIC' ? 'task-detail-alert__formula-segment--result' : '',
    ),
  )
  return segments
}

const composite_arithmetic_getAlertThresholdText = (task) => {
  const params = task?.params || {}
  const thresholdPrefix = getAlertConditionText(params.triggerCondition)
  return `${thresholdPrefix} ${fmtQty(params.triggerPrice)}`
}

const composite_arithmetic_getAlertMonitorSubtext = (params) => {
  const mode = 'COMPOSITE_ARITHMETIC'
  return `${tGlobal('ui.task_card.text.monitor_type')} ${getAlertModeLabel(mode)}`
}

const composite_arithmetic_getAlertMonitorMainText = (params) => {
  const mode = 'COMPOSITE_ARITHMETIC'
  return getAlertModeLabel(mode)
}

const composite_arithmetic_getAlertCurrentDisplay = (task) => {
  const mode = 'COMPOSITE_ARITHMETIC'
  const currentValue = task?.realtime_stats?.current
  return {
    label: tGlobal('ui.task_card.text.current_value'),
    value: fmtQty(currentValue),
    subtext: getAlertCurrentVolatilitySubtext(task),
  }
}

const composite_arithmetic_getAlertPrimaryDisplay = (task) => {
  const params = task?.params || {}
  const mode = 'COMPOSITE_ARITHMETIC'
  const compositeDisplayValue = normalizeText(
    params.compositeFormulaDisplay || params.composite_formula_display || params.symbol,
  )
  return {
    label: tGlobal('ui.task_card.text.monitoring_object'),
    value: compositeDisplayValue || '--',
    subtext: `${tGlobal('ui.task_card.text.trigger_threshold')} ${composite_arithmetic_getAlertThresholdText(task)}`,
  }
}

const composite_arithmetic_getAlertMonitorDisplay = (task) => {
  const params = task?.params || {}
  return {
    label: tGlobal('ui.task_card.text.monitoring_object'),
    value: composite_arithmetic_getAlertMonitorMainText(params),
    subtext: composite_arithmetic_getAlertMonitorSubtext(params),
  }
}

const composite_logic_getAlertThresholdText = (task) => {
  return tGlobal('ui.task_order_confirmation.logic_result')
}

const composite_logic_getAlertMonitorSubtext = (params) => {
  const mode = 'COMPOSITE_LOGIC'
  return `${tGlobal('ui.task_card.text.monitor_type')} ${getAlertModeLabel(mode)}`
}

const composite_logic_getAlertMonitorMainText = (params) => {
  const mode = 'COMPOSITE_LOGIC'
  return getAlertModeLabel(mode)
}

const composite_logic_getAlertCurrentDisplay = (task) => {
  const mode = 'COMPOSITE_LOGIC'
  const currentValue = task?.realtime_stats?.current
  return {
    label: tGlobal('ui.task_card.text.current_value'),
    value: fmtQty(currentValue),
    subtext: getAlertCurrentVolatilitySubtext(task),
  }
}

const composite_logic_getAlertPrimaryDisplay = (task) => {
  const params = task?.params || {}
  const mode = 'COMPOSITE_LOGIC'
  const compositeDisplayValue = normalizeText(
    params.compositeFormulaDisplay || params.composite_formula_display || params.symbol,
  )
  return {
    label: tGlobal('ui.task_card.text.monitoring_object'),
    value: compositeDisplayValue || '--',
    subtext: `${tGlobal('ui.task_card.text.trigger_threshold')} ${composite_logic_getAlertThresholdText(task)}`,
  }
}

const composite_logic_getAlertMonitorDisplay = (task) => {
  const params = task?.params || {}
  return {
    label: tGlobal('ui.task_card.text.monitoring_object'),
    value: composite_logic_getAlertMonitorMainText(params),
    subtext: composite_logic_getAlertMonitorSubtext(params),
  }
}

const buildCompositeAlertTaskDetailRows = (task, allTasks, nowTs, profile) => {
  const params = task?.params || {}
  const mode = getAlertMode(params)

  return [
    {
      key: 'alert-composite-row-1',
      layout: 'split',
      left: {
        label: tGlobal('ui.task_card.text.monitoring_object'),
        value: getAlertModeLabel(mode),
        subtext: '',
      },
      right: {
        label: tGlobal('ui.task_card.text.remaining_duration'),
        value: getAlertLifetimeValue(task, nowTs),
        subtext: `${tGlobal('strategy.strategy_alert.text.number_of_triggers')}: ${getAlertTriggerLimitText(params)}`,
      },
    },
    {
      key: 'alert-composite-row-2',
      layout: 'full',
      full: {
        label: tGlobal('ui.task_card.text.monitoring_formula'),
        value: buildCompositeFormulaSegments(task, allTasks, { expanded: false }),
        subtext: '',
      },
    },
    {
      key: 'alert-composite-row-3',
      layout: 'full',
      full: {
        label: tGlobal('ui.task_card.text.full_formula'),
        value: buildCompositeFormulaSegments(task, allTasks, { expanded: true }),
        subtext: `${tGlobal('ui.task_card.text.trigger_threshold')} ${profile.threshold(task)}`,
      },
    },
  ]
}

export const composite_arithmeticCard = {
  rows: buildCompositeAlertTaskDetailRows,
  threshold: composite_arithmetic_getAlertThresholdText,
  primary: composite_arithmetic_getAlertPrimaryDisplay,
  current: composite_arithmetic_getAlertCurrentDisplay,
  monitor: composite_arithmetic_getAlertMonitorDisplay,
  monitorSubtext: composite_arithmetic_getAlertMonitorSubtext,
}

export const composite_logicCard = {
  rows: buildCompositeAlertTaskDetailRows,
  threshold: composite_logic_getAlertThresholdText,
  primary: composite_logic_getAlertPrimaryDisplay,
  current: composite_logic_getAlertCurrentDisplay,
  monitor: composite_logic_getAlertMonitorDisplay,
  monitorSubtext: composite_logic_getAlertMonitorSubtext,
}

export {
  EXCHANGE_SHORT_CODE_MAP,
  normalizeTaskId,
  normalizeTaskExchangeId,
  parseCompositeFormulaTokens,
  parseCompositeAlertRefs,
  buildCompositeRefMetaMap,
  getCompositeShortId,
  getCompositeLogicChildValue,
  getCompositeResultText,
  buildCompositeTextSegment,
  getCompositeChildExchangeCode,
  getCompositeChildExpandedRefLabel,
  buildCompositeFormulaSegments,
  buildCompositeAlertTaskDetailRows,
}
