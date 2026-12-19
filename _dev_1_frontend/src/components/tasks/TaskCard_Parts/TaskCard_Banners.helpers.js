import { tGlobal } from '@/i18n'

const infoMessageKeys = new Set([
  'ui.backend.text.progress_settling_force_fill_remaining',
])

const warningMessageKeys = new Set([
  'ui.backend.text.break_even_immediate_worse_than_floor',
  'ui.backend.text.break_even_recovery_better_than_floor',
  'ui.backend.text.break_even_recovery_order_immediate_trigger_risk',
  'ui.backend.text.break_even_stop_order_immediate_trigger_risk',
  'ui.backend.text.break_even_trigger_roi_below_premium',
  'ui.backend.text.cond_gate_trigger_order_deviation_too_large',
  'ui.backend.text.cond_trigger_price_immediate_invalid',
])

const warningMessageKeyPatterns = [
  /(?:^|_)partial(?:_|$)/,
  /not_fully_filled/,
  /timeout/,
]

const normalizeBackendKey = (key) => String(key || '').trim()

export const isInfoMessage = (text, backendKey = '') => {
  const normalizedKey = normalizeBackendKey(backendKey)
  if (infoMessageKeys.has(normalizedKey)) return true
  return text &&
    (text.includes(tGlobal('ui.formatters.status.stop_issuing_orders')) ||
      text.includes(tGlobal('ui.backend.text.progress_settling_force_fill_remaining')) ||
      text.includes(tGlobal('ui.task_card.text.force_fill_remaining')) ||
      text.includes('手动触发剩余全发') ||
      text.includes(tGlobal('ui.formatters.status.position_closed')) ||
      text.includes(tGlobal('ui.formatters.status.execution_result')))
}

export const isWarningMessage = (text, backendKey = '') => {
  const normalizedKey = normalizeBackendKey(backendKey)
  if (
    warningMessageKeys.has(normalizedKey) ||
    warningMessageKeyPatterns.some((pattern) => pattern.test(normalizedKey))
  ) {
    return true
  }
  return text &&
    (text.includes(tGlobal('ui.formatters.text.unable_place_order')) ||
      text.includes(tGlobal('ui.formatters.text.trigger_immediately')) ||
      text.includes(tGlobal('ui.formatters.text.real_time_price_exceeded')) ||
      text.includes(tGlobal('ui.backend.text.cond_gate_trigger_order_deviation_too_large')) ||
      text.includes('偏离当前标记价过大') ||
      text.includes('相差不能超过2%') ||
      text.includes(tGlobal('ui.formatters.text.not_meet_definition_capital_preservation')) ||
      text.includes(tGlobal('ui.formatters.text.partial_deal')) ||
      text.includes(tGlobal('ui.formatters.text.unable_achieve_capital_preservation')) ||
      text.includes(tGlobal('ui.formatters.text.take_order_timeout')) ||
      text.includes(tGlobal('ui.formatters.text.hl_one_way_restriction')))
}
