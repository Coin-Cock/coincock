import { tGlobal } from '@/i18n'
// src/composables/useBaseData.js
import { ref, computed, watch } from 'vue'
import api from '@/services/api/client'
import { runWithTwoStep } from '@/services/api/twoStepVerification'
import { useToast } from '@/composables/shared/useToast'
import { isPredictionMarketAccountId } from '@/composables/predictionMarkets/predictionMarketAccount'
import { predictionMarketEnabled } from '@/composables/user/usePredictionMarketPreferences'
import { BASE_AMOUNT_MODE, baseAmountTemporaryUnlock, tradingPanelPreferences } from '@/composables/user/tradingPanelPreferences'
import { serverUpdateProgress, systemPowerState, systemPowerLocked } from './systemPowerState'

const PENDING_STANDARD_RESTART_LOG_ACK_STORAGE_KEY = 'trade_pending_standard_restart_log_ack'
const standardRestartWaiting = ref(false)
const restartRequestPending = ref(false)
let restartStatusRevision = 0

const globalSoundEffects = tradingPanelPreferences.soundEffects.model
const globalOrderConfirm = tradingPanelPreferences.orderConfirm.model
const globalStopConfirm = tradingPanelPreferences.stopConfirm.model
const globalDeleteConfirm = tradingPanelPreferences.deleteConfirm.model
const autoSwitchBinanceUsdc = tradingPanelPreferences.autoSwitchBinanceUsdc.model
const convenientQuoteUnitEnabled = tradingPanelPreferences.convenientQuoteUnitEnabled.model

let lastRateLimitToastTime = 0
let lastPowerPollAt = 0

const availableAccounts = ref([])
const rawAvailableAccounts = ref([])
let lastSelectedAccountRef = null
const connectionStatus = ref('connecting')
const systemStats = ref({
  cpu: null,
  mem_used: null,
  mem_total: null,
  mem_critical: false,
})
const currentTheme = ref('dark')

/* ---------- [3] 按币量开仓配置 ---------- */
const baseAmountModePreference = tradingPanelPreferences.baseAmountMode.model
const baseAmountMode = computed(() => baseAmountTemporaryUnlock.value
  ? BASE_AMOUNT_MODE.TEMP_OPEN
  : baseAmountModePreference.value,
)

const isBaseAmountEnabled = computed(() => baseAmountMode.value === BASE_AMOUNT_MODE.ENABLED)
const isBaseAmountTempUnlockAllowed = computed(
  () =>
    baseAmountMode.value === BASE_AMOUNT_MODE.DISABLED_ALLOW_TEMP ||
    baseAmountMode.value === BASE_AMOUNT_MODE.TEMP_OPEN,
)
const isBaseAmountUnlockedOneTime = computed(() => baseAmountMode.value === BASE_AMOUNT_MODE.TEMP_OPEN)
const isBaseAmountLocked = computed(
  () => !isBaseAmountEnabled.value && !isBaseAmountUnlockedOneTime.value,
)

const unlockBaseAmountOneTime = () => {
  if (isBaseAmountTempUnlockAllowed.value) {
    baseAmountTemporaryUnlock.value = !baseAmountTemporaryUnlock.value
  }
}

const consumeBaseAmountOneTimeIfNeeded = () => {
  baseAmountTemporaryUnlock.value = false
}

const isByBaseOpenPayload = (payloadLike) => {
  if (!payloadLike || typeof payloadLike !== 'object') return false

  const payload =
    payloadLike.payload && typeof payloadLike.payload === 'object'
      ? payloadLike.payload
      : payloadLike.params && typeof payloadLike.params === 'object'
        ? payloadLike.params
        : payloadLike

  const marketType = String(payload.marketType || '')
    .trim()
    .toUpperCase()
  const action = String(payload.action || '').trim().toUpperCase()
  const orderMode = String(payload.orderMode || '').trim().toUpperCase()
  const side = String(payload.side || '').trim().toUpperCase()

  if (orderMode !== 'BY_BASE') return false
  if (marketType === 'SPOT') return side === 'BUY'
  return action === 'OPEN'
}

const isByBasePlanPayload = (payloadLike) => {
  if (!payloadLike || typeof payloadLike !== 'object') return false

  const params =
    payloadLike.params && typeof payloadLike.params === 'object'
      ? payloadLike.params
      : payloadLike
  const orderMode = String(params.orderMode || '').trim().toUpperCase()
  return orderMode === 'BY_BASE'
}

const consumeBaseAmountOneTimeForTactical = (payloadLike) => {
  if (!isByBaseOpenPayload(payloadLike)) return
  consumeBaseAmountOneTimeIfNeeded()
}

const consumeBaseAmountOneTimeForPlan = (payloadLike) => {
  if (!isByBasePlanPayload(payloadLike)) return
  consumeBaseAmountOneTimeIfNeeded()
}

/* ---------- [5] 确认模式派生配置 ---------- */
const confirmConfig = computed(() => ({
  tactical: globalOrderConfirm.value.includes('TASK'),
  planCreate: globalOrderConfirm.value.includes('PLAN_CREATE'),
  planStart: globalOrderConfirm.value.includes('PLAN_START'),
}))

const actionConfirmConfig = computed(() => ({
  tacticalStop: globalStopConfirm.value.includes('TASK'),
  planStop: globalStopConfirm.value.includes('PLAN'),
  tacticalDelete: globalDeleteConfirm.value.includes('TASK'),
  planDelete: globalDeleteConfirm.value.includes('PLAN'),
}))

const toggleBinanceUsdcAutoSwitch = () => {
  autoSwitchBinanceUsdc.value = !autoSwitchBinanceUsdc.value
}

/* ============================================================================
 * 对外方法：useBaseData()
 * ========================================================================== */

export function useBaseData() {
  /* ---------- [A] 基础运行状态 ---------- */
  const { addToast } = useToast()

  /* ---------- [B] 主题与音效 ---------- */
  const loadTheme = () => {
    const saved = localStorage.getItem('user-theme')
    if (!saved || saved === 'true' || saved === 'false') {
      currentTheme.value = 'dark'
    } else {
      currentTheme.value = saved
    }
    document.documentElement.setAttribute('data-theme', currentTheme.value)
  }

  const toggleTheme = () => {
    if (currentTheme.value === 'dark') {
      currentTheme.value = 'light'
    } else if (currentTheme.value === 'light') {
      currentTheme.value = 'hyperliquid'
    } else {
      currentTheme.value = 'dark'
    }

    document.documentElement.setAttribute('data-theme', currentTheme.value)
    localStorage.setItem('user-theme', currentTheme.value)
  }

  /* ---------- [D] 服务健康检查与限流提示 ---------- */
  const checkHealth = async () => {
    if (systemPowerState.value === 'off' && Date.now() - lastPowerPollAt < 15000) return
    try {
      lastPowerPollAt = Date.now()
      const restartRevision = restartStatusRevision
      const power = await api.get('/system/power', { timeout: 5000 })
      if (restartRevision === restartStatusRevision) {
        standardRestartWaiting.value = power.data.standard_restart_waiting
      }
      const previousPowerState = systemPowerState.value
      serverUpdateProgress.value = power.data.power_state === 'updating' ? power.data.update_progress ?? 0 : 0
      systemPowerState.value = power.data.power_state
      if (systemPowerState.value !== 'on') {
        connectionStatus.value = systemPowerState.value
        return
      }
      const res = await api.get('/system/health', { timeout: 5000 })
      if (previousPowerState !== 'on') {
        window.location.reload()
        return
      }
      connectionStatus.value = 'connected'

      if (res.data) {
        systemStats.value = {
          cpu: res.data.cpu,
          mem_used: res.data.mem_used,
          mem_total: res.data.mem_total,
          mem_critical: res.data.mem_critical,
        }

        // [新增] 自动刷新逻辑：检测后端 Boot ID 变化
        if (res.data.boot_id) {
          const newBootId = res.data.boot_id
          // 使用 sessionStorage 存储上次的 ID，确保页面手动刷新后不会丢失参照（可选，但这里我们主要关注运行时的自动刷新）
          // 这里使用内存变量即可，因为我们想要的是 tGlobal('ui.use_base_data.text.backend_restart_greater_frontend_refresh')。
          // 如果前端被刷新了，重新获取当前的 ID 即可。

          if (window._lastBootId && window._lastBootId !== newBootId) {
            console.log(
              `Backend restart detected: ${window._lastBootId} -> ${newBootId}. Refreshing...`,
            )
            // 只在 ID 确实变化时刷新
            window.location.reload()
            return
          }
          window._lastBootId = newBootId
        }

        if (res.data.last_rate_limit_ts) {
          const serverTs = res.data.last_rate_limit_ts * 1000 // 转毫秒
          const now = Date.now()
          // 如果后端记录的限流时间在过去 10 秒内
          if (now - serverTs < 10000) {
            // 且距离上次弹窗超过 5 秒 (防刷)
            if (now - lastRateLimitToastTime > 5000) {
              addToast({
                preference: 'api_throttling',
                title: tGlobal('ui.use_base_data.tooltip.api_throttling_warning'),
                message: tGlobal('ui.use_base_data.tooltip.message'),
                type: 'warning',
                duration: 4000,
              })
              lastRateLimitToastTime = now
            }
          }
        }
      }
    } catch {
      connectionStatus.value = 'disconnected'
    }
    }
  
    /* ---------- [E] 账户加载 ---------- */
  const normalizeAccountLayout = (items) => {
    const nextLayout = []

    ;(Array.isArray(items) ? items : []).forEach((item) => {
      if (item?.isLayoutSpacer) {
        if (nextLayout[nextLayout.length - 1]?.isLayoutSpacer) return
        nextLayout.push(item)
        return
      }

      if (item?.isBreak) {
        if (nextLayout[nextLayout.length - 1]?.isLayoutSpacer) nextLayout.pop()
        if (item.isEmptyRow) {
          nextLayout.push(item)
          return
        }
        if (!nextLayout.length || nextLayout[nextLayout.length - 1]?.isBreak) return
        nextLayout.push(item)
        return
      }
      nextLayout.push(item)
    })

    while (nextLayout[0]?.isBreak && !nextLayout[0]?.isEmptyRow) {
      nextLayout.shift()
    }
    while (
      nextLayout[nextLayout.length - 1]?.isLayoutSpacer ||
      (nextLayout[nextLayout.length - 1]?.isBreak && !nextLayout[nextLayout.length - 1]?.isEmptyRow)
    ) {
      nextLayout.pop()
    }

    return nextLayout
  }

  const applyAccountVisibility = (selectedAccount) => {
    let finalLayout = [...rawAvailableAccounts.value]

    finalLayout = finalLayout.filter((a) => {
      if (a.isBreak || a.isLayoutSpacer) return true
      if (isPredictionMarketAccountId(a.id) && !predictionMarketEnabled.value) return false
      return true
    })

    availableAccounts.value = normalizeAccountLayout(finalLayout)

    const selectedStillValid = availableAccounts.value.some(
      (a) => !a.isBreak && !a.isLayoutSpacer && a.id === selectedAccount.value,
    )
    if (!selectedStillValid) selectedAccount.value = ''

    if (!selectedAccount.value && availableAccounts.value.length > 0) {
      let target = availableAccounts.value.find(
        (a) =>
          !a.isBreak &&
          !a.isLayoutSpacer &&
          a.name &&
          a.name.includes(tGlobal('ui.use_base_data.text.okx_simulation')),
      )
      if (!target) target = availableAccounts.value.find((a) => !a.isBreak && !a.isLayoutSpacer)
      if (target) selectedAccount.value = target.id
    }
  }

  const loadAccounts = async (selectedAccount) => {
    try {
      lastSelectedAccountRef = selectedAccount || null
      const res = await api.get('/accounts')
      rawAvailableAccounts.value = Array.isArray(res.data) ? res.data : []
      applyAccountVisibility(selectedAccount)
    } catch {
      rawAvailableAccounts.value = []
      availableAccounts.value = []
    }
  }

  watch(
    predictionMarketEnabled,
    () => {
      if (!Array.isArray(rawAvailableAccounts.value) || rawAvailableAccounts.value.length <= 0) {
        return
      }
      if (!lastSelectedAccountRef) return
      applyAccountVisibility(lastSelectedAccountRef)
    },
    { immediate: false },
  )

  /* ---------- [F] 系统级操作 ---------- */
  const handlePowerToggle = async () => {
    const turningOn = systemPowerState.value === 'off'
    if (!turningOn && systemPowerState.value !== 'on') return
    if (!turningOn && !confirm(tGlobal('ui.app.text.power_off_confirm'))) return
    try {
      const response = turningOn
        ? await api.post('/system/power/on')
        : await runWithTwoStep('power_off', () => api.post('/system/power/off'))
      if (!response) return
      systemPowerState.value = response.data.power_state
      connectionStatus.value = systemPowerState.value
    } catch (error) {
      addToast({ preference: 'power_action', message: tGlobal('ui.app.text.power_action_failed'), type: 'error' })
      console.error(error)
    }
  }

  const handleStandardRestartService = async ({ skipConfirmation = false, source = 'button' } = {}) => {
    if (restartRequestPending.value || standardRestartWaiting.value) return
    if (systemPowerState.value === 'off') {
      await handlePowerToggle()
      return
    }
    if (systemPowerLocked.value) return
    if (
      !skipConfirmation &&
      !confirm(
        tGlobal(
          'ui.use_base_data.dialog.warning_standard_restart_wait_all_tasks_plans_canceled_then_restart',
        ),
      )
    )
      return
    restartRequestPending.value = true
    try {
      const res = await runWithTwoStep('restart_standard', () =>
        api.post('/system/restart/standard', null, { params: { source } }),
      )
      if (!res) return
      if (res.data.status === 'success') {
        restartStatusRevision += 1
        standardRestartWaiting.value = true
      }
      if (res?.data?.wait_for_frontend_log_ack) {
        sessionStorage.setItem(PENDING_STANDARD_RESTART_LOG_ACK_STORAGE_KEY, '1')
      } else {
        sessionStorage.removeItem(PENDING_STANDARD_RESTART_LOG_ACK_STORAGE_KEY)
      }
    } catch (e) {
      sessionStorage.removeItem(PENDING_STANDARD_RESTART_LOG_ACK_STORAGE_KEY)
      console.error(tGlobal('ui.use_base_data.dialog.standard_restart_failed'), e)
    } finally {
      restartRequestPending.value = false
    }
  }

  const handleInstantRestartService = async () => {
    if (!standardRestartWaiting.value || restartRequestPending.value || systemPowerLocked.value) return
    if (
      !confirm(
        tGlobal(
          'ui.use_base_data.dialog.warning_service_restarted_task_processes_canceled_sure_want_restart_service_immediately',
        ),
      )
    )
      return
    restartRequestPending.value = true
    try {
      const res = await runWithTwoStep('restart_fuse', () => api.post('/system/restart'))
      if (!res) return
      restartStatusRevision += 1
      standardRestartWaiting.value = false
    } catch (e) {
      if (e.response?.data?.detail?.code === 'STANDARD_RESTART_NOT_WAITING') {
        restartStatusRevision += 1
        standardRestartWaiting.value = false
      } else {
        console.error(tGlobal('ui.use_base_data.dialog.restart_failed'), e)
      }
    } finally {
      restartRequestPending.value = false
    }
  }

  const handleManualCleanup = async () => {
    const msg =
      tGlobal('ui.use_base_data.error.sure_clear_ended_tasks_strategies') +
      tGlobal('ui.use_base_data.error.includes_completed_canceled_failed_partially_completed_records') +
      tGlobal('ui.use_base_data.error.exclude_subtasks_parent_policy_still_running_security_protection') +
      tGlobal('ui.use_base_data.text.note_page_automatically_refresh_synchronize_latest_status')

    if (!confirm(msg)) return

    try {
      const res = await api.post('/system/cleanup_finished')
      const count = res.data?.count || 0
      alert(tGlobal('ui.use_base_data.dialog.cleanup_completed_total_0_historical_records_parameter_removed_page_refreshed_soon', { p0: count }))
      window.location.reload()
    } catch (e) {
      alert(tGlobal('ui.use_base_data.dialog.cleanup_failed_param0', { p0: e.message }))
    }
  }

  /* ---------- [G] 对外暴露 ---------- */
  return {
    // 基础状态
    availableAccounts,
    connectionStatus,
    systemPowerState,
    systemPowerLocked,
    handlePowerToggle,
    systemStats,

    // 展示主题/音效
    currentTheme,
    globalSoundEffects,

    // 下单/停止确认与币量开仓模式
    globalOrderConfirm,
    confirmConfig,
    globalStopConfirm,
    globalDeleteConfirm,
    actionConfirmConfig,
    baseAmountMode,
    baseAmountModePreference,
    isBaseAmountEnabled,
    isBaseAmountTempUnlockAllowed,
    isBaseAmountLocked,
    isBaseAmountUnlockedOneTime,
    unlockBaseAmountOneTime,
    consumeBaseAmountOneTimeForTactical,
    consumeBaseAmountOneTimeForPlan,
    autoSwitchBinanceUsdc,
    convenientQuoteUnitEnabled,
    toggleBinanceUsdcAutoSwitch,

    // 基础方法
    loadTheme,
    toggleTheme,
    checkHealth,
    loadAccounts,
    standardRestartWaiting,
    restartRequestPending,
    handleStandardRestartService,
    handleInstantRestartService,
    handleManualCleanup,
  }
}
