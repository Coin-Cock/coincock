<script setup>
import { onBeforeUnmount, ref, useId, watch } from 'vue'

const props = defineProps({
  title: { type: String, required: true },
  reopenTarget: { type: String, default: '' },
  dismissible: { type: Boolean, default: true },
})

const open = defineModel({ type: Boolean, required: true })
const dialog = ref(null)
const titleId = useId()

const dismiss = () => {
  if (props.dismissible) open.value = false
}

onBeforeUnmount(() => {
  if (dialog.value?.open) dialog.value.close()
})

watch(
  [dialog, open],
  ([element, shouldOpen]) => {
    if (!element || element.open === shouldOpen) return
    if (shouldOpen) element.showModal()
    else element.close()
  },
  { flush: 'post' },
)
</script>

<template>
  <Teleport to="body">
    <dialog
      ref="dialog"
      class="navigation-dialog"
      :aria-labelledby="titleId"
      @cancel.prevent="dismiss"
      @close="open = $event.currentTarget.open"
    >
      <header class="navigation-dialog__header" :class="{ 'has-actions': $slots['header-actions'] }">
        <h2 :id="titleId" :tabindex="dismissible ? undefined : -1" :autofocus="!dismissible">
          {{ title }}
        </h2>
        <button
          v-if="dismissible"
          type="button"
          class="icon-circle-btn navigation-dialog__close"
          :aria-label="$t('ui.common.navigation_dialog_close')"
          autofocus
          @click="dismiss"
        >
          <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path
              d="m6 6 12 12M18 6 6 18"
              stroke="currentColor"
              stroke-width="2.6"
              stroke-linecap="round"
            />
          </svg>
        </button>
        <div v-if="$slots['header-actions']" class="navigation-dialog__header-actions">
          <slot name="header-actions" />
        </div>
      </header>
      <div class="navigation-dialog__body simple-scrollbar">
        <slot />
      </div>
      <slot name="before-footer" />
      <slot name="footer">
        <footer v-if="reopenTarget" class="navigation-dialog__footer">
          {{ $t('ui.common.navigation_dialog_reopen', { target: reopenTarget }) }}
        </footer>
      </slot>
    </dialog>
  </Teleport>
</template>

<style scoped>
:global(html:has(.navigation-dialog:modal)) {
  overflow: hidden;
}

.navigation-dialog {
  --navigation-dialog-inset: clamp(12px, 3vw, 44px);
  --navigation-dialog-padding: clamp(14px, 2.5vw, 28px);
  --navigation-dialog-heading-spacing: calc(var(--navigation-dialog-padding) * 0.75);
  box-sizing: border-box;
  width: calc(100% - 2 * var(--navigation-dialog-inset));
  height: calc(100% - 2 * var(--navigation-dialog-inset));
  max-width: none;
  max-height: none;
  margin: auto;
  padding: 0;
  overflow: hidden;
  color: var(--text-primary);
  background: var(--bg-card);
  border: 1px solid color-mix(in srgb, var(--border-color) 75%, var(--text-secondary));
  border-radius: 20px;
  box-shadow:
    0 24px 72px rgb(0 0 0 / 45%),
    inset 0 1px 0 color-mix(in srgb, var(--text-primary) 10%, transparent);
}

.navigation-dialog[open] {
  display: flex;
  flex-direction: column;
}

.navigation-dialog::backdrop {
  background: rgb(0 0 0 / 62%);
}

.navigation-dialog__header {
  position: relative;
  padding: var(--navigation-dialog-padding);
  padding-block: var(--navigation-dialog-heading-spacing);
  padding-right: 56px;
  border-bottom: 1px solid var(--border-color);
}

.navigation-dialog__header h2 {
  margin: 0;
  font-size: clamp(19px, 2.5vw, 27px);
}

.navigation-dialog__header.has-actions {
  padding-inline-end: 88px;
}

.navigation-dialog__header-actions {
  position: absolute;
  inset-block-start: 16px;
  inset-inline-end: 16px;
}

.navigation-dialog__close + .navigation-dialog__header-actions {
  inset-inline-end: 52px;
}

.navigation-dialog__close {
  position: absolute;
  top: 12px;
  right: 12px;
  padding: 0;
}

.navigation-dialog__close,
.navigation-dialog__close:hover {
  background: transparent;
  border: 0;
  box-shadow: none;
}

.navigation-dialog__close:hover,
.navigation-dialog__close:focus-visible {
  color: var(--accent-red-base);
  outline: none;
}

.navigation-dialog__close svg {
  width: 27px;
  height: 27px;
}

.navigation-dialog__body {
  flex: 1;
  min-height: 0;
  overflow: auto;
  overscroll-behavior: contain;
  padding: var(--navigation-dialog-padding);
  padding-top: var(--navigation-dialog-heading-spacing);
}

.navigation-dialog__footer {
  --navigation-dialog-footer-inset: calc(var(--navigation-dialog-padding) * 0.5);
  flex-shrink: 0;
  padding: 8px var(--navigation-dialog-footer-inset) var(--navigation-dialog-footer-inset)
    var(--navigation-dialog-padding);
  color: var(--text-tertiary);
  font-size: 12px;
  line-height: 1.4;
  text-align: right;
}
</style>
