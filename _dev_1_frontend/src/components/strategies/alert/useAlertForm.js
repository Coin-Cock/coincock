import {
  useSocialMediaAlertState,
  useSocialMediaAlert,
  watchSocialMediaAlert,
} from '@/components/strategies/alert/objects/socialMedia/useSocialMediaAlert'
import {
  usePredictionMarketAlertState,
  usePredictionMarketAlertDisplay,
  usePredictionMarketCopiedToken,
  usePredictionMarketSelectionReset,
  usePredictionMarketSelection,
} from '@/components/strategies/alert/objects/predictionMarket/usePredictionMarketAlert'
import {
  useVolatilityFormulaState,
  useVolatilityFormulaHelp,
  useVolatilityFormulaUnits,
  useVolatilityFormulaEditor,
  useVolatilityFormulaRestore,
  useVolatilityFormulaPreset,
  useVolatilityFormulaKeyboard,
  useVolatilityFormulaConfirm,
} from '@/components/strategies/alert/objects/volatilityFormula/useVolatilityFormulaAlert'
import {
  useCompositeAlertState,
  useCompositeAlertDisplay,
  useCompositeAlertHelp,
} from '@/components/strategies/alert/objects/composite/useCompositeAlert'
import {
  useAlertTradePair,
  useAlertSymbolCompletion,
  useAlertQuoteToggle,
} from '@/components/strategies/alert/shared/useAlertTradePair'
import {
  useScheduledAlertMode,
  useScheduledAlertState,
} from '@/components/strategies/alert/objects/scheduledTime/useScheduledAlert'
import {
  useTimerAlertCompleteness,
  useTimerAlertPreferences,
  useTimerAlert,
} from '@/components/strategies/alert/objects/timer/useTimerAlert'
import {
  useAverageAlertWindow,
  useAverageAlertSampling,
  watchAverageCondition,
} from '@/components/strategies/alert/objects/average/useAverageAlert'
import { useAlertValidation } from '@/components/strategies/alert/shared/useAlertValidation'
import { provideAlertTriggerCount } from '@/components/strategies/alert/shared/useAlertTriggerCount'
import {
  useAlertMarketState,
  useAlertMarketPreferences,
  useAlertMarketRules,
  watchAlertMarketSelection,
} from '@/components/strategies/alert/shared/useAlertMarket'
import {
  useVolumeAlertUnits,
  useVolumeAlertUnitPreferences,
  useVolumeThresholdUnitToggle,
} from '@/components/strategies/alert/objects/volume/useVolumeAlert'
import {
  useAlertThresholdFormat,
  useAlertThresholdPreferences,
  useAlertThresholdInput,
  useAlertThresholdBlur,
} from '@/components/strategies/alert/shared/useAlertThreshold'
import {
  useAlertPriceTypeAvailability,
  useAlertPriceTypeChoices,
  useAlertPriceTypePreferences,
  useAlertPriceTypeControl,
} from '@/components/strategies/alert/shared/useAlertPriceType'
import {
  useAlertDelayMode,
  useAlertDelayPreferences,
  useAlertDelayControl,
} from '@/components/strategies/alert/shared/useAlertDelay'
import {
  useVolatilityAlertWindow,
  useVolatilityAlertState,
  watchVolatilityWindow,
} from '@/components/strategies/alert/objects/volatility/useVolatilityAlert'
import {
  useAlertPreferenceStorage,
  watchAlertPreferences,
} from '@/components/strategies/alert/shared/useAlertPreferences'
import {
  useAlertCooldownPreferences,
  useAlertConditionPreferences,
  useAlertConditionToggle,
} from '@/components/strategies/alert/shared/useAlertTrigger'
import {
  useAlertNotificationPreferences,
  useAlertNotificationRules,
  useAlertNotificationToggle,
} from '@/components/strategies/alert/shared/useAlertNotifications'
import { useAlertIndicatorTimeframe } from '@/components/strategies/alert/shared/useAlertIndicators'
import {
  useAlertPreviewDisplay,
  useAlertPreviewValues,
  useAlertPreviewResults,
} from '@/components/strategies/alert/shared/useAlertPreview'
import {
  watchAlertEmbeddedPreset,
  watchAlertCopiedPreset,
} from '@/components/strategies/alert/shared/useAlertPresets'
import { useCompositeAlertSources } from '@/components/strategies/alert/objects/composite/useCompositeSources'
import {
  useCompositeFormulaParser,
  useCompositeFormulaEditor,
} from '@/components/strategies/alert/objects/composite/useCompositeEditor'
import {
  useCompositeFormulaValidation,
  useCompositeFormulaConfirm,
} from '@/components/strategies/alert/objects/composite/useCompositeValidation'
import {
  useAlertPollingEligibility,
  useAlertPolling,
  watchAlertPreviewInputs,
} from '@/components/strategies/alert/shared/useAlertPolling'
import { useAlertPreviewRequest } from '@/components/strategies/alert/shared/useAlertPreviewRequest'
import { watchAlertLifecycle } from '@/components/strategies/alert/shared/useAlertLifecycle'
import { useScheduledTimeInput } from '@/components/strategies/alert/objects/scheduledTime/useScheduledTimeInput'
import {
  useScheduledTimeClock,
  useScheduledTimePreview,
} from '@/components/strategies/alert/objects/scheduledTime/useScheduledTimePreview'
import { useAlertSubmit } from '@/components/strategies/alert/shared/useAlertSubmit'
import { useAlertPageMemory } from '@/components/strategies/alert/shared/useAlertPageMemory'
import { createAlertModeJumpMemorySource } from '@/components/strategies/alert/objects/positionQuantity/usePositionQuantityScopeJump'
import { tGlobal } from '@/i18n'
import { ref, computed, onMounted } from 'vue'
import { DEFAULT_ALERT_AUDIO_FILE } from '@/constants/app/alertAudioFiles'
import { useLockControl } from '@/composables/shared/useLockControl'
import { useBaseData } from '@/composables/app/useBaseData'
import { useBinanceUsdcPairsState } from '@/components/user/settings/BinanceUsdcPairsSettingsView.vue'
import { FRONTEND_POLLING_SETTINGS_UPDATED_EVENT } from '@/composables/app/useFrontendPollingSettings'
import { isTradePairCompleteForConvenientQuoteMode } from '@/utils/submitValidation'
import { usePredictionMarketPreferences } from '@/composables/user/usePredictionMarketPreferences'
import {
  PM_ALERT_MODE_VALUES,
  createAlertAudioOptions,
  createAlertExpiryOptions,
  createAlertModeOptionsBase,
} from '@/components/strategies/alert/alertOptions'
import {
  normalizeAlertMode,
  readStoredAlertDefaultMode,
} from '@/components/strategies/alert/alertStorage'

export function useAlertForm(props, emit) {
  const { autoSwitchBinanceUsdc, convenientQuoteUnitEnabled } = useBaseData()
  const { binanceUsdcPairs, isBinanceUsdcPair } = useBinanceUsdcPairsState()
  const { predictionMarketEnabled } = usePredictionMarketPreferences()
  const selectedExchangeId = computed(() =>
    String(props.selectedAccount || '')
      .split('/')[0]
      .trim()
      .toLowerCase(),
  )
  const { isLocked, lockClass } = useLockControl(props)
  const isAlertTriggerCountSpecialLocked = computed(
    () =>
      props.mode === 'EMBEDDED' &&
      props.planType === 'plan_both_CPM' &&
      props.presetParams?._cpmEmbeddedLockContext === 'ALERT_SLOT' &&
      props.presetParams?._cpmTriggerType === 'FORMULA' &&
      isLocked('isOnce'),
  )
  const alertTriggerCountLockClass = computed(() => ({
    'disabled-mode': isLocked('isOnce') && !isAlertTriggerCountSpecialLocked.value,
    'locked-text': isLocked('isOnce') && !isAlertTriggerCountSpecialLocked.value,
  }))
  const audioOptions = createAlertAudioOptions()
  const expiryOptions = createAlertExpiryOptions()
  const alertModeOptionsBase = createAlertModeOptionsBase()
  const SOCIAL_MEDIA_ALERT_MODE = 'SOCIAL_MEDIA'
  const SOCIAL_MEDIA_PLATFORM_DISCORD = 'DISCORD'
  const SOCIAL_MEDIA_PLATFORM_TELEGRAM = 'TELEGRAM'
  const SOCIAL_MEDIA_PLATFORM_TWITTER = 'TWITTER'
  const ALERT_SOCIAL_MEDIA_PLATFORM_DEFAULT_STORAGE_KEY = 'alert_social_media_platform_default'
  const alertModeOptions = computed(() =>
    predictionMarketEnabled.value
      ? alertModeOptionsBase
      : alertModeOptionsBase.filter((item) => !PM_ALERT_MODE_VALUES.has(item.value)),
  )
  const alertNormalizeMode = (rawValue, fallback = 'SINGLE') => {
    return normalizeAlertMode(rawValue, fallback, predictionMarketEnabled.value)
  }
  const alertReadStoredDefaultMode = () => {
    return readStoredAlertDefaultMode(predictionMarketEnabled.value)
  }
  const timeframeOptions = [
    { value: '1m', label: '1min' },
    { value: '5m', label: '5min' },
    { value: '15m', label: '15min' },
    { value: '1h', label: '1h' },
    { value: '4h', label: '4h' },
    { value: '12h', label: '12h' },
    { value: '1d', label: '1d' },
  ]
  const volumeTimeframeOptions = [
    { value: '1m', label: '1min' },
    { value: '3m', label: '3min' },
    { value: '5m', label: '5min' },
    { value: '15m', label: '15min' },
    { value: '30m', label: '30min' },
    { value: '1h', label: '1h' },
    { value: '2h', label: '2h' },
    { value: '4h', label: '4h' },
    { value: '6h', label: '6h' },
    { value: '12h', label: '12h' },
    { value: '1d', label: '1d' },
  ]
  const alertMode = ref(alertReadStoredDefaultMode())
  const {
    socialMediaPlatform,
    telegramMonitorTaskId,
    telegramMonitorTasks,
    telegramMonitorTasksLoading,
    twitterMonitorTaskId,
    twitterMonitorTasks,
    twitterMonitorTasksLoading,
    discordMonitorTaskId,
    discordMonitorTasks,
    discordMonitorTasksLoading,
  } = useSocialMediaAlertState()
  const marketType = ref('FUTURES')
  const userPreferredMarketType = ref('FUTURES')
  const alertPriceType = ref('LAST')
  const symbol = ref('')
  const quoteCurrency = ref('USDT')
  const {
    pmPriceType,
    alertNormalizePmOutcomeSide,
    alertReadStoredPmOutcomeSide,
    alertNormalizePmIdentifierMode,
    alertReadStoredPmIdentifierMode,
    pmOutcomeSide,
    pmIdentifierMode,
    pmEventIdentifier,
    alertPmParsedTitle,
    alertPmParsedOptions,
    alertPmSelectedOption,
    alertPmIdentifierPickerResetKey,
    alertLastPmUrlOutcomeSide,
  } = usePredictionMarketAlertState()
  const { volatilityFormulaInput, volatilityFormulaConfirmed } = useVolatilityFormulaState()
  const {
    compositeFormulaInput,
    compositeFormulaConfirmed,
    compositeAvailableAlerts,
    compositeSelectedAlertId,
    compositeFormulaInputRef,
    compositeAlertMetaMap,
    compositeHoveredAlertId,
    compositeFormulaCursorPos,
  } = useCompositeAlertState()
  const triggerCondition = ref('CROSS')
  const triggerValue = ref('')
  const triggerFreq = ref(15)
  const queryDelayMs = ref('500')
  const fundingFetchDelaySeconds = ref('60')
  const rsiFetchDelaySeconds = ref('60')
  const volumeFetchDelaySeconds = ref('3')
  const compositeCalcDelayMs = ref('1000')
  const volumeUnit = ref('BASE')
  const volumeQuoteCompactUnit = ref('M')
  const isOnce = ref(false)
  const expiry = ref('FOREVER')
  const expiryTimeISO = ref('')
  const enableAudio = ref(true)
  const enableNotify = ref(false)
  const selectedAudio = ref(DEFAULT_ALERT_AUDIO_FILE)
  const alertSelectedAudioDefaultStorageKey = computed(() =>
    alertGetSelectedAudioDefaultStorageKey(alertMode.value),
  )
  const alertExpiryDefaultStorageKey = computed(() =>
    alertGetExpiryDefaultStorageKey(alertMode.value),
  )
  const calculatedPrice = ref('--')
  const pmCalculatedPrice = ref('--')
  const alertPreviewHasValue = ref(false)
  const pmPreviewHasValue = ref(false)
  const loadingDots = ref('.')
  const {
    pmPreviewValue,
    pmPreviewValueSuffix,
    alertPmIdentifierHeadingText,
    alertPmIdentifierPlaceholder,
    alertPmIsTokenIdMode,
    alertPmOutcomeSideForRequest,
    alertPmExecutionTokenId,
    alertPmSelectionConfirmed,
    alertPmProviderAccountMismatchReason,
    alertPmOutcomeLabels,
  } = usePredictionMarketAlertDisplay({
    pmCalculatedPrice,
    pmPreviewHasValue,
    loadingDots,
    alertPmParsedTitle,
    pmIdentifierMode,
    pmOutcomeSide,
    alertPmSelectedOption,
    pmEventIdentifier,
    props,
    alertPmParsedOptions,
  })
  let loadingTimer = null
  const volatilityFormulaInputRef = ref(null)
  let pollTimer = null
  let symbolStableTimer = null
  let skipNextStableTrigger = false
  let compositePollTimer = null
  let alertSkipNextModeStorageApply = false
  const {
    alertShortTaskId,
    alertCompositeShortId,
    alertIsCompositeMode,
    alertIsCompositeArithmeticMode,
    alertIsCompositeLogicMode,
    alertCompositeSupportedOperators,
    alertCompositeSupportText,
    alertCompositeSupportTextDisplay,
    alertCompositeFormulaPlaceholder,
  } = useCompositeAlertDisplay({
    alertMode,
  })
  const { alertVolatilityFormulaPlaceholder, alertVolatilityFormulaTooltipExamples } =
    useVolatilityFormulaHelp()
  const {
    alertCompositeArithmeticTooltipExamples,
    alertCompositeLogicTooltipExamples,
    alertCompositeFormulaTooltipTitle,
    alertCompositeFormulaTooltipIntro,
    alertCompositeFormulaTooltipExamples,
    alertBuildFormulaExampleSegments,
    alertResolveCompositeMeta,
  } = useCompositeAlertHelp({
    alertIsCompositeLogicMode,
    compositeAlertMetaMap,
    alertCompositeShortId,
  })
  const {
    selectedAccountIsDemo,
    singleTradePairSelection,
    alertIsSinglePairMode,
    resolveAlertAutoSwitchBinanceUsdcQuote,
    applyAlertAutoSwitchBinanceUsdcQuote,
  } = useAlertTradePair({
    props,
    symbol,
    quoteCurrency,
    selectedExchangeId,
    alertMode,
    marketType,
    get alertEffectiveMarketType() {
      return alertEffectiveMarketType
    },
    autoSwitchBinanceUsdc,
    isBinanceUsdcPair,
  })
  const alertSubmitBlocked = computed(() => {
    if (selectedExchangeId.value !== 'hyperliquid') return false
    return alertIsSinglePairMode.value ? singleTradePairSelection.submitBlocked.value : false
  })
  const alertHyperliquidDexMap = computed(() => {
    const mapping = {}
    if (selectedExchangeId.value !== 'hyperliquid') return mapping
    if (alertIsSinglePairMode.value) {
      const key = String(symbol.value || '')
        .trim()
        .toUpperCase()
      const dex = String(singleTradePairSelection.selectedDexType.value || '').trim()
      if (key && dex) mapping[key] = dex
      return mapping
    }
    return mapping
  })
  const alertSubmitButtonText = computed(() => {
    if (alertSubmitBlocked.value) return tGlobal('ui.app.text.hyperliquid_trade_pair_confirm_first')
    return props.mode === 'EMBEDDED'
      ? tGlobal('strategy.strategy_alert.text.confirm_configuration')
      : tGlobal('strategy.strategy_alert.text.set_alert')
  })
  const {
    alertScheduledTimeInputMode,
    alertScheduledTimeComplete,
    alertScheduledTimeAllowsRepeated,
  } = useScheduledAlertMode({
    get scheduledYear() {
      return scheduledYear
    },
    get scheduledMonth() {
      return scheduledMonth
    },
    get scheduledDay() {
      return scheduledDay
    },
    get scheduledHour() {
      return scheduledHour
    },
    get scheduledMinute() {
      return scheduledMinute
    },
  })
  const { alertTimerHasAnyUnit } = useTimerAlertCompleteness({
    get timerHours() {
      return timerHours
    },
    get timerMinutes() {
      return timerMinutes
    },
    get timerSeconds() {
      return timerSeconds
    },
  })
  const alertSinglePairModes = new Set([
    'SINGLE',
    'AVERAGE',
    'FUNDING',
    'RSI',
    'VOLUME',
    'VOLUME_VOLATILITY_SINGLE',
    'VOLATILITY_SINGLE',
  ])
  const alertRequiresSymbol = computed(
    () => alertSinglePairModes.has(alertMode.value) && !alertIsPredictionMarketMode.value,
  )
  const alertTradePairCompleteForSubmit = computed(
    () =>
      !alertRequiresSymbol.value ||
      isTradePairCompleteForConvenientQuoteMode({
        convenientQuoteUnitEnabled: convenientQuoteUnitEnabled.value,
        symbol: symbol.value,
        quoteCurrency: quoteCurrency.value,
      }),
  )
  const alertRequiresTriggerThreshold = computed(
    () =>
      !['FUNDING', 'TIMER', 'SCHEDULED_TIME', 'COMPOSITE_LOGIC', SOCIAL_MEDIA_ALERT_MODE].includes(
        alertMode.value,
      ),
  )
  const alertRequiresPriceTypeSelection = computed(() =>
    [
      'SINGLE',
      'AVERAGE',
      'VOLATILITY_SINGLE',
      'VOLATILITY_FORMULA',
      'PM_PRICE',
      'PM_VOLATILITY',
    ].includes(alertMode.value),
  )
  const {
    alertIsAverageMode,
    averageWindowPartOrder,
    averageWindowParts,
    averageWindowSeconds,
    alertAveragePartInput,
  } = useAverageAlertWindow({
    alertMode,
    get alertScheduleStorageWrite() {
      return alertScheduleStorageWrite
    },
  })
  const alertIsPredictionMarketMode = computed(
    () =>
      PM_ALERT_MODE_VALUES.has(alertMode.value) ||
      (alertIsAverageMode.value && marketType.value === 'PM'),
  )
  const alertIsPredictionMarketPriceMode = computed(
    () => alertMode.value === 'PM_PRICE' || (alertIsAverageMode.value && marketType.value === 'PM'),
  )
  const {
    alertIsSocialMediaMode,
    alertDiscordSocialMediaPlatformIconHtml,
    alertTelegramSocialMediaPlatformIconHtml,
    alertTwitterSocialMediaPlatformIconHtml,
    socialMediaPlatformOptions,
    alertSelectedSocialMediaPlatform,
    alertIsTelegramSocialMediaPlatform,
    alertIsTwitterSocialMediaPlatform,
    alertIsDiscordSocialMediaPlatform,
    telegramMonitorTaskOptions,
    selectedTelegramMonitorTask,
    selectedTelegramMonitorTaskLabel,
    twitterMonitorTaskOptions,
    selectedTwitterMonitorTask,
    selectedTwitterMonitorTaskLabel,
    discordMonitorTaskOptions,
    selectedDiscordMonitorTask,
    selectedDiscordMonitorTaskLabel,
    socialMediaMonitorTaskId,
    socialMediaMonitorTaskOptions,
    selectedSocialMediaMonitorTaskLabel,
    loadTelegramMonitorTasksForAlert,
    loadTwitterMonitorTasksForAlert,
    loadDiscordMonitorTasksForAlert,
    loadCurrentSocialMediaMonitorTasksForAlert,
    ensureSocialMediaAlertResources,
  } = useSocialMediaAlert({
    alertMode,
    SOCIAL_MEDIA_ALERT_MODE,
    SOCIAL_MEDIA_PLATFORM_DISCORD,
    SOCIAL_MEDIA_PLATFORM_TWITTER,
    SOCIAL_MEDIA_PLATFORM_TELEGRAM,
    socialMediaPlatform,
    telegramMonitorTasks,
    telegramMonitorTaskId,
    twitterMonitorTasks,
    twitterMonitorTaskId,
    discordMonitorTasks,
    discordMonitorTaskId,
    telegramMonitorTasksLoading,
    twitterMonitorTasksLoading,
    discordMonitorTasksLoading,
  })
  const {
    alertRequiresIndicatorTimeframe,
    alertRequiresVolatilityFormula,
    alertRequiresCompositeFormula,
    alertRequiresVolatilityWindow,
    alertRequiresTriggerCooldown,
    alertRequiresDelayInput,
    alertSubmitBlockedReason,
  } = useAlertValidation({
    get alertTriggerCountValid() { return alertTriggerCountControl.valid },
    alertMode,
    get alertTriggerCooldownLocked() {
      return alertTriggerCooldownLocked
    },
    get alertUsesDelaySetting() {
      return alertUsesDelaySetting
    },
    alertIsAverageMode,
    averageWindowSeconds,
    props,
    alertIsPredictionMarketMode,
    alertSubmitBlocked,
    pmEventIdentifier,
    alertPmSelectionConfirmed,
    alertPmProviderAccountMismatchReason,
    alertIsSocialMediaMode,
    socialMediaPlatformOptions,
    alertSelectedSocialMediaPlatform,
    socialMediaMonitorTaskId,
    alertRequiresSymbol,
    alertTradePairCompleteForSubmit,
    alertTimerHasAnyUnit,
    alertScheduledTimeComplete,
    get alertScheduledTimeValid() {
      return alertScheduledTimeValid
    },
    alertScheduledTimeInputMode,
    get isScheduledTimeExpired() {
      return isScheduledTimeExpired
    },
    compositeFormulaConfirmed,
    volatilityFormulaInput,
    volatilityFormulaConfirmed,
    get alertIndicatorTimeframeValue() {
      return alertIndicatorTimeframeValue
    },
    alertRequiresPriceTypeSelection,
    alertPriceType,
    triggerFreq,
    get averageSampleDelayValid() {
      return averageSampleDelayValid
    },
    get alertDelayInput() {
      return alertDelayInput
    },
    alertRequiresTriggerThreshold,
    triggerValue,
    get alertGetCurrentVolatilityWindowSeconds() {
      return alertGetCurrentVolatilityWindowSeconds
    },
    get volumeTimeframe() {
      return volumeTimeframe
    },
  })
  const {
    alertNormalizeMarketType,
    alertShowMarketTypeControl,
    alertMarketTypeLockedToFutures,
    alertTriggerCountLockedToSingle,
    alertEffectiveMarketType,
    alertEffectiveIsOnce: alertRuleIsOnce,
  } = useAlertMarketState({
    alertMode,
    alertScheduledTimeAllowsRepeated,
    alertIsAverageMode,
    marketType,
    userPreferredMarketType,
    isOnce,
  })
  const alertTriggerCountControl = provideAlertTriggerCount({
    props, alertMode, isOnce, lockedToSingle: alertTriggerCountLockedToSingle,
    isLocked, ruleIsOnce: alertRuleIsOnce,
  })
  const alertEffectiveIsOnce = computed(() => alertTriggerCountControl.valid.value && alertTriggerCountControl.limit.value === 1)
  const {
    alertNormalizeVolumeUnit,
    alertGetAvailableVolumeUnits,
    alertGetLockedVolumeUnit,
    alertVolumeUnitRelevantModes,
    alertIsVolumeUnitRelevant,
    alertAvailableVolumeUnits,
    alertLockedVolumeUnit,
    alertVolumeUnitLocked,
    alertVolumeUnitSelectorOptions,
    alertVolumeUnitLabel,
    alertIsVolumeQuoteCompactMode,
    alertResolveVolumeQuoteCompactUnit,
    alertReadStoredVolumeQuoteCompactUnit,
    alertPersistVolumeQuoteCompactUnit,
    alertApplyVolumeQuoteCompactUnitRule,
  } = useVolumeAlertUnits({
    alertMode,
    selectedExchangeId,
    alertEffectiveMarketType,
    marketType,
    symbol,
    quoteCurrency,
    volumeUnit,
    alertNormalizeMode,
    get alertReadModeScopedStorage() {
      return alertReadModeScopedStorage
    },
    get alertPersistModeScopedStorage() {
      return alertPersistModeScopedStorage
    },
    volumeQuoteCompactUnit,
  })
  const {
    alertFormatTriggerThresholdForDisplay,
    alertNormalizeTriggerThresholdForStorage,
    alertShowVolumeQuoteThresholdCompact,
  } = useAlertThresholdFormat({
    alertMode,
    volumeUnit,
    volumeQuoteCompactUnit,
    alertIsPredictionMarketPriceMode,
    alertIsVolumeQuoteCompactMode,
  })
  const {
    alertGetVolumeUnitStorageKey,
    alertScheduleStorageWrite,
    alertScheduleStorageRemoval,
    alertReadStoredVolumeUnit,
    alertPersistVolumeUnit,
    alertNormalizeCurrentVolumeUnit,
    alertApplyVolumeUnitRule,
  } = useVolumeAlertUnitPreferences({
    alertNormalizeVolumeUnit,
    alertIsVolumeUnitRelevant,
    volumeUnit,
    alertLockedVolumeUnit,
    alertAvailableVolumeUnits,
    alertVolumeUnitRelevantModes,
    alertNormalizeMode,
    alertEffectiveMarketType,
    marketType,
    selectedExchangeId,
    alertGetLockedVolumeUnit,
    alertGetAvailableVolumeUnits,
  })
  const { alertNormalizePriceType, alertGetAvailablePriceTypes, alertPriceTypeRelevantModes } =
    useAlertPriceTypeAvailability({
      alertIsPredictionMarketMode,
    })
  const {
    alertDelayQueryModes,
    alertDelayCompositeModes,
    alertIsPriceTypeRelevant,
    alertUsesPricePolling,
    alertHideDelayControl,
    alertTriggerCooldownLocked,
    alertDelayMode,
    alertUsesDelaySetting,
  } = useAlertDelayMode({
    SOCIAL_MEDIA_ALERT_MODE,
    alertPriceTypeRelevantModes,
    alertMode,
  })
  const { alertAvailablePriceTypes } = useAlertPriceTypeChoices({
    alertGetAvailablePriceTypes,
    selectedExchangeId,
    alertEffectiveMarketType,
    marketType,
  })
  const { alertVolatilityFormulaQuoteCurrency, alertVolatilityFormulaUnitText } =
    useVolatilityFormulaUnits({
      selectedExchangeId,
    })
  const ALERT_VOLATILITY_WINDOW_STORAGE_MODES = new Set([
    'VOLATILITY_SINGLE',
    'VOLUME_VOLATILITY_SINGLE',
    'VOLATILITY_FORMULA',
    'PM_VOLATILITY',
  ])
  const { alertUsesMarketTypeStorage, alertReadStoredMarketType, alertPersistMarketType } =
    useAlertMarketPreferences({
      alertNormalizeMode,
      get alertReadModeScopedStorage() {
        return alertReadModeScopedStorage
      },
      predictionMarketEnabled,
      alertNormalizeMarketType,
      get alertPersistModeScopedStorage() {
        return alertPersistModeScopedStorage
      },
    })
  const { alertUsesPriceTypeStorage, alertReadStoredPriceType, alertPersistPriceType } =
    useAlertPriceTypePreferences({
      alertPriceTypeRelevantModes,
      alertNormalizeMode,
      alertNormalizePriceType,
      get alertReadModeScopedStorage() {
        return alertReadModeScopedStorage
      },
      get alertPersistModeScopedStorage() {
        return alertPersistModeScopedStorage
      },
    })
  const {
    alertUsesVolatilityWindowStorage,
    alertGetVolatilityWindowUnitMeta,
    alertReadStoredVolatilityWindowSeconds,
    alertPersistVolatilityWindowSeconds,
    alertSetVolatilityWindowDisplay,
    alertGetCurrentVolatilityWindowSeconds,
    alertApplyVolatilityWindowRule,
  } = useVolatilityAlertWindow({
    ALERT_VOLATILITY_WINDOW_STORAGE_MODES,
    alertNormalizeMode,
    get volumeTimeframe() {
      return volumeTimeframe
    },
    get alertReadModeScopedStorage() {
      return alertReadModeScopedStorage
    },
    get alertPersistModeScopedStorage() {
      return alertPersistModeScopedStorage
    },
    alertMode,
    get volatilityMin() {
      return volatilityMin
    },
    get volatilitySec() {
      return volatilitySec
    },
  })
  const {
    alertNormalizeCurrentPriceType,
    alertApplyPriceTypeRule,
    ALERT_PM_PRICE_TYPE_LABEL_KEY_MAP,
    alertPriceTypeLabel,
    alertCanTogglePriceType,
    alertCyclePriceType,
  } = useAlertPriceTypeControl({
    alertAvailablePriceTypes,
    alertNormalizePriceType,
    alertPriceType,
    alertNormalizeMode,
    alertUsesPriceTypeStorage,
    alertReadStoredPriceType,
    alertIsPredictionMarketMode,
    alertIsPriceTypeRelevant,
  })
  const { alertApplyMarketTypeRule, alertNormalizeIsOnce, alertApplyTriggerCountRule } =
    useAlertMarketRules({
      marketType,
      alertReadStoredMarketType,
      predictionMarketEnabled,
      alertNormalizeMarketType,
      userPreferredMarketType,
      alertNormalizeMode,
      isOnce,
      get alertReadStoredTriggerCount() {
        return alertReadStoredTriggerCount
      },
    })
  const {
    alertNormalizeModeStorageKey,
    alertGetModeScopedStorageKey,
    alertReadModeScopedStorage,
    alertPersistModeScopedStorage,
    alertNormalizeBooleanValue,
  } = useAlertPreferenceStorage({
    alertNormalizeMode,
    alertScheduleStorageRemoval,
    alertScheduleStorageWrite,
  })
  const {
    alertGetTriggerFreqStorageKey,
    alertNormalizeTriggerFreqValue,
    alertGetTriggerFreqDefaultValue,
    alertReadStoredTriggerFreq,
    alertPersistTriggerFreq,
    alertApplyTriggerCooldownRule,
  } = useAlertCooldownPreferences({
    alertNormalizeModeStorageKey,
    alertNormalizeMode,
    alertScheduleStorageWrite,
    triggerFreq,
  })
  const {
    ALERT_TRIGGER_THRESHOLD_STORAGE_MODES,
    alertGetTriggerThresholdStorageKey,
    alertUsesTriggerThresholdStorage,
    alertReadStoredTriggerThreshold,
    alertPersistTriggerThreshold,
    alertApplyTriggerThresholdRule,
  } = useAlertThresholdPreferences({
    alertNormalizeModeStorageKey,
    alertNormalizeMode,
    alertNormalizeTriggerThresholdForStorage,
    alertScheduleStorageRemoval,
    alertScheduleStorageWrite,
    triggerValue,
    alertFormatTriggerThresholdForDisplay,
  })
  const ALERT_SYMBOL_STABLE_MS = 2000
  const ALERT_QUERY_DELAY_DEFAULT_MS = 1000
  const ALERT_FUNDING_FETCH_DELAY_DEFAULT_SECONDS = 60
  const ALERT_RSI_FETCH_DELAY_DEFAULT_SECONDS = 60
  const ALERT_VOLUME_FETCH_DELAY_DEFAULT_SECONDS = 3
  const ALERT_COMPOSITE_CALC_DELAY_DEFAULT_MS = 1000
  const {
    ALERT_TRIGGER_CONDITION_STORAGE_MODES,
    alertUsesTriggerConditionStorage,
    alertNormalizeTriggerConditionValue,
    alertReadStoredTriggerCondition,
    alertPersistTriggerCondition,
    alertApplyTriggerConditionRule,
    alertGetTriggerCountDefaultValue,
    alertReadStoredTriggerCount,
  } = useAlertConditionPreferences({
    alertNormalizeMode,
    alertReadModeScopedStorage,
    alertPersistModeScopedStorage,
    triggerCondition,
    alertNormalizeBooleanValue,
  })
  const {
    alertReadStoredTimerInitialTrigger,
    alertPersistTimerInitialTrigger,
    alertApplyTimerInitialTriggerRule,
  } = useTimerAlertPreferences({
    alertNormalizeMode,
    alertNormalizeBooleanValue,
    alertReadModeScopedStorage,
    alertPersistModeScopedStorage,
    get timerInitialTrigger() {
      return timerInitialTrigger
    },
  })
  const {
    alertGetSelectedAudioDefaultStorageKey,
    alertReadStoredSelectedAudio,
    alertPersistSelectedAudio,
    alertGetExpiryDefaultStorageKey,
    alertNormalizeExpiryValue,
    alertReadStoredExpiry,
    alertPersistExpiry,
    alertReadStoredEnableAudio,
    alertPersistEnableAudio,
    alertReadStoredEnableNotify,
    alertPersistEnableNotify,
  } = useAlertNotificationPreferences({
    alertGetModeScopedStorageKey,
    alertReadModeScopedStorage,
    alertPersistModeScopedStorage,
    alertNormalizeBooleanValue,
  })
  const {
    alertNormalizeQueryDelayMs,
    alertNormalizeFetchDelaySeconds,
    alertNormalizeCompositeCalcDelayMs,
    alertUsesDelayStorage,
    alertNormalizeDelayValueByMode,
    alertReadStoredDelayValue,
    alertPersistDelayValue,
    alertApplyDelayRule,
  } = useAlertDelayPreferences({
    ALERT_QUERY_DELAY_DEFAULT_MS,
    ALERT_FUNDING_FETCH_DELAY_DEFAULT_SECONDS,
    ALERT_COMPOSITE_CALC_DELAY_DEFAULT_MS,
    alertNormalizeMode,
    alertDelayQueryModes,
    alertDelayCompositeModes,
    ALERT_RSI_FETCH_DELAY_DEFAULT_SECONDS,
    ALERT_VOLUME_FETCH_DELAY_DEFAULT_SECONDS,
    alertReadModeScopedStorage,
    alertPersistModeScopedStorage,
    get setAverageSampleDelayMs() {
      return setAverageSampleDelayMs
    },
    fundingFetchDelaySeconds,
    rsiFetchDelaySeconds,
    volumeFetchDelaySeconds,
    compositeCalcDelayMs,
    queryDelayMs,
  })
  const { alertApplyExpiryRule, alertApplyNotificationPreferenceRule } = useAlertNotificationRules({
    alertNormalizeMode,
    expiry,
    alertNormalizeExpiryValue,
    alertReadStoredExpiry,
    enableAudio,
    alertNormalizeBooleanValue,
    alertReadStoredEnableAudio,
    enableNotify,
    alertReadStoredEnableNotify,
    selectedAudio,
    alertReadStoredSelectedAudio,
  })
  const {
    averageEvaluationMode,
    averageEvaluationOptions,
    averageSampleValue,
    averageSampleUnit,
    averageSampleUnitMeta,
    averageSampleDelayMs,
    averageSampleDelayValid,
    cycleAverageSampleUnit,
    setAverageSampleDelayMs,
  } = useAverageAlertSampling({
    triggerCondition,
  })
  const {
    alertDelayLabelKey,
    alertDelayTooltipKey,
    alertDelayUnitKey,
    alertDelayInput,
    alertNormalizeDelayInput,
  } = useAlertDelayControl({
    alertIsAverageMode,
    alertDelayMode,
    alertIsSocialMediaMode,
    alertMode,
    averageSampleValue,
    fundingFetchDelaySeconds,
    rsiFetchDelaySeconds,
    alertNormalizeFetchDelaySeconds,
    volumeFetchDelaySeconds,
    ALERT_VOLUME_FETCH_DELAY_DEFAULT_SECONDS,
    get alertVolumeDelayUnitMeta() {
      return alertVolumeDelayUnitMeta
    },
    compositeCalcDelayMs,
    queryDelayMs,
    ALERT_FUNDING_FETCH_DELAY_DEFAULT_SECONDS,
    ALERT_RSI_FETCH_DELAY_DEFAULT_SECONDS,
    alertNormalizeCompositeCalcDelayMs,
    alertNormalizeQueryDelayMs,
  })
  onMounted(() => {
    if (!props.presetData) {
      alertApplyMarketTypeRule(alertMode.value)
      alertApplyPriceTypeRule(alertMode.value)
      alertApplyVolumeUnitRule(alertMode.value)
      alertApplyVolumeQuoteCompactUnitRule(alertMode.value)
      alertApplyTriggerCountRule(alertMode.value)
      alertApplyTimerInitialTriggerRule(alertMode.value)
      alertApplyTriggerCooldownRule(alertMode.value)
      alertApplyTriggerThresholdRule(alertMode.value)
      alertApplyTriggerConditionRule(alertMode.value)
      alertApplyDelayRule(alertMode.value)
      alertApplyExpiryRule(alertMode.value)
      alertApplyNotificationPreferenceRule(alertMode.value)
      alertApplyVolatilityWindowRule(alertMode.value)
    }

    if (typeof window !== 'undefined') {
      window.addEventListener(
        FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
        handleFrontendPollingSettingsUpdated,
      )
    }

    void ensureSocialMediaAlertResources()
  })
  watchSocialMediaAlert({
    alertIsSocialMediaMode,
    platformStorageKey: ALERT_SOCIAL_MEDIA_PLATFORM_DEFAULT_STORAGE_KEY,
    alertSelectedSocialMediaPlatform,
    socialMediaPlatform,
    SOCIAL_MEDIA_PLATFORM_TWITTER,
    ensureSocialMediaAlertResources,
    socialMediaPlatformOptions,
    telegramMonitorTaskId,
    twitterMonitorTaskId,
    discordMonitorTaskId,
    telegramMonitorTaskOptions,
    twitterMonitorTaskOptions,
    discordMonitorTaskOptions,
    SOCIAL_MEDIA_PLATFORM_TELEGRAM,
    SOCIAL_MEDIA_PLATFORM_DISCORD,
  })
  watchAlertPreferences({
    triggerFreq,
    alertPersistTriggerFreq,
    alertMode,
    triggerCondition,
    alertPersistTriggerCondition,
    isOnce,
    expiry,
    alertPersistExpiry,
    enableAudio,
    alertPersistEnableAudio,
    enableNotify,
    alertPersistEnableNotify,
    selectedAudio,
    alertPersistSelectedAudio,
    queryDelayMs,
    alertDelayMode,
    alertPersistDelayValue,
    fundingFetchDelaySeconds,
    rsiFetchDelaySeconds,
    volumeFetchDelaySeconds,
    volumeUnit,
    alertIsVolumeUnitRelevant,
    alertEffectiveMarketType,
    marketType,
    alertPersistVolumeUnit,
    selectedExchangeId,
    alertNormalizeCurrentVolumeUnit,
    alertNormalizeMode,
    alertNormalizeTriggerThresholdForStorage,
    triggerValue,
    volumeQuoteCompactUnit,
    alertNormalizeVolumeUnit,
    alertResolveVolumeQuoteCompactUnit,
    alertReadStoredVolumeQuoteCompactUnit,
    alertPersistVolumeQuoteCompactUnit,
    alertFormatTriggerThresholdForDisplay,
    get alertCanStartAutoPoll() {
      return alertCanStartAutoPoll
    },
    get alertManualRefresh() {
      return alertManualRefresh
    },
    compositeCalcDelayMs,
  })
  const {
    rsiTimeframe,
    rsiThreshold,
    volumeTimeframe,
    alertGetVolumeDelayUnitMeta,
    alertVolumeDelayUnitMeta,
    alertVolatilityWindowUnitMeta,
    alertIndicatorTimeframeLabel,
    alertIndicatorTimeframeOptions,
    alertIndicatorTimeframeStorageKey,
    alertIndicatorTimeframeLockKey,
    alertIndicatorTimeframeValue,
  } = useAlertIndicatorTimeframe({
    alertGetVolatilityWindowUnitMeta,
    alertMode,
    canApplyIndicatorDefault: () => props.mode === 'STANDALONE' && !props.presetData,
    selectedExchangeId,
    volumeTimeframeOptions,
    alertEffectiveMarketType,
    marketType,
    timeframeOptions,
    alertGetCurrentVolatilityWindowSeconds,
    alertSetVolatilityWindowDisplay,
    get alertCanStartAutoPoll() {
      return alertCanStartAutoPoll
    },
    get alertManualRefresh() {
      return alertManualRefresh
    },
  })
  const {
    timerHours,
    timerMinutes,
    timerSeconds,
    timerIntervalPartOrder,
    alertHandleTimerIntervalPartInput,
    timerDelayHour,
    timerDelayMinute,
    timerInitialTrigger,
    alertParseTimerUnit,
    alertParseTimerDelayUnit,
    alertTimerIntervalSeconds,
    alertTimerDelaySeconds,
    alertFormatTimerFirstTriggerAt,
    alertTimerFirstTriggerPreview,
    alertTimerInitialTriggerButtonText,
    alertTimerInitialTriggerTooltip,
    alertToggleTimerInitialTrigger,
    alertTimerDelayStartTimeHint,
    alertAddTimerDelayHour24,
  } = useTimerAlert({
    get scheduledTimeRefreshTrigger() {
      return scheduledTimeRefreshTrigger
    },
    isLocked,
    alertPersistTimerInitialTrigger,
    alertMode,
  })
  const { scheduledYear, scheduledMonth, scheduledDay, scheduledHour, scheduledMinute } =
    useScheduledAlertState()
  const {
    alertReadStoredVolatilityDirection,
    volatilityDirection,
    priceVolatilityUnit,
    volatilityMin,
    volatilitySec,
    volDirectionOptions,
  } = useVolatilityAlertState()
  const { previewLabel, alertPreviewValue } = useAlertPreviewDisplay({
    alertMode,
    calculatedPrice,
    alertPreviewHasValue,
    loadingDots,
    alertIsVolumeQuoteCompactMode,
    volumeUnit,
  })
  const {
    volatilityFormulaCursorPos,
    alertUpdateVolatilityFormulaCursor,
    alertHandleVolatilityFormulaInput,
    alertGetVolatilityFormulaSuggestionData,
    volatilityFormulaGhostInput,
    alertHandleVolatilityFormulaTab,
  } = useVolatilityFormulaEditor({
    volatilityFormulaInput,
    alertMode,
    props,
    volatilityFormulaInputRef,
    get alertTriggerFromTabCompletion() {
      return alertTriggerFromTabCompletion
    },
  })
  watchAlertEmbeddedPreset({
    props,
    expiryTimeISO,
    alertMode,
    priceVolatilityUnit,
    alertApplyTriggerConditionRule,
    averageEvaluationMode,
    averageSampleUnit,
    averageWindowParts,
    setAverageSampleDelayMs,
    triggerValue,
    expiry,
    triggerFreq,
    isOnce,
    enableAudio,
    enableNotify,
    marketType,
    alertTriggerCooldownLocked,
  })
  const { alertGetSuggestion, suggestedSingle, alertTriggerFromTabCompletion, handleTabComplete } =
    useAlertSymbolCompletion({
      props,
      symbol,
      get skipNextStableTrigger() {
        return skipNextStableTrigger
      },
      set skipNextStableTrigger(value) {
        skipNextStableTrigger = value
      },
      get alertManualRefresh() {
        return alertManualRefresh
      },
    })
  const {
    alertNormalizeCompositeRefMeta,
    alertMergeCompositeMetaEntries,
    alertShouldIncludeCompositeSource,
    alertFetchCompositeAlerts,
    alertStopCompositePolling,
    alertStartCompositePolling,
  } = useCompositeAlertSources({
    alertShortTaskId,
    compositeAlertMetaMap,
    alertMode,
    alertCompositeShortId,
    compositeAvailableAlerts,
    compositeSelectedAlertId,
    get compositePollTimer() {
      return compositePollTimer
    },
    set compositePollTimer(value) {
      compositePollTimer = value
    },
  })
  const {
    alertNormalizeCompositeFormulaDisplay,
    alertBuildCompositeShortIdLookup,
    alertParseCompositeFormulaInput,
    compositeFormulaGhostInput,
    alertGetCompositeSuggestionData,
    alertResolveCompositeActiveRefTaskId,
    alertCompositeTokenPayload,
    alertCompositeUniqueRefsPayload,
    alertBuildCompositeDisplayFormula,
  } = useCompositeFormulaParser({
    compositeAlertMetaMap,
    compositeFormulaInput,
    compositeFormulaCursorPos,
    alertIsCompositeMode,
    compositeAvailableAlerts,
    alertResolveCompositeMeta,
  })
  const {
    alertResetCompositeFormulaState,
    alertInsertCompositeTextAtCursor,
    alertUpdateCompositeInputCursor,
    alertHandleCompositeInput,
    alertInsertCompositeBracket,
    alertHandleCompositeAddAlert,
    alertSetCompositeHoveredAlert,
  } = useCompositeFormulaEditor({
    compositeFormulaInput,
    compositeFormulaCursorPos,
    compositeFormulaConfirmed,
    compositeFormulaInputRef,
    alertResolveCompositeActiveRefTaskId,
    alertNormalizeCompositeFormulaDisplay,
    alertIsCompositeLogicMode,
    isLocked,
    alertResolveCompositeMeta,
    compositeHoveredAlertId,
  })
  const {
    alertNormalizeCompositeArithmeticExpressionForEval,
    alertValidateCompositeFormula,
    alertRestoreCompositeFormulaInputFromPresetData,
    alertHandleCompositeEditorKeydown,
    alertHandleCompositeTab,
  } = useCompositeFormulaValidation({
    alertParseCompositeFormulaInput,
    alertIsCompositeLogicMode,
    compositeSelectedAlertId,
    alertMergeCompositeMetaEntries,
    compositeFormulaInput,
    alertNormalizeCompositeFormulaDisplay,
    alertResolveCompositeMeta,
    compositeFormulaCursorPos,
    alertSetCompositeHoveredAlert,
    compositeFormulaConfirmed,
    alertIsCompositeMode,
    isLocked,
    get alertConfirmCompositeFormula() {
      return alertConfirmCompositeFormula
    },
    compositeFormulaInputRef,
    alertCompositeSupportedOperators,
    alertGetCompositeSuggestionData,
    alertResolveCompositeActiveRefTaskId,
    alertInsertCompositeBracket,
  })
  const { alertStartLoadingAnim, alertStopLoadingAnim } = useAlertPreviewValues({
    get loadingTimer() {
      return loadingTimer
    },
    set loadingTimer(value) {
      loadingTimer = value
    },
    loadingDots,
  })
  const { alertExtractVolatilityFormulaSymbols, alertResetVolatilityFormulaState } =
    useVolatilityFormulaRestore({
      volatilityFormulaInput,
      volatilityFormulaCursorPos,
      volatilityFormulaConfirmed,
    })
  const { alertResolveCopiedPmTokenId } = usePredictionMarketCopiedToken()
  const {
    alertResetPreviewValue,
    alertResetPmPreviewValue,
    alertSetPreviewValue,
    alertSetPmPreviewValue,
  } = useAlertPreviewResults({
    alertPreviewHasValue,
    calculatedPrice,
    pmPreviewHasValue,
    pmCalculatedPrice,
  })
  const { alertResetPmResolvedSelectionState } = usePredictionMarketSelectionReset({
    alertPmParsedTitle,
    alertPmParsedOptions,
    alertPmSelectedOption,
    alertPmIdentifierPickerResetKey,
    alertResetPmPreviewValue,
    alertResetPreviewValue,
  })
  const { alertRestoreVolatilityFormulaInputFromPresetData } = useVolatilityFormulaPreset({
    volatilityFormulaInput,
    volatilityFormulaCursorPos,
    volatilityFormulaConfirmed,
  })
  const { alertCollectSymbolsForMode, alertCanStartAutoPoll } = useAlertPollingEligibility({
    alertMode,
    symbol,
    alertExtractVolatilityFormulaSymbols,
    volatilityFormulaInput,
    props,
    alertTradePairCompleteForSubmit,
    alertSubmitBlocked,
    alertIsPredictionMarketMode,
    alertPmExecutionTokenId,
  })
  watchAlertCopiedPreset({
    expiryTimeISO,
    props,
    alertNormalizeMode,
    get alertSkipNextModeStorageApply() {
      return alertSkipNextModeStorageApply
    },
    set alertSkipNextModeStorageApply(value) {
      alertSkipNextModeStorageApply = value
    },
    alertMode,
    rsiTimeframe,
    volumeTimeframe,
    alertApplyMarketTypeRule,
    alertApplyPriceTypeRule,
    alertApplyVolumeUnitRule,
    alertApplyVolumeQuoteCompactUnitRule,
    alertApplyTriggerCountRule,
    alertApplyTriggerCooldownRule,
    alertApplyTriggerThresholdRule,
    averageEvaluationMode,
    alertApplyTriggerConditionRule,
    volatilityDirection,
    priceVolatilityUnit,
    marketType,
    averageSampleUnit,
    averageWindowParts,
    alertSetVolatilityWindowDisplay,
    alertApplyDelayRule,
    alertApplyExpiryRule,
    alertApplyNotificationPreferenceRule,
    alertNormalizeBooleanValue,
    triggerValue,
    timerHours,
    timerMinutes,
    timerSeconds,
    timerDelayHour,
    timerDelayMinute,
    timerInitialTrigger,
    quoteCurrency,
    alertIsPredictionMarketMode,
    alertResolveCopiedPmTokenId,
    pmEventIdentifier,
    alertNormalizePmIdentifierMode,
    pmIdentifierMode,
    pmOutcomeSide,
    alertLastPmUrlOutcomeSide,
    alertPriceType,
    alertNormalizeCurrentPriceType,
    symbol,
    alertResetPmResolvedSelectionState,
    alertResetCompositeFormulaState,
    alertResetVolatilityFormulaState,
    SOCIAL_MEDIA_ALERT_MODE,
    socialMediaPlatform,
    telegramMonitorTaskId,
    twitterMonitorTaskId,
    discordMonitorTaskId,
    ensureSocialMediaAlertResources,
    alertRestoreCompositeFormulaInputFromPresetData,
    alertRestoreVolatilityFormulaInputFromPresetData,
  })
  const { alertToggleCondition } = useAlertConditionToggle({
    isLocked,
    triggerCondition,
    alertIsAverageMode,
    averageEvaluationMode,
  })
  const { alertCycleVolumeQuoteCompactThresholdUnit } = useVolumeThresholdUnitToggle({
    alertShowVolumeQuoteThresholdCompact,
    isLocked,
    alertNormalizeTriggerThresholdForStorage,
    triggerValue,
    alertMode,
    volumeQuoteCompactUnit,
    alertPersistVolumeQuoteCompactUnit,
    alertFormatTriggerThresholdForDisplay,
  })
  watchAverageCondition({
    alertMode,
    averageEvaluationMode,
    triggerCondition,
    alertIsAverageMode,
  })
  const { conditionLabel, alertTriggerAllowNegative, alertHandleTriggerInput } =
    useAlertThresholdInput({
      triggerCondition,
      alertMode,
      alertIsPredictionMarketPriceMode,
      triggerValue,
    })
  const { alertInsertVolatilityFormulaSymbolBlock, alertHandleVolatilityFormulaKeydown } =
    useVolatilityFormulaKeyboard({
      volatilityFormulaInputRef,
      volatilityFormulaInput,
      volatilityFormulaConfirmed,
      volatilityFormulaCursorPos,
      alertUpdateVolatilityFormulaCursor,
      get alertConfirmVolatilityFormula() {
        return alertConfirmVolatilityFormula
      },
    })
  const { alertHandleToggleQuote } = useAlertQuoteToggle({
    isLocked,
    convenientQuoteUnitEnabled,
    marketType,
    quoteCurrency,
    selectedExchangeId,
    selectedAccountIsDemo,
  })
  watchAlertMarketSelection({
    selectedExchangeId,
    quoteCurrency,
    selectedAccountIsDemo,
    convenientQuoteUnitEnabled,
    marketType,
    alertMode,
    alertIsAverageMode,
    alertNormalizeMarketType,
    userPreferredMarketType,
    alertPersistMarketType,
    alertApplyVolumeUnitRule,
    alertNormalizeCurrentPriceType,
    alertCanStartAutoPoll,
    get alertManualRefresh() {
      return alertManualRefresh
    },
    props,
    symbol,
    autoSwitchBinanceUsdc,
    binanceUsdcPairs,
    alertEffectiveMarketType,
    applyAlertAutoSwitchBinanceUsdcQuote,
  })
  const { alertConfirmCompositeFormula } = useCompositeFormulaConfirm({
    alertValidateCompositeFormula,
    compositeFormulaConfirmed,
  })
  const { alertConfirmVolatilityFormula } = useVolatilityFormulaConfirm({
    volatilityFormulaInput,
    volatilityFormulaConfirmed,
    get alertManualRefresh() {
      return alertManualRefresh
    },
  })
  const { alertToggleAudio, alertToggleNotify } = useAlertNotificationToggle({
    isLocked,
    enableAudio,
    enableNotify,
  })
  const { alertCalculatePreview } = useAlertPreviewRequest({
    alertStartLoadingAnim,
    alertMode,
    alertCollectSymbolsForMode,
    alertStopLoadingAnim,
    alertSetPreviewValue,
    alertResetPreviewValue,
    selectedExchangeId,
    props,
    alertVolatilityFormulaQuoteCurrency,
    quoteCurrency,
    alertIsPredictionMarketMode,
    alertPmExecutionTokenId,
    alertResetPmPreviewValue,
    pmPreviewHasValue,
    pmCalculatedPrice,
    alertPmSelectedOption,
    alertPriceType,
    alertSetPmPreviewValue,
    alertPreviewHasValue,
    calculatedPrice,
    alertHyperliquidDexMap,
    alertEffectiveMarketType,
    symbol,
    singleTradePairSelection,
    rsiTimeframe,
    volumeTimeframe,
    volumeUnit,
    volatilityFormulaInput,
  })
  const {
    alertStartPoll,
    alertStopPoll,
    alertStopSymbolStableTimer,
    handleFrontendPollingSettingsUpdated,
    alertScheduleStableTrigger,
    alertManualRefresh,
  } = useAlertPolling({
    alertCanStartAutoPoll,
    alertCalculatePreview,
    get pollTimer() {
      return pollTimer
    },
    set pollTimer(value) {
      pollTimer = value
    },
    get symbolStableTimer() {
      return symbolStableTimer
    },
    set symbolStableTimer(value) {
      symbolStableTimer = value
    },
    get compositePollTimer() {
      return compositePollTimer
    },
    set compositePollTimer(value) {
      compositePollTimer = value
    },
    alertStartCompositePolling,
    ALERT_SYMBOL_STABLE_MS,
  })
  const {
    handleAlertPmIdentifierParsed,
    handleAlertPmIdentifierSelected,
    handleAlertPmIdentifierCleared,
    handleAlertPmIdentifierParseError,
  } = usePredictionMarketSelection({
    alertPmParsedTitle,
    alertPmParsedOptions,
    pmIdentifierMode,
    alertNormalizePmIdentifierMode,
    alertPmSelectedOption,
    pmOutcomeSide,
    alertLastPmUrlOutcomeSide,
  })
  watchAlertPreviewInputs({
    symbol,
    volatilityFormulaInput,
    alertStopLoadingAnim,
    alertResetPreviewValue,
    get skipNextStableTrigger() {
      return skipNextStableTrigger
    },
    set skipNextStableTrigger(value) {
      skipNextStableTrigger = value
    },
    alertScheduleStableTrigger,
    pmEventIdentifier,
    pmOutcomeSide,
    pmIdentifierMode,
    alertIsPredictionMarketMode,
    alertResetPmPreviewValue,
    alertPmIsTokenIdMode,
    alertNormalizePmOutcomeSide,
    alertLastPmUrlOutcomeSide,
    alertScheduleStorageWrite,
    alertNormalizePmIdentifierMode,
    quoteCurrency,
    props,
    alertStopSymbolStableTimer,
    alertStopPoll,
    alertSubmitBlocked,
    get pollTimer() {
      return pollTimer
    },
    set pollTimer(value) {
      pollTimer = value
    },
    alertCalculatePreview,
    alertCanStartAutoPoll,
    alertManualRefresh,
    predictionMarketEnabled,
    alertMode,
    volatilityFormulaConfirmed,
  })
  watchAlertLifecycle({
    alertSetCompositeHoveredAlert,
    alertStopSymbolStableTimer,
    alertStopPoll,
    alertStopCompositePolling,
    alertStopLoadingAnim,
    handleFrontendPollingSettingsUpdated,
    alertMode,
    alertNormalizeMode,
    get alertSkipNextModeStorageApply() {
      return alertSkipNextModeStorageApply
    },
    set alertSkipNextModeStorageApply(value) {
      alertSkipNextModeStorageApply = value
    },
    alertResetPreviewValue,
    alertResetPmPreviewValue,
    alertApplyMarketTypeRule,
    alertApplyPriceTypeRule,
    alertApplyVolumeUnitRule,
    alertApplyVolumeQuoteCompactUnitRule,
    alertApplyTriggerCountRule,
    alertApplyTimerInitialTriggerRule,
    alertApplyTriggerCooldownRule,
    alertApplyTriggerThresholdRule,
    alertApplyTriggerConditionRule,
    alertApplyDelayRule,
    alertApplyExpiryRule,
    alertApplyNotificationPreferenceRule,
    alertApplyVolatilityWindowRule,
    alertResetCompositeFormulaState,
    symbol,
    alertResetVolatilityFormulaState,
    alertStartCompositePolling,
    alertIsAverageMode,
    alertNormalizeCurrentPriceType,
    isOnce,
    triggerFreq,
    expiry,
    alertCanStartAutoPoll,
    get pollTimer() {
      return pollTimer
    },
    set pollTimer(value) {
      pollTimer = value
    },
    alertStartPoll,
    selectedExchangeId,
    alertEffectiveMarketType,
    alertNormalizeCurrentVolumeUnit,
    alertCalculatePreview,
    alertPriceType,
    alertIsPriceTypeRelevant,
    alertPersistPriceType,
    alertManualRefresh,
    alertIsCompositeMode,
    compositeFormulaInput,
    compositeFormulaConfirmed,
    triggerValue,
    alertPersistTriggerThreshold,
  })
  const {
    alertOnVolatilityRatioBlur,
    alertOnPmPriceBlur,
    alertHandleTriggerBlur,
    alertFocusInputAtEnd,
  } = useAlertThresholdBlur({
    alertMode,
    triggerValue,
    priceVolatilityUnit,
    alertIsPredictionMarketPriceMode,
  })
  watchVolatilityWindow({
    volatilityMin,
    volatilitySec,
    alertUsesVolatilityWindowStorage,
    alertMode,
    alertPersistVolatilityWindowSeconds,
    alertGetCurrentVolatilityWindowSeconds,
    volumeTimeframe,
  })
  const scheduledTimeRefreshTrigger = ref(0)
  let scheduledTimeRefreshTimer = null
  const {
    alertGetScheduledNowParts,
    scheduledNowPlaceholders,
    scheduledTimeZoneLabel,
    getAlertScheduledDateTimeParts,
    alertGetScheduledHourText,
    alertGetScheduledMinuteText,
    alertGetScheduledMinuteCompactText,
    alertGetScheduledDayCompactText,
    alertGetScheduledMonthCompactText,
    alertScheduledMonthDayCanExist,
    alertScheduledTimeValid,
    alertHandleScheduledPartInput,
    alertFillScheduledByTab,
  } = useScheduledTimeInput({
    scheduledTimeRefreshTrigger,
    alertMode,
    get alertGetScheduledDate() {
      return alertGetScheduledDate
    },
    scheduledYear,
    scheduledMonth,
    scheduledDay,
    scheduledHour,
    scheduledMinute,
    alertScheduledTimeInputMode,
    isLocked,
  })
  useScheduledTimeClock({
    get scheduledTimeRefreshTimer() {
      return scheduledTimeRefreshTimer
    },
    set scheduledTimeRefreshTimer(value) {
      scheduledTimeRefreshTimer = value
    },
    alertMode,
    scheduledTimeRefreshTrigger,
  })
  const { alertGetScheduledDate, isScheduledTimeExpired, scheduledTimePreview } =
    useScheduledTimePreview({
      alertScheduledTimeInputMode,
      getAlertScheduledDateTimeParts,
      alertGetScheduledNowParts,
      scheduledTimeRefreshTrigger,
      alertGetScheduledHourText,
      alertGetScheduledMinuteText,
      alertGetScheduledMinuteCompactText,
      alertGetScheduledDayCompactText,
      alertScheduledTimeValid,
      alertGetScheduledMonthCompactText,
    })
  const { alertHandleSubmit } = useAlertSubmit({
    alertSubmitBlockedReason,
    alertIsPredictionMarketMode,
    pmEventIdentifier,
    alertPmExecutionTokenId,
    alertIsSocialMediaMode,
    socialMediaPlatformOptions,
    alertSelectedSocialMediaPlatform,
    socialMediaMonitorTaskId,
    alertMode,
    symbol,
    timerHours,
    timerMinutes,
    timerSeconds,
    alertScheduledTimeComplete,
    alertScheduledTimeValid,
    alertScheduledTimeInputMode,
    alertGetScheduledDate,
    compositeFormulaConfirmed,
    alertValidateCompositeFormula,
    volatilityFormulaInput,
    volatilityFormulaConfirmed,
    triggerValue,
    SOCIAL_MEDIA_ALERT_MODE,
    quoteCurrency,
    alertBuildCompositeDisplayFormula,
    timerDelayHour,
    timerDelayMinute,
    alertGetScheduledHourText,
    alertGetScheduledMinuteText,
    alertGetScheduledDayCompactText,
    alertGetScheduledMonthCompactText,
    alertGetCurrentVolatilityWindowSeconds,
    volumeTimeframe,
    alertNormalizeTriggerThresholdForStorage,
    alertIsPredictionMarketPriceMode,
    selectedExchangeId,
    alertIsSinglePairMode,
    alertHyperliquidDexMap,
    alertIsCompositeMode,
    alertCompositeTokenPayload,
    alertCompositeUniqueRefsPayload,
    triggerCondition,
    alertEffectiveIsOnce,
    alertIsAverageMode,
    averageSampleDelayMs,
    alertNormalizeQueryDelayMs,
    queryDelayMs,
    alertNormalizeFetchDelaySeconds,
    fundingFetchDelaySeconds,
    ALERT_FUNDING_FETCH_DELAY_DEFAULT_SECONDS,
    rsiFetchDelaySeconds,
    ALERT_RSI_FETCH_DELAY_DEFAULT_SECONDS,
    volumeFetchDelaySeconds,
    ALERT_VOLUME_FETCH_DELAY_DEFAULT_SECONDS,
    alertNormalizeCompositeCalcDelayMs,
    compositeCalcDelayMs,
    alertVolatilityFormulaQuoteCurrency,
    pmIdentifierMode,
    pmOutcomeSide,
    alertPmSelectedOption,
    props,
    alertEffectiveMarketType,
    telegramMonitorTaskId,
    selectedTelegramMonitorTaskLabel,
    twitterMonitorTaskId,
    selectedTwitterMonitorTaskLabel,
    discordMonitorTaskId,
    selectedDiscordMonitorTaskLabel,
    alertIsPriceTypeRelevant,
    alertPriceType,
    triggerFreq,
    alertDelayMode,
    expiry,
    enableAudio,
    enableNotify,
    selectedAudio,
    rsiTimeframe,
    volumeUnit,
    expiryTimeISO,
    timerInitialTrigger,
    volatilityDirection,
    priceVolatilityUnit,
    convenientQuoteUnitEnabled,
    averageWindowSeconds,
    averageEvaluationMode,
    averageSampleUnit,
    emit,
    alertResetVolatilityFormulaState,
    alertResetCompositeFormulaState,
    alertResetPreviewValue,
    alertResetPmPreviewValue,
    alertStopPoll,
  })
  const { alertRememberedMarketType } = useAlertPageMemory({
    marketType,
    alertApplyMarketTypeRule,
    alertMode: createAlertModeJumpMemorySource(alertMode, props),
    alertIsAverageMode,
    predictionMarketEnabled,
    symbol,
    quoteCurrency,
    alertIsSinglePairMode,
    resolveAlertAutoSwitchBinanceUsdcQuote,
    alertPriceType,
    alertAvailablePriceTypes,
    alertIsPriceTypeRelevant,
    pmPriceType,
    triggerCondition,
    priceVolatilityUnit,
    queryDelayMs,
    fundingFetchDelaySeconds,
    rsiFetchDelaySeconds,
    volumeFetchDelaySeconds,
    compositeCalcDelayMs,
    volumeUnit,
    volumeQuoteCompactUnit,
    isOnce,
    expiry,
    enableAudio,
    enableNotify,
    selectedAudio,
    averageWindowParts,
    expiryTimeISO,
    averageSampleUnit,
    averageSampleValue,
    averageEvaluationMode,
    rsiTimeframe,
    rsiThreshold,
    volumeTimeframe,
    timerHours,
    timerMinutes,
    timerSeconds,
    timerInitialTrigger,
    scheduledYear,
    scheduledMonth,
    scheduledDay,
    scheduledHour,
    scheduledMinute,
    compositeFormulaInput,
    socialMediaPlatform,
    timerDelayHour,
    timerDelayMinute,
    triggerFreq,
    triggerValue,
    volatilityDirection,
    volatilityFormulaInput,
    volatilityMin,
    volatilitySec,
    props,
  })
  return {
    alertDecorateTriggerCount: alertTriggerCountControl.decorate,
    alertTriggerCountReason: alertTriggerCountControl.reason,
    alertPriceType,
    ALERT_SOCIAL_MEDIA_PLATFORM_DEFAULT_STORAGE_KEY,
    alertAddTimerDelayHour24,
    alertAveragePartInput,
    alertBuildFormulaExampleSegments,
    alertCanTogglePriceType,
    alertCompositeFormulaPlaceholder,
    alertCompositeFormulaTooltipExamples,
    alertCompositeFormulaTooltipIntro,
    alertCompositeFormulaTooltipTitle,
    alertCompositeSupportTextDisplay,
    alertConfirmCompositeFormula,
    alertConfirmVolatilityFormula,
    alertCyclePriceType,
    alertCycleVolumeQuoteCompactThresholdUnit,
    alertDelayInput,
    alertDelayLabelKey,
    alertDelayMode,
    alertDelayTooltipKey,
    alertDelayUnitKey,
    alertEffectiveIsOnce,
    alertEffectiveMarketType,
    alertExpiryDefaultStorageKey,
    alertFetchCompositeAlerts,
    alertFillScheduledByTab,
    alertFocusInputAtEnd,
    alertHandleCompositeAddAlert,
    alertHandleCompositeEditorKeydown,
    alertHandleCompositeInput,
    alertHandleCompositeTab,
    alertHandleScheduledPartInput,
    alertHandleSubmit,
    alertHandleTimerIntervalPartInput,
    alertHandleToggleQuote,
    alertHandleTriggerBlur,
    alertHandleTriggerInput,
    alertHandleVolatilityFormulaInput,
    alertHandleVolatilityFormulaKeydown,
    alertHandleVolatilityFormulaTab,
    alertHideDelayControl,
    alertIndicatorTimeframeLabel,
    alertIndicatorTimeframeLockKey,
    alertIndicatorTimeframeOptions,
    alertIndicatorTimeframeStorageKey,
    alertIndicatorTimeframeValue,
    alertInsertCompositeBracket,
    alertInsertVolatilityFormulaSymbolBlock,
    alertIsAverageMode,
    alertIsCompositeArithmeticMode,
    alertIsCompositeLogicMode,
    alertIsCompositeMode,
    alertIsPredictionMarketMode,
    alertIsPredictionMarketPriceMode,
    alertIsPriceTypeRelevant,
    alertIsSocialMediaMode,
    alertManualRefresh,
    alertMarketTypeLockedToFutures,
    alertMode,
    alertModeOptions,
    alertNormalizeDelayInput,
    alertPmIdentifierHeadingText,
    alertPmIdentifierPickerResetKey,
    alertPmIdentifierPlaceholder,
    alertPmOutcomeLabels,
    alertPreviewValue,
    alertPriceTypeLabel,
    alertSelectedAudioDefaultStorageKey,
    alertSelectedSocialMediaPlatform,
    alertSetCompositeHoveredAlert,
    alertShowMarketTypeControl,
    alertShowVolumeQuoteThresholdCompact,
    alertSubmitBlockedReason,
    alertSubmitButtonText,
    alertTimerDelayStartTimeHint,
    alertTimerFirstTriggerPreview,
    alertTimerInitialTriggerButtonText,
    alertTimerInitialTriggerTooltip,
    alertToggleAudio,
    alertToggleCondition,
    alertToggleNotify,
    alertToggleTimerInitialTrigger,
    alertTriggerCooldownLocked,
    alertTriggerCountLockClass,
    alertTriggerCountLockedToSingle,
    alertUpdateCompositeInputCursor,
    alertUpdateVolatilityFormulaCursor,
    alertUsesDelaySetting,
    alertVolatilityFormulaPlaceholder,
    alertVolatilityFormulaTooltipExamples,
    alertVolatilityFormulaUnitText,
    alertVolatilityWindowUnitMeta,
    alertVolumeDelayUnitMeta,
    alertVolumeUnitLocked,
    alertVolumeUnitSelectorOptions,
    audioOptions,
    averageEvaluationMode,
    averageEvaluationOptions,
    averageSampleUnitMeta,
    averageWindowPartOrder,
    averageWindowParts,
    compositeAvailableAlerts,
    compositeFormulaConfirmed,
    compositeFormulaGhostInput,
    compositeFormulaInput,
    compositeFormulaInputRef,
    compositeSelectedAlertId,
    conditionLabel,
    cycleAverageSampleUnit,
    enableAudio,
    enableNotify,
    expiry,
    expiryOptions,
    expiryTimeISO,
    handleAlertPmIdentifierCleared,
    handleAlertPmIdentifierParseError,
    handleAlertPmIdentifierParsed,
    handleAlertPmIdentifierSelected,
    handleTabComplete,
    isAlertTriggerCountSpecialLocked,
    isLocked,
    isOnce,
    isScheduledTimeExpired,
    loadCurrentSocialMediaMonitorTasksForAlert,
    lockClass,
    marketType,
    pmEventIdentifier,
    pmOutcomeSide,
    pmPreviewValue,
    pmPreviewValueSuffix,
    predictionMarketEnabled,
    previewLabel,
    quoteCurrency,
    scheduledDay,
    scheduledHour,
    scheduledMinute,
    scheduledMonth,
    scheduledNowPlaceholders,
    scheduledTimePreview,
    scheduledTimeZoneLabel,
    scheduledYear,
    selectedAccountIsDemo,
    selectedAudio,
    selectedExchangeId,
    singleTradePairSelection,
    socialMediaMonitorTaskId,
    socialMediaMonitorTaskOptions,
    socialMediaPlatform,
    socialMediaPlatformOptions,
    suggestedSingle,
    symbol,
    timerDelayHour,
    timerDelayMinute,
    timerHours,
    timerInitialTrigger,
    timerIntervalPartOrder,
    timerMinutes,
    timerSeconds,
    triggerFreq,
    triggerValue,
    volDirectionOptions,
    volatilityDirection,
    priceVolatilityUnit,
    volatilityFormulaConfirmed,
    volatilityFormulaGhostInput,
    volatilityFormulaInput,
    volatilityFormulaInputRef,
    volatilityMin,
    volatilitySec,
    volumeQuoteCompactUnit,
    volumeUnit,
  }
}
