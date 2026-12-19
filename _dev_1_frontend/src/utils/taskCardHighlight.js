export const TASK_CARD_HIGHLIGHT_EVENT = 'trade-task-card-highlight'

export const dispatchTaskCardHighlight = (taskId = '', tone = '') => {
  if (typeof window === 'undefined') return
  window.dispatchEvent(
    new CustomEvent(TASK_CARD_HIGHLIGHT_EVENT, {
      detail: {
        taskId: String(taskId || '').trim(),
        tone: String(tone || '').trim(),
      },
    }),
  )
}
