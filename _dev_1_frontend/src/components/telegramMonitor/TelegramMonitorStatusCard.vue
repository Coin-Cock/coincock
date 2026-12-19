<script setup>
defineProps({
  titleKey: { type: String, required: true },
  bodyKey: { type: String, required: true },
  buttonKey: { type: String, required: true },
  busy: { type: Boolean, default: false },
})

const emit = defineEmits(['action'])
</script>

<template>
  <section class="trade-panel telegram-monitor-status-card">
    <div class="telegram-monitor-status-card__content">
      <h3 class="telegram-monitor-status-card__title">{{ $t(titleKey) }}</h3>
      <p class="telegram-monitor-status-card__body">{{ $t(bodyKey) }}</p>
    </div>
    <button
      type="button"
      class="telegram-monitor-status-card__button"
      :disabled="busy"
      @click="emit('action')"
    >
      {{ $t(buttonKey) }}
    </button>
  </section>
</template>

<style scoped>
.telegram-monitor-status-card {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 18px;
  padding: 18px;
}

.telegram-monitor-status-card__content {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.telegram-monitor-status-card__title {
  margin: 0;
  color: var(--text-primary);
  font-size: 15px;
  font-weight: 700;
  line-height: 1.35;
}

.telegram-monitor-status-card__body {
  margin: 0;
  color: var(--text-secondary);
  font-size: 13px;
  line-height: 1.7;
}

.telegram-monitor-status-card__button {
  align-self: center;
  min-height: 32px;
  padding: 0 18px;
  border: 1px solid #3390ec;
  border-radius: 999px;
  background: color-mix(in srgb, #3390ec 12%, var(--bg-card));
  color: #3390ec;
  font-size: 13px;
  font-weight: 700;
  line-height: 1;
  cursor: pointer;
  transition: transform 0.2s ease, opacity 0.2s ease, background-color 0.2s ease;
}

.telegram-monitor-status-card__button:hover:not(:disabled) {
  transform: translateY(-1px);
  background: color-mix(in srgb, #3390ec 18%, var(--bg-card));
}

.telegram-monitor-status-card__button:disabled {
  cursor: not-allowed;
  opacity: 0.58;
}
</style>
