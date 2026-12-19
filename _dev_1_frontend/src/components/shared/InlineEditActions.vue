<script setup>
defineProps({
  confirmLabel: { type: String, required: true },
  cancelLabel: { type: String, required: true },
  positionStatsTooltip: { type: Boolean, default: false },
})
const emit = defineEmits(['confirm', 'cancel'])
</script>

<template>
  <div class="inline-edit-actions">
    <button
      type="button"
      class="inline-edit-actions__button inline-edit-actions__button--cancel"
      :aria-label="cancelLabel"
      :data-position-stats-tooltip="positionStatsTooltip ? cancelLabel : null"
      @mousedown.stop.prevent
      @click.stop="emit('cancel')"
    >
      <svg viewBox="0 0 18 18" aria-hidden="true"><path d="M4.6 4.6 13.4 13.4M13.4 4.6 4.6 13.4" /></svg>
    </button>
    <button
      type="button"
      class="inline-edit-actions__button inline-edit-actions__button--confirm"
      :aria-label="confirmLabel"
      :data-position-stats-tooltip="positionStatsTooltip ? confirmLabel : null"
      @mousedown.stop.prevent
      @click.stop="emit('confirm')"
    >
      <svg viewBox="0 0 18 18" aria-hidden="true"><path d="M3.2 9.3 7.2 13.2 14.8 4.9" /></svg>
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
</style>
