<script setup>
import { computed, onMounted, ref } from 'vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import NavigationDialogButton from '@/components/shared/NavigationDialogButton.vue'
import EnglishTerminologyDialog from '@/components/user/settings/EnglishTerminologyDialog.vue'
import { useLocaleTimeZoneSettings } from '@/composables/app/useLocaleTimeZoneSettings'
import { useLogLanguageSettings } from '@/composables/app/useLogLanguageSettings'
import { reloadToGeneralSettingsPage } from '@/composables/user/useSettingsPageReload'
import { SETTINGS_GENERAL_CONTROL_ID_LANGUAGE } from '@/constants/user/settingsSections'
import { tGlobal } from '@/i18n'
import { isWebsiteDemo } from '@/websiteDemo/mode'
import { useDemoLogLanguage } from '@/websiteDemo/language'

const TERMINOLOGY_AUTO_OPENED_KEY = 'trade_english_terminology_auto_opened'
const TERMINOLOGY_PENDING_KEY = 'trade_english_terminology_pending'
const GENERAL_SETTINGS_VISITED_RUN_KEY = 'trade_general_settings_visited_run'

const { appLocale, appTimeZone, languageOptions, timeZoneOptions, setAppLocale, setAppTimeZone } =
  useLocaleTimeZoneSettings()
const languageSelect = ref(null)
const timeZoneSelect = ref(null)
const terminologyOpen = ref(false)
const isEnglish = computed(() => appLocale.value === 'en')
const { logLanguage, savingLogLanguage, loadLogLanguage, updateLogLanguage } =
  isWebsiteDemo ? useDemoLogLanguage() : useLogLanguageSettings()
const logLanguageLoaded = ref(false)
const logLanguageError = ref('')

const languageSelectOptions = computed(() =>
  languageOptions.value.map(({ value, labelKey, displayCode }) => ({
    value,
    label: `${tGlobal(labelKey)} (${displayCode})`,
  })),
)

const logLanguageOptions = computed(() =>
  languageOptions.value
    .filter(({ displayCode }) => displayCode === 'en' || displayCode === 'zh')
    .map(({ labelKey, displayCode }) => ({
      value: displayCode,
      label: `${tGlobal(labelKey)} (${displayCode})`,
    })),
)

const handleLogLanguageChange = async (value) => {
  if (savingLogLanguage.value || value === logLanguage.value) return
  logLanguageError.value = ''
  try {
    await updateLogLanguage(value)
  } catch {
    logLanguageError.value = 'ui.app.text.settings_general_log_language_save_failed'
  }
}

const handleLocaleChange = async (value) => {
  if (value === appLocale.value) return
  const nextLocale = await setAppLocale(value)
  if (!isWebsiteDemo && nextLocale === 'en' && !localStorage.getItem(TERMINOLOGY_AUTO_OPENED_KEY)) {
    sessionStorage.setItem(TERMINOLOGY_PENDING_KEY, '1')
  }
  reloadToGeneralSettingsPage()
}

const handleTimeZoneChange = (value) => {
  const previousTimeZone = appTimeZone.value
  const nextTimeZone = setAppTimeZone(value)
  if (nextTimeZone !== previousTimeZone) reloadToGeneralSettingsPage()
}

onMounted(() => {
  loadLogLanguage()
    .then(() => { logLanguageLoaded.value = true })
    .catch(() => {
      logLanguageError.value = 'ui.app.text.settings_general_log_language_load_failed'
    })

  if (isWebsiteDemo) return
  const frontendRunId = import.meta.env.VITE_FRONTEND_RUN_ID
  const firstVisit = localStorage.getItem(GENERAL_SETTINGS_VISITED_RUN_KEY) !== frontendRunId
  if (firstVisit) localStorage.setItem(GENERAL_SETTINGS_VISITED_RUN_KEY, frontendRunId)
  if (!isEnglish.value) return

  const switchedToEnglish = sessionStorage.getItem(TERMINOLOGY_PENDING_KEY) === '1'
  if (switchedToEnglish) sessionStorage.removeItem(TERMINOLOGY_PENDING_KEY)
  const firstEnglishSwitch =
    switchedToEnglish && !localStorage.getItem(TERMINOLOGY_AUTO_OPENED_KEY)
  if (firstEnglishSwitch) localStorage.setItem(TERMINOLOGY_AUTO_OPENED_KEY, '1')

  terminologyOpen.value = firstVisit || firstEnglishSwitch
})

defineExpose({
  open(controlId) {
    const select =
      controlId === SETTINGS_GENERAL_CONTROL_ID_LANGUAGE ? languageSelect.value : timeZoneSelect.value
    select?.open()
  },
})
</script>

<template>
  <section class="settings-panel-preferences__setting">
    <div class="premium-setting-header">
      <h3 class="premium-setting-title">
        {{ $t('ui.app.text.settings_general_display_preferences_title') }}
      </h3>
    </div>

    <div class="display-preferences__fields">
      <label class="display-preferences__field">
        <span class="display-preferences__label">
          {{ $t('ui.app.text.settings_general_timezone_label') }}
        </span>
        <CustomSelect
          ref="timeZoneSelect"
          class="display-preferences__controls"
          :model-value="appTimeZone"
          :options="timeZoneOptions"
          @update:model-value="handleTimeZoneChange"
        />
      </label>

      <div class="display-preferences__field">
        <span class="display-preferences__label">
          {{ $t('ui.app.text.settings_general_language_label') }}
        </span>
        <div
          class="display-preferences__controls"
          role="group"
          :aria-label="$t('ui.app.text.settings_general_language_label')"
        >
          <CustomSelect
            ref="languageSelect"
            class="display-preferences__dropdown"
            :model-value="appLocale"
            :options="languageSelectOptions"
            @update:model-value="handleLocaleChange"
          />
          <NavigationDialogButton
            v-if="isEnglish"
            trigger-class="display-preferences__help"
            :dialog-open="terminologyOpen"
            :name="$t('ui.english_terminology.navigation_name')"
            @click="terminologyOpen = true"
          />
        </div>
      </div>

      <div class="display-preferences__field">
        <span class="display-preferences__label">
          {{ $t('ui.app.text.settings_general_log_language_label') }}
        </span>
        <div
          class="display-preferences__controls"
          role="group"
          :aria-label="$t('ui.app.text.settings_general_log_language_label')"
        >
          <CustomSelect
            class="display-preferences__dropdown"
            :model-value="logLanguage"
            :options="logLanguageOptions"
            :disabled="!logLanguageLoaded || savingLogLanguage"
            @update:model-value="handleLogLanguageChange"
          />
        </div>
      </div>
      <p v-if="logLanguageError" role="alert">{{ $t(logLanguageError) }}</p>
    </div>

    <EnglishTerminologyDialog v-if="isEnglish" v-model="terminologyOpen" />
  </section>
</template>

<style scoped>
.display-preferences__fields {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.display-preferences__field {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-width: 0;
  margin: 0 0 4px;
}

.display-preferences__label {
  flex: 0 0 auto;
  font-size: 12px;
  line-height: 1.3;
  color: var(--text-secondary);
}

.display-preferences__controls {
  display: flex;
  flex: 1 1 0;
  gap: 6px;
  min-width: 0;
  max-width: 420px;
}

.display-preferences__dropdown {
  flex: 1 1 0;
  min-width: 0;
}

.display-preferences__controls :deep(.display-preferences__help) {
  flex: 0 0 auto;
  align-self: stretch;
  aspect-ratio: 1;
  width: auto;
  height: auto;
  padding: 0;
  border-radius: 4px;
  pointer-events: none;
}

.display-preferences__controls :deep(.display-preferences__help),
.display-preferences__controls :deep(.display-preferences__help:hover) {
  background: transparent;
  border-color: transparent;
  box-shadow: none;
}

.display-preferences__controls :deep(.display-preferences__help svg) {
  width: 36px;
  height: 36px;
}

.display-preferences__controls :deep(.display-preferences__help svg > path) {
  pointer-events: visiblePainted;
}

@media (max-width: 680px) {
  .display-preferences__field {
    align-items: stretch;
    flex-direction: column;
    gap: 6px;
  }

  .display-preferences__controls {
    flex: 0 0 auto;
    max-width: none;
  }
}
</style>
