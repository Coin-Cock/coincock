<script setup>
import { computed, ref } from 'vue'
import BasePlanSettings from '@/components/plans/base/Base_PlanSettings.vue'
import HistoryProcessesTimeInput from './HistoryProcessesTimeInput.vue'
import { getAppTimeZone } from '@/utils/appDateTime'

const props = defineProps({ range: { type: Object, required: true } })
const emit = defineEmits(['save', 'close'])
const start = ref(props.range.start)
const end = ref(props.range.end)
const invalidStart = ref(false)
const invalidEnd = ref(false)
const error = computed(() => {
  if (invalidStart.value || invalidEnd.value) return 'ui.app.text.profit_loss_stats_range_incomplete'
  if (start.value && end.value && Date.parse(start.value) >= Date.parse(end.value)) {
    return 'ui.app.text.profit_loss_stats_range_order'
  }
  return ''
})

const advancePart = (event) => {
  const input = event.target
  if (!input.dataset.dateTimePart || event.isComposing) return
  event.preventDefault()
  const fields = [...event.currentTarget.querySelectorAll('[data-date-time-part]')]
  const next = fields[fields.indexOf(input) + 1]
  next?.focus()
  next?.select()
}
</script>

<template>
  <BasePlanSettings
    class="ledger-range-dialog"
    :dim-background="false"
    :title="$t('ui.app.text.profit_loss_stats_range_select')"
    role="dialog"
    @keydown.esc="emit('close')"
  >
    <template #actions>
      <div class="range-actions" @mousedown.stop>
        <button type="button" class="modal-action-btn cancel" @click="emit('close')">
          {{ $t('plan.base_plan_settings.text.cancel') }}
        </button>
        <button type="button" class="modal-action-btn save" :disabled="!!error" @click="emit('save', { start, end })">
          {{ $t('plan.base_plan_settings.text.save_changes') }}
        </button>
      </div>
    </template>
    <div class="range-fields" @keydown.enter.stop="advancePart">
      <span>{{ $t('ui.app.text.history_processes_delete_time_start') }}</span>
      <HistoryProcessesTimeInput v-model="start" @invalid="invalidStart = $event" />
      <span>{{ $t('ui.app.text.history_processes_delete_time_end') }}</span>
      <HistoryProcessesTimeInput v-model="end" @invalid="invalidEnd = $event" />
    </div>
    <div class="range-note">
      {{ $t('ui.app.text.history_processes_delete_time_zone', { p0: getAppTimeZone() }) }}
      <div>{{ $t('ui.app.text.profit_loss_stats_range_hint') }}</div>
      <div v-if="error" class="range-error" role="alert">{{ $t(error) }}</div>
    </div>
  </BasePlanSettings>
</template>

<style scoped>
.ledger-range-dialog { pointer-events: none; }
.ledger-range-dialog :deep(.modal-content) {
  pointer-events: auto;
  max-width: calc(100vw - 24px);
  max-height: 95dvh;
  overflow-y: auto;
}
.range-actions { display: flex; gap: 8px; }
.range-fields {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 12px;
  align-items: end;
  font-size: 12px;
  color: var(--text-primary);
}
.range-fields > span { line-height: 28px; }
.range-note { margin: 6px 0; color: var(--text-secondary); font-size: 12px; line-height: 1.6; }
.range-error { color: var(--accent-red); }
</style>
