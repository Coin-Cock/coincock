<script setup>
import { useEntityLogWindows } from './useEntityLogWindows'
import EntityLogWindow from './EntityLogWindow.vue'
import { isMonitorLogKind } from './entityLogData'

const props = defineProps({
  visible: { type: Boolean, required: true },
  monitorVisible: Boolean,
})
const { windows, bringToFront, closeWindow } = useEntityLogWindows()
const isVisible = (entry) => isMonitorLogKind(entry.kind) ? props.monitorVisible : props.visible
</script>

<template>
  <Teleport to="body">
    <EntityLogWindow
      v-for="entry in windows"
      v-show="isVisible(entry)"
      :key="entry.key"
      :entry="entry"
      :layer="entry.layer"
      :visible="isVisible(entry)"
      @activate="bringToFront(entry.key)"
      @close="closeWindow(entry.key)"
    />
  </Teleport>
</template>
