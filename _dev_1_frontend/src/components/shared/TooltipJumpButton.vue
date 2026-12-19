<script setup>
defineProps({ label: { type: String, required: true } })
</script>

<template>
  <button type="button" class="tooltip-jump-btn" :aria-label="label">
    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M10.0002 5H8.2002C7.08009 5 6.51962 5 6.0918 5.21799C5.71547 5.40973 5.40973 5.71547 5.21799 6.0918C5 6.51962 5 7.08009 5 8.2002V15.8002C5 16.9203 5 17.4801 5.21799 17.9079C5.40973 18.2842 5.71547 18.5905 6.0918 18.7822C6.5192 19 7.07899 19 8.19691 19H15.8031C16.921 19 17.48 19 17.9074 18.7822C18.2837 18.5905 18.5905 18.2839 18.7822 17.9076C19 17.4802 19 16.921 19 15.8031V14M20 9V4M20 4H15M20 4L13 11" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
    </svg>
  </button>
</template>

<style scoped>
.tooltip-jump-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 16px;
  padding: 0;
  margin: 0 2px;
  border: none;
  background: transparent;
  color: color-mix(in srgb, var(--text-secondary) 84%, var(--accent-gold) 16%);
  cursor: pointer;
  vertical-align: -3px;
  transition: color 0.18s ease, transform 0.18s ease;
}

.tooltip-jump-btn:hover,
.tooltip-jump-btn:focus-visible {
  color: color-mix(in srgb, var(--text-primary) 88%, var(--accent-gold) 12%);
  transform: translateY(-1px);
  outline: none;
}

.tooltip-jump-btn svg {
  width: 13px;
  height: 13px;
  overflow: visible;
  shape-rendering: geometricPrecision;
}
</style>
