import { tGlobal } from '@/i18n'
import { fmtPrice, genWaitTriggerHtml } from '@/components/tasks/taskDisplayFormatters'
import {
  buildHighlightedActualTargetQtyLine,
  buildProgressHtml,
  buildFilledProgressTitle,
  buildProgressAccentValueHtml,
  buildProgressMissingValueHtml,
  formatProgressPrice,
  getTaskQuantityUnit,
  readPositiveProgressValue,
} from './TaskCard_Detail_ProgressCommon.helpers'
import {
  buildPmWaitTriggerHtml,
  formatPmCentsText,
  isPredictionMarketTask,
} from './TaskCard_Detail_PM.helpers'

const WICK_TERMINAL_STATUSES = new Set(['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'])

const getWickStatusCode = (status) => String(status || '').trim().toUpperCase()

const getWickPhase = (stats, stepKey) => {
  const phase = Number(stepKey === 'S1' ? stats.s1_phase : stats.s2_phase)
  return Number.isFinite(phase) && phase > 0 ? phase : 1
}

const getWickProgressSteps = (stats, stepKey) => {
  const steps = stepKey === 'S1' ? stats.s1_progress_steps : stats.s2_progress_steps
  return Array.isArray(steps) ? steps : []
}

const getWickPathLabel = (step, stepKey) =>
  (step?.path || (stepKey === 'S1' ? 'EXIT' : 'ENTRY')) === 'EXIT'
    ? tGlobal('ui.task_card.text.progress_wick_exit_order')
    : tGlobal('ui.task_card.text.progress_wick_entry_order')

const getWickOperationLabel = (step) =>
  step?.operation === 'OPEN'
    ? tGlobal('ui.task_card.text.progress_wick_open')
    : tGlobal('ui.task_card.text.progress_wick_close')

const getWickFillStateLabel = (step) => {
  const state = String(step?.state || '').trim().toUpperCase()
  if (state === 'FULL') return tGlobal('ui.task_card.text.progress_title_full_fill')
  if (state === 'PARTIAL') return tGlobal('ui.task_card.text.progress_title_partial_fill')
  return tGlobal('ui.task_card.text.progress_wick_no_fill')
}

const formatWickProgressPrice = (isPmTask, value) =>
  isPmTask ? formatPmCentsText(value, { allowZero: false }) : formatProgressPrice(value)

const buildWickActualOrderPriceLine = (isPmTask, actualPrice, orderPrice) =>
  tGlobal('ui.task_card.text.progress_wick_actual_avg_price_param0_order_price_param1', {
    p0: buildProgressAccentValueHtml(formatWickProgressPrice(isPmTask, actualPrice)),
    p1: buildProgressMissingValueHtml(formatWickProgressPrice(isPmTask, orderPrice)),
  })

const getWickTerminalProgress = (task, stepKey) => {
  const stats = task?.realtime_stats || {}
  const steps = getWickProgressSteps(stats, stepKey).filter((step) => Number(step?.phase_idx) > 0)
  if (!steps.length) {
    return buildProgressHtml(
      buildWickActualOrderPriceLine(isPredictionMarketTask(task), null, null),
      buildHighlightedActualTargetQtyLine(null, null, getTaskQuantityUnit(task)),
    )
  }

  const unit = getTaskQuantityUnit(task)
  const isPmTask = isPredictionMarketTask(task)
  const groupIdx = stepKey === 'S1' ? 1 : 2
  const lines = []
  steps.forEach((step) => {
    const phaseIdx = Number(step.phase_idx)
    const avgPrice = readPositiveProgressValue(step.avg_price)
    const orderPrice = readPositiveProgressValue(step.order_price)
    const actualQty = readPositiveProgressValue(step.actual_qty)
    const targetQty = readPositiveProgressValue(step.target_qty)
    lines.push(
      buildFilledProgressTitle(
        tGlobal('ui.task_card.text.progress_wick_step_title_param0_param1_param2_param3', {
          p0: `${groupIdx}.${Number.isFinite(phaseIdx) && phaseIdx > 0 ? phaseIdx : 1}`,
          p1: getWickPathLabel(step, stepKey),
          p2: getWickOperationLabel(step),
          p3: getWickFillStateLabel(step),
        }),
        avgPrice,
        actualQty,
      ),
      buildWickActualOrderPriceLine(isPmTask, avgPrice, orderPrice),
      buildHighlightedActualTargetQtyLine(actualQty, targetQty, unit),
    )
  })
  return buildProgressHtml(...lines)
}

export const getWickIntent = (p) => {
  if (!p) return '--'
  const isDown = p.scenario === 'DIP' || p.scenario === 'DOWN'
  const cGreen = 'var(--accent-green)'
  const cRed = 'var(--accent-red)'

  const genStepHtml = (stepKey, isRebound) => {
    if (isDown) {
      if (stepKey === 'S1') {
        return isRebound
          ? tGlobal('ui.formatters.text.is_rebound', { p0: cRed })
          : tGlobal('ui.formatters.text.pin_open', { p0: cGreen })
      } else {
        return isRebound
          ? tGlobal('ui.formatters.text.is_rebound_2', { p0: cRed })
          : tGlobal('ui.formatters.text.needles_opened', { p0: cGreen })
      }
    } else {
      if (stepKey === 'S1') {
        return isRebound
          ? tGlobal('ui.formatters.text.is_rebound_3', { p0: cGreen })
          : tGlobal('ui.formatters.text.pinduoduo', { p0: cRed })
      } else {
        return isRebound
          ? tGlobal('ui.formatters.text.is_rebound_4', { p0: cGreen })
          : tGlobal('ui.formatters.text.connect_pin_open', { p0: cRed })
      }
    }
  }

  const parts = []
  if (p.s1_enable) {
    let s1 = genStepHtml('S1', false)
    if (p.s1_rb_enable) s1 += ` -> ${genStepHtml('S1', true)}`
    parts.push(s1)
  } else {
    parts.push('<span style="color:#666; text-decoration:line-through">--</span>')
  }

  if (p.s2_enable) {
    let s2 = genStepHtml('S2', false)
    if (p.s2_rb_enable) s2 += ` -> ${genStepHtml('S2', true)}`
    parts.push(s2)
  } else {
    parts.push('<span style="color:#666; text-decoration:line-through">--</span>')
  }

  if (parts.length === 0) return tGlobal('ui.formatters.text.not_enabled')
  return parts.join(' <span style="opacity:0.3">|</span> ')
}

export const getWickValue = (p) => {
  if (!p) return '--'
  const isDown = p.scenario === 'DIP' || p.scenario === 'DOWN'
  const cGreen = 'var(--accent-green)'
  const cRed = 'var(--accent-red)'

  const s1Enable = p.s1_enable
  const s1Rebound = p.s1_rb_enable
  const s2Enable = p.s2_enable
  const s2Rebound = p.s2_rb_enable

  const unit = p.orderMode === 'BY_QUOTE' ? 'U' : p.symbol?.split('-')[0] || ''
  const unitHtml = `<span style="color:#888">(${unit})</span>`

  const genValHtml = (stepKey, isRebound) => {
    let val = 0
    if (stepKey === 'S1') {
      val = isRebound ? p.s1_rb_amount : p.s1_amount
    } else {
      val = isRebound ? p.s2_rb_amount : p.s2_amount
    }
    const valStr = parseFloat(val || 0).toString()

    if (isDown) {
      if (stepKey === 'S1') {
        return `<span style="color:${isRebound ? cRed : cGreen}">${valStr}</span>`
      } else {
        return `<span style="color:${isRebound ? cRed : cGreen}">${valStr}</span>`
      }
    } else {
      if (stepKey === 'S1') {
        return `<span style="color:${isRebound ? cGreen : cRed}">${valStr}</span>`
      } else {
        return `<span style="color:${isRebound ? cGreen : cRed}">${valStr}</span>`
      }
    }
  }

  let html = ''

  if (s1Enable) {
    if (s1Rebound) {
      html += `${genValHtml('S1', false)} -> ${genValHtml('S1', true)}`
    } else {
      html += genValHtml('S1', false)
    }
  } else {
    html += `<span style="color:#666; text-decoration:line-through">--</span>`
  }

  html += ' <span style="opacity:0.3">|</span> '

  if (s2Enable) {
    if (s2Rebound) {
      html += `${genValHtml('S2', false)} -> ${genValHtml('S2', true)}`
    } else {
      html += genValHtml('S2', false)
    }
  } else {
    html += `<span style="color:#666; text-decoration:line-through">--</span>`
  }

  return html + ' ' + unitHtml
}

export const getWickStatus = (t, stepKey) => {
  const p = t.params || {}
  const s = t.realtime_stats || {}
  const status = getWickStatusCode(t.status)
  const isPmTask = isPredictionMarketTask(t)

  const isS1 = stepKey === 'S1'
  const enabled = isS1 ? p.s1_enable : p.s2_enable

  if (!enabled) return tGlobal('ui.formatters.text.slash_0_no_tasks')

  const hasRebound = isS1 ? p.s1_rb_enable : p.s2_rb_enable
  const totalSteps = hasRebound ? 2 : 1

  if (WICK_TERMINAL_STATUSES.has(status)) {
    return getWickTerminalProgress(t, stepKey)
  }

  const phase = getWickPhase(s, stepKey)
  const currentStep = Math.min(Math.max(phase - 1, 0), totalSteps)

  const prefix = `(${currentStep}/${totalSteps})`

  if (status === 'WAITING' && parseFloat(p.triggerPrice) > 0) {
    const cond = p.triggerCondition || '>='
    return isPmTask
      ? buildPmWaitTriggerHtml(cond, p.triggerPrice, s.current_price)
      : genWaitTriggerHtml(cond, p.triggerPrice, s.current_price)
  }

  if (currentStep >= totalSteps) {
    return `${prefix} ${tGlobal('ui.formatters.text.completed')}`
  }

  const targetKey = isS1 ? 's1_target' : 's2_target'
  const targetP = s[targetKey]
  const currentP = s.current_price

  let priceLine = prefix
  if (targetP && currentP) {
    const tStr = formatWickProgressPrice(isPmTask, targetP)
    const cStr = formatWickProgressPrice(isPmTask, currentP)

    const hasOrder = isS1 ? s.s1_has_order : s.s2_has_order
    const tColor = hasOrder ? 'var(--accent-gold)' : '#fff'
    const priceLineKey =
      currentStep > 0
        ? 'ui.task_card.text.progress_wick_order_price_param0_param1_param2'
        : 'ui.task_card.text.progress_wick_pin_price_param0_param1_param2'
    const priceLineText = tGlobal(priceLineKey, {
      p0: tColor,
      p1: tStr,
      p2: cStr,
    })
    priceLine += priceLineText
  } else {
    priceLine += tGlobal('ui.formatters.text.waiting_for_data')
  }

  let detailLine = ''

  if (currentStep === 0) {
    const rsiTf = isS1 ? p.s1_rsi_tf : p.s2_rsi_tf

    if (rsiTf !== 'NONE') {
      const rsiVal = isS1 ? s.rsi_s1 : s.rsi_s2
      const rsiLimit = isS1 ? p.s1_rsi_val : p.s2_rsi_val
      const isDown = p.scenario === 'DIP' || p.scenario === 'DOWN'
      const op = isDown ? '≤' : '≥'
      const curRsiStr =
        rsiVal !== null && rsiVal !== undefined ? rsiVal.toFixed(2) : '...'

      detailLine = tGlobal('ui.formatters.text.detail_line', {
        p0: rsiTf,
        p1: op,
        p2: rsiLimit,
        p3: curRsiStr,
      })
    } else {
      detailLine = tGlobal('ui.formatters.text.detail_line_2')
    }

    const hasOrder = isS1 ? s.s1_has_order : s.s2_has_order
    let badge = ''

    if (!hasOrder) {
      badge = tGlobal('ui.formatters.text.badge')
    } else {
      badge = tGlobal('ui.formatters.text.badge_2')
    }

    detailLine = badge + detailLine
  } else {
    detailLine = tGlobal('ui.task_card.text.progress_wick_rebound_order_pending')
  }

  return `${priceLine}<div class="task-subtext" style="margin-top:2px">${detailLine}</div>`
}
