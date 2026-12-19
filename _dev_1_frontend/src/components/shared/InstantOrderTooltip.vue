<script setup>
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'

defineProps({ task: Boolean })
</script>

<template>
  <FloatingTooltip placement="top" align="center" width="420px"
    :trigger-class="task ? 'instant-task-trigger' : 'instant-order-trigger'"
    tooltip-class="smart-floating-tooltip instant-order-tooltip">
    <slot />
    <template #content>
      <slot name="content">
        <template v-if="task">
          <div class="instant-tooltip-title">{{ $t('strategy.instant.task_tooltip_title') }}</div>
          <p class="instant-tooltip-body">{{ $t('strategy.instant.task_tooltip_body') }}</p>
        </template>
        <template v-else>
          <div class="instant-tooltip-title">{{ $t('strategy.instant.title') }}<span class="instant-tooltip-motto">{{ $t('strategy.instant.motto') }}</span></div>
          <p class="instant-tooltip-body">{{ $t('strategy.instant.tooltip_scope') }}</p>
          <p class="instant-tooltip-body">{{ $t('strategy.instant.tooltip_finish') }}</p>
          <p class="instant-tooltip-body">{{ $t('strategy.instant.tooltip_warning') }}</p>
          <p class="instant-tooltip-body">{{ $t('strategy.instant.tooltip_history') }}</p>
        </template>
      </slot>
    </template>
  </FloatingTooltip>
</template>

<style scoped>
.instant-task-trigger { display: inline-flex; align-items: center; margin-left: 4px; color: var(--accent-gold); cursor: help; }
:global(.floating-tooltip.smart-floating-tooltip.instant-order-tooltip) { white-space: normal; text-align: left; overflow-wrap: anywhere; max-width: calc(100vw - 24px); }
.instant-tooltip-title { font-weight: 700; color: var(--text-primary); }
.instant-tooltip-motto { color: var(--text-secondary); }
.instant-tooltip-body { color: var(--tooltip-text-secondary); margin: 12px 0 0; }
</style>
