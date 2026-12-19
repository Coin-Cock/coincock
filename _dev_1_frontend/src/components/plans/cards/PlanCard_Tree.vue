<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { tGlobal } from '@/i18n'
import PlanCardHandoff from './PlanCard_Handoff.vue'
import PlanCardGC from './PlanCard_GC.vue'
import PlanCardTreeNode from './PlanCard_TreeNode.vue'
import { clearControlProcessTargetHighlight } from '@/components/strategies/controlProcess/controlProcessTargets'
import { dispatchPlanCardHighlight } from '@/utils/planCardHighlight'
import { dispatchTaskCardHighlight } from '@/utils/taskCardHighlight'
import {
  TRADING_CARD_VIEW_MODE_TILE,
  getTradingCardThumbnailTypography,
  normalizeTradingCardTileColumns,
} from '@/composables/user/useTradingCardLayoutSettings'
import { buildPlanThumbnailRows } from '../list/planThumbnailRows'
import { useHandoffTreeStart } from './useHandoffTreeStart'
import { useCancellingStatus } from '@/composables/tasks/useCancellingStatus'

const props = defineProps({
  tree: { type: Object, required: true },
  activeContext: { type: Object, default: null },
  globalTasks: { type: Object, default: () => ({}) },
  isPinned: { type: Boolean, default: false },
  treeAlias: { type: String, default: '' },
  allAliases: { type: Object, default: () => ({}) },
  availableAccounts: { type: Array, default: () => [] },
  cardLayoutMode: { type: String, default: '' },
  tileColumns: { type: [Number, String], default: 3 },
  highlightedPlanId: { type: String, default: '' },
  highlightTone: { type: String, default: '' },
  highlightedRelayRoles: { type: Array, default: () => [] },
  highlightedTaskId: { type: String, default: '' },
  highlightedTaskTone: { type: String, default: '' },
})

const emit = defineEmits([
  'slot-action',
  'open-settings',
  'cancel-plan',
  'cancel-task',
  'start-plan',
  'delete-plan',
  'toggle-pin',
  'update-alias',
  'start-tree',
])

const PLAN_TREE_EXPAND_BUCKET_KEY = 'trade_plan_tree_card_expand_state'
const PLAN_TREE_MEMBER_EXPAND_BUCKET_KEY = 'trade_plan_tree_member_expand_state'
const PLAN_CARD_EXPAND_BUCKET_KEY = 'trade_plan_card_expand_state'

const readTreeExpandBucket = () => {
  try {
    const raw = localStorage.getItem(PLAN_TREE_EXPAND_BUCKET_KEY)
    if (!raw) return {}
    const parsed = JSON.parse(raw)
    return parsed && typeof parsed === 'object' ? parsed : {}
  } catch {
    return {}
  }
}

const writeTreeExpandBucket = (data) => {
  try {
    localStorage.setItem(PLAN_TREE_EXPAND_BUCKET_KEY, JSON.stringify(data))
  } catch {
    //
  }
}

const readTreeExpanded = (treeKey) => {
  const normalizedTreeKey = String(treeKey || '').trim()
  if (!normalizedTreeKey) return true
  const bucket = readTreeExpandBucket()
  return Object.prototype.hasOwnProperty.call(bucket, normalizedTreeKey)
    ? !!bucket[normalizedTreeKey]
    : true
}

const persistTreeExpanded = (treeKey, expanded) => {
  const normalizedTreeKey = String(treeKey || '').trim()
  if (!normalizedTreeKey) return
  const bucket = readTreeExpandBucket()
  bucket[normalizedTreeKey] = !!expanded
  writeTreeExpandBucket(bucket)
}

const readMemberExpandBucket = () => {
  try {
    const raw = localStorage.getItem(PLAN_TREE_MEMBER_EXPAND_BUCKET_KEY)
    if (!raw) return {}
    const parsed = JSON.parse(raw)
    return parsed && typeof parsed === 'object' ? parsed : {}
  } catch {
    return {}
  }
}

const writeMemberExpandBucket = (data) => {
  try {
    localStorage.setItem(PLAN_TREE_MEMBER_EXPAND_BUCKET_KEY, JSON.stringify(data))
  } catch {
    //
  }
}

const readMemberPlansExpanded = (treeKey) => {
  const normalizedTreeKey = String(treeKey || '').trim()
  if (!normalizedTreeKey) return false
  const bucket = readMemberExpandBucket()
  return Object.prototype.hasOwnProperty.call(bucket, normalizedTreeKey)
    ? !!bucket[normalizedTreeKey]
    : false
}

const persistMemberPlansExpanded = (treeKey, expanded) => {
  const normalizedTreeKey = String(treeKey || '').trim()
  if (!normalizedTreeKey) return
  const bucket = readMemberExpandBucket()
  bucket[normalizedTreeKey] = !!expanded
  writeMemberExpandBucket(bucket)
}

const persistPlanCardExpanded = (planId, expanded) => {
  const normalizedPlanId = String(planId || '').trim()
  if (!normalizedPlanId) return
  try {
    const raw = localStorage.getItem(PLAN_CARD_EXPAND_BUCKET_KEY)
    const bucket = raw ? JSON.parse(raw) : {}
    const safeBucket = bucket && typeof bucket === 'object' ? bucket : {}
    safeBucket[`plan_card_expand:${normalizedPlanId}`] = !!expanded
    localStorage.setItem(PLAN_CARD_EXPAND_BUCKET_KEY, JSON.stringify(safeBucket))
  } catch {
    //
  }
}

const isExpanded = ref(readTreeExpanded(props.tree?.treeKey))
const areMemberPlansExpanded = ref(readMemberPlansExpanded(props.tree?.treeKey))
const selectedPlanId = ref('')
const selectedPlanSource = ref('')
const selectedRelayRole = ref('')
const lastUniqueOpenedPlanId = ref('')
const relayConfigureRequest = ref(null)
const isStartTreePending = ref(false)
const showAliasInput = ref(false)
const aliasInputValue = ref('')
const aliasInputRef = ref(null)
const hoveredRenderedPlanId = ref('')

const treeStatus = computed(() => props.tree?.treeStatus || { text: '--', class: 'waiting' })
const treeMemberTileColumns = computed(() => normalizeTradingCardTileColumns(props.tileColumns))
const isTreeMemberTileView = computed(() => props.cardLayoutMode === TRADING_CARD_VIEW_MODE_TILE)
const isTreeMemberFiveTileColumns = computed(() => treeMemberTileColumns.value === 5)
const treeMemberThumbnailTypography = computed(() =>
  getTradingCardThumbnailTypography(treeMemberTileColumns.value),
)
const treeMemberPlansStyleVars = computed(() => ({
  '--trading-card-tile-columns': treeMemberTileColumns.value,
  '--trading-card-thumbnail-info-font-size': treeMemberThumbnailTypography.value.fontSize,
  '--trading-card-thumbnail-subtext-font-size':
    treeMemberThumbnailTypography.value.subtextFontSize,
  '--trading-card-thumbnail-info-padding': treeMemberThumbnailTypography.value.padding,
  '--trading-card-thumbnail-row-gap': treeMemberThumbnailTypography.value.rowGap,
  '--trading-card-thumbnail-info-line-height': treeMemberThumbnailTypography.value.lineHeight,
  '--trading-card-thumbnail-icon-size': treeMemberThumbnailTypography.value.iconSize,
}))
const stackedLayerCount = computed(() => {
  const totalCount = Math.max(0, props.tree?.memberPlanIds?.length || 0)
  if (areMemberPlansExpanded.value) return 0
  return Math.max(0, totalCount - (selectedPlanId.value ? 1 : 0))
})
const treeCardStyle = computed(() => ({
  '--plan-tree-stack-depth': `${stackedLayerCount.value * 6}px`,
}))
const selectedPlan = computed(() => {
  const currentPlanId = String(selectedPlanId.value || '').trim()
  if (!currentPlanId) return null
  return (props.tree?.memberPlans || []).find((plan) => plan?.plan_id === currentPlanId) || null
})
const renderedPlans = computed(() => {
  if (areMemberPlansExpanded.value) return props.tree?.memberPlans || []
  return selectedPlan.value ? [selectedPlan.value] : []
})
const shouldShowRecallButton = computed(() =>
  !areMemberPlansExpanded.value &&
  ['node', 'relay-task'].includes(selectedPlanSource.value),
)
const expandButtonText = computed(() =>
  areMemberPlansExpanded.value
    ? tGlobal('plan.plan_card_tree.button.collapse_plans')
    : tGlobal('plan.plan_card_tree.button.expand_plans'),
)
const headerTitle = computed(() => props.treeAlias || '')
const treeRootPlan = computed(() => props.tree?.rootPlan || null)
const treeStartPlanIds = computed(() => {
  if (props.tree?.rootPlan?.type === 'plan_both_handoff') return []
  const draftPlans = (props.tree?.memberPlans || []).filter((plan) => plan?.status === 'DRAFT')
  return [...draftPlans]
    .sort((left, right) => {
      const leftLevel = Number.parseInt(left?.params?.level || 1, 10)
      const rightLevel = Number.parseInt(right?.params?.level || 1, 10)
      return (Number.isFinite(rightLevel) ? rightLevel : 1) - (Number.isFinite(leftLevel) ? leftLevel : 1)
    })
    .map((plan) => String(plan?.plan_id || '').trim())
    .filter(Boolean)
})
const treeDraftCount = computed(() =>
  (props.tree?.memberPlans || []).filter((plan) => plan?.status === 'DRAFT').length,
)
const { isPlanCancelling } = useCancellingStatus()
const canStartTree = computed(() => (
  ['plan_both_handoff', 'plan_both_gc'].includes(props.tree?.rootPlan?.type)
  && (props.globalTasks?.[props.tree?.rootPlan?.plan_id]?.status || props.tree?.rootPlan?.status) === 'DRAFT'
  && !isPlanCancelling(props.tree?.rootPlan?.plan_id)
  && !props.tree?.rootPlan?._plan_terminalizing
  && !props.globalTasks?.[props.tree?.rootPlan?.plan_id]?._plan_terminalizing
  && treeDraftCount.value > 0
))
const {
  handleStartHandoffTree: handleStartHandoffRootTree,
  isHandoffTreeStarting,
} = useHandoffTreeStart({
  rootPlan: treeRootPlan,
  availableAccounts: computed(() => props.availableAccounts),
})
const isStartTreeButtonDisabled = computed(() =>
  canStartTree.value && (isStartTreePending.value || isHandoffTreeStarting.value),
)
const treeHighlightedPlanId = computed(() => (
  String(hoveredRenderedPlanId.value || '').trim() || String(props.highlightedPlanId || '').trim()
))
const treeHighlightTone = computed(() => (
  String(hoveredRenderedPlanId.value || '').trim() ? 'cyan' : String(props.highlightTone || '').trim()
))
const treeHighlightedRelayRoles = computed(() => (
  String(hoveredRenderedPlanId.value || '').trim()
    ? []
    : (Array.isArray(props.highlightedRelayRoles) ? props.highlightedRelayRoles : [])
))
const treeHighlightedTaskId = computed(() => String(props.highlightedTaskId || '').trim())
const treeHighlightedTaskTone = computed(() => String(props.highlightedTaskTone || '').trim())

watch(
  () => props.tree?.treeKey,
  (treeKey) => {
    isExpanded.value = readTreeExpanded(treeKey)
    areMemberPlansExpanded.value = readMemberPlansExpanded(treeKey)
    selectedPlanId.value = ''
    selectedPlanSource.value = ''
    selectedRelayRole.value = ''
    lastUniqueOpenedPlanId.value = ''
    relayConfigureRequest.value = null
    isStartTreePending.value = false
    hoveredRenderedPlanId.value = ''
  },
)

watch(canStartTree, (nextCanStartTree) => {
  if (!nextCanStartTree) isStartTreePending.value = false
})

const getSelectedPlanComponent = (plan) => {
  if (plan?.type === 'plan_both_handoff') return PlanCardHandoff
  if (plan?.type === 'plan_both_gc') return PlanCardGC
  return null
}

const clearGraphHighlight = () => {
  clearControlProcessTargetHighlight()
  dispatchPlanCardHighlight('')
  dispatchTaskCardHighlight('')
}

const handleNodeEnter = (target) => {
  clearGraphHighlight()
  const targetId = String(target?.id || '').trim()
  if (!targetId) return
  if (String(target?.scope || '').trim().toUpperCase() === 'PLAN') {
    dispatchPlanCardHighlight(targetId, 'cyan')
    return
  }
  dispatchTaskCardHighlight(targetId, 'cyan')
}

const handleNodeLeave = () => {
  clearGraphHighlight()
}

const handleTogglePlan = (planId) => {
  const normalizedPlanId = String(planId || '').trim()
  const shouldCloseSelected = selectedPlanId.value === normalizedPlanId && !areMemberPlansExpanded.value
  if (areMemberPlansExpanded.value) {
    areMemberPlansExpanded.value = false
    persistMemberPlansExpanded(props.tree?.treeKey, false)
  }
  selectedPlanId.value = shouldCloseSelected ? '' : normalizedPlanId
  selectedPlanSource.value = shouldCloseSelected ? '' : 'node'
  selectedRelayRole.value = ''
  lastUniqueOpenedPlanId.value = selectedPlanId.value
  relayConfigureRequest.value = null
  hoveredRenderedPlanId.value = ''
  clearGraphHighlight()
  if (selectedPlanId.value) dispatchPlanCardHighlight(selectedPlanId.value, 'cyan')
}

const handleConfigureRelay = ({ planId, role } = {}) => {
  const normalizedPlanId = String(planId || '').trim()
  const normalizedRole = String(role || '').trim()
  if (!normalizedPlanId || !normalizedRole) return
  if (areMemberPlansExpanded.value) {
    areMemberPlansExpanded.value = false
    persistMemberPlansExpanded(props.tree?.treeKey, false)
  }
  selectedPlanId.value = normalizedPlanId
  selectedPlanSource.value = 'relay-config'
  selectedRelayRole.value = normalizedRole
  lastUniqueOpenedPlanId.value = normalizedPlanId
  relayConfigureRequest.value = null
  hoveredRenderedPlanId.value = ''
  clearGraphHighlight()
  dispatchPlanCardHighlight(normalizedPlanId, 'cyan')
  void nextTick(() => {
    relayConfigureRequest.value = {
      planId: normalizedPlanId,
      role: normalizedRole,
      mode: 'configure',
      nonce: Date.now(),
    }
  })
}

const handleToggleRelayTask = ({ planId, role, taskId } = {}) => {
  const normalizedPlanId = String(planId || '').trim()
  const normalizedRole = String(role || '').trim()
  const normalizedTaskId = String(taskId || '').trim()
  if (!normalizedPlanId || !normalizedRole || !normalizedTaskId) return

  const shouldCloseSelected =
    !areMemberPlansExpanded.value &&
    selectedPlanId.value === normalizedPlanId &&
    selectedPlanSource.value === 'relay-task' &&
    selectedRelayRole.value === normalizedRole

  if (shouldCloseSelected) {
    selectedPlanId.value = ''
    selectedPlanSource.value = ''
    selectedRelayRole.value = ''
    relayConfigureRequest.value = null
    clearGraphHighlight()
    return
  }

  if (areMemberPlansExpanded.value) {
    areMemberPlansExpanded.value = false
    persistMemberPlansExpanded(props.tree?.treeKey, false)
  }

  persistPlanCardExpanded(normalizedPlanId, true)
  selectedPlanId.value = normalizedPlanId
  selectedPlanSource.value = 'relay-task'
  selectedRelayRole.value = normalizedRole
  lastUniqueOpenedPlanId.value = normalizedPlanId
  relayConfigureRequest.value = null
  hoveredRenderedPlanId.value = ''
  clearGraphHighlight()
  dispatchPlanCardHighlight(normalizedPlanId, 'cyan')
  void nextTick(() => {
    relayConfigureRequest.value = {
      planId: normalizedPlanId,
      role: normalizedRole,
      taskId: normalizedTaskId,
      mode: 'expand-task',
      nonce: Date.now(),
    }
  })
}

const handleToggleTreeBody = () => {
  isExpanded.value = !isExpanded.value
  persistTreeExpanded(props.tree?.treeKey, isExpanded.value)
  clearGraphHighlight()
}

const handleToggleMemberPlans = () => {
  areMemberPlansExpanded.value = !areMemberPlansExpanded.value
  if (areMemberPlansExpanded.value) {
    selectedPlanId.value = ''
    selectedPlanSource.value = ''
    selectedRelayRole.value = ''
    relayConfigureRequest.value = null
  }
  hoveredRenderedPlanId.value = ''
  persistMemberPlansExpanded(props.tree?.treeKey, areMemberPlansExpanded.value)
}

const handleRecallTreeMember = (planId) => {
  handleTogglePlan(planId)
}

const handlePinClick = (event) => {
  event?.stopPropagation?.()
  emit('toggle-pin', props.tree?.treeKey)
}

const handleStartTree = (event) => {
  event?.stopPropagation?.()
  if (!canStartTree.value || isStartTreePending.value || isHandoffTreeStarting.value) {
    alert(tGlobal('plan.plan_card_tree.dialog.started_no_action_required'))
    return
  }
  isStartTreePending.value = true
  if (props.tree?.rootPlan?.type === 'plan_both_handoff') {
    void handleStartHandoffRootTree().finally(() => {
      isStartTreePending.value = false
    })
    return
  }
  emit('start-tree', treeStartPlanIds.value)
}

const isRenderedPlanCyanHighlighted = (planId) => {
  const normalizedPlanId = String(planId || '').trim()
  if (!normalizedPlanId) return false
  if (!areMemberPlansExpanded.value) return normalizedPlanId === selectedPlanId.value
  return (
    normalizedPlanId === String(props.highlightedPlanId || '').trim()
    && String(props.highlightTone || '').trim().toLowerCase() === 'cyan'
  )
}

const handleUpdateTreeAlias = (payload) => {
  emit('update-alias', { ...payload, planId: props.tree?.treeKey })
}

const handleRenderedPlanEnter = (plan) => {
  if (!areMemberPlansExpanded.value) return
  hoveredRenderedPlanId.value = String(plan?.plan_id || '').trim()
}

const handleRenderedPlanLeave = () => {
  hoveredRenderedPlanId.value = ''
}

const handleAliasClick = (event) => {
  event?.stopPropagation?.()
  aliasInputValue.value = props.treeAlias || ''
  showAliasInput.value = true
  void nextTick(() => aliasInputRef.value?.focus?.())
}

const saveAlias = () => {
  handleUpdateTreeAlias({ alias: aliasInputValue.value })
  showAliasInput.value = false
}

const closeAliasInput = () => {
  showAliasInput.value = false
  aliasInputValue.value = props.treeAlias || ''
}

const getPlanAlias = (plan) => props.allAliases?.[String(plan?.plan_id || '').trim()] || ''
const buildTreeMemberThumbnailRows = (plan) =>
  buildPlanThumbnailRows(plan, {
    globalTasks: props.globalTasks,
    isFiveTileColumns: isTreeMemberFiveTileColumns.value,
    planAlias: getPlanAlias(plan),
  })
</script>

<template>
  <div class="plan-tree-card-shell">
    <div
      class="plan-tree-card-entry"
      :class="{ 'has-tree-stack': stackedLayerCount > 0 }"
      :style="treeCardStyle"
    >
    <div class="plan-tree-card" :class="{ collapsed: !isExpanded, 'has-alias-popup': showAliasInput }">
      <div class="plan-tree-header" @click="handleToggleTreeBody">
        <div class="ph-left">
          <div class="plan-type-group">
            <div class="strat-tag-box">
              <span class="plan-title">TREE</span>
            </div>
          </div>

          <div class="plan-tree-status-inline" :class="{ 'has-alias-popup': showAliasInput }">
            <span class="tag status" :class="treeStatus.class">{{ treeStatus.text }}</span>
            <div
              v-if="!isPinned"
              class="tool-icon-btn pin-btn"
              :class="{ active: isPinned }"
              :title="$t('plan.base_plan_card.text.pin_to_top')"
              @click="handlePinClick"
            >
                <svg
                  xmlns="http://www.w3.org/2000/svg"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.8"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                >
                  <g transform="rotate(45 12 12)">
                    <path d="M16 3H8v2h1v6l-2 2v2h10v-2l-2-2V5h1V3z" />
                    <line x1="12" y1="15" x2="12" y2="22" />
                  </g>
                </svg>
              </div>

              <div class="tool-emoji-wrapper">
                <div
                  class="tool-icon-btn alias-btn"
                  :title="$t('plan.base_plan_card.tooltip.set_alias')"
                  @click="handleAliasClick"
                >
                  <svg
                    xmlns="http://www.w3.org/2000/svg"
                    viewBox="0 0 29 29"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="1.8"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  >
                    <path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"></path>
                    <line x1="7" y1="7" x2="7.01" y2="7"></line>
                  </svg>
                </div>

                <div
                  v-if="showAliasInput"
                  class="alias-popup"
                  @click.stop
                  @keydown.esc.stop="closeAliasInput"
                >
                  <input
                    ref="aliasInputRef"
                    v-model="aliasInputValue"
                    type="text"
                    :placeholder="$t('plan.base_plan_card.placeholder.enter_alias')"
                    maxlength="32"
                    class="alias-input"
                    @keydown.enter.stop="saveAlias"
                  />
                  <button class="alias-confirm-btn" @click="saveAlias">OK</button>
                </div>
              </div>
          </div>

          <div
            v-if="isPinned"
            class="tool-icon-btn pin-btn pin-btn-persistent active"
            :title="$t('plan.base_plan_card.text.is_pinned')"
            @click="handlePinClick"
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.8"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <g transform="rotate(45 12 12)">
                <path d="M16 3H8v2h1v6l-2 2v2h10v-2l-2-2V5h1V3z" />
                <line x1="12" y1="15" x2="12" y2="22" />
              </g>
            </svg>
          </div>
        </div>

        <div class="ph-right">
          <span v-if="headerTitle" class="alias-text" :title="headerTitle">{{ headerTitle }}</span>
          <button class="trading-toggle-pill-btn" @click.stop="handleToggleMemberPlans">
            {{ expandButtonText }}
          </button>
          <button
            v-if="canStartTree"
            class="plan-tree-start-btn"
            :title="$t('plan.plan_card_tree.tooltip.start_tree')"
            :disabled="isStartTreeButtonDisabled"
            @click.stop="handleStartTree"
          >
            {{ $t('plan.plan_card_tree.button.start_tree') }}
          </button>
        </div>
      </div>

      <div class="plan-body plan-tree-body" v-show="isExpanded">
        <div class="plan-tree-canvas" @mouseleave="handleNodeLeave">
          <PlanCardTreeNode
            v-if="tree.rootNode"
            :node="tree.rootNode"
            :selected-plan-id="selectedPlanId"
            :highlighted-plan-id="treeHighlightedPlanId"
            :highlight-tone="treeHighlightTone"
            :highlighted-relay-roles="treeHighlightedRelayRoles"
            :highlighted-task-id="treeHighlightedTaskId"
            :highlighted-task-tone="treeHighlightedTaskTone"
            :active-context="activeContext"
            is-root
            @node-enter="handleNodeEnter"
            @node-leave="handleNodeLeave"
            @toggle-plan="handleTogglePlan"
            @configure-relay="handleConfigureRelay"
            @toggle-relay-task="handleToggleRelayTask"
          />
          <div v-else class="plan-tree-empty">
            {{ $t('plan.plan_card_tree.text.empty_tree') }}
          </div>
        </div>
      </div>
    </div>

    <div v-if="stackedLayerCount > 0" class="plan-tree-stash-stack" @click="handleToggleMemberPlans">
      <div
        v-for="layerIndex in stackedLayerCount"
        :key="`tree-layer-${layerIndex}`"
        class="plan-tree-stash-shadow"
        :style="{
          '--plan-tree-layer-offset': `${layerIndex * 6 - 12}px`,
          '--plan-tree-layer-z-index': `${stackedLayerCount - layerIndex}`,
          '--plan-tree-layer-shadow-opacity': layerIndex >= stackedLayerCount ? '0.18' : '0.08',
        }"
      ></div>
    </div>
    </div>

    <div
      v-if="renderedPlans.length > 0"
      class="plan-tree-expanded-plans"
      :class="{ 'is-tile-view': isTreeMemberTileView, 'is-tile-columns-5': isTreeMemberFiveTileColumns }"
      :style="treeMemberPlansStyleVars"
    >
      <component
        v-for="plan in renderedPlans"
        :key="`tree-expanded-plan-${plan.plan_id}`"
        :is="getSelectedPlanComponent(plan)"
        class="plan-tree-expanded-plan"
        :class="{
          'linked-highlight-cyan': isRenderedPlanCyanHighlighted(plan.plan_id),
          'is-unique-drawn-out': !areMemberPlansExpanded && plan.plan_id === lastUniqueOpenedPlanId,
          'is-tree-member-expanded': areMemberPlansExpanded,
        }"
        :plan="plan"
        :activeContext="activeContext"
        :tree-relay-configure-request="relayConfigureRequest"
        :globalTasks="globalTasks"
        :isPinned="false"
        :planAlias="getPlanAlias(plan)"
        :all-aliases="allAliases"
        :available-accounts="availableAccounts"
        :card-layout-mode="cardLayoutMode"
        :thumbnail-rows="buildTreeMemberThumbnailRows(plan)"
        :is-five-tile-columns="isTreeMemberFiveTileColumns"
        :is-tree-member-card="true"
        :hide-tree-start-button="true"
        :show-tree-recall-button="shouldShowRecallButton"
        @mouseenter="handleRenderedPlanEnter(plan)"
        @mouseleave="handleRenderedPlanLeave"
        @slot-action="emit('slot-action', $event)"
        @open-settings="emit('open-settings', $event)"
        @cancel-plan="emit('cancel-plan', $event)"
        @cancel-task="emit('cancel-task', $event)"
        @start-plan="emit('start-plan', $event)"
        @delete-plan="emit('delete-plan', $event)"
        @toggle-pin="emit('toggle-pin', $event)"
        @update-alias="emit('update-alias', $event)"
        @start-tree="emit('start-tree', $event)"
        @recall-tree-member="handleRecallTreeMember"
      />
    </div>
  </div>
</template>

<style scoped>
@import '@/components/plans/base/plancard.css';

.plan-tree-card-entry {
  position: relative;
  isolation: isolate;
  margin-bottom: var(--plan-card-gap, 8px);
}

.plan-tree-card-entry.has-tree-stack {
  padding-bottom: var(--plan-tree-stack-depth, 0px);
}

.plan-tree-card {
  border: 1px solid var(--plan-border-color, var(--border-color));
  border-radius: 8px;
  background-color: var(--bg-header);
  overflow: visible;
  position: relative;
  z-index: 2;
}

.plan-tree-card.has-alias-popup {
  z-index: 80;
}

.plan-tree-card::before {
  content: '';
  position: absolute;
  left: -1px;
  top: -1px;
  bottom: -1px;
  width: 4px;
  background-color: #22d3ee;
  border-radius: 8px 0 0 8px;
  z-index: 1;
}

.plan-tree-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  position: relative;
  padding: 5px 8px 5px 5px;
  cursor: pointer;
  border-bottom: 1px solid var(--plan-border-color, var(--border-color));
  user-select: none;
  border-top-left-radius: 8px;
  border-top-right-radius: 8px;
  gap: 12px;
}

.plan-tree-card.collapsed .plan-tree-header {
  border-bottom: none;
  border-bottom-left-radius: 8px;
  border-bottom-right-radius: 8px;
}

.plan-tree-header .ph-left,
.plan-tree-header .ph-right {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.plan-tree-header .ph-right {
  margin-left: auto;
}

.plan-tree-header .ph-right {
  gap: 8px;
}

.plan-tree-header .plan-title {
  font-size: 10px;
  line-height: 1;
  color: var(--text-primary);
  white-space: nowrap;
  font-weight: 700;
  letter-spacing: 0.5px;
}

.plan-tree-header .plan-type-group {
  display: flex;
  align-items: center;
  gap: 4.5px;
  flex: 0 0 auto;
  min-width: 0;
}

.plan-tree-header .strat-tag-box {
  background-color: var(--bg-segment);
  border: 1px solid var(--plan-border-color, var(--border-color));
  border-radius: 3px;
  padding: 2px 6px;
  box-sizing: border-box;
  display: flex;
  align-items: center;
  height: 20px;
}

.plan-tree-header .tag {
  font-size: 10px;
  padding: 2px 6px;
  border-radius: 3px;
  font-weight: 700;
  text-transform: uppercase;
  opacity: 0.9;
}

.plan-tree-header .tag.status {
  display: inline-flex;
  align-items: center;
  box-sizing: border-box;
  height: 18px;
  line-height: 1;
}

.plan-tree-header .status.running {
  background: var(--accent-green);
  color: #fff;
}

.plan-tree-header .status.completed {
  background: #3b82f6;
  color: #fff;
}

.plan-tree-header .status.failed {
  background: var(--accent-red);
  color: #fff;
}

.plan-tree-header .status.partial {
  background: #8b5cf6;
  color: #fff;
}

.plan-tree-header .status.cancelled {
  background: #f97316;
  color: #fff;
  border: none;
}

.plan-tree-header .status.waiting {
  background: #4b5563;
  color: #fff;
}

.plan-tree-header .tool-emoji-wrapper {
  position: relative;
  display: flex;
  align-items: center;
}

.plan-tree-header .plan-tree-status-inline {
  display: flex;
  align-items: center;
  position: relative;
  margin-left: -4px;
  gap: 9px;
  height: 20px;
  --plan-tree-pin-btn-offset-y: 0px;
  --plan-tree-alias-btn-offset-y: 1px;
}

.plan-tree-header .tool-icon-btn {
  width: 13px;
  height: 13px;
  margin-left: 2px;
  margin-top: 0;
  cursor: pointer;
  color: var(--text-tertiary);
  transition: all 0.2s ease;
  display: flex;
  align-items: center;
  justify-content: center;
  user-select: none;
  align-self: center;
}

.plan-tree-header .plan-tree-status-inline > .pin-btn {
  transform: translateY(var(--plan-tree-pin-btn-offset-y, 0px));
}

.plan-tree-header .plan-tree-status-inline .alias-btn {
  transform: translateY(var(--plan-tree-alias-btn-offset-y, 1px));
}

.plan-tree-header .tool-icon-btn svg {
  width: 100%;
  height: 100%;
  display: block;
}

.plan-tree-header .tool-icon-btn:hover {
  color: var(--text-primary);
  transform: scale(1.1);
}

.plan-tree-header .tool-icon-btn.pin-btn.active {
  color: var(--text-primary);
  filter: drop-shadow(0 0 2px rgba(255, 255, 255, 0.4));
}

.plan-tree-header .alias-popup {
  position: absolute;
  top: 130%;
  left: 50%;
  transform: translateX(-50%);
  background-color: #2b3139;
  border: 1px solid var(--border-color);
  padding: 4px;
  border-radius: 4px;
  display: flex;
  align-items: center;
  gap: 4px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
  z-index: 2600;
  min-width: 190px;
}

.plan-tree-header .alias-popup::after {
  content: '';
  position: absolute;
  bottom: 100%;
  left: 50%;
  margin-left: -5px;
  border-width: 5px;
  border-style: solid;
  border-color: transparent transparent #2b3139 transparent;
}

.plan-tree-header .alias-input {
  background-color: #1e2329;
  border: 1px solid #474d57;
  color: var(--text-primary);
  font-size: 12px;
  padding: 2px 6px;
  border-radius: 2px;
  outline: none;
  width: 150px;
}

.plan-tree-header .alias-text {
  font-weight: 600;
  color: var(--text-primary);
  font-size: 11px;
  letter-spacing: 0.5px;
  background: rgba(255, 255, 255, 0.05);
  padding: 1px 6px;
  border-radius: 4px;
  display: inline-flex;
  align-items: center;
  height: 20px;
  max-width: 220px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.plan-tree-start-btn {
  border: 1px solid var(--accent-green);
  color: var(--accent-green);
  background: none;
  border-radius: 4px;
  font-size: 11px;
  cursor: pointer;
  padding: 2px 8px;
  transition: all 0.2s;
  margin-right: 0;
  display: inline-flex;
  align-items: center;
}

.plan-tree-start-btn:hover:not(:disabled) {
  background: var(--accent-green);
  color: #fff;
}

.plan-tree-start-btn:disabled {
  border-color: rgba(148, 163, 184, 0.42);
  color: rgba(148, 163, 184, 0.72);
  background: rgba(148, 163, 184, 0.08);
  cursor: not-allowed;
}

.plan-tree-body {
  position: relative;
  padding: 14px 14px 18px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
  border-bottom-left-radius: 8px;
  border-bottom-right-radius: 8px;
  background: linear-gradient(to right, transparent 0 4px, var(--bg-body) 4px 100%);
  z-index: 2;
}

.plan-tree-body::before {
  content: '';
  position: absolute;
  left: 0.5px;
  top: 0;
  bottom: 0;
  width: 88px;
  border-radius: 3px 11px 11px 11px;
  background: var(--bg-body);
  pointer-events: none;
  z-index: 0;
}

.plan-tree-canvas {
  display: block;
  overflow-x: auto;
  overflow-y: hidden;
  padding: 8px 8px 14px;
  position: relative;
  z-index: 1;
  scrollbar-width: thin;
  scrollbar-color: rgba(148, 163, 184, 0.48) transparent;
}

.plan-tree-canvas::-webkit-scrollbar {
  height: 6px;
  width: 6px;
}

.plan-tree-canvas::-webkit-scrollbar-track {
  background: transparent;
}

.plan-tree-canvas::-webkit-scrollbar-thumb {
  background-color: rgba(148, 163, 184, 0.42);
  border-radius: 999px;
  border: 1px solid transparent;
  background-clip: content-box;
}

.plan-tree-canvas::-webkit-scrollbar-thumb:hover {
  background-color: rgba(203, 213, 225, 0.64);
}

.plan-tree-empty {
  color: var(--text-secondary);
  font-size: 12px;
  padding: 20px;
}

.plan-tree-stash-stack {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: var(--plan-tree-stack-depth, 0px);
  pointer-events: auto;
  cursor: pointer;
  z-index: 0;
}

.plan-tree-stash-shadow {
  position: absolute;
  left: 0;
  right: 0;
  height: 14px;
  background: var(--bg-card);
  border: 1px solid var(--border-color);
  border-left-width: 3px;
  border-left-color: #22d3ee;
  border-top: none;
  border-radius: 0 0 8px 8px;
  overflow: hidden;
  top: 0;
  transform: translateY(var(--plan-tree-layer-offset, 0px));
  z-index: var(--plan-tree-layer-z-index, 0);
}

.plan-tree-stash-shadow::after {
  content: '';
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 6px;
  background: linear-gradient(
    to bottom,
    rgba(0, 0, 0, 0) 0%,
    rgba(0, 0, 0, var(--plan-tree-layer-shadow-opacity, 0.06)) 100%
  );
  pointer-events: none;
}

.plan-tree-expanded-plan {
  margin-top: 0;
}

.plan-tree-expanded-plans {
  display: flex;
  flex-direction: column;
  gap: var(--plan-card-gap, 8px);
}

.plan-tree-expanded-plans > .plan-tree-expanded-plan {
  min-width: 0;
  margin-bottom: 0;
}

.plan-tree-expanded-plans :deep(.plan-card) {
  min-width: 0;
  margin-bottom: 0;
}

.plan-tree-expanded-plans.is-tile-view {
  --plan-card-tile-grid-row-gap: 16px;
  --plan-card-tile-grid-column-gap: 16px;
  display: grid;
  grid-template-columns: repeat(var(--trading-card-tile-columns, 3), minmax(0, 1fr));
  row-gap: var(--plan-card-tile-grid-row-gap);
  column-gap: var(--plan-card-tile-grid-column-gap);
  align-items: start;
}

.plan-tree-expanded-plans.is-tile-view > .plan-tree-expanded-plan.is-expanded {
  grid-column: 1 / -1;
}

.plan-tree-expanded-plans.is-tile-view > .plan-tree-expanded-plan.is-expanded:not(:first-child) {
  margin-top: calc(var(--plan-card-gap, 16px) - var(--plan-card-tile-grid-row-gap));
}

.plan-tree-expanded-plans.is-tile-view > .plan-tree-expanded-plan.is-expanded:not(:last-child) {
  margin-bottom: calc(var(--plan-card-gap, 16px) - var(--plan-card-tile-grid-row-gap));
}

.plan-tree-expanded-plans.is-tile-view
  > .plan-tree-expanded-plan.is-expanded
  + .plan-tree-expanded-plan.is-expanded {
  margin-top: 0;
}

.plan-tree-expanded-plans.is-tile-view :deep(.plan-card.is-expanded) {
  grid-column: 1 / -1;
}

.plan-tree-expanded-plans.is-tile-view.is-tile-columns-5 :deep(.plan-card.is-thumbnail .plan-header-exchange-logo) {
  display: none;
}

.plan-tree-expanded-plans.is-tile-view.is-tile-columns-5 :deep(.plan-card.is-thumbnail .ph-left) {
  flex: 1 1 auto;
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: 4px;
  width: 100%;
  min-width: 0;
  max-width: 100%;
  overflow: visible;
}

.plan-tree-expanded-plans.is-tile-view.is-tile-columns-5 :deep(.plan-card.is-thumbnail .plan-type-group) {
  justify-self: start;
  min-width: 0;
}

.plan-tree-expanded-plans.is-tile-view.is-tile-columns-5 :deep(.plan-card.is-thumbnail .plan-type-group + .tag.status) {
  justify-self: stretch;
  min-width: 0;
  width: 100%;
  max-width: 100%;
  margin-left: 0;
  overflow: hidden;
  text-overflow: clip;
  white-space: nowrap;
}

.plan-tree-expanded-plans.is-tile-view.is-tile-columns-5 :deep(.plan-card.is-thumbnail .info-icon-wrapper) {
  justify-self: end;
  margin-left: 0;
}

.plan-tree-expanded-plan.is-unique-drawn-out {
  transform-origin: top center;
  animation: plan-tree-card-draw-out 260ms cubic-bezier(0.2, 0.78, 0.28, 1);
}

.plan-tree-expanded-plan.is-tree-member-expanded {
  margin-top: 0;
}

@keyframes plan-tree-card-draw-out {
  0% {
    opacity: 0;
    transform: translateY(calc(-1 * var(--plan-tree-stack-depth, 0px) - 18px)) scaleY(0.92);
    filter: brightness(0.85);
  }
  62% {
    opacity: 1;
    transform: translateY(4px) scaleY(1.01);
  }
  100% {
    opacity: 1;
    transform: translateY(0) scaleY(1);
    filter: brightness(1);
  }
}
</style>
