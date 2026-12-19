<!-- src/components/plans/PlanSettingsModal.vue -->
<script setup>
import { tGlobal } from '@/i18n'
import { ref, computed } from 'vue'
import api from '@/services/api/client'
import { usePlanStore } from '@/composables/plan/usePlanStore'
import {
  SettingsSaveFooter,
  clonePlan,
  useAmountSummary,
  useAmountTransferInput,
  useSettingsSaveFlow,
} from '../base/Base_PlanSettings.vue'

// ===== Module: cfSwing02Settings =====
// ===== Inputs =====
const props = defineProps({
  plan: { type: Object, required: true },
  realtimeInvested: { type: Number, default: 0 },
  liveParams: { type: Object, default: null },
  liveTask: { type: Object, default: null },
  allAccounts: { type: Array, default: () => [] },
  globalTasks: { type: Object, default: () => ({}) }, // 用于公式验证时识别已派发的警报
})

// ===== Outputs =====
const emit = defineEmits(['close'])

const { localPlans } = usePlanStore()
const saveFlow = useSettingsSaveFlow(props, localPlans, emit)
const isSaveDisabled = computed(() => saveFlow.isTerminal.value)

const localPlan = ref(clonePlan(props.plan))
const localTotalAmount = ref(0)
const defaultRrRatio = ref('')
const defaultBeRiskRatio = ref('')
const defaultSlRatio = ref('')
const defaultTpRatio = ref('')

const cfSwing02SettingsNormalizeBaselineMode = (rawMode) => {
  const mode = String(rawMode || '')
    .trim()
    .toUpperCase()
  if (['SL_PLUS_RR', 'TP_PLUS_RR', 'SL_RATIO_PLUS_RR', 'TP_RATIO_PLUS_RR'].includes(mode)) {
    return mode
  }
  return 'SL_PLUS_RR'
}

const cfSwing02SettingsBaselineMode = computed(() => {
  const live = props.liveParams || {}
  const local = localPlan.value?.params || {}
  return cfSwing02SettingsNormalizeBaselineMode(
    live.baselineMode || live.baseline_mode || local.baselineMode || local.baseline_mode,
  )
})

const cfSwing02SettingsIsSlRatioMode = computed(
  () => cfSwing02SettingsBaselineMode.value === 'SL_RATIO_PLUS_RR',
)
const cfSwing02SettingsIsTpRatioMode = computed(
  () => cfSwing02SettingsBaselineMode.value === 'TP_RATIO_PLUS_RR',
)
const cfSwing02SettingsShowRatioDefault = computed(
  () => cfSwing02SettingsIsSlRatioMode.value || cfSwing02SettingsIsTpRatioMode.value,
)

const cfSwing02SettingsRatioLabel = computed(() =>
  cfSwing02SettingsIsTpRatioMode.value
    ? tGlobal('plan.plan_slot_cfswing02.text.take_profit_ratio')
    : tGlobal('plan.plan_slot_cfswing02.text.stop_loss_ratio'),
)

const cfSwing02SettingsToInputText = (value, fallback = '') => {
  if (value === null || value === undefined) return fallback
  const text = String(value).trim()
  if (!text) return fallback
  const parsed = parseFloat(text)
  if (Number.isFinite(parsed)) return String(parsed)
  return fallback
}

const cfSwing02SettingsHasOwn = (obj, key) =>
  !!obj && Object.prototype.hasOwnProperty.call(obj, key)

const cfSwing02SettingsParseOptionalPositive = (value) => {
  const text = String(value ?? '').trim()
  if (!text) return null
  const parsed = parseFloat(text)
  if (!Number.isFinite(parsed) || parsed <= 0) return null
  return parsed
}

const cfSwing02SettingsToPercentInputText = (ratioValue, fallback = '') => {
  const parsed = cfSwing02SettingsParseOptionalPositive(ratioValue)
  if (parsed === null) return fallback
  const percent = parsed * 100
  return String(percent).replace(/(\.\d*?[1-9])0+$/, '$1').replace(/\.0+$/, '')
}

const cfSwing02SettingsParsePercentToRatio = (value) => {
  const percent = cfSwing02SettingsParseOptionalPositive(value)
  if (percent === null) return null
  return percent / 100
}

const cfSwing02SettingsSanitizePositiveNumberText = (rawValue) => {
  const text = String(rawValue ?? '')
  if (!text) return ''

  const noSign = text.replace(/[+-]/g, '')
  const cleaned = noSign.replace(/[^\d.]/g, '')
  if (!cleaned) return ''

  const firstDotIndex = cleaned.indexOf('.')
  if (firstDotIndex === -1) return cleaned

  const intPart = cleaned.slice(0, firstDotIndex + 1)
  const decimalPart = cleaned.slice(firstDotIndex + 1).replace(/\./g, '')
  let merged = `${intPart}${decimalPart}`
  if (merged.startsWith('.')) merged = `0${merged}`
  return merged
}

const cfSwing02SettingsHandleNumericKeydown = (event) => {
  if (['e', 'E', '+', '-'].includes(event.key)) {
    event.preventDefault()
  }
}

const cfSwing02SettingsHandleNumericInput = (fieldName, event) => {
  const refMap = {
    defaultRrRatio,
    defaultBeRiskRatio,
    defaultSlRatio,
    defaultTpRatio,
  }
  const modelRef = refMap[fieldName]
  if (!modelRef) return

  const sanitized = cfSwing02SettingsSanitizePositiveNumberText(event?.target?.value ?? '')
  modelRef.value = sanitized
  if (event?.target && event.target.value !== sanitized) {
    event.target.value = sanitized
  }
}

const cfSwing02SettingsBuildDefaultParamPatch = () => {
  const rr = cfSwing02SettingsParseOptionalPositive(defaultRrRatio.value)
  const be = cfSwing02SettingsParseOptionalPositive(defaultBeRiskRatio.value)
  const slRatio = cfSwing02SettingsParsePercentToRatio(defaultSlRatio.value)
  const tpRatio = cfSwing02SettingsParsePercentToRatio(defaultTpRatio.value)

  const patch = {
    defaultRrRatio: rr,
    default_rr_ratio: rr,
    defaultBeRiskRatio: be,
    default_be_risk_ratio: be,
  }

  if (cfSwing02SettingsIsSlRatioMode.value) {
    patch.defaultSlRatio = slRatio
    patch.default_sl_ratio = slRatio
  } else if (cfSwing02SettingsIsTpRatioMode.value) {
    patch.defaultTpRatio = tpRatio
    patch.default_tp_ratio = tpRatio
  }

  return patch
}

const CF02_DRAFT_SLOT1_SETTINGS_PREFILL_ONCE_FIELD = '_cf02_draft_slot1_settings_prefill_once'
const CF02_DRAFT_SLOT_SETTINGS_PREFILL_TOKEN_FIELD = '_cf02_draft_settings_prefill_token'

const cfSwing02SettingsFindSlotByIndex = (plan, slotIndex) => {
  if (!Array.isArray(plan?.slots)) return null
  return (
    plan.slots.find((slot) => Number.parseInt(slot?.index, 10) === Number.parseInt(slotIndex, 10)) ||
    null
  )
}

const cfSwing02SettingsGetDraftSlotParamLockStorageKey = (plan, slotIndex) => {
  const normalizedIndex = Number.parseInt(slotIndex, 10)
  if (!Number.isFinite(normalizedIndex) || normalizedIndex < 0) return ''
  const planKey = String(plan?.plan_id || plan?.type || '').trim()
  if (!planKey) return ''
  return `cfswing02_slot_param_lock:${planKey}:slot:${normalizedIndex}`
}

const cfSwing02SettingsResolveDraftSlotParamLocked = (plan, slot) => {
  const storageKey = cfSwing02SettingsGetDraftSlotParamLockStorageKey(plan, slot?.index)
  if (storageKey) {
    try {
      const raw = localStorage.getItem(storageKey)
      if (raw === '1') return true
      if (raw === '0') return false
    } catch {
      //
    }
  }

  const rawLocked = slot?.param_locked
  if (typeof rawLocked === 'boolean') return rawLocked
  const rawText = String(rawLocked ?? '')
    .trim()
    .toLowerCase()
  return rawText.length > 0 && ['1', 'true', 'yes', 'y', 'on'].includes(rawText)
}

const cfSwing02SettingsBuildSlot1PrefillPatch = () => {
  const defaultPatch = cfSwing02SettingsBuildDefaultParamPatch()
  const slotPatch = {
    rr_ratio: defaultPatch.defaultRrRatio,
    be_risk_ratio: defaultPatch.defaultBeRiskRatio,
  }
  if (cfSwing02SettingsIsSlRatioMode.value) {
    slotPatch.sl_ratio = defaultPatch.defaultSlRatio
  } else if (cfSwing02SettingsIsTpRatioMode.value) {
    slotPatch.tp_ratio = defaultPatch.defaultTpRatio
  }
  return slotPatch
}

const cfSwing02SettingsHandleFirstDraftSaveSlot1Prefill = (plan) => {
  if (!plan || plan?.type !== 'plan_both_CFswing02') return
  if (plan[CF02_DRAFT_SLOT1_SETTINGS_PREFILL_ONCE_FIELD]) return

  plan[CF02_DRAFT_SLOT1_SETTINGS_PREFILL_ONCE_FIELD] = true

  const slot1 = cfSwing02SettingsFindSlotByIndex(plan, 1)
  if (!slot1) return
  if (cfSwing02SettingsResolveDraftSlotParamLocked(plan, slot1)) return

  Object.assign(slot1, cfSwing02SettingsBuildSlot1PrefillPatch(), {
    [CF02_DRAFT_SLOT_SETTINGS_PREFILL_TOKEN_FIELD]: Date.now(),
  })
}

const cfSwing02SettingsInitData = () => {
  if (!props.plan) return
  localPlan.value = clonePlan(props.plan)

  const backendAmount = props.liveParams?.totalAmount
  const localAmount = props.plan.params?.totalAmount
  localTotalAmount.value = parseFloat(backendAmount || localAmount || 0)

  const src = props.liveParams || props.plan.params || {}
  defaultRrRatio.value = cfSwing02SettingsToInputText(
    src.defaultRrRatio ?? src.default_rr_ratio,
    '',
  )
  const hasDefaultBeRiskRatio =
    cfSwing02SettingsHasOwn(src, 'defaultBeRiskRatio') ||
    cfSwing02SettingsHasOwn(src, 'default_be_risk_ratio')
  defaultBeRiskRatio.value = hasDefaultBeRiskRatio
    ? cfSwing02SettingsToInputText(src.defaultBeRiskRatio ?? src.default_be_risk_ratio, '')
    : '1'
  defaultSlRatio.value = cfSwing02SettingsToPercentInputText(
    src.defaultSlRatio ?? src.default_sl_ratio,
    '',
  )
  defaultTpRatio.value = cfSwing02SettingsToPercentInputText(
    src.defaultTpRatio ?? src.default_tp_ratio,
    '',
  )
}

cfSwing02SettingsInitData()

const allocatedTotal = computed(() => props.realtimeInvested)

const { unitDisplay, planTotal, isOverAllocated } = useAmountSummary({
  localPlan,
  localTotalAmount,
  allocatedTotal,
  fallbackUnit: tGlobal('plan.plan_settings_cfswing02.text.fallback_unit'),
})

const {
  showTransferInput,
  transferInputValue,
  transferInputRef,
  openTransferInput,
  confirmTransfer,
  closeTransferInput,
} = useAmountTransferInput({
  getCurrentValue: () => localTotalAmount.value,
  applyValue: (val) => {
    if (props.plan.type === 'plan_both_CFswing02' && val < props.realtimeInvested - 0.0001) {
      alert(
        tGlobal('plan.plan_settings_cfswing02.dialog.adjustment_failed_new_limit_cannot_lower_current_total_cost_position_param0_param1', { p0: props.realtimeInvested.toFixed(2), p1: unitDisplay.value }),
      )
      return false
    }
    localTotalAmount.value = val
    return true
  },
  onInvalid: () => alert(tGlobal('plan.plan_settings_cfswing02.dialog.enter_valid_number')),
})

const cfSwing02SettingsHandleSave = async () => {
  if (saveFlow.abortIfTerminal()) return

  saveFlow.closeSettings()
  try {
    const payload = {
      totalAmount: localTotalAmount.value,
      ...cfSwing02SettingsBuildDefaultParamPatch(),
    }

    await api.patch(`/plans/${props.plan.plan_id}/params`, payload)

    const localTarget = saveFlow.findLocalTargetPlan()
    if (localTarget) {
      localTarget.params.totalAmount = localTotalAmount.value
      Object.assign(localTarget.params, cfSwing02SettingsBuildDefaultParamPatch())
      if (String(localTarget.status || '').trim().toUpperCase() === 'DRAFT') {
        cfSwing02SettingsHandleFirstDraftSaveSlot1Prefill(localTarget)
      }
    }
  } catch (e) {
    alert(saveFlow.formatSaveError(e))
  }
}
</script>

<template>
  <div class="plan-settings-body plan-settings-compact-body">
    <div class="compact-info-bar" v-if="plan.type === 'plan_both_CFswing02'">
      <div class="info-group">
        <span class="label">{{ $t('plan.plan_settings_cfswing02.text.total_planned_cost') }}</span>
        <span class="value main-val">{{ planTotal }} {{ unitDisplay }}</span>
      </div>
      <div class="info-group">
        <span class="label">{{ $t('plan.plan_settings_cfswing02.text.already_occupied') }}</span>
        <span class="value" :class="{ 'text-red': isOverAllocated }">
          {{ allocatedTotal.toFixed(2) }} {{ unitDisplay }}
        </span>
      </div>
      <div class="spacer"></div>

      <div class="transfer-wrapper">
        <div class="transfer-icon-btn" @click="openTransferInput" :title="$t('plan.plan_settings_cfswing02.tooltip.fund_transfer')">
          <svg
            :aria-label="$t('plan.plan_settings_cfswing02.tooltip.fund_transfer')"
            class="bn-svg text-PrimaryYellow cursor-pointer"
            width="16"
            height="16"
            viewBox="0 0 24 24"
            xmlns="http://www.w3.org/2000/svg"
          >
            <path
              d="M15.863 12.363a.9.9 0 011.205-.061l.069.061 3.5 3.5.061.069a.9.9 0 01-.061 1.205l-3.5 3.5a.9.9 0 01-1.274-1.274l1.963-1.963H4a.9.9 0 010-1.8h13.826l-1.963-1.963-.061-.069a.9.9 0 01.061-1.205zM8.137 11.637a.9.9 0 01-1.205.061l-.069-.061-3.5-3.5-.061-.069a.9.9 0 01.061-1.205l3.5-3.5a.9.9 0 011.274 1.274L6.174 6.6H20a.9.9 0 010 1.8H6.174l1.963 1.963.061.069a.9.9 0 01-.061 1.205z"
              fill="currentColor"
            ></path>
          </svg>
        </div>

        <div
          v-if="showTransferInput"
          class="alias-popup"
          @click.stop
          @keydown.esc.stop="closeTransferInput"
        >
          <input
            ref="transferInputRef"
            v-number-input
            min="0"
            type="number"
            autocomplete="off"
            v-model="transferInputValue"
            :placeholder="$t('plan.plan_settings_cfswing02.placeholder.new_quota')"
            class="alias-input"
            @keydown.enter.stop="confirmTransfer"
          />
          <button class="alias-confirm-btn" @click="confirmTransfer">OK</button>
        </div>
      </div>
    </div>

    <template v-if="plan.type === 'plan_both_CFswing02'">
      <div class="setting-divider"></div>
      <div class="setting-block plan-settings-compact-block">
        <div class="merged-row cf02-params-row">
          <div
            class="cf02-param-grid"
            :class="cfSwing02SettingsShowRatioDefault ? 'three-cols' : 'two-cols'"
          >
            <div class="cf02-param-item cf02-ratio-item" v-if="cfSwing02SettingsShowRatioDefault">
              <div class="compact-input-line">
                <span class="setting-label compact-input-label">{{ cfSwing02SettingsRatioLabel }}</span>
                <div
                  class="input-with-suffix tall-input-wrapper compact-input-field cf02-input-field cf02-input-field-ratio has-suffix"
                >
                  <input
                    v-if="cfSwing02SettingsIsTpRatioMode"
                    type="text"
                    autocomplete="off"
                    v-model="defaultTpRatio"
                    class="ratio-input tall-input"
                    inputmode="decimal"
                    @keydown="cfSwing02SettingsHandleNumericKeydown"
                    @input="(event) => cfSwing02SettingsHandleNumericInput('defaultTpRatio', event)"
                  />
                  <input
                    v-else
                    type="text"
                    autocomplete="off"
                    v-model="defaultSlRatio"
                    class="ratio-input tall-input"
                    inputmode="decimal"
                    @keydown="cfSwing02SettingsHandleNumericKeydown"
                    @input="(event) => cfSwing02SettingsHandleNumericInput('defaultSlRatio', event)"
                  />
                  <span class="suffix large-suffix">%</span>
                </div>
              </div>
            </div>

            <div class="cf02-param-item">
              <div class="compact-input-line">
                <span class="setting-label compact-input-label">{{
                  $t('plan.plan_slot_cfswing02.text.rr_ratio')
                }}</span>
                <div class="input-with-suffix tall-input-wrapper compact-input-field cf02-input-field">
                  <input
                    type="text"
                    autocomplete="off"
                    v-model="defaultRrRatio"
                    class="ratio-input tall-input"
                    inputmode="decimal"
                    @keydown="cfSwing02SettingsHandleNumericKeydown"
                    @input="(event) => cfSwing02SettingsHandleNumericInput('defaultRrRatio', event)"
                  />
                </div>
              </div>
            </div>

            <div class="cf02-param-item">
              <div class="compact-input-line">
                <span class="setting-label compact-input-label">{{
                  $t('plan.plan_slot_cfswing02.text.be_risk_ratio')
                }}</span>
                <div class="input-with-suffix tall-input-wrapper compact-input-field cf02-input-field">
                  <input
                    type="text"
                    autocomplete="off"
                    v-model="defaultBeRiskRatio"
                    class="ratio-input tall-input"
                    inputmode="decimal"
                    @keydown="cfSwing02SettingsHandleNumericKeydown"
                    @input="(event) => cfSwing02SettingsHandleNumericInput('defaultBeRiskRatio', event)"
                  />
                </div>
              </div>
            </div>
          </div>
        </div>
        <div class="setting-hint plan-settings-compact-hint">
          {{ $t('plan.plan_settings_cfswing02.text.default_params_only_affect_new_slots') }}
        </div>
      </div>
    </template>

    <SettingsSaveFooter :disabled="isSaveDisabled" @save="cfSwing02SettingsHandleSave" />
  </div>
</template>

<style scoped>
@import '@/components/plans/base/plancard.css';

.cf02-param-grid {
  --cf02-base-input-width: 60.48px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: nowrap;
  width: 100%;
  min-width: 0;
}

.cf02-params-row {
  width: 100%;
}

.cf02-param-grid.two-cols {
  display: grid;
  grid-template-columns: auto auto;
  justify-content: start;
  column-gap: 32px; /* 约为组内 label-input 间距(8px)的 4 倍 */
}

.cf02-param-grid.three-cols {
  justify-content: space-between;
}

.cf02-param-item {
  min-width: 0;
  flex: 0 0 auto;
}

.compact-input-line {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 32px;
  justify-content: flex-start;
  min-width: 0;
}

.compact-input-label {
  flex: 0 0 auto;
  max-width: none;
  font-size: 12px;
  line-height: 1.2;
  color: var(--text-secondary);
  margin: 0;
  white-space: nowrap;
}

.compact-input-field {
  justify-content: flex-start;
  min-width: 0;
}

.cf02-input-field {
  flex: 0 0 auto !important;
  width: var(--cf02-base-input-width) !important;
  max-width: var(--cf02-base-input-width) !important;
}

.cf02-input-field-ratio {
  width: var(--cf02-base-input-width) !important;
  max-width: var(--cf02-base-input-width) !important;
}

.cf02-param-item .tall-input {
  text-align: left !important;
  line-height: 30px !important;
  padding-top: 0 !important;
  padding-bottom: 0 !important;
  padding-left: 6px !important;
  padding-right: 6px !important;
}

.cf02-param-item .has-suffix .tall-input {
  padding-left: 8px !important;
  padding-right: 14px !important;
}

.cf02-param-item .has-suffix .large-suffix {
  right: 7px !important;
}
</style>
