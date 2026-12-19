<script setup>
import { computed, onActivated, onDeactivated, onMounted, onUnmounted, ref } from 'vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import BasePlanSettings, { SettingsSaveFooter } from '@/components/plans/base/Base_PlanSettings.vue'
import AlertScheduledTarget from '../objects/scheduledTime/AlertScheduledTarget.vue'
import { useScheduledTimeInput } from '../objects/scheduledTime/useScheduledTimeInput'
import { ALERT_SCHEDULED_TIME_MODES } from '../alertOptions'
import { convertAppTimeZoneLocalToUtcDate, getDateTimePartsInAppTimeZone } from '@/utils/appDateTime'

const props = defineProps({
  options: { type: Array, required: true },
  storageKey: { type: String, default: '' },
  disabled: { type: Boolean, default: false },
})
const expiry = defineModel({ type: String })
const expiryTimeISO = defineModel('expiryTimeISO', { type: String })
const editing = ref(false)
const isActive = ref(true)
onActivated(() => { isActive.value = true })
onDeactivated(() => { isActive.value = false })
const refresh = ref(0)
const fields = Object.fromEntries(['year', 'month', 'day', 'hour', 'minute'].map(key => [key, ref('')]))
const getParts = () => Object.fromEntries(Object.entries(fields).map(([key, value]) => [key, value.value]))
const getDate = () => {
  if (Object.values(getParts()).some(value => !value)) return null
  return convertAppTimeZoneLocalToUtcDate(getParts())
}
const input = useScheduledTimeInput({
  alertMode: ref('SCHEDULED_TIME'),
  alertScheduledTimeInputMode: ref(ALERT_SCHEDULED_TIME_MODES.ONCE),
  scheduledTimeRefreshTrigger: refresh,
  scheduledYear: fields.year,
  scheduledMonth: fields.month,
  scheduledDay: fields.day,
  scheduledHour: fields.hour,
  scheduledMinute: fields.minute,
  alertGetScheduledDate: getDate,
  isLocked: () => false,
})
const inputProps = computed(() => ({
  scheduledYear: fields.year.value,
  scheduledMonth: fields.month.value,
  scheduledDay: fields.day.value,
  scheduledHour: fields.hour.value,
  scheduledMinute: fields.minute.value,
  scheduledNowPlaceholders: input.scheduledNowPlaceholders.value,
  alertHandleScheduledPartInput: input.alertHandleScheduledPartInput,
  alertFillScheduledByTab: input.alertFillScheduledByTab,
  alertFocusInputAtEnd: (event) => {
    const target = event.currentTarget.querySelector('input')
    if (!target) return
    target.focus()
    setTimeout(() => target.select(), 0)
  },
  isLocked: () => false,
  lockClass: () => '',
}))
const canSave = computed(() => {
  void refresh.value
  const date = getDate()
  return input.alertScheduledTimeValid.value && date !== null && date.getTime() > Date.now()
})
const isExpiryExpired = computed(() => {
  void refresh.value
  const deadline = Date.parse(expiryTimeISO.value)
  return Number.isFinite(deadline) && deadline <= Date.now()
})
const options = computed(() => props.options.map(option => {
  if (option.value !== 'CUSTOM' || !expiryTimeISO.value) return option
  const date = getDateTimePartsInAppTimeZone(expiryTimeISO.value)
  if (!date) return option
  return {
    ...option,
    className: isExpiryExpired.value ? 'alert-expiry-expired' : '',
    label: `${date.year}-${String(date.month).padStart(2, '0')}-${String(date.day).padStart(2, '0')}`,
    iconHtml: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>',
    ...(isExpiryExpired.value ? {
      iconHtml: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10.3 3.9 1.8 18.1A2 2 0 0 0 3.5 21h17a2 2 0 0 0 1.7-2.9L13.7 3.9a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4m0 4h.01"/></svg>',
    } : {}),
  }
}))
// select 事件在值相同时仍触发，每次选择自定义都打开配置。
const select = (value) => {
  expiry.value = value
  if (value !== 'CUSTOM') return
  const saved = expiryTimeISO.value ? getDateTimePartsInAppTimeZone(expiryTimeISO.value) : null
  for (const [key, field] of Object.entries(fields)) field.value = saved ? String(saved[key]) : ''
  refresh.value++
  editing.value = true
}
const save = () => {
  if (!canSave.value) return
  expiryTimeISO.value = getDate().toISOString()
  editing.value = false
}
let timer
onMounted(() => { timer = setInterval(() => refresh.value++, 1000) })
onUnmounted(() => clearInterval(timer))
</script>

<template>
  <CustomSelect :model-value="expiry" :options="options" :storage-key="storageKey" :disabled="disabled"
    @select="select" @update:model-value="value => { if (value !== 'CUSTOM') expiry = value }" />
  <Teleport to="body">
    <BasePlanSettings v-if="editing" v-show="isActive" @close="editing = false">
      <template #title>
        <h3>{{ $t('strategy.strategy_alert.label.custom_expiry_title') }} <span class="expiry-time-zone">{{ input.scheduledTimeZoneLabel.value }}</span></h3>
      </template>
      <AlertScheduledTarget v-bind="inputProps" />
      <SettingsSaveFooter :disabled="!canSave" @save="save" />
    </BasePlanSettings>
  </Teleport>
</template>

<style scoped>
.expiry-time-zone {
  color: var(--text-secondary);
}
:deep(.alert-expiry-expired .trigger-content),
:deep(.alert-expiry-expired .item-main) {
  color: var(--accent-red-base);
}
:deep(.trigger-content), :deep(.item-main) {
  gap: 3.5px;
}
:deep(.custom-select-icon), :deep(.custom-select-icon svg) {
  width: 14px;
  height: 14px;
  flex-basis: 14px;
}
:deep(.dropdown-item .custom-select-icon) {
  box-sizing: content-box;
  padding: 6px;
  margin: -6px -3px -6px -6px;
}
</style>
