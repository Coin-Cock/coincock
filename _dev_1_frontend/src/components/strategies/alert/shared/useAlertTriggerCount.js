import { computed, provide, ref, watch } from 'vue'
import { tGlobal } from '@/i18n'
import { ALERT_TRIGGER_COUNT_CONTEXT, isAlertTriggerCountValid, sanitizeAlertTriggerCount } from './alertTriggerCount'

export function provideAlertTriggerCount({ props, alertMode, isOnce, lockedToSingle, isLocked, ruleIsOnce }) {
  const custom = ref(false)
  const value = ref('')
  const locked = computed(() => lockedToSingle.value || isLocked('isOnce'))
  const isCustom = computed(() => custom.value && !locked.value)
  const valid = computed(() => !isCustom.value || isAlertTriggerCountValid(value.value))
  const reason = computed(() => valid.value ? '' : tGlobal('strategy.strategy_alert.dialog.trigger_count_invalid'))
  const limit = computed(() => isCustom.value ? Number(value.value) : ruleIsOnce.value ? 1 : -1)
  const mode = computed(() => isCustom.value ? 'CUSTOM' : ruleIsOnce.value ? 'ONCE' : 'UNLIMITED')
  const storageKey = (suffix) => `alert_trigger_count_${suffix}_${alertMode.value.toLowerCase()}`
  let activeMode
  let restoring = false
  let appliedPreset
  let appliedPresetContent
  const preset = () => {
    const raw = props.presetData || props.presetParams
    return { ...raw, ...raw?.params, ...raw?.args }
  }
  watch([alertMode, locked, () => props.presetData, () => props.presetParams], () => {
    restoring = true
    const data = preset()
    const rawPreset = props.presetData || props.presetParams
    const presetContent = JSON.stringify(data)
    const presetMode = data.alertMode === 'PM_AVERAGE' ? 'AVERAGE' : data.alertMode
    const savedMode = localStorage.getItem(storageKey('mode'))
    value.value = localStorage.getItem(storageKey('value')) ?? ''
    const applyPreset = presetMode === alertMode.value && data.alertTriggerCountMode &&
      (rawPreset !== appliedPreset || presetContent !== appliedPresetContent)
    if (applyPreset) {
      custom.value = data.alertTriggerCountMode === 'CUSTOM'
      if (custom.value) value.value = String(data.alertTriggerLimit)
      if (!locked.value) isOnce.value = data.alertTriggerCountMode === 'ONCE'
      appliedPreset = rawPreset
      appliedPresetContent = presetContent
    } else {
      custom.value = savedMode === 'CUSTOM'
      if (!locked.value && savedMode) isOnce.value = savedMode === 'ONCE'
    }
    activeMode = alertMode.value
    restoring = false
    if (applyPreset && !locked.value) {
      localStorage.setItem(storageKey('mode'), mode.value)
      localStorage.setItem(storageKey('value'), value.value)
    }
  }, { immediate: true, deep: true, flush: 'post' })
  watch([custom, value, isOnce], () => {
    if (restoring || locked.value || activeMode !== alertMode.value) return
    localStorage.setItem(storageKey('mode'), mode.value)
    localStorage.setItem(storageKey('value'), value.value)
  }, { flush: 'sync' })
  const cycle = () => {
    if (locked.value) return
    if (isCustom.value) {
      custom.value = false
      isOnce.value = true
    } else if (ruleIsOnce.value) {
      isOnce.value = false
    } else {
      custom.value = true
    }
  }
  const input = (event) => {
    const next = sanitizeAlertTriggerCount(event.target.value)
    event.target.value = next
    value.value = next
  }
  const decorate = (payload) => ({
    ...payload,
    isOnce: limit.value === 1,
    alertTriggerCountMode: mode.value,
    alertTriggerLimit: limit.value,
  })
  const state = { isCustom, valid, reason, limit, mode, locked, value, cycle, input, decorate }
  provide(ALERT_TRIGGER_COUNT_CONTEXT, state)
  return state
}
