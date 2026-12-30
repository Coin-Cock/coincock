<script setup>
import { computed, onScopeDispose, ref, watchEffect } from 'vue'
import AlertScheduledTarget from '@/components/strategies/alert/objects/scheduledTime/AlertScheduledTarget.vue'
import { buildDateTimeInputHandler, DATE_TIME_PART_KEYS, formatDateTimeInputPart, isMeaningfulDateTimeInputParts, parseDateTimeInputParts } from '@/utils/dateTimePartsInput'
import { convertAppTimeZoneLocalToUtcDate, getDateTimePartsInAppTimeZone } from '@/utils/appDateTime'

const value = defineModel({ type: String, default: '' })
const props = defineProps({ fullSize: Boolean, hideMonthLabel: Boolean })
const emit = defineEmits(['invalid'])
const initial = value.value ? getDateTimePartsInAppTimeZone(value.value) : null
const fields = Object.fromEntries(DATE_TIME_PART_KEYS.map((key) => [
  key, ref(initial ? formatDateTimeInputPart(key, initial[key]) : ''),
]))
const getParts = () => Object.fromEntries(DATE_TIME_PART_KEYS.map((key) => [key, fields[key].value]))
const getNowParts = () => getDateTimePartsInAppTimeZone(new Date())
const now = ref(getNowParts())
if (props.fullSize) {
  const clock = setInterval(() => { now.value = getNowParts() }, 1000)
  onScopeDispose(() => clearInterval(clock))
}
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
  scheduledNowPlaceholders: Object.fromEntries(DATE_TIME_PART_KEYS.map((key) => [
    key, formatDateTimeInputPart(key, (props.fullSize ? now.value : getNowParts())[key]),
  ])),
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
    emit('invalid', Object.values(parts).some(Boolean))
    return
  }
  const date = convertAppTimeZoneLocalToUtcDate(parsed)
  const displayed = date ? getDateTimePartsInAppTimeZone(date) : null
  const valid = displayed && DATE_TIME_PART_KEYS.every((key) => displayed[key] === parsed[key])
  value.value = valid ? date.toISOString() : ''
  emit('invalid', !valid)
})
</script>

<template>
  <div :class="{ 'history-time-input': !fullSize }">
    <AlertScheduledTarget v-bind="inputProps" :hide-month-label="hideMonthLabel">
      <template v-if="$slots['year-label']" #year-label><slot name="year-label" /></template>
    </AlertScheduledTarget>
  </div>
</template>

<style scoped>
.history-time-input :deep(.scheduled-time-container) { gap: 4px; width: 100%; }
.history-time-input :deep(.scheduled-sub) { min-width: 0; }
.history-time-input :deep(.input-wrapper) { height: 28px; min-height: 28px; padding: 0 3px; border-radius: 4px; }
.history-time-input :deep(input) { min-width: 0; width: 100%; font-size: 12px; }
.history-time-input :deep(label) { font-size: 10px; margin-bottom: 2px; }
</style>
