<script setup>
import { tGlobal } from '@/i18n'
import { fmtPrice } from '@/components/tasks/taskDisplayFormatters'
import {
  getStrangleExecutionTypeText,
  getStrangleOCOText,
  getStrangleStateText,
} from './TaskCard_Detail_Strangle.helpers'

const props = defineProps({
  task: { type: Object, required: true },
})

const getStrangleUnit = (params) => {
  if (!params) return 'U'
  if (params.orderMode === 'BY_QUOTE') return 'U'
  const symbol = typeof params.symbol === 'string' ? params.symbol : ''
  const base = symbol.split(/[/-]/)[0]
  return base || symbol || 'U'
}

const getStrangleValueText = (params, side) => {
  if (!params) return '-- U'
  const rawAmount =
    side === 'LONG'
      ? (params.strangleLongAmount ?? params.amount)
      : (params.strangleShortAmount ?? params.amount)
  return `${fmtPrice(rawAmount)} ${getStrangleUnit(params)}`
}

const getStrangleTriggerRefText = (params) => {
  if (params?.strangleExecutionType !== 'EXCHANGE') return ''
  const ref = String(params?.strangleTriggerPriceRef || params?.triggerPriceRef || 'MARK')
    .trim()
    .toUpperCase()
  return ref === 'LAST'
    ? tGlobal('strategy.strategy_strangle.text.trigger_price_ref_last')
    : tGlobal('strategy.strategy_strangle.text.trigger_price_ref_mark')
}
</script>

<template>
  <div class="info-row">
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.value_label') }}</strong
      ><span
        ><span class="strangle-value-long">{{
          getStrangleValueText(props.task.params, 'LONG')
        }}</span>
        <span class="strangle-value-separator"> | </span>
        <span class="strangle-value-short">{{
          getStrangleValueText(props.task.params, 'SHORT')
        }}</span>
        <span class="task-subtext" style="margin-left: 8px">{{
          getStrangleExecutionTypeText(props.task.params)
        }}</span></span
      >
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.progress_multiple_orders') }}</strong
      ><span style="font-size: inherit" v-html="getStrangleStateText(props.task, 'LONG')"></span>
    </div>
  </div>

  <div class="info-row">
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.order_completed') }}</strong>
      <span>
        {{ getStrangleOCOText(props.task) }}
        <span
          v-if="props.task.params?.strangleExecutionType === 'EXCHANGE'"
          class="task-subtext"
          style="margin-left: 8px"
          >{{ getStrangleTriggerRefText(props.task.params) }}</span
        >
      </span>
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.empty_order_progress') }}</strong
      ><span style="font-size: inherit" v-html="getStrangleStateText(props.task, 'SHORT')"></span>
    </div>
  </div>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
<style scoped>
.info-item span.strangle-value-long {
  color: var(--accent-green);
}

.info-item span.strangle-value-short {
  color: var(--accent-red);
}

.info-item span.strangle-value-separator {
  color: var(--text-tertiary);
}
</style>
