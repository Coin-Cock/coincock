<script setup>
import TelegramMonitorTaskSettingsModal from '@/components/telegramMonitor/TelegramMonitorTaskSettingsModal.vue'

defineProps({
  title: { type: String, default: '' },
  compactBody: { type: Boolean, default: false },
  titleIcon: { type: String, default: '' },
  saveDisabled: Boolean,
})

const emit = defineEmits(['close', 'save'])
</script>

<template>
  <TelegramMonitorTaskSettingsModal
    :title="title"
    :compact-body="compactBody"
    :title-icon="titleIcon"
    :save-disabled="saveDisabled"
    @close="emit('close')"
    @save="emit('save')"
  >
    <slot></slot>
    <template #footer-leading>
      <slot name="footer-leading"></slot>
    </template>
  </TelegramMonitorTaskSettingsModal>
</template>
