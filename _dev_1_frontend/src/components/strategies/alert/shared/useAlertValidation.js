import { tGlobal } from '@/i18n'
import { computed } from 'vue'
import { resolveFirstSubmitBlockReason } from '@/utils/submitValidation'
import { resolvePredictionMarketStrategyBlockedReason } from '@/composables/predictionMarkets/predictionMarketStrategyGuards'
import { isPredictionMarketMarketInput } from '@/components/strategies/predictionMarket/pmShared'
import {
  ALERT_COMPOSITE_MODES,
  ALERT_SCHEDULED_TIME_MODES,
  ALERT_VOLATILITY_MODES,
} from '@/components/strategies/alert/alertOptions'

export function useAlertValidation(dependencies) {
  const alertRequiresIndicatorTimeframe = computed(() =>
    ['RSI', 'VOLUME', 'VOLUME_VOLATILITY_SINGLE'].includes(dependencies.alertMode.value),
  )
  const alertRequiresVolatilityFormula = computed(
    () => dependencies.alertMode.value === 'VOLATILITY_FORMULA',
  )
  const alertRequiresCompositeFormula = computed(() =>
    ALERT_COMPOSITE_MODES.has(dependencies.alertMode.value),
  )
  const alertRequiresVolatilityWindow = computed(() =>
    ALERT_VOLATILITY_MODES.has(dependencies.alertMode.value),
  )
  const alertRequiresTriggerCooldown = computed(
    () =>
      dependencies.alertMode.value !== 'SCHEDULED_TIME' &&
      !dependencies.alertTriggerCooldownLocked.value,
  )
  const alertRequiresDelayInput = computed(() => dependencies.alertUsesDelaySetting.value)

  const alertSubmitBlockedReason = computed(() =>
    resolveFirstSubmitBlockReason([
      {
        valid: dependencies.alertTriggerCountValid.value,
        reason: tGlobal('strategy.strategy_alert.dialog.trigger_count_invalid'),
      },
      {
        valid:
          !dependencies.alertIsAverageMode.value ||
          (Number.isSafeInteger(dependencies.averageWindowSeconds.value) &&
            dependencies.averageWindowSeconds.value > 0),
        reason: tGlobal('strategy.strategy_alert.text.average_window_required'),
      },
      {
        valid: !resolvePredictionMarketStrategyBlockedReason({
          selectedAccount: dependencies.props.selectedAccount,
          strategyKey: 'alert',
          alertMode:
            dependencies.alertIsPredictionMarketMode.value && dependencies.alertIsAverageMode.value
              ? 'PM_AVERAGE'
              : dependencies.alertMode.value,
          pmAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_pm_account_first'),
          cryptoAccountHint: tGlobal(
            'ui.app.text.prediction_markets_switch_to_crypto_account_first',
          ),
        }),
        reason: resolvePredictionMarketStrategyBlockedReason({
          selectedAccount: dependencies.props.selectedAccount,
          strategyKey: 'alert',
          alertMode:
            dependencies.alertIsPredictionMarketMode.value && dependencies.alertIsAverageMode.value
              ? 'PM_AVERAGE'
              : dependencies.alertMode.value,
          pmAccountHint: tGlobal('ui.app.text.prediction_markets_switch_to_pm_account_first'),
          cryptoAccountHint: tGlobal(
            'ui.app.text.prediction_markets_switch_to_crypto_account_first',
          ),
        }),
      },
      {
        valid: !dependencies.alertSubmitBlocked.value,
        reason: tGlobal('ui.app.text.hyperliquid_trade_pair_confirm_first'),
      },
      {
        when: dependencies.alertIsPredictionMarketMode.value,
        valid: Boolean(String(dependencies.pmEventIdentifier.value || '').trim()),
        reason: tGlobal('ui.app.text.prediction_markets_fill_identifier_first'),
      },
      {
        when: dependencies.alertIsPredictionMarketMode.value,
        valid: isPredictionMarketMarketInput(dependencies.pmEventIdentifier.value),
        reason: tGlobal('ui.app.text.prediction_markets_invalid_specific_market_link'),
      },
      {
        when: dependencies.alertIsPredictionMarketMode.value,
        valid: dependencies.alertPmSelectionConfirmed.value,
        reason: tGlobal('ui.app.text.prediction_markets_choose_specific_market_first'),
      },
      {
        when: dependencies.alertIsPredictionMarketMode.value,
        valid: !dependencies.alertPmProviderAccountMismatchReason.value,
        reason: dependencies.alertPmProviderAccountMismatchReason.value,
      },
      {
        when: dependencies.alertIsSocialMediaMode.value,
        valid: dependencies.socialMediaPlatformOptions.value.some(
          (item) => item.value === dependencies.alertSelectedSocialMediaPlatform.value,
        ),
        reason: tGlobal('strategy.strategy_alert.dialog.select_social_media_platform'),
      },
      {
        when: dependencies.alertIsSocialMediaMode.value,
        valid: Boolean(dependencies.socialMediaMonitorTaskId.value),
        reason: tGlobal('strategy.strategy_alert.dialog.select_social_media_monitor_task'),
      },
      {
        when: dependencies.alertRequiresSymbol.value,
        valid: dependencies.alertTradePairCompleteForSubmit.value,
        reason: tGlobal('strategy.strategy_alert.dialog.enter_currency_slash_trading_pair'),
      },
      {
        when: dependencies.alertMode.value === 'TIMER',
        valid: dependencies.alertTimerHasAnyUnit.value,
        reason: tGlobal('strategy.strategy_alert.dialog.enter_one_time_unit'),
      },
      {
        when: dependencies.alertMode.value === 'SCHEDULED_TIME',
        valid:
          dependencies.alertScheduledTimeComplete.value &&
          dependencies.alertScheduledTimeValid.value,
        reason: tGlobal('strategy.strategy_alert.dialog.enter_full_or_allowed_partial_time'),
      },
      {
        when:
          dependencies.alertMode.value === 'SCHEDULED_TIME' &&
          dependencies.alertScheduledTimeInputMode.value === ALERT_SCHEDULED_TIME_MODES.ONCE,
        valid: !dependencies.isScheduledTimeExpired.value,
        reason: tGlobal('strategy.strategy_alert.dialog.set_time_future'),
      },
      {
        when: alertRequiresCompositeFormula.value,
        valid: dependencies.compositeFormulaConfirmed.value,
        reason: tGlobal('strategy.strategy_alert.dialog.click_ok_first_verify_validity_formula'),
      },
      {
        when: alertRequiresVolatilityFormula.value,
        valid: Boolean(String(dependencies.volatilityFormulaInput.value || '').trim()),
        reason: tGlobal('strategy.strategy_alert.dialog.enter_formula'),
      },
      {
        when:
          alertRequiresVolatilityFormula.value &&
          Boolean(String(dependencies.volatilityFormulaInput.value || '').trim()),
        valid: dependencies.volatilityFormulaConfirmed.value,
        reason: tGlobal('strategy.strategy_alert.dialog.click_ok_first_verify_validity_formula'),
      },
      {
        when: alertRequiresIndicatorTimeframe.value,
        valid: Boolean(String(dependencies.alertIndicatorTimeframeValue.value || '').trim()),
        reason: tGlobal('strategy.strategy_alert.dialog.enter_fluctuation_detection_time'),
      },
      {
        when: dependencies.alertRequiresPriceTypeSelection.value,
        valid: Boolean(String(dependencies.alertPriceType.value || '').trim()),
        reason: tGlobal('strategy.strategy_alert.dialog.enter_trigger_threshold'),
      },
      {
        when: alertRequiresTriggerCooldown.value,
        valid:
          dependencies.triggerFreq.value !== '' &&
          dependencies.triggerFreq.value !== null &&
          dependencies.triggerFreq.value !== undefined &&
          Number.isFinite(Number(dependencies.triggerFreq.value)) &&
          Number(dependencies.triggerFreq.value) >= 0,
        reason: tGlobal('strategy.strategy_alert.dialog.trigger_cooldown_required'),
      },
      {
        when: dependencies.alertIsAverageMode.value,
        valid: dependencies.averageSampleDelayValid.value,
        reason: tGlobal('strategy.strategy_alert.dialog.average_sample_delay_range'),
      },
      {
        when: alertRequiresDelayInput.value && !dependencies.alertIsAverageMode.value,
        valid:
          dependencies.alertDelayInput.value !== '' &&
          dependencies.alertDelayInput.value !== null &&
          dependencies.alertDelayInput.value !== undefined &&
          Number.isFinite(Number(dependencies.alertDelayInput.value)) &&
          Number(dependencies.alertDelayInput.value) > 0,
        reason: tGlobal('strategy.strategy_alert.dialog.query_delay_required'),
      },
      {
        when: dependencies.alertRequiresTriggerThreshold.value,
        valid:
          dependencies.triggerValue.value !== '' &&
          dependencies.triggerValue.value !== null &&
          dependencies.triggerValue.value !== undefined,
        reason:
          dependencies.alertMode.value === 'RSI'
            ? tGlobal('strategy.strategy_alert.dialog.enter_rsi_threshold')
            : tGlobal('strategy.strategy_alert.dialog.enter_trigger_threshold'),
      },
      {
        when: alertRequiresVolatilityWindow.value,
        valid:
          dependencies.alertGetCurrentVolatilityWindowSeconds(
            dependencies.alertMode.value,
            dependencies.volumeTimeframe.value,
          ) > 0,
        reason: tGlobal('strategy.strategy_alert.dialog.enter_fluctuation_detection_time'),
      },
    ]),
  )
  return {
    alertRequiresIndicatorTimeframe,
    alertRequiresVolatilityFormula,
    alertRequiresCompositeFormula,
    alertRequiresVolatilityWindow,
    alertRequiresTriggerCooldown,
    alertRequiresDelayInput,
    alertSubmitBlockedReason,
  }
}
