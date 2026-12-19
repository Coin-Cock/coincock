<script setup>
import TaskCard from '@/components/tasks/TaskCard.vue'
import TaskList_AlertStashStack from '@/components/tasks/TaskList_Parts/TaskList_AlertStashStack.vue'
import TaskCard_Header_AlertStashAction from '@/components/tasks/TaskCard_Parts/TaskCard_Header_AlertStashAction.vue'
import TaskCardAction_TwapForceFillRemaining from '@/components/strategies/taskCardActions/TaskCardAction_TwapForceFillRemaining.vue'

const props = defineProps({
  task: { type: Object, required: true },
  allTasks: { type: Object, default: () => ({}) },
  isExpanded: { type: Boolean, default: false },
  isThumbnail: { type: Boolean, default: false },
  isFiveTileColumns: { type: Boolean, default: false },
  isLinkedHighlighted: { type: Boolean, default: false },
  isPinned: { type: Boolean, default: false },
  taskAlias: { type: String, default: '' },
  taskAliasOverrideActive: { type: Boolean, default: false },
  allowDelete: { type: Boolean, default: false },
  isStacked: { type: Boolean, default: false },
  stackedChildCount: { type: Number, default: 0 },
})

const emit = defineEmits([
  'toggle-expand',
  'cancel-task',
  'delete-entry',
  'pause-task',
  'toggle-stack',
  'copy-task',
  'toggle-pin',
  'update-alias',
  'request-refresh',
])

const forwardToggleExpand = (...args) => emit('toggle-expand', ...args)
const forwardCancelTask = (...args) => emit('cancel-task', ...args)
const forwardDeleteEntry = (...args) => emit('delete-entry', ...args)
const forwardPauseTask = (...args) => emit('pause-task', ...args)
const forwardCopyTask = (...args) => emit('copy-task', ...args)
const forwardTogglePin = (...args) => emit('toggle-pin', ...args)
const forwardUpdateAlias = (...args) => emit('update-alias', ...args)
const forwardRequestRefresh = (...args) => emit('request-refresh', ...args)
const handleToggleStack = (event) => emit('toggle-stack', props.task, event)
</script>

<template>
  <TaskList_AlertStashStack
    :layer-count="stackedChildCount"
    :class="{ 'is-expanded': isExpanded, 'is-thumbnail': isThumbnail }"
    @stack-click="handleToggleStack"
  >
    <TaskCard
      :task="task"
      :allTasks="allTasks"
      :isExpanded="isExpanded"
      :is-thumbnail="isThumbnail"
      :is-five-tile-columns="isFiveTileColumns"
      :class="{ 'linked-highlight': isLinkedHighlighted }"
      :isPinned="isPinned"
      :taskAlias="taskAlias"
      :taskAliasOverrideActive="taskAliasOverrideActive"
      :allowDelete="allowDelete"
      @toggle-expand="forwardToggleExpand"
      @cancel-task="forwardCancelTask"
      @delete-entry="forwardDeleteEntry"
      @pause-task="forwardPauseTask"
      @copy-task="forwardCopyTask"
      @toggle-pin="forwardTogglePin"
      @update-alias="forwardUpdateAlias"
    >
      <template #header-right-actions>
        <TaskCardAction_TwapForceFillRemaining
          :task="task"
          @submitted="forwardRequestRefresh"
        />
        <TaskCard_Header_AlertStashAction
          :task="task"
          :is-alert-children-stashed="isStacked"
          :alert-stashed-child-count="stackedChildCount"
          @toggle="handleToggleStack"
        />
      </template>
    </TaskCard>
  </TaskList_AlertStashStack>
</template>
