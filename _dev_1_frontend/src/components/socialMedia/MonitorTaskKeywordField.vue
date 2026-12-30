<script setup>
import { computed } from 'vue'

const props = defineProps({
  kind: { type: String, required: true },
  fields: { type: Array, required: true },
  globalFields: { type: Array, default: () => [] },
})

const labelKey = computed(() => `ui.app.text.social_monitor_task_${props.kind}_field`)
</script>

<template>
  <div class="monitor-task-keyword-field">
    <i18n-t :keypath="labelKey" tag="span" scope="global" class="monitor-task-keyword-field__label">
      <template #prefix>
        <span :class="`is-${kind}`">{{ $t(`${labelKey}_prefix`) }}</span>
      </template>
    </i18n-t>
    <strong class="monitor-task-keyword-field__values">
      {{ fields.join(', ') || $t('ui.app.text.social_monitor_task_keyword_empty') }}<template
        v-for="(field, index) in globalFields"
        :key="index"
      >, <span class="monitor-task-keyword-field__global">{{ field }}</span></template>
    </strong>
  </div>
</template>

<style scoped>
.monitor-task-keyword-field {
  display: flex;
  min-width: 0;
  align-items: baseline;
  gap: var(--task-card-label-gap);
}

.monitor-task-keyword-field__label {
  flex: 0 0 auto;
  color: var(--text-secondary);
  font-weight: 500;
}

.monitor-task-keyword-field__label .is-blacklist {
  color: var(--accent-red);
}

.monitor-task-keyword-field__label .is-whitelist {
  color: color-mix(in srgb, var(--accent-blue-base) 82%, var(--text-primary));
}

.monitor-task-keyword-field__values {
  min-width: 0;
  color: var(--text-primary);
  font-family: var(--font-binance);
  font-weight: 500;
  overflow-wrap: anywhere;
}

.monitor-task-keyword-field__global {
  color: var(--text-secondary);
}
</style>
