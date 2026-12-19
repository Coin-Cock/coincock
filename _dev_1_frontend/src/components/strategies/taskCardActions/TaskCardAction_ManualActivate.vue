<script setup>
import { computed, ref } from 'vue'
import api from '@/services/api/client'
import { tGlobal } from '@/i18n'
import { useCancellingStatus } from '@/composables/tasks/useCancellingStatus'
import { getTwapActivationNoticeKey } from './twapActivationNotice'

const props = defineProps({
  task: { type: Object, required: true },
})

const isSubmitting = ref(false)
const { isTaskCancelling } = useCancellingStatus()
const timingNotice = computed(() => {
  const key = getTwapActivationNoticeKey(props.task)
  return key ? `\n\n${tGlobal(key)}` : ''
})
const shouldShow = computed(
  () =>
    !isTaskCancelling(props.task?.task_id) &&
    props.task?.status === 'WAITING' &&
    props.task?.can_manual_activate === true,
)

const handleClick = async (event) => {
  event?.stopPropagation?.()
  if (!shouldShow.value || isSubmitting.value) return
  if (!confirm(tGlobal('ui.task_list.dialog.confirm_manual_activate') + timingNotice.value)) return
  isSubmitting.value = true
  try {
    await api.post(`/tasks/${props.task.task_id}/manual_activate`)
    props.task.can_manual_activate = false
  } catch (error) {
    const message =
      error.response?.data?.detail || error.message || tGlobal('ui.task_list.message.network_error')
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
    :title="tGlobal('ui.task_card.tooltip.manual_activate') + timingNotice"
    :disabled="isSubmitting"
    @click="handleClick"
  >
    {{ tGlobal('ui.task_card.text.manual_activate') }}
  </button>
</template>
