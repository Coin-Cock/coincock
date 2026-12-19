<script>
import { reactive } from 'vue'

const pendingReplenishments = reactive(new Set())
</script>

<script setup>
import { computed, watch } from 'vue'
import { tGlobal } from '@/i18n'
import api from '@/services/api/client'
import { useToast } from '@/composables/shared/useToast'
import { useGlobalTasks } from '@/composables/tasks/useGlobalTasks'
import {
  getTrayDebugTextFromIndex,
  getTrayPlaceholderDisplayText,
  isTrayFilledTask,
  usePlanStore,
} from '@/composables/plan/usePlanStore'

const props = defineProps({
  planId: { type: String, required: true },
  slotIndex: { type: Number, required: true },
  trayIndex: { type: Number, required: true },
  strategy: { type: String, required: true },
  placeholder: { type: Object, default: null },
  disabled: Boolean,
})

const { addToast } = useToast()
const { fetchGlobalTasks, globalTasks } = useGlobalTasks()
const { localPlans } = usePlanStore()
const trayKey = computed(() => JSON.stringify([props.planId, props.slotIndex, props.trayIndex]))
const pending = computed(() => pendingReplenishments.has(trayKey.value))
const filled = computed(() => isTrayFilledTask(props.placeholder))
const tooltip = computed(() => tGlobal('plan.cfswing_auto_order_reissue.text.click_to_reissue'))
const label = computed(() =>
  getTrayPlaceholderDisplayText(
    props.placeholder,
    tGlobal('plan.cfswing_auto_order_reissue.text.automatically_reissued_position_changes'),
  ),
)

const replenish = async () => {
  if (props.disabled || filled.value || pending.value) return
  const { planId, slotIndex, trayIndex, strategy } = props
  const key = trayKey.value
  const remoteTray = () =>
    globalTasks.value[planId]?.plan_state?.tr?.find(
      (tray) => tray.s === slotIndex && tray.i === trayIndex,
    )
  const livePlan = () => localPlans.value.find((candidate) => candidate.plan_id === planId)
  const trayRevision = remoteTray()?.u ?? null
  const body = { slot_index: slotIndex, strategy, tray_revision: trayRevision }
  pendingReplenishments.add(key)

  let childId
  while (livePlan()?.status === 'RUNNING') {
    try {
      const { data } = await api.post(`/plans/${planId}/slots/reissue-auto-order`, body)
      childId = data.child_id
      break
    } catch (error) {
      const status = error.response?.status
      // 网络中断时沿用同一个空卡槽版本，后端会识别重复请求。
      if (!status || status >= 500 || status === 408) {
        await new Promise((resolve) => setTimeout(resolve, 1500))
        continue
      }
      addToast({
        preference: 'cfswing_reissue',
        title: tGlobal('plan.cfswing_auto_order_reissue.text.failed'),
        message: tGlobal('plan.cfswing_auto_order_reissue.text.unavailable'),
        type: 'error',
      })
      break
    }
  }

  if (!childId) {
    pendingReplenishments.delete(key)
    void fetchGlobalTasks()
    return
  }

  const isTraySettled = () => {
    const plan = livePlan()
    if (!plan || plan.status !== 'RUNNING') return true
    const slot = plan.slots?.find((candidate) => candidate.index === slotIndex)
    if (!slot) return true
    if (globalTasks.value[childId] && slot.tasks?.some((task) => task.task_id === childId)) {
      return true
    }
    // 补发的任务已被删除时，新的空卡槽可以接受下一次补发。
    const tray = remoteTray()
    return Boolean(tray && !tray.t && tray.u !== trayRevision)
  }
  if (isTraySettled()) {
    pendingReplenishments.delete(key)
  } else {
    const stop = watch(isTraySettled, (settled) => {
      if (!settled) return
      pendingReplenishments.delete(key)
      stop()
    }, { flush: 'post' })
  }
  void fetchGlobalTasks()
}
</script>

<template>
  <div
    class="empty-slot-hint sub-empty empty-auto-order-tray"
    :data-tray-debug="getTrayDebugTextFromIndex(trayIndex)"
  >
    <span>{{ label }}</span>
    <button
      v-if="!filled"
      type="button"
      class="auto-order-reissue-button"
      :disabled="disabled || pending"
      :aria-busy="pending"
      :title="tooltip"
      :aria-label="tooltip"
      @click.stop="replenish"
    >
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="1.5"
        stroke-linecap="round"
        stroke-linejoin="round"
        aria-hidden="true"
      >
        <path d="M21.96 13.4199C21.8233 12.3214 21.326 11.2993 20.546 10.5139C19.766 9.72844 18.7474 9.22406 17.65 9.07977C17.1768 7.75468 16.2529 6.63824 15.0399 5.92523C13.8269 5.21223 12.4019 4.94801 11.0139 5.17914C9.62597 5.41026 8.36341 6.12202 7.4469 7.18964C6.53039 8.25726 6.01826 9.61302 6 11.02C4.93913 11.02 3.92172 11.4412 3.17157 12.1913C2.42142 12.9415 2 13.9591 2 15.02C2 16.0808 2.42142 17.0982 3.17157 17.8483C3.92172 18.5985 4.93913 19.02 6 19.02H12" />
        <path d="M18.7793 15V23" />
        <path d="M21.98 19.8L18.7801 23L15.5801 19.8" />
      </svg>
    </button>
  </div>
</template>

<style scoped>
.empty-auto-order-tray.empty-slot-hint,
div.empty-auto-order-tray.empty-slot-hint:hover {
  padding-inline: 78px;
  border-color: var(--plan-border-color, var(--border-color));
  color: var(--text-tertiary);
  cursor: default;
}
.empty-auto-order-tray span {
  opacity: 0.5;
}
.auto-order-reissue-button {
  position: absolute;
  right: 50px;
  top: 50%;
  transform: translateY(-50%);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--text-tertiary);
  cursor: pointer;
}
.auto-order-reissue-button svg {
  width: 18px;
  height: 18px;
}
.auto-order-reissue-button:enabled:hover {
  color: var(--accent-gold);
}
.auto-order-reissue-button:enabled:hover svg {
  stroke-width: 2;
}
.auto-order-reissue-button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
