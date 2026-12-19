<script setup>
import { computed } from 'vue'
import CloseAllBanner from './CloseAllBanner.vue'
import CloseAllFailureBanner from './CloseAllFailureBanner.vue'
import {
  closeAllText as text,
  closeAllDirectionText,
  closeAllExcludedPairs,
  CLOSE_ALL_BASES,
  readCloseAllConfig,
} from './closeAllConfig'
const props = defineProps({ task: Object })
const config = computed(() => readCloseAllConfig(props.task.params.closeAllConfig))
const excludedPairs = computed(() =>
  closeAllExcludedPairs(config.value, props.task.params.exchange, props.task.params.marketType),
)
const filters = computed(() =>
  CLOSE_ALL_BASES.filter((key) => key !== 'unconditional' && config.value.bases.includes(key)).map(
    (key) => ({
      key,
      label: text(key === 'exclude' ? 'excluded_pairs' : key),
      value:
        key === 'quote'
          ? config.value.quote
          : key === 'exclude'
            ? excludedPairs.value
            : `${text(config.value[key].condition === '>=' ? 'gte' : 'lte')} ${config.value[key].threshold}`,
      unit: ['value', 'profit', 'loss'].includes(key) ? config.value[key].unit : '',
      subtext: ['profit', 'loss'].includes(key)
        ? text(config.value[key].priceType === 'MARK' ? 'mark' : 'last')
        : '',
    }),
  ),
)
</script>
<template>
  <div class="info-row">
    <div class="info-item">
      <strong>{{ text('market') }}{{ text('colon') }}</strong
      ><span>{{ text(task.params.marketType === 'SPOT' ? 'spot' : 'futures') }}</span>
    </div>
    <div class="info-item">
      <strong>{{ text('account') }}{{ text('colon') }}</strong
      ><span>{{ task.params.account_desc || task.params.account }}</span>
    </div>
  </div>
  <div class="info-row">
    <div class="info-item">
      <strong>{{ text('direction') }}{{ text('colon') }}</strong
      ><span :class="config.direction === 'SHORT' ? 'text-green' : 'text-red'">{{
        closeAllDirectionText(config.direction)
      }}</span>
    </div>
    <div class="info-item">
      <strong>{{ text('execution') }}{{ text('colon') }}</strong
      ><span>{{ text(config.execution === 'CHASE' ? 'chase' : 'market_order') }}</span>
    </div>
  </div>
  <div v-if="config.bases.includes('unconditional')" class="info-row">
    <div class="info-item">
      <strong>{{ text('card_basis') }}{{ text('colon') }}</strong
      ><span>{{ text('card_unconditional') }}</span>
    </div>
    <div class="info-item"></div>
  </div>
  <div v-for="row in filters" :key="row.key" class="info-row">
    <div class="info-item">
      <strong>{{ row.label }}{{ text('colon') }}</strong
      ><span v-if="row.key === 'exclude'" class="closeall-excluded-pairs">
        <span v-for="(pair, index) in row.value" :key="pair"
          ><span v-if="index" class="closeall-pair-separator">{{
            text('excluded_pair_separator')
          }}</span
          >{{ pair }}</span
        >
        <span v-if="!row.value.length">{{ text('none') }}</span> </span
      ><span v-else>{{ row.value }}</span>
    </div>
    <div class="info-item">
      <template v-if="row.unit">
        <strong>{{ text('card_value_unit') }}{{ text('colon') }}</strong>
        <span
          >{{ row.unit
          }}<span v-if="row.subtext" class="task-subtext closeall-price-subtext">{{
            text('card_price_type', { price: row.subtext })
          }}</span></span
        >
      </template>
    </div>
  </div>
  <CloseAllBanner :task="task" />
  <CloseAllFailureBanner :task="task" />
</template>
<style scoped src="@/assets/styles/tasklist.css"></style>
<style scoped>
.info-row > .info-item {
  min-width: 0;
}
.closeall-price-subtext {
  margin-left: 6px;
}
.closeall-excluded-pairs {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 0;
}
.closeall-excluded-pairs > span {
  white-space: nowrap;
  word-break: normal;
}
.closeall-pair-separator {
  white-space: pre;
}
</style>
