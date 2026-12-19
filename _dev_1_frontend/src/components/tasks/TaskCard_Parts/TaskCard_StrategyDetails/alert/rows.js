import {
  getAlertTriggerCount,
  normalizeText,
  getAlertLifetimeValue,
  getAlertTriggerLimitText,
  getAlertProgressSubtext,
} from './shared'
import { tGlobal } from '@/i18n'

export const buildStandardAlertTaskDetailRows = (task, allTasks, nowTs, profile) => {
  const params = task?.params || {}
  const triggerCount = getAlertTriggerCount(task)

  const primaryDisplay = profile.primary(task)
  const currentDisplay = profile.current(task)
  return [
    {
      key: 'alert-row-1',
      left: primaryDisplay,
      right: {
        label: tGlobal('ui.task_card.text.account'),
        value: normalizeText(params.account_desc || params.account) || '--',
        subtext: '',
      },
    },
    {
      key: 'alert-row-2',
      left: profile.monitor(task),
      right: {
        label: tGlobal('ui.task_card.text.remaining_duration'),
        value: getAlertLifetimeValue(task, nowTs),
        subtext: `${tGlobal('strategy.strategy_alert.text.number_of_triggers')}: ${getAlertTriggerLimitText(params)}`,
      },
    },
    {
      key: 'alert-row-3',
      left: currentDisplay,
      right: {
        label: tGlobal('ui.task_card.text.schedule'),
        value: tGlobal('ui.task_card.text.alert_triggered_times', { p0: triggerCount }),
        subtext: profile.progress
          ? profile.progress(task, nowTs)
          : getAlertProgressSubtext(task, nowTs),
      },
    },
  ]
}
