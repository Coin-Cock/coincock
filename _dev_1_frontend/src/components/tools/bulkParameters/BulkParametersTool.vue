<script setup>
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import { formatDateTimeInAppTimeZone } from '@/utils/appDateTime'
import { useBulkParameters } from './useBulkParameters'

const {
  text, accounts, selected, leverageKinds, leverageSelected, leverageValues, toggleLeverage, adjustMargin, margin, marginLocked, quotes, excluded,
  exclusionInput, filtersExpanded, allowedQuotes, excludedPairs,
  blockedReason, toggleQuote, addExclusions, submit, bulkResult, bulkRunning,
} = useBulkParameters()

const selectLeverage = (event) => {
  const input = event.currentTarget.querySelector('input')
  if (!input || input.disabled) return
  input.focus()
  setTimeout(() => input.select(), 0)
}
</script>

<template>
  <section class="trade-panel bulk-parameters">
    <div class="bulk-parameters__intro">
    <h2 class="utility-tool-title">{{ text('title') }}</h2>
    <div class="form-item account-header">
      <div class="account-selector-group full-width">
        <template v-for="(acc, index) in accounts" :key="acc.id || index">
          <div v-if="acc.isLayoutSpacer" class="account-flex-row-spacer"></div>
          <div v-else-if="acc.isBreak" class="flex-break" :class="{ 'account-flex-empty-row': acc.isEmptyRow }"></div>
          <template v-else>
            <input :id="`bulk-acc-${acc.id}`" v-model="selected" type="radio"
              :value="acc.id" class="account-radio-input" />
            <label :for="`bulk-acc-${acc.id}`" class="account-radio-label">{{ acc.name }}</label>
          </template>
        </template>
      </div>
    </div>

    <div class="account-warning-box">
      <div>{{ text('notice_1') }}</div>
      <div>{{ text('notice_2') }}</div>
      <div>{{ text('notice_3') }}</div>
      <div>{{ text('notice_4') }}</div>
      <div>{{ text('notice_5') }}</div>
      <div>{{ text('notice_6') }}</div>
    </div>
    </div>

    <section class="bulk-parameters__section">
      <div class="label-row-check bulk-parameters__heading">
        <button type="button" role="checkbox" class="custom-check-box"
          :class="{ checked: adjustMargin, 'disabled-mode': marginLocked }"
          :disabled="marginLocked" :aria-checked="adjustMargin"
          :aria-label="text('margin_title')" @click="adjustMargin = !adjustMargin"></button>
        <span class="check-label" :class="{ 'disabled-mode': marginLocked }"
          @click="!marginLocked && (adjustMargin = !adjustMargin)">{{ text('margin_title') }}</span>
        <span v-if="marginLocked" class="bulk-parameters__margin-note">{{ text('okx_margin_note') }}</span>
      </div>
      <div v-if="adjustMargin" class="bulk-parameters__row">
        <span>{{ text('margin_label') }}</span>
        <div class="bulk-parameters__choices bulk-parameters__margin-choices">
          <button v-for="mode in ['cross', 'isolated']" :key="mode" type="button"
            class="smart-btn smart-btn-unified bulk-parameters__choice" :class="{ active: margin === mode }"
            :aria-pressed="margin === mode" :disabled="!adjustMargin"
            @click="margin = mode">{{ text(mode) }}</button>
        </div>
      </div>
    </section>

    <section v-for="kind in leverageKinds" :key="kind" class="bulk-parameters__section">
      <div class="label-row-check bulk-parameters__heading">
        <button type="button" role="checkbox" class="custom-check-box"
          :class="{ checked: leverageSelected[kind] }" :aria-checked="!!leverageSelected[kind]"
          :aria-label="text(`leverage_${kind}_title`)" @click="toggleLeverage(kind)"></button>
        <span class="check-label" @click="toggleLeverage(kind)">
          <i18n-t v-if="kind.startsWith('isolated_')" keypath="ui.app.text.utility_bulk_leverage_isolated_title" scope="global">
            <template #direction><span :class="kind === 'isolated_long' ? 'text-green' : 'text-red'">{{ text(`leverage_${kind.slice(9)}`) }}</span></template>
          </i18n-t>
          <template v-else>{{ text(`leverage_${kind}_title`) }}</template>
        </span>
      </div>
      <div v-if="leverageSelected[kind]" class="bulk-parameters__row">
        <label :for="`bulk-leverage-${kind}`">
          <i18n-t v-if="kind.startsWith('isolated_')" keypath="ui.app.text.utility_bulk_leverage_isolated_label" scope="global">
            <template #direction><span :class="kind === 'isolated_long' ? 'text-green' : 'text-red'">{{ text(`leverage_${kind.slice(9)}`) }}</span></template>
          </i18n-t>
          <template v-else>{{ text(`leverage_${kind}_label`) }}</template>
        </label>
        <div class="input-wrapper bulk-parameters__leverage" @click="selectLeverage">
          <input :id="`bulk-leverage-${kind}`" v-model="leverageValues[kind]" class="no-border" inputmode="decimal"
            autocomplete="off" :aria-label="text(`leverage_${kind}_title`)" />
          <span class="suffix bulk-parameters__suffix">{{ text('leverage_suffix') }}</span>
        </div>
      </div>
    </section>

    <section class="bulk-parameters__section bulk-parameters__filter-section">
      <button type="button" class="more-toggle" :aria-expanded="filtersExpanded"
        aria-controls="bulk-parameters-filters" @click="filtersExpanded = !filtersExpanded">
        <span>{{ text('filters') }}</span>
        <span class="more-toggle__chevron" :class="{ 'is-expanded': filtersExpanded }"></span>
      </button>
      <div v-show="filtersExpanded" id="bulk-parameters-filters" class="bulk-parameters__filters">
        <div>
          <div class="bulk-parameters__filter-label">{{ text('quote_title') }}</div>
          <div class="bulk-parameters__choices bulk-parameters__quote-choices">
            <button v-for="quote in ['USDT', 'USDC']" :key="quote" type="button"
              class="smart-btn smart-btn-unified bulk-parameters__choice" :class="{ active: quotes.includes(quote) }"
              :aria-pressed="quotes.includes(quote)"
              :disabled="!allowedQuotes.includes(quote) || allowedQuotes.length === 1"
              @click="toggleQuote(quote)">{{ text(`quote_${quote.toLowerCase()}`) }}</button>
          </div>
        </div>
        <div>
          <div class="label-row bulk-parameters__filter-label">
            <label for="bulk-exclusions">{{ text('exclude_title') }} <span class="bulk-parameters__exclude-unit-hint">{{ $t('strategy.strategy_closeall.exclude_unit_hint') }}</span></label>
            <button type="button" class="insert-btn" @click="excluded = []; exclusionInput = ''">{{ text('clear') }}</button>
          </div>
          <div class="input-wrapper bulk-parameters__exclusion-input">
            <input id="bulk-exclusions" v-model="exclusionInput" class="no-border"
              :placeholder="text('exclude_placeholder')" @keydown.enter.prevent="addExclusions" />
            <button type="button" class="input-text-action" @click="addExclusions">{{ text('add') }}</button>
          </div>
          <div class="trail-desc-container bulk-parameters__excluded" role="status">
            <div class="bulk-parameters__pairs">
              <span v-for="pair in excludedPairs" :key="pair">{{ pair }}</span>
              <span v-if="!excludedPairs.length">{{ text('none') }}</span>
              <span class="desc-sub bulk-parameters__note">{{ text('exclude_note') }}</span>
            </div>
          </div>
        </div>
      </div>
    </section>

    <GuardedActionButton :disabled="!!blockedReason"
      :disabled-reason="bulkRunning ? '' : blockedReason" button-class="action-btn"
      @click="submit">{{ text(bulkRunning ? 'running' : 'execute') }}</GuardedActionButton>
    <div v-if="bulkResult" class="trail-desc-container bulk-parameters__result" role="status">
      <div>{{ formatDateTimeInAppTimeZone(bulkResult.finished_at, { includeSeconds: true }) }} {{ text('result_header', bulkResult) }}</div>
      <div>{{ text('result', bulkResult) }}</div>
      <div>{{ text('result_leverage', bulkResult) }}</div>
      <div>{{ text('result_margin', bulkResult) }}</div>
      <div v-for="(stats, kind) in bulkResult.leverage_details" :key="kind">
        {{ text('result_detail', { action: text(`leverage_${kind}_title`), ...stats }) }}
      </div>
      <div v-if="bulkResult.leverage_capped">{{ text('result_capped', bulkResult) }}</div>
      <div v-if="bulkResult.code">{{ text(bulkResult.code) }}</div>
      <template v-for="reason in ['leverage_limit', 'isolated_only', 'cross_only', 'direction_requires_hedge', 'gate_split_required']" :key="reason">
        <div v-if="bulkResult.reasons?.[reason]">{{ text(reason) }}</div>
      </template>
      <div v-for="item in bulkResult.errors" :key="`${item.symbol}-${item.action}`">
        {{ text('error_sample', { symbol: item.symbol, action: text(item.action === 'margin' ? 'margin_title' : `leverage_${item.action}_title`) }) }}
      </div>
    </div>
  </section>
</template>

<style scoped>
.bulk-parameters {
  --bulk-control-height: 20px;
  --bulk-choice-width: 71px;
  --bulk-section-gap: 16px;
  --bulk-content-indent: 20px;
  display: flex;
  flex-direction: column;
  gap: var(--bulk-section-gap);
  padding: 10px 4px 14px;
}
.bulk-parameters > * { margin-left: 6px; margin-right: 6px; max-width: calc(100% - 12px); }
.bulk-parameters__intro { display: flex; flex-direction: column; gap: var(--bulk-section-gap); }
.bulk-parameters__intro .account-header { margin-bottom: -8px; padding: 0; }
.bulk-parameters__section { min-width: 0; }
.bulk-parameters .bulk-parameters__heading { height: auto; min-height: 20px; margin-bottom: 0; }
.bulk-parameters__heading .custom-check-box { padding: 0; }
.bulk-parameters__heading .check-label { font-weight: 700; color: var(--text-primary); }
.bulk-parameters__margin-note { margin-left: auto; padding-left: 12px; padding-right: var(--bulk-content-indent); text-align: right; font-size: 12px; color: var(--text-secondary); }
.bulk-parameters__row { display: flex; align-items: center; justify-content: space-between; gap: 20px; margin-top: 20px; padding-inline: var(--bulk-content-indent); }
.bulk-parameters__row > label,
.bulk-parameters__row > span,
.bulk-parameters__filter-label,
.bulk-parameters__filter-label > label {
  font-size: 12px;
  font-weight: 400;
  line-height: 20px;
  color: var(--text-secondary);
  margin-bottom: 0;
}
.bulk-parameters__leverage { position: relative; width: 75px; flex: 0 0 75px; height: var(--bulk-control-height); padding-right: 10px; }
.bulk-parameters__leverage input.no-border { text-align: right; padding-right: 10px; }
.bulk-parameters__suffix { position: absolute; right: 10px; top: 50%; transform: translateY(-50%); margin: 0; line-height: 1; pointer-events: none; }
.bulk-parameters__choices { display: flex; gap: 8px; }
.bulk-parameters__margin-choices { width: 75px; flex: 0 0 75px; gap: 5px; }
.bulk-parameters__margin-choices .bulk-parameters__choice { width: auto; flex: 1 1 0; min-width: 0; padding: 0; }
.bulk-parameters__choice { width: var(--bulk-choice-width); flex: 0 0 var(--bulk-choice-width); height: var(--bulk-control-height); padding: 0 4px; line-height: 18px; }
.bulk-parameters__choice:disabled { cursor: not-allowed; opacity: .45; }
.bulk-parameters__choice.active:disabled { opacity: .8; }
.bulk-parameters__quote-choices { flex-direction: column; }
.bulk-parameters__quote-choices .bulk-parameters__choice { flex: none; }
.bulk-parameters__filters { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 28px; margin-top: 18px; padding-inline: var(--bulk-content-indent); }
.bulk-parameters__filter-label { display: flex; align-items: center; justify-content: space-between; height: var(--bulk-control-height); margin-bottom: 10px; }
.bulk-parameters__filter-label,
.bulk-parameters__filter-label > label { font-weight: 700; color: var(--text-primary); }
.bulk-parameters__exclude-unit-hint { font-weight: 400; color: var(--text-secondary); }
.bulk-parameters__filter-label .insert-btn { height: var(--bulk-control-height); padding: 0 8px; }
.bulk-parameters__exclusion-input { height: var(--bulk-control-height); padding: 0 8px; }
.bulk-parameters__exclusion-input input.no-border { font-size: 12px; }
.bulk-parameters__exclusion-input .input-text-action { border: 0; background: transparent; padding: 0; font-size: 12px; margin-left: 8px; cursor: pointer; }
.bulk-parameters__exclusion-input .input-text-action:hover { color: var(--accent-gold); }
.bulk-parameters__excluded { margin-top: 8px; min-height: var(--bulk-control-height); height: auto; padding: 1px 8px; font-size: 12px; line-height: 16px; color: var(--text-primary); }
.bulk-parameters__pairs { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 20px; }
.bulk-parameters__pairs > span { white-space: nowrap; }
.bulk-parameters__note { margin-left: auto; text-align: right; }
.bulk-parameters__result { height: auto; display: flex; flex-direction: column; justify-content: flex-start; gap: 4px; padding: 12px; font-size: 12px; line-height: 1.5; overflow-wrap: anywhere; }
@media (max-width: 700px) {
  .bulk-parameters__filters { grid-template-columns: 1fr; }
  .bulk-parameters__row { flex-wrap: wrap; }
}
</style>
<style scoped src="@/assets/styles/order-entry-checkbox.css"></style>
<style scoped src="@/assets/styles/more-toggle.css"></style>
<style scoped src="@/assets/styles/utility-tool-title.css"></style>
