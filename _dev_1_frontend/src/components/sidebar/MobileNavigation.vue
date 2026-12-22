<script setup>
import { computed, ref, watch } from 'vue'

const props = defineProps({
  topItems: { type: Array, required: true },
  bottomItems: { type: Array, required: true },
  activeNavId: { type: String, required: true },
})
const emit = defineEmits(['select'])
const details = ref(null)
const items = computed(() => [...props.topItems, ...props.bottomItems])
const activeItem = computed(() => items.value.find(item => item.id === props.activeNavId))

function closeMenu() {
  if (details.value) details.value.open = false
}

watch(() => props.activeNavId, closeMenu)
</script>

<template>
  <nav class="mobile-navigation" :aria-label="$t('ui.app.text.sidebar_menu')">
    <details ref="details" @keydown.esc.stop="closeMenu"
      @focusout="!$event.currentTarget.contains($event.relatedTarget) && closeMenu()">
      <summary>
        <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M4 6h16M4 12h16M4 18h16" />
        </svg>
        {{ $t(activeItem?.labelKey || 'ui.app.text.sidebar_menu') }}
      </summary>
      <div class="mobile-navigation__items">
        <button v-for="item in items" :key="item.id" type="button"
          :aria-current="item.id === activeNavId ? 'page' : undefined"
          @click="emit('select', item.id)">
          <component :is="item.icon" aria-hidden="true" />
          {{ $t(item.labelKey) }}
        </button>
      </div>
    </details>
  </nav>
</template>

<style scoped>
.mobile-navigation {
  display: none;
}

@media (max-width: 720px) {
  .is-mobile-client .mobile-navigation {
    display: block;
    position: sticky;
    inset-block-start: env(safe-area-inset-top);
    z-index: 10021;
    background: var(--bg-body);
    border-bottom: 1px solid var(--border-color);
    color: var(--text-primary);
  }

  .mobile-navigation summary,
  .mobile-navigation button {
    display: flex;
    align-items: center;
    gap: 10px;
    min-height: 44px;
    padding-inline: 14px;
    font: inherit;
    color: inherit;
    cursor: pointer;
  }

  .mobile-navigation summary {
    list-style: none;
  }

  .mobile-navigation summary::-webkit-details-marker {
    display: none;
  }

  .mobile-navigation svg {
    width: 19px;
    height: 19px;
    flex: none;
  }

  .mobile-navigation__items {
    position: absolute;
    inset-inline: 0;
    max-height: 65dvh;
    overflow: auto;
    background: var(--bg-card);
    border-bottom: 1px solid var(--border-color);
  }

  .mobile-navigation button {
    width: 100%;
    background: transparent;
    border: 0;
  }

  .mobile-navigation button[aria-current='page'] {
    font-weight: 700;
    background: var(--bg-input);
  }
}
</style>
