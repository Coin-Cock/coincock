<script setup>
import { tGlobal } from '@/i18n'
import {
  fmtPrice,
  fmtVal,
  formatDuration,
  getActionLabel,
  getModeLabel,
} from '@/components/tasks/taskDisplayFormatters'
import {
  getTwbpLabel,
  getTwbpProgressText,
  getTwbpSmartAmountText,
  getTwbpSmartProgressText,
  getTwbpWaitingProgress,
} from './TaskCard_Detail_Twbp.helpers'
import {
  formatPmAmountShares,
  formatPmPriceRangeText,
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

const getTwbpRangeSubText = (task) => {
  if (!['twbp', 'pm_twbp'].includes(String(task?.strategy_name || '').trim().toLowerCase())) return ''
  const params = task?.params || {}
  const lowerRaw = params.priceRangeLower ?? params.price_range_lower
  const upperRaw = params.priceRangeUpper ?? params.price_range_upper
  const lower = Number(lowerRaw)
  const upper = Number(upperRaw)
  if (!Number.isFinite(lower) || !Number.isFinite(upper)) return ''
  return tGlobal('ui.task_card.text.range_param0_tilde_param1', {
    p0: fmtPrice(lower),
    p1: fmtPrice(upper),
  })
}
</script>

<template>
  <template v-if="isPredictionMarketTask(props.task)">
    <div class="info-row">
      <div class="info-item">
        <strong>{{ $t('ui.task_card.text.specific_market') }}</strong>
        <TaskCard_Detail_PMMarketCopyButton :task="props.task" />
        <span>{{ getPmTaskMarketDisplay(props.task) }}</span>
      </div>
      <div class="info-item">
        <strong>{{ $t('ui.task_card.text.account') }}</strong>
        <span>{{ getPmTaskAccountText(props.task) }}</span>
      </div>
    </div>

    <div class="info-row">
      <div class="info-item">
        <strong>{{ $t('ui.task_card.text.pm_value') }}</strong>
        <span>
          {{ formatPmAmountShares(props.task) }}
          <span class="task-subtext" style="margin-left: 6px">{{ getPmMarketExecutionText() }}</span>
        </span>
      </div>
      <div class="info-item">
        <strong>{{ $t('ui.task_card.text.intention') }}</strong>
        <span>
          {{ getPmTaskIntentText(props.task) }}
          <span class="task-subtext" style="margin-left: 8px">
            {{ formatPmPriceRangeText(props.task) }}
          </span>
        </span>
      </div>
    </div>

    <div class="info-row">
      <div class="info-item">
        <strong>{{ getTwbpLabel(props.task) }}</strong>
        <span v-if="props.task.status === 'WAITING'"
          >{{ formatDuration(props.task.params?.duration) }}
          <span
            v-if="parseFloat(props.task.params?.delayHours) > 0"
            class="task-subtext"
            style="margin-left: 4px; font-size: 11px; opacity: 0.7"
          >
            {{ $t('ui.task_card.text.delayed_start') }}
            {{ formatDuration(props.task.params.delayHours) }})
          </span>
        </span>
        <span v-else-if="props.task.params?.isSmartSplit">{{
          getTwbpSmartAmountText(props.task)
        }}</span>
        <span v-else
          >{{ $t('ui.task_card.text.point') }} {{ props.task.params?.orderCount }}
          {{ $t('ui.task_card.text.times_total') }}
          {{ formatDuration(props.task.params?.duration) }}
          <span
            v-if="parseFloat(props.task.params?.delayHours) > 0"
            class="task-subtext"
            style="margin-left: 4px; font-size: 11px; opacity: 0.7"
          >
            {{ $t('ui.task_card.text.delayed_start') }}
            {{ formatDuration(props.task.params.delayHours) }})
          </span>
        </span>
      </div>
      <div class="info-item">
        <strong>{{ $t('ui.task_card.text.schedule') }}</strong
        ><span
          v-if="props.task.params?.isSmartSplit && props.task.status === 'RUNNING'"
          style="font-size: inherit"
          >{{ getTwbpSmartProgressText(props.task) }}</span
        >
        <span
          v-else-if="props.task.status === 'WAITING'"
          style="font-size: inherit"
          v-html="getTwbpWaitingProgress(props.task, Date.now())"
        ></span>
        <span v-else style="font-size: inherit" v-html="getTwbpProgressText(props.task)"></span>
      </div>
    </div>
  </template>

  <template v-else>
  <div class="info-row">
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.value_label') }}</strong>
      <span>
        {{ fmtVal(props.task.params) }}
        <span class="task-subtext" style="margin-left: 10px">
          {{ getModeLabel(props.task.params) }}
        </span>
      </span>
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.intention') }}</strong>
      <span>
        {{ getActionLabel(props.task.params) }}
        <span v-if="getTwbpRangeSubText(props.task)" class="task-subtext" style="margin-left: 8px">
          {{ getTwbpRangeSubText(props.task) }}
        </span>
      </span>
    </div>
  </div>

  <div class="info-row">
    <div class="info-item">
      <strong>{{ getTwbpLabel(props.task) }}</strong
      ><span v-if="props.task.status === 'WAITING'"
        >{{ formatDuration(props.task.params?.duration) }}
        <span
          v-if="parseFloat(props.task.params?.delayHours) > 0"
          class="task-subtext"
          style="margin-left: 4px; font-size: 11px; opacity: 0.7"
        >
          {{ $t('ui.task_card.text.delayed_start') }}
          {{ formatDuration(props.task.params.delayHours) }})
        </span> </span
      ><span v-else-if="props.task.params?.isSmartSplit">{{
        getTwbpSmartAmountText(props.task)
      }}</span
      ><span v-else
        >{{ $t('ui.task_card.text.point') }} {{ props.task.params?.orderCount }}
        {{ $t('ui.task_card.text.times_total') }}
        {{ formatDuration(props.task.params?.duration) }}
        <span
          v-if="parseFloat(props.task.params?.delayHours) > 0"
          class="task-subtext"
          style="margin-left: 4px; font-size: 11px; opacity: 0.7"
        >
          {{ $t('ui.task_card.text.delayed_start') }}
          {{ formatDuration(props.task.params.delayHours) }})
        </span>
      </span>
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.schedule') }}</strong
      ><span
        v-if="props.task.params?.isSmartSplit && props.task.status === 'RUNNING'"
        style="font-size: inherit"
        >{{ getTwbpSmartProgressText(props.task) }}</span
      ><span
        v-else-if="props.task.status === 'WAITING'"
        style="font-size: inherit"
        v-html="getTwbpWaitingProgress(props.task, Date.now())"
      ></span
      ><span v-else style="font-size: inherit" v-html="getTwbpProgressText(props.task)"></span>
    </div>
  </div>
  </template>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
