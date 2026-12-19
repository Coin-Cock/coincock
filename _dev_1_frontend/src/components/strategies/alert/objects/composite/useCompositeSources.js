import { tGlobal } from '@/i18n'
import api from '@/services/api/client'
import { collectActiveCompositeChildAlertIds } from '@/components/strategies/shared/alertCompositeTaskRefs'
import { isFormalTaskId } from '@/utils/recordId'
import {
  FRONTEND_POLLING_KEYS,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'
import {
  ALERT_COMPOSITE_ARITHMETIC_UNSUPPORTED_SOURCE_MODES,
  ALERT_TERMINAL_STATUSES,
} from '@/components/strategies/alert/alertOptions'

export function useCompositeAlertSources(dependencies) {
  const alertNormalizeCompositeRefMeta = (entry) => {
    const taskId = String(entry?.taskId || entry?.task_id || entry?.id || '').trim()
    if (!taskId) return null

    const shortId = dependencies.alertShortTaskId(taskId)
    const planId = String(entry?.planId || entry?.plan_id || entry?.parentId || '').trim()
    return {
      taskId,
      shortId,
      shortLabel: `ID:${shortId || '--'}`,
      label: `ID: ${shortId || '--'}`,
      planId,
      tooltip: tGlobal('strategy.strategy_alert.text.plan_id_tooltip', {
        p0: planId || tGlobal('strategy.strategy_alert.text.none_text'),
      }),
    }
  }

  const alertMergeCompositeMetaEntries = (entries = []) => {
    const nextMetaMap = { ...dependencies.compositeAlertMetaMap.value }
    entries.forEach((entry) => {
      const normalized = alertNormalizeCompositeRefMeta(entry)
      if (!normalized) return
      nextMetaMap[normalized.taskId] = normalized
    })
    dependencies.compositeAlertMetaMap.value = nextMetaMap
  }

  const alertShouldIncludeCompositeSource = (
    task,
    compositeMode = dependencies.alertMode.value,
  ) => {
    if (!task || String(task.strategy_name || '').trim() !== 'alert') return false
    const status = String(task.status || '')
      .trim()
      .toUpperCase()
    if (ALERT_TERMINAL_STATUSES.has(status)) return false

    const childMode = String(
      task.alertMode ||
        task.alert_mode ||
        task.pmAlertMode ||
        task.pm_alert_mode ||
        task.params?.alertMode ||
        task.params?.alert_mode ||
        task.params?.pmAlertMode ||
        task.params?.pm_alert_mode ||
        'SINGLE',
    )
      .trim()
      .toUpperCase()
    if (
      compositeMode === 'COMPOSITE_ARITHMETIC' &&
      ALERT_COMPOSITE_ARITHMETIC_UNSUPPORTED_SOURCE_MODES.has(childMode)
    ) {
      return false
    }
    return true
  }

  const alertFetchCompositeAlerts = async () => {
    try {
      const res = await api.get('/tasks')
      const tasks = res.data || {}
      const nextList = []
      const nextMetaEntries = []
      const activeCompositeChildAlertIds = collectActiveCompositeChildAlertIds(tasks)

      for (const taskId in tasks) {
        const task = tasks[taskId]
        if (!isFormalTaskId(taskId)) continue
        if (activeCompositeChildAlertIds.has(String(taskId || '').trim())) continue
        if (!alertShouldIncludeCompositeSource(task)) continue

        const shortId = dependencies.alertCompositeShortId(taskId)
        const planId = String(task.parent_id || '').trim()

        const entry = {
          id: taskId,
          shortId,
          label: `ID: ${shortId || '--'}`,
          shortLabel: `ID:${shortId || '--'}`,
          planId,
          tooltip: tGlobal('strategy.strategy_alert.text.plan_id_tooltip', {
            p0: planId || tGlobal('strategy.strategy_alert.text.none_text'),
          }),
        }

        nextList.push(entry)
        nextMetaEntries.push({
          taskId,
          shortId,
          planId,
        })
      }

      nextList.sort((a, b) => a.label.localeCompare(b.label, 'zh-Hans-CN'))
      alertMergeCompositeMetaEntries(nextMetaEntries)
      dependencies.compositeAvailableAlerts.value = nextList

      if (nextList.length === 0) {
        dependencies.compositeSelectedAlertId.value = ''
        return
      }

      if (!nextList.some((item) => item.id === dependencies.compositeSelectedAlertId.value)) {
        dependencies.compositeSelectedAlertId.value = nextList[0].id
      }
    } catch {
      dependencies.compositeAvailableAlerts.value = []
    }
  }

  const alertStopCompositePolling = () => {
    if (!dependencies.compositePollTimer) return
    clearInterval(dependencies.compositePollTimer)
    dependencies.compositePollTimer = null
  }

  const alertStartCompositePolling = () => {
    alertStopCompositePolling()
    alertFetchCompositeAlerts()
    dependencies.compositePollTimer = setInterval(
      alertFetchCompositeAlerts,
      getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.AVAILABLE_LIST_OBJECTS),
    )
  }
  return {
    alertNormalizeCompositeRefMeta,
    alertMergeCompositeMetaEntries,
    alertShouldIncludeCompositeSource,
    alertFetchCompositeAlerts,
    alertStopCompositePolling,
    alertStartCompositePolling,
  }
}
