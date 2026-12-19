<script setup>
import { toRefs } from 'vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'

defineOptions({ inheritAttrs: false })

const props = defineProps(['alertManualRefresh', 'alertPreviewValue', 'previewLabel'])

const { alertManualRefresh, alertPreviewValue, previewLabel } = toRefs(props)
</script>

<template>
  <div class="label-row order-entry-row-label">
    <label>{{ previewLabel }}</label>
    <RefreshBtn @click="alertManualRefresh" />
  </div>
  <div class="input-wrapper read-only-wrapper">
    <span class="price-value">{{ alertPreviewValue }}</span>
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
