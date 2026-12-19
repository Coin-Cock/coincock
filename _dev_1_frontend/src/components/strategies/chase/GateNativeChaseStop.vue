<script setup>
import InfoIcon from '@/components/shared/InfoIcon.vue'

const props = defineProps({
  stopType: { type: String, required: true },
  stopValue: [Number, String],
  typeLocked: Boolean,
  valueLocked: Boolean,
})
const emit = defineEmits(['update:stopType', 'update:stopValue'])
const nextStopType = { DISTANCE: 'PRICE', PRICE: 'NONE', NONE: 'DISTANCE' }
const cycleStopType = () => emit('update:stopType', nextStopType[props.stopType])
</script>

<template>
  <div class="form-item-group">
  <div class="label-row">
    <label>{{ $t(stopType === 'NONE'
      ? 'strategy.strategy_chase.text.gate_no_distance_limit'
      : stopType === 'PRICE'
      ? 'strategy.strategy_chase.text.gate_price_boundary_label'
      : 'strategy.strategy_chase.text.gate_distance_label') }}</label>
    <InfoIcon title="" align="right" width="300px">
      <div class="tt-title">{{ $t('strategy.strategy_chase.text.gate_distance_mode') }}</div>
      <div class="tt-desc">{{ $t('strategy.strategy_chase.tooltip.gate_distance') }}</div>
      <div class="tooltip-divider"></div>
      <div class="tt-title">{{ $t('strategy.strategy_chase.text.gate_price_boundary_mode') }}</div>
      <div class="tt-desc">{{ $t('strategy.strategy_chase.tooltip.gate_price_boundary') }}</div>
    </InfoIcon>
  </div>
  <div class="split-inputs-row chase-stop-row">
    <button
      type="button"
      class="toggle-button flex-1 chase-stop-type-btn"
      :disabled="typeLocked"
      :class="{ 'disabled-mode': typeLocked, 'locked-text': typeLocked }"
      @click="cycleStopType"
    >{{ $t(stopType === 'NONE'
      ? 'strategy.strategy_chase.text.none'
      : stopType === 'PRICE'
      ? 'strategy.strategy_chase.text.gate_price_boundary_mode'
      : 'strategy.strategy_chase.text.gate_distance_mode') }}</button>
    <div class="input-wrapper flex-1" :class="{ 'suffix-input': stopType === 'DISTANCE', disabled: stopType === 'NONE', 'disabled-mode': valueLocked, 'locked-text': valueLocked }">
      <input
        autocomplete="off"
        v-number-input
        :type="stopType === 'NONE' ? 'text' : 'number'"
        min="0"
        step="any"
        class="no-border"
        :class="{ 'input-placeholder-centered': stopType === 'NONE' }"
        :value="stopType === 'NONE' ? '' : stopValue"
        :disabled="valueLocked || stopType === 'NONE'"
        :placeholder="stopType === 'NONE' ? $t('strategy.strategy_chase.placeholder.disabled_value') : stopType === 'PRICE' ? $t('strategy.strategy_chase.placeholder.gate_price') : ''"
        @input="emit('update:stopValue', $event.target.value)"
      />
      <span v-if="stopType === 'DISTANCE'" class="suffix">{{ $t('strategy.strategy_chase.text.gate_distance_unit') }}</span>
    </div>
  </div>
  </div>
</template>

<style scoped src="./stop-controls.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
