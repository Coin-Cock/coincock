<script setup>
import { computed } from 'vue'
import CloseAllDetails from '@/components/strategies/closeall/CloseAllDetails.vue'
import LadderDetails from '@/components/strategies/ladder/LadderDetails.vue'
import TaskCard_Detail_Instant from './TaskCard_StrategyDetails/TaskCard_Detail_Instant.vue'
import TaskCard_Detail_Wick from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_Wick.vue'
import TaskCard_Detail_Strangle from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_Strangle.vue'
import TaskCard_Detail_Trail from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_Trail.vue'
import TaskCard_Detail_BTD from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_BTD.vue'
import TaskCard_Detail_LimitInExchange from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_LimitInExchange.vue'
import TaskCard_Detail_Cond from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_Cond.vue'
import TaskCard_Detail_ControlProcess from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_ControlProcess.vue'
import TaskCard_Detail_ManualEntry from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_ManualEntry.vue'
import TaskCard_Detail_ManualExit from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_ManualExit.vue'
import TaskCard_Detail_Signal from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_Signal.vue'
import TaskCard_Detail_BreakEven from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_BreakEven.vue'
import TaskCard_Detail_Flip from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_Flip.vue'
import TaskCard_Detail_Twap from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_Twap.vue'
import TaskCard_Detail_Twbp from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_Twbp.vue'
import TaskCard_Detail_Chase from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_Chase.vue'
import TaskCard_Detail_Alert from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_Alert.vue'
import TaskCard_Detail_PMLimit from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_PMLimit.vue'

const props = defineProps({
  task: { type: Object, required: true },
  allTasks: { type: Object, default: () => ({}) },
})

const strategyComponentMap = {
  closeall: CloseAllDetails,
  ladder: LadderDetails,
  wick: TaskCard_Detail_Wick,
  strangle: TaskCard_Detail_Strangle,
  trail: TaskCard_Detail_Trail,
  btd: TaskCard_Detail_BTD,
  limit_in_exchange: TaskCard_Detail_LimitInExchange,
  cond: TaskCard_Detail_Cond,
  controlprocess: TaskCard_Detail_ControlProcess,
  manual_entry: TaskCard_Detail_ManualEntry,
  manual_exit: TaskCard_Detail_ManualExit,
  signal: TaskCard_Detail_Signal,
  break_even: TaskCard_Detail_BreakEven,
  flip: TaskCard_Detail_Flip,
  twap: TaskCard_Detail_Twap,
  pm_twap: TaskCard_Detail_Twap,
  twbp: TaskCard_Detail_Twbp,
  pm_twbp: TaskCard_Detail_Twbp,
  chase: TaskCard_Detail_Chase,
  alert: TaskCard_Detail_Alert,
}

const normalizeUpperText = (value) => String(value ?? '').trim().toUpperCase()

const isPredictionMarketTask = (task) => {
  const params = task?.params && typeof task.params === 'object' ? task.params : {}
  const marketType = normalizeUpperText(params.marketType || params.market_type || task?.marketType || task?.market_type)
  return marketType === 'PM' || marketType === 'PREDICTION_MARKET'
}

const resolvedComponent = computed(() => {
  if (props.task?.params?.instant === true) return TaskCard_Detail_Instant
  const strategyName = String(props.task?.strategy_name || '').trim()
  if (strategyName === 'limit_in_exchange' && isPredictionMarketTask(props.task)) {
    return TaskCard_Detail_PMLimit
  }
  return strategyComponentMap[strategyName] || null
})

const resolvedDetailProps = computed(() => {
  const baseProps = { task: props.task }
  const strategyName = String(props.task?.strategy_name || '').trim()
  return ['alert', 'signal'].includes(strategyName)
    ? { ...baseProps, allTasks: props.allTasks }
    : baseProps
})
</script>

<template>
  <component :is="resolvedComponent" v-if="resolvedComponent" v-bind="resolvedDetailProps" />
</template>
