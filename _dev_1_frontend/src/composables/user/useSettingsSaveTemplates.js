import { useFrontendSettingsTemplate } from './frontendSettingsTemplate'
import { computed, ref } from 'vue'
import api from '@/services/api/client'
import { SETTINGS_SAVE_ITEMS_UPDATED_EVENT } from '@/constants/user/settingsSaveTemplates'
import {
  COLOR_STYLE_DIRECTION_DEFAULT,
  COLOR_STYLE_DIRECTION_OPTIONS,
  COLOR_STYLE_PALETTE_DEFAULT,
  COLOR_STYLE_PALETTE_OPTIONS,
} from '@/constants/app/colorStyle'
import { useColorStyleSettings } from '@/composables/app/useColorStyleSettings'
import { useSystemLogSettings } from '@/composables/app/useSystemLogSettings'
import { DEBUG_MODE_ENABLED_DEFAULT, useDebugSettings } from '@/composables/app/useDebugSettings'
import { DEFAULT_LOG_LANGUAGE, useLogLanguageSettings } from '@/composables/app/useLogLanguageSettings'
import { useDiscordMonitorLogSettings } from '@/composables/app/useDiscordMonitorLogSettings'
import { useDiscordMonitorRuntimeSettings } from '@/composables/app/useDiscordMonitorRuntimeSettings'
import { useTelegramMonitorLogSettings } from '@/composables/app/useTelegramMonitorLogSettings'
import { useTelegramMonitorRuntimeSettings } from '@/composables/app/useTelegramMonitorRuntimeSettings'
import { useLimitChaseSettings } from '@/composables/app/useLimitChaseSettings'
import { useCfSwingAutoOrderHistoryCleanupSettings } from '@/composables/app/useCfSwingAutoOrderHistoryCleanupSettings'
import {
  HISTORY_RECORD_RETENTION_ORDER,
  useHistoryRecordSettings,
} from '@/composables/app/useHistoryRecordSettings'
import { usePositionRuntimeStore } from '@/composables/market/usePositionRuntimeStore'
import { useSubscriptionDataDisplayPreferences } from '@/composables/market/useSubscriptionDataDisplayPreferences'
import { useSubscriptionDataRuntimeStore } from '@/composables/market/useSubscriptionDataRuntimeStore'
import { useMarketRuleDataRuntimeStore } from '@/composables/market/useMarketRuleDataRuntimeStore'
import { reloadToGeneralSettingsPage } from '@/composables/user/useSettingsPageReload'
import {
  TRADING_CARD_PLAN_VIEW_MODE_DEFAULT,
  TRADING_CARD_TASK_VIEW_MODE_DEFAULT,
  TRADING_CARD_TILE_COLUMNS_DEFAULT,
  normalizeTradingCardTileColumns,
  normalizeTradingCardViewMode,
  useTradingCardLayoutSettings,
} from '@/composables/user/useTradingCardLayoutSettings'
import {
  ensureHyperliquidHip3CatalogBootstrapped,
  updateHyperliquidHip3CatalogSettings,
  useHyperliquidHip3Catalog,
} from '@/composables/tools/useHyperliquidHip3Catalog'
import {
  loadBinanceUsdcPairs,
  replaceBinanceUsdcPairsFromBackend,
  useBinanceUsdcPairsState,
} from '@/components/user/settings/BinanceUsdcPairsSettingsView.vue'
import { tGlobal } from '@/i18n'

const SETTINGS_SAVE_TEMPLATE_EXPORT_FORMAT = 'trade-settings-save-template-export'
const SETTINGS_SAVE_TEMPLATE_EXPORT_VERSION = 1
const SETTINGS_SAVE_TEMPLATE_ALIAS_MAX_LENGTH = 32
const SETTINGS_SAVE_TEMPLATE_EXPORT_FRONTEND_SECTION_KEY = '前端本地缓存类'
const SETTINGS_SAVE_TEMPLATE_EXPORT_BACKEND_SECTION_KEY = '后端保存类(修改时带日志)'

const parseTemplateRestApiIntervalSeconds = (value, fallback) => {
  const parsed = Number.parseFloat(value)
  return Number.isFinite(parsed) && parsed >= 0.1 ? Math.round(parsed * 10) / 10 : fallback
}

const TEMPLATE_DEFAULT_BACKEND_SETTINGS = Object.freeze({
  systemLogRecordEnabled: true,
  systemLogTransportEnabled: true,
  discordMonitorRuntimeEnabled: false,
  discordMonitorLogRecordEnabled: true,
  discordMonitorLogTransportEnabled: true,
  telegramMonitorRuntimeEnabled: false,
  telegramMonitorLogRecordEnabled: true,
  telegramMonitorLogTransportEnabled: true,
  colorStyleDirectionMode: COLOR_STYLE_DIRECTION_DEFAULT,
  colorStylePaletteMode: COLOR_STYLE_PALETTE_DEFAULT,
  historyTaskCleanupDays: 15,
  historyPlanCleanupDays: 15,
  historyRestartRetention: [...HISTORY_RECORD_RETENTION_ORDER],
  limitChaseTimeoutMinutes: 10,
  limitChaseTimeoutBehavior: 'CANCEL',
  predictionMarketLimitChaseTimeoutMinutes: 0,
  predictionMarketLimitChaseTimeoutBehavior: 'CANCEL',
  cfSwingAutoClearInvalidAutoOrderHistory: true,
  taskCardViewMode: TRADING_CARD_TASK_VIEW_MODE_DEFAULT,
  taskCardTileColumns: TRADING_CARD_TILE_COLUMNS_DEFAULT,
  planCardViewMode: TRADING_CARD_PLAN_VIEW_MODE_DEFAULT,
  planCardTileColumns: TRADING_CARD_TILE_COLUMNS_DEFAULT,
  positionRefreshIntervalMinutes: 60,
  subscriptionEnabled: false,
  subscriptionRefreshIntervalSeconds: 5,
  subscriptionRestFastIntervalSeconds: 1.0,
  subscriptionRestSlowIntervalSeconds: 60.0,
  subscriptionTempSubscriptionTtlSeconds: 15,
  subscriptionAnimationEnabled: true,
  hyperliquidRefreshIntervalDays: 1,
})

const templates = ref([])
const templatesLoading = ref(false)
const templateActionLoading = ref(false)
const deletingTemplateId = ref('')
const restoringDefaults = ref(false)
const lastAppliedTemplateAlias = ref('')
const templateStatusMode = ref('idle')
const templateStatusAlias = ref('')

const normalizeArraySelection = (source, allowedValues, fallbackValues) => {
  const rawItems = Array.isArray(source) ? source : null
  if (!rawItems) return [...fallbackValues]
  const nextItems = []
  rawItems.forEach((item) => {
    if (!allowedValues.includes(item) || nextItems.includes(item)) return
    nextItems.push(item)
  })
  return nextItems
}

const normalizeNonNegativeInteger = (value, fallback) => {
  const parsed = Number.parseInt(value, 10)
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : fallback
}

const normalizeTemplateAliasKey = (value) => String(value || '').trim().toLocaleLowerCase()

const trimTemplateAliasToMaxLength = (value, maxLength = SETTINGS_SAVE_TEMPLATE_ALIAS_MAX_LENGTH) =>
  Array.from(String(value || '').trim())
    .slice(0, maxLength)
    .join('')

const buildImportedTemplateAliasPrefix = (index = 0) =>
  index > 0
    ? tGlobal('ui.app.text.settings_save_templates_imported_alias_numbered', { p0: index })
    : tGlobal('ui.app.text.settings_save_templates_imported_alias')

const buildImportedTemplateAlias = (sourceAlias, index = 0) => {
  const prefix = buildImportedTemplateAliasPrefix(index)
  const normalizedBaseAlias = trimTemplateAliasToMaxLength(sourceAlias)
  const availableBaseLength = Math.max(
    SETTINGS_SAVE_TEMPLATE_ALIAS_MAX_LENGTH - Array.from(`${prefix} `).length,
    1,
  )
  const trimmedBaseAlias = Array.from(normalizedBaseAlias).slice(0, availableBaseLength).join('')
  return `${prefix} ${trimmedBaseAlias}`.trim()
}

const normalizeColorStyleDirectionMode = (value, fallback = COLOR_STYLE_DIRECTION_DEFAULT) => {
  const normalized = String(value || '').trim().toUpperCase()
  return COLOR_STYLE_DIRECTION_OPTIONS.includes(normalized) ? normalized : fallback
}

const normalizeColorStylePaletteMode = (value, fallback = COLOR_STYLE_PALETTE_DEFAULT) => {
  const normalized = String(value || '').trim().toUpperCase()
  return COLOR_STYLE_PALETTE_OPTIONS.includes(normalized) ? normalized : fallback
}

const buildDefaultBackendSnapshot = () => ({
  debugModeSettings: { enabled: DEBUG_MODE_ENABLED_DEFAULT },
  logLanguageSettings: { language: DEFAULT_LOG_LANGUAGE },
  systemLogSettings: {
    recordEnabled: TEMPLATE_DEFAULT_BACKEND_SETTINGS.systemLogRecordEnabled,
    transportEnabled: TEMPLATE_DEFAULT_BACKEND_SETTINGS.systemLogTransportEnabled,
  },
  discordMonitorRuntimeSettings: {
    enabled: TEMPLATE_DEFAULT_BACKEND_SETTINGS.discordMonitorRuntimeEnabled,
  },
  discordMonitorLogSettings: {
    recordEnabled: TEMPLATE_DEFAULT_BACKEND_SETTINGS.discordMonitorLogRecordEnabled,
    transportEnabled: TEMPLATE_DEFAULT_BACKEND_SETTINGS.discordMonitorLogTransportEnabled,
  },
  telegramMonitorRuntimeSettings: {
    enabled: TEMPLATE_DEFAULT_BACKEND_SETTINGS.telegramMonitorRuntimeEnabled,
  },
  telegramMonitorLogSettings: {
    recordEnabled: TEMPLATE_DEFAULT_BACKEND_SETTINGS.telegramMonitorLogRecordEnabled,
    transportEnabled: TEMPLATE_DEFAULT_BACKEND_SETTINGS.telegramMonitorLogTransportEnabled,
  },
  colorStyleSettings: {
    directionMode: TEMPLATE_DEFAULT_BACKEND_SETTINGS.colorStyleDirectionMode,
    paletteMode: TEMPLATE_DEFAULT_BACKEND_SETTINGS.colorStylePaletteMode,
  },
  historyRecordSettings: {
    taskCleanupDays: TEMPLATE_DEFAULT_BACKEND_SETTINGS.historyTaskCleanupDays,
    planCleanupDays: TEMPLATE_DEFAULT_BACKEND_SETTINGS.historyPlanCleanupDays,
    restartRetention: [...TEMPLATE_DEFAULT_BACKEND_SETTINGS.historyRestartRetention],
  },
  limitChaseSettings: {
    timeoutMinutes: TEMPLATE_DEFAULT_BACKEND_SETTINGS.limitChaseTimeoutMinutes,
    timeoutBehavior: TEMPLATE_DEFAULT_BACKEND_SETTINGS.limitChaseTimeoutBehavior,
    predictionMarketTimeoutMinutes:
      TEMPLATE_DEFAULT_BACKEND_SETTINGS.predictionMarketLimitChaseTimeoutMinutes,
    predictionMarketTimeoutBehavior:
      TEMPLATE_DEFAULT_BACKEND_SETTINGS.predictionMarketLimitChaseTimeoutBehavior,
  },
  cfSwingAutoOrderHistoryCleanupSettings: {
    autoClearInvalidAutoOrderHistory:
      TEMPLATE_DEFAULT_BACKEND_SETTINGS.cfSwingAutoClearInvalidAutoOrderHistory,
  },
  cardLayoutSettings: {
    taskViewMode: TEMPLATE_DEFAULT_BACKEND_SETTINGS.taskCardViewMode,
    taskTileColumns: TEMPLATE_DEFAULT_BACKEND_SETTINGS.taskCardTileColumns,
    planViewMode: TEMPLATE_DEFAULT_BACKEND_SETTINGS.planCardViewMode,
    planTileColumns: TEMPLATE_DEFAULT_BACKEND_SETTINGS.planCardTileColumns,
  },
  feeRateSettings: {
    rows: [],
  },
  positionDataSettings: {
    refreshIntervalMinutes: TEMPLATE_DEFAULT_BACKEND_SETTINGS.positionRefreshIntervalMinutes,
  },
  subscriptionDataSettings: {
    enabled: TEMPLATE_DEFAULT_BACKEND_SETTINGS.subscriptionEnabled,
    refreshIntervalSeconds: TEMPLATE_DEFAULT_BACKEND_SETTINGS.subscriptionRefreshIntervalSeconds,
    restFastIntervalSeconds:
      TEMPLATE_DEFAULT_BACKEND_SETTINGS.subscriptionRestFastIntervalSeconds,
    restSlowIntervalSeconds:
      TEMPLATE_DEFAULT_BACKEND_SETTINGS.subscriptionRestSlowIntervalSeconds,
    animationEnabled: TEMPLATE_DEFAULT_BACKEND_SETTINGS.subscriptionAnimationEnabled,
    tempSubscriptionTtlSeconds:
      TEMPLATE_DEFAULT_BACKEND_SETTINGS.subscriptionTempSubscriptionTtlSeconds,
  },
  marketRuleDataSettings: { enabled: false, unused_retention_days: 7, update_interval_hours: 24 },
  binanceUsdcPairs: {
    symbols: [],
  },
  hyperliquidHip3Settings: {
    refreshIntervalDays: TEMPLATE_DEFAULT_BACKEND_SETTINGS.hyperliquidRefreshIntervalDays,
  },
})

const normalizeSnapshot = (snapshot, frontendTemplate) => {
  const defaults = buildDefaultBackendSnapshot()
  const frontend = snapshot?.frontend && typeof snapshot.frontend === 'object' ? snapshot.frontend : {}
  const backend = snapshot?.backend && typeof snapshot.backend === 'object' ? snapshot.backend : {}
  const logLanguage = backend.logLanguageSettings?.language
  if (logLanguage !== 'en' && logLanguage !== 'zh') {
    throw new Error(tGlobal('ui.app.text.settings_general_log_language_template_invalid'))
  }
  const historyRecordSettings =
    backend?.historyRecordSettings && typeof backend.historyRecordSettings === 'object'
      ? backend.historyRecordSettings
      : {}
  const systemLogSettings =
    backend?.systemLogSettings && typeof backend.systemLogSettings === 'object'
      ? backend.systemLogSettings
      : {}
  const discordMonitorRuntimeSettings = backend.discordMonitorRuntimeSettings
  const discordMonitorLogSettings = backend.discordMonitorLogSettings
  const telegramMonitorRuntimeSettings =
    backend?.telegramMonitorRuntimeSettings &&
    typeof backend.telegramMonitorRuntimeSettings === 'object'
      ? backend.telegramMonitorRuntimeSettings
      : {}
  const telegramMonitorLogSettings =
    backend?.telegramMonitorLogSettings && typeof backend.telegramMonitorLogSettings === 'object'
      ? backend.telegramMonitorLogSettings
      : {}
  const colorStyleSettings =
    backend?.colorStyleSettings && typeof backend.colorStyleSettings === 'object'
      ? backend.colorStyleSettings
      : {}
  const subscriptionDataSettings =
    backend?.subscriptionDataSettings && typeof backend.subscriptionDataSettings === 'object'
      ? backend.subscriptionDataSettings
      : {}
  const cardLayoutSettings =
    backend?.cardLayoutSettings && typeof backend.cardLayoutSettings === 'object'
      ? backend.cardLayoutSettings
      : {}
  const cfSwingAutoOrderHistoryCleanupSettings =
    backend?.cfSwingAutoOrderHistoryCleanupSettings &&
    typeof backend.cfSwingAutoOrderHistoryCleanupSettings === 'object'
      ? backend.cfSwingAutoOrderHistoryCleanupSettings
      : {}

  return {
    version: 1,
    frontend: frontendTemplate.normalize(frontend),
    backend: {
      debugModeSettings: { enabled: backend.debugModeSettings.enabled },
      logLanguageSettings: { language: logLanguage },
      systemLogSettings: {
        recordEnabled:
          systemLogSettings?.recordEnabled === undefined
            ? defaults.systemLogSettings.recordEnabled
            : Boolean(systemLogSettings?.recordEnabled),
        transportEnabled:
          systemLogSettings?.transportEnabled === undefined
            ? defaults.systemLogSettings.transportEnabled
            : Boolean(systemLogSettings?.transportEnabled),
      },
      discordMonitorRuntimeSettings: {
        enabled: discordMonitorRuntimeSettings.enabled,
      },
      discordMonitorLogSettings: {
        recordEnabled: discordMonitorLogSettings.recordEnabled,
        transportEnabled: discordMonitorLogSettings.transportEnabled,
      },
      telegramMonitorRuntimeSettings: {
        enabled:
          telegramMonitorRuntimeSettings?.enabled === undefined
            ? defaults.telegramMonitorRuntimeSettings.enabled
            : Boolean(telegramMonitorRuntimeSettings?.enabled),
      },
      telegramMonitorLogSettings: {
        recordEnabled:
          telegramMonitorLogSettings?.recordEnabled === undefined
            ? defaults.telegramMonitorLogSettings.recordEnabled
            : Boolean(telegramMonitorLogSettings?.recordEnabled),
        transportEnabled:
          telegramMonitorLogSettings?.transportEnabled === undefined
            ? defaults.telegramMonitorLogSettings.transportEnabled
            : Boolean(telegramMonitorLogSettings?.transportEnabled),
      },
      colorStyleSettings: {
        directionMode: normalizeColorStyleDirectionMode(
          colorStyleSettings?.directionMode,
          defaults.colorStyleSettings.directionMode,
        ),
        paletteMode: normalizeColorStylePaletteMode(
          colorStyleSettings?.paletteMode,
          defaults.colorStyleSettings.paletteMode,
        ),
      },
      historyRecordSettings: {
        taskCleanupDays: normalizeNonNegativeInteger(
          historyRecordSettings?.taskCleanupDays,
          defaults.historyRecordSettings.taskCleanupDays,
        ),
        planCleanupDays: normalizeNonNegativeInteger(
          historyRecordSettings?.planCleanupDays,
          defaults.historyRecordSettings.planCleanupDays,
        ),
        restartRetention: normalizeArraySelection(
          historyRecordSettings?.restartRetention,
          HISTORY_RECORD_RETENTION_ORDER,
          TEMPLATE_DEFAULT_BACKEND_SETTINGS.historyRestartRetention,
        ),
      },
      limitChaseSettings: {
        timeoutMinutes: normalizeNonNegativeInteger(
          backend?.limitChaseSettings?.timeoutMinutes,
          defaults.limitChaseSettings.timeoutMinutes,
        ),
        timeoutBehavior: ['CANCEL', 'TAKER'].includes(
          String(backend?.limitChaseSettings?.timeoutBehavior || '').trim().toUpperCase(),
        )
          ? String(backend?.limitChaseSettings?.timeoutBehavior || '').trim().toUpperCase()
          : defaults.limitChaseSettings.timeoutBehavior,
        predictionMarketTimeoutMinutes: normalizeNonNegativeInteger(
          backend?.limitChaseSettings?.predictionMarketTimeoutMinutes,
          defaults.limitChaseSettings.predictionMarketTimeoutMinutes,
        ),
        predictionMarketTimeoutBehavior: ['CANCEL', 'TAKER'].includes(
          String(backend?.limitChaseSettings?.predictionMarketTimeoutBehavior || '')
            .trim()
            .toUpperCase(),
        )
          ? String(backend?.limitChaseSettings?.predictionMarketTimeoutBehavior || '')
              .trim()
              .toUpperCase()
          : defaults.limitChaseSettings.predictionMarketTimeoutBehavior,
      },
      cfSwingAutoOrderHistoryCleanupSettings: {
        autoClearInvalidAutoOrderHistory:
          cfSwingAutoOrderHistoryCleanupSettings?.autoClearInvalidAutoOrderHistory === undefined
            ? defaults.cfSwingAutoOrderHistoryCleanupSettings
                .autoClearInvalidAutoOrderHistory
            : Boolean(
                cfSwingAutoOrderHistoryCleanupSettings?.autoClearInvalidAutoOrderHistory,
              ),
      },
      cardLayoutSettings: {
        taskViewMode: normalizeTradingCardViewMode(
          cardLayoutSettings?.taskViewMode,
          defaults.cardLayoutSettings.taskViewMode,
        ),
        taskTileColumns: normalizeTradingCardTileColumns(
          cardLayoutSettings?.taskTileColumns,
          defaults.cardLayoutSettings.taskTileColumns,
        ),
        planViewMode: normalizeTradingCardViewMode(
          cardLayoutSettings?.planViewMode,
          defaults.cardLayoutSettings.planViewMode,
        ),
        planTileColumns: normalizeTradingCardTileColumns(
          cardLayoutSettings?.planTileColumns,
          defaults.cardLayoutSettings.planTileColumns,
        ),
      },
      feeRateSettings: {
        rows: Array.isArray(backend?.feeRateSettings?.rows) ? backend.feeRateSettings.rows : [],
      },
      positionDataSettings: {
        refreshIntervalMinutes:
          Number.parseInt(backend?.positionDataSettings?.refreshIntervalMinutes, 10) ||
          defaults.positionDataSettings.refreshIntervalMinutes,
      },
      subscriptionDataSettings: {
        enabled:
          subscriptionDataSettings?.enabled === undefined
            ? defaults.subscriptionDataSettings.enabled
            : Boolean(subscriptionDataSettings?.enabled),
        refreshIntervalSeconds:
          Number.parseInt(subscriptionDataSettings?.refreshIntervalSeconds, 10) ||
          defaults.subscriptionDataSettings.refreshIntervalSeconds,
        restFastIntervalSeconds:
          parseTemplateRestApiIntervalSeconds(
            subscriptionDataSettings?.restFastIntervalSeconds,
            defaults.subscriptionDataSettings.restFastIntervalSeconds,
          ),
        restSlowIntervalSeconds:
          parseTemplateRestApiIntervalSeconds(
            subscriptionDataSettings?.restSlowIntervalSeconds,
            defaults.subscriptionDataSettings.restSlowIntervalSeconds,
          ),
        animationEnabled:
          subscriptionDataSettings?.animationEnabled === undefined
            ? defaults.subscriptionDataSettings.animationEnabled
            : Boolean(subscriptionDataSettings?.animationEnabled),
        tempSubscriptionTtlSeconds:
          Number.parseInt(subscriptionDataSettings?.tempSubscriptionTtlSeconds, 10) ||
          defaults.subscriptionDataSettings.tempSubscriptionTtlSeconds,
      },
      marketRuleDataSettings: {
        ...defaults.marketRuleDataSettings,
        ...backend.marketRuleDataSettings,
      },
      binanceUsdcPairs: {
        symbols: Array.isArray(backend?.binanceUsdcPairs?.symbols)
          ? backend.binanceUsdcPairs.symbols
              .map((item) => String(item || '').trim().toUpperCase())
              .filter(Boolean)
          : [],
      },
      hyperliquidHip3Settings: {
        refreshIntervalDays:
          Number.parseInt(backend?.hyperliquidHip3Settings?.refreshIntervalDays, 10) ||
          defaults.hyperliquidHip3Settings.refreshIntervalDays,
      },
    },
  }
}

const buildTemplateExportPayload = (template, normalizeTemplateSnapshot) => {
  const normalizedSnapshot = normalizeTemplateSnapshot(template?.snapshot || {})
  return {
    format: SETTINGS_SAVE_TEMPLATE_EXPORT_FORMAT,
    version: SETTINGS_SAVE_TEMPLATE_EXPORT_VERSION,
    template_meta: {
      alias: String(template?.alias || '').trim(),
      created_at: String(template?.created_at || '').trim(),
      updated_at: String(template?.updated_at || '').trim(),
      exported_at: new Date().toISOString(),
    },
    [SETTINGS_SAVE_TEMPLATE_EXPORT_FRONTEND_SECTION_KEY]: normalizedSnapshot.frontend,
    [SETTINGS_SAVE_TEMPLATE_EXPORT_BACKEND_SECTION_KEY]: normalizedSnapshot.backend,
  }
}

const parseImportedTemplatePayload = (payload, normalizeTemplateSnapshot) => {
  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) {
    throw new Error(tGlobal('ui.app.text.settings_save_templates_import_invalid_file'))
  }

  if (String(payload?.format || '').trim() !== SETTINGS_SAVE_TEMPLATE_EXPORT_FORMAT) {
    throw new Error(tGlobal('ui.app.text.settings_save_templates_import_invalid_format'))
  }

  if (Number.parseInt(payload?.version, 10) !== SETTINGS_SAVE_TEMPLATE_EXPORT_VERSION) {
    throw new Error(tGlobal('ui.app.text.settings_save_templates_import_unsupported_version'))
  }

  const alias = String(payload?.template_meta?.alias || '').trim()
  if (!alias) {
    throw new Error(tGlobal('ui.app.text.settings_save_templates_import_missing_name'))
  }

  return {
    alias,
    snapshot: normalizeTemplateSnapshot({
      version: 1,
      frontend: payload?.[SETTINGS_SAVE_TEMPLATE_EXPORT_FRONTEND_SECTION_KEY],
      backend: payload?.[SETTINGS_SAVE_TEMPLATE_EXPORT_BACKEND_SECTION_KEY],
    }),
  }
}

const emitSettingsSaveItemsUpdated = () => {
  if (typeof window === 'undefined') return
  window.dispatchEvent(new CustomEvent(SETTINGS_SAVE_ITEMS_UPDATED_EVENT))
}

export function useSettingsSaveTemplates() {
  const frontendTemplate = useFrontendSettingsTemplate()
  const normalizeTemplateSnapshot = (snapshot) => normalizeSnapshot(snapshot, frontendTemplate)
  const { debugModeEnabled, loadDebugSettings, updateDebugSettings } = useDebugSettings()
  const { logLanguage, loadLogLanguage, updateLogLanguage } = useLogLanguageSettings()
  const {
    systemLogRecordEnabled,
    systemLogTransportEnabled,
    ensureSystemLogSettingsLoaded,
    updateSystemLogBackendSettings,
  } = useSystemLogSettings()
  const {
    discordMonitorEnabled,
    ensureDiscordMonitorRuntimeLoaded,
    setDiscordMonitorEnabled,
  } = useDiscordMonitorRuntimeSettings()
  const {
    discordMonitorLogRecordEnabled,
    discordMonitorLogTransportEnabled,
    ensureDiscordMonitorLogSettingsLoaded,
    updateDiscordMonitorLogBackendSettings,
  } = useDiscordMonitorLogSettings()
  const {
    telegramMonitorEnabled,
    ensureTelegramMonitorRuntimeLoaded,
    setTelegramMonitorEnabled,
  } = useTelegramMonitorRuntimeSettings()
  const {
    telegramMonitorLogRecordEnabled,
    telegramMonitorLogTransportEnabled,
    ensureTelegramMonitorLogSettingsLoaded,
    updateTelegramMonitorLogBackendSettings,
  } = useTelegramMonitorLogSettings()
  const {
    directionMode: colorStyleDirectionMode,
    paletteMode: colorStylePaletteMode,
    ensureColorStyleSettingsLoaded,
    updateColorStyleSettings,
  } = useColorStyleSettings()
  const {
    historyRecordTaskCleanupDays,
    historyRecordPlanCleanupDays,
    historyRecordRestartRetention,
    ensureHistoryRecordSettingsLoaded,
    updateHistoryRecordSettings,
  } = useHistoryRecordSettings()
  const {
    limitChaseTimeoutMinutes,
    limitChaseTimeoutBehavior,
    predictionMarketLimitChaseTimeoutMinutes,
    predictionMarketLimitChaseTimeoutBehavior,
    ensureLimitChaseSettingsLoaded,
    updateLimitChaseSettings,
  } = useLimitChaseSettings()
  const {
    cfSwingAutoClearInvalidAutoOrderHistory,
    ensureCfSwingAutoOrderHistoryCleanupSettingsLoaded,
    updateCfSwingAutoOrderHistoryCleanupSettings,
  } = useCfSwingAutoOrderHistoryCleanupSettings()
  const {
    taskCardViewMode,
    taskCardTileColumns,
    planCardViewMode,
    planCardTileColumns,
    ensureTradingCardLayoutSettingsLoaded,
    updateTradingCardLayoutSettings,
  } = useTradingCardLayoutSettings()
  const { updateRuntimeSettings } = usePositionRuntimeStore()
  const { subscriptionAnimationEnabled, setSubscriptionAnimationEnabled } =
    useSubscriptionDataDisplayPreferences()
  const {
    settingsSnapshot,
    ensureSettingsLoaded: ensureSubscriptionSettingsLoaded,
    updateSettings: updateSubscriptionSettings,
  } = useSubscriptionDataRuntimeStore()
  const { catalogSnapshot } = useHyperliquidHip3Catalog()
  const { binanceUsdcPairs } = useBinanceUsdcPairsState()
  const templateOptions = computed(() =>
    templates.value.map((item) => ({
      id: String(item?.id || ''),
      alias: String(item?.alias || ''),
    })),
  )

  const refreshTemplateList = async () => {
    templatesLoading.value = true
    try {
      const { data } = await api.get('/settings/save-templates')
      templates.value = Array.isArray(data?.items) ? data.items : []
      return templates.value
    } finally {
      templatesLoading.value = false
    }
  }

  const getTemplateDetails = async (templateId) => {
    const { data } = await api.get(`/settings/save-templates/${encodeURIComponent(templateId)}`)
    return data || {}
  }

  const buildNextImportedTemplateAlias = (sourceAlias) => {
    const existingAliasSet = new Set(
      templates.value.map((item) => normalizeTemplateAliasKey(item?.alias || '')),
    )
    let index = 0
    let candidate = buildImportedTemplateAlias(sourceAlias, index)

    while (existingAliasSet.has(normalizeTemplateAliasKey(candidate))) {
      index += 1
      candidate = buildImportedTemplateAlias(sourceAlias, index)
    }

    return candidate
  }

  const collectCurrentTemplateSnapshot = async () => {
    await loadDebugSettings()
    await loadLogLanguage()
    await ensureSystemLogSettingsLoaded()
    await ensureDiscordMonitorRuntimeLoaded()
    await ensureDiscordMonitorLogSettingsLoaded()
    await ensureTelegramMonitorRuntimeLoaded()
    await ensureTelegramMonitorLogSettingsLoaded()
    await ensureColorStyleSettingsLoaded()
    await ensureHistoryRecordSettingsLoaded()
    await ensureLimitChaseSettingsLoaded()
    await ensureCfSwingAutoOrderHistoryCleanupSettingsLoaded()
    await ensureTradingCardLayoutSettingsLoaded()
    await ensureSubscriptionSettingsLoaded()
    await loadBinanceUsdcPairs({ force: true })
    await ensureHyperliquidHip3CatalogBootstrapped()

    const [feeRateResponse, positionSettingsResponse, marketRuleSettingsResponse] = await Promise.all([
      api.get('/settings/fee-rate-settings'),
      api.get('/positions/runtime/settings'),
      api.get('/settings/market-rule-data'),
    ])

    return normalizeTemplateSnapshot({
      version: 1,
      frontend: frontendTemplate.capture(),
      backend: {
        debugModeSettings: { enabled: debugModeEnabled.value },
        logLanguageSettings: { language: logLanguage.value },
        systemLogSettings: {
          recordEnabled: systemLogRecordEnabled.value,
          transportEnabled: systemLogTransportEnabled.value,
        },
        discordMonitorRuntimeSettings: {
          enabled: discordMonitorEnabled.value,
        },
        discordMonitorLogSettings: {
          recordEnabled: discordMonitorLogRecordEnabled.value,
          transportEnabled: discordMonitorLogTransportEnabled.value,
        },
        telegramMonitorRuntimeSettings: {
          enabled: telegramMonitorEnabled.value,
        },
        telegramMonitorLogSettings: {
          recordEnabled: telegramMonitorLogRecordEnabled.value,
          transportEnabled: telegramMonitorLogTransportEnabled.value,
        },
        colorStyleSettings: {
          directionMode: colorStyleDirectionMode.value,
          paletteMode: colorStylePaletteMode.value,
        },
        historyRecordSettings: {
          taskCleanupDays: historyRecordTaskCleanupDays.value,
          planCleanupDays: historyRecordPlanCleanupDays.value,
          restartRetention: [...historyRecordRestartRetention.value],
        },
        limitChaseSettings: {
          timeoutMinutes: limitChaseTimeoutMinutes.value,
          timeoutBehavior: limitChaseTimeoutBehavior.value,
          predictionMarketTimeoutMinutes: predictionMarketLimitChaseTimeoutMinutes.value,
          predictionMarketTimeoutBehavior: predictionMarketLimitChaseTimeoutBehavior.value,
        },
        cfSwingAutoOrderHistoryCleanupSettings: {
          autoClearInvalidAutoOrderHistory:
            cfSwingAutoClearInvalidAutoOrderHistory.value,
        },
        cardLayoutSettings: {
          taskViewMode: taskCardViewMode.value,
          taskTileColumns: taskCardTileColumns.value,
          planViewMode: planCardViewMode.value,
          planTileColumns: planCardTileColumns.value,
        },
        feeRateSettings: {
          rows: Array.isArray(feeRateResponse?.data?.rows) ? feeRateResponse.data.rows : [],
        },
        positionDataSettings: {
          refreshIntervalMinutes:
            Number.parseInt(positionSettingsResponse?.data?.refresh_interval_minutes, 10) ||
            TEMPLATE_DEFAULT_BACKEND_SETTINGS.positionRefreshIntervalMinutes,
        },
        subscriptionDataSettings: {
          enabled: Boolean(settingsSnapshot.value?.enabled),
          refreshIntervalSeconds:
            Number.parseInt(settingsSnapshot.value?.refresh_interval_seconds, 10) ||
            TEMPLATE_DEFAULT_BACKEND_SETTINGS.subscriptionRefreshIntervalSeconds,
          restFastIntervalSeconds:
            parseTemplateRestApiIntervalSeconds(
              settingsSnapshot.value?.rest_fast_interval_seconds,
              TEMPLATE_DEFAULT_BACKEND_SETTINGS.subscriptionRestFastIntervalSeconds,
            ),
          restSlowIntervalSeconds:
            parseTemplateRestApiIntervalSeconds(
              settingsSnapshot.value?.rest_slow_interval_seconds,
              TEMPLATE_DEFAULT_BACKEND_SETTINGS.subscriptionRestSlowIntervalSeconds,
            ),
          animationEnabled: subscriptionAnimationEnabled.value,
          tempSubscriptionTtlSeconds:
            Number.parseInt(settingsSnapshot.value?.temp_subscription_ttl_seconds, 10) ||
            TEMPLATE_DEFAULT_BACKEND_SETTINGS.subscriptionTempSubscriptionTtlSeconds,
        },
        marketRuleDataSettings: marketRuleSettingsResponse.data,
        binanceUsdcPairs: {
          symbols: Array.isArray(binanceUsdcPairs.value) ? [...binanceUsdcPairs.value] : [],
        },
        hyperliquidHip3Settings: {
          refreshIntervalDays:
            Number.parseInt(catalogSnapshot.value?.refresh_interval_days, 10) ||
            TEMPLATE_DEFAULT_BACKEND_SETTINGS.hyperliquidRefreshIntervalDays,
        },
      },
    })
  }

  const saveTemplateSnapshot = async (alias, snapshot, { overwrite = false } = {}) => {
    templateActionLoading.value = true
    try {
      const { data } = await api.post('/settings/save-templates', {
        alias,
        snapshot: normalizeTemplateSnapshot(snapshot),
        overwrite,
      })
      await refreshTemplateList()
      return data || {}
    } finally {
      templateActionLoading.value = false
    }
  }

  const saveCurrentTemplate = async (alias, { overwrite = false } = {}) => {
    const snapshot = await collectCurrentTemplateSnapshot()
    return saveTemplateSnapshot(alias, snapshot, { overwrite })
  }

  const getTemplateExportPayload = async (templateId) => {
    templateActionLoading.value = true
    try {
      const template = await getTemplateDetails(templateId)
      return buildTemplateExportPayload(template, normalizeTemplateSnapshot)
    } finally {
      templateActionLoading.value = false
    }
  }

  const importTemplateFromPayload = async (payload) => {
    const importedTemplate = parseImportedTemplatePayload(payload, normalizeTemplateSnapshot)
    const importedAlias = buildNextImportedTemplateAlias(importedTemplate.alias)
    const savedTemplate = await saveTemplateSnapshot(importedAlias, importedTemplate.snapshot)
    templateStatusMode.value = 'imported_template'
    templateStatusAlias.value = importedTemplate.alias
    return {
      alias: importedAlias,
      originalAlias: importedTemplate.alias,
      template: savedTemplate,
    }
  }

  const applyFrontendSnapshot = (snapshot) => {
    frontendTemplate.apply(snapshot.frontend)

    setSubscriptionAnimationEnabled(snapshot.backend.subscriptionDataSettings.animationEnabled)
    emitSettingsSaveItemsUpdated()
  }

  const applyBackendSnapshot = async (snapshot, { useDefaultResets = false } = {}) => {
    const { backend } = snapshot

    await updateLogLanguage(backend.logLanguageSettings.language)
    await updateDebugSettings(backend.debugModeSettings.enabled)
    await updateSystemLogBackendSettings({
      recordEnabled: backend.systemLogSettings.recordEnabled,
      transportEnabled: backend.systemLogSettings.transportEnabled,
    })
    await updateDiscordMonitorLogBackendSettings({
      recordEnabled: backend.discordMonitorLogSettings.recordEnabled,
      transportEnabled: backend.discordMonitorLogSettings.transportEnabled,
    })
    await setDiscordMonitorEnabled(backend.discordMonitorRuntimeSettings.enabled)
    await updateTelegramMonitorLogBackendSettings({
      recordEnabled: backend.telegramMonitorLogSettings.recordEnabled,
      transportEnabled: backend.telegramMonitorLogSettings.transportEnabled,
    })
    await setTelegramMonitorEnabled(backend.telegramMonitorRuntimeSettings.enabled)
    await updateColorStyleSettings({
      directionMode: backend.colorStyleSettings.directionMode,
      paletteMode: backend.colorStyleSettings.paletteMode,
    })
    await updateHistoryRecordSettings({
      taskCleanupDays: backend.historyRecordSettings.taskCleanupDays,
      planCleanupDays: backend.historyRecordSettings.planCleanupDays,
      restartRetention: backend.historyRecordSettings.restartRetention,
    })
    await updateLimitChaseSettings({
      timeoutMinutes: backend.limitChaseSettings.timeoutMinutes,
      timeoutBehavior: backend.limitChaseSettings.timeoutBehavior,
      predictionMarketTimeoutMinutes:
        backend.limitChaseSettings.predictionMarketTimeoutMinutes,
      predictionMarketTimeoutBehavior:
        backend.limitChaseSettings.predictionMarketTimeoutBehavior,
    })
    await updateCfSwingAutoOrderHistoryCleanupSettings({
      autoClearInvalidAutoOrderHistory:
        backend.cfSwingAutoOrderHistoryCleanupSettings.autoClearInvalidAutoOrderHistory,
    })
    await updateTradingCardLayoutSettings({
      taskViewMode: backend.cardLayoutSettings.taskViewMode,
      taskTileColumns: backend.cardLayoutSettings.taskTileColumns,
      planViewMode: backend.cardLayoutSettings.planViewMode,
      planTileColumns: backend.cardLayoutSettings.planTileColumns,
    })

    if (useDefaultResets) {
      await api.post('/settings/fee-rate-settings/reset')
    } else {
      await api.post('/settings/fee-rate-settings', {
        rows: backend.feeRateSettings.rows,
      })
    }

    await updateRuntimeSettings({
      refreshIntervalMinutes: backend.positionDataSettings.refreshIntervalMinutes,
    })
    await updateSubscriptionSettings({
      enabled: backend.subscriptionDataSettings.enabled,
      refreshIntervalSeconds: backend.subscriptionDataSettings.refreshIntervalSeconds,
      restFastIntervalSeconds: backend.subscriptionDataSettings.restFastIntervalSeconds,
      restSlowIntervalSeconds: backend.subscriptionDataSettings.restSlowIntervalSeconds,
      tempSubscriptionTtlSeconds: backend.subscriptionDataSettings.tempSubscriptionTtlSeconds,
    })
    await useMarketRuleDataRuntimeStore().updateSettings(backend.marketRuleDataSettings)

    if (useDefaultResets) {
      const resetResponse = await api.post('/settings/binance-usdc-pairs/reset')
      replaceBinanceUsdcPairsFromBackend(resetResponse?.data || {})
    } else {
      const replaceResponse = await api.put('/settings/binance-usdc-pairs', {
        symbols: backend.binanceUsdcPairs.symbols,
      })
      replaceBinanceUsdcPairsFromBackend(replaceResponse?.data || {})
    }

    await updateHyperliquidHip3CatalogSettings({
      refreshIntervalDays: backend.hyperliquidHip3Settings.refreshIntervalDays,
    })
  }

  const applyTemplate = async (templateId, { alias = '' } = {}) => {
    templateActionLoading.value = true
    try {
      templateStatusMode.value = 'applying_template'
      templateStatusAlias.value = String(alias || '')
      const { data } = await api.get(`/settings/save-templates/${encodeURIComponent(templateId)}`)
      templateStatusAlias.value = String(data?.alias || alias || '')
      const normalized = normalizeTemplateSnapshot(data?.snapshot || {})
      if (!await frontendTemplate.applyHotkeys(normalized.frontend)) {
        templateStatusMode.value = 'idle'
        templateStatusAlias.value = ''
        return null
      }
      await applyBackendSnapshot(normalized)
      applyFrontendSnapshot(normalized)
      lastAppliedTemplateAlias.value = String(data?.alias || '')
      templateStatusMode.value = 'applied_template'
      templateStatusAlias.value = String(data?.alias || alias || '')
      reloadToGeneralSettingsPage()
      return data || {}
    } catch (error) {
      templateStatusMode.value = 'idle'
      templateStatusAlias.value = ''
      throw error
    } finally {
      templateActionLoading.value = false
    }
  }

  const deleteTemplate = async (templateId) => {
    deletingTemplateId.value = String(templateId || '')
    try {
      const { data } = await api.delete(`/settings/save-templates/${encodeURIComponent(templateId)}`)
      await refreshTemplateList()
      return data || {}
    } finally {
      deletingTemplateId.value = ''
    }
  }

  const restoreAllDefaultSettings = async () => {
    restoringDefaults.value = true
    try {
      templateStatusMode.value = 'restoring_defaults'
      templateStatusAlias.value = ''
      const defaults = {
        version: 1,
        frontend: frontendTemplate.defaults(),
        backend: buildDefaultBackendSnapshot(),
      }
      if (!await frontendTemplate.applyHotkeys(defaults.frontend)) {
        templateStatusMode.value = 'idle'
        templateStatusAlias.value = ''
        return null
      }
      await applyBackendSnapshot(defaults, { useDefaultResets: true })
      frontendTemplate.resetPlanLastConfirmedSubTaskPageMap()
      applyFrontendSnapshot(defaults)
      lastAppliedTemplateAlias.value = ''
      templateStatusMode.value = 'restored_defaults'
      reloadToGeneralSettingsPage()
      return defaults
    } catch (error) {
      templateStatusMode.value = 'idle'
      templateStatusAlias.value = ''
      throw error
    } finally {
      restoringDefaults.value = false
    }
  }

  return {
    templates,
    templateOptions,
    templatesLoading,
    templateActionLoading,
    deletingTemplateId,
    restoringDefaults,
    lastAppliedTemplateAlias,
    templateStatusMode,
    templateStatusAlias,
    refreshTemplateList,
    getTemplateDetails,
    getTemplateExportPayload,
    saveCurrentTemplate,
    saveTemplateSnapshot,
    importTemplateFromPayload,
    applyTemplate,
    deleteTemplate,
    restoreAllDefaultSettings,
  }
}
