<!-- src/components/strategies/StrategyCond.vue -->
<script setup>
import SpotSellAccountHint from '@/components/shared/SpotSellAccountHint.vue'
import GetPositionDataButton, { handlePositionDataAmountTab } from '@/components/strategies/shared/GetPositionDataButton.vue'
import InstantOrderAction from '@/components/shared/InstantOrderAction.vue'
import { useInstantOrder } from '@/components/strategies/composables/useInstantOrder'
import OkxMarginModeButton from '@/components/shared/OkxMarginModeButton.vue'
import { tGlobal } from '@/i18n'
import { computed, ref, watch } from 'vue'
import AmountSlider from '@/components/shared/AmountSlider.vue'
import BaseAmountTemporaryUnlockButton from '@/components/shared/BaseAmountTemporaryUnlockButton.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import HyperliquidHip3SymbolBadge from '@/components/shared/HyperliquidHip3SymbolBadge.vue'
import TradePairSymbolInput from '@/components/shared/TradePairSymbolInput.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import { useLockControl } from '@/composables/shared/useLockControl'
import { useHyperliquidTradePairSubmitBlocked } from '@/composables/hyperliquid/useHyperliquidTradePairSelection'
import { syncFuturesActionSideChange } from '@/components/strategies/composables/useFuturesActionSideSync'
import PredictionMarketIdentifierPicker from '@/components/predictionMarkets/PredictionMarketIdentifierPicker.vue'
import { useCondPredictionMarket } from './cond/useCondPredictionMarket'
import { getPmCentSymbol, normalizePmCentsInputText, normalizePmCentsBlurText } from './predictionMarket/pmShared'

const props = defineProps({
  marketType: String,
  selectedAccount: { type: String, default: '' },
  futuresAction: String,
  futuresSide: String,
  symbol: String,
  suggestedSymbol: String,
  quoteCurrency: String,
  orderMode: String,
  amount: [Number, String],
  showMaxBtn: Boolean,
  maxPosition: [Number, String],
  amountPlaceholder: { type: [Number, String], default: null },
  isFetchingPos: Boolean,
  isSubmitting: Boolean,
  submitBlockedReason: { type: String, default: '' },
  triggerPrice: [Number, String],
  triggerPriceRef: { type: String, default: 'LAST' },
  orderType: { type: String, default: 'LIMIT' },
  orderPrice: [Number, String],
  timeInForce: { type: String, default: 'GTC' },
  exchangeId: { type: String, default: '' },
  mode: { type: String, default: 'STANDALONE' },
  presetParams: { type: Object, default: () => ({}) },
  lockedFields: { type: Array, default: () => [] },
})

const emit = defineEmits([
  'update:marketType',
  'update:futuresAction',
  'update:futuresSide',
  'update:symbol',
  'update:quoteCurrency',
  'update:orderMode',
  'update:amount',
  'update:triggerPrice',
  'update:triggerPriceRef',
  'update:orderType',
  'update:orderPrice',
  'update:timeInForce',
  'handleTabComplete',
  'toggleQuote',
  'handleAmountTab',
  'fillMax',
  'submitTask',
  'refreshPosition',
])

const update = (key, val) => emit(`update:${key}`, val)
const { isLocked, lockClass } = useLockControl(props)
const {
  predictionMarketEnabled, isPredictionMarket, pmForm,
  parsedTitle: pmParsedTitle, selectedOption: pmSelectedOption,
  pickerResetKey: pmIdentifierPickerResetKey, executionTokenId: pmExecutionTokenId,
  outcomeLabels: pmOutcomeLabels,
  handleIdentifierParsed: handlePmIdentifierParsed,
  handleIdentifierSelected: handlePmIdentifierSelected,
  handleIdentifierCleared: handlePmIdentifierCleared,
  positionSharesValue: pmPositionSharesValue, positionSharesText: pmPositionSharesText,
  positionLoading: pmPositionLoading, loadPositionShares: loadPmPositionShares,
} = useCondPredictionMarket(props, update)
const condShowMax = computed(() => isPredictionMarket.value
  ? props.futuresSide === 'SELL' && props.orderMode === 'BY_BASE'
  : props.showMaxBtn)
const condMaxPosition = computed(() => isPredictionMarket.value ? pmPositionSharesValue.value : props.maxPosition)
const condFillMax = () => isPredictionMarket.value ? update('amount', pmPositionSharesText.value) : emit('fillMax')
const condRefresh = () => isPredictionMarket.value ? loadPmPositionShares({ refresh: true }) : emit('refreshPosition')
const condHandlePriceInput = (key, value) => update(key, isPredictionMarket.value ? normalizePmCentsInputText(value) : value)
const condHandlePriceBlur = (key, value) => {
  if (isPredictionMarket.value) update(key, normalizePmCentsBlurText(value))
}
const hyperliquidSubmitBlocked = useHyperliquidTradePairSubmitBlocked()
const condHandleFuturesActionChange = (action) => {
  syncFuturesActionSideChange({
    nextAction: action,
    currentAction: props.futuresAction,
    currentSide: props.futuresSide,
    isActionLocked: isLocked('futuresAction'),
    isSideLocked: isLocked('futuresSide'),
    update,
  })
}
const condSliderValue = ref(0)
const condIsSliderDragging = ref(false)
const COND_SLIDER_NODES = [0, 25, 33, 50, 66, 75, 100]

const condTriggerNormalizeLock = ref(false)
const condOrderNormalizeLock = ref(false)

const condNormalizeOrderType = (raw) => {
  const v = String(raw || '')
    .trim()
    .toUpperCase()
  return v === 'MARKET' ? 'MARKET' : 'LIMIT'
}

const condNormalizeTimeInForce = (raw) => {
  const v = String(raw || '')
    .trim()
    .toUpperCase()
  if (['PO', 'POST_ONLY', 'POSTONLY', 'GTX', 'POST-ONLY'].includes(v)) return 'PO'
  if (v === 'IOC') return 'IOC'
  if (v === 'FOK') return 'FOK'
  if (v === 'FAK') return 'FAK'
  if (v === 'GTC_PO') return 'GTC_PO'
  if (v === 'ALO') return 'ALO'
  return 'GTC'
}

const condToSixSignificantNumber = (raw) => {
  const n = parseFloat(raw)
  if (!Number.isFinite(n) || n <= 0) return null
  return Number(n.toPrecision(6))
}

const condToSixSignificantText = (raw) => {
  const n = condToSixSignificantNumber(raw)
  if (!Number.isFinite(n) || n <= 0) return ''
  return n.toLocaleString('en-US', {
    useGrouping: false,
    maximumSignificantDigits: 6,
  })
}

const condIsTransientPriceInput = (raw) => {
  const s = String(raw ?? '')
  if (!s) return false
  return s === '.' || /^\d+\.$/.test(s) || /^\d+\.\d*0$/.test(s)
}

const condExchangeId = computed(() =>
  String(props.exchangeId || '')
    .trim()
    .toLowerCase(),
)
const condIsSpotMarket = computed(
  () =>
    String(props.marketType || '')
      .trim()
      .toUpperCase() === 'SPOT',
)
const condIsFuturesMarket = computed(
  () =>
    String(props.marketType || '')
      .trim()
      .toUpperCase() === 'FUTURES',
)

const isGateFamily = computed(
  () => condExchangeId.value === 'gate' || condExchangeId.value === 'gateio',
)
const isHyperliquid = computed(() => condExchangeId.value === 'hyperliquid')
const condUsesLocalMonitoring = computed(() => isPredictionMarket.value || (isHyperliquid.value && condIsSpotMarket.value))
const condExecutionVenue = computed(() => condUsesLocalMonitoring.value ? 'LOCAL' : 'EXCHANGE')
const condExecutionVenueOptions = computed(() => [
  { value: 'EXCHANGE', label: tGlobal('strategy.strategy_cond.text.execution_venue_exchange') },
  { value: 'LOCAL', label: tGlobal('strategy.strategy_cond.text.execution_venue_local') },
])
const isBitget = computed(() => condExchangeId.value === 'bitget')
const isBinance = computed(
  () => condExchangeId.value === 'binance' || condExchangeId.value === 'bn',
)
const isBybit = computed(() => condExchangeId.value === 'bybit')

const condTriggerAllowedValues = computed(() => {
  if (isPredictionMarket.value) return ['LAST', 'MID']
  if (condIsSpotMarket.value) {
    if (isBitget.value) return ['LAST', 'MARK']
    return ['LAST']
  }

  if (isHyperliquid.value) return ['LAST']
  if (['okx', 'bybit', 'gate', 'gateio'].includes(condExchangeId.value)) {
    return ['LAST', 'MARK', 'INDEX']
  }
  return ['LAST', 'MARK']
})

const triggerPriceRefOptions = computed(() =>
  condTriggerAllowedValues.value.map((value) => ({
    value,
    label:
      value === 'MARK'
        ? tGlobal('strategy.strategy_trail.text.trigger_price_ref_mark')
        : value === 'INDEX'
          ? tGlobal('strategy.strategy_cond.text.trigger_price_ref_index')
          : value === 'MID'
            ? tGlobal('strategy.strategy_alert.text.price_type_mid_short')
          : tGlobal('strategy.strategy_trail.text.trigger_price_ref_last'),
  })),
)

const condNormalizeTriggerPriceRef = (raw) => {
  const v = String(raw || '')
    .trim()
    .toUpperCase()
  const allowed = triggerPriceRefOptions.value.map((x) => x.value)
  return allowed.includes(v) ? v : triggerPriceRefOptions.value[0].value
}

const isCondMarketOrder = computed(() => condNormalizeOrderType(props.orderType) === 'MARKET')
const condSupportsFuturesPostOnly = computed(
  () => condIsFuturesMarket.value && !isCondMarketOrder.value && (isBinance.value || isBybit.value),
)

const condForceGtc = computed(() => {
  if (condIsSpotMarket.value) return isBitget.value
  return isBitget.value || isGateFamily.value || isHyperliquid.value
})

const condAllowedTimeInForceValues = computed(() => {
  if (isPredictionMarket.value) return isHyperliquid.value ? ['GTC', 'IOC', 'ALO'] : ['GTC', 'GTC_PO', 'FOK', 'FAK']
  if (condIsSpotMarket.value) {
    if (isBitget.value) return ['GTC']
    if (isGateFamily.value) return ['GTC', 'IOC']
    if (isHyperliquid.value) return ['GTC', 'IOC', 'ALO']
    return ['GTC', 'IOC', 'FOK']
  }
  if (condForceGtc.value) {
    return ['GTC']
  }
  const values = ['GTC', 'IOC', 'FOK']
  if (condSupportsFuturesPostOnly.value) values.push('PO')
  return values
})

const condNormalizeTimeInForceByCurrent = (raw) => {
  const normalized = condNormalizeTimeInForce(raw)
  return condAllowedTimeInForceValues.value.includes(normalized)
    ? normalized
    : condAllowedTimeInForceValues.value[0]
}

const condTimeInForceOptions = computed(() =>
  condAllowedTimeInForceValues.value.map((value) => ({
    value,
    label: value === 'GTC_PO'
      ? tGlobal('ui.app.text.prediction_markets_validity_gtc_po')
      : value === 'PO' ? tGlobal('strategy.strategy_cond.text.post_only') : value,
  })),
)

const isTriggerRefLocked = computed(
  () => isLocked('triggerPriceRef') || triggerPriceRefOptions.value.length <= 1,
)

const isTimeInForceLocked = computed(
  () =>
    isLocked('timeInForce') ||
    isCondMarketOrder.value ||
    condAllowedTimeInForceValues.value.length <= 1,
)
const showCondTopSlider = computed(() => {
  if (props.orderMode !== 'BY_BASE') return false
  if (isPredictionMarket.value) return props.futuresSide === 'SELL'
  if (props.marketType === 'FUTURES') return props.futuresAction === 'CLOSE'
  if (props.marketType === 'SPOT') return props.futuresSide === 'SELL'
  return false
})

const submitBtnText = computed(() => {
  if (hyperliquidSubmitBlocked.value) {
    return tGlobal('ui.app.text.hyperliquid_trade_pair_confirm_first')
  }
  if (props.mode === 'EMBEDDED')
    return tGlobal('strategy.strategy_limit.button.confirm_configuration')
  if (props.isSubmitting) return tGlobal('strategy.strategy_limit.button.submitting')
  if (condUsesLocalMonitoring.value)
    return tGlobal('strategy.strategy_cond.button.execute_local_monitor_order')
  return tGlobal('strategy.strategy_cond.button.execute_cond_order')
})

const condButtonClass = computed(() => (props.futuresSide === 'SELL' ? 'btn-red' : ''))

const condOrderTypeLabel = computed(() =>
  isCondMarketOrder.value
    ? tGlobal('strategy.strategy_cond.text.market_order')
    : tGlobal('strategy.strategy_cond.text.limit_order'),
)

const condHandleEnterKey = () => {
  emit('refreshPosition')
}

const condToggleOrderType = () => {
  if (isLocked('orderType')) return
  const next = isCondMarketOrder.value ? 'LIMIT' : 'MARKET'
  update('orderType', next)
}

const condHandleSliderChange = (pct) => {
  if (isLocked('amount')) return
  condIsSliderDragging.value = true
  if (!condMaxPosition.value || parseFloat(condMaxPosition.value) <= 0) return

  const total = parseFloat(condMaxPosition.value)
  const target = total * (pct / 100)
  const valStr = target.toFixed(6).replace(/\.?0+$/, '')
  update('amount', valStr)

  setTimeout(() => {
    condIsSliderDragging.value = false
  }, 100)
}

const condHandleSubmit = () => {
  if (props.submitBlockedReason) {
    alert(props.submitBlockedReason)
    return
  }
  const triggerPrice = condToSixSignificantNumber(props.triggerPrice)
  if (!Number.isFinite(triggerPrice) || triggerPrice <= 0) {
    alert(tGlobal('strategy.strategy_cond.dialog.enter_valid_trigger_price'))
    return
  }

  let limitOrderPrice = null
  if (!isCondMarketOrder.value) {
    limitOrderPrice = condToSixSignificantNumber(props.orderPrice)
    if (!Number.isFinite(limitOrderPrice) || limitOrderPrice <= 0) {
      alert(tGlobal('strategy.strategy_cond.dialog.enter_valid_order_price'))
      return
    }
  }

  if (
    props.mode !== 'EMBEDDED' &&
    !isPredictionMarket.value && condUsesLocalMonitoring.value &&
    !confirm(tGlobal('strategy.strategy_cond.dialog.confirm_hl_spot_local_monitor_order'))
  ) {
    return
  }

  emit('submitTask', {
    instant: takeSubmitInstant(),
    triggerPrice,
    triggerPriceRef: condNormalizeTriggerPriceRef(props.triggerPriceRef),
    orderType: isCondMarketOrder.value ? 'MARKET' : 'LIMIT',
    orderPrice: isCondMarketOrder.value ? null : limitOrderPrice,
    timeInForce: isCondMarketOrder.value
      ? null
      : condNormalizeTimeInForceByCurrent(props.timeInForce),
    marketType: props.marketType,
  })
}

watch(
  () => props.triggerPriceRef,
  (next) => {
    const normalized = condNormalizeTriggerPriceRef(next)
    if (
      normalized !==
      String(next || '')
        .trim()
        .toUpperCase()
    ) {
      update('triggerPriceRef', normalized)
    }
  },
  { immediate: true },
)

watch(
  () => props.orderType,
  (next) => {
    const normalized = condNormalizeOrderType(next)
    if (
      normalized !==
      String(next || '')
        .trim()
        .toUpperCase()
    ) {
      update('orderType', normalized)
    }
  },
  { immediate: true },
)

watch(
  [condAllowedTimeInForceValues, () => props.orderType, () => props.timeInForce],
  ([, , next]) => {
    if (isCondMarketOrder.value) return
    const normalized = condNormalizeTimeInForceByCurrent(next)
    if (
      normalized !==
      String(next || '')
        .trim()
        .toUpperCase()
    ) {
      update('timeInForce', normalized)
    }
  },
  { immediate: true },
)

watch(
  () => props.triggerPrice,
  (next) => {
    if (condTriggerNormalizeLock.value) return
    const raw = String(next ?? '')
    if (!raw || condIsTransientPriceInput(raw)) return
    const normalized = condToSixSignificantText(raw)
    if (!normalized || normalized === raw) return
    condTriggerNormalizeLock.value = true
    update('triggerPrice', normalized)
    condTriggerNormalizeLock.value = false
  },
)

watch(
  () => props.orderPrice,
  (next) => {
    if (condOrderNormalizeLock.value || isCondMarketOrder.value) return
    const raw = String(next ?? '')
    if (!raw || condIsTransientPriceInput(raw)) return
    const normalized = condToSixSignificantText(raw)
    if (!normalized || normalized === raw) return
    condOrderNormalizeLock.value = true
    update('orderPrice', normalized)
    condOrderNormalizeLock.value = false
  },
)

watch(
  () => props.amount,
  (newVal) => {
    if (condIsSliderDragging.value) return
    if (!condMaxPosition.value || parseFloat(condMaxPosition.value) <= 0) {
      condSliderValue.value = 0
      return
    }

    const amt = parseFloat(newVal) || 0
    const max = parseFloat(condMaxPosition.value)
    let pct = (amt / max) * 100
    pct = Math.max(0, Math.min(100, pct))

    if (Math.abs(pct - condSliderValue.value) > 0.01) {
      condSliderValue.value = pct
    }
  },
)

watch(
  () => props.maxPosition,
  () => {
    if (!props.amount) condSliderValue.value = 0
  },
)
const instantScenarioAvailable = computed(() => props.marketType === 'FUTURES' || (props.marketType === 'SPOT' && !['hl', 'hyperliquid'].includes(props.exchangeId)))
const { enabled: instantEnabled, available: instantAvailable, takeSubmitInstant } = useInstantOrder(props, 'cond', instantScenarioAvailable, isLocked)
defineExpose({ pmForm, pmExecutionTokenId, pmSelectedOption })
</script>

<template>
  <div class="strategy-wrapper prediction-market-strategy prediction-market-cond">
    <div class="abs-help-container">
      <InfoIcon
        :title="$t('strategy.strategy_cond.tooltip.conditional_order_description')"
        align="right"
        width="340px"
      >
        <div class="tt-desc">
          {{ $t('strategy.strategy_cond.text.execution_description') }}
        </div>
      </InfoIcon>
    </div>

    <!-- Row 1 -->
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <template v-if="isPredictionMarket">
          <div class="split-labels-row">
            <label class="flex-1">{{ $t('ui.app.text.prediction_markets_direction_label') }}</label>
            <label class="flex-1">{{ $t('ui.app.text.prediction_markets_outcome_label') }}</label>
          </div>
          <div class="split-inputs-row">
            <div class="segmented-control flex-1 pm-direction-control" :class="lockClass('futuresSide')">
              <input type="radio" id="condPmBuy" value="BUY" :checked="futuresSide === 'BUY'" @change="update('futuresSide', 'BUY')" :disabled="isLocked('futuresSide')" />
              <label for="condPmBuy">{{ $t('ui.app.text.prediction_markets_side_buy') }}</label>
              <input type="radio" id="condPmSell" value="SELL" :checked="futuresSide === 'SELL'" @change="update('futuresSide', 'SELL')" :disabled="isLocked('futuresSide')" />
              <label for="condPmSell">{{ $t('ui.app.text.prediction_markets_side_sell') }}</label>
            </div>
            <div class="segmented-control flex-1 pm-outcome-control disabled-mode">
              <input type="radio" id="condPmYes" value="YES" :checked="pmForm.outcomeSide === 'YES'" disabled />
              <label for="condPmYes">{{ pmOutcomeLabels.left }}</label>
              <input type="radio" id="condPmNo" value="NO" :checked="pmForm.outcomeSide === 'NO'" disabled />
              <label for="condPmNo">{{ pmOutcomeLabels.right }}</label>
            </div>
          </div>
        </template>
        <template v-else-if="condIsSpotMarket">
          <label>{{ $t('strategy.strategy_limit.text.spot_direction') }}</label>
          <div class="segmented-control" :class="lockClass('futuresSide')">
            <input
              autocomplete="off"
              type="radio"
              id="fBuy"
              value="BUY"
              :checked="futuresSide === 'BUY'"
              @change="update('futuresSide', 'BUY')"
              :disabled="isLocked('futuresSide')"
            />
            <label for="fBuy">{{ $t('strategy.strategy_limit.text.buy') }}</label>
            <input
              autocomplete="off"
              type="radio"
              id="fSell"
              value="SELL"
              :checked="futuresSide === 'SELL'"
              @change="update('futuresSide', 'SELL')"
              :disabled="isLocked('futuresSide')"
            />
            <label for="fSell">{{ $t('strategy.strategy_limit.text.sell') }}</label>
          </div>
        </template>
        <template v-else>
          <div class="split-labels-row cond-position-direction-labels">
            <label class="flex-1">{{ $t('strategy.strategy_limit.text.position') }}</label>
            <label class="flex-1">{{ $t('strategy.strategy_limit.text.direction') }}</label>
          </div>
          <div class="split-inputs-row">
            <div class="segmented-control flex-1" :class="lockClass('futuresAction')">
              <input
                autocomplete="off"
                type="radio"
                id="fOpen"
                value="OPEN"
                :checked="futuresAction === 'OPEN'"
                @change="condHandleFuturesActionChange('OPEN')"
                :disabled="isLocked('futuresAction')"
              />
              <label for="fOpen">{{ $t('strategy.strategy_limit.text.open_a_position') }}</label>
              <input
                autocomplete="off"
                type="radio"
                id="fClose"
                value="CLOSE"
                :checked="futuresAction === 'CLOSE'"
                @change="condHandleFuturesActionChange('CLOSE')"
                :disabled="isLocked('futuresAction')"
              />
              <label for="fClose">{{ $t('strategy.strategy_limit.text.close_position') }}</label>
            </div>

            <div class="segmented-control flex-1" :class="lockClass('futuresSide')">
              <input
                autocomplete="off"
                type="radio"
                id="fBuy"
                value="BUY"
                :checked="futuresSide === 'BUY'"
                @change="update('futuresSide', 'BUY')"
                :disabled="isLocked('futuresSide')"
              />
              <label for="fBuy">
                <span class="order-entry-side-text is-stacked">{{
                  futuresAction === 'OPEN'
                    ? $t('strategy.strategy_limit.text.open_long')
                    : $t('strategy.strategy_limit.text.empty')
                }}</span>
              </label>
              <input
                autocomplete="off"
                type="radio"
                id="fSell"
                value="SELL"
                :checked="futuresSide === 'SELL'"
                @change="update('futuresSide', 'SELL')"
                :disabled="isLocked('futuresSide')"
              />
              <label for="fSell">
                <span class="order-entry-side-text is-stacked">{{
                  futuresAction === 'OPEN'
                    ? $t('strategy.strategy_limit.text.open_short')
                    : $t('strategy.strategy_limit.text.pinduo')
                }}</span>
              </label>
            </div>
          </div>
        </template>
      </div>

      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_trail.text.execution_venue') }}</label>
        <div class="custom-select-wrapper disabled-mode" :class="lockClass('executionVenue')">
          <CustomSelect
            :modelValue="condExecutionVenue"
            :options="condExecutionVenueOptions"
            storage-key="cond_execution_venue"
            disabled
            :allow-default-when-disabled="!isLocked('executionVenue')"
          />
        </div>
      </div>
    </div>

    <!-- Row 2 -->
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <PredictionMarketIdentifierPicker class="order-entry-aligned-picker"
          v-if="isPredictionMarket"
          :key="pmIdentifierPickerResetKey"
          v-model="pmForm.eventIdentifier"
          :heading-text="pmParsedTitle || $t('ui.app.text.prediction_markets_identifier_label')"
          :placeholder="$t('ui.app.text.prediction_markets_identifier_placeholder_url_or_token_id')"
          :confirmed-option="pmSelectedOption"
          :selected-account="selectedAccount"
          :disabled="isLocked('eventIdentifier')"
          @parsed="handlePmIdentifierParsed($event, pmForm)"
          @selected="handlePmIdentifierSelected($event, pmForm)"
          @cleared="handlePmIdentifierCleared(pmForm)"
          @parse-error="(message) => alert(String(message || ''))"
        >
          <template #label-actions>
            <RefreshBtn inline :loading="pmPositionLoading" @click="condRefresh" :title="$t('strategy.strategy_limit.tooltip.refresh_position_price')" />
          </template>
        </PredictionMarketIdentifierPicker>
        <div v-else class="label-row cond-row2-left-label-row">
          <label>{{ $t('strategy.strategy_limit.text.trading_pair') }}</label>
          <RefreshBtn
            @click="emit('refreshPosition')"
            :title="$t('strategy.strategy_limit.tooltip.refresh_position_price')"
          />
        </div>
        <TradePairSymbolInput
          v-if="!isPredictionMarket"
          :class="lockClass('symbol')"
          :symbol="symbol"
          :suggested-symbol="suggestedSymbol"
          :quote-currency="quoteCurrency"
          :exchange-id="exchangeId"
          :separator="marketType === 'SPOT' ? '/' : '-'"
          :disabled="isLocked('symbol')"
          @update:symbol="update('symbol', $event)"
          @update:quoteCurrency="update('quoteCurrency', $event)"
          @tab-complete="emit('handleTabComplete')"
          @enter="condHandleEnterKey"
          @toggle-quote="emit('toggleQuote')"
        />
      </div>

      <div class="form-item-group">
        <div class="order-mode-label-row">
          <label class="cond-row2-right-label">{{
            $t('strategy.strategy_limit.text.order_mode')
          }}</label>
          <BaseAmountTemporaryUnlockButton
            :show="
              !isPredictionMarket && orderMode === 'BY_BASE' &&
              (marketType === 'FUTURES' ? futuresAction !== 'CLOSE' : futuresSide === 'BUY')
            "
          />
        </div>
        <div class="segmented-control" :class="lockClass('orderMode')">
          <input
            autocomplete="off"
            type="radio"
            id="cond_om_quote"
            value="BY_QUOTE"
            :checked="orderMode === 'BY_QUOTE'"
            @change="update('orderMode', 'BY_QUOTE')"
            :disabled="isLocked('orderMode')"
          />
          <label for="cond_om_quote">{{ $t('strategy.strategy_limit.text.by_amount_u') }}</label>
          <input
            autocomplete="off"
            type="radio"
            id="cond_om_base"
            value="BY_BASE"
            :checked="orderMode === 'BY_BASE'"
            @change="update('orderMode', 'BY_BASE')"
            :disabled="isLocked('orderMode')"
          />
          <label for="cond_om_base">{{
            isPredictionMarket ? $t('ui.app.text.prediction_markets_order_mode_by_shares') : $t('strategy.strategy_limit.text.by_currency_amount')
          }}</label>
        </div>
      </div>
    </div>

    <!-- Row 3 -->
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <label class="cond-row3-trigger-label">{{
          $t('strategy.strategy_cond.text.trigger_price')
        }}</label>
        <div class="split-inputs-row">
          <div
            class="input-wrapper smart-input-wrapper callback-wrapper flex-1"
            :class="[lockClass('triggerPrice'), { 'pm-cents-input-wrapper': isPredictionMarket }]"
          >
            <input
              autocomplete="off"
              v-number-input
              :min="isPredictionMarket ? undefined : 0"
              :type="isPredictionMarket ? 'text' : 'number'"
              inputmode="decimal"
              :value="triggerPrice"
              @input="condHandlePriceInput('triggerPrice', $event.target.value)"
              @blur="condHandlePriceBlur('triggerPrice', $event.target.value)"
              class="no-border padding-left"
              :placeholder="$t('strategy.strategy_limit.text.please_enter_price')"
              :disabled="isLocked('triggerPrice')"
              :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
            />
            <span v-if="isPredictionMarket" class="pm-cents-suffix-inline">{{ getPmCentSymbol() }}</span>
          </div>
          <div
            class="sub-item-col flex-1 cond-centered-select"
            :class="[{ 'disabled-mode': isTriggerRefLocked }, lockClass('triggerPriceRef')]"
          >
            <CustomSelect
              :modelValue="triggerPriceRef"
              @update:modelValue="(val) => update('triggerPriceRef', val)"
              :options="triggerPriceRefOptions"
              :disabled="isTriggerRefLocked"
              :storage-key="isPredictionMarket ? 'cond_pm_trigger_price_type' : 'cond_trigger_price_ref_default'"
            />
          </div>
        </div>
      </div>

      <div class="form-item-group">
        <div class="label-row">
          <label class="cond-row3-amount-label">{{
            orderMode === 'BY_QUOTE'
              ? $t('strategy.strategy_limit.text.order_amount_u')
              : isPredictionMarket
                ? $t('ui.app.text.prediction_markets_amount_shares_label')
                : $t('strategy.strategy_limit.text.amount_currency_placed')
          }}</label>
          <SpotSellAccountHint :exchange-id="exchangeId" :market-type="marketType" :side="futuresSide" :order-mode="orderMode" />
        </div>
        <div class="input-wrapper" :class="[lockClass('amount'), { 'suffix-input': condShowMax }]">
          <OkxMarginModeButton />
          <input
            v-number-input
            min="0"
            type="number"
            :value="amount"
            @input="update('amount', $event.target.value)"
            @keydown.tab="handlePositionDataAmountTab($event, () => emit('handleAmountTab'))"
            autocomplete="off"
            :placeholder="
              amountPlaceholder ??
              ((isPredictionMarket ? pmPositionLoading : isFetchingPos) && (!condMaxPosition || condMaxPosition == 0)
                ? '...'
                : condShowMax
                  ? condMaxPosition
                  : '0.00')
            "
            class="no-border"
            :disabled="isLocked('amount')"
            :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
          />
          <span v-if="condShowMax && !isLocked('amount')" class="max-btn" @click="condFillMax"
            >MAX</span
          >
          <GetPositionDataButton
            v-if="mode !== 'EMBEDDED' && !isPredictionMarket && showCondTopSlider && !isLocked('amount')"
            :account-id="selectedAccount"
            :market-type="marketType"
          />
        </div>
      </div>
    </div>

    <!-- Row 4 -->
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_cond.text.order_price') }}</label>
        <div class="split-inputs-row">
          <template v-if="!isCondMarketOrder">
            <div
              class="input-wrapper smart-input-wrapper callback-wrapper flex-1"
              :class="[lockClass('orderPrice'), { 'pm-cents-input-wrapper': isPredictionMarket }]"
            >
              <input
                autocomplete="off"
                v-number-input
                :min="isPredictionMarket ? undefined : 0"
                :type="isPredictionMarket ? 'text' : 'number'"
                inputmode="decimal"
                :value="orderPrice"
                @input="condHandlePriceInput('orderPrice', $event.target.value)"
                @blur="condHandlePriceBlur('orderPrice', $event.target.value)"
                class="no-border padding-left"
                :placeholder="$t('strategy.strategy_limit.text.please_enter_price')"
                :disabled="isLocked('orderPrice')"
                :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
              />
              <span v-if="isPredictionMarket" class="pm-cents-suffix-inline">{{ getPmCentSymbol() }}</span>
            </div>
          </template>
          <div v-else class="input-wrapper smart-input-wrapper callback-wrapper flex-1 disabled">
            <input
              autocomplete="off"
              type="text"
              class="no-border"
              value="--"
              disabled
              style="text-align: center"
            />
          </div>
          <div class="sub-item-col flex-1">
            <button
              class="condition-btn cond-order-type-btn"
              :class="lockClass('orderType')"
              @click="condToggleOrderType"
              :disabled="isLocked('orderType')"
            >
              {{ condOrderTypeLabel }}
            </button>
          </div>
        </div>
      </div>

      <div class="form-item-group">
        <template v-if="isCondMarketOrder">
          <div class="top-row-dynamic">
            <div v-if="showCondTopSlider" class="slider-row-full">
              <AmountSlider
                v-if="!isLocked('amount')"
                v-model="condSliderValue"
                @change="condHandleSliderChange"
                :snap-nodes="COND_SLIDER_NODES"
              />
            </div>
            <div v-else class="split-labels-row down-aligned" style="width: 100%">
              <label class="flex-1">&nbsp;</label>
              <label class="flex-1">&nbsp;</label>
            </div>
          </div>
          <InstantOrderAction
            :available="instantAvailable"
            v-model="instantEnabled"
            :locked="isLocked('instant')"
            :lock-class="lockClass('instant')"
            :disabled="isSubmitting"
          >
            <GuardedActionButton
              :button-class="['action-btn', 'cond-submit-btn', condButtonClass]"
              :disabled="isSubmitting || hyperliquidSubmitBlocked || Boolean(submitBlockedReason)"
              :disabled-reason="submitBlockedReason"
              @click="condHandleSubmit"
            >
              {{ submitBtnText }}
            </GuardedActionButton>
          </InstantOrderAction>
        </template>
        <template v-else>
          <div class="top-row-dynamic">
            <div v-if="showCondTopSlider" class="slider-row-full">
              <AmountSlider
                v-if="!isLocked('amount')"
                v-model="condSliderValue"
                @change="condHandleSliderChange"
                :snap-nodes="COND_SLIDER_NODES"
              />
            </div>
            <div v-else class="split-labels-row down-aligned" style="width: 100%">
              <label class="flex-2">{{ $t('strategy.strategy_limit.text.effective_time') }}</label>
              <label class="flex-3">&nbsp;</label>
            </div>
          </div>
          <div class="split-inputs-row">
            <div
              class="sub-item-col flex-2"
              :class="[{ 'disabled-mode': isTimeInForceLocked }, lockClass('timeInForce')]"
            >
              <CustomSelect
                :modelValue="timeInForce"
                @update:modelValue="(val) => update('timeInForce', val)"
                :options="condTimeInForceOptions"
                :disabled="isTimeInForceLocked"
                storageKey="cond_tif_default"
              />
            </div>
            <div class="sub-item-col flex-3">
              <InstantOrderAction
                :available="instantAvailable"
                v-model="instantEnabled"
                :locked="isLocked('instant')"
                :lock-class="lockClass('instant')"
                :disabled="isSubmitting"
              >
                <GuardedActionButton
                  :button-class="['action-btn', 'cond-submit-btn', condButtonClass]"
                  :disabled="isSubmitting || hyperliquidSubmitBlocked || Boolean(submitBlockedReason)"
                  :disabled-reason="submitBlockedReason"
                  @click="condHandleSubmit"
                >
                  {{ submitBtnText }}
                </GuardedActionButton>
              </InstantOrderAction>
            </div>
          </div>
        </template>
      </div>
    </div>
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_trail.text.market_type') }}</label>
        <div class="segmented-control market-type-control" :class="lockClass('marketType')">
          <input type="radio" id="cond_market_futures" value="FUTURES" :checked="marketType === 'FUTURES'" @change="update('marketType', 'FUTURES')" :disabled="isLocked('marketType')" />
          <label for="cond_market_futures">{{ $t('strategy.strategy_trail.text.futures') }}</label>
          <input type="radio" id="cond_market_spot" value="SPOT" :checked="marketType === 'SPOT'" @change="update('marketType', 'SPOT')" :disabled="isLocked('marketType')" />
          <label for="cond_market_spot">{{ $t('strategy.strategy_trail.text.spot_goods') }}</label>
          <template v-if="predictionMarketEnabled">
            <input type="radio" id="cond_market_pm" value="PM" :checked="marketType === 'PM'" @change="update('marketType', 'PM')" :disabled="isLocked('marketType')" />
            <label for="cond_market_pm">{{ $t('ui.app.text.sidebar_prediction_markets') }}</label>
          </template>
        </div>
      </div>
      <div class="form-item-group empty-group"></div>
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/predictionMarket/pm-strategy.css"></style>
<style scoped>
.strategy-wrapper {
  display: flex;
  flex-direction: column;
  position: relative;
}

.form-row {
  gap: 20px;
  align-items: flex-end;
}


.form-item-group {
  position: relative;
}

.label-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 4px;
  height: 17px;
}

.empty-group {
  min-height: 61px;
}

.flex-1 {
  flex: 1;
  min-width: 0;
}

.flex-2 {
  flex: 2;
  min-width: 0;
}

.flex-3 {
  flex: 3;
  min-width: 0;
}

.sub-item-col {
  display: flex;
  min-width: 0;
}

.padding-left {
  padding-left: 12px;
}

.cond-order-type-btn {
  width: 100%;
  height: 40px;
  font-size: 12px;
  font-weight: 400;
  padding-bottom: 0;
  font-family: var(--font-binance);
}

.cond-submit-btn {
  margin-top: 0;
}

.top-row-dynamic {
  width: 100%;
  height: 21px;
  display: flex;
  align-items: center;
  margin-bottom: 0;
}

.slider-row-full {
  width: 100%;
  height: 17px;
  margin-bottom: 4px;
  display: flex;
  align-items: center;
}

.cond-row3-trigger-label {
  margin-bottom: 8px;
}

.cond-row3-amount-label {
  margin-bottom: 6px;
}

.cond-row2-left-label-row {
  margin-bottom: 6px;
  height: 17px;
  align-items: center;
}

.cond-row2-right-label {
  margin-bottom: 6px;
}

.cond-position-direction-labels {
  margin-bottom: 4px;
  align-items: center;
  height: 17px;
}

.cond-position-direction-labels label {
  line-height: 17px;
}

.cond-centered-select :deep(.custom-select-trigger) {
  position: relative;
  justify-content: center;
  align-items: center;
  padding: 0 30px 0 30px;
  font-size: 12px;
}

.cond-centered-select :deep(.trigger-text) {
  position: absolute;
  left: 0;
  top: 0;
  width: 100%;
  text-align: center;
  font-size: 12px;
  font-weight: 400;
  line-height: 40px;
  pointer-events: none;
}

.cond-centered-select :deep(.custom-select-trigger .arrow) {
  position: absolute;
  right: 10px;
  top: 50%;
  transform: translateY(-50%);
  margin-left: 0;
}
</style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
