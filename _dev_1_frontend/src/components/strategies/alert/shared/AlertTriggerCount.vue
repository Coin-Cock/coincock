<script setup>
import { inject } from 'vue'
import { ALERT_TRIGGER_COUNT_CONTEXT } from './alertTriggerCount'

defineProps({ lockClass: [Object, Array, String], softLocked: Boolean })
const { isCustom, mode, locked, value, cycle, input } = inject(ALERT_TRIGGER_COUNT_CONTEXT)
</script>

<template>
  <div v-if="isCustom" class="input-wrapper suffix-input alert-trigger-count-custom">
    <input :value="value" @input="input" type="text" inputmode="text" autocomplete="off"
      class="no-border" :aria-label="$t('strategy.strategy_alert.text.number_of_triggers')" />
    <button type="button" class="inline-suffix-btn" @click="cycle">{{ $t('strategy.strategy_alert.text.trigger_count_custom') }}</button>
  </div>
  <button v-else type="button" class="toggle-button alert-trigger-count-btn"
    :class="[lockClass, { 'alert-trigger-count-btn-soft-locked': softLocked }]"
    :disabled="locked" @click="cycle">
    {{ $t(`strategy.strategy_alert.text.${mode === 'ONCE' ? 'trigger_count_once' : 'trigger_count_unlimited'}`) }}
  </button>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
