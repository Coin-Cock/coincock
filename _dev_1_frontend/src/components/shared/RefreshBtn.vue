<!-- src/components/common/RefreshBtn.vue -->
<script setup>
import { tGlobal } from '@/i18n'
defineProps({
  title: { type: String, default: tGlobal('ui.refresh_btn.tooltip.refresh') },
  loading: { type: Boolean, default: false },
  inline: { type: Boolean, default: false },
})
defineEmits(['click'])
</script>

<template>
  <span class="refresh-btn" :class="{ 'refresh-btn--inline': inline }" @click="$emit('click')" :title="title">
    <svg
      xmlns="http://www.w3.org/2000/svg"
      width="14"
      height="14"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="2"
      stroke-linecap="round"
      stroke-linejoin="round"
      :class="{ 'is-loading': loading }"
    >
      <path d="M23 4v6h-6"></path>
      <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"></path>
    </svg>
  </span>
</template>

<style scoped>
.refresh-btn {
  cursor: pointer;
  color: var(--text-secondary);
  transition:
    transform 0.3s,
    color 0.2s;
  display: flex;
  align-items: center;
  /* 继承原本的绝对定位逻辑，确保放在 label-row 右侧 */
  position: absolute;
  right: 0;
  top: 0;
  height: 100%;
}

.refresh-btn--inline {
  position: static;
  height: auto;
}

.refresh-btn:hover {
  color: var(--accent-gold);
}

.refresh-btn:active svg {
  transform: rotate(180deg);
  transition: transform 0.3s;
}

/* 预留：如果是加载状态，一直转 */
.is-loading {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from {
    transform: rotate(0deg);
  }
  to {
    transform: rotate(360deg);
  }
}
</style>
