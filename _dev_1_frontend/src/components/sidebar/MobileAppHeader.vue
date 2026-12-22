<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps({
  items: { type: Array, required: true },
  activePage: { type: String, required: true },
  selectPage: { type: Function, required: true },
  logsOpen: Boolean,
  refreshing: Boolean,
})
const emit = defineEmits(['toggle-logs', 'refresh'])
const root = ref(null)
const trigger = ref(null)
const open = ref(false)
const active = computed(() => props.items.find(item => item.id === props.activePage))

function select(item) {
  if (props.selectPage(item.id) && !item.hasSections) open.value = false
}

function dismiss(event) {
  if (!root.value?.contains(event.target)) open.value = false
}

function escape() {
  if (!open.value) return
  open.value = false
  trigger.value?.focus()
}

watch(() => props.activePage, () => {
  if (!active.value?.hasSections) open.value = false
})
onMounted(() => document.addEventListener('pointerdown', dismiss))
onBeforeUnmount(() => document.removeEventListener('pointerdown', dismiss))
</script>

<template>
  <header ref="root" class="mobile-app-header"
    @keydown.esc.stop="escape">
    <button ref="trigger" type="button" class="mobile-app-header__trigger"
      :aria-label="`${ $t('ui.app.text.sidebar_menu') } · ${ $t(active?.labelKey || 'ui.app.text.sidebar_menu') }`"
      :aria-expanded="open" aria-controls="mobile-app-menu" @click="open = !open">
      <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <path d="M4 6h16M4 12h16M4 18h16" />
      </svg>
      <span>{{ $t(active?.labelKey || 'ui.app.text.sidebar_menu') }}</span>
    </button>

    <button type="button" class="mobile-app-header__logs" :aria-pressed="logsOpen"
      aria-controls="mobile-app-logs" @click="open = false; emit('toggle-logs')">
      {{ $t('ui.website_demo.logs') }}
    </button>
    <slot name="status" />
    <slot name="restart" />
    <button type="button" class="mobile-app-header__refresh"
      :aria-label="$t(refreshing ? 'ui.app.text.page_refreshing' : 'ui.app.text.page_refresh')"
      :aria-busy="refreshing" :disabled="refreshing" @click="emit('refresh')">
      <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor"
        stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
        <path d="M20 11a8 8 0 0 0-14-4l-2 2m0-5v5h5m-5 4a8 8 0 0 0 14 4l2-2m0 5v-5h-5" />
      </svg>
    </button>

    <nav v-show="open" id="mobile-app-menu" class="mobile-app-menu"
      :class="{ 'mobile-app-menu--sections': active?.hasSections }"
      :aria-label="$t('ui.app.text.sidebar_menu')">
      <div class="mobile-app-menu__pages">
        <button v-for="item in items" :key="item.id" type="button"
          :aria-current="item.id === activePage ? 'page' : undefined" @click="select(item)">
          <component :is="item.icon" aria-hidden="true" />
          <span>{{ $t(item.labelKey) }}</span>
          <svg v-if="item.hasSections" class="mobile-app-menu__chevron" aria-hidden="true"
            viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="m9 5 7 7-7 7" />
          </svg>
        </button>
      </div>
      <div v-show="active?.hasSections" class="mobile-app-menu__sections"
        @click="$event.target.closest('button') && (open = false)">
        <slot />
      </div>
    </nav>
  </header>
</template>

<style scoped>
.mobile-app-header {
  position: relative;
  z-index: 10021;
  display: flex;
  align-items: center;
  gap: 4px;
  flex: none;
  min-height: 33px;
  padding-inline: 7px;
  color: var(--text-primary);
  background: var(--bg-body);
}
.mobile-app-header button {
  appearance: none;
  border: 0;
  background: transparent;
  color: inherit;
  cursor: pointer;
  font: inherit;
}
.mobile-app-header__trigger { min-width: 0; }
.mobile-app-header__logs { flex: none; }
.mobile-app-header :slotted(.mobile-app-status) { margin-inline-start: auto; }
.mobile-app-header .mobile-app-header__refresh {
  display: grid;
  place-items: center;
  flex: none;
  width: 33px;
  height: 33px;
  padding: 0;
  color: var(--text-tertiary);
}
.mobile-app-header .mobile-app-header__refresh:active { color: var(--accent-gold); }
.mobile-app-header .mobile-app-header__refresh:disabled { opacity: .55; }
.mobile-app-header .mobile-app-header__refresh svg { width: 17px; height: 17px; }
.mobile-app-header .mobile-app-header__refresh[aria-busy='true'] svg {
  animation: mobile-page-refresh 0.85s linear infinite;
}
@keyframes mobile-page-refresh { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) {
  .mobile-app-header .mobile-app-header__refresh[aria-busy='true'] svg { animation: none; }
}
.mobile-app-header :is(.mobile-app-header__trigger, .mobile-app-header__logs) {
  display: flex;
  align-items: center;
  min-height: 33px;
  padding: 0 4px;
  gap: 6px;
  font-size: 13px;
  font-weight: 650;
}
.mobile-app-header__trigger span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.mobile-app-header .mobile-app-header__logs { color: var(--text-secondary); }
.mobile-app-header .mobile-app-header__logs[aria-pressed='true'] { color: var(--accent-gold); }
.mobile-app-header svg { width: 17px; height: 17px; flex: none; }
.mobile-app-menu {
  position: absolute;
  inset-block-start: calc(100% + 4px);
  inset-inline-start: 0;
  width: min(calc(100vw - 12px), 220px);
  display: grid;
  background: var(--bg-card);
  border: 1px solid var(--border-color);
  border-radius: 12px;
  box-shadow: var(--shadow-card);
  overflow: hidden;
}
.mobile-app-menu--sections {
  width: min(calc(100vw - 12px), 426px);
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
}
.mobile-app-menu__pages, .mobile-app-menu__sections {
  min-width: 0;
  max-height: min(72dvh, 34rem);
  overflow-y: auto;
  padding: 5px;
}
.mobile-app-menu__sections { border-inline-start: 1px solid var(--border-color); }
.mobile-app-menu__pages button {
  width: 100%;
  min-height: 43px;
  text-align: start;
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px;
  border-radius: 7px;
  font-size: 12px;
}
.mobile-app-menu__pages button[aria-current='page'] {
  background: var(--bg-input);
  color: var(--accent-gold);
}
.mobile-app-menu__pages button span { min-width: 0; overflow-wrap: anywhere; }
.mobile-app-menu__pages .mobile-app-menu__chevron { width: 12px; margin-inline-start: auto; }
</style>
