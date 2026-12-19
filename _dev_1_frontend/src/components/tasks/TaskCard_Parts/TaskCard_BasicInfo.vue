<script setup>
const props = defineProps({
  task: { type: Object, required: true },
  taskPairParts: {
    type: Object,
    default: () => ({ base: '--', quote: '' }),
  },
  taskPairSeparator: { type: String, default: '-' },
  taskMarketTagText: { type: String, default: '' },
  taskPairBaseClass: { type: String, default: '' },
  taskPairLabelKey: { type: String, default: 'ui.task_card.text.trading_pair' },
  flipParamSummary: { type: String, default: '' },
})
</script>

<template>
  <div class="info-row">
    <div class="info-item">
      <strong>{{ $t(taskPairLabelKey) }}</strong>
      <span>
        <span :class="taskPairBaseClass">{{ taskPairParts.base }}</span>
        <span v-if="taskPairParts.quote">{{ taskPairSeparator }}{{ taskPairParts.quote }}</span>
        <span class="task-subtext" style="margin-left: 6px">{{ taskMarketTagText }}</span>
        <span v-if="task.strategy_name === 'flip'" class="task-subtext" style="margin-left: 4px">
          {{ flipParamSummary }}
        </span>
      </span>
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.account') }}</strong>
      <span>{{ task.params?.account_desc || task.params?.account || task.account || '--' }}</span>
    </div>
  </div>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
