<script setup>
import { computed, inject } from 'vue'
import {
  ALERT_DURATION_CONTEXT, ALERT_DURATION_UNITS, alertDelayUnitOptions,
  formatAlertDurationNumber,
} from './alertDurationUnits'

const props = defineProps({
  mode: { type: String, required: true },
  kind: { type: String, default: 'delay' },
  baseUnit: { type: String, default: 'MS' },
  disabled: Boolean,
})
const emit = defineEmits(['blur'])
const model = defineModel()
const context = inject(ALERT_DURATION_CONTEXT)
const options = computed(() => props.kind === 'cooldown' ? ['S', 'M', 'H'] : alertDelayUnitOptions(props.mode))
const unit = computed(() => props.disabled && props.kind === 'cooldown'
  ? props.baseUnit : context.getUnit(props.mode, props.kind))
const factor = computed(() => ALERT_DURATION_UNITS[unit.value].seconds / ALERT_DURATION_UNITS[props.baseUnit].seconds)
const display = computed({
  get: () => model.value === '' ? '' : formatAlertDurationNumber(Number(model.value) / factor.value),
  set: value => { model.value = value === '' ? '' : formatAlertDurationNumber(Number(value) * factor.value) },
})
const cycle = () => {
  if (props.disabled) return
  context.setUnit(props.mode, props.kind, options.value[(options.value.indexOf(unit.value) + 1) % options.value.length])
}
</script>

<template>
  <input v-if="disabled && kind === 'cooldown'" autocomplete="off" type="text"
    :value="$t('strategy.strategy_alert.text.locked_cooldown_placeholder')" class="no-border input-placeholder-centered" disabled />
  <input v-else v-model="display" autocomplete="off" v-number-input type="number" step="any"
    :min="kind === 'cooldown' ? 0 : 1 / factor" class="no-border" :disabled="disabled" @blur="emit('blur')" />
  <button v-if="!(disabled && kind === 'cooldown')" type="button" class="inline-suffix-btn alert-duration-unit" :disabled="disabled" @click="cycle">
    {{ $t(`strategy.strategy_alert.text.${ALERT_DURATION_UNITS[unit].key}`) }}
  </button>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
