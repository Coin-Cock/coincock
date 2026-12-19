import { ref, computed } from 'vue'
import { ALERT_SCHEDULED_TIME_MODES } from '@/components/strategies/alert/alertOptions'
import {
  alertScheduledTimeAllowsRepeatedMode,
  isAlertScheduledTimeComplete,
  resolveAlertScheduledTimeInputMode,
} from '@/components/strategies/alert/alertScheduledTime'

export function useScheduledAlertMode(dependencies) {
  const alertScheduledTimeInputMode = computed(() => {
    return resolveAlertScheduledTimeInputMode(
      {
        year: dependencies.scheduledYear.value,
        month: dependencies.scheduledMonth.value,
        day: dependencies.scheduledDay.value,
        hour: dependencies.scheduledHour.value,
        minute: dependencies.scheduledMinute.value,
      },
      ALERT_SCHEDULED_TIME_MODES,
    )
  })

  const alertScheduledTimeComplete = computed(() =>
    isAlertScheduledTimeComplete(alertScheduledTimeInputMode.value, ALERT_SCHEDULED_TIME_MODES),
  )

  const alertScheduledTimeAllowsRepeated = computed(() =>
    alertScheduledTimeAllowsRepeatedMode(
      alertScheduledTimeInputMode.value,
      ALERT_SCHEDULED_TIME_MODES,
    ),
  )
  return {
    alertScheduledTimeInputMode,
    alertScheduledTimeComplete,
    alertScheduledTimeAllowsRepeated,
  }
}

export function useScheduledAlertState() {
  const scheduledYear = ref('')
  const scheduledMonth = ref('')
  const scheduledDay = ref('')
  const scheduledHour = ref('')
  const scheduledMinute = ref('')
  return { scheduledYear, scheduledMonth, scheduledDay, scheduledHour, scheduledMinute }
}
