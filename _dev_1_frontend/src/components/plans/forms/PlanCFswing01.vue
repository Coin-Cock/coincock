<!-- src/components/plans/PlanCFswing01.vue -->
<script setup>
import OkxMarginModeButton from '@/components/shared/OkxMarginModeButton.vue'
import { provideOkxMarginMode } from '@/composables/market/useOkxMarginMode'
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { createTradePairConfigBindings } from '@/composables/user/tradePairConfigBindings'
import { tGlobal } from '@/i18n'
import PlanDispatchAction from '@/components/plans/shared/PlanDispatchAction.vue'
import { ref, computed, watch, onMounted } from 'vue'
import BaseAmountTemporaryUnlockButton from '@/components/shared/BaseAmountTemporaryUnlockButton.vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue' // 
import HyperliquidHip3SymbolBadge from '@/components/shared/HyperliquidHip3SymbolBadge.vue'
import TradePairSymbolInput from '@/components/shared/TradePairSymbolInput.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import { useToast } from '@/composables/shared/useToast'
import { useBaseData } from '@/composables/app/useBaseData'
import { useFeeRateSettingsState } from '@/composables/settings/useFeeRateSettings'
import { POSITION_SCENE_KEYS } from '@/composables/market/runtimeSceneLabels'
import {
  alertSubmitBlockReason,
  isTradePairCompleteForConvenientQuoteMode,
  isSubmitFiniteNumber,
  isSubmitPositiveNumber,
  resolveFirstSubmitBlockReason,
} from '@/utils/submitValidation'
import { resolvePredictionMarketPlanBlockedReason } from '@/composables/predictionMarkets/predictionMarketPlanGuards'

const props = defineProps({
  symbol: String,
  suggestedSymbol: String,
  quoteCurrency: String,
  selectedAccount: String,
  isSubmitting: Boolean,
  hyperliquidSubmitBlocked: { type: Boolean, default: false },
  copiedPlan: { type: Object, default: null },
  copiedPlanVersion: { type: Number, default: 0 },
})

const planCf01PmBlockedReason = computed(() =>
  resolvePredictionMarketPlanBlockedReason({
    selectedAccount: props.selectedAccount,
    planKey: 'CFSWING01',
    cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first_plan'),
  }),
)

const emit = defineEmits(['update:symbol', 'update:quoteCurrency', 'handleTabComplete', 'toggleQuote', 'execute-plan'])
const autoDispatch = ref(true)
const { addToast } = useToast()
const { convenientQuoteUnitEnabled } = useBaseData()
const { feeRateSnapshot, resolveFeeRatePercent } = useFeeRateSettingsState()

const PLAN_CF_DIRECTION_KEY = 'plan_cf_direction'
const CF_DIRECTION_OPTIONS = ['OPEN_LONG', 'OPEN_SHORT']
const planCfGetStoredDirection = () => {
  const saved = localStorage.getItem(PLAN_CF_DIRECTION_KEY)
  return CF_DIRECTION_OPTIONS.includes(saved) ? saved : 'OPEN_SHORT'
}

// --- 表单状态 ---
const direction = ref(planCfGetStoredDirection()) // OPEN_LONG | OPEN_SHORT
const orderMode = ref('BY_QUOTE')
const totalAmount = ref('')

const estimatedGlobalAvgPrice = ref('')
const estimatedGlobalStopLossPrice = ref('')

// 全局风控
const globalStopLossRatio = ref(2.0)
const riskRewardRatio = ref(2.0)

const PLAN_CF01_PREMIUM_MODE_SMART = 'SMART'
const PLAN_CF01_PREMIUM_MODE_MANUAL = 'MANUAL'
const PLAN_CF01_PREMIUM_MODE_STORAGE_KEY = 'paw01_be_premium_mode_select'
const PLAN_CF01_MANUAL_RATE_STORAGE_KEY = 'paw01_be_manual_premium_rate'

// 保本损参数
const beTriggerRoi = ref(2.0)
const bePremiumType = ref(
  String(localStorage.getItem(PLAN_CF01_PREMIUM_MODE_STORAGE_KEY) || '').trim().toUpperCase() ===
    PLAN_CF01_PREMIUM_MODE_MANUAL
    ? PLAN_CF01_PREMIUM_MODE_MANUAL
    : PLAN_CF01_PREMIUM_MODE_SMART,
)
const bePremiumRate = ref(0.0275)

const PLAN_CF01_PREMIUM_OPTIONS = [
  { value: PLAN_CF01_PREMIUM_MODE_SMART, label: tGlobal('ui.app.text.settings_fee_rate_mode_smart') },
  { value: PLAN_CF01_PREMIUM_MODE_MANUAL, label: tGlobal('ui.app.text.settings_fee_rate_mode_manual') },
]

const normalizePlanCf01PremiumMode = (rawMode) =>
  String(rawMode || '').trim().toUpperCase() === PLAN_CF01_PREMIUM_MODE_MANUAL
    ? PLAN_CF01_PREMIUM_MODE_MANUAL
    : PLAN_CF01_PREMIUM_MODE_SMART

const readStoredPlanCf01ManualRate = () => {
  const saved = localStorage.getItem(PLAN_CF01_MANUAL_RATE_STORAGE_KEY)
  const parsed = Number(saved)
  return Number.isFinite(parsed) ? parsed : null
}

const resolvedPlanCf01SmartPremiumRate = computed(() =>
  resolveFeeRatePercent({
    selectedAccount: props.selectedAccount,
    quoteCurrency: props.quoteCurrency,
    marketType: 'FUTURES',
    sideKey: 'taker',
    fallback: bePremiumRate.value || 0.05,
  }),
)

const isPlanCf01SmartPremiumMode = computed(
  () => normalizePlanCf01PremiumMode(bePremiumType.value) === PLAN_CF01_PREMIUM_MODE_SMART,
)

const planCfSetPremiumMode = (mode) => {
  const normalizedMode = normalizePlanCf01PremiumMode(mode)
  bePremiumType.value = normalizedMode
  if (normalizedMode === PLAN_CF01_PREMIUM_MODE_SMART) {
    bePremiumRate.value = resolvedPlanCf01SmartPremiumRate.value
    return
  }
  const storedRate = readStoredPlanCf01ManualRate()
  if (storedRate !== null) {
    bePremiumRate.value = storedRate
  }
}

const planCf01ApplyCopiedPlan = (payload) => {
  if (!payload || payload.type !== 'plan_both_CFswing01' || !payload.params) return
  const params = payload.params
  autoDispatch.value = params.autoDispatch === true
  direction.value = String(params.direction || direction.value).trim() || direction.value
  orderMode.value = String(params.orderMode || orderMode.value).trim() || orderMode.value
  totalAmount.value = params.totalAmount ?? totalAmount.value
  globalStopLossRatio.value = Number(params.globalStopLossRatio ?? globalStopLossRatio.value)
  riskRewardRatio.value = Number(params.profitLossRatio ?? riskRewardRatio.value)
  beTriggerRoi.value = Number(params.beTriggerRoi ?? beTriggerRoi.value)
  bePremiumType.value = normalizePlanCf01PremiumMode(params.bePremiumType ?? bePremiumType.value)
  bePremiumRate.value = Number(params.bePremiumRate ?? bePremiumRate.value)
}

watch(
  () => [props.copiedPlanVersion, props.copiedPlan],
  ([, payload]) => {
    planCf01ApplyCopiedPlan(payload)
  },
  { deep: true, immediate: true },
)

watch(
  [
    () => bePremiumType.value,
    () => props.selectedAccount,
    () => props.quoteCurrency,
    () => feeRateSnapshot.value?.rows,
  ],
  ([premiumMode]) => {
    const normalizedMode = normalizePlanCf01PremiumMode(premiumMode)
    if (premiumMode !== normalizedMode) {
      bePremiumType.value = normalizedMode
      return
    }
    if (normalizedMode !== PLAN_CF01_PREMIUM_MODE_SMART) return
    if (String(bePremiumRate.value) !== String(resolvedPlanCf01SmartPremiumRate.value)) {
      bePremiumRate.value = resolvedPlanCf01SmartPremiumRate.value
    }
  },
  { immediate: true },
)

// --- 计算属性 ---

const estimatedLoss = computed(() => {
  try {
    const total = parseFloat(totalAmount.value)
    const ratio = parseFloat(globalStopLossRatio.value) / 100
    if (isNaN(total) || isNaN(ratio) || total <= 0) return ''

    const loss = total * ratio
    // 文案调整
    if (orderMode.value === 'BY_BASE' && !props.symbol) return tGlobal('plan.plan_cfswing01.text.enter_trading_pair_estimation')
    const unit = orderMode.value === 'BY_QUOTE' ? 'U' : props.symbol || tGlobal('plan.plan_cfswing01.text.currency')
    return tGlobal('plan.plan_cfswing01.text.total_floating_loss_positions_param0_param1_global_stop_loss_triggered', { p0: parseFloat(loss.toPrecision(6)), p1: unit })
  } catch {
    return ''
  }
})

const takeProfitRatio = computed(() => {
  const sl = parseFloat(globalStopLossRatio.value)
  const rr = parseFloat(riskRewardRatio.value)
  if (!Number.isFinite(sl) || sl < 0) return 0
  if (!Number.isFinite(rr) || rr < 0) return 0
  return parseFloat((sl * rr).toFixed(4))
})

const takeProfitRatioDisplay = computed(() => {
  const val = parseFloat(takeProfitRatio.value)
  if (!Number.isFinite(val)) return '0'
  return parseFloat(val.toFixed(4)).toString()
})

const planCfBeActivationPlaceholder = computed(() => {
  const beRaw = String(beTriggerRoi.value ?? '').trim()
  if (beRaw) return ''

  const slRaw = String(globalStopLossRatio.value ?? '').trim()
  if (!slRaw) return ''

  const slNum = parseFloat(slRaw)
  if (!Number.isFinite(slNum)) return ''
  return slRaw
})

const planCfResolvedBeTriggerRoiText = computed(() => {
  const directText = String(beTriggerRoi.value ?? '').trim()
  const fallbackText = String(planCfBeActivationPlaceholder.value || '').trim()
  const sourceText = directText || fallbackText
  const parsed = parseFloat(sourceText)
  if (!Number.isFinite(parsed) || parsed <= 0) return '0'
  return parseFloat(parsed.toFixed(4)).toString()
})

const planCfBeExecutionReadonlyText = computed(() => {
  const directText = String(beTriggerRoi.value ?? '').trim()
  if (!directText) return ''
  return tGlobal('plan.plan_cfswing01.text.be_execution_locked_desc_param0', {
    p0: planCfResolvedBeTriggerRoiText.value,
  })
})

const estimatedProfit = computed(() => {
  try {
    const rrRaw = String(riskRewardRatio.value ?? '').trim()
    if (!rrRaw) return ''
    const total = parseFloat(totalAmount.value)
    const ratio = parseFloat(takeProfitRatio.value) / 100
    if (!Number.isFinite(total) || total <= 0) {
      return tGlobal('plan.plan_cfswing01.text.take_profit_ratio_per_position_param0', { p0: takeProfitRatioDisplay.value })
    }
    if (isNaN(ratio) || ratio <= 0) {
      return tGlobal('plan.plan_cfswing01.text.take_profit_ratio_per_position_param0', { p0: '0' })
    }

    const profit = total * ratio
    // 文案调整
    const unit = orderMode.value === 'BY_QUOTE' ? 'U' : props.symbol || tGlobal('plan.plan_cfswing01.text.currency')
    return tGlobal('plan.plan_cfswing01.text.opening_position_achieves_overall_plan_positions_trigger_profit_taking_total_profit_param0_param1', { p0: parseFloat(profit.toPrecision(6)), p1: unit })
  } catch {
    return ''
  }
})

const estimatedStopLossRatio = computed(() => {
  const avgPrice = parseFloat(estimatedGlobalAvgPrice.value)
  const stopPrice = parseFloat(estimatedGlobalStopLossPrice.value)

  if (!Number.isFinite(avgPrice) || avgPrice <= 0) return null
  if (!Number.isFinite(stopPrice) || stopPrice <= 0) return null

  const ratio =
    direction.value === 'OPEN_LONG'
      ? ((avgPrice - stopPrice) / avgPrice) * 100
      : ((stopPrice - avgPrice) / avgPrice) * 100

  if (!Number.isFinite(ratio) || ratio <= 0) return null
  return parseFloat(ratio.toFixed(2))
})

const estimatedStopLossDirectionError = computed(() => {
  const avgPrice = parseFloat(estimatedGlobalAvgPrice.value)
  const stopPrice = parseFloat(estimatedGlobalStopLossPrice.value)

  if (!Number.isFinite(avgPrice) || avgPrice <= 0) return false
  if (!Number.isFinite(stopPrice) || stopPrice <= 0) return false

  return direction.value === 'OPEN_LONG'
    ? stopPrice > avgPrice
    : stopPrice < avgPrice
})

const estimatedStopLossRatioText = computed(() => {
  if (estimatedStopLossDirectionError.value) {
    return tGlobal('plan.plan_cfswing01.text.estimated_stop_loss_direction_error')
  }
  if (estimatedStopLossRatio.value === null) return '--'
  return `${estimatedStopLossRatio.value}%`
})

//  持久化逻辑
onMounted(() => {
  addToast({
    preference: 'cfswing01_guidance',
    title: tGlobal('plan.plan_cfswing01.tooltip.chicken_feet_strategy_operation_discipline'),
    message:
      tGlobal('plan.plan_cfswing01.tooltip.message'),
    type: 'warning',
    duration: 1000,
  })

  const configs = [
    { ref: globalStopLossRatio, key: 'paw01_global_sl' },
    { ref: beTriggerRoi, key: 'paw01_be_trigger' },
  ]
  configs.forEach(({ ref, key }) => {
    const saved = localStorage.getItem(key)
    if (saved) ref.value = parseFloat(saved)
  })

  const savedRr = localStorage.getItem('paw01_rr')
  if (savedRr) {
    riskRewardRatio.value = parseFloat(savedRr)
  } else {
    const savedTp = localStorage.getItem('paw01_tp')
    const sl = parseFloat(globalStopLossRatio.value)
    const tp = parseFloat(savedTp || 0)
    if (savedTp && Number.isFinite(sl) && sl > 0 && Number.isFinite(tp) && tp >= 0) {
      riskRewardRatio.value = parseFloat((tp / sl).toFixed(4))
    }
  }
  const savedManualRate = readStoredPlanCf01ManualRate()
  if (
    normalizePlanCf01PremiumMode(bePremiumType.value) === PLAN_CF01_PREMIUM_MODE_MANUAL &&
    savedManualRate !== null
  ) {
    bePremiumRate.value = savedManualRate
  }
})

watch([globalStopLossRatio, riskRewardRatio, beTriggerRoi], ([nSL, nRR, nBE]) => {
  if (nSL) localStorage.setItem('paw01_global_sl', nSL)
  if (nRR !== undefined && nRR !== null && nRR !== '') localStorage.setItem('paw01_rr', nRR)
  if (nSL !== undefined && nRR !== undefined) {
    const tp = parseFloat((parseFloat(nSL || 0) * parseFloat(nRR || 0)).toFixed(4))
    if (Number.isFinite(tp)) localStorage.setItem('paw01_tp', tp)
  }
  if (nBE) localStorage.setItem('paw01_be_trigger', nBE)
})

watch(direction, (val) => {
  if (!CF_DIRECTION_OPTIONS.includes(val)) return
  localStorage.setItem(PLAN_CF_DIRECTION_KEY, val)
})

// --- 方法 ---

const planCfChangeRatio = (field, delta) => {
  let targetRef = null
  if (field === 'sl') targetRef = globalStopLossRatio
  else if (field === 'tp') targetRef = riskRewardRatio
  else if (field === 'be') targetRef = beTriggerRoi
  else if (field === 'fee') targetRef = bePremiumRate // 新增 fee 支持

  if (targetRef) {
    let v = parseFloat(targetRef.value) || 0
    v += delta
    if (v < 0) v = 0
    // 小数位数处理
    const precision = field === 'fee' ? 4 : 2
    targetRef.value = parseFloat(v.toFixed(precision))
  }
}

const planCfApplyEstimatedStopLossRatio = () => {
  if (estimatedStopLossRatio.value === null) {
    alert(tGlobal('plan.plan_cfswing01.dialog.unable_calculate_estimated_stop_loss_ratio'))
    return
  }
  globalStopLossRatio.value = estimatedStopLossRatio.value
}

watch([bePremiumType, bePremiumRate], ([nPType, nPRate]) => {
  if (
    normalizePlanCf01PremiumMode(nPType) === PLAN_CF01_PREMIUM_MODE_MANUAL &&
    nPRate !== undefined &&
    nPRate !== ''
  ) {
    const val = parseFloat(nPRate)
    if (Number.isFinite(val)) {
      localStorage.setItem(PLAN_CF01_MANUAL_RATE_STORAGE_KEY, val)
    }
  }
})

const planCfHandleBeTriggerTabFill = () => {
  const beRaw = String(beTriggerRoi.value ?? '').trim()
  if (beRaw) return
  if (!planCfBeActivationPlaceholder.value) return
  beTriggerRoi.value = planCfBeActivationPlaceholder.value
}

const planCf01TradePairComplete = computed(() =>
  isTradePairCompleteForConvenientQuoteMode({
    convenientQuoteUnitEnabled: convenientQuoteUnitEnabled.value,
    symbol: props.symbol,
    quoteCurrency: props.quoteCurrency,
  }),
)

const planCf01SubmitBlockedReason = computed(() =>
  resolveFirstSubmitBlockReason([
    {
      valid: !planCf01PmBlockedReason.value,
      reason: planCf01PmBlockedReason.value,
    },
    {
      valid: planCf01TradePairComplete.value,
      reason: tGlobal('plan.plan_cfswing01.text.enter_trading_pair_estimation'),
    },
    {
      valid: isSubmitPositiveNumber(globalStopLossRatio.value),
      reason: tGlobal('plan.plan_cfswing01.dialog.global_stop_loss_ratio_required'),
    },
    {
      valid: isSubmitPositiveNumber(riskRewardRatio.value),
      reason: tGlobal('plan.plan_cfswing01.dialog.profit_loss_ratio_required'),
    },
    {
      valid: isSubmitPositiveNumber(beTriggerRoi.value),
      reason: tGlobal('plan.plan_cfswing01.dialog.be_trigger_roi_required'),
    },
    {
      when: !isPlanCf01SmartPremiumMode.value,
      valid: isSubmitFiniteNumber(bePremiumRate.value),
      reason: tGlobal('plan.plan_cfswing01.dialog.manual_be_premium_rate_required'),
    },
    {
      valid: isSubmitPositiveNumber(totalAmount.value),
      reason: tGlobal('plan.plan_cfswing01.dialog.enter_valid_total_planned_cost_u_slash_quantity'),
    },
  ]),
)

const planCf01SubmitDisabled = computed(
  () =>
    Boolean(planCf01SubmitBlockedReason.value) ||
    props.isSubmitting ||
    props.hyperliquidSubmitBlocked,
)

const planCfHandleExecute = () => {
  if (alertSubmitBlockReason(planCf01SubmitBlockedReason.value)) return

  const baseSymbol = String(props.symbol || '')
    .trim()
    .split('/')[0]
    .trim()
    .toUpperCase()
  const quoteSymbol = String(props.quoteCurrency || '')
    .trim()
    .toUpperCase()
  const fullSymbol = baseSymbol && quoteSymbol ? `${baseSymbol}/${quoteSymbol}` : ''

  if (!fullSymbol) {
    return alert(tGlobal('plan.plan_cfswing01.text.enter_trading_pair_estimation'))
  }

  if (!totalAmount.value || parseFloat(totalAmount.value) <= 0) {
    return alert(tGlobal('plan.plan_cfswing01.dialog.enter_valid_total_planned_cost_u_slash_quantity'))
  }

  const params = {
    type: 'plan_both_CFswing01',
    pnlPriceType: 'MARK',
    autoDispatch: autoDispatch.value,
    symbol: fullSymbol,
    direction: direction.value,
    orderMode: orderMode.value,
    totalAmount: totalAmount.value,
    dynamic_profit_enabled: false,
    dynamic_loss_enabled: true,
    globalStopLossRatio: globalStopLossRatio.value,
    profitLossRatio: riskRewardRatio.value,
    beTriggerRoi: beTriggerRoi.value,
    bePremiumType: bePremiumType.value,
    bePremiumRate: bePremiumRate.value,
  }
  const slots = [
    { index: 1, price: null, quota: null, isLocked: false, tasks: [] },
  ]
  const confirmMessage =
    tGlobal('plan.plan_cfswing01.text.confirm_message') +
    tGlobal('plan.plan_cfswing01.text.project_chicken_wing_strategy_01_cfswing01') +
    tGlobal('plan.plan_cfswing01.text.currency_param0', { p0: params.symbol || tGlobal('plan.plan_cfswing01.text.not_specified') }) +
    tGlobal('plan.plan_cfswing01.text.direction_param0', { p0: params.direction === 'OPEN_LONG' ? tGlobal('plan.plan_cfswing01.text.open_long') : tGlobal('plan.plan_cfswing01.text.open_short') }) +
    tGlobal('plan.plan_cfswing01.text.total_amount_param0', { p0: params.totalAmount }) +
    tGlobal('plan.plan_cfswing01.text.sure_want_create_plan')
  emit('execute-plan', {
    type: params.type,
    params: { ...params, ...okxMargin.payload() },
    openingSides: [params.direction === 'OPEN_LONG' ? 'LONG' : 'SHORT'],
    slots,
    confirmMessage,
  })
}

const planCfButtonClass = computed(() => {
  return direction.value === 'OPEN_SHORT' ? 'btn-red' : ''
})

const rememberedPositionSide = computed({
  get: () => direction.value.endsWith('LONG') ? 'LONG' : 'SHORT',
  set: (value) => { direction.value = `OPEN_${value}` },
})

usePageConfigMemory('plan:CFSWING01', {
  'CFSWING01.autoDispatch': { source: autoDispatch, allowed: [true, false], defaultValue: true },
  positionSide: { source: rememberedPositionSide, allowed: ['LONG', 'SHORT'], defaultValue: 'SHORT' },
  'orderMode': { source: orderMode, allowed: ['BY_QUOTE', 'BY_BASE'], defaultValue: 'BY_QUOTE' },
  'orderAmount': totalAmount,
  'CFSWING01.estimatedGlobalAvgPrice': estimatedGlobalAvgPrice,
  'CFSWING01.estimatedGlobalStopLossPrice': estimatedGlobalStopLossPrice,
  'CFSWING01.globalStopLossRatio': globalStopLossRatio,
  'CFSWING01.riskRewardRatio': riskRewardRatio,
  'beTriggerRoi': beTriggerRoi,
  'bePremiumType': bePremiumType,
  'bePremiumRate': bePremiumRate,
  ...createTradePairConfigBindings(
    computed({ get: () => props.symbol ?? '', set: (value) => emit('update:symbol', value) }),
    computed({ get: () => props.quoteCurrency ?? '', set: (value) => emit('update:quoteCurrency', value) }),
  ),
}, { enabled: () => !props.copiedPlan })
const okxMargin = provideOkxMarginMode(props)
</script>

<template>
  <div class="plan-wrapper">
    <!--  使用 InfoIcon 组件 -->
    <!-- align="right" 让它向左展开，width="320px" 设定宽版 -->
    <div class="abs-help-container">
      <InfoIcon :title="$t('plan.plan_cfswing01.tooltip.chicken_feet_strategy_01_band_slash_pin_only')" width="340px" align="right">
        <div class="tt-desc">
          {{ $t('plan.plan_cfswing01.text.this_strategy_adopts') }}<b>{{ $t('plan.plan_cfswing01.text.multi_threaded_position_isolation') }}</b>{{ $t('plan.plan_cfswing01.text.architecture_support') }}<b>{{ $t('plan.plan_cfswing01.text.fund_withdrawal') }}</b>{{ $t('plan.plan_cfswing01.text.and') }}<b>{{ $t('plan.plan_cfswing01.text.dynamic_correction') }}</b>{{ $t('plan.plan_cfswing01.text.specially_designed_high_frequency_bands_pin_market_conditions') }}
        </div>
        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('plan.plan_cfswing01.text.orientation_lock') }}</b><br />
          {{ $t('plan.plan_cfswing01.text.direction_long_slash_short_needs_clear_starting_strategy_positions_single_strategy_instance_only_allowed') }}
        </div>

        <div class="tt-item">
          <b>{{ $t('plan.plan_cfswing01.text.estimated_stop_loss_helper') }}</b><br />
          {{ $t('plan.plan_cfswing01.text.estimated_stop_loss_helper_desc') }}
        </div>

        <div class="tt-item">
          <b>{{ $t('plan.plan_cfswing01.text.independent_positions') }}</b><br />
          {{ $t('plan.plan_cfswing01.text.concept_independent_positions_introduced_minimum_management_unit_strategy_supports_multiple_positions_concurrently_position_independent') }}
        </div>

        <div class="tt-item">
          <b>{{ $t('plan.plan_cfswing01.text.take_profit_capital_guarantee_module') }}</b><br />
          {{ $t('plan.plan_cfswing01.text.position_opened_completed_system_automatically_derive_based_average_transaction_price_immediately') }}<b>{{ $t('plan.plan_cfswing01.text.take_profit_order_tp') }}</b>{{ $t('plan.plan_cfswing01.text.and') }}<b>{{ $t('plan.plan_cfswing01.text.breakeven_be') }}</b
          >{{ $t('plan.plan_cfswing01.text.system_takes_automatically_adjust_order_quantity_remaining_position_changes') }}
        </div>

        <div class="tt-item">
          <b>{{ $t('plan.plan_cfswing01.text.dynamic_closing_positions') }}</b><br />
          {{ $t('plan.plan_cfswing01.text.liquidation_order_position_completed_system_recover_part_original_cost_remaining_balance_global_plan_realizing') }}
        </div>

        <div class="tt-item">
          <b>{{ $t('plan.plan_cfswing01.text.global_circuit_breaker') }}</b><br />
          {{ $t('plan.plan_cfswing01.text.strategic_risk_control_real_time_monitoring_total_net_value_positions_once') }}<b>{{ $t('plan.plan_cfswing01.text.total_floating_loss_ratio') }}</b>{{ $t('plan.plan_cfswing01.text.threshold_reached_circuit_breaker_mechanism_triggered_immediately_positions_cleared_market_price_strategy_terminated') }}
        </div>

        <div class="tt-item">
          <b>{{ $t('plan.plan_cfswing01.text.entry_operations_opened_slash_closed_positions') }}</b><br />
          <b>{{ $t('plan.plan_cfswing01.text.opened_position_entry_manual_entry') }}</b>{{ $t('plan.plan_cfswing01.text.used_add_external_positions_traded_but_not_yet_included_chicken_feet_ledger_once_entered') }}<br />
          <b>{{ $t('plan.plan_cfswing01.text.closed_position_entry_manual_exit') }}</b>{{ $t('plan.plan_cfswing01.text.used_synchronize_externally_executed_liquidation_results_back_chicken_feet_ledger_entered_remaining_liquidable_quantity') }}
        </div>

        <div class="tt-divider-small"></div>
        <div
          class="tt-item"
          style="
            color: var(--accent-red);
            background: rgba(246, 70, 93, 0.1);
            padding: 6px;
            border-radius: 4px;
          "
        >
          <b>{{ $t('plan.plan_cfswing01.text.external_operations_strictly_prohibited') }}</b><br />
          {{ $t('plan.plan_cfswing01.text.sure_perform_closing_operations_through_internal_channel_strategy') }}<br />
          <b>{{ $t('plan.plan_cfswing01.text.don_t') }}</b
          >{{ $t('plan.plan_cfswing01.text.manually_close_positions_belonging_strategy_exchange_client_otherwise_internal_ledger_strategy_seriously_detached_exchange') }}
        </div>
        <div class="tt-divider-small"></div>
        <div class="tt-note">
          {{ $t('plan.plan_cfswing01.text.chicken_feet_strategy_uses_shadow_ledger_shadow_ledger_mechanism_completely_decoupled_actual_positions_exchange') }}
        </div>
      </InfoIcon>
    </div>

    <!-- Row 1 -->
    <div class="strat-form-row">
      <div class="col-left">
        <label>{{ $t('plan.plan_cfswing01.text.direction') }}</label>
        <div class="segmented-control direction-control">
          <input autocomplete="off" type="radio" id="cf_open_long" value="OPEN_LONG" v-model="direction" />
          <label for="cf_open_long">{{ $t('plan.plan_cfswing01.text.open_long') }}</label>

          <input autocomplete="off" type="radio" id="cf_open_short" value="OPEN_SHORT" v-model="direction" />
          <label for="cf_open_short">{{ $t('plan.plan_cfswing01.text.open_short') }}</label>
        </div>
      </div>
      <div class="col-right">
        <div class="relative-row cf-estimate-outline">
          <div class="estimated-row">
            <div class="estimated-cell estimated-flex-2">
              <label>{{ $t('plan.plan_cfswing01.text.estimated_global_average_price') }}</label>
              <div class="input-wrapper">
                <input autocomplete="off"
                  v-number-input
                  min="0"
                  type="number"
                  v-model="estimatedGlobalAvgPrice"
                  placeholder="0.00"
                  class="no-border"
                />
              </div>
            </div>
            <div class="estimated-cell estimated-flex-2">
              <label>{{ $t('plan.plan_cfswing01.text.estimated_global_stop_loss_price') }}</label>
              <div class="input-wrapper">
                <input autocomplete="off"
                  v-number-input
                  min="0"
                  type="number"
                  v-model="estimatedGlobalStopLossPrice"
                  placeholder="0.00"
                  class="no-border"
                />
              </div>
            </div>
            <div class="estimated-cell estimated-flex-1">
              <label>{{ $t('plan.plan_cfswing01.text.estimated_stop_loss') }}</label>
              <button
                class="estimated-ratio-btn"
                type="button"
                @click="planCfApplyEstimatedStopLossRatio"
                :title="$t('plan.plan_cfswing01.tooltip.click_to_fill_global_stop_loss_ratio')"
              >
                {{ estimatedStopLossRatioText }}
              </button>
            </div>
          </div>
          <div class="dashed-outline"></div>
        </div>
      </div>
    </div>

    <!-- Row 2 -->
    <div class="strat-form-row">
      <div class="col-left">
        <label>{{ $t('plan.plan_cfswing01.text.trading_pair') }}</label>
        <TradePairSymbolInput
          :symbol="symbol"
          :suggested-symbol="suggestedSymbol"
          :quote-currency="quoteCurrency"
          @update:symbol="emit('update:symbol', $event)"
          @update:quoteCurrency="emit('update:quoteCurrency', $event)"
          @tab-complete="emit('handleTabComplete', { autoComplete: true, fetchMarketRules: false, scene: POSITION_SCENE_KEYS.TAB_COMPLETE })"
          @toggle-quote="emit('toggleQuote')"
        />
      </div>
      <div class="col-right">
        <!--  此处改为 全局止损比例 -->
        <label>{{ $t('plan.plan_cfswing01.text.global_stop_loss_ratio') }}</label>
        <div class="split-inputs-row">
          <!--  宽度比例 3.5(flex-7) : 6.5(flex-13) -->
          <div class="input-wrapper callback-wrapper flex-7">
            <input autocomplete="off" v-number-input min="0" type="number" v-model="globalStopLossRatio" class="no-border padding-left" />
            <span class="suffix-percent">%</span>
            <div class="joined-btns-col">
              <button class="jb-btn-v plus" @click="planCfChangeRatio('sl', 0.05)">+</button>
              <button class="jb-btn-v minus" @click="planCfChangeRatio('sl', -0.05)">-</button>
            </div>
          </div>
          <div class="input-wrapper read-only-wrapper flex-13 est-price-box">
            <!--  红色文字 -->
            <span class="est-price-value text-red">{{ estimatedLoss }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- Row 3 -->
    <div class="strat-form-row">
      <div class="col-left">
        <label>{{ $t('plan.plan_cfswing01.text.profit_loss_ratio') }}</label>
        <div class="split-inputs-row">
          <!--  宽度比例 3.5(flex-7) : 6.5(flex-13) -->
          <div class="input-wrapper callback-wrapper flex-7">
            <input autocomplete="off" v-number-input min="0" type="number" v-model="riskRewardRatio" class="no-border padding-left" />
            <span class="suffix-percent">:1</span>
            <div class="joined-btns-col">
              <button class="jb-btn-v plus" @click="planCfChangeRatio('tp', 0.05)">+</button>
              <button class="jb-btn-v minus" @click="planCfChangeRatio('tp', -0.05)">-</button>
            </div>
          </div>
          <div class="input-wrapper read-only-wrapper flex-13 est-price-box">
            <!--  绿色文字 -->
            <span class="est-price-value text-green">{{ estimatedProfit }}</span>
          </div>
        </div>
      </div>
      <div class="col-right">
        <div class="order-mode-label-row">
          <label>{{ $t('plan.plan_cfswing01.text.order_mode') }}</label>
          <BaseAmountTemporaryUnlockButton :show="orderMode === 'BY_BASE'" />
        </div>
        <div class="segmented-control">
          <input autocomplete="off" type="radio" id="cfm_quote" value="BY_QUOTE" v-model="orderMode" /><label
            for="cfm_quote"
            >{{ $t('plan.plan_cfswing01.text.by_amount_u') }}</label
          >
          <input autocomplete="off" type="radio" id="cfm_base" value="BY_BASE" v-model="orderMode" /><label
            for="cfm_base"
            >{{ $t('plan.plan_cfswing01.text.by_currency_amount') }}</label
          >
        </div>
      </div>
    </div>

    <!-- Row 4 -->
    <div class="strat-form-row">
      <div class="col-left">
        <div class="label-row">
          <label>{{ $t('plan.plan_cfswing01.text.capital_guaranteed_activation_ratio') }}</label>
          <InfoIcon
            :title="$t('plan.plan_cfswing01.text.capital_guaranteed_activation_logic')"
            class="cfswing01-activation-info"
            width="220px"
            align="right"
            tooltip-class="cfswing01-activation-floating-tooltip"
          >
            <div class="tt-desc">
              {{ $t('plan.plan_cfswing01.text.floating_profit_single_position_reaches_ratio_capital_guaranteed_stop_loss_automatically_activated_stop_loss') }}<br />
              {{ $t('plan.plan_cfswing01.text.essence_triggering_condition_price_better_cost') }}
            </div>
          </InfoIcon>
        </div>

        <div class="split-inputs-row">
          <div class="input-wrapper callback-wrapper flex-7">
            <input autocomplete="off"
              v-number-input
              min="0"
              type="number"
              v-model="beTriggerRoi"
              :placeholder="planCfBeActivationPlaceholder"
              @keydown.tab="planCfHandleBeTriggerTabFill"
              class="no-border padding-left"
            />
            <span class="suffix-percent">%</span>
            <div class="joined-btns-col">
              <button class="jb-btn-v plus" @click="planCfChangeRatio('be', 0.05)">+</button>
              <button class="jb-btn-v minus" @click="planCfChangeRatio('be', -0.05)">-</button>
            </div>
          </div>
          <div class="input-wrapper read-only-wrapper flex-13 est-price-box">
            <span class="est-price-value text-blue">{{ planCfBeExecutionReadonlyText }}</span>
          </div>
        </div>
      </div>
      <div class="col-right">
        <label>{{ $t('plan.plan_cfswing01.text.master_plan') }}{{ orderMode === 'BY_QUOTE' ? $t('plan.plan_cfswing01.text.cost_u') : $t('plan.plan_cfswing01.text.quantity') }}</label>
        <div class="input-wrapper">
          <OkxMarginModeButton />
          <input autocomplete="off" v-number-input min="0" type="number" v-model="totalAmount" placeholder="0.00" class="no-border" />
        </div>
      </div>
    </div>

    <!-- Row 5 -->
    <div class="strat-form-row" style="margin-bottom: 0">
      <div class="col-left">
        <label>{{ $t('plan.plan_cfswing01.text.capital_guaranteed_premium_requirements_warehouse') }}</label>
        <div class="split-inputs-row">
          <div class="custom-select-wrapper flex-7">
            <CustomSelect
              :modelValue="normalizePlanCf01PremiumMode(bePremiumType)"
              @update:modelValue="planCfSetPremiumMode"
              :options="PLAN_CF01_PREMIUM_OPTIONS"
              :storageKey="PLAN_CF01_PREMIUM_MODE_STORAGE_KEY"
              :disabled="false"
            />
          </div>
          <div class="input-wrapper suffix-input flex-13" :class="{ disabled: isPlanCf01SmartPremiumMode }">
            <input
              autocomplete="off"
              v-number-input
              min="0"
              type="number"
              v-model="bePremiumRate"
              class="no-border"
              :disabled="isPlanCf01SmartPremiumMode"
            />
            <span class="suffix">%</span>
          </div>
        </div>
      </div>
      <div class="col-right">
        <div class="mirror-box">
          <PlanDispatchAction v-model="autoDispatch" :disabled="isSubmitting">
            <GuardedActionButton
              :button-class="['action-btn', 'execute-btn-strip', planCfButtonClass]"
              button-style="height: 40px"
              :disabled="planCf01SubmitDisabled"
              :disabled-reason="planCf01SubmitBlockedReason"
              @click="planCfHandleExecute"
            >
              {{
                hyperliquidSubmitBlocked
                  ? $t('ui.app.text.hyperliquid_trade_pair_confirm_first')
                  : isSubmitting
                    ? $t('plan.plan_cfswing01.text.is_submitting')
                    : $t('plan.plan_cfswing01.text.generate_strategy_cards')
              }}
            </GuardedActionButton>
          </PlanDispatchAction>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped src="@/assets/styles/plan.css"></style>
<style scoped>
.cfswing01-activation-info :deep(.info-icon) {
  width: 12px;
  height: 12px;
}

:global(body .floating-tooltip.cfswing01-activation-floating-tooltip .tt-desc) {
  font-size: 11px;
  line-height: 1.4;
}


.plan-wrapper {
  display: flex;
  flex-direction: column;
  /*  必须加这一行，作为右上角图标的定位基准 */
  position: relative;
}
.empty-placeholder {
  visibility: hidden;
}
.estimated-row {
  display: flex;
  gap: 8px;
  align-items: flex-end;
  width: 100%;
}
.cf-estimate-outline {
  padding: 0;
  margin-left: 0;
  width: 100%;
  z-index: 1;
}
.cf-estimate-outline .estimated-row {
  position: relative;
  z-index: 1;
}
.cf-estimate-outline .dashed-outline {
  top: -8px;
  right: -8px;
  bottom: -8px;
  left: -8px;
  z-index: 0;
}
.estimated-cell {
  min-width: 0;
  display: flex;
  flex-direction: column;
}
.estimated-flex-2 {
  flex: 3;
}
.estimated-flex-1 {
  flex: 2;
}
.estimated-ratio-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 40px;
  padding: 0;
  border: 1px dashed var(--border-color);
  border-radius: 6px;
  background: transparent;
  color: var(--text-primary);
  font-size: 13px;
  line-height: 1;
  font-family: 'DSEG7Classic', 'DS-Digital', 'Digital-7 Mono', 'JetBrains Mono', Consolas, monospace;
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.02em;
  cursor: pointer;
  transition: all 0.2s ease;
}
.estimated-ratio-btn:hover {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}
.split-inputs-row {
  display: flex;
  gap: 8px;
  align-items: center;
}

/* 强制比例分配 */
.flex-1 {
  flex: 1;
  min-width: 0;
}
.flex-7 {
  flex: 7;
  min-width: 0;
}
.flex-13 {
  flex: 13;
  min-width: 0;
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
.jb-btn-v.plus {
  border-bottom: 1px solid var(--border-color);
}
.read-only-wrapper {
  background-color: transparent;
  border: 1px solid var(--border-color);
  border-style: dashed;
  cursor: default;
}
.est-price-box {
  position: relative;
  justify-content: center;
  align-items: center; /* 垂直居中 */
  color: var(--text-secondary);
  font-size: 11px; /* 字体改小一点防止溢出 */
  padding: 0 4px; /* 减少左右内边距 */
  line-height: 1.2; /* 紧凑行高 */
}
.est-price-label {
  position: absolute;
  left: 10px;
  margin-right: 0;
  color: var(--text-tertiary);
}
.est-price-value {
  color: var(--text-primary);
  font-weight: 600;
  white-space: pre-wrap; /*  改为 pre-wrap 才能识别 \n 换行符 */
  text-align: center;
  word-break: break-all;
  font-size: 10px;
  line-height: 1.3; /*  稍微增加行高，让两行文字不那么挤 */
}
.text-red {
  color: var(--accent-red);
}
.text-green {
  color: var(--accent-green);
}
.text-blue {
  color: var(--accent-blue, #4ea1ff);
}
.btn-red {
  background-color: var(--accent-red) !important;
}

.small-font {
  font-size: 12px;
}
.input-wrapper.disabled {
  background-color: var(--bg-segment);
  cursor: not-allowed;
}
.input-wrapper.disabled input {
  color: var(--text-tertiary);
}

/* 方向按钮颜色 */
.direction-control input[value='OPEN_LONG']:checked + label {
  background-color: var(--accent-green) !important;
  color: white !important;
  box-shadow: none;
}
.direction-control input[value='OPEN_SHORT']:checked + label {
  background-color: var(--accent-red) !important;
  color: white !important;
  box-shadow: none;
}

/* CustomSelect 样式覆盖 */
.custom-select-wrapper {
  height: 40px;
  width: 100%;
}

/* Tooltip 样式 (复用) */
.label-row {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-bottom: 6px;
}
.label-row label {
  margin-bottom: 0;
}
.tt-title {
  font-size: 12px;
  font-weight: bold;
  color: var(--text-primary);
  margin-bottom: 4px;
}
.tt-content {
  font-size: 11px;
  color: var(--text-secondary);
  line-height: 1.4;
}

/* 内部文本样式 */
.tt-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--tooltip-text-primary);
  margin-bottom: 6px;
}
.tt-desc {
  font-size: 12px;
  color: var(--tooltip-text-secondary);
}
.tt-divider-small {
  height: 1px;
  background-color: var(--tooltip-border);
  opacity: 0.5;
  margin: 8px 0;
}
.tt-note {
  font-size: 10px;
  color: var(--text-tertiary);
  line-height: 1.5;
  margin-top: 6px;
}
.tt-item {
  font-size: 12px;
  color: var(--tooltip-text-secondary);
  margin-bottom: 4px;
}
.tt-item b {
  color: var(--tooltip-text-primary);
}

@keyframes fadeIn {
  from {
    opacity: 0;
    transform: translateY(-5px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}
</style>
