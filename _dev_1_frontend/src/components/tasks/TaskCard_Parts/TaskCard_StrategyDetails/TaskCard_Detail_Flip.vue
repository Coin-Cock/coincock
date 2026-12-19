<script setup>
import { computed } from 'vue'
import { fmtPrice, fmtQty, fmtVal, genWaitTriggerHtml } from '@/components/tasks/taskDisplayFormatters'
import { tGlobal } from '@/i18n'
import {
  readPositiveProgressValue, buildProgressHtml, buildFilledProgressTitle,
  buildHighlightedActualOrderPriceLine, buildHighlightedActualTargetQtyLine,
  getTaskQuantityUnit, getTerminalFillTitle, escapeProgressText,
} from './TaskCard_Detail_ProgressCommon.helpers'

const props = defineProps({ task: { type: Object, required: true } })
const fmt = (value) => fmtPrice(value)
const hasProgressValue = (value) => value !== null && value !== undefined
const fmtPercent = (value) => {
  const num = Number(value)
  if (!Number.isFinite(num)) return '--'
  return Number.isInteger(num) ? String(num) : String(num)
}
const fmtCondition = (value) => (String(value || '').trim() === '<=' ? '≤' : '≥')
const gold = (value) => `<span style="color: var(--accent-gold); font-weight: 600;">${value}</span>`
const getMethodLabel = (method, noneText) => {
  const map = {
    NONE: noneText,
    MARKET_MONITOR: tGlobal('ui.formatters.text.market_monitor_2'),
    CHASE_MONITOR: tGlobal('ui.formatters.text.chase_monitor_2'),
    MARKET_EXCHANGE: tGlobal('ui.formatters.text.market_exchange'),
    MARKET_NORMAL: tGlobal('ui.formatters.text.market_normal_2'),
    CHASE_NORMAL: tGlobal('ui.formatters.text.chase_normal_2'),
  }
  return map[String(method || 'NONE').trim().toUpperCase()] || String(method || 'NONE')
}

const getExecLabel = (method) => {
  const normalized = String(method || 'MARKET').trim().toUpperCase()
  return normalized === 'CHASE'
    ? tGlobal('ui.formatters.text.chase')
    : tGlobal('ui.formatters.text.market_price')
}

const flipStepLabels = {
  P1_OPEN: 'ui.backend.text.flip_step_forward_open',
  P1_TP: 'ui.backend.text.flip_step_forward_take_profit',
  P1_BE: 'ui.backend.text.flip_step_forward_be',
  P1_SL: 'ui.backend.text.flip_step_forward_stop_loss',
  P2_OPEN: 'ui.backend.text.flip_step_reverse_open',
  P2_TP: 'ui.backend.text.flip_step_reverse_take_profit',
  P2_BE: 'ui.backend.text.flip_step_reverse_be',
  P2_SL: 'ui.backend.text.flip_step_reverse_stop_loss',
}

const flipSummaryLines = computed(() => {
  const task = props.task
  const stats = task?.realtime_stats || {}
  const params = task?.params || {}
  const initAction = String(stats.cfg_init_action || params.flipAction || params.flip_action || 'OPEN')
    .trim()
    .toUpperCase()
  const initSide = String(stats.cfg_init_side || params.side || 'BUY').trim().toUpperCase()
  const isForwardLong = initSide === 'BUY'
  const isReverseLong = !isForwardLong
  const reverseEntryPlan =
    parseFloat(stats.p2_entry) ||
    parseFloat(stats.sl_filled_price) ||
    parseFloat(params.stopLossPrice) ||
    0
  const reverseStopPrice = parseFloat(stats.cfg_reverse_stop_price || params.reverseStopPrice || 0)
  const reverseTakeProfitPrice =
    parseFloat(stats.cfg_reverse_take_profit_price || params.reverseTakeProfitPrice || 0) || 0
  const forwardTriggerPrice = parseFloat(params.triggerPrice) || 0
  const forwardBeRoi = parseFloat(stats.cfg_forward_be_roi || params.forwardBeRoi || 0) || 0
  const reverseBeRoi = parseFloat(stats.cfg_reverse_be_roi || params.reverseBeRoi || 0) || 0
  const forwardBeMethod = String(stats.cfg_forward_be_method || params.forwardBeMethod || 'NONE')
    .trim()
    .toUpperCase()
  const reverseBeMethod = String(stats.cfg_reverse_be_method || params.reverseBeMethod || 'NONE')
    .trim()
    .toUpperCase()
  const reverseStopMethod = String(stats.cfg_reverse_stop_method || params.reverseStopMethod || 'NONE')
    .trim()
    .toUpperCase()

  const forwardDirectionText =
    initAction === 'OPEN'
      ? isForwardLong
        ? tGlobal('strategy.strategy_flip.text.open_long')
        : tGlobal('strategy.strategy_flip.text.open_short')
      : isForwardLong
        ? tGlobal('ui.task_card.text.flip_takeover_long')
        : tGlobal('ui.task_card.text.flip_takeover_short')

  const line3Parts = [
    getExecLabel(params.openExecutionMethod),
    `${forwardDirectionText} ${fmtVal(params)}`,
    forwardTriggerPrice > 0
      ? tGlobal('ui.task_card.text.flip_price_param0_param1_activate', {
          p0: fmtCondition(params.triggerCondition || '>='),
          p1: fmt(forwardTriggerPrice),
        })
      : tGlobal('ui.task_card.text.flip_activate_immediately'),
  ]
  if (forwardBeMethod !== 'NONE' && forwardBeRoi > 0) {
    line3Parts.push(
      tGlobal('ui.task_card.text.flip_profit_param0_activate_param1', {
        p0: fmtPercent(forwardBeRoi),
        p1: getMethodLabel(forwardBeMethod, tGlobal('ui.formatters.text.none')),
      }),
    )
  }

  const stopCondition = isForwardLong ? '≤' : '≥'
  const line4Parts = [
    getExecLabel(params.stopLossExecutionMethod),
    tGlobal('ui.task_card.text.flip_price_param0_param1_stop_loss', {
      p0: stopCondition,
      p1: fmt(params.stopLossPrice),
    }),
    params.flipMode === 'SEQUENTIAL'
      ? tGlobal('strategy.strategy_flip.text.backhand_stop_loss_transaction')
      : tGlobal('strategy.strategy_flip.text.stop_loss_backhand_same_time'),
  ]

  const reverseLineParts = [
    getExecLabel(params.reverseExecutionMethod),
    tGlobal('ui.task_card.text.flip_reverse_ratio_param0', {
      p0: fmtPercent(params.reverseRatio),
    }),
  ]
  if (reverseStopMethod !== 'NONE' && reverseStopPrice > 0 && reverseEntryPlan > 0) {
    reverseLineParts.push(
      tGlobal('ui.task_card.text.flip_price_param0_param1_stop_loss', {
        p0: isReverseLong ? '≤' : '≥',
        p1: fmt(reverseStopPrice),
      }),
    )
  }
  if (reverseTakeProfitPrice > 0) {
    reverseLineParts.push(
      tGlobal('ui.task_card.text.flip_price_param0_param1_take_profit', {
        p0: isReverseLong ? '≥' : '≤',
        p1: fmt(reverseTakeProfitPrice),
      }),
    )
  }
  if (reverseBeMethod !== 'NONE' && reverseBeRoi > 0) {
    reverseLineParts.push(
      tGlobal('ui.task_card.text.flip_profit_param0_activate_param1', {
        p0: fmtPercent(reverseBeRoi),
        p1: getMethodLabel(reverseBeMethod, tGlobal('ui.formatters.text.none')),
      }),
    )
  }

  return [
    {
      label: tGlobal('ui.task_card.text.flip_forward_params'),
      text: line3Parts.join(' | '),
    },
    {
      label: tGlobal('ui.task_card.text.flip_stop_params'),
      text: line4Parts.join(' | '),
    },
    {
      label: tGlobal('ui.task_card.text.flip_reverse_params'),
      text: reverseLineParts.join(' | '),
    },
  ]
})

const flipProgressHtml = computed(() => {
  const task = props.task
  const stats = task?.realtime_stats || {}
  const params = task?.params || {}
  const steps = stats.child_step_records || {}
  const unknownSuffix = tGlobal('ui.backend.text.flip_step_unknown_suffix')
  if (['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'].includes(task?.status)) {
    const recorded = Object.keys(flipStepLabels).map(key => steps[key]).filter(step => step && step.executed !== false)
    const rows = recorded.length ? recorded : [{ avg_price: stats.filled_price, actual_qty: stats.filled_qty }]
    return buildProgressHtml(...rows.map((step) => {
      const label = escapeProgressText(step.label || '')
      const unknown = step.outcome_unknown === true
      const status = step.state === 'FULL' ? 'COMPLETED' : step.state === 'PARTIAL' ? 'PARTIAL'
        : step.state === 'NONE' && task.status !== 'CANCELLED' ? 'FAILED' : task.status
      const title = unknown
        ? label + unknownSuffix
        : buildFilledProgressTitle(`${label} ${getTerminalFillTitle(status)}`, step.avg_price, step.actual_qty)
      return buildProgressHtml(
        title,
        buildHighlightedActualOrderPriceLine(unknown ? null : step.avg_price, unknown ? null : step.order_price),
        buildHighlightedActualTargetQtyLine(unknown ? null : step.actual_qty, unknown ? null : step.target_qty, getTaskQuantityUnit(task)),
      )
    }))
  }
  const currentStepLabel =
    stats.phase === 2 || String(stats.final_reason || '').startsWith('P2_')
      ? tGlobal('strategy.strategy_flip.text.step_3_short')
      : stats.state === 'FLIPPING' || String(stats.final_reason || '') === 'P1_SL'
        ? tGlobal('strategy.strategy_flip.text.step_2_short')
        : tGlobal('strategy.strategy_flip.text.step_1_short')
  const initAction = String(stats.cfg_init_action || params.flipAction || params.flip_action || 'OPEN')
    .trim()
    .toUpperCase()
  const initSide = String(stats.cfg_init_side || params.side || 'BUY').trim().toUpperCase()
  const isForwardLong = initSide === 'BUY'
  const isReverseLong = !isForwardLong
  const premium = (parseFloat(stats.cfg_premium_rate) || 0.05) / 100
  const step1Label = tGlobal('strategy.strategy_flip.text.step_1_short')
  const step2Label = tGlobal('strategy.strategy_flip.text.step_2_short')
  const step3Label = tGlobal('strategy.strategy_flip.text.step_3_short')
  const parts = [`${tGlobal('ui.task_card.text.flip_progress_current_prefix')} ${currentStepLabel}`]

  if (task?.status === 'WAITING' || stats.state === 'WAITING_TRIGGER') {
    const triggerPrice = parseFloat(params.triggerPrice) || 0
    if (triggerPrice > 0) {
      parts.push(
        tGlobal('ui.task_card.text.flip_progress_wait_activate_param0_param1', {
          p0: step1Label,
          p1: gold(`${fmtCondition(params.triggerCondition || '>=')} ${fmt(triggerPrice)}`),
        }),
      )
      return parts.join(' | ')
    }
  }

  const step1Entry = readPositiveProgressValue(stats.p1_entry)
  if (hasProgressValue(step1Entry) && !steps.P1_OPEN?.outcome_unknown) {
    const step1EntryNumber = Number(step1Entry)
    const step1Base =
      initAction === 'OPEN'
        ? isForwardLong
          ? tGlobal('ui.task_card.text.flip_progress_step1_open_long_param0', { p0: fmt(step1Entry) })
          : tGlobal('ui.task_card.text.flip_progress_step1_open_short_param0', { p0: fmt(step1Entry) })
        : isForwardLong
          ? tGlobal('ui.task_card.text.flip_progress_step1_takeover_long_param0', { p0: fmt(step1Entry) })
          : tGlobal('ui.task_card.text.flip_progress_step1_takeover_short_param0', { p0: fmt(step1Entry) })
    const step1Extras = []
    const forwardTp = parseFloat(stats.cfg_forward_take_profit_price) || 0
    if (String(currentStepLabel) === step1Label) {
      if (String(stats.cfg_forward_be_method || 'NONE').trim().toUpperCase() !== 'NONE' && !steps.P1_BE?.outcome_unknown) {
        const activationPrice =
          parseFloat(stats.cfg_forward_be_roi) > 0
            ? isForwardLong
              ? step1EntryNumber * (1 + parseFloat(stats.cfg_forward_be_roi) / 100)
              : step1EntryNumber * (1 - parseFloat(stats.cfg_forward_be_roi) / 100)
            : 0
        const hardStop = isForwardLong
          ? step1EntryNumber * (1 + premium)
          : step1EntryNumber * (1 - premium)
        const beActive = ['ACTIVE', 'PLACED', 'FILLED'].includes(String(stats.p1_be_status || '').trim().toUpperCase())
        if (beActive) {
          let bePrice = hardStop
          if (String(stats.cfg_forward_be_method || '').includes('MONITOR') && activationPrice > 0) {
            const extreme = Number(readPositiveProgressValue(stats.p1_extreme, step1EntryNumber))
            const callbackRatio = Math.abs(activationPrice - hardStop) / activationPrice
            if (callbackRatio >= 0.0001) {
              bePrice = isForwardLong
                ? Math.max(extreme * (1 - callbackRatio), hardStop)
                : Math.min(extreme * (1 + callbackRatio), hardStop)
            }
          }
          step1Extras.push(tGlobal('ui.task_card.text.flip_progress_be_price_param0', { p0: gold(fmt(bePrice)) }))
        } else {
          step1Extras.push(tGlobal('ui.task_card.text.flip_progress_be_inactive'))
        }
      }
      if (forwardTp > 0 && !steps.P1_TP?.outcome_unknown) {
        step1Extras.push(tGlobal('ui.task_card.text.flip_progress_tp_price_param0', { p0: gold(fmt(forwardTp)) }))
      }
    }
    parts.push(step1Extras.length ? `${step1Label} ${step1Base}，${step1Extras.join('，')}` : `${step1Label} ${step1Base}`)
  }

  const legProgress = (key) => {
    const step = steps[key]
    const unknown = step.outcome_unknown === true
    const progress = tGlobal('ui.task_card.text.flip_progress_leg_quantity', {
      p0: tGlobal(flipStepLabels[key]),
      p1: unknown ? '--' : fmtQty(step.actual_qty),
      p2: unknown ? '--' : fmtQty(step.target_qty),
    })
    return unknown ? progress + unknownSuffix : progress
  }
  for (const key of ['P1_OPEN', 'P1_TP', 'P1_BE']) {
    if (steps[key]?.outcome_unknown) parts.push(legProgress(key))
  }
  if (steps.P1_SL) {
    parts.push(legProgress('P1_SL'))
  } else if (String(currentStepLabel) === step2Label) {
    const step2Exec = String(params.stopLossExecutionMethod || 'MARKET').trim().toUpperCase() === 'CHASE'
      ? tGlobal('ui.task_card.text.flip_progress_step2_chase_running')
      : tGlobal('ui.task_card.text.flip_progress_step2_market_running')
    parts.push(`${step2Label} ${gold(step2Exec)}`)
  }

  if (steps.P2_OPEN) {
    parts.push(legProgress('P2_OPEN'))
  }

  const step3Entry = readPositiveProgressValue(stats.p2_entry)
  if (hasProgressValue(step3Entry) || String(currentStepLabel) === step3Label) {
    const step3EntryNumber = Number(step3Entry)
    const hasStep3Entry = Number.isFinite(step3EntryNumber) && step3EntryNumber > 0
    const step3Base = isReverseLong
      ? tGlobal('ui.task_card.text.flip_progress_step3_open_long_param0', { p0: fmt(step3Entry) })
      : tGlobal('ui.task_card.text.flip_progress_step3_open_short_param0', { p0: fmt(step3Entry) })
    const step3Extras = []
    const reverseBeMethod = String(stats.cfg_reverse_be_method || 'NONE').trim().toUpperCase()
    const reverseTp = parseFloat(stats.cfg_reverse_take_profit_price) || 0
    const reverseStop = parseFloat(stats.cfg_reverse_stop_price) || 0
    if (reverseBeMethod !== 'NONE' && hasStep3Entry && !steps.P2_BE?.outcome_unknown) {
      const reverseBeActive = ['ACTIVE', 'PLACED', 'FILLED'].includes(String(stats.p2_be_status || '').trim().toUpperCase())
      if (reverseBeActive) {
        const activationPrice =
          parseFloat(stats.cfg_reverse_be_roi) > 0
            ? isReverseLong
              ? step3EntryNumber * (1 + parseFloat(stats.cfg_reverse_be_roi) / 100)
              : step3EntryNumber * (1 - parseFloat(stats.cfg_reverse_be_roi) / 100)
            : 0
        const hardStop = isReverseLong
          ? step3EntryNumber * (1 + premium)
          : step3EntryNumber * (1 - premium)
        let bePrice = hardStop
        if (reverseBeMethod.includes('MONITOR') && activationPrice > 0) {
          const extreme = Number(readPositiveProgressValue(stats.p2_extreme, step3EntryNumber))
          const callbackRatio = Math.abs(activationPrice - hardStop) / activationPrice
          if (callbackRatio >= 0.0001) {
            bePrice = isReverseLong
              ? Math.max(extreme * (1 - callbackRatio), hardStop)
              : Math.min(extreme * (1 + callbackRatio), hardStop)
          }
        }
        step3Extras.push(tGlobal('ui.task_card.text.flip_progress_be_price_param0', { p0: gold(fmt(bePrice)) }))
      } else {
        step3Extras.push(tGlobal('ui.task_card.text.flip_progress_be_inactive'))
      }
    }
    if (reverseTp > 0 && !steps.P2_TP?.outcome_unknown) {
      step3Extras.push(tGlobal('ui.task_card.text.flip_progress_tp_price_param0', { p0: gold(fmt(reverseTp)) }))
    }
    if (String(stats.cfg_reverse_stop_method || 'NONE').trim().toUpperCase() !== 'NONE' && reverseStop > 0 && !steps.P2_SL?.outcome_unknown) {
      let stopDisplayPrice = reverseStop
      if (
        hasStep3Entry &&
        ['MARKET_MONITOR', 'CHASE_MONITOR'].includes(String(stats.cfg_reverse_stop_method || '').trim().toUpperCase())
      ) {
        const extreme = Number(readPositiveProgressValue(stats.p2_extreme, step3EntryNumber))
        const distance = isReverseLong
          ? step3EntryNumber - reverseStop
          : reverseStop - step3EntryNumber
        if (distance > 0) {
          stopDisplayPrice = isReverseLong ? extreme - distance : extreme + distance
        }
      }
      step3Extras.push(tGlobal('ui.task_card.text.flip_progress_stop_price_param0', { p0: gold(fmt(stopDisplayPrice)) }))
    }
    const details = steps.P2_OPEN?.outcome_unknown ? step3Extras : [step3Base, ...step3Extras]
    if (details.length) parts.push(`${step3Label} ${details.join('，')}`)
  }
  for (const key of ['P2_TP', 'P2_BE']) {
    if (steps[key]?.outcome_unknown) parts.push(legProgress(key))
  }
  if (steps.P2_SL) {
    parts.push(legProgress('P2_SL'))
  }

  return parts.join(' | ')
})
</script>

<template>
  <div
    v-for="(line, index) in flipSummaryLines"
    :key="`flip-summary-${index}`"
    class="info-row"
  >
    <div class="info-item" style="flex-basis: 100%; max-width: 100%">
      <strong>{{ line.label }}</strong>
      <span>{{ line.text }}</span>
    </div>
  </div>
  <div class="info-row">
    <div class="info-item" style="flex-basis: 100%; max-width: 100%">
      <strong>{{ $t('ui.task_card.text.schedule') }}</strong>
      <div class="flip-progress-inline" v-html="flipProgressHtml"></div>
    </div>
  </div>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
<style scoped>
.flip-progress-inline { font-size: inherit; line-height: 1.35; min-width: 0; flex: 1; white-space: normal; word-break: break-all; }
</style>
