<script setup>
import { tGlobal } from '@/i18n'
import { ref, computed, watch, nextTick } from 'vue'
import TaskCard from '@/components/tasks/TaskCard.vue'
import TaskCardAction_TwapForceFillRemaining from '@/components/strategies/taskCardActions/TaskCardAction_TwapForceFillRemaining.vue'
import {
  TRAY_FIELD,
  getTrayPlaceholderDisplayText,
  getTaskTrayDebugText,
  getHandoffTrayKind,
  isTrayFilledTask,
} from '@/composables/plan/usePlanStore'
import { usePlanSubTaskPagePreferences } from '@/composables/user/usePlanSubTaskPagePreferences'
import { dispatchTaskCardHighlight } from '@/utils/taskCardHighlight'
import PlanSlotBase, {
  useSlotExpandState,
  usePlanSlotTaskExpandState,
  useSlotCancelEmitter,
} from '../base/Base_PlanSlot.vue'

// ===== Module: handoffSlot =====
// ===== Inputs =====
const props = defineProps({
  slotData: { type: Object, required: true },
  planId: { type: String, default: '' },
  activeContext: { type: Object, default: null },
  planType: { type: String, default: 'plan_both_handoff' },
  planParams: { type: Object, default: () => ({}) },
  treeRelayConfigureRequest: { type: Object, default: null },
  isPlanTerminal: { type: Boolean, default: false },
  planStatus: { type: String, default: 'DRAFT' },
  isPlanStopping: { type: Boolean, default: false },
  prereqLabel: { type: String, default: null },
  postPlanCount: { type: Number, default: 0 },
  triggerLabel: { type: String, default: '' },
  totalPostPlanCount: { type: Number, default: 0 },
  isOptimisticPlan: { type: Boolean, default: false },
})

// ===== Outputs =====
const emit = defineEmits(['configure-slot', 'cancel-task', 'remove-task'])

const hiddenTaskIds = ref(new Set())
const relayTaskCardRefs = {
  RELAY_1: ref(null),
  RELAY_2: ref(null),
}
const { isExpanded, toggleExpand } = useSlotExpandState({
  storageKey: () => `slot_expand:${props.planId || props.planType}:slot:${props.slotData?.index}`,
})
const { expandedTaskIds, toggleTaskExpand, setTaskExpanded } = usePlanSlotTaskExpandState(props)
const { handleTaskCancel } = useSlotCancelEmitter(emit)
const { resolvePlanSubTaskDefaultConfigPage } = usePlanSubTaskPagePreferences()

const isHandoff = computed(() => props.planType === 'plan_both_handoff')
const handoffSlotPlanStoppingActive = computed(() => props.isPlanStopping)
const handoffSlotGetTrayDebugText = (task) => getTaskTrayDebugText(task)
const handoffSlotGetRoleSlotIndex = (role) => (role === 'HEAD' ? 0 : role === 'RELAY_1' ? 1 : 2)
const handoffSlotGetRoleTaskIndex = (role) => handoffSlotGetRoleSlotIndex(role)
const handoffSlotGetRoleTrayKind = (role) =>
  getHandoffTrayKind(props.planParams?.handoffType, handoffSlotGetRoleSlotIndex(role))
const handoffSlotNormalizeTreeRelayRole = (role) => (
  role === 'head' ? 'HEAD' : role === 'relayA' ? 'RELAY_1' : role === 'relayB' ? 'RELAY_2' : ''
)
const handoffSlotSetRelayTaskCardRef = (role, element) => {
  const targetRef = relayTaskCardRefs[role]
  if (!targetRef) return
  targetRef.value = element || null
}
const handoffSlotGetRelayTaskCardElement = (role) => relayTaskCardRefs[role]?.value || null

const slotLabel = computed(() => {
  if (isHandoff.value) return tGlobal('plan.plan_slot_handoff.text.task_force')
  return tGlobal('plan.plan_slot_handoff.text.position_param0', { p0: props.slotData.index })
})

const handoffTasksMap = computed(() => {
  if (!isHandoff.value) return {}
  const tasks = props.slotData.tasks || []
  const getTaskByRole = (role) => {
    const slotIndex = handoffSlotGetRoleSlotIndex(role)
    const taskIndex = handoffSlotGetRoleTaskIndex(role)
    const trayKind = handoffSlotGetRoleTrayKind(role)
    let t =
      tasks.find((item) => item._handoff_role === role) ||
      tasks.find((item) => {
        const params = item?.params || {}
        return (
          Number(params[TRAY_FIELD.slotIndex]) === slotIndex &&
          Number(params[TRAY_FIELD.taskIndex]) === taskIndex &&
          String(params[TRAY_FIELD.kind] || '') === trayKind
        )
      })
    if (t && hiddenTaskIds.value.has(t.task_id)) {
      t = null
    }
    if (!t) {
      t = {
        task_id: `ho_ph_${role}`,
        isPlaceholder: true,
        _handoff_role: role,
        strategy_name: 'placeholder',
        params: {
          [TRAY_FIELD.slotIndex]: slotIndex,
          [TRAY_FIELD.taskIndex]: taskIndex,
          [TRAY_FIELD.kind]: trayKind,
        },
      }
    }
    return {
      ...t,
      params: {
        ...t.params,
        [TRAY_FIELD.slotIndex]: t?.params?.[TRAY_FIELD.slotIndex] ?? slotIndex,
        [TRAY_FIELD.taskIndex]: t?.params?.[TRAY_FIELD.taskIndex] ?? taskIndex,
        [TRAY_FIELD.kind]: t?.params?.[TRAY_FIELD.kind] || trayKind,
      },
    }
  }
  return {
    HEAD: getTaskByRole('HEAD'),
    RELAY_1: getTaskByRole('RELAY_1'),
    RELAY_2: getTaskByRole('RELAY_2'),
  }
})

const isHeadTerminal = computed(() => {
  if (!isHandoff.value) return false
  const head = handoffTasksMap.value.HEAD
  if (!head || head.isPlaceholder) return false
  return ['COMPLETED', 'CANCELLED', 'FAILED', 'PARTIAL'].includes(head.status)
})

const handoffSlotTranslateText = (key, fallback) => {
  const translated = tGlobal(key)
  return translated === key ? fallback : translated
}

const handoffConnectorText = computed(() => {
  const mode = props.planParams.relayMode
  const type = props.planParams.handoffType
  if (type === 'BRACKET' || mode === 'CANCEL_OTHER') {
    return handoffSlotTranslateText('plan.plan_slot_handoff.text.connector_oco', 'OCO')
  }
  if (mode === 'KEEP_OTHER') {
    return handoffSlotTranslateText('plan.plan_slot_handoff.text.connector_ono', 'ONO')
  }
  return '?'
})

const handoffSlotBuildHandoffSlotMeta = (role, taskIndex = 0, preset = {}) => {
  const isBracket = props.planParams.handoffType === 'BRACKET'
  const bracketMarketType = String(props.planParams?.marketType || 'FUTURES')
    .trim()
    .toUpperCase()
  const isBracketSpot = isBracket && bracketMarketType === 'SPOT'
  const isBracketPm = isBracket && bracketMarketType === 'PM'
  const trayKind = handoffSlotGetRoleTrayKind(role)

  const configTitle =
    role === 'HEAD'
      ? tGlobal('plan.plan_slot_handoff.tooltip.order_relay_first_order')
      : role === 'RELAY_1'
        ? tGlobal('plan.plan_slot_handoff.tooltip.order_relay_order')
        : tGlobal('plan.plan_slot_handoff.tooltip.order_relay_order_b')

  const allowedStrategies = isBracket
    ? isBracketPm
      ? ['chase', 'limit_in_exchange', 'twap', 'twbp', 'trail', 'btd', 'signal', 'wick']
      : isBracketSpot
      ? ['chase', 'limit_in_exchange', 'cond', 'twap', 'twbp', 'trail', 'btd', 'signal', 'wick']
      : ['chase', 'limit_in_exchange', 'cond', 'twap', 'twbp', 'trail', 'btd', 'strangle', 'signal', 'wick']
    : [
        'chase',
        'limit_in_exchange',
        'cond',
        'break_even',
        'twap',
        'twbp',
        'trail',
        'btd',
        'flip',
        'closeall',
        'strangle',
        'signal',
        'controlprocess',
        'alert',
        'wick',
      ]


  if (!isBracket || role === 'HEAD') allowedStrategies.push('ladder')
  const readOnlyFields = Array.isArray(preset?._readOnlyFields) ? [...preset._readOnlyFields] : []
  if (isBracket && role === 'HEAD' && !readOnlyFields.includes('strangleOCO')) {
    readOnlyFields.push('strangleOCO')
  }
  if (!isBracket && role !== 'HEAD') {
    // 自定义模式下，接力单 A/B 允许 ALERT，但触发次数固定单次。
    if (!readOnlyFields.includes('isOnce')) readOnlyFields.push('isOnce')
  }

  const wickConstraints =
    isBracket && role === 'HEAD'
      ? {
          forceS1Enable: false,
          forceS2Enable: true,
          lockS1: true,
          lockS2: true,
          lockS1Sub: true,
          lockS2Sub: true,
          forceS2SubEnable: false,
          forceScenario: isBracketSpot || isBracketPm ? 'DIP' : props.planParams.direction === 'LONG' ? 'DIP' : 'PUMP',
          lockScenario: true,
          forceAmount: parseFloat(preset.amount || props.planParams.totalAmount || 0),
          lockAmount: true,
        }
      : null
  const presetStrategyName = String(preset?.strategy_name || '')
    .trim()
    .toLowerCase()
  const preferredStrategy = allowedStrategies.includes(presetStrategyName)
    ? presetStrategyName
    : resolvePlanSubTaskDefaultConfigPage({
        planScopeKey: props.planType,
        trayKind,
        allowedStrategies,
        fallbackStrategy: 'chase',
      })

  return {
    ...(role === 'HEAD'
      ? {
          strangleOCO: true,
        }
      : {}),
    ...(isBracket
      ? {}
      : {
          isOnce: true,
          triggerFreq: 1,
        }),
    _configTitle: configTitle,
    _headerMeta: {
      mode: 'NONE',
      rows: [],
    },
    _preferredStrategy: preferredStrategy,
    _allowedStrategies: allowedStrategies,
    _readOnlyFields: isBracket ? [...readOnlyFields, 'instant'] : readOnlyFields,
    ...(isBracket ? { instant: false } : {}),
    _wickConstraints: wickConstraints,
    _allowControlProcess: !isBracket,
    _allowManualEntry: false,
    _trayMeta: {
      [TRAY_FIELD.slotIndex]: handoffSlotGetRoleSlotIndex(role),
      [TRAY_FIELD.taskIndex]: taskIndex,
      [TRAY_FIELD.kind]: trayKind,
    },
    [TRAY_FIELD.slotIndex]: handoffSlotGetRoleSlotIndex(role),
    [TRAY_FIELD.taskIndex]: taskIndex,
    [TRAY_FIELD.kind]: trayKind,
  }
}

const handoffSlotPickPmMarketFields = (source = {}) => {
  const rawProviderId = String(
    source.provider_id ||
      source.providerId ||
      source.exchange ||
      '',
  )
    .trim()
    .toLowerCase()
  const providerId =
    rawProviderId === 'hyperliquid' || rawProviderId === 'hl'
      ? 'hyperliquid'
      : rawProviderId === 'polymarket' || rawProviderId === 'poly'
        ? 'polymarket'
        : ''
  const rawAssetId = String(source.rawAssetId || source.raw_asset_id || '').trim()
  const eventIdentifier = String(
    source.eventIdentifier ||
      source.event_identifier ||
      source.originalEventIdentifier ||
      source.original_event_identifier ||
      source.selectedTokenId ||
      source.selected_token_id ||
      source.tokenId ||
      source.token_id ||
      rawAssetId ||
      '',
  ).trim()
  const selectedTokenId = String(
    source.selectedTokenId ||
      source.selected_token_id ||
      source.tokenId ||
      source.token_id ||
      rawAssetId ||
      '',
  ).trim()
  const outcomeSide = String(source.outcomeSide || source.outcome_side || '')
    .trim()
    .toUpperCase()
  const eventTitle = String(
    source.event_title ||
      source.eventTitle ||
      source.title ||
      source.market_label_display ||
      source.marketLabelDisplay ||
      '',
  ).trim()
  const marketLabel = String(
    source.market_label_display ||
      source.marketLabelDisplay ||
      source.market_question ||
      source.marketQuestion ||
      eventTitle ||
      '',
  ).trim()

  return {
    ...(providerId
      ? {
          exchange: providerId,
          providerId,
          provider_id: providerId,
        }
      : {}),
    eventIdentifier,
    event_identifier: eventIdentifier,
    originalEventIdentifier: String(source.originalEventIdentifier || source.original_event_identifier || eventIdentifier).trim(),
    original_event_identifier: String(source.original_event_identifier || source.originalEventIdentifier || eventIdentifier).trim(),
    identifierMode: String(source.identifierMode || source.identifier_mode || (rawAssetId ? 'RAW_ASSET_ID' : 'URL')).trim().toUpperCase() || 'URL',
    identifier_mode: String(source.identifier_mode || source.identifierMode || (rawAssetId ? 'RAW_ASSET_ID' : 'URL')).trim().toUpperCase() || 'URL',
    selectedTokenId,
    selected_token_id: selectedTokenId,
    tokenId: selectedTokenId,
    token_id: selectedTokenId,
    rawAssetId,
    raw_asset_id: rawAssetId,
    outcomeSide,
    outcome_side: outcomeSide,
    event_title: eventTitle,
    eventTitle,
    title: eventTitle,
    market_label_display: marketLabel,
    marketLabelDisplay: marketLabel,
    market_question: String(source.market_question || source.marketQuestion || marketLabel).trim(),
    market_slug: String(source.market_slug || source.marketSlug || '').trim(),
    outcome_label_display: String(
      source.outcome_label_display ||
        source.outcomeLabelDisplay ||
        source.outcome_label_raw ||
        source.outcomeLabelRaw ||
        outcomeSide,
    ).trim(),
    outcome_label_raw: String(source.outcome_label_raw || source.outcomeLabelRaw || outcomeSide).trim(),
  }
}

const handoffSlotHandleHandoffClick = (role) => {
  if (props.slotData.isLocked || props.isPlanTerminal) {
    return
  }
  if (props.isOptimisticPlan) return
  if (isTrayFilledTask(handoffTasksMap.value?.[role])) return

  if (props.planParams.handoffType === 'BRACKET' && role !== 'HEAD') {
    return
  }

  if (props.planParams.handoffType !== 'BRACKET' && role !== 'HEAD') {
    if (isHeadTerminal.value) return
  }

  const targetSlotIndex = handoffSlotGetRoleSlotIndex(role)
  const targetTaskIndex = handoffSlotGetRoleTaskIndex(role)

  const planSymbolRaw = String(props.planParams?.symbol || '')
    .trim()
    .toUpperCase()
  const planSymbolParts = planSymbolRaw.split('/')
  const planSymbolBase = (planSymbolParts[0] || '').trim()
  const planQuote = String(
    planSymbolParts[1] || props.planParams?.quote_currency || props.planParams?.quoteCurrency || '',
  )
    .trim()
    .toUpperCase()
  const planDexType = String(
    props.planParams?.hyperliquidDexType || props.planParams?.hyperliquid_dex_type || '',
  )
    .trim()
    .toLowerCase()
  const planMarketType = String(props.planParams?.marketType || props.planParams?.market_type || 'FUTURES')
    .trim()
    .toUpperCase()
  const isBracket = props.planParams.handoffType === 'BRACKET'
  const isBracketPm = isBracket && planMarketType === 'PM'
  const basePreset = {}
  if (!isBracketPm && planSymbolBase && planQuote) {
    basePreset.symbol = `${planSymbolBase}/${planQuote}`
  }
  if (!isBracketPm && planQuote) {
    basePreset.quote_currency = planQuote
  }
  if (planDexType) {
    basePreset.hyperliquidDexType = planDexType
    basePreset.hyperliquid_dex_type = planDexType
  }

  let preset = { ...basePreset }

  if (role === 'HEAD') {
    if (isBracket) {
      const p = props.planParams
      const pMarketType = String(p.marketType || p.market_type || 'FUTURES').trim().toUpperCase()
      const isPmHead = pMarketType === 'PM'
      preset = {
        ...basePreset,
        ...(isPmHead ? handoffSlotPickPmMarketFields(p) : {}),
        symbol: isPmHead ? '' : p.symbol,
        quote_currency: isPmHead ? '' : basePreset.quote_currency,
        quoteCurrency: isPmHead ? '' : basePreset.quote_currency,
        marketType: pMarketType,
        market_type: pMarketType,
        orderMode: p.orderMode,
        amount: p.totalAmount,
        triggerPrice: p.triggerPrice,
        triggerCondition: p.triggerCondition,
        _readOnlyFields: [
          'symbol',
          'orderMode',
          'amount',
          'marketType',
          'futuresAction',
          'futuresSide',
          'spotSide',
        ],
      }

      if (isPmHead) {
        preset.side = 'BUY'
        preset.futuresSide = 'BUY'
        preset.spotSide = 'BUY'
        preset.action = ''
        preset._readOnlyFields.push(
          'eventIdentifier',
          'selectedTokenId',
          'identifierMode',
          'outcomeSide',
          'side',
        )
      }

      if (p.triggerPrice && parseFloat(p.triggerPrice) > 0) {
        preset._readOnlyFields.push('triggerPrice', 'triggerCondition')
      }

      if (isPmHead) {
        preset.futuresAction = ''
      } else if (p.direction === 'LONG') {
        preset.futuresSide = 'BUY'
        preset.spotSide = 'BUY'
      } else {
        preset.futuresSide = 'SELL'
        preset.spotSide = 'SELL'
      }
      if (pMarketType === 'SPOT') {
        preset.futuresSide = 'BUY'
        preset.spotSide = 'BUY'
      }
      if (isPmHead) {
        preset.futuresAction = ''
      } else if (p.action === 'OPEN') {
        preset.futuresAction = 'OPEN'
      } else {
        preset.futuresAction = 'CLOSE'
      }
    } else {
      preset = { ...basePreset }
    }
  }

  emit('configure-slot', {
    slotIndex: targetSlotIndex,
    taskIndex: targetTaskIndex,
    taskData: preset,
    slotMeta: handoffSlotBuildHandoffSlotMeta(role, targetTaskIndex, preset),
  })
}

const handoffSlotHandleHandoffDelete = (role) => {
  if (props.isPlanTerminal) return

  const task = props.slotData.tasks.find((t) => t._handoff_role === role)
  if (isTrayFilledTask(task)) return
  if (task && task.task_id) {
    hiddenTaskIds.value.add(task.task_id)
    const idx = props.slotData.tasks.indexOf(task)
    if (idx !== -1) {
      emit('remove-task', { slotIndex: props.slotData.index, taskIndex: idx })
    }
  }
}

const handoffSlotGetHandoffPlaceholderText = (role) => {
  if (!isHandoff.value) return ''

  if (role === 'HEAD') return tGlobal('plan.plan_slot_handoff.placeholder.click_configure_header_order')

  if (props.planParams.handoffType === 'BRACKET') {
    if (role === 'RELAY_1') return tGlobal('plan.plan_slot_handoff.text.wait_first_order_completed_automatically_derive_take_profit_order')
    if (role === 'RELAY_2') return tGlobal('plan.plan_slot_handoff.text.wait_first_order_completed_automatically_derive_stop_loss_order')
  }

  if (isHeadTerminal.value) return tGlobal('plan.plan_slot_handoff.text.first_order_ended')

  if (role === 'RELAY_1') return tGlobal('plan.plan_slot_handoff.text.click_configure_relay_order')
  if (role === 'RELAY_2') return tGlobal('plan.plan_slot_handoff.text.click_configure_relay_order_b')
  return ''
}

const handoffSlotGetHandoffPlaceholderDisplayText = (role) =>
  getTrayPlaceholderDisplayText(
    handoffTasksMap.value?.[role],
    handoffSlotGetHandoffPlaceholderText(role),
  )

const handoffSlotHandleRelayTaskMouseEnter = (taskId) => {
  const normalizedTaskId = String(taskId || '').trim()
  if (!normalizedTaskId) return
  dispatchTaskCardHighlight(normalizedTaskId, 'cyan')
}

const handoffSlotHandleRelayTaskMouseLeave = () => {
  dispatchTaskCardHighlight('', '')
}

const handoffSlotScrollRelayTaskIntoView = async (role) => {
  await nextTick()
  await nextTick()
  handoffSlotGetRelayTaskCardElement(role)?.scrollIntoView({
    behavior: 'smooth',
    block: 'center',
    inline: 'nearest',
  })
}

const handoffSlotOpenRelayTaskFromTree = async (role, task) => {
  const taskId = String(task?.task_id || '').trim()
  if (!taskId || task?.isPlaceholder) return
  if (!isExpanded.value) toggleExpand()
  setTaskExpanded(taskId, true)
  await handoffSlotScrollRelayTaskIntoView(role)
}

const isEditingHandoffSlot = (targetSlotIndex) => {
  if (!props.activeContext) return false
  return (
    String(props.activeContext.planId) === String(props.planId) &&
    Number(props.activeContext.slotIndex) === Number(targetSlotIndex)
  )
}

watch(
  () => props.treeRelayConfigureRequest?.nonce,
  () => {
    const request = props.treeRelayConfigureRequest
    if (!request || String(request.planId || '') !== String(props.planId || '')) return
    const role = handoffSlotNormalizeTreeRelayRole(request.role)
    if (!role) return
    const task = role === 'HEAD'
      ? handoffTasksMap.value.HEAD
      : role === 'RELAY_1'
        ? handoffTasksMap.value.RELAY_1
        : handoffTasksMap.value.RELAY_2

    if (String(request.mode || '').trim() === 'expand-task') {
      void handoffSlotOpenRelayTaskFromTree(role, task)
      return
    }

    if (props.activeContext) return
    if (!task?.isPlaceholder) return
    handoffSlotHandleHandoffClick(role)
  },
)
</script>

<template>
  <PlanSlotBase
    :isLocked="slotData.isLocked"
    :isExpanded="isExpanded"
    :isPlanTerminal="isPlanTerminal"
    @toggle-expand="toggleExpand"
  >
    <template #header-left>
      <span class="slot-index">{{ slotLabel }}</span>

      <template v-if="isHandoff">
        <span class="chain-info-tag handoff-chain-info-tag">
          {{ $t('plan.plan_slot_handoff.text.current_level') }}
          <span class="handoff-level-prefix">L</span
          ><span class="handoff-level-number">{{ planParams.level || 1 }}</span>
          <span class="handoff-chain-divider">|</span>
          {{ prereqLabel || $t('plan.plan_slot_handoff.text.prerequisites_none') }}
          <span class="handoff-chain-divider">|</span>
          {{ triggerLabel }}
          <span class="handoff-chain-divider">|</span> {{ $t('plan.plan_slot_handoff.text.directly_subordinate') }}{{ postPlanCount }}
          <span class="handoff-chain-divider">|</span> {{ $t('plan.plan_slot_handoff.text.total_post_position_strategy_tree') }}{{ totalPostPlanCount }}
        </span>
      </template>
    </template>

    <template #header-right>
      <span v-if="slotData.title" class="slot-title-tag">{{ slotData.title }}</span>
    </template>
    <div v-if="isHandoff" class="handoff-layout">
      <div class="handoff-row">
        <div class="handoff-content">
          <template v-if="handoffTasksMap.HEAD.isPlaceholder">
            <div
              class="empty-slot-hint"
              :title="
                isTrayFilledTask(handoffTasksMap.HEAD)
                  ? handoffSlotGetHandoffPlaceholderDisplayText('HEAD')
                  : isOptimisticPlan
                  ? $t('plan.plan_slot_scaled.text.wait_backend_create_then_configure')
                  : ''
              "
              :style="isOptimisticPlan || isTrayFilledTask(handoffTasksMap.HEAD) ? 'pointer-events: none;' : ''"
              @click="handoffSlotHandleHandoffClick('HEAD')"
              :data-tray-debug="handoffSlotGetTrayDebugText(handoffTasksMap.HEAD)"
              :class="{
                'editing-glow': isEditingHandoffSlot(0),
                'disabled-placeholder': isOptimisticPlan || isTrayFilledTask(handoffTasksMap.HEAD),
              }"
            >
              <span>{{ handoffSlotGetHandoffPlaceholderDisplayText('HEAD') }}</span>
            </div>
          </template>
          <template v-else>
            <TaskCard
              :task="handoffTasksMap.HEAD"
              :isExpanded="expandedTaskIds.has(handoffTasksMap.HEAD.task_id)"
              :isSubSlot="true"
              :allowDelete="false"
              :hideAlertCopy="true"
              :force-cancelling-active="handoffSlotPlanStoppingActive"
              @toggle-expand="toggleTaskExpand"
              @cancel-task="handleTaskCancel"
              @delete-entry="() => handoffSlotHandleHandoffDelete('HEAD')"
            >
              <template #header-right-actions>
                <TaskCardAction_TwapForceFillRemaining :task="handoffTasksMap.HEAD" />
              </template>
            </TaskCard>
          </template>
        </div>
      </div>

      <div class="handoff-arrow-gap">
        <div class="arrow-char">↓</div>
      </div>

      <div class="handoff-row">
        <div v-if="planParams.handoffType === 'BRACKET'" class="ribbon-strip ribbon-tp">TP</div>
        <div v-else class="ribbon-strip ribbon-custom-a">A</div>

        <div class="handoff-content has-ribbon">
          <template v-if="handoffTasksMap.RELAY_1.isPlaceholder">
            <div
              class="empty-slot-hint sub-empty"
              @click="handoffSlotHandleHandoffClick('RELAY_1')"
              :data-tray-debug="handoffSlotGetTrayDebugText(handoffTasksMap.RELAY_1)"
              :title="
                isTrayFilledTask(handoffTasksMap.RELAY_1)
                  ? handoffSlotGetHandoffPlaceholderDisplayText('RELAY_1')
                  : isOptimisticPlan
                  ? $t('plan.plan_slot_scaled.text.wait_backend_create_then_configure')
                  : ''
              "
              :style="isOptimisticPlan || isTrayFilledTask(handoffTasksMap.RELAY_1) ? 'pointer-events: none;' : ''"
              :class="{
                'disabled-placeholder':
                  isOptimisticPlan ||
                  isTrayFilledTask(handoffTasksMap.RELAY_1) ||
                  planParams.handoffType === 'BRACKET' ||
                  isHeadTerminal ||
                  isPlanTerminal,
                'editing-glow': isEditingHandoffSlot(1),
              }"
            >
              <span>{{ handoffSlotGetHandoffPlaceholderDisplayText('RELAY_1') }}</span>
            </div>
          </template>
          <template v-else>
            <div
              :ref="(element) => handoffSlotSetRelayTaskCardRef('RELAY_1', element)"
              @mouseenter="handoffSlotHandleRelayTaskMouseEnter(handoffTasksMap.RELAY_1.task_id)"
              @mouseleave="handoffSlotHandleRelayTaskMouseLeave"
            >
              <TaskCard
                :task="handoffTasksMap.RELAY_1"
                :isExpanded="expandedTaskIds.has(handoffTasksMap.RELAY_1.task_id)"
                :isSubSlot="true"
                :allowDelete="false"
                :hideAlertCopy="true"
                :force-cancelling-active="handoffSlotPlanStoppingActive"
                @toggle-expand="toggleTaskExpand"
                @cancel-task="handleTaskCancel"
                @delete-entry="() => handoffSlotHandleHandoffDelete('RELAY_1')"
              >
                <template #header-right-actions>
                  <TaskCardAction_TwapForceFillRemaining :task="handoffTasksMap.RELAY_1" />
                </template>
              </TaskCard>
            </div>
          </template>
        </div>
      </div>

      <div class="handoff-connector-gap">
        <span class="connector-text">{{ handoffConnectorText }}</span>
      </div>

      <div class="handoff-row">
        <div v-if="planParams.handoffType === 'BRACKET'" class="ribbon-strip ribbon-sl">SL</div>
        <div v-else class="ribbon-strip ribbon-custom-b">B</div>

        <div class="handoff-content has-ribbon">
          <template v-if="handoffTasksMap.RELAY_2.isPlaceholder">
            <div
              class="empty-slot-hint sub-empty"
              @click="handoffSlotHandleHandoffClick('RELAY_2')"
              :data-tray-debug="handoffSlotGetTrayDebugText(handoffTasksMap.RELAY_2)"
              :title="
                isTrayFilledTask(handoffTasksMap.RELAY_2)
                  ? handoffSlotGetHandoffPlaceholderDisplayText('RELAY_2')
                  : isOptimisticPlan
                  ? $t('plan.plan_slot_scaled.text.wait_backend_create_then_configure')
                  : ''
              "
              :style="isOptimisticPlan || isTrayFilledTask(handoffTasksMap.RELAY_2) ? 'pointer-events: none;' : ''"
              :class="{
                'disabled-placeholder':
                  isOptimisticPlan ||
                  isTrayFilledTask(handoffTasksMap.RELAY_2) ||
                  planParams.handoffType === 'BRACKET' ||
                  isHeadTerminal ||
                  isPlanTerminal,
                'editing-glow': isEditingHandoffSlot(2),
              }"
            >
              <span>{{ handoffSlotGetHandoffPlaceholderDisplayText('RELAY_2') }}</span>
            </div>
          </template>
          <template v-else>
            <div
              :ref="(element) => handoffSlotSetRelayTaskCardRef('RELAY_2', element)"
              @mouseenter="handoffSlotHandleRelayTaskMouseEnter(handoffTasksMap.RELAY_2.task_id)"
              @mouseleave="handoffSlotHandleRelayTaskMouseLeave"
            >
              <TaskCard
                :task="handoffTasksMap.RELAY_2"
                :isExpanded="expandedTaskIds.has(handoffTasksMap.RELAY_2.task_id)"
                :isSubSlot="true"
                :allowDelete="false"
                :hideAlertCopy="true"
                :force-cancelling-active="handoffSlotPlanStoppingActive"
                @toggle-expand="toggleTaskExpand"
                @cancel-task="handleTaskCancel"
                @delete-entry="() => handoffSlotHandleHandoffDelete('RELAY_2')"
              >
                <template #header-right-actions>
                  <TaskCardAction_TwapForceFillRemaining :task="handoffTasksMap.RELAY_2" />
                </template>
              </TaskCard>
            </div>
          </template>
        </div>
      </div>
    </div>
  </PlanSlotBase>
</template>

<style scoped>
@import '@/components/plans/base/plancard.css';

.handoff-level-prefix {
  font-weight: 700;
  color: var(--text-primary);
}

.handoff-level-number {
  font-weight: 700;
  color: var(--accent-gold);
}

.handoff-chain-divider {
  opacity: 0.3;
  margin: 0 4px;
}

.handoff-chain-info-tag {
  transition: color 0.18s ease;
}

.handoff-chain-info-tag:hover {
  color: var(--text-primary);
}

.handoff-chain-info-tag:hover .handoff-level-prefix,
.handoff-chain-info-tag:hover .handoff-chain-divider {
  color: var(--text-primary);
}

.handoff-chain-info-tag:hover .handoff-level-number {
  color: var(--accent-gold);
}

.handoff-chain-info-tag:hover .handoff-chain-divider {
  opacity: 0.55;
}

.connector-text {
  font-style: normal;
}
</style>
