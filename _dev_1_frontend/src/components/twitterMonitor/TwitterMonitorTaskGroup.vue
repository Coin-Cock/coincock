<script setup>
const props = defineProps({
  group: { type: Object, required: true },
  dropBefore: Boolean,
  dropAfter: Boolean,
  collapsed: Boolean,
  isDefault: Boolean,
  editing: Boolean,
  taskDragging: Boolean,
  emptyDropTargetActive: Boolean,
})

const titleDraft = defineModel('titleDraft', { type: String, required: true })
const emit = defineEmits([
  'drag-over', 'drop', 'drag-start', 'drag-end', 'toggle-collapsed', 'set-default',
  'save-title', 'cancel-edit', 'start-edit', 'delete', 'task-drag-over', 'task-drop',
])
</script>

<template>
  <article
    class="twitter-monitor-task-group"
    :class="{
      'has-drop-before': props.dropBefore,
      'has-drop-after': props.dropAfter,
    }"
    @dragover.prevent="emit('drag-over', $event)"
    @drop.prevent="emit('drop', $event)"
  >
    <header class="twitter-monitor-task-group__header">
      <div class="twitter-monitor-task-group__leading">
        <button
          type="button"
          class="twitter-monitor-task-group__leading-btn twitter-monitor-task-group__handle"
          :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_group_drag_tooltip')"
          :disabled="props.group.readonly"
          draggable="true"
          @dragstart.stop="emit('drag-start', $event)"
          @dragend="emit('drag-end')"
        >
          <span></span><span></span><span></span><span></span>
        </button>
        <button
          type="button"
          class="twitter-monitor-task-group__leading-btn twitter-monitor-task-group__fold"
          :class="{ collapsed: props.collapsed }"
          :data-position-stats-tooltip="$t(props.collapsed ? 'ui.app.text.telegram_monitor_task_group_expand_tooltip' : 'ui.app.text.telegram_monitor_task_group_collapse_tooltip')"
          :disabled="props.group.readonly"
          @click="emit('toggle-collapsed')"
        >
          <svg viewBox="0 0 10 10" aria-hidden="true"><path d="M2 3.5 5 6.5 8 3.5"></path></svg>
        </button>
      </div>
      <button
        type="button"
        class="twitter-monitor-task-group__default"
        :class="{ active: props.isDefault }"
        :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_default_group_tooltip')"
        :disabled="props.group.readonly"
        @click="emit('set-default')"
      ></button>
      <input
        v-if="props.editing"
        v-model="titleDraft"
        class="twitter-monitor-task-group__input"
        @keydown.enter.prevent="emit('save-title')"
        @keydown.esc.prevent="emit('cancel-edit')"
        @blur="emit('cancel-edit')"
      />
      <button
        v-else
        type="button"
        class="twitter-monitor-task-group__title"
        :disabled="props.group.readonly"
        @dblclick="emit('start-edit')"
      >
        {{ props.group.title || $t('ui.app.text.twitter_monitor_task_default_group_title') }}
      </button>
      <button
        v-if="!props.group.readonly && !props.editing"
        type="button"
        class="twitter-monitor-task-group__mini twitter-monitor-task-group__edit-group-btn"
        :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_group_rename_button')"
        @click="emit('start-edit')"
      >
        ✎
      </button>
      <button
        v-else-if="!props.group.readonly"
        type="button"
        class="twitter-monitor-task-group__mini twitter-monitor-task-group__confirm-group-btn"
        :data-position-stats-tooltip="$t('ui.app.text.position_stats_confirm_section_title_tooltip')"
        @mousedown.prevent
        @click="emit('save-title')"
      >
        <svg viewBox="0 0 18 18" aria-hidden="true"><path d="M3.2 9.3 7.2 13.2 14.8 4.9"></path></svg>
      </button>
      <button
        v-if="!props.group.readonly"
        type="button"
        class="twitter-monitor-task-group__mini twitter-monitor-task-group__delete-group-btn"
        :class="{ 'is-disabled': props.isDefault }"
        :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_group_delete_button')"
        :disabled="props.isDefault"
        @click="emit('delete')"
      >
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M6 7V18C6 19.1046 6.89543 20 8 20H16C17.1046 20 18 19.1046 18 18V7M6 7H5M6 7H8M18 7H19M18 7H16M10 11V16M14 11V16M8 7V5C8 3.89543 8.89543 3 10 3H14C15.1046 3 16 3.89543 16 5V7M8 7H16" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
      </button>
    </header>

    <div
      v-if="!props.collapsed && (props.group.tasks.length || props.taskDragging)"
      class="twitter-monitor-task-group__body"
      data-twitter-monitor-task-list="true"
      :data-twitter-monitor-task-group-id="props.group.id"
      :class="{
        'is-empty-drop-target': !props.group.tasks.length && props.taskDragging,
        'is-empty-drop-target-active': props.emptyDropTargetActive,
      }"
      @dragover.stop.prevent="emit('task-drag-over', $event)"
      @drop.stop.prevent="emit('task-drop', $event)"
    >
      <slot></slot>
    </div>
  </article>
</template>

<style scoped src="./twitter-monitor-task-buttons.css"></style>
<style scoped src="./twitter-monitor-task-groups.css"></style>
