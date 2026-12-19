import { computed, ref } from 'vue'

const highlightedSlot = ref(null)

export const dispatchPlanSlotHighlight = (planId = '', slotIndex = null) => {
  const id = String(planId || '').trim()
  highlightedSlot.value = id && slotIndex !== null
    ? { planId: id, slotIndex: Number(slotIndex) }
    : null
}

export const usePlanSlotHighlight = (getPlanId, getSlotIndex) => computed(() =>
  highlightedSlot.value !== null &&
  highlightedSlot.value.planId === String(getPlanId() || '').trim() &&
  highlightedSlot.value.slotIndex === Number(getSlotIndex()),
)
