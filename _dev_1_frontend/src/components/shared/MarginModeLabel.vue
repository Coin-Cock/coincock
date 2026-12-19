<script setup>
defineProps({ mode: { type: String, default: '' } })
</script>

<template>
  <span v-if="mode === 'cross' || mode === 'isolated'" class="margin-mode-label">{{ $t(`ui.app.text.okx_margin_mode_${mode}`) }}</span>
</template>

<style scoped>
.margin-mode-label { color: var(--accent-gold); margin-left: 5px; white-space: nowrap; }
</style>
