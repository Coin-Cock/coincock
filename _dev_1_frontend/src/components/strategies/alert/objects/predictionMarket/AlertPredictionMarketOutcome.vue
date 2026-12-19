<script setup>
import { toRefs } from 'vue'

defineOptions({ inheritAttrs: false })

const props = defineProps(['alertPmOutcomeLabels'])

const { alertPmOutcomeLabels } = toRefs(props)

const pmOutcomeSide = defineModel('pmOutcomeSide')
</script>

<template>
  <div class="form-item-group" :class="$attrs.class">
    <label>{{ $t('strategy.strategy_alert.label.outcome_direction') }}</label>
    <div class="segmented-control market-type-control pm-outcome-control disabled-mode">
      <input
        autocomplete="off"
        type="radio"
        id="pm-outcome-yes"
        value="YES"
        v-model="pmOutcomeSide"
        disabled
      />
      <label for="pm-outcome-yes">{{ alertPmOutcomeLabels.left }}</label>
      <input
        autocomplete="off"
        type="radio"
        id="pm-outcome-no"
        value="NO"
        v-model="pmOutcomeSide"
        disabled
      />
      <label for="pm-outcome-no">{{ alertPmOutcomeLabels.right }}</label>
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
