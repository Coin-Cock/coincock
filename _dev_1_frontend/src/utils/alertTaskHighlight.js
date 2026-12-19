export const ALERT_TASK_HIGHLIGHT_EVENT = 'trade-alert-task-highlight'

export const dispatchAlertTaskHighlight = (taskId = '') => {
  if (typeof window === 'undefined') return
  window.dispatchEvent(
    new CustomEvent(ALERT_TASK_HIGHLIGHT_EVENT, {
      detail: {
        taskId: String(taskId || '').trim(),
      },
    }),
  )
}
