import { tGlobal } from '@/i18n'
import { formatAlertCooldown } from '@/components/strategies/alert/shared/alertDurationUnits'
import { processStateText, processTargetText, processTransitionText, stateText, statesText } from '@/components/strategies/alert/objects/processState/processStateDisplay'
import { getAlertProgressSubtext, getAlertTriggerCount, getAlertTriggerLimitText, getAlertLifetimeValue } from './shared'

const part = (key, value, subtext = '') => ({ label: `${processStateText(key)}:`, value, subtext })
export const processStateCard = {
  progress: getAlertProgressSubtext,
  threshold: (task) => processTransitionText(task.params),
  primary: () => part('name', processStateText('name')),
  current: (task) => part('current', stateText(task.realtime_stats?.process_current_state)),
  monitor: (task) => part('target', processTargetText(task.params), processTransitionText(task.params)),
  monitorSubtext: processTransitionText,
  header: (task) => ({
    mainSegments: [{ text: processTargetText(task.params) }],
    stats: processTransitionText(task.params),
    tooltipMainSegments: [{ text: `${processStateText('name')}: ${processTargetText(task.params)} / ${processTransitionText(task.params)}` }],
  }),
  rows: (task, allTasks, nowTs) => {
    const p = task.params
    const stats = task.realtime_stats || {}
    const seconds = tGlobal('strategy.strategy_alert.text.second')
    return [
      { key: 'process-lifetime', left: { label: tGlobal('ui.task_card.text.account'), value: p.account_desc || p.account || '--' },
        right: { label: tGlobal('ui.task_card.text.remaining_duration'), value: getAlertLifetimeValue(task, nowTs) } },
      { key: 'process-target', left: part('name', processStateText('name')), right: part('target', processTargetText(p)) },
      { key: 'process-states', left: part('before', statesText(p.processBeforeStates)), right: part('after', statesText(p.processAfterStates)) },
      { key: 'process-current', left: part('current', stateText(stats.process_current_state)), right: part('compare_delay', `${p.processCompareSeconds} ${seconds}`) },
      { key: 'process-triggers', left: part('trigger_count', `${getAlertTriggerCount(task)} / ${getAlertTriggerLimitText(p)}`),
        right: { label: tGlobal('strategy.strategy_alert.text.trigger_cooldown_2'), value: formatAlertCooldown(p) } },
    ]
  },
}
