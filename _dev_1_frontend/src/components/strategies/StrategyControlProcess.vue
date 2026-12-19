<script setup>
import { computed } from 'vue'
import { tGlobal } from '@/i18n'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import ControlProcessTargetPicker from '@/components/strategies/controlProcess/ControlProcessTargetPicker.vue'
import ControlProcessSlotTargetList from '@/components/strategies/controlProcess/ControlProcessSlotTargetList.vue'
import {
  clearControlProcessTargetHighlight,
  dispatchControlProcessTargetHighlight,
} from '@/components/strategies/controlProcess/controlProcessTargets'

const props = defineProps({
  controlType: { type: String, default: '' },
  controlTypeOptions: { type: Array, default: () => [] },
  controlTypeStorageKey: { type: String, default: '' },
  availableTargetOptions: { type: Array, default: () => [] },
  selectedTargets: { type: Array, default: () => [] },
  isSubmitting: Boolean,
})

const emit = defineEmits([
  'update:controlType',
  'toggle-target',
  'remove-target',
  'submitTask',
  'refreshAvailableObjects',
])

const selectedTargetIds = computed(() =>
  (Array.isArray(props.selectedTargets) ? props.selectedTargets : []).map((item) => item.id),
)

const targetPickerPlaceholder = computed(() => {
  if (!props.controlType) {
    return tGlobal('strategy.strategy_controlprocess.text.select_control_type_first')
  }
  return tGlobal('strategy.strategy_controlprocess.text.click_select_control_targets')
})

const formatTargetText = (target) => {
  const id = String(target?.displayId || target?.id || '').trim()
  const alias = String(target?.alias || '').trim()
  if (!id) return ''
  if (!alias) {
    return tGlobal('strategy.strategy_controlprocess.text.target_id_param0', { p0: id })
  }
  return tGlobal('strategy.strategy_controlprocess.text.target_id_alias_param0_param1', {
    p0: id,
    p1: alias,
  })
}

const resolveScopeLabel = (scope) => {
  const normalizedScope = String(scope || '')
    .trim()
    .toUpperCase()
  if (normalizedScope === 'PLAN') return tGlobal('strategy.strategy_controlprocess.text.plan')
  if (normalizedScope === 'SUB_TASK') return tGlobal('strategy.strategy_controlprocess.text.sub_task')
  return tGlobal('strategy.strategy_controlprocess.text.task')
}

const handleSubmit = () => {
  if (!props.controlType) {
    alert(tGlobal('strategy.strategy_controlprocess.dialog.select_control_type'))
    return
  }
  if (!props.selectedTargets.length) {
    alert(tGlobal('strategy.strategy_controlprocess.dialog.select_at_least_one_target'))
    return
  }
  emit('submitTask')
}

const handleChipEnter = (target) => {
  dispatchControlProcessTargetHighlight(target)
}

const handleChipLeave = () => {
  clearControlProcessTargetHighlight()
}
</script>

<template>
  <div class="strategy-wrapper controlprocess-wrapper">
    <div class="abs-help-container">
      <InfoIcon
        :title="$t('strategy.strategy_controlprocess.tooltip.controlprocess_description')"
        align="right"
        width="320px"
      >
        <div class="tt-desc">
          {{ $t('strategy.strategy_controlprocess.text.overview_line_1') }}
        </div>
        <div class="tt-desc tt-desc--spaced">
          {{ $t('strategy.strategy_controlprocess.text.overview_skip_builtin_activation_scope') }}
        </div>
        <div class="tt-desc tt-desc--spaced">
          {{ $t('strategy.strategy_controlprocess.text.overview_skip_builtin_activation_scope_extra') }}
        </div>
      </InfoIcon>
    </div>

    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_controlprocess.text.control_type') }}</label>
        <div class="custom-select-wrapper">
          <CustomSelect
            :modelValue="controlType"
            @update:modelValue="emit('update:controlType', $event)"
            :options="controlTypeOptions"
            :storage-key="controlTypeStorageKey"
          />
        </div>
      </div>

      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_controlprocess.text.control_object') }}</label>
        <ControlProcessTargetPicker
          :options="availableTargetOptions"
          :selected-ids="selectedTargetIds"
          :placeholder="targetPickerPlaceholder"
          :empty-text="$t('strategy.strategy_controlprocess.text.no_available_control_targets')"
          :disabled="!controlType"
          :plan-slot-dispatch="controlType === 'GENERAL_DISPATCH_PLAN_SLOTS'"
          @before-open="emit('refreshAvailableObjects')"
          @toggle-item="emit('toggle-target', $event)"
        />
      </div>
    </div>

    <div class="form-row order-entry-aligned-row final-row">
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_controlprocess.text.controlled_process_list') }}</label>
        <div class="input-wrapper readonly-wrapper targets-box">
          <ControlProcessSlotTargetList
            v-if="controlType === 'GENERAL_DISPATCH_PLAN_SLOTS' && selectedTargets.length"
            :targets="selectedTargets" removable @remove="emit('remove-target', $event)"
          />
          <div v-else-if="selectedTargets.length" class="targets-list">
            <div
              v-for="target in selectedTargets"
              :key="target.id"
              class="target-row"
              @mouseenter="handleChipEnter(target)"
              @mouseleave="handleChipLeave"
            >
              <span
                class="target-row__text"
                :title="`${formatTargetText(target)} ${resolveScopeLabel(target.scope)}`"
              >
                {{ formatTargetText(target) }}
              </span>
              <span class="target-row__scope">{{ resolveScopeLabel(target.scope) }}</span>
              <button
                type="button"
                class="target-row__remove"
                :title="$t('strategy.strategy_controlprocess.text.remove')"
                @click="emit('remove-target', target.id)"
              >
                ×
              </button>
            </div>
          </div>
          <span v-else class="targets-empty">
            {{ $t('strategy.strategy_controlprocess.text.no_control_targets_selected') }}
          </span>
        </div>
      </div>

      <div class="form-item-group submit-group">
        <label>&nbsp;</label>
        <button class="action-btn btn-purple" :disabled="isSubmitting" @click="handleSubmit">
          {{
            isSubmitting
              ? $t('strategy.strategy_controlprocess.text.is_submitting')
              : $t('strategy.strategy_controlprocess.text.confirm_configuration')
          }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.controlprocess-wrapper {
  display: flex;
  flex-direction: column;
  position: relative;
}

.tt-desc--spaced {
  margin-top: 12px;
  white-space: pre-line;
}

.form-row {
  display: flex;
  gap: 20px;
  align-items: flex-end;
  margin-bottom: 16px;
}

.form-item-group {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.form-item-group label {
  font-size: 12px;
  color: var(--text-secondary);
  margin-bottom: 6px;
  white-space: nowrap;
}

.final-row {
  align-items: stretch;
  margin-bottom: 16px;
}

.targets-box {
  height: auto;
  min-height: 40px;
  padding: 2px 12px;
  align-items: center;
}

.targets-list {
  display: flex;
  flex-direction: column;
  justify-content: center;
  width: 100%;
}

.target-row {
  min-width: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr) 56px 16px;
  align-items: center;
  gap: 8px;
  min-height: 26px;
}

.target-row + .target-row {
  border-top: 1px solid rgba(255, 255, 255, 0.06);
}

.target-row__text {
  min-width: 0;
  display: flex;
  align-items: center;
  color: var(--text-primary);
  font-size: 12px;
  line-height: 1.3;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.target-row__scope {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  height: 100%;
  color: var(--text-secondary);
  font-size: 11px;
  line-height: 1.2;
  text-align: right;
  white-space: nowrap;
}

.target-row__remove {
  border: none;
  background: transparent;
  color: var(--text-tertiary);
  font-size: 16px;
  line-height: 1;
  cursor: pointer;
  padding: 0;
}

.target-row__remove:hover {
  color: var(--accent-red);
}

.targets-empty {
  color: var(--text-tertiary);
  font-size: 12px;
  display: inline-flex;
  align-items: center;
  min-height: 24px;
}

.submit-group {
  flex: 1 1 0;
}

.submit-group .action-btn {
  width: 100%;
  height: 40px;
}

@media (max-width: 640px) {
  .form-row {
    flex-direction: column;
    align-items: stretch;
  }

  .form-row.order-entry-aligned-row {
    --order-entry-row-display: flex;
    row-gap: 20px;
  }

  .submit-group {
    flex-basis: auto;
  }
}
</style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
