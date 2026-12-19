<script setup>
import {
  fmtVal,
  getActionLabel,
  getModeLabel,
} from '@/components/tasks/taskDisplayFormatters'
import { getBreakEvenProgress } from './TaskCard_Detail_BreakEven.helpers'
import {
  formatPmAmountShares,
  getPmMarketExecutionText,
  getPmTaskAccountText,
  getPmTaskIntentText,
  getPmTaskMarketDisplay,
  isPredictionMarketTask,
} from './TaskCard_Detail_PM.helpers'
import TaskCard_Detail_PMMarketCopyButton from './TaskCard_Detail_PMMarketCopyButton.vue'

const normalizeBreakEvenTriggerType = (raw) => String(raw || '').trim().toUpperCase()

defineProps({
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
          <span class="task-subtext" style="margin-left: 6px">{{
            task.params.executionType === 'LIMIT_EXCHANGE_PO'
              ? $t('strategy.strategy_break_even.label.exchange_limit_loss_po')
              : getPmMarketExecutionText()
          }}</span>
        </span>
      </div>
      <div class="info-item">
        <strong>{{ $t('ui.task_card.text.intention') }}</strong>
        <span>{{ getPmTaskIntentText(task) }}</span>
      </div>
    </div>

    <div class="info-row">
      <div class="info-item">
        <strong>{{ $t('ui.task_card.text.trigger_conditions') }}</strong
        ><span>{{
          normalizeBreakEvenTriggerType(task.params.triggerType) === 'IMMEDIATE'
            ? $t('ui.task_card.text.place_order_immediately')
            : normalizeBreakEvenTriggerType(task.params.triggerType) === 'RECOVERY_CLOSE'
              ? $t('ui.task_card.text.recovery_close_wait_breakeven_line')
            : $t('ui.task_card.text.price_better_cost_param0', { p0: task.params.triggerRoi })
        }}</span>
      </div>
      <div class="info-item">
        <strong>{{ $t('ui.task_card.text.schedule') }}</strong>
        <span style="font-size: inherit" v-html="getBreakEvenProgress(task)"></span>
      </div>
    </div>
  </template>

  <template v-else>
  <div class="info-row">
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.value_label') }}</strong>
      <span>
        {{ fmtVal(task.params) }}
        <span class="task-subtext" style="margin-left: 6px">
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
      <strong>{{ $t('ui.task_card.text.trigger_conditions') }}</strong
      ><span>{{
        normalizeBreakEvenTriggerType(task.params.triggerType) === 'IMMEDIATE'
          ? $t('ui.task_card.text.place_order_immediately')
          : normalizeBreakEvenTriggerType(task.params.triggerType) === 'RECOVERY_CLOSE'
            ? $t('ui.task_card.text.recovery_close_wait_breakeven_line')
          : $t('ui.task_card.text.price_better_cost_param0', { p0: task.params.triggerRoi })
      }}</span>
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.schedule') }}</strong
      ><span style="font-size: inherit" v-html="getBreakEvenProgress(task)"></span>
    </div>
  </div>
  </template>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
