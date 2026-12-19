<script setup>
import { computed } from 'vue'
import { fmtVal, getActionLabel } from '@/components/tasks/taskDisplayFormatters'
import TaskCard_Detail_LimitInExchange from './TaskCard_Detail_LimitInExchange.vue'
import TaskCard_Detail_PMLimit from './TaskCard_Detail_PMLimit.vue'
import TaskCard_Detail_Chase from './TaskCard_Detail_Chase.vue'

const props = defineProps({ task: { type: Object, required: true } })
const orderDetail = computed(() => {
  if (props.task.strategy_name === 'chase') return TaskCard_Detail_Chase
  if (props.task.strategy_name === 'limit_in_exchange') {
    return props.task.params.marketType === 'PM' ? TaskCard_Detail_PMLimit : TaskCard_Detail_LimitInExchange
  }
  return null
})
const progressKey = computed(() => {
  if (props.task.status === 'COMPLETED') return 'strategy.instant.submitted'
  if (props.task.status === 'FAILED') return 'strategy.instant.failed'
  if (props.task.status === 'CANCELLED') return 'strategy.instant.cancelled'
  if (props.task.status === 'WAITING' && !props.task.instant_state) return 'strategy.instant.waiting'
  return 'strategy.instant.submitting'
})
</script>

<template>
  <component :is="orderDetail" v-if="orderDetail" :task="task">
    <template #progress><span>{{ $t(progressKey) }}</span></template>
  </component>
  <template v-else>
  <div class="info-row">
    <div class="info-item"><strong>{{ $t('ui.task_card.text.value_label') }}</strong><span>{{ fmtVal(task.params) }}</span></div>
    <div class="info-item"><strong>{{ $t('ui.task_card.text.intention') }}</strong><span>{{ getActionLabel(task.params) }}</span></div>
  </div>
  <div class="info-row">
    <div class="info-item"><strong>{{ $t('ui.task_card.text.schedule') }}</strong><span>{{ $t(progressKey) }}</span></div>
  </div>
  </template>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
