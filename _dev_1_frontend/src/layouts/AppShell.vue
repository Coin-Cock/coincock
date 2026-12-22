<script setup>
import { tGlobal } from '@/i18n'
import HotkeyRail from '@/components/hotkeys/HotkeyRail.vue'
import PairingCodeModal from '@/components/user/authorization/PairingCodeModal.vue'
import TwoStepVerificationModal from '@/components/user/authorization/TwoStepVerificationModal.vue'
import { finishTwoStepPrompt, twoStepPrompt, updateTwoStepStatus } from '@/services/api/twoStepVerification'
import { activePairingCode } from '@/components/user/authorization/pairingCodeState'
import { useHotkeys } from '@/components/hotkeys/useHotkeys'
import { requestHotkeyPage } from '@/components/hotkeys/hotkeyPages'
import { computed, defineAsyncComponent, inject, nextTick, onBeforeUnmount, onMounted, provide, ref, watch } from 'vue'
import ToastManager from '@/components/shared/ToastManager.vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import LanguageGlobeIcon from '@/components/shared/LanguageGlobeIcon.vue'
import AppSidebar from '@/components/sidebar/AppSidebar.vue'
import MobileNavigation from '@/components/sidebar/MobileNavigation.vue'
import MobileAppHeader from '@/components/sidebar/MobileAppHeader.vue'
import { useMobileLayout } from '@/composables/app/useMobileLayout'
import PageViewHost from '@/layouts/PageViewHost.vue'
import { usePageRefresh } from '@/composables/app/usePageRefresh'
import { confirmDiscardSettings } from '@/composables/settings/settingsUnsavedChanges'
import LogViewer from '@/components/debug/LogViewer.vue'
import EntityLogWindows from '@/components/debug/entityLogs/EntityLogWindows.vue'
import TradingWorkbenchView from '@/views/trading/TradingWorkbenchView.vue'
import { useAlertNotificationRuntime } from '@/components/strategies/alert/notifications/useAlertNotificationRuntime'
import { pendingNoticeJump, requestNoticeJump } from '@/views/guide/notifications/noticeJump'
import { useOfficialNoticePolling } from '@/views/guide/notifications/useOfficialNoticePolling'
import { useSidebarNavigation } from '@/composables/app/useSidebarNavigation'
import { useBaseData } from '@/composables/app/useBaseData'
import { useColorStyleSettings } from '@/composables/app/useColorStyleSettings'
import { useVersionInfo } from '@/composables/app/useVersionInfo'
import { isServerUpdateActive, pollSoftwareUpdate, resetSoftwareUpdate, softwareUpdateJob } from '@/composables/app/useSoftwareUpdate'
import { serverUpdateProgress } from '@/composables/app/systemPowerState'
import { useToast } from '@/composables/shared/useToast'
import { useAuthorizationPresence } from '@/composables/user/useAuthorizationPresence'
import { authorizationState } from '@/services/api/connection'
import {
  FRONTEND_POLLING_KEYS,
  FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'
import { useSystemLogSettings } from '@/composables/app/useSystemLogSettings'
import { useDiscordMonitorLogSettings } from '@/composables/app/useDiscordMonitorLogSettings'
import { useDiscordMonitorRuntimeSettings } from '@/composables/app/useDiscordMonitorRuntimeSettings'
import { useTelegramMonitorLogSettings } from '@/composables/app/useTelegramMonitorLogSettings'
import { useTelegramMonitorRuntimeSettings } from '@/composables/app/useTelegramMonitorRuntimeSettings'
import { useTwitterMonitorLogSettings } from '@/composables/app/useTwitterMonitorLogSettings'
import { useTwitterMonitorRuntimeSettings } from '@/composables/app/useTwitterMonitorRuntimeSettings'
import { ensureHyperliquidHip3CatalogBootstrapped } from '@/composables/tools/useHyperliquidHip3Catalog'
import { getDateTimePartsInAppTimeZone, getAppTimeZoneOffsetLabel } from '@/utils/appDateTime'
import { getAppScrollViewport } from '@/utils/appScrollViewport'
import { isWebsiteDemo } from '@/websiteDemo/mode'
import {
  USAGE_GUIDE_SECTION_ID_CHANGELOG,
  USAGE_GUIDE_SECTION_SWITCH_EVENT,
} from '@/constants/guide/usageGuideSections'
import {
  SETTINGS_GENERAL_CONTROL_ID_LANGUAGE,
  SETTINGS_GENERAL_CONTROL_ID_TIME_ZONE,
  SETTINGS_GENERAL_CONTROL_IDS,
  SETTINGS_GENERAL_CONTROL_OPEN_EVENT,
  SETTINGS_GENERAL_PENDING_CONTROL_STORAGE_KEY,
  SETTINGS_SECTION_ID_GENERAL,
  SETTINGS_SECTION_SWITCH_EVENT,
} from '@/constants/user/settingsSections'
const {
  layoutMode,
  displayPosition,
  displayStyle,
  activeNavId,
  topItems,
  bottomItems,
  cycleLayoutMode,
  selectNav,
  reorderTopItems,
  reorderBottomItems,
} = useSidebarNavigation()
const { mobile, phone, compact: compactMobile, tabletDesktop } = useMobileLayout()
const mobileItems = computed(() => [...topItems.value, ...bottomItems.value])
const compactSectionTarget = ref(null)
const tabletSectionTarget = ref(null)
const mobileStatusTarget = ref(null)
const mobileRestartTarget = ref(null)
const mobileLogTarget = ref(null)
const mobileLogOpen = ref(false)
const showMobileLogs = computed(() => compactMobile.value && mobileLogOpen.value)
const tabletSectionsOpen = ref(false)
const tabletSidebar = ref(null)
const tabletSidebarWidth = ref(48)
if (mobile) {
  provide('mobilePageMenu', {
    target: computed(() => compactMobile.value ? compactSectionTarget.value : tabletSectionTarget.value),
    activePage: activeNavId,
  })
}
watch([tabletDesktop, tabletSidebar], ([enabled, sidebar], _, onCleanup) => {
  if (!enabled || !sidebar?.$el) return
  const element = sidebar.$el
  const measure = () => { tabletSidebarWidth.value = element.getBoundingClientRect().width }
  const observer = new ResizeObserver(measure)
  measure()
  observer.observe(element)
  onCleanup(() => observer.disconnect())
}, { flush: 'post' })
const { addToast } = useToast()
useOfficialNoticePolling((id) => {
  if (!selectNav('usage-guide') || activeNavId.value !== 'usage-guide') return false
  requestNoticeJump(id)
})
watch(activeNavId, (pageId) => {
  if (pageId !== 'usage-guide') pendingNoticeJump.value = null
}, { flush: 'sync' })
const openAuthorizationLogin = inject('openAuthorizationLogin')
onBeforeUnmount(() => finishTwoStepPrompt())
watch(authorizationState, (value) => {
  if (value !== 'authorized') finishTwoStepPrompt()
})
if (!isWebsiteDemo) {
  useAuthorizationPresence(activeNavId, selectNav)
  useAlertNotificationRuntime()
}
const { configuringTask: configuringHotkeyTask, modalOpen: hotkeyModalOpen, resetDraft: resetHotkeyDraft } = useHotkeys()
const navigateHotkeyPage = (page) => selectNav(requestHotkeyPage(page))
const configureHotkeyTask = async () => {
  if (!selectNav('trading-panel')) return
  configuringHotkeyTask.value = true
  await nextTick()
  getAppScrollViewport().scrollTo({ top: 0 })
}
watch([activeNavId, configuringHotkeyTask], ([pageId, configuring]) => {
  if (configuring && pageId !== 'trading-panel') selectNav('trading-panel')
}, { flush: 'sync' })
const refreshActivePage = () => {
  if (activeNavId.value === 'settings' && !confirmDiscardSettings()) return
  if (activeNavId.value === 'usage-guide') pendingNoticeJump.value = null
  const wasConfiguringHotkey = configuringHotkeyTask.value
  window.dispatchEvent(new Event('trade-hotkey-reset'))
  resetHotkeyDraft()
  refreshPage(wasConfiguringHotkey ? 'trading-panel' : activeNavId.value)
}

const {
  systemLogTransportEnabled,
  systemLogWindowEnabled,
  systemLogSettingsReady,
  shouldMountLogViewer,
  ensureSystemLogSettingsLoaded,
} = useSystemLogSettings()
const {
  discordMonitorEnabled,
  discordMonitorRunning,
  discordMonitorRuntimeReady,
  discordMonitorRuntimeLoading,
  ensureDiscordMonitorRuntimeLoaded,
  loadDiscordMonitorRuntime,
} = useDiscordMonitorRuntimeSettings()
const {
  discordMonitorLogTransportEnabled,
  discordMonitorLogWindowEnabled,
  discordMonitorLogSettingsReady,
  shouldMountDiscordMonitorLogViewer,
  ensureDiscordMonitorLogSettingsLoaded,
} = useDiscordMonitorLogSettings()
const {
  telegramMonitorEnabled,
  telegramMonitorRunning,
  telegramMonitorRuntimeReady,
  telegramMonitorRuntimeLoading,
  ensureTelegramMonitorRuntimeLoaded,
  loadTelegramMonitorRuntime,
} = useTelegramMonitorRuntimeSettings()
const {
  telegramMonitorLogTransportEnabled,
  telegramMonitorLogWindowEnabled,
  telegramMonitorLogSettingsReady,
  shouldMountTelegramMonitorLogViewer,
  ensureTelegramMonitorLogSettingsLoaded,
} = useTelegramMonitorLogSettings()
const {
  twitterMonitorEnabled,
  twitterMonitorRunning,
  twitterMonitorRuntimeReady,
  twitterMonitorRuntimeLoading,
  ensureTwitterMonitorRuntimeLoaded,
  loadTwitterMonitorRuntime,
} = useTwitterMonitorRuntimeSettings()
const {
  twitterMonitorLogTransportEnabled,
  twitterMonitorLogWindowEnabled,
  twitterMonitorLogSettingsReady,
  shouldMountTwitterMonitorLogViewer,
  ensureTwitterMonitorLogSettingsLoaded,
} = useTwitterMonitorLogSettings()

const {
  connectionStatus,
  systemPowerState,
  systemPowerLocked,
  handlePowerToggle,
  systemStats,
  standardRestartWaiting,
  restartRequestPending,
  handleStandardRestartService,
  handleInstantRestartService,
  checkHealth,
  toggleTheme,
} = useBaseData()

const RESTART_CLICK_MAX_GAP_MS = 1000
let restartClickCount = 0
let lastRestartClickAt = 0

watch(standardRestartWaiting, () => {
  restartClickCount = 0
  lastRestartClickAt = 0
}, { flush: 'sync' })

const handleRestartClick = (event) => {
  if (!standardRestartWaiting.value) return handleStandardRestartService()

  if (event.timeStamp - lastRestartClickAt > RESTART_CLICK_MAX_GAP_MS) restartClickCount = 0
  lastRestartClickAt = event.timeStamp
  restartClickCount += 1
  if (restartClickCount === 3) {
    restartClickCount = 0
    return handleInstantRestartService()
  }
}

const { versionInfo, loadVersionInfo } = useVersionInfo()
const { ensureColorStyleSettingsLoaded } = useColorStyleSettings()
const bottomBarTimeMs = ref(Date.now())
const bottomBarVersionShowingCurrent = ref(false)
const TELEGRAM_SERVICE_HEALTH_STATUS = Object.freeze({
  CONNECTED: 'connected',
  RECONNECTING: 'reconnecting',
  DISCONNECTED: 'disconnected',
})
const telegramServiceHealthStatus = ref(TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED)
const twitterServiceHealthStatus = ref(TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED)
const discordServiceHealthStatus = ref(TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED)
let healthPollingTimer = null
let telegramHealthPollingTimer = null
let twitterHealthPollingTimer = null
let discordHealthPollingTimer = null
let bottomBarClockTimer = null
let bottomBarVersionTemporaryTimer = null

const AssetsOverviewView = defineAsyncComponent(() => import('@/views/account/AssetsOverviewView.vue'))
const OrderCenterView = defineAsyncComponent(() => import('@/views/order/OrderCenterView.vue'))
const ApiKeysView = defineAsyncComponent(() => import('@/views/account/ApiKeysView.vue'))
const SocialMediaMonitorView = defineAsyncComponent(() => import('@/views/socialMedia/SocialMediaMonitorView.vue'))
const UtilityToolsView = defineAsyncComponent(() => import('@/views/tools/UtilityToolsView.vue'))
const UsageGuideView = defineAsyncComponent(() => import('@/views/guide/UsageGuideView.vue'))
const UserCenterView = defineAsyncComponent(() => import('@/views/user/UserCenterView.vue'))
const SettingsView = defineAsyncComponent(() => import('@/views/user/SettingsView.vue'))

const viewRegistry = Object.freeze({
  'trading-panel': TradingWorkbenchView,
  'assets-overview': AssetsOverviewView,
  'order-center': OrderCenterView,
  'api-keys': ApiKeysView,
  'social-media-monitor': SocialMediaMonitorView,
  'utility-tools': UtilityToolsView,
  'usage-guide': UsageGuideView,
  'user-center': UserCenterView,
  settings: SettingsView,
})

const { pages: pageRefreshStates, refresh: refreshPage, complete: completePageRefresh } = usePageRefresh(Object.keys(viewRegistry))
const activePageRefreshing = computed(() => pageRefreshStates[activeNavId.value]?.refreshing === true)
const handlePageReady = (pageId, revision, error) => {
  if (pageRefreshStates[pageId].revision !== revision) return
  const wasRefreshing = pageRefreshStates[pageId].refreshing
  completePageRefresh(pageId, revision)
  if (wasRefreshing && error) {
    addToast({ preference: 'page_refresh', type: 'error', message: tGlobal('ui.app.text.page_refresh_failed') })
  }
}
const demoLogsVisible = ref(!mobile)
const shouldMountUnifiedLogViewer = computed(() => {
  if (showMobileLogs.value) return true
  if (isWebsiteDemo) return demoLogsVisible.value
  if (!systemLogSettingsReady.value) return false
  if (shouldMountLogViewer.value) return true
  return Boolean(
    (telegramMonitorEnabled.value &&
      telegramMonitorRuntimeReady.value &&
      telegramMonitorLogSettingsReady.value &&
      shouldMountTelegramMonitorLogViewer.value) ||
      (twitterMonitorEnabled.value &&
        twitterMonitorRuntimeReady.value &&
        twitterMonitorLogSettingsReady.value &&
        shouldMountTwitterMonitorLogViewer.value) ||
      (discordMonitorEnabled.value &&
        discordMonitorRuntimeReady.value &&
        discordMonitorLogSettingsReady.value &&
        shouldMountDiscordMonitorLogViewer.value),
  )
})

const handleSidebarSelect = (itemId) => {
  if (itemId === 'theme-toggle') {
    toggleTheme()
    return true
  }
  if (!selectNav(itemId)) return false
  if (tabletDesktop.value) {
    tabletSectionsOpen.value = Boolean(mobileItems.value.find(item => item.id === itemId)?.hasSections)
  }
  return true
}
watch(activeNavId, () => { if (!tabletDesktop.value) tabletSectionsOpen.value = false })

const reconnectingAfterUpdate = inject('reconnectingAfterUpdate')
const displayedConnectionStatus = computed(() => {
  if (authorizationState.value !== 'authorized') {
    if (reconnectingAfterUpdate.value) return 'update_reconnecting'
    return authorizationState.value === 'checking' ? 'connecting' : 'disconnected'
  }
  if (isServerUpdateActive(softwareUpdateJob.value)) return 'updating'
  return ['off', 'shutting_down', 'starting', 'error', 'updating'].includes(systemPowerState.value)
    ? systemPowerState.value
    : connectionStatus.value
})
provide('displayedConnectionStatus', displayedConnectionStatus)
const serverUpdating = computed(() => displayedConnectionStatus.value === 'updating')
const currentUpdateProgress = computed(() => Math.max(
  serverUpdateProgress.value,
  isServerUpdateActive(softwareUpdateJob.value) ? softwareUpdateJob.value.progress : 0,
))
const canOpenAuthorizationLogin = computed(() => !isWebsiteDemo &&
  !['connected', 'updating', 'update_reconnecting'].includes(displayedConnectionStatus.value))
const connectionStatusText = computed(() => {
  if (isWebsiteDemo) return tGlobal('ui.website_demo.status')
  if (serverUpdating.value) return tGlobal('ui.software_update.server_updating')
  if (displayedConnectionStatus.value === 'update_reconnecting') return tGlobal('ui.software_update.reconnecting')
  if (['off', 'shutting_down', 'starting', 'error'].includes(displayedConnectionStatus.value)) {
    return tGlobal(`ui.app.text.power_state_${displayedConnectionStatus.value}`)
  }
  if (displayedConnectionStatus.value === 'connected') return tGlobal('ui.app.text.service_is_connected')
  if (displayedConnectionStatus.value === 'disconnected') return tGlobal('ui.app.text.service_disconnected')
  return tGlobal('ui.app.text.connecting')
})

const guardPoweredOffAction = (event) => {
  if (!systemPowerLocked.value || (event.type !== 'submit' && !event.target.closest('button, input, select, textarea, [role="button"]'))) return
  if (event.target.closest('[data-power-control], [data-notification-center]')) return
  event.preventDefault()
  event.stopImmediatePropagation()
  alert(tGlobal('ui.app.text.power_commands_locked'))
}

const bottomBarServiceStatusRows = computed(() => {
  const rows = []
  if (twitterMonitorEnabled.value) {
    const status = twitterServiceHealthStatus.value
    const statusKey =
      status === TELEGRAM_SERVICE_HEALTH_STATUS.CONNECTED
        ? 'ui.app.text.twitter_service_status_connected'
        : status === TELEGRAM_SERVICE_HEALTH_STATUS.RECONNECTING
          ? 'ui.app.text.twitter_service_status_reconnecting'
          : 'ui.app.text.twitter_service_status_disconnected'
    rows.push({
      id: 'twitter',
      labelKey: 'ui.app.text.twitter_service_status_label',
      statusKey,
      statusClass: `is-${status}`,
    })
  }
  if (discordMonitorEnabled.value) {
    const status = discordServiceHealthStatus.value
    const statusKey =
      status === TELEGRAM_SERVICE_HEALTH_STATUS.CONNECTED
        ? 'ui.app.text.discord_service_status_connected'
        : status === TELEGRAM_SERVICE_HEALTH_STATUS.RECONNECTING
          ? 'ui.app.text.discord_service_status_reconnecting'
          : 'ui.app.text.discord_service_status_disconnected'
    rows.push({
      id: 'discord',
      labelKey: 'ui.app.text.discord_service_status_label',
      statusKey,
      statusClass: `is-${status}`,
    })
  }
  if (telegramMonitorEnabled.value) {
    const status = telegramServiceHealthStatus.value
    const statusKey =
      status === TELEGRAM_SERVICE_HEALTH_STATUS.CONNECTED
        ? 'ui.app.text.telegram_service_status_connected'
        : status === TELEGRAM_SERVICE_HEALTH_STATUS.RECONNECTING
          ? 'ui.app.text.telegram_service_status_reconnecting'
          : 'ui.app.text.telegram_service_status_disconnected'
    rows.push({
      id: 'telegram',
      labelKey: 'ui.app.text.telegram_service_status_label',
      statusKey,
      statusClass: `is-${status}`,
    })
  }
  return rows
})

const cpuUsageText = computed(() => {
  const cpuValue = systemStats.value.cpu
  if (!Number.isFinite(cpuValue)) return '--%'
  return `${Math.max(0, Math.round(cpuValue))}%`
})

const ramUsageText = computed(() => {
  const used = systemStats.value.mem_used
  const total = systemStats.value.mem_total
  if (!Number.isFinite(used) || !Number.isFinite(total) || total <= 0) return '--%'
  return `${Math.max(0, Math.round((used / total) * 100))}%`
})

const isMemoryCritical = computed(
  () => displayedConnectionStatus.value === 'connected' && systemStats.value.mem_critical === true,
)

const bottomBarCurrentDateTimeText = computed(() => {
  const parts = getDateTimePartsInAppTimeZone(bottomBarTimeMs.value)
  if (!parts) return '--'
  return `${String(parts.hour).padStart(2, '0')}:${String(parts.minute).padStart(2, '0')}:${String(parts.second).padStart(2, '0')}`
})

const bottomBarCurrentTimeZoneLabel = computed(() => getAppTimeZoneOffsetLabel(bottomBarTimeMs.value))
const bottomBarVersionText = computed(() => {
  if (bottomBarVersionShowingCurrent.value && versionInfo.value.currentVersionText) {
    return versionInfo.value.currentVersionText
  }
  return versionInfo.value.versionText
})

const scrollToTop = () => {
  getAppScrollViewport().scrollTo({
    top: 0,
    behavior: 'smooth',
  })
}

const copyTextToClipboard = async (text) => {
  if (!text) return false
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text)
    return true
  }

  const textarea = document.createElement('textarea')
  textarea.value = text
  textarea.setAttribute('readonly', '')
  textarea.style.position = 'fixed'
  textarea.style.left = '-9999px'
  textarea.style.top = '-9999px'
  document.body.appendChild(textarea)
  textarea.select()
  const copied = document.execCommand('copy')
  textarea.remove()
  return copied
}

const openUsageGuideChangelog = async () => {
  selectNav('usage-guide')
  await nextTick()
  window.dispatchEvent(
    new CustomEvent(USAGE_GUIDE_SECTION_SWITCH_EVENT, {
      detail: { sectionId: USAGE_GUIDE_SECTION_ID_CHANGELOG },
    }),
  )
}

const handleVersionTextClick = async () => {
  const versionText = bottomBarVersionText.value
  if (versionText) {
    try {
      const copied = await copyTextToClipboard(versionText)
      if (!copied) throw new Error('copy_failed')
      addToast({
        title: tGlobal('ui.app.text.version_text_copy_success_title'),
        message: tGlobal('ui.app.text.version_text_copy_success'),
        type: 'success',
        size: 'small',
      })
    } catch {
      addToast({
        title: tGlobal('ui.app.text.version_text_copy_failed_title'),
        message: tGlobal('ui.app.text.version_text_copy_failed'),
        type: 'warning',
        size: 'small',
      })
    }
  }

  await openUsageGuideChangelog()
}

const stopHealthPolling = () => {
  if (!healthPollingTimer) return
  clearInterval(healthPollingTimer)
  healthPollingTimer = null
}

const stopTelegramHealthPolling = () => {
  if (!telegramHealthPollingTimer) return
  clearInterval(telegramHealthPollingTimer)
  telegramHealthPollingTimer = null
}

const stopTwitterHealthPolling = () => {
  if (!twitterHealthPollingTimer) return
  clearInterval(twitterHealthPollingTimer)
  twitterHealthPollingTimer = null
}

const stopDiscordHealthPolling = () => {
  if (!discordHealthPollingTimer) return
  clearInterval(discordHealthPollingTimer)
  discordHealthPollingTimer = null
}

const stopBottomBarClock = () => {
  if (!bottomBarClockTimer) return
  clearInterval(bottomBarClockTimer)
  bottomBarClockTimer = null
}

const clearBottomBarVersionTemporaryTimer = () => {
  if (!bottomBarVersionTemporaryTimer) return
  clearTimeout(bottomBarVersionTemporaryTimer)
  bottomBarVersionTemporaryTimer = null
}

const stopBottomBarVersionTemporary = () => {
  clearBottomBarVersionTemporaryTimer()
  bottomBarVersionShowingCurrent.value = false
}

const startHealthPolling = () => {
  stopHealthPolling()
  checkHealth()
  healthPollingTimer = setInterval(
    checkHealth,
    getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.HEALTH_CHECK),
  )
}

const pollTelegramServiceHealth = async () => {
  if (!telegramMonitorEnabled.value) {
    telegramServiceHealthStatus.value = TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED
    return
  }

  if (telegramMonitorRuntimeLoading.value) {
    if (telegramServiceHealthStatus.value !== TELEGRAM_SERVICE_HEALTH_STATUS.CONNECTED) {
      telegramServiceHealthStatus.value = TELEGRAM_SERVICE_HEALTH_STATUS.RECONNECTING
    }
    return
  }

  if (telegramServiceHealthStatus.value !== TELEGRAM_SERVICE_HEALTH_STATUS.CONNECTED) {
    telegramServiceHealthStatus.value = TELEGRAM_SERVICE_HEALTH_STATUS.RECONNECTING
  }

  try {
    await loadTelegramMonitorRuntime()
    if (!telegramMonitorEnabled.value) {
      telegramServiceHealthStatus.value = TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED
      return
    }
    telegramServiceHealthStatus.value = telegramMonitorRunning.value
      ? TELEGRAM_SERVICE_HEALTH_STATUS.CONNECTED
      : TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED
  } catch {
    telegramServiceHealthStatus.value = TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED
  }
}

const startTelegramHealthPolling = () => {
  stopTelegramHealthPolling()
  if (!telegramMonitorEnabled.value) {
    telegramServiceHealthStatus.value = TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED
    return
  }

  pollTelegramServiceHealth()
  telegramHealthPollingTimer = setInterval(
    pollTelegramServiceHealth,
    getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.TELEGRAM_HEALTH_CHECK),
  )
}

const pollTwitterServiceHealth = async () => {
  if (!twitterMonitorEnabled.value) {
    twitterServiceHealthStatus.value = TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED
    return
  }

  if (twitterMonitorRuntimeLoading.value) {
    if (twitterServiceHealthStatus.value !== TELEGRAM_SERVICE_HEALTH_STATUS.CONNECTED) {
      twitterServiceHealthStatus.value = TELEGRAM_SERVICE_HEALTH_STATUS.RECONNECTING
    }
    return
  }

  if (twitterServiceHealthStatus.value !== TELEGRAM_SERVICE_HEALTH_STATUS.CONNECTED) {
    twitterServiceHealthStatus.value = TELEGRAM_SERVICE_HEALTH_STATUS.RECONNECTING
  }

  try {
    await loadTwitterMonitorRuntime()
    if (!twitterMonitorEnabled.value) {
      twitterServiceHealthStatus.value = TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED
      return
    }
    twitterServiceHealthStatus.value = twitterMonitorRunning.value
      ? TELEGRAM_SERVICE_HEALTH_STATUS.CONNECTED
      : TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED
  } catch {
    twitterServiceHealthStatus.value = TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED
  }
}

const startTwitterHealthPolling = () => {
  stopTwitterHealthPolling()
  if (!twitterMonitorEnabled.value) {
    twitterServiceHealthStatus.value = TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED
    return
  }

  pollTwitterServiceHealth()
  twitterHealthPollingTimer = setInterval(
    pollTwitterServiceHealth,
    getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.TWITTER_HEALTH_CHECK),
  )
}

const pollDiscordServiceHealth = async () => {
  if (!discordMonitorEnabled.value) {
    discordServiceHealthStatus.value = TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED
    return
  }

  if (discordMonitorRuntimeLoading.value) {
    if (discordServiceHealthStatus.value !== TELEGRAM_SERVICE_HEALTH_STATUS.CONNECTED) {
      discordServiceHealthStatus.value = TELEGRAM_SERVICE_HEALTH_STATUS.RECONNECTING
    }
    return
  }

  if (discordServiceHealthStatus.value !== TELEGRAM_SERVICE_HEALTH_STATUS.CONNECTED) {
    discordServiceHealthStatus.value = TELEGRAM_SERVICE_HEALTH_STATUS.RECONNECTING
  }

  try {
    await loadDiscordMonitorRuntime()
    if (!discordMonitorEnabled.value) {
      discordServiceHealthStatus.value = TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED
      return
    }
    discordServiceHealthStatus.value = discordMonitorRunning.value
      ? TELEGRAM_SERVICE_HEALTH_STATUS.CONNECTED
      : TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED
  } catch {
    discordServiceHealthStatus.value = TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED
  }
}

const startDiscordHealthPolling = () => {
  stopDiscordHealthPolling()
  if (!discordMonitorEnabled.value) {
    discordServiceHealthStatus.value = TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED
    return
  }

  pollDiscordServiceHealth()
  discordHealthPollingTimer = setInterval(
    pollDiscordServiceHealth,
    getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.DISCORD_HEALTH_CHECK),
  )
}

const shouldRestartPollingByKeys = (event, watchedKeys) => {
  const changedKeys = Array.isArray(event?.detail?.changedKeys) ? event.detail.changedKeys : []
  if (!changedKeys.length) return true
  return watchedKeys.some((key) => changedKeys.includes(key))
}

const handleFrontendPollingSettingsUpdated = (event) => {
  if (shouldRestartPollingByKeys(event, [FRONTEND_POLLING_KEYS.HEALTH_CHECK])) {
    startHealthPolling()
  }

  if (shouldRestartPollingByKeys(event, [FRONTEND_POLLING_KEYS.TELEGRAM_HEALTH_CHECK])) {
    startTelegramHealthPolling()
  }

  if (shouldRestartPollingByKeys(event, [FRONTEND_POLLING_KEYS.TWITTER_HEALTH_CHECK])) {
    startTwitterHealthPolling()
  }

  if (shouldRestartPollingByKeys(event, [FRONTEND_POLLING_KEYS.DISCORD_HEALTH_CHECK])) {
    startDiscordHealthPolling()
  }
}

const startBottomBarClock = () => {
  stopBottomBarClock()
  bottomBarTimeMs.value = Date.now()
  bottomBarClockTimer = setInterval(() => {
    bottomBarTimeMs.value = Date.now()
  }, 1000)
}

const handleVersionTextContextMenu = () => {
  if (!versionInfo.value.currentVersionText) return

  clearBottomBarVersionTemporaryTimer()
  bottomBarVersionShowingCurrent.value = true
  bottomBarVersionTemporaryTimer = setTimeout(() => {
    bottomBarVersionShowingCurrent.value = false
    bottomBarVersionTemporaryTimer = null
  }, 2000)
}

const sanitizeGeneralControlId = (rawControlId) =>
  SETTINGS_GENERAL_CONTROL_IDS.includes(rawControlId) ? rawControlId : ''

const persistPendingGeneralControl = (controlId) => {
  if (typeof sessionStorage === 'undefined') return
  const normalizedControlId = sanitizeGeneralControlId(controlId)
  if (!normalizedControlId) return
  sessionStorage.setItem(SETTINGS_GENERAL_PENDING_CONTROL_STORAGE_KEY, normalizedControlId)
}

const openGeneralSettingsControl = async (controlId) => {
  const normalizedControlId = sanitizeGeneralControlId(controlId)
  if (!normalizedControlId) return

  persistPendingGeneralControl(normalizedControlId)
  selectNav('settings')
  window.dispatchEvent(
    new CustomEvent(SETTINGS_SECTION_SWITCH_EVENT, {
      detail: { sectionId: SETTINGS_SECTION_ID_GENERAL },
    }),
  )

  await nextTick()

  window.dispatchEvent(
    new CustomEvent(SETTINGS_GENERAL_CONTROL_OPEN_EVENT, {
      detail: { controlId: normalizedControlId },
    }),
  )
}

watch(
  telegramMonitorEnabled,
  (enabled) => {
    if (enabled) {
      startTelegramHealthPolling()
      return
    }
    stopTelegramHealthPolling()
    telegramServiceHealthStatus.value = TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED
  },
)

watch(
  telegramMonitorRunning,
  (running) => {
    if (!telegramMonitorEnabled.value) return
    telegramServiceHealthStatus.value = running
      ? TELEGRAM_SERVICE_HEALTH_STATUS.CONNECTED
      : TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED
  },
)

watch(
  twitterMonitorEnabled,
  (enabled) => {
    if (enabled) {
      startTwitterHealthPolling()
      return
    }
    stopTwitterHealthPolling()
    twitterServiceHealthStatus.value = TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED
  },
)

watch(
  twitterMonitorRunning,
  (running) => {
    if (!twitterMonitorEnabled.value) return
    twitterServiceHealthStatus.value = running
      ? TELEGRAM_SERVICE_HEALTH_STATUS.CONNECTED
      : TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED
  },
)

watch(
  discordMonitorEnabled,
  (enabled) => {
    if (enabled) {
      startDiscordHealthPolling()
      return
    }
    stopDiscordHealthPolling()
    discordServiceHealthStatus.value = TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED
  },
)

watch(
  discordMonitorRunning,
  (running) => {
    if (!discordMonitorEnabled.value) return
    discordServiceHealthStatus.value = running
      ? TELEGRAM_SERVICE_HEALTH_STATUS.CONNECTED
      : TELEGRAM_SERVICE_HEALTH_STATUS.DISCONNECTED
  },
)

let softwareUpdatePollTimer
watch(authorizationState, (value) => {
  if (value === 'authorized') void pollSoftwareUpdate(loadVersionInfo, { discover: true })
  else if (value === 'unauthenticated' || value === 'revoked') resetSoftwareUpdate()
})

onMounted(() => {
  startBottomBarClock()
  if (isWebsiteDemo) return
  loadVersionInfo().catch(() => {})
  void pollSoftwareUpdate(loadVersionInfo, { discover: true })
  softwareUpdatePollTimer = window.setInterval(() => void pollSoftwareUpdate(loadVersionInfo), 1500)
  startHealthPolling()
  startTelegramHealthPolling()
  startTwitterHealthPolling()
  startDiscordHealthPolling()
  window.addEventListener(FRONTEND_POLLING_SETTINGS_UPDATED_EVENT, handleFrontendPollingSettingsUpdated)
  ensureColorStyleSettingsLoaded().catch(() => {
    // 颜色风格设置读取失败时沿用本地缓存，不阻断主界面
  })
  ensureSystemLogSettingsLoaded().catch(() => {
    // 系统日志设置读取失败时沿用本地状态，不阻断主界面
  })
  ensureTelegramMonitorRuntimeLoaded()
    .then(() => ensureTelegramMonitorLogSettingsLoaded())
    .catch(() => {
      // Telegram 监控日志设置读取失败时沿用默认状态，不阻断主界面
    })
  ensureTwitterMonitorRuntimeLoaded()
    .then(() => ensureTwitterMonitorLogSettingsLoaded())
    .catch(() => {
      // Twitter 监控日志设置读取失败时沿用默认状态，不阻断主界面
    })
  ensureDiscordMonitorRuntimeLoaded()
    .then(() => ensureDiscordMonitorLogSettingsLoaded())
    .catch(() => {
      // Discord 监控日志设置读取失败时沿用默认状态，不阻断主界面
    })
  ensureHyperliquidHip3CatalogBootstrapped().catch(() => {
    // 静默预取失败时保留本地缓存，不打断主界面
  })
})

onBeforeUnmount(() => {
  window.clearInterval(softwareUpdatePollTimer)
  stopHealthPolling()
  stopTelegramHealthPolling()
  stopTwitterHealthPolling()
  stopDiscordHealthPolling()
  stopBottomBarClock()
  stopBottomBarVersionTemporary()
  window.removeEventListener(FRONTEND_POLLING_SETTINGS_UPDATED_EVENT, handleFrontendPollingSettingsUpdated)
})
</script>

<template>
  <div
    class="app-shell"
    :style="tabletDesktop ? { '--tablet-sidebar-width': `${tabletSidebarWidth}px` } : undefined"
    :class="[
      { 'is-power-locked': systemPowerLocked, 'is-hotkey-modal-open': hotkeyModalOpen || activePairingCode },
      `is-sidebar-position-${displayPosition}`,
      `is-sidebar-style-${displayStyle}`,
    ]"
  >
    <MobileAppHeader v-if="compactMobile" :items="mobileItems" :active-page="activeNavId"
      :select-page="handleSidebarSelect" :logs-open="mobileLogOpen"
      :refreshing="activePageRefreshing"
      :inert="Boolean(activePairingCode || hotkeyModalOpen || configuringHotkeyTask)"
      @toggle-logs="mobileLogOpen = !mobileLogOpen"
      @refresh="refreshActivePage">
      <div ref="compactSectionTarget" class="mobile-page-menu-target" />
      <template #status><div ref="mobileStatusTarget" class="mobile-app-status" /></template>
      <template #restart><div ref="mobileRestartTarget" class="mobile-app-restart" /></template>
    </MobileAppHeader>
    <div v-if="compactMobile" v-show="showMobileLogs" id="mobile-app-logs"
      ref="mobileLogTarget" class="mobile-app-logs" />
    <MobileNavigation v-if="!mobile && !configuringHotkeyTask"
      :top-items="topItems" :bottom-items="bottomItems" :active-nav-id="activeNavId"
      :inert="Boolean(activePairingCode || hotkeyModalOpen)" @select="handleSidebarSelect" />
    <AppSidebar
      v-if="!compactMobile && !configuringHotkeyTask"
      ref="tabletSidebar"
      :layout-mode="layoutMode"
      :display-position="displayPosition"
      :display-style="displayStyle"
      :top-items="topItems"
      :bottom-items="bottomItems"
      :active-nav-id="activeNavId"
      @select="handleSidebarSelect"
      @reorder="reorderTopItems"
      @reorder-bottom="reorderBottomItems"
      @toggle="cycleLayoutMode"
    />
    <div v-if="tabletDesktop" v-show="tabletSectionsOpen" ref="tabletSectionTarget"
      class="mobile-page-menu-target mobile-tablet-section-menu"
      @click="$event.target.closest('button') && (tabletSectionsOpen = false)" />

    <main
      v-show="!showMobileLogs"
      class="app-shell__content"
      data-app-scroll-viewport
      :inert="Boolean(activePairingCode)"
      @click.capture="tabletSectionsOpen = false; guardPoweredOffAction($event)"
      @submit.capture="guardPoweredOffAction"
    >
      <template v-for="(view, pageId) in viewRegistry" :key="pageId">
        <div v-show="activeNavId === pageId" :data-active-page="activeNavId === pageId ? '' : null">
          <KeepAlive :key="pageRefreshStates[pageId].revision">
            <PageViewHost
              v-if="activeNavId === pageId || pageRefreshStates[pageId].refreshing"
              :view="view"
              :refreshing="pageRefreshStates[pageId].refreshing"
              :revision="pageRefreshStates[pageId].revision"
              @ready="handlePageReady(pageId, $event.revision, $event.error)"
            />
          </KeepAlive>
        </div>
      </template>
    </main>
    <EntityLogWindows v-if="!systemPowerLocked"
      :visible="activeNavId === 'trading-panel' && !showMobileLogs" />

    <FloatingTooltip
      v-if="!compactMobile"
      :placement="displayPosition === 'right' ? 'right' : 'left'"
      align="center"
      :trigger-class="['app-shell__page-refresh', { 'is-refreshing': activePageRefreshing }]"
      tooltip-class="app-shell-bottom-floating-tooltip"
    >
      <button
        class="icon-circle-btn"
        type="button"
        :disabled="activePageRefreshing"
        :aria-busy="activePageRefreshing"
        :aria-label="$t('ui.app.text.page_refresh')"
        @click="refreshActivePage"
      >
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M21 12C21 16.9706 16.9706 21 12 21C9.69494 21 7.59227 20.1334 6 18.7083L3 16M3 12C3 7.02944 7.02944 3 12 3C14.3051 3 16.4077 3.86656 18 5.29168L21 8M3 21V16M3 16H8M21 3V8M21 8H16" />
        </svg>
      </button>
      <template #content>
        <span class="tt-desc">{{ $t(activePageRefreshing ? 'ui.app.text.page_refreshing' : 'ui.app.text.page_refresh') }}</span>
      </template>
    </FloatingTooltip>

    <FloatingTooltip
      v-if="!compactMobile"
      :placement="displayPosition === 'right' ? 'right' : 'left'"
      align="center"
      trigger-class="app-shell__scroll-top"
      tooltip-class="app-shell-bottom-floating-tooltip"
    >
      <button class="icon-circle-btn" type="button" :aria-label="$t('ui.app.text.back_to_top')" @click="scrollToTop">
        <svg
          xmlns="http://www.w3.org/2000/svg"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <line x1="12" y1="19" x2="12" y2="5"></line>
          <polyline points="5 12 12 5 19 12"></polyline>
        </svg>
      </button>
      <template #content>
        <span class="tt-desc">{{ $t('ui.app.text.back_to_top') }}</span>
      </template>
    </FloatingTooltip>

    <div v-show="!compactMobile" class="app-shell__bottom-bar" :inert="Boolean(activePairingCode)">
      <Teleport :to="mobileStatusTarget || 'body'" :disabled="!compactMobile || !mobileStatusTarget">
      <FloatingTooltip
        :trigger-tag="canOpenAuthorizationLogin ? 'button' : 'div'"
        :trigger-class="['app-shell__status-light-wrapper', displayedConnectionStatus]"
        :type="canOpenAuthorizationLogin ? 'button' : undefined"
        :aria-label="canOpenAuthorizationLogin ? `${connectionStatusText} · ${$t('ui.authorization.open_login')}` : undefined"
        placement="top"
        align="start"
        :tooltip-class="serverUpdating
          ? 'app-shell-bottom-floating-tooltip app-shell-restart-floating-tooltip'
          : 'app-shell-bottom-floating-tooltip'"
        :tabindex="serverUpdating ? 0 : undefined"
        :show-delay="1000"
        @click="canOpenAuthorizationLogin && openAuthorizationLogin()"
      >
        <span class="app-shell__status-light" aria-hidden="true"></span>
        <span class="app-shell__status-text">{{ connectionStatusText }}</span>
        <template v-if="serverUpdating">
          <span
            class="software-update-progress"
            role="progressbar"
            :aria-label="$t('ui.software_update.server_updating')"
            :aria-valuenow="currentUpdateProgress"
            :style="{ '--update-progress': `${currentUpdateProgress}%` }"
          ><span class="software-update-progress__fill"></span></span>
          <span class="app-shell__status-text app-shell__update-percentage" aria-hidden="true">{{ currentUpdateProgress }}%</span>
        </template>
        <template #content>
          <template v-if="serverUpdating">
            <div>{{ $t('ui.software_update.progress_tip_wait') }}</div>
            <i18n-t
              keypath="ui.software_update.progress_tip_logs"
              tag="div"
              class="app-shell__power-tooltip-paragraph"
              scope="global"
            >
              <template #ssh><code>{{ $t('ui.software_update.ssh_command') }}</code></template>
              <template #journal><code>{{ $t('ui.software_update.journal_command') }}</code></template>
            </i18n-t>
          </template>
          <template v-else>
            <div class="app-shell__status-tooltip-line">
              <span class="app-shell__status-tooltip-label">{{ $t('ui.app.text.system_cpu_recent_average') }}</span>
              <span class="app-shell__status-tooltip-value">{{ cpuUsageText }}</span>
            </div>
            <div class="app-shell__status-tooltip-line">
              <span class="app-shell__status-tooltip-label">{{ $t('ui.app.text.system_ram_recent_average') }}</span>
              <span class="app-shell__status-tooltip-value">{{ ramUsageText }}</span>
            </div>
            <div v-if="isMemoryCritical" class="app-shell__status-tooltip-line">
              <span class="app-shell__status-tooltip-value is-disconnected">
                {{ $t('ui.app.text.system_ram_critical_warning') }}
              </span>
            </div>
            <template v-if="bottomBarServiceStatusRows.length">
              <div class="app-shell__status-tooltip-divider"></div>
              <div
                v-for="row in bottomBarServiceStatusRows"
                :key="row.id"
                class="app-shell__status-tooltip-line"
              >
                <span class="app-shell__status-tooltip-label">
                  {{ row.label || $t(row.labelKey) }} :
                </span>
                <span class="app-shell__status-tooltip-value" :class="row.statusClass">
                  {{ $t(row.statusKey) }}
                </span>
              </div>
            </template>
          </template>
        </template>
      </FloatingTooltip>
      </Teleport>

      <FloatingTooltip
        v-if="!compactMobile && bottomBarVersionText"
        trigger-tag="div"
        trigger-class="app-shell__version-wrapper"
        placement="top"
        align="start"
        tooltip-class="app-shell-bottom-floating-tooltip app-shell-version-floating-tooltip"
      >
        <button
          class="app-shell__version-text"
          type="button"
          :aria-label="$t('ui.app.text.version_text_click_title')"
          @click="handleVersionTextClick"
          @contextmenu.prevent="handleVersionTextContextMenu"
        >
          {{ bottomBarVersionText }}
        </button>
        <template #content>
          <div class="app-shell__restart-tooltip-title">
            {{ $t('ui.app.text.version_text_click_title') }}
          </div>
        </template>
      </FloatingTooltip>

      <div class="app-shell__restart-actions">
        <button
          v-if="!compactMobile && isWebsiteDemo"
          class="app-shell__quick-settings-btn"
          type="button"
          :aria-pressed="demoLogsVisible"
          @click="demoLogsVisible = !demoLogsVisible"
        >
          {{ $t('ui.website_demo.logs') }}
        </button>
        <FloatingTooltip v-if="!compactMobile" placement="top" align="end" tooltip-class="app-shell-bottom-floating-tooltip">
          <button
            class="app-shell__quick-settings-btn app-shell__quick-settings-btn--time"
            type="button"
            :aria-label="$t('ui.app.text.bottom_bar_open_timezone_settings')"
            @click="openGeneralSettingsControl(SETTINGS_GENERAL_CONTROL_ID_TIME_ZONE)"
          >
            <span class="app-shell__quick-settings-time">
              {{ bottomBarCurrentDateTimeText }}
            </span>
            <span class="app-shell__quick-settings-timezone">
              {{ bottomBarCurrentTimeZoneLabel }}
            </span>
          </button>
          <template #content>
            <span class="tt-desc">{{ $t('ui.app.text.bottom_bar_open_timezone_settings') }}</span>
          </template>
        </FloatingTooltip>

        <FloatingTooltip v-if="!compactMobile" placement="top" align="end" tooltip-class="app-shell-bottom-floating-tooltip">
          <button
            class="app-shell__quick-settings-btn app-shell__quick-settings-btn--language"
            type="button"
            :aria-label="$t('ui.app.text.bottom_bar_open_language_settings')"
            @click="openGeneralSettingsControl(SETTINGS_GENERAL_CONTROL_ID_LANGUAGE)"
          >
            <LanguageGlobeIcon />
          </button>
          <template #content>
            <span class="tt-desc">{{ $t('ui.app.text.bottom_bar_open_language_settings') }}</span>
          </template>
        </FloatingTooltip>

        <Teleport :to="mobileRestartTarget || 'body'" :disabled="!compactMobile || !mobileRestartTarget">
        <FloatingTooltip v-if="!isWebsiteDemo || compactMobile" :placement="compactMobile ? 'bottom' : 'top'"
          align="end" tooltip-class="app-shell-bottom-floating-tooltip app-shell-restart-floating-tooltip">
          <button
            class="app-shell__restart-btn app-shell__restart-btn--standard"
            :class="{ 'is-waiting': compactMobile && standardRestartWaiting }"
            type="button"
            :aria-label="$t('ui.app.text.restart_service_standard')"
            :disabled="isWebsiteDemo || serverUpdating || restartRequestPending || (systemPowerLocked && systemPowerState !== 'off')"
            @click="handleRestartClick"
          >
            <svg viewBox="0 0 16 16" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
              <g transform="translate(16 0) scale(-1 1)">
                <path
                  d="m 8 0 c -0.550781 0 -1 0.449219 -1 1 v 5 c 0 0.550781 0.449219 1 1 1 s 1 -0.449219 1 -1 v -5 c 0 -0.550781 -0.449219 -1 -1 -1 z m -7 1 l 2.050781 2.050781 c -2.117187 2.117188 -2.652343 5.355469 -1.332031 8.039063 c 1.324219 2.683594 4.214844 4.238281 7.179688 3.851562 c 2.96875 -0.386718 5.367187 -2.625 5.960937 -5.554687 c 0.59375 -2.933594 -0.75 -5.929688 -3.335937 -7.433594 c -0.476563 -0.28125 -1.089844 -0.117187 -1.367188 0.359375 s -0.117188 1.089844 0.359375 1.367188 c 1.851563 1.078124 2.808594 3.207031 2.382813 5.3125 c -0.421876 2.101562 -2.128907 3.691406 -4.253907 3.96875 c -2.128906 0.273437 -4.183593 -0.828126 -5.128906 -2.753907 s -0.566406 -4.226562 0.949219 -5.742187 l 1.535156 1.535156 v -4.003906 c 0 -0.519532 -0.449219 -0.996094 -1 -0.996094 z m 0 0"
                  fill="currentColor"
                />
              </g>
            </svg>
          </button>
          <template #content>
            <div class="app-shell__restart-tooltip-title">
              {{ $t('ui.app.text.restart_service_standard') }}
            </div>
            <div v-if="systemPowerState === 'off'">{{ $t('ui.app.text.power_restart_wake') }}</div>
            <template v-else>
              <div>{{ $t('ui.app.text.standard_restart_wait_all_tasks_plans_canceled') }}</div>
              <div class="app-shell__power-tooltip-paragraph">
                <i18n-t keypath="ui.app.text.standard_restart_waiting_can_switch_to_instant" tag="div" scope="global">
                  <template #forceRestart>
                    <span class="app-shell__power-tooltip-warning">{{ $t('ui.app.text.restart_service_instant') }}</span>
                  </template>
                </i18n-t>
                <div class="app-shell__power-tooltip-warning app-shell__power-tooltip-lines">
                  {{ $t('ui.app.text.instant_restart_can_take_over_standard_restart') }}
                </div>
              </div>
              <i18n-t
                keypath="ui.app.text.standard_restart_description"
                tag="div"
                class="app-shell__power-tooltip-explanation app-shell__power-tooltip-lines"
                scope="global"
              >
                <template #serviceUser>
                  <code>{{ $t('ui.app.text.standard_restart_service_user') }}</code>
                </template>
              </i18n-t>
            </template>
          </template>
        </FloatingTooltip>
        </Teleport>
        <FloatingTooltip v-if="!compactMobile && !isWebsiteDemo" placement="top" align="end" tooltip-class="app-shell-bottom-floating-tooltip app-shell-restart-floating-tooltip">
          <button
            class="app-shell__restart-btn app-shell__power-btn"
            :class="{ 'is-off': systemPowerState === 'off' }"
            type="button"
            :disabled="serverUpdating || !['on', 'off'].includes(systemPowerState)"
            :aria-label="$t(systemPowerState === 'off' ? 'ui.app.text.power_on' : 'ui.app.text.power_off')"
            @click="handlePowerToggle"
          >
            <svg fill="currentColor" viewBox="-2 0 19 19" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
              <path d="M7.498 17.1a7.128 7.128 0 0 1-.98-.068 7.455 7.455 0 0 1-1.795-.483 7.26 7.26 0 0 1-3.028-2.332A7.188 7.188 0 0 1 .73 12.52a7.304 7.304 0 0 1 .972-7.128 7.221 7.221 0 0 1 1.387-1.385 1.03 1.03 0 0 1 1.247 1.638 5.176 5.176 0 0 0-.993.989 5.313 5.313 0 0 0-.678 1.181 5.23 5.23 0 0 0-.348 1.292 5.22 5.22 0 0 0 .326 2.653 5.139 5.139 0 0 0 .69 1.212 5.205 5.205 0 0 0 .992.996 5.257 5.257 0 0 0 1.178.677 5.37 5.37 0 0 0 1.297.35 5.075 5.075 0 0 0 1.332.008 5.406 5.406 0 0 0 1.32-.343 5.289 5.289 0 0 0 2.211-1.682 5.18 5.18 0 0 0 1.02-2.465 5.2 5.2 0 0 0 .01-1.336 5.315 5.315 0 0 0-.343-1.318 5.195 5.195 0 0 0-.695-1.222 5.134 5.134 0 0 0-.987-.989 1.03 1.03 0 1 1 1.24-1.643 7.186 7.186 0 0 1 1.384 1.386 7.259 7.259 0 0 1 .97 1.706 7.413 7.413 0 0 1 .473 1.827 7.296 7.296 0 0 1-4.522 7.65 7.476 7.476 0 0 1-1.825.471 7.203 7.203 0 0 1-.89.056zM7.5 9.613a1.03 1.03 0 0 1-1.03-1.029V2.522a1.03 1.03 0 0 1 2.06 0v6.062a1.03 1.03 0 0 1-1.03 1.03z" />
            </svg>
          </button>
          <template #content>
            <div class="app-shell__restart-tooltip-title">
              {{ $t(systemPowerState === 'off' ? 'ui.app.text.power_on' : 'ui.app.text.power_off') }}
            </div>
            <template v-if="systemPowerState !== 'off'">
              <div class="app-shell__power-tooltip-paragraph app-shell__power-tooltip-lines">
                {{ $t('ui.app.text.power_off_description') }}
              </div>
              <div class="app-shell__power-tooltip-paragraph">
                {{ $t('ui.app.text.power_off_restart_comparison') }}
              </div>
              <div class="app-shell__power-tooltip-paragraph app-shell__power-tooltip-muted">
                {{ $t('ui.app.text.power_off_usage_note') }}
              </div>
            </template>
          </template>
        </FloatingTooltip>
      </div>
    </div>

    <HotkeyRail v-if="!phone" :navigate="navigateHotkeyPage" @configure-task="configureHotkeyTask" />
    <PairingCodeModal />
    <TwoStepVerificationModal
      v-if="twoStepPrompt"
      mode="approve"
      :action="twoStepPrompt.action"
      @verified="finishTwoStepPrompt(true)"
      @status="updateTwoStepStatus"
      @close="finishTwoStepPrompt()"
    />
    <ToastManager />
    <Teleport :to="mobileLogTarget || 'body'" :disabled="!compactMobile || !mobileLogTarget">
    <LogViewer
      v-if="shouldMountUnifiedLogViewer"
      :inline="compactMobile"
      :inline-open="mobileLogOpen"
      :connectionStatus="displayedConnectionStatus"
      :window-enabled="compactMobile || isWebsiteDemo || systemLogWindowEnabled"
      :transport-enabled="!isWebsiteDemo && systemLogTransportEnabled"
      :telegram-enabled="isWebsiteDemo || telegramMonitorEnabled"
      :telegram-window-enabled="isWebsiteDemo || telegramMonitorLogWindowEnabled"
      :telegram-transport-enabled="telegramMonitorLogTransportEnabled"
      :twitter-enabled="twitterMonitorEnabled"
      :twitter-window-enabled="twitterMonitorLogWindowEnabled"
      :twitter-transport-enabled="twitterMonitorLogTransportEnabled"
      :discord-enabled="discordMonitorEnabled"
      :discord-window-enabled="discordMonitorLogWindowEnabled"
      :discord-transport-enabled="discordMonitorLogTransportEnabled"
      @close="compactMobile ? mobileLogOpen = false : demoLogsVisible = false"
    />
    </Teleport>
  </div>
</template>

<style scoped>
:global(body .floating-tooltip.app-shell-bottom-floating-tooltip) {
  min-width: 76px;
  padding: 6px 8px;
  border-radius: 5px;
  background-color: var(--bg-segment);
  border-color: var(--border-color);
  color: var(--text-primary);
  font-size: 11px;
  line-height: 1.35;
  white-space: nowrap;
}

:global(body .floating-tooltip.app-shell-bottom-floating-tooltip .tt-desc) {
  color: inherit;
  font-size: inherit;
}

:global(body .floating-tooltip.app-shell-version-floating-tooltip) {
  min-width: 0;
  max-width: min(240px, calc(100vw - 16px));
}

:global(.app-shell-version-floating-tooltip .app-shell__restart-tooltip-title) {
  margin-bottom: 0;
}

:global(body .floating-tooltip.app-shell-restart-floating-tooltip) {
  min-width: 168px;
  max-width: min(480px, calc(100vw - 16px));
  white-space: normal;
}

.app-shell {
  min-height: 100vh;
  background: var(--bg-body);
  --app-shell-bottom-bar-height: 27px;
  --app-shell-content-inline-padding: 16px;
  --app-sidebar-left-inset: 12px;
  --app-sidebar-compact-width: 48px;
  --app-sidebar-expanded-min-width: 150px;
}

.app-shell__content {
  display: flow-root;
  min-height: 100vh;
  padding: 0 var(--app-shell-content-inline-padding) calc(var(--app-shell-bottom-bar-height) + 20px);
}

:is(.is-desktop-client, .is-tablet-desktop-layout) .app-shell {
  position: relative;
  display: grid;
  grid-template: minmax(0, 1fr) auto / minmax(0, 1fr);
  min-height: 0;
  margin-right: var(--tauri-global-scrollbar-width);
}

:is(.is-desktop-client, .is-tablet-desktop-layout) .app-shell__content {
  grid-row: 1;
  padding-bottom: 20px;
  /* 全局滚动槽伸到页面右侧，滚动区的可用宽度与页面外框一致。 */
  margin-right: calc(-1 * var(--tauri-global-scrollbar-width));
}

@media (width > 720px) {
  .app-sidebar.is-expanded.is-position-left + .app-shell__content :deep(.main-layout) {
    margin-left: max(
      calc((100% - var(--layout-main-width)) / 2),
      calc(
        var(--app-sidebar-left-inset) + var(--app-sidebar-expanded-min-width) +
        var(--layout-main-gap) + var(--app-sidebar-page-menu-space, 0px) -
        var(--app-shell-content-inline-padding) -
        var(--layout-main-side-padding)
      )
    );
  }
}

@media (width > 900px) {
  :global(.app-shell:has(> .app-shell__content > [data-active-page] > .layout-docked-aside)) {
    --app-sidebar-page-menu-space: calc(var(--layout-docked-aside-width) + var(--layout-docked-aside-gap));
  }

  .app-shell__content :deep(.layout-docked-aside) {
    margin-left: max(
      calc((100% - var(--layout-main-width)) / 2),
      var(--app-sidebar-page-menu-space, 0px)
    );
  }

  .app-sidebar.is-position-right.is-expanded + .app-shell__content :deep(.layout-docked-aside) {
    margin-right: calc(
      var(--app-sidebar-left-inset) + var(--app-sidebar-expanded-min-width) +
      var(--layout-main-gap) - var(--app-shell-content-inline-padding) -
      var(--layout-main-side-padding)
    );
  }

  .app-sidebar.is-position-left:is(.is-collapsed, .is-compact) + .app-shell__content :deep(.layout-docked-aside) {
    margin-left: max(
      calc((100% - var(--layout-main-width)) / 2),
      calc(
        var(--app-sidebar-left-inset) + var(--app-sidebar-compact-width) +
        var(--layout-main-gap) + var(--app-sidebar-page-menu-space, 0px) -
        var(--app-shell-content-inline-padding) - var(--layout-main-side-padding)
      )
    );
  }
}

.is-hotkey-modal-open :deep(.app-sidebar) { z-index: 10101; }

.app-shell__scroll-top,
.app-shell__page-refresh {
  position: fixed;
  right: 10px;
  bottom: calc(var(--app-shell-bottom-bar-height) + 10px);
  z-index: 3900;
  margin: 0 !important;
}

:is(.is-desktop-client, .is-tablet-desktop-layout) .app-shell__scroll-top,
:is(.is-desktop-client, .is-tablet-desktop-layout) .app-shell__page-refresh {
  position: absolute;
}

.app-shell__page-refresh {
  bottom: calc(var(--app-shell-bottom-bar-height) + 52px);
}

.app-shell__page-refresh.is-refreshing {
  cursor: not-allowed;
}

.app-shell__page-refresh.is-refreshing button {
  pointer-events: none;
}

.app-shell.is-sidebar-position-right .app-shell__scroll-top,
.app-shell.is-sidebar-position-right .app-shell__page-refresh {
  left: 10px;
  right: auto;
}

.app-shell__bottom-bar {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 10020;
  display: flex;
  align-items: center;
  height: var(--app-shell-bottom-bar-height);
  padding: 0 12px;
  background: var(--bg-body);
}

:is(.is-desktop-client, .is-tablet-desktop-layout) .app-shell__bottom-bar {
  position: relative;
  grid-row: 2;
}

.is-mobile-client .app-shell__bottom-bar {
  box-sizing: border-box;
  height: calc(var(--app-shell-bottom-bar-height) + env(safe-area-inset-bottom));
  padding: 0 max(12px, env(safe-area-inset-right)) env(safe-area-inset-bottom)
    max(12px, env(safe-area-inset-left));
}

.app-shell__bottom-bar::before {
  content: '';
  position: absolute;
  top: 0;
  left: 10px;
  right: 10px;
  height: 3px;
  border-radius: 999px;
  background: var(--app-shell-bottom-divider-color);
  pointer-events: none;
}

.app-shell__status-light-wrapper {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 4px;
  height: 100%;
  transform: translateY(1.5px);
  cursor: help;
}

button.app-shell__status-light-wrapper {
  padding: 0;
  border: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  cursor: pointer;
}

.app-shell__status-light {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  animation: app-shell-status-flow 2.8s ease-in-out infinite;
  transition:
    background-color 0.3s ease,
    box-shadow 0.3s ease;
}

@keyframes app-shell-status-flow {
  0%, 100% { filter: hue-rotate(-12deg) brightness(0.95); transform: scale(0.94); }
  50% { filter: hue-rotate(18deg) brightness(1.35); transform: scale(1.16); }
}

.app-shell.is-power-locked :deep(.account-header .account-selector-group),
.app-shell.is-power-locked :deep(.account-selector-group:has(.account-radio-label)),
.app-shell.is-power-locked :deep(.telegram-monitor-account-selector),
.app-shell.is-power-locked :deep(.twitter-monitor-account-selector),
.app-shell.is-power-locked :deep(.discord-monitor-account-selector) { display: none; }

.app-shell__status-light-wrapper.connected .app-shell__status-light {
  background-color: var(--app-shell-status-connected-color);
  box-shadow: 0 0 6px var(--app-shell-status-connected-color);
}

.app-shell__status-light-wrapper.disconnected .app-shell__status-light {
  background-color: var(--app-shell-status-disconnected-color);
  box-shadow: 0 0 6px var(--app-shell-status-disconnected-color);
}

.app-shell__status-light-wrapper.connecting .app-shell__status-light {
  background-color: var(--accent-gold);
  box-shadow: 0 0 6px var(--accent-gold);
}

.app-shell__status-text {
  display: flex;
  align-items: center;
  height: 100%;
  font-size: 12px;
  line-height: 1;
  font-weight: 400;
  letter-spacing: 0;
  white-space: nowrap;
  color: var(--text-secondary);
}

.app-shell__status-light-wrapper:is(.updating, .update_reconnecting) .app-shell__status-light {
  background-color: var(--accent-gold);
}

.app-shell__update-percentage {
  min-width: 4ch;
  font-variant-numeric: tabular-nums;
}

.app-shell__version-wrapper {
  position: relative;
  display: inline-flex;
  align-items: center;
  min-width: 0;
  max-width: min(360px, 38vw);
  height: 100%;
  margin-left: 24px;
  transform: translateY(1.5px);
}

.app-shell__version-text {
  display: inline-flex;
  align-items: center;
  justify-content: flex-start;
  min-width: 0;
  width: 100%;
  height: 100%;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-tertiary);
  font-size: 12px;
  line-height: 1;
  font-weight: 400;
  letter-spacing: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  cursor: pointer;
  transition:
    color 0.18s ease,
    font-weight 0.18s ease;
}

.app-shell__version-text:hover,
.app-shell__version-text:focus-visible {
  color: var(--text-primary);
  font-weight: 700;
  outline: none;
}

.app-shell__status-tooltip-line + .app-shell__status-tooltip-line {
  margin-top: 2px;
}

.app-shell__status-tooltip-divider {
  height: 1px;
  margin: 7px 0 6px;
  background: linear-gradient(
    90deg,
    transparent,
    color-mix(in srgb, var(--accent-gold) 68%, transparent),
    color-mix(in srgb, var(--accent-green) 58%, transparent),
    transparent
  );
}

.app-shell__status-tooltip-line {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.app-shell__status-tooltip-label {
  text-align: left;
}

.app-shell__status-tooltip-value {
  min-width: 32px;
  text-align: right;
}

.app-shell__status-tooltip-value.is-connected {
  color: var(--accent-green);
}

.app-shell__status-tooltip-value.is-reconnecting {
  color: var(--accent-gold);
}

.app-shell__status-tooltip-value.is-disconnected {
  color: var(--accent-red);
}

.app-shell__status-light-wrapper.connected .app-shell__status-text {
  color: var(--app-shell-status-connected-color);
}

.app-shell__status-light-wrapper.disconnected .app-shell__status-text {
  color: var(--app-shell-status-disconnected-color);
}

.app-shell__status-light-wrapper.connecting .app-shell__status-text {
  color: var(--accent-gold);
}

.app-shell__restart-actions {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 10px;
}

.app-shell__quick-settings-btn {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 16px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  transition: color 0.2s ease;
}

.app-shell__quick-settings-btn:hover {
  color: var(--text-primary);
}

.app-shell__quick-settings-btn--time {
  min-width: 0;
  justify-content: flex-start;
  transform: translateY(1px);
}

.app-shell__quick-settings-time,
.app-shell__quick-settings-timezone {
  font-size: 12px;
  line-height: 1;
  color: inherit;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.app-shell__quick-settings-btn--language {
  width: 18px;
}

.app-shell__quick-settings-btn--language svg {
  width: 16px;
  height: 16px;
  display: block;
}

.app-shell__restart-btn {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 16px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  transition: color 0.2s ease;
  z-index: 1;
}

.app-shell__restart-btn:hover {
  color: var(--text-primary);
}

.app-shell__restart-btn--standard:hover {
  color: var(--accent-green);
}

.app-shell__power-btn:hover { color: var(--accent-red); }
.app-shell__power-btn.is-off:hover { color: var(--accent-green); }
.app-shell__restart-btn:disabled { opacity: 0.4; cursor: default; color: var(--text-secondary); }
.app-shell__status-light-wrapper.off .app-shell__status-light {
  background: #f472b6;
  box-shadow: 0 0 6px #f472b6;
}
.app-shell__status-light-wrapper.off .app-shell__status-text { color: #f472b6; }
:global([data-theme='light'] .app-shell__status-light-wrapper.off .app-shell__status-light) {
  background: #be185d;
  box-shadow: 0 0 6px #be185d;
}
:global([data-theme='light'] .app-shell__status-light-wrapper.off .app-shell__status-text) { color: #be185d; }
.app-shell__status-light-wrapper.shutting_down .app-shell__status-light,
.app-shell__status-light-wrapper.starting .app-shell__status-light,
.app-shell__status-light-wrapper.error .app-shell__status-light { background: var(--accent-gold); }

.app-shell__restart-btn svg {
  width: 12px;
  height: 12px;
  display: block;
}

.mobile-app-restart {
  display: flex;
  flex: none;
  align-items: center;
}

.mobile-app-restart .app-shell__restart-btn {
  width: 32px;
  height: 33px;
  touch-action: manipulation;
  color: var(--text-tertiary);
}

.mobile-app-restart .app-shell__restart-btn:not(:disabled):is(.is-waiting, :active) {
  color: var(--accent-gold);
}

.mobile-app-restart .app-shell__restart-btn svg {
  width: 17px;
  height: 17px;
}

.app-shell__restart-tooltip-title {
  margin-bottom: 3px;
  font-weight: 600;
}

.app-shell__power-tooltip-paragraph {
  margin-top: 1lh;
}

.app-shell__power-tooltip-explanation {
  margin-top: 2lh;
}

.app-shell__power-tooltip-lines {
  white-space: pre-line;
}

.app-shell__power-tooltip-warning {
  color: color-mix(in srgb, var(--accent-red) 78%, var(--text-primary));
}

.app-shell__power-tooltip-muted {
  color: var(--tooltip-text-secondary);
}

@media (max-width: 900px) {
  .app-shell {
    --app-sidebar-expanded-min-width: 172px;
  }

  .app-shell__quick-settings-btn--time {
    min-width: 0;
  }
}
</style>
