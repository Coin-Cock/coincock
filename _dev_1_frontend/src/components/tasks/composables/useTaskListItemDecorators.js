import { useTaskListAlertStash } from '@/components/tasks/composables/useTaskListAlertStash'

export const useTaskListItemDecorators = (options) => {
  const {
    isTaskHiddenByAlertStash,
    isAlertChildrenStashed,
    getStashedChildCountForParent,
    toggleAlertChildrenStash,
    cleanupAlertTaskStashState,
  } = useTaskListAlertStash(options)

  return {
    isTaskHidden: isTaskHiddenByAlertStash,
    isTaskStacked: isAlertChildrenStashed,
    getTaskStackLayerCount: getStashedChildCountForParent,
    toggleTaskStackedState: toggleAlertChildrenStash,
    cleanupTaskDecoratorState: cleanupAlertTaskStashState,
  }
}
