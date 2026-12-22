<!-- src/views/trading/TradingWorkbenchView.vue -->
<script setup>
import { tGlobal } from '@/i18n'
import HotkeyTaskConfigurator from '@/components/hotkeys/HotkeyTaskConfigurator.vue'
import { useHotkeys } from '@/components/hotkeys/useHotkeys'
import { useHotkeyPageTarget } from '@/components/hotkeys/hotkeyPages'
import { computed, ref, onUnmounted, watch } from 'vue'
import { onPageRefreshMounted as onMounted } from '@/composables/app/usePageRefresh'
import api from '@/services/api/client'
import BoardStrategy from '@/components/workbench/panels/BoardStrategy.vue'
import BoardPlan from '@/components/workbench/panels/BoardPlan.vue'
import { orderEntryTitle as vOrderEntryTitle } from '@/directives/orderEntryTitle'
import { fitInputUnitText as vFitInputUnitText } from '@/directives/fitInputUnitText'
import TaskList from '@/components/tasks/TaskList.vue'
import PlanList from '@/components/plans/list/PlanList.vue'
import PlanSettingsDistribution from '@/components/plans/base/Distribution_PlanSettings.vue'
import { useBaseData } from '@/composables/app/useBaseData'
import {
  OPTIMISTIC_PLAN_ACTION_READY_EVENT,
  usePlanStore,
} from '@/composables/plan/usePlanStore'
import { useToast } from '@/composables/shared/useToast'
import { requestGlobalTasksFullSnapshot, useGlobalTasks } from '@/composables/tasks/useGlobalTasks'
import { usePageRefreshStatus } from '@/composables/app/usePageRefresh'
import { usePlanExecution } from '@/composables/plan/usePlanExecution'
import { useSlotConfiguration } from '@/composables/plan/useSlotConfiguration'
import { useTradingCardFilterExclusionRulePreference } from '@/composables/user/useTradingCardFilterExclusionRulePreference'
import { useTradingCardFilterHoverPreference } from '@/composables/user/useTradingCardFilterHoverPreference'
import { useTradingCardLayoutSettings } from '@/composables/user/useTradingCardLayoutSettings'
import { POSITION_STATS_CREATE_ALERT_SUBSCRIPTION_EVENT } from '@/constants/account/positionStatsBinding'
import { isWebsiteDemo } from '@/websiteDemo/mode'

const { addToast } = useToast()
const { configuringTask: configuringHotkeyTask } = useHotkeys()
const isPageRefreshing = usePageRefreshStatus()

const {
  globalTasks,
  isFirstLoad,
  fetchGlobalTasks,
  handleStartOptimisticTask,
  handleResolveOptimisticTask,
  handleEndOptimisticTask,
  handleRefreshCpmPnl,
} = useGlobalTasks()

const {
  availableAccounts,
  connectionStatus,
  enableOrderConfirm,
  loadTheme,
  loadAccounts,
  confirmConfig,
  actionConfirmConfig,
  isBaseAmountLocked,
  consumeBaseAmountOneTimeForTactical,
  consumeBaseAmountOneTimeForPlan,
} = useBaseData()

const selectedAccount = ref(localStorage.getItem('trade_selected_account') || '')
const { cardFilterExclusionRule } = useTradingCardFilterExclusionRulePreference()
const { cardFilterHoverHighlightEnabled } = useTradingCardFilterHoverPreference()
const {
  taskCardViewMode,
  taskCardTileColumns,
  planCardViewMode,
  planCardTileColumns,
  ensureTradingCardLayoutSettingsLoaded,
} = useTradingCardLayoutSettings()

const isTradingPanelVisibleAccount = (item) =>
  item?.tradingPanelVisible !== false && item?.trading_panel_visible !== false

const compactTradingPanelAccountLayout = (accounts = []) => {
  const rows = []
  let currentRow = { hasSpacer: false, accounts: [] }

  const pushCurrentRow = () => {
    if (currentRow.accounts.length > 0) rows.push(currentRow)
    currentRow = { hasSpacer: false, accounts: [] }
  }

  ;(Array.isArray(accounts) ? accounts : []).forEach((item) => {
    if (!item) return
    if (item.isBreak) {
      pushCurrentRow()
      if (item.isEmptyRow) {
        rows.push({ isEmptyRow: true, hasSpacer: false, accounts: [] })
      }
      return
    }
    if (item.isLayoutSpacer) {
      currentRow.hasSpacer = true
      return
    }
    if (!isTradingPanelVisibleAccount(item)) return
    currentRow.accounts.push(item)
  })
  pushCurrentRow()

  const nextLayout = []
  rows.forEach((row, rowIndex) => {
    if (row.isEmptyRow) {
      nextLayout.push({
        isBreak: true,
        isEmptyRow: true,
        id: `trading-panel-visible-empty-row-${rowIndex}`,
      })
      return
    }
    if (nextLayout.length > 0 && !nextLayout[nextLayout.length - 1]?.isBreak) {
      nextLayout.push({ isBreak: true, id: `trading-panel-visible-break-${rowIndex}` })
    }
    if (row.hasSpacer) {
      nextLayout.push({ isLayoutSpacer: true, id: `trading-panel-visible-spacer-${rowIndex}` })
    }
    nextLayout.push(...row.accounts)
  })
  return nextLayout
}

const tradingPanelAccounts = computed(() => compactTradingPanelAccountLayout(availableAccounts.value))
const isTradingListContentReady = computed(() => !isFirstLoad.value)

const currentSlotTradingPanelAccounts = computed(() => {
  const slotAccounts = Array.isArray(currentSlotContext.value?.availableAccounts)
    ? currentSlotContext.value.availableAccounts
    : []
  if (slotAccounts.length > 0) return compactTradingPanelAccountLayout(slotAccounts)
  return tradingPanelAccounts.value
})

const { handleCancelPlan, handleChildTaskCancel, handleStartPlan, handleStartTree } =
  usePlanExecution({ selectedAccount, availableAccounts: tradingPanelAccounts, confirmConfig, actionConfirmConfig })

const {
  localPlans,
  updateSlotLock,
  updateSlotTask,
  addTaskToSlot,
  copyTasksToNext,
  copyTasksToRemaining,
  syncLocalPlansWithBackend,
} = usePlanStore()

const {
  isConfiguringSlot,
  currentSlotContext,
  activeSlotContext,
  isDispatching,
  slotSelectedAccount,
  activeAlertData,
  activeTaskCopyData,
  activePlanCopyData,
  currentView,
  handleCopyTask: handleCopyTaskBase,
  handleCopyPlan: handleCopyPlanBase,
  handleSlotAction,
  handleConfirmSlotConfig,
  handleCancelSlotConfig,
  // Settings Modal
  isSettingsModalOpen,
  settingsPlanContext,
  handleOpenSettings,
  handleCloseSettings,
} = useSlotConfiguration(selectedAccount)

const switchHintStorageKey = (view) =>
  `${isWebsiteDemo ? 'website_demo_' : ''}trade_switch_hint_acknowledged_${view.toLowerCase()}`

const switchHintAcknowledged = ref({
  STRATEGY: localStorage.getItem(switchHintStorageKey('STRATEGY')) === '1',
  PLAN: localStorage.getItem(switchHintStorageKey('PLAN')) === '1',
})

const handleViewSwitch = (fromView, toView) => {
  currentView.value = toView
  if (switchHintAcknowledged.value[fromView]) return
  switchHintAcknowledged.value[fromView] = true
  localStorage.setItem(switchHintStorageKey(fromView), '1')
}

const slotWillDispatch = computed(() => {
  const planId = currentSlotContext.value?.planId
  if (!planId) return false
  const plan = localPlans.value.find((item) => item.plan_id === planId)
  return ['RUNNING', 'PAUSED', 'WAITING', 'PENDING'].includes(plan?.status)
})

useHotkeyPageTarget('trading-panel', (id) => {
  handleCancelSlotConfig()
  currentView.value = id
})

watch(configuringHotkeyTask, (active) => {
  if (active) handleCancelSlotConfig()
}, { immediate: true })

const isConfigSelectedAccountEditable = computed(() => {
  if (!isConfiguringSlot.value) return false
  const planType = String(
    currentSlotContext.value?.planType || currentSlotContext.value?.planParams?.type || '',
  )
    .trim()
    .toLowerCase()
  if (['plan_both_cpm', 'plan_both_gc'].includes(planType)) return true
  if (planType === 'plan_both_handoff') {
    return String(currentSlotContext.value?.planParams?.handoffType || '')
      .trim()
      .toUpperCase() === 'CUSTOM'
  }
  return false
})

const workbenchSelectedAccount = computed({
  get: () => {
    if (isConfiguringSlot.value) return slotSelectedAccount.value || selectedAccount.value
    return selectedAccount.value
  },
  set: (val) => {
    if (isConfiguringSlot.value) {
      slotSelectedAccount.value = val
      if (isConfigSelectedAccountEditable.value) {
        selectedAccount.value = val
      }
      return
    }
    selectedAccount.value = val
  },
})

const getSelectableAccounts = (accounts = tradingPanelAccounts.value) =>
  Array.isArray(accounts)
    ? accounts.filter((item) => item && !item.isBreak && !item.isLayoutSpacer && item.id)
    : []

const getFirstSelectableAccountId = (accounts = tradingPanelAccounts.value) =>
  getSelectableAccounts(accounts)[0]?.id || ''

const resolveCopiedAccountId = (payload) => {
  if (!payload || typeof payload !== 'object') return ''
  const source = payload.params && typeof payload.params === 'object' ? payload.params : payload
  const exchange = String(source.exchange || source.exchangeId || source.exchange_id || '')
    .trim()
    .toLowerCase()
  const account = String(source.account || '').trim()
  if (!exchange || !account) return ''
  return `${exchange}/${account}`
}

const syncSelectedAccountByCopiedPayload = (payload) => {
  const copiedAccountId = resolveCopiedAccountId(payload)
  if (!copiedAccountId) return

  const selectableAccounts = getSelectableAccounts()
  if (selectableAccounts.length === 0) {
    selectedAccount.value = copiedAccountId
    return
  }

  const matchedAccount = selectableAccounts.find((item) => item.id === copiedAccountId)
  selectedAccount.value = matchedAccount?.id || selectableAccounts[0].id
}

const handleCopyTask = (payload) => {
  syncSelectedAccountByCopiedPayload(payload)
  handleCopyTaskBase(payload)
}

const handleCopyPlan = (payload) => {
  syncSelectedAccountByCopiedPayload(payload)
  handleCopyPlanBase(payload)
}

// 监听视图变化并保存
watch(currentView, (val) => {
  localStorage.setItem('trade_current_view', val)
})

watch(selectedAccount, (val) => {
  if (val) localStorage.setItem('trade_selected_account', val)
})

// 监听可用账户列表，确保选中有效账户
watch(
  tradingPanelAccounts,
  (accs) => {
    const selectableAccounts = getSelectableAccounts(accs)
    if (selectableAccounts.length > 0) {
      if (isConfiguringSlot.value) {
        const exists = selectableAccounts.find((a) => a.id === slotSelectedAccount.value)
        if (!exists) {
          slotSelectedAccount.value = getFirstSelectableAccountId(selectableAccounts)
        }
        return
      }
      const exists = selectableAccounts.find((a) => a.id === selectedAccount.value)
      if (!exists) {
        selectedAccount.value = getFirstSelectableAccountId(selectableAccounts)
      }
    }
  },
  { immediate: true },
)

watch(connectionStatus, (newVal) => {
  if (newVal === 'connected' && availableAccounts.value.length === 0) {
    loadAccounts(selectedAccount)
  }
})

watch(selectedAccount, (newVal) => {
  if (!newVal) return

  // 交易所特性提示 (优化：直接判断 exchange ID)
  const exchange = newVal.split('/')[0]

  if (exchange === 'hyperliquid') {
    addToast({
      preference: 'hyperliquid_one_way',
      title: tGlobal('ui.app.tooltip.hyperliquid_exchange_restrictions'),
      message: tGlobal('ui.app.tooltip.message'),
      type: 'warning',
      duration: 1000,
    })
  }

  if (exchange === 'okx') {
    addToast({
      preference: 'okx_positions',
      title: tGlobal('ui.app.tooltip.okx_position_tips'),
      message: tGlobal('ui.app.tooltip.message_2'),
      type: 'info', // 蓝色提示
      duration: 1000,
    })
  }
})

const handleCreateAlertSubscriptionFromPositionStats = () => {
  currentView.value = 'STRATEGY'
  localStorage.setItem('trade_strategy_tab', 'alert')
}

const handleOptimisticPlanActionReady = (event) => {
  const detail = event?.detail || {}
  if (String(detail.action || '').trim() !== 'cancel') return
  const planId = String(detail.planId || '').trim()
  if (!planId) return
  void handleCancelPlan(planId, { skipConfirm: true })
}

onMounted(() => {
  loadTheme()
  if (isPageRefreshing()) requestGlobalTasksFullSnapshot({ pruneMissingHistory: true })
  const initialization = Promise.all([
    loadAccounts(selectedAccount),
    ensureTradingCardLayoutSettingsLoaded().catch(() => {}),
    fetchGlobalTasks(),
  ])
  window.addEventListener(POSITION_STATS_CREATE_ALERT_SUBSCRIPTION_EVENT, handleCreateAlertSubscriptionFromPositionStats)
  window.addEventListener(OPTIMISTIC_PLAN_ACTION_READY_EVENT, handleOptimisticPlanActionReady)
  window.addEventListener('trade-hotkey-executed', fetchGlobalTasks)
  return initialization
})

onUnmounted(() => {
  window.removeEventListener(POSITION_STATS_CREATE_ALERT_SUBSCRIPTION_EVENT, handleCreateAlertSubscriptionFromPositionStats)
  window.removeEventListener(OPTIMISTIC_PLAN_ACTION_READY_EVENT, handleOptimisticPlanActionReady)
  window.removeEventListener('trade-hotkey-executed', fetchGlobalTasks)
})

</script>

<template>
  <div class="main-layout">
    <HotkeyTaskConfigurator v-if="configuringHotkeyTask" :available-accounts="tradingPanelAccounts" :global-tasks="globalTasks" :is-base-amount-locked="isBaseAmountLocked" />
    <div v-show="!configuringHotkeyTask" class="hotkey-workbench-content">
    <PlanSettingsDistribution
      v-if="isSettingsModalOpen && settingsPlanContext"
      :plan="settingsPlanContext"
      :realtime-invested="
        globalTasks[settingsPlanContext.plan_id]?.realtime_stats?.investedAmount || 0
      "
      :live-params="globalTasks[settingsPlanContext.plan_id]?.params"
      :live-task="globalTasks[settingsPlanContext.plan_id]"
      :all-accounts="tradingPanelAccounts"
      :global-tasks="globalTasks"
      @close="handleCloseSettings"
    />

    <div
      v-order-entry-title
      v-fit-input-unit-text
      class="trade-panel unified-panel trading-workbench-order-panel"
      :class="{ 'immersive-panel-glow': isConfiguringSlot }"
    >
      <div class="form-item account-header">
        <div class="account-selector-group full-width">
          <template v-for="(acc, index) in tradingPanelAccounts" :key="index">
            <div v-if="acc.isLayoutSpacer" class="account-flex-row-spacer"></div>
            <div
              v-else-if="acc.isBreak"
              class="flex-break"
              :class="{ 'account-flex-empty-row': acc.isEmptyRow }"
            ></div>
            <template v-else>
              <input
                type="radio"
                :id="'acc-' + acc.id"
                :value="acc.id"
                v-model="workbenchSelectedAccount"
                class="account-radio-input"
                :disabled="
                  isConfiguringSlot &&
                  !isConfigSelectedAccountEditable
                "
              />
              <label
                :for="'acc-' + acc.id"
                class="account-radio-label"
                :class="{
                  disabled:
                    isConfiguringSlot &&
                    !isConfigSelectedAccountEditable,
                }"
              >
                {{ acc.name }}
              </label>
            </template>
          </template>
        </div>
      </div>

      <!-- 1. 沉浸式配置模式 -->
      <BoardStrategy
        v-if="isConfiguringSlot"
        key="config-view"
        mode="EMBEDDED"
        :planId="currentSlotContext.planId"
        :slotConfig="currentSlotContext.slotData"
        :slotWillDispatch="slotWillDispatch"
        :planParams="currentSlotContext.planParams"
        :selectedAccount="workbenchSelectedAccount"
        :availableAccounts="currentSlotTradingPanelAccounts"
        :isBaseAmountLocked="isBaseAmountLocked"
        :globalTasks="globalTasks"
        @task-submit-committed="consumeBaseAmountOneTimeForTactical"
        @confirm-config="handleConfirmSlotConfig"
        @cancel-config="handleCancelSlotConfig"
      />
      <!-- 2. 常规视图 (核心修改：使用 v-show + KeepAlive) -->
      <div v-show="!isConfiguringSlot">
        <KeepAlive include="BoardPlan">
          <Transition name="fade" mode="out-in">
            <component
              :is="currentView === 'STRATEGY' ? BoardStrategy : BoardPlan"
              :key="currentView === 'STRATEGY' ? 'strategy-view' : 'plan-view'"
              :selectedAccount="selectedAccount"
              :availableAccounts="tradingPanelAccounts"
              :isBaseAmountLocked="isBaseAmountLocked"
              :copiedAlert="activeAlertData"
              :copiedTask="activeTaskCopyData"
              :copiedPlan="activePlanCopyData"
              :show-switch-hint="!switchHintAcknowledged[currentView]"
              @switch-to-plan="handleViewSwitch('STRATEGY', 'PLAN')"
              @switch-to-strategy="handleViewSwitch('PLAN', 'STRATEGY')"
              @task-submit-committed="consumeBaseAmountOneTimeForTactical"
              @plan-config-committed="consumeBaseAmountOneTimeForPlan"
              @start-plan="handleStartPlan"
              @start-optimistic-task="handleStartOptimisticTask"
              @resolve-optimistic-task="handleResolveOptimisticTask"
              @end-optimistic-task="handleEndOptimisticTask"
            />
          </Transition>
        </KeepAlive>
      </div>
    </div>

    <div class="list-area">
      <div v-if="!isConfiguringSlot && currentView === 'STRATEGY'">
        <TaskList
          :tasks="globalTasks"
          :content-ready="isTradingListContentReady"
          :card-filter-exclusion-rule="cardFilterExclusionRule.task"
          :enable-task-card-filter-hover-highlight="cardFilterHoverHighlightEnabled.task"
          :card-layout-mode="taskCardViewMode"
          :tile-columns="taskCardTileColumns"
          @copy-task="handleCopyTask"
          @refresh="fetchGlobalTasks"
        />
      </div>

      <div
        v-if="isConfiguringSlot || currentView === 'PLAN'"
        :class="{ 'disabled-interaction': isConfiguringSlot }"
      >
        <PlanList
          :localPlans="localPlans"
          :activeContext="activeSlotContext"
          :globalTasks="globalTasks"
          :content-ready="isTradingListContentReady"
          :available-accounts="tradingPanelAccounts"
          :card-filter-exclusion-rule="cardFilterExclusionRule.plan"
          :enable-plan-card-filter-hover-highlight="cardFilterHoverHighlightEnabled.plan"
          :card-layout-mode="planCardViewMode"
          :tile-columns="planCardTileColumns"
          @slot-action="handleSlotAction"
          @open-settings="handleOpenSettings"
          @cancel-plan="handleCancelPlan"
          @cancel-task="handleChildTaskCancel"
          @start-plan="handleStartPlan"
          @copy-plan="handleCopyPlan"
          @start-tree="handleStartTree"
          @refresh-cpm-pnl="handleRefreshCpmPnl"
          @refresh="fetchGlobalTasks"
        />
      </div>
    </div>
    </div>
  </div>
</template>

<style scoped>
/* (样式保持原样，未修改) */
.main-layout {
  max-width: var(--layout-main-width);
  margin: var(--layout-main-offset-top) auto var(--layout-main-offset-bottom);
  padding: 0 var(--layout-main-side-padding);
  display: flex;
  flex-direction: column;
  gap: var(--layout-main-gap);
  position: relative;
}
.hotkey-workbench-content { display: contents; }
.unified-panel {
  padding-bottom: 0;
  overflow: visible;
  padding-top: 10px;
  padding-left: 4px;
  padding-right: 4px;
  transition: all 0.3s ease;
}
.immersive-panel-glow {
  box-shadow: 0 0 20px rgba(80, 210, 193, 0.15);
  border-color: var(--accent-gold);
}

.account-header {
  margin-bottom: 4px;
  padding: 0 6px;
}
.list-area {
  margin-top: 12px;
}
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.15s ease;
}
.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
.action-confirm-icon {
  shape-rendering: geometricPrecision;
}
.binance-usdc-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0;
  padding-top: 0;
}
.binance-usdc-btn.is-on {
  flex-direction: column;
  gap: 1px;
  padding-top: 1px;
}
.binance-usdc-btn .binance-usdc-icon {
  width: 15px;
  height: auto;
  color: var(--text-secondary);
}
.binance-usdc-btn .binance-usdc-label {
  font-size: 7px;
  font-weight: 700;
  line-height: 1;
  letter-spacing: 0.4px;
  color: var(--text-secondary);
  pointer-events: none;
}
.binance-usdc-btn .binance-usdc-label.usdc-only {
  font-size: 9px;
  letter-spacing: 0.5px;
}
.binance-usdc-btn:hover .binance-usdc-label {
  color: var(--accent-gold);
}
.status-detail {
  font-size: 11px;
  opacity: 0.8;
  margin-top: 4px;
  line-height: 1.4;
  font-family: monospace;
}
.mode-cycle-btn {
  color: var(--text-secondary);
}
.mode-cycle-btn:hover {
  color: var(--text-secondary);
  border-color: var(--border-color);
}
.mode-cycle-btn .mode-badge {
  color: currentColor;
  font-family: var(--font-binance);
  font-weight: 600;
}
.account-radio-input:disabled + .account-radio-label {
  opacity: 0.5;
  cursor: not-allowed;
}
.disabled-interaction {
  pointer-events: none;
  opacity: 0.9;
  filter: grayscale(0.5);
  transition: all 0.3s ease;
}

.disabled-interaction :deep(.floating-tooltip-trigger) {
  pointer-events: auto;
}
/* src/App.vue (Style部分 - 新增样式) */
.mode-badge {
  position: absolute;
  /* 绝对居中定位 */
  top: 50%;
  left: 50%;
  /* 微调：translate( ) 是为了在视觉上让字母正好落在盾牌的重心位置 */
  transform: translate(-50%, -62%);

  font-size: 11px; /* 字体大小适配盾牌内部空间 */
  font-weight: 900; /* 特粗字体 */
  font-family: monospace;
  line-height: 1;
  pointer-events: none; /* 防止遮挡鼠标点击 */
  z-index: 5;

  /* 移除之前的圆底样式 */
  width: auto;
  height: auto;
  border: none;
  border-radius: 0;
}

/* 统一颜色：低调灰 (和盾牌边框颜色呼应) */
.mode-badge.A,
.mode-badge.B,
.mode-badge.C,
.mode-badge.D {
  background-color: transparent; /* 透明背景 */
  color: currentColor;
}
.action-confirm-btn .action-mode-badge {
  top: calc(50% + 1px);
}

.mode-tooltip {
  min-width: 140px;
  text-align: left;
}
.mode-tooltip .tt-header {
  font-weight: bold;
  margin-bottom: 6px;
  border-bottom: 1px solid var(--tooltip-border);
  padding-bottom: 4px;
  color: var(--text-primary);
}
.mode-tooltip .tt-row {
  display: flex;
  justify-content: space-between;
  margin-bottom: 2px;
  font-size: 11px;
  color: var(--text-secondary);
}
.mode-tooltip .on {
  color: var(--accent-green);
}
.mode-tooltip .off {
  color: var(--accent-red);
}
.mode-tooltip .tt-desc {
  margin-top: 6px;
  font-size: 10px;
  color: var(--tooltip-text-tertiary);
  font-style: italic;
  text-align: center;
}

.mode-tooltip .tt-plain {
  margin-top: 6px;
}
</style>
