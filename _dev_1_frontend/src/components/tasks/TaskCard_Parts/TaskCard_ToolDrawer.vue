<script setup>
import HotkeyTaskIcon from '@/components/hotkeys/HotkeyTaskIcon.vue'
import InstantOrderIcon from '@/components/shared/InstantOrderIcon.vue'
import EntityLogButton from '@/components/debug/entityLogs/EntityLogButton.vue'
import { resolveStrategyTypeDisplayLabel } from '@/composables/user/useTradingPanelTabCustomNames'
import InstantOrderTooltip from '@/components/shared/InstantOrderTooltip.vue'
import { computed, nextTick, onUnmounted, ref, useSlots, watch } from 'vue'
import { tGlobal } from '@/i18n'
import { isLadderTask, LADDER_FEED_REASON } from '@/components/strategies/ladder/ladderConfig'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import FeedModeTooltipContent from '@/components/shared/FeedModeTooltipContent.vue'
import { requiresHyperliquidLastFeed } from '@/components/strategies/hyperliquid/lastPriceFeed'
import api from '@/services/api/client'
import {
  FEED_MODE_THRIFTY,
  FEED_MODE_PRECISION,
  FEED_MODE_SAVER,
  FEED_MODE_NONE,
  getDefaultTaskFeedModeForPayload,
  getTaskNoFeedReasonKey,
  getTaskSaverFeedReasonKey,
  normalizeFeedMode,
  resolveFeedModeFromParams,
} from '@/utils/feedMode'

const props = defineProps({
  task: { type: Object, required: true },
  taskAlias: { type: String, default: '' },
  isSubSlot: { type: Boolean, default: false },
  isPinned: { type: Boolean, default: false },
  statusClass: { type: String, default: '' },
  statusText: { type: String, default: '' },
  showAliasInput: { type: Boolean, default: false },
  aliasInputValue: { type: String, default: '' },
  showAliasInFallback: { type: Boolean, default: true },
  drawerExtraActionCount: { type: Number, default: 0 },
})

const emit = defineEmits([
  'toggle-pin',
  'open-alias',
  'close-alias',
  'save-alias',
  'update:aliasInputValue',
])

const slots = useSlots()
const resolveLogDetails = () => ({
  alias: props.taskAlias,
  typeLabel: resolveStrategyTypeDisplayLabel(props.task.strategy_name),
})

const TASK_TERMINAL_STATUSES = new Set(['COMPLETED', 'FAILED', 'CANCELLED', 'PARTIAL'])
const STATUS_ACTION_CLOSE_DELAY = 140

const aliasInputRef = ref(null)
const statusActionGroupRef = ref(null)
let statusActionCloseTimer = null

const canShowFeedModeControl = computed(() => !props.isSubSlot && !props.task?.parent_id)
const shouldUseStatusActionDrawer = computed(() => canShowFeedModeControl.value || props.isSubSlot)
const shouldShowPinControls = computed(() => !props.isSubSlot)
const hasDrawerExtraActions = computed(
  () => props.drawerExtraActionCount > 0 && !!slots['drawer-extra-actions'],
)
const statusActionGroupStyle = computed(() => ({
  '--status-drawer-extra-width': `${Math.max(0, props.drawerExtraActionCount) * 17 + 20}px`,
}))
const pinButtonTitle = computed(() =>
  props.isPinned ? tGlobal('ui.task_card.text.is_pinned') : tGlobal('ui.task_card.text.pin_to_top'),
)

const resolveTaskStrategyName = () =>
  String(props.task?.strategy_name || props.task?.params?.strategy_name || '')
    .trim()
    .toLowerCase()

const noFeedReasonKey = computed(() => getTaskNoFeedReasonKey(resolveTaskStrategyName(), props.task?.params))
const saverFeedReasonKey = computed(() => getTaskSaverFeedReasonKey(resolveTaskStrategyName(), props.task?.params))
const isNoFeedTask = computed(() => Boolean(noFeedReasonKey.value))
const isForcedPrecisionHyperliquidLast = computed(() => requiresHyperliquidLastFeed(props.task))

const resolveTaskDefaultFeedMode = () =>
  getDefaultTaskFeedModeForPayload(
    {
      strategy_name: props.task?.strategy_name || props.task?.params?.strategy_name,
      ...props.task?.params,
    },
    props.task?.strategy_name || props.task?.params?.strategy_name,
  )

const resolveTaskFeedMode = () =>
  isLadderTask(resolveTaskStrategyName()) || isForcedPrecisionHyperliquidLast.value ? FEED_MODE_PRECISION : saverFeedReasonKey.value ? FEED_MODE_SAVER : isNoFeedTask.value
    ? FEED_MODE_NONE
    : resolveFeedModeFromParams(props.task?.params, resolveTaskDefaultFeedMode())

const taskFeedMode = ref(resolveTaskFeedMode())
const isTaskFeedModeSaving = ref(false)
const isFeedModeReadonly = computed(() =>
  isLadderTask(resolveTaskStrategyName()) ||
  Boolean(saverFeedReasonKey.value) ||
  isNoFeedTask.value ||
    isForcedPrecisionHyperliquidLast.value ||
    TASK_TERMINAL_STATUSES.has(String(props.task?.status || '').toUpperCase()),
)
const canToggleFeedMode = computed(
  () => canShowFeedModeControl.value && !isFeedModeReadonly.value && !isTaskFeedModeSaving.value,
)

const taskActualFeedSource = computed(() => {
  const code = String(props.task?.fs || '')
    .trim()
    .toUpperCase()
  if (code === 'W') return tGlobal('ui.app.text.feed_data_source_websocket')
  if (code === 'RF') return tGlobal('ui.app.text.feed_data_source_rest_api_fast')
  if (code === 'RS') return tGlobal('ui.app.text.feed_data_source_rest_api_slow')
  if (code === 'R') return tGlobal('ui.app.text.feed_data_source_rest_api_fast')
  return tGlobal('ui.app.text.feed_data_source_unknown')
})

const taskFixedNonPriceDataSourceLine = computed(() => {
  const strategyName = String(props.task?.strategy_name || props.task?.params?.strategy_name || '')
    .trim()
    .toLowerCase()
  const params = props.task?.params || {}

  if (strategyName === 'alert') {
    const alertMode = String(params.alertMode || params.alert_mode || 'SINGLE')
      .trim()
      .toUpperCase()
    if (alertMode === 'FUNDING') {
      return tGlobal('ui.app.text.feed_data_source_funding_fixed_line')
    }
    if (alertMode === 'RSI') {
      return tGlobal('ui.app.text.feed_data_source_rsi_kline_fixed_line')
    }
    if (alertMode === 'VOLUME') {
      return tGlobal('ui.app.text.feed_data_source_volume_kline_fixed_line')
    }
    if (alertMode === 'VOLUME_VOLATILITY_SINGLE') {
      return tGlobal('ui.app.text.feed_data_source_volume_kline_fixed_line')
    }
    return ''
  }

  if (['trail', 'btd'].includes(strategyName)) {
    const rsiMode = String(params.rsiMode || params.rsi_mode || 'NONE')
      .trim()
      .toUpperCase()
    return rsiMode !== 'NONE' ? tGlobal('ui.app.text.feed_data_source_rsi_kline_fixed_line') : ''
  }

  if (strategyName === 'wick') {
    const s1Enabled = params.s1_enable === true || String(params.s1_enable || '').trim().toLowerCase() === 'true'
    const s2Enabled = params.s2_enable === true || String(params.s2_enable || '').trim().toLowerCase() === 'true'
    const s1RsiTf = String(params.s1_rsi_tf || 'NONE')
      .trim()
      .toUpperCase()
    const s2RsiTf = String(params.s2_rsi_tf || 'NONE')
      .trim()
      .toUpperCase()
    const usesRsi = (s1Enabled && s1RsiTf !== 'NONE') || (s2Enabled && s2RsiTf !== 'NONE')
    return usesRsi ? tGlobal('ui.app.text.feed_data_source_rsi_kline_fixed_line') : ''
  }

  return ''
})

const taskFeedModeTitle = computed(() => {
  if (isLadderTask(resolveTaskStrategyName())) return tGlobal(LADDER_FEED_REASON)
  if (saverFeedReasonKey.value) return tGlobal(saverFeedReasonKey.value)
  if (noFeedReasonKey.value) return tGlobal(noFeedReasonKey.value)
  if (taskFeedMode.value === FEED_MODE_NONE) {
    return tGlobal('ui.app.text.signal_task_no_feed_subscription')
  }
  let intentText = tGlobal('ui.app.text.feed_intent_precision')
  if (taskFeedMode.value === FEED_MODE_THRIFTY) {
    intentText = tGlobal('ui.app.text.feed_intent_thrifty')
  } else if (taskFeedMode.value === FEED_MODE_SAVER) {
    intentText = tGlobal('ui.app.text.feed_intent_saver')
  }
  const lines = [
    tGlobal('ui.app.text.feed_data_intent_line', { p0: intentText }) +
      '\n' +
      tGlobal('ui.app.text.feed_data_source_line', { p0: taskActualFeedSource.value }),
  ]
  if (taskFixedNonPriceDataSourceLine.value) {
    lines.push(taskFixedNonPriceDataSourceLine.value)
  }
  return lines.join('\n')
})

watch(
  () => [
    props.task?.task_id,
    props.task?.params?.feedMode,
    props.task?.params?.feed_mode,
    props.task?.params?.marketFeedMode,
    props.task?.params?.market_feed_mode,
    isForcedPrecisionHyperliquidLast.value,
  ],
  () => {
    if (saverFeedReasonKey.value) {
      taskFeedMode.value = FEED_MODE_SAVER
      return
    }
    if (isNoFeedTask.value) {
      taskFeedMode.value = FEED_MODE_NONE
      return
    }
    if (isForcedPrecisionHyperliquidLast.value) {
      taskFeedMode.value = FEED_MODE_PRECISION
      return
    }
    taskFeedMode.value = resolveTaskFeedMode()
  },
  { immediate: true },
)

watch(
  () => props.showAliasInput,
  async (show) => {
    if (!show) return
    await nextTick()
    if (aliasInputRef.value) aliasInputRef.value.focus()
  },
)

const getFeedStrokeColor = (layerIndex) => {
  const activeLayerCount =
    taskFeedMode.value === FEED_MODE_NONE
      ? 0
      : taskFeedMode.value === FEED_MODE_PRECISION
        ? 4
        : 2
  return layerIndex <= activeLayerCount ? 'var(--accent-gold)' : 'rgba(255, 255, 255, 0.95)'
}

const applyTaskFeedModeToParams = (mode) => {
  if (!props.task || typeof props.task !== 'object') return
  const params = props.task.params
  if (!params || typeof params !== 'object') return
  const normalizedMode = isNoFeedTask.value
    ? FEED_MODE_NONE
    : normalizeFeedMode(mode, resolveTaskDefaultFeedMode())
  params.feedMode = normalizedMode
  params.feed_mode = normalizedMode
  params.marketFeedMode = normalizedMode
  params.market_feed_mode = normalizedMode
}

const handleToggleTaskFeedMode = async (e) => {
  e.stopPropagation()
  if (!canToggleFeedMode.value) return
  const taskId = props.task?.task_id
  if (!taskId) return

  isTaskFeedModeSaving.value = true
  const previousMode = taskFeedMode.value
  const nextMode =
    taskFeedMode.value === FEED_MODE_PRECISION ? FEED_MODE_SAVER : FEED_MODE_PRECISION
  taskFeedMode.value = nextMode
  applyTaskFeedModeToParams(nextMode)

  try {
    const res = await api.patch(`/tasks/${taskId}/feed_mode`, { mode: nextMode })
    const resolvedMode = normalizeFeedMode(
      res?.data?.feedMode || res?.data?.feed_mode || nextMode,
      nextMode,
    )
    taskFeedMode.value = resolvedMode
    applyTaskFeedModeToParams(resolvedMode)
  } catch (err) {
    taskFeedMode.value = previousMode
    applyTaskFeedModeToParams(previousMode)
    console.error(tGlobal('ui.app.text.set_feed_intent_failed'), err)
  } finally {
    isTaskFeedModeSaving.value = false
  }
}

const handlePinClick = (e) => {
  e.stopPropagation()
  emit('toggle-pin')
}

const handleAliasClick = (e) => {
  e.stopPropagation()
  clearStatusActionCloseTimer()
  emit('open-alias')
}

const handleAliasInput = (e) => {
  emit('update:aliasInputValue', e.target.value)
}

const handleCloseAlias = () => {
  emit('close-alias')
}

const clearStatusActionCloseTimer = () => {
  if (!statusActionCloseTimer) return
  clearTimeout(statusActionCloseTimer)
  statusActionCloseTimer = null
}

const scheduleStatusActionCleanup = () => {
  clearStatusActionCloseTimer()
  statusActionCloseTimer = setTimeout(() => {
    const groupEl = statusActionGroupRef.value
    if (!groupEl) {
      handleCloseAlias()
      return
    }
    const activeEl = typeof document !== 'undefined' ? document.activeElement : null
    const isHovered = groupEl.matches(':hover')
    const isFocusedInside = !!activeEl && groupEl.contains(activeEl)
    if (!isHovered && !isFocusedInside) {
      handleCloseAlias()
    }
  }, STATUS_ACTION_CLOSE_DELAY)
}

const handleStatusActionGroupEnter = () => {
  clearStatusActionCloseTimer()
}

const handleStatusActionGroupLeave = () => {
  scheduleStatusActionCleanup()
}

const handleStatusActionGroupFocusOut = (e) => {
  const currentTarget = e.currentTarget
  const nextTarget = e.relatedTarget
  if (currentTarget && nextTarget && currentTarget.contains(nextTarget)) return
  scheduleStatusActionCleanup()
}

onUnmounted(() => {
  clearStatusActionCloseTimer()
})
</script>

<template>
  <div
    v-if="shouldUseStatusActionDrawer"
    ref="statusActionGroupRef"
    class="status-action-group"
    :class="{ 'alias-only': isSubSlot, 'has-persistent-pin': shouldShowPinControls && isPinned }"
    :style="statusActionGroupStyle"
    @mouseenter="handleStatusActionGroupEnter"
    @mouseleave="handleStatusActionGroupLeave"
    @focusin="handleStatusActionGroupEnter"
    @focusout="handleStatusActionGroupFocusOut"
  >
    <span class="tag status" :class="statusClass">{{ statusText }}</span><HotkeyTaskIcon v-if="task.params?.hotkey_id" /><InstantOrderTooltip v-if="task.params?.instant === true" task><InstantOrderIcon /></InstantOrderTooltip>
    <div
      v-if="shouldShowPinControls && isPinned"
      class="tool-icon-btn pin-btn pin-btn-persistent"
      :class="{ active: isPinned }"
      :title="pinButtonTitle"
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
    <div class="status-action-drawer">
      <div
        v-if="shouldShowPinControls && !isPinned"
        class="tool-icon-btn pin-btn"
        :class="{ active: isPinned }"
        :title="pinButtonTitle"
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
      <FloatingTooltip
        v-if="canShowFeedModeControl"
        trigger-class="feed-mode-tooltip-trigger"
        placement="top"
        align="center"
        tooltip-class="feed-mode-floating-tooltip"
      >
        <button
          class="tool-icon-btn feed-mode-btn"
          :class="{ disabled: !canToggleFeedMode }"
          :aria-disabled="!canToggleFeedMode ? 'true' : 'false'"
          :aria-label="taskFeedModeTitle"
          @click.stop="handleToggleTaskFeedMode"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 24 24"
            fill="none"
            stroke-width="2.3"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
          >
            <path d="M12 18h.01" stroke-width="3" :stroke="getFeedStrokeColor(1)"></path>
            <path d="M9 15a4 4 0 0 1 6 0" :stroke="getFeedStrokeColor(2)"></path>
            <path d="M6 12a8.5 8.5 0 0 1 12 0" :stroke="getFeedStrokeColor(3)"></path>
            <path d="M3 9a13 13 0 0 1 18 0" :stroke="getFeedStrokeColor(4)"></path>
          </svg>
        </button>
        <template #content>
          <FeedModeTooltipContent :text="taskFeedModeTitle" :ws-last-locked="isForcedPrecisionHyperliquidLast" />
        </template>
      </FloatingTooltip>
      <div class="tool-emoji-wrapper">
        <div class="tool-icon-btn alias-btn" :title="$t('ui.task_card.tooltip.set_alias')" @click="handleAliasClick">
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
          @keydown.esc.stop="handleCloseAlias"
        >
          <input
            ref="aliasInputRef"
            type="text"
            :value="aliasInputValue"
            :placeholder="$t('ui.task_card.placeholder.enter_alias')"
            maxlength="32"
            class="alias-input"
            @input="handleAliasInput"
            @keydown.enter.stop="$emit('save-alias')"
          />
          <button class="alias-confirm-btn" @click="$emit('save-alias')">OK</button>
        </div>
      </div>
      <div v-if="hasDrawerExtraActions" class="status-action-extra-actions">
        <slot name="drawer-extra-actions" />
      </div>
      <EntityLogButton kind="task" :record-id="task.task_id" :resolve-details="resolveLogDetails" />
    </div>
  </div>
  <template v-else>
    <span class="tag status" :class="statusClass">{{ statusText }}</span><HotkeyTaskIcon v-if="task.params?.hotkey_id" /><InstantOrderTooltip v-if="task.params?.instant === true" task><InstantOrderIcon /></InstantOrderTooltip>
    <div class="tool-icon-btn pin-btn" :class="{ active: isPinned }" :title="pinButtonTitle" @click="handlePinClick">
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
    <div v-if="showAliasInFallback" class="tool-emoji-wrapper">
      <div class="tool-icon-btn alias-btn" :title="$t('ui.task_card.tooltip.set_alias')" @click="handleAliasClick">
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
        @keydown.esc.stop="handleCloseAlias"
      >
        <input
          ref="aliasInputRef"
          type="text"
          :value="aliasInputValue"
          :placeholder="$t('ui.task_card.placeholder.enter_alias')"
          maxlength="32"
          class="alias-input"
          @input="handleAliasInput"
          @keydown.enter.stop="$emit('save-alias')"
        />
        <button class="alias-confirm-btn" @click="$emit('save-alias')">OK</button>
      </div>
    </div>
    <EntityLogButton kind="task" :record-id="task.task_id" :resolve-details="resolveLogDetails" />
  </template>
</template>

<style scoped>
.tag {
  font-size: 10px;
  padding: 2px 6px;
  border-radius: 3px;
  font-weight: 700;
  text-transform: uppercase;
  opacity: 0.9;
}

.tag.status {
  display: inline-flex;
  align-items: center;
  box-sizing: border-box;
  height: 18px;
  line-height: 1;
}

.status.running {
  background: var(--accent-green);
  color: #fff;
}

.status.settling {
  background: var(--accent-gold);
  color: #1e2329;
}

.status.completed {
  background: #3b82f6;
  color: #fff;
}

.status.failed {
  background: var(--accent-red);
  color: #fff;
}

.status.partial {
  background: #8b5cf6;
  color: #fff;
}

.status.cancelled {
  background: #f97316;
  color: #fff;
}

.status.cancelling {
  background: #4b5563;
  color: #fff;
}

.status.waiting,
.status.ex_waiting {
  background: #4b5563;
  color: #fff;
}

.status.pending {
  background: #455a64;
  color: #fff;
}

.status.paused {
  background: var(--status-paused-bg);
  color: var(--status-paused-color);
}

.status.loading {
  background: #607d8b;
  color: #fff;
  animation: pulse-opacity 1.5s infinite;
}

.status.waiting_dispatch {
  background-color: transparent;
  color: var(--text-tertiary);
  border: 1px solid var(--text-tertiary);
  font-weight: normal;
  opacity: 0.8;
}

.status.draft {
  background: rgba(255, 255, 255, 0.08);
  color: var(--text-primary);
  border: 1px solid var(--text-tertiary);
  font-weight: 600;
}

.status.waiting_config {
  background-color: transparent;
  color: var(--text-tertiary);
  border: 1px dashed var(--text-tertiary);
  font-weight: normal;
  opacity: 0.7;
}

.tool-emoji-wrapper {
  position: relative;
  display: flex;
  align-items: center;
}

.status-action-group {
  display: flex;
  align-items: center;
  position: relative;
  margin-left: -2px;
  --status-gap-tag-to-pin: 10px;
  --status-gap-pin-to-wifi: 8px;
  --status-gap-wifi-to-alias: 10px;
  --status-gap-alias-to-extra: 7px;
  --status-gap-persistent-pin-to-wifi: 8px;
  --status-drawer-max-width: calc(
    39px + var(--status-gap-tag-to-pin) + var(--status-gap-pin-to-wifi) +
      var(--status-gap-wifi-to-alias) + var(--status-drawer-extra-width, 0px)
  );
}

.status-action-group::after {
  content: '';
  position: absolute;
  top: -8px;
  right: -18px;
  bottom: -8px;
  width: 24px;
}

.status-action-group.alias-only {
  --status-gap-tag-to-pin: 8px;
  --status-gap-pin-to-wifi: 0px;
  --status-gap-wifi-to-alias: 0px;
  --status-gap-persistent-pin-to-wifi: 0px;
  --status-drawer-max-width: calc(13px + var(--status-gap-tag-to-pin) + var(--status-drawer-extra-width, 0px));
}

.status-action-group.has-persistent-pin {
  --status-drawer-max-width: calc(
    26px + var(--status-gap-persistent-pin-to-wifi) + var(--status-gap-wifi-to-alias) +
      var(--status-drawer-extra-width, 0px)
  );
}

.status-action-drawer {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 0;
  width: max-content;
  max-width: 0;
  padding-left: 0;
  opacity: 0;
  transform: translateX(-8px);
  overflow: hidden;
  pointer-events: none;
  transition:
    max-width 0.14s ease,
    padding-left 0.14s ease,
    opacity 0.14s ease,
    transform 0.14s ease;
}

.status-action-group:hover .status-action-drawer,
.status-action-group:focus-within .status-action-drawer {
  max-width: var(--status-drawer-max-width);
  opacity: 1;
  transform: translateX(0);
  overflow: visible;
  pointer-events: auto;
}

.status-action-group:not(.has-persistent-pin):hover .status-action-drawer,
.status-action-group:not(.has-persistent-pin):focus-within .status-action-drawer {
  padding-left: var(--status-gap-tag-to-pin);
}

.status-action-group.has-persistent-pin:hover .status-action-drawer,
.status-action-group.has-persistent-pin:focus-within .status-action-drawer {
  padding-left: var(--status-gap-persistent-pin-to-wifi);
}

.status-action-drawer .tool-icon-btn {
  margin-left: 0;
}

.status-action-drawer > .feed-mode-tooltip-trigger {
  margin-left: var(--status-gap-pin-to-wifi);
}

.status-action-group.has-persistent-pin .status-action-drawer > .feed-mode-tooltip-trigger {
  margin-left: 0;
}

.status-action-drawer > .tool-emoji-wrapper {
  margin-left: var(--status-gap-wifi-to-alias);
}

.status-action-extra-actions {
  display: flex;
  align-items: center;
  margin-left: var(--status-gap-alias-to-extra);
}

.status-action-group:hover .status-action-extra-actions {
  margin-left: 7px;
  margin-bottom: 0.5px;
}

.status-action-extra-actions :deep(.copy-task-btn) {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 13px;
  height: 13px;
  padding: 0;
  margin: 0;
  border: none !important;
  background: transparent !important;
  box-shadow: none !important;
  outline: none !important;
  appearance: none;
  color: var(--text-tertiary) !important;
  flex-shrink: 0;
}

.status-action-extra-actions :deep(.copy-task-btn::after) {
  content: '';
  position: absolute;
  top: -8px;
  right: -8px;
  bottom: -8px;
  left: -8px;
}

.status-action-extra-actions :deep(.copy-task-btn:hover) {
  color: var(--text-primary) !important;
  transform: scale(1.1);
}

.status-action-extra-actions :deep(.copy-task-btn svg) {
  width: 11px;
  height: 11px;
  flex-shrink: 0;
}

.status-action-group.alias-only .status-action-drawer > .tool-emoji-wrapper {
  margin-left: 0;
}

.status-action-group > .pin-btn-persistent {
  margin-left: var(--status-gap-tag-to-pin);
}

.tool-icon-btn {
  width: 13px;
  height: 13px;
  margin-left: 2px;
  cursor: pointer;
  color: var(--text-tertiary);
  transition: all 0.2s ease;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  user-select: none;
  border: none;
  background: transparent;
  padding: 0;
  appearance: none;
}

.tool-icon-btn svg {
  width: 100%;
  height: 100%;
}

.tool-icon-btn:hover {
  color: var(--text-primary);
  transform: scale(1.1);
}

.tool-icon-btn.pin-btn.active {
  color: var(--text-primary);
  filter: drop-shadow(0 0 2px rgba(255, 255, 255, 0.4));
}

.feed-mode-btn {
  position: relative;
  border: none;
  background: transparent;
  padding: 0;
  appearance: none;
}

.feed-mode-btn svg {
  transform: translateY(-0.01px);
}

.feed-mode-btn::after {
  content: '';
  position: absolute;
  top: -8px;
  right: -8px;
  bottom: -8px;
  left: -8px;
}

.feed-mode-btn.disabled {
  color: var(--text-tertiary);
  opacity: 0.45;
  cursor: not-allowed;
}

.feed-mode-btn.disabled:hover {
  color: var(--text-tertiary);
  transform: none;
}

.alias-btn svg {
  transform: translateY(1.5px);
}

.alias-btn {
  position: relative;
  width: 13px;
  height: 13px;
}

.alias-btn::after {
  content: '';
  position: absolute;
  top: -8px;
  right: -8px;
  bottom: -8px;
  left: -8px;
}

.alias-popup {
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
  z-index: 1400;
  min-width: 190px;
}

.alias-popup::after {
  content: '';
  position: absolute;
  bottom: 100%;
  left: 50%;
  margin-left: -5px;
  border-width: 5px;
  border-style: solid;
  border-color: transparent transparent #2b3139 transparent;
}

.alias-input {
  background-color: #1e2329;
  border: 1px solid #474d57;
  color: var(--text-primary);
  font-size: 12px;
  padding: 2px 6px;
  border-radius: 2px;
  outline: none;
  width: 150px;
}

.alias-input:focus {
  border-color: var(--accent-gold);
}

.alias-confirm-btn {
  background-color: transparent;
  border: 1px solid var(--border-color);
  color: var(--text-secondary);
  font-size: 10px;
  padding: 2px 4px;
  cursor: pointer;
  border-radius: 2px;
  transition: all 0.2s;
  line-height: 1.2;
  min-width: 24px;
  text-align: center;
}

.alias-confirm-btn:hover {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
  background-color: transparent;
}

@keyframes pulse-opacity {
  0%,
  100% {
    opacity: 1;
  }

  50% {
    opacity: 0.55;
  }
}
</style>
