<!-- src/components/plans/PlanCPM.vue -->
<script setup>
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { tGlobal } from '@/i18n'
import { ref, watch, computed, onMounted } from 'vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import { useToast } from '@/composables/shared/useToast'
import { TRAY_FIELD, TRAY_KIND } from '@/composables/plan/usePlanStore'
import { alertSubmitBlockReason } from '@/utils/submitValidation'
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

const planCpmPmBlockedReason = computed(() =>
  resolvePredictionMarketPlanBlockedReason({
    selectedAccount: props.selectedAccount,
    planKey: 'CPM',
    cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first_plan'),
  }),
)

const emit = defineEmits(['execute-plan'])
const { addToast } = useToast()

// --- 状态 ---
// --- 状态 ---
const cpmMode = ref(localStorage.getItem('cpm_mode_preference') || 'CLOSE') // CLOSE | OPEN

//  初始加载时的逻辑校验：如果是 OPEN 模式，强制为 FORMULA，否则读取记忆
const planCpmGetInitialTrigger = () => {
  if (cpmMode.value === 'OPEN') return 'FORMULA'
  return localStorage.getItem('cpm_trigger_type') || 'PNL'
}
const cpmTriggerType = ref(planCpmGetInitialTrigger()) // PNL | FORMULA
const planCpmGetStoredExecutionMode = (mode) => {
  const storageKey = mode === 'OPEN' ? 'cpm_default_exec_open' : 'cpm_default_exec_close'
  const saved = String(localStorage.getItem(storageKey) || '')
    .trim()
    .toUpperCase()
  return saved === 'MARKET' ? 'MARKET' : 'CHASE'
}
const defaultExecutionMode = ref(planCpmGetStoredExecutionMode(cpmMode.value)) // MARKET | CHASE

// 初始化默认方向 (根据当前模式读取各自的记忆)
const planCpmGetStoredDirection = (mode) => {
  if (mode === 'OPEN') return localStorage.getItem('cpm_pref_dir_open') || 'OPEN_LONG' // 开仓默认多
  return localStorage.getItem('cpm_pref_dir_close') || 'OPEN_SHORT' // 平仓默认空
}
const defaultDirection = ref(planCpmGetStoredDirection(cpmMode.value))

// 监听开仓模式：切换时恢复记忆的方向
watch(cpmMode, (newMode) => {
  localStorage.setItem('cpm_mode_preference', newMode)
  if (newMode === 'OPEN') {
    cpmTriggerType.value = 'FORMULA'

    //  恢复开仓默认执行方式
    defaultExecutionMode.value = planCpmGetStoredExecutionMode('OPEN')
  } else {
    //  切回平仓模式时，恢复用户设定的默认值
    const saved = localStorage.getItem('cpm_trigger_type')
    cpmTriggerType.value = saved || 'PNL'

    //  恢复平仓默认执行方式
    defaultExecutionMode.value = planCpmGetStoredExecutionMode('CLOSE')
  }
  // 切换方向
  defaultDirection.value = planCpmGetStoredDirection(newMode)
})

// ...

// 监听方向改变：分别记忆
watch(defaultDirection, (newDir) => {
  if (cpmMode.value === 'OPEN') {
    localStorage.setItem('cpm_pref_dir_open', newDir)
  } else {
    localStorage.setItem('cpm_pref_dir_close', newDir)
  }
})

// 选项配置
const triggerOptions = [
  { value: 'PNL', label: tGlobal('plan.plan_cpm.label.global_pnl') },
  { value: 'FORMULA', label: tGlobal('plan.plan_cpm.label.signal_formula') },
]

const execOptions = [
  { value: 'MARKET', label: tGlobal('plan.plan_cpm.label.market_price') },
  { value: 'CHASE', label: tGlobal('plan.plan_cpm.label.follow_up_order_1s') },
]

const planCpmApplyCopiedPlan = (payload) => {
  if (!payload || payload.type !== 'plan_both_CPM' || !payload.params) return
  const params = payload.params
  cpmMode.value = String(params.cpmMode || cpmMode.value).trim() || cpmMode.value
  cpmTriggerType.value = String(params.cpmTriggerType || cpmTriggerType.value).trim() || cpmTriggerType.value
  defaultExecutionMode.value = String(params.defaultExecutionMode || defaultExecutionMode.value).trim() || defaultExecutionMode.value
  defaultDirection.value = String(params.direction || defaultDirection.value).trim() || defaultDirection.value
}

watch(
  () => [props.copiedPlanVersion, props.copiedPlan],
  ([, payload]) => {
    planCpmApplyCopiedPlan(payload)
  },
  { deep: true, immediate: true },
)

const planCpmHandleExecute = () => {
  if (alertSubmitBlockReason(planCpmPmBlockedReason.value)) return
  const params = {
    type: 'plan_both_CPM',
    cpmMode: cpmMode.value, // 
    cpmTriggerType: cpmTriggerType.value,
    defaultExecutionMode: defaultExecutionMode.value,
    direction: defaultDirection.value,
    totalAmount: 0,
    symbol: `MULTI/${String(props.quoteCurrency || '').trim().toUpperCase()}`,
  }
  const slots = []
  if (params.cpmTriggerType === 'FORMULA') {
    slots.push({
      index: 0,
      role: 'ALERT_GROUP',
      isLocked: false,
      tasks: [
        {
          task_id: `alert_init_1_${Date.now()}`,
          isPlaceholder: true,
          strategy_name: 'alert',
          params: {
            expiry: 'FOREVER',
            triggerFreq: 1,
            isOnce: true,
            enableAudio: false,
            enableNotify: false,
            [TRAY_FIELD.slotIndex]: 0,
            [TRAY_FIELD.taskIndex]: 1,
            [TRAY_FIELD.kind]: TRAY_KIND.CPM_ALERT,
          },
        },
      ],
      title: tGlobal('plan.plan_cpm.tooltip.alarm_group'),
    })
  }

  const isOpenMode = params.cpmMode === 'OPEN'
  slots.push({
    index: 1,
    role: isOpenMode ? 'OPEN_TASK' : 'EXIT_TASK',
    isLocked: false,
    tasks: [],
    title: tGlobal('plan.plan_cpm.tooltip.position_1'),
  })
  const dirStr = isOpenMode
    ? params.direction === 'OPEN_LONG'
      ? tGlobal('plan.plan_cpm.tooltip.open_long')
      : tGlobal('plan.plan_cpm.tooltip.open_short')
    : params.direction === 'OPEN_LONG'
      ? tGlobal('plan.plan_cpm.text.close_long')
      : tGlobal('plan.plan_cpm.text.close_short')
  const trigStr = params.cpmTriggerType === 'PNL' ? tGlobal('plan.plan_cpm.text.total_profit_loss') : tGlobal('plan.plan_cpm.text.alert_combination')
  const confirmMessage =
    tGlobal('plan.plan_cpm.text.confirm_message') +
    tGlobal('plan.plan_cpm.text.plan_conditional_joint_opening_closing_cpm') +
    tGlobal('plan.plan_cpm.text.default_direction_param0', { p0: dirStr }) +
    tGlobal('plan.plan_cpm.text.trigger_condition_param0', { p0: trigStr }) +
    tGlobal('plan.plan_cpm.text.note_cpm_plan_card_contains_multi_account_operations_configure_carefully_generating') +
    tGlobal('plan.plan_cpm.text.sure_want_create_plan')

  emit('execute-plan', {
    type: params.type,
    params,
    slots,
    confirmMessage,
  })
}

const planCpmSubmitDisabled = computed(() => Boolean(planCpmPmBlockedReason.value) || props.isSubmitting)

const planCpmButtonClass = computed(() => {
  if (cpmMode.value === 'OPEN') {
    return defaultDirection.value === 'OPEN_SHORT' ? 'btn-red' : ''
  } else {
    // CLOSE mode
    return defaultDirection.value === 'OPEN_LONG' ? 'btn-red' : ''
  }
})

onMounted(() => {
  addToast({
    preference: 'cpm_guidance',
    title: tGlobal('plan.plan_cpm.tooltip.conditional_joint_opening_closing_strategy_tips'),
    message:
      tGlobal('plan.plan_cpm.tooltip.message'),
    type: 'info',
    duration: 1000,
  })
})

const rememberedPositionSide = computed({
  get: () => defaultDirection.value.endsWith('LONG') ? 'LONG' : 'SHORT',
  set: (value) => { defaultDirection.value = `OPEN_${value}` },
})
usePageConfigMemory('plan:CPM', {
  futuresAction: { source: cpmMode, allowed: ['OPEN', 'CLOSE'] },
  'CPM.cpmTriggerType': cpmTriggerType,
  executionMethod: { source: defaultExecutionMode, allowed: ['CHASE', 'MARKET'] },
  positionSide: { source: rememberedPositionSide, allowed: ['LONG', 'SHORT'] },
}, { enabled: () => !props.copiedPlan })
</script>

<template>
  <div class="plan-wrapper">
    <div class="abs-help-container">
      <InfoIcon :title="$t('plan.plan_cpm.tooltip.conditional_joint_opening_closing_cpm')" align="right" width="420px">
        <div class="tt-desc">
          <b>{{ $t('plan.plan_cpm.text.core_positioning') }}</b
          >{{ $t('plan.plan_cpm.text.this_is_a') }}<b>{{ $t('plan.plan_cpm.text.cross_currency_cross_direction_cross_account_slash_exchange') }}</b>{{ $t('plan.plan_cpm.text.central_clearing_system_mission_execute_preset_position_opening_closing_tasks_concurrently_instant_specific_conditions') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('plan.plan_cpm.text.two_trigger_modes') }}</b>
          <br /><b>{{ $t('plan.plan_cpm.text.global_pnl') }}</b>
          <br />{{ $t('plan.plan_cpm.text.real_time_aggregation_positions_corresponding_subtasks_card') }}<b>{{ $t('plan.plan_cpm.text.total_floating_profit_loss') }}</b>。 <br />{{ $t('plan.plan_cpm.text.fill_positive_number_e_g_500') }} <b>{{ $t('plan.plan_cpm.text.joint_take_profit') }}</b> {{ $t('plan.plan_cpm.text.triggered_total_float_500u') }} <br />{{ $t('plan.plan_cpm.text.fill_negative_numbers_e_g_200') }}
          <b>{{ $t('plan.plan_cpm.text.joint_stop_loss') }}</b> {{ $t('plan.plan_cpm.text.triggered_total_floating_loss_200u') }} <br /><br />
          <b>{{ $t('plan.plan_cpm.text.signal_formula') }}</b>
          <br />{{ $t('plan.plan_cpm.text.utilize_slot_0_alarm_group_scout_make_decisions_through_logical_formulas') }} <br />•
          <b>{{ $t('plan.plan_cpm.text.what_see_what_get') }}</b>{{ $t('plan.plan_cpm.text.numbers_alert_card_1_2_3_correspond_directly_numbers_formula') }} <br />•
          <b>{{ $t('plan.plan_cpm.text.logical_operations') }}</b>{{ $t('plan.plan_cpm.text.supports_parentheses') }} <br />• <b>{{ $t('plan.plan_cpm.text.status_latch_mechanism') }}</b>
          <br />{{ $t('plan.plan_cpm.text.alert_task_once') }}<b>{{ $t('plan.plan_cpm.text.trigger_complete') }}</b>{{ $t('plan.plan_cpm.text.status_permanently_locked_formula') }}
          <b>True</b>{{ $t('plan.plan_cpm.text.until_policy_restarted') }} <br />&nbsp;&nbsp;<i>{{ $t('plan.plan_cpm.text.example') }}</i> {{ $t('plan.plan_cpm.text.formula') }}
          <code>1 & 2</code
          >{{ $t('plan.plan_cpm.text.alarm_1_triggered_ends_10_00_alarm_2_triggered_10_05_even_conditions_alert') }}
          <code>True & True</code>{{ $t('plan.plan_cpm.text.thereby_performing_joint_operations') }}
        </div>
        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('plan.plan_cpm.text.execution_mechanism_latent_launch') }}</b>
          <br />•
          <b>{{ $t('plan.plan_cpm.text.waiting') }}</b
          >{{ $t('plan.plan_cpm.text.triggering_conditions_met_tasks_only_standby_locally') }}<b>{{ $t('plan.plan_cpm.text.not_occupied') }}</b>{{ $t('plan.plan_cpm.text.funds_placing_orders_exchange_not_reveal_intentions') }}
          <br />• <b>{{ $t('plan.plan_cpm.text.concurrency_dispatch') }}</b>{{ $t('plan.plan_cpm.text.once_triggered_system_instantly_converts_standby_tasks_real_orders_support') }}
          <b>{{ $t('plan.plan_cpm.text.chase_orders') }}</b> {{ $t('plan.plan_cpm.text.or') }} <b>{{ $t('plan.plan_cpm.text.market_price') }}</b>{{ $t('plan.plan_cpm.text.multi_threaded_concurrent_execution') }}
        </div>
        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('plan.plan_cpm.text.mode_description') }}</b>
          <br />• <b>{{ $t('plan.plan_cpm.text.joint_closing') }}</b>{{ $t('plan.plan_cpm.text.supports_one_click_filling_existing_positions_mainly_used_stop_profit_stop_loss_supports_pnl') }} <br />• <b>{{ $t('plan.plan_cpm.text.joint_opening') }}</b>{{ $t('plan.plan_cpm.text.existing_positions_not_read_used_opening_new_positions') }}<b
            >{{ $t('plan.plan_cpm.text.only_triggered_alert_formulas') }}</b
          >
          {{ $t('plan.plan_cpm.text.no_pnl_due_no_position_generating_card_manually_configure_position_opening_task') }}
        </div>
      </InfoIcon>
    </div>

    <!-- Row 1 -->
    <div class="strat-form-row">
      <div class="col-left">
        <label>{{ $t('plan.plan_cpm.text.joint_trigger_conditions') }}</label>
        <div class="custom-select-wrapper">
          <CustomSelect
            v-model="cpmTriggerType"
            :options="triggerOptions"
            :disabled="cpmMode === 'OPEN'"
            :storage-key="cpmMode === 'OPEN' ? '' : 'cpm_trigger_type'"
          />
        </div>
      </div>
      <div class="col-right">
        <label>{{ cpmMode === 'OPEN' ? $t('plan.plan_cpm.text.default_way_open_position') : $t('plan.plan_cpm.text.default_way_close_position') }}</label>
        <div class="custom-select-wrapper">
          <CustomSelect
            v-model="defaultExecutionMode"
            :options="execOptions"
            :storage-key="cpmMode === 'OPEN' ? 'cpm_default_exec_open' : 'cpm_default_exec_close'"
          />
        </div>
      </div>
    </div>

    <!-- Row 2 -->
    <div class="strat-form-row">
      <div class="col-left">
        <label>{{ $t('plan.plan_cpm.text.global_position') }}</label>
        <div class="segmented-control mode-control">
          <input autocomplete="off" type="radio" id="cpm_mode_open" value="OPEN" v-model="cpmMode" />
          <label for="cpm_mode_open">{{ $t('plan.plan_cpm.text.open_a_position') }}</label>
          <input autocomplete="off" type="radio" id="cpm_mode_close" value="CLOSE" v-model="cpmMode" />
          <label for="cpm_mode_close">{{ $t('plan.plan_cpm.text.close_position') }}</label>
        </div>
      </div>
      <div class="col-right">
        <label>{{ cpmMode === 'OPEN' ? $t('plan.plan_cpm.text.default_direction_opening_position') : $t('plan.plan_cpm.text.default_direction_closing_positions') }}</label>
        <div
          class="segmented-control direction-control"
          :class="{ 'is-open-mode': cpmMode === 'OPEN' }"
        >
          <template v-if="cpmMode === 'OPEN'">
            <input autocomplete="off" type="radio" id="cpm_dir_long" value="OPEN_LONG" v-model="defaultDirection" />
            <label for="cpm_dir_long">{{ $t('plan.plan_cpm.text.open_long') }}</label>
            <input autocomplete="off" type="radio" id="cpm_dir_short" value="OPEN_SHORT" v-model="defaultDirection" />
            <label for="cpm_dir_short">{{ $t('plan.plan_cpm.text.open_short') }}</label>
          </template>
          <template v-else>
            <input autocomplete="off" type="radio" id="cpm_dir_short" value="OPEN_SHORT" v-model="defaultDirection" />
            <label for="cpm_dir_short">{{ $t('plan.plan_cpm.text.empty') }}</label>
            <input autocomplete="off" type="radio" id="cpm_dir_long" value="OPEN_LONG" v-model="defaultDirection" />
            <label for="cpm_dir_long">{{ $t('plan.plan_cpm.text.pinduo') }}</label>
          </template>
        </div>
      </div>
    </div>

    <!-- Row 3: Button -->
    <div class="strat-form-row compact-actions-row" style="margin-bottom: 0">
      <div class="col-left"></div>
      <div class="col-right">
        <GuardedActionButton
          :button-class="['action-btn', 'execute-btn-strip', planCpmButtonClass]"
          button-style="height: 31px !important"
          :disabled="planCpmSubmitDisabled"
          :disabled-reason="planCpmPmBlockedReason"
          @click="planCpmHandleExecute"
        >
          {{
            isSubmitting
              ? $t('plan.plan_cpm.text.is_submitting')
              : $t('plan.plan_cpm.text.generate_strategy_cards')
          }}
        </GuardedActionButton>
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

/* Close Mode (Default) Colors: Short=Green (Buy), Long=Red (Sell) */
.direction-control input[value='OPEN_SHORT']:checked + label {
  background-color: var(--accent-green) !important;
  color: white !important;
  box-shadow: none;
}
.direction-control input[value='OPEN_LONG']:checked + label {
  background-color: var(--accent-red) !important;
  color: white !important;
  box-shadow: none;
}

/* Open Mode Colors Overlay: Long=Green (Buy), Short=Red (Sell) */
.direction-control.is-open-mode input[value='OPEN_LONG']:checked + label {
  background-color: var(--accent-green) !important;
}
.direction-control.is-open-mode input[value='OPEN_SHORT']:checked + label {
  background-color: var(--accent-red) !important;
}

.custom-select-wrapper {
  height: 40px;
  width: 100%;
}
</style>
