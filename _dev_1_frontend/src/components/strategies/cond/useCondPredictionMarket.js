import { computed, ref, watch } from 'vue'
import { usePredictionMarketPreferences } from '@/composables/user/usePredictionMarketPreferences'
import {
  applyPmIdentifierPreset,
  isPredictionMarketMarketType,
  usePredictionMarketIdentifierState,
  usePredictionMarketPositionShares,
} from '@/components/strategies/predictionMarket/pmShared'

export const useCondPredictionMarket = (props, update) => {
  const { predictionMarketEnabled } = usePredictionMarketPreferences()
  const isPredictionMarket = computed(() => isPredictionMarketMarketType(props.marketType))
  const pmForm = ref({ eventIdentifier: '', identifierMode: 'URL', outcomeSide: '' })
  const identifier = usePredictionMarketIdentifierState()
  const positions = usePredictionMarketPositionShares({
    selectedAccountRef: computed(() => props.selectedAccount),
    tokenIdRef: identifier.executionTokenId,
    enabledRef: isPredictionMarket,
    debugLabel: 'PM-COND',
  })
  watch(
    () => props.presetParams,
    (presetParams) => applyPmIdentifierPreset({
      presetParams,
      formRef: pmForm,
      selectedOptionRef: identifier.selectedOption,
      parsedTitleRef: identifier.parsedTitle,
    }),
    { immediate: true, deep: true },
  )
  watch(
    [isPredictionMarket, identifier.executionTokenId, () => props.selectedAccount],
    ([enabled]) => {
      if (enabled) void positions.loadPositionShares()
      else positions.resetPositionShares()
    },
    { immediate: true },
  )
  watch(
    [predictionMarketEnabled, isPredictionMarket],
    ([enabled, isPm]) => {
      if (!enabled && isPm) update('marketType', 'FUTURES')
    },
    { immediate: true },
  )
  return { predictionMarketEnabled, isPredictionMarket, pmForm, ...identifier, ...positions }
}
