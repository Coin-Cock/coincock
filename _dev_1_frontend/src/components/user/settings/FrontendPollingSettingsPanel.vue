<script setup>
import { computed, ref, watch } from 'vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import SocialMonitorRecordPageSizes from './SocialMonitorRecordPageSizes.vue'
import {
  DISCORD_PAGES_AVAILABLE,
  TWITTER_PAGES_AVAILABLE,
} from '@/constants/socialMediaFeatureAvailability'
import { tGlobal } from '@/i18n'
import {
  FRONTEND_POLLING_KEYS,
  useFrontendPollingSettings,
} from '@/composables/app/useFrontendPollingSettings'
import { useDiscordMonitorRuntimeSettings } from '@/composables/app/useDiscordMonitorRuntimeSettings'
import { useTelegramMonitorRuntimeSettings } from '@/composables/app/useTelegramMonitorRuntimeSettings'
import { useTwitterMonitorRuntimeSettings } from '@/composables/app/useTwitterMonitorRuntimeSettings'
import { useSubscriptionDataRuntimeStore } from '@/composables/market/useSubscriptionDataRuntimeStore'
import {
  BAYES_TOTAL_SAMPLES_PAGE_SIZE_DEFAULT,
  HISTORY_PROCESSES_PAGE_SIZE_DEFAULT,
  NOTIFICATION_CENTER_PAGE_SIZE_DEFAULT,
  PROFIT_LOSS_RECORDS_PAGE_SIZE_DEFAULT,
  useAccountRecordPaginationPreferences,
} from '@/composables/user/useAccountRecordPaginationPreferences'

const { frontendPollingItems, setFrontendPollingOverride } = useFrontendPollingSettings()
const {
  telegramMonitorEnabled,
  ensureTelegramMonitorRuntimeLoaded,
} = useTelegramMonitorRuntimeSettings()
const {
  discordMonitorEnabled,
  ensureDiscordMonitorRuntimeLoaded,
} = useDiscordMonitorRuntimeSettings()
const {
  twitterMonitorEnabled,
  ensureTwitterMonitorRuntimeLoaded,
} = useTwitterMonitorRuntimeSettings()
const {
  settingsSnapshot,
  settingsLoading,
  settingsErrorText,
  ensureSettingsLoaded,
  updateSettings,
} = useSubscriptionDataRuntimeStore()
const {
  profitLossRecordsPageSizeInput,
  historyProcessesPageSizeInput,
  bayesTotalSamplesPageSizeInput,
  notificationCenterPageSizeInput,
  setProfitLossRecordsPageSizeInput,
  setHistoryProcessesPageSizeInput,
  setBayesTotalSamplesPageSizeInput,
  setNotificationCenterPageSizeInput,
  commitProfitLossRecordsPageSizeInput,
  commitHistoryProcessesPageSizeInput,
  commitBayesTotalSamplesPageSizeInput,
  commitNotificationCenterPageSizeInput,
} = useAccountRecordPaginationPreferences()

const pollingDraftMap = ref({})
const REST_API_FAST_DEFAULT_SECONDS = 1.0
const REST_API_SLOW_DEFAULT_SECONDS = 60.0
const PROFIT_LOSS_RECORDS_PAGE_SIZE_PLACEHOLDER = String(PROFIT_LOSS_RECORDS_PAGE_SIZE_DEFAULT)
const HISTORY_PROCESSES_PAGE_SIZE_PLACEHOLDER = String(HISTORY_PROCESSES_PAGE_SIZE_DEFAULT)
const BAYES_TOTAL_SAMPLES_PAGE_SIZE_PLACEHOLDER = String(BAYES_TOTAL_SAMPLES_PAGE_SIZE_DEFAULT)
const NOTIFICATION_CENTER_PAGE_SIZE_PLACEHOLDER = String(NOTIFICATION_CENTER_PAGE_SIZE_DEFAULT)
const restApiFrequencyErrorText = ref('')
const restApiFastDraft = ref('')
const restApiFastFocused = ref(false)
const restApiSlowDraft = ref('')
const restApiSlowFocused = ref(false)
const restApiFrequencySaving = ref(false)
const SOCIAL_MONITOR_POLLING_KEY_ORDER = Object.freeze([
  FRONTEND_POLLING_KEYS.TWITTER_HEALTH_CHECK,
  FRONTEND_POLLING_KEYS.TWITTER_MONITOR_DATA,
  FRONTEND_POLLING_KEYS.DISCORD_HEALTH_CHECK,
  FRONTEND_POLLING_KEYS.DISCORD_MONITOR_DATA,
  FRONTEND_POLLING_KEYS.TELEGRAM_HEALTH_CHECK,
  FRONTEND_POLLING_KEYS.TELEGRAM_MONITOR_DATA,
])
const SOCIAL_MONITOR_POLLING_KEY_SET = new Set(SOCIAL_MONITOR_POLLING_KEY_ORDER)

const isFrontendPollingItemVisible = (item) =>
  (!item.requiresTelegramMonitorEnabled || telegramMonitorEnabled.value) &&
  (!item.requiresTwitterMonitorEnabled || twitterMonitorEnabled.value) &&
  (!item.requiresDiscordMonitorEnabled || discordMonitorEnabled.value)

const regularFrontendPollingItems = computed(() =>
  frontendPollingItems.value.filter(
    (item) => isFrontendPollingItemVisible(item) && !SOCIAL_MONITOR_POLLING_KEY_SET.has(item.key),
  ),
)

const socialMonitorFrontendPollingItems = computed(() => {
  const itemMap = new Map(
    frontendPollingItems.value
      .filter(isFrontendPollingItemVisible)
      .map((item) => [item.key, item]),
  )
  return SOCIAL_MONITOR_POLLING_KEY_ORDER.map((key) => itemMap.get(key)).filter(Boolean)
})

const frontendPollingItemGroups = computed(() =>
  [
    {
      id: 'regular',
      className: 'polling-settings__list',
      items: regularFrontendPollingItems.value,
    },
    {
      id: 'social-monitor',
      className: 'polling-settings__list polling-settings__list--social-monitor',
      items: socialMonitorFrontendPollingItems.value,
    },
  ].filter((group) => group.items.length),
)

const currentRestApiFastSeconds = computed(() => {
  const parsed = Number.parseFloat(settingsSnapshot.value?.rest_fast_interval_seconds)
  return Number.isFinite(parsed) && parsed >= 0.1 ? parsed : REST_API_FAST_DEFAULT_SECONDS
})

const currentRestApiSlowSeconds = computed(() => {
  const parsed = Number.parseFloat(settingsSnapshot.value?.rest_slow_interval_seconds)
  return Number.isFinite(parsed) && parsed >= 0.1 ? parsed : REST_API_SLOW_DEFAULT_SECONDS
})

const normalizeRestApiFrequencyText = (rawValue) => {
  const text = String(rawValue ?? '').replace(/[^\d.]/g, '')
  if (!text) return ''
  const parts = text.split('.')
  const integerPart = parts[0] || ''
  const decimalPart = parts[1] || ''
  const normalizedInteger = integerPart.replace(/^0+(?=\d)/, '')
  if (parts.length === 1) return normalizedInteger || '0'
  return `${normalizedInteger || '0'}.${decimalPart.slice(0, 1)}`
}

const formatRestApiFrequencyDraftValue = (rawValue, defaultValue) => {
  const parsed = Number.parseFloat(rawValue)
  const normalized = Number.isFinite(parsed) && parsed >= 0.1 ? parsed : defaultValue
  if (normalized === defaultValue) return ''
  return Number.isInteger(normalized) ? String(normalized) : normalized.toFixed(1)
}

const parsedRestApiFastSeconds = computed(() => {
  const parsed = Number.parseFloat(restApiFastDraft.value)
  if (!Number.isFinite(parsed) || parsed < 0.1) return null
  return Math.round(parsed * 10) / 10
})

const parsedRestApiSlowSeconds = computed(() => {
  const parsed = Number.parseFloat(restApiSlowDraft.value)
  if (!Number.isFinite(parsed) || parsed < 0.1) return null
  return Math.round(parsed * 10) / 10
})

const nextRestApiFastSeconds = computed(
  () => parsedRestApiFastSeconds.value ?? currentRestApiFastSeconds.value,
)

const nextRestApiSlowSeconds = computed(
  () => parsedRestApiSlowSeconds.value ?? currentRestApiSlowSeconds.value,
)

const isRestApiFastDirty = computed(() => {
  if (!restApiFastDraft.value) return false
  return nextRestApiFastSeconds.value !== currentRestApiFastSeconds.value
})

const isRestApiSlowDirty = computed(() => {
  if (!restApiSlowDraft.value) return false
  return nextRestApiSlowSeconds.value !== currentRestApiSlowSeconds.value
})

const isRestApiFrequencyOrderValid = computed(
  () => nextRestApiSlowSeconds.value >= nextRestApiFastSeconds.value,
)

const canSaveRestApiFrequency = computed(() =>
  Boolean(
    !settingsLoading.value &&
      !restApiFrequencySaving.value &&
      isRestApiFrequencyOrderValid.value &&
      (isRestApiFastDirty.value || isRestApiSlowDirty.value),
  ),
)

const syncPollingDraftMap = (items) => {
  const nextDraftMap = {}
  ;(Array.isArray(items) ? items : []).forEach((item) => {
    nextDraftMap[item.key] = String(item?.value || '')
  })
  pollingDraftMap.value = nextDraftMap
}

watch(frontendPollingItems, syncPollingDraftMap, { immediate: true })

const syncRestApiFastDraft = () => {
  if (restApiFrequencySaving.value) return
  if (restApiFastFocused.value) return
  if (isRestApiFastDirty.value) return
  restApiFastDraft.value = formatRestApiFrequencyDraftValue(
    currentRestApiFastSeconds.value,
    REST_API_FAST_DEFAULT_SECONDS,
  )
}

const syncRestApiSlowDraft = () => {
  if (restApiFrequencySaving.value) return
  if (restApiSlowFocused.value) return
  if (isRestApiSlowDirty.value) return
  restApiSlowDraft.value = formatRestApiFrequencyDraftValue(
    currentRestApiSlowSeconds.value,
    REST_API_SLOW_DEFAULT_SECONDS,
  )
}

const handlePollingInput = (key, event) => {
  pollingDraftMap.value = {
    ...pollingDraftMap.value,
    [key]: String(event?.target?.value || '').replace(/[^\d]/g, ''),
  }
}

const handlePollingBlur = (key) => {
  const rawValue = pollingDraftMap.value?.[key] || ''
  setFrontendPollingOverride(key, rawValue)
  const matchedItem = frontendPollingItems.value.find((item) => item.key === key)
  pollingDraftMap.value = {
    ...pollingDraftMap.value,
    [key]: String(matchedItem?.value || ''),
  }
}

const handleProfitLossRecordsPageSizeInput = (event) => {
  setProfitLossRecordsPageSizeInput(event?.target?.value || '')
}

const handleHistoryProcessesPageSizeInput = (event) => {
  setHistoryProcessesPageSizeInput(event?.target?.value || '')
}

const handleBayesTotalSamplesPageSizeInput = (event) => {
  setBayesTotalSamplesPageSizeInput(event?.target?.value || '')
}

const handleNotificationCenterPageSizeInput = (event) => {
  setNotificationCenterPageSizeInput(event?.target?.value || '')
}

const handleRestApiFastInput = (event) => {
  restApiFastDraft.value = normalizeRestApiFrequencyText(event?.target?.value)
}

const handleRestApiSlowInput = (event) => {
  restApiSlowDraft.value = normalizeRestApiFrequencyText(event?.target?.value)
}

const saveRestApiFrequency = async () => {
  if (!isRestApiFrequencyOrderValid.value) {
    window.alert(tGlobal('ui.app.text.settings_general_rest_api_slow_frequency_too_high'))
    return
  }
  if (!canSaveRestApiFrequency.value) return
  restApiFrequencySaving.value = true
  restApiFrequencyErrorText.value = ''
  const submittedFastDraft = restApiFastDraft.value
  const submittedSlowDraft = restApiSlowDraft.value
  try {
    const nextSnapshot = await updateSettings({
      restFastIntervalSeconds: nextRestApiFastSeconds.value,
      restSlowIntervalSeconds: nextRestApiSlowSeconds.value,
    })
    const nextFastSeconds = Number.parseFloat(nextSnapshot?.rest_fast_interval_seconds)
    const nextSlowSeconds = Number.parseFloat(nextSnapshot?.rest_slow_interval_seconds)
    if (restApiFastDraft.value === submittedFastDraft) {
      restApiFastDraft.value = formatRestApiFrequencyDraftValue(
        Number.isFinite(nextFastSeconds) && nextFastSeconds >= 0.1
          ? nextFastSeconds
          : nextRestApiFastSeconds.value,
        REST_API_FAST_DEFAULT_SECONDS,
      )
    }
    if (restApiSlowDraft.value === submittedSlowDraft) {
      restApiSlowDraft.value = formatRestApiFrequencyDraftValue(
        Number.isFinite(nextSlowSeconds) && nextSlowSeconds >= 0.1
          ? nextSlowSeconds
          : nextRestApiSlowSeconds.value,
        REST_API_SLOW_DEFAULT_SECONDS,
      )
    }
  } catch (error) {
    if (
      restApiFastDraft.value === submittedFastDraft &&
      restApiSlowDraft.value === submittedSlowDraft
    ) {
      const detail = error?.response?.data?.detail || error?.message || settingsErrorText.value || '-'
      restApiFrequencyErrorText.value = tGlobal(
        'ui.app.text.settings_general_rest_api_frequency_save_failed_param0',
        { p0: detail },
      )
    }
  } finally {
    restApiFrequencySaving.value = false
  }
}

watch(
  currentRestApiFastSeconds,
  () => {
    syncRestApiFastDraft()
  },
  { immediate: true },
)

watch(
  currentRestApiSlowSeconds,
  () => {
    syncRestApiSlowDraft()
  },
  { immediate: true },
)

ensureSettingsLoaded().catch(() => {
  // 交给已有错误通道处理
})

ensureTelegramMonitorRuntimeLoaded().catch(() => {
  // Telegram 监控服务状态读取失败时，仅隐藏依赖服务开启的轮询项
})

ensureTwitterMonitorRuntimeLoaded().catch(() => {
  // Twitter 监控服务状态读取失败时，仅隐藏依赖服务开启的轮询项
})

ensureDiscordMonitorRuntimeLoaded().catch(() => {
  // Discord 监控服务状态读取失败时，仅隐藏依赖服务开启的轮询项
})
</script>

<template>
  <section class="trade-panel settings-panel-preferences__panel">
    <section class="settings-panel-preferences__setting">
      <div class="premium-setting-header">
        <h3 class="premium-setting-title">
          {{ $t('ui.app.text.settings_general_rest_api_frequency_title') }}
        </h3>
      </div>

      <div class="polling-settings__compound-row polling-settings__rest-api-row">
        <div class="polling-settings__inline-group">
          <span class="polling-settings__form-label">
            {{ $t('ui.app.text.settings_general_rest_api_frequency_fast_label') }}
          </span>
          <div
            class="input-wrapper suffix-input settings-inline-input-shell polling-settings__compact-input"
          >
            <input
              :value="restApiFastDraft"
              type="text"
              class="no-border"
              inputmode="decimal"
              spellcheck="false"
              :placeholder="String(REST_API_FAST_DEFAULT_SECONDS)"
              :disabled="settingsLoading"
              @input="handleRestApiFastInput"
              @focus="restApiFastFocused = true"
              @blur="restApiFastFocused = false"
              @keydown.enter.prevent="saveRestApiFrequency"
            />
            <span
              class="suffix settings-inline-input-shell__suffix polling-settings__compact-input-suffix"
            >
              {{ $t('ui.app.text.settings_general_rest_api_frequency_suffix') }}
            </span>
          </div>
        </div>

        <div class="polling-settings__inline-group">
          <span class="polling-settings__form-label">
            {{ $t('ui.app.text.settings_general_rest_api_frequency_slow_label') }}
          </span>
          <div
            class="input-wrapper suffix-input settings-inline-input-shell polling-settings__compact-input"
          >
            <input
              :value="restApiSlowDraft"
              type="text"
              class="no-border"
              inputmode="decimal"
              spellcheck="false"
              :placeholder="String(REST_API_SLOW_DEFAULT_SECONDS)"
              :disabled="settingsLoading"
              @input="handleRestApiSlowInput"
              @focus="restApiSlowFocused = true"
              @blur="restApiSlowFocused = false"
              @keydown.enter.prevent="saveRestApiFrequency"
            />
            <span
              class="suffix settings-inline-input-shell__suffix polling-settings__compact-input-suffix"
            >
              {{ $t('ui.app.text.settings_general_rest_api_frequency_suffix') }}
            </span>
          </div>
        </div>

        <button
          type="button"
          class="polling-settings__save-btn"
          :class="{ 'polling-settings__save-btn--disabled': !canSaveRestApiFrequency }"
          :aria-disabled="!canSaveRestApiFrequency"
          :data-settings-dirty="(isRestApiFastDirty || isRestApiSlowDirty) && !restApiFrequencySaving || undefined"
          @click="saveRestApiFrequency"
        >
          {{ $t('ui.app.text.settings_position_data_save_button') }}
        </button>
      </div>

      <div v-if="restApiFrequencyErrorText" class="settings-panel-preferences__status-error">
        {{ restApiFrequencyErrorText }}
      </div>

      <div class="premium-setting-header polling-settings__subsection-header">
        <div class="premium-setting-title-row">
          <h3 class="premium-setting-title">
            {{ $t('ui.app.text.settings_general_polling_title') }}
          </h3>
          <InfoIcon width="320px" align="right">
            <div class="tt-desc premium-setting-tooltip-text">
              {{ $t('ui.app.text.settings_general_polling_description') }}
            </div>
          </InfoIcon>
        </div>
      </div>

      <div
        v-for="group in frontendPollingItemGroups"
        :key="group.id"
        :class="group.className"
      >
        <label
          v-for="item in group.items"
          :key="item.key"
          class="polling-settings__row"
          :for="`settings-general-polling-${item.key}`"
        >
          <span
            class="polling-settings__label"
            :class="{ 'polling-settings__label--with-info': item.inlineInfo }"
            :title="item.tooltipKey && !item.inlineInfo ? $t(item.tooltipKey) : ''"
          >
            {{ $t(item.labelKey) }}
            <InfoIcon
              v-if="item.inlineInfo"
              width="270px"
              tabindex="0"
              :aria-label="$t(item.tooltipKey)"
            >
              <div class="tt-desc premium-setting-tooltip-text">{{ $t(item.tooltipKey) }}</div>
            </InfoIcon>
          </span>
          <span class="input-wrapper suffix-input settings-inline-input-shell polling-settings__input-wrap">
            <input
              :id="`settings-general-polling-${item.key}`"
              class="no-border settings-inline-input-control polling-settings__input"
              type="text"
              inputmode="numeric"
              autocomplete="off"
              spellcheck="false"
              :value="pollingDraftMap[item.key] || ''"
              :placeholder="String(item.defaultValue)"
              @input="handlePollingInput(item.key, $event)"
              @blur="handlePollingBlur(item.key)"
            />
            <span class="suffix settings-inline-input-shell__suffix polling-settings__suffix">
              {{ item.unitKey ? $t(item.unitKey) : 'ms' }}
            </span>
          </span>
        </label>
      </div>

      <div class="polling-settings__record-pagination-stack">
        <div class="premium-setting-header polling-settings__record-pagination-header">
          <h3 class="premium-setting-title">
            {{ $t('ui.app.text.settings_general_record_pagination_title') }}
          </h3>
        </div>

        <div class="polling-settings__compound-row">
          <div class="polling-settings__inline-group">
            <span class="polling-settings__form-label">
              {{ $t('ui.app.text.settings_general_profit_loss_records_page_size_label') }}
            </span>
            <div
              class="input-wrapper suffix-input settings-inline-input-shell polling-settings__compact-input"
            >
              <input
                :value="profitLossRecordsPageSizeInput"
                type="text"
                class="no-border"
                inputmode="numeric"
                spellcheck="false"
                :placeholder="PROFIT_LOSS_RECORDS_PAGE_SIZE_PLACEHOLDER"
                @input="handleProfitLossRecordsPageSizeInput"
                @blur="commitProfitLossRecordsPageSizeInput"
              />
              <span
                class="suffix settings-inline-input-shell__suffix polling-settings__compact-input-suffix"
              >
                {{ $t('ui.app.text.settings_general_record_pagination_suffix') }}
              </span>
            </div>
          </div>

          <div
            class="polling-settings__inline-group polling-settings__inline-group--record-pagination-secondary"
          >
            <span class="polling-settings__form-label">
              {{ $t('ui.app.text.settings_general_history_processes_page_size_label') }}
            </span>
            <div
              class="input-wrapper suffix-input settings-inline-input-shell polling-settings__compact-input"
            >
              <input
                :value="historyProcessesPageSizeInput"
                type="text"
                class="no-border"
                inputmode="numeric"
                spellcheck="false"
                :placeholder="HISTORY_PROCESSES_PAGE_SIZE_PLACEHOLDER"
                @input="handleHistoryProcessesPageSizeInput"
                @blur="commitHistoryProcessesPageSizeInput"
              />
              <span
                class="suffix settings-inline-input-shell__suffix polling-settings__compact-input-suffix"
              >
                {{ $t('ui.app.text.settings_general_record_pagination_suffix') }}
              </span>
            </div>
          </div>

          <div
            class="polling-settings__inline-group polling-settings__inline-group--record-pagination-secondary"
          >
            <span class="polling-settings__form-label">
              {{ $t('ui.app.text.settings_general_bayes_total_samples_page_size_label') }}
            </span>
            <div
              class="input-wrapper suffix-input settings-inline-input-shell polling-settings__compact-input"
            >
              <input
                :value="bayesTotalSamplesPageSizeInput"
                type="text"
                class="no-border"
                inputmode="numeric"
                spellcheck="false"
                :placeholder="BAYES_TOTAL_SAMPLES_PAGE_SIZE_PLACEHOLDER"
                @input="handleBayesTotalSamplesPageSizeInput"
                @blur="commitBayesTotalSamplesPageSizeInput"
              />
              <span
                class="suffix settings-inline-input-shell__suffix polling-settings__compact-input-suffix"
              >
                {{ $t('ui.app.text.settings_general_record_pagination_suffix') }}
              </span>
            </div>
          </div>
          <label
            class="polling-settings__inline-group polling-settings__inline-group--record-pagination-secondary"
          >
            <span class="polling-settings__form-label">
              {{ $t('ui.app.text.settings_general_notification_center_page_size_label') }}
            </span>
            <span
              class="input-wrapper suffix-input settings-inline-input-shell polling-settings__compact-input"
            >
              <input
                :value="notificationCenterPageSizeInput"
                type="text"
                class="no-border"
                inputmode="numeric"
                spellcheck="false"
                :placeholder="NOTIFICATION_CENTER_PAGE_SIZE_PLACEHOLDER"
                @input="handleNotificationCenterPageSizeInput"
                @blur="commitNotificationCenterPageSizeInput"
              />
              <span
                class="suffix settings-inline-input-shell__suffix polling-settings__compact-input-suffix"
                aria-hidden="true"
              >
                {{ $t('ui.app.text.settings_general_record_pagination_suffix') }}
              </span>
            </span>
          </label>
        </div>
        <SocialMonitorRecordPageSizes
          :twitter="TWITTER_PAGES_AVAILABLE && twitterMonitorEnabled"
          :discord="DISCORD_PAGES_AVAILABLE && discordMonitorEnabled"
          :telegram="telegramMonitorEnabled"
        />
      </div>
    </section>
  </section>
</template>

<style scoped>
.polling-settings__list {
  display: flex;
  flex-wrap: wrap;
  gap: 12px 50px;
}

.polling-settings__list--social-monitor {
  margin-top: 18px;
}

.polling-settings__rest-api-row {
  margin-top: 2px;
}

.polling-settings__subsection-header {
  padding-top: 12px;
  margin-top: 14px;
  border-top: 1px solid color-mix(in srgb, var(--border-color) 78%, transparent);
}

.polling-settings__record-pagination-stack {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 14px;
}

.polling-settings__record-pagination-header {
  padding-top: 12px;
  border-top: 1px solid color-mix(in srgb, var(--border-color) 78%, transparent);
}

.polling-settings__row {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 12px;
  min-width: 0;
  flex: 0 1 auto;
}

.polling-settings__label {
  min-width: 0;
  flex: 0 1 auto;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
  line-height: 1.35;
  white-space: nowrap;
}

.polling-settings__label--with-info {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.polling-settings__input-wrap {
  position: relative;
  width: 98px;
  min-width: 98px;
}

.polling-settings__input {
  text-align: right;
}

.polling-settings__input::placeholder {
  color: color-mix(in srgb, var(--text-tertiary) 82%, transparent);
}

.polling-settings__compound-row {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  min-width: 0;
}

.polling-settings__inline-group {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  flex-wrap: nowrap;
}

.polling-settings__inline-group--record-pagination-secondary {
  margin-left: 0;
}

.polling-settings__form-label {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  min-height: 24px;
  font-size: 12px;
  line-height: 1.2;
  color: var(--text-secondary);
  white-space: nowrap;
}

.polling-settings__compact-input {
  width: 108px;
  min-width: 108px;
  height: auto;
  min-height: 0;
  padding: 3px 12px;
}

.polling-settings__compact-input :deep(input) {
  text-align: right;
  font-size: 12px;
  height: auto;
  line-height: 1.2;
}

.polling-settings__compact-input-suffix {
  display: inline-flex;
  align-items: center;
  height: 100%;
  font-size: 11px;
  color: var(--text-secondary);
  margin-left: 4px;
  flex-shrink: 0;
}

.polling-settings__save-btn {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 0;
  padding: 3px 12px;
  border-radius: 6px;
  border: 1px solid var(--border-color);
  background: var(--bg-card);
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition:
    border-color 0.2s ease,
    color 0.2s ease,
    background-color 0.2s ease;
}

.polling-settings__save-btn:hover:not(.polling-settings__save-btn--disabled) {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}

.polling-settings__save-btn--disabled {
  opacity: 0.55;
  color: var(--text-tertiary);
  cursor: not-allowed;
}

@media (max-width: 900px) {
  .polling-settings__row {
    width: 100%;
  }

  .polling-settings__compound-row {
    align-items: stretch;
  }

  .polling-settings__inline-group {
    flex-wrap: wrap;
  }

  .polling-settings__inline-group--record-pagination-secondary {
    margin-left: 0;
  }

  .polling-settings__compact-input {
    flex: 1 1 96px;
  }

  .polling-settings__save-btn {
    align-self: flex-start;
  }
}
</style>
