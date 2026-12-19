<!-- src/components/strategies/StrategyManualEntry.vue -->
<script setup>
import { tGlobal } from '@/i18n'
import { ref, computed, watch } from 'vue'
import AmountSlider from '@/components/shared/AmountSlider.vue'
import BaseAmountTemporaryUnlockButton from '@/components/shared/BaseAmountTemporaryUnlockButton.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import HyperliquidHip3SymbolBadge from '@/components/shared/HyperliquidHip3SymbolBadge.vue'
import TradePairSymbolInput from '@/components/shared/TradePairSymbolInput.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import { useLockControl } from '@/composables/shared/useLockControl'
import { useHyperliquidTradePairSubmitBlocked } from '@/composables/hyperliquid/useHyperliquidTradePairSelection'
import { alertSubmitBlockReason } from '@/utils/submitValidation'

const props = defineProps({
  // 标准 Props
  symbol: String,
  suggestedSymbol: String,
  quoteCurrency: String,
  orderMode: String,
  amount: [Number, String],
  maxPosition: [Number, String], // 交易所持仓 (用于 MAX 按钮)
  exchangeAvgPrice: [Number, String], // 交易所真实持仓均价 (用于均价占位提示)
  planQuota: [Number, String], // 计划剩余配额 (用于校验)
  isFetchingPos: Boolean,
  isSubmitting: Boolean,
  mode: { type: String, default: 'STANDALONE' },
  presetParams: { type: Object, default: () => ({}) },
  lockedFields: { type: Array, default: () => [] },
  submitBlockedReason: { type: String, default: '' },

  // 继承自 Chase 的一些通用 Props (用于保持兼容)
  marketType: String,
  futuresSide: String,
})

const emit = defineEmits([
  'update:futuresSide',
  'update:orderMode',
  'update:amount',
  'update:symbol',
  'update:quoteCurrency',
  'toggleQuote',
  'submitTask', // 提交配置
  'refreshPosition', // 刷新持仓 (用于自动获取)
  'handleTabComplete',
  'fillMax',
])

const update = (key, val) => emit(`update:${key}`, val)
const { isLocked, lockClass } = useLockControl(props)
const hyperliquidSubmitBlocked = useHyperliquidTradePairSubmitBlocked()
const manualEntrySubmitBlockedReason = computed(
  () =>
    props.submitBlockedReason ||
    (hyperliquidSubmitBlocked.value
      ? tGlobal('ui.app.text.hyperliquid_trade_pair_confirm_first')
      : ''),
)
const manualEntryGuardedSubmitDisabled = computed(
  () => props.isSubmitting || hyperliquidSubmitBlocked.value || Boolean(props.submitBlockedReason),
)

// --- 内部状态 ---
const entryPrice = ref('')
const makerTaker = ref('MAKER')
const manualEntrySliderValue = ref(0)
const manualEntryIsSliderDragging = ref(false)
const SLIDER_NODES = [0, 25, 33, 50, 66, 75, 100]

// --- 监听 Amount 变化更新滑块 ---
watch(
  () => props.amount,
  (newVal) => {
    if (manualEntryIsSliderDragging.value) return
    if (!props.maxPosition || parseFloat(props.maxPosition) <= 0) {
      manualEntrySliderValue.value = 0
      return
    }
    const amt = parseFloat(newVal) || 0
    const max = parseFloat(props.maxPosition)
    let pct = (amt / max) * 100
    pct = Math.max(0, Math.min(100, pct))
    if (Math.abs(pct - manualEntrySliderValue.value) > 0.01) {
      manualEntrySliderValue.value = pct
    }
  },
)

// --- 滑块处理 ---
const manualEntryHandleSliderChange = (pct) => {
  manualEntryIsSliderDragging.value = true
  if (!props.maxPosition || parseFloat(props.maxPosition) <= 0) return

  const total = parseFloat(props.maxPosition)
  const target = total * (pct / 100)

  // 简单的精度处理
  let valStr = target.toFixed(6).replace(/\.?0+$/, '')
  update('amount', valStr)

  setTimeout(() => {
    manualEntryIsSliderDragging.value = false
  }, 100)
}

// --- 盈亏预览计算 (未实现盈亏) ---
const manualEntryEstimatedPnl = computed(() => {
  if (!props.presetParams?.currentPrice || !entryPrice.value || !props.amount) return null

  const curr = parseFloat(props.presetParams.currentPrice)
  const entry = parseFloat(entryPrice.value)
  const qty = parseFloat(props.amount)

  if (isNaN(curr) || isNaN(entry) || isNaN(qty)) return null

  const isLong = props.futuresSide === 'BUY'
  const diff = isLong ? curr - entry : entry - curr

  return (diff * qty).toFixed(2)
})

const manualEntryPnlColorClass = computed(() => {
  if (!manualEntryEstimatedPnl.value) return ''
  const val = parseFloat(manualEntryEstimatedPnl.value)
  if (val > 0) return 'text-green'
  if (val < 0) return 'text-red'
  return ''
})

const manualEntryToPositiveNumber = (value) => {
  const parsed = Number(value)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null
}

const manualEntryExchangeAvgPriceText = computed(() => {
  const avg = manualEntryToPositiveNumber(props.exchangeAvgPrice)
  if (avg === null) return ''
  return avg.toFixed(6).replace(/\.?0+$/, '')
})

const manualEntryEntryPricePlaceholder = computed(
  () => manualEntryExchangeAvgPriceText.value || tGlobal('strategy.strategy_manual_entry.placeholder.please_enter'),
)

const manualEntryFillEntryPriceFromPlaceholder = () => {
  if (String(entryPrice.value || '').trim() !== '') return
  if (!manualEntryExchangeAvgPriceText.value) return
  entryPrice.value = manualEntryExchangeAvgPriceText.value
}

// --- 提交处理 ---
const manualEntryHandleSubmit = () => {
  if (alertSubmitBlockReason(props.submitBlockedReason)) return

  // 组装参数
  const payload = {
    strategy_name: 'manual_entry',
    entry_price: entryPrice.value,
    amount: props.amount,
    maker_taker: makerTaker.value,
    // 其他必要的
    marketType: props.marketType || 'FUTURES',
    market_type: props.marketType || 'FUTURES',
    symbol: props.symbol,
    quoteCurrency: props.quoteCurrency,
    quote_currency: props.quoteCurrency,
    side: props.futuresSide,
    futuresSide: props.futuresSide,
    action: 'OPEN',
    futuresAction: 'OPEN',
    orderMode: props.orderMode === 'BY_QUOTE' ? 'BY_QUOTE' : 'BY_BASE',
  }

  // 校验
  const symbolText = String(payload.symbol ?? '').trim()
  if (!symbolText) return alert(tGlobal('strategy.strategy_wick.dialog.enter_trading_pair'))
  if (!payload.amount || parseFloat(payload.amount) <= 0) return alert(tGlobal('strategy.strategy_manual_entry.dialog.enter_valid_quantity'))
  if (!payload.entry_price || parseFloat(payload.entry_price) <= 0) return alert(tGlobal('strategy.strategy_manual_entry.dialog.enter_average_opening_price'))

  // 配额校验 (使用 planQuota)
  const remainingQuota = parseFloat(props.planQuota || 0)

  // 只要还有配额限制(即大于0)，就进行校验
  if (remainingQuota > 0) {
    const qty = parseFloat(payload.amount)
    const price = parseFloat(payload.entry_price)

    // 区分 币本位(BY_BASE) 和 U本位(BY_QUOTE)
    if (payload.orderMode === 'BY_BASE') {
      // 币本位：消耗配额 = 数量(Coin)
      const costCoin = qty
      // 获取币种单位 (例如 BTC)
      const coinUnit = props.symbol ? props.symbol.split('/')[0] : tGlobal('strategy.strategy_manual_entry.text.currency')

      if (costCoin > remainingQuota + 0.00000001) {
        alert(
          tGlobal('strategy.strategy_manual_entry.dialog.entered_open_positions_param0_param1_which_exceeds_planned_remaining_quota_param2_param3_enter_fewer', { p0: costCoin, p1: coinUnit, p2: remainingQuota, p3: coinUnit }),
        )
        return
      }
    } else {
      // U本位 (BY_QUOTE)：消耗配额 = 数量 * 价格 = U价值
      const costU = qty * price

      if (costU > remainingQuota + 0.0001) {
        alert(
          tGlobal('strategy.strategy_manual_entry.dialog.cost_contributed_entering_opened_position_param0_u_which_exceeds_planned_remaining_quota_param1_u', { p0: costU.toFixed(4), p1: remainingQuota.toFixed(2) }),
        )
        return
      }
    }
  }

  emit('submitTask', payload)
}

const manualEntryHandleMax = () => {
  if (props.maxPosition) update('amount', props.maxPosition)
}
</script>

<template>
  <div class="strategy-wrapper">
    <!-- Help Icon -->
    <div class="abs-help-container">
      <InfoIcon :title="$t('strategy.strategy_manual_entry.tooltip.manual_entry_description')" align="right" width="320px">
        <div class="tt-desc">
          <b>{{ $t('strategy.strategy_manual_entry.text.function') }}</b>{{ $t('strategy.strategy_manual_entry.text.enter_position_manually_opened_chicken_feet_strategy_01_so_taken_cfswing01') }}
        </div>
        <div class="tt-divider-small"></div>
        <div class="tt-item">
          <b>{{ $t('strategy.strategy_manual_entry.text.influence') }}</b>
          <br />{{ $t('strategy.strategy_manual_entry.text.immediately_entry_converted_completed_which_regarded_real_opening_included_dynamic_unrealized_profit_loss') }} <br />{{ $t('strategy.strategy_manual_entry.text.automatically_trigger_tp_take_profit_guarantee_pending_orders_occupy_remaining_quota_plan') }}
        </div>
      </InfoIcon>
    </div>

    <!-- Row 1: 方向 & 模式 -->
    <div class="form-row order-entry-aligned-row">
      <!-- 左侧：方向 -->
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_manual_entry.text.direction') }}</label>
        <div class="segmented-control" :class="lockClass('futuresSide')">
          <!-- 这里的 id 加前缀 me_ 防止冲突 -->
          <input autocomplete="off"
            type="radio"
            id="me_open"
            value="BUY"
            :checked="props.futuresSide === 'BUY'"
            @change="update('futuresSide', 'BUY')"
            :disabled="isLocked('futuresSide')"
          />
          <label for="me_open">{{ $t('strategy.strategy_manual_entry.text.opened_long') }}</label>

          <input autocomplete="off"
            type="radio"
            id="me_short"
            value="SELL"
            :checked="props.futuresSide === 'SELL'"
            @change="update('futuresSide', 'SELL')"
            :disabled="isLocked('futuresSide')"
          />
          <label for="me_short">{{ $t('strategy.strategy_manual_entry.text.opened_short') }}</label>
        </div>
      </div>
      <!-- 右侧：模式 -->
      <div class="form-item-group">
        <div class="order-mode-label-row">
          <label>{{ $t('strategy.strategy_manual_entry.text.order_mode') }}</label>
          <BaseAmountTemporaryUnlockButton :show="orderMode === 'BY_BASE'" />
        </div>
        <div class="segmented-control" :class="lockClass('orderMode')">
          <input autocomplete="off" type="radio" id="me_quote" value="BY_QUOTE" :checked="props.orderMode === 'BY_QUOTE'" @change="update('orderMode', 'BY_QUOTE')" :disabled="isLocked('orderMode')" />
          <label for="me_quote">{{ $t('strategy.strategy_manual_entry.text.by_amount_u') }}</label>

          <input autocomplete="off" type="radio" id="me_base" value="BY_BASE" :checked="props.orderMode !== 'BY_QUOTE'" @change="update('orderMode', 'BY_BASE')" :disabled="isLocked('orderMode')" />
          <label for="me_base">{{ $t('strategy.strategy_manual_entry.text.by_currency_amount') }}</label>
        </div>
      </div>
    </div>

    <!-- Row 2: 交易对 & 数量 -->
    <div class="form-row order-entry-aligned-row">
      <!-- 左侧：交易对 -->
      <div class="form-item-group">
        <div class="label-row">
          <label>{{ $t('strategy.strategy_manual_entry.text.trading_pair') }}</label>
          <RefreshBtn @click="emit('refreshPosition')" :title="$t('strategy.strategy_manual_entry.tooltip.refresh_exchange_positions')" />
        </div>
        <TradePairSymbolInput
          :class="lockClass('symbol')"
          :symbol="props.symbol"
          :suggested-symbol="suggestedSymbol"
          :quote-currency="props.quoteCurrency"
          :disabled="isLocked('symbol')"
          @update:symbol="update('symbol', $event)"
          @update:quoteCurrency="update('quoteCurrency', $event)"
          @tab-complete="emit('handleTabComplete')"
          @toggle-quote="emit('toggleQuote')"
        />
      </div>

      <!-- 右侧：数量 -->
      <div class="form-item-group">
        <div class="label-row space-between">
          <label>{{ $t('strategy.strategy_manual_entry.text.enter_opening_quantity') }}</label>
          <div v-if="manualEntryEstimatedPnl" class="input-hint-text" ref="manualPnlRef">
            <span>{{ $t('strategy.strategy_manual_entry.text.estimated_contribution_profit_loss') }} </span>
            <span class="bold-val" :class="manualEntryPnlColorClass">
              {{ parseFloat(manualEntryEstimatedPnl) > 0 ? '+' : '' }}{{ manualEntryEstimatedPnl }}
            </span>
            <span> U</span>
          </div>
        </div>
        <div class="input-wrapper suffix-input">
          <input autocomplete="off"
            v-number-input
            min="0"
            type="number"
            :value="amount"
            @input="update('amount', $event.target.value)"
            @keydown.tab.prevent="manualEntryHandleMax"
            :placeholder="props.maxPosition ? String(props.maxPosition) : '0.00'"
            class="no-border"
            style="color: var(--accent-gold); font-weight: bold"
          />
          <span class="max-btn" @click="manualEntryHandleMax">MAX</span>
        </div>
      </div>
    </div>

    <!-- Row 3: 价格/均价/类型 & 确认 -->
    <div class="form-row order-entry-aligned-row trail-final-row">
      <!-- 左侧：三分区 (实时价格 / 开仓均价 / 按钮) -->
      <div class="form-item-group">
        <div class="split-labels-row">
          <label class="flex-1 label-realtime">{{ $t('strategy.strategy_manual_entry.text.real_time_price') }}</label>
          <label class="flex-1 label-entry">{{ $t('strategy.strategy_manual_entry.text.enter_average_opening_price') }}</label>
          <label class="flex-1 label-type">{{ $t('strategy.strategy_manual_entry.text.transaction_type') }}</label>
        </div>
        <div class="split-inputs-row">
          <!-- A: 实时价格 -->
          <div class="input-wrapper flex-1 readonly-wrapper">
            <span class="readonly-text">{{ props.presetParams?.currentPrice || '--' }}</span>
          </div>
          <!-- B: 开仓均价 -->
          <div class="input-wrapper flex-1">
            <input autocomplete="off"
              v-number-input
              min="0"
              type="number"
              v-model="entryPrice"
              :placeholder="manualEntryEntryPricePlaceholder"
              class="no-border"
              style="color: var(--accent-gold); font-weight: bold; text-align: center"
              @keydown.tab.exact="manualEntryFillEntryPriceFromPlaceholder"
            />
          </div>
          <!-- C: Maker/Taker -->
          <button
            class="toggle-button flex-1"
            @click="makerTaker = makerTaker === 'MAKER' ? 'TAKER' : 'MAKER'"
          >
            {{ makerTaker === 'MAKER' ? 'Maker' : 'Taker' }}
          </button>
        </div>
      </div>

      <!-- 右侧：滑块 + 按钮 -->
      <div class="form-item-group flex-col-between">
        <!-- 上方：滑块 -->
        <div class="slider-row-full">
          <AmountSlider
            v-model="manualEntrySliderValue"
            @change="manualEntryHandleSliderChange"
            :snap-nodes="SLIDER_NODES"
          />
        </div>
        <!-- 下方：按钮 -->
        <GuardedActionButton
          :button-class="['action-btn', { 'btn-red': props.futuresSide === 'SELL' }]"
          :disabled="manualEntryGuardedSubmitDisabled"
          :disabled-reason="manualEntrySubmitBlockedReason"
          @click="manualEntryHandleSubmit"
        >
          {{
            hyperliquidSubmitBlocked
              ? $t('ui.app.text.hyperliquid_trade_pair_confirm_first')
              : isSubmitting
                ? $t('strategy.strategy_manual_entry.text.is_submitting')
                : $t('strategy.strategy_manual_entry.text.confirm_configuration')
          }}
        </GuardedActionButton>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* === 布局基础 === */
.strategy-wrapper {
  display: flex;
  flex-direction: column;
  position: relative;
}
.abs-help-container {
  position: absolute;
  top: -13px;
  right: -17px;
  z-index: 20;
}

/* === 行列布局 === */
.form-row {
  display: flex;
  gap: 20px;
  align-items: flex-end;
  margin-bottom: 12px;
}
.form-item-group {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  position: relative;
}
.trail-final-row {
  align-items: stretch; /* 让左右高度拉伸一致 */
}
.flex-col-between {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 0px; /* 上下滑块和按钮之间的间距由各自 margin 控制 */
}

/* === 标签行 === */
.label-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 4px;
  height: 17px;
  position: relative;
}
.label-row.space-between {
  justify-content: space-between;
}
.label-row label,
.form-item-group label {
  font-size: 12px;
  color: var(--text-secondary);
  margin-bottom: 6px;
  white-space: nowrap;
}
.split-labels-row {
  display: flex;
  gap: 8px;
  width: 100%;
  margin-bottom: 6px;
}
.split-labels-row label {
  font-size: 12px;
  color: var(--text-secondary);
  margin-bottom: 0;
  /* 默认居中，与下方居中的输入框/按钮对应 */
  text-align: center;
}

/* === 标签独立微调区 === */
.label-realtime {
  /* 示例：向右微调 2px */
  transform: translateX(-15px);
}
.label-entry {
  /* 示例：向左微调 5px */
  /* margin-left: -5px; */
  transform: translateX(0px);
}
.label-type {
  /* 示例：微调位置 */
  transform: translateX(-7px);
}

/* === 输入框组 === */
.split-inputs-row {
  display: flex;
  gap: 8px;
  width: 100%;
  align-items: center;
}
.flex-1 {
  flex: 1;
  min-width: 0;
}

/* === 静态框 (已废弃，改用 .segmented-control) === */

/* === 输入框 === */

.no-border {
  border: none;
  background: transparent;
  color: var(--text-primary);
  width: 100%;
  outline: none;
}

.separator {
  color: var(--text-tertiary);
  margin: 0 4px;
}

.suffix-input {
  padding-right: 8px;
}

/* === 按钮 === */
.max-btn {
  font-size: 11px;
  color: var(--accent-gold);
  cursor: pointer;
  font-weight: bold;
  user-select: none;
  margin-left: 8px;
}
.max-btn:hover {
  filter: brightness(1.2);
}

.readonly-wrapper {
  background: var(--bg-card);
  justify-content: center;
}
.readonly-text {
  color: var(--accent-gold);
  font-weight: bold;
  font-size: 14px;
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
}
.toggle-button:hover {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}

.slider-row-full {
  width: 100%;
  height: 20px; /* 给滑块留足高度 */
  display: flex;
  align-items: center;
  /* 确保滑块在按钮上方垂直居中或贴底 */
  margin-bottom: auto;
  padding-top: 4px;
}

.action-btn {
  width: 100%;
  height: 40px;
  background-color: var(--accent-green);
  color: white;
  font-weight: 600;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  font-size: 14px;
}
.action-btn:hover {
  filter: brightness(1.1);
}
.action-btn.btn-red {
  background-color: var(--accent-red);
}
.action-btn:disabled {
  background-color: var(--bg-segment);
  color: var(--text-secondary);
  cursor: not-allowed;
}

/* Segmented Control Styles */
.segmented-control {
  display: flex;
  background-color: var(--bg-segment);
  border-radius: 4px;
  padding: 3px;
  height: 40px;
  align-items: stretch;
  min-width: 100px;
}
.segmented-control input {
  display: none;
}
.segmented-control label {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 500;
  color: var(--text-secondary);
  cursor: pointer;
  transition: all 0.2s;
  margin: 0 !important;
}
.segmented-control input:checked + label {
  background-color: var(--bg-segment-active);
  color: var(--text-primary);
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.04);
}
/* 开多/开空颜色 */
.segmented-control input[value='BUY']:checked + label {
  background-color: var(--accent-green) !important;
  color: white !important;
}
.segmented-control input[value='SELL']:checked + label {
  background-color: var(--accent-red) !important;
  color: white !important;
}
/* 禁用样式 */
</style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
