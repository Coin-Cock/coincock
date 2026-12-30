<script setup>
import { getTwitterMonitorTooltipTokenSegmentClass, getTwitterMonitorTooltipTokenSegments } from './twitterMonitorTooltipTokens'

defineProps({
  sharedDeliveryText: { type: String, required: true },
})
</script>

<template>
  <div class="twitter-monitor-budget-notice">
    <p
      v-for="paragraph in [sharedDeliveryText, $t('ui.app.text.twitter_monitor_task_budget_tooltip_individual_usage')]"
      :key="paragraph"
    >
      <template
        v-for="(segment, index) in getTwitterMonitorTooltipTokenSegments(paragraph)"
        :key="index"
      >
        <span v-if="segment.type === 'token'" :class="getTwitterMonitorTooltipTokenSegmentClass(segment)">{{ segment.text }}</span>
        <template v-else>{{ segment.text }}</template>
      </template>
    </p>
  </div>
  <p class="twitter-monitor-budget-notice__warning">
    {{ $t('ui.app.text.twitter_monitor_task_budget_tooltip_warning') }}
  </p>
</template>

<style scoped>
.twitter-monitor-budget-notice {
  display: grid;
  gap: 6px;
  padding: 8px 10px;
  border: 1px solid var(--tooltip-muted-border);
  border-radius: 6px;
  background: color-mix(in srgb, #000 72%, var(--tooltip-bg));
  color: var(--tooltip-text-primary);
}

.twitter-monitor-budget-notice p,
.twitter-monitor-budget-notice__warning {
  margin: 0;
}

.twitter-monitor-budget-notice__warning {
  color: #ef4444;
  font-weight: 700;
}

[data-theme='light'] .twitter-monitor-budget-notice {
  background: var(--tooltip-muted-bg);
}

[data-theme='light'] .twitter-monitor-budget-notice__warning {
  color: #b91c1c;
}
</style>

<style scoped src="./twitter-monitor-tooltip-tokens.css"></style>
