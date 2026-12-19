import { tGlobal } from '@/i18n'
import { formatAlertCooldown } from '@/components/strategies/alert/shared/alertDurationUnits'
import { fmtQty } from '@/components/tasks/taskDisplayFormatters'
import {
  strengthText, strengthDirectionSegments, STRENGTH_DELAY_UNITS,
} from '@/components/strategies/alert/objects/relativeStrength/useRelativeStrengthForm'
import {
  getAlertPriceTypeText, getAlertTriggerCount, getAlertTriggerLimitText,
} from './shared'

const formula = (value) => String(value || '--').replace(/\[([A-Z0-9]+)\]/g, '$1')
const mode = (params) => params.comparisonMode == null ? '--' : strengthText(params.comparisonMode.toLowerCase())
const direction = (params) => params.strengthDirection == null ? '--' : strengthText(params.strengthDirection.toLowerCase())
const delayText = (params) => {
  const unit = STRENGTH_DELAY_UNITS[params.strengthDelayUnit]
  if (!unit || params.queryDelayMs == null) return '--'
  const unitText = tGlobal(`strategy.strategy_alert.text.${unit.key}`)
  return `${Number((params.queryDelayMs / unit.factor).toPrecision(12))} ${unitText}`
}
const criterion = (params) => params.strengthDirection == null || params.strengthThreshold == null
  ? '--'
  : strengthText('criterion_value', { direction: direction(params), threshold: params.strengthThreshold })
const numeric = (value) => value == null ? '--' : fmtQty(value)
const points = (value) => `${numeric(value)} ${strengthText('points')}`
const cardLabel = (label) => strengthText('card_label', { label })
const part = (key, value, subtext = '') => ({ label: cardLabel(strengthText(key)), value, subtext })
const modeLabel = (params, prefix) => params.comparisonMode == null
  ? '--' : strengthText(`${prefix}_${params.comparisonMode.toLowerCase()}`)
const countRatio = (value, total) => [
  { text: numeric(value), class: 'locked-text' },
  { text: strengthText('count_denominator', { total }) },
]
const baselineText = (value) => [
  { text: strengthText('baseline_price_label') },
  { text: numeric(value), class: 'locked-text' },
]
const queryCountText = (stats) => {
  const total = stats.query_count ?? 0
  const initial = total > 0 ? 1 : 0
  return strengthText('query_count_value', { initial, evaluated: total - initial })
}

function buildRows(task) {
  const p = task.params
  const s = task.realtime_stats || {}
  return [
    { key: 'strength-formulas', left: part('price_formula_a', formula(p.formulaA), baselineText(s.base_a)),
      right: part('price_formula_b', formula(p.formulaB), baselineText(s.base_b)) },
    { key: 'strength-monitor', left: {
      label: tGlobal('ui.task_card.text.monitoring_object'), value: strengthText('name'),
      subtext: `${tGlobal('strategy.strategy_alert.text.price_type')}: ${getAlertPriceTypeText(p)}`,
    }, right: {
      label: tGlobal('ui.task_card.text.account'), value: p.account_desc || p.account || '--',
    } },
    { key: 'strength-condition', left: part('criterion', strengthDirectionSegments('criterion_value', {
      threshold: numeric(p.strengthThreshold),
    }, p.strengthDirection)), right: part('comparison_mode', mode(p), strengthText('required_count_value', {
      label: modeLabel(p, 'required'), count: numeric(p.requiredCount),
    })) },
    { key: 'strength-counts', left: part('query_count', queryCountText(s),
      strengthText('query_delay_value', { delay: delayText(p) })), right: {
      label: cardLabel(modeLabel(p, 'matched')), value: countRatio(s.matched_count ?? 0, numeric(p.requiredCount)),
    } },
    { key: 'strength-summary', left: part('summary', strengthDirectionSegments('summary_value', {
      sequence: modeLabel(p, 'sequence'), count: numeric(p.requiredCount),
      threshold: numeric(p.strengthThreshold),
    }, p.strengthDirection)), right: part('triggered_count', countRatio(getAlertTriggerCount(task), getAlertTriggerLimitText(p)),
      `${tGlobal('strategy.strategy_alert.text.trigger_cooldown_2')}: ${formatAlertCooldown(p)}`),
    },
  ].map(row => ({ ...row, class: 'task-detail-strength-row' }))
}

function header(task) {
  const p = task.params
  const s = task.realtime_stats || {}
  const values = { a: formula(p.formulaA), b: formula(p.formulaB), mode: mode(p), required: numeric(p.requiredCount), threshold: numeric(p.strengthThreshold) }
  const segments = (key) => strengthDirectionSegments(key, values, p.strengthDirection)
    .map(segment => ({ text: segment.text, className: segment.class || '' }))
  return {
    mainSegments: segments('header_main'),
    tooltipMainSegments: segments('header_full'),
    stats: strengthText('header_stats', {
      sequence: modeLabel(p, 'sequence'), matched: s.matched_count ?? 0,
      required: numeric(p.requiredCount), triggered: getAlertTriggerCount(task),
    }),
  }
}

export const relativeStrengthCard = {
  rows: buildRows,
  header,
  threshold: (task) => criterion(task.params),
  primary: (task) => part('group_a', formula(task.params.formulaA), formula(task.params.formulaB)),
  current: (task) => part('difference', points(task.realtime_stats?.current)),
  monitor: (task) => ({ label: tGlobal('ui.task_card.text.monitoring_object'), value: strengthText('name'), subtext: mode(task.params) }),
  monitorSubtext: (params) => getAlertPriceTypeText(params),
}
