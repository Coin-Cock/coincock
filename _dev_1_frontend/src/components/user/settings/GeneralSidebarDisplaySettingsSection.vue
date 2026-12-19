<script setup>
import {
  SIDEBAR_DISPLAY_POSITIONS,
  SIDEBAR_DISPLAY_STYLES,
} from '@/constants/app/sidebarNavigation'
import { useSidebarNavigation } from '@/composables/app/useSidebarNavigation'

const {
  displayPosition,
  displayStyle,
  setSidebarDisplayPosition,
  setSidebarDisplayStyle,
} = useSidebarNavigation()

const positionOptions = Object.freeze([
  {
    id: SIDEBAR_DISPLAY_POSITIONS.LEFT,
    labelKey: 'ui.app.text.settings_general_sidebar_display_position_left',
  },
  {
    id: SIDEBAR_DISPLAY_POSITIONS.RIGHT,
    labelKey: 'ui.app.text.settings_general_sidebar_display_position_right',
  },
])

const styleOptions = Object.freeze([
  {
    id: SIDEBAR_DISPLAY_STYLES.SOLID,
    labelKey: 'ui.app.text.settings_general_sidebar_display_style_solid',
  },
  {
    id: SIDEBAR_DISPLAY_STYLES.LIQUID_GLASS,
    labelKey: 'ui.app.text.settings_general_sidebar_display_style_liquid_glass',
  },
])

const handlePositionChange = (nextPosition) => {
  if (nextPosition === displayPosition.value) return
  setSidebarDisplayPosition(nextPosition)
}

const handleStyleChange = (nextStyle) => {
  if (nextStyle === displayStyle.value) return
  setSidebarDisplayStyle(nextStyle)
}
</script>

<template>
  <section class="settings-panel-preferences__setting">
    <div class="premium-setting-header">
      <h3 class="premium-setting-title">
        {{ $t('ui.app.text.settings_general_sidebar_display_title') }}
      </h3>
    </div>

    <div class="settings-panel-two-row">
      <div class="settings-panel-two-row__row">
        <span class="settings-panel-two-row__label">
          {{ $t('ui.app.text.settings_general_sidebar_display_position_label') }}
        </span>
        <div class="settings-panel-preferences__chip-row settings-panel-two-row__chip-row">
          <template v-for="option in positionOptions" :key="`settings-general-sidebar-position-${option.id}`">
            <input
              :id="`settings-general-sidebar-position-${option.id}`"
              class="account-radio-input"
              type="radio"
              name="settings-general-sidebar-position"
              :checked="displayPosition === option.id"
              @change="handlePositionChange(option.id)"
            />
            <label
              :for="`settings-general-sidebar-position-${option.id}`"
              class="account-radio-label settings-panel-preferences__chip-label"
            >
              {{ $t(option.labelKey) }}
            </label>
          </template>
        </div>
      </div>

      <div class="settings-panel-two-row__row">
        <span class="settings-panel-two-row__label">
          {{ $t('ui.app.text.settings_general_sidebar_display_style_label') }}
        </span>
        <div class="settings-panel-preferences__chip-row settings-panel-two-row__chip-row">
          <template v-for="option in styleOptions" :key="`settings-general-sidebar-style-${option.id}`">
            <input
              :id="`settings-general-sidebar-style-${option.id}`"
              class="account-radio-input"
              type="radio"
              name="settings-general-sidebar-style"
              :checked="displayStyle === option.id"
              @change="handleStyleChange(option.id)"
            />
            <label
              :for="`settings-general-sidebar-style-${option.id}`"
              class="account-radio-label settings-panel-preferences__chip-label"
            >
              {{ $t(option.labelKey) }}
            </label>
          </template>
        </div>
      </div>
    </div>
  </section>
</template>
