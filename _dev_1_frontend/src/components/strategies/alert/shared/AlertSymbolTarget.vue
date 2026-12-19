<script setup>
import { toRefs } from 'vue'
import TradePairSymbolInput from '@/components/shared/TradePairSymbolInput.vue'

defineOptions({ inheritAttrs: false })

const props = defineProps([
  'alertEffectiveMarketType',
  'alertHandleToggleQuote',
  'alertMode',
  'handleTabComplete',
  'isLocked',
  'lockClass',
  'selectedAccount',
  'selectedAccountIsDemo',
  'selectedExchangeId',
  'singleTradePairSelection',
  'suggestedSingle',
])

const {
  alertEffectiveMarketType,
  alertHandleToggleQuote,
  alertMode,
  handleTabComplete,
  isLocked,
  lockClass,
  selectedAccount,
  selectedAccountIsDemo,
  selectedExchangeId,
  singleTradePairSelection,
  suggestedSingle,
} = toRefs(props)

const symbol = defineModel('symbol')

const quoteCurrency = defineModel('quoteCurrency')
</script>

<template>
  <label class="order-entry-row-label"
    >{{
      alertMode === 'FUNDING'
        ? $t('strategy.strategy_alert.text.currency')
        : $t('strategy.strategy_alert.text.trading_pair')
    }}
    <span class="note-text">{{ quoteCurrency }}</span></label
  >
  <TradePairSymbolInput
    :class="lockClass('symbol')"
    :symbol="symbol"
    :suggested-symbol="suggestedSingle"
    :quote-currency="quoteCurrency"
    :exchange-id="selectedExchangeId"
    :selected-account="selectedAccount"
    :selected-account-is-demo="selectedAccountIsDemo"
    :selection-state="singleTradePairSelection"
    :separator="alertEffectiveMarketType === 'SPOT' ? '/' : '-'"
    :disabled="isLocked('symbol')"
    @update:symbol="symbol = $event"
    @update:quoteCurrency="quoteCurrency = $event"
    @tab-complete="handleTabComplete('SINGLE')"
    @toggle-quote="alertHandleToggleQuote"
  />
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
