<script setup>
import { computed } from 'vue'
import { alertSubmitBlockReason } from '@/utils/submitValidation'

const props = defineProps({
  disabled: { type: Boolean, default: false },
  disabledReason: { type: String, default: '' },
  buttonClass: { type: [String, Array, Object], default: '' },
  buttonStyle: { type: [String, Array, Object], default: '' },
  title: { type: String, default: '' },
  type: { type: String, default: 'button' },
})

const emit = defineEmits(['click'])

const wrapperTitle = computed(() => String(props.disabledReason || props.title || '').trim())

const guardedActionHandleButtonClick = (event) => {
  if (props.disabled) {
    event.preventDefault()
    event.stopPropagation()
    return
  }
  emit('click', event)
}

const guardedActionHandleOverlayClick = (event) => {
  event.preventDefault()
  event.stopPropagation()
  alertSubmitBlockReason(wrapperTitle.value)
}
</script>

<template>
  <div
    class="guarded-action-button"
    :title="wrapperTitle || null"
    :aria-disabled="disabled ? 'true' : 'false'"
  >
    <button
      :type="type"
      :class="buttonClass"
      :style="buttonStyle"
      :disabled="disabled"
      @click="guardedActionHandleButtonClick"
    >
      <slot />
    </button>
    <button
      v-if="disabled && wrapperTitle"
      type="button"
      class="guarded-action-button__overlay"
      :title="wrapperTitle"
      @click="guardedActionHandleOverlayClick"
    ></button>
  </div>
</template>

<style scoped>
.guarded-action-button {
  display: block;
  width: 100%;
  min-width: 0;
  position: relative;
}

.guarded-action-button > button {
  width: 100%;
}

.guarded-action-button__overlay {
  position: absolute;
  inset: 0;
  border: none;
  background: transparent;
  cursor: not-allowed;
  padding: 0;
  margin: 0;
}
</style>
