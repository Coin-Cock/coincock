import { tGlobal } from '@/i18n'
import { fmtPrice, fmtQty } from '@/components/tasks/taskDisplayFormatters'

export const getTaskQuantityUnit = (task, fallback = '') => {
  const symbol = String(task?.params?.symbol || task?.symbol || '').trim()
  if (!symbol) return fallback || tGlobal('ui.formatters.text.unit')
  const base = symbol.split(/[/:_-]/)[0]?.trim()
  return base || symbol || fallback || tGlobal('ui.formatters.text.unit')
}

export const buildProgressHtml = (...lines) => lines.filter(Boolean).join('<br>')

export const escapeProgressText = (value) => String(value ?? '').replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[char])

export const buildProgressAccentValueHtml = (value) =>
  `<span style="color:var(--accent-gold);font-weight:700">${value}</span>`

const keepProgressValue = (value) => value

export const getTerminalFillTitle = (status) => {
  if (status === 'COMPLETED') return tGlobal('ui.task_card.text.progress_title_full_fill')
  if (status === 'PARTIAL') return tGlobal('ui.task_card.text.progress_title_partial_fill')
  return tGlobal(status === 'CANCELLED' ? 'ui.formatters.text.cancelled' : 'ui.formatters.text.failed')
}

const normalizeProgressValue = (value) => {
  if (value === null || value === undefined) return null
  if (typeof value === 'string' && value.trim() === '') return null
  const numericValue = Number(value)
  return Number.isFinite(numericValue) && numericValue > 0 ? value : null
}

export const readPositiveProgressValue = (...values) => {
  for (const value of values) {
    const normalizedValue = normalizeProgressValue(value)
    if (normalizedValue !== null) return normalizedValue
  }
  return null
}

export const buildFilledProgressTitle = (title, actualPrice, filledQty) => {
  const price = normalizeProgressValue(actualPrice)
  const qty = normalizeProgressValue(filledQty)
  const amount = price === null || qty === null ? NaN : Number(price) * Number(qty)
  const amountText = tGlobal('ui.task_card.text.progress_filled_value_param0', {
    p0: Number.isFinite(amount)
      ? (Math.round((amount + Number.EPSILON) * 100) / 100).toFixed(2)
      : '--',
  })
  return `${title} <span style="color:var(--text-secondary);font-size:inherit;font-weight:normal">${amountText}</span>`
}

export const formatProgressPrice = (value) => fmtPrice(normalizeProgressValue(value))

export const formatProgressQty = (value) => fmtQty(normalizeProgressValue(value))

export const buildProgressMissingValueHtml = (value) =>
  value === '--' ? buildProgressAccentValueHtml(value) : value

const formatPrimaryProgressValue = (value, formatValue = keepProgressValue) => {
  const formattedValue = formatValue(value)
  return value === '--' && formattedValue === value
    ? buildProgressAccentValueHtml(value)
    : formattedValue
}

const buildActualTargetPriceLineWithValue = (
  actualPrice,
  targetPrice,
  formatActualValue = keepProgressValue,
) =>
  tGlobal('ui.task_card.text.progress_line_actual_avg_price_param0_target_param1', {
    p0: formatPrimaryProgressValue(formatProgressPrice(actualPrice), formatActualValue),
    p1: buildProgressMissingValueHtml(formatProgressPrice(targetPrice)),
  })

export const buildActualTargetPriceLine = (actualPrice, targetPrice) =>
  buildActualTargetPriceLineWithValue(actualPrice, targetPrice)

export const buildHighlightedActualTargetPriceLine = (actualPrice, targetPrice) =>
  buildActualTargetPriceLineWithValue(actualPrice, targetPrice, buildProgressAccentValueHtml)

const buildActualOrderPriceLineWithValue = (
  actualPrice,
  orderPrice,
  formatActualValue = keepProgressValue,
) =>
  tGlobal('ui.task_card.text.progress_line_actual_avg_price_param0_order_price_param1', {
    p0: formatPrimaryProgressValue(formatProgressPrice(actualPrice), formatActualValue),
    p1: buildProgressMissingValueHtml(formatProgressPrice(orderPrice)),
  })

export const buildActualOrderPriceLine = (actualPrice, orderPrice) =>
  buildActualOrderPriceLineWithValue(actualPrice, orderPrice)

export const buildHighlightedActualOrderPriceLine = (actualPrice, orderPrice) =>
  buildActualOrderPriceLineWithValue(actualPrice, orderPrice, buildProgressAccentValueHtml)

const buildActualAvgPriceLineWithValue = (
  actualPrice,
  formatActualValue = keepProgressValue,
) =>
  tGlobal('ui.task_card.text.progress_line_actual_avg_price_param0', {
    p0: formatPrimaryProgressValue(formatProgressPrice(actualPrice), formatActualValue),
  })

export const buildActualAvgPriceLine = (actualPrice) =>
  buildActualAvgPriceLineWithValue(actualPrice)

export const buildHighlightedActualAvgPriceLine = (actualPrice) =>
  buildActualAvgPriceLineWithValue(actualPrice, buildProgressAccentValueHtml)

const buildTrackingActualTargetPriceLineWithValue = ({
  actualPrice,
  extremePrice,
  targetPrice,
  closeSide,
  trend,
  formatActualValue = keepProgressValue,
}) => {
  const extreme = buildProgressMissingValueHtml(formatProgressPrice(extremePrice))
  const target = buildProgressMissingValueHtml(formatProgressPrice(targetPrice))
  const actual = formatPrimaryProgressValue(formatProgressPrice(actualPrice), formatActualValue)
  if (trend === 'RISE_TO_TARGET') {
    return tGlobal(
      closeSide === 'LONG'
        ? 'ui.task_card.text.progress_line_actual_avg_price_param0_lowest_param1_target_rise_to_param2_close_long'
        : 'ui.task_card.text.progress_line_actual_avg_price_param0_lowest_param1_target_rise_to_param2_close_short',
      {
        p0: actual,
        p1: extreme,
        p2: target,
      },
    )
  }
  return tGlobal(
    closeSide === 'LONG'
      ? 'ui.task_card.text.progress_line_actual_avg_price_param0_highest_param1_target_fall_to_param2_close_long'
      : 'ui.task_card.text.progress_line_actual_avg_price_param0_highest_param1_target_fall_to_param2_close_short',
    {
      p0: actual,
      p1: extreme,
      p2: target,
    },
  )
}

export const buildTrackingActualTargetPriceLine = (args) =>
  buildTrackingActualTargetPriceLineWithValue(args)

export const buildHighlightedTrackingActualTargetPriceLine = (args) =>
  buildTrackingActualTargetPriceLineWithValue({
    ...args,
    formatActualValue: buildProgressAccentValueHtml,
  })

const buildActualTargetQtyLineWithValue = (
  actualQty,
  targetQty,
  unit,
  formatActualValue = keepProgressValue,
) =>
  tGlobal('ui.task_card.text.progress_line_filled_qty_param0_target_qty_param1_param2', {
    p0: formatPrimaryProgressValue(formatProgressQty(actualQty), formatActualValue),
    p1: buildProgressMissingValueHtml(formatProgressQty(targetQty)),
    p2: unit,
  })

export const buildActualTargetQtyLine = (actualQty, targetQty, unit) =>
  buildActualTargetQtyLineWithValue(actualQty, targetQty, unit)

export const buildHighlightedActualTargetQtyLine = (actualQty, targetQty, unit) =>
  buildActualTargetQtyLineWithValue(actualQty, targetQty, unit, buildProgressAccentValueHtml)

const buildActualTargetTotalQtyLineWithValue = (
  actualQty,
  targetQty,
  unit,
  formatActualValue = keepProgressValue,
) =>
  tGlobal('ui.task_card.text.progress_line_total_filled_qty_param0_target_qty_param1_param2', {
    p0: formatPrimaryProgressValue(formatProgressQty(actualQty), formatActualValue),
    p1: buildProgressMissingValueHtml(formatProgressQty(targetQty)),
    p2: unit,
  })

export const buildActualTargetTotalQtyLine = (actualQty, targetQty, unit) =>
  buildActualTargetTotalQtyLineWithValue(actualQty, targetQty, unit)

export const buildHighlightedActualTargetTotalQtyLine = (actualQty, targetQty, unit) =>
  buildActualTargetTotalQtyLineWithValue(
    actualQty,
    targetQty,
    unit,
    buildProgressAccentValueHtml,
  )

const buildActualTargetTotalValueLineWithValue = (
  actualValue,
  targetValue,
  unit,
  formatActualValue = keepProgressValue,
) =>
  tGlobal('ui.task_card.text.progress_line_total_filled_value_param0_target_value_param1_param2', {
    p0: formatPrimaryProgressValue(formatProgressQty(actualValue), formatActualValue),
    p1: buildProgressMissingValueHtml(formatProgressQty(targetValue)),
    p2: unit,
  })

export const buildHighlightedActualTargetTotalValueLine = (actualValue, targetValue, unit) =>
  buildActualTargetTotalValueLineWithValue(
    actualValue,
    targetValue,
    unit,
    buildProgressAccentValueHtml,
  )
