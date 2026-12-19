<script setup>
import { computed } from 'vue'
import TradingCardThumbnailIcon from '@/components/shared/TradingCardThumbnailIcon.vue'
import { closeAllText as text, closeAllDirectionText, readCloseAllConfig } from './closeAllConfig'
const props = defineProps({ task: Object })
const config = computed(() => readCloseAllConfig(props.task.params.closeAllConfig))
</script>
<template>
  <div class="task-thumbnail-info">
    <div class="task-thumbnail-info__row">
      <TradingCardThumbnailIcon name="account" :title="text('account')" /><span
        class="task-thumbnail-info__value"
        ><span class="task-thumbnail-info__main">{{
          task.params.account_desc || task.params.account
        }}</span></span
      >
    </div>
    <div class="task-thumbnail-info__row">
      <TradingCardThumbnailIcon name="tradingPair" :title="text('basis')" /><span
        class="task-thumbnail-info__value has-subtext"
        ><span class="task-thumbnail-info__main">{{
          config.bases.map((key) => text(key)).join(', ')
        }}</span
        ><span class="task-subtext">{{
          text(task.params.marketType === 'SPOT' ? 'spot' : 'futures')
        }}</span></span
      >
    </div>
    <div class="task-thumbnail-info__row">
      <TradingCardThumbnailIcon name="intent" :title="text('direction')" /><span
        class="task-thumbnail-info__value"
        ><span class="task-thumbnail-info__main">{{
          closeAllDirectionText(config.direction)
        }}</span></span
      >
    </div>
  </div>
</template>
<style scoped src="@/assets/styles/tasklist.css"></style>
