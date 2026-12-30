<script setup>
import { onMounted, onUnmounted, ref } from 'vue'

defineProps({ options: Array, selectedIds: Array, selectionSeparator: String, disabled: Boolean })
const emit = defineEmits(['toggle-item'])
const root = ref(null)
const open = ref(false)
defineExpose({ close: () => { open.value = false } })
const closeOutside = (event) => {
  if (!root.value?.contains(event.target)) open.value = false
}
onMounted(() => window.addEventListener('pointerdown', closeOutside))
onUnmounted(() => window.removeEventListener('pointerdown', closeOutside))
</script>

<template>
  <div ref="root" class="filter-select">
    <button type="button" class="filter-select-trigger" :disabled="disabled" :aria-expanded="open && !disabled" @click="open = !open">
      <span>
        <template
          v-for="(item, index) in options.filter((option) => selectedIds.includes(option.id))"
          :key="item.id"
        >
          <span v-if="index" class="filter-select-separator">{{ selectionSeparator }}</span
          >{{ item.label }}
        </template>
      </span>
      <svg class="arrow" :class="{ open }" viewBox="0 0 1024 1024" aria-hidden="true">
        <path
          d="M831.68 340.688l-296 296a31.968 31.968 0 0 1-45.248 0l-296-296a32 32 0 0 1 45.248-45.248L513.04 564.752l273.408-273.408a32 32 0 0 1 45.248 45.248z"
          fill="currentColor"
        />
      </svg>
    </button>
    <div v-if="open && !disabled" class="filter-select-menu">
      <template v-for="item in options" :key="item.id">
        <button
          type="button"
          class="filter-select-option"
          v-option-title
          :class="{ active: selectedIds.includes(item.id) }"
          :aria-pressed="selectedIds.includes(item.id)"
          @click="emit('toggle-item', item)"
        >
          {{ item.label }}
        </button>
        <div v-if="item.dividerAfter" class="dropdown-exclusive-divider" role="separator"></div>
      </template>
    </div>
  </div>
</template>

<style scoped src="@/assets/styles/filter-select.css"></style>
