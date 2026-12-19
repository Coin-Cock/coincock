import { tGlobal } from '@/i18n'
import { nextTick, computed } from 'vue'
import { dispatchAlertTaskHighlight } from '@/utils/alertTaskHighlight'
import {
  buildCompositeShortIdLookup,
  normalizeCompositeFormulaDisplay,
  parseCompositeFormulaInput,
} from '@/components/strategies/alert/alertCompositeFormula'

export function useCompositeFormulaParser(dependencies) {
  const alertNormalizeCompositeFormulaDisplay = normalizeCompositeFormulaDisplay

  const alertBuildCompositeShortIdLookup = () => {
    return buildCompositeShortIdLookup(dependencies.compositeAlertMetaMap.value || {})
  }

  const alertParseCompositeFormulaInput = (rawValue = dependencies.compositeFormulaInput.value) => {
    const { lookup } = alertBuildCompositeShortIdLookup()
    return parseCompositeFormulaInput(rawValue, {
      lookup,
      unavailableMessage: (shortId) =>
        tGlobal('strategy.strategy_alert.dialog.composite_alert_unavailable', {
          p0: shortId,
        }),
    })
  }

  const compositeFormulaGhostInput = computed(() => {
    const suggestion = alertGetCompositeSuggestionData()
    if (!suggestion) return ''
    const text = String(dependencies.compositeFormulaInput.value || '')
    const pos = Math.max(
      0,
      Math.min(Number(dependencies.compositeFormulaCursorPos.value || 0), text.length),
    )
    return text.slice(0, pos) + suggestion.suffix + ']' + text.slice(pos)
  })

  const alertGetCompositeSuggestionData = ({
    text = dependencies.compositeFormulaInput.value,
    cursorPos = dependencies.compositeFormulaCursorPos.value,
  } = {}) => {
    if (!dependencies.alertIsCompositeMode.value) return null
    const normalizedText = String(text || '')
    const pos = Math.max(0, Math.min(Number(cursorPos || 0), normalizedText.length))
    const textBefore = normalizedText.slice(0, pos)
    const lastOpen = textBefore.lastIndexOf('[')
    const lastClose = textBefore.lastIndexOf(']')
    if (lastOpen === -1 || lastClose > lastOpen) return null
    const partial = textBefore.slice(lastOpen + 1)
    if (!/^[A-Za-z0-9]*$/.test(partial)) return null

    const matched = dependencies.compositeAvailableAlerts.value.find((item) =>
      String(item?.shortId || '')
        .trim()
        .toLowerCase()
        .startsWith(partial.toLowerCase()),
    )
    if (!matched) return null
    const fullShortId = String(matched.shortId || '').trim()
    if (fullShortId.length <= partial.length) return null
    return {
      suffix: fullShortId.slice(partial.length),
      fullShortId,
    }
  }

  const alertResolveCompositeActiveRefTaskId = () => {
    const text = String(dependencies.compositeFormulaInput.value || '')
    const pos = dependencies.compositeFormulaCursorPos.value
    const regex = /\[([0-9a-z]{5})\]/g
    let match
    while ((match = regex.exec(text)) !== null) {
      const start = match.index
      const end = start + match[0].length
      if (pos >= start && pos <= end) {
        const shortId = String(match[1] || '')
          .trim()
          .toLowerCase()
        const meta = Object.values(dependencies.compositeAlertMetaMap.value || {}).find(
          (item) =>
            String(item?.shortId || '')
              .trim()
              .toLowerCase() === shortId,
        )
        return String(meta?.taskId || '').trim()
      }
    }
    return ''
  }

  const alertCompositeTokenPayload = () => {
    const parsed = alertParseCompositeFormulaInput()
    return parsed.error ? [] : parsed.tokens
  }

  const alertCompositeUniqueRefsPayload = () => {
    const parsed = alertParseCompositeFormulaInput()
    if (parsed.error) return []

    return parsed.refs.map((taskId) => {
      const meta = dependencies.alertResolveCompositeMeta(taskId)
      return {
        taskId: meta.taskId,
        shortId: meta.shortId,
        label: meta.label,
        planId: meta.planId,
      }
    })
  }

  const alertBuildCompositeDisplayFormula = () =>
    alertNormalizeCompositeFormulaDisplay(dependencies.compositeFormulaInput.value)
  return {
    alertNormalizeCompositeFormulaDisplay,
    alertBuildCompositeShortIdLookup,
    alertParseCompositeFormulaInput,
    compositeFormulaGhostInput,
    alertGetCompositeSuggestionData,
    alertResolveCompositeActiveRefTaskId,
    alertCompositeTokenPayload,
    alertCompositeUniqueRefsPayload,
    alertBuildCompositeDisplayFormula,
  }
}

export function useCompositeFormulaEditor(dependencies) {
  const alertResetCompositeFormulaState = () => {
    dependencies.compositeFormulaInput.value = ''
    dependencies.compositeFormulaCursorPos.value = 0
    alertSetCompositeHoveredAlert('')
    dependencies.compositeFormulaConfirmed.value = false
  }

  const alertInsertCompositeTextAtCursor = (insertedText) => {
    const input = dependencies.compositeFormulaInputRef.value
    const rawText = String(dependencies.compositeFormulaInput.value || '')
    const isFocused = typeof document !== 'undefined' && document.activeElement === input
    const selectionStart = Number(
      isFocused
        ? (input?.selectionStart ?? dependencies.compositeFormulaCursorPos.value)
        : dependencies.compositeFormulaCursorPos.value,
    )
    const selectionEnd = Number(
      isFocused
        ? (input?.selectionEnd ?? dependencies.compositeFormulaCursorPos.value)
        : dependencies.compositeFormulaCursorPos.value,
    )
    const nextText = rawText.slice(0, selectionStart) + insertedText + rawText.slice(selectionEnd)
    dependencies.compositeFormulaInput.value = nextText
    dependencies.compositeFormulaCursorPos.value = selectionStart + insertedText.length
    dependencies.compositeFormulaConfirmed.value = false
    nextTick(() => {
      if (!input) return
      const nextCursor = selectionStart + insertedText.length
      input.focus()
      input.setSelectionRange(nextCursor, nextCursor)
    })
  }

  const alertUpdateCompositeInputCursor = (event) => {
    const input = event?.target || dependencies.compositeFormulaInputRef.value
    if (!input) return
    dependencies.compositeFormulaCursorPos.value = Number(
      input.selectionStart ?? dependencies.compositeFormulaCursorPos.value,
    )
    alertSetCompositeHoveredAlert(dependencies.alertResolveCompositeActiveRefTaskId())
  }

  const alertHandleCompositeInput = (event) => {
    const input = event?.target
    if (!input) return
    const start = Number(input.selectionStart ?? 0)
    const rawValue = dependencies.alertNormalizeCompositeFormulaDisplay(input.value || '')
    const pattern = dependencies.alertIsCompositeLogicMode.value
      ? /[^a-zA-Z0-9&|!()[\]\s]/g
      : /[^a-zA-Z0-9+\-*/^|()[\].\s]/g
    const normalizedValue = rawValue.replace(pattern, '').toLowerCase()
    if (normalizedValue !== rawValue) {
      dependencies.compositeFormulaInput.value = normalizedValue
      nextTick(() => {
        const targetInput = dependencies.compositeFormulaInputRef.value
        if (!targetInput) return
        const nextPos = Math.min(start, normalizedValue.length)
        targetInput.setSelectionRange(nextPos, nextPos)
        dependencies.compositeFormulaCursorPos.value = nextPos
        alertSetCompositeHoveredAlert(dependencies.alertResolveCompositeActiveRefTaskId())
      })
    } else {
      dependencies.compositeFormulaInput.value = normalizedValue
      dependencies.compositeFormulaCursorPos.value = start
      alertSetCompositeHoveredAlert(dependencies.alertResolveCompositeActiveRefTaskId())
    }
    dependencies.compositeFormulaConfirmed.value = false
  }

  const alertInsertCompositeBracket = () => {
    const input = dependencies.compositeFormulaInputRef.value
    if (!input) return
    const rawText = String(dependencies.compositeFormulaInput.value || '')
    const start = Number(input.selectionStart ?? dependencies.compositeFormulaCursorPos.value)
    const end = Number(input.selectionEnd ?? dependencies.compositeFormulaCursorPos.value)
    const nextText = rawText.slice(0, start) + '[' + rawText.slice(end)
    dependencies.compositeFormulaInput.value = nextText
    dependencies.compositeFormulaConfirmed.value = false
    nextTick(() => {
      const targetInput = dependencies.compositeFormulaInputRef.value
      if (!targetInput) return
      targetInput.focus()
      targetInput.setSelectionRange(start + 1, start + 1)
      dependencies.compositeFormulaCursorPos.value = start + 1
    })
  }

  const alertHandleCompositeAddAlert = (taskId) => {
    if (dependencies.isLocked('compositeFormulaInput')) return
    const normalizedTaskId = String(taskId || '').trim()
    if (!normalizedTaskId) return
    const meta = dependencies.alertResolveCompositeMeta(normalizedTaskId)
    alertInsertCompositeTextAtCursor(`[${meta.shortId || '--'}]`)
  }

  const alertSetCompositeHoveredAlert = (taskId = '') => {
    const normalizedTaskId = String(taskId || '').trim()
    if (dependencies.compositeHoveredAlertId.value === normalizedTaskId) return
    dependencies.compositeHoveredAlertId.value = normalizedTaskId
    dispatchAlertTaskHighlight(normalizedTaskId)
  }
  return {
    alertResetCompositeFormulaState,
    alertInsertCompositeTextAtCursor,
    alertUpdateCompositeInputCursor,
    alertHandleCompositeInput,
    alertInsertCompositeBracket,
    alertHandleCompositeAddAlert,
    alertSetCompositeHoveredAlert,
  }
}
