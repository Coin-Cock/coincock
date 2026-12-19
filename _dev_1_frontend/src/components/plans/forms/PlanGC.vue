<script setup>
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { tGlobal } from '@/i18n'
import PlanDispatchAction from '@/components/plans/shared/PlanDispatchAction.vue'
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import NativeLikePicker from '@/components/shared/NativeLikePicker.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import { usePlanStore } from '@/composables/plan/usePlanStore'
import { useGlobalTasks } from '@/composables/tasks/useGlobalTasks'
import {
  FRONTEND_POLLING_KEYS,
  FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'
import { dispatchPlanCardHighlight } from '@/utils/planCardHighlight'
import {
  formatPlanPrereqLabel,
  isPlanRelaySpecificPrereqConditionAllowed,
  isPlanSelectableAsPrereq,
  resolvePrereqHighlightRelayRoles,
} from '@/components/plans/base/planPrereqUtils'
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

const emit = defineEmits(['update:symbol', 'handleTabComplete', 'toggleQuote', 'execute-plan'])
const autoDispatch = ref(true)

const planGcPmBlockedReason = computed(() =>
  resolvePredictionMarketPlanBlockedReason({
    selectedAccount: props.selectedAccount,
    planKey: 'GC',
    cryptoAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first_plan'),
  }),
)

const { localPlans } = usePlanStore()
const { fetchGlobalTasks } = useGlobalTasks()
let availableObjectsPollingTimer = null
const hoveredPrereqPlanId = ref('')

const prereqId = ref('NONE')
const prereqCondition = ref('PLAN_COMPLETED')

const prereqConditionOptions = computed(() => {
  if (!isPlanRelaySpecificPrereqConditionAllowed(planGcSelectedPrereqPlan.value)) {
    return [{ value: 'PLAN_COMPLETED', label: tGlobal('plan.plan_handoff.label.no_matter_what') }]
  }

  return [
    { value: 'PLAN_COMPLETED', label: tGlobal('plan.plan_handoff.label.no_matter_what') },
    {
      value: 'RELAY_A_COMPLETED',
      label: tGlobal('plan.plan_handoff.label.completed_passed_relay_single_tp_single_only'),
    },
    {
      value: 'RELAY_B_COMPLETED',
      label: tGlobal('plan.plan_handoff.label.completed_passed_relay_single_b_sl_single_only'),
    },
    { value: 'ANY_COMPLETED', label: tGlobal('plan.plan_handoff.label.any_side_completed') },
  ]
})

const planAliasMap = ref({})
const planGcLoadAliases = () => {
  try {
    const saved = localStorage.getItem('plan_aliases')
    if (saved) planAliasMap.value = JSON.parse(saved)
  } catch (e) {
    console.error(tGlobal('plan.plan_handoff.error.failed_load_alias'), e)
  }
}

const planGcRefreshAvailableObjects = async () => {
  planGcLoadAliases()
  try {
    await fetchGlobalTasks()
  } catch (e) {
    console.error('[PlanGC]', tGlobal('ui.frontend_log.upstream_plans_refresh_failed'), e)
  }
}

const planGcStopAvailableObjectsPolling = () => {
  if (!availableObjectsPollingTimer) return
  clearInterval(availableObjectsPollingTimer)
  availableObjectsPollingTimer = null
}

const planGcStartAvailableObjectsPolling = () => {
  planGcStopAvailableObjectsPolling()
  void planGcRefreshAvailableObjects()
  availableObjectsPollingTimer = setInterval(() => {
    void planGcRefreshAvailableObjects()
  }, getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.AVAILABLE_LIST_OBJECTS))
}

const handleAvailableObjectsPollingSettingsUpdated = () => {
  planGcStartAvailableObjectsPolling()
}

const planGcSelectedPrereqPlan = computed(() =>
  localPlans.value.find((plan) => plan.plan_id === prereqId.value) || null,
)

const planGcSelectedPrereqIsGc = computed(
  () => planGcSelectedPrereqPlan.value?.type === 'plan_both_gc',
)

const planGcResolvePrereqHighlightRelayRoles = () =>
  resolvePrereqHighlightRelayRoles(planGcSelectedPrereqPlan.value, prereqCondition.value)

const planGcSyncPrereqHoverHighlight = () => {
  if (!hoveredPrereqPlanId.value) {
    dispatchPlanCardHighlight('')
    return
  }
  dispatchPlanCardHighlight(
    hoveredPrereqPlanId.value,
    '',
    planGcResolvePrereqHighlightRelayRoles(),
  )
}

const planGcClearPrereqHoverHighlight = () => {
  hoveredPrereqPlanId.value = ''
  dispatchPlanCardHighlight('')
}

const planGcHandlePrereqOptionHover = (item) => {
  const nextPlanId = String(item?.value || '').trim()
  if (!nextPlanId || nextPlanId === 'NONE') {
    planGcClearPrereqHoverHighlight()
    return
  }
  hoveredPrereqPlanId.value = nextPlanId
  planGcSyncPrereqHoverHighlight()
}

const availablePrereqOptions = computed(() => {
  const options = [
    { value: 'NONE', label: tGlobal('plan.plan_handoff.label.no_pre_strategy_cards') },
  ]

  const activePlans = localPlans.value.filter((p) => isPlanSelectableAsPrereq(p))

  activePlans.forEach((p) => {
    options.push({
      value: p.plan_id,
      label: formatPlanPrereqLabel(p, planAliasMap.value),
    })
  })
  return options
})

watch(
  availablePrereqOptions,
  (newOptions) => {
    if (prereqId.value === 'NONE') return
    const exists = newOptions.some((opt) => opt.value === prereqId.value)
    if (!exists) {
      prereqId.value = 'NONE'
    }
  },
  { deep: true },
)

const currentLevel = computed(() => {
  if (prereqId.value === 'NONE') return 1
  const parent = localPlans.value.find((p) => p.plan_id === prereqId.value)
  if (parent && parent.params?.level) {
    return parseInt(parent.params.level) + 1
  }
  return 2
})

const isConditionLocked = computed(() => {
  if (prereqId.value === 'NONE') return true
  const parent = planGcSelectedPrereqPlan.value
  if (!parent) return false
  if (planGcSelectedPrereqIsGc.value) return true
  return !isPlanRelaySpecificPrereqConditionAllowed(parent)
})

const planGcPrereqConditionStorageKey = computed(() =>
  isConditionLocked.value ? '' : 'gc_prereq_cond_default',
)

watch(
  [prereqId, isConditionLocked, prereqCondition],
  ([newId, locked, newCond]) => {
    if (newId === 'NONE') {
      if (newCond !== 'PLAN_COMPLETED') prereqCondition.value = 'PLAN_COMPLETED'
      return
    }

    if (locked) {
      if (newCond !== 'PLAN_COMPLETED') prereqCondition.value = 'PLAN_COMPLETED'
      return
    }

    const validConditions = ['PLAN_COMPLETED', 'RELAY_A_COMPLETED', 'RELAY_B_COMPLETED', 'ANY_COMPLETED']
    if (!validConditions.includes(newCond)) {
      prereqCondition.value = 'PLAN_COMPLETED'
    }
  },
  { immediate: true },
)

watch(prereqCondition, () => {
  if (!hoveredPrereqPlanId.value) return
  planGcSyncPrereqHoverHighlight()
})

const planGcApplyCopiedPlan = (payload) => {
  if (!payload || payload.type !== 'plan_both_gc' || !payload.params) return
  const params = payload.params
  autoDispatch.value = params.autoDispatch === true
  prereqId.value = String(params.prereq_id || prereqId.value).trim() || prereqId.value
  prereqCondition.value = String(params.prereq_condition || prereqCondition.value).trim() || prereqCondition.value
}

watch(
  () => [props.copiedPlanVersion, props.copiedPlan],
  ([, payload]) => {
    planGcApplyCopiedPlan(payload)
  },
  { deep: true, immediate: true },
)

const planGcHandleExecute = () => {
  if (planGcPmBlockedReason.value) {
    alert(planGcPmBlockedReason.value)
    return
  }
  const prereqAlias = planGcSelectedPrereqPlan.value
    ? formatPlanPrereqLabel(planGcSelectedPrereqPlan.value, planAliasMap.value)
    : prereqId.value

  const params = {
    type: 'plan_both_gc',
    autoDispatch: autoDispatch.value,
    symbol: '',
    orderMode: 'BY_QUOTE',
    totalAmount: 0,
    prereq_id: prereqId.value,
    prereq_condition: prereqCondition.value,
    prereq_alias: prereqAlias,
    level: currentLevel.value,
  }

  const slots = [
    { index: 1, status: 'WAITING_CONFIG', tasks: [], role: 'GENERIC', isLocked: false },
  ]

  const confirmMessage =
    tGlobal('plan.plan_handoff.text.confirm_message') +
    tGlobal('ui.board_plan.text.gc') +
    '\n' +
    tGlobal('plan.plan_handoff.text.sure_want_create_plan')

  emit('execute-plan', {
    type: params.type,
    params,
    slots,
    confirmMessage,
  })
}

onMounted(() => {
  planGcStartAvailableObjectsPolling()
  if (typeof window !== 'undefined') {
    window.addEventListener(
      FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
      handleAvailableObjectsPollingSettingsUpdated,
    )
  }
})

onUnmounted(() => {
  planGcClearPrereqHoverHighlight()
  if (typeof window !== 'undefined') {
    window.removeEventListener(
      FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
      handleAvailableObjectsPollingSettingsUpdated,
    )
  }
  planGcStopAvailableObjectsPolling()
})

usePageConfigMemory('plan:GC', {
  'GC.autoDispatch': { source: autoDispatch, allowed: [true, false], defaultValue: true },
  'prereqId': prereqId,
  'prereqCondition': prereqCondition,
}, { enabled: () => !props.copiedPlan })
</script>

<template>
  <div class="plan-wrapper">
    <div class="abs-help-container">
      <InfoIcon :title="$t('plan.plan_card_gc.tooltip.info_title')" align="right" width="360px">
        <div class="tt-item">
          <b>{{ $t('plan.plan_card_gc.tooltip.info_line_1_tag') }}</b
          >{{ $t('plan.plan_card_gc.tooltip.info_line_1_desc') }}
        </div>
        <div class="tt-item">
          <b>{{ $t('plan.plan_card_gc.tooltip.info_line_2_tag') }}</b
          >{{ $t('plan.plan_card_gc.tooltip.info_line_2_desc') }}
        </div>
        <div class="tt-item">
          <b>{{ $t('plan.plan_card_gc.tooltip.info_line_3_tag') }}</b
          >{{ $t('plan.plan_card_gc.tooltip.info_line_3_desc') }}
        </div>
        <div class="tt-item">
          <b>{{ $t('plan.plan_card_gc.tooltip.info_line_4_tag') }}</b
          >{{ $t('plan.plan_card_gc.tooltip.info_line_4_desc') }}
        </div>
        <div class="tt-item">
          <b>{{ $t('plan.plan_card_gc.tooltip.info_line_5_tag') }}</b
          >{{ $t('plan.plan_card_gc.tooltip.info_line_5_desc') }}
        </div>
      </InfoIcon>
    </div>

    <div class="strat-form-row relative-row handoff-prereq-row">
      <div class="col-left">
        <label>{{
          $t('plan.plan_handoff.text.pre_strategy_card_dependency_triggers_strategy')
        }}</label>
        <div class="custom-select-wrapper">
          <NativeLikePicker
            v-model="prereqId"
            :options="availablePrereqOptions"
            :placeholder="$t('plan.plan_handoff.label.no_pre_strategy_cards')"
            :highlight-on-hover="false"
            @before-open="planGcRefreshAvailableObjects"
            @hover-item="planGcHandlePrereqOptionHover"
            @hover-clear="planGcClearPrereqHoverHighlight"
          />
        </div>
      </div>
      <div class="col-right">
        <label>{{
          $t('plan.plan_handoff.text.trigger_conditions_pre_strategy_card_status')
        }}</label>
        <div class="custom-select-wrapper">
          <CustomSelect
            v-model="prereqCondition"
            :options="prereqConditionOptions"
            :storage-key="planGcPrereqConditionStorageKey"
            :disabled="isConditionLocked"
          />
        </div>
      </div>
      <div class="dashed-outline"></div>
    </div>

    <div class="strat-form-row gc-actions-row" style="margin-bottom: 0">
      <div class="col-left"></div>
      <div class="col-right">
        <PlanDispatchAction v-model="autoDispatch" :disabled="isSubmitting">
          <GuardedActionButton
            :button-class="['action-btn', 'execute-btn-strip', 'btn-purple']"
            button-style="height: 31px !important"
            :disabled="isSubmitting || Boolean(planGcPmBlockedReason)"
            :disabled-reason="planGcPmBlockedReason"
            @click="planGcHandleExecute"
          >
            {{
              isSubmitting
                ? $t('plan.plan_handoff.text.is_submitting')
                : $t('plan.plan_handoff.text.generate_strategy_cards')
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

.handoff-prereq-row {
  --ho-row-padding: 6px;
  --ho-row-margin-left: -6px;
  --ho-row-width: calc(100% + 12px);
  --ho-dashed-top: -2px;
  --ho-dashed-right: -2px;
  --ho-dashed-bottom: -2px;
  --ho-dashed-left: -2px;

  padding: var(--ho-row-padding);
  margin-left: var(--ho-row-margin-left);
  margin-bottom: 12px;
  width: var(--ho-row-width);
  z-index: 1;
}

.handoff-prereq-row .dashed-outline {
  top: var(--ho-dashed-top);
  right: var(--ho-dashed-right);
  bottom: var(--ho-dashed-bottom);
  left: var(--ho-dashed-left);
  z-index: 0;
}

.custom-select-wrapper {
  height: 40px;
  width: 100%;
}
.gc-actions-row {
  margin-top: -8px;
}
</style>
