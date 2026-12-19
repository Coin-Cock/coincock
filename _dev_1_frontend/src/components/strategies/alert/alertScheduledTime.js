const scheduledPartFilled = (value) => String(value ?? '').trim() !== ''

export const resolveAlertScheduledTimeInputMode = (
  { year, month, day, hour, minute },
  scheduledTimeModes,
) => {
  const hasYear = scheduledPartFilled(year)
  const hasMonth = scheduledPartFilled(month)
  const hasDay = scheduledPartFilled(day)
  const hasHour = scheduledPartFilled(hour)
  const hasMinute = scheduledPartFilled(minute)
  const hasAnyDatePart = hasYear || hasMonth || hasDay
  const hasFullDate = hasYear && hasMonth && hasDay

  if (hasFullDate && hasHour && hasMinute) return scheduledTimeModes.ONCE
  if (!hasYear && !hasMonth && hasDay && hasHour && hasMinute) {
    return scheduledTimeModes.MONTHLY_DAY_TIME
  }
  if (!hasYear && hasMonth && hasDay && hasHour && hasMinute) {
    return scheduledTimeModes.YEARLY_DATE_TIME
  }
  if (!hasAnyDatePart && hasHour && hasMinute) return scheduledTimeModes.DAILY_TIME
  if (!hasAnyDatePart && !hasHour && hasMinute) return scheduledTimeModes.HOURLY_MINUTE
  return scheduledTimeModes.INVALID
}

export const isAlertScheduledTimeComplete = (inputMode, scheduledTimeModes) =>
  inputMode !== scheduledTimeModes.INVALID

export const alertScheduledTimeAllowsRepeatedMode = (inputMode, scheduledTimeModes) =>
  [
    scheduledTimeModes.DAILY_TIME,
    scheduledTimeModes.HOURLY_MINUTE,
    scheduledTimeModes.MONTHLY_DAY_TIME,
    scheduledTimeModes.YEARLY_DATE_TIME,
  ].includes(inputMode)

export const alertTimerHasAnyUnitValue = ({ hours, minutes, seconds }) => {
  const h = parseInt(hours || 0, 10) || 0
  const m = parseInt(minutes || 0, 10) || 0
  const s = parseInt(seconds || 0, 10) || 0
  return h + m + s > 0
}

export const parseAlertScheduledPartInRange = (value, minValue, maxValue) => {
  const parsed = Number.parseInt(value, 10)
  if (!Number.isInteger(parsed)) return null
  if (parsed < minValue || parsed > maxValue) return null
  return parsed
}

export const alertScheduledMonthDayCanExistValue = ({ month: rawMonth, day: rawDay }) => {
  const month = parseAlertScheduledPartInRange(rawMonth, 1, 12)
  const day = parseAlertScheduledPartInRange(rawDay, 1, 31)
  if (!month || !day) return false
  const commonYearDays = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
  if (day <= commonYearDays[month - 1]) return true
  return month === 2 && day === 29
}

export const formatAlertScheduledPartPadded = (value) =>
  String(Number.parseInt(value, 10)).padStart(2, '0')

export const formatAlertScheduledPartCompact = (value) => String(Number.parseInt(value, 10))
