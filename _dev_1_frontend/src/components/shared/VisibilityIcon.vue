<script setup>
defineProps({
  visible: Boolean,
})
</script>

<template>
  <svg
    viewBox="0 0 24 24"
    :width="visible ? 14 : 16"
    :height="visible ? 14 : 16"
    fill="none"
    stroke="currentColor"
    :stroke-width="visible ? 2 : 2.4"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    <template v-if="visible">
      <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
      <circle cx="12" cy="12" r="3" />
    </template>
    <template v-else>
      <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24" />
      <line x1="2" y1="2" x2="22" y2="22" />
    </template>
  </svg>
</template>
