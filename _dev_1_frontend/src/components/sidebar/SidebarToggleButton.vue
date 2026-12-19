<script setup>
import { computed } from 'vue'
import { SIDEBAR_LAYOUT_MODES } from '@/constants/app/sidebarNavigation'

const props = defineProps({
  mode: {
    type: String,
    required: true,
  },
  showLabel: {
    type: Boolean,
    default: false,
  },
  label: {
    type: String,
    default: '',
  },
})

const emit = defineEmits(['toggle'])

const modeLabelKey = computed(() => {
  if (props.mode === SIDEBAR_LAYOUT_MODES.COLLAPSED) {
    return 'ui.app.text.sidebar_mode_collapsed'
  }
  if (props.mode === SIDEBAR_LAYOUT_MODES.COMPACT) {
    return 'ui.app.text.sidebar_mode_compact'
  }
  return 'ui.app.text.sidebar_mode_expanded'
})

const resolvedLabel = computed(() => props.label || modeLabelKey.value)
</script>

<template>
  <button
    class="sidebar-toggle"
    :class="{ 'is-icon-only': !showLabel }"
    type="button"
    :title="$t(modeLabelKey)"
    @click="emit('toggle')"
  >
    <span class="sidebar-toggle__icon-wrap" aria-hidden="true">
      <svg viewBox="0 0 24 24" fill="none" class="sidebar-toggle__icon">
        <rect
          v-if="mode === SIDEBAR_LAYOUT_MODES.EXPANDED"
          x="3.5"
          y="4.5"
          width="7"
          height="15"
          rx="1.75"
          fill="currentColor"
          opacity="0.88"
        />
        <rect
          v-else-if="mode === SIDEBAR_LAYOUT_MODES.COMPACT"
          x="3.8"
          y="4.5"
          width="1.7"
          height="15"
          rx="0.75"
          fill="currentColor"
          opacity="0.88"
        />

        <path
          v-if="mode === SIDEBAR_LAYOUT_MODES.COLLAPSED"
          d="M4 7.5H20M4 12H20M4 16.5H20"
          stroke="currentColor"
          stroke-width="1.8"
          stroke-linecap="round"
        />
        <path
          v-else-if="mode === SIDEBAR_LAYOUT_MODES.COMPACT"
          d="M8.4 7.5H20M8.4 12H20M8.4 16.5H20"
          stroke="currentColor"
          stroke-width="1.8"
          stroke-linecap="round"
        />
        <path
          v-else
          d="M12.5 7.5H20M12.5 12H20M12.5 16.5H20"
          stroke="currentColor"
          stroke-width="1.8"
          stroke-linecap="round"
        />
      </svg>
    </span>
    <Transition name="sidebar-toggle-label">
      <span v-if="showLabel" class="sidebar-toggle__label">{{ $t(resolvedLabel) }}</span>
    </Transition>
  </button>
</template>

<style scoped>
.sidebar-toggle {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 12px;
  width: 100%;
  min-height: 48px;
  padding: 0 12px;
  border: none;
  border-radius: 0;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  overflow: hidden;
  transition: color 0.2s ease;
}

.sidebar-toggle:hover {
  color: var(--accent-gold);
}

.sidebar-toggle.is-icon-only {
  justify-content: flex-start;
  padding: 0 12px;
}

.sidebar-toggle__icon-wrap {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  flex: 0 0 auto;
}

.sidebar-toggle__icon {
  width: 26px;
  height: 26px;
}

.sidebar-toggle__label {
  flex: 1;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.2;
  text-align: left;
  display: block;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: clip;
}

.sidebar-toggle-label-enter-active {
  transition:
    opacity 0.22s ease,
    transform 0.28s cubic-bezier(0.22, 1, 0.36, 1),
    filter 0.28s ease;
  transition-delay: 28ms;
}

.sidebar-toggle-label-leave-active {
  transition:
    opacity 0.12s ease,
    transform 0.12s ease,
    filter 0.12s ease;
}

.sidebar-toggle-label-enter-from,
.sidebar-toggle-label-leave-to {
  opacity: 0;
  transform: translateX(-7px);
  filter: blur(6px);
}

.sidebar-toggle-label-enter-to,
.sidebar-toggle-label-leave-from {
  opacity: 1;
  transform: translateX(0);
  filter: blur(0);
}
</style>
