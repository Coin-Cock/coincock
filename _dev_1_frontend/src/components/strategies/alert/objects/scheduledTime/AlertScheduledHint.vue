<script setup>
defineOptions({ inheritAttrs: false })
</script>

<template>
  <div class="form-item-group alert-scheduled-time-hint-group">
    <div class="alert-scheduled-time-hint order-entry-row-content">
      {{ $t('strategy.strategy_alert.text.scheduled_time_partial_hint') }}
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
