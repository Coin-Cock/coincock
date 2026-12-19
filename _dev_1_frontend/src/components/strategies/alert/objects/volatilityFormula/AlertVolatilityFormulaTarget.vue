<script setup>
import { toRefs } from 'vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'

defineOptions({ inheritAttrs: false })

const props = defineProps([
  'labelKey',
  'alertBuildFormulaExampleSegments',
  'alertConfirmVolatilityFormula',
  'alertHandleVolatilityFormulaInput',
  'alertHandleVolatilityFormulaKeydown',
  'alertHandleVolatilityFormulaTab',
  'alertInsertVolatilityFormulaSymbolBlock',
  'alertUpdateVolatilityFormulaCursor',
  'alertVolatilityFormulaPlaceholder',
  'alertVolatilityFormulaTooltipExamples',
  'alertVolatilityFormulaUnitText',
  'isLocked',
  'lockClass',
  'volatilityFormulaConfirmed',
  'volatilityFormulaGhostInput',
])

const {
  alertBuildFormulaExampleSegments,
  alertConfirmVolatilityFormula,
  alertHandleVolatilityFormulaInput,
  alertHandleVolatilityFormulaKeydown,
  alertHandleVolatilityFormulaTab,
  alertInsertVolatilityFormulaSymbolBlock,
  alertUpdateVolatilityFormulaCursor,
  alertVolatilityFormulaPlaceholder,
  alertVolatilityFormulaTooltipExamples,
  alertVolatilityFormulaUnitText,
  isLocked,
  lockClass,
  volatilityFormulaConfirmed,
  volatilityFormulaGhostInput,
} = toRefs(props)

const volatilityFormulaInput = defineModel('volatilityFormulaInput')

const volatilityFormulaInputRef = defineModel('volatilityFormulaInputRef')
</script>

<template>
  <div class="label-row order-entry-row-label">
    <label
      >{{ $t(props.labelKey || 'strategy.strategy_alert.text.formula') }}
      <span class="note-text">{{ $t('strategy.strategy_alert.text.support_slash') }}</span></label
    >
    <div class="composite-formula-toolbar">
      <span class="note-text">{{ alertVolatilityFormulaUnitText }}</span>
      <button
        class="insert-btn"
        @click="alertInsertVolatilityFormulaSymbolBlock"
        :disabled="isLocked('volatilityFormulaInput')"
      >
        {{ $t('strategy.strategy_alert.text.insert') }}
      </button>
      <InfoIcon align="right" width="380px">
        <div class="tt-desc alert-formula-examples-tooltip">
          <div class="alert-formula-examples-tooltip__title">
            {{ $t('strategy.strategy_alert.tooltip.volatility_formula_examples_title') }}
          </div>
          <div class="alert-formula-examples-tooltip__intro">
            {{ $t('strategy.strategy_alert.tooltip.volatility_formula_examples_intro') }}
          </div>
          <div
            v-for="(example, idx) in alertVolatilityFormulaTooltipExamples"
            :key="`alert-volatility-formula-example-${idx}`"
            class="alert-formula-examples-tooltip__item"
          >
            <div class="alert-formula-examples-tooltip__formula">
              <span class="alert-formula-examples-tooltip__formula-index">{{ idx + 1 }}.</span>
              <span
                v-for="(segment, segIdx) in alertBuildFormulaExampleSegments(
                  example.formula,
                  'VOLATILITY',
                )"
                :key="`alert-volatility-formula-segment-${idx}-${segIdx}`"
                :class="[
                  'alert-formula-examples-tooltip__formula-segment',
                  {
                    'alert-formula-examples-tooltip__formula-segment--operator': segment.isOperator,
                  },
                ]"
                >{{ segment.text }}</span
              >
            </div>
            <div class="alert-formula-examples-tooltip__desc">
              {{ example.desc }}
            </div>
          </div>
        </div>
      </InfoIcon>
    </div>
  </div>
  <div
    class="input-wrapper suffix-input formula-wrapper"
    :class="lockClass('volatilityFormulaInput')"
  >
    <div class="input-overlay-container">
      <input
        autocomplete="off"
        type="text"
        class="ghost-input no-border"
        :value="volatilityFormulaGhostInput"
        disabled
      />
      <input
        autocomplete="off"
        ref="volatilityFormulaInputRef"
        type="text"
        v-model="volatilityFormulaInput"
        :placeholder="alertVolatilityFormulaPlaceholder"
        class="real-input no-border"
        @keydown="alertHandleVolatilityFormulaKeydown"
        @keydown.tab.prevent="alertHandleVolatilityFormulaTab"
        @input="alertHandleVolatilityFormulaInput"
        @click="alertUpdateVolatilityFormulaCursor"
        @keyup="alertUpdateVolatilityFormulaCursor"
        :disabled="isLocked('volatilityFormulaInput')"
      />
    </div>
    <div class="v-divider formula-divider"></div>
    <button
      class="confirm-btn"
      :class="{ 'confirm-btn-confirmed': volatilityFormulaConfirmed }"
      @click="alertConfirmVolatilityFormula"
      :title="$t('strategy.strategy_alert.tooltip.sure')"
      :disabled="isLocked('volatilityFormulaInput')"
    >
      {{ $t('strategy.strategy_alert.text.sure') }}
    </button>
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
