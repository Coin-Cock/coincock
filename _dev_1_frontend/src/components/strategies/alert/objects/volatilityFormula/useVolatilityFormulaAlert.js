import { tGlobal } from '@/i18n'
import { ref, nextTick, computed } from 'vue'
import { getSuggestedSymbolByPrefix } from '@/utils/symbolHistory'

export function useVolatilityFormulaState() {
  const volatilityFormulaInput = ref('')
  const volatilityFormulaConfirmed = ref(false)
  return { volatilityFormulaInput, volatilityFormulaConfirmed }
}

export function useVolatilityFormulaHelp() {
  const alertVolatilityFormulaPlaceholder = computed(() =>
    tGlobal('strategy.strategy_alert.text.volatility_formula_example'),
  )
  const alertVolatilityFormulaTooltipExamples = computed(() => [
    {
      formula: '([BTC]+[ETH])/[SOL]',
      desc: tGlobal('strategy.strategy_alert.tooltip.volatility_formula_example_desc_1'),
    },
    {
      formula: '([BTC]-[ETH])*[DOGE]',
      desc: tGlobal('strategy.strategy_alert.tooltip.volatility_formula_example_desc_2'),
    },
    {
      formula: '([BTC]/[ETH])^2',
      desc: tGlobal('strategy.strategy_alert.tooltip.volatility_formula_example_desc_3'),
    },
  ])
  return { alertVolatilityFormulaPlaceholder, alertVolatilityFormulaTooltipExamples }
}

export function useVolatilityFormulaUnits(dependencies) {
  const alertVolatilityFormulaQuoteCurrency = computed(() =>
    dependencies.selectedExchangeId.value === 'hyperliquid' ? 'USDC' : 'USDT',
  )
  const alertVolatilityFormulaUnitText = computed(() =>
    tGlobal('strategy.strategy_alert.text.unit_param0', {
      p0: alertVolatilityFormulaQuoteCurrency.value,
    }),
  )
  return { alertVolatilityFormulaQuoteCurrency, alertVolatilityFormulaUnitText }
}

export function useVolatilityFormulaEditor(dependencies) {
  const volatilityFormulaCursorPos = ref(0)

  const alertUpdateVolatilityFormulaCursor = (e) => {
    if (e.target) {
      volatilityFormulaCursorPos.value = e.target.selectionStart
    }
  }

  const alertHandleVolatilityFormulaInput = (e) => {
    const input = e.target
    const start = input.selectionStart
    let val = input.value

    //  字符白名单过滤：只允许字母、数字、运算符、方括号、小数点、空格
    // 允许: a-z A-Z 0-9 + - * / ^ ( ) [ ] . 空格
    val = val.replace(/[^a-zA-Z0-9+\-*/^()[\].\s]/g, '')

    const upper = val.toUpperCase()

    if (input.value !== upper) {
      dependencies.volatilityFormulaInput.value = upper
      nextTick(() => {
        // 计算新光标位置（考虑到可能删除了非法字符）
        const newPos = Math.min(start, upper.length)
        input.setSelectionRange(newPos, newPos)
        volatilityFormulaCursorPos.value = newPos
      })
    } else {
      dependencies.volatilityFormulaInput.value = val
      volatilityFormulaCursorPos.value = start
    }
  }

  const alertGetVolatilityFormulaSuggestionData = () => {
    if (dependencies.alertMode.value !== 'VOLATILITY_FORMULA') return null
    const val = dependencies.volatilityFormulaInput.value
    const pos = volatilityFormulaCursorPos.value
    const textBefore = val.slice(0, pos)
    const lastOpen = textBefore.lastIndexOf('[')
    const lastClose = textBefore.lastIndexOf(']')
    if (lastOpen === -1 || lastClose > lastOpen) return null
    const partial = textBefore.slice(lastOpen + 1).toUpperCase()
    if (!partial) return null
    const matchedSymbol = getSuggestedSymbolByPrefix(
      dependencies.props.symbolHistory || [],
      partial,
    )
    if (matchedSymbol) {
      const cleanSymbol = matchedSymbol.split('/')[0]
      if (cleanSymbol.length <= partial.length) return null
      const suffix = cleanSymbol.slice(partial.length)
      return { suffix, cleanSymbol }
    }
    return null
  }

  const volatilityFormulaGhostInput = computed(() => {
    const suggestion = alertGetVolatilityFormulaSuggestionData()
    if (!suggestion) return ''
    const val = dependencies.volatilityFormulaInput.value
    const pos = volatilityFormulaCursorPos.value
    return val.slice(0, pos) + suggestion.suffix + ']' + val.slice(pos)
  })

  const alertHandleVolatilityFormulaTab = (e) => {
    const val = dependencies.volatilityFormulaInput.value
    const pos = volatilityFormulaCursorPos.value
    const charBefore = pos > 0 ? val.charAt(pos - 1) : ''
    if (pos === 0 || ['+', '-', '*', '/', '^', '(', ')'].includes(charBefore)) {
      const newVal = val.slice(0, pos) + '[' + val.slice(pos)
      dependencies.volatilityFormulaInput.value = newVal
      nextTick(() => {
        const input = dependencies.volatilityFormulaInputRef.value
        input.setSelectionRange(pos + 1, pos + 1)
        volatilityFormulaCursorPos.value = pos + 1
      })
      dependencies.alertTriggerFromTabCompletion()
      return
    }
    const suggestion = alertGetVolatilityFormulaSuggestionData()
    if (suggestion) {
      const addedText = suggestion.suffix + ']'
      const newVal = val.slice(0, pos) + addedText + val.slice(pos)
      dependencies.volatilityFormulaInput.value = newVal
      nextTick(() => {
        const input = dependencies.volatilityFormulaInputRef.value
        if (input) {
          const newPos = pos + addedText.length
          input.setSelectionRange(newPos, newPos)
          volatilityFormulaCursorPos.value = newPos
        }
      })
      dependencies.alertTriggerFromTabCompletion()
    }
  }
  return {
    volatilityFormulaCursorPos,
    alertUpdateVolatilityFormulaCursor,
    alertHandleVolatilityFormulaInput,
    alertGetVolatilityFormulaSuggestionData,
    volatilityFormulaGhostInput,
    alertHandleVolatilityFormulaTab,
  }
}

export function useVolatilityFormulaRestore(dependencies) {
  const alertExtractVolatilityFormulaSymbols = (formulaText) => {
    const symbols = new Set()
    const text = String(formulaText || '')
    const regex = /\[([a-zA-Z0-9]+)\]/g
    let match
    while ((match = regex.exec(text)) !== null) {
      const sym = String(match[1] || '')
        .trim()
        .toUpperCase()
      if (sym) symbols.add(sym)
    }
    return symbols
  }

  const alertResetVolatilityFormulaState = () => {
    dependencies.volatilityFormulaInput.value = ''
    dependencies.volatilityFormulaCursorPos.value = 0
    dependencies.volatilityFormulaConfirmed.value = false
  }
  return { alertExtractVolatilityFormulaSymbols, alertResetVolatilityFormulaState }
}

export function useVolatilityFormulaPreset(dependencies) {
  const alertRestoreVolatilityFormulaInputFromPresetData = (taskData) => {
    dependencies.volatilityFormulaInput.value =
      typeof taskData?.symbol === 'string' ? String(taskData.symbol || '') : ''
    dependencies.volatilityFormulaCursorPos.value = dependencies.volatilityFormulaInput.value.length
    dependencies.volatilityFormulaConfirmed.value = !!dependencies.volatilityFormulaInput.value
  }
  return { alertRestoreVolatilityFormulaInputFromPresetData }
}

export function useVolatilityFormulaKeyboard(dependencies) {
  const alertInsertVolatilityFormulaSymbolBlock = () => {
    const input = dependencies.volatilityFormulaInputRef.value
    if (!input) return
    const start = input.selectionStart
    const end = input.selectionEnd
    const text = dependencies.volatilityFormulaInput.value
    const newText = text.substring(0, start) + '[]' + text.substring(end)
    dependencies.volatilityFormulaInput.value = newText
    dependencies.volatilityFormulaConfirmed.value = false
    nextTick(() => {
      input.focus()
      input.setSelectionRange(start + 1, start + 1)
      dependencies.volatilityFormulaCursorPos.value = start + 1
    })
  }

  const alertHandleVolatilityFormulaKeydown = (e) => {
    dependencies.volatilityFormulaConfirmed.value = false
    if (e.key === 'Enter') {
      const input = e.target
      const pos = input.selectionStart
      const text = dependencies.volatilityFormulaInput.value
      if (text[pos] === ']') {
        e.preventDefault()
        input.setSelectionRange(pos + 1, pos + 1)
        dependencies.alertUpdateVolatilityFormulaCursor(e)
      } else {
        dependencies.alertConfirmVolatilityFormula()
      }
    }
  }
  return { alertInsertVolatilityFormulaSymbolBlock, alertHandleVolatilityFormulaKeydown }
}

export function useVolatilityFormulaConfirm(dependencies) {
  const alertConfirmVolatilityFormula = () => {
    if (!dependencies.volatilityFormulaInput.value) return
    dependencies.volatilityFormulaConfirmed.value = true
    dependencies.alertManualRefresh()
  }
  return { alertConfirmVolatilityFormula }
}
