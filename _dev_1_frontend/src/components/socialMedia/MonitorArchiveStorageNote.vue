<script setup>
defineProps({
  noticeKey: { type: String, required: true },
  usage: { type: String, required: true },
  warning: Boolean,
})
</script>

<template>
  <p class="monitor-archive-storage-note">
    {{ $t(noticeKey) }}
    <span :class="{ 'is-warning': warning }">
      {{ $t('ui.app.text.telegram_monitor_history_storage_usage_param0', { p0: usage }) }}
    </span>
  </p>
</template>

<style scoped>
.monitor-archive-storage-note {
  display: flow-root;
  margin: 6px 0 0;
  color: var(--text-tertiary);
  font-size: 11px;
  line-height: 1.35;
  text-align: left;
}

.monitor-archive-storage-note span {
  float: right;
  margin-inline-start: 12px;
  text-align: right;
}

.monitor-archive-storage-note span.is-warning {
  color: var(--danger-color, #ef4444);
}
</style>
