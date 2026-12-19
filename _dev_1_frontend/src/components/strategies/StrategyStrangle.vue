<!-- src/components/strategies/StrategyStrangle.vue -->
<script setup>
import OkxMarginModeButton from '@/components/shared/OkxMarginModeButton.vue'
import { tGlobal } from '@/i18n'
import { computed, watch, onMounted, onUnmounted } from 'vue'
import BaseAmountTemporaryUnlockButton from '@/components/shared/BaseAmountTemporaryUnlockButton.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue' // 新增
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import { useLockControl } from '@/composables/shared/useLockControl' // 
import { useHyperliquidTradePairSubmitBlocked } from '@/composables/hyperliquid/useHyperliquidTradePairSelection'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import HyperliquidHip3SymbolBadge from '@/components/shared/HyperliquidHip3SymbolBadge.vue'
import TradePairSymbolInput from '@/components/shared/TradePairSymbolInput.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import { formatPlainNumberText } from '@/utils/plainNumberText'
import {
  flushAllDeferredStorageWrites,
  scheduleDeferredStorageWrite,
} from '@/utils/deferredStorage'
import { alertSubmitBlockReason } from '@/utils/submitValidation'

const props = defineProps({
  symbol: String,
  suggestedSymbol: String,
  quoteCurrency: String,
  exchangeId: { type: String, default: '' },
  triggerPrice: [Number, String],
  triggerCondition: String,
  amountPlaceholder: { type: [Number, String], default: null },
  strangleTriggerPriceRef: { type: String, default: 'MARK' },
  currentPriceRef: [Number, String],
  strangleExecutionType: String,
  orderMode: String,
  strangleLongDistance: [Number, String],
  strangleShortDistance: [Number, String],
  strangleLongAmount: [Number, String],
  strangleShortAmount: [Number, String],
  strangleOCO: Boolean,
  isSubmitting: Boolean,
  mode: { type: String, default: 'STANDALONE' },
  presetParams: { type: Object, default: () => ({}) },
  lockedFields: { type: Array, default: () => [] },
  forcedConfig: { type: Object, default: () => ({}) },
  submitBlockedReason: { type: String, default: '' },
})

const emit = defineEmits([
  'update:symbol',
  'update:quoteCurrency',
  'update:triggerPrice',
  'toggleTriggerCondition',
  'update:strangleTriggerPriceRef',
  'update:strangleExecutionType',
  'update:orderMode',
  'update:strangleLongDistance',
  'update:strangleShortDistance',
  'update:strangleLongAmount',
  'update:strangleShortAmount',
  'update:strangleOCO',
  'toggleQuote',
  'handleTabComplete',
  'submitTask',
  'startPricePoll',
])

const update = (key, val) => emit(`update:${key}`, val)
const stranglePresetHasAny = (keys = []) => {
  const source = props.presetParams
  if (!source || typeof source !== 'object') return false
  const nested = source.params && typeof source.params === 'object' ? source.params : null
  return keys.some(
    (key) =>
      Object.prototype.hasOwnProperty.call(source, key) ||
      (nested && Object.prototype.hasOwnProperty.call(nested, key)),
  )
}
const STRANGLE_PRICE_REF_STORAGE_KEY = 'strangle_trigger_price_ref'
const isHyperliquid = computed(() => String(props.exchangeId || '').toLowerCase() === 'hyperliquid')
const hyperliquidSubmitBlocked = useHyperliquidTradePairSubmitBlocked()
const strangleSubmitBlockedReason = computed(
  () =>
    props.submitBlockedReason ||
    (hyperliquidSubmitBlocked.value
      ? tGlobal('ui.app.text.hyperliquid_trade_pair_confirm_first')
      : ''),
)
const strangleGuardedSubmitDisabled = computed(
  () => props.isSubmitting || hyperliquidSubmitBlocked.value || Boolean(props.submitBlockedReason),
)

const stranglePriceRef = computed({
  get: () => (props.strangleTriggerPriceRef === 'LAST' ? 'LAST' : 'MARK'),
  set: (val) => update('strangleTriggerPriceRef', val === 'LAST' ? 'LAST' : 'MARK'),
})

const strangleExecutionOptions = [
  { value: 'EXCHANGE', label: tGlobal('strategy.strategy_strangle.label.exchange_listed_market_price_conditional_order') },
  { value: 'LOCAL', label: tGlobal('strategy.strategy_strangle.label.local_monitoring_order_chasing_1s') },
  { value: 'LOCAL_MARKET', label: tGlobal('strategy.strategy_strangle.label.local_monitoring_market_price') },
]

// 通用锁定控制
const { isLocked, lockClass } = useLockControl(props)

// === 自动填充 ===
watch(
  () => props.presetParams,
  (newVal) => {
    if (props.mode === 'EMBEDDED' && newVal) {
      if (newVal.price) update('triggerPrice', newVal.price)
    }
  },
  { immediate: true, deep: true },
)

const basePrice = computed(() => {
  const t = parseFloat(props.triggerPrice)
  if (t > 0) return t
  const c = parseFloat(props.currentPriceRef)
  if (c > 0) return c
  return 0
})
const longPreview = computed(() => {
  if (basePrice.value <= 0) return '--'
  const dist = parseFloat(props.strangleLongDistance) || 0
  const p = basePrice.value * (1 + dist / 100)
  return p < 1 ? p.toPrecision(6) : p.toFixed(2)
})
const shortPreview = computed(() => {
  if (basePrice.value <= 0) return '--'
  const dist = parseFloat(props.strangleShortDistance) || 0
  const p = basePrice.value * (1 - dist / 100)
  return p < 1 ? p.toPrecision(6) : p.toFixed(2)
})
const formattedCurrentPrice = computed(() => {
  const p = parseFloat(props.currentPriceRef)
  if (!p || isNaN(p)) return '--'
  return parseFloat(p.toPrecision(6))
})
const strangleChangeDistance = (delta, side) => {
  if (isLocked('strangleDistance')) return
  const key = side === 'LONG' ? 'strangleLongDistance' : 'strangleShortDistance'
  let v = parseFloat(props[key]) || 0
  v += delta
  if (v < 0) v = 0
  update(key, parseFloat(v.toFixed(2)))
}
const strangleToggleOco = () => {
  if (isLocked('strangleOCO')) return
  const newVal = !props.strangleOCO
  if (!newVal) {
    alert(
      tGlobal('strategy.strategy_strangle.dialog.risk_reminder_selected_keep_another_order_mode_note_order_prevent_deviations_fund_calculations_order'),
    )
  }
  update('strangleOCO', newVal)
}
const strangleHandleSubmit = () => {
  if (alertSubmitBlockReason(props.submitBlockedReason)) return

  emit('submitTask')
}
const strangleHandleInputEnter = () => {
  emit('startPricePoll')
}

const strangleQuotaValue = computed(() => {
  const raw = props.amountPlaceholder
  const parsed = Number(raw)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null
})

const strangleResolveQuotaPlaceholder = (side) => {
  if (strangleQuotaValue.value === null) return ''
  if (props.strangleOCO) return formatPlainNumberText(strangleQuotaValue.value)

  const otherRaw =
    side === 'LONG' ? props.strangleShortAmount : props.strangleLongAmount
  const otherAmount = Number(otherRaw)
  const remaining =
    Number.isFinite(otherAmount) && otherAmount > 0
      ? Math.max(0, strangleQuotaValue.value - otherAmount)
      : strangleQuotaValue.value

  return formatPlainNumberText(remaining)
}

const mirrorLongPlaceholder = computed(() => {
  const quotaPlaceholder = strangleResolveQuotaPlaceholder('LONG')
  if (quotaPlaceholder) return quotaPlaceholder

  const longVal = String(props.strangleLongAmount ?? '').trim()
  const shortVal = String(props.strangleShortAmount ?? '').trim()
  if (!longVal && shortVal) return shortVal
  return '0.00'
})

const mirrorShortPlaceholder = computed(() => {
  const quotaPlaceholder = strangleResolveQuotaPlaceholder('SHORT')
  if (quotaPlaceholder) return quotaPlaceholder

  const longVal = String(props.strangleLongAmount ?? '').trim()
  const shortVal = String(props.strangleShortAmount ?? '').trim()
  if (!shortVal && longVal) return longVal
  return '0.00'
})

const strangleHandleAmountTab = (side, event) => {
  const longVal = String(props.strangleLongAmount ?? '').trim()
  const shortVal = String(props.strangleShortAmount ?? '').trim()

  if (strangleQuotaValue.value !== null) {
    const currentVal = side === 'LONG' ? longVal : shortVal
    if (!currentVal) {
      const quotaPlaceholder = strangleResolveQuotaPlaceholder(side)
      const quotaNumber = Number(quotaPlaceholder)
      if (Number.isFinite(quotaNumber) && quotaNumber > 0) {
        event.preventDefault()
        if (side === 'LONG') update('strangleLongAmount', quotaPlaceholder)
        else update('strangleShortAmount', quotaPlaceholder)
      }
    }
    return
  }

  if (side === 'LONG' && !longVal && shortVal) {
    event.preventDefault()
    update('strangleLongAmount', shortVal)
    return
  }
  if (side === 'SHORT' && !shortVal && longVal) {
    event.preventDefault()
    update('strangleShortAmount', longVal)
  }
}

const strangleTogglePriceRef = (event) => {
  if (isStrangleTriggerPriceRefLocked.value) return
  const next = stranglePriceRef.value === 'MARK' ? 'LAST' : 'MARK'
  stranglePriceRef.value = next
  scheduleDeferredStorageWrite(STRANGLE_PRICE_REF_STORAGE_KEY, next)
  const btn = event?.currentTarget
  if (btn && typeof btn.blur === 'function') {
    btn.blur()
  }
}

const stranglePriceRefLabel = computed(() =>
  stranglePriceRef.value === 'MARK'
    ? tGlobal('strategy.strategy_strangle.text.trigger_price_ref_mark')
    : tGlobal('strategy.strategy_strangle.text.trigger_price_ref_last'),
)

const stranglePriceRefTooltipText = computed(() =>
  stranglePriceRef.value === 'MARK'
    ? tGlobal('strategy.strategy_strangle.tooltip.exchange_conditional_trigger_price_is_mark_price')
    : tGlobal('strategy.strategy_strangle.tooltip.exchange_conditional_trigger_price_is_last_price'),
)

const showTriggerPriceRefButton = computed(() => props.strangleExecutionType === 'EXCHANGE')
const isStrangleTriggerPriceRefForcedMarkByVenue = computed(
  () => showTriggerPriceRefButton.value && isHyperliquid.value,
)
const isStrangleTriggerPriceRefLocked = computed(
  () => isLocked('strangleTriggerPriceRef') || isStrangleTriggerPriceRefForcedMarkByVenue.value,
)
const strangleTriggerPriceRefLockClass = computed(() => ({
  'disabled-mode': isStrangleTriggerPriceRefLocked.value,
  'locked-text': isLocked('strangleTriggerPriceRef'),
}))

//  持久化逻辑
onMounted(() => {
  const savedPriceRef = localStorage.getItem(STRANGLE_PRICE_REF_STORAGE_KEY)
  if (
    !stranglePresetHasAny(['strangleTriggerPriceRef', 'strangle_trigger_price_ref', 'triggerPriceRef', 'trigger_price_ref']) &&
    (savedPriceRef === 'MARK' || savedPriceRef === 'LAST')
  ) {
    stranglePriceRef.value = savedPriceRef
  }
  if (isHyperliquid.value && stranglePriceRef.value !== 'MARK') {
    stranglePriceRef.value = 'MARK'
  }

  const savedDistL = localStorage.getItem('strangle_dist_l')
  const savedDistS = localStorage.getItem('strangle_dist_s')
  const savedAmtL = localStorage.getItem('strangle_amt_l')
  const savedAmtS = localStorage.getItem('strangle_amt_s')
  if (!stranglePresetHasAny(['strangleLongDistance', 'strangle_long_distance']) && savedDistL) {
    update('strangleLongDistance', parseFloat(savedDistL))
  }
  if (!stranglePresetHasAny(['strangleShortDistance', 'strangle_short_distance']) && savedDistS) {
    update('strangleShortDistance', parseFloat(savedDistS))
  }
  if (!stranglePresetHasAny(['strangleLongAmount', 'strangle_long_amount', 'amount', 'totalAmount']) && savedAmtL) {
    update('strangleLongAmount', savedAmtL)
  }
  if (!stranglePresetHasAny(['strangleShortAmount', 'strangle_short_amount', 'amount', 'totalAmount']) && savedAmtS) {
    update('strangleShortAmount', savedAmtS)
  }
})

watch(
  () => [props.strangleLongDistance, props.strangleShortDistance],
  ([l, s]) => {
    if (l !== undefined && l !== '') scheduleDeferredStorageWrite('strangle_dist_l', l)
    if (s !== undefined && s !== '') scheduleDeferredStorageWrite('strangle_dist_s', s)
  },
)

watch(
  () => [props.strangleLongAmount, props.strangleShortAmount],
  ([l, s]) => {
    if (l !== undefined && l !== '') scheduleDeferredStorageWrite('strangle_amt_l', l)
    if (s !== undefined && s !== '') scheduleDeferredStorageWrite('strangle_amt_s', s)
  },
)

watch(isHyperliquid, (isHl) => {
  if (isHl && stranglePriceRef.value !== 'MARK') {
    stranglePriceRef.value = 'MARK'
  }
})

onUnmounted(() => {
  flushAllDeferredStorageWrites()
})
</script>

<template>
  <div class="strategy-wrapper">
    <!-- 新增：右上角说明图标 -->
    <div class="abs-help-container">
      <InfoIcon :title="$t('strategy.strategy_strangle.tooltip.breakout_order_strangle_description')" align="right" width="320px">
        <div class="tt-desc"><b>{{ $t('strategy.strategy_strangle.text.core_logic') }}</b>{{ $t('strategy.strategy_strangle.text.price_breaks_through_set_range_long_short_two_way_positions_opened_automatically') }}</div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('strategy.strategy_strangle.text.trigger_mechanism') }}</b>
          <br />{{ $t('strategy.strategy_strangle.text.centered_base_price_trigger_price_market_price_launch') }} <br />{{ $t('strategy.strategy_strangle.text.breakthrough_upward_base_price_1_distance_open_long') }} <br />{{ $t('strategy.strategy_strangle.text.downward_breakthrough_base_price_1_distance_open_short') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('strategy.strategy_strangle.text.execution_method') }}</b>
          <br />• <b>{{ $t('strategy.strategy_strangle.text.exchange_pending_orders') }}</b>{{ $t('strategy.strategy_strangle.text.list_market_price_conditional_order_directly_exchange_transaction_completed_triggered') }} <br />•
          <b>{{ $t('strategy.strategy_strangle.text.local_monitoring') }}</b>{{ $t('strategy.strategy_strangle.text.strategy_monitors_price_executes_order_chasing_mode_triggered_refreshed_1_second') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('strategy.strategy_strangle.text.oco_mode_one_cancels_other') }}</b>
          <br />• <b>{{ $t('strategy.strategy_strangle.text.cancel_another_order') }}</b>{{ $t('strategy.strategy_strangle.text.immediately_cancel_one_order_another_order_completed_suitable_one_way_breakthrough_expectations') }} <br />•
          <b>{{ $t('strategy.strategy_strangle.text.keep_another_order_2') }}</b>{{ $t('strategy.strategy_strangle.text.double_orders_run_independently_orders_completed_sufficient_funds_required_second_order_forced_use_same') }}
        </div>

        <div class="tt-note">
          {{ $t('strategy.strategy_strangle.text.recommended_use_order_relay_bracket_order_breakthrough_completed_stop_profit_stop_loss_intelligently_derived') }}
        </div>
      </InfoIcon>
    </div>
    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <div class="label-row">
          <label>{{ $t('strategy.strategy_strangle.text.trading_pair') }}</label>
          <RefreshBtn @click="emit('startPricePoll')" :title="$t('strategy.strategy_strangle.tooltip.click_refresh_prices')" />
        </div>
        <TradePairSymbolInput
          :class="lockClass('symbol')"
          :symbol="symbol"
          :suggested-symbol="suggestedSymbol"
          :quote-currency="quoteCurrency"
          :exchange-id="exchangeId"
          :disabled="isLocked('symbol')"
          @update:symbol="update('symbol', $event)"
          @update:quoteCurrency="update('quoteCurrency', $event)"
          @tab-complete="emit('handleTabComplete')"
          @enter="strangleHandleInputEnter"
          @toggle-quote="emit('toggleQuote')"
        />
      </div>
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_strangle.text.price_trigger_optional') }}</label>
        <div class="trigger-inputs">
          <button
            class="condition-btn"
            @click="emit('toggleTriggerCondition')"
            :disabled="isLocked('triggerCondition')"
            :class="lockClass('triggerCondition')"
          >
            {{ triggerCondition === '>=' ? '≥' : '≤' }}
          </button>
          <div class="input-wrapper compact-wrapper" :class="lockClass('triggerPrice')">
            <input autocomplete="off"
              v-number-input
              min="0"
              type="number"
              :value="triggerPrice"
              @input="update('triggerPrice', $event.target.value)"
              :placeholder="$t('strategy.strategy_strangle.placeholder.leave_blank_use_market_price_startup')"
              class="no-border"
              :disabled="isLocked('triggerPrice')"
              :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
            />
          </div>
        </div>
      </div>
    </div>

    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_strangle.text.execution_method_2') }}</label>
        <div class="custom-select-wrapper" :class="lockClass('strangleExecutionType')">
          <CustomSelect
            :modelValue="strangleExecutionType"
            @update:modelValue="(val) => update('strangleExecutionType', val)"
            :options="strangleExecutionOptions"
            storage-key="strangle_default_exec_type"
            :disabled="isLocked('strangleExecutionType')"
          />
        </div>
      </div>
      <div class="form-item-group">
        <div class="order-mode-label-row">
          <label>{{ $t('strategy.strategy_strangle.text.order_mode') }}</label>
          <BaseAmountTemporaryUnlockButton :show="orderMode === 'BY_BASE'" />
        </div>
        <div
          class="segmented-control"
          :class="[{ 'disabled-mode': mode === 'EMBEDDED' }, lockClass('orderMode')]"
        >
          <input autocomplete="off"
            type="radio"
            id="st_quote"
            value="BY_QUOTE"
            :checked="orderMode === 'BY_QUOTE'"
            @change="update('orderMode', 'BY_QUOTE')"
            :disabled="mode === 'EMBEDDED' || isLocked('orderMode')"
          /><label for="st_quote">{{ $t('strategy.strategy_strangle.text.by_amount_u') }}</label>
          <input autocomplete="off"
            type="radio"
            id="st_base"
            value="BY_BASE"
            :checked="orderMode === 'BY_BASE'"
            @change="update('orderMode', 'BY_BASE')"
            :disabled="mode === 'EMBEDDED' || isLocked('orderMode')"
          /><label for="st_base">{{ $t('strategy.strategy_strangle.text.by_currency_amount') }}</label>
        </div>
      </div>
    </div>

    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <div class="split-labels-row trigger-ratio-labels-row">
          <label
            class="trigger-ratio-col"
            :class="{ 'trigger-ratio-col-half': !showTriggerPriceRefButton }"
          >
            {{ $t('strategy.strategy_strangle.text.ratio_triggering_long_orders') }}
          </label>
          <div v-if="showTriggerPriceRefButton" class="trigger-ref-col trigger-ratio-label-spacer" aria-hidden="true"></div>
          <label
            class="trigger-ratio-col"
            :class="{ 'trigger-ratio-col-half': !showTriggerPriceRefButton }"
          >
            {{ $t('strategy.strategy_strangle.text.trigger_short_order_ratio') }}
          </label>
        </div>
        <div class="split-inputs-row">
          <!-- Long Distance -->
          <div
            class="input-wrapper callback-wrapper trigger-ratio-col"
            :class="[lockClass('strangleDistance'), { 'trigger-ratio-col-half': !showTriggerPriceRefButton }]"
          >
            <input autocomplete="off"
              v-number-input
              min="0"
              type="number"
              :value="strangleLongDistance"
              @input="update('strangleLongDistance', $event.target.value)"
              class="no-border text-left padding-left"
              step="0.01"
              :disabled="isLocked('strangleDistance')"
              style="color: var(--accent-green)"
            />
            <span class="suffix-percent">%</span>
            <div class="joined-btns-col">
              <button
                class="jb-btn-v plus"
                @click="strangleChangeDistance(0.01, 'LONG')"
                :disabled="isLocked('strangleDistance')"
              >
                +
              </button>
              <button
                class="jb-btn-v minus"
                @click="strangleChangeDistance(-0.01, 'LONG')"
                :disabled="isLocked('strangleDistance')"
              >
                -
              </button>
            </div>
          </div>
          <div v-if="showTriggerPriceRefButton" class="trigger-ref-tooltip-wrap trigger-ref-col">
            <FloatingTooltip
              placement="bottom"
              align="center"
              tooltip-class="dense-floating-tooltip strangle-trigger-reference-floating-tooltip"
            >
              <button
                class="trigger-price-ref-btn"
                :class="strangleTriggerPriceRefLockClass"
                :disabled="isStrangleTriggerPriceRefLocked"
                @click="strangleTogglePriceRef"
              >
                {{ stranglePriceRefLabel }}
              </button>
              <template #content>
                <div class="tt-desc">{{ stranglePriceRefTooltipText }}</div>
                <div v-if="isHyperliquid" class="tt-desc">
                  {{ $t('strategy.strategy_strangle.tooltip.exchange_conditional_trigger_price_ref_fixed_mark_on_hl') }}
                </div>
              </template>
            </FloatingTooltip>
          </div>
          <!-- Short Distance -->
          <div
            class="input-wrapper callback-wrapper trigger-ratio-col"
            :class="[lockClass('strangleDistance'), { 'trigger-ratio-col-half': !showTriggerPriceRefButton }]"
          >
            <input autocomplete="off"
              v-number-input
              min="0"
              type="number"
              :value="strangleShortDistance"
              @input="update('strangleShortDistance', $event.target.value)"
              class="no-border text-left padding-left"
              step="0.01"
              :disabled="isLocked('strangleDistance')"
              style="color: var(--accent-red)"
            />
            <span class="suffix-percent">%</span>
            <div class="joined-btns-col">
              <button
                class="jb-btn-v plus"
                @click="strangleChangeDistance(0.01, 'SHORT')"
                :disabled="isLocked('strangleDistance')"
              >
                +
              </button>
              <button
                class="jb-btn-v minus"
                @click="strangleChangeDistance(-0.01, 'SHORT')"
                :disabled="isLocked('strangleDistance')"
              >
                -
              </button>
            </div>
          </div>
        </div>
      </div>
      <div class="form-item-group">
        <div class="split-labels-row">
          <label class="flex-1">{{
            orderMode === 'BY_QUOTE'
              ? $t('strategy.strategy_strangle.text.long_amount_u')
              : $t('strategy.strategy_strangle.text.long_base_amount')
          }}</label>
          <label class="flex-1">{{
            orderMode === 'BY_QUOTE'
              ? $t('strategy.strategy_strangle.text.short_amount_u')
              : $t('strategy.strategy_strangle.text.short_base_amount')
          }}</label>
        </div>
        <div class="split-inputs-row">
          <div class="input-wrapper flex-1" :class="lockClass('amount')">
            <OkxMarginModeButton />
            <input autocomplete="off"
              v-number-input
              min="0"
              type="number"
              :value="strangleLongAmount"
              @input="update('strangleLongAmount', $event.target.value)"
              @keydown.tab="strangleHandleAmountTab('LONG', $event)"
              :placeholder="mirrorLongPlaceholder"
              class="no-border"
              :disabled="isLocked('amount')"
              :style="'color: var(--accent-green); font-weight: 600;'"
            />
          </div>
          <div class="input-wrapper flex-1" :class="lockClass('amount')">
            <OkxMarginModeButton />
            <input autocomplete="off"
              v-number-input
              min="0"
              type="number"
              :value="strangleShortAmount"
              @input="update('strangleShortAmount', $event.target.value)"
              @keydown.tab="strangleHandleAmountTab('SHORT', $event)"
              :placeholder="mirrorShortPlaceholder"
              class="no-border"
              :disabled="isLocked('amount')"
              :style="'color: var(--accent-red); font-weight: 600;'"
            />
          </div>
        </div>
      </div>
    </div>

    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <div class="split-labels-row">
          <label class="flex-1 text-center">{{ $t('strategy.strategy_strangle.text.expect_chase') }}</label
          ><label class="flex-1 text-center">{{ $t('strategy.strategy_strangle.text.real_time_price') }}</label
          ><label class="flex-1 text-center">{{ $t('strategy.strategy_strangle.text.expected_chase_short') }}</label>
        </div>
        <div class="preview-box">
          <div class="preview-item up">
            <span class="p-val">{{ longPreview }}</span>
          </div>
          <div class="v-line"></div>
          <div class="preview-item center">
            <span class="p-val">{{ formattedCurrentPrice }}</span>
          </div>
          <div class="v-line"></div>
          <div class="preview-item down">
            <span class="p-val">{{ shortPreview }}</span>
          </div>
        </div>
      </div>
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_strangle.text.completing_order') }}</label>
        <div class="split-inputs-row">
          <button
            class="toggle-button flex-1"
            :class="lockClass('strangleOCO')"
            @click="strangleToggleOco"
            :disabled="isLocked('strangleOCO')"
          >
            {{ strangleOCO ? $t('strategy.strategy_strangle.text.strangle_oco') : $t('strategy.strategy_strangle.text.keep_another_order') }}
          </button>
          <GuardedActionButton
            class="flex-1"
            :button-class="['action-btn', 'flex-1', 'btn-purple']"
            :disabled="strangleGuardedSubmitDisabled"
            :disabled-reason="strangleSubmitBlockedReason"
            @click="strangleHandleSubmit"
          >
            {{
              hyperliquidSubmitBlocked
                ? $t('ui.app.text.hyperliquid_trade_pair_confirm_first')
                : mode === 'EMBEDDED'
                  ? $t('strategy.strategy_strangle.text.confirm_configuration')
                  : isSubmitting
                    ? '...'
                    : $t('strategy.strategy_strangle.text.double_opening_order')
            }}
          </GuardedActionButton>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
:global(body .floating-tooltip.strangle-trigger-reference-floating-tooltip) {
  min-width: min(220px, calc(100vw - 16px));
  max-width: min(280px, calc(100vw - 16px));
}

/* 绝对定位容器：固定在右上角 */

.strategy-wrapper {
  display: flex;
  flex-direction: column;
  position: relative; /* 新增：确保绝对定位子元素相对于此容器 */
}
.form-row {
  display: flex;
  gap: 16px;
  align-items: flex-end;
  margin-bottom: 12px;
}
.form-item-group {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  margin-bottom: 4px;
}
.label-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 4px;
  position: relative;
  height: 17px;
}
.form-item-group label {
  font-size: 12px;
  color: var(--text-secondary);
  margin-bottom: 6px;
  line-height: 1.5;
}
.trigger-inputs {
  display: flex;
  gap: 8px;
  width: 100%;
}

.compact-wrapper {
  height: 40px;
  flex: 1;
  min-width: 0;
}
.split-labels-row {
  display: flex;
  gap: 8px;
  width: 100%;
  margin-bottom: 6px;
}
.split-labels-row label {
  margin-bottom: 0;
  color: var(--text-secondary);
}
.trigger-ratio-labels-row label {
  text-align: left;
}
.text-center {
  text-align: center;
}
.preview-box {
  display: flex;
  align-items: center;
  border: 1px solid var(--border-color);
  border-radius: 4px;
  height: 40px;
  background: var(--bg-input);
  padding: 0 4px;
  width: 100%;
}
.preview-item {
  flex: 1;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  line-height: 1.1;
  min-width: 0;
}
.p-val {
  font-size: 13px;
  font-weight: bold;
  white-space: nowrap;
}
.up .p-val {
  color: var(--accent-green);
}
.down .p-val {
  color: var(--accent-red);
}
.center .p-val {
  color: var(--text-primary);
}
.v-line {
  width: 1px;
  height: 20px;
  background: var(--border-color);
  margin: 0 2px;
}
.split-inputs-row {
  display: flex;
  gap: 8px;
  width: 100%;
}
.trigger-ratio-col {
  flex: 3 1 0;
  min-width: 0;
}
.trigger-ratio-col-half {
  flex: 1 1 0;
}
.trigger-ref-col {
  flex: 1 1 0;
  min-width: 56px;
}
.trigger-ratio-label-spacer {
  width: 100%;
}
.trigger-ref-tooltip-wrap {
  position: relative;
  display: flex;
  align-items: stretch;
  width: 100%;
}
.trigger-ref-tooltip-wrap :deep(.floating-tooltip-trigger) {
  display: flex;
  width: 100%;
  height: 100%;
}
.trigger-price-ref-btn {
  width: 100%;
  height: 40px;
  border: 1px solid var(--border-color);
  background: var(--bg-input);
  color: var(--text-primary);
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
  font-weight: 400;
  white-space: nowrap;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.2s;
  padding: 0 6px;
}
.trigger-price-ref-btn:hover {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}
.flex-1 {
  flex: 1;
  min-width: 0; /* Critical for preventing overflow */
}
.toggle-button {
  height: 40px;
  border: 1px solid var(--border-color);
  background: var(--bg-input);
  color: var(--text-primary);
  border-radius: 4px;
  cursor: pointer;
  font-size: 11px;
  transition: all 0.2s;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  padding: 0 4px;
  margin: 0;
}
.toggle-button:hover {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}
.action-btn {
  height: 40px;
  background-color: var(--accent-green);
  color: white;
  border: none;
  border-radius: 4px;
  font-weight: 600;
  cursor: pointer;
  width: 100%;
  margin-top: 0;
}
.action-btn:disabled {
  background-color: var(--bg-segment);
  color: var(--text-secondary);
  cursor: not-allowed;
}

.callback-wrapper {
  padding-right: 0;
}
.padding-left {
  padding-left: 12px;
}

.joined-btns-col {
  display: flex;
  flex-direction: column;
  height: 100%;
  width: 20px;
  border-left: 1px solid var(--border-color);
}
.jb-btn-v {
  flex: 1;
  width: 100%;
  border: none;
  background: transparent;
  color: var(--text-primary);
  font-weight: bold;
  cursor: pointer;
  font-size: 10px;
  transition: background 0.2s;
}
.jb-btn-v:hover {
  background-color: var(--bg-segment-active);
  color: var(--accent-gold);
}
.plus {
  border-bottom: 1px solid var(--border-color);
}
</style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
