<script setup>
import { fmtVal, getActionLabel } from '@/components/tasks/taskDisplayFormatters'
import {
  getLimitInExchangeOrderType,
  getLimitInExchangePrice,
  getLimitInExchangeProgress,
} from './TaskCard_Detail_LimitInExchange.helpers'
import {
  getTaskMarketIocLimitPriceDisplay,
  getTaskMarketIocSlippageDisplay,
  isTaskMarketIocMode,
} from './TaskCard_Detail_MarketIoc.helpers'

defineProps({
  task: { type: Object, required: true },
})
</script>

<template>
  <div class="info-row">
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.value_label') }}</strong
      ><span
        >{{ fmtVal(task.params)
        }}<span class="task-subtext" style="margin-left: 8px">{{
          getLimitInExchangeOrderType(task)
        }}</span></span
      >
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.intention') }}</strong
      ><span>{{ getActionLabel(task.params) }}</span>
    </div>
  </div>

  <div class="info-row">
    <div class="info-item">
      <template v-if="isTaskMarketIocMode(task)">
        <strong>{{ $t('ui.task_card.text.slippage_tolerance') }}</strong>
        <span>
          {{ getTaskMarketIocSlippageDisplay(task) }}
          <span
            v-if="getTaskMarketIocLimitPriceDisplay(task) !== '--'"
            class="task-subtext"
            style="margin-left: 6px"
          >
            {{ $t('ui.task_card.text.limit_ioc_order_price') }}
            {{ getTaskMarketIocLimitPriceDisplay(task) }}
          </span>
        </span>
      </template>
      <template v-else>
        <strong>{{ $t('ui.task_card.text.exchange_pending_order_price') }}</strong
        ><span style="color: var(--accent-gold); font-weight: 600">{{
          getLimitInExchangePrice(task)
        }}</span>
      </template>
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.schedule') }}</strong
      ><slot name="progress"><span style="font-size: inherit" v-html="getLimitInExchangeProgress(task)"></span></slot>
    </div>
  </div>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
