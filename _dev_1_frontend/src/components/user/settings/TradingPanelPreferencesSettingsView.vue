<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { onPageRefreshMounted as onMounted, onPageRefreshActivated as onActivated } from '@/composables/app/usePageRefresh'
import { pendingTradingCardFilterSettings } from '@/composables/user/useTradingCardFilterSettingsNavigation'
import { tGlobal } from '@/i18n'
import { useBaseData } from '@/composables/app/useBaseData'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import {
  HISTORY_RECORD_RETENTION_PLAN,
  HISTORY_RECORD_RETENTION_TASK,
  useHistoryRecordSettings,
} from '@/composables/app/useHistoryRecordSettings'
import { useCfSwingAutoOrderHistoryCleanupSettings } from '@/composables/app/useCfSwingAutoOrderHistoryCleanupSettings'
import { useLimitChaseSettings } from '@/composables/app/useLimitChaseSettings'
import { useToast } from '@/composables/shared/useToast'
import { LARGE_TOAST_PREFERENCES } from '@/composables/shared/largeToastPreferences'
import {
  TRADING_CARD_FILTER_EXCLUSION_RULE_INTERSECTION,
  TRADING_CARD_FILTER_EXCLUSION_RULE_UNION,
  useTradingCardFilterExclusionRulePreference,
} from '@/composables/user/useTradingCardFilterExclusionRulePreference'
import { useTradingCardFilterHoverPreference } from '@/composables/user/useTradingCardFilterHoverPreference'
import {
  TRADING_CARD_FILTER_TAG_TYPE_OPTIONS,
  useTradingCardFilterTagTypePreferences,
} from '@/composables/user/useTradingCardFilterTagTypePreferences'
import { useAutoAliasPreferences } from '@/composables/user/useAutoAliasPreferences'
import {
  CF_SWING_PLAN_KEYS,
  useCfSwingPlanPreferences,
} from '@/composables/user/useCfSwingPlanPreferences'
import {
  PLAN_SUB_TASK_DEFAULT_CONFIG_PAGE_REMEMBER_LAST,
  usePlanSubTaskPagePreferences,
} from '@/composables/user/usePlanSubTaskPagePreferences'
import { useConfigValueSavePreference } from '@/composables/user/useConfigValueSavePreference'
import { INSTANT_BUTTON_STATE_OPTIONS, useInstantButtonStatePreference } from '@/composables/user/useInstantButtonStatePreference'
import { useTaskInstantButtonPreference } from '@/composables/user/useTaskInstantButtonPreference'
import { PLAN_TAB_DEFINITIONS, useTradingPanelTabCustomNames } from '@/composables/user/useTradingPanelTabCustomNames'
import { CLOSE_TRANSCRIPTION_PLAN_OPTIONS, useCloseTranscriptionPlanPreference } from '@/composables/user/useCloseTranscriptionPlanPreference'
import { usePlanAutoStartOnCreatePreferences } from '@/composables/user/usePlanAutoStartOnCreatePreferences'
import { usePlanTreeCardPreferences } from '@/composables/user/usePlanTreeCardPreferences'
import {
  TASK_CARD_AUTO_COLLAPSE_SECONDS_DEFAULT,
  useTaskCardAutoCollapseSettings,
} from '@/composables/user/useTaskCardAutoCollapseSettings'
import {
  PLAN_CARD_VISUAL_GAP_DEFAULT,
  TASK_CARD_VISUAL_GAP_DEFAULT,
  useTradingCardSpacingPreferences,
} from '@/composables/user/useTradingCardSpacingPreferences'
import {
  TRADING_CARD_PLAN_VIEW_MODE_DEFAULT,
  TRADING_CARD_TASK_VIEW_MODE_DEFAULT,
  TRADING_CARD_TILE_COLUMNS_DEFAULT,
  TRADING_CARD_VIEW_MODE_LIST,
  TRADING_CARD_VIEW_MODE_TILE,
  normalizeTradingCardTileColumns,
  normalizeTradingCardViewMode,
  useTradingCardLayoutSettings,
} from '@/composables/user/useTradingCardLayoutSettings'
import {
  CF_SWING01_MAX_UNFINISHED_SLOTS_DEFAULT,
  CF_SWING02_MAX_UNFINISHED_SLOTS_DEFAULT,
  useCfSwingMaxUnfinishedSlotsPreference,
} from '@/composables/user/useCfSwingMaxUnfinishedSlotsPreference'
import { requestGlobalTasksFullSnapshot } from '@/composables/tasks/useGlobalTasks'
import TradingPanelTabCustomNamesSettingsPanel from '@/components/user/settings/TradingPanelTabCustomNamesSettingsPanel.vue'
import TradingPanelFeedPreferenceSettingsPanel from '@/components/user/settings/TradingPanelFeedPreferenceSettingsPanel.vue'
import {
  SETTINGS_SECTION_ID_BINANCE_USDC_PAIRS,
  SETTINGS_SECTION_SWITCH_EVENT,
} from '@/constants/user/settingsSections'
import { tradingPanelPreferences } from '@/composables/user/tradingPanelPreferences'

const {
  baseAmountModePreference,
  globalSoundEffects,
  globalOrderConfirm,
  globalStopConfirm,
  globalDeleteConfirm,
  autoSwitchBinanceUsdc,
  convenientQuoteUnitEnabled,
} = useBaseData()

const {
  globalToastModes,
  globalToastPosition,
  largeToastListExpanded,
  setLargeToastListExpanded,
  disabledLargeToasts,
  setDisabledLargeToasts,
} = useToast()
const largeToastsEnabled = computed(() => globalToastModes.value.includes('PROMPT'))
const { cardFilterExclusionRulePreference } = useTradingCardFilterExclusionRulePreference()
const { cardFilterHoverHighlightPreference } = useTradingCardFilterHoverPreference()
const { cardFilterTagTypes } = useTradingCardFilterTagTypePreferences()
const { autoAliasPreferences } = useAutoAliasPreferences()
const { planAutoStartOnCreatePlanKeys, setPlanAutoStartOnCreatePlanKeys } =
  usePlanAutoStartOnCreatePreferences()
const { autoBuildRelayTreeCardsEnabled, setAutoBuildRelayTreeCardsEnabled } =
  usePlanTreeCardPreferences()
const {
  cfSwingDefaultShowClosedSlotsPlans,
  cfSwingDefaultAutoCloseOrdersPlans,
  setCfSwingDefaultShowClosedSlotsPlans,
  setCfSwingDefaultAutoCloseOrdersPlans,
} = useCfSwingPlanPreferences()
const { configValueSavePreference, setConfigValueSavePreference } = useConfigValueSavePreference()
const { instantButtonStatePreference, setInstantButtonStatePreference } = useInstantButtonStatePreference()
const { taskInstantButtonEnabled, setTaskInstantButtonEnabled } = useTaskInstantButtonPreference()
const { closeTranscriptionPlanPreference, setCloseTranscriptionPlanPreference } = useCloseTranscriptionPlanPreference()
const { resolveTradingPanelTabLabel } = useTradingPanelTabCustomNames()
const { planSubTaskDefaultConfigPage, setPlanSubTaskDefaultConfigPage } =
  usePlanSubTaskPagePreferences()
const {
  historyRecordTaskCleanupDays,
  historyRecordPlanCleanupDays,
  historyRecordRestartRetention,
  historyRecordSettingsReady,
  historyRecordSettingsLoading,
  ensureHistoryRecordSettingsLoaded,
  updateHistoryRecordSettings,
} = useHistoryRecordSettings()
const {
  limitChaseTimeoutMinutes,
  limitChaseTimeoutBehavior,
  predictionMarketLimitChaseTimeoutMinutes,
  predictionMarketLimitChaseTimeoutBehavior,
  limitChaseSettingsLoading,
  ensureLimitChaseSettingsLoaded,
  updateLimitChaseSettings,
} = useLimitChaseSettings()
const {
  cfSwingAutoClearInvalidAutoOrderHistory,
  cfSwingAutoOrderHistoryCleanupSettingsReady,
  cfSwingAutoOrderHistoryCleanupSettingsLoading,
  ensureCfSwingAutoOrderHistoryCleanupSettingsLoaded,
  updateCfSwingAutoOrderHistoryCleanupSettings,
} = useCfSwingAutoOrderHistoryCleanupSettings()
const {
  taskCardViewMode,
  taskCardTileColumns,
  planCardViewMode,
  planCardTileColumns,
  tradingCardLayoutSettingsLoading,
  ensureTradingCardLayoutSettingsLoaded,
  updateTradingCardLayoutSettings,
} = useTradingCardLayoutSettings()
const {
  taskCardAutoCollapseOnCreateEnabled,
  taskCardAutoCollapseAfterCreateSecondsInput,
  taskCardAutoCollapseOnFinishEnabled,
  taskCardAutoCollapseAfterFinishSecondsInput,
  setTaskCardAutoCollapseOnCreateEnabled,
  setTaskCardAutoCollapseAfterCreateSecondsInput,
  commitTaskCardAutoCollapseAfterCreateSecondsInput,
  setTaskCardAutoCollapseOnFinishEnabled,
  setTaskCardAutoCollapseAfterFinishSecondsInput,
  commitTaskCardAutoCollapseAfterFinishSecondsInput,
} = useTaskCardAutoCollapseSettings()
const {
  taskCardVisualGapInput,
  planCardVisualGapInput,
  setTaskCardVisualGapInput,
  setPlanCardVisualGapInput,
  commitTaskCardVisualGapInput,
  commitPlanCardVisualGapInput,
} = useTradingCardSpacingPreferences()
const {
  cfSwing01MaxUnfinishedSlotsInput,
  cfSwing02MaxUnfinishedSlotsInput,
  setCfSwing01MaxUnfinishedSlotsInput,
  setCfSwing02MaxUnfinishedSlotsInput,
  commitCfSwing01MaxUnfinishedSlotsInput,
  commitCfSwing02MaxUnfinishedSlotsInput,
} = useCfSwingMaxUnfinishedSlotsPreference()

const historyCleanupErrorText = ref('')
const taskHistoryCleanupDaysDraft = ref('')
const taskHistoryCleanupSaving = ref(false)
const taskHistoryCleanupFocused = ref(false)
const planHistoryCleanupDaysDraft = ref('')
const planHistoryCleanupSaving = ref(false)
const planHistoryCleanupFocused = ref(false)
const historyRestartRetentionDraft = ref([])
const historyRestartRetentionSaving = ref(false)
const historyRestartRetentionSyncing = ref(false)
const historyRestartRetentionErrorText = ref('')
const limitChaseErrorText = ref('')
const limitChaseTimeoutMinutesDraft = ref('')
const limitChaseTimeoutFocused = ref(false)
const limitChaseTimeoutBehaviorDraft = ref('CANCEL')
const predictionMarketLimitChaseTimeoutMinutesDraft = ref('')
const predictionMarketLimitChaseTimeoutFocused = ref(false)
const predictionMarketLimitChaseTimeoutBehaviorDraft = ref('CANCEL')
const limitChaseSaving = ref(false)
const cfSwingAutoClearInvalidAutoOrderHistoryDraft = ref(true)
const cfSwingAutoOrderHistoryCleanupDraftInitialized = ref(false)
const cfSwingAutoOrderHistoryCleanupSaving = ref(false)
const cfSwingAutoOrderHistoryCleanupErrorText = ref('')
const cardLayoutErrorText = ref('')
const taskCardViewModeDraft = ref(TRADING_CARD_TASK_VIEW_MODE_DEFAULT)
const taskCardTileColumnsDraft = ref('')
const planCardViewModeDraft = ref(TRADING_CARD_PLAN_VIEW_MODE_DEFAULT)
const planCardTileColumnsDraft = ref('')
const cardLayoutSaving = ref(false)

const radioBooleanOptions = Object.freeze([
  { id: 'on', value: true, labelKey: 'ui.app.text.auto_switch_binance_usdc' },
  { id: 'off', value: false, labelKey: 'ui.app.text.close' },
])

const baseAmountModeOptions = tradingPanelPreferences.baseAmountMode.options

const cardFilterHoverHighlightOptions = Object.freeze([
  {
    id: 'on',
    value: true,
    labelKey: 'ui.app.text.auto_switch_binance_usdc',
  },
  {
    id: 'off',
    value: false,
    labelKey: 'ui.app.text.close',
  },
])

const cardFilterExclusionRuleOptions = Object.freeze([
  {
    id: 'intersection',
    value: TRADING_CARD_FILTER_EXCLUSION_RULE_INTERSECTION,
    labelKey: 'ui.app.text.settings_preferences_card_filter_exclusion_rule_intersection',
  },
  {
    id: 'union',
    value: TRADING_CARD_FILTER_EXCLUSION_RULE_UNION,
    labelKey: 'ui.app.text.settings_preferences_card_filter_exclusion_rule_union',
  },
])

const cardFilterTagTypeOptions = Object.freeze([
  {
    id: 'task-strategy',
    value: TRADING_CARD_FILTER_TAG_TYPE_OPTIONS[1],
    labelKey: 'ui.app.text.settings_preferences_card_filter_tag_types_task_strategy',
  },
  {
    id: 'plan-strategy',
    value: TRADING_CARD_FILTER_TAG_TYPE_OPTIONS[2],
    labelKey: 'ui.app.text.settings_preferences_card_filter_tag_types_plan_strategy',
  },
  {
    id: 'exchange',
    value: TRADING_CARD_FILTER_TAG_TYPE_OPTIONS[0],
    labelKey: 'ui.app.text.settings_preferences_card_filter_tag_types_exchange',
  },
  {
    id: 'status',
    value: TRADING_CARD_FILTER_TAG_TYPE_OPTIONS[3],
    labelKey: 'ui.app.text.settings_preferences_card_filter_tag_types_status',
  },
  {
    id: 'action-nature',
    value: TRADING_CARD_FILTER_TAG_TYPE_OPTIONS[4],
    labelKey: 'ui.app.text.settings_preferences_card_filter_tag_types_action_nature',
  },
  {
    id: 'action-direction',
    value: TRADING_CARD_FILTER_TAG_TYPE_OPTIONS[5],
    labelKey: 'ui.app.text.settings_preferences_card_filter_tag_types_action_direction',
  },
  {
    id: 'market-type',
    value: TRADING_CARD_FILTER_TAG_TYPE_OPTIONS[6],
    labelKey: 'ui.app.text.settings_preferences_card_filter_tag_types_market_type',
  },
])

const cardFilterGroups = Object.freeze([
  {
    id: 'task',
    labelKey: 'ui.app.text.settings_preferences_card_layout_task_label',
    tagOptions: cardFilterTagTypeOptions.filter((option) => option.value !== 'PLAN_STRATEGY'),
  },
  {
    id: 'plan',
    labelKey: 'ui.app.text.settings_preferences_card_layout_plan_label',
    tagOptions: cardFilterTagTypeOptions.filter((option) => option.value !== 'TASK_STRATEGY'),
  },
])

const soundEffectOptions = tradingPanelPreferences.soundEffects.options
const cardDrawerRows = [
  {
    id: 'task',
    labelKey: 'ui.app.text.settings_preferences_task_card_drawer_label',
    ...tradingPanelPreferences.taskCardDrawerActions,
  },
  {
    id: 'plan',
    labelKey: 'ui.app.text.settings_preferences_plan_card_drawer_label',
    ...tradingPanelPreferences.planCardDrawerActions,
  },
]

const autoAliasOptions = tradingPanelPreferences.autoAlias.options

const toastOptions = tradingPanelPreferences.toastModes.options

const largeToastSwitchOptions = [
  { id: 'on', enabled: true, labelKey: 'ui.large_toast_preferences.enabled' },
  { id: 'off', enabled: false, labelKey: 'ui.large_toast_preferences.disabled' },
]

const setLargeToastEnabled = (id, enabled) => {
  const next = disabledLargeToasts.value.filter((item) => item !== id)
  if (!enabled) next.push(id)
  setDisabledLargeToasts(next)
}

const getLargeToastName = (id) => {
  if (id.startsWith('ui.app.text.position_stats_')) {
    return tGlobal('ui.large_toast_preferences.position_stats', { name: tGlobal(id) })
  }
  if (id.startsWith('ui.app.text.profit_loss_stats_')) {
    return tGlobal('ui.large_toast_preferences.profit_loss_stats', {
      name: tGlobal(id).replace(/[。.]$/, ''),
    })
  }
  return tGlobal(`ui.large_toast_preferences.${id}`)
}

const toastPositionOptions = tradingPanelPreferences.toastPosition.options

const planSubTaskDefaultConfigPageOptions = Object.freeze([
  {
    id: 'chase',
    value: 'chase',
    labelKey: 'ui.app.text.settings_preferences_plan_sub_task_default_config_page_chase',
  },
  {
    id: 'limit',
    value: 'limit_in_exchange',
    labelKey: 'ui.app.text.settings_preferences_plan_sub_task_default_config_page_limit',
  },
    { id: 'ladder', value: 'ladder', labelKey: 'strategy.ladder.title' },
  {
    id: 'cond',
    value: 'cond',
    labelKey: 'ui.app.text.settings_preferences_plan_sub_task_default_config_page_cond',
  },
  {
    id: 'trail',
    value: 'trail',
    labelKey: 'ui.app.text.settings_preferences_plan_sub_task_default_config_page_trail',
  },
  {
    id: 'btd',
    value: 'btd',
    labelKey: 'strategy.strategy_btd.text.label',
  },
  {
    id: 'closeall',
    value: 'closeall',
    labelKey: 'strategy.strategy_closeall.title',
  },
  {
    id: 'remember-last',
    value: PLAN_SUB_TASK_DEFAULT_CONFIG_PAGE_REMEMBER_LAST,
    labelKey: 'ui.app.text.settings_preferences_plan_sub_task_default_config_page_remember_last',
  },
])

const cfSwingPreferenceOptions = Object.freeze([
  {
    id: 'cfswing01',
    value: CF_SWING_PLAN_KEYS[0],
    labelKey: 'ui.app.text.settings_preferences_cf_swing01_option_label',
  },
  {
    id: 'cfswing02',
    value: CF_SWING_PLAN_KEYS[1],
    labelKey: 'ui.app.text.settings_preferences_cf_swing02_option_label',
  },
])

const orderConfirmOptions = tradingPanelPreferences.orderConfirm.options

const stopConfirmOptions = tradingPanelPreferences.stopConfirm.options

const deleteConfirmOptions = tradingPanelPreferences.deleteConfirm.options

const planAutoStartOnCreateOptions = Object.freeze(
  PLAN_TAB_DEFINITIONS.map((option) => ({
    id: option.key.toLowerCase(),
    value: option.key,
    labelKey: option.labelKey,
  })),
)

const historyRestartRetentionOptions = Object.freeze([
  {
    id: 'task',
    value: HISTORY_RECORD_RETENTION_TASK,
    labelKey: 'ui.app.text.settings_preferences_restart_history_task_title',
  },
  {
    id: 'plan',
    value: HISTORY_RECORD_RETENTION_PLAN,
    labelKey: 'ui.app.text.settings_preferences_restart_history_plan_title',
  },
])
const limitChaseBehaviorOptions = Object.freeze([
  {
    id: 'cancel',
    value: 'CANCEL',
    labelKey: 'ui.app.text.settings_preferences_limit_chase_behavior_cancel',
  },
  {
    id: 'taker',
    value: 'TAKER',
    labelKey: 'ui.app.text.settings_preferences_limit_chase_behavior_taker',
  },
])
const cardLayoutViewModeOptions = Object.freeze([
  {
    id: 'list',
    value: TRADING_CARD_VIEW_MODE_LIST,
    labelKey: 'ui.app.text.settings_preferences_card_layout_list',
  },
  {
    id: 'tile',
    value: TRADING_CARD_VIEW_MODE_TILE,
    labelKey: 'ui.app.text.settings_preferences_card_layout_tile',
  },
])
const taskCardAutoCollapseOptions = Object.freeze([
  { id: 'yes', value: true, labelKey: 'ui.app.text.yes' },
  { id: 'no', value: false, labelKey: 'ui.app.text.no' },
])

const HISTORY_CLEANUP_DEFAULT_DAYS = 15
const HISTORY_CLEANUP_PLACEHOLDER = String(HISTORY_CLEANUP_DEFAULT_DAYS)
const LIMIT_CHASE_TIMEOUT_DEFAULT_MINUTES = 10
const PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_DEFAULT_MINUTES = 0
const LIMIT_CHASE_TIMEOUT_PLACEHOLDER = tGlobal(
  'ui.app.text.settings_preferences_limit_chase_timeout_placeholder',
)
const PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_PLACEHOLDER = tGlobal(
  'ui.app.text.settings_preferences_limit_chase_prediction_market_timeout_placeholder',
)
const TASK_CARD_AUTO_COLLAPSE_PLACEHOLDER = String(TASK_CARD_AUTO_COLLAPSE_SECONDS_DEFAULT)
const TASK_CARD_VISUAL_GAP_PLACEHOLDER = String(TASK_CARD_VISUAL_GAP_DEFAULT)
const PLAN_CARD_VISUAL_GAP_PLACEHOLDER = String(PLAN_CARD_VISUAL_GAP_DEFAULT)
const CF_SWING01_MAX_UNFINISHED_SLOTS_PLACEHOLDER = String(CF_SWING01_MAX_UNFINISHED_SLOTS_DEFAULT)
const CF_SWING02_MAX_UNFINISHED_SLOTS_PLACEHOLDER = String(CF_SWING02_MAX_UNFINISHED_SLOTS_DEFAULT)
const CARD_LAYOUT_TILE_COLUMNS_PLACEHOLDER = tGlobal(
  'ui.app.text.settings_preferences_card_layout_tile_columns_placeholder',
)
const CARD_LAYOUT_TILE_COLUMNS_DEFAULT_PLACEHOLDER = String(TRADING_CARD_TILE_COLUMNS_DEFAULT)
const formatHistoryCleanupDraftValue = (rawValue) => {
  const parsed = Number.parseInt(rawValue, 10)
  const normalized = Number.isFinite(parsed) && parsed >= 0 ? parsed : HISTORY_CLEANUP_DEFAULT_DAYS
  return normalized === HISTORY_CLEANUP_DEFAULT_DAYS ? '' : String(normalized)
}

const formatLimitChaseTimeoutDraftValue = (rawValue) => {
  const parsed = Number.parseInt(rawValue, 10)
  const normalized =
    Number.isFinite(parsed) && parsed >= 0 ? parsed : LIMIT_CHASE_TIMEOUT_DEFAULT_MINUTES
  return normalized === LIMIT_CHASE_TIMEOUT_DEFAULT_MINUTES ? '' : String(normalized)
}

const formatPredictionMarketLimitChaseTimeoutDraftValue = (rawValue) => {
  const parsed = Number.parseInt(rawValue, 10)
  const normalized =
    Number.isFinite(parsed) && parsed >= 0
      ? parsed
      : PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_DEFAULT_MINUTES
  return normalized === PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_DEFAULT_MINUTES
    ? ''
    : String(normalized)
}

const normalizeHistoryCleanupDaysText = (rawValue) => {
  const digits = String(rawValue ?? '').replace(/[^\d]/g, '')
  if (!digits) return ''
  const parsed = Number.parseInt(digits, 10)
  return Number.isFinite(parsed) && parsed >= 0 ? String(parsed) : ''
}

const normalizeNonNegativeIntegerText = (rawValue) => {
  const digits = String(rawValue ?? '').replace(/[^\d]/g, '')
  if (!digits) return ''
  const parsed = Number.parseInt(digits, 10)
  return Number.isFinite(parsed) && parsed >= 0 ? String(parsed) : ''
}

const normalizeCardLayoutTileColumnsText = (rawValue) => {
  const digits = String(rawValue ?? '').replace(/[^\d]/g, '')
  if (!digits) return CARD_LAYOUT_TILE_COLUMNS_DEFAULT_PLACEHOLDER
  return String(normalizeTradingCardTileColumns(digits))
}

const formatCardLayoutTileColumnsInputValue = (rawValue) => {
  const normalized = normalizeCardLayoutTileColumnsText(rawValue)
  return normalized === CARD_LAYOUT_TILE_COLUMNS_DEFAULT_PLACEHOLDER ? '' : normalized
}

const normalizeLimitChaseTimeoutBehavior = (value) => {
  const normalized = String(value || '')
    .trim()
    .toUpperCase()
  return normalized === 'TAKER' ? 'TAKER' : 'CANCEL'
}

const normalizeHistoryRestartRetentionArray = (value) => {
  const source = Array.isArray(value) ? value : []
  return historyRestartRetentionOptions
    .map((option) => option.value)
    .filter((optionValue) =>
      source
        .map((item) =>
          String(item || '')
            .trim()
            .toUpperCase(),
        )
        .includes(optionValue),
    )
}

const parsedTaskHistoryCleanupDays = computed(() => {
  const parsed = Number.parseInt(taskHistoryCleanupDaysDraft.value, 10)
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : null
})

const parsedPlanHistoryCleanupDays = computed(() => {
  const parsed = Number.parseInt(planHistoryCleanupDaysDraft.value, 10)
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : null
})

const parsedLimitChaseTimeoutMinutes = computed(() => {
  const parsed = Number.parseInt(limitChaseTimeoutMinutesDraft.value, 10)
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : null
})

const parsedPredictionMarketLimitChaseTimeoutMinutes = computed(() => {
  const parsed = Number.parseInt(predictionMarketLimitChaseTimeoutMinutesDraft.value, 10)
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : null
})

const currentLimitChaseTimeoutMinutes = computed(() => {
  const parsed = Number.parseInt(limitChaseTimeoutMinutes.value, 10)
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : LIMIT_CHASE_TIMEOUT_DEFAULT_MINUTES
})

const currentPredictionMarketLimitChaseTimeoutMinutes = computed(() => {
  const parsed = Number.parseInt(predictionMarketLimitChaseTimeoutMinutes.value, 10)
  return Number.isFinite(parsed) && parsed >= 0
    ? parsed
    : PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_DEFAULT_MINUTES
})

const parsedTaskCardTileColumns = computed(() => {
  const parsed = Number.parseInt(taskCardTileColumnsDraft.value, 10)
  return Number.isFinite(parsed) ? normalizeTradingCardTileColumns(parsed) : null
})

const parsedPlanCardTileColumns = computed(() => {
  const parsed = Number.parseInt(planCardTileColumnsDraft.value, 10)
  return Number.isFinite(parsed) ? normalizeTradingCardTileColumns(parsed) : null
})

const normalizedTaskCardViewModeDraft = computed(() =>
  normalizeTradingCardViewMode(taskCardViewModeDraft.value, TRADING_CARD_TASK_VIEW_MODE_DEFAULT),
)

const normalizedPlanCardViewModeDraft = computed(() =>
  normalizeTradingCardViewMode(planCardViewModeDraft.value, TRADING_CARD_PLAN_VIEW_MODE_DEFAULT),
)

const isTaskCardLayoutTileDraft = computed(
  () => normalizedTaskCardViewModeDraft.value === TRADING_CARD_VIEW_MODE_TILE,
)

const isPlanCardLayoutTileDraft = computed(
  () => normalizedPlanCardViewModeDraft.value === TRADING_CARD_VIEW_MODE_TILE,
)

const displayTaskCardTileColumnsDraft = computed(() =>
  formatCardLayoutTileColumnsInputValue(taskCardTileColumnsDraft.value),
)

const displayPlanCardTileColumnsDraft = computed(() =>
  formatCardLayoutTileColumnsInputValue(planCardTileColumnsDraft.value),
)

const normalizedLimitChaseTimeoutBehaviorDraft = computed(() =>
  normalizeLimitChaseTimeoutBehavior(limitChaseTimeoutBehaviorDraft.value),
)

const normalizedPredictionMarketLimitChaseTimeoutBehaviorDraft = computed(() =>
  normalizeLimitChaseTimeoutBehavior(predictionMarketLimitChaseTimeoutBehaviorDraft.value),
)

const currentLimitChaseTimeoutBehavior = computed(() =>
  normalizeLimitChaseTimeoutBehavior(limitChaseTimeoutBehavior.value),
)

const currentPredictionMarketLimitChaseTimeoutBehavior = computed(() =>
  normalizeLimitChaseTimeoutBehavior(predictionMarketLimitChaseTimeoutBehavior.value),
)

const nextLimitChaseTimeoutMinutes = computed(
  () => parsedLimitChaseTimeoutMinutes.value ?? currentLimitChaseTimeoutMinutes.value,
)

const nextPredictionMarketLimitChaseTimeoutMinutes = computed(
  () =>
  parsedPredictionMarketLimitChaseTimeoutMinutes.value ??
  currentPredictionMarketLimitChaseTimeoutMinutes.value,
)

const isTaskHistoryCleanupDirty = computed(() => {
  if (!taskHistoryCleanupDaysDraft.value) return false
  return (
    String(parsedTaskHistoryCleanupDays.value || '') !==
    String(historyRecordTaskCleanupDays.value || '')
  )
})

const isPlanHistoryCleanupDirty = computed(() => {
  if (!planHistoryCleanupDaysDraft.value) return false
  return (
    String(parsedPlanHistoryCleanupDays.value || '') !==
    String(historyRecordPlanCleanupDays.value || '')
  )
})

const isLimitChaseDirty = computed(
  () =>
    nextLimitChaseTimeoutMinutes.value !== currentLimitChaseTimeoutMinutes.value ||
    normalizedLimitChaseTimeoutBehaviorDraft.value !== currentLimitChaseTimeoutBehavior.value ||
    nextPredictionMarketLimitChaseTimeoutMinutes.value !==
      currentPredictionMarketLimitChaseTimeoutMinutes.value ||
    normalizedPredictionMarketLimitChaseTimeoutBehaviorDraft.value !==
      currentPredictionMarketLimitChaseTimeoutBehavior.value,
)

const isCfSwingAutoOrderHistoryCleanupDirty = computed(
  () =>
    Boolean(cfSwingAutoClearInvalidAutoOrderHistoryDraft.value) !==
    Boolean(cfSwingAutoClearInvalidAutoOrderHistory.value),
)

const isCardLayoutDirty = computed(
  () =>
    normalizedTaskCardViewModeDraft.value !==
      normalizeTradingCardViewMode(taskCardViewMode.value, TRADING_CARD_TASK_VIEW_MODE_DEFAULT) ||
    parsedTaskCardTileColumns.value !==
      normalizeTradingCardTileColumns(taskCardTileColumns.value) ||
    normalizedPlanCardViewModeDraft.value !==
      normalizeTradingCardViewMode(planCardViewMode.value, TRADING_CARD_PLAN_VIEW_MODE_DEFAULT) ||
    parsedPlanCardTileColumns.value !== normalizeTradingCardTileColumns(planCardTileColumns.value),
)

const canSaveTaskHistoryCleanup = computed(() =>
    Boolean(
      !taskHistoryCleanupSaving.value &&
        parsedTaskHistoryCleanupDays.value !== null &&
        isTaskHistoryCleanupDirty.value,
    ),
)

const canSavePlanHistoryCleanup = computed(() =>
    Boolean(
      !planHistoryCleanupSaving.value &&
        parsedPlanHistoryCleanupDays.value !== null &&
        isPlanHistoryCleanupDirty.value,
    ),
)

const canSaveLimitChase = computed(() =>
  Boolean(!limitChaseSettingsLoading.value && !limitChaseSaving.value && isLimitChaseDirty.value),
)

const canSaveCfSwingAutoOrderHistoryCleanup = computed(() =>
    Boolean(
      !cfSwingAutoOrderHistoryCleanupSettingsLoading.value &&
        !cfSwingAutoOrderHistoryCleanupSaving.value &&
        isCfSwingAutoOrderHistoryCleanupDirty.value,
    ),
)

const canSaveCardLayout = computed(() =>
    Boolean(
      !tradingCardLayoutSettingsLoading.value &&
        !cardLayoutSaving.value &&
        parsedTaskCardTileColumns.value !== null &&
        parsedPlanCardTileColumns.value !== null &&
        isCardLayoutDirty.value,
    ),
)

const syncTaskHistoryCleanupDraft = () => {
  if (taskHistoryCleanupSaving.value) return
  if (taskHistoryCleanupFocused.value) return
  if (isTaskHistoryCleanupDirty.value) return
  taskHistoryCleanupDaysDraft.value = formatHistoryCleanupDraftValue(
    historyRecordTaskCleanupDays.value,
  )
}

const syncPlanHistoryCleanupDraft = () => {
  if (planHistoryCleanupSaving.value) return
  if (planHistoryCleanupFocused.value) return
  if (isPlanHistoryCleanupDirty.value) return
  planHistoryCleanupDaysDraft.value = formatHistoryCleanupDraftValue(
    historyRecordPlanCleanupDays.value,
  )
}

const syncHistoryRestartRetentionDraft = (value) => {
  historyRestartRetentionSyncing.value = true
  historyRestartRetentionDraft.value = normalizeHistoryRestartRetentionArray(value)
  historyRestartRetentionSyncing.value = false
}

const syncLimitChaseDrafts = () => {
  if (limitChaseSaving.value) return
  if (!limitChaseTimeoutFocused.value) {
    limitChaseTimeoutMinutesDraft.value = formatLimitChaseTimeoutDraftValue(
      limitChaseTimeoutMinutes.value,
    )
  }
  if (!predictionMarketLimitChaseTimeoutFocused.value) {
    predictionMarketLimitChaseTimeoutMinutesDraft.value =
      formatPredictionMarketLimitChaseTimeoutDraftValue(
        predictionMarketLimitChaseTimeoutMinutes.value,
      )
  }
  limitChaseTimeoutBehaviorDraft.value = currentLimitChaseTimeoutBehavior.value
  predictionMarketLimitChaseTimeoutBehaviorDraft.value =
    currentPredictionMarketLimitChaseTimeoutBehavior.value
}

const syncCfSwingAutoOrderHistoryCleanupDraft = () => {
  if (cfSwingAutoOrderHistoryCleanupSaving.value) return
  if (
    cfSwingAutoOrderHistoryCleanupDraftInitialized.value &&
    isCfSwingAutoOrderHistoryCleanupDirty.value
  ) {
    return
  }
  cfSwingAutoClearInvalidAutoOrderHistoryDraft.value = Boolean(
    cfSwingAutoClearInvalidAutoOrderHistory.value,
  )
  if (cfSwingAutoOrderHistoryCleanupSettingsReady.value) {
    cfSwingAutoOrderHistoryCleanupDraftInitialized.value = true
  }
}

const syncCardLayoutDrafts = () => {
  if (cardLayoutSaving.value) return
  taskCardViewModeDraft.value = normalizeTradingCardViewMode(
    taskCardViewMode.value,
    TRADING_CARD_TASK_VIEW_MODE_DEFAULT,
  )
  taskCardTileColumnsDraft.value = String(
    normalizeTradingCardTileColumns(taskCardTileColumns.value),
  )
  planCardViewModeDraft.value = normalizeTradingCardViewMode(
    planCardViewMode.value,
    TRADING_CARD_PLAN_VIEW_MODE_DEFAULT,
  )
  planCardTileColumnsDraft.value = String(
    normalizeTradingCardTileColumns(planCardTileColumns.value),
  )
}

const buildHistoryRecordErrorText = (error, fallbackText) => {
  const detail = error?.response?.data?.detail || error?.message || '-'
  return `${fallbackText}: ${detail}`
}

const buildLimitChaseErrorText = (error, fallbackText) => {
  const detail = error?.response?.data?.detail || error?.message || '-'
  return `${fallbackText}: ${detail}`
}

const buildCfSwingAutoOrderHistoryCleanupErrorText = (error, fallbackText) => {
  const detail = error?.response?.data?.detail || error?.message || '-'
  return `${fallbackText}: ${detail}`
}

const buildCardLayoutErrorText = (error, fallbackText) => {
  const detail = error?.response?.data?.detail || error?.message || '-'
  return `${fallbackText}: ${detail}`
}

const handleTaskHistoryCleanupInput = (event) => {
  taskHistoryCleanupDaysDraft.value = normalizeHistoryCleanupDaysText(event?.target?.value)
}

const handleTaskHistoryCleanupFocus = () => {
  taskHistoryCleanupFocused.value = true
}

const handleTaskHistoryCleanupBlur = () => {
  taskHistoryCleanupFocused.value = false
}

const handlePlanHistoryCleanupInput = (event) => {
  planHistoryCleanupDaysDraft.value = normalizeHistoryCleanupDaysText(event?.target?.value)
}

const handlePlanHistoryCleanupFocus = () => {
  planHistoryCleanupFocused.value = true
}

const handlePlanHistoryCleanupBlur = () => {
  planHistoryCleanupFocused.value = false
}

const handleLimitChaseTimeoutInput = (event) => {
  limitChaseTimeoutMinutesDraft.value = normalizeNonNegativeIntegerText(event?.target?.value)
}

const handleLimitChaseTimeoutFocus = () => {
  limitChaseTimeoutFocused.value = true
}

const handleLimitChaseTimeoutBlur = () => {
  limitChaseTimeoutFocused.value = false
}

const selectLimitChaseTimeoutBehavior = (value) => {
  limitChaseTimeoutBehaviorDraft.value = normalizeLimitChaseTimeoutBehavior(value)
}

const handlePredictionMarketLimitChaseTimeoutInput = (event) => {
  predictionMarketLimitChaseTimeoutMinutesDraft.value = normalizeNonNegativeIntegerText(
    event?.target?.value,
  )
}

const handlePredictionMarketLimitChaseTimeoutFocus = () => {
  predictionMarketLimitChaseTimeoutFocused.value = true
}

const handlePredictionMarketLimitChaseTimeoutBlur = () => {
  predictionMarketLimitChaseTimeoutFocused.value = false
}

const selectPredictionMarketLimitChaseTimeoutBehavior = (value) => {
  predictionMarketLimitChaseTimeoutBehaviorDraft.value = normalizeLimitChaseTimeoutBehavior(value)
}

const selectTaskCardViewMode = (value) => {
  taskCardViewModeDraft.value = normalizeTradingCardViewMode(
    value,
    TRADING_CARD_TASK_VIEW_MODE_DEFAULT,
  )
}

const selectPlanCardViewMode = (value) => {
  planCardViewModeDraft.value = normalizeTradingCardViewMode(
    value,
    TRADING_CARD_PLAN_VIEW_MODE_DEFAULT,
  )
}

const handleTaskCardTileColumnsInput = (event) => {
  const normalized = normalizeCardLayoutTileColumnsText(event?.target?.value)
  taskCardTileColumnsDraft.value = normalized
  if (event?.target) event.target.value = formatCardLayoutTileColumnsInputValue(normalized)
}

const handlePlanCardTileColumnsInput = (event) => {
  const normalized = normalizeCardLayoutTileColumnsText(event?.target?.value)
  planCardTileColumnsDraft.value = normalized
  if (event?.target) event.target.value = formatCardLayoutTileColumnsInputValue(normalized)
}

const handlePlanSubTaskDefaultConfigPageChange = (value) => {
  setPlanSubTaskDefaultConfigPage(value)
}

const handlePlanAutoStartOnCreatePlanKeysChange = (value) => {
  setPlanAutoStartOnCreatePlanKeys(value)
}

const handleAutoBuildRelayTreeCardsEnabledChange = (value) => {
  setAutoBuildRelayTreeCardsEnabled(value)
}

const handleCfSwingDefaultShowClosedSlotsPlansChange = (value) => {
  setCfSwingDefaultShowClosedSlotsPlans(value)
}

const handleCfSwingDefaultAutoCloseOrdersPlansChange = (value) => {
  setCfSwingDefaultAutoCloseOrdersPlans(value)
}

const selectCfSwingAutoClearInvalidAutoOrderHistory = (value) => {
  cfSwingAutoClearInvalidAutoOrderHistoryDraft.value = Boolean(value)
}

const handleTaskCardAutoCollapseOnCreateEnabledChange = (value) => {
  setTaskCardAutoCollapseOnCreateEnabled(value)
}

const handleTaskCardAutoCollapseAfterCreateSecondsInput = (event) => {
  setTaskCardAutoCollapseAfterCreateSecondsInput(event?.target?.value || '')
}

const handleTaskCardAutoCollapseAfterCreateSecondsBlur = () => {
  commitTaskCardAutoCollapseAfterCreateSecondsInput()
}

const handleTaskCardAutoCollapseOnFinishEnabledChange = (value) => {
  setTaskCardAutoCollapseOnFinishEnabled(value)
}

const handleTaskCardAutoCollapseAfterFinishSecondsInput = (event) => {
  setTaskCardAutoCollapseAfterFinishSecondsInput(event?.target?.value || '')
}

const handleTaskCardAutoCollapseAfterFinishSecondsBlur = () => {
  commitTaskCardAutoCollapseAfterFinishSecondsInput()
}

const handleTaskCardVisualGapInput = (event) => {
  setTaskCardVisualGapInput(event?.target?.value || '')
}

const handleTaskCardVisualGapBlur = () => {
  commitTaskCardVisualGapInput()
}

const handlePlanCardVisualGapInput = (event) => {
  setPlanCardVisualGapInput(event?.target?.value || '')
}

const handlePlanCardVisualGapBlur = () => {
  commitPlanCardVisualGapInput()
}

const handleCfSwing01MaxUnfinishedSlotsInput = (event) => {
  setCfSwing01MaxUnfinishedSlotsInput(event?.target?.value || '')
}

const handleCfSwing01MaxUnfinishedSlotsBlur = () => {
  commitCfSwing01MaxUnfinishedSlotsInput()
}

const handleCfSwing02MaxUnfinishedSlotsInput = (event) => {
  setCfSwing02MaxUnfinishedSlotsInput(event?.target?.value || '')
}

const handleCfSwing02MaxUnfinishedSlotsBlur = () => {
  commitCfSwing02MaxUnfinishedSlotsInput()
}

const saveTaskHistoryCleanupDays = async () => {
  if (!canSaveTaskHistoryCleanup.value) return
  taskHistoryCleanupSaving.value = true
  historyCleanupErrorText.value = ''
  const submittedDraft = taskHistoryCleanupDaysDraft.value
  try {
    const nextPayload = await updateHistoryRecordSettings({
      taskCleanupDays: parsedTaskHistoryCleanupDays.value,
    })
    if (taskHistoryCleanupDaysDraft.value === submittedDraft) {
      taskHistoryCleanupDaysDraft.value = formatHistoryCleanupDraftValue(
        nextPayload?.task_cleanup_days,
      )
    }
  } catch (error) {
    if (taskHistoryCleanupDaysDraft.value === submittedDraft) {
      historyCleanupErrorText.value = buildHistoryRecordErrorText(
        error,
        tGlobal('ui.app.text.settings_preferences_history_task_cleanup_days_save_failed_prefix'),
      )
    }
  } finally {
    taskHistoryCleanupSaving.value = false
  }
}

const savePlanHistoryCleanupDays = async () => {
  if (!canSavePlanHistoryCleanup.value) return
  planHistoryCleanupSaving.value = true
  historyCleanupErrorText.value = ''
  const submittedDraft = planHistoryCleanupDaysDraft.value
  try {
    const nextPayload = await updateHistoryRecordSettings({
      planCleanupDays: parsedPlanHistoryCleanupDays.value,
    })
    if (planHistoryCleanupDaysDraft.value === submittedDraft) {
      planHistoryCleanupDaysDraft.value = formatHistoryCleanupDraftValue(
        nextPayload?.plan_cleanup_days,
      )
    }
  } catch (error) {
    if (planHistoryCleanupDaysDraft.value === submittedDraft) {
      historyCleanupErrorText.value = buildHistoryRecordErrorText(
        error,
        tGlobal('ui.app.text.settings_preferences_history_plan_cleanup_days_save_failed_prefix'),
      )
    }
  } finally {
    planHistoryCleanupSaving.value = false
  }
}

const saveLimitChaseSettings = async () => {
  if (!canSaveLimitChase.value) return
  limitChaseSaving.value = true
  limitChaseErrorText.value = ''
  const submittedMinutesDraft = limitChaseTimeoutMinutesDraft.value
  const submittedBehaviorDraft = limitChaseTimeoutBehaviorDraft.value
  const submittedPredictionMarketMinutesDraft = predictionMarketLimitChaseTimeoutMinutesDraft.value
  const submittedPredictionMarketBehaviorDraft =
    predictionMarketLimitChaseTimeoutBehaviorDraft.value
  try {
    const nextPayload = await updateLimitChaseSettings({
      timeoutMinutes: nextLimitChaseTimeoutMinutes.value,
      timeoutBehavior: normalizedLimitChaseTimeoutBehaviorDraft.value,
      predictionMarketTimeoutMinutes: nextPredictionMarketLimitChaseTimeoutMinutes.value,
      predictionMarketTimeoutBehavior:
        normalizedPredictionMarketLimitChaseTimeoutBehaviorDraft.value,
    })
    if (limitChaseTimeoutMinutesDraft.value === submittedMinutesDraft) {
      limitChaseTimeoutMinutesDraft.value = formatLimitChaseTimeoutDraftValue(
        nextPayload?.timeout_minutes,
      )
    }
    if (limitChaseTimeoutBehaviorDraft.value === submittedBehaviorDraft) {
      limitChaseTimeoutBehaviorDraft.value = normalizeLimitChaseTimeoutBehavior(
        nextPayload?.timeout_behavior,
      )
    }
    if (
      predictionMarketLimitChaseTimeoutMinutesDraft.value === submittedPredictionMarketMinutesDraft
    ) {
      predictionMarketLimitChaseTimeoutMinutesDraft.value =
        formatPredictionMarketLimitChaseTimeoutDraftValue(
          nextPayload?.prediction_market_timeout_minutes,
        )
    }
    if (
      predictionMarketLimitChaseTimeoutBehaviorDraft.value ===
      submittedPredictionMarketBehaviorDraft
    ) {
      predictionMarketLimitChaseTimeoutBehaviorDraft.value = normalizeLimitChaseTimeoutBehavior(
        nextPayload?.prediction_market_timeout_behavior,
      )
    }
  } catch (error) {
    if (
      limitChaseTimeoutMinutesDraft.value === submittedMinutesDraft &&
      limitChaseTimeoutBehaviorDraft.value === submittedBehaviorDraft &&
      predictionMarketLimitChaseTimeoutMinutesDraft.value ===
        submittedPredictionMarketMinutesDraft &&
      predictionMarketLimitChaseTimeoutBehaviorDraft.value ===
        submittedPredictionMarketBehaviorDraft
    ) {
      limitChaseErrorText.value = buildLimitChaseErrorText(
        error,
        tGlobal('ui.app.text.settings_preferences_limit_chase_save_failed_prefix'),
      )
    }
  } finally {
    limitChaseSaving.value = false
  }
}

const saveCfSwingAutoOrderHistoryCleanupSettings = async () => {
  if (!canSaveCfSwingAutoOrderHistoryCleanup.value) return
  cfSwingAutoOrderHistoryCleanupSaving.value = true
  cfSwingAutoOrderHistoryCleanupErrorText.value = ''
  const submittedDraft = cfSwingAutoClearInvalidAutoOrderHistoryDraft.value
  try {
    const nextPayload = await updateCfSwingAutoOrderHistoryCleanupSettings({
      autoClearInvalidAutoOrderHistory: submittedDraft,
    })
    if (cfSwingAutoClearInvalidAutoOrderHistoryDraft.value === submittedDraft) {
      cfSwingAutoClearInvalidAutoOrderHistoryDraft.value = Boolean(
        nextPayload?.auto_clear_invalid_auto_order_history,
      )
    }
  } catch (error) {
    if (cfSwingAutoClearInvalidAutoOrderHistoryDraft.value === submittedDraft) {
      cfSwingAutoOrderHistoryCleanupErrorText.value = buildCfSwingAutoOrderHistoryCleanupErrorText(
          error,
          tGlobal(
            'ui.app.text.settings_preferences_cf_swing_auto_clear_invalid_auto_order_history_save_failed_prefix',
          ),
        )
    }
  } finally {
    cfSwingAutoOrderHistoryCleanupSaving.value = false
  }
}

const saveCardLayoutSettings = async () => {
  if (!canSaveCardLayout.value) return
  cardLayoutSaving.value = true
  cardLayoutErrorText.value = ''
  const submittedTaskModeDraft = taskCardViewModeDraft.value
  const submittedTaskColumnsDraft = taskCardTileColumnsDraft.value
  const submittedPlanModeDraft = planCardViewModeDraft.value
  const submittedPlanColumnsDraft = planCardTileColumnsDraft.value
  try {
    const nextPayload = await updateTradingCardLayoutSettings({
      taskViewMode: normalizedTaskCardViewModeDraft.value,
      taskTileColumns: parsedTaskCardTileColumns.value,
      planViewMode: normalizedPlanCardViewModeDraft.value,
      planTileColumns: parsedPlanCardTileColumns.value,
    })
    if (
      taskCardViewModeDraft.value === submittedTaskModeDraft &&
      taskCardTileColumnsDraft.value === submittedTaskColumnsDraft &&
      planCardViewModeDraft.value === submittedPlanModeDraft &&
      planCardTileColumnsDraft.value === submittedPlanColumnsDraft
    ) {
      taskCardViewModeDraft.value = normalizeTradingCardViewMode(
        nextPayload?.task_view_mode,
        TRADING_CARD_TASK_VIEW_MODE_DEFAULT,
      )
      taskCardTileColumnsDraft.value = String(
        normalizeTradingCardTileColumns(nextPayload?.task_tile_columns),
      )
      planCardViewModeDraft.value = normalizeTradingCardViewMode(
        nextPayload?.plan_view_mode,
        TRADING_CARD_PLAN_VIEW_MODE_DEFAULT,
      )
      planCardTileColumnsDraft.value = String(
        normalizeTradingCardTileColumns(nextPayload?.plan_tile_columns),
      )
    }
  } catch (error) {
    if (
      taskCardViewModeDraft.value === submittedTaskModeDraft &&
      taskCardTileColumnsDraft.value === submittedTaskColumnsDraft &&
      planCardViewModeDraft.value === submittedPlanModeDraft &&
      planCardTileColumnsDraft.value === submittedPlanColumnsDraft
    ) {
      cardLayoutErrorText.value = buildCardLayoutErrorText(
        error,
        tGlobal('ui.app.text.settings_preferences_card_layout_save_failed_prefix'),
      )
    }
  } finally {
    cardLayoutSaving.value = false
  }
}

watch(
  historyRecordTaskCleanupDays,
  () => {
    syncTaskHistoryCleanupDraft()
  },
  { immediate: true },
)

watch(
  historyRecordPlanCleanupDays,
  () => {
    syncPlanHistoryCleanupDraft()
  },
  { immediate: true },
)

watch(
  [
    limitChaseTimeoutMinutes,
    limitChaseTimeoutBehavior,
    predictionMarketLimitChaseTimeoutMinutes,
    predictionMarketLimitChaseTimeoutBehavior,
  ],
  () => {
    syncLimitChaseDrafts()
  },
  { immediate: true },
)

watch(
  [cfSwingAutoClearInvalidAutoOrderHistory, cfSwingAutoOrderHistoryCleanupSettingsReady],
  () => {
    syncCfSwingAutoOrderHistoryCleanupDraft()
  },
  { immediate: true },
)

watch(
  [taskCardViewMode, taskCardTileColumns, planCardViewMode, planCardTileColumns],
  () => {
    syncCardLayoutDrafts()
  },
  { immediate: true },
)

watch(
  historyRecordRestartRetention,
  (value) => {
    syncHistoryRestartRetentionDraft(value)
  },
  { immediate: true, deep: true },
)

watch(
  historyRestartRetentionDraft,
  async (value) => {
    if (!historyRecordSettingsReady.value) return
    if (historyRestartRetentionSyncing.value) return

    const normalizedNext = normalizeHistoryRestartRetentionArray(value)
    const normalizedCurrent = normalizeHistoryRestartRetentionArray(
      historyRecordRestartRetention.value,
    )
    if (JSON.stringify(normalizedNext) === JSON.stringify(normalizedCurrent)) return

    historyRestartRetentionSaving.value = true
    historyRestartRetentionErrorText.value = ''
    try {
      await updateHistoryRecordSettings({
        restartRetention: normalizedNext,
      })
      requestGlobalTasksFullSnapshot({ pruneMissingHistory: true })
    } catch (error) {
      historyRestartRetentionErrorText.value = buildHistoryRecordErrorText(
        error,
        tGlobal('ui.app.text.settings_preferences_restart_history_save_failed_prefix'),
      )
      syncHistoryRestartRetentionDraft(normalizedCurrent)
    } finally {
      historyRestartRetentionSaving.value = false
    }
  },
  { deep: true },
)

onMounted(async () => {
  historyCleanupErrorText.value = ''
  historyRestartRetentionErrorText.value = ''
  limitChaseErrorText.value = ''
  cfSwingAutoOrderHistoryCleanupErrorText.value = ''
  cardLayoutErrorText.value = ''
  try {
    await ensureHistoryRecordSettingsLoaded()
  } catch (error) {
    historyCleanupErrorText.value = buildHistoryRecordErrorText(
      error,
      tGlobal('ui.app.text.settings_preferences_history_cleanup_days_load_failed_prefix'),
    )
  }
  try {
    await ensureLimitChaseSettingsLoaded()
  } catch (error) {
    limitChaseErrorText.value = buildLimitChaseErrorText(
      error,
      tGlobal('ui.app.text.settings_preferences_limit_chase_load_failed_prefix'),
    )
  }
  try {
    await ensureCfSwingAutoOrderHistoryCleanupSettingsLoaded()
  } catch (error) {
    cfSwingAutoOrderHistoryCleanupErrorText.value = buildCfSwingAutoOrderHistoryCleanupErrorText(
        error,
        tGlobal(
          'ui.app.text.settings_preferences_cf_swing_auto_clear_invalid_auto_order_history_load_failed_prefix',
        ),
      )
  }
  try {
    await ensureTradingCardLayoutSettingsLoaded()
  } catch (error) {
    cardLayoutErrorText.value = buildCardLayoutErrorText(
      error,
      tGlobal('ui.app.text.settings_preferences_card_layout_load_failed_prefix'),
    )
  }
})

const cardFilterSettingsSection = ref(null)

const scrollToPendingCardFilterSettings = async () => {
  if (!pendingTradingCardFilterSettings.value) return
  await nextTick()
  if (!cardFilterSettingsSection.value?.isConnected) return
  pendingTradingCardFilterSettings.value = false
  cardFilterSettingsSection.value.scrollIntoView({ behavior: 'instant', block: 'start' })
}

onActivated(scrollToPendingCardFilterSettings)
watch(pendingTradingCardFilterSettings, scrollToPendingCardFilterSettings, { flush: 'post' })

const openBinanceUsdcPairsSettings = () => {
  window.dispatchEvent(
    new CustomEvent(SETTINGS_SECTION_SWITCH_EVENT, {
      detail: { sectionId: SETTINGS_SECTION_ID_BINANCE_USDC_PAIRS },
    }),
  )
}
</script>

<template>
  <div class="settings-panel-preferences">
    <section class="trade-panel settings-panel-preferences__panel">

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <div class="settings-panel-preferences__title-row">
            <h3 class="premium-setting-title">
              {{ $t('ui.app.text.convenient_quote_unit_title') }}
            </h3>
            <InfoIcon width="420px" align="right">
              <div class="tt-desc settings-panel-preferences__multiline-tooltip-text">
                {{ $t('ui.app.text.convenient_quote_unit_info') }}
              </div>
            </InfoIcon>
          </div>
        </div>
        <div class="settings-panel-preferences__chip-row">
          <template
            v-for="option in radioBooleanOptions"
            :key="`convenient-quote-unit-${option.id}`"
          >
            <input
              :id="`preferences-convenient-quote-unit-${option.id}`"
              v-model="convenientQuoteUnitEnabled"
              class="account-radio-input"
              type="radio"
              :value="option.value"
            />
            <label
              :for="`preferences-convenient-quote-unit-${option.id}`"
              class="account-radio-label settings-panel-preferences__chip-label"
            >
              {{ $t(option.labelKey) }}
            </label>
          </template>
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <div class="settings-panel-preferences__title-row">
            <h3 class="premium-setting-title">{{ $t('ui.app.text.binance_auto_usdc') }}</h3>
            <InfoIcon width="420px" align="right">
              <div class="tt-desc settings-panel-preferences__multiline-tooltip-text">
                {{ $t('ui.app.text.binance_auto_usdc_info') }}
              </div>
            </InfoIcon>
            <button
              type="button"
              class="settings-panel-preferences__link-btn"
              :title="$t('ui.app.text.settings_binance_usdc_pairs_open_button')"
              :aria-label="$t('ui.app.text.settings_binance_usdc_pairs_open_button')"
              @click="openBinanceUsdcPairsSettings"
            >
              <svg
                viewBox="0 0 24 24"
                fill="none"
                xmlns="http://www.w3.org/2000/svg"
                aria-hidden="true"
              >
                <path
                  d="M14 7H16C18.7614 7 21 9.23858 21 12C21 14.7614 18.7614 17 16 17H14M10 7H8C5.23858 7 3 9.23858 3 12C3 14.7614 5.23858 17 8 17H10M8 12H16"
                  stroke="currentColor"
                  stroke-width="2"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </button>
          </div>
        </div>
        <div class="settings-panel-preferences__chip-row">
          <template v-for="option in radioBooleanOptions" :key="`binance-usdc-${option.id}`">
            <input
              :id="`preferences-binance-usdc-${option.id}`"
              v-model="autoSwitchBinanceUsdc"
              class="account-radio-input"
              type="radio"
              :value="option.value"
            />
            <label
              :for="`preferences-binance-usdc-${option.id}`"
              class="account-radio-label settings-panel-preferences__chip-label"
            >
              {{ $t(option.labelKey) }}
            </label>
          </template>
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <div class="settings-panel-preferences__title-row">
            <h3 class="premium-setting-title">{{ $t('ui.app.text.base_amount_mode_title') }}</h3>
            <InfoIcon width="300px" align="right">
              <div class="tt-desc">
                {{ $t('ui.app.text.base_amount_mode_info_desc') }}
              </div>
              <div class="tt-divider-small"></div>
              <div class="tt-item">
                {{ $t('ui.app.text.base_amount_mode_info_item_1') }}
              </div>
              <div class="tt-item">
                {{ $t('ui.app.text.base_amount_mode_info_item_2') }}
              </div>
              <div class="tt-divider-small"></div>
              <div class="tt-item">
                {{ $t('ui.app.text.base_amount_mode_info_footer') }}
              </div>
              <div class="tt-desc settings-panel-preferences__multiline-tooltip-text">
                {{ $t('ui.app.text.base_amount_mode_description') }}
              </div>
            </InfoIcon>
          </div>
        </div>
        <div class="settings-panel-preferences__chip-row">
          <template v-for="option in baseAmountModeOptions" :key="`base-amount-mode-${option.id}`">
            <input
              :id="`preferences-base-amount-mode-${option.id}`"
              v-model="baseAmountModePreference"
              class="account-radio-input"
              type="radio"
              :value="option.value"
            />
            <label
              :for="`preferences-base-amount-mode-${option.id}`"
              class="account-radio-label settings-panel-preferences__chip-label"
            >
              {{ $t(option.labelKey) }}
            </label>
          </template>
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <h3 class="premium-setting-title">
            {{ $t('ui.app.text.settings_preferences_toast_position_title') }}
          </h3>
        </div>
        <div class="settings-panel-preferences__chip-row">
          <template v-for="option in toastPositionOptions" :key="`toast-position-${option.id}`">
            <input
              :id="`preferences-toast-position-${option.id}`"
              v-model="globalToastPosition"
              class="account-radio-input"
              type="radio"
              :value="option.value"
            />
            <label
              :for="`preferences-toast-position-${option.id}`"
              class="account-radio-label settings-panel-preferences__chip-label"
            >
              {{ $t(option.labelKey) }}
            </label>
          </template>
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <div class="settings-panel-preferences__title-row">
            <h3 class="premium-setting-title">
              {{ $t('ui.app.text.settings_preferences_task_instant_button_title') }}
            </h3>
            <InfoIcon width="360px" align="right">
              <div class="tt-desc settings-panel-preferences__multiline-tooltip-text">
                {{ $t('ui.app.text.settings_preferences_task_instant_button_info') }}
              </div>
            </InfoIcon>
          </div>
        </div>
        <div class="settings-panel-preferences__chip-row">
          <template v-for="value in [true, false]" :key="`task-instant-button-${value}`">
            <input
              :id="`preferences-task-instant-button-${value}`"
              class="account-radio-input"
              type="radio"
              name="preferences-task-instant-button"
              :value="value"
              :checked="taskInstantButtonEnabled === value"
              @change="setTaskInstantButtonEnabled(value)"
            />
            <label
              :for="`preferences-task-instant-button-${value}`"
              class="account-radio-label settings-panel-preferences__chip-label"
            >
              {{ $t(value ? 'ui.app.text.base_amount_mode_enabled' : 'ui.app.text.base_amount_mode_disabled') }}
            </label>
          </template>
        </div>
      </section>

      <section v-if="taskInstantButtonEnabled" class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <div class="settings-panel-preferences__title-row">
            <h3 class="premium-setting-title">
              {{ $t('ui.app.text.settings_preferences_instant_button_state_title') }}
            </h3>
            <InfoIcon width="360px" align="right">
              <div class="tt-desc">
                {{ $t('ui.app.text.settings_preferences_instant_button_state_info') }}
              </div>
            </InfoIcon>
          </div>
        </div>
        <div class="settings-panel-preferences__chip-row">
          <template v-for="option in INSTANT_BUTTON_STATE_OPTIONS" :key="option">
            <input
              :id="`preferences-instant-button-state-${option}`"
              class="account-radio-input"
              type="radio"
              name="instant-button-state-preference"
              :checked="instantButtonStatePreference === option"
              @change="setInstantButtonStatePreference(option)"
            />
            <label
              :for="`preferences-instant-button-state-${option}`"
              class="account-radio-label settings-panel-preferences__chip-label"
            >
              {{ $t(`ui.app.text.settings_preferences_instant_button_state_${option}`) }}
            </label>
          </template>
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <div class="settings-panel-preferences__title-row">
            <h3 class="premium-setting-title">
              {{ $t('ui.app.text.settings_preferences_plan_sub_task_default_config_page_title') }}
            </h3>
            <InfoIcon width="420px" align="right">
              <div class="tt-desc">
                {{
                  $t('ui.app.text.settings_preferences_plan_sub_task_default_config_page_info_desc')
                }}
              </div>
              <div class="tt-divider-small"></div>
              <div class="tt-item">
                {{
                  $t(
                    'ui.app.text.settings_preferences_plan_sub_task_default_config_page_info_item_1',
                  )
                }}
              </div>
              <div class="tt-item">
                {{
                  $t(
                    'ui.app.text.settings_preferences_plan_sub_task_default_config_page_info_item_3',
                  )
                }}
              </div>
              <div class="tt-item">
                {{
                  $t(
                    'ui.app.text.settings_preferences_plan_sub_task_default_config_page_info_item_4',
                  )
                }}
              </div>
            </InfoIcon>
          </div>
        </div>
        <div class="settings-panel-preferences__chip-row">
          <template
            v-for="option in planSubTaskDefaultConfigPageOptions"
            :key="`plan-sub-task-default-config-page-${option.id}`"
          >
            <input
              :id="`preferences-plan-sub-task-default-config-page-${option.id}`"
              class="account-radio-input"
              type="radio"
              :checked="planSubTaskDefaultConfigPage === option.value"
              @change="handlePlanSubTaskDefaultConfigPageChange(option.value)"
            />
            <label
              :for="`preferences-plan-sub-task-default-config-page-${option.id}`"
              class="account-radio-label settings-panel-preferences__chip-label"
            >
              {{ $t(option.labelKey) }}
            </label>
          </template>
        </div>

      </section>

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <div class="settings-panel-preferences__title-row">
            <h3 class="premium-setting-title">
              {{ $t('ui.app.text.settings_preferences_config_value_save_title') }}
            </h3>
            <InfoIcon width="420px" align="right">
              <div class="tt-desc settings-panel-preferences__multiline-tooltip-text">
                {{ $t('ui.app.text.settings_preferences_config_value_save_info') }}
              </div>
              <div class="tt-example-block">
                {{ $t('ui.app.text.settings_preferences_config_value_save_example') }}
              </div>
              <div class="tt-desc settings-panel-preferences__multiline-tooltip-text">
                {{ $t('ui.app.text.settings_preferences_config_value_save_footer') }}
              </div>
            </InfoIcon>
          </div>
        </div>
        <div class="settings-panel-preferences__chip-row">
          <template v-for="option in ['inherit', 'independent']" :key="option">
            <input
              :id="`preferences-config-value-save-${option}`"
              class="account-radio-input"
              type="radio"
              name="config-value-save-preference"
              :checked="configValueSavePreference === option"
              @change="setConfigValueSavePreference(option)"
            />
            <label
              :for="`preferences-config-value-save-${option}`"
              class="account-radio-label settings-panel-preferences__chip-label"
            >
              {{ $t(`ui.app.text.settings_preferences_config_value_save_${option}`) }}
            </label>
          </template>
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <div class="settings-panel-preferences__title-row">
            <h3 class="premium-setting-title">
              {{ $t('ui.app.text.settings_preferences_close_transcription_plan_title') }}
            </h3>
          </div>
        </div>
        <div class="settings-panel-preferences__chip-row">
          <template v-for="option in CLOSE_TRANSCRIPTION_PLAN_OPTIONS" :key="option">
            <input
              :id="`preferences-close-transcription-plan-${option}`"
              class="account-radio-input"
              type="radio"
              name="close-transcription-plan-preference"
              :checked="closeTranscriptionPlanPreference === option"
              @change="setCloseTranscriptionPlanPreference(option)"
            />
            <label
              :for="`preferences-close-transcription-plan-${option}`"
              class="account-radio-label settings-panel-preferences__chip-label"
            >
              {{ resolveTradingPanelTabLabel(option) }}
            </label>
          </template>
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <div class="settings-panel-preferences__title-row">
            <h3 class="premium-setting-title">
              {{ $t('ui.app.text.settings_preferences_auto_build_relay_tree_cards_title') }}
            </h3>
            <InfoIcon width="360px" align="right">
              <div class="tt-desc settings-panel-preferences__multiline-tooltip-text">
                {{ $t('ui.app.text.settings_preferences_auto_build_relay_tree_cards_info') }}
              </div>
            </InfoIcon>
          </div>
        </div>
        <div class="settings-panel-preferences__chip-row">
          <template
            v-for="option in cardFilterHoverHighlightOptions"
            :key="`auto-build-relay-tree-cards-${option.id}`"
          >
            <input
              :id="`preferences-auto-build-relay-tree-cards-${option.id}`"
              class="account-radio-input"
              type="radio"
              :checked="autoBuildRelayTreeCardsEnabled === option.value"
              @change="handleAutoBuildRelayTreeCardsEnabledChange(option.value)"
            />
            <label
              :for="`preferences-auto-build-relay-tree-cards-${option.id}`"
              class="account-radio-label settings-panel-preferences__chip-label"
            >
              {{ $t(option.labelKey) }}
            </label>
          </template>
        </div>
      </section>
    </section>

    <section class="trade-panel settings-panel-preferences__panel">
      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <div class="settings-panel-preferences__title-row">
            <h3 class="premium-setting-title">
              {{ $t('ui.app.text.settings_preferences_restart_history_title') }}
            </h3>
            <InfoIcon width="420px" align="right">
              <div class="tt-desc settings-panel-preferences__multiline-tooltip-text">
                {{ $t('ui.app.text.settings_preferences_restart_history_description') }}
              </div>
            </InfoIcon>
          </div>
        </div>
        <div class="settings-panel-preferences__chip-row">
          <template
            v-for="option in historyRestartRetentionOptions"
            :key="`history-retention-${option.id}`"
          >
            <input
              :id="`preferences-history-retention-${option.id}`"
              v-model="historyRestartRetentionDraft"
              class="account-radio-input"
              type="checkbox"
              :value="option.value"
              :disabled="historyRecordSettingsLoading"
            />
            <label
              :for="`preferences-history-retention-${option.id}`"
              class="account-radio-label settings-panel-preferences__chip-label"
            >
              {{ $t(option.labelKey) }}
            </label>
          </template>
        </div>
        <div
          v-if="historyRestartRetentionErrorText"
          class="settings-panel-preferences__status-error"
        >
          {{ historyRestartRetentionErrorText }}
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <h3 class="premium-setting-title">
            {{ $t('ui.app.text.sound_effect_end_task_slash_plan') }}
          </h3>
        </div>
        <div class="settings-panel-preferences__chip-row">
          <template v-for="option in soundEffectOptions" :key="`sound-${option.id}`">
            <input
              :id="`preferences-sound-${option.id}`"
              v-model="globalSoundEffects"
              class="account-radio-input"
              type="checkbox"
              :value="option.value"
            />
            <label
              :for="`preferences-sound-${option.id}`"
              class="account-radio-label settings-panel-preferences__chip-label"
            >
              {{ $t(option.labelKey) }}
            </label>
          </template>
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <div class="settings-panel-preferences__title-row">
            <h3 class="premium-setting-title">
              {{ $t('ui.app.text.settings_preferences_auto_alias_title') }}
            </h3>
            <InfoIcon width="360px" align="right">
              <div class="tt-desc settings-panel-preferences__multiline-tooltip-text">
                {{ $t('ui.app.text.settings_preferences_auto_alias_description') }}
              </div>
            </InfoIcon>
          </div>
        </div>
        <div class="settings-panel-preferences__chip-row">
          <template v-for="option in autoAliasOptions" :key="`auto-alias-${option.id}`">
            <input
              :id="`preferences-auto-alias-${option.id}`"
              v-model="autoAliasPreferences"
              class="account-radio-input"
              type="checkbox"
              :value="option.value"
            />
            <label
              :for="`preferences-auto-alias-${option.id}`"
              class="account-radio-label settings-panel-preferences__chip-label"
            >
              {{ $t(option.labelKey) }}
            </label>
          </template>
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <div class="settings-panel-preferences__title-row">
            <h3 class="premium-setting-title">{{ $t('ui.app.text.pop_up_window') }}</h3>
            <button
              v-if="largeToastsEnabled"
              type="button"
              class="settings-panel-preferences__link-btn settings-panel-preferences__toast-list-btn"
              :aria-expanded="largeToastListExpanded"
              :aria-controls="largeToastListExpanded ? 'preferences-large-toast-list' : undefined"
              :aria-label="$t('ui.large_toast_preferences.list_toggle')"
              :title="$t('ui.large_toast_preferences.list_toggle')"
              @click="setLargeToastListExpanded(!largeToastListExpanded)"
            >
              <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path
                  d="M8 6.00067L21 6.00139M8 12.0007L21 12.0015M8 18.0007L21 18.0015M3.5 6H3.51M3.5 12H3.51M3.5 18H3.51M4 6C4 6.27614 3.77614 6.5 3.5 6.5C3.22386 6.5 3 6.27614 3 6C3 5.72386 3.22386 5.5 3.5 5.5C3.77614 5.5 4 5.72386 4 6ZM4 12C4 12.2761 3.77614 12.5 3.5 12.5C3.22386 12.5 3 12.2761 3 12C3 11.7239 3.22386 11.5 3.5 11.5C3.77614 11.5 4 11.7239 4 12ZM4 18C4 18.2761 3.77614 18.5 3.5 18.5C3.22386 18.5 3 18.2761 3 18C3 17.7239 3.22386 17.5 3.5 17.5C3.77614 17.5 4 17.7239 4 18Z"
                  stroke="currentColor"
                  stroke-width="2"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </button>
          </div>
        </div>
        <div class="settings-panel-preferences__chip-row">
          <template v-for="option in toastOptions" :key="`toast-${option.id}`">
            <input
              :id="`preferences-toast-${option.id}`"
              v-model="globalToastModes"
              class="account-radio-input"
              type="checkbox"
              :value="option.value"
            />
            <label
              :for="`preferences-toast-${option.id}`"
              class="account-radio-label settings-panel-preferences__chip-label"
            >
              {{ $t(option.labelKey) }}
            </label>
          </template>
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <h3 class="premium-setting-title">{{ $t('ui.app.text.order_confirmation_mode') }}</h3>
        </div>
        <div class="settings-panel-preferences__chip-row">
          <template v-for="option in orderConfirmOptions" :key="`order-confirm-${option.id}`">
            <input
              :id="`preferences-order-confirm-${option.id}`"
              v-model="globalOrderConfirm"
              class="account-radio-input"
              type="checkbox"
              :value="option.value"
            />
            <label
              :for="`preferences-order-confirm-${option.id}`"
              class="account-radio-label settings-panel-preferences__chip-label"
            >
              {{ $t(option.labelKey) }}
            </label>
          </template>
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <h3 class="premium-setting-title">{{ $t('ui.app.text.stop_confirmation_mode') }}</h3>
        </div>
        <div class="settings-panel-preferences__chip-row">
          <template v-for="option in stopConfirmOptions" :key="`stop-confirm-${option.id}`">
            <input
              :id="`preferences-stop-confirm-${option.id}`"
              v-model="globalStopConfirm"
              class="account-radio-input"
              type="checkbox"
              :value="option.value"
            />
            <label
              :for="`preferences-stop-confirm-${option.id}`"
              class="account-radio-label settings-panel-preferences__chip-label"
            >
              {{ $t(option.labelKey) }}
            </label>
          </template>
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <h3 class="premium-setting-title">
            {{ $t('ui.app.text.settings_preferences_delete_mode_title') }}
          </h3>
        </div>
        <div class="settings-panel-preferences__chip-row">
          <template v-for="option in deleteConfirmOptions" :key="`delete-confirm-${option.id}`">
            <input
              :id="`preferences-delete-confirm-${option.id}`"
              v-model="globalDeleteConfirm"
              class="account-radio-input"
              type="checkbox"
              :value="option.value"
            />
            <label
              :for="`preferences-delete-confirm-${option.id}`"
              class="account-radio-label settings-panel-preferences__chip-label"
            >
              {{ $t(option.labelKey) }}
            </label>
          </template>
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <h3 class="premium-setting-title">
            {{ $t('ui.app.text.settings_preferences_plan_auto_start_on_create_title') }}
          </h3>
        </div>
        <div class="settings-panel-preferences__chip-row">
          <template
            v-for="option in planAutoStartOnCreateOptions"
            :key="`plan-auto-start-on-create-${option.id}`"
          >
            <input
              :id="`preferences-plan-auto-start-on-create-${option.id}`"
              v-model="planAutoStartOnCreatePlanKeys"
              class="account-radio-input"
              type="checkbox"
              :value="option.value"
              @change="handlePlanAutoStartOnCreatePlanKeysChange(planAutoStartOnCreatePlanKeys)"
            />
            <label
              :for="`preferences-plan-auto-start-on-create-${option.id}`"
              class="account-radio-label settings-panel-preferences__chip-label"
            >
              {{ $t(option.labelKey) }}
            </label>
          </template>
        </div>
      </section>
    </section>

    <section
      v-if="largeToastsEnabled && largeToastListExpanded"
      id="preferences-large-toast-list"
      class="trade-panel settings-panel-preferences__panel"
    >
      <section
        v-for="id in LARGE_TOAST_PREFERENCES"
        :key="id"
        class="settings-panel-preferences__setting"
        :aria-labelledby="`preferences-large-toast-${id}-title`"
      >
        <div class="premium-setting-header">
          <h3 :id="`preferences-large-toast-${id}-title`" class="premium-setting-title">
            {{ $t('ui.large_toast_preferences.label', { name: getLargeToastName(id) }) }}
          </h3>
        </div>
        <div class="settings-panel-preferences__chip-row">
          <template v-for="option in largeToastSwitchOptions" :key="option.id">
            <input
              :id="`preferences-large-toast-${id}-${option.id}`"
              :name="`preferences-large-toast-${id}`"
              :checked="option.enabled !== disabledLargeToasts.includes(id)"
              class="account-radio-input"
              type="radio"
              @change="setLargeToastEnabled(id, option.enabled)"
            />
            <label
              :for="`preferences-large-toast-${id}-${option.id}`"
              class="account-radio-label settings-panel-preferences__chip-label"
            >
              {{ $t(option.labelKey) }}
            </label>
          </template>
        </div>
      </section>
    </section>

    <section
      ref="cardFilterSettingsSection"
      class="trade-panel settings-panel-preferences__panel settings-panel-preferences__card-filter-panel"
    >
      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <div class="settings-panel-preferences__title-row">
            <h3 class="premium-setting-title">
              {{ $t('ui.app.text.settings_preferences_card_filter_exclusion_rule_title') }}
            </h3>
            <InfoIcon width="420px" align="right">
              <div class="tt-desc settings-panel-preferences__multiline-tooltip-text">
                {{ $t('ui.app.text.settings_preferences_card_filter_exclusion_rule_info') }}
              </div>
            </InfoIcon>
          </div>
        </div>
        <div class="settings-panel-two-row">
          <div
            v-for="group in cardFilterGroups"
            :key="group.id"
            class="settings-panel-preferences__card-filter-row"
          >
            <div class="settings-panel-preferences__card-layout-label">
              {{ $t(group.labelKey) }}
            </div>
            <div
              class="settings-panel-preferences__chip-row settings-panel-preferences__inline-chip-row"
            >
              <template
                v-for="option in cardFilterExclusionRuleOptions"
                :key="`${group.id}-card-filter-exclusion-rule-${option.id}`"
              >
                <input
                  :id="`preferences-${group.id}-card-filter-exclusion-rule-${option.id}`"
                  v-model="cardFilterExclusionRulePreference[group.id]"
                  class="account-radio-input"
                  type="radio"
                  :value="option.value"
                />
                <label
                  :for="`preferences-${group.id}-card-filter-exclusion-rule-${option.id}`"
                  class="account-radio-label settings-panel-preferences__chip-label"
                >
                  {{ $t(option.labelKey) }}
                </label>
              </template>
            </div>
          </div>
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <h3 class="premium-setting-title">
            {{ $t('ui.app.text.settings_preferences_card_filter_hover_highlight_title') }}
          </h3>
        </div>
        <div class="settings-panel-two-row">
          <div
            v-for="group in cardFilterGroups"
            :key="group.id"
            class="settings-panel-preferences__card-filter-row"
          >
            <div class="settings-panel-preferences__card-layout-label">
              {{ $t(group.labelKey) }}
            </div>
            <div
              class="settings-panel-preferences__chip-row settings-panel-preferences__inline-chip-row"
            >
              <template
                v-for="option in cardFilterHoverHighlightOptions"
                :key="`${group.id}-card-filter-hover-highlight-${option.id}`"
              >
                <input
                  :id="`preferences-${group.id}-card-filter-hover-highlight-${option.id}`"
                  v-model="cardFilterHoverHighlightPreference[group.id]"
                  class="account-radio-input"
                  type="radio"
                  :value="option.value"
                />
                <label
                  :for="`preferences-${group.id}-card-filter-hover-highlight-${option.id}`"
                  class="account-radio-label settings-panel-preferences__chip-label"
                >
                  {{ $t(option.labelKey) }}
                </label>
              </template>
            </div>
          </div>
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="settings-panel-preferences__card-filter-tags-in-history">
          <div class="premium-setting-header">
            <div class="settings-panel-preferences__title-row">
              <h3 class="premium-setting-title">
                {{ $t('ui.app.text.settings_preferences_card_filter_tag_types_title') }}
              </h3>
              <InfoIcon width="360px" align="right">
                <div class="tt-desc settings-panel-preferences__multiline-tooltip-text">
                  {{ $t('ui.app.text.settings_preferences_card_filter_tag_types_description') }}
                </div>
              </InfoIcon>
            </div>
          </div>
          <div class="settings-panel-two-row">
            <div
              v-for="group in cardFilterGroups"
              :key="group.id"
              class="settings-panel-preferences__card-filter-row"
            >
              <div class="settings-panel-preferences__card-layout-label">
                {{ $t(group.labelKey) }}
              </div>
              <div
                class="settings-panel-preferences__chip-row settings-panel-preferences__inline-chip-row"
              >
                <template
                  v-for="option in group.tagOptions"
                  :key="`${group.id}-card-filter-tag-type-${option.id}`"
                >
                  <input
                    :id="`preferences-${group.id}-card-filter-tag-type-${option.id}`"
                    v-model="cardFilterTagTypes[group.id]"
                    class="account-radio-input"
                    type="checkbox"
                    :value="option.value"
                  />
                  <label
                    :for="`preferences-${group.id}-card-filter-tag-type-${option.id}`"
                    class="account-radio-label settings-panel-preferences__chip-label"
                  >
                    {{ $t(option.labelKey) }}
                  </label>
                </template>
              </div>
            </div>
          </div>
        </div>

        <div class="settings-panel-preferences__card-layout-in-history">
          <div class="premium-setting-header">
            <h3 class="premium-setting-title">
              {{ $t('ui.app.text.settings_preferences_card_layout_title') }}
            </h3>
          </div>

          <div class="settings-panel-preferences__card-layout-grid">
            <div class="settings-panel-preferences__card-layout-row">
              <div class="settings-panel-preferences__card-layout-label">
                {{ $t('ui.app.text.settings_preferences_card_layout_task_label') }}
              </div>
              <div
                class="settings-panel-preferences__chip-row settings-panel-preferences__inline-chip-row"
              >
                <template
                  v-for="option in cardLayoutViewModeOptions"
                  :key="`task-card-layout-${option.id}`"
                >
                  <input
                    :id="`preferences-task-card-layout-${option.id}`"
                    class="account-radio-input"
                    type="radio"
                    :checked="taskCardViewModeDraft === option.value"
                    :disabled="tradingCardLayoutSettingsLoading"
                    @change="selectTaskCardViewMode(option.value)"
                  />
                  <label
                    :for="`preferences-task-card-layout-${option.id}`"
                    class="account-radio-label settings-panel-preferences__chip-label"
                  >
                    {{ $t(option.labelKey) }}
                  </label>
                </template>
              </div>
              <div
                v-if="isTaskCardLayoutTileDraft"
                class="settings-panel-preferences__card-layout-count-group"
              >
                <span
                  class="settings-panel-preferences__form-label settings-panel-preferences__card-layout-count-label"
                >
                  {{ CARD_LAYOUT_TILE_COLUMNS_PLACEHOLDER }}
                </span>
                <div
                  class="input-wrapper suffix-input settings-inline-input-shell settings-panel-preferences__compact-input settings-panel-preferences__card-layout-count-input"
                >
                  <input
                    :value="displayTaskCardTileColumnsDraft"
                    type="text"
                    class="no-border"
                    inputmode="numeric"
                    spellcheck="false"
                    :placeholder="CARD_LAYOUT_TILE_COLUMNS_DEFAULT_PLACEHOLDER"
                    :disabled="tradingCardLayoutSettingsLoading"
                    @input="handleTaskCardTileColumnsInput"
                    @keydown.enter.prevent="saveCardLayoutSettings"
                  />
                  <span
                    class="suffix settings-inline-input-shell__suffix settings-panel-preferences__compact-input-suffix"
                  >
                    {{ $t('ui.app.text.settings_preferences_card_layout_tile_columns_suffix') }}
                  </span>
                </div>
              </div>
            </div>

            <div class="settings-panel-preferences__card-layout-row">
              <div class="settings-panel-preferences__card-layout-label">
                {{ $t('ui.app.text.settings_preferences_card_layout_plan_label') }}
              </div>
              <div
                class="settings-panel-preferences__chip-row settings-panel-preferences__inline-chip-row"
              >
                <template
                  v-for="option in cardLayoutViewModeOptions"
                  :key="`plan-card-layout-${option.id}`"
                >
                  <input
                    :id="`preferences-plan-card-layout-${option.id}`"
                    class="account-radio-input"
                    type="radio"
                    :checked="planCardViewModeDraft === option.value"
                    :disabled="tradingCardLayoutSettingsLoading"
                    @change="selectPlanCardViewMode(option.value)"
                  />
                  <label
                    :for="`preferences-plan-card-layout-${option.id}`"
                    class="account-radio-label settings-panel-preferences__chip-label"
                  >
                    {{ $t(option.labelKey) }}
                  </label>
                </template>
              </div>
              <div
                v-if="isPlanCardLayoutTileDraft"
                class="settings-panel-preferences__card-layout-count-group"
              >
                <span
                  class="settings-panel-preferences__form-label settings-panel-preferences__card-layout-count-label"
                >
                  {{ CARD_LAYOUT_TILE_COLUMNS_PLACEHOLDER }}
                </span>
                <div
                  class="input-wrapper suffix-input settings-inline-input-shell settings-panel-preferences__compact-input settings-panel-preferences__card-layout-count-input"
                >
                  <input
                    :value="displayPlanCardTileColumnsDraft"
                    type="text"
                    class="no-border"
                    inputmode="numeric"
                    spellcheck="false"
                    :placeholder="CARD_LAYOUT_TILE_COLUMNS_DEFAULT_PLACEHOLDER"
                    :disabled="tradingCardLayoutSettingsLoading"
                    @input="handlePlanCardTileColumnsInput"
                    @keydown.enter.prevent="saveCardLayoutSettings"
                  />
                  <span
                    class="suffix settings-inline-input-shell__suffix settings-panel-preferences__compact-input-suffix"
                  >
                    {{ $t('ui.app.text.settings_preferences_card_layout_tile_columns_suffix') }}
                  </span>
                </div>
              </div>
            </div>

            <button
              type="button"
              class="settings-panel-preferences__history-save-btn settings-panel-preferences__history-save-btn--card-layout"
              :disabled="!canSaveCardLayout"
              :data-settings-dirty="isCardLayoutDirty && !cardLayoutSaving || undefined"
              @click="saveCardLayoutSettings"
            >
              {{ $t('ui.app.text.settings_position_data_save_button') }}
            </button>
          </div>

          <div v-if="cardLayoutErrorText" class="settings-panel-preferences__status-error">
            {{ cardLayoutErrorText }}
          </div>
        </div>

        <div class="settings-panel-preferences__card-spacing-in-history">
          <div class="premium-setting-header">
            <div class="settings-panel-preferences__title-row">
              <h3 class="premium-setting-title">
                {{ $t('ui.app.text.settings_preferences_card_visual_spacing_title') }}
              </h3>
              <InfoIcon width="420px" align="right">
                <div class="tt-desc settings-panel-preferences__multiline-tooltip-text">
                  {{ $t('ui.app.text.settings_preferences_card_visual_spacing_info') }}
                </div>
              </InfoIcon>
            </div>
          </div>

          <div class="settings-panel-preferences__stack">
            <div class="settings-panel-preferences__compound-row">
              <div class="settings-panel-preferences__inline-group">
                <span class="settings-panel-preferences__form-label">
                  {{ $t('ui.app.text.settings_preferences_task_card_visual_spacing_label') }}
                </span>
                <div
                  class="input-wrapper suffix-input settings-inline-input-shell settings-panel-preferences__compact-input"
                >
                  <input
                    :value="taskCardVisualGapInput"
                    type="text"
                    class="no-border"
                    inputmode="numeric"
                    spellcheck="false"
                    :placeholder="TASK_CARD_VISUAL_GAP_PLACEHOLDER"
                    @input="handleTaskCardVisualGapInput"
                    @blur="handleTaskCardVisualGapBlur"
                  />
                  <span
                    class="suffix settings-inline-input-shell__suffix settings-panel-preferences__compact-input-suffix"
                  >
                    {{ $t('ui.app.text.settings_preferences_card_visual_spacing_suffix') }}
                  </span>
                </div>
              </div>

              <div
                class="settings-panel-preferences__inline-group settings-panel-preferences__inline-group--card-spacing-secondary"
              >
                <span class="settings-panel-preferences__form-label">
                  {{ $t('ui.app.text.settings_preferences_plan_card_visual_spacing_label') }}
                </span>
                <div
                  class="input-wrapper suffix-input settings-inline-input-shell settings-panel-preferences__compact-input"
                >
                  <input
                    :value="planCardVisualGapInput"
                    type="text"
                    class="no-border"
                    inputmode="numeric"
                    spellcheck="false"
                    :placeholder="PLAN_CARD_VISUAL_GAP_PLACEHOLDER"
                    @input="handlePlanCardVisualGapInput"
                    @blur="handlePlanCardVisualGapBlur"
                  />
                  <span
                    class="suffix settings-inline-input-shell__suffix settings-panel-preferences__compact-input-suffix"
                  >
                    {{ $t('ui.app.text.settings_preferences_card_visual_spacing_suffix') }}
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <div class="settings-panel-preferences__title-row">
            <h3 class="premium-setting-title">
              {{ $t('ui.app.text.settings_preferences_task_card_auto_collapse_title') }}
            </h3>
            <InfoIcon width="420px" align="right">
              <div class="tt-desc settings-panel-preferences__multiline-tooltip-text">
                {{ $t('ui.app.text.settings_preferences_task_card_auto_collapse_description') }}
              </div>
            </InfoIcon>
          </div>
        </div>

        <div class="settings-panel-preferences__stack">
          <div class="settings-panel-preferences__compound-row">
            <div class="settings-panel-preferences__inline-group">
            <span class="settings-panel-preferences__form-label">
                {{
                  $t(
                    'ui.app.text.settings_preferences_task_card_auto_collapse_create_enabled_label',
                  )
                }}
            </span>
              <div
                class="settings-panel-preferences__chip-row settings-panel-preferences__inline-chip-row"
              >
              <template
                v-for="option in taskCardAutoCollapseOptions"
                :key="`task-card-auto-collapse-create-${option.id}`"
              >
                <input
                  :id="`preferences-task-card-auto-collapse-create-${option.id}`"
                  class="account-radio-input"
                  type="radio"
                  :checked="taskCardAutoCollapseOnCreateEnabled === option.value"
                  @change="handleTaskCardAutoCollapseOnCreateEnabledChange(option.value)"
                />
                <label
                  :for="`preferences-task-card-auto-collapse-create-${option.id}`"
                  class="account-radio-label settings-panel-preferences__chip-label"
                >
                  {{ $t(option.labelKey) }}
                </label>
              </template>
            </div>
            </div>

            <div
              class="settings-panel-preferences__inline-group settings-panel-preferences__inline-group--task-card-seconds"
              :class="{
                'settings-panel-preferences__form-row--inactive':
                  !taskCardAutoCollapseOnCreateEnabled,
              }"
            >
              <span class="settings-panel-preferences__form-label">
                {{
                  $t(
                    'ui.app.text.settings_preferences_task_card_auto_collapse_create_seconds_label',
                  )
                }}
              </span>
              <div
                class="input-wrapper suffix-input settings-inline-input-shell settings-panel-preferences__compact-input"
              >
                <input
                  :value="taskCardAutoCollapseAfterCreateSecondsInput"
                  type="text"
                  class="no-border"
                  inputmode="numeric"
                  spellcheck="false"
                  :placeholder="TASK_CARD_AUTO_COLLAPSE_PLACEHOLDER"
                  @input="handleTaskCardAutoCollapseAfterCreateSecondsInput"
                  @blur="handleTaskCardAutoCollapseAfterCreateSecondsBlur"
                />
                <span
                  class="suffix settings-inline-input-shell__suffix settings-panel-preferences__compact-input-suffix"
                >
                  {{
                    $t('ui.app.text.settings_preferences_task_card_auto_collapse_seconds_suffix')
                  }}
                </span>
              </div>
            </div>
          </div>

          <div class="settings-panel-preferences__compound-row">
            <div class="settings-panel-preferences__inline-group">
            <span class="settings-panel-preferences__form-label">
                {{
                  $t(
                    'ui.app.text.settings_preferences_task_card_auto_collapse_finish_enabled_label',
                  )
                }}
            </span>
              <div
                class="settings-panel-preferences__chip-row settings-panel-preferences__inline-chip-row"
              >
              <template
                v-for="option in taskCardAutoCollapseOptions"
                :key="`task-card-auto-collapse-finish-${option.id}`"
              >
                <input
                  :id="`preferences-task-card-auto-collapse-finish-${option.id}`"
                  class="account-radio-input"
                  type="radio"
                  :checked="taskCardAutoCollapseOnFinishEnabled === option.value"
                  @change="handleTaskCardAutoCollapseOnFinishEnabledChange(option.value)"
                />
                <label
                  :for="`preferences-task-card-auto-collapse-finish-${option.id}`"
                  class="account-radio-label settings-panel-preferences__chip-label"
                >
                  {{ $t(option.labelKey) }}
                </label>
              </template>
            </div>
            </div>

            <div
              class="settings-panel-preferences__inline-group settings-panel-preferences__inline-group--task-card-seconds"
              :class="{
                'settings-panel-preferences__form-row--inactive':
                  !taskCardAutoCollapseOnFinishEnabled,
              }"
            >
              <span class="settings-panel-preferences__form-label">
                {{
                  $t(
                    'ui.app.text.settings_preferences_task_card_auto_collapse_finish_seconds_label',
                  )
                }}
              </span>
              <div
                class="input-wrapper suffix-input settings-inline-input-shell settings-panel-preferences__compact-input"
              >
                <input
                  :value="taskCardAutoCollapseAfterFinishSecondsInput"
                  type="text"
                  class="no-border"
                  inputmode="numeric"
                  spellcheck="false"
                  :placeholder="TASK_CARD_AUTO_COLLAPSE_PLACEHOLDER"
                  @input="handleTaskCardAutoCollapseAfterFinishSecondsInput"
                  @blur="handleTaskCardAutoCollapseAfterFinishSecondsBlur"
                />
                <span
                  class="suffix settings-inline-input-shell__suffix settings-panel-preferences__compact-input-suffix"
                >
                  {{
                    $t('ui.app.text.settings_preferences_task_card_auto_collapse_seconds_suffix')
                  }}
                </span>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <h3 class="premium-setting-title">
            {{ $t('ui.app.text.settings_preferences_card_drawer_title') }}
          </h3>
        </div>
        <div class="settings-panel-preferences__stack">
          <div
            v-for="row in cardDrawerRows"
            :key="row.id"
            class="settings-panel-preferences__compound-row"
            role="group"
            :aria-labelledby="`preferences-${row.id}-card-drawer-label`"
          >
            <span
              :id="`preferences-${row.id}-card-drawer-label`"
              class="settings-panel-preferences__form-label"
            >
              {{ $t(row.labelKey) }}
            </span>
            <div class="settings-panel-preferences__chip-row settings-panel-preferences__inline-chip-row">
              <template v-for="option in row.options" :key="option.id">
                <input
                  :id="`preferences-${row.id}-card-drawer-${option.id}`"
                  v-model="row.model.value"
                  class="account-radio-input"
                  type="checkbox"
                  :value="option.value"
                />
                <label
                  :for="`preferences-${row.id}-card-drawer-${option.id}`"
                  class="account-radio-label settings-panel-preferences__chip-label"
                >
                  {{ $t(option.labelKey) }}
                </label>
              </template>
            </div>
          </div>
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <div class="settings-panel-preferences__title-row">
            <h3 class="premium-setting-title">
              {{ $t('ui.app.text.settings_preferences_history_cleanup_days_title') }}
            </h3>
            <InfoIcon width="420px" align="right">
              <div class="tt-desc settings-panel-preferences__multiline-tooltip-text">
                {{ $t('ui.app.text.settings_preferences_history_cleanup_days_description') }}
              </div>
            </InfoIcon>
          </div>
        </div>

        <div class="settings-panel-preferences__history-grid">
          <section class="settings-panel-preferences__history-column">
            <div class="settings-panel-preferences__history-controls">
              <span class="settings-panel-preferences__history-label">
                {{ $t('ui.app.text.settings_preferences_history_task_cleanup_days_label') }}
              </span>
              <div
                class="input-wrapper suffix-input settings-inline-input-shell settings-panel-preferences__history-input"
              >
                <input
                  :value="taskHistoryCleanupDaysDraft"
                  type="text"
                  class="no-border"
                  inputmode="numeric"
                  spellcheck="false"
                  :placeholder="HISTORY_CLEANUP_PLACEHOLDER"
                  :disabled="historyRecordSettingsLoading"
                  @input="handleTaskHistoryCleanupInput"
                  @focus="handleTaskHistoryCleanupFocus"
                  @blur="handleTaskHistoryCleanupBlur"
                  @keydown.enter.prevent="saveTaskHistoryCleanupDays"
                />
                <span
                  class="suffix settings-inline-input-shell__suffix settings-panel-preferences__history-input-suffix"
                >
                  {{ $t('ui.app.text.settings_preferences_history_cleanup_days_suffix') }}
                </span>
              </div>
              <button
                type="button"
                class="settings-panel-preferences__history-save-btn"
                :disabled="!canSaveTaskHistoryCleanup"
                :data-settings-dirty="isTaskHistoryCleanupDirty && !taskHistoryCleanupSaving || undefined"
                @click="saveTaskHistoryCleanupDays"
              >
                {{ $t('ui.app.text.settings_position_data_save_button') }}
              </button>
            </div>
          </section>

          <section class="settings-panel-preferences__history-column">
            <div class="settings-panel-preferences__history-controls">
              <span class="settings-panel-preferences__history-label">
                {{ $t('ui.app.text.settings_preferences_history_plan_cleanup_days_label') }}
              </span>
              <div
                class="input-wrapper suffix-input settings-inline-input-shell settings-panel-preferences__history-input"
              >
                <input
                  :value="planHistoryCleanupDaysDraft"
                  type="text"
                  class="no-border"
                  inputmode="numeric"
                  spellcheck="false"
                  :placeholder="HISTORY_CLEANUP_PLACEHOLDER"
                  :disabled="historyRecordSettingsLoading"
                  @input="handlePlanHistoryCleanupInput"
                  @focus="handlePlanHistoryCleanupFocus"
                  @blur="handlePlanHistoryCleanupBlur"
                  @keydown.enter.prevent="savePlanHistoryCleanupDays"
                />
                <span
                  class="suffix settings-inline-input-shell__suffix settings-panel-preferences__history-input-suffix"
                >
                  {{ $t('ui.app.text.settings_preferences_history_cleanup_days_suffix') }}
                </span>
              </div>
              <button
                type="button"
                class="settings-panel-preferences__history-save-btn"
                :disabled="!canSavePlanHistoryCleanup"
                :data-settings-dirty="isPlanHistoryCleanupDirty && !planHistoryCleanupSaving || undefined"
                @click="savePlanHistoryCleanupDays"
              >
                {{ $t('ui.app.text.settings_position_data_save_button') }}
              </button>
            </div>
          </section>
        </div>

        <div v-if="historyCleanupErrorText" class="settings-panel-preferences__status-error">
          {{ historyCleanupErrorText }}
        </div>
      </section>
    </section>

    <section class="trade-panel settings-panel-preferences__panel">
      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <div class="settings-panel-preferences__title-row">
            <h3 class="premium-setting-title">
              {{ $t('ui.app.text.settings_preferences_limit_chase_title') }}
            </h3>
            <InfoIcon width="420px" align="right">
              <div class="tt-desc settings-panel-preferences__multiline-tooltip-text">
                {{ $t('ui.app.text.settings_preferences_limit_chase_description') }}
              </div>
            </InfoIcon>
          </div>
        </div>

        <div class="settings-panel-preferences__stack">
          <div class="settings-panel-preferences__limit-chase-grid">
            <div class="settings-panel-preferences__limit-chase-market-label">
              {{ $t('ui.app.text.settings_preferences_limit_chase_spot_perp_label') }}
            </div>
            <div class="settings-panel-preferences__inline-group">
              <span class="settings-panel-preferences__form-label">
                {{ $t('ui.app.text.settings_preferences_limit_chase_timeout_label') }}
              </span>
              <div
                class="input-wrapper suffix-input settings-inline-input-shell settings-panel-preferences__compact-input settings-panel-preferences__limit-chase-timeout-input"
              >
                <input
                  :value="limitChaseTimeoutMinutesDraft"
                  type="text"
                  class="no-border"
                  inputmode="numeric"
                  spellcheck="false"
                  :placeholder="LIMIT_CHASE_TIMEOUT_PLACEHOLDER"
                  :disabled="limitChaseSettingsLoading"
                  @input="handleLimitChaseTimeoutInput"
                  @focus="handleLimitChaseTimeoutFocus"
                  @blur="handleLimitChaseTimeoutBlur"
                  @keydown.enter.prevent="saveLimitChaseSettings"
                />
                <span
                  class="suffix settings-inline-input-shell__suffix settings-panel-preferences__compact-input-suffix"
                >
                  {{ $t('ui.app.text.settings_preferences_limit_chase_timeout_suffix') }}
                </span>
              </div>
            </div>
            <div
              class="settings-panel-preferences__inline-group settings-panel-preferences__inline-group--limit-chase-behavior"
            >
              <span class="settings-panel-preferences__form-label">
                {{ $t('ui.app.text.settings_preferences_limit_chase_behavior_label') }}
              </span>
              <div
                class="settings-panel-preferences__chip-row settings-panel-preferences__inline-chip-row"
              >
                <template
                  v-for="option in limitChaseBehaviorOptions"
                  :key="`limit-chase-behavior-${option.id}`"
                >
                  <input
                    :id="`preferences-limit-chase-behavior-${option.id}`"
                    class="account-radio-input"
                    type="radio"
                    :checked="limitChaseTimeoutBehaviorDraft === option.value"
                    :disabled="limitChaseSettingsLoading"
                    @change="selectLimitChaseTimeoutBehavior(option.value)"
                  />
                  <label
                    :for="`preferences-limit-chase-behavior-${option.id}`"
                    class="account-radio-label settings-panel-preferences__chip-label"
                  >
                    {{ $t(option.labelKey) }}
                  </label>
                </template>
              </div>
            </div>

            <div class="settings-panel-preferences__limit-chase-market-label">
              {{ $t('ui.app.text.settings_preferences_limit_chase_prediction_market_label') }}
            </div>
            <div class="settings-panel-preferences__inline-group">
              <span class="settings-panel-preferences__form-label">
                {{ $t('ui.app.text.settings_preferences_limit_chase_timeout_label') }}
              </span>
              <div
                class="input-wrapper suffix-input settings-inline-input-shell settings-panel-preferences__compact-input settings-panel-preferences__limit-chase-timeout-input"
              >
                <input
                  :value="predictionMarketLimitChaseTimeoutMinutesDraft"
                  type="text"
                  class="no-border"
                  inputmode="numeric"
                  spellcheck="false"
                  :placeholder="PREDICTION_MARKET_LIMIT_CHASE_TIMEOUT_PLACEHOLDER"
                  :disabled="limitChaseSettingsLoading"
                  @input="handlePredictionMarketLimitChaseTimeoutInput"
                  @focus="handlePredictionMarketLimitChaseTimeoutFocus"
                  @blur="handlePredictionMarketLimitChaseTimeoutBlur"
                  @keydown.enter.prevent="saveLimitChaseSettings"
                />
                <span
                  class="suffix settings-inline-input-shell__suffix settings-panel-preferences__compact-input-suffix"
                >
                  {{ $t('ui.app.text.settings_preferences_limit_chase_timeout_suffix') }}
                </span>
              </div>
            </div>
            <div
              class="settings-panel-preferences__inline-group settings-panel-preferences__inline-group--limit-chase-behavior"
            >
              <span class="settings-panel-preferences__form-label">
                {{ $t('ui.app.text.settings_preferences_limit_chase_behavior_label') }}
              </span>
              <div
                class="settings-panel-preferences__chip-row settings-panel-preferences__inline-chip-row"
              >
                <template
                  v-for="option in limitChaseBehaviorOptions"
                  :key="`prediction-market-limit-chase-behavior-${option.id}`"
                >
                  <input
                    :id="`preferences-prediction-market-limit-chase-behavior-${option.id}`"
                    class="account-radio-input"
                    type="radio"
                    :checked="predictionMarketLimitChaseTimeoutBehaviorDraft === option.value"
                    :disabled="limitChaseSettingsLoading"
                    @change="selectPredictionMarketLimitChaseTimeoutBehavior(option.value)"
                  />
                  <label
                    :for="`preferences-prediction-market-limit-chase-behavior-${option.id}`"
                    class="account-radio-label settings-panel-preferences__chip-label"
                  >
                    {{ $t(option.labelKey) }}
                  </label>
                </template>
              </div>
            </div>

            <button
              type="button"
              class="settings-panel-preferences__history-save-btn settings-panel-preferences__history-save-btn--limit-chase"
              :disabled="!canSaveLimitChase"
              :data-settings-dirty="isLimitChaseDirty && !limitChaseSaving || undefined"
              @click="saveLimitChaseSettings"
            >
              {{ $t('ui.app.text.settings_position_data_save_button') }}
            </button>
          </div>
        </div>

        <div v-if="limitChaseErrorText" class="settings-panel-preferences__status-error">
          {{ limitChaseErrorText }}
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="settings-panel-preferences__stack">
          <div
            class="settings-panel-preferences__cf-swing-defaults settings-panel-preferences__subsection"
          >
            <div class="premium-setting-header settings-panel-preferences__subsection-header">
              <h3 class="premium-setting-title">
                {{ $t('ui.app.text.settings_preferences_cf_swing_defaults_title') }}
              </h3>
            </div>

            <div
              class="settings-panel-preferences__compound-row settings-panel-preferences__compound-row--cf-swing"
            >
              <div class="settings-panel-preferences__inline-group">
                <span class="settings-panel-preferences__form-label">
                  {{ $t('ui.app.text.settings_preferences_cf_swing_show_closed_slots_label') }}
                </span>
                <InfoIcon width="360px" align="right">
                  <div class="tt-desc settings-panel-preferences__multiline-tooltip-text">
                    {{ $t('ui.app.text.settings_preferences_cf_swing_show_closed_slots_info') }}
                  </div>
                </InfoIcon>
              </div>
              <div
                class="settings-panel-preferences__chip-row settings-panel-preferences__inline-chip-row"
              >
                <template
                  v-for="option in cfSwingPreferenceOptions"
                  :key="`cf-swing-show-closed-slots-${option.id}`"
                >
                  <input
                    :id="`preferences-cf-swing-show-closed-slots-${option.id}`"
                    v-model="cfSwingDefaultShowClosedSlotsPlans"
                    class="account-radio-input"
                    type="checkbox"
                    :value="option.value"
                    @change="
                      handleCfSwingDefaultShowClosedSlotsPlansChange(
                        cfSwingDefaultShowClosedSlotsPlans,
                      )
                    "
                  />
                  <label
                    :for="`preferences-cf-swing-show-closed-slots-${option.id}`"
                    class="account-radio-label settings-panel-preferences__chip-label"
                  >
                    {{ $t(option.labelKey) }}
                  </label>
                </template>
              </div>
            </div>

            <div
              class="settings-panel-preferences__compound-row settings-panel-preferences__compound-row--cf-swing"
            >
              <div class="settings-panel-preferences__inline-group">
                <span class="settings-panel-preferences__form-label">
                  {{ $t('ui.app.text.settings_preferences_cf_swing_auto_close_orders_label') }}
                </span>
                <InfoIcon width="360px" align="right">
                  <div class="tt-desc settings-panel-preferences__multiline-tooltip-text">
                    {{ $t('ui.app.text.settings_preferences_cf_swing_auto_close_orders_info') }}
                  </div>
                </InfoIcon>
              </div>
              <div
                class="settings-panel-preferences__chip-row settings-panel-preferences__inline-chip-row"
              >
                <template
                  v-for="option in cfSwingPreferenceOptions"
                  :key="`cf-swing-auto-close-orders-${option.id}`"
                >
                  <input
                    :id="`preferences-cf-swing-auto-close-orders-${option.id}`"
                    v-model="cfSwingDefaultAutoCloseOrdersPlans"
                    class="account-radio-input"
                    type="checkbox"
                    :value="option.value"
                    @change="
                      handleCfSwingDefaultAutoCloseOrdersPlansChange(
                        cfSwingDefaultAutoCloseOrdersPlans,
                      )
                    "
                  />
                  <label
                    :for="`preferences-cf-swing-auto-close-orders-${option.id}`"
                    class="account-radio-label settings-panel-preferences__chip-label"
                  >
                    {{ $t(option.labelKey) }}
                  </label>
                </template>
              </div>
            </div>

            <div
              class="settings-panel-preferences__compound-row settings-panel-preferences__compound-row--cf-swing"
            >
              <div class="settings-panel-preferences__inline-group">
                <span class="settings-panel-preferences__form-label">
                  {{
                    $t(
                      'ui.app.text.settings_preferences_cf_swing_auto_clear_invalid_auto_order_history_label',
                    )
                  }}
                </span>
                <InfoIcon width="420px" align="right">
                  <div class="tt-desc settings-panel-preferences__multiline-tooltip-text">
                    {{
                      $t(
                        'ui.app.text.settings_preferences_cf_swing_auto_clear_invalid_auto_order_history_info',
                      )
                    }}
                  </div>
                </InfoIcon>
              </div>
              <div
                class="settings-panel-preferences__chip-row settings-panel-preferences__inline-chip-row"
              >
                <template
                  v-for="option in taskCardAutoCollapseOptions"
                  :key="`cf-swing-auto-clear-invalid-auto-order-history-${option.id}`"
                >
                  <input
                    :id="`preferences-cf-swing-auto-clear-invalid-auto-order-history-${option.id}`"
                    class="account-radio-input"
                    type="radio"
                    :checked="cfSwingAutoClearInvalidAutoOrderHistoryDraft === option.value"
                    :disabled="cfSwingAutoOrderHistoryCleanupSettingsLoading"
                    @change="selectCfSwingAutoClearInvalidAutoOrderHistory(option.value)"
                  />
                  <label
                    :for="`preferences-cf-swing-auto-clear-invalid-auto-order-history-${option.id}`"
                    class="account-radio-label settings-panel-preferences__chip-label"
                  >
                    {{ $t(option.labelKey) }}
                  </label>
                </template>
              </div>
              <button
                type="button"
                class="settings-panel-preferences__history-save-btn settings-panel-preferences__history-save-btn--cf-swing-auto-clear"
                :disabled="!canSaveCfSwingAutoOrderHistoryCleanup"
                :data-settings-dirty="isCfSwingAutoOrderHistoryCleanupDirty && !cfSwingAutoOrderHistoryCleanupSaving || undefined"
                @click="saveCfSwingAutoOrderHistoryCleanupSettings"
              >
                {{ $t('ui.app.text.settings_position_data_save_button') }}
              </button>
            </div>

            <div
              v-if="cfSwingAutoOrderHistoryCleanupErrorText"
              class="settings-panel-preferences__status-error"
            >
              {{ cfSwingAutoOrderHistoryCleanupErrorText }}
            </div>

            <div
              class="settings-panel-preferences__compound-row settings-panel-preferences__compound-row--cf-swing"
            >
              <div class="settings-panel-preferences__inline-group">
                <span class="settings-panel-preferences__form-label">
                  {{ $t('ui.app.text.settings_preferences_cf_swing_max_unfinished_slots_label') }}
                </span>
                <InfoIcon width="360px" align="right">
                  <div class="tt-desc settings-panel-preferences__multiline-tooltip-text">
                    {{ $t('ui.app.text.settings_preferences_cf_swing_max_unfinished_slots_info') }}
                  </div>
                </InfoIcon>
              </div>
            </div>

            <div class="settings-panel-preferences__compound-row">
              <div class="settings-panel-preferences__inline-group">
                <span class="settings-panel-preferences__form-label">
                  {{ $t('ui.app.text.settings_preferences_cf_swing01_option_label') }}
                </span>
                <div
                  class="input-wrapper suffix-input settings-inline-input-shell settings-panel-preferences__compact-input"
                >
                  <input
                    :value="cfSwing01MaxUnfinishedSlotsInput"
                    type="text"
                    class="no-border"
                    inputmode="numeric"
                    spellcheck="false"
                    :placeholder="CF_SWING01_MAX_UNFINISHED_SLOTS_PLACEHOLDER"
                    @input="handleCfSwing01MaxUnfinishedSlotsInput"
                    @blur="handleCfSwing01MaxUnfinishedSlotsBlur"
                  />
                  <span
                    class="suffix settings-inline-input-shell__suffix settings-panel-preferences__compact-input-suffix"
                  >
                    {{
                      $t('ui.app.text.settings_preferences_cf_swing_max_unfinished_slots_suffix')
                    }}
                  </span>
                </div>
              </div>

              <div
                class="settings-panel-preferences__inline-group settings-panel-preferences__inline-group--card-spacing-secondary"
              >
                <span class="settings-panel-preferences__form-label">
                  {{ $t('ui.app.text.settings_preferences_cf_swing02_option_label') }}
                </span>
                <div
                  class="input-wrapper suffix-input settings-inline-input-shell settings-panel-preferences__compact-input"
                >
                  <input
                    :value="cfSwing02MaxUnfinishedSlotsInput"
                    type="text"
                    class="no-border"
                    inputmode="numeric"
                    spellcheck="false"
                    :placeholder="CF_SWING02_MAX_UNFINISHED_SLOTS_PLACEHOLDER"
                    @input="handleCfSwing02MaxUnfinishedSlotsInput"
                    @blur="handleCfSwing02MaxUnfinishedSlotsBlur"
                  />
                  <span
                    class="suffix settings-inline-input-shell__suffix settings-panel-preferences__compact-input-suffix"
                  >
                    {{
                      $t('ui.app.text.settings_preferences_cf_swing_max_unfinished_slots_suffix')
                    }}
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>
    </section>

    <section class="trade-panel settings-panel-preferences__panel">
      <TradingPanelTabCustomNamesSettingsPanel />
    </section>

    <section class="trade-panel settings-panel-preferences__panel">
      <TradingPanelFeedPreferenceSettingsPanel />
    </section>
  </div>
</template>

<style scoped>
.settings-panel-preferences {
  --settings-panel-preferences-divider-gap: 16px;
}

.settings-panel-preferences > .settings-panel-preferences__panel:has(> .settings-panel-preferences__setting) {
  padding-bottom: var(--settings-panel-preferences-divider-gap);
}

.settings-panel-preferences__setting {
  padding-bottom: var(--settings-panel-preferences-divider-gap);
}

.settings-panel-preferences__card-filter-panel {
  scroll-margin-top: var(--layout-main-gap);
}

.settings-panel-preferences
  > .settings-panel-preferences__panel
  > .settings-panel-preferences__setting:last-child {
  padding-bottom: 0;
}

.settings-panel-preferences__card-filter-tags-in-history,
.settings-panel-preferences__card-layout-in-history,
.settings-panel-preferences__card-spacing-in-history {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.settings-panel-preferences__card-filter-tags-in-history,
.settings-panel-preferences__card-layout-in-history {
  padding-bottom: var(--settings-panel-preferences-divider-gap);
  margin-bottom: 7px;
  border-bottom: 1px solid color-mix(in srgb, var(--border-color) 78%, transparent);
}

.settings-panel-preferences__card-layout-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  width: 100%;
  gap: 10px 12px;
}

.settings-panel-preferences__card-layout-row {
  grid-column: 1;
  display: grid;
  grid-template-columns: max-content max-content minmax(0, 1fr);
  align-items: center;
  gap: 10px 12px;
  min-width: 0;
}

.settings-panel-preferences__card-layout-label {
  display: inline-flex;
  align-items: center;
  min-height: 24px;
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 700;
  line-height: 1.2;
  white-space: nowrap;
}

.settings-panel-preferences__card-filter-row {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  align-items: center;
  gap: 10px 12px;
  min-width: 0;
}

.settings-panel-preferences__card-layout-count-group {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  min-width: 0;
  justify-self: end;
}

.settings-panel-preferences__card-layout-count-label {
  justify-content: flex-end;
  text-align: right;
  white-space: nowrap;
}

.settings-panel-preferences__card-layout-count-input {
  width: 82px;
  min-width: 82px;
}

.settings-panel-preferences__history-save-btn--card-layout {
  grid-column: 2;
  grid-row: 1 / span 2;
  justify-self: end;
}

.settings-panel-preferences__history-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px 16px;
}

.settings-panel-preferences__history-column {
  display: flex;
  min-width: 0;
}

.settings-panel-preferences__history-controls {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: nowrap;
  width: 100%;
  min-width: 0;
}

.settings-panel-preferences__history-label {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  min-height: 24px;
  font-size: 12px;
  line-height: 1.2;
  color: var(--text-secondary);
  white-space: nowrap;
}

.settings-panel-preferences__history-input {
  width: 108px;
  min-width: 108px;
  height: auto;
  min-height: 0;
  padding: 3px 12px;
}

.settings-panel-preferences__history-input :deep(input) {
  text-align: right;
  font-size: 12px;
  height: auto;
  line-height: 1.2;
}

.settings-panel-preferences__history-input-suffix {
  display: inline-flex;
  align-items: center;
  height: 100%;
  font-size: 11px;
  color: var(--text-secondary);
  margin-left: 4px;
  flex-shrink: 0;
}

.settings-panel-preferences__history-save-btn {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 0;
  padding: 3px 12px;
  border-radius: 6px;
  border: 1px solid var(--border-color);
  background: var(--bg-card);
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition:
    border-color 0.2s ease,
    color 0.2s ease,
    background-color 0.2s ease;
}

.settings-panel-preferences__history-save-btn:hover:not(:disabled) {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}

.settings-panel-preferences__history-save-btn:disabled {
  opacity: 0.55;
  color: var(--text-tertiary);
  cursor: not-allowed;
}

.settings-panel-preferences__stack {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.settings-panel-preferences__compound-row {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  min-width: 0;
}

.settings-panel-preferences__subsection--top-gap {
  margin-top: 10px;
}

.settings-panel-preferences__compound-row--cf-swing {
  align-items: flex-start;
}

.settings-panel-preferences__form-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  min-width: 0;
}

.settings-panel-preferences__inline-group {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  flex-wrap: nowrap;
}

.settings-panel-preferences__inline-group--limit-chase-behavior {
  margin-left: 0;
}

.settings-panel-preferences__inline-group--task-card-seconds {
  margin-left: auto;
}

.settings-panel-preferences__inline-group--card-spacing-secondary {
  margin-left: auto;
}

.settings-panel-preferences__form-row--inactive {
  opacity: 0.72;
}

.settings-panel-preferences__form-label {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  min-height: 24px;
  font-size: 12px;
  line-height: 1.2;
  color: var(--text-secondary);
  white-space: nowrap;
}

.settings-panel-preferences__inline-chip-row {
  gap: 8px;
}

.settings-panel-preferences__compact-input {
  width: 108px;
  min-width: 108px;
  height: auto;
  min-height: 0;
  padding: 3px 12px;
}

.settings-panel-preferences__compact-input :deep(input) {
  text-align: right;
  font-size: 12px;
  height: auto;
  line-height: 1.2;
}

.settings-panel-preferences__compact-input-suffix {
  display: inline-flex;
  align-items: center;
  height: 100%;
  font-size: 11px;
  color: var(--text-secondary);
  margin-left: 4px;
  flex-shrink: 0;
}

.settings-panel-preferences__cf-swing-defaults {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding-top: 2px;
}

.settings-panel-preferences__subsection {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.settings-panel-preferences__subsection-header {
  width: 100%;
  padding-top: 13px;
  border-top: 1px solid color-mix(in srgb, var(--border-color) 78%, transparent);
}

.settings-panel-preferences__cf-swing-defaults .settings-panel-preferences__subsection-header {
  padding-top: 0;
  border-top: none;
}

.settings-panel-preferences__multiline-tooltip-text {
  white-space: pre-line;
}

.settings-panel-preferences__action-row {
  display: flex;
  align-items: center;
}

.settings-panel-preferences__history-save-btn--limit-chase {
  margin-left: 0;
}

.settings-panel-preferences__history-save-btn--cf-swing-auto-clear {
  margin-left: auto;
}

.settings-panel-preferences__limit-chase-grid {
  display: grid;
  grid-template-columns: max-content max-content minmax(0, 1fr) auto;
  align-items: center;
  width: 100%;
  gap: 10px 12px;
}

.settings-panel-preferences__limit-chase-market-label {
  display: inline-flex;
  align-items: center;
  min-height: 24px;
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 700;
  line-height: 1.2;
  white-space: nowrap;
}

.settings-panel-preferences__limit-chase-timeout-input {
  width: 118px;
  min-width: 118px;
}

.settings-panel-preferences__history-save-btn--limit-chase {
  grid-column: 4;
  grid-row: 1 / span 2;
  justify-self: end;
}

.settings-panel-preferences__status-error {
  margin-top: 8px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--accent-red);
}

.settings-panel-preferences__title-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.settings-panel-preferences__link-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  transition:
    color 0.18s ease,
    opacity 0.18s ease;
}

.settings-panel-preferences__link-btn:hover {
  color: var(--text-primary);
}

.settings-panel-preferences__link-btn svg {
  width: 12px;
  height: 12px;
  display: block;
}

.settings-panel-preferences__toast-list-btn[aria-expanded='true'] {
  color: var(--accent-gold);
}

.settings-panel-preferences__toast-list-btn svg {
  width: 15px;
  height: 15px;
}

@media (max-width: 680px) {
  .settings-panel-preferences__history-grid {
    grid-template-columns: 1fr;
  }

  .settings-panel-preferences__history-controls {
    align-items: stretch;
    flex-wrap: wrap;
  }

  .settings-panel-preferences__form-row {
    align-items: stretch;
  }

  .settings-panel-preferences__compound-row {
    align-items: stretch;
  }

  .settings-panel-preferences__limit-chase-grid {
    display: grid;
    grid-template-columns: 1fr;
    gap: 16px;
    width: auto;
  }

  .settings-panel-preferences__card-layout-grid {
    grid-template-columns: 1fr;
  }

  .settings-panel-preferences__card-layout-row {
    grid-template-columns: 1fr;
    gap: 8px;
  }

  .settings-panel-preferences__card-layout-count-group {
    justify-content: flex-start;
    justify-self: stretch;
    flex-wrap: wrap;
  }

  .settings-panel-preferences__inline-group {
    flex-wrap: wrap;
  }

  .settings-panel-preferences__inline-group--limit-chase-behavior,
  .settings-panel-preferences__inline-group--task-card-seconds,
  .settings-panel-preferences__inline-group--card-spacing-secondary,
  .settings-panel-preferences__history-save-btn--card-layout,
  .settings-panel-preferences__history-save-btn--cf-swing-auto-clear,
  .settings-panel-preferences__history-save-btn--limit-chase {
    margin-left: 0;
    grid-column: auto;
    grid-row: auto;
    justify-self: stretch;
  }

  .settings-panel-preferences__history-input {
    flex: 1 1 96px;
  }

  .settings-panel-preferences__compact-input {
    flex: 1 1 96px;
  }

  .settings-panel-preferences__limit-chase-timeout-input {
    width: auto;
    min-width: 0;
  }

  .settings-panel-preferences__card-layout-count-input {
    width: auto;
    min-width: 0;
  }
}
</style>
