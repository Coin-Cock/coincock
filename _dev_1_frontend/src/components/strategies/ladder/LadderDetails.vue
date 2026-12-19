<script setup>
import { computed } from 'vue'
import { fmtVal, fmtPrice, getActionLabel } from '@/components/tasks/taskDisplayFormatters'
import { getLimitInExchangeProgress } from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_LimitInExchange.helpers'
import { ladderText as text } from './useLadderForm'
import LadderBanner from './LadderBanner.vue'
const props = defineProps({ task: { type: Object, required: true } })
const stats = computed(() => props.task.realtime_stats || {})
const running = computed(() => ['RUNNING', 'SETTLING'].includes(props.task.status))
const price = (value) => Number(value) > 0 ? fmtPrice(Number(value) * (props.task.params.marketType === 'PM' ? 100 : 1)) : '--'
const terminalTask = computed(() => props.task.params.marketType === 'PM' ? {
  ...props.task,
  params: { ...props.task.params, symbol: text('shares'), triggerPrice: Number(props.task.params.triggerPrice || 0) * 100 },
  realtime_stats: { ...stats.value, filled_price: Number(stats.value.filled_price || 0) * 100,
    limit_price: Number(stats.value.limit_price || 0) * 100, trigger_price: Number(stats.value.trigger_price || 0) * 100,
    current_price: Number(stats.value.current_price || 0) * 100 },
} : props.task)
</script>
<template>
  <div class="info-row">
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.value_label') }}</strong>
      <span>{{ fmtVal(task.params) }}<span class="task-subtext" style="margin-left: 8px">{{ text(task.params.postOnly ? 'post_only_card' : 'gtc') }}</span></span>
    </div>
    <div class="info-item"><strong>{{ $t('ui.task_card.text.intention') }}</strong><span>{{ getActionLabel(task.params) }}</span></div>
  </div>
  <div class="info-row">
    <div class="info-item"><strong>{{ text('range_label') }}</strong><span>{{ text('range_value', { min: price(task.params.minPrice), max: price(task.params.maxPrice) }) }}</span></div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.schedule') }}</strong>
      <span v-if="running">{{ text('progress_before') }} <span class="ladder-completed">{{ stats.completed_count || 0 }}</span> {{ text('progress_after', { total: stats.order_count || 0, price: price(stats.filled_price) }) }}</span>
      <span v-else v-html="getLimitInExchangeProgress(terminalTask)"></span>
    </div>
  </div>
  <LadderBanner :task="task" />
</template>
<style scoped src="@/assets/styles/tasklist.css"></style>
<style scoped>
.ladder-completed { color: var(--accent-gold); }
</style>
