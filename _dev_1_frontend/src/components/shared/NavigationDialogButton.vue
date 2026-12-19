<script setup>
import { useId } from 'vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'

defineProps({
  name: { type: String, required: true },
  dialogOpen: { type: Boolean, required: true },
  triggerClass: { type: String, default: '' },
})

defineEmits(['click'])
const iconMaskId = useId()
</script>

<template>
  <FloatingTooltip
    trigger-tag="button"
    :trigger-class="['icon-circle-btn', triggerClass]"
    :disabled="dialogOpen"
    align="end"
    tooltip-class="compact-floating-tooltip small-floating-tooltip"
    type="button"
    :aria-label="$t('ui.common.navigation_dialog_tooltip', { name })"
    aria-haspopup="dialog"
    @click="$emit('click', $event)"
  >
    <slot>
      <svg viewBox="0 0 1024 1024" fill="currentColor" aria-hidden="true">
        <defs>
          <mask :id="iconMaskId" maskUnits="userSpaceOnUse" x="0" y="0" width="1024" height="1024">
            <rect width="1024" height="1024" fill="#ffffff" />
            <path
              d="M408 357C408 333 434 319 472 319C510 319 536 333 536 356C536 379 515 390 495 401C479 410 472 418 472 429"
              fill="none"
              stroke="#000000"
              stroke-width="31"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
            <circle cx="472" cy="472.5" r="17" fill="#000000" />
          </mask>
        </defs>
        <path
          :mask="`url(#${iconMaskId})`"
          d="M304 237.568c-4.864 1.024-14.464 4.48-21.12 7.808-21.376 10.496-37.632 30.208-44.416 54.144-2.176 7.936-2.304 17.664-2.304 193.92v185.6l3.584 10.24c8.448 23.808 24.576 41.6 46.464 51.328 16.128 7.168 8.064 6.912 244.48 6.912 194.432 0 218.752-0.256 222.976-2.048 6.016-2.432 11.264-7.424 14.464-13.568 2.304-4.608 2.432-10.752 2.432-218.624 0-232.448 0.384-218.624-6.784-226.304-6.144-6.656-10.112-7.552-35.072-8.192l-23.424-0.64V433.92c0 174.08 0.64 162.304-9.216 173.44-2.816 3.2-7.552 7.168-10.496 8.704l-5.248 2.816-176.384 0.64-176.512 0.64-3.712 4.224c-3.584 3.968-3.712 4.608-3.712 17.024 0 12.544 0.128 12.928 3.712 16.64l3.712 3.712h185.472c121.344 0 187.008 0.512 190.08 1.28 5.888 1.664 13.184 9.728 15.104 16.512 2.688 10.24-3.712 21.504-13.952 24.448-3.2 1.024-65.664 1.28-199.168 1.024l-194.56-0.384-6.144-2.816c-8.448-3.968-19.2-14.464-22.784-22.528-2.944-6.4-3.072-7.808-3.072-38.016 0-27.904 0.256-32.128 2.432-37.76 3.072-7.936 12.16-17.792 20.608-22.144l6.4-3.456 163.84-0.64 163.84-0.64 6.016-2.944c7.808-3.84 13.44-9.6 17.152-17.536l3.072-6.4V235.52l-174.336 0.128c-146.56 0.128-175.872 0.384-183.424 1.92z"
        />
      </svg>
    </slot>
    <template #content>
      <span class="tt-desc">{{ $t('ui.common.navigation_dialog_tooltip', { name }) }}</span>
    </template>
  </FloatingTooltip>
</template>
