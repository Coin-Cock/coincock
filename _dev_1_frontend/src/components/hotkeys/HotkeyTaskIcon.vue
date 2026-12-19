<script setup>
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
</script>

<template>
  <FloatingTooltip
    placement="top"
    align="center"
    width="240px"
    trigger-class="hotkey-task-trigger"
    tooltip-class="smart-floating-tooltip info-tooltip"
  >
    <svg
      class="hotkey-task-icon"
      viewBox="0 0 512 512"
      fill="currentColor"
      :aria-label="$t('ui.hotkeys.task_origin')"
      role="img"
    >
      <g transform="translate(512 0) scale(-1 1)">
        <path
          d="M246.086,115.746h-88.671c-30.282-.007-57.904,12.335-77.725,32.202-19.859,19.813-32.208,47.427-32.193,77.724v124.134c0,44.374,16.991,84.84,44.752,114.251,27.699,29.418,66.6,47.959,109.502,47.943,42.901,.016,81.802-18.525,109.502-47.943,27.761-29.411,44.76-69.877,44.76-114.251V225.672c.008-30.298-12.343-57.912-32.202-77.732C303.983,128.081,276.368,115.739,246.086,115.746zM89.983,225.672c.015-18.694,7.516-35.416,19.75-47.689,12.265-12.234,28.995-19.736,47.682-19.751h43.819v101.199H89.983V225.672zM313.526,349.806c0,33.466-12.79,63.478-33.172,85.087-20.438,21.601-48.044,34.607-78.603,34.622-30.559-.015-58.158-13.021-78.604-34.622-20.375-21.609-33.164-51.613-33.164-85.087v-60.031h223.544V349.806z"
        />
        <path
          d="M271.033 0h24.284v69.799h-24.284zM237.93 78.672 203.03 18.217 181.999 30.359 216.899 90.808zM394.704 169.187v24.276h69.792l.007-24.284zM434.137 80.146 373.689 115.045 385.831 136.076 446.272 101.176zM384.343 30.367 363.321 18.217 328.421 78.672 349.451 90.808z"
        />
      </g>
    </svg>
    <template #content>
      <div class="tt-desc">{{ $t('ui.hotkeys.task_origin') }}</div>
    </template>
  </FloatingTooltip>
</template>
<style scoped>
.hotkey-task-icon {
  width: 18px;
  height: 18px;
  vertical-align: middle;
  flex-shrink: 0;
  color: var(--accent-gold);
}
.hotkey-task-trigger {
  display: inline-flex;
  align-items: center;
  margin-left: 5.33px;
  cursor: help;
}
</style>
