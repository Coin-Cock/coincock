<script setup>
import { toRefs } from 'vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'

defineOptions({ inheritAttrs: false })

const props = defineProps([
  'alertBuildFormulaExampleSegments',
  'alertCompositeFormulaPlaceholder',
  'alertCompositeFormulaTooltipExamples',
  'alertCompositeFormulaTooltipIntro',
  'alertCompositeFormulaTooltipTitle',
  'alertCompositeSupportTextDisplay',
  'alertConfirmCompositeFormula',
  'alertHandleCompositeEditorKeydown',
  'alertHandleCompositeInput',
  'alertHandleCompositeTab',
  'alertInsertCompositeBracket',
  'alertIsCompositeLogicMode',
  'alertSetCompositeHoveredAlert',
  'alertUpdateCompositeInputCursor',
  'compositeFormulaConfirmed',
  'compositeFormulaGhostInput',
  'isLocked',
  'lockClass',
])

const {
  alertBuildFormulaExampleSegments,
  alertCompositeFormulaPlaceholder,
  alertCompositeFormulaTooltipExamples,
  alertCompositeFormulaTooltipIntro,
  alertCompositeFormulaTooltipTitle,
  alertCompositeSupportTextDisplay,
  alertConfirmCompositeFormula,
  alertHandleCompositeEditorKeydown,
  alertHandleCompositeInput,
  alertHandleCompositeTab,
  alertInsertCompositeBracket,
  alertIsCompositeLogicMode,
  alertSetCompositeHoveredAlert,
  alertUpdateCompositeInputCursor,
  compositeFormulaConfirmed,
  compositeFormulaGhostInput,
  isLocked,
  lockClass,
} = toRefs(props)

const compositeFormulaInput = defineModel('compositeFormulaInput')

const compositeFormulaInputRef = defineModel('compositeFormulaInputRef')
</script>

<template>
  <div class="label-row order-entry-row-label">
    <label
      >{{ $t('strategy.strategy_alert.text.formula') }}
      <span class="note-text">{{ alertCompositeSupportTextDisplay }}</span></label
    >
    <div class="composite-formula-toolbar">
      <button
        class="insert-btn"
        :disabled="isLocked('compositeFormulaInput')"
        @click="alertInsertCompositeBracket"
      >
        {{ $t('strategy.strategy_alert.text.insert') }}
      </button>
      <InfoIcon align="right" width="380px">
        <div class="tt-desc alert-formula-examples-tooltip">
          <div class="alert-formula-examples-tooltip__title">
            {{ alertCompositeFormulaTooltipTitle }}
          </div>
          <div class="alert-formula-examples-tooltip__intro">
            {{ alertCompositeFormulaTooltipIntro }}
          </div>
          <div
            v-for="(example, idx) in alertCompositeFormulaTooltipExamples"
            :key="`alert-composite-formula-example-${idx}`"
            class="alert-formula-examples-tooltip__item"
          >
            <div class="alert-formula-examples-tooltip__formula">
              <span class="alert-formula-examples-tooltip__formula-index">{{ idx + 1 }}.</span>
              <span
                v-for="(segment, segIdx) in alertBuildFormulaExampleSegments(
                  example.formula,
                  alertIsCompositeLogicMode ? 'LOGIC' : 'ARITHMETIC',
                )"
                :key="`alert-composite-formula-segment-${idx}-${segIdx}`"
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
    :class="[
      lockClass('compositeFormulaInput'),
      { 'disabled-mode': isLocked('compositeFormulaInput') },
    ]"
  >
    <div class="input-overlay-container composite-input-overlay-container">
      <input
        autocomplete="off"
        type="text"
        class="ghost-input no-border"
        :value="compositeFormulaGhostInput"
        disabled
      />
      <input
        autocomplete="off"
        ref="compositeFormulaInputRef"
        type="text"
        v-model="compositeFormulaInput"
        :placeholder="alertCompositeFormulaPlaceholder"
        class="real-input no-border composite-formula-native-input"
        :disabled="isLocked('compositeFormulaInput')"
        @keydown="alertHandleCompositeEditorKeydown"
        @keydown.tab.prevent="alertHandleCompositeTab"
        @input="alertHandleCompositeInput"
        @click="alertUpdateCompositeInputCursor"
        @keyup="alertUpdateCompositeInputCursor"
        @select="alertUpdateCompositeInputCursor"
        @blur="alertSetCompositeHoveredAlert('')"
      />
    </div>
    <div class="v-divider formula-divider"></div>
    <button
      class="confirm-btn"
      :class="{ 'confirm-btn-confirmed': compositeFormulaConfirmed }"
      @click="alertConfirmCompositeFormula"
      :title="$t('strategy.strategy_alert.tooltip.sure')"
      :disabled="isLocked('compositeFormulaInput')"
    >
      {{ $t('strategy.strategy_alert.text.sure') }}
    </button>
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
