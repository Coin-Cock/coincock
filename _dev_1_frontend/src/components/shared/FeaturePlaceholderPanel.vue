<script setup>
defineProps({
  titleKey: {
    type: String,
    required: true,
  },
  descriptionKey: {
    type: String,
    required: true,
  },
})
</script>

<template>
  <section class="trade-panel placeholder-panel">
    <div class="placeholder-panel__eyebrow">
      {{ $t('ui.app.text.sidebar_placeholder_eyebrow') }}
    </div>
    <h1 class="placeholder-panel__title">{{ $t(titleKey) }}</h1>
    <p class="placeholder-panel__description">{{ $t(descriptionKey) }}</p>
    <div class="placeholder-panel__footnote">
      {{ $t('ui.app.text.sidebar_placeholder_footnote') }}
    </div>
  </section>
</template>

<style scoped>
.placeholder-panel {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding-top: 28px;
}

.placeholder-panel__eyebrow {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.12em;
  color: var(--accent-gold);
  text-transform: uppercase;
}

.placeholder-panel__title {
  margin: 0;
  font-size: 28px;
  line-height: 1.1;
  color: var(--text-primary);
}

.placeholder-panel__description {
  margin: 0;
  font-size: 14px;
  line-height: 1.8;
  color: var(--text-secondary);
}

.placeholder-panel__footnote {
  padding-top: 14px;
  border-top: 1px solid var(--border-color);
  font-size: 12px;
  line-height: 1.6;
  color: var(--text-tertiary);
}
</style>
