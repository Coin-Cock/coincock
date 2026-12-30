<script setup>
import { computed, ref, watchEffect } from 'vue'
import AlertScheduledTarget from '@/components/strategies/alert/objects/scheduledTime/AlertScheduledTarget.vue'
import { tGlobal } from '@/i18n'
import {
  DATE_TIME_PART_KEYS, formatDateTimeInputPart, normalizeDateTimeInputPart,
  isMeaningfulDateTimeInputParts, parseDateTimeInputParts,
} from '@/utils/dateTimePartsInput'
import { convertAppTimeZoneLocalToUtcDate, getDateTimePartsInAppTimeZone } from '@/utils/appDateTime'

defineProps({ disabled: Boolean })
const value = defineModel({ type: String })
const fields = Object.fromEntries(DATE_TIME_PART_KEYS.map(key => [key, ref('')]))
const parts = () => Object.fromEntries(DATE_TIME_PART_KEYS.map(key => [key, fields[key].value]))
const handlers = Object.fromEntries(DATE_TIME_PART_KEYS.map(key => [
  key, event => {
    const raw = event.target.value
    const limit = key === 'year' ? 4 : 2
    const digits = raw.replace(/^0+(?=\d)/, '')
    const normalized = /^\d+$/.test(raw) && digits.length <= limit
      ? normalizeDateTimeInputPart(key, raw)
      : ''
    fields[key].value = normalized || raw
    event.target.value = fields[key].value
  },
]))
const fillByTab = (field) => {
  const now = getDateTimePartsInAppTimeZone()
  for (const key of DATE_TIME_PART_KEYS) {
    fields[key].value = formatDateTimeInputPart(key, now[key])
    if (key === field) break
  }
}
const placeholders = computed(() => Object.fromEntries(DATE_TIME_PART_KEYS.map(key => [
  key, tGlobal('ui.app.text.twitter_past_' + key),
])))
const invalidClass = (name) => {
  const field = name.slice('scheduled'.length).toLowerCase()
  const current = parts()
  if (!Object.values(current).some(Boolean)) return ''
  if (!isValidPart(field, current[field])) return 'is-invalid'
  return Object.values(current).every(Boolean) && value.value === null ? 'is-invalid' : ''
}
const isValidPart = (key, text) => Boolean(text) &&
  text.length === (key === 'year' ? 4 : 2) &&
  normalizeDateTimeInputPart(key, text) === text
const selectPart = (event) => event.currentTarget.querySelector('input')?.select()

watchEffect(() => {
  const current = parts()
  if (!Object.values(current).some(Boolean)) {
    value.value = ''
    return
  }
  const parsed = parseDateTimeInputParts(current)
  const valid = DATE_TIME_PART_KEYS.every(key => isValidPart(key, current[key])) &&
    parsed && isMeaningfulDateTimeInputParts(current)
  const date = valid && convertAppTimeZoneLocalToUtcDate(parsed)
  value.value = date ? date.toISOString() : null
})
</script>

<template>
  <div class="twitter-past-time">
    <AlertScheduledTarget
      :scheduled-year="fields.year.value"
      :scheduled-month="fields.month.value"
      :scheduled-day="fields.day.value"
      :scheduled-hour="fields.hour.value"
      :scheduled-minute="fields.minute.value"
      :scheduled-now-placeholders="placeholders"
      :alert-handle-scheduled-part-input="handlers"
      :alert-fill-scheduled-by-tab="fillByTab"
      :alert-focus-input-at-end="selectPart"
      :is-locked="() => disabled"
      :lock-class="invalidClass"
    />
  </div>
</template>

<style scoped>
.twitter-past-time {
  width: 208px;
  max-width: 100%;
}
.twitter-past-time :deep(.scheduled-time-container) {
  display: grid;
  gap: 4px;
  width: 100%;
  margin: 0;
}
.twitter-past-time :deep(.scheduled-sub) { min-width: 0; }
.twitter-past-time :deep(label) { display: none; }
.twitter-past-time :deep(.input-wrapper) {
  height: 24px;
  min-height: 24px;
  padding: 0 2px;
  border-radius: 5px;
}
.twitter-past-time :deep(input) {
  min-width: 0;
  width: 100%;
  padding: 0;
  font-size: 12px;
  text-align: center;
}
.twitter-past-time :deep(.input-wrapper.is-invalid) {
  border-color: var(--accent-red-base);
  box-shadow: 0 0 5px var(--accent-red-base);
}
</style>
