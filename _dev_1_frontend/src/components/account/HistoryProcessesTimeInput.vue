<script setup>
import { computed, ref, watchEffect } from 'vue'
import AlertScheduledTarget from '@/components/strategies/alert/objects/scheduledTime/AlertScheduledTarget.vue'
import { buildDateTimeInputHandler, DATE_TIME_PART_KEYS, formatDateTimeInputPart, isMeaningfulDateTimeInputParts, parseDateTimeInputParts } from '@/utils/dateTimePartsInput'
import { convertAppTimeZoneLocalToUtcDate, getDateTimePartsInAppTimeZone } from '@/utils/appDateTime'

const value = defineModel({ type: String, default: '' })
const fields = Object.fromEntries(DATE_TIME_PART_KEYS.map((key) => [key, ref('')]))
const getParts = () => Object.fromEntries(DATE_TIME_PART_KEYS.map((key) => [key, fields[key].value]))
const getNowParts = () => getDateTimePartsInAppTimeZone(new Date())
// 历史范围允许输入往年；其余格式化、日期校验及键盘操作沿用具体时间控件。
const getValidationParts = () => ({ ...getNowParts(), year: '' })
const handlers = Object.fromEntries(DATE_TIME_PART_KEYS.map((key) => [
  key, buildDateTimeInputHandler(key, fields[key], getValidationParts, getParts),
]))
const fillByTab = (fieldKey) => {
  const index = DATE_TIME_PART_KEYS.indexOf(fieldKey)
  const now = getNowParts()
  for (let i = 0; i <= index; i++) {
    const key = DATE_TIME_PART_KEYS[i]
    fields[key].value = formatDateTimeInputPart(key, now[key])
  }
}
const inputProps = computed(() => ({
  scheduledYear: fields.year.value,
  scheduledMonth: fields.month.value,
  scheduledDay: fields.day.value,
  scheduledHour: fields.hour.value,
  scheduledMinute: fields.minute.value,
  scheduledNowPlaceholders: Object.fromEntries(DATE_TIME_PART_KEYS.map((key) => [key, formatDateTimeInputPart(key, getNowParts()[key])])),
  alertHandleScheduledPartInput: handlers,
  alertFillScheduledByTab: fillByTab,
  alertFocusInputAtEnd: (event) => {
    const target = event.currentTarget.querySelector('input')
    if (!target) return
    target.focus()
    setTimeout(() => target.select(), 0)
  },
  isLocked: () => false,
  lockClass: () => '',
}))
watchEffect(() => {
  const parts = getParts()
  const parsed = parseDateTimeInputParts(parts)
  if (parts.year.length !== 4 || !parsed || !isMeaningfulDateTimeInputParts(parts)) {
    value.value = ''
    return
  }
  const date = convertAppTimeZoneLocalToUtcDate(parsed)
  const displayed = date ? getDateTimePartsInAppTimeZone(date) : null
  value.value = displayed && DATE_TIME_PART_KEYS.every((key) => displayed[key] === parsed[key])
    ? date.toISOString() : ''
})
</script>

<template>
  <div class="history-time-input"><AlertScheduledTarget v-bind="inputProps" /></div>
</template>

<style scoped>
.history-time-input :deep(.scheduled-time-container) { gap: 4px; width: 100%; }
.history-time-input :deep(.scheduled-sub) { min-width: 0; }
.history-time-input :deep(.input-wrapper) { height: 28px; min-height: 28px; padding: 0 3px; border-radius: 4px; }
.history-time-input :deep(input) { min-width: 0; width: 100%; font-size: 12px; }
.history-time-input :deep(label) { font-size: 10px; margin-bottom: 2px; }
</style>
