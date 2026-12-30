<script setup>
import { useLadderForm, ladderText } from '@/components/strategies/ladder/useLadderForm'
import PriceRangeDirectionGlyph from '@/components/shared/PriceRangeDirectionGlyph.vue'
import SpotSellAccountHint from '@/components/shared/SpotSellAccountHint.vue'
import GetPositionDataButton, { handlePositionDataAmountTab } from '@/components/strategies/shared/GetPositionDataButton.vue'
import OkxMarginModeButton from '@/components/shared/OkxMarginModeButton.vue'
import { tGlobal } from '@/i18n'
import { computed, onMounted, ref, watch } from 'vue'
import AmountSlider from '@/components/shared/AmountSlider.vue'
import BaseAmountTemporaryUnlockButton from '@/components/shared/BaseAmountTemporaryUnlockButton.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import TradePairSymbolInput from '@/components/shared/TradePairSymbolInput.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import PredictionMarketIdentifierPicker from '@/components/predictionMarkets/PredictionMarketIdentifierPicker.vue'
import { useLockControl } from '@/composables/shared/useLockControl'
import { usePredictionMarketPreferences } from '@/composables/user/usePredictionMarketPreferences'
import { POSITION_SCENE_KEYS } from '@/composables/market/runtimeSceneLabels'
import { useHyperliquidTradePairSubmitBlocked } from '@/composables/hyperliquid/useHyperliquidTradePairSelection'
import { syncFuturesActionSideChange } from '@/components/strategies/composables/useFuturesActionSideSync'
import { resolveFirstSubmitBlockReason } from '@/utils/submitValidation'
import {
  applyPmIdentifierPreset,
  buildPmActivationPriceTypePayload,
  buildPmIdentifierSubmitFields,
  convertPmCentsTextToPrice,
  formatPmOptionalPriceText,
  getPmActivationPriceTypeLabel,
  getPmCentSymbol,
  isPredictionMarketMarketType,
  normalizePmActivationPriceType,
  normalizePredictionMarketMarketInput,
  normalizePmCentsBlurText,
  normalizePmCentsInputText,
  parsePmCentsNumber,
  resolvePmProviderAccountMismatchReason,
  usePredictionMarketIdentifierState,
  usePredictionMarketPositionShares,
} from '@/components/strategies/predictionMarket/pmShared'

const props = defineProps({
  marketType: String,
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
  triggerCondition: String,
  pmTriggerPriceType: { type: String, default: 'LAST' },
  exchangeId: { type: String, default: '' },
  hyperliquidDexType: { type: String, default: '' },
  stepSize: Number,
  minNotional: Number,
  minSize: Number,
  tickSize: Number,
  selectedAccount: { type: String, default: '' },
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
  'update:pmTriggerPriceType',
  'toggleTriggerCondition',
  'handleTabComplete',
  'toggleQuote',
  'handleAmountTab',
  'fillMax',
  'submitTask',
  'refreshPosition',
])

const update = (key, val) => emit(`update:${key}`, val)
const { isLocked, lockClass } = useLockControl(props)
const hyperliquidSubmitBlocked = useHyperliquidTradePairSubmitBlocked()
const { predictionMarketEnabled } = usePredictionMarketPreferences()
const isPredictionMarket = computed(() => isPredictionMarketMarketType(props.marketType))
const effectiveHyperliquidSubmitBlocked = computed(
  () => !isPredictionMarket.value && hyperliquidSubmitBlocked.value,
)
const LIMIT_PM_SIDE_STORAGE_KEY = 'pm_ladder_side_default'
const LIMIT_PM_OUTCOME_STORAGE_KEY = 'pm_ladder_outcome_side_default'
const LIMIT_PM_IDENTIFIER_MODE_STORAGE_KEY = 'pm_ladder_identifier_mode_default'
const PM_AMOUNT_SLIDER_NODES = [0, 25, 33, 50, 66, 75, 100]
const limitNormalizedPmTriggerPriceType = computed(() =>
  normalizePmActivationPriceType(props.pmTriggerPriceType),
)
const limitPmTriggerPriceTypeLabel = computed(() =>
  getPmActivationPriceTypeLabel(limitNormalizedPmTriggerPriceType.value),
)
const limitTogglePmTriggerPriceType = () => {
  if (!isPredictionMarket.value || isLocked('pmTriggerPriceType')) return
  update('pmTriggerPriceType', limitNormalizedPmTriggerPriceType.value === 'MID' ? 'LAST' : 'MID')
}

const limitPmNormalizeSide = (raw) =>
  String(raw || '').trim().toUpperCase() === 'SELL' ? 'SELL' : 'BUY'
const limitPmNormalizeOutcomeSide = (raw) =>
  String(raw || '').trim().toUpperCase() === 'NO' ? 'NO' : 'YES'
const limitPmResolveOrderModeBySide = (side) =>
  limitPmNormalizeSide(side) === 'SELL' ? 'BY_BASE' : 'BY_QUOTE'
const limitPmReadStoredSide = () => {
  const saved = typeof localStorage !== 'undefined' ? localStorage.getItem(LIMIT_PM_SIDE_STORAGE_KEY) : ''
  return limitPmNormalizeSide(saved)
}
const limitPmReadStoredOutcomeSide = () => {
  const saved =
    typeof localStorage !== 'undefined' ? localStorage.getItem(LIMIT_PM_OUTCOME_STORAGE_KEY) : ''
  return limitPmNormalizeOutcomeSide(saved)
}
const limitPmNormalizeIdentifierMode = (raw) =>
  String(raw || '').trim().toUpperCase() === 'TOKEN_ID' ? 'TOKEN_ID' : 'URL'
const limitPmReadStoredIdentifierMode = () => {
  const saved =
    typeof localStorage !== 'undefined'
      ? localStorage.getItem(LIMIT_PM_IDENTIFIER_MODE_STORAGE_KEY)
      : ''
  return limitPmNormalizeIdentifierMode(saved)
}

const handleFuturesActionChange = (action) => {
  syncFuturesActionSideChange({
    nextAction: action,
    currentAction: props.futuresAction,
    currentSide: props.futuresSide,
    isActionLocked: isLocked('futuresAction'),
    isSideLocked: isLocked('futuresSide'),
    update,
  })
}

const limitSliderValue = ref(0)
const limitIsSliderDragging = ref(false)
const CHASE_NODES = [0, 25, 33, 50, 66, 75, 100]
const limitInitialPmSide = limitPmReadStoredSide()
const limitPmForm = ref({
  eventIdentifier: '',
  identifierMode: limitPmReadStoredIdentifierMode(),
  outcomeSide: limitPmReadStoredOutcomeSide(),
  triggerPrice: '',
})
const limitPmAmountSliderValue = ref(0)
const limitPmAmountSliderDragging = ref(false)

const {
  parsedTitle: limitPmParsedTitle,
  parsedOptions: limitPmParsedOptions,
  selectedOption: limitPmSelectedOption,
  pickerResetKey: limitPmIdentifierPickerResetKey,
  executionTokenId: limitPmExecutionTokenId,
  outcomeLabels: limitPmOutcomeLabels,
  resetResolvedSelectionState: resetLimitPmResolvedSelectionState,
  handleIdentifierParsed: baseHandleLimitPmIdentifierParsed,
  handleIdentifierSelected: baseHandleLimitPmIdentifierSelected,
  handleIdentifierCleared: baseHandleLimitPmIdentifierCleared,
} = usePredictionMarketIdentifierState()
const {
  positionSharesValue: limitPmPositionSharesValue,
  positionSharesText: limitPmPositionSharesText,
  positionLoading: limitPmPositionLoading,
  loadPositionShares: loadLimitPmPositionShares,
  resetPositionShares: resetLimitPmPositionShares,
} = usePredictionMarketPositionShares({
  selectedAccountRef: computed(() => props.selectedAccount),
  tokenIdRef: limitPmExecutionTokenId,
  enabledRef: isPredictionMarket,
  debugLabel: 'PM-LIMIT-IN-LIMIT',
})

const limitPmIdentifierHeadingText = computed(
  () => limitPmParsedTitle.value || tGlobal('ui.app.text.prediction_markets_identifier_label'),
)
const limitPmIdentifierPlaceholder = computed(() =>
  tGlobal('ui.app.text.prediction_markets_identifier_placeholder_url_or_token_id'),
)
const limitPmProviderAccountMismatchReason = computed(() =>
  isPredictionMarket.value
    ? resolvePmProviderAccountMismatchReason({
        form: limitPmForm.value,
        selectedOption: limitPmSelectedOption.value,
        selectedAccount: props.selectedAccount,
      })
    : '',
)
const limitPmShowAmountMaxTools = computed(
  () => isPredictionMarket.value && props.futuresSide === 'SELL' && props.orderMode === 'BY_BASE',
)
const limitPmAmountInputStep = computed(() => (props.orderMode === 'BY_BASE' ? 'any' : '0.01'))
const limitPmOrderAmountLabel = computed(() =>
  props.orderMode === 'BY_QUOTE'
    ? tGlobal('ui.app.text.prediction_markets_amount_label')
    : tGlobal('ui.app.text.prediction_markets_amount_shares_label'),
)
const limitPmOrderAmountPlaceholder = computed(() => {
  if (limitPmShowAmountMaxTools.value) {
    if (limitPmPositionLoading.value && limitPmExecutionTokenId.value) return '...'
    if (limitPmExecutionTokenId.value) return limitPmPositionSharesText.value
  }
  return props.orderMode === 'BY_QUOTE'
    ? tGlobal('ui.app.text.prediction_markets_amount_placeholder')
    : tGlobal('ui.app.text.prediction_markets_amount_shares_placeholder')
})
const limitParsePositiveNumber = (rawValue) => {
  const text = String(rawValue || '').trim()
  if (!text) return null
  const parsed = Number(text)
  if (!Number.isFinite(parsed) || parsed <= 0) return null
  return parsed
}

const limitApplyPmPreset = (raw) => {
  if (!raw || typeof raw !== 'object') return
  const source =
    raw.params && typeof raw.params === 'object'
      ? { ...raw, ...raw.params }
      : raw
  const copiedTokenId = String(
    source.selectedTokenId || source.selected_token_id || source.token_id || '',
  ).trim()
  const nextEventIdentifier = String(
    copiedTokenId ||
      source.eventIdentifier ||
      source.event_identifier ||
      source.originalEventIdentifier ||
      source.original_event_identifier ||
      '',
  ).trim()
  const nextSide = limitPmNormalizeSide(source.side || props.futuresSide || limitInitialPmSide)

  if (nextSide !== props.futuresSide) update('futuresSide', nextSide)
  const presetOrderMode = source.orderMode ?? source.order_mode
  if (presetOrderMode !== undefined && presetOrderMode !== null && String(presetOrderMode).trim()) {
    update(
      'orderMode',
      String(presetOrderMode).trim().toUpperCase() === 'BY_BASE' ? 'BY_BASE' : 'BY_QUOTE',
    )
  } else {
    update('orderMode', limitPmResolveOrderModeBySide(nextSide))
  }
  if (source.amount !== undefined && source.amount !== null) {
    update('amount', String(source.amount || ''))
  }

  limitPmForm.value.eventIdentifier = nextEventIdentifier
  limitPmForm.value.identifierMode = limitPmNormalizeIdentifierMode(
    copiedTokenId ? 'TOKEN_ID' : source.identifierMode || source.identifier_mode,
  )
  limitPmForm.value.outcomeSide = limitPmNormalizeOutcomeSide(
    source.outcomeSide || source.outcome_side || limitPmForm.value.outcomeSide,
  )
  limitPmForm.value.triggerPrice = formatPmOptionalPriceText(source.triggerPrice ?? source.trigger_price ?? '')

  resetLimitPmResolvedSelectionState()
  applyPmIdentifierPreset({
    presetParams: source,
    formRef: limitPmForm,
    selectedOptionRef: limitPmSelectedOption,
    parsedTitleRef: limitPmParsedTitle,
    parsedOptionsRef: limitPmParsedOptions,
  })
}

const limitHandlePmSideChange = (side) => {
  if (isLocked('futuresSide')) return
  const normalized = limitPmNormalizeSide(side)
  update('futuresSide', normalized)
  if (props.mode !== 'EMBEDDED') {
    update('orderMode', limitPmResolveOrderModeBySide(normalized))
  }
}

const limitRefreshPmRuntime = () => {
  void loadLimitPmPositionShares({
    refresh: true,
    scene: POSITION_SCENE_KEYS.TRADING_PANEL_MANUAL_REFRESH,
  })
}

watch(
  () => props.presetParams,
  (next) => {
    if (!next || typeof next !== 'object') return
    const source = {
      ...next,
      ...(next.params && typeof next.params === 'object' ? next.params : {}),
    }
    if (
      isPredictionMarketMarketType(source.marketType || source.market_type || props.marketType)
    ) {
      limitApplyPmPreset(source)
    }
  },
  { immediate: true, deep: true },
)

const limitHandleEnterKey = () => {
  emit('refreshPosition')
}

const submitBtnText = computed(() => {
  if (effectiveHyperliquidSubmitBlocked.value) {
    return tGlobal('ui.app.text.hyperliquid_trade_pair_confirm_first')
  }
  if (props.mode === 'EMBEDDED') return tGlobal('strategy.strategy_limit.button.confirm_configuration')
  if (props.isSubmitting) return tGlobal('strategy.strategy_limit.button.submitting')
  return isPredictionMarket.value
    ? tGlobal('strategy.strategy_limit.button.execute_pm_limit_order')
    : tGlobal('strategy.strategy_limit.button.execute_limit_order')
})

const limitButtonClass = computed(() => {
  return props.futuresSide === 'SELL' ? 'btn-red' : ''
})

const limitHandleSliderChange = (pct) => {
  if (isLocked('amount')) return
  limitIsSliderDragging.value = true
  if (!props.maxPosition || parseFloat(props.maxPosition) <= 0) return

  const total = parseFloat(props.maxPosition)
  const target = total * (pct / 100)
  const valStr = target.toFixed(6).replace(/\.?0+$/, '')
  update('amount', valStr)

  setTimeout(() => {
    limitIsSliderDragging.value = false
  }, 100)
}

watch(
  () => props.amount,
  (newVal) => {
    if (isPredictionMarket.value) {
      if (limitPmAmountSliderDragging.value) return
      if (!limitPmShowAmountMaxTools.value || limitPmPositionSharesValue.value <= 0) {
        limitPmAmountSliderValue.value = 0
        return
      }

      const amt = parseFloat(newVal) || 0
      const pct = Math.max(0, Math.min(100, (amt / limitPmPositionSharesValue.value) * 100))
      if (Math.abs(pct - limitPmAmountSliderValue.value) > 0.01) {
        limitPmAmountSliderValue.value = pct
      }
      return
    }

    if (limitIsSliderDragging.value) return
    if (!props.maxPosition || parseFloat(props.maxPosition) <= 0) {
      limitSliderValue.value = 0
      return
    }

    const amt = parseFloat(newVal) || 0
    const max = parseFloat(props.maxPosition)
    let pct = (amt / max) * 100
    pct = Math.max(0, Math.min(100, pct))

    if (Math.abs(pct - limitSliderValue.value) > 0.01) {
      limitSliderValue.value = pct
    }
  },
)

watch(
  () => props.maxPosition,
  () => {
    if (!props.amount) limitSliderValue.value = 0
  },
)

const showSlider = computed(() => {
  if (props.orderMode !== 'BY_BASE') return false
  if (props.marketType === 'FUTURES') return props.futuresAction === 'CLOSE'
  if (props.marketType === 'SPOT') return props.futuresSide === 'SELL'
  return false
})

const limitSyncPmTriggerPriceInput = (event, nextValue) => {
  const input = event?.target
  if (input && input.value !== nextValue) {
    input.value = nextValue
  }
  limitPmForm.value.triggerPrice = nextValue
}

const limitHandlePmTriggerPriceInput = (event) => {
  limitSyncPmTriggerPriceInput(
    event,
    normalizePmCentsInputText(event?.target?.value),
  )
}

const limitNormalizePmTriggerPriceBlur = (event) => {
  limitSyncPmTriggerPriceInput(
    event,
    normalizePmCentsBlurText(event?.target?.value ?? limitPmForm.value.triggerPrice, {
      allowZero: false,
      allowHundred: false,
    }),
  )
}

const limitFillPmMaxShares = () => {
  if (!limitPmShowAmountMaxTools.value) return
  update('amount', limitPmPositionSharesText.value)
}

const limitHandlePmAmountTab = (event) => {
  if (String(props.amount || '').trim()) return
  if (!limitPmShowAmountMaxTools.value) return
  event?.preventDefault()
  limitFillPmMaxShares()
}

const limitHandleAmountTabKey = (event) => {
  if (isPredictionMarket.value) {
    limitHandlePmAmountTab(event)
    return
  }
  handlePositionDataAmountTab(event, () => emit('handleAmountTab'))
}

const limitHandlePmAmountSliderChange = (pct) => {
  if (isLocked('amount') || !limitPmShowAmountMaxTools.value) return
  limitPmAmountSliderDragging.value = true
  const target = limitPmPositionSharesValue.value * (pct / 100)
  update('amount', target.toFixed(8).replace(/\.?0+$/, ''))
  setTimeout(() => {
    limitPmAmountSliderDragging.value = false
  }, 100)
}

const limitSubmitBlockedReason = computed(() =>
  resolveFirstSubmitBlockReason([
    {
      valid: !props.submitBlockedReason,
      reason: props.submitBlockedReason,
    },
    { valid: !ladder.reason.value, reason: ladder.reason.value },
    {
      when: isPredictionMarket.value && !predictionMarketEnabled.value,
      valid: false,
      reason: tGlobal('ui.app.text.settings_preferences_prediction_market_disabled'),
    },
    {
      when: isPredictionMarket.value,
      valid: Boolean(String(limitPmForm.value.eventIdentifier || '').trim()),
      reason: tGlobal('ui.app.text.prediction_markets_fill_identifier_first'),
    },
    {
      when: isPredictionMarket.value,
      valid: Boolean(normalizePredictionMarketMarketInput(limitPmForm.value.eventIdentifier)),
      reason: tGlobal('ui.app.text.prediction_markets_invalid_specific_market_link'),
    },
    {
      when: isPredictionMarket.value,
      valid: Boolean(limitPmExecutionTokenId.value),
      reason: tGlobal('ui.app.text.prediction_markets_choose_specific_market_first'),
    },
    {
      when: isPredictionMarket.value,
      valid: !limitPmProviderAccountMismatchReason.value,
      reason: limitPmProviderAccountMismatchReason.value,
    },
    {
      when: isPredictionMarket.value,
      valid: limitParsePositiveNumber(props.amount) !== null,
      reason: tGlobal('ui.app.text.prediction_markets_fill_amount_first'),
    },
  ]),
)

const limitHandleSubmit = () => {
  if (limitSubmitBlockedReason.value) {
    alert(limitSubmitBlockedReason.value)
    return
  }

  const payload = ladder.buildPayload()
  if (!isPredictionMarket.value) {
    emit('submitTask', payload)
    return
  }

  const triggerPriceText = String(limitPmForm.value.triggerPrice || '').trim()
  const parsedTrigger = parsePmCentsNumber(triggerPriceText, {
    allowZero: false,
    allowHundred: false,
  })
  if (triggerPriceText && parsedTrigger === null) {
    alert(tGlobal('strategy.strategy_cond.dialog.enter_valid_trigger_price'))
    return
  }

  emit('submitTask', {
    ...payload,
    ...(parsedTrigger > 0 ? {
      triggerPrice: convertPmCentsTextToPrice(triggerPriceText),
      triggerCondition: props.triggerCondition,
      ...buildPmActivationPriceTypePayload(limitNormalizedPmTriggerPriceType.value),
    } : {}),
  })
}

onMounted(() => {
  if (props.marketType === 'PM') {
    const initialSide = limitPmNormalizeSide(props.futuresSide || limitInitialPmSide)
    if (props.futuresSide !== initialSide) update('futuresSide', initialSide)
    if (!props.orderMode) update('orderMode', limitPmResolveOrderModeBySide(initialSide))
  }
})

watch(
  () => [predictionMarketEnabled.value, props.marketType],
  ([enabled, marketType]) => {
    if (enabled) return
    if (!isPredictionMarketMarketType(marketType)) return
    update('marketType', 'FUTURES')
  },
  { immediate: true },
)

watch(
  () => props.marketType,
  (marketType) => {
    if (!isPredictionMarketMarketType(marketType)) {
      resetLimitPmPositionShares()
      return
    }

    const normalizedSide = limitPmNormalizeSide(props.futuresSide || limitInitialPmSide)
    if (normalizedSide !== props.futuresSide) {
      update('futuresSide', normalizedSide)
    }
    if (props.mode !== 'EMBEDDED') {
      update('orderMode', limitPmResolveOrderModeBySide(normalizedSide))
    }
  },
  { immediate: true },
)

watch(
  () => [props.selectedAccount, limitPmExecutionTokenId.value, props.futuresSide, props.orderMode, props.marketType],
  () => {
    if (!isPredictionMarket.value) {
      resetLimitPmPositionShares()
      return
    }
    void loadLimitPmPositionShares()
  },
  { immediate: true },
)

watch(
  () => [props.futuresSide, limitPmForm.value.outcomeSide],
  ([side, outcomeSide]) => {
    if (!isPredictionMarket.value) return
    const normalizedSide = limitPmNormalizeSide(side)
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(LIMIT_PM_SIDE_STORAGE_KEY, normalizedSide)
      if (limitPmForm.value.identifierMode !== 'TOKEN_ID') {
        localStorage.setItem(
          LIMIT_PM_OUTCOME_STORAGE_KEY,
          limitPmNormalizeOutcomeSide(outcomeSide),
        )
      }
    }
  },
)

watch(
  () => limitPmForm.value.identifierMode,
  (value) => {
    const normalizedMode = limitPmNormalizeIdentifierMode(value)
    if (limitPmForm.value.identifierMode !== normalizedMode) {
      limitPmForm.value.identifierMode = normalizedMode
      return
    }
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(LIMIT_PM_IDENTIFIER_MODE_STORAGE_KEY, normalizedMode)
    }
    if (normalizedMode === 'TOKEN_ID') {
      limitPmForm.value.outcomeSide = ''
    }
  },
  { immediate: true },
)

const ladder = useLadderForm(props, () =>
  isPredictionMarket.value ? buildPmIdentifierSubmitFields({
    form: limitPmForm.value,
    selectedOption: limitPmSelectedOption.value,
    tokenId: limitPmExecutionTokenId.value,
    selectedAccount: props.selectedAccount,
  }) : {},
)
const previewSmallReason = computed(() => props.orderMode === 'BY_QUOTE' ? 'amount_too_small_short' : 'quantity_too_small_short')
</script>

<template>
  <div
    class="strategy-wrapper"
    :class="{ 'prediction-market-strategy prediction-market-limit limit-inline-pm': isPredictionMarket }"
  >
    <div class="abs-help-container"><InfoIcon :title="ladderText('title')" align="right" width="340px"><div class="tt-desc">{{ ladderText('help') }}</div></InfoIcon></div>

    <!-- Row 1 -->
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <template v-if="isPredictionMarket">
          <div class="split-labels-row limit-position-direction-labels">
            <label class="flex-1">{{ $t('ui.app.text.prediction_markets_direction_label') }}</label>
            <label class="flex-1">{{ $t('ui.app.text.prediction_markets_outcome_label') }}</label>
          </div>
          <div class="split-inputs-row">
            <div class="segmented-control pm-direction-control flex-1" :class="lockClass('futuresSide')">
              <input
                autocomplete="off"
                type="radio"
                id="limit_pm_buy"
                value="BUY"
                :checked="futuresSide === 'BUY'"
                @change="limitHandlePmSideChange('BUY')"
                :disabled="isLocked('futuresSide')"
              />
              <label for="limit_pm_buy">{{ $t('ui.app.text.prediction_markets_side_buy') }}</label>
              <input
                autocomplete="off"
                type="radio"
                id="limit_pm_sell"
                value="SELL"
                :checked="futuresSide === 'SELL'"
                @change="limitHandlePmSideChange('SELL')"
                :disabled="isLocked('futuresSide')"
              />
              <label for="limit_pm_sell">{{ $t('ui.app.text.prediction_markets_side_sell') }}</label>
            </div>
            <div class="segmented-control pm-outcome-control flex-1 disabled-mode">
              <input autocomplete="off" type="radio" id="limit_pm_outcome_yes" value="YES" :checked="limitPmForm.outcomeSide === 'YES'" disabled />
              <label for="limit_pm_outcome_yes">{{ limitPmOutcomeLabels.left }}</label>
              <input autocomplete="off" type="radio" id="limit_pm_outcome_no" value="NO" :checked="limitPmForm.outcomeSide === 'NO'" disabled />
              <label for="limit_pm_outcome_no">{{ limitPmOutcomeLabels.right }}</label>
            </div>
          </div>
        </template>
        <template v-else-if="marketType === 'SPOT'">
          <div class="label-row">
            <label>{{ $t('strategy.strategy_limit.text.spot_direction') }}</label>
          </div>
          <div class="segmented-control" :class="lockClass('futuresSide')">
            <input autocomplete="off"
              type="radio"
              id="fBuy"
              value="BUY"
              :checked="futuresSide === 'BUY'"
              @change="update('futuresSide', 'BUY')"
              :disabled="isLocked('futuresSide')"
            />
            <label for="fBuy">{{ $t('strategy.strategy_limit.text.buy') }}</label>
            <input autocomplete="off"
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
          <div class="split-labels-row limit-position-direction-labels">
            <label class="flex-1">{{ $t('strategy.strategy_limit.text.position') }}</label>
            <label class="flex-1">{{ $t('strategy.strategy_limit.text.direction') }}</label>
          </div>
          <div class="split-inputs-row">
            <div class="segmented-control flex-1" :class="lockClass('futuresAction')">
              <input autocomplete="off"
                type="radio"
                id="fOpen"
                value="OPEN"
                :checked="futuresAction === 'OPEN'"
                @change="handleFuturesActionChange('OPEN')"
                :disabled="isLocked('futuresAction')"
              />
              <label for="fOpen">{{ $t('strategy.strategy_limit.text.open_a_position') }}</label>
              <input autocomplete="off"
                type="radio"
                id="fClose"
                value="CLOSE"
                :checked="futuresAction === 'CLOSE'"
                @change="handleFuturesActionChange('CLOSE')"
                :disabled="isLocked('futuresAction')"
              />
              <label for="fClose">{{ $t('strategy.strategy_limit.text.close_position') }}</label>
            </div>

            <div class="segmented-control flex-1" :class="lockClass('futuresSide')">
              <input autocomplete="off"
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
              <input autocomplete="off"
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
        <label class="limit-row1-trigger-label">{{
          $t('strategy.strategy_limit.text.price_trigger_optional')
        }}</label>
        <div class="trigger-inputs">
          <button
            class="condition-btn"
            @click="emit('toggleTriggerCondition')"
            :disabled="isLocked('triggerCondition')"
            :class="lockClass('triggerCondition')"
          >
            {{ triggerCondition === '>=' ? '≥' : '≤' }}
          </button>
          <div
            v-if="isPredictionMarket"
            class="input-wrapper compact-wrapper smart-input-wrapper callback-wrapper pm-trigger-input-wrapper"
            :class="lockClass('triggerPrice')"
          >
            <input
              autocomplete="off"
              type="text"
              inputmode="decimal"
              :value="limitPmForm.triggerPrice"
              @input="limitHandlePmTriggerPriceInput"
              @blur="limitNormalizePmTriggerPriceBlur"
              :placeholder="$t('strategy.strategy_limit.placeholder.default_is_immediate')"
              class="no-border real-input padding-left"
              :disabled="isLocked('triggerPrice')"
              :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
            />
            <span class="suffix pm-price-suffix-inline">{{ getPmCentSymbol() }}</span>
          </div>
          <button
            v-if="isPredictionMarket"
            type="button"
            class="toggle-button pm-trigger-price-type-btn"
            :class="lockClass('pmTriggerPriceType')"
            :disabled="isLocked('pmTriggerPriceType')"
            :aria-label="$t('strategy.strategy_alert.text.price_type')"
            @click="limitTogglePmTriggerPriceType"
          >
            {{ limitPmTriggerPriceTypeLabel }}
          </button>
          <div v-else class="input-wrapper compact-wrapper" :class="lockClass('triggerPrice')">
            <input autocomplete="off"
              v-number-input
              min="0"
              type="number"
              :value="triggerPrice"
              @input="update('triggerPrice', $event.target.value)"
              :placeholder="$t('strategy.strategy_limit.placeholder.default_is_immediate')"
              class="no-border"
              :disabled="isLocked('triggerPrice')"
              :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
            />
          </div>
        </div>
      </div>
    </div>

    <!-- Row 2 -->
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <PredictionMarketIdentifierPicker
          class="ladder-identifier-picker order-entry-aligned-picker"
          v-if="isPredictionMarket"
          :key="limitPmIdentifierPickerResetKey"
          v-model="limitPmForm.eventIdentifier"
          :heading-text="limitPmIdentifierHeadingText"
          :placeholder="limitPmIdentifierPlaceholder"
          :confirmed-option="limitPmSelectedOption"
          :selected-account="selectedAccount"
          :disabled="isLocked('eventIdentifier')"
          @parsed="baseHandleLimitPmIdentifierParsed($event, limitPmForm)"
          @selected="baseHandleLimitPmIdentifierSelected($event, limitPmForm)"
          @cleared="baseHandleLimitPmIdentifierCleared(limitPmForm)"
          @parse-error="(message) => alert(String(message || ''))"
        >
          <template #label-actions>
            <span class="input-hint-text ladder-market-rule-hint" :title="ladder.ruleHint.value">{{ ladder.ruleHint.value }}</span>
            <RefreshBtn
              inline
              @click="limitRefreshPmRuntime"
              :loading="limitPmPositionLoading"
              :title="$t('strategy.strategy_chase.tooltip.refresh_positions')"
            />
            <InfoIcon width="264px" align="right">
              <div class="tt-desc" style="white-space: pre-line;">
                {{ $t('ui.app.text.prediction_markets_identifier_hint_v2') }}
              </div>
            </InfoIcon>
          </template>
        </PredictionMarketIdentifierPicker>
        <div v-else class="label-row limit-row2-left-label-row">
          <label>{{ $t('strategy.strategy_limit.text.trading_pair') }}</label>
          <span class="input-hint-text ladder-market-rule-hint" :title="ladder.ruleHint.value">{{ ladder.ruleHint.value }}</span>
          <RefreshBtn inline @click="emit('refreshPosition')" :title="$t('strategy.strategy_limit.tooltip.refresh_position_price')" />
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
          @enter="limitHandleEnterKey"
          @toggle-quote="emit('toggleQuote')"
        />
      </div>

      <div class="form-item-group">
        <div class="order-mode-label-row">
          <label class="limit-row2-right-label">{{ $t('strategy.strategy_limit.text.order_mode') }}</label>
          <BaseAmountTemporaryUnlockButton :show="!isPredictionMarket && orderMode === 'BY_BASE' && (marketType === 'FUTURES' ? futuresAction !== 'CLOSE' : futuresSide === 'BUY')" />
        </div>
        <div class="segmented-control" :class="lockClass('orderMode')">
          <input autocomplete="off"
            type="radio"
            id="om_quote"
            value="BY_QUOTE"
            :checked="orderMode === 'BY_QUOTE'"
            @change="update('orderMode', 'BY_QUOTE')"
            :disabled="isLocked('orderMode')"
          />
          <label for="om_quote">{{ $t('strategy.strategy_limit.text.by_amount_u') }}</label>
          <input autocomplete="off"
            type="radio"
            id="om_base"
            value="BY_BASE"
            :checked="orderMode === 'BY_BASE'"
            @change="update('orderMode', 'BY_BASE')"
            :disabled="isLocked('orderMode')"
          />
          <label for="om_base">{{
            isPredictionMarket
              ? $t('ui.app.text.prediction_markets_order_mode_by_shares')
              : $t('strategy.strategy_limit.text.by_currency_amount')
          }}</label>
        </div>
      </div>
    </div>

    <!-- Row 3 -->
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <div class="label-row">
          <label>{{ ladderText('range') }}</label>
          <span class="input-hint-text">{{ ladderText('estimated_average', { price: ladder.estimated.value }) }}</span>
        </div>
        <div class="range-group">
          <div class="input-wrapper range-input" :class="{ 'smart-input-wrapper': isPredictionMarket }">
            <input autocomplete="off" v-number-input min="0" type="number" v-model="ladder.minPrice.value" class="no-border" :aria-label="ladderText('lower_price')" :disabled="isLocked('minPrice')" />
            <span v-if="isPredictionMarket" class="suffix pm-price-suffix-inline">{{ getPmCentSymbol() }}</span>
          </div>
          <PriceRangeDirectionGlyph />
          <div class="input-wrapper range-input" :class="{ 'smart-input-wrapper': isPredictionMarket }">
            <input autocomplete="off" v-number-input min="0" type="number" v-model="ladder.maxPrice.value" class="no-border" :aria-label="ladderText('upper_price')" :disabled="isLocked('maxPrice')" />
            <span v-if="isPredictionMarket" class="suffix pm-price-suffix-inline">{{ getPmCentSymbol() }}</span>
          </div>
        </div>
      </div>

      <div class="form-item-group">
        <div class="label-row">
          <label class="limit-row3-amount-label">{{
            isPredictionMarket
              ? limitPmOrderAmountLabel
              : orderMode === 'BY_QUOTE'
                ? $t('strategy.strategy_limit.text.order_amount_u')
                : $t('strategy.strategy_limit.text.amount_currency_placed')
          }}</label>
          <SpotSellAccountHint :exchange-id="selectedAccount" :market-type="marketType" :side="futuresSide" :order-mode="orderMode" />
        </div>
        <div class="input-wrapper" :class="[lockClass('amount'), { 'suffix-input': isPredictionMarket ? limitPmShowAmountMaxTools : showMaxBtn, 'pm-amount-input-wrapper': isPredictionMarket && limitPmShowAmountMaxTools }]">
          <OkxMarginModeButton />
          <input autocomplete="off"
            v-number-input
            type="number"
            :step="isPredictionMarket ? limitPmAmountInputStep : undefined"
            min="0"
            :value="amount"
            @input="update('amount', $event.target.value)"
            @keydown.tab="limitHandleAmountTabKey"
            :placeholder="
              isPredictionMarket
                ? limitPmOrderAmountPlaceholder
                : amountPlaceholder ??
                  (isFetchingPos && (!maxPosition || maxPosition == 0)
                    ? '...'
                    : showMaxBtn
                      ? maxPosition
                      : '0.00')
            "
            class="no-border"
            :disabled="isLocked('amount')"
            :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
          />
          <span v-if="!isPredictionMarket && showMaxBtn && !isLocked('amount')" class="max-btn" @click="emit('fillMax')"
            >MAX</span
          >
          <span v-if="isPredictionMarket && limitPmShowAmountMaxTools && !isLocked('amount')" class="max-btn" @click="limitFillPmMaxShares"
            >MAX</span
          >
          <GetPositionDataButton
            v-if="mode !== 'EMBEDDED' && !isPredictionMarket && showSlider && !isLocked('amount')"
            :account-id="selectedAccount"
            :market-type="marketType"
          />
        </div>
      </div>
    </div>

    <!-- Row 4 -->
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <label>{{ ladderText('position_count') }}</label>
        <div class="split-inputs-row">
          <button class="smart-btn smart-btn-unified smart-split-mode-btn flex-1" :class="{ active: ladder.isSmartPartition.value }" :disabled="isLocked('isSmartPartition')" @click="ladder.isSmartPartition.value = !ladder.isSmartPartition.value">
            {{ $t(ladder.isSmartPartition.value ? 'plan.plan_scaled.text.smart_partition' : 'plan.plan_scaled.text.manual_partition') }}
          </button>
          <div class="input-wrapper flex-2" :class="{ disabled: ladder.isSmartPartition.value }">
            <input v-if="ladder.isSmartPartition.value" type="text" class="no-border" :value="ladder.countText.value" disabled />
            <input v-else v-number-input type="number" min="2" step="1" v-model="ladder.orderCount.value" class="no-border" :disabled="isLocked('orderCount')" />
          </div>
        </div>
      </div>

      <div class="form-item-group">
        <div class="top-row-dynamic">
          <div v-if="isPredictionMarket && limitPmShowAmountMaxTools" class="slider-row-full pm-slider-row-full">
            <AmountSlider
              v-if="!isLocked('amount')"
              v-model="limitPmAmountSliderValue"
              @change="limitHandlePmAmountSliderChange"
              :snap-nodes="PM_AMOUNT_SLIDER_NODES"
            />
          </div>
          <div v-else-if="!isPredictionMarket && showSlider" class="slider-row-full">
            <AmountSlider
              v-if="!isLocked('amount')"
              v-model="limitSliderValue"
              @change="limitHandleSliderChange"
              :snap-nodes="CHASE_NODES"
            />
          </div>
          <div v-else class="split-labels-row down-aligned" style="width: 100%">
            <label class="flex-2">{{ ladderText('maker_only') }}</label>
            <label class="flex-3">&nbsp;</label>
          </div>
        </div>
        <div class="split-inputs-row">
          <div class="sub-item-col flex-2">
            <button
              class="smart-btn smart-btn-unified post-only-btn"
              :class="{ active: ladder.postOnly.value }"
              @click="ladder.postOnly.value = !ladder.postOnly.value"
              :disabled="isLocked('postOnly')"
            >
              {{ ladder.postOnly.value ? ladderText('post_only') : ladderText('gtc') }}
            </button>
          </div>
          <div class="sub-item-col flex-3 submit-col">
            <GuardedActionButton
              :button-class="['action-btn', limitButtonClass]"
              :disabled="isSubmitting || effectiveHyperliquidSubmitBlocked || Boolean(limitSubmitBlockedReason)"
              :disabled-reason="limitSubmitBlockedReason"
              @click="limitHandleSubmit"
            >
              {{ ladder.tooSmall.value ? ladderText(previewSmallReason) : submitBtnText }}
            </GuardedActionButton>
          </div>
        </div>
      </div>
    </div>

    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_limit.text.market_type') }}</label>
        <div class="segmented-control market-type-control" :class="lockClass('marketType')">
          <input autocomplete="off" type="radio" id="li_market_mt_futures" value="FUTURES" :checked="marketType === 'FUTURES'" @change="update('marketType', 'FUTURES')" :disabled="isLocked('marketType')" />
          <label for="li_market_mt_futures">{{ $t('strategy.strategy_limit.text.futures') }}</label>
          <input autocomplete="off" type="radio" id="li_market_mt_spot" value="SPOT" :checked="marketType === 'SPOT'" @change="update('marketType', 'SPOT')" :disabled="isLocked('marketType')" />
          <label for="li_market_mt_spot">{{ $t('strategy.strategy_limit.text.spot_goods') }}</label>
          <template v-if="predictionMarketEnabled">
            <input autocomplete="off" type="radio" id="li_market_mt_pm" value="PM" :checked="marketType === 'PM'" @change="update('marketType', 'PM')" :disabled="isLocked('marketType')" />
            <label for="li_market_mt_pm">{{ $t('ui.app.text.sidebar_prediction_markets') }}</label>
          </template>
        </div>
      </div>
      <div class="form-item-group"></div>
    </div>
  </div>
</template>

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

.compact-wrapper {
  height: 40px;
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

.post-only-btn {
  width: 100%;
  justify-content: center;
  color: var(--text-secondary);
}
.post-only-btn.active {
  background-color: var(--bg-input);
}

.disabled-mode {
  opacity: 0.72;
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

.limit-position-direction-labels {
  margin-bottom: 4px;
  align-items: center;
  height: 17px;
}

.limit-position-direction-labels label {
  line-height: 17px;
}

.limit-row3-amount-label {
  margin-bottom: 6px;
}

.limit-row2-left-label-row {
  margin-bottom: 6px;
  height: 17px;
  align-items: center;
}

.limit-row2-right-label {
  margin-bottom: 6px;
}

.limit-row1-trigger-label {
  margin-bottom: 6px;
}

.toggle-button {
  height: 40px;
  border: 1px solid var(--border-color);
  background: var(--bg-input);
  color: var(--text-primary);
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
  transition: all 0.2s;
  margin: 0;
}

.toggle-button:hover {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}

</style>

<style scoped src="@/components/strategies/predictionMarket/pm-strategy.css"></style>
<style scoped src="@/components/predictionMarkets/prediction-market.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>


<style scoped src="@/assets/styles/plan.css"></style>
<style scoped src="@/assets/styles/range-price-suffix.css"></style>
<style scoped>
.limit-row2-left-label-row { gap: 8px; }
.limit-row2-left-label-row > label,
.limit-row2-left-label-row :deep(.refresh-btn) { flex: 0 0 auto; }
.ladder-market-rule-hint {
  flex: 1 1 0;
  min-width: 0;
  margin-left: 0;
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  text-align: right;
}
.ladder-identifier-picker :deep(.pm-identifier-picker__label) { flex: 0 1 auto; max-width: 50%; }
.ladder-identifier-picker :deep(.pm-identifier-picker__label-actions) { flex: 1 1 0; min-width: 0; }
</style>

