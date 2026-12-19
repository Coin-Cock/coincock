import { tGlobal } from '@/i18n'
import { pm_priceCard } from './predictionMarket'
import { quantityText, quantityNumber, quantityScopeText, quantityConditionText,
  quantityTargetText, quantityDirectionClass } from '@/components/strategies/alert/objects/positionQuantity/positionQuantityDisplay'

const threshold = (task) => `${quantityConditionText(task.params.triggerCondition)} ${quantityNumber(task.params.triggerPrice)}`
const thresholdText = (task) => `${tGlobal('ui.task_card.text.trigger_threshold')} ${threshold(task)}`
const scope = (params) => params.marketType === 'SPOT' ? `${quantityText('scope')}: ${quantityScopeText(params)}` : ''

export const positionQuantityCard = {
  threshold,
  primary: (task) => {
    const p = task.params
    if (p.marketType === 'PM') return { ...pm_priceCard.primary(task), subtext: thresholdText(task) }
    return { label: p.marketType === 'SPOT' ? quantityText('asset') : tGlobal('ui.task_card.text.trading_pair'),
      value: [{ text: quantityTargetText(p), class: quantityDirectionClass(p) },
        ...(p.marketType === 'FUTURES' ? [{ text: ` (${quantityText(p.positionSide.toLowerCase())})`, class: quantityDirectionClass(p) }] : [])],
      subtext: p.marketType === 'SPOT' ? '' : thresholdText(task) }
  },
  current: (task) => ({ label: quantityText('current'),
    value: [{ text: quantityNumber(task.realtime_stats?.current), class: quantityDirectionClass(task.params) }],
    subtext: task.params.marketType === 'SPOT' ? thresholdText(task) : '' }),
  monitor: (task) => ({ label: tGlobal('ui.task_card.text.monitoring_object'), value: quantityText('name'), subtext: scope(task.params) }),
  monitorSubtext: scope,
  header: (task) => {
    const p = task.params
    const monitor = p.marketType === 'SPOT' ? quantityScopeText(p) : quantityText('name')
    const mainSegments = [{ text: quantityTargetText(p), className: quantityDirectionClass(p) },
      { text: ` [${monitor}] ${threshold(task)}` }]
    const count = Number(task.realtime_stats?.trigger_count || 0)
    let stats = tGlobal('ui.formatters.status.stats', { p0: '', p1: quantityNumber(task.realtime_stats?.current) })
    if (count > 0) stats += tGlobal('ui.formatters.error.parameter_triggered_0_times', { p0: count })
    return { mainSegments, tooltipMainSegments: mainSegments, stats }
  },
}
