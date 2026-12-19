<script setup>
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import HistoryProcessesTimeInput from './HistoryProcessesTimeInput.vue'
import { getAppTimeZone } from '@/utils/appDateTime'

const props = defineProps({
  options: { type: Object, required: true },
  optionLabel: { type: Function, required: true },
})
const criteria = defineModel({ type: Object, default: null })
const { t } = useI18n()
const dimension = ref('terminal_status')
const selected = ref([])
const start = ref('')
const end = ref('')
const open = ref(false)
const dimensionOptions = computed(() => ['terminal_status', 'category', 'direction', 'task_type', 'account', 'time'].map((value) => ({
  value, label: t(`ui.app.text.history_processes_delete_dimension_${value}`),
})))
const options = computed(() => props.options[dimension.value] || [])
const allSelected = computed(() => options.value.length > 0 && selected.value.length === options.value.length)
const toggleAll = () => { selected.value = allSelected.value ? [] : options.value.map((item) => item.value) }
watch(dimension, () => { selected.value = []; open.value = false })
watch([dimension, selected, start, end], () => {
  if (dimension.value === 'time') {
    criteria.value = start.value && end.value && Date.parse(start.value) <= Date.parse(end.value)
      ? { dimension: 'time', start_time: start.value, end_time: new Date(Date.parse(end.value) + 59999).toISOString() }
      : null
  } else {
    criteria.value = selected.value.length ? { dimension: dimension.value, values: [...selected.value] } : null
  }
}, { immediate: true, deep: true })
</script>

<template>
  <div class="history-delete-filter" :class="{ 'is-time': dimension === 'time' }">
    <div class="history-delete-field">
      <label>{{ $t('ui.app.text.history_processes_delete_dimension_label') }}</label>
      <CustomSelect v-model="dimension" :options="dimensionOptions" />
    </div>
    <template v-if="dimension === 'time'">
      <div class="history-delete-time-zone">{{ $t('ui.app.text.history_processes_delete_time_zone', { p0: getAppTimeZone() }) }}</div>
      <div class="history-delete-time-field">
        <label>{{ $t('ui.app.text.history_processes_delete_time_start') }}</label>
        <HistoryProcessesTimeInput v-model="start" />
      </div>
      <div class="history-delete-time-field">
        <label>{{ $t('ui.app.text.history_processes_delete_time_end') }}</label>
        <HistoryProcessesTimeInput v-model="end" />
      </div>
      <span class="history-delete-hint">{{ $t('ui.app.text.history_processes_delete_time_hint') }}</span>
    </template>
    <div v-else class="history-delete-field">
      <label>{{ $t('ui.app.text.history_processes_delete_values_label') }}</label>
      <button type="button" class="history-delete-picker" :aria-expanded="open" @click="open = !open">
        <span class="history-delete-picker-text">{{ selected.length ? $t('ui.app.text.history_processes_delete_selected_count', { p0: selected.length }) : $t('ui.app.text.history_processes_delete_select_values') }}</span>
        <svg class="history-delete-picker-arrow" :class="{ 'is-open': open }" viewBox="0 0 1024 1024" width="10" height="10" aria-hidden="true">
          <path d="M831.68 340.688l-296 296a31.968 31.968 0 0 1-45.248 0l-296-296a32 32 0 0 1 45.248-45.248L513.04 564.752l273.408-273.408a32 32 0 0 1 45.248 45.248z" fill="currentColor" />
        </svg>
      </button>
      <div v-if="open" class="history-delete-options simple-scrollbar">
        <label v-option-title v-if="options.length" class="history-delete-option">
          <input type="checkbox" :checked="allSelected" @change="toggleAll" />
          {{ $t('ui.app.text.history_processes_delete_select_all') }}
        </label>
        <label v-option-title v-for="item in options" :key="item.value" class="history-delete-option">
          <input v-model="selected" type="checkbox" :value="item.value" />
          <span>{{ optionLabel(dimension, item) }}</span>
        </label>
        <span v-if="!options.length" class="history-delete-hint">{{ $t('ui.app.text.history_processes_delete_no_options') }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.history-delete-filter { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: start; gap: 8px 10px; }
.history-delete-field { display: flex; flex-direction: column; gap: 5px; min-width: 0; }
.history-delete-field > label, .history-delete-time-field > label { font-size: 12px; color: var(--text-secondary); }
.history-delete-filter.is-time > .history-delete-field { grid-column: 1 / -1; }
.history-delete-time-field { grid-column: 1 / -1; display: grid; grid-template-columns: 108px minmax(0, 1fr); align-items: center; gap: 10px; }
.history-delete-filter :deep(.custom-dropdown-container) { height: auto; min-height: 30px; }
.history-delete-filter :deep(.custom-select-trigger) { height: 30px; padding: 0 8px; font-size: 12px; }
.history-delete-filter :deep(.custom-dropdown-list) { position: static; }
.history-delete-picker { display: flex; align-items: center; justify-content: space-between; height: 30px; text-align: left; cursor: pointer; padding: 0 8px; font-size: 12px; }
.history-delete-picker-text { min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.history-delete-picker-arrow { color: var(--text-secondary); flex-shrink: 0; margin-left: 8px; transition: transform 0.2s; }
.history-delete-picker-arrow.is-open { transform: rotate(180deg); }
.history-delete-picker:hover { border-color: var(--text-tertiary); }
.history-delete-picker[aria-expanded='true'] { border-color: var(--accent-gold); }
.history-delete-picker, .history-delete-options {
  border: 1px solid var(--border-color); border-radius: 4px; background: var(--bg-input); color: var(--text-primary);
}
.history-delete-options { max-height: 260px; overflow-y: auto; padding: 3px; }
.history-delete-option { display: flex; align-items: center; gap: 6px; padding: 4px 6px; font-size: 12px; cursor: pointer; overflow-wrap: anywhere; }
.history-delete-option input { width: 13px; height: 13px; margin: 0; flex-shrink: 0; accent-color: var(--accent-gold); }
.history-delete-option:hover { background: var(--bg-segment); }
.history-delete-hint, .history-delete-time-zone { grid-column: 1 / -1; font-size: 11px; line-height: 1.5; color: var(--text-secondary); }
@media (max-width: 520px) {
  .history-delete-filter { gap: 6px; }
  .history-delete-time-field { grid-template-columns: minmax(0, 1fr); gap: 4px; }
}
</style>
