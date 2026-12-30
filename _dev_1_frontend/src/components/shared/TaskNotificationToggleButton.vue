<script setup>
defineProps({
  kind: { type: String, required: true },
  active: Boolean,
  disabled: Boolean,
})
const emit = defineEmits(['toggle'])
</script>

<template>
  <button
    type="button"
    class="task-notification-toggle"
    :class="{ active }"
    :title="$t(kind === 'audio'
      ? 'strategy.strategy_alert.tooltip.audible_alarm'
      : 'strategy.strategy_alert.tooltip.system_pop_up_window')"
    :aria-pressed="active"
    :disabled="disabled"
    @click.stop="emit('toggle')"
  >
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
      stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <template v-if="kind === 'audio'">
        <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
        <path d="M13.73 21a2 2 0 0 1-3.46 0" />
      </template>
      <path v-else d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
    </svg>
  </button>
</template>

<style scoped>
.task-notification-toggle {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  width: 11px;
  height: 11px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-tertiary);
  cursor: pointer;
  transition: color 0.2s ease, transform 0.2s ease;
}

.task-notification-toggle svg { width: 100%; height: 100%; pointer-events: none; }
.task-notification-toggle:hover:enabled { color: var(--text-primary); transform: scale(1.1); }
.task-notification-toggle.active { color: var(--accent-gold); }
.task-notification-toggle.active:hover:enabled { color: var(--accent-gold); }
.task-notification-toggle:disabled { cursor: wait; }
</style>
