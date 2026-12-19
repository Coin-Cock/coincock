import { tGlobal } from '@/i18n'
import { ref, computed } from 'vue'
import {
  resolvePmProviderAccountMismatchReason,
  resolvePmSubmittedTokenId,
} from '@/components/strategies/predictionMarket/pmShared'
import {
  normalizeAlertPmIdentifierMode,
  normalizeAlertPmOutcomeSide,
  readStoredAlertPmIdentifierMode,
  readStoredAlertPmOutcomeSide,
} from '@/components/strategies/alert/alertStorage'
import {
  getAlertPmPreviewValue,
  getAlertPmPreviewValueSuffix,
  resolveAlertPmOutcomeLabels,
} from '@/components/strategies/alert/alertPredictionMarket'

export function usePredictionMarketAlertState() {
  const pmPriceType = ref('LAST')
  const alertNormalizePmOutcomeSide = normalizeAlertPmOutcomeSide
  const alertReadStoredPmOutcomeSide = readStoredAlertPmOutcomeSide
  const alertNormalizePmIdentifierMode = normalizeAlertPmIdentifierMode
  const alertReadStoredPmIdentifierMode = readStoredAlertPmIdentifierMode
  const pmOutcomeSide = ref(alertReadStoredPmOutcomeSide())
  const pmIdentifierMode = ref(alertReadStoredPmIdentifierMode())
  const pmEventIdentifier = ref('')
  const alertPmParsedTitle = ref('')
  const alertPmParsedOptions = ref([])
  const alertPmSelectedOption = ref(null)
  const alertPmIdentifierPickerResetKey = ref(0)
  const alertLastPmUrlOutcomeSide = ref(pmOutcomeSide.value || 'YES')
  return {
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
  }
}

export function usePredictionMarketAlertDisplay(dependencies) {
  const pmPreviewValue = computed(() =>
    getAlertPmPreviewValue({
      calculatedPrice: dependencies.pmCalculatedPrice.value,
      previewHasValue: dependencies.pmPreviewHasValue.value,
      loadingDots: dependencies.loadingDots.value,
    }),
  )
  const pmPreviewValueSuffix = computed(() =>
    getAlertPmPreviewValueSuffix({
      calculatedPrice: dependencies.pmCalculatedPrice.value,
      previewHasValue: dependencies.pmPreviewHasValue.value,
    }),
  )
  const alertPmIdentifierHeadingText = computed(
    () =>
      dependencies.alertPmParsedTitle.value ||
      tGlobal('ui.app.text.prediction_markets_identifier_label'),
  )
  const alertPmIdentifierPlaceholder = computed(() =>
    tGlobal('ui.app.text.prediction_markets_identifier_placeholder_url_or_token_id'),
  )
  const alertPmIsTokenIdMode = computed(() => dependencies.pmIdentifierMode.value === 'TOKEN_ID')
  const alertPmOutcomeSideForRequest = computed(() =>
    alertPmIsTokenIdMode.value ? undefined : dependencies.pmOutcomeSide.value || 'YES',
  )
  const alertPmExecutionTokenId = computed(() =>
    resolvePmSubmittedTokenId({ selectedOption: dependencies.alertPmSelectedOption.value }),
  )
  const alertPmSelectionConfirmed = computed(() => Boolean(alertPmExecutionTokenId.value))
  const alertPmProviderAccountMismatchReason = computed(() =>
    resolvePmProviderAccountMismatchReason({
      form: {
        eventIdentifier: dependencies.pmEventIdentifier.value,
        identifierMode: dependencies.pmIdentifierMode.value,
        outcomeSide: dependencies.pmOutcomeSide.value,
      },
      selectedOption: dependencies.alertPmSelectedOption.value,
      selectedAccount: dependencies.props.selectedAccount,
    }),
  )
  const alertPmOutcomeLabels = computed(() =>
    resolveAlertPmOutcomeLabels({
      selectedOption: dependencies.alertPmSelectedOption.value,
      parsedOptions: dependencies.alertPmParsedOptions.value,
    }),
  )
  return {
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
  }
}

export function usePredictionMarketCopiedToken() {
  const alertResolveCopiedPmTokenId = (source) =>
    String(source?.selectedTokenId || source?.selected_token_id || source?.token_id || '').trim()
  return { alertResolveCopiedPmTokenId }
}

export function usePredictionMarketSelectionReset(dependencies) {
  const alertResetPmResolvedSelectionState = () => {
    dependencies.alertPmParsedTitle.value = ''
    dependencies.alertPmParsedOptions.value = []
    dependencies.alertPmSelectedOption.value = null
    dependencies.alertPmIdentifierPickerResetKey.value += 1
    dependencies.alertResetPmPreviewValue()
    dependencies.alertResetPreviewValue()
  }
  return { alertResetPmResolvedSelectionState }
}

export function usePredictionMarketSelection(dependencies) {
  const handleAlertPmIdentifierParsed = (payload) => {
    dependencies.alertPmParsedTitle.value = String(payload?.title || '').trim()
    dependencies.alertPmParsedOptions.value = Array.isArray(payload?.options) ? payload.options : []
    dependencies.pmIdentifierMode.value = dependencies.alertNormalizePmIdentifierMode(
      payload?.identifierMode,
    )
    dependencies.alertPmSelectedOption.value = null
    dependencies.pmOutcomeSide.value = ''
  }

  const handleAlertPmIdentifierSelected = (option) => {
    dependencies.alertPmSelectedOption.value = option || null
    if (!option) return
    const normalizedOutcome = Number(option?.outcome_index ?? 0) === 1 ? 'NO' : 'YES'
    dependencies.pmOutcomeSide.value = normalizedOutcome
    if (dependencies.pmIdentifierMode.value === 'URL') {
      dependencies.alertLastPmUrlOutcomeSide.value = normalizedOutcome
    }
  }

  const handleAlertPmIdentifierCleared = () => {
    dependencies.alertPmParsedTitle.value = ''
    dependencies.alertPmParsedOptions.value = []
    dependencies.alertPmSelectedOption.value = null
    dependencies.pmOutcomeSide.value = ''
  }

  const handleAlertPmIdentifierParseError = (message) => {
    alert(String(message || tGlobal('ui.app.text.prediction_markets_invalid_specific_market_link')))
  }
  return {
    handleAlertPmIdentifierParsed,
    handleAlertPmIdentifierSelected,
    handleAlertPmIdentifierCleared,
    handleAlertPmIdentifierParseError,
  }
}
