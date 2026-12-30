<script setup>
import { computed } from 'vue'

const props = defineProps({
  confirmLabel: { type: String, required: true },
  cancelLabel: { type: String, required: true },
  positionStatsTooltip: { type: Boolean, default: false },
  confirmFirst: Boolean,
  confirmDisabled: Boolean,
  cancelDisabled: Boolean,
})
const emit = defineEmits(['confirm', 'cancel'])
const actions = computed(() => {
  const confirm = { name: 'confirm', label: props.confirmLabel, disabled: props.confirmDisabled }
  const cancel = { name: 'cancel', label: props.cancelLabel, disabled: props.cancelDisabled }
  return props.confirmFirst ? [confirm, cancel] : [cancel, confirm]
})
</script>

<template>
  <div class="inline-edit-actions">
    <button
      v-for="action in actions"
      :key="action.name"
      type="button"
      class="inline-edit-actions__button"
      :class="'inline-edit-actions__button--' + action.name"
      :disabled="action.disabled"
      :aria-label="action.label"
      :title="positionStatsTooltip ? undefined : action.label"
      :data-position-stats-tooltip="positionStatsTooltip ? action.label : null"
      @mousedown.stop.prevent
      @click.stop="emit(action.name)"
    >
      <svg viewBox="0 0 18 18" aria-hidden="true">
        <path v-if="action.name === 'confirm'" d="M3.2 9.3 7.2 13.2 14.8 4.9" />
        <path v-else d="M4.6 4.6 13.4 13.4M13.4 4.6 4.6 13.4" />
      </svg>
    </button>
  </div>
</template>

<style scoped>
.inline-edit-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}

.inline-edit-actions__button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border: none;
  background: transparent;
  cursor: pointer;
}

.inline-edit-actions__button svg {
  width: 20px;
  height: 20px;
  fill: none;
  stroke: currentColor;
  stroke-width: 2.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.inline-edit-actions__button--confirm { color: var(--accent-green); }
.inline-edit-actions__button--cancel { color: var(--accent-red); }
.inline-edit-actions__button:disabled { cursor: default; opacity: .45; }
</style>
