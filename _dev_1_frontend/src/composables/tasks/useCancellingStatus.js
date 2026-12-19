import { tGlobal } from '@/i18n'
import { ref } from 'vue'

const cancellingTaskMap = ref({})
const cancellingPlanMap = ref({})

const markTaskCancelling = (taskId) => {
  if (!taskId) return
  cancellingTaskMap.value = { ...cancellingTaskMap.value, [taskId]: Date.now() }
}

const clearTaskCancelling = (taskId) => {
  if (!taskId || !cancellingTaskMap.value[taskId]) return
  const next = { ...cancellingTaskMap.value }
  delete next[taskId]
  cancellingTaskMap.value = next
}

const markPlanCancelling = (planId) => {
  if (!planId) return
  cancellingPlanMap.value = { ...cancellingPlanMap.value, [planId]: Date.now() }
}

const clearPlanCancelling = (planId) => {
  if (!planId || !cancellingPlanMap.value[planId]) return
  const next = { ...cancellingPlanMap.value }
  delete next[planId]
  cancellingPlanMap.value = next
}

const isTaskCancelling = (taskId) => Boolean(taskId && cancellingTaskMap.value[taskId])
const isPlanCancelling = (planId) => Boolean(planId && cancellingPlanMap.value[planId])

const getCancellingText = () => tGlobal('ui.use_cancelling_status.text.canceling')

export function useCancellingStatus() {
  return {
    markTaskCancelling,
    clearTaskCancelling,
    markPlanCancelling,
    clearPlanCancelling,
    isTaskCancelling,
    isPlanCancelling,
    getCancellingText,
  }
}
