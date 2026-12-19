<script setup>
import { reactive, useId } from 'vue'
import { I18nT } from 'vue-i18n'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import TradePairSymbolInput from '@/components/shared/TradePairSymbolInput.vue'
import PredictionMarketIdentifierPicker from '@/components/predictionMarkets/PredictionMarketIdentifierPicker.vue'
import AlertPredictionMarketOutcome from '../predictionMarket/AlertPredictionMarketOutcome.vue'
import AlertTriggerSettings from '../../shared/AlertTriggerSettings.vue'
import AlertNotificationSettings from '../../shared/AlertNotificationSettings.vue'
import { quantityText, quantityScopeText, quantityDirectionClass, quantityConditionText } from './positionQuantityDisplay'
import { ALERT_QUANTITY_CONDITIONS } from '../../shared/alertConditions'
import { usePositionQuantityAlert, sanitizeQuantityThreshold } from './usePositionQuantityAlert'
import { usePositionQuantityScopeJump } from './usePositionQuantityScopeJump'

const props = defineProps(['form', 'presetData', 'presetParams', 'mode', 'isSubmitting', 'selectedAccount', 'symbolHistory'])
const emit = defineEmits(['submitTask'])
const f = reactive(props.form)
const q = reactive(usePositionQuantityAlert(props, emit, f))
const scopeJumpHighlighted = usePositionQuantityScopeJump(props, q)
const controlId = useId()
const cycleCondition = () => {
  if (f.isLocked('triggerCondition')) return
  const options = ALERT_QUANTITY_CONDITIONS
  q.triggerCondition = options[(options.indexOf(q.triggerCondition) + 1) % options.length]
}
const sanitizeThreshold = (event) => {
  q.triggerPrice = sanitizeQuantityThreshold(event.target.value)
  event.target.value = q.triggerPrice
}
const noAction = () => {}
</script>

<template>
  <div class="form-row order-entry-aligned-row compact-row">
    <div class="form-item-group">
      <div class="split-settings order-entry-aligned-fields position-quantity-target-row">
        <div class="sub-setting order-entry-field flex-1">
          <label>{{ $t('strategy.strategy_alert.text.monitoring_object') }}</label>
          <div class="custom-select-wrapper" :class="f.lockClass('alertMode')">
            <CustomSelect v-model="f.alertMode" :options="f.alertModeOptions" storage-key="alert_mode_default" :disabled="f.isLocked('alertMode')" />
          </div>
        </div>
        <div v-if="q.marketType === 'FUTURES'" class="sub-setting order-entry-field flex-1">
          <label>{{ quantityText('direction') }}</label>
          <div class="segmented-control position-quantity-direction" :class="f.lockClass('positionSide')">
            <template v-for="side in ['LONG', 'SHORT']" :key="side">
              <input :id="`${controlId}-${side}`" v-model="q.positionSide" type="radio" :value="side" :disabled="f.isLocked('positionSide')" />
              <label :for="`${controlId}-${side}`" :class="side.toLowerCase()">{{ quantityText(side.toLowerCase()) }}</label>
            </template>
          </div>
        </div>
        <AlertPredictionMarketOutcome class="order-entry-field" v-else-if="q.marketType === 'PM'"
          :alert-pm-outcome-labels="q.pm.outcomeLabels" v-model:pm-outcome-side="q.pmForm.outcomeSide" />
      </div>
    </div>
    <div class="form-item-group">
      <label>{{ $t('strategy.strategy_alert.text.market_data_2') }}</label>
      <div class="segmented-control market-type-control" :class="f.lockClass('marketType')">
        <template v-for="market in ['FUTURES', 'SPOT', 'PM']" :key="market">
          <input :id="`${controlId}-${market}`" v-model="q.marketType" type="radio" :value="market"
            :disabled="f.isLocked('marketType') || (market === 'PM' && !f.predictionMarketEnabled)" />
          <label :for="`${controlId}-${market}`">{{ quantityText(`market_${market.toLowerCase()}`) }}</label>
        </template>
      </div>
    </div>
  </div>
  <div class="form-row order-entry-aligned-row compact-row">
    <div class="form-item-group">
      <PredictionMarketIdentifierPicker class="order-entry-aligned-picker" v-if="q.marketType === 'PM'" :key="q.pm.pickerResetKey"
        v-model="q.pmForm.eventIdentifier" :heading-text="q.pm.parsedTitle || $t('ui.app.text.prediction_markets_identifier_label')"
        :placeholder="$t('ui.app.text.prediction_markets_identifier_placeholder_url_or_token_id')"
        :selected-account="selectedAccount" :disabled="f.isLocked('symbol')"
        @parsed="q.pm.handleIdentifierParsed($event, q.pmForm)"
        @selected="q.selectPmTarget"
        @cleared="q.pm.handleIdentifierCleared(q.pmForm)">
        <template #label-actions>
          <InfoIcon width="264px" align="right"><div class="tt-desc" style="white-space: pre-line">{{ $t('ui.app.text.prediction_markets_identifier_hint_v2') }}</div></InfoIcon>
        </template>
      </PredictionMarketIdentifierPicker>
      <div v-else-if="q.marketType === 'SPOT'" class="split-settings order-entry-aligned-fields">
        <div class="sub-setting order-entry-field flex-1">
          <label>{{ quantityText('asset') }}</label>
          <div class="input-wrapper smart-input-wrapper position-quantity-asset" :class="f.lockClass('symbol')">
            <input :value="q.suggestedSymbol" type="text" class="no-border symbol-input ghost-input" autocomplete="off" disabled />
            <input :value="q.symbol" type="text" class="no-border symbol-input real-input" placeholder="BTC" autocomplete="off"
              :disabled="f.isLocked('symbol')" @input="q.symbol = $event.target.value.toUpperCase().replace(/[^A-Z0-9._-]/g, '')" @keydown.tab.prevent="q.complete()" />
          </div>
        </div>
        <div class="sub-setting order-entry-field flex-1">
          <div class="label-row sub-setting-label-row">
            <label>{{ quantityText('scope') }}</label>
            <span class="position-quantity-scope-info add-slot-hint-anchor" :class="{ 'has-scope-jump-hint': scopeJumpHighlighted }">
            <span v-if="scopeJumpHighlighted" class="exclamation-icon" aria-hidden="true">{{ $t('ui.app.text.jump_hint_indicator') }}</span>
            <InfoIcon width="380px" align="right">
              <div v-for="scope in ['tradable', 'all']" :key="scope" class="tt-desc" :class="{ 'position-quantity-tooltip-gap': scope === 'all' }">
                <b>{{ quantityText(scope) }}</b>{{ ' ' }}
                <I18nT :keypath="`strategy.strategy_alert.position_quantity.${scope}_help`" scope="global">
                  <template #asset><span class="tt-example-block position-quantity-asset-token">{{ q.symbol || 'BTC' }}</span></template>
                </I18nT>
              </div>
              <I18nT keypath="strategy.strategy_alert.position_quantity.scope_note" scope="global" tag="div" class="tt-note">
                <template #asset><span class="tt-example-block position-quantity-asset-token">{{ q.symbol || 'BTC' }}</span></template>
              </I18nT>
            </InfoIcon>
            </span>
          </div>
          <button type="button" class="toggle-button" :disabled="f.isLocked('spotQuantityScope')"
            @click="q.spotQuantityScope = q.spotQuantityScope === 'TRADABLE' ? 'ALL' : 'TRADABLE'">{{ quantityScopeText(q) }}</button>
        </div>
      </div>
      <template v-else>
        <label>{{ $t('strategy.strategy_alert.text.trading_pair') }} <span class="note-text">{{ q.quoteCurrency }}</span></label>
        <TradePairSymbolInput v-model:symbol="q.symbol" v-model:quote-currency="q.quoteCurrency"
          :suggested-symbol="q.suggestedSymbol" :exchange-id="f.selectedExchangeId" :selected-account="selectedAccount"
          :selected-account-is-demo="f.selectedAccountIsDemo" :selection-state="q.selection" separator="-"
          :disabled="f.isLocked('symbol')" :class="f.lockClass('symbol')" @tab-complete="q.complete" @toggle-quote="q.toggleQuote" />
      </template>
    </div>
    <div class="form-item-group">
      <div class="label-row">
        <label>{{ quantityText('name') }}</label>
        <RefreshBtn @click="q.refresh" />
      </div>
      <div class="input-wrapper read-only-wrapper" :title="q.queryError">
        <span class="price-value" :class="quantityDirectionClass({ ...q, outcomeSide: q.pmForm.outcomeSide })">{{ q.currentText }}</span>
      </div>
    </div>
  </div>
  <AlertTriggerSettings v-bind="f" :mode="mode" :alert-delay-mode="'QUERY_MS'" :alert-uses-delay-setting="true"
    :alert-hide-delay-control="false" :alert-delay-label-key="'strategy.strategy_alert.position_quantity.query_delay'"
    :alert-delay-tooltip-key="'strategy.strategy_alert.position_quantity.query_help'"
    :alert-toggle-condition="cycleCondition" :condition-label="quantityConditionText(q.triggerCondition)"
    :alert-handle-trigger-input="sanitizeThreshold" :alert-handle-trigger-blur="noAction" :alert-normalize-delay-input="noAction"
    v-model:trigger-value="q.triggerPrice" v-model:selected-audio="f.selectedAudio" v-model:alert-delay-input="q.queryDelayMs"
    v-model:trigger-freq="f.triggerFreq" v-model:is-once="f.isOnce" />
  <AlertNotificationSettings v-bind="f" :is-submitting="isSubmitting" :alert-handle-submit="q.submit"
    :alert-submit-blocked-reason="q.blockedReason" v-model:expiry="f.expiry" v-model:expiry-time-i-s-o="f.expiryTimeISO">
    <template #submit-label><label class="position-quantity-accounts input-hint-text">{{ q.accountText }}</label></template>
  </AlertNotificationSettings>
</template>

<style scoped src="../../StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
<style scoped>
.position-quantity-scope-info { display: inline-flex; }
.position-quantity-scope-info.has-scope-jump-hint :deep(.info-icon) { color: var(--accent-gold); }
.position-quantity-target-row > :deep(.form-item-group) { flex: 1; min-width: 0; margin-bottom: 0; }
.position-quantity-target-row { align-items: stretch; }
.position-quantity-accounts { text-align: right; overflow-wrap: anywhere; }
.position-quantity-tooltip-gap { margin-top: 10px; }
.position-quantity-direction label { display: flex; align-items: center; justify-content: center; font-size: 13px; }
.position-quantity-direction input:checked + .long { background: var(--accent-green); color: white; }
.position-quantity-direction input:checked + .short { background: var(--accent-red); color: white; }
.position-quantity-asset .ghost-input { width: calc(100% - 24px); }
.position-quantity-asset-token { padding: 1px 4px; border-radius: 3px; font-size: inherit; line-height: inherit; white-space: nowrap; }
</style>
