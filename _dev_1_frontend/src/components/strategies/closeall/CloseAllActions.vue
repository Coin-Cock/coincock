<script setup>
import { computed, ref, watch } from 'vue'
import api from '@/services/api/client'
import { useCancellingStatus } from '@/composables/tasks/useCancellingStatus'
import { closeAllText as text } from './closeAllConfig'
const props = defineProps({ task: Object })
const submitting = ref(false)
const response = ref(null)
const { isTaskCancelling } = useCancellingStatus()
const state = computed(() => response.value?.closeall_state || props.task.closeall_state)
const visible = computed(
  () =>
    props.task.strategy_name === 'closeall' &&
    (response.value?.status || props.task.status) === 'PAUSED' &&
    state.value?.awaitingConfirmation &&
    !isTaskCancelling(props.task.task_id),
)
watch(
  () => [props.task.status, props.task.closeall_state],
  () => {
    if (!response.value || !props.task.closeall_state) return
    const current = props.task.closeall_state
    if (current.revision < response.value.closeall_state.revision) return
    if (response.value.status === 'RUNNING' && props.task.status === 'PAUSED') return
    if (
      current.revision === response.value.closeall_state.revision &&
      response.value.closeall_state.scanError &&
      !current.scanError
    )
      return
    response.value = null
  },
)
const busy = computed(() => submitting.value || state.value?.busy)
const act = async (operation) => {
  if (busy.value || !visible.value) return
  if (operation === 'update' && !confirm(text('update_confirmation'))) return
  submitting.value = true
  try {
    const result = await api.post(
      `/tasks/${props.task.task_id}/closeall/${operation}`,
      operation === 'confirm' ? { revision: state.value.revision } : undefined,
    )
    response.value = result.data
  } catch (error) {
    const code = error.response?.data?.detail?.code
    if (operation === 'update')
      response.value = {
        status: 'PAUSED',
        closeall_state: { ...state.value, scanError: true, busy: false },
      }
    alert(text(['invalid_task', 'not_ready', 'scan_failed'].includes(code) ? code : 'scan_failed'))
  } finally {
    submitting.value = false
  }
}
</script>
<template>
  <template v-if="visible">
    <button class="force-trigger-btn closeall-update" :disabled="busy" @click.stop="act('update')">
      {{ text('update') }}
    </button>
    <button
      class="force-trigger-btn closeall-confirm"
      :disabled="busy || state.scanError"
      @click.stop="act('confirm')"
    >
      {{ text('confirm') }}
    </button>
  </template>
</template>
<style scoped>
.closeall-update {
  border-color: var(--accent-green);
  color: var(--accent-green);
}
.closeall-update:hover {
  background: color-mix(in srgb, var(--accent-green) 12%, transparent);
  color: var(--accent-green);
  box-shadow: none;
}
.closeall-confirm:not(:disabled) {
  animation: pulse-linked-highlight-gold 1.5s infinite ease-in-out;
}
@media (prefers-reduced-motion: reduce) {
  .closeall-confirm:not(:disabled) {
    animation: none;
    box-shadow: 0 0 6px var(--accent-gold);
  }
}
</style>
