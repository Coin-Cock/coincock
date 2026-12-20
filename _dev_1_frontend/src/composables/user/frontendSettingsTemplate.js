import { useHotkeys } from '@/components/hotkeys/useHotkeys'
import { normalizeHotkeySettings } from '@/components/hotkeys/hotkeyRules'
import { SIDEBAR_STARTUP_TARGET_LAST_ACTIVE } from '@/constants/app/sidebarNavigation'
import {
  applySidebarNavigationSettings,
  normalizeSidebarNavigationSettings,
  readSidebarNavigationSettings,
} from '@/composables/app/useSidebarNavigation'
import { normalizeSidebarNavVisibility, useSidebarVisibilitySettings } from '@/composables/app/useSidebarVisibilitySettings'
import { normalizeSidebarStartupTarget, useSidebarStartupSettings } from '@/composables/app/useSidebarStartupSettings'
import { normalizeFrontendPollingOverrides, useFrontendPollingSettings } from '@/composables/app/useFrontendPollingSettings'
import { normalizeLogViewerFilters, useLogViewerFilterSettings } from '@/composables/app/useLogViewerFilterSettings'
import { normalizeTimeZone, useLocaleTimeZoneSettings } from '@/composables/app/useLocaleTimeZoneSettings'
import { useSystemLogSettings } from '@/composables/app/useSystemLogSettings'
import { useDiscordMonitorLogSettings } from '@/composables/app/useDiscordMonitorLogSettings'
import { useTelegramMonitorLogSettings } from '@/composables/app/useTelegramMonitorLogSettings'
import {
  normalizeNoticePopupPriorities, noticePopupPriorities, setNoticePopupPriorities,
} from '@/views/guide/notifications/noticePopupPreferences'
import {
  normalizeDraggableTabOrder,
  readDraggableTabOrder,
  saveDraggableTabOrder,
} from '@/composables/shared/useDraggableTabs'
import { resolveLocale } from '@/i18n'
import {
  PLAN_TAB_ORDER_STORAGE_KEY,
  STRATEGY_TAB_ORDER_STORAGE_KEY,
  TRADING_PANEL_MAIN_PLAN_ORDER,
  TRADING_PANEL_MAIN_STRATEGY_ORDER,
} from './useTradingPanelTabCustomNames'
import { bindPreference, createPreferenceSnapshot } from './settingsPreferenceSnapshot'
import { useTradingPanelPreferenceTemplate } from './tradingPanelPreferenceTemplate'

const bindTabOrder = (storageKey, defaults) => ({
  normalize: (value) => normalizeDraggableTabOrder(value, defaults),
  read: () => readDraggableTabOrder(storageKey, defaults),
  apply: (value) => saveDraggableTabOrder(storageKey, value, defaults),
})

const logWindowEnabled = (value) => typeof value === 'boolean' ? value : true

export function useFrontendSettingsTemplate() {
  const hotkeys = useHotkeys()
  const visibility = useSidebarVisibilitySettings()
  const startup = useSidebarStartupSettings()
  const polling = useFrontendPollingSettings()
  const logs = useLogViewerFilterSettings()
  const locale = useLocaleTimeZoneSettings()
  const systemLog = useSystemLogSettings()
  const discordLog = useDiscordMonitorLogSettings()
  const telegramLog = useTelegramMonitorLogSettings()
  const panel = useTradingPanelPreferenceTemplate()
  const tabOrders = createPreferenceSnapshot({
    strategy: bindTabOrder(STRATEGY_TAB_ORDER_STORAGE_KEY, TRADING_PANEL_MAIN_STRATEGY_ORDER),
    plan: bindTabOrder(PLAN_TAB_ORDER_STORAGE_KEY, TRADING_PANEL_MAIN_PLAN_ORDER),
  })
  const general = createPreferenceSnapshot({
    hotkeys: { normalize: normalizeHotkeySettings, read: () => hotkeys.settings.value },
    sidebarVisibility: bindPreference(
      visibility.sidebarNavVisibility, normalizeSidebarNavVisibility, visibility.replaceSidebarNavVisibility,
    ),
    sidebarStartupTarget: bindPreference(
      startup.sidebarStartupTarget, normalizeSidebarStartupTarget, startup.setSidebarStartupTarget,
    ),
    frontendPollingOverrides: bindPreference(
      polling.frontendPollingOverrides, normalizeFrontendPollingOverrides, polling.replaceFrontendPollingOverrides,
    ),
    noticePopupPriorities: bindPreference(
      noticePopupPriorities, normalizeNoticePopupPriorities, setNoticePopupPriorities,
    ),
    systemLogWindowEnabled: bindPreference(
      systemLog.systemLogWindowEnabled, logWindowEnabled, systemLog.setSystemLogWindowEnabled,
    ),
    discordMonitorLogWindowEnabled: bindPreference(
      discordLog.discordMonitorLogWindowEnabled, logWindowEnabled, discordLog.setDiscordMonitorLogWindowEnabled,
    ),
    telegramMonitorLogWindowEnabled: bindPreference(
      telegramLog.telegramMonitorLogWindowEnabled, logWindowEnabled, telegramLog.setTelegramMonitorLogWindowEnabled,
    ),
    locale: bindPreference(locale.appLocale, resolveLocale, locale.setAppLocale),
    timeZone: bindPreference(locale.appTimeZone, normalizeTimeZone, locale.setAppTimeZone),
  })
  const snapshot = createPreferenceSnapshot({
    tabOrders: { normalize: tabOrders.normalize, read: tabOrders.capture, apply: tabOrders.apply },
    sidebarNavigation: {
      normalize: normalizeSidebarNavigationSettings,
      read: readSidebarNavigationSettings,
      apply: applySidebarNavigationSettings,
    },
    logViewerFilters: {
      normalize: normalizeLogViewerFilters,
      read: logs.buildLogViewerFilterSnapshot,
      apply: logs.applyLogViewerFilterSettings,
    },
    generalSettings: { normalize: general.normalize, read: general.capture, apply: general.apply },
    panelPreferences: { normalize: panel.normalize, read: panel.capture, apply: panel.apply },
  })

  return {
    ...snapshot,
    defaults: () => snapshot.normalize({
      generalSettings: { sidebarStartupTarget: SIDEBAR_STARTUP_TARGET_LAST_ACTIVE },
    }),
    applyHotkeys: (frontend) => hotkeys.replaceSettings(frontend.generalSettings.hotkeys),
    resetPlanLastConfirmedSubTaskPageMap: panel.resetPlanLastConfirmedSubTaskPageMap,
  }
}
