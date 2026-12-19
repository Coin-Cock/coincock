<script setup>
import { computed, ref } from 'vue'
import api from '@/services/api/client'
import { tGlobal } from '@/i18n'
import { useCancellingStatus } from '@/composables/tasks/useCancellingStatus'

const props = defineProps({
  task: { type: Object, required: true },
})

const emit = defineEmits(['submitted'])

const isSubmitting = ref(false)
const { isTaskCancelling } = useCancellingStatus()

const shouldShow = computed(() => {
  const strategyName = String(props.task?.strategy_name || '')
    .trim()
    .toLowerCase()
  const status = String(props.task?.status || '')
    .trim()
    .toUpperCase()
  return (
    !isTaskCancelling(props.task?.task_id) &&
    ['twap', 'twbp', 'pm_twap', 'pm_twbp'].includes(strategyName) &&
    status === 'RUNNING'
  )
})

const buttonTitle = computed(() => tGlobal('ui.task_card.tooltip.force_fill_remaining_twap_tail'))

const handleClick = async (event) => {
  event?.stopPropagation?.()
  if (!shouldShow.value || isSubmitting.value) return
  if (!confirm(tGlobal('ui.task_list.dialog.confirm_force_fill_remaining_twap'))) return

  isSubmitting.value = true
  try {
    await api.post(`/tasks/${props.task.task_id}/force_fill_remaining`)
    if (props.task && typeof props.task === 'object') {
      props.task.status = 'SETTLING'
      props.task.progress = tGlobal('ui.task_card.text.settling_force_fill_remaining')
    }
    emit('submitted', props.task?.task_id)
  } catch (e) {
    const message =
      e.response?.data?.detail || e.message || tGlobal('ui.task_list.message.network_error')
    alert(tGlobal('ui.task_list.dialog.operation_failed_param0', { p0: message }))
  } finally {
    isSubmitting.value = false
  }
}
</script>

<template>
  <button
    v-if="shouldShow"
    class="force-trigger-btn"
    :title="buttonTitle"
    :disabled="isSubmitting"
    @click="handleClick"
  >
    {{ tGlobal('ui.task_card.text.force_fill_remaining') }}
  </button>
</template>
