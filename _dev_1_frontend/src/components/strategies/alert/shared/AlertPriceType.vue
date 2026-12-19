<script setup>
import { toRefs } from 'vue'

defineOptions({ inheritAttrs: false })

const props = defineProps(['alertCanTogglePriceType', 'alertCyclePriceType', 'alertPriceTypeLabel'])

const { alertCanTogglePriceType, alertCyclePriceType, alertPriceTypeLabel } = toRefs(props)
</script>

<template>
  <div class="sub-setting order-entry-field flex-1">
    <label>{{ $t('strategy.strategy_alert.text.price_type') }}</label>
    <button
      class="toggle-btn-rect alert-price-type-btn"
      :class="{ 'disabled-mode': !alertCanTogglePriceType }"
      :disabled="!alertCanTogglePriceType"
      @click="alertCyclePriceType"
    >
      {{ alertPriceTypeLabel }}
    </button>
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
