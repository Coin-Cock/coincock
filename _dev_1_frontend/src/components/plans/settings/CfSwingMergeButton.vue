<script setup>
import { computed, onActivated, onDeactivated, onBeforeUnmount, ref, watch } from 'vue'
import { tGlobal } from '@/i18n'
import api from '@/services/api/client'
import BasePlanSettings, { SettingsSaveFooter } from '../base/Base_PlanSettings.vue'
import ControlProcessTargetPicker from '@/components/strategies/controlProcess/ControlProcessTargetPicker.vue'
import { eligibleMergeSlots, mergeSlotStatus } from './cfswingSlotMerge'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'

const props = defineProps({
  plan: { type: Object, required: true },
  remote: { type: Object, required: true },
  displaySlots: { type: Array, required: true },
  disabled: Boolean,
  showProtectionHint: Boolean,
})
const open = ref(false)
const isActive = ref(true)
onActivated(() => { isActive.value = true })
onDeactivated(() => { isActive.value = false })
const busy = ref(false)
const selected = ref([])
const revision = ref(0)
const error = ref('')
const preview = ref(null)
const loading = ref(false)
const loadingFrame = ref(0)
const loadingText = computed(() => tGlobal('plan.cf_merge.loading') + '.'.repeat(loadingFrame.value))
let loadingTimer
watch(loading, (value) => {
  clearInterval(loadingTimer)
  if (value) loadingTimer = setInterval(() => { loadingFrame.value = (loadingFrame.value + 1) % 4 }, 350)
})
onBeforeUnmount(() => clearInterval(loadingTimer))
const statusOf = (index) => mergeSlotStatus(state.value, preview.value?.tasks || {}, index)
let previewRequest = 0
const state = computed(() => preview.value?.plan_state || {})
const candidates = computed(() => eligibleMergeSlots(state.value, preview.value?.tasks || {}, props.plan.plan_id, props.plan.slots))
const picked = computed(() => candidates.value.filter((slot) => selected.value.includes(slot.index)))
const quantity = (index) => Number(state.value.slots_data?.[String(index)]?.net_qty || 0)
const sum = computed(() => picked.value.reduce((total, slot) => total + quantity(slot.index), 0))
const average = (index) => Number(state.value.slots_data?.[String(index)]?.avg_price || 0)
const mergedAverage = computed(() => sum.value > 0
  ? picked.value.reduce((total, slot) => total + average(slot.index) * quantity(slot.index), 0) / sum.value : 0)
const formatPrice = (price) => price.toLocaleString('en-US', { useGrouping: false, maximumFractionDigits: 12 })
const slotRemark = (slot) => String(props.displaySlots.find((item) => item.index === slot?.index)?.title || '').trim()
const slotNumber = (index) => tGlobal('plan.cf_merge.slot', { index })
const slotLabel = (slot, index = slot?.index) => {
  const number = slotNumber(index)
  const note = slotRemark(slot)
  return note ? tGlobal('plan.cf_merge.slot_with_note', { slot: number, note }) : number
}
const long = computed(() => ['LONG', 'OPEN_LONG'].includes(props.remote.params?.direction))
const signed = (qty) => `${long.value ? '+' : '-'}${qty.toLocaleString('en-US', { maximumFractionDigits: 12 })}`
const pickerOptions = computed(() => candidates.value.map((slot) => ({
  id: String(slot.index), scope: 'SLOT', targetPlanId: props.plan.plan_id, targetSlotIndex: slot.index,
  label: tGlobal('plan.cf_merge.position', { label: slotLabel(slot), quantity: signed(quantity(slot.index)) }),
})))
const toggle = (item) => {
  if (busy.value) return
  const index = Number(item.id)
  selected.value = selected.value.includes(index)
    ? selected.value.filter((value) => value !== index) : [...selected.value, index]
}
const target = computed(() => {
  const first = picked.value[0]?.index
  return [...(state.value.slots || [])].sort((a, b) => a.index - b.index).findIndex((slot) => slot.index === first) + 1
})
const mergedLabel = computed(() => slotLabel(picked.value[0], target.value))
const close = () => {
  if (busy.value) return
  open.value = false
  previewRequest += 1
  loading.value = false
}
const showError = (failure) => {
  const code = failure?.response?.data?.detail?.code
  const supported = new Set(['merge_plan_unavailable', 'merge_in_progress', 'merge_timeout',
    'merge_state_changed', 'merge_selection_invalid', 'merge_close_in_progress',
    'merge_cancel_unavailable', 'merge_data_incomplete', 'merge_protection_invalid'])
  error.value = tGlobal(`plan.cf_merge.${supported.has(code) ? code : 'merge_failed'}`)
}
const refreshPreview = async () => {
  if (busy.value || loading.value) return
  const request = ++previewRequest
  selected.value = []
  error.value = ''
  preview.value = null
  loading.value = true
  loadingFrame.value = 0
  try {
    const response = await api.get(`/plans/${props.plan.plan_id}/slots/merge-preview`)
    if (request !== previewRequest) return
    preview.value = response.data
    revision.value = state.value.slot_merge_revision || 0
  } catch (failure) {
    if (request === previewRequest) error.value = tGlobal('plan.cf_merge.read_failed')
  } finally {
    if (request === previewRequest) loading.value = false
  }
}
const show = async () => {
  if (busy.value) { open.value = true; return }
  open.value = true
  await refreshPreview()
}
watch(candidates, (slots) => {
  selected.value = selected.value.filter((index) => slots.some((slot) => slot.index === index))
})
watch(() => props.remote.plan_state?.slot_merge_revision, () => {
  if (open.value && !busy.value && preview.value) {
    selected.value = []
    close()
  }
})
const execute = async () => {
  if (busy.value || picked.value.length < 2) return
  const before = picked.value.map((slot) => tGlobal('plan.cf_merge.position', {
    label: slotLabel(slot), quantity: signed(quantity(slot.index)),
  })).join('\n')
  const selectionToken = preview.value.selection_token
  if (!window.confirm(tGlobal('plan.cf_merge.confirm', {
    before, label: mergedLabel.value, quantity: signed(sum.value),
  }))) return
  busy.value = true
  error.value = ''
  try {
    const accepted = await api.post(`/plans/${props.plan.plan_id}/slots/merge`, {
      slot_indices: [...selected.value], revision: revision.value, selection_token: selectionToken,
    })
    for (;;) {
      await new Promise((resolve) => setTimeout(resolve, 500))
      let response
      try {
        response = await api.get(`/plans/${props.plan.plan_id}/slots/merge-status/${accepted.data.operation_id}`)
      } catch {
        error.value = tGlobal('plan.cf_merge.confirming')
        continue
      }
      if (response.data.status === 'FAILED') {
        showError({ response: { data: { detail: response.data.error } } })
        return
      }
      if (response.data.status === 'COMPLETED') break
    }
    busy.value = false
    close()
  } catch (failure) {
    showError(failure)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <button type="button" class="tool-icon-btn cf-merge-toolbar-btn" :disabled="disabled || remote.status !== 'RUNNING'"
    :title="$t('plan.cf_merge.title')" @click.stop="show">
    <svg viewBox="0 0 48 48" fill="none" aria-hidden="true" style="transform: rotate(90deg)"
      stroke="currentColor" stroke-width="4" stroke-linecap="round" stroke-linejoin="round">
      <path d="M20 14V5C20 4.44772 19.5523 4 19 4H5C4.44772 4 4 4.44772 4 5V43C4 43.5523 4.44772 44 5 44H19C19.5523 44 20 43.5523 20 43V34" />
      <path d="M28 34V43C28 43.5523 28.4477 44 29 44H43C43.5523 44 44 43.5523 44 43V5C44 4.44772 43.5523 4 43 4H29C28.4477 4 28 4.44772 28 5V14" />
      <path d="M28 24H44M5 24H20M32.7485 28.8183L27.9756 24.0454L32.7485 19.2724M15.375 28.8183L20.148 24.0454L15.375 19.2724" />
    </svg>
  </button>
  <Teleport to="body">
    <BasePlanSettings v-if="open" v-show="isActive" class="cf-merge-modal" :title="$t('plan.cf_merge.title')" :dim-background="false"
      @close="!busy && close()">
      <template #actions>
        <button class="modal-action-btn cancel" :disabled="busy" @click="close">{{ $t('plan.base_plan_settings.text.cancel') }}</button>
      </template>
      <div class="plan-settings-body cf-merge-body">
        <div class="cf-merge-heading">
          <span class="setting-label">{{ $t('plan.cf_merge.label') }}</span>
          <span class="input-hint-text">{{ $t('plan.cf_merge.hint') }}</span>
        </div>
        <div class="cf-merge-selection">
        <ControlProcessTargetPicker class="cf-merge-picker" :options="pickerOptions"
          :selected-ids="selected.map(String)" :show-scope="false" :disabled="busy || loading"
          :placeholder="loading ? loadingText : $t('plan.cf_merge.select_two')" :empty-text="$t('plan.cf_merge.empty')"
          @toggle-item="toggle" />
        <button type="button" class="cf-merge-refresh" :disabled="busy || loading" :title="$t('plan.cf_merge.refresh')" @click="refreshPreview">
          <RefreshBtn inline :loading="loading" :title="$t('plan.cf_merge.refresh')" />
        </button>
        </div>
        <div class="cf-merge-heading cf-merge-summary-heading">
          <span class="setting-label">{{ $t('plan.cf_merge.summary') }}</span>
        </div>
        <div class="cf-merge-summary">
          <table class="cf-merge-table">
            <thead><tr>
              <th scope="col" class="cf-merge-status-column">{{ $t('plan.cf_merge.status_column') }}</th>
              <th scope="col">{{ $t('plan.cf_merge.slot_column') }}</th>
              <th scope="col">{{ $t('plan.cf_merge.average_column') }}</th>
              <th scope="col">{{ $t('plan.cf_merge.quantity_column') }}</th>
            </tr></thead>
            <tbody>
              <tr v-for="slot in picked" :key="slot.index">
                <td class="cf-merge-status-column"><span class="cf-merge-status" :class="statusOf(slot.index)" :title="$t('plan.cf_merge.status_' + statusOf(slot.index))"></span></td>
                <td :title="slotLabel(slot)"><div class="cf-merge-slot-label"><span>{{ slotNumber(slot.index) }}</span><span v-if="slotRemark(slot)" class="cf-merge-note">{{ $t('plan.cf_merge.slot_note', { note: slotRemark(slot) }) }}</span></div></td>
                <td :title="formatPrice(average(slot.index))">{{ formatPrice(average(slot.index)) }}</td>
                <td :class="long ? 'text-green' : 'text-red'">{{ signed(quantity(slot.index)) }}</td>
              </tr>
              <tr v-if="picked.length >= 2" class="cf-merge-result">
                <td class="cf-merge-status-column"></td>
                <td :title="$t('plan.cf_merge.result', { label: mergedLabel })"><div class="cf-merge-slot-label"><span>{{ $t('plan.cf_merge.result', { label: slotNumber(target) }) }}</span><span v-if="slotRemark(picked[0])" class="cf-merge-note">{{ $t('plan.cf_merge.slot_note', { note: slotRemark(picked[0]) }) }}</span></div></td>
                <td :title="formatPrice(mergedAverage)">{{ formatPrice(mergedAverage) }}</td>
                <td :class="long ? 'text-green' : 'text-red'">{{ signed(sum) }}</td>
              </tr>
            </tbody>
          </table>
          <div v-if="picked.length < 2" class="input-hint-text">{{ $t('plan.cf_merge.select_two') }}</div>
          <div v-if="showProtectionHint" class="input-hint-text">{{ $t('plan.cf_merge.protection') }}</div>
        </div>
        <div v-if="error" class="text-red">{{ error }}</div>
        <SettingsSaveFooter :disabled="busy || loading || picked.length < 2 || remote.status !== 'RUNNING'"
          :text="$t(busy ? 'plan.cf_merge.executing' : 'plan.cf_merge.execute')" @save="execute" />
      </div>
    </BasePlanSettings>
  </Teleport>
</template>

<style scoped>
.cf-merge-toolbar-btn { position: relative; top: -0.5px; left: -2px; width: 13px; height: 13px; }
.cf-merge-modal :deep(.modal-content) { width: 400px; }
.cf-merge-modal :deep(.modal-body) { padding: 10px 12px 8px; }
.cf-merge-body { display: flex; flex-direction: column; gap: 0; }
.cf-merge-modal :deep(.cf-merge-body .modal-footer) { padding-top: 8px; }
.cf-merge-heading { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; margin-bottom: 6px; }
.cf-merge-summary-heading { margin-top: 10px; }
.cf-merge-selection { display: flex; align-items: center; gap: 8px; }
.cf-merge-picker { flex: 1; min-width: 0; }
.cf-merge-refresh { display: flex; align-items: center; justify-content: center; width: 28px; height: 28px; padding: 0; color: var(--text-secondary); background: transparent; border: 0; cursor: pointer; }
.cf-merge-refresh:disabled, .modal-action-btn:disabled { opacity: .45; cursor: not-allowed; }
.cf-merge-status { display: inline-block; width: 7px; height: 7px; border-radius: 50%; }
.cf-merge-status.ready { background: var(--accent-green-base); }
.cf-merge-status.pending { background: #aa78dc; }
:global(:root[data-theme="light"]) .cf-merge-status.pending { background: #8250b6; }
.cf-merge-status.empty { background: var(--accent-blue-base); }
.cf-merge-table .cf-merge-status-column { width: 30px; text-align: left; padding-right: 4px; }
.cf-merge-picker :deep(.native-like-picker__trigger) { height: 28px; min-height: 28px; font-size: 12px; }
.cf-merge-picker :deep(.native-like-picker__menu) { max-height: 180px; }
.cf-merge-picker :deep(.native-like-picker__item) { grid-template-columns: minmax(0, 1fr); padding: 5px 8px; }
.cf-merge-picker :deep(.native-like-picker__item-title) { font-size: 12px; }
.cf-merge-summary { padding: 8px 10px; background: var(--bg-segment); border: 1px solid var(--border-color); border-radius: 4px; font-size: 12px; line-height: 1.55; color: var(--text-primary); }
.cf-merge-table { width: 100%; table-layout: fixed; border-collapse: collapse; margin-bottom: 6px; font-variant-numeric: tabular-nums; }
.cf-merge-table th { color: var(--text-secondary); font-size: 11px; font-weight: 400; padding: 0 0 5px; }
.cf-merge-table td { padding: 3px 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cf-merge-slot-label { display: flex; align-items: baseline; min-width: 0; }
.cf-merge-slot-label > span:first-child { flex-shrink: 0; }
.cf-merge-note { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: pre; font-size: 11px; font-weight: 400; color: var(--text-secondary); }
.cf-merge-table th:nth-child(2), .cf-merge-table td:nth-child(2) { text-align: left; width: 32%; padding-right: 8px; }
.cf-merge-table th:nth-child(n+3), .cf-merge-table td:nth-child(n+3) { text-align: right; }
.cf-merge-table th, .cf-merge-table .cf-merge-result td { border-bottom: 1px solid var(--border-color); }
.cf-merge-table .cf-merge-result td { border-bottom: 0; border-top: 1px solid var(--border-color); padding-top: 6px; font-weight: 500; }
</style>
