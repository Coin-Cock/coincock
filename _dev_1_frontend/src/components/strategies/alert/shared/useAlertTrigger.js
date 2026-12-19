import {
  ALERT_COMPOSITE_MODES,
  ALERT_TRIGGER_COUNT_SINGLE_ONLY_MODES,
} from '@/components/strategies/alert/alertOptions'
import { ALERT_CROSS_CONDITIONS } from './alertConditions'

const ALERT_COMPARISON_CONDITIONS = ['>=', '<=']
const ALERT_THRESHOLD_CONDITIONS = [...ALERT_CROSS_CONDITIONS, ...ALERT_COMPARISON_CONDITIONS]

export function useAlertCooldownPreferences(dependencies) {
  const alertGetTriggerFreqStorageKey = (mode) =>
    `alert_trigger_freq_${dependencies.alertNormalizeModeStorageKey(mode)}`

  const alertNormalizeTriggerFreqValue = (rawValue, fallback = 15) => {
    const parsed = Number.parseFloat(rawValue)
    return Number.isFinite(parsed) && parsed >= 0 ? parsed : fallback
  }

  const alertGetTriggerFreqDefaultValue = (mode) => {
    const normalizedMode = dependencies.alertNormalizeMode(mode, 'SINGLE')
    if (normalizedMode === 'SCHEDULED_TIME') return 1
    if (ALERT_COMPOSITE_MODES.has(normalizedMode)) return 1
    return 15
  }

  const alertReadStoredTriggerFreq = (mode) => {
    if (typeof localStorage === 'undefined') {
      return alertGetTriggerFreqDefaultValue(mode)
    }
    const storageKey = alertGetTriggerFreqStorageKey(mode)
    const saved = localStorage.getItem(storageKey)
    return alertNormalizeTriggerFreqValue(saved, alertGetTriggerFreqDefaultValue(mode))
  }

  const alertPersistTriggerFreq = (mode, value) => {
    if (typeof localStorage === 'undefined') return
    const normalizedValue = alertNormalizeTriggerFreqValue(
      value,
      alertGetTriggerFreqDefaultValue(mode),
    )
    dependencies.alertScheduleStorageWrite(
      alertGetTriggerFreqStorageKey(mode),
      String(normalizedValue),
    )
  }

  const alertApplyTriggerCooldownRule = (mode, preferredValue = undefined) => {
    if (ALERT_COMPOSITE_MODES.has(mode)) {
      dependencies.triggerFreq.value = 1
      return
    }

    const nextValue =
      preferredValue !== undefined
        ? alertNormalizeTriggerFreqValue(preferredValue, alertGetTriggerFreqDefaultValue(mode))
        : alertReadStoredTriggerFreq(mode)
    dependencies.triggerFreq.value = nextValue
  }
  return {
    alertGetTriggerFreqStorageKey,
    alertNormalizeTriggerFreqValue,
    alertGetTriggerFreqDefaultValue,
    alertReadStoredTriggerFreq,
    alertPersistTriggerFreq,
    alertApplyTriggerCooldownRule,
  }
}

export function useAlertConditionPreferences(dependencies) {
  const ALERT_TRIGGER_CONDITION_STORAGE_MODES = new Set([
    'SINGLE',
    'AVERAGE',
    'PM_PRICE',
    'FUNDING',
    'RSI',
    'VOLUME',
    'COMPOSITE_ARITHMETIC',
  ])

  const alertUsesTriggerConditionStorage = (mode) =>
    ALERT_TRIGGER_CONDITION_STORAGE_MODES.has(dependencies.alertNormalizeMode(mode, 'SINGLE'))

  const alertNormalizeTriggerConditionValue = (rawValue, fallback = 'CROSS') => {
    const normalized = String(rawValue || '')
      .trim()
      .toUpperCase()
    return ALERT_THRESHOLD_CONDITIONS.includes(normalized) ? normalized : fallback
  }

  const alertReadStoredTriggerCondition = (mode) => {
    if (!alertUsesTriggerConditionStorage(mode)) return 'CROSS'
    return alertNormalizeTriggerConditionValue(
      dependencies.alertReadModeScopedStorage('trigger_condition', mode),
      'CROSS',
    )
  }

  const alertPersistTriggerCondition = (mode, value) => {
    if (!alertUsesTriggerConditionStorage(mode)) return
    dependencies.alertPersistModeScopedStorage(
      'trigger_condition',
      mode,
      alertNormalizeTriggerConditionValue(value, 'CROSS'),
    )
  }

  const alertApplyTriggerConditionRule = (mode, preferredValue = undefined) => {
    if (preferredValue !== undefined) {
      dependencies.triggerCondition.value = alertNormalizeTriggerConditionValue(
        preferredValue,
        'CROSS',
      )
      return
    }
    if (!alertUsesTriggerConditionStorage(mode)) return
    dependencies.triggerCondition.value = alertReadStoredTriggerCondition(mode)
  }

  const alertGetTriggerCountDefaultValue = (mode) =>
    dependencies.alertNormalizeMode(mode, 'SINGLE') === 'SCHEDULED_TIME' ||
    ALERT_TRIGGER_COUNT_SINGLE_ONLY_MODES.has(dependencies.alertNormalizeMode(mode, 'SINGLE'))

  const alertReadStoredTriggerCount = (mode) => {
    const saved = localStorage.getItem(`alert_trigger_count_mode_${mode.toLowerCase()}`)
    return saved === null ? alertGetTriggerCountDefaultValue(mode) : saved === 'ONCE'
  }
  return {
    ALERT_TRIGGER_CONDITION_STORAGE_MODES,
    alertUsesTriggerConditionStorage,
    alertNormalizeTriggerConditionValue,
    alertReadStoredTriggerCondition,
    alertPersistTriggerCondition,
    alertApplyTriggerConditionRule,
    alertGetTriggerCountDefaultValue,
    alertReadStoredTriggerCount,
  }
}

export function useAlertConditionToggle(dependencies) {
  const alertToggleCondition = () => {
    if (dependencies.isLocked('triggerCondition')) return
    const options =
      dependencies.alertIsAverageMode.value && dependencies.averageEvaluationMode.value === 'AT_END'
        ? ALERT_COMPARISON_CONDITIONS
        : ALERT_THRESHOLD_CONDITIONS
    const current = options.indexOf(dependencies.triggerCondition.value)
    dependencies.triggerCondition.value = options[(current + 1) % options.length]
  }
  return { alertToggleCondition }
}
