import { tGlobal } from '@/i18n'

export const ALERT_TRIGGER_COUNT_CONTEXT = Symbol('alertTriggerCount')

export const isAlertTriggerCountValid = (value) =>
  /^-?\d+$/.test(String(value)) && Number.isSafeInteger(Number(value)) && Number(value) !== 0

export const sanitizeAlertTriggerCount = (value) => String(value).replace(/[^0-9-]/g, '')

export const formatAlertTriggerLimit = (params) => {
  if (params.isOnce === true || params.isOnce === 'true') return '1'
  const value = Number(params.alertTriggerLimit)
  return value > 0 ? String(value) : tGlobal('strategy.strategy_alert.text.trigger_count_unlimited')
}
