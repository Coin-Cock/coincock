<script setup>
import { computed, ref } from 'vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import CloseAllSegmented from './CloseAllSegmented.vue'
import { closeAllText as text } from './closeAllConfig'
const props = defineProps({
  rule: Object,
  kind: String,
  number: String,
  lockedUnit: String,
  marketType: String,
  short: Boolean,
})
const emit = defineEmits(['update:rule'])
const thresholdInput = ref(null)
const focusThreshold = (event) => {
  if (!event.target.closest('button')) thresholdInput.value.focus()
}
const update = (key, value) => emit('update:rule', { ...props.rule, [key]: value })
const color = computed(() =>
  props.kind === 'loss' || (props.kind === 'value' && props.short) ? 'text-red' : 'text-green',
)
const comparison = computed(() =>
  text('condition_summary', {
    condition: text(props.rule.condition === '>=' ? 'gte' : 'lte'),
    amount: props.rule.threshold,
    unit: props.rule.unit,
  }),
)
const conversionTip = computed(() => {
  if (props.kind === 'value') return text('conversion_tip', { unit: props.rule.unit })
  const explanation = text('pnl_conversion_tip', {
    unit: props.rule.unit,
    price: text(props.rule.priceType === 'MARK' ? 'mark' : 'last'),
    metric: text(props.kind),
    amount: text(`${props.kind}_amount`),
  })
  return props.marketType === 'SPOT'
    ? `${explanation}\n\n${text('spot_pnl_average_tip')}`
    : explanation
})
</script>
<template>
  <div class="form-row order-entry-aligned-row">
    <div class="form-item-group">
      <label class="closeall-condition-label" :title="`${text(kind)} ${comparison}`">
        <span class="closeall-condition-number">{{ number }}{{ ' ' }}</span
        ><span class="closeall-metric">{{ text(kind) }}</span
        >{{ ' ' }}{{ comparison }}
      </label>
      <div class="input-wrapper prefix-wrapper" @click="focusThreshold">
        <button
          class="prefix-btn"
          type="button"
          @click="update('condition', rule.condition === '>=' ? '<=' : '>=')"
        >
          {{ text(rule.condition === '>=' ? 'gte' : 'lte') }}
        </button>
        <input
          ref="thresholdInput"
          v-number-input
          type="number"
          min="0"
          step="any"
          class="no-border"
          :class="color"
          :value="rule.threshold"
          @input="update('threshold', $event.target.value)"
        />
        <span class="suffix">{{ rule.unit }}</span>
      </div>
    </div>
    <div
      class="form-item-group closeall-filter-right order-entry-aligned-fields"
      :class="{ 'closeall-split': kind !== 'value' }"
    >
      <div class="form-item-group order-entry-field">
        <div class="label-row">
          <label>{{ text('value_unit', { unit: rule.unit }) }}</label
          ><InfoIcon v-if="kind === 'value'" align="right"
            ><div class="tt-desc closeall-conversion-tip">{{ conversionTip }}</div></InfoIcon
          >
        </div>
        <CloseAllSegmented
          :model-value="rule.unit"
          :options="['USDT', 'USDC'].map((value) => ({ value, label: value }))"
          :disabled="Boolean(lockedUnit)"
          @update:model-value="update('unit', $event)"
        />
      </div>
      <div v-if="kind !== 'value'" class="form-item-group order-entry-field">
        <div class="label-row closeall-price-help">
          <InfoIcon align="right"
            ><div class="tt-desc closeall-conversion-tip">{{ conversionTip }}</div></InfoIcon
          >
        </div>
        <button
          type="button"
          class="trail-trigger-price-ref-btn"
          :class="{ 'disabled-mode': marketType === 'SPOT' }"
          :disabled="marketType === 'SPOT'"
          @click="update('priceType', rule.priceType === 'MARK' ? 'LAST' : 'MARK')"
        >
          {{ text(rule.priceType === 'MARK' ? 'mark' : 'last') }}
        </button>
      </div>
    </div>
  </div>
</template>
<style scoped>
.closeall-filter-right {
  min-width: 0;
}
.closeall-filter-right > .form-item-group {
  flex: 1;
  min-width: 0;
  margin-bottom: 0;
}
.closeall-split {
  column-gap: 12px;
}
.closeall-metric {
  color: var(--text-primary);
}
.closeall-price-help {
  justify-content: flex-end;
}
.closeall-conversion-tip {
  white-space: pre-line;
}
</style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
