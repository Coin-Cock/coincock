import { tGlobal } from '@/i18n'
import { ref, computed } from 'vue'
import { ALERT_COMPOSITE_MODES } from '@/components/strategies/alert/alertOptions'
import { buildAlertFormulaExampleSegments } from '@/components/strategies/alert/alertFormulaDisplay'

export function useCompositeAlertState() {
  const compositeFormulaInput = ref('')
  const compositeFormulaConfirmed = ref(false)
  const compositeAvailableAlerts = ref([])
  const compositeSelectedAlertId = ref('')
  const compositeFormulaInputRef = ref(null)
  const compositeAlertMetaMap = ref({})
  const compositeHoveredAlertId = ref('')
  const compositeFormulaCursorPos = ref(0)
  return {
    compositeFormulaInput,
    compositeFormulaConfirmed,
    compositeAvailableAlerts,
    compositeSelectedAlertId,
    compositeFormulaInputRef,
    compositeAlertMetaMap,
    compositeHoveredAlertId,
    compositeFormulaCursorPos,
  }
}

export function useCompositeAlertDisplay(dependencies) {
  const alertShortTaskId = (taskId) =>
    String(taskId || '')
      .trim()
      .toLowerCase()

  const alertCompositeShortId = (taskId) =>
    String(taskId || '')
      .trim()
      .toLowerCase()

  const alertIsCompositeMode = computed(() =>
    ALERT_COMPOSITE_MODES.has(dependencies.alertMode.value),
  )
  const alertIsCompositeArithmeticMode = computed(
    () => dependencies.alertMode.value === 'COMPOSITE_ARITHMETIC',
  )
  const alertIsCompositeLogicMode = computed(
    () => dependencies.alertMode.value === 'COMPOSITE_LOGIC',
  )
  const alertCompositeSupportedOperators = computed(() =>
    alertIsCompositeLogicMode.value
      ? ['&', '|', '!', '(', ')']
      : ['+', '-', '*', '/', '^', '|', '(', ')'],
  )
  const alertCompositeSupportText = computed(() =>
    alertIsCompositeLogicMode.value
      ? tGlobal('strategy.strategy_alert.text.composite_logic_support')
      : tGlobal('strategy.strategy_alert.text.composite_arithmetic_support'),
  )
  const alertCompositeSupportTextDisplay = computed(() =>
    alertIsCompositeLogicMode.value
      ? `${alertCompositeSupportText.value} ( ) && || !`
      : alertCompositeSupportText.value,
  )
  const alertCompositeFormulaPlaceholder = computed(() =>
    alertIsCompositeLogicMode.value
      ? [
          tGlobal('strategy.strategy_alert.text.composite_logic_formula_example_left'),
          '||',
          tGlobal('strategy.strategy_alert.text.composite_logic_formula_example_right'),
        ].join('')
      : tGlobal('strategy.strategy_alert.text.composite_arithmetic_formula_example'),
  )
  return {
    alertShortTaskId,
    alertCompositeShortId,
    alertIsCompositeMode,
    alertIsCompositeArithmeticMode,
    alertIsCompositeLogicMode,
    alertCompositeSupportedOperators,
    alertCompositeSupportText,
    alertCompositeSupportTextDisplay,
    alertCompositeFormulaPlaceholder,
  }
}

export function useCompositeAlertHelp(dependencies) {
  const alertCompositeArithmeticTooltipExamples = computed(() => [
    {
      formula: '([a1b2c]+[d3e4f])/[g5h6i]',
      desc: tGlobal('strategy.strategy_alert.tooltip.composite_arithmetic_formula_example_desc_1'),
    },
    {
      formula: '([a1b2c]-[d3e4f])*[g5h6i]',
      desc: tGlobal('strategy.strategy_alert.tooltip.composite_arithmetic_formula_example_desc_2'),
    },
    {
      formula: '|[a1b2c]-[d3e4f]|^2',
      desc: tGlobal('strategy.strategy_alert.tooltip.composite_arithmetic_formula_example_desc_3'),
    },
  ])
  const alertCompositeLogicTooltipExamples = computed(() => [
    {
      formula: '([a1b2c]&&[d3e4f])||[g5h6i]',
      desc: tGlobal('strategy.strategy_alert.tooltip.composite_logic_formula_example_desc_1'),
    },
    {
      formula: '![a1b2c]&&[d3e4f]',
      desc: tGlobal('strategy.strategy_alert.tooltip.composite_logic_formula_example_desc_2'),
    },
    {
      formula: '([a1b2c]||[d3e4f])&&(![g5h6i])',
      desc: tGlobal('strategy.strategy_alert.tooltip.composite_logic_formula_example_desc_3'),
    },
  ])
  const alertCompositeFormulaTooltipTitle = computed(() =>
    dependencies.alertIsCompositeLogicMode.value
      ? tGlobal('strategy.strategy_alert.tooltip.composite_logic_formula_examples_title')
      : tGlobal('strategy.strategy_alert.tooltip.composite_arithmetic_formula_examples_title'),
  )
  const alertCompositeFormulaTooltipIntro = computed(() =>
    dependencies.alertIsCompositeLogicMode.value
      ? tGlobal('strategy.strategy_alert.tooltip.composite_logic_formula_examples_intro')
      : tGlobal('strategy.strategy_alert.tooltip.composite_arithmetic_formula_examples_intro'),
  )
  const alertCompositeFormulaTooltipExamples = computed(() =>
    dependencies.alertIsCompositeLogicMode.value
      ? alertCompositeLogicTooltipExamples.value
      : alertCompositeArithmeticTooltipExamples.value,
  )
  const alertBuildFormulaExampleSegments = buildAlertFormulaExampleSegments

  const alertResolveCompositeMeta = (taskId) => {
    const metaMap = dependencies.compositeAlertMetaMap.value || {}
    const rawMeta = metaMap[String(taskId || '').trim()]
    if (rawMeta && typeof rawMeta === 'object') return rawMeta

    const shortId = dependencies.alertCompositeShortId(taskId)
    return {
      taskId: String(taskId || '').trim(),
      shortId,
      shortLabel: `ID:${shortId || '--'}`,
      label: `ID:${shortId || '--'}`,
      planId: '',
      tooltip: tGlobal('strategy.strategy_alert.text.plan_id_tooltip', {
        p0: tGlobal('strategy.strategy_alert.text.none_text'),
      }),
    }
  }
  return {
    alertCompositeArithmeticTooltipExamples,
    alertCompositeLogicTooltipExamples,
    alertCompositeFormulaTooltipTitle,
    alertCompositeFormulaTooltipIntro,
    alertCompositeFormulaTooltipExamples,
    alertBuildFormulaExampleSegments,
    alertResolveCompositeMeta,
  }
}
