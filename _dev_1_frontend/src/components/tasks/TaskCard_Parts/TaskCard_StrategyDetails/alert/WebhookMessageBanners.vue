<script setup>
import { computed } from 'vue'
import { isWebhookTask, webhookText } from '@/components/strategies/alert/objects/webhook/webhookDisplay'

const props = defineProps({
  task: { type: Object, required: true },
})

const messages = computed(() =>
  isWebhookTask(props.task) ? props.task.realtime_stats?.webhook_messages : [],
)
</script>

<template>
  <div v-for="entry in messages" :key="entry.message" class="error-message webhook-message-banner">
    <span class="webhook-message-banner__icon">{{ webhookText('message_icon') }}</span>
    <span class="webhook-message-banner__text">{{ entry.message }}</span>
    <span class="webhook-message-banner__count">{{ webhookText('message_count', { count: entry.count }) }}</span>
  </div>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
<style scoped>
.webhook-message-banner {
  display: flex;
  align-items: flex-start;
  gap: 6px;
}
.webhook-message-banner__text {
  min-width: 0;
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}
.webhook-message-banner__count {
  margin-left: auto;
  padding-left: 8px;
  white-space: nowrap;
}
.webhook-message-banner__icon,
.webhook-message-banner__count {
  flex-shrink: 0;
}
</style>
