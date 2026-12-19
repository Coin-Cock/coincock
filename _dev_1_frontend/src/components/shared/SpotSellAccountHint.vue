<script setup>
import { computed } from 'vue'
import { tGlobal } from '@/i18n'

const props = defineProps({
  exchangeId: { type: String, default: '' },
  marketType: String,
  side: String,
  orderMode: String,
})

const accountLabel = computed(() => {
  if (props.marketType !== 'SPOT' || props.side !== 'SELL' || props.orderMode !== 'BY_BASE') return ''
  const exchange = props.exchangeId.split('/')[0].trim().toLowerCase()
  if (!exchange) return ''
  const type = exchange === 'okx' ? 'trading' : exchange === 'bybit' ? 'unified_trading' : 'spot'
  return tGlobal(`ui.app.text.spot_sell_account_${type}`)
})
</script>

<template>
  <span v-if="accountLabel" class="input-hint-text spot-sell-account-hint">{{ accountLabel }}</span>
</template>

<style scoped>
.spot-sell-account-hint {
  flex-shrink: 0;
  white-space: nowrap;
  padding-left: 8px;
}
</style>
