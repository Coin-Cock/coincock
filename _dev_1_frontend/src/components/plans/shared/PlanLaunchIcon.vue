<script setup>
defineProps({ active: Boolean })
</script>

<template>
  <svg class="instant-order-icon plan-launch-icon" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" :stroke-width="active ? 2.1 : 1.6" stroke-linecap="round" stroke-linejoin="round"
    aria-hidden="true">
    <path d="M9,21H5l.81-3.25a2,2,0,0,1,.83-1.18l1.52-1" />
    <path d="M15.84,15.56l1.52,1a2,2,0,0,1,.83,1.18L19,21H15" />
    <line x1="12" y1="10" x2="12" y2="13" />
    <path d="M15,21H9L7.77,13a10,10,0,0,1,2.81-8.59l.71-.71a1,1,0,0,1,1.42,0l.71.71A10,10,0,0,1,16.23,13Z" />
  </svg>
</template>

<style scoped>
.plan-launch-icon { width: 24px; height: 24px; flex-shrink: 0; }
</style>
