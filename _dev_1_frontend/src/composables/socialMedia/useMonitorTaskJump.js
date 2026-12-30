import { nextTick, onDeactivated, onScopeDispose, ref, watch } from 'vue'

const HIGHLIGHT_DURATION_MS = 3000

export function useMonitorTaskJump({ accountId, groups, getTaskId, elementAttribute }) {
  const pendingTaskId = ref('')
  const highlightedTaskId = ref('')
  const openedGroupId = ref('')
  let highlightTimer

  const reset = () => {
    pendingTaskId.value = ''
    highlightedTaskId.value = ''
    openedGroupId.value = ''
    clearTimeout(highlightTimer)
  }

  const focusTaskFromHistory = (taskId) => {
    pendingTaskId.value = String(taskId || '').trim()
  }

  const isGroupCollapsed = (group) => group.collapsed && group.id !== openedGroupId.value
  const clearGroupExpansion = (groupId) => {
    if (openedGroupId.value === groupId) openedGroupId.value = ''
  }

  watch([pendingTaskId, groups], async ([taskId, currentGroups]) => {
    if (!taskId) return
    const group = currentGroups.find((item) => item.tasks.some((task) => getTaskId(task) === taskId))
    if (!group) return
    if (group.collapsed) openedGroupId.value = group.id

    await nextTick()
    if (pendingTaskId.value !== taskId) return
    const card = Array.from(document.querySelectorAll(`[${elementAttribute}]`))
      .find((element) => element.getAttribute(elementAttribute) === taskId)
    if (!card) return

    pendingTaskId.value = ''
    highlightedTaskId.value = taskId
    card.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' })
    clearTimeout(highlightTimer)
    highlightTimer = setTimeout(() => { highlightedTaskId.value = '' }, HIGHLIGHT_DURATION_MS)
  }, { flush: 'post' })

  watch(accountId, reset, { flush: 'sync' })
  onDeactivated(reset)
  onScopeDispose(reset)

  return { focusTaskFromHistory, highlightedTaskId, isGroupCollapsed, clearGroupExpansion }
}
