import { tGlobal } from '@/i18n'
import { ref, watch, computed } from 'vue'
import { useAlertAverageSampling } from '@/components/strategies/alert/useAlertAverageSampling'
import { ALERT_CROSS_CONDITIONS } from '../../shared/alertConditions'

export function useAverageAlertWindow(dependencies) {
  const alertIsAverageMode = computed(() => dependencies.alertMode.value === 'AVERAGE')
  const averageWindowPartOrder = ['days', 'hours', 'minutes']
  const averageWindowParts = ref(
    Object.fromEntries(
      ['days', 'hours', 'minutes'].map((key) => [
        key,
        localStorage.getItem(`alert_average_window_${key}`) || '',
      ]),
    ),
  )
  watch(
    averageWindowParts,
    (parts) => {
      for (const [key, value] of Object.entries(parts))
        dependencies.alertScheduleStorageWrite(`alert_average_window_${key}`, value)
    },
    { deep: true },
  )
  const averageWindowSeconds = computed(
    () =>
      Number(averageWindowParts.value.days) * 86400 +
      Number(averageWindowParts.value.hours) * 3600 +
      Number(averageWindowParts.value.minutes) * 60,
  )
  const alertAveragePartInput = (key, event) => {
    const value = event.target.value.replace(/[^0-9]/g, '')
    event.target.value = value
    averageWindowParts.value[key] = value
  }
  return {
    alertIsAverageMode,
    averageWindowPartOrder,
    averageWindowParts,
    averageWindowSeconds,
    alertAveragePartInput,
  }
}

export function useAverageAlertSampling(dependencies) {
  const averageEvaluationMode = ref(
    localStorage.getItem('alert_average_evaluation_mode') || 'EACH_SAMPLE',
  )
  const averageEvaluationOptions = computed(() => [
    { value: 'EACH_SAMPLE', label: tGlobal('strategy.strategy_alert.text.average_each_sample') },
    { value: 'AT_END', label: tGlobal('strategy.strategy_alert.text.average_at_end') },
  ])
  watch(averageEvaluationMode, (value) => {
    if (value === 'AT_END' && ALERT_CROSS_CONDITIONS.includes(dependencies.triggerCondition.value))
      dependencies.triggerCondition.value = '>='
  })
  const {
    value: averageSampleValue,
    unit: averageSampleUnit,
    unitMeta: averageSampleUnitMeta,
    milliseconds: averageSampleDelayMs,
    valid: averageSampleDelayValid,
    cycle: cycleAverageSampleUnit,
    setMilliseconds: setAverageSampleDelayMs,
  } = useAlertAverageSampling()
  return {
    averageEvaluationMode,
    averageEvaluationOptions,
    averageSampleValue,
    averageSampleUnit,
    averageSampleUnitMeta,
    averageSampleDelayMs,
    averageSampleDelayValid,
    cycleAverageSampleUnit,
    setAverageSampleDelayMs,
  }
}

export function watchAverageCondition(dependencies) {
  watch(
    [dependencies.alertMode, dependencies.averageEvaluationMode, dependencies.triggerCondition],
    () => {
      if (
        dependencies.alertIsAverageMode.value &&
        dependencies.averageEvaluationMode.value === 'AT_END' &&
        ALERT_CROSS_CONDITIONS.includes(dependencies.triggerCondition.value)
      )
        dependencies.triggerCondition.value = '>='
    },
    { flush: 'sync' },
  )
}
