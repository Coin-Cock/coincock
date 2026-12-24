<script setup>
import { nextTick, onBeforeUnmount, ref } from 'vue'
import { onPageRefreshMounted as onMounted } from '@/composables/app/usePageRefresh'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import { getMonitorCredentialErrorMessage } from '@/components/account/socialAccounts/monitorCredentialErrors'
import FrontendPollingSettingsPanel from '@/components/user/settings/FrontendPollingSettingsPanel.vue'
import NoticePopupSettingsPanel from '@/components/user/settings/NoticePopupSettingsPanel.vue'
import GeneralColorStyleSettingsSection from '@/components/user/settings/GeneralColorStyleSettingsSection.vue'
import GeneralDebugSettingsSection from '@/components/user/settings/GeneralDebugSettingsSection.vue'
import GeneralDisplayPreferencesSection from '@/components/user/settings/GeneralDisplayPreferencesSection.vue'
import { isWebsiteDemo } from '@/websiteDemo/mode'
import GeneralSidebarDisplaySettingsSection from '@/components/user/settings/GeneralSidebarDisplaySettingsSection.vue'
import SettingsSaveTemplatesPanel from '@/components/user/settings/SettingsSaveTemplatesPanel.vue'
import HotkeySettingsPanel from '@/components/user/settings/HotkeySettingsPanel.vue'
import { useMobileLayout } from '@/composables/app/useMobileLayout'
import { useSidebarStartupSettings } from '@/composables/app/useSidebarStartupSettings'
import { useSystemLogSettings } from '@/composables/app/useSystemLogSettings'
import { useDiscordMonitorLogSettings } from '@/composables/app/useDiscordMonitorLogSettings'
import { useDiscordMonitorRuntimeSettings } from '@/composables/app/useDiscordMonitorRuntimeSettings'
import { useTelegramMonitorLogSettings } from '@/composables/app/useTelegramMonitorLogSettings'
import { useTelegramMonitorRuntimeSettings } from '@/composables/app/useTelegramMonitorRuntimeSettings'
import { useTwitterMonitorLogSettings } from '@/composables/app/useTwitterMonitorLogSettings'
import { useTwitterMonitorRuntimeSettings } from '@/composables/app/useTwitterMonitorRuntimeSettings'
import { useSidebarVisibilitySettings } from '@/composables/app/useSidebarVisibilitySettings'
import { usePredictionMarketPreferences } from '@/composables/user/usePredictionMarketPreferences'
import {
  SETTINGS_GENERAL_CONTROL_IDS,
  SETTINGS_GENERAL_CONTROL_OPEN_EVENT,
  SETTINGS_GENERAL_PENDING_CONTROL_STORAGE_KEY,
} from '@/constants/user/settingsSections'
import {
  SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TELEGRAM,
} from '@/constants/socialMediaPlatformDisplayNames'
import { tGlobal } from '@/i18n'
import {
  TWITTER_PAGES_AVAILABLE,
  DISCORD_PAGES_AVAILABLE,
} from '@/constants/socialMediaFeatureAvailability'

const { phone: isPhone } = useMobileLayout()
const displayPreferencesRef = ref(null)
const { sidebarVisibilityItems, setSidebarNavVisible } = useSidebarVisibilitySettings()
const { sidebarStartupItems, sidebarStartupTarget, setSidebarStartupTarget } =
  useSidebarStartupSettings()
const { predictionMarketEnabled, setPredictionMarketEnabled } = usePredictionMarketPreferences()
const {
  systemLogRecordEnabled,
  systemLogTransportEnabled,
  systemLogWindowEnabled,
  systemLogSettingsLoading,
  ensureSystemLogSettingsLoaded,
  updateSystemLogBackendSettings,
  setSystemLogWindowEnabled,
} = useSystemLogSettings()
const {
  discordMonitorEnabled,
  discordMonitorRuntimeLoading,
  ensureDiscordMonitorRuntimeLoaded,
  setDiscordMonitorEnabled,
} = useDiscordMonitorRuntimeSettings()
const {
  discordMonitorLogRecordEnabled,
  discordMonitorLogTransportEnabled,
  discordMonitorLogWindowEnabled,
  discordMonitorLogSettingsLoading,
  ensureDiscordMonitorLogSettingsLoaded,
  updateDiscordMonitorLogBackendSettings,
  setDiscordMonitorLogWindowEnabled,
} = useDiscordMonitorLogSettings()
const {
  telegramMonitorEnabled,
  telegramMonitorRuntimeLoading,
  ensureTelegramMonitorRuntimeLoaded,
  setTelegramMonitorEnabled,
} = useTelegramMonitorRuntimeSettings()
const {
  telegramMonitorLogRecordEnabled,
  telegramMonitorLogTransportEnabled,
  telegramMonitorLogWindowEnabled,
  telegramMonitorLogSettingsLoading,
  ensureTelegramMonitorLogSettingsLoaded,
  updateTelegramMonitorLogBackendSettings,
  setTelegramMonitorLogWindowEnabled,
} = useTelegramMonitorLogSettings()
const {
  twitterMonitorEnabled,
  twitterMonitorRuntimeLoading,
  ensureTwitterMonitorRuntimeLoaded,
  setTwitterMonitorEnabled,
} = useTwitterMonitorRuntimeSettings()
const {
  twitterMonitorLogRecordEnabled,
  twitterMonitorLogTransportEnabled,
  twitterMonitorLogWindowEnabled,
  twitterMonitorLogSettingsLoading,
  ensureTwitterMonitorLogSettingsLoaded,
  updateTwitterMonitorLogBackendSettings,
  setTwitterMonitorLogWindowEnabled,
} = useTwitterMonitorLogSettings()

const predictionMarketToggleOptions = Object.freeze([
  { id: 'on', value: true, labelKey: 'ui.app.text.settings_preferences_prediction_market_enabled' },
  { id: 'off', value: false, labelKey: 'ui.app.text.settings_preferences_prediction_market_disabled' },
])

const handleSidebarVisibilityToggle = (navId, event) => {
  const checked = event?.target?.checked
  setSidebarNavVisible(navId, checked)
}

const handleSidebarStartupTargetChange = (target) => {
  setSidebarStartupTarget(target)
}

const sanitizeGeneralControlId = (rawControlId) =>
  SETTINGS_GENERAL_CONTROL_IDS.includes(rawControlId) ? rawControlId : ''

const persistPendingGeneralControl = (controlId) => {
  if (typeof sessionStorage === 'undefined') return
  const normalizedControlId = sanitizeGeneralControlId(controlId)
  if (!normalizedControlId) return
  sessionStorage.setItem(SETTINGS_GENERAL_PENDING_CONTROL_STORAGE_KEY, normalizedControlId)
}

const consumePendingGeneralControl = () => {
  if (typeof sessionStorage === 'undefined') return ''
  const normalizedControlId = sanitizeGeneralControlId(
    sessionStorage.getItem(SETTINGS_GENERAL_PENDING_CONTROL_STORAGE_KEY),
  )
  sessionStorage.removeItem(SETTINGS_GENERAL_PENDING_CONTROL_STORAGE_KEY)
  return normalizedControlId
}

const clearPendingGeneralControl = () => {
  if (typeof sessionStorage === 'undefined') return
  sessionStorage.removeItem(SETTINGS_GENERAL_PENDING_CONTROL_STORAGE_KEY)
}

const openSelectPicker = async (controlId) => {
  const normalizedControlId = sanitizeGeneralControlId(controlId)
  if (!normalizedControlId) return

  await nextTick()

  if (!displayPreferencesRef.value) {
    persistPendingGeneralControl(normalizedControlId)
    return
  }

  clearPendingGeneralControl()
  window.setTimeout(() => {
    displayPreferencesRef.value?.open(normalizedControlId)
  }, 0)
}

const handleOpenGeneralControl = (event) => {
  const controlId = sanitizeGeneralControlId(event?.detail?.controlId)
  if (!controlId) return
  persistPendingGeneralControl(controlId)
  openSelectPicker(controlId)
}

const handleSystemLogRecordToggle = async (event) => {
  const checked = Boolean(event?.target?.checked)
  try {
    await updateSystemLogBackendSettings({
      recordEnabled: checked,
      transportEnabled: checked ? systemLogTransportEnabled.value : false,
    })
  } catch (error) {
    console.error('[GeneralSettings]', tGlobal('ui.frontend_log.backend_log_recording_update_failed'), error)
  }
}

const handleSystemLogTransportToggle = async (event) => {
  const checked = Boolean(event?.target?.checked)
  try {
    await updateSystemLogBackendSettings({
      recordEnabled: checked ? true : systemLogRecordEnabled.value,
      transportEnabled: checked,
    })
  } catch (error) {
    console.error('[GeneralSettings]', tGlobal('ui.frontend_log.log_transport_update_failed'), error)
  }
}

const handleSystemLogWindowToggle = (event) => {
  setSystemLogWindowEnabled(Boolean(event?.target?.checked))
}

const handleTelegramMonitorEnabledChange = async (event) => {
  const checked = Boolean(event?.target?.checked)
  try {
    await setTelegramMonitorEnabled(checked)
    if (checked) {
      await ensureTelegramMonitorLogSettingsLoaded()
    }
  } catch (error) {
    const message = getMonitorCredentialErrorMessage(error)
    if (message) window.alert(message)
    console.error('[GeneralSettings]', tGlobal('ui.frontend_log.monitor_service_update_failed', { platform: 'Telegram' }), error)
  }
}

const handleTelegramMonitorLogRecordToggle = async (event) => {
  const checked = Boolean(event?.target?.checked)
  try {
    await updateTelegramMonitorLogBackendSettings({
      recordEnabled: checked,
      transportEnabled: checked ? telegramMonitorLogTransportEnabled.value : false,
    })
  } catch (error) {
    console.error('[GeneralSettings]', tGlobal('ui.frontend_log.monitor_log_recording_update_failed', { platform: 'Telegram' }), error)
  }
}

const handleTelegramMonitorLogTransportToggle = async (event) => {
  const checked = Boolean(event?.target?.checked)
  try {
    await updateTelegramMonitorLogBackendSettings({
      recordEnabled: checked ? true : telegramMonitorLogRecordEnabled.value,
      transportEnabled: checked,
    })
  } catch (error) {
    console.error('[GeneralSettings]', tGlobal('ui.frontend_log.monitor_log_transport_update_failed', { platform: 'Telegram' }), error)
  }
}

const handleTelegramMonitorLogWindowToggle = (event) => {
  setTelegramMonitorLogWindowEnabled(Boolean(event?.target?.checked))
}

const handleDiscordMonitorEnabledChange = async (event) => {
  const checked = Boolean(event?.target?.checked)
  try {
    await setDiscordMonitorEnabled(checked)
    if (checked) {
      await ensureDiscordMonitorLogSettingsLoaded()
    }
  } catch (error) {
    console.error('[GeneralSettings] Discord monitor service update failed', error)
  }
}

const handleDiscordMonitorLogRecordToggle = async (event) => {
  const checked = Boolean(event?.target?.checked)
  try {
    await updateDiscordMonitorLogBackendSettings({
      recordEnabled: checked,
      transportEnabled: checked ? discordMonitorLogTransportEnabled.value : false,
    })
  } catch (error) {
    console.error('[GeneralSettings] Discord monitor log recording update failed', error)
  }
}

const handleDiscordMonitorLogTransportToggle = async (event) => {
  const checked = Boolean(event?.target?.checked)
  try {
    await updateDiscordMonitorLogBackendSettings({
      recordEnabled: checked ? true : discordMonitorLogRecordEnabled.value,
      transportEnabled: checked,
    })
  } catch (error) {
    console.error('[GeneralSettings] Discord monitor log transport update failed', error)
  }
}

const handleDiscordMonitorLogWindowToggle = (event) => {
  setDiscordMonitorLogWindowEnabled(Boolean(event?.target?.checked))
}

const handleTwitterMonitorEnabledChange = async (event) => {
  const checked = Boolean(event?.target?.checked)
  try {
    await setTwitterMonitorEnabled(checked)
    if (checked) {
      await ensureTwitterMonitorLogSettingsLoaded()
    }
  } catch (error) {
    console.error('[GeneralSettings]', tGlobal('ui.frontend_log.monitor_service_update_failed', { platform: 'Twitter' }), error)
  }
}

const handleTwitterMonitorLogRecordToggle = async (event) => {
  const checked = Boolean(event?.target?.checked)
  try {
    await updateTwitterMonitorLogBackendSettings({
      recordEnabled: checked,
      transportEnabled: checked ? twitterMonitorLogTransportEnabled.value : false,
    })
  } catch (error) {
    console.error('[GeneralSettings]', tGlobal('ui.frontend_log.monitor_log_recording_update_failed', { platform: 'Twitter' }), error)
  }
}

const handleTwitterMonitorLogTransportToggle = async (event) => {
  const checked = Boolean(event?.target?.checked)
  try {
    await updateTwitterMonitorLogBackendSettings({
      recordEnabled: checked ? true : twitterMonitorLogRecordEnabled.value,
      transportEnabled: checked,
    })
  } catch (error) {
    console.error('[GeneralSettings]', tGlobal('ui.frontend_log.monitor_log_transport_update_failed', { platform: 'Twitter' }), error)
  }
}

const handleTwitterMonitorLogWindowToggle = (event) => {
  setTwitterMonitorLogWindowEnabled(Boolean(event?.target?.checked))
}

const handlePredictionMarketEnabledChange = (value) => {
  setPredictionMarketEnabled(value)
}

onMounted(() => {
  const systemSettings = !isWebsiteDemo && ensureSystemLogSettingsLoaded().catch((error) => {
    console.error('[GeneralSettings]', tGlobal('ui.frontend_log.system_log_settings_load_failed'), error)
  })
  const telegramSettings = ensureTelegramMonitorRuntimeLoaded()
    .then(() => {
      if (telegramMonitorEnabled.value) {
        return ensureTelegramMonitorLogSettingsLoaded()
      }
      return null
    })
    .catch((error) => {
      console.error('[GeneralSettings]', tGlobal('ui.frontend_log.monitor_settings_load_failed', { platform: 'Telegram' }), error)
    })
  const discordSettings = ensureDiscordMonitorRuntimeLoaded()
    .then(() => {
      if (discordMonitorEnabled.value) {
        return ensureDiscordMonitorLogSettingsLoaded()
      }
      return null
    })
    .catch((error) => {
      console.error('[GeneralSettings] Discord monitor settings load failed', error)
    })
  const twitterSettings = ensureTwitterMonitorRuntimeLoaded()
    .then(() => {
      if (twitterMonitorEnabled.value) {
        return ensureTwitterMonitorLogSettingsLoaded()
      }
      return null
    })
    .catch((error) => {
      console.error('[GeneralSettings]', tGlobal('ui.frontend_log.monitor_settings_load_failed', { platform: 'Twitter' }), error)
    })
  window.addEventListener(SETTINGS_GENERAL_CONTROL_OPEN_EVENT, handleOpenGeneralControl)
  const pendingControlId = consumePendingGeneralControl()
  if (pendingControlId) {
    persistPendingGeneralControl(pendingControlId)
    openSelectPicker(pendingControlId)
  }
  return Promise.all([systemSettings, telegramSettings, discordSettings, twitterSettings])
})

onBeforeUnmount(() => {
  window.removeEventListener(SETTINGS_GENERAL_CONTROL_OPEN_EVENT, handleOpenGeneralControl)
})
</script>

<template>
  <div class="settings-panel-preferences">
    <SettingsSaveTemplatesPanel />

    <section class="trade-panel settings-panel-preferences__panel">
      <GeneralDisplayPreferencesSection ref="displayPreferencesRef" />
    </section>

    <section class="trade-panel settings-panel-preferences__panel">
      <GeneralColorStyleSettingsSection />
      <GeneralSidebarDisplaySettingsSection />

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <div class="premium-setting-title-row">
            <h3 class="premium-setting-title">
              {{ $t('ui.app.text.settings_general_startup_page_title') }}
            </h3>
            <InfoIcon width="320px" align="right">
              <div class="tt-desc premium-setting-tooltip-text">
                {{ $t('ui.app.text.settings_general_startup_page_description') }}
              </div>
            </InfoIcon>
          </div>
        </div>

        <div class="settings-panel-preferences__chip-row general-settings__chip-list">
          <template v-for="item in sidebarStartupItems" :key="item.id">
            <input
              :id="`settings-general-startup-page-${item.id}`"
              class="account-radio-input"
              type="radio"
              name="settings-general-startup-page"
              :checked="sidebarStartupTarget === item.id"
              :value="item.id"
              @change="handleSidebarStartupTargetChange(item.id)"
            />
            <label
              :for="`settings-general-startup-page-${item.id}`"
              class="account-radio-label settings-panel-preferences__chip-label general-settings__chip"
            >
              {{ $t(item.labelKey) }}
            </label>
          </template>
        </div>
      </section>
    </section>

    <HotkeySettingsPanel v-if="!isPhone" />
    <FrontendPollingSettingsPanel />

    <section class="trade-panel settings-panel-preferences__panel">
      <NoticePopupSettingsPanel />

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <h3 class="premium-setting-title">
            {{ $t('ui.app.text.settings_general_system_log_title') }}
          </h3>
          <p
            v-if="$t('ui.app.text.settings_general_system_log_description')"
            class="premium-setting-desc"
          >
            {{ $t('ui.app.text.settings_general_system_log_description') }}
          </p>
        </div>

        <div class="general-settings__toggle-group">
          <div class="general-settings__log-control-row">
            <span class="general-settings__log-control-label">
              {{ $t('ui.app.text.settings_general_trade_system_log_label') }}
            </span>
            <div class="settings-panel-preferences__chip-row general-settings__chip-list">
              <input
                id="settings-general-system-log-record"
                class="account-radio-input"
                type="checkbox"
                :checked="systemLogRecordEnabled"
                :disabled="systemLogSettingsLoading"
                @change="handleSystemLogRecordToggle"
              />
              <label
                for="settings-general-system-log-record"
                class="account-radio-label settings-panel-preferences__chip-label general-settings__chip"
                :title="$t('ui.app.text.settings_general_system_log_record_tooltip')"
              >
                {{ $t('ui.app.text.settings_general_system_log_record_option') }}
              </label>

              <input
                id="settings-general-system-log-transport"
                class="account-radio-input"
                type="checkbox"
                :checked="systemLogTransportEnabled"
                :disabled="systemLogSettingsLoading"
                @change="handleSystemLogTransportToggle"
              />
              <label
                for="settings-general-system-log-transport"
                class="account-radio-label settings-panel-preferences__chip-label general-settings__chip"
                :title="$t('ui.app.text.settings_general_system_log_transport_tooltip')"
              >
                {{ $t('ui.app.text.settings_general_system_log_transport_option') }}
              </label>

              <input
                id="settings-general-system-log-window"
                class="account-radio-input"
                type="checkbox"
                :checked="systemLogWindowEnabled"
                @change="handleSystemLogWindowToggle"
              />
              <label
                for="settings-general-system-log-window"
                class="account-radio-label settings-panel-preferences__chip-label general-settings__chip"
                :title="$t('ui.app.text.settings_general_system_log_window_tooltip')"
              >
                {{ $t('ui.app.text.settings_general_system_log_window_option') }}
              </label>
            </div>
          </div>

          <div v-if="twitterMonitorEnabled" class="general-settings__log-control-row">
            <span class="general-settings__log-control-label">
              {{ $t('ui.app.text.settings_general_twitter_monitor_log_label') }}
            </span>
            <div class="settings-panel-preferences__chip-row general-settings__chip-list">
              <input
                id="settings-general-twitter-log-record"
                class="account-radio-input"
                type="checkbox"
                :checked="twitterMonitorLogRecordEnabled"
                :disabled="twitterMonitorLogSettingsLoading"
                @change="handleTwitterMonitorLogRecordToggle"
              />
              <label
                for="settings-general-twitter-log-record"
                class="account-radio-label settings-panel-preferences__chip-label general-settings__chip"
                :title="$t('ui.app.text.settings_general_twitter_log_record_tooltip')"
              >
                {{ $t('ui.app.text.settings_general_system_log_record_option') }}
              </label>

              <input
                id="settings-general-twitter-log-transport"
                class="account-radio-input"
                type="checkbox"
                :checked="twitterMonitorLogTransportEnabled"
                :disabled="twitterMonitorLogSettingsLoading"
                @change="handleTwitterMonitorLogTransportToggle"
              />
              <label
                for="settings-general-twitter-log-transport"
                class="account-radio-label settings-panel-preferences__chip-label general-settings__chip"
                :title="$t('ui.app.text.settings_general_twitter_log_transport_tooltip')"
              >
                {{ $t('ui.app.text.settings_general_system_log_transport_option') }}
              </label>

              <input
                id="settings-general-twitter-log-window"
                class="account-radio-input"
                type="checkbox"
                :checked="twitterMonitorLogWindowEnabled"
                @change="handleTwitterMonitorLogWindowToggle"
              />
              <label
                for="settings-general-twitter-log-window"
                class="account-radio-label settings-panel-preferences__chip-label general-settings__chip"
                :title="$t('ui.app.text.settings_general_twitter_log_window_tooltip')"
              >
                {{ $t('ui.app.text.settings_general_system_log_window_option') }}
              </label>
            </div>
          </div>

          <div v-if="discordMonitorEnabled" class="general-settings__log-control-row">
            <span class="general-settings__log-control-label">
              {{ $t('ui.app.text.settings_general_discord_monitor_log_label') }}
            </span>
            <div class="settings-panel-preferences__chip-row general-settings__chip-list">
              <input
                id="settings-general-discord-log-record"
                class="account-radio-input"
                type="checkbox"
                :checked="discordMonitorLogRecordEnabled"
                :disabled="discordMonitorLogSettingsLoading"
                @change="handleDiscordMonitorLogRecordToggle"
              />
              <label
                for="settings-general-discord-log-record"
                class="account-radio-label settings-panel-preferences__chip-label general-settings__chip"
                :title="$t('ui.app.text.settings_general_discord_log_record_tooltip')"
              >
                {{ $t('ui.app.text.settings_general_system_log_record_option') }}
              </label>

              <input
                id="settings-general-discord-log-transport"
                class="account-radio-input"
                type="checkbox"
                :checked="discordMonitorLogTransportEnabled"
                :disabled="discordMonitorLogSettingsLoading"
                @change="handleDiscordMonitorLogTransportToggle"
              />
              <label
                for="settings-general-discord-log-transport"
                class="account-radio-label settings-panel-preferences__chip-label general-settings__chip"
                :title="$t('ui.app.text.settings_general_discord_log_transport_tooltip')"
              >
                {{ $t('ui.app.text.settings_general_system_log_transport_option') }}
              </label>

              <input
                id="settings-general-discord-log-window"
                class="account-radio-input"
                type="checkbox"
                :checked="discordMonitorLogWindowEnabled"
                @change="handleDiscordMonitorLogWindowToggle"
              />
              <label
                for="settings-general-discord-log-window"
                class="account-radio-label settings-panel-preferences__chip-label general-settings__chip"
                :title="$t('ui.app.text.settings_general_discord_log_window_tooltip')"
              >
                {{ $t('ui.app.text.settings_general_system_log_window_option') }}
              </label>
            </div>
          </div>

          <div v-if="telegramMonitorEnabled" class="general-settings__log-control-row">
            <span class="general-settings__log-control-label">
              {{ $t('ui.app.text.settings_general_telegram_monitor_log_label') }}
            </span>
            <div class="settings-panel-preferences__chip-row general-settings__chip-list">
              <input
                id="settings-general-telegram-log-record"
                class="account-radio-input"
                type="checkbox"
                :checked="telegramMonitorLogRecordEnabled"
                :disabled="telegramMonitorLogSettingsLoading"
                @change="handleTelegramMonitorLogRecordToggle"
              />
              <label
                for="settings-general-telegram-log-record"
                class="account-radio-label settings-panel-preferences__chip-label general-settings__chip"
                :title="$t('ui.app.text.settings_general_telegram_log_record_tooltip')"
              >
                {{ $t('ui.app.text.settings_general_system_log_record_option') }}
              </label>

              <input
                id="settings-general-telegram-log-transport"
                class="account-radio-input"
                type="checkbox"
                :checked="telegramMonitorLogTransportEnabled"
                :disabled="telegramMonitorLogSettingsLoading"
                @change="handleTelegramMonitorLogTransportToggle"
              />
              <label
                for="settings-general-telegram-log-transport"
                class="account-radio-label settings-panel-preferences__chip-label general-settings__chip"
                :title="$t('ui.app.text.settings_general_telegram_log_transport_tooltip')"
              >
                {{ $t('ui.app.text.settings_general_system_log_transport_option') }}
              </label>

              <input
                id="settings-general-telegram-log-window"
                class="account-radio-input"
                type="checkbox"
                :checked="telegramMonitorLogWindowEnabled"
                @change="handleTelegramMonitorLogWindowToggle"
              />
              <label
                for="settings-general-telegram-log-window"
                class="account-radio-label settings-panel-preferences__chip-label general-settings__chip"
                :title="$t('ui.app.text.settings_general_telegram_log_window_tooltip')"
              >
                {{ $t('ui.app.text.settings_general_system_log_window_option') }}
              </label>
            </div>
          </div>
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <div class="premium-setting-title-row">
            <h3 class="premium-setting-title">
              {{ $t('ui.app.text.settings_general_sidebar_visibility_title') }}
            </h3>
            <InfoIcon width="320px" align="right">
              <div class="tt-desc premium-setting-tooltip-text">
                {{ $t('ui.app.text.settings_general_sidebar_visibility_description') }}
              </div>
            </InfoIcon>
          </div>
        </div>

        <div class="settings-panel-preferences__chip-row general-settings__chip-list">
          <template v-for="item in sidebarVisibilityItems" :key="item.id">
            <input
              :id="`settings-general-sidebar-${item.id}`"
              class="account-radio-input"
              type="checkbox"
              :checked="item.visible"
              :disabled="item.visibilityLocked"
              @change="handleSidebarVisibilityToggle(item.id, $event)"
            />
            <label
              :for="`settings-general-sidebar-${item.id}`"
              class="account-radio-label settings-panel-preferences__chip-label general-settings__chip"
              :class="{ 'is-locked': item.visibilityLocked, 'is-locked-active': item.visibilityLocked }"
            >
              {{ $t(item.labelKey) }}
            </label>
          </template>
        </div>
      </section>
    </section>

    <section class="trade-panel settings-panel-preferences__panel">
      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <div class="premium-setting-title-row">
            <h3 class="premium-setting-title">
              {{ $t('ui.app.text.settings_preferences_prediction_market_title') }}
            </h3>
            <InfoIcon width="320px" align="right">
              <div class="tt-desc premium-setting-tooltip-text">
                {{ $t('ui.app.text.settings_preferences_prediction_market_info') }}
              </div>
            </InfoIcon>
          </div>
        </div>

        <div class="settings-panel-preferences__chip-row general-settings__chip-list">
          <template
            v-for="option in predictionMarketToggleOptions"
            :key="`general-prediction-market-${option.id}`"
          >
            <input
              :id="`general-prediction-market-${option.id}`"
              class="account-radio-input"
              type="radio"
              name="general-prediction-market"
              :checked="predictionMarketEnabled === option.value"
              @change="handlePredictionMarketEnabledChange(option.value)"
            />
            <label
              :for="`general-prediction-market-${option.id}`"
              class="account-radio-label settings-panel-preferences__chip-label general-settings__chip"
            >
              {{ $t(option.labelKey) }}
            </label>
          </template>
        </div>
      </section>

      <section class="settings-panel-preferences__setting">
        <div class="premium-setting-header">
          <h3 class="premium-setting-title">
            {{ $t('ui.app.text.settings_general_social_monitor_service_title') }}
          </h3>
        </div>

        <div class="settings-panel-preferences__chip-row general-settings__chip-list">
          <input
            v-if="TWITTER_PAGES_AVAILABLE"
            id="settings-general-twitter-monitor-service"
            class="account-radio-input"
            type="checkbox"
            :checked="twitterMonitorEnabled"
            :disabled="twitterMonitorRuntimeLoading"
            @change="handleTwitterMonitorEnabledChange"
          />
          <label
            v-if="TWITTER_PAGES_AVAILABLE"
            for="settings-general-twitter-monitor-service"
            class="account-radio-label settings-panel-preferences__chip-label general-settings__chip"
          >
            {{ $t('ui.app.text.settings_general_social_monitor_service_twitter_label') }}
          </label>

          <input
            v-if="DISCORD_PAGES_AVAILABLE"
            id="settings-general-discord-monitor-service"
            class="account-radio-input"
            type="checkbox"
            :checked="discordMonitorEnabled"
            :disabled="discordMonitorRuntimeLoading"
            @change="handleDiscordMonitorEnabledChange"
          />
          <label
            v-if="DISCORD_PAGES_AVAILABLE"
            for="settings-general-discord-monitor-service"
            class="account-radio-label settings-panel-preferences__chip-label general-settings__chip"
          >
            {{ $t('ui.app.text.discord_account_platform') }}
          </label>

          <input
            id="settings-general-telegram-monitor-service"
            class="account-radio-input"
            type="checkbox"
            :checked="telegramMonitorEnabled"
            :disabled="telegramMonitorRuntimeLoading"
            @change="handleTelegramMonitorEnabledChange"
          />
          <label
            for="settings-general-telegram-monitor-service"
            class="account-radio-label settings-panel-preferences__chip-label general-settings__chip"
          >
            {{ SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TELEGRAM }}
          </label>
        </div>
      </section>
    </section>
    <GeneralDebugSettingsSection />
  </div>
</template>

<style scoped>
.general-settings__toggle-group {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.general-settings__log-control-row {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  min-width: 0;
  flex-wrap: nowrap;
}

.general-settings__log-control-label {
  flex: 0 0 118px;
  display: inline-flex;
  align-items: center;
  min-height: 24px;
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.2;
}

.general-settings__chip-list {
  flex: 1 1 0;
  min-width: 0;
  gap: 8px;
}

.general-settings__chip {
  padding-inline: 12px;
}

.general-settings__chip.is-locked {
  cursor: not-allowed;
  opacity: 0.82;
}

.general-settings__chip.is-locked-active {
  color: var(--text-secondary);
  border-color: var(--border-color);
  background-color: color-mix(in srgb, var(--bg-input) 78%, var(--text-secondary) 22%);
  font-weight: 600;
  opacity: 0.72;
}
</style>
