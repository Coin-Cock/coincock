<script setup>
import { computed } from 'vue'
import accountIconUrl from '@/assets/icons/trading-card-thumbnail/account.svg?url'
import tradingPairIconUrl from '@/assets/icons/trading-card-thumbnail/trading-pair.svg?url'
import intentIconUrl from '@/assets/icons/trading-card-thumbnail/intent.svg?url'
import taskIconUrl from '@/assets/icons/trading-card-thumbnail/task.svg?url'

const props = defineProps({
  name: { type: String, required: true },
  title: { type: String, default: '' },
})

const iconUrlMap = Object.freeze({
  account: accountIconUrl,
  tradingPair: tradingPairIconUrl,
  intent: intentIconUrl,
  task: taskIconUrl,
})

const resolvedIconUrl = computed(() => iconUrlMap[props.name] || accountIconUrl)
const iconStyle = computed(() => ({
  '--trading-card-thumbnail-icon-url': `url("${resolvedIconUrl.value}")`,
}))
</script>

<template>
  <span
    class="trading-card-thumbnail-icon"
    :style="iconStyle"
    role="img"
    :aria-label="title"
    :title="title || undefined"
  ></span>
</template>

<style scoped>
.trading-card-thumbnail-icon {
  flex: 0 0 auto;
  display: inline-block;
  width: var(--trading-card-thumbnail-icon-size, 12px);
  height: var(--trading-card-thumbnail-icon-size, 12px);
  color: var(--text-secondary);
  background: currentColor;
  -webkit-mask-image: var(--trading-card-thumbnail-icon-url);
  mask-image: var(--trading-card-thumbnail-icon-url);
  -webkit-mask-repeat: no-repeat;
  mask-repeat: no-repeat;
  -webkit-mask-position: center;
  mask-position: center;
  -webkit-mask-size: contain;
  mask-size: contain;
}
</style>
