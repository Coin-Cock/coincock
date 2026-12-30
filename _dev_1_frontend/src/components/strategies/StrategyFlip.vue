<!-- src/components/strategies/StrategyFlip.vue -->
<script setup>
import OkxMarginModeButton from '@/components/shared/OkxMarginModeButton.vue'
import GetPositionDataButton, { handlePositionDataAmountTab } from '@/components/strategies/shared/GetPositionDataButton.vue'
import { tGlobal } from '@/i18n'
import { computed, ref, watch } from 'vue'
import AmountSlider from '@/components/shared/AmountSlider.vue'
import BaseAmountTemporaryUnlockButton from '@/components/shared/BaseAmountTemporaryUnlockButton.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import HyperliquidHip3SymbolBadge from '@/components/shared/HyperliquidHip3SymbolBadge.vue'
import TradePairSymbolInput from '@/components/shared/TradePairSymbolInput.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import { useLockControl } from '@/composables/shared/useLockControl'
import { useHyperliquidTradePairSubmitBlocked } from '@/composables/hyperliquid/useHyperliquidTradePairSelection'
import { resolveMarketRuleExchangeId } from '@/composables/market/marketRuleConstraints'
import { calculateFlipStopLoss, resolveFlipEstimatePrice } from './flip/flipLossEstimate'
import {
  alertSubmitBlockReason,
  resolveFirstSubmitBlockReason,
} from '@/utils/submitValidation'

const props = defineProps({
  futuresSide: String,
  futuresAction: String,
  triggerPrice: [Number, String],
  triggerCondition: String,
  symbol: String,
  suggestedSymbol: String,
  quoteCurrency: String,
  orderMode: String,
  amount: [Number, String],
  openExecutionMethod: String,
  forwardTakeProfitPrice: [Number, String],
  forwardBeMethod: { type: String, default: 'NONE' },
  forwardBeRoi: { type: [Number, String], default: 2.0 },
  stopLossPrice: [Number, String],
  stopLossExecutionMethod: String,
  flipMode: String,
  reverseExecutionMethod: String,
  reverseRatio: [Number, String],
  reverseBeMethod: { type: String, default: 'NONE' },
  reverseBeRoi: { type: [Number, String], default: 2.0 },
  reverseTakeProfitPrice: [Number, String],
  reverseStopMethod: { type: String, default: 'NONE' },
  reverseStopPrice: { type: [Number, String], default: '' },
  isSubmitting: Boolean,
  mode: { type: String, default: 'STANDALONE' },
  maxPosition: { type: [Number, String], default: 0 },
  amountPlaceholder: { type: [Number, String], default: null },
  selectedAccount: String,
  showMaxBtn: Boolean,
  isFetchingPos: Boolean,
  lockedFields: { type: Array, default: () => [] },
  currentPriceRef: { type: [Number, String], default: 0 },
  stepSize: { type: [Number, String], default: 0 },
  minNotional: { type: [Number, String], default: 0 },
  submitBlockedReason: { type: String, default: '' },
})

const emit = defineEmits([
  'update:futuresSide', 'update:futuresAction', 'update:triggerPrice', 'toggleTriggerCondition',
  'update:symbol', 'update:quoteCurrency', 'handleTabComplete', 'toggleQuote', 'update:orderMode', 'update:amount',
  'update:openExecutionMethod', 'update:forwardTakeProfitPrice', 'update:forwardBeMethod', 'update:forwardBeRoi',
  'update:stopLossPrice', 'update:stopLossExecutionMethod', 'update:flipMode', 'update:reverseExecutionMethod',
  'update:reverseRatio', 'update:reverseBeMethod', 'update:reverseBeRoi', 'update:reverseTakeProfitPrice', 'update:reverseStopMethod',
  'update:reverseStopPrice', 'submitTask', 'refreshPosition', 'fillMax', 'handleAmountTab',
])

const update = (key, value) => emit(`update:${key}`, value)
const { isLocked, lockClass } = useLockControl(props)
const hyperliquidSubmitBlocked = useHyperliquidTradePairSubmitBlocked()
const isOpenMode = computed(() => String(props.futuresAction || 'OPEN').trim().toUpperCase() !== 'CLOSE')
const flipSliderValue = ref(0)
const flipIsSliderDragging = ref(false)
const FLIP_SLIDER_NODES = [0, 25, 33, 50, 66, 75, 100]

const toggleExecMethod = (field, current) => {
  if (isLocked(field)) return
  update(field, String(current || 'MARKET').trim().toUpperCase() === 'MARKET' ? 'CHASE' : 'MARKET')
}

watch(() => props.flipMode, (value) => {
  if (value) localStorage.setItem('flip_mode', value)
})

const buildMethodOptions = (noneKey) => [
  { value: 'NONE', label: tGlobal(noneKey) },
  { value: 'MARKET_MONITOR', label: tGlobal('strategy.strategy_flip.label.local_monitoring_tracking_market_price_stop_loss') },
  { value: 'CHASE_MONITOR', label: tGlobal('strategy.strategy_flip.label.local_monitoring_tracking_orders_stopping_losses') },
  { value: 'MARKET_EXCHANGE', label: tGlobal('strategy.strategy_flip.label.exchange_direct_market_price_loss') },
  { value: 'MARKET_NORMAL', label: tGlobal('strategy.strategy_flip.label.local_monitoring_ordinary_market_price_stop_loss') },
  { value: 'CHASE_NORMAL', label: tGlobal('strategy.strategy_flip.label.local_monitoring_ordinary_order_chasing_stop_loss') },
]
const forwardBeMethodOptions = computed(() => buildMethodOptions('strategy.strategy_flip.label.forward_no_capital_guarantee'))
const reverseBeMethodOptions = computed(() => buildMethodOptions('strategy.strategy_flip.label.reverse_no_capital_guarantee'))
const reverseStopMethodOptions = computed(() => buildMethodOptions('strategy.strategy_flip.label.reverse_no_stop_loss'))

const estimatedLossHtml = computed(() => {
  const currentPrice = parseFloat(props.currentPriceRef) || 0
  const triggerPrice = parseFloat(props.triggerPrice) || 0
  const price = resolveFlipEstimatePrice({ currentPrice, triggerPrice, triggerCondition: props.triggerCondition })
  const stopLossPrice = parseFloat(props.stopLossPrice) || 0
  const inputAmount = parseFloat(props.amount) || 0
  const stepSize = parseFloat(props.stepSize) || 0
  const minNotional = parseFloat(props.minNotional) || 0
  if (price <= 0 || stopLossPrice <= 0 || inputAmount <= 0) return ''
  const loss = calculateFlipStopLoss({
    exchangeId: resolveMarketRuleExchangeId(props.selectedAccount),
    futuresAction: props.futuresAction,
    stepSize,
    minNotional,
    price,
    stopLossPrice,
    amount: inputAmount,
    orderMode: props.orderMode,
  })
  if (loss === null) return ''
  return tGlobal('strategy.strategy_flip.text.estimated_loss_stop_loss_param0_u', { p0: loss.toFixed(2) })
})

const FLIP_REVERSE_OUTLINE_BASE = Object.freeze({
  viewBoxWidth: 1000,
  viewBoxHeight: 100,
  topHorizontalY: 2,
  rightVerticalX: 998,
  notchHorizontalY: 70,
  notchVerticalX: 482,
  bottomHorizontalY: 98,
  leftVerticalX: 2,
})

const FLIP_REVERSE_OUTLINE_OFFSET = Object.freeze({
  // 横线改上下：正数向下，负数向上
  topHorizontalY: -2.5,
  notchHorizontalY: -5,
  bottomHorizontalY: 1,
  // 竖线改左右：正数向右，负数向左
  rightVerticalX: 2,
  notchVerticalX: 10,
  leftVerticalX: -4,
})

const FLIP_REVERSE_OUTLINE_RADIUS = Object.freeze({
  topLeft: 6,
  topRight: 6,
  rightElbow: 6,
  notchTop: 6,
  notchBottom: 6,
  bottomLeft: 6,
})

const flipReverseOutlineViewBox = `${FLIP_REVERSE_OUTLINE_BASE.viewBoxWidth} ${FLIP_REVERSE_OUTLINE_BASE.viewBoxHeight}`
const clampOutlineRadius = (radius, segmentA, segmentB) => {
  const safeRadius = Number(radius) || 0
  return Math.max(0, Math.min(safeRadius, Math.abs(segmentA) / 2, Math.abs(segmentB) / 2))
}

const flipReverseOutlinePath = computed(() => {
  const topY = FLIP_REVERSE_OUTLINE_BASE.topHorizontalY + FLIP_REVERSE_OUTLINE_OFFSET.topHorizontalY
  const rightX = FLIP_REVERSE_OUTLINE_BASE.rightVerticalX + FLIP_REVERSE_OUTLINE_OFFSET.rightVerticalX
  const notchY = FLIP_REVERSE_OUTLINE_BASE.notchHorizontalY + FLIP_REVERSE_OUTLINE_OFFSET.notchHorizontalY
  const notchX = FLIP_REVERSE_OUTLINE_BASE.notchVerticalX + FLIP_REVERSE_OUTLINE_OFFSET.notchVerticalX
  const bottomY = FLIP_REVERSE_OUTLINE_BASE.bottomHorizontalY + FLIP_REVERSE_OUTLINE_OFFSET.bottomHorizontalY
  const leftX = FLIP_REVERSE_OUTLINE_BASE.leftVerticalX + FLIP_REVERSE_OUTLINE_OFFSET.leftVerticalX

  const topLeftRadius = clampOutlineRadius(FLIP_REVERSE_OUTLINE_RADIUS.topLeft, rightX - leftX, bottomY - topY)
  const topRightRadius = clampOutlineRadius(FLIP_REVERSE_OUTLINE_RADIUS.topRight, rightX - leftX, notchY - topY)
  const rightElbowRadius = clampOutlineRadius(FLIP_REVERSE_OUTLINE_RADIUS.rightElbow, rightX - notchX, notchY - topY)
  const notchTopRadius = clampOutlineRadius(FLIP_REVERSE_OUTLINE_RADIUS.notchTop, rightX - notchX, bottomY - notchY)
  const notchBottomRadius = clampOutlineRadius(FLIP_REVERSE_OUTLINE_RADIUS.notchBottom, rightX - notchX, bottomY - notchY)
  const bottomLeftRadius = clampOutlineRadius(FLIP_REVERSE_OUTLINE_RADIUS.bottomLeft, notchX - leftX, bottomY - topY)

  return [
    `M ${leftX + topLeftRadius} ${topY}`,
    `H ${rightX - topRightRadius}`,
    `Q ${rightX} ${topY} ${rightX} ${topY + topRightRadius}`,
    `V ${notchY - rightElbowRadius}`,
    `Q ${rightX} ${notchY} ${rightX - rightElbowRadius} ${notchY}`,
    `H ${notchX + notchTopRadius}`,
    `Q ${notchX} ${notchY} ${notchX} ${notchY + notchTopRadius}`,
    `V ${bottomY - notchBottomRadius}`,
    `Q ${notchX} ${bottomY} ${notchX - notchBottomRadius} ${bottomY}`,
    `H ${leftX + bottomLeftRadius}`,
    `Q ${leftX} ${bottomY} ${leftX} ${bottomY - bottomLeftRadius}`,
    `V ${topY + topLeftRadius}`,
    `Q ${leftX} ${topY} ${leftX + topLeftRadius} ${topY}`,
    'Z',
  ].join(' ')
})

const positive = (value) => {
  const parsed = Number(value)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : 0
}

const showFlipTakeoverAmountSlider = computed(() => {
  return !isOpenMode.value && props.orderMode === 'BY_BASE'
})

const flipHandleSliderChange = (pct) => {
  if (isLocked('amount')) return
  flipIsSliderDragging.value = true
  if (!props.maxPosition || parseFloat(props.maxPosition) <= 0) return

  const total = parseFloat(props.maxPosition)
  const target = total * (pct / 100)
  const valStr = target.toFixed(6).replace(/\.?0+$/, '')
  update('amount', valStr)

  setTimeout(() => {
    flipIsSliderDragging.value = false
  }, 100)
}

watch(
  () => props.amount,
  (newVal) => {
    if (flipIsSliderDragging.value) return
    if (!props.maxPosition || parseFloat(props.maxPosition) <= 0) {
      flipSliderValue.value = 0
      return
    }
    const amount = parseFloat(newVal) || 0
    const max = parseFloat(props.maxPosition)
    let pct = (amount / max) * 100
    pct = Math.max(0, Math.min(100, pct))
    flipSliderValue.value = pct
  },
)

watch(
  () => props.maxPosition,
  () => {
    if (!props.amount) flipSliderValue.value = 0
  },
)

const flipDirectionStopPriceReason = computed(() => {
  const triggerPrice = parseFloat(props.triggerPrice) || 0
  const stopLossPrice = positive(props.stopLossPrice)
  if (!(triggerPrice > 0) || !(stopLossPrice > 0)) return ''

  if (props.futuresSide === 'BUY' && stopLossPrice >= triggerPrice) {
    return tGlobal(
      'strategy.strategy_flip.dialog.logic_error_direction_stop_price_param0_lower_trigger_price_param1',
      { p0: stopLossPrice, p1: triggerPrice },
    )
  }
  if (props.futuresSide === 'SELL' && stopLossPrice <= triggerPrice) {
    return tGlobal(
      'strategy.strategy_flip.dialog.logic_error_direction_stop_price_param0_higher_trigger_price_param1',
      { p0: stopLossPrice, p1: triggerPrice },
    )
  }
  return ''
})

const flipSubmitBlockedReason = computed(() =>
  resolveFirstSubmitBlockReason([
    {
      valid: !props.submitBlockedReason,
      reason: props.submitBlockedReason,
    },
    {
      valid: Boolean(String(props.symbol || '').trim()),
      reason: tGlobal('strategy.strategy_view_flip.dialog.enter_trading_pair'),
    },
    {
      valid: !flipDirectionStopPriceReason.value,
      reason: flipDirectionStopPriceReason.value,
    },
    {
      valid: positive(props.amount) > 0,
      reason: tGlobal('strategy.strategy_view_flip.dialog.enter_valid_order_quantity'),
    },
    {
      valid: positive(props.stopLossPrice) > 0,
      reason: tGlobal('strategy.strategy_view_flip.dialog.enter_valid_stop_loss_price'),
    },
    {
      when: String(props.forwardTakeProfitPrice ?? '').trim() !== '',
      valid: positive(props.forwardTakeProfitPrice) > 0,
      reason: tGlobal('strategy.strategy_view_flip.dialog.enter_valid_take_profit_price'),
    },
    {
      when: String(props.reverseTakeProfitPrice ?? '').trim() !== '',
      valid: positive(props.reverseTakeProfitPrice) > 0,
      reason: tGlobal('strategy.strategy_view_flip.dialog.enter_valid_reverse_take_profit_price'),
    },
    {
      valid: positive(props.reverseRatio) > 0,
      reason: tGlobal('strategy.strategy_view_flip.dialog.enter_valid_reverse_ratio'),
    },
    {
      when: props.forwardBeMethod !== 'NONE',
      valid: positive(props.forwardBeRoi) > 0,
      reason: tGlobal('strategy.strategy_view_flip.dialog.enter_valid_forward_be_ratio'),
    },
    {
      when: props.reverseBeMethod !== 'NONE',
      valid: positive(props.reverseBeRoi) > 0,
      reason: tGlobal('strategy.strategy_view_flip.dialog.enter_valid_reverse_be_ratio'),
    },
    {
      when: props.reverseStopMethod !== 'NONE',
      valid: positive(props.reverseStopPrice) > 0,
      reason: tGlobal('strategy.strategy_view_flip.dialog.enter_valid_reverse_stop_price'),
    },
  ]),
)

const handleSubmit = () => {
  if (alertSubmitBlockReason(flipSubmitBlockedReason.value)) return

  const triggerPrice = parseFloat(props.triggerPrice) || 0
  const stopLossPrice = positive(props.stopLossPrice)
  if (triggerPrice > 0 && stopLossPrice > 0) {
    if (props.futuresSide === 'BUY' && stopLossPrice >= triggerPrice) {
      alert(tGlobal('strategy.strategy_flip.dialog.logic_error_direction_stop_price_param0_lower_trigger_price_param1', { p0: stopLossPrice, p1: triggerPrice }))
      return
    }
    if (props.futuresSide === 'SELL' && stopLossPrice <= triggerPrice) {
      alert(tGlobal('strategy.strategy_flip.dialog.logic_error_direction_stop_price_param0_higher_trigger_price_param1', { p0: stopLossPrice, p1: triggerPrice }))
      return
    }
  }
  if (!(positive(props.amount) > 0)) return alert(tGlobal('strategy.strategy_view_flip.dialog.enter_valid_order_quantity'))
  if (!(stopLossPrice > 0)) return alert(tGlobal('strategy.strategy_view_flip.dialog.enter_valid_stop_loss_price'))
  if (String(props.forwardTakeProfitPrice ?? '').trim() && !(positive(props.forwardTakeProfitPrice) > 0)) {
    return alert(tGlobal('strategy.strategy_view_flip.dialog.enter_valid_take_profit_price'))
  }
  if (String(props.reverseTakeProfitPrice ?? '').trim() && !(positive(props.reverseTakeProfitPrice) > 0)) {
    return alert(tGlobal('strategy.strategy_view_flip.dialog.enter_valid_reverse_take_profit_price'))
  }
  if (!(positive(props.reverseRatio) > 0)) return alert(tGlobal('strategy.strategy_view_flip.dialog.enter_valid_reverse_ratio'))
  if (props.forwardBeMethod !== 'NONE' && !(positive(props.forwardBeRoi) > 0)) {
    return alert(tGlobal('strategy.strategy_view_flip.dialog.enter_valid_forward_be_ratio'))
  }
  if (props.reverseBeMethod !== 'NONE' && !(positive(props.reverseBeRoi) > 0)) {
    return alert(tGlobal('strategy.strategy_view_flip.dialog.enter_valid_reverse_be_ratio'))
  }
  if (props.reverseStopMethod !== 'NONE' && !(positive(props.reverseStopPrice) > 0)) {
    return alert(tGlobal('strategy.strategy_view_flip.dialog.enter_valid_reverse_stop_price'))
  }
  emit('submitTask', { flipAction: props.futuresAction })
}
</script>
<template>
  <div class="strategy-wrapper">
    <div class="abs-help-container">
      <InfoIcon :title="$t('strategy.strategy_flip.tooltip.stop_loss_backhand_flip_description')" align="right" width="380px">
        <div class="tt-desc">{{ $t('strategy.strategy_flip.text.overview_line_1') }}</div>
        <div class="tt-divider-small"></div>
        <div class="tt-item">{{ $t('strategy.strategy_flip.text.overview_line_2') }}</div>
        <div class="tt-divider-small"></div>
        <div class="tt-item">{{ $t('strategy.strategy_flip.text.overview_line_3') }}</div>
        <div class="tt-divider-small"></div>
        <div class="tt-note-small">{{ $t('strategy.strategy_flip.text.premium_requirement_breakeven_price_forehand_backhand_fixed_0_05') }}</div>
      </InfoIcon>
    </div>

    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <div class="split-labels-row"><label class="flex-1">{{ $t('strategy.strategy_flip.text.position') }}</label><label class="flex-1">{{ $t('strategy.strategy_flip.text.direction') }}</label></div>
        <div class="split-inputs-row">
          <div class="segmented-control flex-1 small-seg" :class="lockClass('futuresAction')">
            <input autocomplete="off" type="radio" id="flip_fa_open" value="OPEN" :checked="futuresAction === 'OPEN'" @change="update('futuresAction', 'OPEN')" :disabled="isLocked('futuresAction')" /><label for="flip_fa_open">{{ $t('strategy.strategy_flip.text.open_backhand') }}</label>
            <input autocomplete="off" type="radio" id="flip_fa_close" value="CLOSE" :checked="futuresAction === 'CLOSE'" @change="update('futuresAction', 'CLOSE')" :disabled="isLocked('futuresAction')" /><label for="flip_fa_close">{{ $t('strategy.strategy_flip.text.take_over_position') }}</label>
          </div>
          <div class="segmented-control flex-1 small-seg" :class="lockClass('futuresSide')">
            <input autocomplete="off" type="radio" id="flip_side_buy" :value="futuresAction === 'OPEN' ? 'BUY' : 'SELL'" :checked="futuresSide === (futuresAction === 'OPEN' ? 'BUY' : 'SELL')" @change="update('futuresSide', futuresAction === 'OPEN' ? 'BUY' : 'SELL')" :disabled="isLocked('futuresSide')" /><label for="flip_side_buy" class="BUY">
              <span class="order-entry-side-text" :class="{ 'is-stacked': futuresAction === 'OPEN' }">{{
                futuresAction === 'OPEN'
                  ? $t('strategy.strategy_flip.text.open_long')
                  : $t('strategy.strategy_flip.text.stop_loss')
              }}</span>
            </label>
            <input autocomplete="off" type="radio" id="flip_side_sell" :value="futuresAction === 'OPEN' ? 'SELL' : 'BUY'" :checked="futuresSide === (futuresAction === 'OPEN' ? 'SELL' : 'BUY')" @change="update('futuresSide', futuresAction === 'OPEN' ? 'SELL' : 'BUY')" :disabled="isLocked('futuresSide')" /><label for="flip_side_sell" class="SELL">
              <span class="order-entry-side-text" :class="{ 'is-stacked': futuresAction === 'OPEN' }">{{
                futuresAction === 'OPEN'
                  ? $t('strategy.strategy_flip.text.open_short')
                  : $t('strategy.strategy_flip.text.stop_loss_long')
              }}</span>
            </label>
          </div>
        </div>
      </div>
      <div class="form-item-group">
        <div class="order-mode-label-row"><label>{{ isOpenMode ? $t('strategy.strategy_flip.text.forward_open_order_mode') : $t('strategy.strategy_flip.text.forward_takeover_order_mode') }}</label><BaseAmountTemporaryUnlockButton :show="orderMode === 'BY_BASE' && futuresAction !== 'CLOSE'" /></div>
        <div class="segmented-control" :class="[{ 'disabled-mode': mode === 'EMBEDDED' }, lockClass('orderMode')]">
          <input autocomplete="off" type="radio" id="flip_order_quote" value="BY_QUOTE" :checked="orderMode === 'BY_QUOTE'" @change="update('orderMode', 'BY_QUOTE')" :disabled="mode === 'EMBEDDED' || isLocked('orderMode')" /><label for="flip_order_quote">{{ $t('strategy.strategy_flip.text.by_amount_u') }}</label>
          <input autocomplete="off" type="radio" id="flip_order_base" value="BY_BASE" :checked="orderMode === 'BY_BASE'" @change="update('orderMode', 'BY_BASE')" :disabled="mode === 'EMBEDDED' || isLocked('orderMode')" /><label for="flip_order_base">{{ $t('strategy.strategy_flip.text.by_currency_amount') }}</label>
        </div>
      </div>
    </div>

    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <div class="label-row"><label>{{ $t('strategy.strategy_flip.text.trading_pair') }}</label><RefreshBtn @click="emit('refreshPosition')" :title="$t('strategy.strategy_flip.tooltip.refresh_positions')" /></div>
        <TradePairSymbolInput
          :class="lockClass('symbol')"
          :symbol="symbol"
          :suggested-symbol="suggestedSymbol"
          :quote-currency="quoteCurrency"
          :disabled="isLocked('symbol')"
          @update:symbol="update('symbol', $event)"
          @update:quoteCurrency="update('quoteCurrency', $event)"
          @tab-complete="emit('handleTabComplete')"
          @toggle-quote="emit('toggleQuote')"
        />
      </div>
      <div class="form-item-group">
        <div v-if="showFlipTakeoverAmountSlider" class="flip-amount-slider-row">
          <AmountSlider
            v-if="!isLocked('amount')"
            v-model="flipSliderValue"
            @change="flipHandleSliderChange"
            :snap-nodes="FLIP_SLIDER_NODES"
          />
          <span v-if="estimatedLossHtml" class="input-hint-text" v-html="estimatedLossHtml"></span>
        </div>
        <div v-else class="amount-label-row">
          <label>{{ orderMode === 'BY_QUOTE' ? (isOpenMode ? $t('strategy.strategy_flip.text.opening_amount_u') : $t('strategy.strategy_flip.text.takeover_value_u')) : (isOpenMode ? $t('strategy.strategy_flip.text.open_position_quantity') : $t('strategy.strategy_flip.text.number_of_takeovers')) }}</label>
          <span v-if="estimatedLossHtml" class="input-hint-text" v-html="estimatedLossHtml"></span>
        </div>
        <div class="input-wrapper" :class="[{ 'suffix-input': showMaxBtn }, lockClass('amount')]">
          <OkxMarginModeButton />
          <input autocomplete="off" v-number-input min="0" type="number" :value="amount" @input="update('amount', $event.target.value)" @keydown.tab="handlePositionDataAmountTab($event, () => emit('handleAmountTab'))" :placeholder="amountPlaceholder ?? (isFetchingPos && (!maxPosition || maxPosition == 0) ? '...' : showMaxBtn ? maxPosition : '0.00')" class="no-border" :disabled="isLocked('amount')" :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''" />
          <span v-if="showMaxBtn && !isLocked('amount')" class="max-btn" @click="emit('fillMax')">MAX</span>
          <GetPositionDataButton
            v-if="mode !== 'EMBEDDED' && !isOpenMode && orderMode === 'BY_BASE' && !isLocked('amount')"
            :account-id="selectedAccount"
            market-type="FUTURES"
          />
        </div>
      </div>
    </div>

    <template v-if="isOpenMode">
      <div class="relative-row flip-outline-block">
        <div class="form-row order-entry-aligned-row">
          <div class="form-item-group"><div class="split-labels-row"><label class="flex-1">{{ $t('strategy.strategy_flip.text.phase1_open_execution_method') }}</label><label class="flex-1">{{ $t('strategy.strategy_flip.text.forward_take_profit_price') }}</label></div><div class="split-inputs-row"><button type="button" class="toggle-button step-toggle-button flex-1" @click="toggleExecMethod('openExecutionMethod', openExecutionMethod)" :class="lockClass('openExecutionMethod')" :disabled="isLocked('openExecutionMethod')"><span class="step-toggle-step">{{ $t('strategy.strategy_flip.text.step_1_short') }}</span><span class="step-toggle-sep">:</span><span class="step-toggle-value">{{ openExecutionMethod === 'MARKET' ? $t('strategy.strategy_flip.text.market_price') : $t('strategy.strategy_flip.text.chase_order_1s') }}</span></button><div class="input-wrapper flex-1" :class="lockClass('forwardTakeProfitPrice')"><input autocomplete="off" v-number-input min="0" type="number" :value="forwardTakeProfitPrice" @input="update('forwardTakeProfitPrice', $event.target.value)" :placeholder="$t('strategy.strategy_flip.placeholder.leave_blank_no_take_profit')" class="no-border" :disabled="isLocked('forwardTakeProfitPrice')" /></div></div></div>
          <div class="form-item-group"><label>{{ $t('strategy.strategy_flip.text.forward_be_venue') }}</label><div class="custom-select-wrapper" :class="lockClass('forwardBeMethod')"><CustomSelect :modelValue="forwardBeMethod" @update:modelValue="(value) => update('forwardBeMethod', value)" :options="forwardBeMethodOptions" storage-key="flip_forward_be_method" :disabled="isLocked('forwardBeMethod')" /></div></div>
        </div>
        <div class="form-row order-entry-aligned-row no-bottom-gap">
          <div class="form-item-group"><label>{{ $t('strategy.strategy_flip.text.price_trigger_optional') }}</label><div class="trigger-inputs"><button class="condition-btn" @click="emit('toggleTriggerCondition')" :disabled="isLocked('triggerCondition')" :class="lockClass('triggerCondition')">{{ triggerCondition === '>=' ? '≥' : '≤' }}</button><div class="input-wrapper compact-wrapper" :class="lockClass('triggerPrice')"><input autocomplete="off" v-number-input min="0" type="number" :value="triggerPrice" @input="update('triggerPrice', $event.target.value)" :placeholder="$t('strategy.strategy_flip.placeholder.default_is_immediate')" class="no-border" :disabled="isLocked('triggerPrice')" /></div></div></div>
          <div class="form-item-group"><label>{{ $t('strategy.strategy_flip.text.forward_be_trigger_ratio') }}</label><div class="input-wrapper suffix-input" :class="[lockClass('forwardBeRoi'), { disabled: forwardBeMethod === 'NONE' || isLocked('forwardBeRoi') }]"><input autocomplete="off" v-number-input min="0" type="number" :value="forwardBeMethod === 'NONE' ? '' : forwardBeRoi" @input="update('forwardBeRoi', $event.target.value)" :placeholder="forwardBeMethod === 'NONE' ? '--' : ''" class="no-border" :disabled="forwardBeMethod === 'NONE' || isLocked('forwardBeRoi')" /><span class="suffix">%</span></div></div>
        </div>
        <div class="dashed-outline"></div>
      </div>
      <div class="relative-row flip-outline-block"><div class="form-row order-entry-aligned-row no-bottom-gap"><div class="form-item-group"><div class="split-labels-row"><label class="flex-1">{{ $t('strategy.strategy_flip.text.forward_stop_execution_method') }}</label><label class="flex-1">{{ $t('strategy.strategy_flip.text.forward_stop_price') }}</label></div><div class="split-inputs-row"><button type="button" class="toggle-button step-toggle-button flex-1" @click="toggleExecMethod('stopLossExecutionMethod', stopLossExecutionMethod)" :class="lockClass('stopLossExecutionMethod')" :disabled="isLocked('stopLossExecutionMethod')"><span class="step-toggle-step">{{ $t('strategy.strategy_flip.text.step_2_short') }}</span><span class="step-toggle-sep">:</span><span class="step-toggle-value">{{ stopLossExecutionMethod === 'MARKET' ? $t('strategy.strategy_flip.text.market_price') : $t('strategy.strategy_flip.text.chase_order_1s') }}</span></button><div class="input-wrapper flex-1" :class="lockClass('stopLossPrice')"><input autocomplete="off" v-number-input min="0" type="number" :value="stopLossPrice" @input="update('stopLossPrice', $event.target.value)" :placeholder="$t('strategy.strategy_flip.placeholder.stop_loss_price')" class="no-border" :disabled="isLocked('stopLossPrice')" /></div></div></div><div class="form-item-group"><label>{{ $t('strategy.strategy_flip.text.flip_mode_label') }}</label><div class="segmented-control small-seg" :class="lockClass('flipMode')"><input autocomplete="off" type="radio" id="flip_mode_simultaneous" value="SIMULTANEOUS" :checked="flipMode === 'SIMULTANEOUS'" @change="update('flipMode', 'SIMULTANEOUS')" :disabled="isLocked('flipMode')" /><label for="flip_mode_simultaneous">{{ $t('strategy.strategy_flip.text.stop_loss_backhand_same_time') }}</label><input autocomplete="off" type="radio" id="flip_mode_sequential" value="SEQUENTIAL" :checked="flipMode === 'SEQUENTIAL'" @change="update('flipMode', 'SEQUENTIAL')" :disabled="isLocked('flipMode')" /><label for="flip_mode_sequential">{{ $t('strategy.strategy_flip.text.backhand_stop_loss_transaction') }}</label></div></div></div><div class="dashed-outline"></div></div>
    </template>

    <template v-else>
      <div class="relative-row flip-outline-block"><div class="form-row order-entry-aligned-row no-bottom-gap"><div class="form-item-group"><div class="split-labels-row"><label class="flex-1">{{ $t('strategy.strategy_flip.text.forward_stop_execution_method') }}</label><label class="flex-1">{{ $t('strategy.strategy_flip.text.forward_stop_price') }}</label></div><div class="split-inputs-row"><button type="button" class="toggle-button step-toggle-button flex-1" @click="toggleExecMethod('stopLossExecutionMethod', stopLossExecutionMethod)" :class="lockClass('stopLossExecutionMethod')" :disabled="isLocked('stopLossExecutionMethod')"><span class="step-toggle-step">{{ $t('strategy.strategy_flip.text.step_2_short') }}</span><span class="step-toggle-sep">:</span><span class="step-toggle-value">{{ stopLossExecutionMethod === 'MARKET' ? $t('strategy.strategy_flip.text.market_price') : $t('strategy.strategy_flip.text.chase_order_1s') }}</span></button><div class="input-wrapper flex-1" :class="lockClass('stopLossPrice')"><input autocomplete="off" v-number-input min="0" type="number" :value="stopLossPrice" @input="update('stopLossPrice', $event.target.value)" :placeholder="$t('strategy.strategy_flip.placeholder.stop_loss_price')" class="no-border" :disabled="isLocked('stopLossPrice')" /></div></div></div><div class="form-item-group"><label>{{ $t('strategy.strategy_flip.text.flip_mode_label') }}</label><div class="segmented-control small-seg" :class="lockClass('flipMode')"><input autocomplete="off" type="radio" id="flip_mode_simultaneous_takeover" value="SIMULTANEOUS" :checked="flipMode === 'SIMULTANEOUS'" @change="update('flipMode', 'SIMULTANEOUS')" :disabled="isLocked('flipMode')" /><label for="flip_mode_simultaneous_takeover">{{ $t('strategy.strategy_flip.text.stop_loss_backhand_same_time') }}</label><input autocomplete="off" type="radio" id="flip_mode_sequential_takeover" value="SEQUENTIAL" :checked="flipMode === 'SEQUENTIAL'" @change="update('flipMode', 'SEQUENTIAL')" :disabled="isLocked('flipMode')" /><label for="flip_mode_sequential_takeover">{{ $t('strategy.strategy_flip.text.backhand_stop_loss_transaction') }}</label></div></div></div><div class="dashed-outline"></div></div>
    </template>

    <div class="relative-row flip-outline-block flip-reverse-composite">
      <div class="form-row order-entry-aligned-row">
        <div class="form-item-group"><div class="split-labels-row"><label class="flex-1">{{ $t('strategy.strategy_flip.text.reverse_open_execution_method') }}</label><label class="flex-1">{{ $t('strategy.strategy_flip.text.reverse_open_ratio') }}</label></div><div class="split-inputs-row"><button type="button" class="toggle-button step-toggle-button flex-1" @click="toggleExecMethod('reverseExecutionMethod', reverseExecutionMethod)" :class="lockClass('reverseExecutionMethod')" :disabled="isLocked('reverseExecutionMethod')"><span class="step-toggle-step">{{ $t('strategy.strategy_flip.text.step_3_short') }}</span><span class="step-toggle-sep">:</span><span class="step-toggle-value">{{ reverseExecutionMethod === 'MARKET' ? $t('strategy.strategy_flip.text.market_price') : $t('strategy.strategy_flip.text.chase_order_1s') }}</span></button><div class="input-wrapper suffix-input flex-1" :class="lockClass('reverseRatio')"><input autocomplete="off" v-number-input min="0" type="number" :value="reverseRatio" @input="update('reverseRatio', $event.target.value)" class="no-border" :disabled="isLocked('reverseRatio')" /><span class="suffix">%</span></div></div></div><div class="form-item-group"><label>{{ $t('strategy.strategy_flip.text.reverse_be_venue') }}</label><div class="custom-select-wrapper" :class="lockClass('reverseBeMethod')"><CustomSelect :modelValue="reverseBeMethod" @update:modelValue="(value) => update('reverseBeMethod', value)" :options="reverseBeMethodOptions" storage-key="flip_reverse_be_method" :disabled="isLocked('reverseBeMethod')" /></div></div>
      </div>
      <div class="form-row order-entry-aligned-row">
        <div class="form-item-group"><label>{{ $t('strategy.strategy_flip.text.reverse_stop_venue') }}</label><div class="custom-select-wrapper" :class="lockClass('reverseStopMethod')"><CustomSelect :modelValue="reverseStopMethod" @update:modelValue="(value) => update('reverseStopMethod', value)" :options="reverseStopMethodOptions" storage-key="flip_reverse_stop_method" :disabled="isLocked('reverseStopMethod')" /></div></div><div class="form-item-group"><label>{{ $t('strategy.strategy_flip.text.reverse_be_trigger_ratio') }}</label><div class="input-wrapper suffix-input" :class="[lockClass('reverseBeRoi'), { disabled: reverseBeMethod === 'NONE' || isLocked('reverseBeRoi') }]"><input autocomplete="off" v-number-input min="0" type="number" :value="reverseBeMethod === 'NONE' ? '' : reverseBeRoi" @input="update('reverseBeRoi', $event.target.value)" :placeholder="reverseBeMethod === 'NONE' ? '--' : ''" class="no-border" :disabled="reverseBeMethod === 'NONE' || isLocked('reverseBeRoi')" /><span class="suffix">%</span></div></div>
      </div>
      <div class="form-row order-entry-aligned-row no-bottom-gap flip-reverse-bottom-row">
        <div class="form-item-group flip-reverse-price-group">
          <div class="split-labels-row"><label class="flex-1">{{ $t('strategy.strategy_flip.text.reverse_stop_price') }}</label><label class="flex-1">{{ $t('strategy.strategy_flip.text.reverse_take_profit_price') }}</label></div>
          <div class="split-inputs-row">
            <div class="input-wrapper flex-1" :class="[lockClass('reverseStopPrice'), { disabled: reverseStopMethod === 'NONE' || isLocked('reverseStopPrice') }]">
              <input autocomplete="off" v-number-input min="0" type="number" :value="reverseStopMethod === 'NONE' ? '' : reverseStopPrice" @input="update('reverseStopPrice', $event.target.value)" :placeholder="reverseStopMethod === 'NONE' ? '--' : ''" class="no-border" :disabled="reverseStopMethod === 'NONE' || isLocked('reverseStopPrice')" />
            </div>
            <div class="input-wrapper flex-1" :class="lockClass('reverseTakeProfitPrice')">
              <input autocomplete="off" v-number-input min="0" type="number" :value="reverseTakeProfitPrice" @input="update('reverseTakeProfitPrice', $event.target.value)" :placeholder="$t('strategy.strategy_flip.placeholder.leave_blank_no_take_profit')" class="no-border" :disabled="isLocked('reverseTakeProfitPrice')" />
            </div>
          </div>
        </div>
        <div class="form-item-group flip-submit-group">
          <label>&nbsp;</label>
          <GuardedActionButton
            :button-class="['action-btn', 'flip-submit-button', flipButtonClass]"
            :disabled="isSubmitting || hyperliquidSubmitBlocked || Boolean(flipSubmitBlockedReason)"
            :disabled-reason="flipSubmitBlockedReason"
            @click="handleSubmit"
          >
            {{ hyperliquidSubmitBlocked ? $t('ui.app.text.hyperliquid_trade_pair_confirm_first') : mode === 'EMBEDDED' ? $t('strategy.strategy_flip.text.confirm_configuration') : isSubmitting ? '...' : $t('strategy.strategy_flip.text.place_an_order') }}
          </GuardedActionButton>
        </div>
      </div>
      <svg class="flip-reverse-outline-svg" :viewBox="`0 0 ${flipReverseOutlineViewBox}`" preserveAspectRatio="none" aria-hidden="true">
        <path :d="flipReverseOutlinePath" />
      </svg>
    </div>
  </div>
</template>
<style scoped>
.strategy-wrapper { position: relative; }
.form-row { display: flex; gap: 20px; align-items: flex-end; margin-bottom: 16px; }
.form-item-group { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.form-item-group label { font-size: 12px; color: var(--text-secondary); margin-bottom: 6px; white-space: nowrap; }
.split-labels-row { display: flex; gap: 8px; margin-bottom: 2px; }
.split-labels-row label { margin-bottom: 0; color: var(--text-secondary); font-size: 12px; }
.split-inputs-row { display: flex; gap: 8px; width: 100%; align-items: center; }
.flex-1 { flex: 1; min-width: 0; }
.small-seg { height: 40px; font-size: 11px; }
.small-seg label { padding: 0 4px; white-space: normal; line-height: 1.15; text-align: center; }
.segmented-control label.BUY { background-color: transparent; }
.segmented-control label.SELL { background-color: transparent; }
.segmented-control input:checked + label.BUY { background-color: var(--accent-green) !important; color: white !important; box-shadow: none; }
.segmented-control input:checked + label.SELL { background-color: var(--accent-red) !important; color: white !important; box-shadow: none; }
.toggle-button { height: 40px; border: 1px solid var(--border-color); background: var(--bg-input); color: var(--text-primary); border-radius: 4px; cursor: pointer; font-size: 11px; transition: all 0.2s; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; padding: 0 8px; }
.toggle-button:hover { border-color: var(--accent-gold); color: var(--accent-gold); }
.step-toggle-button { display: flex; align-items: center; justify-content: flex-start; gap: 6px; text-align: left; }
.step-toggle-step { color: var(--accent-gold); font-weight: 600; flex: 0 0 auto; }
.step-toggle-sep { flex: 0 0 auto; }
.step-toggle-value { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.action-btn { width: 100%; height: 40px; background-color: var(--accent-green); color: white; border: none; border-radius: 4px; font-weight: 600; cursor: pointer; transition: background-color 0.2s; }
.action-btn:hover { filter: brightness(1.1); }
.action-btn:disabled { background-color: var(--bg-segment) !important; color: var(--text-secondary) !important; cursor: not-allowed; }
.input-wrapper { height: 40px; box-sizing: border-box; }
.input-wrapper.disabled { background-color: var(--bg-segment); cursor: not-allowed; }
.input-wrapper.disabled input { color: var(--text-tertiary); }
.custom-select-wrapper { position: relative; height: 40px; width: 100%; }
.trigger-inputs { display: flex; gap: 8px; width: 100%; }
.compact-wrapper { height: 40px; flex: 1; min-width: 0; }
.order-mode-label-row, .amount-label-row, .label-row { display: flex; align-items: baseline; gap: 8px; }
.form-item-group .amount-label-row, .form-item-group .flip-amount-slider-row { height: auto; min-height: 18px; flex-wrap: wrap; }
.flip-amount-slider-row { width: 100%; height: 17px; margin-bottom: 6px; display: flex; align-items: center; gap: 8px; }
.flip-amount-slider-row > :first-child:not(.input-hint-text) { flex: 1; min-width: 0; }
.amount-label-row .input-hint-text, .flip-amount-slider-row .input-hint-text { flex-shrink: 0; white-space: nowrap; }
.flip-outline-block, .flip-outline-inline { padding: 0; margin-left: 0; width: 100%; margin-bottom: 20px; }
.flip-outline-block > .form-row.no-bottom-gap { margin-bottom: 0; }
.flip-outline-block > .dashed-outline { inset: -8px -8px var(--order-entry-outline-bottom); }
.flip-reverse-composite > :not(.flip-reverse-outline-svg) { position: relative; }
.flip-reverse-bottom-row { align-items: flex-end; }
.flip-submit-group { justify-content: flex-end; }
.flip-submit-button { margin-top: auto; }
.flip-reverse-outline-svg { position: absolute; top: -8px; left: -8px; width: calc(100% + 16px); height: calc(100% + 16px); pointer-events: none; z-index: 2; overflow: visible; }
.flip-reverse-outline-svg path { fill: none; stroke: var(--border-color); stroke-width: 0.85; stroke-dasharray: 2 2; stroke-linecap: butt; stroke-linejoin: round; vector-effect: non-scaling-stroke; shape-rendering: geometricPrecision; }
.no-bottom-gap { margin-bottom: 0; }
:deep(.input-wrapper.disabled input::placeholder) { color: var(--text-tertiary); opacity: 1; }
:deep(.custom-select-wrapper) { height: 40px; }
:deep(.custom-select-trigger) { height: 40px; }
@media (max-width: 960px) {
  .form-row { flex-direction: column; align-items: stretch; gap: 12px; }
  .form-row.order-entry-aligned-row { --order-entry-row-display: flex; row-gap: 12px; }
  .flip-reverse-outline-svg { display: none; }
  .flip-reverse-composite::after { content: ''; position: absolute; inset: -8px; border: 1px dashed var(--border-color); border-radius: 5px; pointer-events: none; z-index: 2; }
}
</style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
