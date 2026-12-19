<script setup>
import { computed, reactive, ref, watch } from 'vue'
import AlertVolatilityFormulaTarget from '../volatilityFormula/AlertVolatilityFormulaTarget.vue'
import {
  useVolatilityFormulaHelp,
  useVolatilityFormulaUnits,
  useVolatilityFormulaEditor,
  useVolatilityFormulaKeyboard,
  useVolatilityFormulaConfirm,
} from '../volatilityFormula/useVolatilityFormulaAlert'
import { buildAlertFormulaExampleSegments } from '../../alertFormulaDisplay'

const props = defineProps(['group', 'symbolHistory', 'exchangeId', 'isLocked', 'lockClass'])
const formula = defineModel({ type: String, default: '' })
const confirmed = defineModel('confirmed', { type: Boolean, default: false })
const inputRef = ref(null)
const fieldKey = computed(() => `formula${props.group}`)
const dependencies = {
  volatilityFormulaInput: formula,
  volatilityFormulaConfirmed: confirmed,
  volatilityFormulaInputRef: inputRef,
  alertMode: ref('VOLATILITY_FORMULA'),
  selectedExchangeId: computed(() => props.exchangeId),
  props,
  alertTriggerFromTabCompletion() {},
  alertManualRefresh() {},
}
Object.assign(dependencies, useVolatilityFormulaEditor(dependencies))
Object.assign(dependencies, useVolatilityFormulaConfirm(dependencies))
const bindings = reactive({
  ...useVolatilityFormulaHelp(),
  ...useVolatilityFormulaUnits(dependencies),
  ...dependencies,
  ...useVolatilityFormulaKeyboard(dependencies),
  alertBuildFormulaExampleSegments: buildAlertFormulaExampleSegments,
  isLocked: () => props.isLocked(fieldKey.value),
  lockClass: () => props.lockClass(fieldKey.value),
})
watch(formula, () => { confirmed.value = false }, { flush: 'sync' })
</script>

<template>
  <AlertVolatilityFormulaTarget
    v-bind="bindings"
    :label-key="`strategy.strategy_alert.relative_strength.group_${group.toLowerCase()}`"
    v-model:volatility-formula-input="formula"
    v-model:volatility-formula-input-ref="inputRef"
  />
</template>
