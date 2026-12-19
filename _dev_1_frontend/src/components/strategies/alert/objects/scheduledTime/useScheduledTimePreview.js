import { tGlobal } from '@/i18n'
import { onUnmounted, computed, onMounted } from 'vue'
import { convertAppTimeZoneLocalToUtcDate } from '@/utils/appDateTime'
import { isMeaningfulDateTimeInputParts, parseDateTimeInputParts } from '@/utils/dateTimePartsInput'
import { ALERT_SCHEDULED_TIME_MODES } from '@/components/strategies/alert/alertOptions'

export function useScheduledTimeClock(dependencies) {
  onMounted(() => {
    dependencies.scheduledTimeRefreshTimer = setInterval(() => {
      if (
        dependencies.alertMode.value === 'SCHEDULED_TIME' ||
        dependencies.alertMode.value === 'TIMER'
      ) {
        dependencies.scheduledTimeRefreshTrigger.value++
      }
    }, 1000)
  })

  onUnmounted(() => {
    if (dependencies.scheduledTimeRefreshTimer) {
      clearInterval(dependencies.scheduledTimeRefreshTimer)
    }
  })
}

export function useScheduledTimePreview(dependencies) {
  const alertGetScheduledDate = () => {
    if (dependencies.alertScheduledTimeInputMode.value !== ALERT_SCHEDULED_TIME_MODES.ONCE)
      return null
    const scheduledParts = dependencies.getAlertScheduledDateTimeParts()
    const parsedParts = parseDateTimeInputParts(scheduledParts, {
      nowParts: dependencies.alertGetScheduledNowParts(),
    })
    if (!parsedParts) return null
    if (
      !isMeaningfulDateTimeInputParts(scheduledParts, {
        nowParts: dependencies.alertGetScheduledNowParts(),
      })
    )
      return null

    return convertAppTimeZoneLocalToUtcDate({
      ...parsedParts,
      second: 0,
    })
  }

  //  检查输入的时间是否已过期
  const isScheduledTimeExpired = computed(() => {
    if (dependencies.alertScheduledTimeInputMode.value !== ALERT_SCHEDULED_TIME_MODES.ONCE)
      return false
    // 触发刷新

    const _ = dependencies.scheduledTimeRefreshTrigger.value

    const targetDate = alertGetScheduledDate()
    if (!targetDate) return false

    const now = new Date()
    return targetDate <= now
  })

  //  具体时间预览 computed - 显示剩余时间
  const scheduledTimePreview = computed(() => {
    // 触发刷新

    const _ = dependencies.scheduledTimeRefreshTrigger.value

    if (dependencies.alertScheduledTimeInputMode.value === ALERT_SCHEDULED_TIME_MODES.DAILY_TIME) {
      return tGlobal('strategy.strategy_alert.text.scheduled_time_daily_preview', {
        p0: dependencies.alertGetScheduledHourText(),
        p1: dependencies.alertGetScheduledMinuteText(),
      })
    }

    if (
      dependencies.alertScheduledTimeInputMode.value === ALERT_SCHEDULED_TIME_MODES.HOURLY_MINUTE
    ) {
      return tGlobal('strategy.strategy_alert.text.scheduled_time_hourly_preview', {
        p0: dependencies.alertGetScheduledMinuteCompactText(),
      })
    }

    if (
      dependencies.alertScheduledTimeInputMode.value === ALERT_SCHEDULED_TIME_MODES.MONTHLY_DAY_TIME
    ) {
      return tGlobal('strategy.strategy_alert.text.scheduled_time_monthly_preview', {
        p0: dependencies.alertGetScheduledDayCompactText(),
        p1: dependencies.alertGetScheduledHourText(),
        p2: dependencies.alertGetScheduledMinuteText(),
      })
    }

    if (
      dependencies.alertScheduledTimeInputMode.value === ALERT_SCHEDULED_TIME_MODES.YEARLY_DATE_TIME
    ) {
      if (!dependencies.alertScheduledTimeValid.value) return '--'
      return tGlobal('strategy.strategy_alert.text.scheduled_time_yearly_preview', {
        p0: dependencies.alertGetScheduledMonthCompactText(),
        p1: dependencies.alertGetScheduledDayCompactText(),
        p2: dependencies.alertGetScheduledHourText(),
        p3: dependencies.alertGetScheduledMinuteText(),
      })
    }

    const targetDate = alertGetScheduledDate()
    if (!targetDate) return '--'

    const now = new Date()
    const diffMs = targetDate - now

    // 检查是否过期
    if (diffMs <= 0) {
      return tGlobal('strategy.strategy_alert.text.time_entered_expired')
    }

    // 计算剩余时间
    const diffSeconds = Math.floor(diffMs / 1000)
    const days = Math.floor(diffSeconds / 86400)
    const hours = Math.floor((diffSeconds % 86400) / 3600)
    const minutes = Math.floor((diffSeconds % 3600) / 60)

    // 格式化输出
    let result = tGlobal('strategy.strategy_alert.text.result')
    if (days > 0) result += tGlobal('strategy.strategy_alert.text.param0_day', { p0: days })
    if (hours > 0 || days > 0)
      result += tGlobal('strategy.strategy_alert.text.when_param0', { p0: hours })
    result += tGlobal('strategy.strategy_alert.text.param0_points', { p0: minutes })

    return result
  })
  return { alertGetScheduledDate, isScheduledTimeExpired, scheduledTimePreview }
}
