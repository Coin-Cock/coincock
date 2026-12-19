<!-- src/components/plans/PlanSettingsModal.vue -->
<script setup>
import { tGlobal } from '@/i18n'
import { ref, computed } from 'vue'
import api from '@/services/api/client'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import { usePlanStore } from '@/composables/plan/usePlanStore'
import {
  SettingsSaveFooter,
  clonePlan,
  useAmountSummary,
  useAmountTransferInput,
  useSettingsSaveFlow,
} from '../base/Base_PlanSettings.vue'

// ===== Module: cfSwing01Settings =====
// ===== Inputs =====
const props = defineProps({
  plan: { type: Object, required: true },
  realtimeInvested: { type: Number, default: 0 },
  liveParams: { type: Object, default: null },
  liveTask: { type: Object, default: null },
  allAccounts: { type: Array, default: () => [] },
})

// ===== Outputs =====
const emit = defineEmits(['close'])

const { localPlans } = usePlanStore()
const saveFlow = useSettingsSaveFlow(props, localPlans, emit)
const isSaveDisabled = computed(() => saveFlow.isTerminal.value)

const localPlan = ref(clonePlan(props.plan))
const localTotalAmount = ref(0)
const includeProfit = ref(false)
const includeLoss = ref(true)
const globalSLRatio = ref(2.0)
const profitLossRatio = ref(2.0)
const beActivationRatio = ref(2.0)

const cfSwing01SettingsToFinite = (value, fallback = 0) => {
  const num = parseFloat(value)
  return Number.isFinite(num) ? num : fallback
}

const cfSwing01SettingsResolveProfitLossRatio = (params = {}) => {
  const direct = parseFloat(params.profitLossRatio)
  if (Number.isFinite(direct) && direct >= 0) return direct

  const sl = parseFloat(params.globalStopLossRatio)
  const tp = parseFloat(params.takeProfitRatio)
  if (Number.isFinite(sl) && sl > 0 && Number.isFinite(tp) && tp >= 0) {
    return tp / sl
  }
  return 2.0
}

const cfSwing01SettingsInitData = () => {
  if (!props.plan) return
  localPlan.value = clonePlan(props.plan)

  const backendAmount = props.liveParams?.totalAmount
  const localAmount = props.plan.params?.totalAmount
  localTotalAmount.value = parseFloat(backendAmount || localAmount || 0)

  const src = props.liveParams || props.plan.params || {}
  includeProfit.value =
    typeof src.dynamic_profit_enabled === 'boolean' ? src.dynamic_profit_enabled : false
  includeLoss.value =
    typeof src.dynamic_loss_enabled === 'boolean' ? src.dynamic_loss_enabled : true
  globalSLRatio.value = parseFloat(src.globalStopLossRatio || 2.0)
  profitLossRatio.value = cfSwing01SettingsResolveProfitLossRatio(src)
  beActivationRatio.value = parseFloat(src.beTriggerRoi || 2.0)
}

cfSwing01SettingsInitData()

const allocatedTotal = computed(() => props.realtimeInvested)

const { unitDisplay, planTotal, isOverAllocated } = useAmountSummary({
  localPlan,
  localTotalAmount,
  allocatedTotal,
  fallbackUnit: tGlobal('plan.plan_settings_cfswing01.text.fallback_unit'),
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
    if (props.plan.type === 'plan_both_CFswing01' && val < props.realtimeInvested - 0.0001) {
      alert(
        tGlobal('plan.plan_settings_cfswing01.dialog.adjustment_failed_new_limit_cannot_lower_current_total_cost_position_param0_param1', { p0: props.realtimeInvested.toFixed(2), p1: unitDisplay.value }),
      )
      return false
    }
    localTotalAmount.value = val
    return true
  },
  onInvalid: () => alert(tGlobal('plan.plan_settings_cfswing01.dialog.enter_valid_number')),
})

const cfSwing01SettingsHandleSave = async () => {
  if (saveFlow.abortIfTerminal()) return

  saveFlow.closeSettings()
  try {
    const srcParams = props.liveParams || props.plan.params || {}
    const oldGlobalSL = cfSwing01SettingsToFinite(srcParams.globalStopLossRatio, 2.0)
    const oldProfitLossRatio = cfSwing01SettingsResolveProfitLossRatio(srcParams)
    const oldBeTrigger = cfSwing01SettingsToFinite(srcParams.beTriggerRoi, 2.0)
    const nextGlobalSL = cfSwing01SettingsToFinite(globalSLRatio.value, oldGlobalSL)
    const nextProfitLossRatio = cfSwing01SettingsToFinite(profitLossRatio.value, oldProfitLossRatio)
    const nextBeTrigger = cfSwing01SettingsToFinite(beActivationRatio.value, oldBeTrigger)

    const payload = {
      totalAmount: localTotalAmount.value,
      dynamic_profit_enabled: includeProfit.value,
      dynamic_loss_enabled: includeLoss.value,
      globalStopLossRatio: nextGlobalSL,
      profitLossRatio: nextProfitLossRatio,
      beTriggerRoi: nextBeTrigger,
    }

    await api.patch(`/plans/${props.plan.plan_id}/params`, payload)

    const localTarget = saveFlow.findLocalTargetPlan()
    if (localTarget) {
      localTarget.params.totalAmount = localTotalAmount.value
      localTarget.params.dynamic_profit_enabled = includeProfit.value
      localTarget.params.dynamic_loss_enabled = includeLoss.value
      localTarget.params.globalStopLossRatio = nextGlobalSL
      localTarget.params.profitLossRatio = nextProfitLossRatio
      localTarget.params.beTriggerRoi = nextBeTrigger
    }
  } catch (e) {
    alert(saveFlow.formatSaveError(e))
  }
}
</script>

<template>
  <div class="plan-settings-body">
    <div class="compact-info-bar" v-if="plan.type === 'plan_both_CFswing01'">
      <div class="info-group">
        <span class="label">{{ $t('plan.plan_settings_cfswing01.text.total_planned_cost') }}</span>
        <span class="value main-val">{{ planTotal }} {{ unitDisplay }}</span>
      </div>
      <div class="info-group">
        <span class="label">{{ $t('plan.plan_settings_cfswing01.text.already_occupied') }}</span>
        <span class="value" :class="{ 'text-red': isOverAllocated }">
          {{ allocatedTotal.toFixed(2) }} {{ unitDisplay }}
        </span>
      </div>
      <div class="spacer"></div>

      <div class="transfer-wrapper">
        <div class="transfer-icon-btn" @click="openTransferInput" :title="$t('plan.plan_settings_cfswing01.tooltip.fund_transfer')">
          <svg
            :aria-label="$t('plan.plan_settings_cfswing01.tooltip.fund_transfer')"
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
            :placeholder="$t('plan.plan_settings_cfswing01.placeholder.new_quota')"
            class="alias-input"
            @keydown.enter.stop="confirmTransfer"
          />
          <button class="alias-confirm-btn" @click="confirmTransfer">OK</button>
        </div>
      </div>
    </div>

    <template v-if="plan.type === 'plan_both_CFswing01'">
      <div class="setting-divider"></div>

      <!-- 合并布局：左侧止损比例，右侧风险预算 -->
      <div class="merged-row">
        <!-- 左侧 col -->
        <div class="merged-col left-col compact-left-col">
          <div class="compact-input-line">
            <span class="setting-label compact-input-label">{{ $t('plan.plan_settings_cfswing01.text.global_stop_loss_ratio') }}</span>
            <div class="input-with-suffix tall-input-wrapper compact-input-field">
              <input
                v-number-input
                min="0"
                type="number"
                autocomplete="off"
                v-model="globalSLRatio"
                class="ratio-input tall-input"
                step="0.1"
              />
              <span class="suffix large-suffix">%</span>
            </div>
          </div>

          <div class="compact-input-line">
            <span class="setting-label compact-input-label">{{ $t('plan.plan_cfswing01.text.profit_loss_ratio') }}</span>
            <div class="input-with-suffix tall-input-wrapper compact-input-field">
              <input
                v-number-input
                min="0"
                type="number"
                autocomplete="off"
                v-model="profitLossRatio"
                class="ratio-input tall-input"
                step="0.1"
              />
              <span class="suffix large-suffix">:1</span>
            </div>
          </div>

          <div class="compact-input-line">
            <span class="setting-label compact-input-label">{{ $t('plan.plan_cfswing01.text.capital_guaranteed_activation_ratio') }}</span>
            <div class="input-with-suffix tall-input-wrapper compact-input-field">
              <input
                v-number-input
                min="0"
                type="number"
                autocomplete="off"
                v-model="beActivationRatio"
                class="ratio-input tall-input"
                step="0.1"
              />
              <span class="suffix large-suffix">%</span>
            </div>
          </div>
        </div>

        <!-- 中间分割线 -->
        <div class="vertical-divider"></div>

        <!-- 右侧 col -->
        <div class="merged-col right-col">
          <div class="sb-header">
            <span class="setting-label">{{ $t('plan.plan_settings_cfswing01.text.dynamic_risk_budget') }}</span>
            <InfoIcon
              :title="$t('plan.plan_settings_cfswing01.text.dynamic_risk_budget_logic_description')"
              width="320px"
              align="right"
              tooltip-class="cfswing01-risk-budget-floating-tooltip"
            >
                <div class="tt-desc">{{ $t('plan.plan_settings_cfswing01.text.global_stop_loss_threshold_initial_principal_stop_loss_amount') }} <b>{{ $t('plan.plan_settings_cfswing01.text.dynamic_adjustment_value') }}</b></div>
                <div class="tt-table">
                  <div class="tt-row header">
                    <span>{{ $t('plan.plan_settings_cfswing01.text.realized_profit_loss') }}</span><span>{{ $t('plan.plan_settings_cfswing01.text.switch') }}</span><span>{{ $t('plan.plan_settings_cfswing01.text.result_impact') }}</span>
                  </div>
                  <div class="tt-row">
                    <span class="green">{{ $t('plan.plan_settings_cfswing01.text.profit_greater_0') }}</span><span>{{ $t('plan.plan_settings_cfswing01.text.close') }}</span
                    ><span><b>{{ $t('plan.plan_settings_cfswing01.text.conservative_profit_locking') }}</b>{{ $t('plan.plan_settings_cfswing01.text.profit_pocketed_stop_loss_line_remains_unchanged') }}</span>
                  </div>
                  <div class="tt-row">
                    <span class="green">{{ $t('plan.plan_settings_cfswing01.text.profit_greater_0') }}</span><span>{{ $t('plan.plan_settings_cfswing01.text.turn_on') }}</span
                    ><span><b>{{ $t('plan.plan_settings_cfswing01.text.pattern_game') }}</b>{{ $t('plan.plan_settings_cfswing01.text.leave_room_gamble_realized_profits_stop_loss_line_becomes_wider') }}</span>
                  </div>
                  <div class="tt-divider-small"></div>
                  <div class="tt-row">
                    <span class="red">{{ $t('plan.plan_settings_cfswing01.text.loss_less_0') }}</span><span>{{ $t('plan.plan_settings_cfswing01.text.close') }}</span
                    ><span><b>{{ $t('plan.plan_settings_cfswing01.text.only_look_floating_losses') }}</b>{{ $t('plan.plan_settings_cfswing01.text.realized_losses_ignored_stop_loss_line_remains_unchanged') }}</span>
                  </div>
                  <div class="tt-row">
                    <span class="red">{{ $t('plan.plan_settings_cfswing01.text.loss_less_0') }}</span><span>{{ $t('plan.plan_settings_cfswing01.text.turn_on') }}</span
                    ><span><b>{{ $t('plan.plan_settings_cfswing01.text.strictly_keep_bottom_line') }}</b>{{ $t('plan.plan_settings_cfswing01.text.realized_losses_taken_account_stop_loss_line_tightened') }}</span>
                  </div>
                </div>
            </InfoIcon>
          </div>
          <div class="switch-col-stack">
            <div class="switch-item compact">
              <span class="sw-label">{{ $t('plan.plan_settings_cfswing01.text.included_realized_profits') }}</span>
              <div
                class="switch-container compact-switch"
                :class="{ 'active-profit': includeProfit }"
                @click="includeProfit = !includeProfit"
              >
                <div class="switch-knob compact-knob" :class="{ 'knob-on': includeProfit }"></div>
              </div>
            </div>
            <div class="switch-item compact">
              <span class="sw-label">{{ $t('plan.plan_settings_cfswing01.text.included_realized_losses') }}</span>
              <div
                class="switch-container compact-switch"
                :class="{ 'active-loss': includeLoss }"
                @click="includeLoss = !includeLoss"
              >
                <div class="switch-knob compact-knob" :class="{ 'knob-on': includeLoss }"></div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </template>
    <SettingsSaveFooter :disabled="isSaveDisabled" @save="cfSwing01SettingsHandleSave" />
  </div>
</template>

<style scoped>
@import '@/components/plans/base/plancard.css';

:global(body .floating-tooltip.cfswing01-risk-budget-floating-tooltip .tt-title) {
  font-size: 12px;
}

:global(body .floating-tooltip.cfswing01-risk-budget-floating-tooltip .tt-desc) {
  font-size: 11px;
  line-height: 1.4;
  margin-bottom: 8px;
}

:global(.cfswing01-risk-budget-floating-tooltip .tt-table) {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

:global(.cfswing01-risk-budget-floating-tooltip .tt-row) {
  display: grid;
  grid-template-columns: 70px 40px minmax(0, 1fr);
  gap: 8px;
  font-size: 11px;
  align-items: start;
  line-height: 1.3;
}

:global(.cfswing01-risk-budget-floating-tooltip .tt-row.header) {
  color: var(--tooltip-text-tertiary);
  font-weight: bold;
  border-bottom: 1px solid var(--tooltip-border);
  padding-bottom: 4px;
  margin-bottom: 2px;
}

:global(.cfswing01-risk-budget-floating-tooltip .tt-row span) {
  color: var(--tooltip-text-secondary);
}

:global(.cfswing01-risk-budget-floating-tooltip .tt-row .green) {
  color: var(--accent-green);
}

:global(.cfswing01-risk-budget-floating-tooltip .tt-row .red) {
  color: var(--accent-red);
}

:global(body .floating-tooltip.cfswing01-risk-budget-floating-tooltip .tt-divider-small) {
  margin: 2px 0;
  opacity: 0.3;
}


.compact-left-col {
  gap: 8px;
  justify-content: flex-start;
}

.compact-input-line {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 32px;
}

.compact-input-label {
  flex: 0 0 90px;
  max-width: 90px;
  margin-bottom: 0;
  font-size: 12px;
  line-height: 1.2;
  color: var(--text-secondary);
}

.compact-input-field {
  flex: 1 1 auto;
  justify-content: flex-start;
}
</style>
