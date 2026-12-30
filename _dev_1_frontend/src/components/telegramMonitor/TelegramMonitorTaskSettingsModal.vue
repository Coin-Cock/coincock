<script setup>
import { orderEntryTitle as vOrderEntryTitle } from '@/directives/orderEntryTitle'
import { onUnmounted, ref } from 'vue'

const props = defineProps({
  title: { type: String, required: true },
  titleIcon: { type: String, default: '' },
  compactBody: { type: Boolean, default: false },
  saveDisabled: Boolean,
})

const emit = defineEmits(['close', 'save'])

const dragOffset = ref({ x: 0, y: 0 })
let isDragging = false
let startMouse = { x: 0, y: 0 }
let startOffset = { x: 0, y: 0 }

const handleDragStart = (event) => {
  if (event.button !== 0) return
  if (event.target?.closest?.('button')) return
  isDragging = true
  startMouse = { x: event.clientX, y: event.clientY }
  startOffset = { ...dragOffset.value }
  document.addEventListener('mousemove', handleDragMove)
  document.addEventListener('mouseup', handleDragEnd)
}

const handleDragMove = (event) => {
  if (!isDragging) return
  dragOffset.value = {
    x: startOffset.x + event.clientX - startMouse.x,
    y: startOffset.y + event.clientY - startMouse.y,
  }
}

const handleDragEnd = () => {
  isDragging = false
  document.removeEventListener('mousemove', handleDragMove)
  document.removeEventListener('mouseup', handleDragEnd)
}

onUnmounted(() => {
  document.removeEventListener('mousemove', handleDragMove)
  document.removeEventListener('mouseup', handleDragEnd)
})
</script>

<template>
  <Teleport to="body">
    <div class="telegram-monitor-task-settings-modal">
      <div
        class="telegram-monitor-task-settings-modal__content"
        :style="{ transform: `translate(${dragOffset.x}px, ${dragOffset.y}px)` }"
      >
        <header
          class="telegram-monitor-task-settings-modal__header"
          @mousedown="handleDragStart"
        >
          <h3>
            <svg
              v-if="props.titleIcon === 'global-keyword'"
              class="telegram-monitor-task-settings-modal__title-icon"
              viewBox="0 0 24 24"
              aria-hidden="true"
            >
              <path fill="none" d="M0 0h24v24H0z" />
              <path d="M12 22C6.477 22 2 17.523 2 12S6.477 2 12 2s10 4.477 10 10-4.477 10-10 10zm-2.29-2.333A17.9 17.9 0 0 1 8.027 13H4.062a8.008 8.008 0 0 0 5.648 6.667zM10.03 13c.151 2.439.848 4.73 1.97 6.752A15.905 15.905 0 0 0 13.97 13h-3.94zm9.908 0h-3.965a17.9 17.9 0 0 1-1.683 6.667A8.008 8.008 0 0 0 19.938 13zM4.062 11h3.965A17.9 17.9 0 0 1 9.71 4.333 8.008 8.008 0 0 0 4.062 11zm5.969 0h3.938A15.905 15.905 0 0 0 12 4.248 15.905 15.905 0 0 0 10.03 11zm4.259-6.667A17.9 17.9 0 0 1 15.973 11h3.965a8.008 8.008 0 0 0-5.648-6.667z" />
            </svg>
            <span>{{ props.title }}</span>
          </h3>
          <button
            type="button"
            class="telegram-monitor-task-settings-modal__action cancel"
            @click="emit('close')"
          >
            {{ $t('plan.base_plan_settings.text.cancel') }}
          </button>
        </header>
        <section
          v-order-entry-title
          class="telegram-monitor-task-settings-modal__body"
          :class="{ 'is-compact': props.compactBody }"
        >
          <slot />
        </section>
        <footer class="telegram-monitor-task-settings-modal__footer">
          <div class="telegram-monitor-task-settings-modal__footer-leading">
            <slot name="footer-leading" />
          </div>
          <button
            type="button"
            class="telegram-monitor-task-settings-modal__action save"
            :disabled="saveDisabled"
            @click="emit('save')"
          >
            {{ $t('plan.base_plan_settings.text.save_changes') }}
          </button>
        </footer>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.telegram-monitor-task-settings-modal {
  position: fixed;
  inset: 0;
  z-index: 1000;
  display: flex;
  align-items: center;
  justify-content: center;
  background-color: rgba(0, 0, 0, 0.6);
}

.telegram-monitor-task-settings-modal__content {
  width: 420px;
  border: 1px solid var(--border-color);
  border-radius: 8px;
  background-color: var(--bg-card);
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.4);
  display: flex;
  flex-direction: column;
  will-change: transform;
}

.telegram-monitor-task-settings-modal__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 5px 8px 5px 12px;
  border-bottom: 1px solid var(--border-color);
  border-top-left-radius: 8px;
  border-top-right-radius: 8px;
  background-color: var(--bg-header);
  cursor: grab;
  user-select: none;
}

.telegram-monitor-task-settings-modal__header:active {
  cursor: grabbing;
}

.telegram-monitor-task-settings-modal__header h3 {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin: 0;
  color: var(--text-primary);
  font-size: 13px;
  font-weight: 600;
  line-height: 1.15;
}

.telegram-monitor-task-settings-modal__title-icon {
  width: 14px;
  height: 14px;
  flex: 0 0 auto;
  fill: currentColor;
}

.telegram-monitor-task-settings-modal__body {
  min-height: 96px;
  padding: 16px 16px 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.telegram-monitor-task-settings-modal__body.is-compact {
  min-height: 0;
  padding-bottom: 2px;
}

.telegram-monitor-task-settings-modal__footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 8px 16px 16px;
  border-top: none;
}

.telegram-monitor-task-settings-modal__footer-leading {
  display: inline-flex;
  min-width: 0;
  align-items: center;
}

.telegram-monitor-task-settings-modal__action {
  height: 26px;
  padding: 0 16px;
  border-radius: 4px;
  background-color: transparent;
  font-size: 12px;
  font-weight: 600;
  line-height: 1;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.2s;
}

.telegram-monitor-task-settings-modal__header .telegram-monitor-task-settings-modal__action {
  height: 20px;
  padding: 0 10px;
  font-size: 11px;
}

.telegram-monitor-task-settings-modal__action.cancel {
  border: 1px solid var(--accent-red);
  color: var(--accent-red);
}

.telegram-monitor-task-settings-modal__action.cancel:hover {
  background-color: var(--accent-red);
  color: #fff;
}

.telegram-monitor-task-settings-modal__action.save {
  border: 1px solid var(--accent-gold);
  color: var(--accent-gold);
}

.telegram-monitor-task-settings-modal__action.save:hover {
  background-color: rgba(252, 213, 53, 0.1);
}

.telegram-monitor-task-settings-modal__action.save:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

@media (max-width: 560px) {
  .telegram-monitor-task-settings-modal__content {
    width: calc(100vw - 28px);
  }
}
</style>
