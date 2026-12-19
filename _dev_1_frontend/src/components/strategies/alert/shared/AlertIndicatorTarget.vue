<script setup>
import { toRefs } from 'vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import TradePairSymbolInput from '@/components/shared/TradePairSymbolInput.vue'

defineOptions({ inheritAttrs: false })

const props = defineProps([
  'alertEffectiveMarketType',
  'alertHandleToggleQuote',
  'alertIndicatorTimeframeLabel',
  'alertIndicatorTimeframeLockKey',
  'alertIndicatorTimeframeOptions',
  'alertIndicatorTimeframeStorageKey',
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
  alertIndicatorTimeframeLabel,
  alertIndicatorTimeframeLockKey,
  alertIndicatorTimeframeOptions,
  alertIndicatorTimeframeStorageKey,
  handleTabComplete,
  isLocked,
  lockClass,
  selectedAccount,
  selectedAccountIsDemo,
  selectedExchangeId,
  singleTradePairSelection,
  suggestedSingle,
} = toRefs(props)

const alertIndicatorTimeframeValue = defineModel('alertIndicatorTimeframeValue')

const symbol = defineModel('symbol')

const quoteCurrency = defineModel('quoteCurrency')
</script>

<template>
  <div class="dual-input-container order-entry-aligned-fields" style="column-gap: 10px; grid-template-columns: minmax(0, 7fr) minmax(0, 13fr)">
    <div class="sub-group order-entry-field">
      <label>{{ alertIndicatorTimeframeLabel }}</label>
      <div
        class="custom-select-wrapper small-select"
        :class="lockClass(alertIndicatorTimeframeLockKey)"
      >
        <CustomSelect
          :modelValue="alertIndicatorTimeframeValue"
          @update:modelValue="(val) => (alertIndicatorTimeframeValue = val)"
          :options="alertIndicatorTimeframeOptions"
          :storage-key="alertIndicatorTimeframeStorageKey"
        />
      </div>
    </div>
    <div class="sub-group order-entry-field">
      <label
        >{{ $t('strategy.strategy_alert.text.trading_pair') }}
        <span class="note-text">{{ quoteCurrency }}</span></label
      >
      <TradePairSymbolInput
        class="small-input"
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
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
