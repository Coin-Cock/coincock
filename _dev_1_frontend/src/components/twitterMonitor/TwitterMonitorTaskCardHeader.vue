<script setup>
defineProps({
  collapsed: { type: Boolean, default: false },
})

const emit = defineEmits(['toggle-collapsed'])
</script>

<template>
  <header
    class="twitter-monitor-task-card-header"
    :class="{ 'is-collapsed': collapsed }"
    @click="emit('toggle-collapsed')"
  >
    <slot></slot>
  </header>
</template>
