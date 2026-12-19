<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, useId } from 'vue'
import { useI18n } from 'vue-i18n'
import AppContextMenu from '@/components/shared/AppContextMenu.vue'
import LanguageGlobeIcon from '@/components/shared/LanguageGlobeIcon.vue'
import { useLocaleTimeZoneSettings } from '@/composables/app/useLocaleTimeZoneSettings'

const { t } = useI18n()
defineProps({
  inline: { type: Boolean, default: false },
})
const { appLocale, languageOptions, setAppLocale } = useLocaleTimeZoneSettings()
const menuId = useId()
const trigger = ref(null)
const menu = ref(null)
const position = ref(null)
const changing = ref(false)
const items = computed(() => languageOptions.value.map(({ value, labelKey }) => ({
  key: value,
  labelKey: value === 'zh-MY' ? 'ui.authorization.language_option_zh_my' : labelKey,
  suffixLabelKey: value === appLocale.value ? 'ui.authorization.language_selected' : undefined,
})))

async function openMenu() {
  if (changing.value || position.value) return
  const { right, bottom, top } = trigger.value.getBoundingClientRect()
  position.value = { x: 0, y: 0 }
  await nextTick()
  if (!position.value) return

  const popup = menu.value.$el
  const { width, height } = popup.getBoundingClientRect()
  const viewport = document.documentElement
  const gutter = 8
  const spaceBelow = viewport.clientHeight - bottom - gutter * 2
  position.value = {
    x: Math.max(gutter, Math.min(right - width, viewport.clientWidth - width - gutter)),
    y: spaceBelow >= height ? bottom + gutter : Math.max(gutter, top - height - gutter),
  }
  popup.querySelector('button')?.focus({ preventScroll: true })
}

function closeMenu() {
  position.value = null
}

function dismissMenu() {
  closeMenu()
  trigger.value?.focus({ preventScroll: true })
}

function handleOutsidePointer(event) {
  if (trigger.value?.contains(event.target) || menu.value?.$el?.contains(event.target)) return
  closeMenu()
}

async function selectLanguage({ key }) {
  closeMenu()
  changing.value = true
  try {
    if (key !== appLocale.value) await setAppLocale(key)
  } catch (error) {
    console.warn('[AUTH]', error)
  } finally {
    changing.value = false
    await nextTick()
    trigger.value?.focus({ preventScroll: true })
  }
}

onMounted(() => {
  window.addEventListener('pointerdown', handleOutsidePointer, true)
  window.addEventListener('resize', closeMenu)
  window.addEventListener('scroll', closeMenu, true)
})

onUnmounted(() => {
  window.removeEventListener('pointerdown', handleOutsidePointer, true)
  window.removeEventListener('resize', closeMenu)
  window.removeEventListener('scroll', closeMenu, true)
})
</script>

<template>
  <button
    ref="trigger"
    class="authorization-language-trigger"
    :class="{ 'is-inline': inline }"
    type="button"
    :disabled="changing"
    :aria-label="t('ui.app.text.settings_general_language_label')"
    :title="t('ui.app.text.settings_general_language_label')"
    :aria-expanded="Boolean(position)"
    :aria-controls="position ? menuId : undefined"
    @click="openMenu"
    @contextmenu.prevent="openMenu"
    @keydown.esc="dismissMenu"
  >
    <LanguageGlobeIcon />
  </button>
  <Teleport v-if="position" :to="trigger?.closest('dialog') || 'body'">
    <AppContextMenu
      :id="menuId"
      ref="menu"
      class="app-context-menu--compact"
      visible
      :x="position.x"
      :y="position.y"
      :items="items"
      @contextmenu.prevent
      @keydown.esc.stop="dismissMenu"
      @select="selectLanguage"
    />
  </Teleport>
</template>

<style scoped>
.authorization-language-trigger {
  position: absolute;
  inset-block-start: clamp(4px, 1vw, 9px);
  inset-inline-end: clamp(4px, 1vw, 9px);
  z-index: 2;
  display: grid;
  place-items: center;
  width: 21px;
  height: 21px;
  padding: 2px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: inherit;
  cursor: pointer;
}

.authorization-language-trigger svg { width: 100%; height: 100%; }
.authorization-language-trigger.is-inline { position: static; }
.authorization-language-trigger:is(:hover, :focus-visible, [aria-expanded='true']) {
  background: color-mix(in srgb, currentColor 12%, transparent);
}
</style>
