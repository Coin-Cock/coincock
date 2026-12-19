<script setup>
import { toRefs } from 'vue'
import { ALERT_VOLATILITY_MODES } from '@/components/strategies/alert/alertOptions'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import AlertDurationInput from './AlertDurationInput.vue'
import AlertTriggerCount from './AlertTriggerCount.vue'

defineOptions({ inheritAttrs: false })

const props = defineProps([
  'alertCycleVolumeQuoteCompactThresholdUnit',
  'alertDelayLabelKey',
  'alertDelayMode',
  'alertDelayTooltipKey',
  'alertDelayUnitKey',
  'alertEffectiveIsOnce',
  'alertHandleTriggerBlur',
  'alertHandleTriggerInput',
  'alertHideDelayControl',
  'alertIsAverageMode',
  'alertIsPredictionMarketPriceMode',
  'alertMode',
  'alertNormalizeDelayInput',
  'alertSelectedAudioDefaultStorageKey',
  'alertShowVolumeQuoteThresholdCompact',
  'alertToggleCondition',
  'alertTriggerCooldownLocked',
  'alertTriggerCountLockClass',
  'alertTriggerCountLockedToSingle',
  'alertUsesDelaySetting',
  'alertVolumeDelayUnitMeta',
  'audioOptions',
  'averageSampleUnitMeta',
  'conditionLabel',
  'cycleAverageSampleUnit',
  'isAlertTriggerCountSpecialLocked',
  'isLocked',
  'lockClass',
  'mode',
  'volumeQuoteCompactUnit',
])

const {
  alertCycleVolumeQuoteCompactThresholdUnit,
  alertDelayLabelKey,
  alertDelayMode,
  alertDelayTooltipKey,
  alertDelayUnitKey,
  alertEffectiveIsOnce,
  alertHandleTriggerBlur,
  alertHandleTriggerInput,
  alertHideDelayControl,
  alertIsAverageMode,
  alertIsPredictionMarketPriceMode,
  alertMode,
  alertNormalizeDelayInput,
  alertSelectedAudioDefaultStorageKey,
  alertShowVolumeQuoteThresholdCompact,
  alertToggleCondition,
  alertTriggerCooldownLocked,
  alertTriggerCountLockClass,
  alertTriggerCountLockedToSingle,
  alertUsesDelaySetting,
  alertVolumeDelayUnitMeta,
  audioOptions,
  averageSampleUnitMeta,
  conditionLabel,
  cycleAverageSampleUnit,
  isAlertTriggerCountSpecialLocked,
  isLocked,
  lockClass,
  mode,
  volumeQuoteCompactUnit,
} = toRefs(props)

const triggerValue = defineModel('triggerValue')
const priceVolatilityUnit = defineModel('priceVolatilityUnit')

const selectedAudio = defineModel('selectedAudio')

const alertDelayInput = defineModel('alertDelayInput')

const triggerFreq = defineModel('triggerFreq')

defineModel('isOnce')
</script>

<template>
  <div class="form-row order-entry-aligned-row compact-row">
    <div class="form-item-group">
      <div class="split-settings order-entry-aligned-fields" style="grid-template-columns: minmax(0, 3fr) minmax(0, 2fr)">
        <div class="sub-setting order-entry-field flex-3">
          <label v-if="ALERT_VOLATILITY_MODES.has(alertMode)">{{
            $t(alertMode === 'VOLATILITY_SINGLE' && priceVolatilityUnit === 'USD'
              ? 'strategy.strategy_alert.text.change_distance_absolute_value'
              : 'strategy.strategy_alert.text.change_ratio_absolute_value')
          }}</label>
          <label v-else>{{ $t('strategy.strategy_alert.text.trigger_threshold') }}</label>
          <div
            class="input-wrapper prefix-wrapper"
            :class="[
              lockClass('triggerPrice'),
              { 'suffix-input': alertMode === 'FUNDING' },
              {
                'pm-volatility-prefix': ALERT_VOLATILITY_MODES.has(alertMode),
                'disabled-mode':
                  alertMode === 'TIMER' ||
                  alertMode === 'SCHEDULED_TIME' ||
                  alertMode === 'COMPOSITE_LOGIC',
              },
            ]"
          >
            <button
              v-if="!ALERT_VOLATILITY_MODES.has(alertMode)"
              class="prefix-btn"
              :title="$t('strategy.strategy_alert.tooltip.switch_condition')"
              @click="alertToggleCondition"
              :disabled="
                isLocked('triggerCondition') ||
                alertMode === 'TIMER' ||
                alertMode === 'SCHEDULED_TIME' ||
                alertMode === 'COMPOSITE_LOGIC'
              "
            >
              {{
                alertMode === 'TIMER'
                  ? '⏱️'
                  : alertMode === 'SCHEDULED_TIME'
                    ? '📅'
                    : alertMode === 'COMPOSITE_LOGIC'
                      ? '=1'
                      : conditionLabel
              }}
            </button>

            <input
              autocomplete="off"
              type="text"
              v-model="triggerValue"
              inputmode="decimal"
              :placeholder="
                alertMode === 'TIMER' ||
                alertMode === 'SCHEDULED_TIME' ||
                alertMode === 'COMPOSITE_LOGIC'
                  ? $t('strategy.strategy_alert.text.no_setup_required')
                  : alertIsPredictionMarketPriceMode
                    ? '0~100'
                    : alertMode === 'RSI'
                      ? '0~100'
                      : '0.00'
              "
              class="no-border pm-trigger-input"
              :class="{
                'volatility-padding': ALERT_VOLATILITY_MODES.has(alertMode),
                'pm-price-padding': alertIsPredictionMarketPriceMode,
              }"
              style="flex: 1; width: 0"
              :disabled="
                isLocked('triggerPrice') ||
                alertMode === 'TIMER' ||
                alertMode === 'SCHEDULED_TIME' ||
                alertMode === 'COMPOSITE_LOGIC'
              "
              :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
              @blur="alertHandleTriggerBlur"
              @input="alertHandleTriggerInput"
            />
            <span v-if="alertMode === 'FUNDING'" class="suffix" style="margin-right: 8px">%</span>
            <span v-if="alertIsPredictionMarketPriceMode" class="suffix pm-price-suffix-inline"
              >¢</span
            >
            <button
              v-if="alertMode === 'VOLATILITY_SINGLE'"
              type="button"
              class="inline-suffix-btn alert-duration-unit pm-volatility-suffix"
              :title="$t('strategy.strategy_alert.tooltip.switch_price_volatility_unit')"
              :disabled="isLocked('triggerPrice') || isLocked('priceVolatilityUnit')"
              @mousedown.prevent
              @click="priceVolatilityUnit = priceVolatilityUnit === 'USD' ? 'PERCENT' : 'USD'"
            >{{ priceVolatilityUnit === 'USD' ? 'USD' : '%' }}</button>
            <span
              v-else-if="ALERT_VOLATILITY_MODES.has(alertMode)"
              class="suffix pm-volatility-suffix"
              style="margin-right: 8px"
              >%</span
            >
            <button
              v-if="alertShowVolumeQuoteThresholdCompact"
              type="button"
              class="inline-suffix-btn"
              data-order-entry-unit
              @click="alertCycleVolumeQuoteCompactThresholdUnit"
              :disabled="isLocked('triggerPrice')"
            >
              {{ volumeQuoteCompactUnit }}
            </button>
          </div>
        </div>
        <div class="sub-setting order-entry-field flex-2">
          <label>{{ $t('strategy.strategy_alert.text.alert_audio') }}</label>
          <div class="custom-select-wrapper" :class="lockClass('selectedAudio')">
            <CustomSelect
              v-model="selectedAudio"
              :options="audioOptions"
              :storage-key="alertSelectedAudioDefaultStorageKey"
              :disabled="isLocked('selectedAudio')"
            />
          </div>
        </div>
      </div>
    </div>
    <div class="form-item-group">
      <div class="split-settings order-entry-aligned-fields alert-delay-fields" :class="{ 'order-entry-delay-hidden': alertHideDelayControl }">
        <div v-if="!alertHideDelayControl" class="sub-setting order-entry-field flex-15">
          <div class="label-row sub-setting-label-row">
            <label>{{ $t(alertDelayLabelKey) }}</label>
            <InfoIcon width="300px">
              <div class="tt-desc alert-query-delay-tooltip">
                {{ $t(alertDelayTooltipKey) }}
              </div>
            </InfoIcon>
          </div>
          <div
            class="input-wrapper suffix-input"
            :class="[lockClass('queryDelayMs'), { 'disabled-mode': !alertUsesDelaySetting }]"
          >
            <AlertDurationInput
              v-if="!alertIsAverageMode && alertDelayMode !== 'VOLUME_FETCH_SECONDS' && alertUsesDelaySetting"
              v-model="alertDelayInput" :mode="alertMode"
              :base-unit="['FUNDING_FETCH_SECONDS', 'RSI_FETCH_SECONDS'].includes(alertDelayMode) ? 'S' : 'MS'"
              :disabled="isLocked('queryDelayMs')" @blur="alertNormalizeDelayInput"
            />
            <input
              v-else
              autocomplete="off"
              v-number-input
              type="number"
              v-model="alertDelayInput"
              class="no-border"
              :min="
                alertIsAverageMode
                  ? 0.01
                  : alertDelayMode === 'VOLUME_FETCH_SECONDS'
                    ? '0.000001'
                    : '1'
              "
              :step="alertIsAverageMode || alertDelayMode === 'VOLUME_FETCH_SECONDS' ? 'any' : '1'"
              :disabled="isLocked('queryDelayMs') || !alertUsesDelaySetting"
              @blur="alertNormalizeDelayInput"
            />
            <button
              v-if="alertIsAverageMode"
              type="button"
              class="inline-suffix-btn alert-duration-unit"
              :disabled="isLocked('queryDelayMs')"
              @click="cycleAverageSampleUnit"
            >
              {{ $t(`strategy.strategy_alert.text.${averageSampleUnitMeta.key}`) }}
            </button>
            <span v-else-if="alertDelayMode === 'VOLUME_FETCH_SECONDS' || !alertUsesDelaySetting" class="suffix alert-duration-unit">{{
              alertDelayMode === 'VOLUME_FETCH_SECONDS'
                ? alertVolumeDelayUnitMeta.unitText
                : $t(alertDelayUnitKey)
            }}</span>
          </div>
        </div>
        <div class="sub-setting order-entry-field flex-8">
          <label>{{ $t('strategy.strategy_alert.text.number_of_triggers') }}</label>
          <AlertTriggerCount :lock-class="alertTriggerCountLockClass"
            :soft-locked="isAlertTriggerCountSpecialLocked || alertTriggerCountLockedToSingle" />
        </div>
        <div class="sub-setting order-entry-field" :class="alertHideDelayControl ? 'flex-30' : 'flex-15'">
          <label>{{ $t('strategy.strategy_alert.text.trigger_cooldown_2') }}</label>
          <div
            class="input-wrapper suffix-input"
            :class="[
              lockClass('triggerFreq'),
              {
                disabled: alertEffectiveIsOnce,
                'disabled-mode': alertMode === 'SCHEDULED_TIME' || alertTriggerCooldownLocked,
              },
            ]"
          >
            <AlertDurationInput
              v-model="triggerFreq"
              :mode="alertMode" kind="cooldown" base-unit="S"
              :disabled="
                alertEffectiveIsOnce ||
                isLocked('triggerFreq') ||
                alertMode === 'SCHEDULED_TIME' ||
                alertTriggerCooldownLocked
              "
            />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
