<script setup>
import { useEntityLogWindows } from './useEntityLogWindows'
import EntityLogWindow from './EntityLogWindow.vue'

defineProps({ visible: { type: Boolean, required: true } })
const { windows, bringToFront, closeWindow } = useEntityLogWindows()
</script>

<template>
  <Teleport to="body">
    <EntityLogWindow
      v-for="entry in windows"
      v-show="visible"
      :key="entry.key"
      :entry="entry"
      :layer="entry.layer"
      @activate="bringToFront(entry.key)"
      @close="closeWindow(entry.key)"
    />
  </Teleport>
</template>
