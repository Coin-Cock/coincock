<script setup>
import { toRefs } from 'vue'

defineOptions({ inheritAttrs: false })

const props = defineProps(['alertTimerFirstTriggerPreview'])

const { alertTimerFirstTriggerPreview } = toRefs(props)
</script>

<template>
  <div class="label-row order-entry-row-label">
    <label>{{ $t('strategy.strategy_alert.text.first_trigger') }}</label>
  </div>
  <div class="input-wrapper read-only-wrapper">
    <span class="price-value scheduled-time-preview">{{ alertTimerFirstTriggerPreview }}</span>
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
