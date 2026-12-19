<!-- src/components/plans/PlanCFswing02.vue -->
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
import InfoIcon from '@/components/shared/InfoIcon.vue'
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

const planCf02PmBlockedReason = computed(() =>
  resolvePredictionMarketPlanBlockedReason({
    selectedAccount: props.selectedAccount,
    planKey: 'CFSWING02',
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

const direction = ref(planCfGetStoredDirection())
const orderMode = ref('BY_QUOTE')
const totalAmount = ref('')

const PLAN_CF02_PREMIUM_MODE_SMART = 'SMART'
const PLAN_CF02_PREMIUM_MODE_MANUAL = 'MANUAL'
const PLAN_CF02_PREMIUM_MODE_STORAGE_KEY = 'paw02_be_premium_mode_select'
const PLAN_CF02_MANUAL_RATE_STORAGE_KEY = 'paw02_be_manual_premium_rate'

const beExecutionMethod = ref('MARKET_MONITOR')
const bePremiumType = ref(
  String(localStorage.getItem(PLAN_CF02_PREMIUM_MODE_STORAGE_KEY) || '').trim().toUpperCase() ===
    PLAN_CF02_PREMIUM_MODE_MANUAL
    ? PLAN_CF02_PREMIUM_MODE_MANUAL
    : PLAN_CF02_PREMIUM_MODE_SMART,
)
const bePremiumRate = ref(0.0275)
const baselineMode = ref(
  (() => {
    const saved = String(localStorage.getItem('plan_cf02_baseline_mode') || '')
      .trim()
      .toUpperCase()
    return ['SL_PLUS_RR', 'TP_PLUS_RR', 'SL_RATIO_PLUS_RR', 'TP_RATIO_PLUS_RR'].includes(saved)
      ? saved
      : 'SL_PLUS_RR'
  })(),
)

const PLAN_CF02_PREMIUM_OPTIONS = [
  { value: PLAN_CF02_PREMIUM_MODE_SMART, label: tGlobal('ui.app.text.settings_fee_rate_mode_smart') },
  { value: PLAN_CF02_PREMIUM_MODE_MANUAL, label: tGlobal('ui.app.text.settings_fee_rate_mode_manual') },
]

const normalizePlanCf02PremiumMode = (rawMode) =>
  String(rawMode || '').trim().toUpperCase() === PLAN_CF02_PREMIUM_MODE_MANUAL
    ? PLAN_CF02_PREMIUM_MODE_MANUAL
    : PLAN_CF02_PREMIUM_MODE_SMART

const readStoredPlanCf02ManualRate = () => {
  const saved = localStorage.getItem(PLAN_CF02_MANUAL_RATE_STORAGE_KEY)
  const parsed = Number(saved)
  return Number.isFinite(parsed) ? parsed : null
}

const planCf02ApplyCopiedPlan = (payload) => {
  if (!payload || payload.type !== 'plan_both_CFswing02' || !payload.params) return
  const params = payload.params
  autoDispatch.value = params.autoDispatch === true
  direction.value = String(params.direction || direction.value).trim() || direction.value
  orderMode.value = String(params.orderMode || orderMode.value).trim() || orderMode.value
  totalAmount.value = params.totalAmount ?? totalAmount.value
  beExecutionMethod.value = String(params.beExecutionMethod || beExecutionMethod.value).trim() || beExecutionMethod.value
  bePremiumType.value = normalizePlanCf02PremiumMode(params.bePremiumType ?? bePremiumType.value)
  bePremiumRate.value = Number(params.bePremiumRate ?? bePremiumRate.value)
  baselineMode.value = String(params.baselineMode || baselineMode.value).trim() || baselineMode.value
}

watch(
  () => [props.copiedPlanVersion, props.copiedPlan],
  ([, payload]) => {
    planCf02ApplyCopiedPlan(payload)
  },
  { deep: true, immediate: true },
)

const resolvedPlanCf02SmartPremiumRate = computed(() =>
  resolveFeeRatePercent({
    selectedAccount: props.selectedAccount,
    quoteCurrency: props.quoteCurrency,
    marketType: 'FUTURES',
    sideKey: 'taker',
    fallback: bePremiumRate.value || 0.05,
  }),
)

const isPlanCf02SmartPremiumMode = computed(
  () => normalizePlanCf02PremiumMode(bePremiumType.value) === PLAN_CF02_PREMIUM_MODE_SMART,
)

const BASELINE_MODE_OPTIONS = [
  { value: 'SL_PLUS_RR', label: tGlobal('plan.plan_cfswing02.text.baseline_mode_sl_plus_rr') },
  { value: 'TP_PLUS_RR', label: tGlobal('plan.plan_cfswing02.text.baseline_mode_tp_plus_rr') },
  {
    value: 'SL_RATIO_PLUS_RR',
    label: tGlobal('plan.plan_cfswing02.text.baseline_mode_sl_ratio_plus_rr'),
  },
  {
    value: 'TP_RATIO_PLUS_RR',
    label: tGlobal('plan.plan_cfswing02.text.baseline_mode_tp_ratio_plus_rr'),
  },
]

const planCfHandleBaselineModeChange = (mode) => {
  const normalized = String(mode || '')
    .trim()
    .toUpperCase()
  baselineMode.value = ['SL_PLUS_RR', 'TP_PLUS_RR', 'SL_RATIO_PLUS_RR', 'TP_RATIO_PLUS_RR'].includes(
    normalized,
  )
    ? normalized
    : 'SL_PLUS_RR'
}

const planCfSetPremiumMode = (mode) => {
  const normalizedMode = normalizePlanCf02PremiumMode(mode)
  bePremiumType.value = normalizedMode
  if (normalizedMode === PLAN_CF02_PREMIUM_MODE_SMART) {
    bePremiumRate.value = resolvedPlanCf02SmartPremiumRate.value
    return
  }
  const storedRate = readStoredPlanCf02ManualRate()
  if (storedRate !== null) {
    bePremiumRate.value = storedRate
  }
}

watch(
  [
    () => bePremiumType.value,
    () => props.selectedAccount,
    () => props.quoteCurrency,
    () => feeRateSnapshot.value?.rows,
  ],
  ([premiumMode]) => {
    const normalizedMode = normalizePlanCf02PremiumMode(premiumMode)
    if (premiumMode !== normalizedMode) {
      bePremiumType.value = normalizedMode
      return
    }
    if (normalizedMode !== PLAN_CF02_PREMIUM_MODE_SMART) return
    if (String(bePremiumRate.value) !== String(resolvedPlanCf02SmartPremiumRate.value)) {
      bePremiumRate.value = resolvedPlanCf02SmartPremiumRate.value
    }
  },
  { immediate: true },
)

onMounted(() => {
  addToast({
    preference: 'cfswing02_guidance',
    title: tGlobal('plan.plan_cfswing02.tooltip.chicken_feet_strategy_operation_discipline'),
    message: tGlobal('plan.plan_cfswing02.tooltip.message'),
    type: 'warning',
    duration: 1000,
  })

  const savedManualRate = readStoredPlanCf02ManualRate()
  if (
    normalizePlanCf02PremiumMode(bePremiumType.value) === PLAN_CF02_PREMIUM_MODE_MANUAL &&
    savedManualRate !== null
  ) {
    bePremiumRate.value = savedManualRate
  }
})

watch(direction, (val) => {
  if (!CF_DIRECTION_OPTIONS.includes(val)) return
  localStorage.setItem(PLAN_CF_DIRECTION_KEY, val)
})

watch([bePremiumType, bePremiumRate], ([nPType, nPRate]) => {
  if (
    normalizePlanCf02PremiumMode(nPType) !== PLAN_CF02_PREMIUM_MODE_MANUAL ||
    nPRate === undefined ||
    nPRate === null ||
    nPRate === ''
  ) {
    return
  }
  const val = parseFloat(nPRate)
  if (Number.isFinite(val)) {
    localStorage.setItem(PLAN_CF02_MANUAL_RATE_STORAGE_KEY, val)
  }
})

const planCf02TradePairComplete = computed(() =>
  isTradePairCompleteForConvenientQuoteMode({
    convenientQuoteUnitEnabled: convenientQuoteUnitEnabled.value,
    symbol: props.symbol,
    quoteCurrency: props.quoteCurrency,
  }),
)

const planCf02SubmitBlockedReason = computed(() =>
  resolveFirstSubmitBlockReason([
    {
      valid: !planCf02PmBlockedReason.value,
      reason: planCf02PmBlockedReason.value,
    },
    {
      valid: planCf02TradePairComplete.value,
      reason: tGlobal('plan.plan_cfswing02.text.enter_trading_pair_estimation'),
    },
    {
      when: !isPlanCf02SmartPremiumMode.value,
      valid: isSubmitFiniteNumber(bePremiumRate.value),
      reason: tGlobal('plan.plan_cfswing02.dialog.manual_be_premium_rate_required'),
    },
    {
      valid: isSubmitPositiveNumber(totalAmount.value),
      reason: tGlobal('plan.plan_cfswing02.dialog.enter_valid_total_planned_cost_u_slash_quantity'),
    },
  ]),
)

const planCf02SubmitDisabled = computed(
  () =>
    Boolean(planCf02SubmitBlockedReason.value) ||
    props.isSubmitting ||
    props.hyperliquidSubmitBlocked,
)

const planCfHandleExecute = () => {
  if (alertSubmitBlockReason(planCf02SubmitBlockedReason.value)) return

  const baseSymbol = String(props.symbol || '')
    .trim()
    .split('/')[0]
    .trim()
    .toUpperCase()
  const quoteSymbol = String(props.quoteCurrency || '')
    .trim()
    .toUpperCase()
  const fullSymbol = baseSymbol && quoteSymbol ? `${baseSymbol}/${quoteSymbol}` : ''

  if (!fullSymbol) return alert(tGlobal('plan.plan_cfswing02.text.enter_trading_pair_estimation'))
  if (!totalAmount.value || parseFloat(totalAmount.value) <= 0) {
    return alert(tGlobal('plan.plan_cfswing02.dialog.enter_valid_total_planned_cost_u_slash_quantity'))
  }

  const params = {
    type: 'plan_both_CFswing02',
    pnlPriceType: 'MARK',
    autoDispatch: autoDispatch.value,
    symbol: fullSymbol,
    direction: direction.value,
    orderMode: orderMode.value,
    totalAmount: totalAmount.value,
    dynamic_profit_enabled: false,
    dynamic_loss_enabled: true,
    beExecutionMethod: beExecutionMethod.value,
    bePremiumType: bePremiumType.value,
    bePremiumRate: bePremiumRate.value,
    baselineMode: baselineMode.value,
    defaultBeRiskRatio: 1,
    default_be_risk_ratio: 1,
  }
  const slots = [
    { index: 1, price: null, quota: null, be_risk_ratio: 1, isLocked: false, tasks: [] },
  ]
  const confirmMessage =
    tGlobal('plan.plan_cfswing02.text.confirm_message') +
    tGlobal('plan.plan_cfswing02.text.project_chicken_wing_strategy_02_cfswing02') +
    tGlobal('plan.plan_cfswing02.text.currency_param0', {
      p0: params.symbol || tGlobal('plan.plan_cfswing02.text.not_specified'),
    }) +
    tGlobal('plan.plan_cfswing02.text.direction_param0', {
      p0:
        params.direction === 'OPEN_LONG'
          ? tGlobal('plan.plan_cfswing02.text.open_long')
          : tGlobal('plan.plan_cfswing02.text.open_short'),
    }) +
    tGlobal('plan.plan_cfswing02.text.total_amount_param0', { p0: params.totalAmount }) +
    tGlobal('plan.plan_cfswing02.text.sure_want_create_plan')
  emit('execute-plan', {
    type: params.type,
    params: { ...params, ...okxMargin.payload() },
    openingSides: [params.direction === 'OPEN_LONG' ? 'LONG' : 'SHORT'],
    slots,
    confirmMessage,
  })
}

const planCfButtonClass = computed(() => (direction.value === 'OPEN_SHORT' ? 'btn-red' : ''))

const rememberedPositionSide = computed({
  get: () => direction.value.endsWith('LONG') ? 'LONG' : 'SHORT',
  set: (value) => { direction.value = `OPEN_${value}` },
})

usePageConfigMemory('plan:CFSWING02', {
  'CFSWING02.autoDispatch': { source: autoDispatch, allowed: [true, false], defaultValue: true },
  positionSide: { source: rememberedPositionSide, allowed: ['LONG', 'SHORT'], defaultValue: 'SHORT' },
  'orderMode': { source: orderMode, allowed: ['BY_QUOTE', 'BY_BASE'], defaultValue: 'BY_QUOTE' },
  'orderAmount': totalAmount,
  'CFSWING02.beExecutionMethod': beExecutionMethod,
  'bePremiumType': bePremiumType,
  'bePremiumRate': bePremiumRate,
  'CFSWING02.baselineMode': baselineMode,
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
      <InfoIcon :title="$t('plan.plan_cfswing02.tooltip.chicken_feet_strategy_02_band_slash_pin_only')" width="340px" align="right">
        <div class="tt-item">
          <b>{{ $t('plan.plan_cfswing02.text.cf01_vs_cf02_core_difference') }}</b><br />
          {{ $t('plan.plan_cfswing02.text.cf01_vs_cf02_core_difference_desc') }}
        </div>

        <div class="tt-item">
          <b>{{ $t('plan.plan_cfswing02.text.cf02_param_interaction_title') }}</b>
          <br />
          {{ $t('plan.plan_cfswing02.text.cf02_param_lock_interaction_desc') }}
          <br />
          {{ $t('plan.plan_cfswing02.text.cf02_backend_respawn_desc') }}
        </div>

        <div class="tt-item">
          <b>{{ $t('plan.plan_cfswing02.text.cf02_ratio_meaning_title') }}</b>
          <br />
          <b>{{ $t('plan.plan_cfswing02.text.cf02_rr_ratio_title') }}</b
          >{{ $t('plan.plan_cfswing02.text.cf02_rr_ratio_desc') }}
          <br />
          <b>{{ $t('plan.plan_cfswing02.text.cf02_be_risk_ratio_title') }}</b
          >{{ $t('plan.plan_cfswing02.text.cf02_be_risk_ratio_desc') }}
        </div>
      </InfoIcon>
    </div>

    <!-- Row 1 -->
    <div class="strat-form-row">
      <div class="col-left">
        <label>{{ $t('plan.plan_cfswing02.text.direction') }}</label>
        <div class="segmented-control direction-control">
          <input autocomplete="off" type="radio" id="cf_open_long" value="OPEN_LONG" v-model="direction" />
          <label for="cf_open_long">{{ $t('plan.plan_cfswing02.text.open_long') }}</label>

          <input autocomplete="off" type="radio" id="cf_open_short" value="OPEN_SHORT" v-model="direction" />
          <label for="cf_open_short">{{ $t('plan.plan_cfswing02.text.open_short') }}</label>
        </div>
      </div>
      <div class="col-right">
        <div class="order-mode-label-row">
          <label>{{ $t('plan.plan_cfswing02.text.order_mode') }}</label>
          <BaseAmountTemporaryUnlockButton :show="orderMode === 'BY_BASE'" />
        </div>
        <div class="segmented-control">
          <input autocomplete="off" type="radio" id="cfm_quote" value="BY_QUOTE" v-model="orderMode" /><label
            for="cfm_quote"
            >{{ $t('plan.plan_cfswing02.text.by_amount_u') }}</label
          >
          <input autocomplete="off" type="radio" id="cfm_base" value="BY_BASE" v-model="orderMode" /><label
            for="cfm_base"
            >{{ $t('plan.plan_cfswing02.text.by_currency_amount') }}</label
          >
        </div>
      </div>
    </div>

    <!-- Row 2 -->
    <div class="strat-form-row">
      <div class="col-left">
        <label>{{ $t('plan.plan_cfswing02.text.trading_pair') }}</label>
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
        <label>{{ $t('plan.plan_cfswing02.text.master_plan') }}{{ orderMode === 'BY_QUOTE' ? $t('plan.plan_cfswing02.text.cost_u') : $t('plan.plan_cfswing02.text.quantity') }}</label>
        <div class="input-wrapper">
          <OkxMarginModeButton />
          <input autocomplete="off" v-number-input min="0" type="number" v-model="totalAmount" placeholder="0.00" class="no-border" />
        </div>
      </div>
    </div>

    <!-- Row 3 -->
    <div class="strat-form-row">
      <div class="col-left">
        <label>{{ $t('plan.plan_cfswing02.text.capital_guaranteed_premium_requirements_warehouse') }}</label>
        <div class="split-inputs-row">
          <div class="custom-select-wrapper flex-7">
            <CustomSelect
              :modelValue="normalizePlanCf02PremiumMode(bePremiumType)"
              @update:modelValue="planCfSetPremiumMode"
              :options="PLAN_CF02_PREMIUM_OPTIONS"
              :storageKey="PLAN_CF02_PREMIUM_MODE_STORAGE_KEY"
              :disabled="false"
            />
          </div>
          <div class="input-wrapper suffix-input flex-13" :class="{ disabled: isPlanCf02SmartPremiumMode }">
            <input
              autocomplete="off"
              v-number-input
              min="0"
              type="number"
              v-model="bePremiumRate"
              class="no-border"
              :disabled="isPlanCf02SmartPremiumMode"
            />
            <span class="suffix">%</span>
          </div>
        </div>
      </div>
      <div class="col-right">
        <label>{{ $t('plan.plan_cfswing02.text.baseline_mode') }}</label>
        <div class="custom-select-wrapper">
          <CustomSelect
            :modelValue="baselineMode"
            @update:modelValue="planCfHandleBaselineModeChange"
            :options="BASELINE_MODE_OPTIONS"
            storage-key="plan_cf02_baseline_mode"
            :disabled="false"
          />
        </div>
      </div>
    </div>

    <!-- Row 4 -->
    <div class="strat-form-row compact-actions-row" style="margin-bottom: 0">
      <div class="col-left"></div>
      <div class="col-right">
        <PlanDispatchAction v-model="autoDispatch" :disabled="isSubmitting">
          <GuardedActionButton
            :button-class="['action-btn', 'execute-btn-strip', planCfButtonClass]"
            button-style="height: 31px !important"
            :disabled="planCf02SubmitDisabled"
            :disabled-reason="planCf02SubmitBlockedReason"
            @click="planCfHandleExecute"
          >
            {{
              hyperliquidSubmitBlocked
                ? $t('ui.app.text.hyperliquid_trade_pair_confirm_first')
                : isSubmitting
                  ? $t('plan.plan_cfswing02.text.is_submitting')
                  : $t('plan.plan_cfswing02.text.generate_strategy_cards')
            }}
          </GuardedActionButton>
        </PlanDispatchAction>
      </div>
    </div>
  </div>
</template>

<style scoped src="@/assets/styles/plan.css"></style>
<style scoped>

.plan-wrapper {
  display: flex;
  flex-direction: column;
  position: relative;
}
.split-inputs-row {
  display: flex;
  gap: 8px;
  align-items: center;
}
.flex-7 {
  flex: 7;
  min-width: 0;
}
.flex-13 {
  flex: 13;
  min-width: 0;
}
.btn-red {
  background-color: var(--accent-red) !important;
}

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

.custom-select-wrapper {
  height: 40px;
  width: 100%;
}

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
</style>
