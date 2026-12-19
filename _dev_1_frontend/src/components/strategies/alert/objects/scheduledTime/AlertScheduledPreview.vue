<script setup>
import { toRefs } from 'vue'

defineOptions({ inheritAttrs: false })

const props = defineProps([
  'isScheduledTimeExpired',
  'scheduledTimePreview',
  'scheduledTimeZoneLabel',
])

const { isScheduledTimeExpired, scheduledTimePreview, scheduledTimeZoneLabel } = toRefs(props)
</script>

<template>
  <div class="label-row order-entry-row-label">
    <label
      >{{ $t('strategy.strategy_alert.text.trigger_time') }} [{{ scheduledTimeZoneLabel }}]</label
    >
  </div>
  <div class="input-wrapper read-only-wrapper">
    <span
      class="price-value scheduled-time-preview"
      :class="{ 'expired-warning': isScheduledTimeExpired }"
      >{{ scheduledTimePreview }}</span
    >
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
