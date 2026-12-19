import { watch } from 'vue'

export const CF_MERGE_TERMINAL = new Set(['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'])

export const eligibleMergeSlots = (state, tasks, planId, localSlots = []) => {
  return [...(state?.slots || [])].sort((a, b) => a.index - b.index)
}

export const mergeSlotStatus = (state, tasks, index) => {
  if (state.slots?.find((slot) => slot.index === index)?.has_pending_config
    || Object.values(tasks).some((task) => Number(task.params?._si) === index && !CF_MERGE_TERMINAL.has(task.status))) return 'pending'
  return Number(state.slots_data?.[String(index)]?.net_qty || 0) <= 0 ? 'empty' : 'ready'
}

// 编号变更时，用后端仓位及任务关系整体替换本地视图，避免按旧编号复用卡片。
export const useCfSwingMergeSync = (getPlan, getRemote, getTasks, localPlans) => {
  watch(() => getRemote()?.plan_state?.slot_merge_revision, (revision) => {
    if (!revision) return
    const local = localPlans.value.find((plan) => plan.plan_id === getPlan().plan_id)
    if (!local || local.slot_merge_revision === revision) return
    const remote = getRemote()
    local.slots = remote.plan_state.slots.map((slot) => ({
      ...slot,
      tasks: Object.values(getTasks()).filter((task) => task.parent_id === local.plan_id
        && Number(task.params?._si) === Number(slot.index)),
    }))
    local.slot_merge_revision = revision
  }, { immediate: true, flush: 'sync' })
}
