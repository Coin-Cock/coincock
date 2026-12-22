<script setup>
import { inject } from 'vue'

defineProps({ page: { type: String, required: true } })
const menu = inject('mobilePageMenu')
</script>

<template>
  <Teleport :to="menu?.target.value || 'body'" :disabled="!menu?.target.value">
    <section v-if="!menu || menu.activePage.value === page"
      class="trade-panel layout-docked-aside__aside layout-docked-menu">
      <slot />
    </section>
  </Teleport>
</template>
