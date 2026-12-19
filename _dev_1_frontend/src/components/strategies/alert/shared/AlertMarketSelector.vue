<script setup>
import { toRefs } from 'vue'

defineOptions({ inheritAttrs: false })

const props = defineProps([
  'alertIsAverageMode',
  'alertMarketTypeLockedToFutures',
  'isLocked',
  'lockClass',
  'predictionMarketEnabled',
])

const {
  alertIsAverageMode,
  alertMarketTypeLockedToFutures,
  isLocked,
  lockClass,
  predictionMarketEnabled,
} = toRefs(props)

const marketType = defineModel('marketType')
</script>

<template>
  <div class="form-item-group">
    <label>{{ $t('strategy.strategy_alert.text.market_data_2') }}</label>
    <div
      class="segmented-control market-type-control"
      :class="[
        lockClass('marketType'),
        { 'disabled-mode': isLocked('marketType') || alertMarketTypeLockedToFutures },
      ]"
    >
      <input
        autocomplete="off"
        type="radio"
        id="m_fut"
        value="FUTURES"
        v-model="marketType"
        :disabled="isLocked('marketType') || alertMarketTypeLockedToFutures"
      />
      <label for="m_fut">{{ $t('strategy.strategy_alert.text.futures') }}</label>
      <input
        autocomplete="off"
        type="radio"
        id="m_spot"
        value="SPOT"
        v-model="marketType"
        :disabled="isLocked('marketType') || alertMarketTypeLockedToFutures"
      />
      <label for="m_spot">{{ $t('strategy.strategy_alert.text.spot_goods') }}</label>
      <template v-if="alertIsAverageMode && predictionMarketEnabled">
        <input
          type="radio"
          id="m_average_pm"
          value="PM"
          v-model="marketType"
          :disabled="isLocked('marketType')"
        />
        <label for="m_average_pm">{{ $t('strategy.strategy_alert.text.average_pm_market') }}</label>
      </template>
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
