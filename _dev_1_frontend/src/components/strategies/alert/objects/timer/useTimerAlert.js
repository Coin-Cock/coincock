import { tGlobal } from '@/i18n'
import { ref, watch, computed } from 'vue'
import { getDateTimePartsInAppTimeZone } from '@/utils/appDateTime'
import { alertTimerHasAnyUnitValue } from '@/components/strategies/alert/alertScheduledTime'

export function useTimerAlertCompleteness(dependencies) {
  const alertTimerHasAnyUnit = computed(() => {
    return alertTimerHasAnyUnitValue({
      hours: dependencies.timerHours.value,
      minutes: dependencies.timerMinutes.value,
      seconds: dependencies.timerSeconds.value,
    })
  })
  return { alertTimerHasAnyUnit }
}

export function useTimerAlertPreferences(dependencies) {
  const alertReadStoredTimerInitialTrigger = (mode) => {
    const normalizedMode = dependencies.alertNormalizeMode(mode, 'SINGLE')
    if (normalizedMode !== 'TIMER') return false
    return dependencies.alertNormalizeBooleanValue(
      dependencies.alertReadModeScopedStorage('timer_initial_trigger', normalizedMode),
      false,
    )
  }

  const alertPersistTimerInitialTrigger = (mode, value) => {
    const normalizedMode = dependencies.alertNormalizeMode(mode, 'SINGLE')
    if (normalizedMode !== 'TIMER') return
    dependencies.alertPersistModeScopedStorage(
      'timer_initial_trigger',
      normalizedMode,
      dependencies.alertNormalizeBooleanValue(value, false),
    )
  }

  const alertApplyTimerInitialTriggerRule = (mode, preferredValue = undefined) => {
    const normalizedMode = dependencies.alertNormalizeMode(mode, 'SINGLE')
    if (normalizedMode !== 'TIMER') {
      dependencies.timerInitialTrigger.value = false
      return
    }
    dependencies.timerInitialTrigger.value =
      preferredValue !== undefined
        ? dependencies.alertNormalizeBooleanValue(preferredValue, false)
        : alertReadStoredTimerInitialTrigger(normalizedMode)
  }
  return {
    alertReadStoredTimerInitialTrigger,
    alertPersistTimerInitialTrigger,
    alertApplyTimerInitialTriggerRule,
  }
}

export function useTimerAlert(dependencies) {
  const timerHours = ref('')
  const timerMinutes = ref('')
  const timerSeconds = ref('')
  const timerIntervalPartOrder = ['hours', 'minutes', 'seconds']
  const alertHandleTimerIntervalPartInput = (partKey, event) => {
    const value = event.target.value.replace(/[^0-9]/g, '')
    event.target.value = value
    const parts = { hours: timerHours, minutes: timerMinutes, seconds: timerSeconds }
    parts[partKey].value = value
  }

  const timerDelayHour = ref(0)
  const timerDelayMinute = ref(0)
  const timerInitialTrigger = ref(false)

  const alertParseTimerUnit = (value) => Math.max(0, Number.parseInt(value || 0, 10) || 0)
  const alertParseTimerDelayUnit = (value) => Math.max(0, Number.parseFloat(value || 0) || 0)

  const alertTimerIntervalSeconds = computed(() => {
    const h = alertParseTimerUnit(timerHours.value)
    const m = alertParseTimerUnit(timerMinutes.value)
    const s = alertParseTimerUnit(timerSeconds.value)
    return h * 3600 + m * 60 + s
  })

  const alertTimerDelaySeconds = computed(() => {
    const h = alertParseTimerDelayUnit(timerDelayHour.value)
    const m = alertParseTimerDelayUnit(timerDelayMinute.value)
    return Math.max(0, Math.round(h * 3600 + m * 60))
  })

  const alertFormatTimerFirstTriggerAt = (date) => {
    const parts = getDateTimePartsInAppTimeZone(date)
    if (!parts) return '--'
    return `${parts.year}-${String(parts.month).padStart(2, '0')}-${String(parts.day).padStart(2, '0')} ${String(parts.hour).padStart(2, '0')}:${String(parts.minute).padStart(2, '0')}:${String(parts.second).padStart(2, '0')}`
  }

  const alertTimerFirstTriggerPreview = computed(() => {
    void dependencies.scheduledTimeRefreshTrigger.value

    if (alertTimerIntervalSeconds.value <= 0) return '--'
    const waitSeconds =
      alertTimerDelaySeconds.value +
      (timerInitialTrigger.value ? 0 : alertTimerIntervalSeconds.value)
    const firstTriggerAt = new Date(Date.now() + waitSeconds * 1000)
    return tGlobal('strategy.strategy_alert.text.param0_first_trigger_at', {
      p0: alertFormatTimerFirstTriggerAt(firstTriggerAt),
    })
  })

  const alertTimerInitialTriggerButtonText = computed(() =>
    timerInitialTrigger.value
      ? tGlobal('strategy.strategy_alert.text.initial_trigger_once')
      : tGlobal('strategy.strategy_alert.text.initial_trigger_wait'),
  )

  const alertTimerInitialTriggerTooltip = computed(() =>
    timerInitialTrigger.value
      ? tGlobal('strategy.strategy_alert.tooltip.initial_trigger_once')
      : tGlobal('strategy.strategy_alert.tooltip.initial_trigger_wait'),
  )

  const alertToggleTimerInitialTrigger = () => {
    if (dependencies.isLocked('timerInitialTrigger')) return
    timerInitialTrigger.value = !timerInitialTrigger.value
  }

  watch(timerInitialTrigger, (val) => {
    dependencies.alertPersistTimerInitialTrigger(dependencies.alertMode.value, val)
  })

  const alertTimerDelayStartTimeHint = computed(() => {
    const h = parseInt(timerDelayHour.value) || 0
    const m = parseInt(timerDelayMinute.value) || 0
    if (h === 0 && m === 0) return ''

    const target = new Date(Date.now() + (h * 60 + m) * 60000)
    const parts = getDateTimePartsInAppTimeZone(target)
    if (!parts) return ''
    return tGlobal('strategy.strategy_view_twap.text.param0_slash_param1_param2_param3_start', {
      p0: parts.month,
      p1: parts.day,
      p2: String(parts.hour).padStart(2, '0'),
      p3: String(parts.minute).padStart(2, '0'),
    })
  })

  const alertAddTimerDelayHour24 = () => {
    const h = Math.max(0, Number.parseInt(timerDelayHour.value, 10) || 0)
    timerDelayHour.value = h + 24
  }
  return {
    timerHours,
    timerMinutes,
    timerSeconds,
    timerIntervalPartOrder,
    alertHandleTimerIntervalPartInput,
    timerDelayHour,
    timerDelayMinute,
    timerInitialTrigger,
    alertParseTimerUnit,
    alertParseTimerDelayUnit,
    alertTimerIntervalSeconds,
    alertTimerDelaySeconds,
    alertFormatTimerFirstTriggerAt,
    alertTimerFirstTriggerPreview,
    alertTimerInitialTriggerButtonText,
    alertTimerInitialTriggerTooltip,
    alertToggleTimerInitialTrigger,
    alertTimerDelayStartTimeHint,
    alertAddTimerDelayHour24,
  }
}
