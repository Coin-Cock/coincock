<script setup>
import { computed, ref } from 'vue'
import { tGlobal } from '@/i18n'
import api from '@/services/api/client'
import { usePlanStore } from '@/composables/plan/usePlanStore'
import { SettingsSaveFooter, clonePlan, useSettingsSaveFlow } from '../base/Base_PlanSettings.vue'
import {
  convertPmCentsTextToPrice,
  formatPmOptionalPriceText,
  getPmCentSymbol,
} from '@/components/strategies/predictionMarket/pmShared'

const props = defineProps({
  plan: { type: Object, required: true },
})

const emit = defineEmits(['close'])

const { localPlans } = usePlanStore()
const saveFlow = useSettingsSaveFlow(props, localPlans, emit)
const isSaveDisabled01 = computed(() => saveFlow.isTerminal.value)

const grid01SettingsNormalizeExecutionMethodValue01 = (value01, fallback01 = 'MARKET') => {
  const normalized01 = String(value01 || '')
    .trim()
    .toUpperCase()

  if (normalized01 === 'MARKET') return normalized01
  return fallback01
}

const grid01SettingsNormalizeTerminateBehaviorValue01 = (value01) => {
  const normalized01 = String(value01 || '')
    .trim()
    .toUpperCase()
  if (normalized01 === 'MARKET_CLOSE_ALL' || normalized01 === 'CHASE_CLOSE_ALL') {
    return 'MARKET_CLOSE_ALL'
  }
  return 'KEEP_POSITION'
}

const localPlan01 = ref(clonePlan(props.plan))
if (!localPlan01.value.params || typeof localPlan01.value.params !== 'object') {
  localPlan01.value.params = {}
}
localPlan01.value.params.takeProfitExecution = grid01SettingsNormalizeExecutionMethodValue01(
  localPlan01.value.params.takeProfitExecution,
  'MARKET',
)
localPlan01.value.params.stopLossExecution = grid01SettingsNormalizeExecutionMethodValue01(
  localPlan01.value.params.stopLossExecution,
  'MARKET',
)
localPlan01.value.params.terminateBehavior = grid01SettingsNormalizeTerminateBehaviorValue01(
  localPlan01.value.params.terminateBehavior,
)
if (String(localPlan01.value.params.takeProfitMode || '').trim().toUpperCase() === 'PRICE') {
  localPlan01.value.params.takeProfitValue = formatPmOptionalPriceText(
    localPlan01.value.params.takeProfitValue,
  )
}
if (String(localPlan01.value.params.stopLossMode || '').trim().toUpperCase() === 'PRICE') {
  localPlan01.value.params.stopLossValue = formatPmOptionalPriceText(
    localPlan01.value.params.stopLossValue,
  )
}

const grid01SettingsTakeProfitOptions01 = computed(() => [
  { value: 'NONE', label: tGlobal('plan.plan_grid02.text.create_behavior_none') },
  { value: 'PRICE', label: tGlobal('plan.plan_grid02.text.tp_mode_price') },
  { value: 'PROFIT', label: tGlobal('plan.plan_grid02.text.tp_mode_profit_amount') },
  { value: 'ROI', label: tGlobal('plan.plan_grid02.text.tp_mode_return_rate') },
])

const grid01SettingsStopLossOptions01 = computed(() => [
  { value: 'NONE', label: tGlobal('plan.plan_grid02.text.create_behavior_none') },
  { value: 'PRICE', label: tGlobal('plan.plan_grid02.text.sl_mode_price') },
  { value: 'LOSS', label: tGlobal('plan.plan_grid02.text.sl_mode_loss_amount') },
  { value: 'ROI', label: tGlobal('plan.plan_grid02.text.sl_mode_return_rate') },
])

const grid01SettingsExecutionMethodOptions01 = computed(() => [
  { value: 'MARKET', label: tGlobal('plan.plan_grid02.text.execution_market') },
])

const grid01SettingsTerminateOptions01 = computed(() => [
  {
    value: 'MARKET_CLOSE_ALL',
    label: tGlobal('plan.plan_grid02.text.terminate_behavior_market_close_all'),
  },
  {
    value: 'KEEP_POSITION',
    label: tGlobal('plan.plan_grid02.text.terminate_behavior_keep_position'),
  },
])

const grid01SettingsTakeProfitPrefix01 = computed(() =>
  localPlan01.value.params.takeProfitMode === 'PROFIT' || localPlan01.value.params.takeProfitMode === 'ROI'
    ? '+'
    : '',
)

const grid01SettingsTakeProfitSuffix01 = computed(() => {
  if (localPlan01.value.params.takeProfitMode === 'PRICE') return getPmCentSymbol()
  if (localPlan01.value.params.takeProfitMode === 'PROFIT') {
    return 'U'
  }
  if (localPlan01.value.params.takeProfitMode === 'ROI') return '%'
  return ''
})

const grid01SettingsStopLossPrefix01 = computed(() =>
  localPlan01.value.params.stopLossMode === 'LOSS' || localPlan01.value.params.stopLossMode === 'ROI'
    ? '-'
    : '',
)

const grid01SettingsStopLossSuffix01 = computed(() => {
  if (localPlan01.value.params.stopLossMode === 'PRICE') return getPmCentSymbol()
  if (localPlan01.value.params.stopLossMode === 'LOSS') {
    return 'U'
  }
  if (localPlan01.value.params.stopLossMode === 'ROI') return '%'
  return ''
})

const grid01SettingsNormalizePositiveText01 = (value01) => {
  const raw01 = String(value01 ?? '').replace(/[^\d.]/g, '')
  const parts01 = raw01.split('.')
  if (parts01.length <= 1) return raw01
  return `${parts01[0]}.${parts01.slice(1).join('')}`
}

const grid01SettingsHandleTakeProfitInput01 = (event01) => {
  localPlan01.value.params.takeProfitValue = grid01SettingsNormalizePositiveText01(event01.target.value)
}

const grid01SettingsHandleStopLossInput01 = (event01) => {
  localPlan01.value.params.stopLossValue = grid01SettingsNormalizePositiveText01(event01.target.value)
}

const grid01SettingsFocusSelectInput01 = (event01) => {
  const input01 = event01.currentTarget?.querySelector('input')
  if (!input01) return
  input01.focus()
  setTimeout(() => input01.select(), 0)
}

const grid01SettingsResolveInputClass01 = (prefix01, suffix01) => ({
  'grid01-settings-input-prefix-compact01': !!String(prefix01 || '').trim(),
  'grid01-settings-input-suffix-compact01':
    !!String(suffix01 || '').trim() && String(suffix01 || '').trim().length <= 1,
  'grid01-settings-input-suffix-quote01':
    !!String(suffix01 || '').trim() && String(suffix01 || '').trim().length > 1,
})

const grid01SettingsResolveSuffixClass01 = (suffix01) => ({
  'grid01-settings-suffix-compact01':
    !!String(suffix01 || '').trim() && String(suffix01 || '').trim().length <= 1,
  'grid01-settings-suffix-quote01':
    !!String(suffix01 || '').trim() && String(suffix01 || '').trim().length > 1,
})

const grid01SettingsNormalizeConditionMode01 = (kind01, mode01, value01) => {
  const normalizedMode01 = String(mode01 || '')
    .trim()
    .toUpperCase()
  const normalizedValue01 = String(value01 ?? '').trim()
  const validModes01 =
    kind01 === 'TP' ? ['NONE', 'PRICE', 'PROFIT', 'ROI'] : ['NONE', 'PRICE', 'LOSS', 'ROI']

  if (normalizedMode01 === 'NONE') return 'NONE'
  if (!normalizedValue01) return 'NONE'
  if (validModes01.includes(normalizedMode01)) return normalizedMode01
  return 'NONE'
}

const grid01SettingsNormalizeConditionValue01 = (kind01, mode01, value01) => {
  const normalizedMode01 = grid01SettingsNormalizeConditionMode01(kind01, mode01, value01)
  if (normalizedMode01 === 'NONE') return ''
  if (normalizedMode01 === 'PRICE') return convertPmCentsTextToPrice(value01)
  return String(value01 ?? '').trim()
}

const grid01SettingsShowTakeProfitExtras01 = computed(
  () => String(localPlan01.value.params.takeProfitMode || '').trim().toUpperCase() !== 'NONE',
)

const grid01SettingsShowStopLossExtras01 = computed(
  () => String(localPlan01.value.params.stopLossMode || '').trim().toUpperCase() !== 'NONE',
)

const grid01SettingsHandleSave01 = async () => {
  if (saveFlow.abortIfTerminal()) return

  const takeProfitMode01 = grid01SettingsNormalizeConditionMode01(
    'TP',
    localPlan01.value.params.takeProfitMode,
    localPlan01.value.params.takeProfitValue,
  )
  const takeProfitValue01 = grid01SettingsNormalizeConditionValue01(
    'TP',
    localPlan01.value.params.takeProfitMode,
    localPlan01.value.params.takeProfitValue,
  )
  const stopLossMode01 = grid01SettingsNormalizeConditionMode01(
    'SL',
    localPlan01.value.params.stopLossMode,
    localPlan01.value.params.stopLossValue,
  )
  const stopLossValue01 = grid01SettingsNormalizeConditionValue01(
    'SL',
    localPlan01.value.params.stopLossMode,
    localPlan01.value.params.stopLossValue,
  )

  const payload01 = {
    takeProfitMode: takeProfitMode01,
    takeProfitExecution: 'MARKET',
    takeProfitValue: takeProfitValue01,
    stopLossMode: stopLossMode01,
    stopLossExecution: 'MARKET',
    stopLossValue: stopLossValue01,
    terminateBehavior: grid01SettingsNormalizeTerminateBehaviorValue01(
      localPlan01.value.params.terminateBehavior,
    ),
  }

  saveFlow.closeSettings()
  try {
    await api.patch(`/plans/${props.plan.plan_id}/params`, payload01)

    const localTarget01 = saveFlow.findLocalTargetPlan()
    if (localTarget01 && localTarget01.params) {
      Object.assign(localTarget01.params, payload01)
    }

  } catch (error01) {
    alert(saveFlow.formatSaveError(error01))
  }
}
</script>

<template>
  <div class="plan-settings-body plan-settings-compact-body">
    <template v-if="plan.type === 'plan_both_grid02'">
      <div class="grid01-settings-row01">
        <div class="grid01-settings-label01">{{ $t('plan.plan_grid02.text.take_profit_condition') }}</div>
        <div class="grid01-settings-main01">
          <select v-option-title v-model="localPlan01.params.takeProfitMode" class="grid01-settings-select01">
            <option
              v-for="option01 in grid01SettingsTakeProfitOptions01"
              :key="`grid01-tp-${option01.value}`"
              :value="option01.value"
            >
              {{ option01.label }}
            </option>
          </select>
          <select
            v-option-title
            v-if="grid01SettingsShowTakeProfitExtras01"
            v-model="localPlan01.params.takeProfitExecution"
            class="grid01-settings-select01"
            disabled
          >
            <option
              v-for="option01 in grid01SettingsExecutionMethodOptions01"
              :key="`grid01-tp-execution-${option01.value}`"
              :value="option01.value"
            >
              {{ option01.label }}
            </option>
          </select>
          <div
            v-if="grid01SettingsShowTakeProfitExtras01"
            class="grid01-settings-input-wrap01"
            @click="grid01SettingsFocusSelectInput01"
          >
            <span v-if="grid01SettingsTakeProfitPrefix01" class="grid01-settings-prefix01">{{
              grid01SettingsTakeProfitPrefix01
            }}</span>
            <input
              :value="localPlan01.params.takeProfitValue"
              type="text"
              autocomplete="off"
              class="grid01-settings-input01"
              :class="
                grid01SettingsResolveInputClass01(
                  grid01SettingsTakeProfitPrefix01,
                  grid01SettingsTakeProfitSuffix01,
                )
              "
              @input="grid01SettingsHandleTakeProfitInput01"
            />
            <span
              v-if="grid01SettingsTakeProfitSuffix01"
              class="grid01-settings-suffix01"
              data-order-entry-unit
              :class="grid01SettingsResolveSuffixClass01(grid01SettingsTakeProfitSuffix01)"
              >{{ grid01SettingsTakeProfitSuffix01 }}</span
            >
          </div>
        </div>
      </div>

      <div class="grid01-settings-row01">
        <div class="grid01-settings-label01">{{ $t('plan.plan_grid02.text.stop_loss_condition') }}</div>
        <div class="grid01-settings-main01">
          <select v-option-title v-model="localPlan01.params.stopLossMode" class="grid01-settings-select01">
            <option
              v-for="option01 in grid01SettingsStopLossOptions01"
              :key="`grid01-sl-${option01.value}`"
              :value="option01.value"
            >
              {{ option01.label }}
            </option>
          </select>
          <select
            v-option-title
            v-if="grid01SettingsShowStopLossExtras01"
            v-model="localPlan01.params.stopLossExecution"
            class="grid01-settings-select01"
            disabled
          >
            <option
              v-for="option01 in grid01SettingsExecutionMethodOptions01"
              :key="`grid01-sl-execution-${option01.value}`"
              :value="option01.value"
            >
              {{ option01.label }}
            </option>
          </select>
          <div
            v-if="grid01SettingsShowStopLossExtras01"
            class="grid01-settings-input-wrap01"
            @click="grid01SettingsFocusSelectInput01"
          >
            <span v-if="grid01SettingsStopLossPrefix01" class="grid01-settings-prefix01">{{
              grid01SettingsStopLossPrefix01
            }}</span>
            <input
              :value="localPlan01.params.stopLossValue"
              type="text"
              autocomplete="off"
              class="grid01-settings-input01"
              :class="
                grid01SettingsResolveInputClass01(
                  grid01SettingsStopLossPrefix01,
                  grid01SettingsStopLossSuffix01,
                )
              "
              @input="grid01SettingsHandleStopLossInput01"
            />
            <span
              v-if="grid01SettingsStopLossSuffix01"
              class="grid01-settings-suffix01"
              data-order-entry-unit
              :class="grid01SettingsResolveSuffixClass01(grid01SettingsStopLossSuffix01)"
              >{{ grid01SettingsStopLossSuffix01 }}</span
            >
          </div>
        </div>
      </div>

      <div class="grid01-settings-row01">
        <div class="grid01-settings-label01">{{ $t('plan.plan_grid02.text.terminate_behavior') }}</div>
        <div class="grid01-settings-main01">
          <select
            v-option-title
            v-model="localPlan01.params.terminateBehavior"
            class="grid01-settings-select01 grid01-settings-select-single01"
          >
            <option
              v-for="option01 in grid01SettingsTerminateOptions01"
              :key="`grid01-term-${option01.value}`"
              :value="option01.value"
            >
              {{ option01.label }}
            </option>
          </select>
        </div>
      </div>
    </template>

    <SettingsSaveFooter :disabled="isSaveDisabled01" @save="grid01SettingsHandleSave01" />
  </div>
</template>

<style scoped>
.grid01-settings-row01 {
  display: grid;
  grid-template-columns: 90px minmax(0, 1fr);
  gap: 0px;
  align-items: center;
  margin-bottom: 12px;
}

.grid01-settings-row01:first-child {
  margin-top: 12px;
}

.grid01-settings-label01 {
  color: var(--text-primary);
  font-size: 12px;
  line-height: 1.2;
}

.grid01-settings-main01 {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.grid01-settings-select01,
.grid01-settings-input01 {
  width: 100%;
  height: 30px;
  background: var(--bg-input);
  border: 1px solid var(--border-color);
  color: var(--text-primary);
  border-radius: 4px;
  font-size: 13px;
}

.grid01-settings-select01 {
  appearance: none;
  -webkit-appearance: none;
  -moz-appearance: none;
  padding: 0 24px 0 12px;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1024 1024'%3E%3Cpath d='M831.68 340.688l-296 296a31.968 31.968 0 0 1-45.248 0l-296-296a32 32 0 0 1 45.248-45.248L513.04 564.752l273.408-273.408a32 32 0 0 1 45.248 45.248z' fill='%23B7BDC6'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-size: 12px 12px;
  background-position: right 8px center;
}

.grid01-settings-select-single01 {
  grid-column: 1 / -1;
}

.grid01-settings-input-wrap01 {
  position: relative;
  display: flex;
  align-items: center;
}

.grid01-settings-input01 {
  padding: 0 12px;
  border: 1px solid var(--border-color);
}

.grid01-settings-input01.grid01-settings-input-prefix-compact01 {
  padding-left: 20px;
}

.grid01-settings-input01.grid01-settings-input-suffix-compact01 {
  padding-right: 18px;
}

.grid01-settings-input01.grid01-settings-input-suffix-quote01 {
  padding-right: 34px;
}

.grid01-settings-select01:focus,
.grid01-settings-input01:focus {
  border-color: var(--accent-gold);
  outline: none;
}

.grid01-settings-prefix01,
.grid01-settings-suffix01 {
  position: absolute;
  color: var(--text-tertiary);
  pointer-events: none;
}

.grid01-settings-prefix01 {
  left: 8px;
}

.grid01-settings-suffix01 {
  right: 8px;
}

.grid01-settings-suffix01.grid01-settings-suffix-compact01 {
  right: 6px;
}

.grid01-settings-suffix01.grid01-settings-suffix-quote01 {
  right: 6px;
}
</style>
