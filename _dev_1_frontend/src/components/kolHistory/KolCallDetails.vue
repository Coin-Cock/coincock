<script setup>
import { computed, ref, watch } from 'vue'
import HistoryProcessesTimeInput from '@/components/account/HistoryProcessesTimeInput.vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import TradePairSymbolInput from '@/components/shared/TradePairSymbolInput.vue'
import AlertMarketSelector from '@/components/strategies/alert/shared/AlertMarketSelector.vue'
import AlertPredictionMarketTarget from '@/components/strategies/alert/objects/predictionMarket/AlertPredictionMarketTarget.vue'
import OrderEntryDirectionControls from '@/components/strategies/shared/OrderEntryDirectionControls.vue'
import { syncFuturesActionSideChange } from '@/components/strategies/composables/useFuturesActionSideSync'
import { getNextQuoteCurrencyForExchange } from '@/composables/market/exchangeQuoteRules'
import { usePredictionMarketPreferences } from '@/composables/user/usePredictionMarketPreferences'
import { getSuggestedSymbolByPrefix, readSymbolHistory } from '@/utils/symbolHistory'
import { tGlobal } from '@/i18n'
import api from '@/services/api/client'
import KolMarkIcon from './KolMarkIcon.vue'
import { kolPath, kolText, useKolHistory } from './useKolHistory'

const sourceTabKeys = {
  twitter: { history: 'twitter_monitor_tab_activity', past: 'twitter_past_tab' },
  telegram: { history: 'telegram_monitor_tab_history', past: 'telegram_past_tab' },
}

const props = defineProps({ kolId: { type: String, required: true } })
const emit = defineEmits(['recorded'])
const { source } = useKolHistory()
const submitTextKey = computed(() => kolText + (source.value ? 'submit_' + source.value.platform : 'submit'))
const { predictionMarketEnabled } = usePredictionMarketPreferences()
const market = ref('FUTURES')
const isFutures = computed(() => market.value === 'FUTURES')
const isPrediction = computed(() => market.value === 'PM')
const position = ref('OPEN')
const futuresSide = ref('BUY')
const spotSide = ref('BUY')
const predictionSide = ref('BUY')
const direction = computed({
  get: () => isFutures.value ? futuresSide.value : isPrediction.value ? predictionSide.value : spotSide.value,
  set: value => {
    const side = isFutures.value ? futuresSide : isPrediction.value ? predictionSide : spotSide
    side.value = value
  },
})
const base = ref('')
const quote = ref('USDT')
const strength = ref('medium')
const identifier = ref('')
const picked = ref(null)
const outcome = computed(() => picked.value ? Number(picked.value.outcome_index) === 1 ? 'NO' : 'YES' : '')
const outcomeLabels = computed(() => ({ left: tGlobal(kolText + 'yes'), right: tGlobal(kolText + 'no') }))
const calledAt = ref(source.value?.time || '')
const invalidTime = ref(false)
const busy = ref(false)
const timeKey = ref(0)
const errorKey = ref('')
const noLock = () => false
const noClass = () => ''
const symbolHistory = readSymbolHistory()
const suggestedSymbol = computed(() => getSuggestedSymbolByPrefix(symbolHistory, base.value))

watch(source, value => {
  if (!value) return
  calledAt.value = value.time
  timeKey.value++
})
watch(predictionMarketEnabled, enabled => { if (!enabled && isPrediction.value) market.value = 'FUTURES' })

const cleanSymbol = value => String(value).trim().toUpperCase()
const path = computed(() => `${kolPath}/${props.kolId}/calls`)
const valid = computed(() => Boolean(
  direction.value && strength.value && (!isFutures.value || position.value)
  && (isPrediction.value ? picked.value?.market_question?.trim() && outcome.value
    : /^[A-Z0-9]{1,20}$/.test(cleanSymbol(base.value))
      && /^[A-Z0-9]{1,20}$/.test(cleanSymbol(quote.value)) && cleanSymbol(base.value) !== cleanSymbol(quote.value))
  && !invalidTime.value && (!calledAt.value || Date.parse(calledAt.value) <= Date.now()),
))

function detach() {
  const { platform, tab } = source.value
  const message = tGlobal(kolText + 'detach_confirm', {
    monitor: tGlobal('ui.app.text.social_media_monitor_platform_' + platform),
    tab: tGlobal('ui.app.text.' + sourceTabKeys[platform][tab]),
  })
  if (window.confirm(message)) source.value = null
}

function clearPrediction() {
  picked.value = null
  if (errorKey.value === 'invalid_market') errorKey.value = ''
}
function invalidPrediction() {
  picked.value = null
  errorKey.value = 'invalid_market'
}
function selectedPrediction(option) {
  picked.value = option
  errorKey.value = ''
}
function toggleQuote() { quote.value = getNextQuoteCurrencyForExchange('binance', quote.value) }

function changeFuturesAction(action) {
  syncFuturesActionSideChange({
    nextAction: action, currentAction: position.value, currentSide: futuresSide.value,
    update: (field, value) => {
      const control = field === 'futuresAction' ? position : futuresSide
      control.value = value
    },
  })
}

async function submit() {
  if (!valid.value || busy.value) return
  errorKey.value = ''
  const linked = source.value
  const timestamp = calledAt.value || new Date(Math.floor(Date.now() / 60000) * 60000).toISOString()
  const selection = picked.value
  const isLong = (position.value === 'OPEN') === (futuresSide.value === 'BUY')
  const payload = {
    market: market.value,
    action: isFutures.value ? position.value : direction.value,
    side: isFutures.value ? (isLong ? 'LONG' : 'SHORT') : isPrediction.value ? outcome.value : '',
    base: isPrediction.value ? '' : cleanSymbol(base.value),
    quote: isPrediction.value ? '' : cleanSymbol(quote.value),
    token_id: isPrediction.value ? String(selection.token_id) : '',
    prediction_provider: isPrediction.value ? selection.provider_id : 'polymarket',
    identifier: isPrediction.value ? identifier.value.trim() : '',
    market_question: isPrediction.value ? selection.market_question.trim() : '',
    strength: strength.value,
    called_at: timestamp,
    source: linked && {
      platform: linked.platform, tab: linked.tab, card_id: linked.card_id,
      record_id: linked.record_id, account_id: linked.account_id || '', venue: linked.venue || '',
    },
  }
  busy.value = true
  try {
    const { data } = await api.post(path.value, payload)
    if (source.value === linked) source.value = null
    emit('recorded', data.id)
  } catch (error) {
    errorKey.value = error.response?.data?.detail === 'source_unbound' ? 'source_unbound' : 'failed'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <form class="kol-call-form" @submit.prevent>
    <div class="form-row kol-call-form__row">
      <OrderEntryDirectionControls
        :market-type="market"
        :is-prediction-market="isPrediction"
        :futures-action="position"
        :futures-side="direction"
        :outcome-side="outcome"
        :pm-outcome-labels="outcomeLabels"
        :is-locked="noLock"
        :lock-class="noClass"
        @change-futures-action="changeFuturesAction"
        @change-futures-side="direction = $event"
        @change-spot-side="direction = $event"
        @change-pm-side="direction = $event"
      />
      <AlertMarketSelector v-model:market-type="market" :alert-is-average-mode="true"
        :prediction-market-enabled="predictionMarketEnabled" :is-locked="noLock" :lock-class="noClass" />
    </div>
    <div class="form-row kol-call-form__row kol-call-form__row--asset">
      <div v-if="isPrediction" class="kol-call-form__prediction">
        <AlertPredictionMarketTarget v-model:pm-event-identifier="identifier"
          :is-locked="noLock" :handle-alert-pm-identifier-selected="selectedPrediction"
          :handle-alert-pm-identifier-cleared="clearPrediction" :handle-alert-pm-identifier-parsed="clearPrediction"
          :handle-alert-pm-identifier-parse-error="invalidPrediction">
          <template #label-actions="{ refresh, refreshing, canRefresh }">
            <RefreshBtn v-if="canRefresh" inline :loading="refreshing" @click="refresh" />
          </template>
        </AlertPredictionMarketTarget>
      </div>
      <div v-else class="form-item-group">
        <label>{{ $t(kolText + 'pair') }}</label>
        <TradePairSymbolInput v-model:symbol="base" v-model:quote-currency="quote"
          :suggested-symbol="suggestedSymbol" :separator="isFutures ? '-' : '/'" exchange-id="binance"
          :disabled="busy" @toggle-quote="toggleQuote" @tab-complete="suggestedSymbol && (base = suggestedSymbol)" />
      </div>
      <div class="form-item-group">
        <HistoryProcessesTimeInput :key="timeKey" v-model="calledAt" full-size hide-month-label
          @invalid="invalidTime = $event">
          <template #year-label>{{ $t(kolText + 'time') }}</template>
        </HistoryProcessesTimeInput>
      </div>
    </div>
    <div class="form-row kol-call-form__row">
      <div class="form-item-group">
        <label>{{ $t(kolText + 'strength') }}</label>
        <div class="segmented-control">
          <template v-for="item in ['strong', 'medium', 'weak']" :key="item">
            <input :id="'kol-' + item" v-model="strength" type="radio" :value="item" />
            <label :for="'kol-' + item" :class="'kol-strength-' + item">{{ $t(kolText + item) }}</label>
          </template>
        </div>
      </div>
      <div class="kol-call-form__actions">
        <FloatingTooltip v-if="source" width="max-content" tooltip-class="kol-source-tooltip">
          <button type="button" class="kol-source-mark" :aria-label="$t(kolText + 'detach')" @click="detach">
            <KolMarkIcon />
          </button>
          <template #content><div class="kol-source-body">{{ source.body || '--' }}</div></template>
        </FloatingTooltip>
        <button type="button" class="action-btn btn-purple kol-call-submit" :disabled="!valid || busy" @click="submit">
          {{ $t(submitTextKey) }}
        </button>
      </div>
    </div>
    <p v-if="errorKey" class="kol-call-error" role="alert">{{ $t(kolText + errorKey) }}</p>
  </form>
</template>

<style scoped src="@/assets/styles/order-entry-layout.css"></style>
<style scoped>
.kol-call-form { min-width: 0; container-type: inline-size; }
.kol-call-form__row {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  align-items: end;
}
.kol-call-form__row:last-of-type { margin-bottom: 0; }
.kol-call-form__row > * { width: 100%; min-width: 0; margin-bottom: 0; }
.kol-call-form__row--asset { align-items: stretch; }
.kol-call-form__row--asset > .form-item-group { justify-content: space-between; }
.kol-call-form__prediction :deep(.pm-identifier-picker) {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  height: 100%;
}
.kol-call-form__prediction :deep(.pm-identifier-picker__label-row) { margin-bottom: var(--order-entry-label-gap); }
.kol-call-form :deep(.segmented-control) { min-width: 0; }
.kol-call-form :deep(.scheduled-time-container) { display: grid; grid-template-rows: auto auto; grid-row: auto; gap: 0 6px; }
.kol-call-form :deep(.scheduled-time-container input.no-border) {
  font-variant-numeric: tabular-nums;
}
.kol-call-form__actions { display: flex; gap: 8px; min-width: 0; }
.kol-call-form__actions { align-items: end; }
.kol-call-submit { flex: 1; margin-top: 0; }
.kol-source-mark {
  width: 40px;
  height: 40px;
  display: grid;
  place-items: center;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--accent-gold);
  cursor: pointer;
}
.kol-source-mark svg {
  width: 23px;
  filter: drop-shadow(0 0 2px currentColor);
  animation: kol-mark-glow 1.8s ease-in-out infinite alternate;
}
@keyframes kol-mark-glow {
  from { filter: drop-shadow(0 0 2px currentColor); }
  to { filter: drop-shadow(0 0 7px currentColor); }
}
:global(.floating-tooltip.kol-source-tooltip[role='tooltip']) {
  max-width: min(380px, calc(100vw - 16px));
}
.kol-source-body {
  font-size: 12px;
  line-height: 1.55;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.kol-call-error { color: var(--accent-red); margin: 8px 0 0; }
@container (max-width: 520px) {
  .kol-call-form__row { grid-template-columns: minmax(0, 1fr); row-gap: 12px; }
  .kol-call-form__row:not(:last-of-type) { margin-bottom: 12px; }
}
@media (prefers-reduced-motion: reduce) { .kol-source-mark svg { animation: none; } }
</style>
