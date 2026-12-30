import { ref } from 'vue'
import {
  createDocumentPointerDragController,
  resolveLooseVerticalDropTarget,
} from '@/composables/shared/useLooseVerticalDragDrop'

export function useTwitterMonitorTaskDrag({ taskGroups, persistCurrentGroupLayout, moveTaskToGroup }) {
  const draggingGroupId = ref('')
  const groupDropTargetId = ref('')
  const groupDropPlacement = ref('')
  const draggingTaskId = ref('')
  const taskDropTargetGroupId = ref('')
  const taskDropTargetId = ref('')
  const taskDropPlacement = ref('')

  const getEmptyTaskDropTargetId = (groupId) => `group:${String(groupId || '').trim()}`

  const clearGroupDragState = () => {
    draggingGroupId.value = ''
    groupDropTargetId.value = ''
    groupDropPlacement.value = ''
  }

  const handleGroupDragStart = (group, event) => {
    if (!group?.id || group.readonly) return
    draggingGroupId.value = group.id
    event.dataTransfer?.setData('text/plain', group.id)
    if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move'
  }

  const handleGroupDragOver = (group, event) => {
    if (!group?.id || group.readonly || !draggingGroupId.value || draggingGroupId.value === group.id) return
    const bounds = event.currentTarget.getBoundingClientRect()
    groupDropTargetId.value = group.id
    groupDropPlacement.value = event.clientY < bounds.top + bounds.height / 2 ? 'before' : 'after'
    if (event.dataTransfer) event.dataTransfer.dropEffect = 'move'
  }

  const handleGroupDrop = async (targetGroup, event) => {
    const sourceGroupId = draggingGroupId.value || event.dataTransfer?.getData('text/plain') || ''
    const targetGroupId = String(targetGroup?.id || '').trim()
    const placement = groupDropPlacement.value
    clearGroupDragState()
    if (!sourceGroupId || !targetGroupId || sourceGroupId === targetGroupId || !placement || targetGroup?.readonly) return
    const sourceIndex = taskGroups.value.findIndex((group) => group.id === sourceGroupId)
    const targetIndex = taskGroups.value.findIndex((group) => group.id === targetGroupId)
    if (sourceIndex < 0 || targetIndex < 0) return
    const nextGroups = [...taskGroups.value]
    const [movingGroup] = nextGroups.splice(sourceIndex, 1)
    const targetIndexAfterRemoval = nextGroups.findIndex((group) => group.id === targetGroupId)
    const insertIndex = targetIndexAfterRemoval + (placement === 'after' ? 1 : 0)
    nextGroups.splice(insertIndex, 0, movingGroup)
    taskGroups.value = nextGroups
    await persistCurrentGroupLayout()
  }

  const clearTaskDragState = () => {
    draggingTaskId.value = ''
    taskDropTargetGroupId.value = ''
    taskDropTargetId.value = ''
    taskDropPlacement.value = ''
    taskPointerDragController.stop()
  }

  const handleTaskDragStart = (task, event) => {
    const taskId = String(task?.twitter_monitor_task_id || '').trim()
    if (!taskId) return
    if (!taskPointerDragController.start(event)) return
    draggingTaskId.value = taskId
    updateTaskDropTargetFromEvent(event)
  }

  const setTaskDropTarget = ({ groupId, targetTaskId = '', placement = 'after' }) => {
    const normalizedGroupId = String(groupId || '').trim()
    if (!normalizedGroupId) return false
    const normalizedTaskId = String(targetTaskId || '').trim()
    taskDropTargetGroupId.value = normalizedGroupId
    taskDropTargetId.value = normalizedTaskId || getEmptyTaskDropTargetId(normalizedGroupId)
    taskDropPlacement.value = normalizedTaskId ? placement : 'inside'
    return true
  }

  const getTaskListElements = () => {
    if (typeof document === 'undefined') return []
    return Array.from(document.querySelectorAll('[data-twitter-monitor-task-list="true"]'))
      .filter((element) => element instanceof HTMLElement)
  }

  const getTaskDropTargetDistance = (element, clientY) => {
    const rect = element.getBoundingClientRect()
    const pointerY = Number(clientY)
    if (!Number.isFinite(pointerY)) return 0
    if (pointerY < rect.top) return rect.top - pointerY
    if (pointerY > rect.bottom) return pointerY - rect.bottom
    return 0
  }

  const resolveTaskDropTargetInList = (listElement, event) => {
    const groupId = String(listElement?.dataset?.twitterMonitorTaskGroupId || '').trim()
    if (!groupId) return null
    const taskElements = Array.from(listElement.querySelectorAll('[data-twitter-monitor-task-id]'))
      .filter((element) => element instanceof HTMLElement)
    if (!taskElements.length) {
      return { groupId, targetTaskId: '', placement: 'inside' }
    }
    const target = resolveLooseVerticalDropTarget({
      containerEl: listElement,
      itemSelector: '[data-twitter-monitor-task-id]',
      sourceId: draggingTaskId.value,
      clientY: event?.clientY,
      getItemId: (element) => element?.dataset?.twitterMonitorTaskId,
    })
    if (!target?.targetId) return null
    return { groupId, targetTaskId: target.targetId, placement: target.placement }
  }

  const resolveTaskDropTarget = (event) => {
    const listElements = getTaskListElements()
      .map((element) => ({
        element,
        distance: getTaskDropTargetDistance(element, event?.clientY),
      }))
      .sort((left, right) => left.distance - right.distance)

    for (const { element } of listElements) {
      const target = resolveTaskDropTargetInList(element, event)
      if (target) return target
    }
    return null
  }

  const getActiveTaskDropTarget = () => {
    const groupId = String(taskDropTargetGroupId.value || '').trim()
    if (!groupId) return null
    const targetId = String(taskDropTargetId.value || '').trim()
    const emptyTargetId = getEmptyTaskDropTargetId(groupId)
    return {
      groupId,
      targetTaskId: targetId && targetId !== emptyTargetId ? targetId : '',
      placement: targetId && targetId !== emptyTargetId ? taskDropPlacement.value : 'inside',
    }
  }

  const updateTaskDropTargetFromEvent = (event) => {
    if (!draggingTaskId.value) return false
    const target = resolveTaskDropTarget(event)
    if (!target) return false
    setTaskDropTarget(target)
    if (event?.dataTransfer) event.dataTransfer.dropEffect = 'move'
    return true
  }

  const dropTaskOnTarget = async (target, event) => {
    const taskId = draggingTaskId.value || event?.dataTransfer?.getData('text/plain') || ''
    clearTaskDragState()
    if (!taskId || !target?.groupId) return
    await moveTaskToGroup({
      taskId,
      targetGroupId: target.groupId,
      targetTaskId: target.targetTaskId,
      placement: target.placement,
    })
  }

  const handleTaskPointerMove = (event) => updateTaskDropTargetFromEvent(event)

  const handleTaskPointerEnd = (event) => {
    if (!draggingTaskId.value) return false
    const target = resolveTaskDropTarget(event) || getActiveTaskDropTarget()
    if (!target?.groupId) {
      clearTaskDragState()
      return true
    }
    dropTaskOnTarget(target, event).catch(() => clearTaskDragState())
    return true
  }

  const taskPointerDragController = createDocumentPointerDragController({
    isActive: () => Boolean(draggingTaskId.value),
    onMove: (event) => handleTaskPointerMove(event),
    onEnd: (event) => handleTaskPointerEnd(event),
    onCancel: () => clearTaskDragState(),
    documentDraggingClass: 'social-monitor-task-card-dragging',
  })

  const handleTaskDragOver = (group, task, event) => {
    if (!draggingTaskId.value || group?.readonly || draggingTaskId.value === task?.twitter_monitor_task_id) return
    const bounds = event.currentTarget.getBoundingClientRect()
    setTaskDropTarget({
      groupId: group?.id,
      targetTaskId: task.twitter_monitor_task_id,
      placement: event.clientY < bounds.top + bounds.height / 2 ? 'before' : 'after',
    })
    if (event.dataTransfer) event.dataTransfer.dropEffect = 'move'
  }

  const handleGroupTaskDragOver = (group, event) => {
    if (!draggingTaskId.value || group?.readonly || group?.tasks?.length) return
    setTaskDropTarget({ groupId: group.id, targetTaskId: '', placement: 'inside' })
    if (event.dataTransfer) event.dataTransfer.dropEffect = 'move'
  }

  const handleTaskDrop = async (group, task, event) => {
    const targetTaskId = String(task?.twitter_monitor_task_id || '').trim()
    const placement = taskDropPlacement.value
    if (!targetTaskId || draggingTaskId.value === targetTaskId || !placement || group?.readonly) return
    await dropTaskOnTarget({ groupId: group.id, targetTaskId, placement }, event)
  }

  const handleGroupTaskDrop = async (group, event) => {
    if (!draggingTaskId.value || group?.readonly) return
    await dropTaskOnTarget({ groupId: group.id, targetTaskId: '', placement: 'inside' }, event)
  }

  return {
    groupDropTargetId, groupDropPlacement, draggingTaskId, taskDropTargetId, taskDropPlacement,
    getEmptyTaskDropTargetId, clearGroupDragState, clearTaskDragState,
    handleGroupDragStart, handleGroupDragOver, handleGroupDrop,
    handleTaskDragStart, handleTaskDragOver, handleTaskDrop, handleGroupTaskDragOver, handleGroupTaskDrop,
  }
}
