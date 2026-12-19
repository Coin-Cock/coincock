<script setup>
import { computed, ref } from 'vue'
import { tGlobal } from '@/i18n'
import api from '@/services/api/client'
import { usePlanStore } from '@/composables/plan/usePlanStore'
import { useGlobalTasks } from '@/composables/tasks/useGlobalTasks'
import PlanLaunchIcon from '../shared/PlanLaunchIcon.vue'

const props = defineProps({
  planId: { type: String, required: true },
  slotData: { type: Object, required: true },
  disabled: Boolean,
})
const { localPlans, applyRemotePlanSnapshot } = usePlanStore()
const { fetchGlobalTasks } = useGlobalTasks()
const submitting = ref(false)
const plan = computed(() => localPlans.value.find((item) => item.plan_id === props.planId))
const visible = computed(() =>
  plan.value?.params?.autoDispatch === false && props.slotData.autoDispatch !== true,
)
const hasWaitingTasks = computed(() =>
  props.slotData.tasks?.some((task) => !task.isPlaceholder && task.status === 'WAITING_DISPATCH'),
)
const showWaitingHint = computed(() => plan.value?.status !== 'DRAFT' && hasWaitingTasks.value)
const tooltipKey = computed(() => hasWaitingTasks.value
  ? 'plan.manual_dispatch.tooltip.dispatch_slot'
  : 'plan.manual_dispatch.tooltip.dispatch_slot_empty',
)
const unavailable = computed(() =>
  !visible.value || props.disabled || submitting.value || props.slotData.isLocked ||
  plan.value?.status !== 'RUNNING' ||
  !hasWaitingTasks.value,
)

const dispatchSlot = async () => {
  if (unavailable.value) return
  submitting.value = true
  try {
    const { data } = await api.post(`/plans/${props.planId}/slots/${props.slotData.index}/dispatch`)
    if (data.plan) applyRemotePlanSnapshot(data.plan)
    await fetchGlobalTasks()
  } catch (error) {
    const detail = error?.response?.data?.detail
    const reason = detail?.code
      ? tGlobal(`plan.manual_dispatch.dialog.${detail.code}`)
      : detail || error.message
    alert(tGlobal('plan.manual_dispatch.dialog.dispatch_failed', { p0: reason }))
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <button v-if="visible" type="button" class="slot-dispatch-button add-slot-hint-anchor"
    :class="{ 'has-waiting-tasks': showWaitingHint }"
    :disabled="unavailable" :aria-busy="submitting"
    :title="$t(tooltipKey)"
    :aria-label="$t(tooltipKey)" @click.stop="dispatchSlot">
    <PlanLaunchIcon :active="showWaitingHint" />
    <span v-if="showWaitingHint" class="exclamation-icon" aria-hidden="true">{{
      $t('plan.manual_dispatch.text.pending_dispatch_indicator')
    }}</span>
  </button>
</template>

<style scoped>
.slot-dispatch-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--text-tertiary);
  cursor: pointer;
}
.slot-dispatch-button :deep(svg) { width: 18px; height: 18px; }
.slot-dispatch-button.has-waiting-tasks { color: var(--text-primary); }
.slot-dispatch-button:disabled { cursor: not-allowed; }
</style>
