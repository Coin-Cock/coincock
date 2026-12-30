<script setup>
defineProps({
  kind: { type: String, required: true },
  active: Boolean,
  disabled: Boolean,
  lockedClass: { type: [String, Array, Object], default: '' },
})
defineEmits(['toggle'])
</script>

<template>
  <div class="mixed-col flex-1">
    <div class="smart-btn-wrapper alert-icon-toggle-wrapper">
      <button
        type="button"
        class="smart-btn smart-btn-unified alert-icon-toggle-btn"
        :class="[{ active }, lockedClass]"
        :title="$t(kind === 'audio' ? 'strategy.strategy_alert.tooltip.audible_alarm' : 'strategy.strategy_alert.tooltip.system_pop_up_window')"
        :disabled="disabled"
        :aria-pressed="active"
        @click="$emit('toggle')"
      >
        <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <template v-if="kind === 'audio'">
            <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
            <path d="M13.73 21a2 2 0 0 1-3.46 0" />
          </template>
          <path v-else d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
        </svg>
      </button>
    </div>
  </div>
</template>

<style scoped>
.alert-icon-toggle-wrapper {
  height: 100%;
  width: 100%;
}
.alert-icon-toggle-btn {
  width: 100%;
  height: 100%;
  padding: 0;
  display: flex;
  align-items: center;
  justify-content: center;
}
.alert-icon-toggle-btn svg {
  pointer-events: none;
}
</style>
