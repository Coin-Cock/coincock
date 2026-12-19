<script setup>
import { computed } from 'vue'
import { tGlobal } from '@/i18n'
import { parseCompositeDirectAlertIdsFromTask } from '@/components/strategies/shared/alertCompositeTaskRefs'

const props = defineProps({
  task: { type: Object, required: true },
  isAlertChildrenStashed: { type: Boolean, default: false },
  alertStashedChildCount: { type: Number, default: 0 },
})

const emit = defineEmits(['toggle'])

const ALERT_ACTIONABLE_STATUSES = ['RUNNING', 'WAITING', 'PENDING', 'PAUSED', 'WAITING_DISPATCH']

const shouldShow = computed(() => {
  if (props.task?.strategy_name !== 'alert') return false
  const status = String(props.task?.status || '').trim().toUpperCase()
  if (!ALERT_ACTIONABLE_STATUSES.includes(status)) return false
  return parseCompositeDirectAlertIdsFromTask(props.task).length > 0
})

const buttonTitle = computed(() => {
  if (props.isAlertChildrenStashed) {
    if (props.alertStashedChildCount > 0) {
      return tGlobal('ui.task_card.tooltip.unstash_alert_children_param0', {
        p0: props.alertStashedChildCount,
      })
    }
    return tGlobal('ui.task_card.tooltip.unstash_alert_children')
  }

  if (props.alertStashedChildCount > 0) {
    return tGlobal('ui.task_card.tooltip.stash_alert_children_param0', {
      p0: props.alertStashedChildCount,
    })
  }
  return tGlobal('ui.task_card.tooltip.stash_alert_children')
})
const buttonText = computed(() =>
  props.isAlertChildrenStashed
    ? tGlobal('plan.plan_card_tree.button.expand_plans')
    : tGlobal('plan.plan_card_tree.button.collapse_plans'),
)

const handleClick = (event) => {
  event?.stopPropagation?.()
  emit('toggle', event)
}
</script>

<template>
  <button
    v-if="shouldShow"
    class="trading-toggle-pill-btn stash-alert-btn"
    :title="buttonTitle"
    @click="handleClick"
  >
    {{ buttonText }}
  </button>
</template>

<style scoped>
.stash-alert-btn {
  order: 19;
  flex: 0 0 auto;
}
</style>
