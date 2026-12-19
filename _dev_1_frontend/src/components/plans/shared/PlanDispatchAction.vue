<script setup>
import InstantOrderAction from '@/components/shared/InstantOrderAction.vue'
import PlanLaunchIcon from './PlanLaunchIcon.vue'

defineProps({ modelValue: Boolean, disabled: Boolean })
defineEmits(['update:modelValue'])
</script>

<template>
  <InstantOrderAction class="plan-dispatch-action" available :model-value="modelValue" :disabled="disabled"
    label-key="plan.manual_dispatch.text.auto_dispatch"
    @update:model-value="$emit('update:modelValue', $event)">
    <template #icon><PlanLaunchIcon :active="modelValue" /></template>
    <template #tooltip>
      <div class="plan-dispatch-tooltip">{{ $t(modelValue
        ? 'plan.manual_dispatch.tooltip.auto_dispatch_active'
        : 'plan.manual_dispatch.tooltip.auto_dispatch_inactive') }}</div>
    </template>
    <slot />
  </InstantOrderAction>
</template>

<style scoped>
.plan-dispatch-action :deep(.instant-order-toggle.active) { color: var(--text-primary); }
.plan-dispatch-action :deep(.instant-order-outline > path) { stroke: var(--text-primary); }
.plan-dispatch-tooltip { white-space: pre-line; }
</style>
