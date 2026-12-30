<!-- src/components/strategies/StrategyTwap.vue -->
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
  twapStartTimeHint: String,
  twapEndTimeHint: String,

  symbol: String,
  suggestedSymbol: String,
  quoteCurrency: String,
  orderMode: String,
  twapExecutionType: String,
  twapInsufficientFundsBehavior: String,
  twapTailMode: String,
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
  'update:symbol',
  'update:quoteCurrency',
  'update:orderMode',
  'update:twapExecutionType',
  'update:twapInsufficientFundsBehavior',
  'update:twapTailMode',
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

const twapHandleFuturesActionChange = (action) => {
  syncFuturesActionSideChange({
    nextAction: action,
    currentAction: props.futuresAction,
    currentSide: props.futuresSide,
    isActionLocked: isLocked('futuresAction'),
    isSideLocked: isLocked('futuresSide'),
    update,
  })
}

const twapExecutionOptions = [
  { value: 'CHASE', label: tGlobal('strategy.strategy_twap.label.chase_order_1s') },
  { value: 'MARKET', label: tGlobal('strategy.strategy_twap.label.market_price') },
]
const twapInsufficientFundsBehaviorOptions = [
  { value: 'STOP', label: tGlobal('strategy.strategy_twap.label.insufficient_funds_stop') },
  { value: 'CONTINUE', label: tGlobal('strategy.strategy_twap.label.insufficient_funds_continue') },
]
const twapTailModeOptions = [
  {
    value: 'FILL_REMAINING',
    label: tGlobal('strategy.strategy_twap.label.fill_remaining_plan_quota'),
  },
  {
    value: 'IGNORE_REMAINING',
    label: tGlobal('strategy.strategy_twap.label.ignore_remaining_plan_quota'),
  },
]

const TWAP_RANDOMIZATION_MAX = 100
const twapNormalizedPmTriggerPriceType = computed(() =>
  normalizePmActivationPriceType(props.pmTriggerPriceType),
)
const twapPmTriggerPriceTypeLabel = computed(() =>
  getPmActivationPriceTypeLabel(twapNormalizedPmTriggerPriceType.value),
)
const twapTogglePmTriggerPriceType = () => {
  if (!isPredictionMarket.value || isLocked('pmTriggerPriceType')) return
  update('pmTriggerPriceType', twapNormalizedPmTriggerPriceType.value === 'MID' ? 'LAST' : 'MID')
}

const twapNormalizePositiveInt = (rawVal) => {
  const digits = String(rawVal ?? '').replace(/\D+/g, '')
  if (!digits) return ''
  const normalized = String(parseInt(digits, 10))
  return Number(normalized) > 0 ? normalized : ''
}

const twapHandleOrderCountInput = (event) => {
  const normalized = twapNormalizePositiveInt(event?.target?.value)
  if (event?.target) event.target.value = normalized
  update('orderCount', normalized)
}

const twapBlockNonIntegerKeys = (event) => {
  if (['e', 'E', '+', '-', '.', ',', ' '].includes(event.key)) {
    event.preventDefault()
  }
}

const twapNormalizeRandomization = (rawVal) => {
  const normalized = twapNormalizePositiveInt(rawVal)
  if (!normalized) return ''
  return String(Math.min(parseInt(normalized, 10), TWAP_RANDOMIZATION_MAX))
}

const twapHandleRandomizationInput = (event) => {
  const normalized = twapNormalizeRandomization(event?.target?.value)
  if (event?.target) event.target.value = normalized
  update('randomization', normalized)
}

const twapBlockRandomizationKeys = (event) => {
  if (['e', 'E', '+', '-', '.', ',', ' '].includes(event.key)) {
    event.preventDefault()
  }
}

const twapSelectRandomizationValue = (event) => {
  const wrapper = event?.currentTarget
  const input = wrapper?.querySelector('input')
  if (!input || input.disabled) return
  input.focus()
  input.select()
}

const twapHasRandomizationValue = computed(() => String(props.randomization ?? '').trim() !== '')
const twapHasDurationInput = computed(() => {
  return (
    String(props.duration ?? '').trim() !== '' || String(props.durationMinutes ?? '').trim() !== ''
  )
})
const twapHasOrderCountInput = computed(() => String(props.orderCount ?? '').trim() !== '')
const twapShowFixedSplitInterval = computed(
  () => twapHasDurationInput.value && twapHasOrderCountInput.value,
)
const twapToNonNegativeNumber = (rawVal) => {
  const num = Number(rawVal)
  if (!Number.isFinite(num)) return 0
  return num > 0 ? num : 0
}
const twapFixedSplitIntervalText = computed(() => {
  const splitCount = Math.floor(twapToNonNegativeNumber(props.orderCount))
  if (splitCount <= 0) {
    return tGlobal('strategy.strategy_twap.text.fixed_split_interval_sec', { p0: 0 })
  }
  const durationMinutesRaw =
    twapToNonNegativeNumber(props.duration) * 60 +
    twapToNonNegativeNumber(props.durationMinutes)
  const totalSeconds = Math.floor(durationMinutesRaw * 60)
  const intervalSeconds = Math.floor(totalSeconds / splitCount)
  const hours = Math.floor(intervalSeconds / 3600)
  const minutes = Math.floor((intervalSeconds % 3600) / 60)
  const seconds = intervalSeconds % 60
  if (hours > 0) {
    return tGlobal('strategy.strategy_twap.text.fixed_split_interval_hour_min', {
      p0: hours,
      p1: minutes,
    })
  }
  if (minutes > 0) {
    return tGlobal('strategy.strategy_twap.text.fixed_split_interval_min_sec', {
      p0: minutes,
      p1: seconds,
    })
  }
  return tGlobal('strategy.strategy_twap.text.fixed_split_interval_sec', { p0: seconds })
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
const twapPmProviderId = computed(() =>
  resolvePredictionMarketProviderIdFromSource(
    {
      ...props.presetParams,
      ...pmForm.value,
      ...(pmSelectedOption.value || {}),
    },
    props.selectedAccount,
  ),
)
const twapLocksFixedSplit = computed(
  () => isPredictionMarket.value && twapPmProviderId.value === 'polymarket',
)
const twapEffectiveSmartSplit = computed(() => !twapLocksFixedSplit.value && props.isSmartSplit)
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
  debugLabel: 'PM-TWAP',
})

const twapRefreshPmPositionShares = () => {
  void loadPmPositionShares({
    refresh: true,
    scene: POSITION_SCENE_KEYS.TRADING_PANEL_MANUAL_REFRESH,
  })
}
const showPmTwapAmountTools = computed(
  () =>
    isPredictionMarket.value &&
    String(props.futuresSide || '').trim().toUpperCase() === 'SELL' &&
    String(props.orderMode || '').trim().toUpperCase() === 'BY_BASE',
)
const twapShowMaxButton = computed(() =>
  isPredictionMarket.value ? showPmTwapAmountTools.value : props.showMaxBtn,
)
const twapFillPmMaxShares = () => {
  if (!showPmTwapAmountTools.value) return
  update('amount', pmPositionSharesText.value)
}
const twapAmountPlaceholder = computed(() => {
  if (isPredictionMarket.value) {
    if (showPmTwapAmountTools.value) {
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
const twapSliderMax = computed(() =>
  isPredictionMarket.value ? pmPositionSharesValue.value : parseFloat(props.maxPosition) || 0,
)

const pmHandleTriggerPriceInput = (event) => {
  const nextValue = normalizePmCentsInputText(event?.target?.value)
  pmForm.value.triggerPrice = nextValue
  if (event?.target) event.target.value = nextValue
  update('triggerPrice', nextValue)
}

const pmNormalizeTriggerPriceBlur = (event) => {
  const nextValue = normalizePmCentsBlurText(event?.target?.value ?? pmForm.value.triggerPrice, {
    allowZero: false,
    allowHundred: false,
  })
  pmForm.value.triggerPrice = nextValue
  if (event?.target) event.target.value = nextValue
  update('triggerPrice', nextValue)
}

const pmLockedExecutionOptions = computed(() => [
  { value: 'MARKET', label: tGlobal('strategy.strategy_twap.label.market_price') },
])

const syncPmTwapLockedValues = () => {
  if (!isPredictionMarket.value) return
  if (props.twapExecutionType !== 'MARKET') update('twapExecutionType', 'MARKET')
  if (twapLocksFixedSplit.value && props.isSmartSplit) emit('toggleSmartSplit')
}

const twapApplyInsufficientFundsBehavior = (val) => {
  const normalized = String(val || '').trim().toUpperCase() === 'CONTINUE' ? 'CONTINUE' : 'STOP'
  update('twapInsufficientFundsBehavior', normalized)
  if (normalized === 'CONTINUE') {
    if (props.twapTailMode !== 'IGNORE_REMAINING') update('twapTailMode', 'IGNORE_REMAINING')
  }
}

// 处理智能拆单切换逻辑
const twapHandleSmartToggle = () => {
  if (twapLocksFixedSplit.value) return
  if (isLocked('isSmartSplit')) return

  // 如果当前是开启状态，说明用户正在尝试“取消/关闭”
  if (props.isSmartSplit) {
    addToast({
      preference: 'twap_risk',
      title: tGlobal('strategy.strategy_twap.tooltip.risk_reminder_manual_order_splitting'),
      message: tGlobal('strategy.strategy_twap.tooltip.message'),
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
  () => props.twapInsufficientFundsBehavior,
  (newVal, oldVal) => {
    const normalized = String(newVal || '').trim().toUpperCase()
    const previous = String(oldVal || '').trim().toUpperCase()
    if (normalized === 'CONTINUE' && previous !== 'CONTINUE') {
      if (props.twapTailMode !== 'IGNORE_REMAINING') update('twapTailMode', 'IGNORE_REMAINING')
    }
  },
  { immediate: true },
)

const twapSliderValue = ref(0)
const twapIsSliderDragging = ref(false)

const twapHandleSliderChange = (pct) => {
  if (isLocked('amount')) return
  twapIsSliderDragging.value = true
  if (!twapSliderMax.value || parseFloat(twapSliderMax.value) <= 0) return

  const total = parseFloat(twapSliderMax.value)
  const target = total * (pct / 100)
  let valStr = target.toFixed(6).replace(/\.?0+$/, '')

  update('amount', valStr)
  setTimeout(() => {
    twapIsSliderDragging.value = false
  }, 100)
}

watch(
  () => props.amount,
  (newVal) => {
    if (twapIsSliderDragging.value) return
    if (!twapSliderMax.value || parseFloat(twapSliderMax.value) <= 0) {
      twapSliderValue.value = 0
      return
    }
    const amt = parseFloat(newVal) || 0
    const max = parseFloat(twapSliderMax.value)
    let pct = (amt / max) * 100
    pct = Math.max(0, Math.min(100, pct))
    twapSliderValue.value = pct
  },
)

watch(
  () => twapSliderMax.value,
  () => {
    if (!props.amount) twapSliderValue.value = 0
  },
)

const showTwapAmountSlider = computed(() => {
  if (isPredictionMarket.value) return showPmTwapAmountTools.value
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
    props.twapExecutionType,
    props.isSmartSplit,
    props.triggerPrice,
    props.futuresSide,
    pmExecutionTokenId.value,
    twapPmProviderId.value,
  ],
  () => {
    if (!isPredictionMarket.value) {
      resetPmPositionShares()
      return
    }
    pmForm.value.triggerPrice = String(props.triggerPrice ?? '')
    syncPmTwapLockedValues()
    void loadPmPositionShares()
  },
  { immediate: true },
)

const twapButtonClass = computed(() => {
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
          $t('strategy.strategy_twap.tooltip.time_weighted_average_price_twap_orders_instructions')
        "
        align="right"
        width="320px"
      >
        <div class="tt-desc">
          <b>{{ $t('strategy.strategy_twap.text.core_principles') }}</b
          >{{
            $t(
              'strategy.strategy_twap.text.split_large_orders_multiple_small_orders_execute_them_evenly_specified_time_reduce_market_impact',
            )
          }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b style="display: block; margin-bottom: 4px">{{
            $t('strategy.strategy_twap.text.start_condition_optional')
          }}</b>
          • <b>{{ $t('strategy.strategy_twap.text.delayed_start') }}</b
          >{{
            $t(
              'strategy.strategy_twap.text.wait_specified_amount_time_starting_such_1_hour_30_minutes',
            )
          }}
          <br />• <b>{{ $t('strategy.strategy_twap.text.price_trigger') }}</b
          >{{ $t('strategy.strategy_twap.text.wait_price_reach_set_value_starting_such_50000') }}
          <br />• <b>{{ $t('strategy.strategy_twap.text.use_in_combination') }}</b
          >{{ $t('strategy.strategy_twap.text.conditions_not_empty_required')
          }}<b>{{ $t('strategy.strategy_twap.text.satisfy_same_time') }}</b
          >{{ $t('strategy.strategy_twap.text.just_start_relationship') }} <br /><b>{{
            $t('strategy.strategy_twap.text.example')
          }}</b
          >{{
            $t(
              'strategy.strategy_twap.text.setting_1_hour_2100_price_drops_2100_30_minutes_continue_wait_price_still_2200',
            )
          }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b style="display: block; margin-bottom: 4px">{{
            $t('strategy.strategy_twap.text.comparison_order_splitting_modes')
          }}</b>
          <b>{{ $t('strategy.strategy_twap.text.fixed_times') }}</b>
          <br />• <b>{{ $t('strategy.strategy_twap.text.logic') }}</b
          >{{
            $t(
              'strategy.strategy_twap.text.user_specifies_total_odd_number_n_system_calculates_single_amount_total_amount_n',
            )
          }}
          <br />• <b>{{ $t('strategy.strategy_twap.text.implement') }}</b
          >{{
            $t(
              'strategy.strategy_twap.text.first_n_1_orders_strictly_implement_fixed_amount_rounded_down',
            )
          }}<b>{{ $t('strategy.strategy_twap.text.last_order') }}</b
          >{{
            $t(
              'strategy.strategy_twap.text.responsible_cleaning_up_buying_previous_scrap_amounts_caused_rounding_ensure_total_amount_reaches_target',
            )
          }}
          <br /><br />
          <b>{{ $t('strategy.strategy_twap.text.smart_split') }}</b>
          <br />• <b>{{ $t('strategy.strategy_twap.text.logic') }}</b
          >{{ $t('strategy.strategy_twap.text.system_based_exchange_s')
          }}<b>{{ $t('strategy.strategy_twap.text.minimum_order_limit') }}</b
          >{{
            $t(
              'strategy.strategy_twap.text.such_5u_0_001_btc_calculate_minimum_feasible_amount_single_transaction',
            )
          }}
          <br />• <b>{{ $t('strategy.strategy_twap.text.implement') }}</b
          >{{
            $t(
              'strategy.strategy_twap.text.only_orders_minimum_amount_issued_time_interval_dynamically_calculated_based_remaining_time_pursue',
            )
          }}<b>{{ $t('strategy.strategy_twap.text.maximized_split_fineness') }}</b
          >{{
            $t(
              'strategy.strategy_twap.text.ultimate_temporal_smoothness_suitable_small_medium_sized_funds_slowly_accumulate_funds_long_period_time',
            )
          }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b style="display: block; margin-bottom: 4px">{{
            $t('strategy.strategy_twap.text.double_ledger_mechanism')
          }}</b>
          • <b>{{ $t('strategy.strategy_twap.text.theoretical_ledger') }}</b
          >{{
            $t(
              'strategy.strategy_twap.text.withhold_launch_automatically_recover_unfinished_transactions_prevent_overage',
            )
          }}
          <br />• <b>{{ $t('strategy.strategy_twap.text.real_ledger') }}</b
          >{{
            $t(
              'strategy.strategy_twap.text.record_actual_transaction_real_average_price_closing_orders_end_period',
            )
          }}
          <br />• {{ $t('strategy.strategy_twap.text.insufficient_funds_continue_tail_note') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b style="display: block; margin-bottom: 4px">{{
            $t('strategy.strategy_twap.text.time_randomization_mechanism')
          }}</b>
          • <b>{{ $t('strategy.strategy_twap.text.scope') }}</b
          >{{ $t('strategy.strategy_twap.text.scope_non_smart_split_only') }}<br />
          • <b>{{ $t('strategy.strategy_twap.text.algorithm') }}</b
          >{{ $t('strategy.strategy_twap.text.algorithm_random_window_around_base_interval')
          }}<br />
          • <b>{{ $t('strategy.strategy_twap.text.purpose') }}</b
          >{{
            $t('strategy.strategy_twap.text.purpose_reduce_pattern_recognition_and_front_running')
          }}
        </div>
      </InfoIcon>
    </div>

    <div class="twap-trigger-rows-wrap">
      <!-- Row 1: 市场类型 & 价格激活 -->
      <div class="form-row order-entry-aligned-row">
        <div class="form-item-group">
          <label>{{ $t('strategy.strategy_twap.text.market_type') }}</label>
          <div class="segmented-control market-type-control" :class="lockClass('marketType')">
            <input
              autocomplete="off"
              type="radio"
              id="futures"
              value="FUTURES"
              :checked="marketType === 'FUTURES'"
              @change="update('marketType', 'FUTURES')"
              :disabled="isLocked('marketType')"
            /><label for="futures">{{ $t('strategy.strategy_twap.text.futures') }}</label>
            <input
              autocomplete="off"
              type="radio"
              id="spot"
              value="SPOT"
              :checked="marketType === 'SPOT'"
              @change="update('marketType', 'SPOT')"
              :disabled="isLocked('marketType')"
            /><label for="spot">{{ $t('strategy.strategy_twap.text.spot_goods') }}</label>
            <template v-if="predictionMarketEnabled">
              <input
                autocomplete="off"
                type="radio"
                id="twap_pm"
                value="PM"
                :checked="marketType === 'PM'"
                @change="update('marketType', 'PM')"
                :disabled="isLocked('marketType')"
              />
              <label for="twap_pm">{{ $t('ui.app.text.sidebar_prediction_markets') }}</label>
            </template>
          </div>
        </div>

        <div class="form-item-group">
          <label>{{ $t('strategy.strategy_twap.text.price_trigger_2_optional') }}</label>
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
                @input="pmHandleTriggerPriceInput"
                @blur="pmNormalizeTriggerPriceBlur"
                :placeholder="$t('strategy.strategy_twap.placeholder.default_is_immediate')"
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
                :placeholder="$t('strategy.strategy_twap.placeholder.default_is_immediate')"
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
              @click="twapTogglePmTriggerPriceType"
            >
              {{ twapPmTriggerPriceTypeLabel }}
            </button>
          </div>
        </div>
      </div>

      <!-- Row 2: 仓位/操作+方向 & 延迟启动 -->
      <div class="form-row order-entry-aligned-row">
        <div class="form-item-group">
          <template v-if="isPredictionMarket">
            <div class="split-labels-row twap-pm-split-labels">
              <label class="flex-1">{{ $t('ui.app.text.prediction_markets_direction_label') }}</label>
              <label class="flex-1">{{ $t('ui.app.text.prediction_markets_outcome_label') }}</label>
            </div>
            <div class="split-inputs-row twap-pm-split-row">
              <div class="segmented-control pm-direction-control flex-1" :class="lockClass('futuresSide')">
                <input
                  autocomplete="off"
                  type="radio"
                  id="twapPmBuy"
                  value="BUY"
                  :checked="futuresSide === 'BUY'"
                  @change="update('futuresSide', 'BUY')"
                  :disabled="isLocked('futuresSide')"
                /><label for="twapPmBuy">{{ $t('ui.app.text.prediction_markets_side_buy') }}</label>
                <input
                  autocomplete="off"
                  type="radio"
                  id="twapPmSell"
                  value="SELL"
                  :checked="futuresSide === 'SELL'"
                  @change="update('futuresSide', 'SELL')"
                  :disabled="isLocked('futuresSide')"
                /><label for="twapPmSell">{{ $t('ui.app.text.prediction_markets_side_sell') }}</label>
              </div>
              <div class="segmented-control pm-outcome-control flex-1 disabled-mode">
                <input autocomplete="off" type="radio" id="twapPmOutcomeYes" value="YES" :checked="pmForm.outcomeSide === 'YES'" disabled />
                <label for="twapPmOutcomeYes">{{ pmOutcomeLabels.left }}</label>
                <input autocomplete="off" type="radio" id="twapPmOutcomeNo" value="NO" :checked="pmForm.outcomeSide === 'NO'" disabled />
                <label for="twapPmOutcomeNo">{{ pmOutcomeLabels.right }}</label>
              </div>
            </div>
          </template>
          <template v-else-if="marketType === 'FUTURES'">
            <div class="twap-row-two-left order-entry-aligned-fields">
              <div class="twap-row-two-left__item order-entry-field">
                <label>{{ $t('strategy.strategy_twap.text.position') }}</label>
                <div class="segmented-control" :class="lockClass('futuresAction')">
                  <input
                    autocomplete="off"
                    type="radio"
                    id="fOpen"
                    value="OPEN"
                    :checked="futuresAction === 'OPEN'"
                    @change="twapHandleFuturesActionChange('OPEN')"
                    :disabled="isLocked('futuresAction')"
                  /><label for="fOpen">{{ $t('strategy.strategy_twap.text.open_a_position') }}</label>
                  <input
                    autocomplete="off"
                    type="radio"
                    id="fClose"
                    value="CLOSE"
                    :checked="futuresAction === 'CLOSE'"
                    @change="twapHandleFuturesActionChange('CLOSE')"
                    :disabled="isLocked('futuresAction')"
                  /><label for="fClose">{{ $t('strategy.strategy_twap.text.close_position') }}</label>
                </div>
              </div>
              <div class="twap-row-two-left__item order-entry-field">
                <label>{{ $t('strategy.strategy_twap.text.direction') }}</label>
                <div class="segmented-control" :class="lockClass('futuresSide')">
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
                        ? $t('strategy.strategy_twap.text.open_long')
                        : $t('strategy.strategy_twap.text.empty')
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
                        ? $t('strategy.strategy_twap.text.open_short')
                        : $t('strategy.strategy_twap.text.pinduo')
                    }}</span>
                  </label>
                </div>
              </div>
            </div>
          </template>
          <template v-else>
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
                $t('strategy.strategy_twap.text.buy')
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
                $t('strategy.strategy_twap.text.sell')
              }}</label>
            </div>
          </template>
        </div>

        <div class="form-item-group">
          <div class="label-row">
            <label>{{ $t('strategy.strategy_twap.text.delayed_start_2_optional') }}</label
            ><span class="input-hint-text" ref="twapTimeHintRef">{{ twapStartTimeHint }}</span>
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
                {{ $t('strategy.strategy_twap.text.hour') }}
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
              /><span class="suffix">{{ $t('strategy.strategy_twap.text.point') }}</span>
            </div>
          </div>
        </div>
      </div>
      <div class="dashed-outline twap-trigger-outline"></div>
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
                @click="twapRefreshPmPositionShares"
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
          <label>{{ $t('strategy.strategy_twap.text.trading_pair') }}</label>
          <RefreshBtn
            @click="emit('refreshPosition')"
            :title="$t('strategy.strategy_twap.tooltip.refresh_positions')"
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
          <label>{{ $t('strategy.strategy_twap.text.order_mode') }}</label>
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
          <label for="om_quote">{{ $t('strategy.strategy_twap.text.by_amount_u') }}</label>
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
              : $t('strategy.strategy_twap.text.by_currency_amount')
          }}</label>
        </div>
      </div>
    </div>

    <!-- Row 3: 执行逻辑 & 数量 -->
    <div class="form-row twap-execution-row">
      <div class="split-labels-row twap-triple-select-labels">
        <label>{{ $t('strategy.strategy_twap.text.single_execution_method') }}</label>
        <label>{{ $t('strategy.strategy_twap.text.insufficient_funds_behavior') }}</label>
        <label>{{ $t('strategy.strategy_twap.text.tail_mode_with_question') }}</label>
      </div>
      <div class="label-row">
        <label>{{
          isPredictionMarket
            ? orderMode === 'BY_QUOTE'
              ? $t('ui.app.text.prediction_markets_amount_label')
              : $t('ui.app.text.prediction_markets_total_amount_shares_label')
            : orderMode === 'BY_QUOTE'
            ? $t('strategy.strategy_twap.text.total_order_amount_u')
            : $t('strategy.strategy_twap.text.total_order_quantity')
        }}</label>
        <SpotSellAccountHint
          :exchange-id="selectedAccount"
          :market-type="marketType"
          :side="spotSide"
          :order-mode="orderMode"
        />
      </div>
      <div class="split-inputs-row twap-triple-select-row">
        <div
          class="custom-select-wrapper"
          :class="[lockClass('twapExecutionType'), { 'disabled-mode': isPredictionMarket }]"
        >
          <CustomSelect
            :modelValue="isPredictionMarket ? 'MARKET' : twapExecutionType"
            @update:modelValue="(val) => !isPredictionMarket && update('twapExecutionType', val)"
            :options="isPredictionMarket ? pmLockedExecutionOptions : twapExecutionOptions"
            storage-key="twap_default_exec_type"
            :disabled="isPredictionMarket || isLocked('twapExecutionType')"
          />
        </div>
        <div class="custom-select-wrapper" :class="lockClass('twapInsufficientFundsBehavior')">
          <CustomSelect
            :modelValue="twapInsufficientFundsBehavior || 'STOP'"
            @update:modelValue="twapApplyInsufficientFundsBehavior"
            :options="twapInsufficientFundsBehaviorOptions"
            storage-key="twap_default_insufficient_funds_behavior"
            :disabled="isLocked('twapInsufficientFundsBehavior')"
          />
        </div>
        <div class="custom-select-wrapper" :class="lockClass('twapTailMode')">
          <CustomSelect
            :modelValue="twapTailMode"
            @update:modelValue="(val) => update('twapTailMode', val)"
            :options="twapTailModeOptions"
            storage-key="twap_default_tail_mode"
            :disabled="isLocked('twapTailMode')"
          />
        </div>
      </div>
      <div class="input-wrapper" :class="[{ 'suffix-input': twapShowMaxButton }, lockClass('amount')]">
        <OkxMarginModeButton />
        <input
          autocomplete="off"
          v-number-input
          min="0"
          type="number"
          :value="amount"
          @input="update('amount', $event.target.value)"
          @keydown.tab="handlePositionDataAmountTab($event, () => emit('handleAmountTab'))"
          :placeholder="twapAmountPlaceholder"
          class="no-border"
          :disabled="isLocked('amount')"
          :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
        />
        <span
          v-if="twapShowMaxButton && !isLocked('amount')"
          class="max-btn"
          @click="isPredictionMarket ? twapFillPmMaxShares() : emit('fillMax')"
          >MAX</span
        >
        <GetPositionDataButton
          v-if="mode !== 'EMBEDDED' && !isPredictionMarket && showTwapAmountSlider && !isLocked('amount')"
          :account-id="selectedAccount"
          :market-type="marketType"
        />
      </div>
    </div>

    <!-- Row 4: 生效时长 & 分批次数(含滑块) -->
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <div class="label-row">
          <label>{{ $t('strategy.strategy_twap.text.effective_duration') }}</label
          ><span class="input-hint-text" ref="twapEndTimeHintRef">{{ twapEndTimeHint }}</span>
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
              {{ $t('strategy.strategy_twap.text.hour') }}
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
            /><span class="suffix">{{ $t('strategy.strategy_twap.text.point') }}</span>
          </div>
        </div>
        <div class="quick-time-selectors">
          <button
            @click="!isLocked('duration') && emit('setQuickDuration', 'US_STOCK_PREMARKET')"
            :disabled="isLocked('duration')"
          >
            {{ $t('strategy.strategy_twap.text.us_stock_premarket') }}
          </button>
          <button
            @click="!isLocked('duration') && emit('setQuickDuration', 'US_STOCK_OPEN')"
            :disabled="isLocked('duration')"
          >
            {{ $t('strategy.strategy_twap.text.us_stock_open') }}
          </button>
          <button
            @click="!isLocked('duration') && emit('setQuickDuration', 'US_STOCK_CLOSE')"
            :disabled="isLocked('duration')"
          >
            {{ $t('strategy.strategy_twap.text.us_stock_close') }}
          </button>
          <button
            @click="!isLocked('duration') && emit('setQuickDuration', 'US_FUTURES_OPEN')"
            :disabled="isLocked('duration')"
          >
            {{ $t('strategy.strategy_twap.text.us_futures_open') }}
          </button>
        </div>
      </div>

      <!-- 右侧：分批次数 (使用组件) -->
      <div class="form-item-group">
        <template v-if="showTwapAmountSlider">
          <div
            class="label-row"
            :class="{ 'twap-manual-label-grid twap-manual-label-grid-slider': !twapEffectiveSmartSplit }"
          >
            <div class="twap-amount-slider-label-slot">
              <AmountSlider
                v-if="!isLocked('amount')"
                v-model="twapSliderValue"
                @change="twapHandleSliderChange"
                :snap-nodes="[0, 25, 33, 50, 66, 75, 100]"
              />
            </div>
          </div>

          <div
            class="split-row twap-smart-split-row"
            :class="{ 'twap-manual-three-cols': !twapEffectiveSmartSplit }"
          >
            <div class="smart-btn-wrapper">
              <FloatingTooltip
                placement="top"
                align="center"
                :disabled="!twapEffectiveSmartSplit"
                trigger-class="smart-tooltip-trigger"
                tooltip-class="smart-floating-tooltip"
              >
                <button
                  class="smart-btn smart-btn-unified smart-split-mode-btn"
                  :class="[
                    {
                      active: twapEffectiveSmartSplit,
                      'twap-pm-fixed-split-locked': twapLocksFixedSplit,
                    },
                    lockClass('isSmartSplit'),
                  ]"
                  @click="twapHandleSmartToggle"
                  :disabled="
                    twapLocksFixedSplit || isLocked('isSmartSplit')
                  "
                >
                  <template v-if="twapEffectiveSmartSplit">
                    {{ $t('strategy.strategy_twap.text.smart_order_splitting') }}
                  </template>
                  <span v-else-if="twapShowFixedSplitInterval" class="smart-btn-fixed-interval">
                    <span class="smart-btn-fixed-interval-title">
                      {{ $t('strategy.strategy_twap.text.fixed_split_interval_title') }}
                    </span>
                    <span class="smart-btn-fixed-interval-value">{{ twapFixedSplitIntervalText }}</span>
                  </span>
                  <template v-else>
                    {{ $t('strategy.strategy_twap.text.fixed_order_splitting') }}
                  </template>
                </button>
                <template #content>
                  {{ $t('strategy.strategy_twap.text.logic_only_place_single_minimum_limit_time')
                  }}<br />{{
                    $t('strategy.strategy_twap.text.calculate_intervals_real_time_based_margin')
                  }}<br />{{ $t('strategy.strategy_twap.text.pursuing_ultimate_smoothness') }}
                </template>
              </FloatingTooltip>
            </div>
            <div
              class="input-wrapper split-input"
              :class="[
                 { disabled: twapEffectiveSmartSplit, 'suffix-input': !twapEffectiveSmartSplit },
                lockClass('orderCount'),
              ]"
            >
              <input
                autocomplete="off"
                type="text"
                inputmode="numeric"
                pattern="[0-9]*"
                :value="
                  twapEffectiveSmartSplit ? $t('strategy.strategy_twap.text.is_smart_split_2') : orderCount
                "
                @input="twapHandleOrderCountInput"
                @keydown="twapBlockNonIntegerKeys"
                :placeholder="
                  twapEffectiveSmartSplit
                    ? $t('strategy.strategy_twap.text.is_smart_split')
                    : $t('strategy.strategy_twap.text.number_batches_eg_10')
                "
                :disabled="twapEffectiveSmartSplit || isLocked('orderCount')"
                class="no-border"
              />
              <span v-if="!twapEffectiveSmartSplit" class="suffix">{{
                $t('strategy.strategy_twap.text.batch_count_suffix')
              }}</span>
            </div>
            <div
              v-if="!twapEffectiveSmartSplit"
              class="input-wrapper split-input suffix-input twap-randomization-input"
              :class="[
                lockClass('randomization'),
                { 'twap-randomization-empty': !twapHasRandomizationValue },
              ]"
              @mousedown.prevent="twapSelectRandomizationValue"
            >
              <span v-if="twapHasRandomizationValue" class="twap-randomization-prefix">{{
                $t('strategy.strategy_twap.text.randomization_range_prefix')
              }}</span>
              <input
                autocomplete="off"
                type="text"
                inputmode="numeric"
                maxlength="3"
                :value="randomization"
                @input="twapHandleRandomizationInput"
                @keydown="twapBlockRandomizationKeys"
                :placeholder="
                  !twapHasRandomizationValue ? $t('strategy.strategy_twap.placeholder.none') : ''
                "
                :disabled="isLocked('randomization')"
                class="no-border"
              />
              <span v-if="twapHasRandomizationValue" class="suffix">%</span>
            </div>
          </div>
        </template>

        <template v-else>
          <div
            class="label-row"
            :class="{ 'twap-manual-label-grid twap-manual-label-grid-main': !twapEffectiveSmartSplit }"
          >
            <label>{{ $t('strategy.strategy_twap.text.number_of_batches') }}</label>
            <label v-if="!twapEffectiveSmartSplit" class="twap-randomization-label">
              {{ $t('strategy.strategy_twap.text.randomization_label') }}
            </label>
          </div>
          <div
            class="split-row twap-smart-split-row"
            :class="{ 'twap-manual-three-cols': !twapEffectiveSmartSplit }"
          >
            <div class="smart-btn-wrapper">
              <FloatingTooltip
                placement="top"
                align="center"
                :disabled="!twapEffectiveSmartSplit"
                trigger-class="smart-tooltip-trigger"
                tooltip-class="smart-floating-tooltip"
              >
                <button
                  class="smart-btn smart-btn-unified smart-split-mode-btn"
                  :class="[
                    {
                      active: twapEffectiveSmartSplit,
                      'twap-pm-fixed-split-locked': twapLocksFixedSplit,
                    },
                    lockClass('isSmartSplit'),
                  ]"
                  @click="twapHandleSmartToggle"
                  :disabled="
                    twapLocksFixedSplit || isLocked('isSmartSplit')
                  "
                >
                  <template v-if="twapEffectiveSmartSplit">
                    {{ $t('strategy.strategy_twap.text.smart_order_splitting') }}
                  </template>
                  <span v-else-if="twapShowFixedSplitInterval" class="smart-btn-fixed-interval">
                    <span class="smart-btn-fixed-interval-title">
                      {{ $t('strategy.strategy_twap.text.fixed_split_interval_title') }}
                    </span>
                    <span class="smart-btn-fixed-interval-value">{{ twapFixedSplitIntervalText }}</span>
                  </span>
                  <template v-else>
                    {{ $t('strategy.strategy_twap.text.fixed_order_splitting') }}
                  </template>
                </button>
                <template #content>
                  {{ $t('strategy.strategy_twap.text.logic_only_place_single_minimum_limit_time')
                  }}<br />{{
                    $t('strategy.strategy_twap.text.calculate_intervals_real_time_based_margin')
                  }}<br />{{ $t('strategy.strategy_twap.text.pursuing_ultimate_smoothness') }}
                </template>
              </FloatingTooltip>
            </div>
            <div
              class="input-wrapper split-input"
              :class="[
                { disabled: twapEffectiveSmartSplit, 'suffix-input': !twapEffectiveSmartSplit },
                lockClass('orderCount'),
              ]"
            >
              <input
                autocomplete="off"
                type="text"
                inputmode="numeric"
                pattern="[0-9]*"
                :value="
                  twapEffectiveSmartSplit ? $t('strategy.strategy_twap.text.is_smart_split_2') : orderCount
                "
                @input="(e) => !twapEffectiveSmartSplit && twapHandleOrderCountInput(e)"
                @keydown="!twapEffectiveSmartSplit && twapBlockNonIntegerKeys($event)"
                :placeholder="!twapEffectiveSmartSplit ? (isFetchingPos ? '...' : '') : ''"
                :disabled="twapEffectiveSmartSplit || isLocked('orderCount')"
                class="no-border"
              />
              <span v-if="!twapEffectiveSmartSplit" class="suffix">{{
                $t('strategy.strategy_twap.text.batch_count_suffix')
              }}</span>
            </div>
            <div
              v-if="!twapEffectiveSmartSplit"
              class="input-wrapper split-input suffix-input twap-randomization-input"
              :class="[
                lockClass('randomization'),
                { 'twap-randomization-empty': !twapHasRandomizationValue },
              ]"
              @mousedown.prevent="twapSelectRandomizationValue"
            >
              <span v-if="twapHasRandomizationValue" class="twap-randomization-prefix">{{
                $t('strategy.strategy_twap.text.randomization_range_prefix')
              }}</span>
              <input
                autocomplete="off"
                type="text"
                inputmode="numeric"
                maxlength="3"
                :value="randomization"
                @input="twapHandleRandomizationInput"
                @keydown="twapBlockRandomizationKeys"
                :placeholder="
                  !twapHasRandomizationValue ? $t('strategy.strategy_twap.placeholder.none') : ''
                "
                :disabled="isLocked('randomization')"
                class="no-border"
              />
              <span v-if="twapHasRandomizationValue" class="suffix">%</span>
            </div>
          </div>
        </template>

        <GuardedActionButton
          :button-class="['action-btn', 'attached-btn', twapButtonClass]"
          :disabled="isSubmitting || effectiveHyperliquidSubmitBlocked || Boolean(submitBlockedReason)"
          :disabled-reason="submitBlockedReason"
          @click="emit('submitTask')"
        >
          {{
            effectiveHyperliquidSubmitBlocked
              ? $t('ui.app.text.hyperliquid_trade_pair_confirm_first')
              : mode === 'EMBEDDED'
              ? $t('strategy.strategy_twap.text.confirm_configuration')
              : isSubmitting
                ? $t('strategy.strategy_twap.text.is_submitting')
                : $t('strategy.strategy_twap.text.start_twap')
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
  --twap-manual-gap: 8px;
  /* 手动微调参数：仅影响未激活时按钮宽度；可改成 -1px / +1px 等 */
  --twap-manual-btn-adjust: -6px;
  --twap-manual-btn-width: calc(
    (100% - (var(--twap-manual-gap) * 2)) / 3 + var(--twap-manual-btn-adjust)
  );
  --twap-manual-input-width: calc(
    (100% - (var(--twap-manual-gap) * 2) - var(--twap-manual-btn-width)) / 2
  );
}
.form-row {
  gap: 20px;
  align-items: flex-end;
  margin-bottom: 12px;
}
.twap-trigger-rows-wrap {
  --twap-row-gap: 20px;
  --twap-row-gap-base-y: 20px;
  --twap-row2-offset-y: 0px;
  /* 仅作用于虚线框本身，不再通过容器 padding/margin 影响控件布局 */
  --twap-dashed-top: -8px;
  --twap-dashed-right: -8px;
  --twap-dashed-left: calc(50% + (var(--twap-row-gap) / 2) - 8px);
  position: relative;
  padding: 0;
  margin-left: 0;
  width: 100%;
  margin-bottom: 20px;
}
.twap-trigger-rows-wrap .form-row {
  position: relative;
  z-index: 1;
}
.twap-trigger-rows-wrap .form-row:first-of-type {
  margin-bottom: max(0px, calc(var(--twap-row-gap-base-y) - var(--twap-row2-offset-y)));
}
.twap-trigger-rows-wrap .form-row:last-of-type {
  margin-bottom: 0;
}
.twap-row-two-left {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  column-gap: 8px;
  width: 100%;
}
.twap-row-two-left__item {
  min-width: 0;
}
.twap-row-two-left__item > label {
  display: block;
}
.twap-pm-split-labels {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 8px;
  width: 100%;
}
.twap-pm-split-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 8px;
}
.twap-pm-split-labels > label,
.twap-pm-split-row > .segmented-control {
  min-width: 0;
}
.twap-pm-split-row > .segmented-control {
  width: 100%;
}
.pm-trigger-input-wrapper .real-input {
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
.twap-trigger-outline {
  top: var(--twap-dashed-top);
  right: var(--twap-dashed-right);
  bottom: var(--order-entry-outline-bottom);
  left: var(--twap-dashed-left);
  z-index: 0;
}
.trigger-delay-row .input-wrapper {
  flex: 1;
  min-width: 0;
  width: auto;
}
.twap-smart-split-row .smart-btn-wrapper {
  flex: 1;
  min-width: 0;
}
.twap-smart-split-row .split-input {
  flex: 2;
  min-width: 0;
}
.form-row.twap-execution-row {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  row-gap: 4px;
  align-items: start;
}
.twap-execution-row > .twap-triple-select-labels,
.twap-execution-row > .label-row {
  height: auto;
  min-height: 18px;
  margin-bottom: 0;
  align-items: end;
  align-self: end;
}
.twap-execution-row label {
  min-width: 0;
  line-height: 18px;
  overflow-wrap: anywhere;
}
.twap-triple-select-labels,
.twap-triple-select-row {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
.twap-triple-select-row > * {
  min-width: 0;
}
.twap-triple-select-row :deep(.custom-select-trigger) {
  padding: 0 5px;
}
.twap-triple-select-row :deep(.trigger-text) {
  flex: 1;
  min-width: 0;
}
.twap-triple-select-row :deep(.custom-select-trigger .arrow) {
  margin-left: 3px;
}
.twap-smart-split-row.twap-manual-three-cols {
  display: grid;
  grid-template-columns: var(--twap-manual-btn-width) var(--twap-manual-input-width) var(
      --twap-manual-input-width
    );
  column-gap: var(--twap-manual-gap);
}
.twap-smart-split-row.twap-manual-three-cols .smart-btn-wrapper,
.twap-smart-split-row.twap-manual-three-cols .split-input {
  width: 100%;
  min-width: 0;
}
.twap-pm-fixed-split-locked {
  cursor: not-allowed !important;
  opacity: 0.6;
}
.twap-pm-fixed-split-locked:hover,
.twap-pm-fixed-split-locked:focus-visible {
  border-color: var(--accent-gold) !important;
  color: var(--accent-gold) !important;
}
.twap-randomization-label {
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1;
}
.twap-randomization-input {
  gap: 6px;
}
.twap-randomization-input .no-border {
  text-align: right;
}
.twap-randomization-input.twap-randomization-empty {
  justify-content: center;
  gap: 0;
  padding-right: 12px;
}
.twap-randomization-input.twap-randomization-empty .no-border {
  text-align: center;
}
.twap-randomization-prefix {
  color: var(--text-tertiary);
  font-size: 12px;
  line-height: 1;
  flex-shrink: 0;
  margin-left: -4px;
  user-select: none;
  pointer-events: none;
}
.twap-randomization-input .suffix {
  margin-left: 3px;
}
.twap-amount-slider-label-slot {
  width: 100%;
  min-width: 0;
  height: 16px;
}
.twap-manual-label-grid {
  display: grid;
  grid-template-columns: var(--twap-manual-btn-width) var(--twap-manual-input-width) var(
      --twap-manual-input-width
    );
  column-gap: var(--twap-manual-gap);
  align-items: center;
  justify-content: initial;
}
.twap-manual-label-grid-slider > :first-child {
  grid-column: 1 / -1;
  min-width: 0;
}
.twap-manual-label-grid-main > :first-child {
  grid-column: 1;
  min-width: 0;
}
.twap-manual-label-grid .twap-randomization-label {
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
