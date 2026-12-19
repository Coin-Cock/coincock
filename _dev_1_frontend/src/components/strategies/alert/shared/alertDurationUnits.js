import { provide, reactive, watch } from 'vue'
import { tGlobal } from '@/i18n'

export const ALERT_DURATION_CONTEXT = Symbol('alertDurationUnits')
export const ALERT_DURATION_UNITS = {
  MS: { seconds: 0.001, key: 'millisecond' },
  S: { seconds: 1, key: 'second' },
  M: { seconds: 60, key: 'point' },
  H: { seconds: 3600, key: 'hour_2' },
}

export const alertDelayDefaultMs = (mode) => ({
  SINGLE: 500, PM_PRICE: 500, SOCIAL_MEDIA: 3000,
})[mode] ?? 1000

export const alertDelayUnitOptions = (mode) =>
  ['FUNDING', 'RSI'].includes(mode) ? ['S', 'M', 'H'] : ['MS', 'S', 'M']

export const alertDelayDefaultUnit = (mode) => ({
  SINGLE: 'MS', PM_PRICE: 'MS', FUNDING: 'M', RSI: 'M',
})[mode] ?? 'S'

export const formatAlertDurationNumber = (value) =>
  Number.isFinite(Number(value)) ? String(Number(Number(value).toPrecision(12))) : String(value)

export const formatAlertCooldown = (params) => {
  const unit = ALERT_DURATION_UNITS[params.triggerCooldownUnit]
  if (!unit || params.triggerFreq == null) return '--'
  return `${formatAlertDurationNumber(Number(params.triggerFreq) / unit.seconds)} ${tGlobal(`strategy.strategy_alert.text.${unit.key}`)}`
}

export function provideAlertDurationUnits(props) {
  const units = reactive({})
  const storageKey = (mode, kind) => `alert_${kind}_unit_${mode.toLowerCase()}`
  const getUnit = (mode, kind) => {
    const key = storageKey(mode, kind)
    if (!(key in units)) {
      const saved = localStorage.getItem(key)
      units[key] = saved === null
        ? kind === 'cooldown' ? 'S' : alertDelayDefaultUnit(mode)
        : saved
    }
    return units[key]
  }
  const setUnit = (mode, kind, unit) => {
    const key = storageKey(mode, kind)
    units[key] = unit
    localStorage.setItem(key, unit)
  }
  watch(() => props.presetData || props.presetParams, raw => {
    const data = { ...raw, ...raw?.params, ...raw?.args }
    const mode = data.alertMode === 'PM_AVERAGE' ? 'AVERAGE' : data.alertMode
    if (!mode) return
    if (data.alertDelayUnit) setUnit(mode, 'delay', data.alertDelayUnit)
    if (data.triggerCooldownUnit) setUnit(mode, 'cooldown', data.triggerCooldownUnit)
  }, { immediate: true, deep: true })
  provide(ALERT_DURATION_CONTEXT, { getUnit, setUnit })

  return (payload) => {
    const mode = payload.alertMode === 'PM_AVERAGE' ? 'AVERAGE' : payload.alertMode
    const cooldownLocked = props.lockedFields.includes('triggerFreq') ||
      ['SCHEDULED_TIME', 'COMPOSITE_ARITHMETIC', 'COMPOSITE_LOGIC'].includes(mode)
    let delayUnit
    if (['AVERAGE', 'PM_AVERAGE'].includes(mode)) delayUnit = payload.averageSampleUnit
    else if (mode === 'RELATIVE_STRENGTH') {
      delayUnit = { SECOND: 'S', MINUTE: 'M', HOUR: 'H' }[payload.strengthDelayUnit]
    } else if (mode === 'PROCESS_STATE') delayUnit = 'S'
    else if (['VOLUME', 'VOLUME_VOLATILITY_SINGLE'].includes(mode)) {
      const timeframe = payload.volumeTimeframe
      delayUnit = timeframe === '1m' ? 'S' : timeframe.endsWith('m') || timeframe === '1h' ? 'M' : 'H'
    } else if (!['TIMER', 'SCHEDULED_TIME'].includes(mode)) delayUnit = getUnit(mode, 'delay')
    return {
      ...payload,
      alertDelayUnit: delayUnit,
      triggerCooldownUnit: cooldownLocked ? 'S' : getUnit(mode, 'cooldown'),
    }
  }
}
