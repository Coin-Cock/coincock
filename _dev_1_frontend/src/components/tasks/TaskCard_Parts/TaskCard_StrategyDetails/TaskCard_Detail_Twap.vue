<script setup>
import {
  fmtVal,
  formatDuration,
  getActionLabel,
  getModeLabel,
} from '@/components/tasks/taskDisplayFormatters'
import {
  getTwapLabel,
  getTwapProgressText,
  getTwapSmartAmountText,
  getTwapSmartProgressText,
  getTwapWaitingProgress,
} from './TaskCard_Detail_Twap.helpers'
import {
  formatPmAmountShares,
  getPmMarketExecutionText,
  getPmTaskAccountText,
  getPmTaskIntentText,
  getPmTaskMarketDisplay,
  isPredictionMarketTask,
} from './TaskCard_Detail_PM.helpers'
import TaskCard_Detail_PMMarketCopyButton from './TaskCard_Detail_PMMarketCopyButton.vue'

const props = defineProps({
  task: { type: Object, required: true },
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
        <strong>{{ $t('ui.task_card.text.pm_value') }}</strong>
        <span>
          {{ formatPmAmountShares(task) }}
          <span class="task-subtext" style="margin-left: 6px">{{ getPmMarketExecutionText() }}</span>
        </span>
      </div>
      <div class="info-item">
        <strong>{{ $t('ui.task_card.text.intention') }}</strong>
        <span>{{ getPmTaskIntentText(task) }}</span>
      </div>
    </div>

    <div class="info-row">
      <div class="info-item">
        <strong>{{ getTwapLabel(task) }}</strong>
        <span v-if="task.status === 'WAITING'"
          >{{ formatDuration(task.params?.duration) }}
          <span
            v-if="parseFloat(task.params?.delayHours) > 0"
            class="task-subtext"
            style="margin-left: 4px; font-size: 11px; opacity: 0.7"
          >
            {{ $t('ui.task_card.text.delayed_start') }}
            {{ formatDuration(task.params.delayHours) }})
          </span>
        </span>
        <span v-else-if="task.params?.isSmartSplit">{{ getTwapSmartAmountText(task) }}</span>
        <span v-else
          >{{ $t('ui.task_card.text.point') }} {{ task.params?.orderCount }}
          {{ $t('ui.task_card.text.times_total') }}
          {{ formatDuration(task.params?.duration) }}
          <span
            v-if="parseFloat(task.params?.delayHours) > 0"
            class="task-subtext"
            style="margin-left: 4px; font-size: 11px; opacity: 0.7"
          >
            {{ $t('ui.task_card.text.delayed_start') }}
            {{ formatDuration(task.params.delayHours) }})
          </span>
        </span>
      </div>
      <div class="info-item">
        <strong>{{ $t('ui.task_card.text.schedule') }}</strong
        ><span v-if="task.params?.isSmartSplit && task.status === 'RUNNING'" style="font-size: inherit"
          >{{ getTwapSmartProgressText(task) }}</span
        ><span
          v-else-if="task.status === 'WAITING'"
          style="font-size: inherit"
          v-html="getTwapWaitingProgress(task, Date.now())"
        ></span>
        <span v-else style="font-size: inherit" v-html="getTwapProgressText(task)"></span>
      </div>
    </div>
  </template>

  <template v-else>
  <div class="info-row">
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.value_label') }}</strong>
      <span>
        {{ fmtVal(task.params) }}
        <span class="task-subtext" style="margin-left: 10px">
          {{ getModeLabel(task.params) }}
        </span>
      </span>
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.intention') }}</strong>
      <span>{{ getActionLabel(task.params) }}</span>
    </div>
  </div>

  <div class="info-row">
    <div class="info-item">
      <strong>{{ getTwapLabel(task) }}</strong
      ><span v-if="task.status === 'WAITING'"
        >{{ formatDuration(task.params?.duration) }}
        <span
          v-if="parseFloat(task.params?.delayHours) > 0"
          class="task-subtext"
          style="margin-left: 4px; font-size: 11px; opacity: 0.7"
        >
          {{ $t('ui.task_card.text.delayed_start') }}
          {{ formatDuration(task.params.delayHours) }})
        </span> </span
      ><span v-else-if="task.params?.isSmartSplit">{{ getTwapSmartAmountText(task) }}</span
      ><span v-else
        >{{ $t('ui.task_card.text.point') }} {{ task.params?.orderCount }}
        {{ $t('ui.task_card.text.times_total') }}
        {{ formatDuration(task.params?.duration) }}
        <span
          v-if="parseFloat(task.params?.delayHours) > 0"
          class="task-subtext"
          style="margin-left: 4px; font-size: 11px; opacity: 0.7"
        >
          {{ $t('ui.task_card.text.delayed_start') }}
          {{ formatDuration(task.params.delayHours) }})
        </span>
      </span>
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.schedule') }}</strong
      ><span v-if="task.params?.isSmartSplit && task.status === 'RUNNING'" style="font-size: inherit"
        >{{ getTwapSmartProgressText(task) }}</span
      ><span
        v-else-if="task.status === 'WAITING'"
        style="font-size: inherit"
        v-html="getTwapWaitingProgress(task, Date.now())"
      ></span
      ><span v-else style="font-size: inherit" v-html="getTwapProgressText(task)"></span>
    </div>
  </div>
  </template>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
