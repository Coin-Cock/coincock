<script setup>
import { toRefs } from 'vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import PredictionMarketIdentifierPicker from '@/components/predictionMarkets/PredictionMarketIdentifierPicker.vue'

defineOptions({ inheritAttrs: false })

const props = defineProps([
  'alertPmIdentifierHeadingText',
  'alertPmIdentifierPlaceholder',
  'handleAlertPmIdentifierCleared',
  'handleAlertPmIdentifierParseError',
  'handleAlertPmIdentifierParsed',
  'handleAlertPmIdentifierSelected',
  'isLocked',
  'selectedAccount',
])

const {
  alertPmIdentifierHeadingText,
  alertPmIdentifierPlaceholder,
  handleAlertPmIdentifierCleared,
  handleAlertPmIdentifierParseError,
  handleAlertPmIdentifierParsed,
  handleAlertPmIdentifierSelected,
  isLocked,
  selectedAccount,
} = toRefs(props)

const pmEventIdentifier = defineModel('pmEventIdentifier')
</script>

<template>
  <PredictionMarketIdentifierPicker
    class="order-entry-aligned-picker"
    v-model="pmEventIdentifier"
    :heading-text="alertPmIdentifierHeadingText"
    :placeholder="alertPmIdentifierPlaceholder"
    :selected-account="selectedAccount"
    :disabled="isLocked('symbol')"
    @parsed="handleAlertPmIdentifierParsed"
    @selected="handleAlertPmIdentifierSelected"
    @cleared="handleAlertPmIdentifierCleared"
    @parse-error="handleAlertPmIdentifierParseError"
  >
    <template #label-actions="actions">
      <slot name="label-actions" v-bind="actions" />
      <InfoIcon width="264px" align="right">
        <div class="tt-desc" style="white-space: pre-line">
          {{ $t('ui.app.text.prediction_markets_identifier_hint_v2') }}
        </div>
      </InfoIcon>
    </template>
  </PredictionMarketIdentifierPicker>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
