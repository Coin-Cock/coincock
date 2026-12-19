<script setup>
import { computed } from 'vue'
import { getTaskIntentLabel } from '@/components/tasks/taskDisplayFormatters'
import { getCondThumbnailIntent } from './TaskCard_StrategyDetails/TaskCard_Detail_Cond.helpers'
import { getWickIntent } from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_Wick.helpers'
import TradingCardThumbnailIcon from '@/components/shared/TradingCardThumbnailIcon.vue'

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

const accountText = computed(
  () => props.task?.params?.account_desc || props.task?.params?.account || props.task?.account || '--',
)
const isWickTask = computed(() => String(props.task?.strategy_name || '').trim() === 'wick')
const intentText = computed(() => getCondThumbnailIntent(props.task) ?? getTaskIntentLabel(props.task))
const wickIntentHtml = computed(() => (isWickTask.value ? getWickIntent(props.task?.params) : ''))
const thumbnailPairLabelKey = computed(() =>
  props.taskPairLabelKey === 'ui.task_card.text.specific_market'
    ? 'ui.task_card.text.thumbnail_specific_market'
    : 'ui.task_card.text.thumbnail_trading_pair',
)
</script>

<template>
  <div class="task-thumbnail-info">
    <div class="task-thumbnail-info__row">
      <TradingCardThumbnailIcon
        name="account"
        :title="$t('ui.task_card.text.thumbnail_account')"
      />
      <span class="task-thumbnail-info__value">
        <span class="task-thumbnail-info__main">{{ accountText }}</span>
      </span>
    </div>

    <div class="task-thumbnail-info__row">
      <TradingCardThumbnailIcon
        name="tradingPair"
        :title="$t(thumbnailPairLabelKey)"
      />
      <span class="task-thumbnail-info__value has-subtext">
        <span class="task-thumbnail-info__main">
          <span :class="taskPairBaseClass">{{ taskPairParts.base }}</span>
          <span v-if="taskPairParts.quote">{{ taskPairSeparator }}{{ taskPairParts.quote }}</span>
        </span>
        <span class="task-subtext">{{ taskMarketTagText }}</span>
        <span v-if="task.strategy_name === 'flip'" class="task-subtext">
          {{ flipParamSummary }}
        </span>
      </span>
    </div>

    <div class="task-thumbnail-info__row">
      <TradingCardThumbnailIcon
        name="intent"
        :title="$t('ui.task_card.text.thumbnail_intention')"
      />
      <span
        v-if="isWickTask"
        class="task-thumbnail-info__value"
      >
        <span class="task-thumbnail-info__main" v-html="wickIntentHtml"></span>
      </span>
      <span v-else class="task-thumbnail-info__value">
        <span class="task-thumbnail-info__main">{{ intentText }}</span>
      </span>
    </div>
  </div>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
