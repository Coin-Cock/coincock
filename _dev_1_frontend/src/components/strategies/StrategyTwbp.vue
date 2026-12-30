<!-- src/components/strategies/StrategyTwbp.vue -->
<script setup>
import SpotSellAccountHint from '@/components/shared/SpotSellAccountHint.vue'
import GetPositionDataButton, { handlePositionDataAmountTab } from '@/components/strategies/shared/GetPositionDataButton.vue'
import OkxMarginModeButton from '@/components/shared/OkxMarginModeButton.vue'
import { tGlobal } from '@/i18n'
import { computed, watch, ref } from 'vue'
import AmountSlider from '@/components/shared/AmountSlider.vue'
import BaseAmountTemporaryUnlockButton from '@/components/shared/BaseAmountTemporaryUnlockButton.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import HyperliquidHip3SymbolBadge from '@/components/shared/HyperliquidHip3SymbolBadge.vue'
import TradePairSymbolInput from '@/components/shared/TradePairSymbolInput.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import PredictionMarketIdentifierPicker from '@/components/predictionMarkets/PredictionMarketIdentifierPicker.vue'
import { useLockControl } from '@/composables/shared/useLockControl'
import { useToast } from '@/composables/shared/useToast'
import { useHyperliquidTradePairSubmitBlocked } from '@/composables/hyperliquid/useHyperliquidTradePairSelection'
import { usePredictionMarketPreferences } from '@/composables/user/usePredictionMarketPreferences'
import { POSITION_SCENE_KEYS } from '@/composables/market/runtimeSceneLabels'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import { syncFuturesActionSideChange } from '@/components/strategies/composables/useFuturesActionSideSync'
import {
  applyPmIdentifierPreset,
  formatPmOptionalPriceText,
  getPmActivationPriceTypeLabel,
  getPmCentSymbol,
  isPredictionMarketMarketType,
  normalizePmActivationPriceType,
  normalizePmCentsBlurText,
  normalizePmCentsDistanceBlurText,
  normalizePmCentsDistanceInputText,
  normalizePmCentsInputText,
  resolvePredictionMarketProviderIdFromSource,
  usePredictionMarketPositionShares,
  usePredictionMarketIdentifierState,
} from '@/components/strategies/predictionMarket/pmShared'

const props = defineProps({
  marketType: String,
  spotSide: String,
  futuresAction: String,
  futuresSide: String,
  delayHour: [Number, String],
  delayMinute: [Number, String],
  triggerCondition: String,
  triggerPrice: [Number, String],
  pmTriggerPriceType: { type: String, default: 'LAST' },
  priceRangeLower: [Number, String],
  priceRangeUpper: [Number, String],
  twbpStartTimeHint: String,
  twbpEndTimeHint: String,

  symbol: String,
  suggestedSymbol: String,
  quoteCurrency: String,
  orderMode: String,
  twbpExecutionType: String,
  twbpInsufficientFundsBehavior: String,
  twbpTailMode: String,
  amount: [Number, String],
  showMaxBtn: Boolean,
  maxPosition: [Number, String],
  amountPlaceholder: { type: [Number, String], default: null },
  isFetchingPos: Boolean,
  selectedAccount: { type: String, default: '' },
  duration: [Number, String],
  durationMinutes: [Number, String],
  orderCount: [Number, String],
  randomization: [Number, String],
  isSmartSplit: Boolean,
  isSubmitting: Boolean,
  submitBlockedReason: { type: String, default: '' },
  mode: { type: String, default: 'STANDALONE' },
  presetParams: { type: Object, default: () => ({}) },
  lockedFields: { type: Array, default: () => [] }, //
})

const emit = defineEmits([
  'update:marketType',
  'update:spotSide',
  'update:futuresAction',
  'update:futuresSide',
  'update:delayHour',
  'update:delayMinute',
  'update:triggerPrice',
  'update:pmTriggerPriceType',
  'update:priceRangeLower',
  'update:priceRangeUpper',
  'update:symbol',
  'update:quoteCurrency',
  'update:orderMode',
  'update:twbpExecutionType',
  'update:twbpInsufficientFundsBehavior',
  'update:twbpTailMode',
  'update:amount',
  'update:duration',
  'update:durationMinutes',
  'update:orderCount',
  'update:randomization',
  'toggleTriggerCondition',
  'handleTabComplete',
  'toggleQuote',
  'handleAmountTab',
  'fillMax',
  'setQuickDuration',
  'addDelayHour24',
  'addDurationHour24',
  'toggleSmartSplit',
  'submitTask',
  'refreshPosition',
])
const update = (key, val) => emit(`update:${key}`, val)
const hyperliquidSubmitBlocked = useHyperliquidTradePairSubmitBlocked()

const twbpHandleFuturesActionChange = (action) => {
  syncFuturesActionSideChange({
    nextAction: action,
    currentAction: props.futuresAction,
    currentSide: props.futuresSide,
    isActionLocked: isLocked('futuresAction'),
    isSideLocked: isLocked('futuresSide'),
    update,
  })
}

const twbpExecutionOptions = [
  { value: 'CHASE', label: tGlobal('strategy.strategy_twbp.label.chase_order_1s') },
  { value: 'MARKET', label: tGlobal('strategy.strategy_twbp.label.market_price') },
]
const twbpInsufficientFundsBehaviorOptions = [
  { value: 'STOP', label: tGlobal('strategy.strategy_twbp.label.insufficient_funds_stop') },
  { value: 'CONTINUE', label: tGlobal('strategy.strategy_twbp.label.insufficient_funds_continue') },
]
const twbpTailModeOptions = [
  {
    value: 'FILL_REMAINING',
    label: tGlobal('strategy.strategy_twbp.label.fill_remaining_plan_quota'),
  },
  {
    value: 'IGNORE_REMAINING',
    label: tGlobal('strategy.strategy_twbp.label.ignore_remaining_plan_quota'),
  },
]

const TWBP_RANDOMIZATION_MAX = 100
const twbpNormalizedPmTriggerPriceType = computed(() =>
  normalizePmActivationPriceType(props.pmTriggerPriceType),
)
const twbpPmTriggerPriceTypeLabel = computed(() =>
  getPmActivationPriceTypeLabel(twbpNormalizedPmTriggerPriceType.value),
)
const twbpTogglePmTriggerPriceType = () => {
  if (!isPredictionMarket.value || isLocked('pmTriggerPriceType')) return
  update('pmTriggerPriceType', twbpNormalizedPmTriggerPriceType.value === 'MID' ? 'LAST' : 'MID')
}

const twbpNormalizePositiveInt = (rawVal) => {
  const digits = String(rawVal ?? '').replace(/\D+/g, '')
  if (!digits) return ''
  const normalized = String(parseInt(digits, 10))
  return Number(normalized) > 0 ? normalized : ''
}

const twbpHandleOrderCountInput = (event) => {
  const normalized = twbpNormalizePositiveInt(event?.target?.value)
  if (event?.target) event.target.value = normalized
  update('orderCount', normalized)
}

const twbpBlockNonIntegerKeys = (event) => {
  if (['e', 'E', '+', '-', '.', ',', ' '].includes(event.key)) {
    event.preventDefault()
  }
}

const twbpNormalizeRandomization = (rawVal) => {
  const normalized = twbpNormalizePositiveInt(rawVal)
  if (!normalized) return ''
  return String(Math.min(parseInt(normalized, 10), TWBP_RANDOMIZATION_MAX))
}

const twbpHandleRandomizationInput = (event) => {
  const normalized = twbpNormalizeRandomization(event?.target?.value)
  if (event?.target) event.target.value = normalized
  update('randomization', normalized)
}

const twbpBlockRandomizationKeys = (event) => {
  if (['e', 'E', '+', '-', '.', ',', ' '].includes(event.key)) {
    event.preventDefault()
  }
}

const twbpBlockPositiveNumberKeys = (event) => {
  if (['e', 'E', '+', '-'].includes(event.key)) {
    event.preventDefault()
  }
}

const twbpSelectRandomizationValue = (event) => {
  const wrapper = event?.currentTarget
  const input = wrapper?.querySelector('input')
  if (!input || input.disabled) return
  input.focus()
  input.select()
}

const twbpHasRandomizationValue = computed(() => String(props.randomization ?? '').trim() !== '')
const twbpHasRangeInput = computed(() => {
  return (
    String(props.priceRangeLower ?? '').trim() !== '' ||
    String(props.priceRangeUpper ?? '').trim() !== ''
  )
})
const twbpRangeLowerValue = computed(() => parseFloat(props.priceRangeLower))
const twbpRangeUpperValue = computed(() => parseFloat(props.priceRangeUpper))
const twbpIsRangeValid = computed(() => {
  return (
    Number.isFinite(twbpRangeLowerValue.value) &&
    twbpRangeLowerValue.value >= 0 &&
    Number.isFinite(twbpRangeUpperValue.value) &&
    twbpRangeUpperValue.value > 0
  )
})
const twbpIsRangeOrderValid = computed(() => {
  if (!twbpIsRangeValid.value) return true
  return twbpRangeUpperValue.value > twbpRangeLowerValue.value
})
const twbpRangeErrorText = computed(() => {
  if (!twbpHasRangeInput.value) return ''
  if (!twbpIsRangeValid.value) {
    return tGlobal('strategy.strategy_view_twbp.dialog.enter_valid_price_range')
  }
  if (!twbpIsRangeOrderValid.value) {
    return tGlobal('strategy.strategy_view_twbp.dialog.price_range_lower_must_less_than_upper')
  }
  return ''
})
const twbpHasRangeError = computed(() => twbpRangeErrorText.value !== '')
const twbpHasDurationInput = computed(() => {
  return (
    String(props.duration ?? '').trim() !== '' || String(props.durationMinutes ?? '').trim() !== ''
  )
})
const twbpHasOrderCountInput = computed(() => String(props.orderCount ?? '').trim() !== '')
const twbpShowFixedSplitInterval = computed(
  () => twbpHasDurationInput.value && twbpHasOrderCountInput.value,
)
const twbpToNonNegativeNumber = (rawVal) => {
  const num = Number(rawVal)
  if (!Number.isFinite(num)) return 0
  return num > 0 ? num : 0
}
const twbpFixedSplitIntervalText = computed(() => {
  const splitCount = Math.floor(twbpToNonNegativeNumber(props.orderCount))
  if (splitCount <= 0) {
    return tGlobal('strategy.strategy_twbp.text.fixed_split_interval_sec', { p0: 0 })
  }
  const durationMinutesRaw =
    twbpToNonNegativeNumber(props.duration) * 60 +
    twbpToNonNegativeNumber(props.durationMinutes)
  const totalSeconds = Math.floor(durationMinutesRaw * 60)
  const intervalSeconds = Math.floor(totalSeconds / splitCount)
  const hours = Math.floor(intervalSeconds / 3600)
  const minutes = Math.floor((intervalSeconds % 3600) / 60)
  const seconds = intervalSeconds % 60
  if (hours > 0) {
    return tGlobal('strategy.strategy_twbp.text.fixed_split_interval_hour_min', {
      p0: hours,
      p1: minutes,
    })
  }
  if (minutes > 0) {
    return tGlobal('strategy.strategy_twbp.text.fixed_split_interval_min_sec', {
      p0: minutes,
      p1: seconds,
    })
  }
  return tGlobal('strategy.strategy_twbp.text.fixed_split_interval_sec', { p0: seconds })
})

// 通用锁定控制
const { isLocked, lockClass } = useLockControl(props)
const { addToast } = useToast()
const { predictionMarketEnabled } = usePredictionMarketPreferences()
const isPredictionMarket = computed(() => isPredictionMarketMarketType(props.marketType))
const effectiveHyperliquidSubmitBlocked = computed(
  () => !isPredictionMarket.value && hyperliquidSubmitBlocked.value,
)
const isOrderModeLocked = computed(() => !isPredictionMarket.value && isLocked('orderMode'))
const shouldLockOrderModeByMode = computed(() => props.mode === 'EMBEDDED' && !isPredictionMarket.value)
const pmForm = ref({
  eventIdentifier: '',
  identifierMode: 'URL',
  outcomeSide: '',
  triggerPrice: '',
})
const {
  parsedTitle: pmParsedTitle,
  selectedOption: pmSelectedOption,
  pickerResetKey: pmIdentifierPickerResetKey,
  executionTokenId: pmExecutionTokenId,
  outcomeLabels: pmOutcomeLabels,
  handleIdentifierParsed: handlePmIdentifierParsed,
  handleIdentifierSelected: handlePmIdentifierSelected,
  handleIdentifierCleared: handlePmIdentifierCleared,
} = usePredictionMarketIdentifierState()
const twbpPmProviderId = computed(() =>
  resolvePredictionMarketProviderIdFromSource(
    {
      ...props.presetParams,
      ...pmForm.value,
      ...(pmSelectedOption.value || {}),
    },
    props.selectedAccount,
  ),
)
const twbpLocksFixedSplit = computed(
  () => isPredictionMarket.value && twbpPmProviderId.value === 'polymarket',
)
const twbpEffectiveSmartSplit = computed(() => !twbpLocksFixedSplit.value && props.isSmartSplit)
const pmIdentifierHeadingText = computed(
  () => pmParsedTitle.value || tGlobal('ui.app.text.prediction_markets_identifier_label'),
)
const pmIdentifierPlaceholder = computed(() =>
  tGlobal('ui.app.text.prediction_markets_identifier_placeholder_url_or_token_id'),
)
const {
  positionSharesValue: pmPositionSharesValue,
  positionSharesText: pmPositionSharesText,
  positionLoading: pmPositionLoading,
  loadPositionShares: loadPmPositionShares,
  resetPositionShares: resetPmPositionShares,
} = usePredictionMarketPositionShares({
  selectedAccountRef: computed(() => props.selectedAccount),
  tokenIdRef: pmExecutionTokenId,
  enabledRef: isPredictionMarket,
  debugLabel: 'PM-TWAP2',
})

const twbpRefreshPmPositionShares = () => {
  void loadPmPositionShares({
    refresh: true,
    scene: POSITION_SCENE_KEYS.TRADING_PANEL_MANUAL_REFRESH,
  })
}
const showPmTwbpAmountTools = computed(
  () =>
    isPredictionMarket.value &&
    String(props.futuresSide || '').trim().toUpperCase() === 'SELL' &&
    String(props.orderMode || '').trim().toUpperCase() === 'BY_BASE',
)
const twbpShowMaxButton = computed(() =>
  isPredictionMarket.value ? showPmTwbpAmountTools.value : props.showMaxBtn,
)
const twbpFillPmMaxShares = () => {
  if (!showPmTwbpAmountTools.value) return
  update('amount', pmPositionSharesText.value)
}
const twbpAmountPlaceholder = computed(() => {
  if (isPredictionMarket.value) {
    if (showPmTwbpAmountTools.value) {
      if (pmPositionLoading.value && pmExecutionTokenId.value) return '...'
      if (pmExecutionTokenId.value) return pmPositionSharesText.value
    }
    return props.orderMode === 'BY_BASE'
      ? tGlobal('ui.app.text.prediction_markets_amount_shares_placeholder')
      : tGlobal('ui.app.text.prediction_markets_amount_placeholder')
  }
  return (
    props.amountPlaceholder ??
    (props.isFetchingPos && (!props.maxPosition || props.maxPosition == 0)
      ? '...'
      : props.showMaxBtn
        ? props.maxPosition
        : '0.00')
  )
})
const twbpSliderMax = computed(() =>
  isPredictionMarket.value ? pmPositionSharesValue.value : parseFloat(props.maxPosition) || 0,
)

const pmLockedExecutionOptions = computed(() => [
  { value: 'MARKET', label: tGlobal('strategy.strategy_twbp.label.market_price') },
])

const twbpSyncPmCentsInput = (event, key, nextValue) => {
  if (event?.target) event.target.value = nextValue
  update(key, nextValue)
  if (key === 'triggerPrice') {
    pmForm.value.triggerPrice = nextValue
  }
}

const twbpHandlePmCentsInput = (event, key) => {
  const nextValue = normalizePmCentsInputText(event?.target?.value)
  twbpSyncPmCentsInput(event, key, nextValue)
}

const twbpHandlePmRangeInput = (event, key) => {
  const nextValue = normalizePmCentsDistanceInputText(event?.target?.value, {
    allowHundred: key === 'priceRangeUpper',
  })
  twbpSyncPmCentsInput(event, key, nextValue)
}

const twbpNormalizePmCentsBlur = (event, key, { allowZero = false, allowHundred = false } = {}) => {
  const fallbackValue = key === 'triggerPrice' ? pmForm.value.triggerPrice : props[key]
  const nextValue = normalizePmCentsBlurText(event?.target?.value ?? fallbackValue, {
    allowZero,
    allowHundred,
  })
  twbpSyncPmCentsInput(event, key, nextValue)
}

const twbpNormalizePmRangeBlur = (event, key) => {
  const nextValue = normalizePmCentsDistanceBlurText(
    event?.target?.value ?? props[key],
    {
      allowZero: key === 'priceRangeLower',
      allowHundred: key === 'priceRangeUpper',
    },
  )
  twbpSyncPmCentsInput(event, key, nextValue)
}

const syncPmTwbpLockedValues = () => {
  if (!isPredictionMarket.value) return
  if (props.twbpExecutionType !== 'MARKET') update('twbpExecutionType', 'MARKET')
  if (twbpLocksFixedSplit.value && props.isSmartSplit) emit('toggleSmartSplit')
}

const twbpApplyInsufficientFundsBehavior = (val) => {
  const normalized = String(val || '').trim().toUpperCase() === 'CONTINUE' ? 'CONTINUE' : 'STOP'
  update('twbpInsufficientFundsBehavior', normalized)
  if (normalized === 'CONTINUE') {
    if (props.twbpTailMode !== 'IGNORE_REMAINING') update('twbpTailMode', 'IGNORE_REMAINING')
  }
}

// 处理智能拆单切换逻辑
const twbpHandleSmartToggle = () => {
  if (twbpLocksFixedSplit.value) return
  if (isLocked('isSmartSplit')) return

  // 如果当前是开启状态，说明用户正在尝试“取消/关闭”
  if (props.isSmartSplit) {
    addToast({
      preference: 'twbp_risk',
      title: tGlobal('strategy.strategy_twbp.tooltip.risk_reminder_manual_order_splitting'),
      message: tGlobal('strategy.strategy_twbp.tooltip.message'),
      type: 'warning',
      duration: 3000, // 稍微久一点，让用户看完
    })
  }

  // 发送切换事件
  emit('toggleSmartSplit')
}

// === 自动填充 ===
watch(
  () => props.presetParams,
  (newVal) => {
    applyPmIdentifierPreset({
      presetParams: newVal,
      formRef: pmForm,
      selectedOptionRef: pmSelectedOption,
      parsedTitleRef: pmParsedTitle,
    })
    if (newVal?.triggerPrice !== undefined && newVal?.triggerPrice !== null) {
      pmForm.value.triggerPrice = formatPmOptionalPriceText(newVal.triggerPrice)
    }
    if (props.mode === 'EMBEDDED' && newVal) {
      if (newVal.price) update('triggerPrice', newVal.price)
    }
  },
  { immediate: true, deep: true, flush: 'post' },
)

watch(
  () => props.twbpInsufficientFundsBehavior,
  (newVal, oldVal) => {
    const normalized = String(newVal || '').trim().toUpperCase()
    const previous = String(oldVal || '').trim().toUpperCase()
    if (normalized === 'CONTINUE' && previous !== 'CONTINUE') {
      if (props.twbpTailMode !== 'IGNORE_REMAINING') update('twbpTailMode', 'IGNORE_REMAINING')
    }
  },
  { immediate: true },
)

const twbpSliderValue = ref(0)
const twbpIsSliderDragging = ref(false)

const twbpHandleSliderChange = (pct) => {
  if (isLocked('amount')) return
  twbpIsSliderDragging.value = true
  if (!twbpSliderMax.value || parseFloat(twbpSliderMax.value) <= 0) return

  const total = parseFloat(twbpSliderMax.value)
  const target = total * (pct / 100)
  let valStr = target.toFixed(6).replace(/\.?0+$/, '')

  update('amount', valStr)
  setTimeout(() => {
    twbpIsSliderDragging.value = false
  }, 100)
}

watch(
  () => props.amount,
  (newVal) => {
    if (twbpIsSliderDragging.value) return
    if (!twbpSliderMax.value || parseFloat(twbpSliderMax.value) <= 0) {
      twbpSliderValue.value = 0
      return
    }
    const amt = parseFloat(newVal) || 0
    const max = parseFloat(twbpSliderMax.value)
    let pct = (amt / max) * 100
    pct = Math.max(0, Math.min(100, pct))
    twbpSliderValue.value = pct
  },
)

watch(
  () => twbpSliderMax.value,
  () => {
    if (!props.amount) twbpSliderValue.value = 0
  },
)

const showTwbpAmountSlider = computed(() => {
  if (isPredictionMarket.value) return showPmTwbpAmountTools.value
  if (props.orderMode !== 'BY_BASE') return false
  if (props.marketType === 'FUTURES') return props.futuresAction === 'CLOSE'
  if (props.marketType === 'SPOT') return props.spotSide === 'SELL'
  return false
})

watch(
  () => [predictionMarketEnabled.value, props.marketType],
  ([enabled, marketType]) => {
    if (enabled) return
    if (String(marketType || '').trim().toUpperCase() !== 'PM') return
    update('marketType', 'FUTURES')
  },
  { immediate: true },
)

watch(
  () => [
    props.marketType,
    props.orderMode,
    props.twbpExecutionType,
    props.isSmartSplit,
    props.triggerPrice,
    props.futuresSide,
    pmExecutionTokenId.value,
    twbpPmProviderId.value,
  ],
  () => {
    if (!isPredictionMarket.value) {
      resetPmPositionShares()
      return
    }
    pmForm.value.triggerPrice = String(props.triggerPrice ?? '')
    syncPmTwbpLockedValues()
    void loadPmPositionShares()
  },
  { immediate: true },
)

const twbpButtonClass = computed(() => {
  if (props.marketType === 'FUTURES') {
    return props.futuresSide === 'SELL' ? 'btn-red' : ''
  } else {
    return props.spotSide === 'SELL' ? 'btn-red' : ''
  }
})

defineExpose({
  pmForm,
  pmExecutionTokenId,
  pmSelectedOption,
})
</script>

<template>
  <div class="strategy-wrapper prediction-market-strategy">
    <!-- 新增：右上角说明图标 -->
    <div class="abs-help-container">
      <InfoIcon
        :title="
          $t('strategy.strategy_twbp.tooltip.time_weighted_average_price_twbp_orders_instructions')
        "
        align="right"
        width="320px"
      >
        <div class="tt-desc">
          <b>{{ $t('strategy.strategy_twbp.text.twap2_difference_summary_title') }}</b
          >{{ $t('strategy.strategy_twbp.text.twap2_difference_summary_body') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b style="display: block; margin-bottom: 4px">{{
            $t('strategy.strategy_twbp.text.twap2_difference_section_price_gate')
          }}</b>
          • <b>{{ $t('strategy.strategy_twbp.text.twap2_difference_price_gate_highlight') }}</b
          >{{ $t('strategy.strategy_twbp.text.twap2_difference_price_gate_body') }} <br />•
          <b>{{ $t('strategy.strategy_twbp.text.twap2_difference_skip_highlight') }}</b
          >{{ $t('strategy.strategy_twbp.text.twap2_difference_skip_body') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b style="display: block; margin-bottom: 4px">{{
            $t('strategy.strategy_twbp.text.twap2_difference_section_smart')
          }}</b>
          • <b>{{ $t('strategy.strategy_twbp.text.twap2_difference_smart_count_highlight') }}</b
          >{{ $t('strategy.strategy_twbp.text.twap2_difference_smart_count_body') }} <br />•
          <b>{{ $t('strategy.strategy_twbp.text.twap2_difference_smart_anchor_highlight') }}</b
          >{{ $t('strategy.strategy_twbp.text.twap2_difference_smart_anchor_body') }}
        </div>

      </InfoIcon>
    </div>

    <div class="twbp-trigger-rows-wrap">
      <!-- Row 1: 市场类型 & 价格触发 -->
      <div class="form-row order-entry-aligned-row">
        <div class="form-item-group">
          <template v-if="marketType === 'FUTURES' || isPredictionMarket">
            <label>{{ $t('strategy.strategy_twbp.text.market_type') }}</label>
            <div class="segmented-control market-type-control" :class="lockClass('marketType')">
              <input
                autocomplete="off"
                type="radio"
                id="futures"
                value="FUTURES"
                :checked="marketType === 'FUTURES'"
                @change="update('marketType', 'FUTURES')"
                :disabled="isLocked('marketType')"
              /><label for="futures">{{ $t('strategy.strategy_twbp.text.futures') }}</label>
              <input
                autocomplete="off"
                type="radio"
                id="spot"
                value="SPOT"
                :checked="marketType === 'SPOT'"
                @change="update('marketType', 'SPOT')"
                :disabled="isLocked('marketType')"
              /><label for="spot">{{ $t('strategy.strategy_twbp.text.spot_goods') }}</label>
              <template v-if="predictionMarketEnabled">
                <input
                  autocomplete="off"
                  type="radio"
                  id="twbp_pm"
                  value="PM"
                  :checked="marketType === 'PM'"
                  @change="update('marketType', 'PM')"
                  :disabled="isLocked('marketType')"
                />
                <label for="twbp_pm">{{ $t('ui.app.text.sidebar_prediction_markets') }}</label>
              </template>
            </div>
          </template>
          <template v-else>
            <div class="twbp-spot-row-one-left order-entry-aligned-fields">
              <div class="twbp-spot-row-one-left__item order-entry-field">
                <label>{{ $t('strategy.strategy_twbp.text.market_type') }}</label>
                <div class="segmented-control market-type-control" :class="lockClass('marketType')">
                  <input
                    autocomplete="off"
                    type="radio"
                    id="futures"
                    value="FUTURES"
                    :checked="marketType === 'FUTURES'"
                    @change="update('marketType', 'FUTURES')"
                    :disabled="isLocked('marketType')"
                  /><label for="futures">{{ $t('strategy.strategy_twbp.text.futures') }}</label>
                  <input
                    autocomplete="off"
                    type="radio"
                    id="spot"
                    value="SPOT"
                    :checked="marketType === 'SPOT'"
                    @change="update('marketType', 'SPOT')"
                    :disabled="isLocked('marketType')"
                  /><label for="spot">{{ $t('strategy.strategy_twbp.text.spot_goods') }}</label>
                  <template v-if="predictionMarketEnabled">
                    <input
                      autocomplete="off"
                      type="radio"
                      id="twbp_pm_spotrow"
                      value="PM"
                      :checked="marketType === 'PM'"
                      @change="update('marketType', 'PM')"
                      :disabled="isLocked('marketType')"
                    />
                    <label for="twbp_pm_spotrow">{{ $t('ui.app.text.sidebar_prediction_markets') }}</label>
                  </template>
                </div>
              </div>
              <div class="twbp-spot-row-one-left__item order-entry-field">
                <label>{{ $t('strategy.strategy_limit.text.spot_direction') }}</label>
                <div class="segmented-control" :class="lockClass('spotSide')">
                  <input
                    autocomplete="off"
                    type="radio"
                    id="sBuy"
                    value="BUY"
                    :checked="spotSide === 'BUY'"
                    @change="update('spotSide', 'BUY')"
                    :disabled="isLocked('spotSide')"
                  /><label for="sBuy" :class="spotSide">{{
                    $t('strategy.strategy_twbp.text.buy')
                  }}</label>
                  <input
                    autocomplete="off"
                    type="radio"
                    id="sSell"
                    value="SELL"
                    :checked="spotSide === 'SELL'"
                    @change="update('spotSide', 'SELL')"
                    :disabled="isLocked('spotSide')"
                  /><label for="sSell" :class="spotSide">{{
                    $t('strategy.strategy_twbp.text.sell')
                  }}</label>
                </div>
              </div>
            </div>
          </template>
        </div>

        <div class="form-item-group">
          <label>{{ $t('strategy.strategy_twbp.text.price_trigger_2_optional') }}</label>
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
              class="input-wrapper compact-wrapper smart-input-wrapper callback-wrapper pm-trigger-input-wrapper pm-compact-input"
              :class="lockClass('triggerPrice')"
            >
              <input
                autocomplete="off"
                type="text"
                inputmode="decimal"
                :value="pmForm.triggerPrice"
                @input="twbpHandlePmCentsInput($event, 'triggerPrice')"
                @blur="twbpNormalizePmCentsBlur($event, 'triggerPrice')"
                :placeholder="$t('strategy.strategy_twbp.placeholder.default_is_immediate')"
                class="no-border real-input padding-left"
                :disabled="isLocked('triggerPrice')"
                :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
              />
              <span class="suffix pm-price-suffix-inline">{{ getPmCentSymbol() }}</span>
            </div>
            <div v-else class="input-wrapper" :class="lockClass('triggerPrice')">
              <input
                autocomplete="off"
                v-number-input
                min="0"
                type="number"
                :value="triggerPrice"
                @input="update('triggerPrice', $event.target.value)"
                :placeholder="$t('strategy.strategy_twbp.placeholder.default_is_immediate')"
                class="no-border"
                :disabled="isLocked('triggerPrice')"
                :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
              />
            </div>
            <button
              v-if="isPredictionMarket"
              type="button"
              class="toggle-button pm-trigger-price-type-btn"
              :class="lockClass('pmTriggerPriceType')"
              :disabled="isLocked('pmTriggerPriceType')"
              :aria-label="$t('strategy.strategy_alert.text.price_type')"
              @click="twbpTogglePmTriggerPriceType"
            >
              {{ twbpPmTriggerPriceTypeLabel }}
            </button>
          </div>
        </div>
      </div>

      <!-- Row 2: 仓位/操作 & 延迟启动 -->
      <div class="form-row order-entry-aligned-row">
        <div class="form-item-group">
          <template v-if="isPredictionMarket">
            <label>{{ $t('ui.app.text.prediction_markets_direction_label') }}</label>
            <div class="segmented-control pm-direction-control pm-full-width-segmented" :class="lockClass('futuresSide')">
              <input
                autocomplete="off"
                type="radio"
                id="twbpPmBuy"
                value="BUY"
                :checked="futuresSide === 'BUY'"
                @change="update('futuresSide', 'BUY')"
                :disabled="isLocked('futuresSide')"
              /><label for="twbpPmBuy">{{ $t('ui.app.text.prediction_markets_side_buy') }}</label>
              <input
                autocomplete="off"
                type="radio"
                id="twbpPmSell"
                value="SELL"
                :checked="futuresSide === 'SELL'"
                @change="update('futuresSide', 'SELL')"
                :disabled="isLocked('futuresSide')"
              /><label for="twbpPmSell">{{ $t('ui.app.text.prediction_markets_side_sell') }}</label>
            </div>
          </template>
          <template v-else-if="marketType === 'FUTURES'">
            <label>{{ $t('strategy.strategy_twbp.text.position') }}</label>
            <div class="segmented-control" :class="lockClass('futuresAction')">
              <input
                autocomplete="off"
                type="radio"
                id="fOpen"
                value="OPEN"
                :checked="futuresAction === 'OPEN'"
                @change="twbpHandleFuturesActionChange('OPEN')"
                :disabled="isLocked('futuresAction')"
              /><label for="fOpen">{{ $t('strategy.strategy_twbp.text.open_a_position') }}</label>
              <input
                autocomplete="off"
                type="radio"
                id="fClose"
                value="CLOSE"
                :checked="futuresAction === 'CLOSE'"
                @change="twbpHandleFuturesActionChange('CLOSE')"
                :disabled="isLocked('futuresAction')"
              /><label for="fClose">{{ $t('strategy.strategy_twbp.text.close_position') }}</label>
            </div>
          </template>
          <template v-else>
            <label>{{ $t('strategy.strategy_twbp.text.order_required_price_range') }}</label>
            <div class="twbp-range-group-wrap">
              <div class="twbp-range-row">
                <div
                  class="input-wrapper"
                  :class="[lockClass('priceRangeLower'), { 'input-error': twbpHasRangeError }]"
                >
                  <input
                    autocomplete="off"
                    v-number-input
                    type="number"
                    min="0"
                    step="any"
                    :value="priceRangeLower"
                    @input="update('priceRangeLower', $event.target.value)"
                    @keydown="twbpBlockPositiveNumberKeys"
                    :placeholder="$t('strategy.strategy_twbp.placeholder.range_lower')"
                    class="no-border"
                    :disabled="isLocked('priceRangeLower')"
                  />
                </div>
                <div class="twbp-range-separator">~</div>
                <div
                  class="input-wrapper"
                  :class="[lockClass('priceRangeUpper'), { 'input-error': twbpHasRangeError }]"
                >
                  <input
                    autocomplete="off"
                    v-number-input
                    type="number"
                    min="0"
                    step="any"
                    :value="priceRangeUpper"
                    @input="update('priceRangeUpper', $event.target.value)"
                    @keydown="twbpBlockPositiveNumberKeys"
                    :placeholder="$t('strategy.strategy_twbp.placeholder.range_upper')"
                    class="no-border"
                    :disabled="isLocked('priceRangeUpper')"
                  />
                </div>
              </div>
              <div
                v-if="twbpHasRangeError"
                class="error-bubble error-bubble-under-input twbp-range-error-bubble"
              >
                {{ twbpRangeErrorText }}
              </div>
            </div>
          </template>
        </div>

        <div class="form-item-group">
          <div class="label-row">
            <label>{{ $t('strategy.strategy_twbp.text.delayed_start_2_optional') }}</label
            ><span class="input-hint-text" ref="twbpTimeHintRef">{{ twbpStartTimeHint }}</span>
          </div>
          <div class="trigger-inputs trigger-delay-row">
            <div class="input-wrapper suffix-input" :class="lockClass('delayHour')">
              <input
                autocomplete="off"
                v-number-input
                min="0"
                type="number"
                :value="delayHour"
                @input="update('delayHour', $event.target.value)"
                class="no-border"
                :disabled="isLocked('delayHour')"
              />
              <span
                class="suffix hour-stepper"
                :class="{ 'hour-stepper-disabled': isLocked('delayHour') }"
                @click="!isLocked('delayHour') && emit('addDelayHour24')"
              >
                {{ $t('strategy.strategy_twbp.text.hour') }}
              </span>
            </div>
            <div class="input-wrapper suffix-input" :class="lockClass('delayMinute')">
              <input
                autocomplete="off"
                v-number-input
                min="0"
                type="number"
                :value="delayMinute"
                @input="update('delayMinute', $event.target.value)"
                class="no-border"
                :disabled="isLocked('delayMinute')"
              /><span class="suffix">{{ $t('strategy.strategy_twbp.text.point') }}</span>
            </div>
          </div>
        </div>
      </div>

      <div class="dashed-outline twbp-trigger-outline"></div>
    </div>

    <!-- Row 3: 方向 & 下单要求价格区间 -->
      <div v-if="marketType === 'FUTURES' || isPredictionMarket" class="form-row order-entry-aligned-row">
        <div class="form-item-group">
          <label>{{
            isPredictionMarket
              ? $t('ui.app.text.prediction_markets_outcome_label')
              : $t('strategy.strategy_twbp.text.direction')
          }}</label>
          <div
            v-if="isPredictionMarket"
            class="segmented-control pm-outcome-control pm-full-width-segmented disabled-mode"
          >
            <input autocomplete="off" type="radio" id="twbpPmOutcomeYes" value="YES" :checked="pmForm.outcomeSide === 'YES'" disabled />
            <label for="twbpPmOutcomeYes">{{ pmOutcomeLabels.left }}</label>
            <input autocomplete="off" type="radio" id="twbpPmOutcomeNo" value="NO" :checked="pmForm.outcomeSide === 'NO'" disabled />
            <label for="twbpPmOutcomeNo">{{ pmOutcomeLabels.right }}</label>
          </div>
          <div v-else class="segmented-control" :class="lockClass('futuresSide')">
            <input
              autocomplete="off"
              type="radio"
              id="fBuy"
              value="BUY"
              :checked="futuresSide === 'BUY'"
              @change="update('futuresSide', 'BUY')"
              :disabled="isLocked('futuresSide')"
            /><label for="fBuy" :class="futuresSide">
              <span class="order-entry-side-text is-stacked">{{
                futuresAction === 'OPEN'
                  ? $t('strategy.strategy_twbp.text.open_long')
                  : $t('strategy.strategy_twbp.text.empty')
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
            /><label for="fSell" :class="futuresSide">
              <span class="order-entry-side-text is-stacked">{{
                futuresAction === 'OPEN'
                  ? $t('strategy.strategy_twbp.text.open_short')
                  : $t('strategy.strategy_twbp.text.pinduo')
              }}</span>
            </label>
          </div>
        </div>

      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_twbp.text.order_required_price_range') }}</label>
        <div class="twbp-range-group-wrap">
          <div class="twbp-range-row">
            <div
              class="input-wrapper"
              :class="[
                lockClass('priceRangeLower'),
                { 'input-error': twbpHasRangeError, 'pm-cents-input-wrapper': isPredictionMarket },
              ]"
            >
              <input
                autocomplete="off"
                v-number-input
                :type="isPredictionMarket ? 'text' : 'number'"
                :inputmode="isPredictionMarket ? 'decimal' : undefined"
                :min="isPredictionMarket ? undefined : '0'"
                step="any"
                :value="priceRangeLower"
                @input="
                  isPredictionMarket
                    ? twbpHandlePmRangeInput($event, 'priceRangeLower')
                    : update('priceRangeLower', $event.target.value)
                "
                @blur="
                  isPredictionMarket &&
                  twbpNormalizePmRangeBlur($event, 'priceRangeLower')
                "
                @keydown="twbpBlockPositiveNumberKeys"
                :placeholder="$t('strategy.strategy_twbp.placeholder.range_lower')"
                class="no-border"
                :disabled="isLocked('priceRangeLower')"
              />
              <span v-if="isPredictionMarket" class="suffix pm-price-suffix-inline">{{ getPmCentSymbol() }}</span>
            </div>
            <div class="twbp-range-separator">~</div>
            <div
              class="input-wrapper"
              :class="[
                lockClass('priceRangeUpper'),
                { 'input-error': twbpHasRangeError, 'pm-cents-input-wrapper': isPredictionMarket },
              ]"
            >
              <input
                autocomplete="off"
                v-number-input
                :type="isPredictionMarket ? 'text' : 'number'"
                :inputmode="isPredictionMarket ? 'decimal' : undefined"
                :min="isPredictionMarket ? undefined : '0'"
                step="any"
                :value="priceRangeUpper"
                @input="
                  isPredictionMarket
                    ? twbpHandlePmRangeInput($event, 'priceRangeUpper')
                    : update('priceRangeUpper', $event.target.value)
                "
                @blur="
                  isPredictionMarket &&
                  twbpNormalizePmRangeBlur($event, 'priceRangeUpper')
                "
                @keydown="twbpBlockPositiveNumberKeys"
                :placeholder="$t('strategy.strategy_twbp.placeholder.range_upper')"
                class="no-border"
                :disabled="isLocked('priceRangeUpper')"
              />
              <span v-if="isPredictionMarket" class="suffix pm-price-suffix-inline">{{ getPmCentSymbol() }}</span>
            </div>
          </div>
          <div
            v-if="twbpHasRangeError"
            class="error-bubble error-bubble-under-input twbp-range-error-bubble"
          >
            {{ twbpRangeErrorText }}
          </div>
        </div>
      </div>
    </div>

    <!-- Row 4: 交易对 & 模式 -->
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <div v-if="isPredictionMarket" class="order-entry-picker-wrapper">
          <PredictionMarketIdentifierPicker class="order-entry-aligned-picker"
            :key="pmIdentifierPickerResetKey"
            v-model="pmForm.eventIdentifier"
            :heading-text="pmIdentifierHeadingText"
            :placeholder="pmIdentifierPlaceholder"
            :confirmed-option="pmSelectedOption"
            :selected-account="selectedAccount"
            :disabled="isLocked('eventIdentifier')"
            @parsed="handlePmIdentifierParsed($event, pmForm)"
            @selected="handlePmIdentifierSelected($event, pmForm)"
            @cleared="handlePmIdentifierCleared(pmForm)"
            @parse-error="(message) => alert(String(message || ''))"
          >
            <template #label-actions>
              <RefreshBtn
                inline
                :loading="pmPositionLoading"
                @click="twbpRefreshPmPositionShares"
                :title="$t('strategy.strategy_limit.tooltip.refresh_position_price')"
              />
              <InfoIcon width="264px" align="right">
                <div class="tt-desc" style="white-space: pre-line;">
                  {{ $t('ui.app.text.prediction_markets_identifier_hint_v2') }}
                </div>
              </InfoIcon>
            </template>
          </PredictionMarketIdentifierPicker>
        </div>
        <div v-else class="label-row">
          <label>{{ $t('strategy.strategy_twbp.text.trading_pair') }}</label>
          <RefreshBtn
            @click="emit('refreshPosition')"
            :title="$t('strategy.strategy_twbp.tooltip.refresh_positions')"
          />
        </div>
        <TradePairSymbolInput
          v-if="!isPredictionMarket"
          :class="lockClass('symbol')"
          :symbol="symbol"
          :suggested-symbol="suggestedSymbol"
          :quote-currency="quoteCurrency"
          :separator="marketType === 'SPOT' ? '/' : '-'"
          :disabled="isLocked('symbol')"
          @update:symbol="update('symbol', $event)"
          @update:quoteCurrency="update('quoteCurrency', $event)"
          @tab-complete="emit('handleTabComplete')"
          @toggle-quote="emit('toggleQuote')"
        />
      </div>
      <div class="form-item-group">
        <div class="order-mode-label-row">
          <label>{{ $t('strategy.strategy_twbp.text.order_mode') }}</label>
          <BaseAmountTemporaryUnlockButton
            :show="!isPredictionMarket && orderMode === 'BY_BASE' && (marketType === 'FUTURES' ? futuresAction !== 'CLOSE' : spotSide === 'BUY')"
          />
        </div>
        <div
          class="segmented-control"
          :class="[{ 'disabled-mode': shouldLockOrderModeByMode || isOrderModeLocked }]"
        >
          <input
            autocomplete="off"
            type="radio"
            id="om_quote"
            value="BY_QUOTE"
            :checked="orderMode === 'BY_QUOTE'"
            @change="update('orderMode', 'BY_QUOTE')"
            :disabled="shouldLockOrderModeByMode || isOrderModeLocked"
          />
          <label for="om_quote">{{ $t('strategy.strategy_twbp.text.by_amount_u') }}</label>
          <input
            autocomplete="off"
            type="radio"
            id="om_base"
            value="BY_BASE"
            :checked="orderMode === 'BY_BASE'"
            @change="update('orderMode', 'BY_BASE')"
            :disabled="shouldLockOrderModeByMode || isOrderModeLocked"
          />
          <label for="om_base">{{
            isPredictionMarket
              ? $t('ui.app.text.prediction_markets_order_mode_by_shares')
              : $t('strategy.strategy_twbp.text.by_currency_amount')
          }}</label>
        </div>
      </div>
    </div>

    <!-- Row 3: 执行逻辑 & 数量 -->
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <div class="split-labels-row twbp-triple-select-labels">
          <label class="flex-1">{{
            $t('strategy.strategy_twbp.text.single_execution_method')
          }}</label>
          <label class="flex-1">{{
            $t('strategy.strategy_twbp.text.insufficient_funds_behavior')
          }}</label>
          <label class="flex-1">{{
            $t('strategy.strategy_twbp.text.tail_mode_with_question')
          }}</label>
        </div>
        <div class="split-inputs-row twbp-triple-select-row">
          <div
            class="custom-select-wrapper flex-1"
            :class="[lockClass('twbpExecutionType'), { 'disabled-mode': isPredictionMarket }]"
          >
            <CustomSelect
              :modelValue="isPredictionMarket ? 'MARKET' : twbpExecutionType"
              @update:modelValue="(val) => !isPredictionMarket && update('twbpExecutionType', val)"
              :options="isPredictionMarket ? pmLockedExecutionOptions : twbpExecutionOptions"
              storage-key="twbp_default_exec_type"
              :disabled="isPredictionMarket || isLocked('twbpExecutionType')"
            />
          </div>
          <div
            class="custom-select-wrapper flex-1"
            :class="lockClass('twbpInsufficientFundsBehavior')"
          >
            <CustomSelect
              :modelValue="twbpInsufficientFundsBehavior || 'STOP'"
              @update:modelValue="twbpApplyInsufficientFundsBehavior"
              :options="twbpInsufficientFundsBehaviorOptions"
              storage-key="twbp_default_insufficient_funds_behavior"
              :disabled="isLocked('twbpInsufficientFundsBehavior')"
            />
          </div>
          <div class="custom-select-wrapper flex-1" :class="lockClass('twbpTailMode')">
            <CustomSelect
              :modelValue="twbpTailMode"
              @update:modelValue="(val) => update('twbpTailMode', val)"
              :options="twbpTailModeOptions"
              storage-key="twbp_default_tail_mode"
              :disabled="isLocked('twbpTailMode')"
            />
          </div>
        </div>
      </div>
      <div class="form-item-group">
        <div class="label-row">
          <label>{{
            isPredictionMarket
              ? orderMode === 'BY_QUOTE'
                ? $t('ui.app.text.prediction_markets_amount_label')
                : $t('ui.app.text.prediction_markets_total_amount_shares_label')
              : orderMode === 'BY_QUOTE'
              ? $t('strategy.strategy_twbp.text.total_order_amount_u')
              : $t('strategy.strategy_twbp.text.total_order_quantity')
          }}</label>
          <SpotSellAccountHint :exchange-id="selectedAccount" :market-type="marketType" :side="spotSide" :order-mode="orderMode" />
        </div>
        <div class="input-wrapper" :class="[{ 'suffix-input': twbpShowMaxButton }, lockClass('amount')]">
          <OkxMarginModeButton />
          <input
            autocomplete="off"
            v-number-input
            min="0"
            type="number"
            :value="amount"
            @input="update('amount', $event.target.value)"
            @keydown.tab="handlePositionDataAmountTab($event, () => emit('handleAmountTab'))"
            :placeholder="twbpAmountPlaceholder"
            class="no-border"
            :disabled="isLocked('amount')"
            :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
          />
          <span
            v-if="twbpShowMaxButton && !isLocked('amount')"
            class="max-btn"
            @click="isPredictionMarket ? twbpFillPmMaxShares() : emit('fillMax')"
            >MAX</span
          >
          <GetPositionDataButton
            v-if="mode !== 'EMBEDDED' && !isPredictionMarket && showTwbpAmountSlider && !isLocked('amount')"
            :account-id="selectedAccount"
            :market-type="marketType"
          />
        </div>
      </div>
    </div>

    <!-- Row 4: 生效时长 & 分批次数(含滑块) -->
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <div class="label-row">
          <label>{{ $t('strategy.strategy_twbp.text.effective_duration') }}</label
          ><span class="input-hint-text" ref="twbpEndTimeHintRef">{{ twbpEndTimeHint }}</span>
        </div>
        <div class="time-inputs-row">
          <div class="input-wrapper suffix-input" :class="lockClass('duration')">
            <input
              autocomplete="off"
              v-number-input
              min="0"
              type="number"
              :value="duration"
              @input="update('duration', $event.target.value)"
              class="no-border"
              :disabled="isLocked('duration')"
            />
            <span
              class="suffix hour-stepper"
              :class="{ 'hour-stepper-disabled': isLocked('duration') }"
              @click="!isLocked('duration') && emit('addDurationHour24')"
            >
              {{ $t('strategy.strategy_twbp.text.hour') }}
            </span>
          </div>
          <div class="input-wrapper suffix-input" :class="lockClass('durationMinutes')">
            <input
              autocomplete="off"
              v-number-input
              min="0"
              type="number"
              :value="durationMinutes"
              @input="update('durationMinutes', $event.target.value)"
              class="no-border"
              :disabled="isLocked('durationMinutes')"
            /><span class="suffix">{{ $t('strategy.strategy_twbp.text.point') }}</span>
          </div>
        </div>
        <div class="quick-time-selectors">
          <button
            @click="!isLocked('duration') && emit('setQuickDuration', 'US_STOCK_PREMARKET')"
            :disabled="isLocked('duration')"
          >
            {{ $t('strategy.strategy_twbp.text.us_stock_premarket') }}
          </button>
          <button
            @click="!isLocked('duration') && emit('setQuickDuration', 'US_STOCK_OPEN')"
            :disabled="isLocked('duration')"
          >
            {{ $t('strategy.strategy_twbp.text.us_stock_open') }}
          </button>
          <button
            @click="!isLocked('duration') && emit('setQuickDuration', 'US_STOCK_CLOSE')"
            :disabled="isLocked('duration')"
          >
            {{ $t('strategy.strategy_twbp.text.us_stock_close') }}
          </button>
          <button
            @click="!isLocked('duration') && emit('setQuickDuration', 'US_FUTURES_OPEN')"
            :disabled="isLocked('duration')"
          >
            {{ $t('strategy.strategy_twbp.text.us_futures_open') }}
          </button>
        </div>
      </div>

      <!-- 右侧：分批次数 (使用组件) -->
      <div class="form-item-group">
        <template v-if="showTwbpAmountSlider">
          <div
            class="label-row"
            :class="{ 'twbp-manual-label-grid twbp-manual-label-grid-slider': !twbpEffectiveSmartSplit }"
          >
            <div class="twbp-amount-slider-label-slot">
              <AmountSlider
                v-if="!isLocked('amount')"
                v-model="twbpSliderValue"
                @change="twbpHandleSliderChange"
                :snap-nodes="[0, 25, 33, 50, 66, 75, 100]"
              />
            </div>
          </div>

          <div
            class="split-row twbp-smart-split-row"
            :class="{ 'twbp-manual-three-cols': !twbpEffectiveSmartSplit }"
          >
            <div class="smart-btn-wrapper">
              <FloatingTooltip
                placement="top"
                align="center"
                :disabled="!twbpEffectiveSmartSplit"
                trigger-class="smart-tooltip-trigger"
                tooltip-class="smart-floating-tooltip"
              >
                <button
                  class="smart-btn smart-btn-unified smart-split-mode-btn"
                  :class="[
                    {
                      active: twbpEffectiveSmartSplit,
                      'twbp-pm-fixed-split-locked': twbpLocksFixedSplit,
                    },
                    lockClass('isSmartSplit'),
                  ]"
                  @click="twbpHandleSmartToggle"
                  :disabled="
                    twbpLocksFixedSplit || isLocked('isSmartSplit')
                  "
                >
                  <template v-if="twbpEffectiveSmartSplit">
                    {{ $t('strategy.strategy_twbp.text.smart_order_splitting') }}
                  </template>
                  <span v-else-if="twbpShowFixedSplitInterval" class="smart-btn-fixed-interval">
                    <span class="smart-btn-fixed-interval-title">
                      {{ $t('strategy.strategy_twbp.text.fixed_split_interval_title') }}
                    </span>
                    <span class="smart-btn-fixed-interval-value">{{ twbpFixedSplitIntervalText }}</span>
                  </span>
                  <template v-else>
                    {{ $t('strategy.strategy_twbp.text.fixed_order_splitting') }}
                  </template>
                </button>
                <template #content>
                  {{ $t('strategy.strategy_twbp.text.logic_only_place_single_minimum_limit_time')
                  }}<br />{{
                    $t('strategy.strategy_twbp.text.calculate_intervals_real_time_based_margin')
                  }}<br />{{ $t('strategy.strategy_twbp.text.pursuing_ultimate_smoothness') }}
                </template>
              </FloatingTooltip>
            </div>
            <div
              class="input-wrapper split-input"
              :class="[
                { disabled: twbpEffectiveSmartSplit, 'suffix-input': !twbpEffectiveSmartSplit },
                lockClass('orderCount'),
              ]"
            >
              <input
                autocomplete="off"
                type="text"
                inputmode="numeric"
                pattern="[0-9]*"
                :value="
                  twbpEffectiveSmartSplit ? $t('strategy.strategy_twbp.text.is_smart_split_2') : orderCount
                "
                @input="twbpHandleOrderCountInput"
                @keydown="twbpBlockNonIntegerKeys"
                :placeholder="
                  twbpEffectiveSmartSplit
                    ? $t('strategy.strategy_twbp.text.is_smart_split')
                    : $t('strategy.strategy_twbp.text.number_batches_eg_10')
                "
                :disabled="twbpEffectiveSmartSplit || isLocked('orderCount')"
                class="no-border"
              />
              <span v-if="!twbpEffectiveSmartSplit" class="suffix">{{
                $t('strategy.strategy_twbp.text.batch_count_suffix')
              }}</span>
            </div>
            <div
              v-if="!twbpEffectiveSmartSplit"
              class="input-wrapper split-input suffix-input twbp-randomization-input"
              :class="[
                lockClass('randomization'),
                { 'twbp-randomization-empty': !twbpHasRandomizationValue },
              ]"
              @mousedown.prevent="twbpSelectRandomizationValue"
            >
              <span v-if="twbpHasRandomizationValue" class="twbp-randomization-prefix">{{
                $t('strategy.strategy_twbp.text.randomization_range_prefix')
              }}</span>
              <input
                autocomplete="off"
                type="text"
                inputmode="numeric"
                maxlength="3"
                :value="randomization"
                @input="twbpHandleRandomizationInput"
                @keydown="twbpBlockRandomizationKeys"
                :placeholder="
                  !twbpHasRandomizationValue ? $t('strategy.strategy_twbp.placeholder.none') : ''
                "
                :disabled="isLocked('randomization')"
                class="no-border"
              />
              <span v-if="twbpHasRandomizationValue" class="suffix">%</span>
            </div>
          </div>
        </template>

        <template v-else>
          <div
            class="label-row"
            :class="{ 'twbp-manual-label-grid twbp-manual-label-grid-main': !twbpEffectiveSmartSplit }"
          >
            <label>{{ $t('strategy.strategy_twbp.text.number_of_batches') }}</label>
            <label v-if="!twbpEffectiveSmartSplit" class="twbp-randomization-label">
              {{ $t('strategy.strategy_twbp.text.randomization_label') }}
            </label>
          </div>
          <div
            class="split-row twbp-smart-split-row"
            :class="{ 'twbp-manual-three-cols': !twbpEffectiveSmartSplit }"
          >
            <div class="smart-btn-wrapper">
              <FloatingTooltip
                placement="top"
                align="center"
                :disabled="!twbpEffectiveSmartSplit"
                trigger-class="smart-tooltip-trigger"
                tooltip-class="smart-floating-tooltip"
              >
                <button
                  class="smart-btn smart-btn-unified smart-split-mode-btn"
                  :class="[
                    {
                      active: twbpEffectiveSmartSplit,
                      'twbp-pm-fixed-split-locked': twbpLocksFixedSplit,
                    },
                    lockClass('isSmartSplit'),
                  ]"
                  @click="twbpHandleSmartToggle"
                  :disabled="
                    twbpLocksFixedSplit || isLocked('isSmartSplit')
                  "
                >
                  <template v-if="twbpEffectiveSmartSplit">
                    {{ $t('strategy.strategy_twbp.text.smart_order_splitting') }}
                  </template>
                  <span v-else-if="twbpShowFixedSplitInterval" class="smart-btn-fixed-interval">
                    <span class="smart-btn-fixed-interval-title">
                      {{ $t('strategy.strategy_twbp.text.fixed_split_interval_title') }}
                    </span>
                    <span class="smart-btn-fixed-interval-value">{{ twbpFixedSplitIntervalText }}</span>
                  </span>
                  <template v-else>
                    {{ $t('strategy.strategy_twbp.text.fixed_order_splitting') }}
                  </template>
                </button>
                <template #content>
                  {{ $t('strategy.strategy_twbp.text.logic_only_place_single_minimum_limit_time')
                  }}<br />{{
                    $t('strategy.strategy_twbp.text.calculate_intervals_real_time_based_margin')
                  }}<br />{{ $t('strategy.strategy_twbp.text.pursuing_ultimate_smoothness') }}
                </template>
              </FloatingTooltip>
            </div>
            <div
              class="input-wrapper split-input"
              :class="[
                { disabled: twbpEffectiveSmartSplit, 'suffix-input': !twbpEffectiveSmartSplit },
                lockClass('orderCount'),
              ]"
            >
              <input
                autocomplete="off"
                type="text"
                inputmode="numeric"
                pattern="[0-9]*"
                :value="
                  twbpEffectiveSmartSplit ? $t('strategy.strategy_twbp.text.is_smart_split_2') : orderCount
                "
                @input="(e) => !twbpEffectiveSmartSplit && twbpHandleOrderCountInput(e)"
                @keydown="!twbpEffectiveSmartSplit && twbpBlockNonIntegerKeys($event)"
                :placeholder="!twbpEffectiveSmartSplit ? (isFetchingPos ? '...' : '') : ''"
                :disabled="twbpEffectiveSmartSplit || isLocked('orderCount')"
                class="no-border"
              />
              <span v-if="!twbpEffectiveSmartSplit" class="suffix">{{
                $t('strategy.strategy_twbp.text.batch_count_suffix')
              }}</span>
            </div>
            <div
              v-if="!twbpEffectiveSmartSplit"
              class="input-wrapper split-input suffix-input twbp-randomization-input"
              :class="[
                lockClass('randomization'),
                { 'twbp-randomization-empty': !twbpHasRandomizationValue },
              ]"
              @mousedown.prevent="twbpSelectRandomizationValue"
            >
              <span v-if="twbpHasRandomizationValue" class="twbp-randomization-prefix">{{
                $t('strategy.strategy_twbp.text.randomization_range_prefix')
              }}</span>
              <input
                autocomplete="off"
                type="text"
                inputmode="numeric"
                maxlength="3"
                :value="randomization"
                @input="twbpHandleRandomizationInput"
                @keydown="twbpBlockRandomizationKeys"
                :placeholder="
                  !twbpHasRandomizationValue ? $t('strategy.strategy_twbp.placeholder.none') : ''
                "
                :disabled="isLocked('randomization')"
                class="no-border"
              />
              <span v-if="twbpHasRandomizationValue" class="suffix">%</span>
            </div>
          </div>
        </template>

        <GuardedActionButton
          :button-class="['action-btn', 'attached-btn', twbpButtonClass]"
          :disabled="isSubmitting || effectiveHyperliquidSubmitBlocked || Boolean(submitBlockedReason)"
          :disabled-reason="submitBlockedReason"
          @click="emit('submitTask')"
        >
          {{
            effectiveHyperliquidSubmitBlocked
              ? $t('ui.app.text.hyperliquid_trade_pair_confirm_first')
              : mode === 'EMBEDDED'
              ? $t('strategy.strategy_twbp.text.confirm_configuration')
              : isSubmitting
                ? $t('strategy.strategy_twbp.text.is_submitting')
                : $t('strategy.strategy_twbp.text.start_twbp')
          }}
        </GuardedActionButton>
      </div>
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/predictionMarket/pm-strategy.css"></style>
<style scoped>
.strategy-wrapper {
  position: relative;
  --twbp-manual-gap: 8px;
  --twbp-manual-btn-adjust: -6px;
  --twbp-manual-btn-width: calc(
    (100% - (var(--twbp-manual-gap) * 2)) / 3 + var(--twbp-manual-btn-adjust)
  );
  --twbp-manual-input-width: calc(
    (100% - (var(--twbp-manual-gap) * 2) - var(--twbp-manual-btn-width)) / 2
  );
}
.form-row {
  gap: 20px;
  align-items: flex-end;
  margin-bottom: 12px;
}
.twbp-trigger-rows-wrap {
  --twbp-row-gap: 20px;
  /* 仅作用于虚线框本身，不再通过容器 padding/margin 影响控件布局 */
  --twbp-dashed-top: -8px;
  --twbp-dashed-right: -8px;
  --twbp-dashed-left: calc(50% + (var(--twbp-row-gap) / 2) - 8px);
  position: relative;
  padding: 0;
  margin-left: 0;
  width: 100%;
  margin-bottom: 20px;
}
.twbp-trigger-rows-wrap .form-row {
  position: relative;
  z-index: 1;
}
.twbp-trigger-rows-wrap .form-row:first-of-type {
  margin-bottom: 20px;
}
.twbp-trigger-rows-wrap .form-row:last-of-type {
  margin-bottom: 0;
}
.twbp-spot-row-one-left {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  column-gap: 10px;
  width: 100%;
}
.twbp-spot-row-one-left__item {
  min-width: 0;
}
.twbp-spot-row-one-left__item > label {
  display: block;
}
.pm-full-width-segmented {
  width: 100%;
}
.pm-trigger-input-wrapper .real-input,
.twbp-range-row .pm-cents-input-wrapper .no-border {
  padding-right: 22px;
}
.pm-price-suffix-inline {
  position: absolute;
  top: 50%;
  right: 8px;
  width: 10px;
  margin: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  line-height: 1;
  color: var(--text-secondary);
  background: var(--bg-input);
  transform: translateY(-50%);
  pointer-events: none;
  z-index: 3;
}
.pm-direction-control input[value='BUY']:checked + label {
  background-color: var(--accent-green) !important;
  color: #fff !important;
  box-shadow: none;
}
.pm-direction-control input[value='SELL']:checked + label {
  background-color: var(--accent-red) !important;
  color: #fff !important;
  box-shadow: none;
}
.pm-outcome-control input[value='YES']:checked + label {
  background-color: var(--accent-blue-base) !important;
  color: #fff !important;
  box-shadow: none;
}
.pm-outcome-control input[value='NO']:checked + label {
  background-color: var(--accent-orange-base) !important;
  color: #fff !important;
  box-shadow: none;
}
.twbp-trigger-outline {
  top: var(--twbp-dashed-top);
  right: var(--twbp-dashed-right);
  bottom: var(--order-entry-outline-bottom);
  left: var(--twbp-dashed-left);
  z-index: 0;
}
.trigger-delay-row .input-wrapper {
  flex: 1;
  min-width: 0;
  width: auto;
}
.twbp-range-row {
  display: flex;
  align-items: center;
  width: 100%;
  gap: 8px;
}
.twbp-range-group-wrap {
  position: relative;
  overflow: visible;
}
.twbp-range-row .input-wrapper {
  flex: 1;
  min-width: 0;
}
.twbp-range-separator {
  flex: 0 0 10px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 40px;
  line-height: 1;
  color: rgba(184, 196, 216, 0.92);
  font-size: 19px;
  font-family: 'Times New Roman', Georgia, serif;
  font-weight: 600;
  letter-spacing: -0.02em;
  transform: translateY(-1px);
  text-shadow: 0 0 1px rgba(184, 196, 216, 0.25);
  user-select: none;
}
.twbp-range-row .input-wrapper.input-error {
  border-color: var(--accent-red);
}
.twbp-range-error-bubble {
  right: 2px;
}
.twbp-smart-split-row .smart-btn-wrapper {
  flex: 1;
  min-width: 0;
}
.twbp-smart-split-row .split-input {
  flex: 2;
  min-width: 0;
}
.twbp-triple-select-labels,
.twbp-triple-select-row {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
.twbp-triple-select-labels > *,
.twbp-triple-select-row > * {
  min-width: 0;
}
.twbp-smart-split-row.twbp-manual-three-cols {
  display: grid;
  grid-template-columns: var(--twbp-manual-btn-width) var(--twbp-manual-input-width) var(
      --twbp-manual-input-width
    );
  column-gap: var(--twbp-manual-gap);
}
.twbp-smart-split-row.twbp-manual-three-cols .smart-btn-wrapper,
.twbp-smart-split-row.twbp-manual-three-cols .split-input {
  width: 100%;
  min-width: 0;
}
.twbp-pm-fixed-split-locked {
  cursor: not-allowed !important;
  opacity: 0.6;
}
.twbp-pm-fixed-split-locked:hover,
.twbp-pm-fixed-split-locked:focus-visible {
  border-color: var(--accent-gold) !important;
  color: var(--accent-gold) !important;
}
.twbp-randomization-label {
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1;
}
.twbp-randomization-input {
  gap: 6px;
}
.twbp-randomization-input .no-border {
  text-align: right;
}
.twbp-randomization-input.twbp-randomization-empty {
  justify-content: center;
  gap: 0;
  padding-right: 12px;
}
.twbp-randomization-input.twbp-randomization-empty .no-border {
  text-align: center;
}
.twbp-randomization-prefix {
  color: var(--text-tertiary);
  font-size: 12px;
  line-height: 1;
  flex-shrink: 0;
  margin-left: -4px;
  user-select: none;
  pointer-events: none;
}
.twbp-randomization-input .suffix {
  margin-left: 3px;
}
.twbp-amount-slider-label-slot {
  width: 100%;
  min-width: 0;
  height: 16px;
}
.twbp-manual-label-grid {
  display: grid;
  grid-template-columns: var(--twbp-manual-btn-width) var(--twbp-manual-input-width) var(
      --twbp-manual-input-width
    );
  column-gap: var(--twbp-manual-gap);
  align-items: center;
  justify-content: initial;
}
.twbp-manual-label-grid-slider > :first-child {
  grid-column: 1 / -1;
  min-width: 0;
}
.twbp-manual-label-grid-main > :first-child {
  grid-column: 1;
  min-width: 0;
}
.twbp-manual-label-grid .twbp-randomization-label {
  grid-column: 3;
  justify-self: start;
}

.max-btn {
  font-size: 11px;
  color: var(--accent-gold);
  cursor: pointer;
  font-weight: bold;
  margin-left: 8px;
  user-select: none;
}
.max-btn:hover {
  filter: brightness(1.2);
}

.hour-stepper {
  margin-left: 4px;
  cursor: pointer;
  user-select: none;
}

.hour-stepper:not(.hour-stepper-disabled):hover {
  color: var(--accent-gold);
}

.hour-stepper-disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
</style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
