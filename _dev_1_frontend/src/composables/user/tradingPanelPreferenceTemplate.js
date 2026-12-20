import { tradingPanelPreferences } from './tradingPanelPreferences'
import { bindPreference as bind, createPreferenceSnapshot } from './settingsPreferenceSnapshot'
import {
  normalizeTradingCardFilterExclusionRules,
  useTradingCardFilterExclusionRulePreference,
} from './useTradingCardFilterExclusionRulePreference'
import {
  normalizeTradingCardFilterHoverHighlight,
  useTradingCardFilterHoverPreference,
} from './useTradingCardFilterHoverPreference'
import {
  normalizeTradingCardFilterTagTypes,
  useTradingCardFilterTagTypePreferences,
} from './useTradingCardFilterTagTypePreferences'
import {
  normalizePlanAutoStartOnCreatePlanKeys,
  usePlanAutoStartOnCreatePreferences,
} from './usePlanAutoStartOnCreatePreferences'
import { AUTO_BUILD_RELAY_TREE_CARDS_DEFAULT, usePlanTreeCardPreferences } from './usePlanTreeCardPreferences'
import { normalizePredictionMarketEnabled, usePredictionMarketPreferences } from './usePredictionMarketPreferences'
import {
  CF_SWING_PLAN_CREATION_DEFAULTS,
  normalizeCfSwingPlanSelection,
  useCfSwingPlanPreferences,
} from './useCfSwingPlanPreferences'
import { normalizePlanSubTaskDefaultConfigPage, usePlanSubTaskPagePreferences } from './usePlanSubTaskPagePreferences'
import {
  normalizeTradingPanelTabNames,
  normalizeTradingPanelTabVisibility,
  replaceTradingPanelTabCustomSettings,
  useTradingPanelTabCustomNames,
} from './useTradingPanelTabCustomNames'
import { normalizeSecondsInput, useTaskCardAutoCollapseSettings } from './useTaskCardAutoCollapseSettings'
import { normalizeCardGapInput, useTradingCardSpacingPreferences } from './useTradingCardSpacingPreferences'
import { normalizeMaxSlotsInput, useCfSwingMaxUnfinishedSlotsPreference } from './useCfSwingMaxUnfinishedSlotsPreference'
import { normalizePaginationSizeInput, useAccountRecordPaginationPreferences } from './useAccountRecordPaginationPreferences'
import { normalizeCommittedPercentInput, useTradingPanelTabOverflowPreferences } from './useTradingPanelTabOverflowPreferences'
import { normalizeConfigValueSavePreference, useConfigValueSavePreference } from './useConfigValueSavePreference'
import { normalizeInstantButtonStatePreference, useInstantButtonStatePreference } from './useInstantButtonStatePreference'
import { normalizeCloseTranscriptionPlanPreference, useCloseTranscriptionPlanPreference } from './useCloseTranscriptionPlanPreference'
import { TASK_INSTANT_BUTTON_ENABLED_DEFAULT, useTaskInstantButtonPreference } from './useTaskInstantButtonPreference'
import {
  getDefaultPlanFeedModeMap,
  getDefaultTaskFeedModeMap,
  normalizeDefaultPlanFeedModeMap,
  normalizeDefaultTaskFeedModeMap,
  setDefaultPlanFeedModeMap,
  setDefaultTaskFeedModeMap,
} from '@/utils/feedMode'

const bindInput = (model, normalize, set, commit) => bind(model, normalize, (value) => {
  set(value)
  commit()
})

const boolean = (defaultValue) => (value) => typeof value === 'boolean' ? value : defaultValue

export function useTradingPanelPreferenceTemplate() {
  const { cardFilterExclusionRulePreference } = useTradingCardFilterExclusionRulePreference()
  const { cardFilterHoverHighlightPreference } = useTradingCardFilterHoverPreference()
  const tagTypes = useTradingCardFilterTagTypePreferences()
  const autoStart = usePlanAutoStartOnCreatePreferences()
  const relayTree = usePlanTreeCardPreferences()
  const predictionMarket = usePredictionMarketPreferences()
  const cfSwing = useCfSwingPlanPreferences()
  const subTaskPage = usePlanSubTaskPagePreferences()
  const tabs = useTradingPanelTabCustomNames()
  const collapse = useTaskCardAutoCollapseSettings()
  const spacing = useTradingCardSpacingPreferences()
  const unfinishedSlots = useCfSwingMaxUnfinishedSlotsPreference()
  const pagination = useAccountRecordPaginationPreferences()
  const tabOverflow = useTradingPanelTabOverflowPreferences()
  const configSave = useConfigValueSavePreference()
  const instantState = useInstantButtonStatePreference()
  const instantButton = useTaskInstantButtonPreference()
  const transcription = useCloseTranscriptionPlanPreference()

  const entries = {
    ...tradingPanelPreferences,
    configValueSavePreference: bind(
      configSave.configValueSavePreference, normalizeConfigValueSavePreference, configSave.setConfigValueSavePreference,
    ),
    instantButtonStatePreference: bind(
      instantState.instantButtonStatePreference, normalizeInstantButtonStatePreference, instantState.setInstantButtonStatePreference,
    ),
    taskInstantButtonEnabled: bind(
      instantButton.taskInstantButtonEnabled, boolean(TASK_INSTANT_BUTTON_ENABLED_DEFAULT), instantButton.setTaskInstantButtonEnabled,
    ),
    closeTranscriptionPlanPreference: bind(
      transcription.closeTranscriptionPlanPreference, normalizeCloseTranscriptionPlanPreference, transcription.setCloseTranscriptionPlanPreference,
    ),
    cardFilterExclusionRule: bind(cardFilterExclusionRulePreference, normalizeTradingCardFilterExclusionRules),
    cardFilterHoverHighlight: bind(cardFilterHoverHighlightPreference, normalizeTradingCardFilterHoverHighlight),
    cardFilterTagTypes: bind(tagTypes.cardFilterTagTypes, normalizeTradingCardFilterTagTypes, tagTypes.replaceTradingCardFilterTagTypes),
    autoStartPlanOnCreatePlanKeys: bind(
      autoStart.planAutoStartOnCreatePlanKeys, normalizePlanAutoStartOnCreatePlanKeys, autoStart.setPlanAutoStartOnCreatePlanKeys,
    ),
    autoBuildRelayTreeCardsEnabled: bind(
      relayTree.autoBuildRelayTreeCardsEnabled, boolean(AUTO_BUILD_RELAY_TREE_CARDS_DEFAULT), relayTree.setAutoBuildRelayTreeCardsEnabled,
    ),
    predictionMarketEnabled: bind(
      predictionMarket.predictionMarketEnabled, normalizePredictionMarketEnabled, predictionMarket.setPredictionMarketEnabled,
    ),
    planSubTaskDefaultConfigPage: bind(
      subTaskPage.planSubTaskDefaultConfigPage, normalizePlanSubTaskDefaultConfigPage, subTaskPage.setPlanSubTaskDefaultConfigPage,
    ),
    cfSwingDefaultShowClosedSlotsPlans: bind(
      cfSwing.cfSwingDefaultShowClosedSlotsPlans,
      (value) => normalizeCfSwingPlanSelection(value, CF_SWING_PLAN_CREATION_DEFAULTS.showClosedSlotsPlans),
      cfSwing.setCfSwingDefaultShowClosedSlotsPlans,
    ),
    cfSwingDefaultAutoCloseOrdersPlans: bind(
      cfSwing.cfSwingDefaultAutoCloseOrdersPlans,
      (value) => normalizeCfSwingPlanSelection(value, CF_SWING_PLAN_CREATION_DEFAULTS.autoCloseOrdersPlans),
      cfSwing.setCfSwingDefaultAutoCloseOrdersPlans,
    ),
    tabCustomNames: bind(
      tabs.tradingPanelTabCustomNames,
      normalizeTradingPanelTabNames,
      (namesMap) => replaceTradingPanelTabCustomSettings({ namesMap, visibilityMap: tabs.tradingPanelTabVisibility.value }),
    ),
    tabVisibility: bind(
      tabs.tradingPanelTabVisibility,
      normalizeTradingPanelTabVisibility,
      (visibilityMap) => replaceTradingPanelTabCustomSettings({ namesMap: tabs.tradingPanelTabCustomNames.value, visibilityMap }),
    ),
    taskCardAutoCollapseOnCreateEnabled: bind(
      collapse.taskCardAutoCollapseOnCreateEnabled, boolean(true), collapse.setTaskCardAutoCollapseOnCreateEnabled,
    ),
    taskCardAutoCollapseOnFinishEnabled: bind(
      collapse.taskCardAutoCollapseOnFinishEnabled, boolean(true), collapse.setTaskCardAutoCollapseOnFinishEnabled,
    ),
    taskCardAutoCollapseAfterCreateSecondsInput: bindInput(
      collapse.taskCardAutoCollapseAfterCreateSecondsInput, normalizeSecondsInput,
      collapse.setTaskCardAutoCollapseAfterCreateSecondsInput, collapse.commitTaskCardAutoCollapseAfterCreateSecondsInput,
    ),
    taskCardAutoCollapseAfterFinishSecondsInput: bindInput(
      collapse.taskCardAutoCollapseAfterFinishSecondsInput, normalizeSecondsInput,
      collapse.setTaskCardAutoCollapseAfterFinishSecondsInput, collapse.commitTaskCardAutoCollapseAfterFinishSecondsInput,
    ),
    taskCardVisualGapInput: bindInput(
      spacing.taskCardVisualGapInput, normalizeCardGapInput, spacing.setTaskCardVisualGapInput, spacing.commitTaskCardVisualGapInput,
    ),
    planCardVisualGapInput: bindInput(
      spacing.planCardVisualGapInput, normalizeCardGapInput, spacing.setPlanCardVisualGapInput, spacing.commitPlanCardVisualGapInput,
    ),
    cfSwing01MaxUnfinishedSlotsInput: bindInput(
      unfinishedSlots.cfSwing01MaxUnfinishedSlotsInput, normalizeMaxSlotsInput,
      unfinishedSlots.setCfSwing01MaxUnfinishedSlotsInput, unfinishedSlots.commitCfSwing01MaxUnfinishedSlotsInput,
    ),
    cfSwing02MaxUnfinishedSlotsInput: bindInput(
      unfinishedSlots.cfSwing02MaxUnfinishedSlotsInput, normalizeMaxSlotsInput,
      unfinishedSlots.setCfSwing02MaxUnfinishedSlotsInput, unfinishedSlots.commitCfSwing02MaxUnfinishedSlotsInput,
    ),
    profitLossRecordsPageSizeInput: bindInput(
      pagination.profitLossRecordsPageSizeInput, normalizePaginationSizeInput,
      pagination.setProfitLossRecordsPageSizeInput, pagination.commitProfitLossRecordsPageSizeInput,
    ),
    historyProcessesPageSizeInput: bindInput(
      pagination.historyProcessesPageSizeInput, normalizePaginationSizeInput,
      pagination.setHistoryProcessesPageSizeInput, pagination.commitHistoryProcessesPageSizeInput,
    ),
    bayesTotalSamplesPageSizeInput: bindInput(
      pagination.bayesTotalSamplesPageSizeInput, normalizePaginationSizeInput,
      pagination.setBayesTotalSamplesPageSizeInput, pagination.commitBayesTotalSamplesPageSizeInput,
    ),
    notificationCenterPageSizeInput: bindInput(
      pagination.notificationCenterPageSizeInput, normalizePaginationSizeInput,
      pagination.setNotificationCenterPageSizeInput, pagination.commitNotificationCenterPageSizeInput,
    ),
    strategyTabVisibleWidthPercentInput: bindInput(
      tabOverflow.strategyTabVisibleWidthPercentInput, normalizeCommittedPercentInput,
      tabOverflow.setStrategyTabVisibleWidthPercentInput, tabOverflow.commitStrategyTabVisibleWidthPercentInput,
    ),
    planTabVisibleWidthPercentInput: bindInput(
      tabOverflow.planTabVisibleWidthPercentInput, normalizeCommittedPercentInput,
      tabOverflow.setPlanTabVisibleWidthPercentInput, tabOverflow.commitPlanTabVisibleWidthPercentInput,
    ),
    taskFeedModes: { normalize: normalizeDefaultTaskFeedModeMap, read: getDefaultTaskFeedModeMap, apply: setDefaultTaskFeedModeMap },
    planFeedModes: { normalize: normalizeDefaultPlanFeedModeMap, read: getDefaultPlanFeedModeMap, apply: setDefaultPlanFeedModeMap },
  }

  return { ...createPreferenceSnapshot(entries), resetPlanLastConfirmedSubTaskPageMap: subTaskPage.resetPlanLastConfirmedSubTaskPageMap }
}
