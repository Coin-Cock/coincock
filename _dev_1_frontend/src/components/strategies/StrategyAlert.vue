<!-- src/components/strategies/StrategyAlert.vue -->
<script setup>
import { ref, watch } from 'vue'
import AlertWebhook from '@/components/strategies/alert/objects/webhook/AlertWebhook.vue'
import { pendingPositionQuantityScopeJump } from '@/components/strategies/alert/objects/positionQuantity/usePositionQuantityScopeJump'
import AlertRelativeStrength from '@/components/strategies/alert/objects/relativeStrength/AlertRelativeStrength.vue'
import AlertProcessState from '@/components/strategies/alert/objects/processState/AlertProcessState.vue'
import AlertPositionQuantity from '@/components/strategies/alert/objects/positionQuantity/AlertPositionQuantity.vue'
import AlertVolumeUnit from '@/components/strategies/alert/objects/volume/AlertVolumeUnit.vue'
import AlertPriceType from '@/components/strategies/alert/shared/AlertPriceType.vue'
import AlertSocialMediaPlatform from '@/components/strategies/alert/objects/socialMedia/AlertSocialMediaPlatform.vue'
import AlertPredictionMarketOutcome from '@/components/strategies/alert/objects/predictionMarket/AlertPredictionMarketOutcome.vue'
import AlertMarketSelector from '@/components/strategies/alert/shared/AlertMarketSelector.vue'
import AlertTimerDelay from '@/components/strategies/alert/objects/timer/AlertTimerDelay.vue'
import AlertScheduledHint from '@/components/strategies/alert/objects/scheduledTime/AlertScheduledHint.vue'
import AlertSocialMediaSettings from '@/components/strategies/alert/objects/socialMedia/AlertSocialMediaSettings.vue'
import AlertPredictionMarketTarget from '@/components/strategies/alert/objects/predictionMarket/AlertPredictionMarketTarget.vue'
import AlertSymbolTarget from '@/components/strategies/alert/shared/AlertSymbolTarget.vue'
import AlertIndicatorTarget from '@/components/strategies/alert/shared/AlertIndicatorTarget.vue'
import AlertTimerTarget from '@/components/strategies/alert/objects/timer/AlertTimerTarget.vue'
import AlertScheduledTarget from '@/components/strategies/alert/objects/scheduledTime/AlertScheduledTarget.vue'
import AlertCompositeSources from '@/components/strategies/alert/objects/composite/AlertCompositeSources.vue'
import AlertCompositeFormula from '@/components/strategies/alert/objects/composite/AlertCompositeFormula.vue'
import AlertVolatilityFormulaTarget from '@/components/strategies/alert/objects/volatilityFormula/AlertVolatilityFormulaTarget.vue'
import AlertAverageWindow from '@/components/strategies/alert/objects/average/AlertAverageWindow.vue'
import AlertPredictionMarketPreview from '@/components/strategies/alert/objects/predictionMarket/AlertPredictionMarketPreview.vue'
import AlertVolatilityWindow from '@/components/strategies/alert/objects/volatility/AlertVolatilityWindow.vue'
import AlertValuePreview from '@/components/strategies/alert/shared/AlertValuePreview.vue'
import AlertScheduledPreview from '@/components/strategies/alert/objects/scheduledTime/AlertScheduledPreview.vue'
import AlertTimerPreview from '@/components/strategies/alert/objects/timer/AlertTimerPreview.vue'
import AlertTriggerSettings from '@/components/strategies/alert/shared/AlertTriggerSettings.vue'
import AlertNotificationSettings from '@/components/strategies/alert/shared/AlertNotificationSettings.vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import {
  ALERT_MARKET_TYPE_HIDDEN_MODES,
  ALERT_VOLATILITY_MODES,
} from '@/components/strategies/alert/alertOptions'
import AlertHelpTooltip from '@/components/strategies/alert/AlertHelpTooltip.vue'
import { useAlertForm } from '@/components/strategies/alert/useAlertForm'
import { provideAlertDurationUnits } from '@/components/strategies/alert/shared/alertDurationUnits'
const props = defineProps({
  selectedAccount: String,
  isSubmitting: Boolean,
  presetData: Object,
  symbolHistory: Array,
  mode: { type: String, default: 'STANDALONE' },
  presetParams: { type: Object, default: () => ({}) },
  lockedFields: { type: Array, default: () => [] },
  planType: { type: String, default: '' },
})
const emit = defineEmits(['submitTask'])
const decorateAlertDuration = provideAlertDurationUnits(props)
const emitAlertTask = (event, payload) => emit(event, decorateAlertDuration(alertForm.alertDecorateTriggerCount(payload)))
const alertForm = useAlertForm(props, emitAlertTask)
const webhookFormRef = ref(null)
defineExpose({ onSubmitSuccess: () => webhookFormRef.value?.onSubmitSuccess() })
watch(pendingPositionQuantityScopeJump, (pending) => {
  if (pending && props.mode === 'STANDALONE') alertForm.alertMode.value = 'POSITION_QUANTITY'
}, { immediate: true })
const {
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
} = alertForm
</script>

<template>
  <div class="strategy-wrapper">
    <AlertHelpTooltip />

    <div class="strategy-alert-panel">
      <AlertWebhook v-if="alertMode === 'WEBHOOK'" ref="webhookFormRef" :form="alertForm"
        :preset-data="presetData" :preset-params="presetParams" :mode="mode" :is-submitting="isSubmitting"
        @submit-task="emitAlertTask('submitTask', $event)" />
      <AlertProcessState
        v-else-if="alertMode === 'PROCESS_STATE'"
        :form="alertForm" :preset-data="presetData" :preset-params="presetParams"
        :mode="mode" :is-submitting="isSubmitting"
        @submit-task="emitAlertTask('submitTask', $event)"
      />
      <AlertPositionQuantity v-else-if="alertMode === 'POSITION_QUANTITY'" :form="alertForm"
        :preset-data="presetData" :preset-params="presetParams" :mode="mode" :is-submitting="isSubmitting"
        :selected-account="selectedAccount" :symbol-history="symbolHistory"
        @submit-task="emitAlertTask('submitTask', $event)" />
      <template v-else>
      <div class="form-row order-entry-aligned-row compact-row">
        <div class="form-item-group">
          <div class="split-settings order-entry-aligned-fields monitoring-object-row">
            <div
              class="sub-setting order-entry-field"
              :class="
                ['VOLUME', 'VOLUME_VOLATILITY_SINGLE'].includes(alertMode)
                  ? 'flex-1'
                  : alertIsPriceTypeRelevant
                    ? 'flex-3'
                    : 'monitoring-object-full'
              "
            >
              <label>{{ $t('strategy.strategy_alert.text.monitoring_object') }}</label>
              <div class="custom-select-wrapper" :class="lockClass('alertMode')">
                <CustomSelect
                  :modelValue="alertMode"
                  @update:modelValue="(val) => (alertMode = val)"
                  :options="alertModeOptions"
                  storage-key="alert_mode_default"
                />
              </div>
            </div>
            <AlertVolumeUnit
              v-if="['VOLUME', 'VOLUME_VOLATILITY_SINGLE'].includes(alertMode)"
              :alertVolumeUnitLocked="alertVolumeUnitLocked"
              :alertVolumeUnitSelectorOptions="alertVolumeUnitSelectorOptions"
              :isLocked="isLocked"
              :lockClass="lockClass"
              v-model:volumeUnit="volumeUnit"
            />
            <AlertPriceType
              v-else-if="alertIsPriceTypeRelevant"
              :alertCanTogglePriceType="alertCanTogglePriceType"
              :alertCyclePriceType="alertCyclePriceType"
              :alertPriceTypeLabel="alertPriceTypeLabel"
            />
          </div>
        </div>
        <AlertSocialMediaPlatform
          v-if="alertIsSocialMediaMode"
          :ALERT_SOCIAL_MEDIA_PLATFORM_DEFAULT_STORAGE_KEY="
            ALERT_SOCIAL_MEDIA_PLATFORM_DEFAULT_STORAGE_KEY
          "
          :isLocked="isLocked"
          :lockClass="lockClass"
          :socialMediaPlatformOptions="socialMediaPlatformOptions"
          v-model:socialMediaPlatform="socialMediaPlatform"
        />
        <AlertPredictionMarketOutcome
          v-else-if="alertIsPredictionMarketMode && !alertIsAverageMode"
          :alertPmOutcomeLabels="alertPmOutcomeLabels"
          v-model:pmOutcomeSide="pmOutcomeSide"
        />
        <AlertMarketSelector
          v-else-if="alertShowMarketTypeControl"
          :alertIsAverageMode="alertIsAverageMode"
          :alertMarketTypeLockedToFutures="alertMarketTypeLockedToFutures"
          :isLocked="isLocked"
          :lockClass="lockClass"
          :predictionMarketEnabled="predictionMarketEnabled"
          v-model:marketType="marketType"
        />
        <AlertTimerDelay
          v-else-if="alertMode === 'TIMER'"
          :alertAddTimerDelayHour24="alertAddTimerDelayHour24"
          :alertTimerDelayStartTimeHint="alertTimerDelayStartTimeHint"
          :isLocked="isLocked"
          :lockClass="lockClass"
          v-model:timerDelayHour="timerDelayHour"
          v-model:timerDelayMinute="timerDelayMinute"
        />
        <AlertScheduledHint v-else-if="alertMode === 'SCHEDULED_TIME'" />
        <div
          v-else-if="ALERT_MARKET_TYPE_HIDDEN_MODES.has(alertMode)"
          class="form-item-group monitoring-object-spacer"
          aria-hidden="true"
        ></div>
      </div>

      <AlertRelativeStrength
        v-if="alertMode === 'RELATIVE_STRENGTH'"
        :form="alertForm"
        :preset-data="presetData"
        :preset-params="presetParams"
        :mode="mode"
        :symbol-history="symbolHistory"
        :is-submitting="isSubmitting"
        @submit-task="emitAlertTask('submitTask', $event)"
      />
      <template v-else>
      <AlertSocialMediaSettings
        v-if="alertIsSocialMediaMode"
        :alertDelayLabelKey="alertDelayLabelKey"
        :alertDelayTooltipKey="alertDelayTooltipKey"
        :alertDelayUnitKey="alertDelayUnitKey"
        :alertEffectiveIsOnce="alertEffectiveIsOnce"
        :alertMode="alertMode"
        :alertNormalizeDelayInput="alertNormalizeDelayInput"
        :alertSelectedAudioDefaultStorageKey="alertSelectedAudioDefaultStorageKey"
        :alertSelectedSocialMediaPlatform="alertSelectedSocialMediaPlatform"
        :alertTriggerCooldownLocked="alertTriggerCooldownLocked"
        :alertTriggerCountLockClass="alertTriggerCountLockClass"
        :alertTriggerCountLockedToSingle="alertTriggerCountLockedToSingle"
        :alertUsesDelaySetting="alertUsesDelaySetting"
        :audioOptions="audioOptions"
        :isAlertTriggerCountSpecialLocked="isAlertTriggerCountSpecialLocked"
        :isLocked="isLocked"
        :loadCurrentSocialMediaMonitorTasksForAlert="loadCurrentSocialMediaMonitorTasksForAlert"
        :lockClass="lockClass"
        :socialMediaMonitorTaskOptions="socialMediaMonitorTaskOptions"
        v-model:socialMediaMonitorTaskId="socialMediaMonitorTaskId"
        v-model:selectedAudio="selectedAudio"
        v-model:alertDelayInput="alertDelayInput"
        v-model:triggerFreq="triggerFreq"
        v-model:isOnce="isOnce"
      />

      <div v-if="!alertIsSocialMediaMode" class="form-row order-entry-aligned-row compact-row">
        <div class="form-item-group">
          <AlertPredictionMarketTarget
            v-if="alertIsPredictionMarketMode"
            :key="alertPmIdentifierPickerResetKey"
            :alertPmIdentifierHeadingText="alertPmIdentifierHeadingText"
            :alertPmIdentifierPlaceholder="alertPmIdentifierPlaceholder"
            :handleAlertPmIdentifierCleared="handleAlertPmIdentifierCleared"
            :handleAlertPmIdentifierParseError="handleAlertPmIdentifierParseError"
            :handleAlertPmIdentifierParsed="handleAlertPmIdentifierParsed"
            :handleAlertPmIdentifierSelected="handleAlertPmIdentifierSelected"
            :isLocked="isLocked"
            :selectedAccount="props.selectedAccount"
            v-model:pmEventIdentifier="pmEventIdentifier"
          />
          <AlertSymbolTarget
            v-if="
              !alertIsPredictionMarketMode &&
              ['SINGLE', 'AVERAGE', 'FUNDING', 'VOLATILITY_SINGLE'].includes(alertMode)
            "
            :alertEffectiveMarketType="alertEffectiveMarketType"
            :alertHandleToggleQuote="alertHandleToggleQuote"
            :alertMode="alertMode"
            :handleTabComplete="handleTabComplete"
            :isLocked="isLocked"
            :lockClass="lockClass"
            :selectedAccount="props.selectedAccount"
            :selectedAccountIsDemo="selectedAccountIsDemo"
            :selectedExchangeId="selectedExchangeId"
            :singleTradePairSelection="singleTradePairSelection"
            :suggestedSingle="suggestedSingle"
            v-model:symbol="symbol"
            v-model:quoteCurrency="quoteCurrency"
          />

          <AlertIndicatorTarget
            v-else-if="['RSI', 'VOLUME', 'VOLUME_VOLATILITY_SINGLE'].includes(alertMode)"
            :alertEffectiveMarketType="alertEffectiveMarketType"
            :alertHandleToggleQuote="alertHandleToggleQuote"
            :alertIndicatorTimeframeLabel="alertIndicatorTimeframeLabel"
            :alertIndicatorTimeframeLockKey="alertIndicatorTimeframeLockKey"
            :alertIndicatorTimeframeOptions="alertIndicatorTimeframeOptions"
            :alertIndicatorTimeframeStorageKey="alertIndicatorTimeframeStorageKey"
            :handleTabComplete="handleTabComplete"
            :isLocked="isLocked"
            :lockClass="lockClass"
            :selectedAccount="props.selectedAccount"
            :selectedAccountIsDemo="selectedAccountIsDemo"
            :selectedExchangeId="selectedExchangeId"
            :singleTradePairSelection="singleTradePairSelection"
            :suggestedSingle="suggestedSingle"
            v-model:alertIndicatorTimeframeValue="alertIndicatorTimeframeValue"
            v-model:symbol="symbol"
            v-model:quoteCurrency="quoteCurrency"
          />

          <!-- 倒计时 UI -->
          <AlertTimerTarget
            v-else-if="alertMode === 'TIMER'"
            :alertHandleTimerIntervalPartInput="alertHandleTimerIntervalPartInput"
            :isLocked="isLocked"
            :lockClass="lockClass"
            :timerHours="timerHours"
            :timerIntervalPartOrder="timerIntervalPartOrder"
            :timerMinutes="timerMinutes"
            :timerSeconds="timerSeconds"
          />

          <!--  具体时间 UI -->
          <AlertScheduledTarget
            v-else-if="alertMode === 'SCHEDULED_TIME'"
            :alertFillScheduledByTab="alertFillScheduledByTab"
            :alertFocusInputAtEnd="alertFocusInputAtEnd"
            :alertHandleScheduledPartInput="alertHandleScheduledPartInput"
            :isLocked="isLocked"
            :lockClass="lockClass"
            :scheduledDay="scheduledDay"
            :scheduledHour="scheduledHour"
            :scheduledMinute="scheduledMinute"
            :scheduledMonth="scheduledMonth"
            :scheduledNowPlaceholders="scheduledNowPlaceholders"
            :scheduledYear="scheduledYear"
          />

          <AlertCompositeSources
            v-else-if="alertIsCompositeMode"
            :alertFetchCompositeAlerts="alertFetchCompositeAlerts"
            :alertHandleCompositeAddAlert="alertHandleCompositeAddAlert"
            :alertIsCompositeArithmeticMode="alertIsCompositeArithmeticMode"
            :compositeAvailableAlerts="compositeAvailableAlerts"
            :isLocked="isLocked"
            :lockClass="lockClass"
            v-model:compositeSelectedAlertId="compositeSelectedAlertId"
          />

          <AlertVolatilityFormulaTarget
            v-else-if="alertMode === 'VOLATILITY_FORMULA'"
            :alertBuildFormulaExampleSegments="alertBuildFormulaExampleSegments"
            :alertConfirmVolatilityFormula="alertConfirmVolatilityFormula"
            :alertHandleVolatilityFormulaInput="alertHandleVolatilityFormulaInput"
            :alertHandleVolatilityFormulaKeydown="alertHandleVolatilityFormulaKeydown"
            :alertHandleVolatilityFormulaTab="alertHandleVolatilityFormulaTab"
            :alertInsertVolatilityFormulaSymbolBlock="alertInsertVolatilityFormulaSymbolBlock"
            :alertUpdateVolatilityFormulaCursor="alertUpdateVolatilityFormulaCursor"
            :alertVolatilityFormulaPlaceholder="alertVolatilityFormulaPlaceholder"
            :alertVolatilityFormulaTooltipExamples="alertVolatilityFormulaTooltipExamples"
            :alertVolatilityFormulaUnitText="alertVolatilityFormulaUnitText"
            :isLocked="isLocked"
            :lockClass="lockClass"
            :volatilityFormulaConfirmed="volatilityFormulaConfirmed"
            :volatilityFormulaGhostInput="volatilityFormulaGhostInput"
            v-model:volatilityFormulaInput="volatilityFormulaInput"
            v-model:volatilityFormulaInputRef="volatilityFormulaInputRef"
          />
        </div>
        <div class="form-item-group">
          <AlertAverageWindow
            v-if="alertIsAverageMode"
            :alertAveragePartInput="alertAveragePartInput"
            :alertFocusInputAtEnd="alertFocusInputAtEnd"
            :averageWindowPartOrder="averageWindowPartOrder"
            :averageWindowParts="averageWindowParts"
            :isLocked="isLocked"
            :lockClass="lockClass"
          />
          <AlertPredictionMarketPreview
            v-else-if="alertIsPredictionMarketPriceMode"
            :alertManualRefresh="alertManualRefresh"
            :pmPreviewValue="pmPreviewValue"
            :pmPreviewValueSuffix="pmPreviewValueSuffix"
          />
          <AlertCompositeFormula
            v-else-if="alertIsCompositeMode"
            :alertBuildFormulaExampleSegments="alertBuildFormulaExampleSegments"
            :alertCompositeFormulaPlaceholder="alertCompositeFormulaPlaceholder"
            :alertCompositeFormulaTooltipExamples="alertCompositeFormulaTooltipExamples"
            :alertCompositeFormulaTooltipIntro="alertCompositeFormulaTooltipIntro"
            :alertCompositeFormulaTooltipTitle="alertCompositeFormulaTooltipTitle"
            :alertCompositeSupportTextDisplay="alertCompositeSupportTextDisplay"
            :alertConfirmCompositeFormula="alertConfirmCompositeFormula"
            :alertHandleCompositeEditorKeydown="alertHandleCompositeEditorKeydown"
            :alertHandleCompositeInput="alertHandleCompositeInput"
            :alertHandleCompositeTab="alertHandleCompositeTab"
            :alertInsertCompositeBracket="alertInsertCompositeBracket"
            :alertIsCompositeLogicMode="alertIsCompositeLogicMode"
            :alertSetCompositeHoveredAlert="alertSetCompositeHoveredAlert"
            :alertUpdateCompositeInputCursor="alertUpdateCompositeInputCursor"
            :compositeFormulaConfirmed="compositeFormulaConfirmed"
            :compositeFormulaGhostInput="compositeFormulaGhostInput"
            :isLocked="isLocked"
            :lockClass="lockClass"
            v-model:compositeFormulaInput="compositeFormulaInput"
            v-model:compositeFormulaInputRef="compositeFormulaInputRef"
          />
          <!-- 剧变模式：显示 波动方向 + 时间窗口 -->
          <AlertVolatilityWindow
            v-else-if="ALERT_VOLATILITY_MODES.has(alertMode)"
            :alertVolatilityWindowUnitMeta="alertVolatilityWindowUnitMeta"
            :isLocked="isLocked"
            :lockClass="lockClass"
            :volDirectionOptions="volDirectionOptions"
            v-model:volatilityDirection="volatilityDirection"
            v-model:volatilityMin="volatilityMin"
            v-model:volatilitySec="volatilitySec"
          />

          <!--  具体时间模式：显示触发时间预览 -->
          <AlertScheduledPreview
            v-else-if="alertMode === 'SCHEDULED_TIME'"
            :isScheduledTimeExpired="isScheduledTimeExpired"
            :scheduledTimePreview="scheduledTimePreview"
            :scheduledTimeZoneLabel="scheduledTimeZoneLabel"
          />

          <!-- 倒计时模式：显示首次触发时间预览 -->
          <AlertTimerPreview
            v-else-if="alertMode === 'TIMER'"
            :alertTimerFirstTriggerPreview="alertTimerFirstTriggerPreview"
          />

          <!-- 默认模式：显示 预览 -->
          <AlertValuePreview
            v-else
            :alertManualRefresh="alertManualRefresh"
            :alertPreviewValue="alertPreviewValue"
            :previewLabel="previewLabel"
          />
        </div>
      </div>

      <AlertTriggerSettings
        v-if="!alertIsSocialMediaMode"
        :alertCycleVolumeQuoteCompactThresholdUnit="alertCycleVolumeQuoteCompactThresholdUnit"
        :alertDelayLabelKey="alertDelayLabelKey"
        :alertDelayMode="alertDelayMode"
        :alertDelayTooltipKey="alertDelayTooltipKey"
        :alertDelayUnitKey="alertDelayUnitKey"
        :alertEffectiveIsOnce="alertEffectiveIsOnce"
        :alertHandleTriggerBlur="alertHandleTriggerBlur"
        :alertHandleTriggerInput="alertHandleTriggerInput"
        :alertHideDelayControl="alertHideDelayControl"
        :alertIsAverageMode="alertIsAverageMode"
        :alertIsPredictionMarketPriceMode="alertIsPredictionMarketPriceMode"
        :alertMode="alertMode"
        :alertNormalizeDelayInput="alertNormalizeDelayInput"
        :alertSelectedAudioDefaultStorageKey="alertSelectedAudioDefaultStorageKey"
        :alertShowVolumeQuoteThresholdCompact="alertShowVolumeQuoteThresholdCompact"
        :alertToggleCondition="alertToggleCondition"
        :alertTriggerCooldownLocked="alertTriggerCooldownLocked"
        :alertTriggerCountLockClass="alertTriggerCountLockClass"
        :alertTriggerCountLockedToSingle="alertTriggerCountLockedToSingle"
        :alertUsesDelaySetting="alertUsesDelaySetting"
        :alertVolumeDelayUnitMeta="alertVolumeDelayUnitMeta"
        :audioOptions="audioOptions"
        :averageSampleUnitMeta="averageSampleUnitMeta"
        :conditionLabel="conditionLabel"
        :cycleAverageSampleUnit="cycleAverageSampleUnit"
        :isAlertTriggerCountSpecialLocked="isAlertTriggerCountSpecialLocked"
        :isLocked="isLocked"
        :lockClass="lockClass"
        :mode="mode"
        :volumeQuoteCompactUnit="volumeQuoteCompactUnit"
        v-model:triggerValue="triggerValue"
        v-model:priceVolatilityUnit="priceVolatilityUnit"
        v-model:selectedAudio="selectedAudio"
        v-model:alertDelayInput="alertDelayInput"
        v-model:triggerFreq="triggerFreq"
        v-model:isOnce="isOnce"
      />

      <AlertNotificationSettings
        :alertExpiryDefaultStorageKey="alertExpiryDefaultStorageKey"
        :alertHandleSubmit="alertHandleSubmit"
        :alertIsAverageMode="alertIsAverageMode"
        :alertMode="alertMode"
        :alertSubmitBlockedReason="alertSubmitBlockedReason"
        :alertSubmitButtonText="alertSubmitButtonText"
        :alertTimerInitialTriggerButtonText="alertTimerInitialTriggerButtonText"
        :alertTimerInitialTriggerTooltip="alertTimerInitialTriggerTooltip"
        :alertToggleAudio="alertToggleAudio"
        :alertToggleNotify="alertToggleNotify"
        :alertToggleTimerInitialTrigger="alertToggleTimerInitialTrigger"
        :averageEvaluationOptions="averageEvaluationOptions"
        :enableAudio="enableAudio"
        :enableNotify="enableNotify"
        :expiryOptions="expiryOptions"
        :isLocked="isLocked"
        :isSubmitting="isSubmitting"
        :lockClass="lockClass"
        :timerInitialTrigger="timerInitialTrigger"
        v-model:averageEvaluationMode="averageEvaluationMode"
        v-model:expiry="expiry"
        v-model:expiry-time-i-s-o="expiryTimeISO"
      />
      </template>
      </template>
      <audio id="alertAudio" style="display: none"></audio>
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
