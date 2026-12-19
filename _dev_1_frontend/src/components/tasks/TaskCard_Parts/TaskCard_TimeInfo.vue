<script setup>
import { computed } from 'vue'
import { useSharedNowTicker } from './TaskCard_StrategyDetails/useSharedNowTicker'
import { fmtTime, getEndTimeInfo, isTwapStrategy, isTwbpStrategy } from './TaskCard_TimeInfo.helpers'

const props = defineProps({
  task: { type: Object, required: true },
})

const nowTs = useSharedNowTicker()
const endTimeInfo = computed(() => getEndTimeInfo(props.task, nowTs.value))
</script>

<template>
  <div class="info-row time-row">
    <div class="info-item task-card-end-time-item">
      <strong v-if="isTwapStrategy(task) && task.status === 'WAITING'">{{
        $t('ui.task_card.text.order_time')
      }}</strong
      ><strong v-else-if="isTwbpStrategy(task) && task.status === 'WAITING'">{{
        $t('ui.task_card.text.order_time')
      }}</strong
      ><strong v-else>{{ $t('ui.task_card.text.start_time') }}</strong
      ><span>{{ fmtTime(task.start_time || task.creation_time) }}</span>
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.end_time') }}</strong
      ><span class="task-card-end-time">
        <span :class="{ 'task-card-end-time--error': endTimeInfo.isError }">{{ endTimeInfo.dateTime }}</span>
        <span
          v-if="endTimeInfo.countdown"
          class="task-card-end-time-countdown"
          :class="{ 'task-card-end-time-countdown--help': endTimeInfo.countdownTooltipKey }"
          :title="endTimeInfo.countdownTooltipKey ? $t(endTimeInfo.countdownTooltipKey) : undefined"
        >
          <svg
            aria-hidden="true"
            fill="none"
            focusable="false"
            viewBox="0 0 16 16"
            xmlns="http://www.w3.org/2000/svg"
          >
            <path d="M4 2.25h8M4 13.75h8M5 2.25c0 2.85 1.2 4.05 3 5.75-1.8 1.7-3 2.9-3 5.75M11 2.25c0 2.85-1.2 4.05-3 5.75 1.8 1.7 3 2.9 3 5.75" />
          </svg>
          <span>{{ endTimeInfo.countdown }}</span>
        </span>
      </span>
    </div>
  </div>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
<style scoped>
.task-card-end-time > .task-card-end-time--error {
  color: var(--accent-red);
}
</style>
