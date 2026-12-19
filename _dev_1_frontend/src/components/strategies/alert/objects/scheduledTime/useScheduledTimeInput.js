import { computed } from 'vue'
import { getAppTimeZoneOffsetLabel, getDateTimePartsInAppTimeZone } from '@/utils/appDateTime'
import {
  buildDateTimeInputHandler,
  formatDateTimeInputPart,
  isMeaningfulDateTimeInputParts,
} from '@/utils/dateTimePartsInput'
import { ALERT_SCHEDULED_TIME_MODES } from '@/components/strategies/alert/alertOptions'
import {
  alertScheduledMonthDayCanExistValue,
  formatAlertScheduledPartCompact,
  formatAlertScheduledPartPadded,
} from '@/components/strategies/alert/alertScheduledTime'

export function useScheduledTimeInput(dependencies) {
  const alertGetScheduledNowParts = () => {
    const nowParts = getDateTimePartsInAppTimeZone(new Date())
    if (!nowParts) {
      return {
        year: '',
        month: '',
        day: '',
        hour: '',
        minute: '',
      }
    }

    return {
      year: String(nowParts.year),
      month: String(nowParts.month).padStart(2, '0'),
      day: String(nowParts.day).padStart(2, '0'),
      hour: String(nowParts.hour).padStart(2, '0'),
      minute: String(nowParts.minute).padStart(2, '0'),
    }
  }

  const scheduledNowPlaceholders = computed(() => {
    void dependencies.scheduledTimeRefreshTrigger.value
    void dependencies.alertMode.value
    return alertGetScheduledNowParts()
  })

  const scheduledTimeZoneLabel = computed(() =>
    getAppTimeZoneOffsetLabel(dependencies.alertGetScheduledDate() || new Date()),
  )

  const getAlertScheduledDateTimeParts = () => ({
    year: dependencies.scheduledYear.value,
    month: dependencies.scheduledMonth.value,
    day: dependencies.scheduledDay.value,
    hour: dependencies.scheduledHour.value,
    minute: dependencies.scheduledMinute.value,
  })

  const alertGetScheduledHourText = () =>
    formatAlertScheduledPartPadded(dependencies.scheduledHour.value)

  const alertGetScheduledMinuteText = () =>
    formatAlertScheduledPartPadded(dependencies.scheduledMinute.value)

  const alertGetScheduledMinuteCompactText = () =>
    formatAlertScheduledPartCompact(dependencies.scheduledMinute.value)

  const alertGetScheduledDayCompactText = () =>
    formatAlertScheduledPartCompact(dependencies.scheduledDay.value)

  const alertGetScheduledMonthCompactText = () =>
    formatAlertScheduledPartCompact(dependencies.scheduledMonth.value)

  const alertScheduledMonthDayCanExist = () => {
    return alertScheduledMonthDayCanExistValue({
      month: dependencies.scheduledMonth.value,
      day: dependencies.scheduledDay.value,
    })
  }

  const alertScheduledTimeValid = computed(() => {
    if (dependencies.alertMode.value !== 'SCHEDULED_TIME') return true
    if (dependencies.alertScheduledTimeInputMode.value === ALERT_SCHEDULED_TIME_MODES.DAILY_TIME)
      return true
    if (dependencies.alertScheduledTimeInputMode.value === ALERT_SCHEDULED_TIME_MODES.HOURLY_MINUTE)
      return true
    if (
      dependencies.alertScheduledTimeInputMode.value === ALERT_SCHEDULED_TIME_MODES.MONTHLY_DAY_TIME
    )
      return true
    if (
      dependencies.alertScheduledTimeInputMode.value === ALERT_SCHEDULED_TIME_MODES.YEARLY_DATE_TIME
    ) {
      return alertScheduledMonthDayCanExist()
    }
    if (dependencies.alertScheduledTimeInputMode.value !== ALERT_SCHEDULED_TIME_MODES.ONCE)
      return false
    void dependencies.scheduledTimeRefreshTrigger.value
    return isMeaningfulDateTimeInputParts(getAlertScheduledDateTimeParts(), {
      nowParts: alertGetScheduledNowParts(),
    })
  })

  const alertHandleScheduledPartInput = {
    year: buildDateTimeInputHandler(
      'year',
      dependencies.scheduledYear,
      alertGetScheduledNowParts,
      getAlertScheduledDateTimeParts,
    ),
    month: buildDateTimeInputHandler(
      'month',
      dependencies.scheduledMonth,
      alertGetScheduledNowParts,
      getAlertScheduledDateTimeParts,
    ),
    day: buildDateTimeInputHandler(
      'day',
      dependencies.scheduledDay,
      alertGetScheduledNowParts,
      getAlertScheduledDateTimeParts,
    ),
    hour: buildDateTimeInputHandler(
      'hour',
      dependencies.scheduledHour,
      alertGetScheduledNowParts,
      getAlertScheduledDateTimeParts,
    ),
    minute: buildDateTimeInputHandler(
      'minute',
      dependencies.scheduledMinute,
      alertGetScheduledNowParts,
      getAlertScheduledDateTimeParts,
    ),
  }

  const alertFillScheduledByTab = (fieldKey) => {
    if (dependencies.alertMode.value !== 'SCHEDULED_TIME') return
    const order = ['year', 'month', 'day', 'hour', 'minute']
    const fieldIndex = order.indexOf(fieldKey)
    if (fieldIndex < 0) return

    const nowParts = alertGetScheduledNowParts()
    const fieldMap = {
      year: { model: dependencies.scheduledYear, lockKey: 'scheduledYear' },
      month: { model: dependencies.scheduledMonth, lockKey: 'scheduledMonth' },
      day: { model: dependencies.scheduledDay, lockKey: 'scheduledDay' },
      hour: { model: dependencies.scheduledHour, lockKey: 'scheduledHour' },
      minute: { model: dependencies.scheduledMinute, lockKey: 'scheduledMinute' },
    }

    for (let i = 0; i <= fieldIndex; i++) {
      const key = order[i]
      const target = fieldMap[key]
      if (!target || dependencies.isLocked(target.lockKey)) continue
      const normalized = formatDateTimeInputPart(key, nowParts[key])
      target.model.value = normalized
    }
  }
  return {
    alertGetScheduledNowParts,
    scheduledNowPlaceholders,
    scheduledTimeZoneLabel,
    getAlertScheduledDateTimeParts,
    alertGetScheduledHourText,
    alertGetScheduledMinuteText,
    alertGetScheduledMinuteCompactText,
    alertGetScheduledDayCompactText,
    alertGetScheduledMonthCompactText,
    alertScheduledMonthDayCanExist,
    alertScheduledTimeValid,
    alertHandleScheduledPartInput,
    alertFillScheduledByTab,
  }
}
