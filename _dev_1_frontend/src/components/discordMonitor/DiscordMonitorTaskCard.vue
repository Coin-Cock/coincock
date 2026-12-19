<script setup>
const props = defineProps({
  taskId: { type: String, default: '' },
  focused: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
  dragging: { type: Boolean, default: false },
  collapsed: { type: Boolean, default: false },
  loading: { type: Boolean, default: false },
  dropBefore: { type: Boolean, default: false },
  dropAfter: { type: Boolean, default: false },
})

const emit = defineEmits(['drag-over', 'drop'])
</script>

<template>
  <article
    class="discord-monitor-task-card"
    :data-discord-monitor-task-id="props.taskId"
    :class="{
      'is-focused': focused,
      'is-disabled': disabled,
      'is-dragging': dragging,
      'is-collapsed': collapsed,
      'is-loading': loading,
      'has-drop-before': dropBefore,
      'has-drop-after': dropAfter,
    }"
    @dragover.stop.prevent="emit('drag-over', $event)"
    @drop.stop.prevent="emit('drop', $event)"
  >
    <slot></slot>
  </article>
</template>
