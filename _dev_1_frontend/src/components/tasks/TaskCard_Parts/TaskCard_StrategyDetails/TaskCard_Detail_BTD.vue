<script setup>
import {
  fmtVal,
} from '@/components/tasks/taskDisplayFormatters'
import {
  getBTDActivationText,
  getBTDRunningText,
  getBTDStaticText,
  getBTDWaitingText,
  getBTDModeLabel,
  getBTDIntentText,
} from './TaskCard_Detail_BTD.helpers'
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

const getBTDValueText = (task) => fmtVal(task.params)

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
          <span class="task-subtext" style="margin-left: 6px">{{ props.task.params.executionMethod === 'DYNAMIC' ? getBTDModeLabel(props.task) : getPmMarketExecutionText() }}</span>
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
        ><span v-html="getBTDActivationText(props.task)"></span>
      </div>
      <div class="info-item right-col-fix">
        <strong>{{ $t('ui.task_card.text.schedule') }}</strong
        ><span
          v-if="props.task.status === 'RUNNING'"
          style="font-size: inherit"
          v-html="getBTDRunningText(props.task)"
        ></span
        ><span
          v-else-if="props.task.status === 'WAITING'"
          style="font-size: inherit"
          v-html="getBTDWaitingText(props.task)"
        ></span
        ><span v-else style="font-size: inherit" v-html="getBTDStaticText(props.task)"></span>
      </div>
    </div>
  </template>

  <template v-else>
  <div class="info-row">
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.value_label') }}</strong
      ><span
        >{{ getBTDValueText(props.task)
        }}<span class="task-subtext" style="margin-left: 12px">{{
          getBTDModeLabel(props.task)
        }}</span></span
      >
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.intention') }}</strong
      ><span>{{ getBTDIntentText(props.task) }}</span>
    </div>
  </div>

  <div class="info-row">
    <div class="info-item left-col-fix">
      <strong>{{ $t('ui.task_card.text.activation') }}</strong
      ><span v-html="getBTDActivationText(props.task)"></span>
    </div>
    <div class="info-item right-col-fix">
      <strong>{{ $t('ui.task_card.text.schedule') }}</strong
      ><span
        v-if="props.task.status === 'RUNNING'"
        style="font-size: inherit"
        v-html="getBTDRunningText(props.task)"
      ></span
      ><span
        v-else-if="props.task.status === 'WAITING'"
        style="font-size: inherit"
        v-html="getBTDWaitingText(props.task)"
      ></span
      ><span v-else style="font-size: inherit" v-html="getBTDStaticText(props.task)"></span>
    </div>
  </div>
  </template>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
