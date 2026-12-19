<script setup>
const props = defineProps({
  taskId: { type: String, default: '' },
  focused: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
  dragging: { type: Boolean, default: false },
  collapsed: { type: Boolean, default: false },
  dropBefore: { type: Boolean, default: false },
  dropAfter: { type: Boolean, default: false },
})

const emit = defineEmits(['drag-over', 'drop'])
</script>

<template>
  <article
    class="twitter-monitor-task-card"
    :data-twitter-monitor-task-id="props.taskId"
    :class="{
      'is-focused': focused,
      'is-disabled': disabled,
      'is-dragging': dragging,
      'is-collapsed': collapsed,
      'has-drop-before': dropBefore,
      'has-drop-after': dropAfter,
    }"
    @dragover.stop.prevent="emit('drag-over', $event)"
    @drop.stop.prevent="emit('drop', $event)"
  >
    <slot></slot>
  </article>
</template>
