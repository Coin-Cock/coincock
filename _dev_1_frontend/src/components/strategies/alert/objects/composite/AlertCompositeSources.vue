<script setup>
import { computed, toRefs } from 'vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import NativeLikePicker from '@/components/shared/NativeLikePicker.vue'
import {
  ALERT_COMPOSITE_ARITHMETIC_UNSUPPORTED_SOURCE_MODES,
  createAlertModeOptionsBase,
} from '@/components/strategies/alert/alertOptions'

defineOptions({ inheritAttrs: false })

const props = defineProps([
  'alertFetchCompositeAlerts',
  'alertHandleCompositeAddAlert',
  'alertIsCompositeArithmeticMode',
  'compositeAvailableAlerts',
  'isLocked',
  'lockClass',
])

const {
  alertFetchCompositeAlerts,
  alertHandleCompositeAddAlert,
  alertIsCompositeArithmeticMode,
  compositeAvailableAlerts,
  isLocked,
  lockClass,
} = toRefs(props)

const compositeSelectedAlertId = defineModel('compositeSelectedAlertId')

const tooltipKey = 'strategy.strategy_alert.tooltip'
const arithmeticValueKeys = {
  SINGLE: `${tooltipKey}.composite_variable_arithmetic_price_desc`,
  PM_PRICE: `${tooltipKey}.composite_variable_arithmetic_pm_price_desc`,
  AVERAGE: `${tooltipKey}.composite_variable_arithmetic_average_desc`,
  POSITION_QUANTITY: 'strategy.strategy_alert.position_quantity.arithmetic_value',
  TIMER: `${tooltipKey}.composite_variable_arithmetic_timer_desc`,
  VOLUME: `${tooltipKey}.composite_variable_arithmetic_volume_desc`,
  FUNDING: `${tooltipKey}.composite_variable_arithmetic_funding_desc`,
  RSI: `${tooltipKey}.composite_variable_arithmetic_rsi_desc`,
  SOCIAL_MEDIA: `${tooltipKey}.composite_variable_arithmetic_social_media_desc`,
}
const arithmeticExampleKeys = {
  PM_PRICE: `${tooltipKey}.composite_variable_arithmetic_pm_price_example`,
  FUNDING: `${tooltipKey}.composite_variable_arithmetic_funding_example`,
}
const arithmeticRows = computed(() =>
  createAlertModeOptionsBase().map(({ value, label }) => ({
    value,
    label,
    valueKey: ALERT_COMPOSITE_ARITHMETIC_UNSUPPORTED_SOURCE_MODES.has(value)
      ? `${tooltipKey}.composite_variable_arithmetic_unsupported`
      : arithmeticValueKeys[value],
    exampleKey: arithmeticExampleKeys[value],
  })),
)
</script>

<template>
  <div class="label-row order-entry-row-label sub-setting-label-row">
    <label>{{ $t('strategy.strategy_alert.text.alert_source_list') }}</label>
    <InfoIcon :width="alertIsCompositeArithmeticMode ? '360px' : '280px'">
      <template v-if="alertIsCompositeArithmeticMode">
        <div class="tt-desc alert-composite-variable-tooltip">
          <div class="alert-composite-variable-tooltip__line">
            {{ $t('strategy.strategy_alert.tooltip.composite_variable_arithmetic_title') }}
          </div>
          <table class="tt-table">
            <thead>
              <tr>
                <th>{{ $t('strategy.strategy_alert.tooltip.composite_variable_arithmetic_type') }}</th>
                <th>{{ $t('strategy.strategy_alert.tooltip.composite_variable_arithmetic_value') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in arithmeticRows" :key="row.value">
                <td>{{ row.label }}</td>
                <td
                  :class="{ 'arithmetic-value-muted': ALERT_COMPOSITE_ARITHMETIC_UNSUPPORTED_SOURCE_MODES.has(row.value) }"
                >
                  {{ $t(row.valueKey) }}
                  <template v-if="row.exampleKey"><br />{{ $t(row.exampleKey) }}</template>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
      <template v-else>
        <div class="tt-desc alert-composite-variable-tooltip">
          <div class="alert-composite-variable-tooltip__line">
            {{ $t('strategy.strategy_alert.tooltip.composite_variable_logic_title') }}
          </div>
          <div class="alert-composite-variable-tooltip__line">
            {{ $t('strategy.strategy_alert.tooltip.composite_variable_logic_line_1') }}
          </div>
          <div class="alert-composite-variable-tooltip__line">
            {{ $t('strategy.strategy_alert.tooltip.composite_variable_logic_line_2') }}
          </div>
          <div class="alert-composite-variable-tooltip__line">
            {{ $t('strategy.strategy_alert.tooltip.composite_variable_logic_line_3') }}
          </div>
        </div>
      </template>
    </InfoIcon>
  </div>
  <div :class="lockClass('compositeFormulaInput')">
    <NativeLikePicker
      v-model="compositeSelectedAlertId"
      :options="compositeAvailableAlerts"
      :placeholder="$t('strategy.strategy_alert.text.select_alert_source')"
      :empty-text="$t('strategy.strategy_alert.text.no_available_alerts')"
      :disabled="isLocked('compositeFormulaInput')"
      :action-on-select="true"
      @before-open="alertFetchCompositeAlerts"
      @action="alertHandleCompositeAddAlert($event?.id)"
    />
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>

<style scoped>
.arithmetic-value-muted {
  color: var(--tooltip-text-secondary);
}
</style>
