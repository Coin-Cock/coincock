<script setup>
import DockedPageMenu from '@/components/sidebar/DockedPageMenu.vue'
import { useHotkeyPageTarget } from '@/components/hotkeys/hotkeyPages'
import { computed, ref, watch } from 'vue'
import {
  DEFAULT_UTILITY_TOOL_ID,
  UTILITY_TOOL_IDS,
  UTILITY_TOOL_ITEMS,
  UTILITY_TOOLS_STORAGE_KEY,
} from '@/constants/tools/utilityTools'
import { UTILITY_TOOL_VIEW_REGISTRY } from '@/components/tools/registry/index_UtilityToolView'

const sanitizeToolId = (rawToolId) => {
  if (UTILITY_TOOL_IDS.includes(rawToolId)) return rawToolId
  return DEFAULT_UTILITY_TOOL_ID
}

const readActiveToolId = () => {
  try {
    return sanitizeToolId(localStorage.getItem(UTILITY_TOOLS_STORAGE_KEY))
  } catch {
    return DEFAULT_UTILITY_TOOL_ID
  }
}

const persistActiveToolId = (toolId) => {
  localStorage.setItem(UTILITY_TOOLS_STORAGE_KEY, toolId)
}

const activeToolId = ref(readActiveToolId())
useHotkeyPageTarget('utility-tools', (id) => { activeToolId.value = id })

const toolEntries = computed(() =>
  UTILITY_TOOL_ITEMS.map((item) => ({
    ...item,
    component: UTILITY_TOOL_VIEW_REGISTRY[item.id],
  })).filter((item) => item.component),
)

const activeTool = computed(
  () => toolEntries.value.find((item) => item.id === activeToolId.value) || toolEntries.value[0],
)

watch(
  toolEntries,
  (entries) => {
    if (!entries.length) return
    if (!entries.some((item) => item.id === activeToolId.value)) {
      activeToolId.value = entries[0].id
    }
  },
  { immediate: true },
)

watch(activeToolId, (toolId) => {
  persistActiveToolId(toolId)
})
</script>

<template>
  <div class="main-layout layout-docked-aside utility-tools-view">
    <div class="layout-docked-aside__shell">
      <DockedPageMenu page="utility-tools">
        <button
          v-for="tool in toolEntries"
          :key="tool.id"
          type="button"
          class="layout-docked-menu__item"
          :class="{ 'is-active': tool.id === activeToolId }"
          @click="activeToolId = tool.id"
        >
          <div class="layout-docked-menu__item-title">{{ $t(tool.titleKey) }}</div>
        </button>
      </DockedPageMenu>

      <div v-if="activeTool" class="layout-docked-aside__main">
        <KeepAlive>
          <component :is="activeTool.component" :key="activeTool.id" />
        </KeepAlive>
      </div>
    </div>
  </div>
</template>
