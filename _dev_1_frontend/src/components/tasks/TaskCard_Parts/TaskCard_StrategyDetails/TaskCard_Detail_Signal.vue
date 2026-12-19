<script setup>
import { getActionLabel } from '@/components/tasks/taskDisplayFormatters'
import {
  getSignalConditionText,
  getSignalMethodText,
  getSignalRightText,
  getSignalSourceIdText,
  getSignalSourceTitleText,
  getSignalValueText,
} from './TaskCard_Detail_Signal.helpers'
import {
  formatPmAmountShares,
  getPmMarketExecutionText,
  getPmTaskAccountText,
  getPmTaskIntentText,
  getPmTaskMarketDisplay,
  isPredictionMarketTask,
} from './TaskCard_Detail_PM.helpers'
import TaskCard_Detail_PMMarketCopyButton from './TaskCard_Detail_PMMarketCopyButton.vue'

defineProps({
  task: { type: Object, required: true },
  allTasks: { type: Object, default: () => ({}) },
})
</script>

<template>
  <template v-if="isPredictionMarketTask(task)">
    <div class="info-row">
      <div class="info-item">
        <strong>{{ $t('ui.task_card.text.specific_market') }}</strong>
        <TaskCard_Detail_PMMarketCopyButton :task="task" />
        <span>{{ getPmTaskMarketDisplay(task) }}</span>
      </div>
      <div class="info-item">
        <strong>{{ $t('ui.task_card.text.account') }}</strong>
        <span>{{ getPmTaskAccountText(task) }}</span>
      </div>
    </div>

    <div class="info-row">
      <div class="info-item">
        <strong>{{ $t('ui.task_card.text.single_order_value') }}</strong>
        <span>
          {{ formatPmAmountShares(task) }}
          <span class="task-subtext" style="margin-left: 6px">{{ getPmMarketExecutionText() }}</span>
        </span>
      </div>
      <div class="info-item right-col-fix">
        <strong>{{ $t('ui.task_card.text.intention') }}</strong>
        <span>{{ getPmTaskIntentText(task) }}</span>
      </div>
    </div>

    <div class="info-row">
      <div class="info-item left-col-fix">
        <strong style="white-space: nowrap; margin-right: 4px">{{
          $t('ui.task_card.text.signal_source_id')
        }}</strong>
        <span class="times-font text-ellipsis" :title="getSignalSourceTitleText(task, allTasks)">
          {{ getSignalSourceIdText(task) }}
          <span class="task-subtext" style="margin-left: 6px">{{ getSignalConditionText(task, allTasks) }}</span>
        </span>
      </div>
      <div class="info-item right-col-fix">
        <strong>{{ $t('ui.task_card.text.schedule') }}</strong>
        <span v-html="getSignalRightText(task)"></span>
      </div>
    </div>
  </template>

  <template v-else>
  <div class="info-row">
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.single_order_value') }}</strong>
      <span>
        {{ getSignalValueText(task.params) }}
        <span class="task-subtext" style="margin-left: 10px">
          {{ getSignalMethodText(task.params) }}
        </span>
      </span>
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.intention') }}</strong>
      <span>{{ getActionLabel(task.params) }}</span>
    </div>
  </div>

  <div class="info-row">
    <div class="info-item left-col-fix">
      <strong style="white-space: nowrap; margin-right: 4px">{{
        $t('ui.task_card.text.signal_source_id')
      }}</strong
      ><span
        class="times-font text-ellipsis"
        :title="getSignalSourceTitleText(task, allTasks)"
        >{{ getSignalSourceIdText(task)
        }}<span class="task-subtext" style="margin-left: 6px">{{
          getSignalConditionText(task, allTasks)
        }}</span></span
      >
    </div>
    <div class="info-item right-col-fix">
      <strong>{{ $t('ui.task_card.text.schedule') }}</strong
      ><span v-html="getSignalRightText(task)"></span>
    </div>
  </div>
  </template>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
