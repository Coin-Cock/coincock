<script setup>
import { tGlobal } from '@/i18n'
import {
  fmtVal,
  getActionLabel,
  getModeLabel,
} from '@/components/tasks/taskDisplayFormatters'
import {
  getTrailActivationText,
  getTrailRunningText,
  getTrailStaticText,
  getTrailWaitingText,
} from './TaskCard_Detail_Trail.helpers'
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

const isTrailBybitExchangeTask = (task) => {
  if (task?.strategy_name !== 'trail') return false
  const params = task?.params || {}
  const venue = String(params.executionVenue || params.execution_venue || '')
    .trim()
    .toUpperCase()
  if (venue !== 'EXCHANGE') return false
  const exchangeHint = String(
    params.exchange || params.exchange_id || params.exchangeId || params.account_desc || '',
  )
    .trim()
    .toLowerCase()
  return exchangeHint.includes('bybit')
}

const getTrailValueText = (task) => {
  if (!isTrailBybitExchangeTask(task)) return fmtVal(task.params)
  return tGlobal('ui.task_card.text.full_position_quantity')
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
        <span>{{ getPmTaskIntentText(props.task) }}</span>
      </div>
    </div>

    <div class="info-row">
      <div class="info-item left-col-fix">
        <strong>{{ $t('ui.task_card.text.activation') }}</strong
        ><span v-html="getTrailActivationText(props.task)"></span>
      </div>
      <div class="info-item right-col-fix">
        <strong>{{ $t('ui.task_card.text.schedule') }}</strong
        ><span
          v-if="props.task.status === 'RUNNING'"
          style="font-size: inherit"
          v-html="getTrailRunningText(props.task)"
        ></span
        ><span
          v-else-if="['WAITING', 'EX_WAITING'].includes(props.task.status)"
          style="font-size: inherit"
          v-html="getTrailWaitingText(props.task)"
        ></span
        ><span v-else style="font-size: inherit" v-html="getTrailStaticText(props.task)"></span>
      </div>
    </div>
  </template>

  <template v-else>
  <div class="info-row">
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.value_label') }}</strong
      ><span
        >{{ getTrailValueText(props.task)
        }}<span class="task-subtext" style="margin-left: 12px">{{
          getModeLabel(props.task.params)
        }}</span></span
      >
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.intention') }}</strong
      ><span>{{ getActionLabel(props.task.params) }}</span>
    </div>
  </div>

  <div class="info-row">
    <div class="info-item left-col-fix">
      <strong>{{ $t('ui.task_card.text.activation') }}</strong
      ><span v-html="getTrailActivationText(props.task)"></span>
    </div>
    <div class="info-item right-col-fix">
      <strong>{{ $t('ui.task_card.text.schedule') }}</strong
      ><span
        v-if="props.task.status === 'RUNNING'"
        style="font-size: inherit"
        v-html="getTrailRunningText(props.task)"
      ></span
      ><span
        v-else-if="['WAITING', 'EX_WAITING'].includes(props.task.status)"
        style="font-size: inherit"
        v-html="getTrailWaitingText(props.task)"
      ></span
      ><span v-else style="font-size: inherit" v-html="getTrailStaticText(props.task)"></span>
    </div>
  </div>
  </template>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
