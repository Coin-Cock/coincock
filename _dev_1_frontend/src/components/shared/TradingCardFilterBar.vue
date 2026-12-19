<script setup>
import { onDeactivated, onMounted, onUnmounted, ref } from 'vue'
import AppContextMenu from '@/components/shared/AppContextMenu.vue'
import { useTradingCardFilterSettingsNavigation } from '@/composables/user/useTradingCardFilterSettingsNavigation'

const { openTradingCardFilterSettings } = useTradingCardFilterSettingsNavigation()
const menu = ref({ visible: false, x: 0, y: 0 })
const menuItems = Object.freeze([
  { key: 'configure', labelKey: 'ui.app.text.filter_context_menu_card_filter_settings' },
])

const closeMenu = () => {
  menu.value.visible = false
}

const openMenu = (event) => {
  if (event.target instanceof Element && event.target.closest('.filter-tag')) return
  event.preventDefault()
  event.stopPropagation()
  menu.value = {
    visible: true,
    x: Math.max(8, Math.min(event.clientX, window.innerWidth - 156)),
    y: Math.max(8, Math.min(event.clientY, window.innerHeight - 46)),
  }
}

const selectMenuItem = () => {
  closeMenu()
  openTradingCardFilterSettings()
}

const handlePointerDown = (event) => {
  if (event.target instanceof Element && event.target.closest('.trading-card-filter-bar-menu')) return
  closeMenu()
}

onMounted(() => {
  window.addEventListener('pointerdown', handlePointerDown, true)
  window.addEventListener('resize', closeMenu)
  window.addEventListener('scroll', closeMenu, true)
})

onDeactivated(closeMenu)
onUnmounted(() => {
  window.removeEventListener('pointerdown', handlePointerDown, true)
  window.removeEventListener('resize', closeMenu)
  window.removeEventListener('scroll', closeMenu, true)
})
</script>

<template>
  <div class="filter-bar" @contextmenu="openMenu">
    <slot />
    <Teleport to="body">
      <AppContextMenu
        class="trading-card-filter-bar-menu app-context-menu--compact"
        :visible="menu.visible"
        :x="menu.x"
        :y="menu.y"
        :items="menuItems"
        @select="selectMenuItem"
      />
    </Teleport>
  </div>
</template>
