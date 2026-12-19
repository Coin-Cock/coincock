<script setup>
import { ref, watch } from 'vue'
import NavigationDialog from '@/components/shared/NavigationDialog.vue'

defineProps({
  title: { type: String, required: true },
  description: { type: String, required: true },
  action: { type: String, required: true },
  disabled: Boolean,
})
const emit = defineEmits(['close', 'confirm'])
const open = ref(true)
watch(open, (value) => { if (!value) emit('close') })
</script>

<template>
  <NavigationDialog v-model="open" :title="title" :reopen-target="action">
    <p class="update-confirmation__description">{{ description }}</p>
    <template #footer>
      <div class="modal-footer update-confirmation__actions">
        <button type="button" class="update-confirmation__cancel" @click="open = false">
          {{ $t('plan.base_plan_settings.text.cancel') }}
        </button>
        <button type="button" class="compact-gold-action" :disabled="disabled" @click="emit('confirm')">
          {{ action }}
        </button>
      </div>
    </template>
  </NavigationDialog>
</template>

<style scoped>
:global(.navigation-dialog:has(.update-confirmation__description)) {
  width: min(460px, calc(100vw - 24px));
  height: auto;
  max-height: calc(100dvh - 24px);
}

.update-confirmation__description { margin: 0; white-space: pre-line; }
.update-confirmation__actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  padding: 12px 16px;
  border-top: 1px solid var(--border-color);
}

.update-confirmation__actions button {
  min-height: 30px;
  padding-inline: 12px;
}

.update-confirmation__cancel {
  color: var(--text-primary);
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-input);
  cursor: pointer;
}
</style>
