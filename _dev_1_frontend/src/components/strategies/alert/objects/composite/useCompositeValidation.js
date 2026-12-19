import { tGlobal } from '@/i18n'
import { nextTick } from 'vue'
import { ALERT_COMPOSITE_LOGIC_EXPRESSION_PATTERN } from '@/components/strategies/alert/alertFormulaDisplay'
import { normalizeCompositeArithmeticExpressionForEval } from '@/components/strategies/alert/alertCompositeFormula'

export function useCompositeFormulaValidation(dependencies) {
  const alertNormalizeCompositeArithmeticExpressionForEval =
    normalizeCompositeArithmeticExpressionForEval

  const alertValidateCompositeFormula = () => {
    const parsed = dependencies.alertParseCompositeFormulaInput()
    if (parsed.error) return parsed.error
    if (!parsed.text) return tGlobal('strategy.strategy_alert.dialog.enter_formula')
    if (!parsed.tokens.some((token) => token.type === 'REF')) {
      return tGlobal('strategy.strategy_alert.dialog.add_at_least_one_alert')
    }

    const expression = parsed.tokens
      .map((token) => (token.type === 'REF' ? '(1)' : token.value))
      .join('')
    try {
      if (dependencies.alertIsCompositeLogicMode.value) {
        if (!ALERT_COMPOSITE_LOGIC_EXPRESSION_PATTERN.test(expression)) {
          throw new Error('logic-char')
        }
        new Function(`return Number(${expression})`)()
      } else {
        if (!/^[0-9.+\-*/^()|\s]+$/.test(expression)) {
          throw new Error('arith-char')
        }
        const normalized = alertNormalizeCompositeArithmeticExpressionForEval(expression)
        new Function(`return ${normalized}`)()
      }
    } catch (e) {
      return tGlobal('strategy.strategy_alert.dialog.invalid_composite_formula')
    }

    return ''
  }

  const alertRestoreCompositeFormulaInputFromPresetData = (taskData, nextMode) => {
    dependencies.compositeSelectedAlertId.value = ''
    const refEntriesRaw =
      taskData.compositeAlertRefs || taskData.composite_alert_refs || taskData.compositeAlertRefList
    let parsedRefs = []
    try {
      const parsed =
        typeof refEntriesRaw === 'string' && refEntriesRaw.trim()
          ? JSON.parse(refEntriesRaw)
          : Array.isArray(refEntriesRaw)
            ? refEntriesRaw
            : []
      parsedRefs = Array.isArray(parsed) ? parsed : []
    } catch (e) {
      parsedRefs = []
    }
    dependencies.alertMergeCompositeMetaEntries(parsedRefs)

    const rawTokens =
      taskData.compositeFormulaTokens ||
      taskData.composite_formula_tokens ||
      taskData.compositeTokens ||
      '[]'

    let parsedTokens = []
    try {
      const parsed =
        typeof rawTokens === 'string' && rawTokens.trim()
          ? JSON.parse(rawTokens)
          : Array.isArray(rawTokens)
            ? rawTokens
            : []
      parsedTokens = Array.isArray(parsed) ? parsed : []
    } catch (e) {
      parsedTokens = []
    }

    if (taskData.compositeFormulaDisplay || taskData.composite_formula_display || taskData.symbol) {
      dependencies.compositeFormulaInput.value = dependencies.alertNormalizeCompositeFormulaDisplay(
        taskData.compositeFormulaDisplay || taskData.composite_formula_display || taskData.symbol,
      )
    } else {
      dependencies.compositeFormulaInput.value = dependencies.alertNormalizeCompositeFormulaDisplay(
        parsedTokens
          .map((token) => {
            const tokenType = String(token?.type || '')
              .trim()
              .toUpperCase()
            if (tokenType === 'REF') {
              const taskId = String(token?.taskId || token?.task_id || '').trim()
              if (!taskId) return ''
              return `[${dependencies.alertResolveCompositeMeta(taskId).shortId}]`
            }
            if (tokenType === 'OP' || tokenType === 'TEXT') {
              return String(token?.value || '')
            }
            return ''
          })
          .join(''),
      )
    }

    dependencies.compositeFormulaCursorPos.value = dependencies.compositeFormulaInput.value.length
    dependencies.alertSetCompositeHoveredAlert('')
    dependencies.compositeFormulaConfirmed.value = !!dependencies.compositeFormulaInput.value
  }

  const alertHandleCompositeEditorKeydown = (event) => {
    if (!dependencies.alertIsCompositeMode.value || dependencies.isLocked('compositeFormulaInput'))
      return
    if ((event.ctrlKey || event.metaKey) && String(event.key || '').toLowerCase() === 'a') {
      return
    }
    if (event.key === 'Enter') {
      event.preventDefault()
      dependencies.alertConfirmCompositeFormula()
      return
    }
    if (event.key === 'Escape') {
      dependencies.alertSetCompositeHoveredAlert('')
    }
  }

  const alertHandleCompositeTab = (event) => {
    if (!dependencies.alertIsCompositeMode.value || dependencies.isLocked('compositeFormulaInput'))
      return
    const input = event?.target || dependencies.compositeFormulaInputRef.value
    if (!input) return
    const pos = Number(input.selectionStart ?? 0)
    const val = String(dependencies.compositeFormulaInput.value || '')
    const charBefore = pos > 0 ? val.charAt(pos - 1) : ''
    const shouldInsertBracket =
      pos === 0 || dependencies.alertCompositeSupportedOperators.value.includes(charBefore)

    const suggestion = dependencies.alertGetCompositeSuggestionData({
      text: val,
      cursorPos: pos,
    })
    if (suggestion) {
      event.preventDefault()
      const nextText = val.slice(0, pos) + suggestion.suffix + ']' + val.slice(pos)
      dependencies.compositeFormulaInput.value = nextText
      dependencies.compositeFormulaConfirmed.value = false
      nextTick(() => {
        const targetInput = dependencies.compositeFormulaInputRef.value
        if (!targetInput) return
        const nextPos = pos + suggestion.suffix.length + 1
        targetInput.focus()
        targetInput.setSelectionRange(nextPos, nextPos)
        dependencies.compositeFormulaCursorPos.value = nextPos
        dependencies.alertSetCompositeHoveredAlert(
          dependencies.alertResolveCompositeActiveRefTaskId(),
        )
      })
      return
    }

    if (!shouldInsertBracket) return
    event.preventDefault()
    dependencies.alertInsertCompositeBracket()
  }
  return {
    alertNormalizeCompositeArithmeticExpressionForEval,
    alertValidateCompositeFormula,
    alertRestoreCompositeFormulaInputFromPresetData,
    alertHandleCompositeEditorKeydown,
    alertHandleCompositeTab,
  }
}

export function useCompositeFormulaConfirm(dependencies) {
  const alertConfirmCompositeFormula = () => {
    const errMsg = dependencies.alertValidateCompositeFormula()
    if (errMsg) {
      alert(errMsg)
      return
    }
    dependencies.compositeFormulaConfirmed.value = true
  }
  return { alertConfirmCompositeFormula }
}
