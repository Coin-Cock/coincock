<script setup>
import { toRefs } from 'vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'

defineOptions({ inheritAttrs: false })

const props = defineProps(['alertManualRefresh', 'pmPreviewValue', 'pmPreviewValueSuffix'])

const { alertManualRefresh, pmPreviewValue, pmPreviewValueSuffix } = toRefs(props)
</script>

<template>
  <div class="label-row order-entry-row-label">
    <label>{{ $t('ui.app.text.prediction_markets_market_price_label') }}</label>
    <RefreshBtn @click="alertManualRefresh" />
  </div>
  <div class="input-wrapper read-only-wrapper">
    <span class="price-value pm-preview-price-value">
      <span>{{ pmPreviewValue }}</span
      ><span v-if="pmPreviewValueSuffix" class="pm-preview-price-suffix">{{
        pmPreviewValueSuffix
      }}</span>
    </span>
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
