import { tGlobal } from '@/i18n'
import { formatAlertTriggerLimit } from '../../shared/alertTriggerCount'
import { formatAlertCooldown } from '../../shared/alertDurationUnits'

export const processStateText = (key, params) =>
  tGlobal(`strategy.strategy_alert.process_state.${key}`, params)

export const stateText = (state) => state ? processStateText(`states.${state}`) : '--'
export const processStates = (states) => typeof states === 'string' ? JSON.parse(states) : states
export const statesText = (states) => (processStates(states) || []).map(stateText).join(', ')
export const processTargetText = (params) => params.processTargetLabel || params.processTargetId || '--'
export const processTransitionText = (params) => processStateText('transition', {
  before: statesText(params.processBeforeStates), after: statesText(params.processAfterStates),
})

export function buildProcessStateConfirmation(params) {
  const row = (key, value) => `${processStateText(key)}: ${value}`
  const common = (key) => tGlobal(`strategy.strategy_alert.text.${key}`)
  const expiryKey = { FOREVER: 'indefinitely', '1D': 'text_1_day', '1W': 'text_1_week', '1M': 'january' }[params.expiry]
  return [
    processStateText('name'), '',
    row('target', processTargetText(params)),
    row('before', statesText(params.processBeforeStates)),
    row('after', statesText(params.processAfterStates)),
    row('compare_delay', `${params.processCompareSeconds} ${common('second')}`),
    `${common('number_of_triggers')}: ${formatAlertTriggerLimit(params)}`,
    `${common('trigger_cooldown_2')}: ${formatAlertCooldown(params)}`,
    `${common('expiry_label')}: ${params.expiry === 'CUSTOM' ? params.expiryTimeISO : tGlobal(`strategy.strategy_alert.label.${expiryKey}`)}`,
    row('notifications', processStateText('notification_value', {
      audio: processStateText(params.enableAudio ? 'enabled' : 'disabled'),
      notify: processStateText(params.enableNotify ? 'enabled' : 'disabled'),
    })),
  ].join('\n')
}
