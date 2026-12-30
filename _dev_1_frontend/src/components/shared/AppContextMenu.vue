<script setup>
const props = defineProps({
  visible: { type: Boolean, default: false },
  x: { type: Number, default: 0 },
  y: { type: Number, default: 0 },
  items: {
    type: Array,
    default: () => [],
  },
})

const emit = defineEmits(['select'])

const appContextMenuHandleSelect = (item) => {
  if (!item || item.disabled) return
  emit('select', item)
}

const appContextMenuResolveLabel = (item) => {
  if (item?.labelKey) return item.labelKey
  return item?.label || ''
}

const appContextMenuResolveSuffix = (item) => {
  if (item?.suffixLabelKey) return item.suffixLabelKey
  return item?.suffixLabel || ''
}
</script>

<template>
  <div
    v-if="visible"
    class="app-context-menu"
    :style="{ left: `${x}px`, top: `${y}px` }"
    @pointerdown.stop
  >
    <button
      v-for="item in items"
      :key="item.key"
      type="button"
      class="app-context-menu__item"
      :class="{
        'is-danger': item.tone === 'danger',
        'is-disabled': !!item.disabled,
      }"
      :disabled="!!item.disabled"
      @click.stop="appContextMenuHandleSelect(item)"
    >
      <slot name="item-prefix" :item="item" />
      <span class="app-context-menu__item-label">
        {{
          item?.labelKey ? $t(appContextMenuResolveLabel(item)) : appContextMenuResolveLabel(item)
        }}
      </span>
      <span v-if="appContextMenuResolveSuffix(item)" class="app-context-menu__item-suffix">
        {{
          item?.suffixLabelKey
            ? $t(appContextMenuResolveSuffix(item))
            : appContextMenuResolveSuffix(item)
        }}
      </span>
    </button>
  </div>
</template>
