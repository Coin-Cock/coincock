<script setup>
import { computed, ref } from 'vue'
import { onPageRefreshMounted as onMounted } from '@/composables/app/usePageRefresh'
import { useI18n } from 'vue-i18n'
import {
  COLOR_STYLE_DIRECTION_GREEN_UP_RED_DOWN,
  COLOR_STYLE_DIRECTION_RED_UP_GREEN_DOWN,
  COLOR_STYLE_PALETTE_CLASSIC,
  COLOR_STYLE_PALETTE_COLORBLIND,
} from '@/constants/app/colorStyle'
import { useColorStyleSettings } from '@/composables/app/useColorStyleSettings'

const { t } = useI18n()
const {
  directionMode,
  paletteMode,
  colorStyleSettingsLoading,
  ensureColorStyleSettingsLoaded,
  updateColorStyleSettings,
} = useColorStyleSettings()

const directionOptions = Object.freeze([
  {
    id: COLOR_STYLE_DIRECTION_GREEN_UP_RED_DOWN,
    labelKey: 'ui.app.text.settings_general_color_style_direction_green_up_red_down',
  },
  {
    id: COLOR_STYLE_DIRECTION_RED_UP_GREEN_DOWN,
    labelKey: 'ui.app.text.settings_general_color_style_direction_red_up_green_down',
  },
])

const paletteOptions = Object.freeze([
  {
    id: COLOR_STYLE_PALETTE_CLASSIC,
    labelKey: 'ui.app.text.settings_general_color_style_palette_classic',
  },
  {
    id: COLOR_STYLE_PALETTE_COLORBLIND,
    labelKey: 'ui.app.text.settings_general_color_style_palette_colorblind',
  },
])

const controlsDisabled = computed(() => colorStyleSettingsLoading.value)

const handleDirectionChange = async (nextMode) => {
  if (controlsDisabled.value) return
  if (nextMode === directionMode.value) return
  try {
    await updateColorStyleSettings({ directionMode: nextMode })
  } catch (error) {
    alert(error?.response?.data?.detail || error?.message || t('ui.app.text.settings_general_color_style_save_failed'))
  }
}

const handlePaletteChange = async (nextMode) => {
  if (controlsDisabled.value) return
  if (nextMode === paletteMode.value) return
  try {
    await updateColorStyleSettings({ paletteMode: nextMode })
  } catch (error) {
    alert(error?.response?.data?.detail || error?.message || t('ui.app.text.settings_general_color_style_save_failed'))
  }
}

onMounted(() => {
  return ensureColorStyleSettingsLoaded().catch((error) => {
    console.error('[GeneralColorStyleSettings]', t('ui.frontend_log.color_style_load_failed'), error)
  })
})
</script>

<template>
  <section class="settings-panel-preferences__setting">
    <div class="premium-setting-header">
      <h3 class="premium-setting-title">
        {{ $t('ui.app.text.settings_general_color_style_title') }}
      </h3>
      <p v-if="$t('ui.app.text.settings_general_color_style_description')" class="premium-setting-desc">
        {{ $t('ui.app.text.settings_general_color_style_description') }}
      </p>
    </div>

    <div class="settings-panel-two-row">
      <div class="settings-panel-two-row__row">
        <span class="settings-panel-two-row__label">
          {{ $t('ui.app.text.settings_general_color_style_direction_label') }}
        </span>
        <div class="settings-panel-preferences__chip-row settings-panel-two-row__chip-row">
          <template v-for="option in directionOptions" :key="`settings-general-color-direction-${option.id}`">
            <input
              :id="`settings-general-color-direction-${option.id}`"
              class="account-radio-input"
              type="radio"
              name="settings-general-color-direction"
              :checked="directionMode === option.id"
              :disabled="controlsDisabled"
              @change="handleDirectionChange(option.id)"
            />
            <label
              :for="`settings-general-color-direction-${option.id}`"
              class="account-radio-label settings-panel-preferences__chip-label"
              :class="{ 'is-disabled': controlsDisabled }"
            >
              {{ $t(option.labelKey) }}
            </label>
          </template>
        </div>
      </div>

      <div class="settings-panel-two-row__row">
        <span class="settings-panel-two-row__label">
          {{ $t('ui.app.text.settings_general_color_style_palette_label') }}
        </span>
        <div class="settings-panel-preferences__chip-row settings-panel-two-row__chip-row">
          <template v-for="option in paletteOptions" :key="`settings-general-color-palette-${option.id}`">
            <input
              :id="`settings-general-color-palette-${option.id}`"
              class="account-radio-input"
              type="radio"
              name="settings-general-color-palette"
              :checked="paletteMode === option.id"
              :disabled="controlsDisabled"
              @change="handlePaletteChange(option.id)"
            />
            <label
              :for="`settings-general-color-palette-${option.id}`"
              class="account-radio-label settings-panel-preferences__chip-label"
              :class="{ 'is-disabled': controlsDisabled }"
            >
              {{ $t(option.labelKey) }}
            </label>
          </template>
        </div>
      </div>
    </div>
  </section>
</template>
