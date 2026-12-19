<script setup>
defineProps({ descending: { type: Boolean, default: false } })
</script>
<template>
  <div class="range-separator range-arrow-separator" :aria-label="$t(descending ? 'plan.plan_scaled.text.is_price_range_descending' : 'plan.plan_scaled.text.low_to_high')">
    <svg viewBox="0 0 20 20" class="range-arrow-svg" xmlns="http://www.w3.org/2000/svg">
      <polygon :points="descending ? '6.2,0.0 16.7,10.0 6.2,20.0 10.8,10.0' : '13.8,0.0 3.3,10.0 13.8,20.0 9.2,10.0'" />
    </svg>
  </div>
</template>
<style scoped>
.range-arrow-separator { display: inline-flex; align-items: center; justify-content: center; }
.range-arrow-svg { width: 16px; height: 16px; shape-rendering: geometricPrecision; }
.range-arrow-svg polygon { fill: rgba(182, 194, 214, 0.92); }
:global([data-theme='light']) .range-arrow-svg polygon { fill: var(--text-secondary); }
</style>
