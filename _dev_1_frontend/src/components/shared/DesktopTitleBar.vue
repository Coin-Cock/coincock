<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { getCurrentWindow } from '@tauri-apps/api/window'
import { useUserCenterProfile } from '@/composables/user/useUserCenterProfile'

const desktopWindow = getCurrentWindow()
const { avatarUrl, nickname } = useUserCenterProfile()
const maximized = ref(false)
let unlisten
let mounted = false
const syncWindow = async () => { maximized.value = await desktopWindow.isMaximized() }

onMounted(async () => {
  mounted = true
  await syncWindow()
  const stop = await desktopWindow.onResized(syncWindow)
  if (mounted) unlisten = stop
  else stop()
})
onBeforeUnmount(() => {
  mounted = false
  unlisten?.()
})
</script>

<template>
  <header class="desktop-titlebar">
    <div class="desktop-titlebar__drag" data-tauri-drag-region>
      <img class="desktop-titlebar__avatar" :src="avatarUrl" alt="" draggable="false" />
      <span class="desktop-titlebar__nickname">{{ nickname || $t('ui.authorization.product') }}</span>
    </div>
    <button type="button" :aria-label="$t('ui.authorization.minimize')" @click="desktopWindow.minimize()">
      <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 8h9" /></svg>
    </button>
    <button type="button" :aria-label="$t(maximized ? 'ui.authorization.restore' : 'ui.authorization.maximize')" @click="desktopWindow.toggleMaximize()">
      <svg v-if="maximized" viewBox="0 0 16 16" aria-hidden="true"><path d="M6 3.5h6.5V10M3.5 6H10v6.5H3.5z" /></svg>
      <svg v-else viewBox="0 0 16 16" aria-hidden="true"><rect x="3.5" y="3.5" width="9" height="9" rx="1.4" /></svg>
    </button>
    <button class="desktop-titlebar__close" type="button" :aria-label="$t('ui.authorization.close')" @click="desktopWindow.close()">
      <svg viewBox="0 0 16 16" aria-hidden="true"><path d="m4.5 4.5 7 7m0-7-7 7" /></svg>
    </button>
  </header>
</template>

<style scoped>
.desktop-titlebar {
  position: relative;
  z-index: 10090;
  zoom: var(--desktop-page-zoom-inverse);
  display: flex;
  align-items: stretch;
  padding: 2px 4px 2px 0;
  gap: 2px;
  border-bottom: 1px solid var(--border-color);
  background: var(--bg-card);
  color: var(--text-primary);
  user-select: none;
}

.desktop-titlebar__drag { display: flex; flex: 1; align-items: center; gap: 8px; padding-left: 11px; min-width: 0; font-size: 11px; font-weight: 650; }
.desktop-titlebar__drag > * { pointer-events: none; }
.desktop-titlebar__avatar { width: 16px; height: 16px; flex: 0 0 16px; border-radius: 50%; }
.desktop-titlebar__nickname { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.desktop-titlebar button {
  display: grid;
  place-items: center;
  width: 34px;
  border: 1px solid transparent;
  border-radius: 4px;
  background: transparent;
  color: var(--text-secondary);
  transition: background-color 140ms, color 140ms, border-color 140ms;
}
.desktop-titlebar button:is(:hover, :focus-visible) {
  color: var(--text-primary);
  border-color: color-mix(in srgb, currentColor 13%, transparent);
  background: color-mix(in srgb, currentColor 9%, transparent);
}
.desktop-titlebar .desktop-titlebar__close:is(:hover, :focus-visible) { color: var(--accent-red); }
.desktop-titlebar svg { width: 14px; height: 14px; stroke: currentColor; fill: none; stroke-width: 1.2; stroke-linecap: round; stroke-linejoin: round; }
</style>
